"""„Warum Szene 5?“: erklärt, warum monk eine Stelle gewählt hat. Die Gründe schreibt plan.Auswahl.waehle beim Auswählen in den Plan, hier werden sie nur in Worte gefasst."""
import re

from . import regisseur

FUER = {
    "wunsch": "passt zu deinem Wunsch",
    "thema": "passt zum Thema des Videos",
    "scharf": "scharfes Bild",
    "wackel": "ruhige Kamera",
    "leer": "viel zu sehen",
    "energie": "Bewegung passt zur Musik",
    "sprache": "hier wird gesprochen",
    "meiden": "nichts Unerwünschtes zu sehen",
    "abwechslung": "bringt Abwechslung",
    "anschluss": "passt zum Bild davor",
    "blickfang": "starkes erstes Bild",
    "bewegung": "viel Bewegung",
    "folge": "richtige Reihenfolge",
    "licht": "Helligkeit passt zu den Szenen daneben",
    "moment": "die stärkste Bewegung liegt auf dem Schlag",
    "ablauf": "gehört hier in den Ablauf",
}
GEGEN = {
    "wunsch": "passt nur ungefähr zu deinem Wunsch",
    "wackel": "ist etwas verwackelt",
    "leer": "zeigt recht wenig",
    "energie": "passt mit der Bewegung nicht ganz zur Musik",
    "meiden": "zeigt vielleicht etwas, das du vermeiden willst",
    "nochmal": "kam schon einmal vor",
    "aehnlich": "sieht der Szene daneben ähnlich",
    "nachbar": "ist aus demselben Clip wie die Szene daneben",
    "licht": "ist viel heller oder dunkler als die Szene daneben",
    "tafel": "zeigt eine Texttafel",
    "fremd": "passt eher zu einem anderen Kapitel",
    "laengste": "ist für diesen Platz eigentlich zu kurz",
}
MUSIK = {"laut": "lauten", "mittel": "mittellauten", "ruhig": "ruhigen"}

_FRAGE = r"\b(?:warum|wieso|weshalb|wozu|begründe|erklär\w*)\b"
_ERLAUBT = set(
    "warum wieso weshalb wozu begründe erkläre erklär erklärst mir bitte mal denn eigentlich gerade ausgerechnet genau und monk sag kannst "
    "du hast haben habt ihr ist sind war kommt steht zeigst nimmst nahmst wählst ich sehe da hier dort drin dabei drinnen im video film schnitt an der die das den diese dieser diesen "
    "dieses stelle platz szene szenen bild bilder clip clips aufnahme aufnahmen ausschnitt auswahl genommen gewählt ausgewählt ausgesucht reingenommen eingebaut verwendet benutzt "
    "gezeigt drauf"
    .split()
)
_GEMEINT = r"\b(?:szenen?|bild(?:er)?|clips?|aufnahmen?|stelle|ausschnitt|auswahl)\b"


def frage(text):
    """Fragt der Satz nach dem Grund einer Auswahl? Liste der Nummern (-1 ist die letzte), "alle", "welche" (Nummer fehlt) oder None: geht mich nichts an.
    „Warum ist Szene 3 so dunkel?“ ist keine Frage nach der Auswahl, sondern eine Klage."""
    from . import verstehen as vs
    k = vs.ordnungspunkte(vs._szenen_einheitlich(vs.glatt(text).lower()))
    if not re.search(_FRAGE, k):
        return None
    nrn, ohne = vs._nummern(k), re.sub(vs.NR, " ", k, flags=re.I)
    if re.search(r"\d", ohne) or set(re.findall(r"\w+", ohne)) - _ERLAUBT or not nrn and not re.search(_GEMEINT, k):
        return None
    return nrn or ("alle" if re.search(r"\b(?:szenen|bilder|clips|aufnahmen|auswahl)\b", k) else "welche")


def trenne(text):
    """„Warum Szene 5? Und Szene 3 raus“ -> ([Frage nach 5], "Szene 3 raus")"""
    from . import auftrag
    fragen, rest, teile, ab = [], [], [], 0
    zitate = [m.span() for m in re.finditer(auftrag.WOERTLICH, text)]
    for m in re.finditer(r"\?\s*", text):
        if not any(a <= m.start() < b for a, b in zitate):          # ein Fragezeichen im Titel trennt nichts
            teile.append(text[ab:m.end()])
            ab = m.end()
    for teil in [*teile, text[ab:]]:
        f = frage(teil) if teil.strip() else None
        if f is not None:
            fragen.append(f)
        elif teil.strip():
            rest.append(teil if rest else re.sub(r"^\W*(?:und|dann|aber)\b\W*", "", teil, flags=re.I) if fragen else teil)
    return (fragen, "".join(rest).strip()) if fragen else ([], text)


def _uhr(s):
    return f"{int(s) // 60}:{int(s) % 60:02}"


def _und(teile):
    return ", ".join(teile[:-1]) + " und " + teile[-1] if len(teile) > 1 else "".join(teile)


def _fuer(plan, s, namen):
    """Die Gründe in Worten, mit der Musik an dieser Stelle und dem, was nicht vorkommen soll"""
    meiden = (plan.get("auftrag") or {}).get("meiden") or []
    genau = {"energie": f"Bewegung passt zur {MUSIK[s['stufe']]} Musik" if s.get("stufe") in MUSIK else None, "meiden": "ohne " + _und([f"„{x}“" for x in meiden]) if meiden else None}
    return [genau.get(x) or FUER[x] for x in namen if x in FUER]


