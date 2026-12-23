"""monk: Kommandozeile."""
import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from . import MonkFehler, __version__


def melde(*a):
    print(*a, file=sys.stderr, flush=True)


def _augen(aus):
    """Bildmodell, oder None mit klarer Ansage. Ohne Modell zählt der Dateiname."""
    if aus or os.environ.get("MONK_OHNE_BILDMODELL"):
        return None
    from .sehen import Augen
    try:
        Augen.laden(melde)
        return Augen()
    except Exception as f:
        melde(f"Bildmodell nicht verfügbar ({type(f).__name__}). Ich arbeite ohne Bildverständnis weiter: Dateinamen, Schärfe und Bewegung zählen.")
        return None


def _musik_wahl(p, wunsch):
    alle = p.musik()
    if not alle:
        return None, None
    if wunsch:
        w = Path(wunsch).stem.lower()
        for f in alle:
            if w in f.stem.lower():
                return f, None
        return alle[0], f"Musik \"{wunsch}\" nicht gefunden, nehme {alle[0].name}."
    return alle[0], (f"{len(alle)} Musikdateien vorhanden, nehme {alle[0].name}. Andere wählen: --musik NAME" if len(alle) > 1 else None)


def _musikdaten(p, plan):
    from . import musik
    d = plan["musik"].get("datei")
    if d:
        f = p.wurzel / d
        if not f.exists():
            raise MonkFehler(f"Musikdatei fehlt: {d}")
        return musik.analysiere(f, p.cache)
    return musik.ohne_musik(plan["bilder"] / plan["fps"])


def _urteil(p, clips, plan, augen, vorschau):
    """Bildmodell schaut den Schnitt an, beanstandete Szenen werden einmal ersetzt."""
    from . import plan as pl, regel, urteil
    u = urteil.frage(plan, p.eigen / "boegen" / f"schnitt_v{plan['version']:03}.jpg")
    print(f"\nUrteil des Bildmodells: {u['gesamt'] or 'ohne Kommentar'}")
    for s in u["schlecht"]:
        print(f"  Szene {s['nr']}: {s['warum']}" + (f" -> {s['stattdessen']}" if s["stattdessen"] else ""))
    if not u["schlecht"]:
        print("  Nichts zu ersetzen.")
        return None
    m, r = _musikdaten(p, plan), regel.lade()
    plan["hinweise"] = []
    for s in u["schlecht"]:
        try:
            pl.tausche(plan, [s["nr"]], clips, m, augen, suche=s["stattdessen"], regel=r)
        except MonkFehler as f:
            plan["hinweise"].append(str(f))
    print("Baue die verbesserte Fassung ...")
    return _fertig(p, clips, plan, vorschau)


