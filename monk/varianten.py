"""Mehrere Vorschauen zum selben Auftrag bauen, selbst nachmessen und den Menschen wählen lassen."""
import copy
import re
import sys

from . import MonkFehler

# Name: (Beschreibung, was sie anders macht). Eine Variante füllt nur, was der Auftrag offen lässt
ARTEN = {
    "wie gesagt": ("so, wie ich den Auftrag verstehe", {}),
    "ruhig": ("ruhiger, weiche Übergänge, Spannung baut sich auf", {"tempo": .7, "uebergang": "weich", "bogen": "steigend"}),
    "schnell": ("schneller, Tempo in Wellen", {"tempo": 1.6, "bogen": "wellen"}),
    "höhepunkt": ("Höhepunkt in der Mitte, starker Einstieg", {"bogen": "mitte", "hook": True}),
}


def messwerte(plan, clips, bericht):
    """Was sich am Schnitt zählen lässt. Ob er gefällt, lässt sich nicht zählen."""
    from . import kritik
    maengel = [x["was"] for x in bericht.get("punkte", []) if not x["ok"]]
    wiederholt, spruenge, gleich = len(kritik.wiederholt(plan, clips)), len(kritik.spruenge(plan, clips)), len(kritik.eintoenig(plan))
    return {"szenen": len(plan["plaetze"]), "laenge": plan["bilder"] / plan["fps"] / max(1, len(plan["plaetze"])), "wiederholt": wiederholt, "spruenge": spruenge, "gleich": gleich,
            "maengel": maengel, "abzug": 5 * len(maengel) + 2 * wiederholt + spruenge + gleich}


def _schnitt(plan):
    return [(s["von"], s["bis"], s["quelle"], s["ab_s"], s.get("uebergang")) for s in plan["plaetze"]]


def _trage_ein(p, fertig):
    """Jede Variante bekommt einen Zettel mit allen aus der Gruppe. Er wandert bei Änderungen mit, so ist am Ende klar, welche es geworden ist."""
    from .projekt import schreibe_json
    gruppe = [{"nr": x["plan"]["version"], "name": x["name"], "wahl": x["plan"]["erfahrung"]["wahl"]} for x in fertig]
    for x in fertig:
        x["plan"]["variante"] = {"nr": x["plan"]["version"], "gruppe": gruppe}
        schreibe_json(p.pfad("plaene", f"plan_v{x['plan']['version']:03}.json"), x["plan"])


def name_von(plan):
    """„ruhig: ruhiger, weiche Übergänge …“ für eine der Varianten selbst, None für alles andere"""
    v = plan.get("variante") or {}
    name = next((x["name"] for x in v.get("gruppe", []) if x["nr"] == v["nr"] == plan["version"]), None)
    return name and f"„{name}“: {ARTEN[name][0]}" if name in ARTEN else name


def gewaehlt(p, plan, genannt=True, war=None):
    """Nach dem Rechnen in voller Qualität: War das eine Variante, war das die Wahl. genannt: Der Mensch hat die Fassung selbst bestimmt. war: Nummer der Fassung, die gerechnet wurde"""
    from . import gedaechtnis as gd, tagebuch
    v = plan.get("variante")
    if not v or not plan.get("erfahrung"):
        return
    name = next(x["name"] for x in v["gruppe"] if x["nr"] == v["nr"])
    if not genannt and war == v["gruppe"][-1]["nr"] == v["nr"]:       # nur die neueste, weil niemand eine Nummer gesagt hat
        print(f"Das war die Variante „{name}“, weil sie die neueste ist. Als deine Wahl merke ich mir das nicht. Eine bestimmte nehmen: monk render ORDNER --fassung NR")
        return
    with gd.offen() as g:
        gut = gd.auswahl(g, p.wurzel, plan)
    tagebuch.halte_fest("wahl", p.wurzel, plan["version"], f"Variante „{name}“ genommen")
    if not gut:
        return
    nr = next(b["nr"] for b in g["belege"] if b["quelle"] == "auswahl" and b["id"].endswith("+g") and b["wahl"] == gut and b["kontext"] == plan["erfahrung"]["kontext"])
    print(f"Gemerkt: Von {len(v['gruppe'])} Varianten ist es „{name}“ geworden. Das spricht für " + ", ".join(f"{gd.NAME[d]} „{o}“" for d, o in gut.items()) + ".")
    naechstes = gd.empfehle(g, plan["erfahrung"]["kontext"], sicher=True)[0]
    print("Beim nächsten Video dieser Art mache ich es von selbst so." if all(naechstes[d] == o for d, o in gut.items())
          else "Das ist ein erster Eindruck. Wählst du öfter so, mache ich es von selbst.")
    print(f"Stimmt das nicht? monk gedaechtnis --loesche {nr}")


