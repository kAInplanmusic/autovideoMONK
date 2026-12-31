"""Kapitel: der Aufbau längerer Videos. Verstehen, Zeit aufteilen, Kapitel ändern, Marken für Abspielprogramme und YouTube.

Im Auftrag steht die Liste der Kapitel, an jeder Szene die Nummer ihres Kapitels. So bleibt der Aufbau, auch wenn Szenen wegfallen oder den Platz wechseln.
"""
import bisect
import copy
import re

from . import MonkFehler

JE_KAPITEL = 30.0           # Sekunden, wenn niemand eine Länge nennt
MIN_S = 2.0                 # kürzer ist kein Kapitel
YOUTUBE_ZAHL, YOUTUBE_S = 3, 10         # darunter zeigt YouTube keine Kapitel
OHNE_NAMEN = "Kapitel ohne Namen"
BEISPIEL = "Kapitel: Anfahrt, Werkstatt, Fest"

_K = r"(?:kapiteln?|chapters?)(?![\wäöüß-])"
_ANDERE = r"(?:teil|abschnitt|akt|part|section|act)"
_ROEMISCH = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
_ENGLISCH = dict(one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, first=1, second=2, third=3, fourth=4, fifth=5, last=-1)
_ZAHLWORT = r"eins?|eine?[nrms]?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|one|two|three|four|five|six|seven|eight|nine|ten"
_Z = rf"(?:\d{{1,2}}(?!\d)|(?:{_ZAHLWORT}|viii|vii|vi|iv|v|ix|x|iii|ii|i)(?![\wäöüß]))"
_ORD = r"(?:\d{1,2}\.|(?:erst|zweit|dritt|viert|fünft|sechst|siebt|acht|neunt|zehnt|vorletzt|letzt)e[nrsm]?(?![\wäöüß])|(?:first|second|third|fourth|fifth|last)\b)"
_TRENNER = r"(?:\s*[:=]|\s+[-–—]|\s+(?:heißt|heisst|soll|zeigt|ist|called|shows|is)\b(?:\s+heißen)?\s*:?)"
_ARTIKEL = r"(?=\s+(?:die|der|das|den|dem|ein\w*|mein\w*|unser\w*|the|a|an|my|our|über|mit|about|with)\b|\s*\x03)"
_NUMMER = rf"(?:\b(?:im|in|das|the|beim|bei)\s+)?(?:{_K}\s*(?P<z>{_Z})|(?P<o>{_ORD})\s+{_K})"
_FUELL = r"(?:(?:und|dann|danach|zum\s+schluss|zuletzt|schließlich|and|then|finally)\s*)+"


def zahl(w):
    """'2', 'zwei', 'II', 'zweites' -> 2, 'letztes' -> -1"""
    from . import verstehen as vs
    w = w.lower().rstrip(".")
    if w in _ENGLISCH or w in _ROEMISCH:
        return _ENGLISCH.get(w) or _ROEMISCH[w]
    return int(x) if (x := vs.zahl(w, genau=True)) else vs.ordnungszahl(w if not w.isdigit() else w + ".")


# --- Verstehen --------------------------------------------------------------------------------------
class _Halter:
    """Wörtliches in Anführungszeichen und Klammern schützen: Dort trennt kein Komma."""

    def __init__(self, text):
        from .auftrag import WOERTLICH
        self.teile = []
        text = re.sub(WOERTLICH, lambda m: self._nimm(m[0]), text)
        self.text = re.sub(r"\(([^()]*)\)", lambda m: self._nimm(m[0]), text)

    def _nimm(self, s):
        self.teile.append(s)
        return f"\x03{len(self.teile) - 1}\x03"

    def zurueck(self, s):
        for _ in range(3):
            s = re.sub(r"\x03(\d+)\x03", lambda m: self.teile[int(m[1])], s)
        return s


def _sauber(s):
    s = re.sub(rf"^[\s,;.:–—-]*(?:{_FUELL}(?=\s|$|\b))?|[\s,;.:–—-]+$", "", s, flags=re.I)
    return re.sub(rf"\s+{_FUELL}$", "", s, flags=re.I).strip(" ,;.:–—-")


def _lies(s):
    """Was ein Stück Text allein bedeutet: Bilder, Länge, Tempo, Farbe. „sonst“: etwas, das nur fürs ganze Video geht"""
    from . import auftrag
    a = auftrag.regeln(s)
    ort = re.match(r"(?:ganz\s+)?(?:am|zum|an|at|in\s+the|zu)\b", s.strip(), re.I)          # „am Ende das Logo“ meint das Video, „Ende der Reise“ ist ein Name
    bilder = [{k: x[k] for k in ("suche", "effekt") if x.get(k)} for x in a["szenen"] if x["wo"] in ("ueberall", "mitte")]
    if not ort:
        a["szenen"] = [x for x in a["szenen"] if x["wo"] in ("ueberall", "mitte")]
    if a["unklar"] == [s] or re.fullmatch(r"(?:(?:der|die|das|am|bei|the|at)\s+)?(?:tag|nacht|abend|morgen|night|day|morning|evening)", s, re.I):      # „gelb“, „Nacht“: kein Wunsch, also ein Bild
        bilder, a = [{"suche": s}], dict(auftrag.LEER, szenen=[0])
    eigen = ("szenen", "dauer_s", "tempo", "filter", "unklar", "schon", "fest")
    return {"szenen": bilder, "dauer_s": a["dauer_s"], "tempo": a["tempo"], "filter": a["filter"],
            "sonst": len(bilder) != len(a["szenen"]) or any(v != auftrag.LEER[k] for k, v in a.items() if k not in eigen)}


