"""Untertitel verbessern: verhörte Wörter und ganze Karten berichtigen, bevor das Video in voller Größe gerechnet wird.

Berichtigt wird nie die Mitschrift, sondern der Auftrag: auftrag["wortlaut"] ist eine Liste, die der Reihe nach gilt.
{"alt", "neu"}: dieses Wort überall. {"quelle", "von", "bis", "neu"}: was in dieser Aufnahme zu dieser Zeit gesagt wird. So bleibt es richtig,
auch wenn der Schnitt sich ändert. Beim Drehbuch ist quelle leer und die Zeit die des Videos.
"""
import difflib
import re

from . import MonkFehler

_T = r"[^,.;:!?\n„“”\"]+?"
_WORT = rf"(?:[„“”\"](?P<{{0}}q>[^„“”\"]+)[„“”\"]|(?P<{{0}}>{_T}))"
_ALT, _NEU = _WORT.format("alt"), _WORT.format("neu")
_WO = r"(?:(?:in|bei)\s+den\s+untertiteln?|(?:im|beim)\s+untertitel|untertitel\s*:)"
_ENDE = r"\s*(?=$|[,.;!?])"
_MUSTER = [
    rf"(?:ersetze?|tausche?|ändere?)\s+{_ALT}\s+(?:durch|gegen|in|zu)\s+{_NEU}(?:\s+aus)?",
    rf"(?:steht\s+)?{_ALT}\s+(?:bitte\s+)?durch\s+{_NEU}(?:\s+(?:ersetzen|austauschen))?",
    rf"(?:steht\s+)?{_ALT}(?:\s*,\s*(?:das|es))?\s+(?:soll|muss|müsste|sollte)\s+(?:aber\s+)?{_NEU}\s+(?:heißen|stehen|sein)",
    rf"(?:es\s+)?(?:heißt|steht|muss|soll)?\s*(?:es\s+)?nicht\s+{_ALT}\s*,?\s+sondern\s+{_NEU}(?:\s+(?:heißen|stehen))?",
    rf"(?:statt|anstatt|anstelle\s+von)\s+(?:[„“”\"](?P<altq>[^„“”\"]+)[„“”\"]|(?P<alt>[^\s,.;:!?„“”\"]+))\s*,?\s*(?:bitte\s+|lieber\s+)?{_NEU}(?:\s+(?:schreiben|zeigen))?",
    rf"(?:(?:heißt|steht|muss|soll|schreibe?)\s+)?(?:es\s+|bitte\s+)*{_NEU}(?:\s+(?:heißen|stehen))?\s*,?\s+(?:statt|anstatt|(?:und\s+)?nicht)\s+{_ALT}(?:\s+(?:heißen|stehen|schreiben))?",
]


def trenne(text):
    """„Titel weg, im Untertitel monk statt Mong“ -> ([["Mong", "monk"]], „Titel weg“). „Untertitel 3: So stimmt es“ -> ([["3", "So stimmt es"]], „“)"""
    if m := re.search(r"(?:^|[,;.]\s*)(?:(?:in|im|bei|den|der|und|bitte|ändere?)\s+)*untertitel(?:karte)?\s*(?:nr\.?\s*|nummer\s+)?(\d{1,4})\s*"
                      r"(?::|=|(?:soll|muss)\s+(?:heißen|lauten)\s*:?|heißt\s*:?)\s*(\S.*)$", text, re.I | re.S):
        return [[m[1], m[2].strip().strip("„“”\"").strip()]], text[:m.start()].strip(" ,;.")
    aus, rest = [], text
    for muster in _MUSTER:
        for form in (rf"\b{_WO}\s*,?\s*{muster}{_ENDE}", rf"(?:^|(?<=[,;.])\s*){muster}\s+{_WO.replace('|untertitel' + chr(92) + 's*:', '')}{_ENDE}"):
            if m := re.search(form, rest, re.I):
                alt, neu = ((m[f"{k}q"] or m[k]).strip() for k in ("alt", "neu"))
                if _rein(alt) and neu and len(alt.split()) < 8:
                    rest = rest[:m.start()] + "," + rest[m.end():]
                    aus.append([alt, neu])
                break
        if aus:
            break
    return aus, re.sub(r"\s*,(?:\s*,)*\s*", ", ", rest).strip(" ,;.") if aus else text


def _rein(w):
    return re.sub(r"^\W+|\W+$", "", w.lower())


def _verteilt(text, von, bis):
    """Wörter gleichmäßig nach ihrer Länge über die Zeit"""
    w = text.split()
    gesamt, aus, t = sum(len(x) + 1 for x in w) or 1, [], von
    for x in w:
        e = t + (bis - von) * (len(x) + 1) / gesamt
        aus.append([t, e, x])
        t = e
    return aus


def _stellen(worte, alt):
    a = [_rein(x) for x in alt.split() if _rein(x)]
    k = [_rein(w[2]) for w in worte]
    i, aus = 0, []
    while a and i + len(a) <= len(k):
        if k[i:i + len(a)] == a:
            aus.append(i)
            i += len(a)
        else:
            i += 1
    return a, aus