def _satz(w):
    teile = [f"{w['szenen']} Szenen, im Schnitt {w['laenge']:.1f} s".replace(".", ",")]
    teile += [f"{w[k]} {ein if w[k] == 1 else mehr}" for k, ein, mehr in
              (("wiederholt", "Stelle doppelt", "Stellen doppelt"), ("spruenge", "Bildsprung", "Bildsprünge"), ("gleich", "eintönige Strecke", "eintönige Strecken")) if w[k]]
    return ", ".join(teile + [f"FEHLER: {x}" for x in w["maengel"]]) + ("" if w["abzug"] else ", nichts auszusetzen")


_ZAHL = {"zwei": 2, "two": 2, "2": 2, "drei": 3, "three": 3, "3": 3, "vier": 4, "four": 4, "4": 4}
_GEMEINT = re.compile(r"(?:^|(?<=[\s,.;]))(?:(?:und|and)\s+)?(?:(?:bitte|mal|dann|please)\s+)*(?:(?:zeige?|mache?|baue?|gib|erstelle?|show|give|make)\s+(?:(?:mir|uns|mal|bitte|dann|davon|me|us)\s+)*"
                      r"|(?:ich|wir)\s+(?:will|möchte|hätte gerne?|wollen|möchten)\s+(?:gern\w*\s+)?)?"
                      r"(?P<n>\d+|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|two|three|four|five|mehrere|verschiedene|ein paar|einige|several|some|different)\s+(?:verschiedene\s+|different\s+)?"
                      r"(?:varianten|variants|variations)\b(?:\s+(?:davon|dazu|zur auswahl|zum (?:aussuchen|vergleichen|auswählen)|bitte|sehen|haben|an|to choose from|please))*", re.I)


def gemeint(text):
    """„Reel, 8 Sekunden, zeig mir drei Varianten“ -> (3, „Reel, 8 Sekunden“). Mehr als vier gibt es nicht. None: nicht verlangt. Was in Anführungszeichen steht, ist ein Titel."""
    ohne = re.sub(r"[„“”\"»«][^„“”\"»«]*[„“”\"»«]", lambda m: "\0" * len(m[0]), text)
    m = _GEMEINT.search(ohne)
    if not m:
        return None
    n = m["n"].lower()
    rest = re.sub(r"\s*,\s*(?=,|$)", "", re.sub(r"\s+", " ", text[:m.start()] + " " + text[m.end():])).strip(" ,.;!?")
    return _ZAHL.get(n) or (3 if not n.isdigit() and n in ("mehrere", "verschiedene", "ein paar", "einige", "several", "some", "different") else 4), rest