def _dahinter(plan, s, w):
    """Die nächstbeste Stelle, wenn sie nicht inzwischen woanders zu sehen ist"""
    x = w.get("dahinter")
    if not x:
        return []
    for z in plan["plaetze"]:
        if z["quelle"] == x["quelle"] and z["ab_s"] - 1 < x["ab_s"] < z["ab_s"] + (z["bis"] - z["von"]) / plan["fps"]:
            return []
    return [f"{'Knapp dahinter lag' if x.get('knapp') else 'Mit Abstand dahinter kam'} {x['quelle']} ab {_uhr(x['ab_s'])}."]


def saetze(plan, nr):
    """Die Erklärung zu einer Szene als Liste kurzer Sätze"""
    from . import MonkFehler
    s = next((x for x in plan["plaetze"] if x["nr"] == nr), None)
    if s is None:
        raise MonkFehler(f"Szene {nr} gibt es nicht. Das Video hat {len(plan['plaetze'])} Szenen.")
    if (plan.get("auftrag") or {}).get("bauart") in ("rede", "kameras"):          # Sprechvideo, mehrere Kameras: Der Grund steht schon in Worten da
        g = s.get("grund") or "Von Hand gesetzt"
        return [g if g.endswith((".", "“")) else g + "."]
    w, grund, suche = s.get("warum") or {}, s.get("grund") or "", s.get("suche")
    if grund == "ausgetauscht, von Hand gewählt":
        return ["Diese Stelle hast du selbst gewählt."]
    aus = ["Du hast sie festgehalten, deshalb bleibt sie."] if s.get("fest") else []
    if (plan.get("auftrag") or {}).get("drehbuch"):
        from .drehbuch import an_der_stelle
        if t := an_der_stelle(plan, s):
            aus.append(f"Im Text heißt es hier: „{t}“")
    if s.get("kapitel") and s["kapitel"] <= len(k := (plan.get("auftrag") or {}).get("kapitel") or []):
        aus.append(f"Sie gehört zu Kapitel {s['kapitel']} „{k[s['kapitel'] - 1]['titel']}“." if k[s["kapitel"] - 1]["titel"] else f"Sie gehört zu Kapitel {s['kapitel']}.")
    if s.get("teil"):
        aus.append(f"Im Ablauf gehört sie zum Teil „{s['teil']}“.")
    if s.get("rolle") in regisseur.ROLLE:
        aus.append(f"Ihre Aufgabe: {regisseur.ROLLE[s['rolle']]}.")
    if suche:
        aus.append(f"Hier sollte „{suche}“ zu sehen sein.")
    elif w:
        aus.append("Für diesen Platz gab es keinen Wunsch, ich habe frei gewählt.")
    if grund.startswith("ausgetauscht"):
        aus.append("Sie ist beim Austauschen dazugekommen.")
    if not w:
        return [*aus, "Mehr weiß ich nicht, dieses Video ist noch mit einer älteren Fassung von monk geschnitten."]
    fuer = _fuer(plan, s, [x for x in w.get("fuer", []) if x != "wunsch" or suche])
    if fuer:
        aus.append(f"Das sprach dafür: {', '.join(fuer)}.")
    elif not w.get("gegen"):
        aus.append("Viele Stellen waren hier fast gleich gut.")
    gegen = [GEGEN[x] for x in w.get("gegen", []) if x in GEGEN and (x != "wunsch" or suche)]
    if gegen:
        aus.append(f"Ganz ideal ist sie nicht: Sie {_und(gegen)}. Etwas Besseres war nicht frei.")
    return aus + _dahinter(plan, s, w)


def erklaere(plan, nr):
    s = next((x for x in plan["plaetze"] if x["nr"] == nr), None)
    text = " ".join(saetze(plan, nr))
    ab = s["ab_s"]
    return f"Szene {nr} ({s['quelle']} ab {_uhr(ab)}): {text}"


def kurz(plan, nr):
    """Eine Zeile je Szene, für die Übersicht"""
    s = next(x for x in plan["plaetze"] if x["nr"] == nr)
    w, suche = s.get("warum") or {}, s.get("suche")
    if (plan.get("auftrag") or {}).get("bauart") in ("rede", "kameras"):
        return f"Szene {nr}: {s.get('grund') or 'von Hand gesetzt'}"
    if s.get("grund") == "ausgetauscht, von Hand gewählt":
        return f"Szene {nr}: von dir gewählt"
    teile = [f"gesucht „{suche}“" if suche else f"Teil „{s['teil']}“" if s.get("teil") else "frei gewählt"] + _fuer(plan, s, [x for x in w.get("fuer", []) if x != "wunsch"][:2])
    return f"Szene {nr}: {', '.join(teile)}"


def antworte(plan, fragen):
    """Antworten auf alles, was trenne() gefunden hat, als Liste von Zeilen"""
    n, aus = len(plan["plaetze"]), []
    for f in fragen:
        if f == "welche":
            aus.append(f"Welche Szene meinst du? Das Video hat {n}. Sag zum Beispiel: Warum Szene {min(3, n)}?")
            continue
        if f == "alle":
            aus += [*(kurz(plan, nr) for nr in range(1, n + 1)), "Genauer: Warum Szene 1?"]
            continue
        aus += [erklaere(plan, nr + 1 + n if -n <= nr < 0 else nr) for nr in f]
    genannt = [x for f in fragen if isinstance(f, list) for x in f]
    if genannt:
        weg = "raus" if (plan.get("auftrag") or {}).get("bauart") == "rede" else "austauschen"
        aus.append(f"Gefällt sie dir nicht? Sag: Szene {genannt[0] if genannt[0] > 0 else genannt[0] + 1 + n} {weg}.")
    return aus