def wende_an(worte, quelle, regeln):
    """[[von, bis, Wort]] mit allen Berichtigungen"""
    worte = [list(w) for w in worte]
    for r in regeln or ():
        if "alt" in r:
            a, stellen = _stellen(worte, r["alt"])
            for i in reversed(stellen):
                weg = worte[i:i + len(a)]
                vorn, hinten = re.match(r"\W*", weg[0][2])[0], re.search(r"\W*$", weg[-1][2])[0]
                neu = r["neu"] if re.search(r"[.,!?…:;]$", r["neu"]) else r["neu"] + hinten
                worte[i:i + len(a)] = _verteilt(vorn + neu, weg[0][0], weg[-1][1])
        elif r["quelle"] == quelle:
            drin = [i for i, w in enumerate(worte) if r["von"] - .001 <= (w[0] + w[1]) / 2 <= r["bis"] + .001]
            if drin:
                worte[drin[0]:drin[-1] + 1] = _verteilt(r["neu"], worte[drin[0]][0], worte[drin[-1]][1])
    return worte


def betrifft(z, quelle, regeln):
    """Ändert eine der Berichtigungen diesen Satz der Mitschrift?"""
    return any(_stellen([[0, 0, w] for w in z["text"].split()], r["alt"])[1] if "alt" in r else r["quelle"] == quelle and r["von"] < z["bis"] and r["bis"] > z["von"] for r in regeln or ())


def worte_von(z):
    """Mitschrift ohne Wortzeiten: gleichmäßig verteilt"""
    w = z["text"].split()
    schritt = (z["bis"] - z["von"]) / max(1, len(w))
    return [[z["von"] + i * schritt, z["von"] + (i + 1) * schritt, x] for i, x in enumerate(w)]


def _karte(zeile, text):
    """Nur, was in dieser Karte anders ist, als Berichtigungen mit der Zeit der Aufnahme"""
    alt, neu, aus = zeile.woerter, text.split(), []
    for was, a, b, c, d in difflib.SequenceMatcher(None, [w[2] for w in alt], neu, False).get_opcodes():
        if was == "equal":
            continue
        dazu = neu[c:d]
        if was == "insert":         # hängt am Wort davor, am Anfang am Wort danach
            a, b, dazu = (a - 1, a, [alt[a - 1][2], *dazu]) if a else (0, 1, [*dazu, alt[0][2]])
        aus.append({"quelle": zeile.quelle, "von": round(float(alt[a][0]), 3), "bis": round(float(alt[b - 1][1]), 3), "neu": " ".join(dazu)})
    return aus


def verbessere(plan, zeilen, wuensche):
    """wuensche: [[Nummer der Karte oder Wort, neuer Text]]. Trägt sie in den Auftrag ein, liefert Hinweise auf das, was nicht ging."""
    au, neu, fehlt = plan["auftrag"], [], []
    if not au.get("untertitel"):
        raise MonkFehler("Dieses Video hat noch keine Untertitel. Sag zuerst: mit Untertiteln")
    for was, text in wuensche:
        text = " ".join(str(text).split())
        if len(text) > 500:
            raise MonkFehler("Das ist zu lang für einen Untertitel.")
        if re.fullmatch(r"\d{1,5}", was):
            if not 1 <= int(was) <= len(zeilen):
                raise MonkFehler(f"Untertitel {was} gibt es nicht, es gibt {len(zeilen)}.")
            neu += _karte(zeilen[int(was) - 1], text)
        elif any(_stellen(z.woerter, was)[1] for z in zeilen) or _stellen([w for z in zeilen for w in z.woerter], was)[1]:
            neu.append({"alt": was, "neu": text})
        else:
            fehlt.append(f"„{was}“ steht in keinem Untertitel.")
    if neu:
        au["wortlaut"] = [*(au.get("wortlaut") or []), *neu]
    return fehlt


def karten(p, plan):
    """Alle Untertitel einer Fassung, ohne das Material neu einzulesen"""
    from types import SimpleNamespace

    from . import wissen
    if not plan["auftrag"].get("untertitel"):
        return []
    namen = {s["quelle"] for s in plan["plaetze"]}
    clips = [SimpleNamespace(name=p.rel(f), pfad=f, info={"dauer": 0}) for f in p.videos() if p.rel(f) in namen]
    wissen.lade(p, clips)
    return wissen.untertitel(plan, clips)


def zeige(a):
    """Befehl monk untertitel"""
    from .projekt import Projekt
    p = Projekt(a.ordner)
    plan = p.plan_laden(a.version)
    if not plan["auftrag"].get("untertitel"):
        raise MonkFehler("Dieses Video hat noch keine Untertitel. So kommen sie dazu: monk aendere ORDNER \"mit Untertiteln\"")
    liste = karten(p, plan)
    for i, z in enumerate(liste, 1):
        print(f"{i:>3}  {int(z[0]) // 60}:{int(z[0]) % 60:02}  " + z[2].replace("\n", " "))
    print("Es ist nichts zu lesen, weil nichts Gesprochenes zu hören ist." if not liste else
          "Verbessern: monk aendere ORDNER \"Untertitel 3: So ist es richtig\"  oder  \"im Untertitel Fräse statt Fräße\"")
    return 0


def melde_an(neu):
    x = neu("untertitel", zeige, "Alle Untertitel mit Nummer zeigen, zum Verbessern vor dem Rendern")
    x.add_argument("ordner")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