def baue(p, anzahl, bau, sag=print):
    """bau(Felder) rechnet eine Vorschau, die diese Felder füllt, soweit der Auftrag sie offen lässt. Liefert [{name, was, plan, video, wert}], ohne gleiche."""
    import json

    from . import material
    fertig = []
    lies = lambda nr: json.loads(p.pfad("berichte", f"bericht_v{nr:03}.json").read_text(encoding="utf-8"))
    for name, (was, felder) in ARTEN.items():
        if len(fertig) == anzahl:
            break
        sag(f"\n--- Variante „{name}“: {was} ---")
        vorher = len(p.plaene())
        bau(copy.deepcopy(felder))
        if len(p.plaene()) == vorher:
            raise MonkFehler(f"Die Variante „{name}“ ist nicht fertig geworden.")
        plan = p.plan_laden()
        if any(_schnitt(plan) == _schnitt(x["plan"]) for x in fertig):
            sag("Sie ist genauso geschnitten wie eine davor, weil der Auftrag schon alles festlegt. Ich zähle sie nicht mit.")
            continue
        fertig.append({"name": name, "was": was, "plan": plan, "video": lies(plan["version"])["video"]})
    if len(fertig) > 1:
        _trage_ein(p, fertig)
    clips, _ = material.einlesen(p, None, lambda *_: None, nur_gesichtet=True, fotos=fertig[0]["plan"]["auftrag"].get("fotos") or None)
    for x in fertig:
        x["wert"] = messwerte(x["plan"], clips, lies(x["plan"]["version"]))
    return fertig


def varianten(a):
    from . import cli
    from .bau import eigener_weg, mach
    from .projekt import Projekt, lies_text
    p, text = Projekt(a.ordner), " ".join(a.auftrag).strip()
    datei = p.wurzel / "auftrag.txt"
    text = text or (lies_text(datei).strip() if datei.exists() else "")
    if not text:
        raise MonkFehler("Es fehlt der Auftrag. Beispiel: monk varianten meinordner \"60 Sekunden, am Ende das fertige Teil\"")
    if eigener_weg(p, text):
        raise MonkFehler("Bei einem Video nach Text oder Sprache gibt der Text den Schnitt vor, da gibt es keine Varianten.")
    def bau(felder):
        b = cli.lies_befehl(["mach", str(p.wurzel), "--vorschau", "--sicher", *(["--format", a.format] if a.format else []), *(["--fps", str(a.fps)] if a.fps else []),
                             *(["--ohne-bildmodell"] if a.ohne_bildmodell else []), "--", text])
        b.variante = felder
        mach(b)
    fertig = baue(p, a.anzahl, bau)
    print("\nZur Auswahl:")
    for x in fertig:
        print(f"  Fassung {x['plan']['version']} „{x['name']}“: {x['was']}\n    {_satz(x['wert'])}\n    {x['video']}")
    if len(fertig) > 1:
        wenig = min(x["wert"]["abzug"] for x in fertig)
        gut = [x for x in fertig if x["wert"]["abzug"] == wenig]
        if len(gut) == len(fertig):
            print("Beim Handwerk nehmen sie sich nichts. Entscheide nach Gefühl.")
        else:
            print("Handwerklich am saubersten: Fassung " + " und ".join(str(x["plan"]["version"]) for x in gut) + ". Welche besser wirkt, siehst nur du.")
    if len(fertig) > 1:
        print("Aus deiner Wahl lerne ich: Es zählt die Variante, die du in voller Qualität rechnen lässt, auch wenn du sie vorher noch änderst.")
    nr = _frage([x["plan"]["version"] for x in fertig]) if sys.stdin.isatty() else None
    if nr:
        return cli.render(cli.lies_befehl(["render", str(p.wurzel), "--version", str(nr)]))
    print("Welche gefällt dir? In voller Qualität: monk render ORDNER --fassung NR. Weiter ändern: monk aendere ORDNER --fassung NR \"...\"")
    return 0


def _frage(nummern):
    while True:
        try:
            t = input(f"Welche soll ich in voller Qualität rechnen? {', '.join(map(str, nummern))} oder Enter für keine: ").strip()
        except EOFError:
            return None
        if not t:
            return None
        if t.isdigit() and int(t) in nummern:
            return int(t)
        print("Bitte eine der Nummern.")


def melde_an(neu, bildform, ohne):
    x = neu("varianten", varianten, "Mehrere Vorschauen zum selben Auftrag bauen, nachmessen und dich wählen lassen")
    x.add_argument("ordner")
    x.add_argument("auftrag", nargs="*", help="Auftrag in normaler Sprache, sonst aus auftrag.txt im Ordner")
    x.add_argument("--anzahl", type=int, choices=(2, 3, 4), default=3)
    bildform(x)
    ohne(x)