def _fertig(p, clips, plan, vorschau):
    from . import pruefen, rendern, timeline
    pfad = p.plan_speichern(plan)
    video = rendern.rendere(p, clips, plan, vorschau, melde)
    b = pruefen.pruefe_video(p, plan, video, _musikdaten(p, plan))
    exporte = timeline.exportiere(p, plan, clips)
    for x in b["punkte"]:
        print(f"  {'ok    ' if x['ok'] else 'FEHLER'} {x['was']}: {x['wert']}")
    for h in plan["hinweise"] + b["hinweise"]:
        print(f"  Hinweis: {h}")
    print(f"\nVideo:       {video}\nKontaktbogen: {b['bogen']}\nPlan:        {pfad}\nTimeline:    {exporte[0]}")
    p.pfad("berichte", f"bericht_v{plan['version']:03}.json").write_text(
        json.dumps({"video": str(video), **b, "plan_hinweise": plan["hinweise"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if b["bestanden"] else 3


def mach(a):
    from . import auftrag, material, musik, plan as pl, regel
    from .projekt import Projekt
    t0, p = time.time(), Projekt(a.ordner)
    text = " ".join(a.auftrag).strip()
    datei = p.wurzel / "auftrag.txt"
    if not text and datei.exists():
        text = datei.read_text(encoding="utf-8").strip()
    if not text:
        raise MonkFehler("Es fehlt der Auftrag. Beispiel: monk mach meinordner \"60 Sekunden, am Anfang die Werkstatt, am Ende das fertige Teil\"")
    augen = _augen(a.ohne_bildmodell)
    clips, probleme = material.einlesen(p, augen, melde)
    tags = material.etiketten(clips, augen)
    material.speichere_uebersicht(p, clips, tags)
    au, wer = auftrag.verstehe(text, tags, [f.name for f in p.musik()], melde)
    if a.dauer:
        au["dauer_s"] = a.dauer
    if a.format:
        au["format"] = a.format
    if a.tempo:
        au["tempo"] = a.tempo
    if a.anfang:
        au["szenen"] = [s for s in au["szenen"] if s["wo"] != "anfang"] + [{"wo": "anfang", "suche": s} for s in a.anfang]
    if a.mitte:
        au["szenen"] = [s for s in au["szenen"] if s["wo"] != "mitte"] + [{"wo": "mitte", "suche": s} for s in a.mitte]
    if a.ende:
        au["szenen"] = [s for s in au["szenen"] if s["wo"] != "ende"] + [{"wo": "ende", "suche": s} for s in a.ende]
    if a.titel is not None:
        au["titel"] = a.titel or None
    au["musik_ab"] = a.musik_ab
    f, hinweis = _musik_wahl(p, a.musik or au["musik"])
    if f:
        melde(f"Höre {f.name} ...")
        m = musik.analysiere(f, p.cache)
    else:
        m = musik.ohne_musik(au["dauer_s"] or min(60.0, max(8.0, sum(c.info["dauer"] for c in clips) * .8)))
        if any(c.info["ton"] for c in clips):
            au["originalton"] = True
    print(f"Verstanden ({wer}): " + json.dumps({k: v for k, v in au.items() if v not in (None, [], False) and (k[:6] != "tempo_" or v != 1)}, ensure_ascii=False))
    plan = pl.baue(clips, m, au, augen, regel.lade())
    plan["text"] = text
    plan["musik"]["datei"] = p.rel(f) if f else None
    plan["hinweise"] = probleme + ([hinweis] if hinweis else []) + ([] if f else ["Keine Musik im Ordner, nutze den Originalton."]) + plan["hinweise"]
    if f and not m["takt_sicher"]:
        plan["hinweise"].append("Kein klarer Takt in der Musik, schneide auf ein festes Raster.")
    if p.bilder():
        plan["hinweise"].append(f"{len(p.bilder())} Fotos im Ordner werden noch nicht unterstützt.")
    if a.nur_plan:
        print(f"Plan: {p.plan_speichern(plan)}")
        return 0
    r = _fertig(p, clips, plan, a.vorschau)
    if a.zweiter_blick:
        try:
            neu = _urteil(p, clips, plan, augen, a.vorschau)
            r = r if neu is None else neu
        except MonkFehler as f:       # das fertige Video von oben bleibt gültig
            print(f"Hinweis: {f}")
    print(f"Fertig nach {time.time() - t0:.0f} s.")
    return r


def _nummern(texte):
    return [int(n) for t in texte or [] for n in re.findall(r"\d+", t)]


def deute_aenderung(text):
    """Einfache deutsche Änderungswünsche -> feste Felder. Unverstandenes wird gemeldet, nie geraten."""
    e = {"weg": [], "tausche": [], "tempo": None, "anfang_tempo": None, "ende_tempo": None, "titel": None, "offen": []}
    for m in list(re.finditer(r"titel[^\"„“»]{0,20}[\"„“»]([^\"“”«]+)[\"“”«]", text, re.I)):
        e["titel"] = m[1].strip()
        text = text.replace(m[0], "")
    for s in re.split(r"[,.;!\n]|\bund (?=szene|statt|am|der|das|den|ins)", text, flags=re.I):
        k = s.strip().lower()
        if not k:
            continue
        m = re.search(r"(?:statt|anstelle(?: von)?)\s+szene\s*(\d+)\s*(?:bitte|lieber|soll|kommt|kommen|nimm|zeig\w*)*\s*(?:ein(?:e[nmr]?)?|d(?:ie|en|er|as))?\s*(.+)", s.strip(), re.I) \
            or re.search(r"szene\s*(\d+)\s*(?:durch|gegen|soll)\s*(?:ein(?:e[nmr]?)?|d(?:ie|en|er|as))?\s*(.+?)(?:\s+(?:ersetzen|tauschen|austauschen|zeigen|sein))?$", s.strip(), re.I)
        if m and m[2].strip():
            e["tausche"].append((int(m[1]), m[2].strip()))
            continue
        if re.search(r"szenen?\s*\d", k) and re.search(r"\b(raus|weg|entfern\w*|lösch\w*|tausch\w*|austausch\w*|ersetz\w*|andere\w*|anders|doof|schlecht|doppelt|unscharf|verwackelt|dunkel)\b", k):
            e["weg"] += _nummern([k])
            continue
        f = 1.4 if re.search(r"schneller|flotter|dynamischer|kürzere", k) else .65 if re.search(r"ruhiger|langsamer|gemütlicher|längere", k) else None
        if f:
            e["anfang_tempo" if re.search(r"anfang|beginn|einstieg|intro", k) else "ende_tempo" if re.search(r"ende|schluss|finale", k) else "tempo"] = f
            continue
        e["offen"].append(s.strip())
    return e


def aendere(a):
    from . import material, plan as pl, regel
    from .projekt import Projekt
    p = Projekt(a.ordner)
    plan = p.plan_laden(a.version)
    e = deute_aenderung(" ".join(a.wunsch))
    e["weg"] += _nummern(a.weg)
    e["tausche"] += [(int(n), t) for n, t in a.tausche or []]
    e["tempo"] = a.tempo or e["tempo"]
    if a.titel is not None:
        e["titel"] = a.titel
    if e["offen"]:
        print("Nicht verstanden und deshalb NICHT geändert: " + " | ".join(e["offen"]))
    if not (e["weg"] or e["tausche"] or e["tempo"] or e["anfang_tempo"] or e["ende_tempo"] or e["titel"] is not None or a.neu):
        raise MonkFehler("Keine Änderung erkannt. Beispiele: \"Szene 7 raus\", \"statt Szene 3 die Drehbank\", \"Anfang ruhiger\", \"insgesamt schneller\", \"Titel \"Neu\"\"")
    augen = _augen(a.ohne_bildmodell)
    clips, _ = material.einlesen(p, augen, melde)
    r, m = regel.lade(), _musikdaten(p, plan)
    plan["hinweise"] = []
    if e["titel"] is not None:
        plan["auftrag"]["titel"] = e["titel"] or None
    if e["tempo"] or e["anfang_tempo"] or e["ende_tempo"] or a.neu:
        if e["weg"] or e["tausche"]:
            raise MonkFehler("Ein neues Tempo verschiebt die Szenennummern. Bitte erst das Tempo ändern, dann einzelne Szenen.")
        if e["tempo"]:
            plan["auftrag"]["tempo"] = round(max(.3, min(2.5, plan["auftrag"]["tempo"] * e["tempo"])), 3)
            for s in ("ruhig", "mittel", "laut"):
                regel.beleg(r, "tempowunsch", s, 1 / e["tempo"])
        for f in ("anfang", "ende"):
            plan["auftrag"]["tempo_" + f] = round(max(.3, min(2.5, plan["auftrag"].get("tempo_" + f, 1) * (e[f + "_tempo"] or 1))), 3)
        plan["plaetze"] = []
        pl.fuelle(plan, clips, m, plan["auftrag"], augen, r)
        regel.speichere(r)
    if e["weg"]:
        pl.tausche(plan, e["weg"], clips, m, augen, regel=r)
    for n, t in e["tausche"]:
        pl.tausche(plan, [n], clips, m, augen, suche=t, regel=r)
    return _fertig(p, clips, plan, a.vorschau)


def blick(a):
    from . import material
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), _augen(a.ohne_bildmodell)
    plan = p.plan_laden(a.version)
    if not (p.eigen / "boegen" / f"schnitt_v{plan['version']:03}.jpg").exists():
        raise MonkFehler("Diese Fassung wurde noch nicht gerendert.")
    clips, _ = material.einlesen(p, augen, melde)
    return _urteil(p, clips, plan, augen, a.vorschau) or 0


def zeig(a):
    from . import material, pruefen
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), _augen(a.ohne_bildmodell)
    clips, probleme = material.einlesen(p, augen, melde)
    tags = material.etiketten(clips, augen)
    material.speichere_uebersicht(p, clips, tags)
    for c in clips:
        print(f"{c.name}: {c.info['dauer']:.0f} s, {len(c.szenen)} Szene(n), {c.info['breite']}x{c.info['hoehe']}, "
              f"{'mit' if c.info['ton'] else 'ohne'} Ton. Zu sehen: {', '.join(tags[c.name]) or 'unbekannt'}")
    print("Musik: " + (", ".join(f.name for f in p.musik()) or "keine"))
    for x in probleme:
        print("Hinweis: " + x)
    for b in pruefen.material_bogen(p, clips):
        print(f"Kontaktbogen: {b}")
    return 0


def suche(a):
    from . import material, plan as pl, sehen
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), _augen(a.ohne_bildmodell)
    clips, _ = material.einlesen(p, augen, melde)
    aw = pl.Auswahl(clips, augen)
    text = " ".join(a.text)
    for t in aw.suche(text, a.anzahl):
        print(f"{t['datei']} ab {t['ab_s']} s  (Treffer {t['treffer']:.3f})")
    if aw.sicherheit(text) < sehen.SCHWELLE:
        print("Unsicher: vermutlich ist das nicht im Material.")
    return 0


def render(a):
    from . import material
    from .projekt import Projekt
    p = Projekt(a.ordner)
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8")) if a.plan else p.plan_laden(a.version)
    clips, _ = material.einlesen(p, None, melde)
    return _fertig(p, clips, plan, a.vorschau)


def lerne(a):
    from . import regel, timeline
    from .projekt import Projekt
    p = Projekt(a.ordner)
    plan = p.plan_laden(a.version)
    r = regel.lade()
    n = regel.aus_timeline(r, plan, timeline.laengen(a.timeline, plan["fps"]))
    regel.speichere(r)
    print(f"{n} Szenen verglichen und als Belege gemerkt.")
    return zeige_regel(argparse.Namespace(ja=False, vergiss=False))


def zeige_regel(a):
    from . import regel
    r = regel.lade()
    if a.vergiss:
        regel.speichere(regel.LEER)
        print("Regel und Belege gelöscht.")
        return 0
    if a.ja:
        v = regel.annehmen(r)
        regel.speichere(r)
        print("\n".join("Gilt ab jetzt: " + x["text"] for x in v) or "Es gab keinen Vorschlag zum Annehmen.")
        return 0
    print(f"Regeldatei: {regel.pfad()}\nLänge der Szenen je Musikstufe: {r['tempo']}\nBelege gesammelt: {len(r['belege'])}")
    v = regel.vorschlaege(r)
    print("\n".join("Vorschlag: " + x["text"] for x in v) + "\nAnnehmen mit: monk regel --ja" if v else "Noch kein eindeutiges Muster.")
    return 0


def doktor(a):
    import subprocess
    from .ff import filter_da
    from .sehen import Augen
    gut = True

    def z(was, ok, wert="", muss=True):
        nonlocal gut
        gut &= ok or not muss
        print(f"  {'ok    ' if ok else 'FEHLT ' if muss else 'fehlt '} {was}{': ' + wert if wert else ''}")
    print(f"autovideoMONK {__version__}, Python {sys.version.split()[0]}")
    ff = shutil.which("ffmpeg") and shutil.which("ffprobe")
    z("ffmpeg und ffprobe", bool(ff), "" if ff else "sudo apt install ffmpeg")
    if ff:
        enc = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        z("H.264-Kodierer (libx264)", "libx264" in enc)
        z("Titel (ass)", filter_da("ass"))
        z("HDR-Handyvideos (zscale)", filter_da("zscale"), "HDR-Farben wirken sonst blass", muss=False)
    for m in ("numpy", "cv2", "librosa", "scenedetect", "onnxruntime", "sentencepiece", "opentimelineio", "PIL"):
        try:
            __import__(m)
            z(m, True)
        except Exception as f:
            z(m, False, type(f).__name__)
    z("Bildmodell", Augen.vorhanden(), "" if Augen.vorhanden() else "wird beim ersten Lauf geladen (750 MB)", muss=False)
    u = os.environ.get("MONK_LLM_URL")
    z("Sprachmodell für Aufträge", bool(u), u or "nicht gesetzt, eingebaute Regeln werden genutzt", muss=False)
    return 0 if gut else 1


def main(argv=None):
    h = argparse.ArgumentParser(prog="monk", description="Ordner mit Videos und Musik + ein Satz = fertiges Video.")
    h.add_argument("--version", action="version", version=__version__)
    u = h.add_subparsers(dest="befehl", required=True)

    def neu(name, f, hilfe):
        x = u.add_parser(name, help=hilfe, description=hilfe)
        x.set_defaults(f=f)
        return x
    ohne = lambda x: x.add_argument("--ohne-bildmodell", action="store_true", help="nur Dateinamen, Schärfe und Bewegung nutzen")
    x = neu("mach", mach, "Aus Ordner und Auftrag ein fertiges Video machen")
    x.add_argument("ordner")
    x.add_argument("auftrag", nargs="*", help="Auftrag in normaler Sprache, sonst aus auftrag.txt im Ordner")
    x.add_argument("--dauer", type=float, help="Länge in Sekunden")
    x.add_argument("--format", choices=["16:9", "9:16", "1:1"])
    x.add_argument("--tempo", type=float, help="1 = normal, 2 = doppelt so schnell geschnitten")
    x.add_argument("--anfang", action="append", metavar="BILD", help="was am Anfang zu sehen sein soll (mehrfach möglich)")
    x.add_argument("--mitte", action="append", metavar="BILD")
    x.add_argument("--ende", action="append", metavar="BILD")
    x.add_argument("--titel")
    x.add_argument("--musik", help="Teil des Dateinamens")
    x.add_argument("--musik-ab", type=float, metavar="SEKUNDE", help="Startstelle im Song")
    x.add_argument("--vorschau", action="store_true", help="klein und schnell")
    x.add_argument("--nur-plan", action="store_true")
    x.add_argument("--zweiter-blick", action="store_true", help="Bildmodell über MONK_LLM_URL prüft den Schnitt (Standbilder verlassen den Rechner)")
    ohne(x)
    x = neu("aendere", aendere, "Letzten Schnitt ändern")
    x.add_argument("ordner")
    x.add_argument("wunsch", nargs="*", help='z. B. "Szene 7 raus, statt Szene 3 die Drehbank"')
    x.add_argument("--weg", action="append", metavar="NR", help="Szene durch eine andere Stelle ersetzen")
    x.add_argument("--tausche", action="append", nargs=2, metavar=("NR", "BILD"))
    x.add_argument("--tempo", type=float, help="Faktor, z. B. 1.3 = schneller")
    x.add_argument("--titel")
    x.add_argument("--neu", action="store_true", help="alles neu auswählen")
    x.add_argument("--version", type=int, help="von dieser Planversion ausgehen")
    x.add_argument("--vorschau", action="store_true")
    ohne(x)
    x = neu("blick", blick, "Letzten Schnitt vom Bildmodell über MONK_LLM_URL prüfen und verbessern lassen (Standbilder verlassen den Rechner)")
    x.add_argument("ordner")
    x.add_argument("--version", type=int)
    x.add_argument("--vorschau", action="store_true")
    ohne(x)
    x = neu("zeig", zeig, "Material beschreiben und Kontaktbogen anlegen")
    x.add_argument("ordner")
    ohne(x)
    x = neu("suche", suche, "Stelle im Material suchen")
    x.add_argument("ordner")
    x.add_argument("text", nargs="+")
    x.add_argument("--anzahl", type=int, default=8)
    ohne(x)
    x = neu("render", render, "Plan (auch von Hand bearbeitet) rendern")
    x.add_argument("ordner")
    x.add_argument("--plan", help="Pfad zu einer Plandatei")
    x.add_argument("--version", type=int)
    x.add_argument("--vorschau", action="store_true")
    x = neu("lerne", lerne, "Im Schnittprogramm korrigierte Timeline auswerten")
    x.add_argument("ordner")
    x.add_argument("timeline", help=".otio oder .xml")
    x.add_argument("--version", type=int, help="Planversion, von der die Korrektur ausging")
    x = neu("regel", zeige_regel, "Gelernte Handschrift zeigen oder annehmen")
    x.add_argument("--ja", action="store_true", help="Vorschläge annehmen")
    x.add_argument("--vergiss", action="store_true", help="alles Gelernte löschen")
    neu("doktor", doktor, "Installation prüfen")
    a = h.parse_args(argv)
    from .auftrag import lade_einstellungen
    lade_einstellungen()
    try:
        return a.f(a)
    except MonkFehler as f:
        print(f"Fehler: {f}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