def _name(s, halter):
    """(Titel, Bilder, Eigenschaften) aus „Werkstatt“, „„Der Weg“ mit der Straße“, „Montage (40 Sekunden, ruhig)“"""
    from . import verstehen as vs
    dazu, klammern = [], []

    def raus(m):
        w = halter.teile[int(m[1])]
        if w[0] != "(":
            return m[0]
        klammern.append(halter.zurueck(w[1:-1]))
        return " "
    s = re.sub(r"\x03(\d+)\x03", raus, s)
    if not _sauber(s) and klammern:          # „Kapitel 1 (Anfahrt)“
        s, klammern = klammern[0], klammern[1:]
    if m := re.search(r"\x03(\d+)\x03", s):            # in Anführungszeichen: nur eine Überschrift, kein Bild
        titel = halter.zurueck(m[0]).strip("\"„“”»«'‚‘’ ")
        rest = _sauber(re.sub(r"^\s*(?:mit|zeigt|with|über)\s+", "", s[m.end():], flags=re.I))
        return titel, _lies(rest)["szenen"] if rest else [], klammern
    s = _sauber(s)
    d = vs.dauer(s)
    if d.wert and not d.unklar and (kern := _sauber(re.sub(r"\blang\b", "", d.text))):
        s, dazu = kern, [f"{d.wert:g} Sekunden"]
    if m := re.search(r"\s+(?:in|with|mit)\s+(\S+(?:\s+\S+)?)$", s):       # „Fest in schwarzweiß“
        x = _lies(m[0])
        if (x["filter"] or x["tempo"] != 1) and not x["szenen"]:
            s, dazu = s[:m.start()], [*dazu, m[0]]
    return s[:1].upper() + s[1:], _lies(s)["szenen"], [*klammern, *dazu]


def _baue(titel, bilder, eigenschaften):
    k = {"titel": titel[:80], "szenen": list(bilder)}
    eigene = []
    for t in eigenschaften:
        for c in t.split(","):
            x = _lies(c)
            eigene += x["szenen"]
            k.update({n: x[n] for n in ("dauer_s", "tempo", "filter") if x[n] and x[n] != 1})
    if eigene:
        k["szenen"] = eigene
    return k


def _nummeriert(t, halter, streng):
    """„Kapitel 1: Werkstatt, 40 Sekunden, Kapitel 2: das Fest“ -> (Kapitel, Rest, Nummern)"""
    muster = rf"{_NUMMER}(?P<t>{_TRENNER}{'' if streng else '|' + _ARTIKEL})"
    treffer = list(re.finditer(muster, t, re.I))
    if not treffer:
        treffer = list(re.finditer(rf"\b{_ANDERE}\s*(?P<z>{_Z})(?P<o>\x04)?(?P<t>\s*:|\s+[-–—])", t, re.I))
        treffer = treffer if len(treffer) > 1 else []
    alle = list(re.finditer(_NUMMER, t, re.I))
    if not treffer and len(alle) > 1 and not streng:           # „erstes Kapitel Anfahrt, zweites Kapitel Montage“
        treffer = [m for m, n in zip(alle, [*alle[1:], None]) if _sauber(t[m.end():n.start() if n else len(t)])]
        treffer = treffer if len(treffer) == len(alle) else []
    if not treffer:            # „erst Kapitel Anfahrt, dann Kapitel Werkstatt“
        treffer = list(re.finditer(r"\b(?:Kapitel|Chapter)\s+(?P<z>)(?P<o>)(?=[A-ZÄÖÜ\x03])", t))
        treffer = treffer if len(treffer) > 1 else []
    if not treffer:
        return [], t, []
    kapitel, rest, nummern = [], [t[:treffer[0].start()]], []
    for i, m in enumerate(treffer):
        stueck = t[m.end():treffer[i + 1].start() if i + 1 < len(treffer) else len(t)]
        ende = re.search(r"[;!?\n]|\.(?=\s)", stueck.rstrip(" .;!?\n") + " ")
        if ende:
            rest.append(stueck[ende.end():])
            stueck = stueck[:ende.start()]
        teile = [_sauber(x) for x in re.split(r",(?!\d)", stueck)]
        teile = [x for x in teile if x]
        if not teile:
            continue
        titel, bilder, eigen = _name(teile[0], halter)
        letztes, eigene = i == len(treffer) - 1, []
        kapitel.append(_baue(titel, bilder, eigen))
        for c in map(halter.zurueck, teile[1:]):
            x = _lies(c)
            art = next((n for n in ("dauer_s", "tempo", "filter") if x[n] and x[n] != 1), None)
            ganz = x["sonst"] or re.search(r"\b(?:insgesamt|gesamt\w*|zusammen|ganze[ns]?|alles|video|film|overall|total|whole|everything"
                                            r"|musik|music|song|lied|track)\b|\.(?:mp3|wav|flac|m4a|ogg|opus)\b", c, re.I)
            if ganz or art and letztes and not any(art in k for k in kapitel):       # hinter dem letzten Kapitel, und kein anderes hat so etwas: gilt für alles
                rest.append(c)
                continue
            if x["szenen"]:
                eigene += x["szenen"]
            if art:
                kapitel[-1][art] = x[art]
        if eigene:
            kapitel[-1]["szenen"] = kapitel[-1]["szenen"] + eigene
        nummern.append(zahl(m["z"] or m["o"]) if m["z"] or m["o"] else len(nummern) + 1)
    return kapitel, ", ".join(x for x in rest if _sauber(x)), nummern


