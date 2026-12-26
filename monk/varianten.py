"""Mehrere Vorschauen zum selben Auftrag bauen, selbst nachmessen und den Menschen wählen lassen."""
import copy
import sys

from . import MonkFehler

# Name: (Beschreibung, was sie anders macht). Eine Variante füllt nur, was der Auftrag offen lässt
ARTEN = {
    "wie gesagt": ("so, wie ich den Auftrag verstehe", {}),
    "ruhig": ("ruhiger, weiche Übergänge, Spannung baut sich auf", {"tempo": .7, "uebergang": "weich", "bogen": "steigend"}),
    "schnell": ("schneller, Tempo in Wellen", {"tempo": 1.45, "bogen": "wellen"}),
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


def _satz(w):
    teile = [f"{w['szenen']} Szenen, im Schnitt {w['laenge']:.1f} s".replace(".", ",")]
    teile += [f"{w[k]} {ein if w[k] == 1 else mehr}" for k, ein, mehr in
              (("wiederholt", "Stelle doppelt", "Stellen doppelt"), ("spruenge", "Bildsprung", "Bildsprünge"), ("gleich", "eintönige Strecke", "eintönige Strecken")) if w[k]]
    return ", ".join(teile + [f"FEHLER: {x}" for x in w["maengel"]]) + ("" if w["abzug"] else ", nichts auszusetzen")


def varianten(a):
    import json

    from . import cli, drehbuch, material, rede
    from .bau import mach
    from .projekt import Projekt, lies_text
    p, text = Projekt(a.ordner), " ".join(a.auftrag).strip()
    datei = p.wurzel / "auftrag.txt"
    text = text or (lies_text(datei).strip() if datei.exists() else "")
    if not text:
        raise MonkFehler("Es fehlt der Auftrag. Beispiel: monk varianten meinordner \"60 Sekunden, am Ende das fertige Teil\"")
    if rede.wortwunsch(text) or drehbuch.gemeint(p, text):
        raise MonkFehler("Bei einem Video nach Text oder Sprache gibt der Text den Schnitt vor, da gibt es keine Varianten.")
    fertig = []
    for name, (was, felder) in list(ARTEN.items())[:a.anzahl]:
        b = cli.lies_befehl(["mach", str(p.wurzel), "--vorschau", "--sicher", *(["--format", a.format] if a.format else []), *(["--fps", str(a.fps)] if a.fps else []),
                             *(["--ohne-bildmodell"] if a.ohne_bildmodell else []), "--", text])
        b.variante = copy.deepcopy(felder)
        print(f"\n--- Variante „{name}“: {was} ---")
        vorher = p.plaene()
        mach(b)
        if len(p.plaene()) == len(vorher):
            raise MonkFehler(f"Die Variante „{name}“ ist nicht fertig geworden.")
        plan = p.plan_laden()
        if any(_schnitt(plan) == _schnitt(x["plan"]) for x in fertig):
            print("Sie ist genauso geschnitten wie eine davor, weil der Auftrag schon alles festlegt. Ich zähle sie nicht mit.")
            continue
        bericht = json.loads(p.pfad("berichte", f"bericht_v{plan['version']:03}.json").read_text(encoding="utf-8"))
        fertig.append({"name": name, "was": was, "plan": plan, "video": bericht["video"]})
    clips, _ = material.einlesen(p, None, lambda *_: None, nur_gesichtet=True, fotos=plan["auftrag"].get("fotos") or None)
    for x in fertig:
        x["wert"] = messwerte(x["plan"], clips, json.loads(p.pfad("berichte", f"bericht_v{x['plan']['version']:03}.json").read_text(encoding="utf-8")))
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
    nr = _frage([x["plan"]["version"] for x in fertig]) if sys.stdin.isatty() else None
    if nr:
        return cli.render(cli.lies_befehl(["render", str(p.wurzel), "--version", str(nr)]))
    print("Welche gefällt dir? In voller Qualität: monk render ORDNER --version NR. Weiter ändern: monk aendere ORDNER --version NR \"...\"")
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