def _liste(t, halter):
    """„drei Kapitel: Anfahrt, Werkstatt und Fest, 3 Minuten“ -> (Kapitel, Rest)"""
    m = (re.search(rf"(?:\b(?:mit|in|with|into)\s+)?(?:\b(?:den|die|folgende\w*|the|these)\s+)?(?:\b(?P<z>{_Z})\s+)?\b{_K}(?:\s+(?:heißen|sind|sollen\s+heißen|are))?\s*:\s*", t, re.I)
         or re.search(rf"\b(?:mit|in|with|into)\s+(?:(?:den|die|diesen|folgenden|the|these)\s+)(?:(?P<z>{_Z})\s+)?{_K}\s+(?=\S)", t, re.I)
         or re.search(rf"\b(?:(?:die|the)\s+)?(?:(?P<z>{_Z})\s+)?{_K}\s+(?:heißen|sind|sollen\s+heißen|are)\s+", t, re.I))
    kein_name = r"(?!(?:für|for|in|auf|und|and|bitte|please|zum|zur|on|ohne)\b)"
    nackt = None if m else re.search(rf"\b(?:mit|with)\s+(?P<z>)?{_K}\s+(?=\S){kein_name}", t, re.I)
    m = m or nackt
    if not m:
        return [], t
    soll, dahinter = m["z"] and zahl(m["z"]), t[m.end():]
    if z := re.match(r"\s*(?:\n\s*)?((?:(?:[-*•]|\d{1,2}[.)])\s+[^\n]+(?:\n\s*|$)){2,})", "\n" + dahinter.lstrip()):         # eine Zeile je Kapitel
        stuecke = [re.sub(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+", "", x) for x in z[1].strip().split("\n")]
        teile, rest = stuecke, ("\n" + dahinter.lstrip())[z.end():]
        soll = len(teile)
    else:
        ende = re.search(r"[.;!?\n](?!\d)", dahinter)
        satz, rest = (dahinter[:ende.start()], dahinter[ende.end():]) if ende else (dahinter, "")
        teile = [x for x in re.split(r",(?!\d)", satz) if _sauber(x)]
    kapitel, uebrig, zeilenweise = list(teile), [], bool(z)
    andres = lambda x: (w := _lies(halter.zurueck(_sauber(x))))["sonst"] or not w["szenen"] and bool(w["dauer_s"] or w["tempo"] != 1 or w["filter"])
    nur_art = lambda x: not (w := _lies(halter.zurueck(_sauber(x))))["szenen"] and bool(w["dauer_s"] or w["tempo"] != 1 or w["filter"])          # „schwarz und weiß“
    if not zeilenweise:         # „…, Fest, 3 Minuten, hochkant“: Was kein Bild ist, beendet die Liste
        ab = next((i for i, x in enumerate(teile) if i and "\x03" not in x and (andres(x) and not re.search(r"\s(?:und|and)\s", x) or nur_art(x))), len(teile))
        kapitel, uebrig = teile[:ab], teile[ab:]
        und = [x for x in re.split(r"\s+(?:und|and|&)\s+", kapitel[-1] if kapitel else "") if _sauber(x)]
        if len(und) > 1 and len(kapitel) != soll:
            vorn, hinten = " und ".join(und[:-1]), und[-1]
            if andres(hinten):          # „… Fest und hochkant“
                uebrig, kapitel[-1] = [hinten, *uebrig], vorn
            else:
                kapitel[-1:] = [vorn, hinten]
        if soll == len(teile) != len(kapitel):          # die genannte Zahl geht vor
            kapitel, uebrig = list(teile), []
    if nackt and (len(kapitel) < 2 or andres(kapitel[0])):
        return [], t
    fertig = [_baue(*_name(x, halter)) for x in kapitel]
    return [k for k in fertig if k["titel"]], ", ".join(x for x in (t[:m.start()], *uebrig, rest) if _sauber(x))


def deute(text, streng=False):
    """Kapitel aus einem Wunsch herausnehmen, bevor die übrigen Regeln ihn lesen: Längen und Bilder darin gelten nur dort.

    {"kapitel": [...] oder None, "nummern": [...], "titel": True/False/None (Überschriften im Bild), "unklar": [...], "rest": Text}
    streng: nur, was eindeutig einen Aufbau beschreibt, siehe wunsch()"""
    aus = {"kapitel": None, "nummern": [], "titel": None, "unklar": [], "rest": text}
    if not re.search(rf"\b(?:{_K}|kapitel\w+|chapter|{_ANDERE}\s*{_Z}\s*(?::|[-–—]))", text, re.I):
        return aus
    halter = _Halter(text)
    # „Kapitel sind nicht nötig“, „ich brauche keine Kapitel“: kein Kapitel mit diesem Namen
    t = re.sub(r"\b(?:die\s+)?kapitel\s+(?:sind|brauch\w*|müssen|will|möchte)\s+(?:(?:ich|wir|es|hier|auch)\s+)*nicht(?:\s+(?:nötig|sein|notwendig|haben))?(?=\s*(?:$|[,;.!?]))"
               r"|\b(?:ich|wir)\s+(?:brauch\w*|will|wollen|möchten?)\s+keine\s+kapitel\b(?:\s+haben)?", "", halter.text, flags=re.I)
    aus["titel"], t = _im_bild(t)
    kapitel, t, aus["nummern"] = _nummeriert(t, halter, streng)
    if not kapitel:
        kapitel, t = _liste(t, halter)
    teile = r"(?:aufteilen|teilen|gliedern|unterteilen|einteilen)\b"
    if not kapitel and streng and (m := re.search(rf"\b(?:in|into|mit|with)\s+({_Z})\s+(?:gleich\w*\s+)?{_K}(?=\s*(?:$|[,;.!?]|{teile}))(?:\s+{teile})?", t, re.I)):
        kapitel, t = _nur_zahl(m[1]), t[:m.start()] + t[m.end():]
    if not kapitel and not streng:
        if m := re.search(rf"\b(?:ohne|keine?|without|no)\s+(?:einzelne\s+)?(?:{_K}|kapitelmarken)", t, re.I):
            t = t[:m.start()] + t[m.end():]
        elif m := re.search(rf"(?:\b(?:mit|in|aufgeteilt\s+in|teile?\s+es\s+in|with|into)\s+)?\b({_Z})\s+(?:gleich\w*\s+)?{_K}(?:\s+(?:aufteilen|teilen|gliedern|unterteilen|ein))?", t, re.I):
            kapitel, t = _nur_zahl(m[1]), t[:m.start()] + t[m.end():]
        elif m := re.search(rf"(?:\b(?:mit|in|with|into)\s+)(?:{_K}|kapitelmarken|chapter\s+markers)(?!\s*\d)(?:\s+(?:für|for)\s+youtube)?", t, re.I):
            aus["unklar"], t = [OHNE_NAMEN], t[:m.start()] + t[m.end():]
    if kapitel:
        aus["kapitel"] = kapitel
    if kapitel or aus["unklar"] or aus["titel"] is not None or t != halter.text:
        aus["rest"] = _sauber(re.sub(r"\s*,(?:\s*,)*", ",", halter.zurueck(t)))
    return aus


def _nur_zahl(z):
    """„in drei Kapitel aufteilen“"""
    n = zahl(z)
    return [{"titel": f"Kapitel {i}", "szenen": []} for i in range(1, n + 1)] if 2 <= n <= 30 else []


def _im_bild(t):
    """„ohne Kapiteltitel“ -> (False, Rest)"""
    wort = r"(?:kapitel(?:titel|überschrift|namen?|schrift|tafel)\w*|chapter\s+titles?|(?:titel|überschriften|namen)\s+der\s+kapitel)"
    if m := re.search(rf"\b(?:ohne|keine?|without|no)\s+(?:die\s+)?{wort}|"
                      rf"\b(?:die\s+)?{wort}\s+(?:bitte\s+)?(?:wieder\s+)?(?:nicht|weg\w*|raus\w*|aus\w*|entfernen|off)\b(?:\s+(?:zeigen|einblenden|anzeigen))?", t, re.I):
        return False, t[:m.start()] + t[m.end():]
    if m := re.search(rf"\b(?:mit|with)\s+(?:den\s+)?{wort}|\b(?:die\s+)?{wort}\s+(?:bitte\s+)?(?:wieder\s+)?(?:an\b|ein\w*|zeigen|anzeigen|on\b)", t, re.I):
        return True, t[:m.start()] + t[m.end():]
    return None, t


def gueltig(x):
    """Kapitel von einem Sprachmodell: nur, was passt"""
    from .effekte import SZENENEFFEKT
    aus = []
    for k in x if isinstance(x, list) else []:
        k = {"titel": k} if isinstance(k, str) else k
        if not isinstance(k, dict) or not isinstance(k.get("titel"), str) or not k["titel"].strip():
            continue
        neu = {"titel": k["titel"].strip()[:80], "szenen": []}
        for s in k["szenen"] if isinstance(k.get("szenen"), list) else [k["titel"]]:
            s = {"suche": s} if isinstance(s, str) else s
            if isinstance(s, dict) and isinstance(s.get("suche"), str) and s["suche"].strip():
                neu["szenen"].append({"suche": s["suche"].strip()[:120], **({"effekt": s["effekt"]} if isinstance(s.get("effekt"), str) and s["effekt"] in SZENENEFFEKT else {})})
        d = k.get("dauer_s")
        if isinstance(d, (int, float)) and not isinstance(d, bool) and MIN_S <= d <= 3 * 3600:
            neu["dauer_s"] = float(d)
        aus.append(neu)
    return aus[:60]


# --- Zeit aufteilen --------------------------------------------------------------------------------
def gesamtlaenge(kapitel, vorhanden):
    """Länge des Videos, wenn keine genannt ist: was die Kapitel zusammen brauchen. Ohne Längen je JE_KAPITEL, soweit das Material reicht."""
    fest = sum(k.get("dauer_s") or 0 for k in kapitel)
    frei = sum(not k.get("dauer_s") for k in kapitel)
    return fest + max(4 * MIN_S * frei, min(JE_KAPITEL * frei, vorhanden * .8 - fest)) if frei else fest


def laengen(kapitel, dauer):
    """Sekunden je Kapitel, zusammen genau dauer. Genannte Längen gelten, die übrigen teilen sich den Rest wie bisher oder gleichmäßig."""
    n = len(kapitel)
    if all("ab_s" in k for k in kapitel):         # aus einem Text: Beginn steht fest
        ab = [0.0] + [k["ab_s"] for k in kapitel[1:]] + [dauer]
        return [b - a for a, b in zip(ab, ab[1:])]
    fest = [k.get("dauer_s") for k in kapitel]
    frei = [i for i in range(n) if not fest[i]]
    klein = min(MIN_S, dauer / n)
    rest = dauer - sum(x or 0 for x in fest)
    if frei and rest < klein * len(frei) or not frei and abs(rest) > .01:
        faktor = (dauer - klein * len(frei)) / sum(x or 0 for x in fest)
        fest, rest = [x and x * faktor for x in fest], klein * len(frei)
    if frei:
        gewicht = [kapitel[i].get("anteil") for i in frei]
        mittel = [x for x in gewicht if x]
        gewicht = [x or (sum(mittel) / len(mittel) if mittel else 1) for x in gewicht]
        for i, g in zip(frei, gewicht):
            fest[i] = rest * g / sum(gewicht)
    return fest


def passt_nicht(kapitel, dauer):
    """Hinweis, wenn die genannten Längen nicht aufgehen"""
    if any("ab_s" in k for k in kapitel):
        return []
    soll = [(k["dauer_s"], x) for k, x in zip(kapitel, laengen(kapitel, dauer)) if k.get("dauer_s")]
    if all(abs(a - b) < .5 for a, b in soll):
        return []
    from .fassung import zeit
    return [f"Die Längen deiner Kapitel gehen bei {zeit(dauer)} nicht auf, ich habe sie im Verhältnis angepasst."]


def beginne(kapitel, dauer):
    """Beginn jedes Kapitels in Sekunden"""
    if dauer < MIN_S * len(kapitel):
        raise MonkFehler(f"Für {len(kapitel)} Kapitel ist das Video mit {dauer:.0f} Sekunden zu kurz. Sag eine längere Zeit, oder nimm weniger Kapitel.")
    aus = [0.0]
    for x in laengen(kapitel, dauer)[:-1]:
        aus.append(aus[-1] + x)
    return aus


def auf_schnitte(slots, beginn_s, fps):
    """Jedes Kapitel beginnt mit einer Szene: erstes Bild je Kapitel, auf dem nächsten Schnitt"""
    n, aus, ab = len(beginn_s), [0], 0
    if len(slots) < n:
        raise MonkFehler(f"Für {n} Kapitel sind es zu wenige Schnitte. Sag eine längere Zeit oder schnellere Schnitte.")
    for k in range(1, n):
        ab = min(range(ab + 1, len(slots) - (n - 1 - k)), key=lambda i: abs(slots[i][0] / fps - beginn_s[k]))
        aus.append(slots[ab][0])
    return aus


def nummer(anfaenge, bild):
    """Kapitel (ab 0), in dem dieses Bild liegt"""
    return bisect.bisect_right(anfaenge, bild) - 1


def tempo_bei(kapitel, dauer):
    """Faktor fürs Schnitttempo an der Stelle x (0 bis 1) im Video"""
    ab = beginne(kapitel, dauer)
    return lambda x: kapitel[nummer(ab, x * dauer + 1e-6)].get("tempo") or 1


# --- Am fertigen Plan ------------------------------------------------------------------------------
def merke(plan, neue_laengen=False):
    """Schreibt in den Auftrag, wie lang die Kapitel wirklich geworden sind. Danach bleibt der Aufbau auch bei einem Neubau so."""
    kapitel = plan["auftrag"].get("kapitel") or []
    for k, x in zip(kapitel, sekunden(plan)):
        k["anteil"] = round(x * plan["fps"] / plan["bilder"], 5)
        if neue_laengen and k.get("dauer_s"):
            k["dauer_s"] = round(x, 3)


def ordne(plan):
    """Nach dem Verschieben oder Entfernen von Szenen: Leere Kapitel fallen weg, die übrigen bekommen neue Nummern."""
    kapitel, pl = plan["auftrag"].get("kapitel") or [], plan["plaetze"]
    if not kapitel:
        for s in pl:
            s.pop("kapitel", None)
        return
    da = sorted({s["kapitel"] for s in pl})
    plan["auftrag"]["kapitel"] = [kapitel[n - 1] for n in da]
    for s in pl:
        s["kapitel"] = da.index(s["kapitel"]) + 1
    merke(plan, True)


def bereiche(plan):
    """[(erste, letzte Szene)] je Kapitel"""
    nrn = {}
    for i, s in enumerate(plan["plaetze"], 1):
        nrn.setdefault(s.get("kapitel"), []).append(i)
    return [(nrn[k][0], nrn[k][-1]) for k in range(1, len((plan.get("auftrag") or {}).get("kapitel") or []) + 1) if k in nrn]


def sekunden(plan):
    pl = plan["plaetze"]
    return [(pl[b - 1]["bis"] - pl[a - 1]["von"]) / plan["fps"] for a, b in bereiche(plan)]


def liste(plan):
    """[{"nr", "titel", "von_s", "bis_s", "szenen": (erste, letzte)}]"""
    if not (plan.get("auftrag") or {}).get("kapitel"):
        return []
    pl, fps = plan["plaetze"], plan["fps"]
    return [{"nr": i, "titel": k["titel"], "von_s": pl[a - 1]["von"] / fps, "bis_s": pl[b - 1]["bis"] / fps, "szenen": (a, b)}
            for i, (k, (a, b)) in enumerate(zip(plan["auftrag"]["kapitel"], bereiche(plan)), 1)]


def zuordnung(alt, neu, einzeln):
    """Neuer Platz -> alte Szene, wenn sich Kapitel geändert haben: Jedes Kapitel behält seine eigenen Szenen. einzeln: die Zuordnung ohne Kapitel"""
    A, N = alt["plaetze"], neu["plaetze"]
    a, n = (x["auftrag"].get("kapitel") or [] for x in (alt, neu))
    if not n or not a and not any(k["szenen"] for k in n):
        return einzeln(A, N)
    if not a:
        return {}
    paare, frei = {}, list(range(len(a)))
    gleich = (lambda x, y: x["titel"].lower() == y["titel"].lower(), lambda x, y: x["szenen"] == y["szenen"] and len(a) == len(n))         # erst der Name, dann dasselbe Kapitel mit neuem Namen
    for test in gleich:
        for j, k in enumerate(n):
            i = next((i for i in sorted(frei, key=lambda i: abs(i - j)) if test(a[i], k)), None) if j not in paare else None
            if i is not None:
                paare[j] = i
                frei.remove(i)
    ba, bn, aus = bereiche(alt), bereiche(neu), {}
    for j, i in paare.items():
        if i < len(ba) and j < len(bn):
            z = einzeln(A[ba[i][0] - 1:ba[i][1]], N[bn[j][0] - 1:bn[j][1]])
            aus.update({bn[j][0] - 1 + x: ba[i][0] - 1 + y for x, y in z.items()})
    return aus


# --- Ändern ----------------------------------------------------------------------------------------
def stand(plan):
    """Was wunsch() vom jetzigen Video wissen muss"""
    au = plan.get("auftrag") or {}
    return {"kapitel": au.get("kapitel") or [], "bereiche": bereiche(plan), "sekunden": sekunden(plan), "gesamt": plan["bilder"] / plan["fps"]}


def umgebaut(alt, neu):
    """Muss das Video für diese Kapitel neu gebaut werden? Neue Namen allein ändern keinen Schnitt."""
    kern = lambda l: [{x: k.get(x) for x in ("szenen", "dauer_s", "tempo", "filter")} for k in l]
    namen = [[k["titel"] for k in l] for l in (alt, neu)]
    return kern(alt) != kern(neu) or namen[0] != namen[1] and sorted(namen[0]) == sorted(namen[1])


def braucht_neue_schnitte(alt, neu):
    """Ohne eigene Bilder, Längen und Tempo genügt es, die Kapitel auf die vorhandenen Schnitte zu legen"""
    return bool(alt) or any(k["szenen"] or k.get("dauer_s") or k.get("tempo") or k.get("filter") for k in neu)


def _rat(grund, a="Kapitel 2 ruhiger", b="Kapitel 2 heißt Werkstatt"):
    return grund, a, b


def wunsch(text, da=None):
    """Änderungswunsch mit Kapiteln. Was für ein ganzes Kapitel gilt, wird zu Szenennummern, alles Übrige zu Feldern im Auftrag.

    da: stand(plan). None: Es gibt noch kein Video, dann stehen die Sätze nur in "jede".
    {"rest": Text, "felder", "klar": [...], "offen": {Satz: Rat}, "jede": [...]}"""
    aus = {"rest": text, "felder": {}, "klar": [], "offen": {}, "jede": []}
    if not re.search(r"\b(?:kapitel|chapter)", text, re.I):
        return aus
    halter = _Halter(text)
    an, t = _im_bild(halter.text)
    if an is not None:
        aus["felder"]["kapiteltitel"] = an
        aus["klar"].append("Kapiteltitel " + ("einblenden" if an else "weg"))
    if m := re.search(rf"\b(?:ohne|keine?|without|no)\s+{_K}(?:\s+(?:weg|raus|mehr|off))?(?=\s*(?:$|[,;.!?]))|\balle\s+{_K}\s+(?:weg|raus)\b", t, re.I):
        aus["felder"]["kapitel"] = []
        aus["klar"].append("ohne Kapitel")
        t = t[:m.start()] + t[m.end():]
    kapitel = list(da["kapitel"]) if da else []
    d = deute(halter.zurueck(t), streng=True)
    neu = d["kapitel"]
    if kapitel and neu and d["nummern"] and (d["nummern"] != list(range(1, len(neu) + 1)) or len(neu) < len(kapitel)
                                             or re.search(rf"{_NUMMER}\s+(?:heißt|heisst|soll|is\s+called)\b", t, re.I)):
        neu = None          # betrifft einzelne Kapitel, nicht den ganzen Aufbau
    if neu:
        aus["felder"]["kapitel"] = neu
        aus["klar"].append(in_worten(neu))
        halter = _Halter(d["rest"])
        t = halter.text
    if not re.search(r"\b(?:kapitel|chapter)", t, re.I):
        aus["rest"] = halter.zurueck(t).strip(" ,")
        return aus
    namen = "|".join(sorted((re.escape(k["titel"]) for k in kapitel if k["titel"]), key=len, reverse=True))
    mehrere = rf"{_Z}(?:\s*(?:,|\bund\b|\band\b|&|\bbis\b|\bto\b|-|–)\s*(?:{_K}\s*)?{_Z})*"
    marken = []

    def merke_dir(m):
        g = m.groupdict()
        if g.get("alle"):
            nrn = list(range(1, len(kapitel) + 1))
        elif g.get("name"):
            nrn = [next(i for i, k in enumerate(kapitel, 1) if k["titel"].lower() == g["name"].lower())]
        elif g.get("o"):
            nrn = [len(kapitel) if (n := zahl(g["o"])) == -1 else len(kapitel) - 1 if n == -2 else n]
        else:
            nrn = []
            for zeichen, z in re.findall(rf"(bis\b|to\b|-|–)?\s*(?:{_K}\s*)?({_Z})", g["z"], re.I):
                nrn += range(nrn[-1] + 1, zahl(z) + 1) if zeichen and nrn else [zahl(z)]
        marken.append(nrn)
        return f"\x04{len(marken) - 1}\x04"
    for i, w in enumerate(halter.teile):          # Kapitel „Fest“
        if any(k["titel"].lower() == w.strip("\"„“”»«'‚‘’ ").lower() for k in kapitel):
            t = re.sub(rf"({_K}\s*)\x03{i}\x03", lambda m: m[1] + w.strip("\"„“”»«'‚‘’ "), t, flags=re.I)
    vor = r"(?:\b(?:das|dem|vom|the)\s+)?"
    if kapitel:
        t = re.sub(rf"\b(?P<alle>alle|jedes|all|every|each)\s+(?:the\s+)?{_K}", merke_dir, t, flags=re.I)
    t = re.sub(rf"{vor}(?:(?P<o>{_ORD})\s+{_K}|{_K}\s*(?P<z>{mehrere}))", merke_dir, t, flags=re.I)
    if namen:
        t = re.sub(rf"{vor}{_K}\s*(?P<name>{namen})(?![\wäöüß])", merke_dir, t, flags=re.I)
    stuecke, i, rest = re.split(r"(\s*(?:[;!?\n]|,(?!\d)|\.(?!\d))\s*|\s+(?:und|and)\s+)", t), 0, []
    laenge, keine = list(da["sekunden"]) if da else [], _rat("Dieses Video hat noch keine Kapitel.", BEISPIEL, "alles ruhiger")
    kapitel = copy.deepcopy(aus["felder"].get("kapitel") or kapitel) if not neu else kapitel
    anders, umbau, ersetzt = False, False, {}        # umbau: mehr als nur ein neuer Name. ersetzt: Stelle in rest -> Satz
    while i < len(stuecke):
        s = stuecke[i]
        trenner = stuecke[i - 1] if i else ""
        i += 2
        if "\x04" not in s:
            if re.search(r"\b(?:kapitel|chapter)", s, re.I):
                x, ort = _dazu(halter.zurueck(s), kapitel, marken)
                if da is None:
                    aus["jede"].append(halter.zurueck(s).strip())
                elif x and kapitel:
                    ziel = len(kapitel) if ort is None else ort
                    kapitel.insert(ziel, x)
                    laenge.insert(ziel, x.get("dauer_s") or sum(laenge) / len(laenge))
                    anders = umbau = True
                    aus["klar"].append(halter.zurueck(s).strip())
                else:
                    aus["offen"][halter.zurueck(s).strip()] = _rat("Was mit den Kapiteln werden soll, weiß ich nicht.") if kapitel else keine
                continue
            rest += [trenner, s]
            continue
        lesbar = halter.zurueck(re.sub(r"\x04(\d+)\x04", lambda m: "Kapitel " + " und ".join(map(str, marken[int(m[1])])), s)).strip()
        if da is None:
            aus["jede"].append(lesbar)
            continue
        nrn = [n for m in re.findall(r"\x04(\d+)\x04", s) for n in marken[int(m)]]
        falsch = [n for n in nrn if not 1 <= n <= len(kapitel)]
        if not kapitel or falsch:
            aus["offen"][lesbar] = _rat(f"Kapitel {falsch[0]} gibt es nicht, das Video hat {len(kapitel)}.", f"Kapitel {len(kapitel)} ruhiger") if kapitel else keine
            continue
        if x := _dazu(s, kapitel, marken)[0]:
            ort = _dazu(s, kapitel, marken)[1]
            kapitel.insert(ort, x)
            laenge.insert(ort, x.get("dauer_s") or sum(laenge) / len(laenge))
            anders = umbau = True
            aus["klar"].append(lesbar)
            continue
        name, geholt = _umbenannt(s, stuecke, i, halter)
        if name:
            kapitel[nrn[0] - 1]["titel"] = name
            i, anders = geholt, True
            aus["klar"].append(f"Kapitel {nrn[0]} heißt \"{name}\"")
            continue
        ohne = re.sub(r"\x04\d+\x04", " ", s)
        if re.search(r"\b(?:musik|music|song|lied|track)\b", ohne, re.I):
            aus["offen"][lesbar] = _rat("Die Musik gilt für das ganze Video, nicht für ein Kapitel.", "andere Musik", "alle Songs nacheinander")
            continue
        if folge := _verschoben(s, marken, len(kapitel)):
            kapitel, laenge = [kapitel[k] for k in folge], [laenge[k] for k in folge]
            anders = umbau = True
            aus["klar"].append(lesbar)
        elif (f := _andere_laenge(ohne, [laenge[n - 1] for n in nrn])) is not None:
            for n, x in zip(nrn, f):
                kapitel[n - 1]["dauer_s"] = laenge[n - 1] = round(max(MIN_S, x), 3)
            anders = umbau = True
            aus["klar"].append(lesbar)
        elif f := _anderes_tempo(ohne):
            for n in nrn:
                kapitel[n - 1]["tempo"] = round(max(.3, min(2.5, (kapitel[n - 1].get("tempo") or 1) * f)), 3)
            anders = umbau = True
            aus["klar"].append(lesbar)
        else:
            def szenen(m):
                von_bis = [x for n in marken[int(m[1])] for x in range(da["bereiche"][n - 1][0], da["bereiche"][n - 1][1] + 1)]
                return "Szene " + (", ".join(map(str, von_bis[:-1])) + " und " + str(von_bis[-1]) if len(von_bis) > 1 else str(von_bis[0]))
            ersetzt[len(rest) + 1] = lesbar
            rest += [trenner, re.sub(r"\x04(\d+)\x04", szenen, s)]
    if umbau or neu:           # die Szenennummern gelten nicht mehr, wenn sich im selben Satz der Aufbau ändert
        for i, x in ersetzt.items():
            rest[i] = ""
            aus["offen"][x] = _rat("Das geht nicht zusammen mit der anderen Änderung an den Kapiteln. Sag es danach noch einmal.")
    if anders:
        aus["felder"]["kapitel"] = kapitel
        if abs(sum(laenge) - da["gesamt"]) > .2:
            aus["felder"]["dauer_s"] = round(sum(laenge), 3)
    aus["rest"] = halter.zurueck("".join(rest)).strip(" ,;")
    return aus


def _umbenannt(s, stuecke, i, halter):
    """„Kapitel 2 heißt jetzt Montage“, „Kapitel 2: Montage“ -> (Name, nächstes Stück), sonst (None, i)"""
    from . import verstehen as vs
    m = (re.search(r"\x04\d+\x04\s*(?:soll\s+(?:jetzt\s+|lieber\s+)?(.+?)\s+heißen|(?:heißt|heisst|umbenennen\s+in|umbenannt\s+in|is\s+called)\s+"
                   r"(?:jetzt\s+|nun\s+|ab\s+jetzt\s+|lieber\s+)*(.+))$", s, re.I)
         or re.search(r"\b(?:nenn\w*|call|rename)\s+(?:bitte\s+)?\x04\d+\x04\s+(?:(?:jetzt|nun|lieber|bitte|to|um\s+in)\s+)*(.+)$", s, re.I)
         or re.search(r"\b(?:titel|name|überschrift)\s+(?:von|für|of)\s+\x04\d+\x04\s*(?:ist|heißt|:|is)?\s+(.+)$", s, re.I))
    if not m and (m := re.search(r"\x04\d+\x04\s*[:=]\s*(.+)$", s)):
        x = _lies(halter.zurueck(m[1]))
        if "\x03" not in m[1] and (x["sonst"] or x["dauer_s"] or x["filter"] or x["tempo"] != 1 or not x["szenen"] or vs.verstanden(vs.aenderung("Szene 1 " + m[1]))):
            return None, i
    if not m:
        return None, i
    name = next(x for x in m.groups() if x)
    while i < len(stuecke) and re.fullmatch(r"\s+(?:und|and)\s+", stuecke[i - 1]) and "\x04" not in stuecke[i] and not vs.verstanden(vs.aenderung(stuecke[i])):       # „Sonne und Meer“
        name += stuecke[i - 1] + stuecke[i]
        i += 2
    name = halter.zurueck(name).strip(" .!\"„“”»«'‚‘’")
    return name[:80] or None, i


def _dazu(s, kapitel, marken):
    """„neues Kapitel Abschied am Ende“ -> (Kapitel, Platz), sonst (None, None)"""
    if not re.search(rf"\b(?:neues|weiteres|noch\s+ein|new|another)\s+{_K}", s, re.I):
        return None, None
    ort = len(kapitel)
    if m := re.search(r"\b(vor|nach|before|after)\s+\x04(\d+)\x04", s, re.I):
        ort = marken[int(m[2])][0] - (m[1].lower() in ("vor", "before"))
        s = s[:m.start()] + s[m.end():]
    if m := re.search(r"\b(?:am|an\s+den|zum)\s+anfang\b|\bam\s+ende\b|\bzum\s+schluss\b", s, re.I):
        ort = 0 if "anfang" in m[0].lower() else len(kapitel)
        s = s[:m.start()] + s[m.end():]
    m = re.search(rf"{_K}\s*:?\s*(.*)$", s, re.I)
    h = _Halter(m[1])
    name = _sauber(h.text)
    return (_baue(*_name(name, h)), ort) if name else (None, None)


def _verschoben(s, marken, n):
    """Neue Reihenfolge der Kapitel (ab 0), oder None"""
    m = [marken[int(x)] for x in re.findall(r"\x04(\d+)\x04", s)]
    folge, eins = list(range(n)), m[0]
    if re.search(r"\b(?:ver)?tausch\w*|\bswap\b", s, re.I) and len(paar := [x for y in m for x in y]) == 2:
        a, b = (x - 1 for x in paar)
        folge[a], folge[b] = folge[b], folge[a]
        return folge
    bewegt = [x - 1 for x in eins]
    rest = [x for x in folge if x not in bewegt]
    if x := re.search(r"\x04\d+\x04\s+(?:bitte\s+|soll\s+|kommt\s+)*(vor|nach|hinter|before|after)\s+\x04\d+\x04", s, re.I):
        ziel = m[1][0] - 1
        if ziel in bewegt:
            return None
        ort = rest.index(ziel) + (x[1].lower() not in ("vor", "before"))
    elif re.search(r"\b(?:an\s+den\s+anfang|nach\s+(?:ganz\s+)?vorne?|zuerst|to\s+the\s+(?:start|beginning))\b", s, re.I):
        ort = 0
    elif re.search(r"\b(?:ans\s+ende|an\s+den\s+schluss|nach\s+(?:ganz\s+)?hinten|zuletzt|to\s+the\s+end)\b", s, re.I):
        ort = len(rest)
    else:
        return None
    return rest[:ort] + bewegt + rest[ort:]


def _andere_laenge(s, jetzt):
    """Neue Sekunden je Kapitel, oder None"""
    from . import verstehen as vs
    if re.search(r"\b(?:szene|schnitt|einstellung|scene)", s, re.I):
        return None
    if len(jetzt) > 1 and re.search(r"\b(?:gleich\s+lang|(?:equally|same)\s+(?:long|length))\b", s, re.I):
        return [sum(jetzt) / len(jetzt)] * len(jetzt)
    d = vs.dauer(s)
    if d.je_szene or d.unklar:
        return None
    if d.relativ:
        return [x + d.relativ for x in jetzt]
    fuell = r"\b(?:lang|auf|nur|etwa|circa|soll|sein|dauert|dauern|bitte|long|seconds?|minutes?|min|sek|kürz\w*|verläng\w*|mach\w*|das)\b"
    if d.wert and not re.search(r"[\wäöüß]{3,}", re.sub(fuell, "", d.text, flags=re.I)):
        return [d.wert] * len(jetzt)
    if m := re.search(r"\b(doppelt|halb|dreimal|twice|half)\s+(?:so|as)\s+(?:lang|kurz|long)", s, re.I):
        f = {"doppelt": 2, "twice": 2, "halb": .5, "half": .5, "dreimal": 3}[m[1].lower()]
        return [x * f for x in jetzt]
    if m := re.search(r"\b(länger|kürzer|kürzen|verlängern|longer|shorter|zu\s+lang|zu\s+kurz|too\s+long|too\s+short)\b", s, re.I):
        w = m[1].lower()
        f = 1.35 if w in ("länger", "verlängern", "longer") or "kurz" in w or w.endswith("short") else .7
        return [x * f for x in jetzt]
    return None


def _anderes_tempo(s):
    """Faktor fürs Schnitttempo eines Kapitels, oder None"""
    from . import verstehen as vs
    if re.search(r"zeitlupe|zeitraffer|slow\s*motion", s, re.I):
        return None
    k = s.lower()
    if re.search(vs._RUNTER + r"|\bruhig\b|\blangsam\b|\bcalmer\b|\bslower\b", k):
        return .7
    return 1.4 if re.search(vs._HOCH + r"|\bschnell\b|\bfaster\b", k) else None


# --- In Worten -------------------------------------------------------------------------------------
def in_worten(kapitel):
    """Die Kapitel so, dass deute() sie wieder genauso versteht"""
    from .effekte import SZENENEFFEKT
    aus = []
    for i, k in enumerate(kapitel, 1):
        dazu = [s["suche"] + (f" in {SZENENEFFEKT[s['effekt']][0][0]}" if s.get("effekt") else "") for s in k["szenen"]]
        dazu += [f"{k['dauer_s']:g} Sekunden"] if k.get("dauer_s") else []
        dazu += ["schnell" if k["tempo"] > 1 else "ruhig"] if k.get("tempo") else []
        aus.append(f"Kapitel {i}: \"{k['titel']}\"" + (f" ({', '.join(dazu)})" if dazu else ""))
    return ", ".join(aus)


def uebersicht(kapitel):
    """Zeilen fürs Gespräch, bevor es ein Video gibt"""
    from .fassung import zeit
    aus = []
    for i, k in enumerate(kapitel, 1):
        bilder = [s["suche"] for s in k["szenen"] if s["suche"].lower() not in k["titel"].lower()]
        dazu = bilder + ([zeit(k["dauer_s"])] if k.get("dauer_s") else []) + (["schnell" if k["tempo"] > 1 else "ruhig"] if k.get("tempo") else [])
        aus.append(f"  Kapitel {i}: {k['titel']}" + (f" ({', '.join(dazu)})" if dazu else ""))
    return aus


def aenderungen(alt, neu):
    """Was sich an den Kapiteln geändert hat, für den Bericht"""
    a, b = (x["auftrag"].get("kapitel") or [] for x in (alt, neu))
    t, namen = [], lambda l: [k["titel"] for k in l]
    A, B = namen(a), namen(b)
    if not a and b:
        return [f"{len(b)} Kapitel: {', '.join(B)}"]
    if a and not b:
        return ["ohne Kapitel"]
    if A != B:
        if sorted(A) == sorted(B):
            t.append("Kapitel jetzt in der Reihenfolge " + ", ".join(B))
        elif len(A) == len(B) and [k["szenen"] for k in a] == [k["szenen"] for k in b]:
            t += [f"Kapitel {i} heißt jetzt „{y}“" for i, (x, y) in enumerate(zip(A, B), 1) if x != y]
        else:
            t += [f"Kapitel „{x}“ entfernt" for x in A if x not in B] + [f"neues Kapitel „{y}“" for y in B if y not in A]
    elif a:
        from .fassung import zeit
        for i, (x, y, la, lb) in enumerate(zip(a, b, sekunden(alt), sekunden(neu)), 1):
            if x.get("dauer_s") != y.get("dauer_s") and abs(la - lb) >= .5:
                t.append(f"Kapitel {i} dauert {zeit(lb)} statt {zeit(la)}")
            if (x.get("tempo") or 1) != (y.get("tempo") or 1):
                t.append(f"Kapitel {i} {'schneller' if (y.get('tempo') or 1) > (x.get('tempo') or 1) else 'ruhiger'} geschnitten")
    if b and alt["auftrag"].get("kapiteltitel", True) != neu["auftrag"].get("kapiteltitel", True):
        t.append("Namen der Kapitel im Bild" if neu["auftrag"].get("kapiteltitel", True) else "Namen der Kapitel nicht mehr im Bild")
    return t


def uhr(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def fuer_youtube(plan):
    """Zeilen für die Beschreibung bei YouTube: „0:00 Anfahrt“"""
    return [f"{uhr(k['von_s'])} {k['titel'] or 'Einleitung'}" for k in liste(plan)]


def youtube_hinweis(plan):
    """Warum YouTube diese Kapitel nicht zeigen würde, oder None"""
    k = liste(plan)
    if len(k) < YOUTUBE_ZAHL:
        return f"YouTube zeigt Kapitel erst ab {YOUTUBE_ZAHL} Stück, hier sind es {len(k)}. In anderen Programmen gehen sie."
    kurz = [str(x["nr"]) for x in k if int(x["bis_s"]) - int(x["von_s"]) < YOUTUBE_S]
    return f"YouTube zeigt Kapitel nur, wenn jedes mindestens {YOUTUBE_S} Sekunden dauert. Zu kurz: Kapitel {', '.join(kurz)}." if kurz else None


def marken(plan):
    """Kapitelmarken für die Videodatei, in der Schreibweise von FFmpeg"""
    schutz = lambda t: re.sub(r"([=;#\\])", r"\\\1", " ".join(t.split()))
    return ";FFMETADATA1\n" + "".join(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(k['von_s'] * 1000)}\nEND={round(k['bis_s'] * 1000)}\n"
                                      f"title={schutz(k['titel'] or 'Einleitung')}\n" for k in liste(plan))
