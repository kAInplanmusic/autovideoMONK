"""monk: Kommandozeile."""
import argparse
import json
import os
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

from . import MonkFehler, __version__, aktuell, aufraeumen, drehbuch, erlaubnis, grund, kameras, ki, lexikon, mcp, personen, rede, regisseur, sichten, tagebuch, varianten, vorbilder, wortlaut
from .bau import aendere, bildmodell_von, fertig_rechnen, keine_szene, mach, melde, zweiter_blick
from .formate import MASSE, RATEN, waehle, waehle_rate


def bewerte(a):
    """a.vorschlaege, falls da: Liste, in die Regelvorschläge kommen. Dann fragt das Gespräch selbst danach."""
    from . import gedaechtnis as gd
    from .projekt import Projekt
    p = Projekt(a.ordner)
    worte = list(a.urteil)
    note = None
    if worte and re.fullmatch(r"[1-5](?:/5)?", worte[0]):
        note = int(worte.pop(0)[0])
    elif worte and re.fullmatch(r"\d+(?:/\d+)?", worte[0]):
        raise MonkFehler("Die Note geht von 1 (schlecht) bis 5 (super).")
    plan = p.plan_laden(a.version)
    with gd.offen() as g:
        noten = gd.bewerte(g, p.wurzel, plan, note, " ".join(worte))
    tagebuch.halte_fest("note", p.wurzel, plan["version"], " ".join(filter(None, [f"Note {note}." if note else "", " ".join(worte)])))
    print(f"Gemerkt für: {gd.k_text(plan['erfahrung']['kontext'])}")
    for d, n in noten.items():
        w = plan["erfahrung"]["wahl"].get(d)
        if w:
            print(f"  {gd.NAME[d]} \"{w}\": Note {n:.0f}")
    if not noten:
        print("  Als Gesamtnote abgelegt, keinem einzelnen Bereich gutgeschrieben.\n  Nenne gern, was gut oder schlecht war: Tempo, Anfang, Übergänge, Farben, Spannung.")
    eintrag = max((b for b in g["belege"] if b["quelle"] == "note"), key=lambda b: g["belege"].index(b))
    for x in gd.vorschlaege(g):
        if eintrag["nr"] in x["aus"] and hasattr(a, "vorschlaege"):
            a.vorschlaege.append(x)
        elif eintrag["nr"] in x["aus"]:
            print(f"Vorschlag: {x['text']} Annehmen: monk gedaechtnis --annehmen {x['nr']}")
    return 0


def vorbild(a):
    from . import gedaechtnis as gd
    video = Path(a.video).expanduser()
    if video.is_dir():
        n, m, fehler = vorbilder.lerne(video, melde)
        neu = f"Neu gelernt: {n} {'Video' if n == 1 else 'Videos'}" + (f", {m} {'Link' if m == 1 else 'Links'} mit Notiz" if m else "") + "."
        print("\n".join(["  Hinweis: " + x for x in fehler] + [neu if n or m else "Nichts Neues in den Vorbildern."] + vorbilder.bericht(gd.lade())))
        return 0
    gd.lade()                                  # kaputtes Gedächtnis vor dem langen Messen melden
    f = vorbilder.fokus(" ".join(a.grund))
    v = vorbilder.vermesse(video, f, melde)
    with gd.offen() as g:
        v, k = gd.vorbild(g, video, f["text"] if f["weg"] else " ".join(a.grund), a.art, a.schlecht, melde, v, f)
    print(f"Vermessen: {v['dauer']} s, {v['schnitte']} Schnitte, im Mittel {v['laenge_im_mittel']} s je Einstellung"
          + (f", {v['auf_dem_schlag']:.0%} der Schnitte auf dem Schlag" if v["auf_dem_schlag"] is not None else ""))
    print(f"Farben: Sättigung {v['saettigung']}, Kontrast {v['kontrast']}, Wärme {v['waerme']}")
    print("Eingeordnet als: " + ", ".join(f"{gd.NAME[d]} {o}" for d, o in v["wahl"].items()) + f"\nGemerkt für: {gd.k_text(k)}. Das Video selbst wird nicht gespeichert.")
    return 0


def merke(a):
    from . import gedaechtnis as gd
    with gd.offen() as g:
        n = gd.merke(g, " ".join(a.text), a.art)
    tagebuch.halte_fest("merksatz", "", None, " ".join(a.text))
    print(f"Gemerkt als Nr. {n}.")
    if eigen := lexikon.aus_merksatz(" ".join(a.text)):
        lexikon.merke(*eigen)
        print(f"Bei „{eigen[0]}“ suche ich ab jetzt nach „{eigen[1]}“.")
    return 0


def gedaechtnis(a):
    from . import gedaechtnis as gd
    if a.sichern:
        print(f"Gesichert: {tagebuch.sichere(a.sichern)}\nDarin sind Gedächtnis, Tagebuch mit allen Schnittplänen und Regeln, aber keine Videos und keine Schlüssel.")
        return 0
    if a.holen:
        da, davor = tagebuch.hole(a.holen)
        print(f"Zurückgeholt: {', '.join(da)}." + (f"\nDer Stand von eben liegt hier: {davor}" if davor else ""))
        return 0
    with gd.offen() as g:
        if a.vergiss is not None:
            vorher = len(g["notizen"])
            g["notizen"] = [n for n in g["notizen"] if n["nr"] != a.vergiss]
            if len(g["notizen"]) == vorher:
                raise MonkFehler(f"Merksatz Nr. {a.vergiss} gibt es nicht.")
        if a.loesche is not None:
            gd.loesche(g, a.loesche)
        if a.annehmen is not None:
            r = gd.annehmen(g, a.annehmen)
            print(f"Gilt ab jetzt als Regel Nr. {r['nr']}.")
        if a.vergiss_regel is not None:
            vorher = len(g["regeln"])
            g["regeln"] = [r for r in g["regeln"] if r["nr"] != a.vergiss_regel]
            if len(g["regeln"]) == vorher:
                raise MonkFehler(f"Regel Nr. {a.vergiss_regel} gibt es nicht.")
    print(gd.als_text(g), end="")
    return 0


def saetze(a):
    from . import auftrag
    liste = auftrag.unverstanden()
    if a.loeschen:
        auftrag.vergiss_unverstanden()
        print(f"{len(liste)} Sätze gelöscht." if liste else "Die Liste ist schon leer.")
        return 0
    print("\n".join(liste) or "Bisher habe ich alles verstanden.")
    if liste:
        print("\nDie Liste liegt nur auf diesem Rechner. Leeren: monk saetze --loeschen")
    return 0


def blick(a):
    from . import material
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), bildmodell_von(a)
    plan = p.plan_laden(a.version)
    if not (p.eigen / "boegen" / f"schnitt_v{plan['version']:03}.jpg").exists():
        raise MonkFehler("Diese Fassung wurde noch nicht gerendert.")
    clips, _ = material.einlesen(p, augen, melde)
    return zweiter_blick(p, clips, plan, augen, a.vorschau) or 0


def _lies_material(a, p, augen):
    """Alles einlesen. Arbeitet gerade ein anderer Lauf, dann nur, was schon gesichtet ist."""
    from . import material
    if not getattr(a, "nebenher", False):
        return material.einlesen(p, augen, melde)
    melde("monk arbeitet in diesem Ordner gerade. Ich zeige, was schon gesichtet ist.")
    try:
        return material.einlesen(p, augen, melde, nur_gesichtet=True)
    except MonkFehler:
        raise MonkFehler("monk arbeitet in diesem Ordner gerade und hat noch nichts fertig gesichtet. Bitte gleich noch einmal versuchen.")


def zeig(a):
    from . import bibliothek as bib, material, pruefen
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), bildmodell_von(a)
    clips, probleme = _lies_material(a, p, augen)
    tags = material.etiketten(clips, augen)
    if not getattr(a, "nebenher", False):
        material.speichere_uebersicht(p, clips, tags)
    for c in clips:
        print(f"{c.name}: {c.info['dauer']:.0f} s, {len(c.szenen)} Szene(n), {c.info['breite']}x{c.info['hoehe']}, "
              f"{c.info['fps']:.3g} Bilder/s{' (als Zeitlupe gefilmt)' if material.als_zeitlupe(c.info) else ''}, "
              f"{'mit' if c.info['ton'] else 'ohne'} Ton, {bib.beschreibe(c).replace(', mit Ton', '')}. Zu sehen: {', '.join(tags[c.name]) or 'unbekannt'}")
    print("Musik: " + (", ".join(f.name for f in p.musik()) or "keine"))
    for x in probleme:
        print("Hinweis: " + x)
    for b in [] if getattr(a, "nebenher", False) else pruefen.material_bogen(p, clips):
        print(f"Kontaktbogen: {b}")
    return 0


def _uhr(s):
    return f"{int(s) // 60}:{int(s) % 60:02}"


def _treffer(a, text, augen, clips, vorn=""):
    from . import bibliothek as bib
    liste, nur, ohne, inhalt, sicher = bib.suche(clips, augen, text, a.anzahl)
    for t in liste:
        print(f"{vorn}{t['datei']} ab {t['ab_s']} s  " + (f"(Treffer {t['treffer']:.3f})  " if inhalt else "") + f"[{_uhr(t['ab_s'])}] {t['was']}")
    return liste, nur, ohne, inhalt, sicher


def suche(a):
    from . import bibliothek as bib
    from .projekt import Projekt
    text = " ".join(a.text)
    if not re.search(r"\w", text):
        raise MonkFehler("Was soll ich suchen? Zum Beispiel: monk suche ORDNER \"rote Autos vom Samstag\"")
    p, augen = Projekt(a.ordner), bildmodell_von(a)
    clips = _lies_material(a, p, augen)[0]
    if a.alle:
        return _suche_ueberall(a, text, augen)
    liste, nur, ohne, inhalt, sicher = _treffer(a, text, augen, clips)
    if nur or ohne:
        print("Gesucht: " + ", ".join(x for x in (inhalt, bib.satz(nur, ohne)) if x))
        for x in bib.begruende(clips, nur, ohne):
            print("Hinweis: " + x)
    if not liste:
        print("Nichts gefunden.")
    elif not sicher:
        print("Unsicher: vermutlich ist das nicht im Material.")
    return 0


def _suche_ueberall(a, text, augen):
    from . import bibliothek as bib, material
    from .projekt import Projekt
    n = 0
    for o in bib.projekte():
        if not o.is_dir():
            print(f"Nicht erreichbar: {o}")
            continue
        try:
            clips, _ = material.einlesen(Projekt(o), augen, lambda *x: None, nur_gesichtet=True)
        except (MonkFehler, OSError):       # etwa ein schreibgeschützter Stick: die anderen Projekte zählen trotzdem
            continue
        liste, *_, sicher = _treffer(a, text, augen, clips, f"{o}: ") if clips else ([], False)
        n += len(liste)
        if liste and not sicher:
            print(f"  Unsicher: vermutlich ist das nicht in {o.name}.")
    print(f"{n} Treffer in {len(bib.projekte())} Projekten." if n else "Nirgends gefunden.")
    return 0


def bibliothek(a):
    from . import bibliothek as bib
    alle = bib.projekte()
    if not alle:
        raise MonkFehler("Ich kenne noch kein Projekt. Erst: monk zeig ORDNER")
    if a.vergiss:
        n = bib.vergiss_projekt(Path(a.vergiss).expanduser().resolve())
        print(f"{n} Projekt aus der Liste genommen, der Ordner bleibt, wie er ist.")
        return 0
    if a.text:
        return _suche_ueberall(a, " ".join(a.text), bildmodell_von(a))
    for o in alle:
        try:
            m = json.loads((o / "autovideomonk" / "material.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            m = []
        zeiten, orte = sorted(x["aufgenommen"][:10] for x in m if x.get("aufgenommen") and x.get("zeit_aus") != "Dateidatum"), sorted({x["ort"] for x in m if x.get("ort")})
        print(
            f"{o}: "
            + (
                "nicht erreichbar"
                if not o.is_dir()
                else ", ".join(
                    x
                    for x in (
                        f"{len(m)} Clips",
                        f"{sum(x['dauer_s'] for x in m) / 60:.0f} min",
                        " bis ".join(dict.fromkeys((zeiten[0], zeiten[-1]))) if zeiten else "",
                        ", ".join(orte[:4]),
                    )
                    if x
                )
            )
        )
    print("Überall suchen: monk bibliothek --alle \"rote Autos vom Samstag\"")
    return 0


def render(a):
    from . import material
    from .projekt import Projekt, lies_json, pruefe_plan
    p = Projekt(a.ordner)
    plan = pruefe_plan(lies_json(a.plan, "Plandatei"), f"Die Plandatei {a.plan}") if a.plan else p.plan_laden(a.version)
    plan.pop("umbau", None)
    clips, _ = material.einlesen(p, None, melde, fotos=isinstance(plan.get("auftrag"), dict) and plan["auftrag"].get("fotos") or None)
    if a.aufloesung and isinstance(plan.get("auftrag"), dict):
        plan["auftrag"]["aufloesung"] = a.aufloesung
    war = plan["version"] if not a.plan else None
    r = fertig_rechnen(p, clips, plan, a.vorschau, a.ziel, not a.ohne_nummern, war)
    if not a.vorschau:
        varianten.gewaehlt(p, plan, genannt=a.version is not None or bool(a.plan), war=war)
    return r


def looks(a):
    from . import looks as lo
    from .projekt import Projekt
    p = Projekt(a.ordner)
    plan = p.plan_laden(a.version) if p.plaene() or a.version else None
    if a.lut:
        from . import farbe
        datei, weg = farbe.tabelle_von(p, a.lut)
        print(f"Farbtabelle: {datei}")
        if weg:
            print("Nur die Farben passen hinein, nicht Korn, Schärfe, Glühen oder dunkle Ränder.")
        print(f"In monk: monk aendere ORDNER --lut {datei.name}. Kdenlive und andere Schnittprogramme lesen sie auch.")
        return
    if a.szene and plan is None:
        raise MonkFehler("Es gibt noch keine Fassung, also auch keine Szenen. Ohne Nummer nehme ich ein Bild aus deinem Material.")
    print(f"Alle Looks auf einem Bild: {lo.uebersicht(p, plan, a.szene)}")
    print(f"Gefällt dir einer, zum Beispiel: monk aendere ORDNER \"{lo.satz('super8')}\" --vorschau")


def warum(a):
    from . import warum as w
    from .projekt import Projekt
    plan = Projekt(a.ordner).plan_laden(a.version)
    text = " ".join(a.szene)
    fragen = [[int(x) for x in a.szene]] if a.szene and all(x.isdigit() for x in a.szene) else w.trenne(f"Warum {text}")[0] if text else ["alle"]
    if not fragen:
        raise MonkFehler(f"„{text}“ verstehe ich hier nicht. Nenn mir die Nummer, zum Beispiel: monk warum ORDNER 5")
    print("\n".join(w.antworte(plan, fragen)))


def _video(p, plan):
    alle = p.fertige(plan["version"])
    if not alle:
        raise MonkFehler("Von dieser Fassung gibt es noch kein Video.")
    return alle[-1]


def messbild(a):
    from . import handwerk
    from .projekt import Projekt
    p = Projekt(a.ordner)
    plan = p.plan_laden(a.version)
    z = a.zeit
    if a.szene:
        s = plan["plaetze"][a.szene - 1] if 1 <= a.szene <= len(plan["plaetze"]) else keine_szene(a.szene, plan)
        z = (s["von"] + s["bis"]) / 2 / plan["fps"]
    ziel = p.pfad("boegen", f"messbild_v{plan['version']:03}_{z:.1f}s.png")
    print(f"Messbild: {handwerk.messbild(_video(p, plan), z, ziel)}")
    return 0


def sichern(a):
    from . import handwerk
    n, liste = handwerk.sichere(a.quelle, a.ziel, melde)
    print(f"{n} Dateien kopiert und geprüft.\nPrüfsummen: {liste}\nSpäter nachprüfen: cd \"{liste.parent}\" && sha256sum -c pruefsummen.sha256")
    return 0


def archiv(a):
    from . import handwerk
    from .projekt import Projekt
    p = Projekt(a.ordner)
    n, liste = handwerk.archiviere(p, p.plan_laden(a.version), a.ziel, melde)
    print(f"{n} Dateien archiviert und geprüft.\nPrüfsummen: {liste}")
    return 0


def shotlist(a):
    from . import auftrag, handwerk, material
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), bildmodell_von(a)
    clips, _ = material.einlesen(p, augen, melde)
    au, _ = auftrag.verstehe(" ".join(a.auftrag), material.etiketten(clips, augen), [], melde)
    if not au["szenen"]:
        raise MonkFehler("Im Auftrag stehen keine Bildwünsche. Beispiel: \"am Anfang die Werkstatt, dann Funken, am Ende das Ergebnis\"")
    ziel = p.pfad("shotlist.csv")
    for z in handwerk.shotlist(p, clips, au, augen, ziel):
        print(f"  {z['status']:10} {z['bild']}" + (f"  ({z['beste_stelle']})" if z["beste_stelle"] else ""))
    print(f"Shotlist: {ziel}")
    return 0


def katalog(a):
    from . import katalog as kat
    treffer = kat.suche(" ".join(a.begriff))
    if not treffer:
        raise MonkFehler("Dazu steht nichts im Katalog.")
    gruppe = None
    for e in treffer:
        if e["gruppe"] != gruppe:
            gruppe = e["gruppe"]
            print(f"\n{gruppe}")
        print(f"  [{e['art']}] {e['name']}: {e['text']}")
    return 0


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
    if regel.gilt(r):
        print("Beim Tempo geht das vor deinen Noten. Was im Auftrag steht, geht immer vor. Abschalten: monk regel --vergiss")
    return 0


def doktor(a):
    from . import gestaltung as gs
    from .ff import fassung as ff_fassung, filter_da, hardware, lauf
    from .sehen import Augen
    gut = True

    def z(was, ok, wert="", muss=True):
        nonlocal gut
        gut &= ok or not muss
        print(f"  {gs.OK if ok else gs.FEHLER if muss else gs.FEHLT:7} {was}{': ' + wert if wert else ''}")
    print(f"autovideoMONK {__version__}, Python {sys.version.split()[0]}")
    if sys.platform != "linux":
        z("Betriebssystem", False, "monk ist nur für Linux gemacht und geprüft", muss=False)
    ff = shutil.which("ffmpeg") and shutil.which("ffprobe")
    z("ffmpeg und ffprobe", bool(ff), "" if ff else "sudo apt install ffmpeg")
    if ff:
        v = re.search(r"\d+(?:\.\d+)+", ff_fassung() or "")
        alt = v and tuple(map(int, v[0].split(".")[:2])) < (4, 4)
        z("Version von FFmpeg", not alt, (v[0] if v else "unbekannt, vermutlich eigener Bau") + (", nötig ist mindestens 4.4" if alt else ""))
        enc = lauf(["ffmpeg", "-hide_banner", "-encoders"], text=True).stdout
        z("H.264-Kodierer (libx264)", "libx264" in enc)
        chip = hardware()
        z("Grafikchip rechnet mit", bool(chip), chip["art"] if chip else "keiner gefunden, der Prozessor macht es allein", muss=False)
        z("HDR-Handyvideos (zscale)", filter_da("zscale"), "" if filter_da("zscale") else "HDR-Farben wirken sonst blass", muss=False)
    for m in ("numpy", "cv2", "librosa", "scenedetect", "onnxruntime", "sentencepiece", "opentimelineio", "PIL"):
        try:
            __import__(m)
            z(m, True)
        except Exception as f:
            z(m, False, type(f).__name__)
    s = gs.schriften()
    z("Schrift für Titel", bool(s), s[0] if s else "eingebauter Notbehelf. Besser: sudo apt install fonts-dejavu-core", muss=False)
    from . import sprache
    klein = "mit dem kleinen Modell. Weniger Hörfehler: monk mitschreiben ORDNER --genau" if sprache.welches()[0] == "klein" else ""
    z("Mitschreiben auf diesem Rechner", sprache.da(), klein if sprache.da() else "für Sprechvideos und Untertitel, freiwillig: bash install.sh --sprache", muss=False)
    if ff:
        z("Beruhigen (vidstab)", filter_da("vidstabdetect"), "" if filter_da("vidstabdetect") else "„Wackler raus“ geht mit diesem FFmpeg nicht", muss=False)
    if n := aktuell.letzter():
        z("Zuletzt nach Neuem geschaut", n["ok"], f"{n['wann']}, {n['text']}", muss=False)
    if (n := sichten.letzter()) and n.get("haupt"):
        z("Sieht neues Material von selbst an", all(Path(h).is_dir() for h in n["haupt"]), f"{n['zeiten']} Uhr, zuletzt {n['wann']}. Mehr: monk sichten --stand", muss=False)
    z("Bildmodell", Augen.vorhanden(), "" if Augen.vorhanden() else "wird beim ersten Lauf geladen (750 MB)", muss=False)
    frei = shutil.disk_usage(Path.cwd()).free / 1e9
    z("Freier Platz hier", frei >= 10, f"{frei:.0f} GB" + ("" if frei >= 10 else ". Für 4K und viele Clips ist das knapp, monk aufraeumen ORDNER schafft Platz"), muss=False)
    from . import router
    u = os.environ.get("MONK_LLM_URL")
    if u:
        try:
            n = len(router.modelle())
            z("Sprachmodell für Aufträge", n > 0, f"{u}, {n} Modelle bereit" if n else f"{u} antwortet, hat aber gerade kein Modell bereit", muss=False)
        except (MonkFehler, OSError, ValueError, AttributeError) as f:
            z("Sprachmodell für Aufträge", False, f"{u} antwortet nicht, eingebaute Regeln werden genutzt. {f}", muss=False)
    for k, name in router.quellen():
        if k != "router":
            try:
                z(f"Sprachmodell {name}", True, router._auswahl(k, False)[0], muss=False)
            except router.RouterFehler as f:
                z(f"Sprachmodell {name}", False, str(f), muss=False)
    if not router.da():
        z("Sprachmodell für Aufträge", False, "nicht gesetzt, eingebaute Regeln werden genutzt", muss=False)
    from .projekt import einstellungsdatei
    e = einstellungsdatei()
    if e.is_file() and e.stat().st_mode & 0o077:        # darin kann ein Schlüssel stehen
        try:
            e.chmod(0o600)
        except OSError:
            pass
        if e.stat().st_mode & 0o077:
            print(f"  {gs.HINWEIS:7} Andere Nutzer können {e} lesen. Darin kann ein Schlüssel stehen.")
        else:
            print(f"  {gs.HINWEIS:7} {e} war für andere lesbar, jetzt nur noch für dich.")
    return 0 if gut else 1



def auto_schneiden(a):
    """Optional: Stille mit Auto-Editor entfernen, falls verfügbar."""
    from . import autoeditor
    from pathlib import Path
    ein = Path(a.eingabe)
    aus = Path(a.ausgabe or (ein.stem + "_geschnitten.mp4"))
    if not autoeditor.verfuegbar():
        print("Auto-Editor ist nicht installiert. Überspringe.")
        return
    ok = autoeditor.schneide(ein, aus, rand=getattr(a, "rand", "0.4sec"))
    print("Fertig:" if ok else "Fehlgeschlagen:", aus if ok else "")

def start(a):
    from .gespraech import Gespraech
    return Gespraech(a.projekt, a.ohne_bildmodell, a.gefuehrt).starte()


def app(a):
    """Die eine Oberfläche. CLI und App nutzen dieselben Module (Auftrag, Plan, Personen, Effekte, Suche)."""
    from . import app as oberflaeche
    return oberflaeche.starte(a)

def wirkung(a):
    """Analyse des letzten Plans mit dem Wirkungslabor-Adapter (fest im Workflow)."""
    from pathlib import Path
    try:
        from wirkungslabor.adapters import MonkPlanAdapter
    except ImportError:
        print("Wirkungslabor ist nicht verfügbar. Es liegt im Ordner wirkungslabor/.")
        return 1
    # Look for the newest plan in the current or given project
    ort = Path(a.wert or ".").expanduser()
    plaene = sorted((ort / ".monk" / "plaene").glob("plan_v*.json") if (ort / ".monk").exists() else [])
    if not plaene:
        # fallback: look for any plan json
        plaene = sorted(ort.rglob("plan_v*.json"))
    if not plaene:
        print(f"Kein Schnittplan in {ort} gefunden. Zuerst einen Plan erstellen.")
        return 1
    plan_pfad = plaene[-1]
    bericht = plan_pfad.parent.parent / "berichte" / plan_pfad.name.replace("plan", "bericht")
    try:
        plan = MonkPlanAdapter.lese_plan(plan_pfad)
        merkmale = MonkPlanAdapter.artefakt_merkmale(plan)
        print(f"Analyse für {plan_pfad.name}:")
        for k, v in merkmale.items():
            print(f"  {k}: {v}")
        if bericht.exists():
            print(f"  Prüfbericht: {bericht.name}")
    except Exception as e:
        print(f"Analyse fehlgeschlagen: {e}")
        return 1
    return 0


def _hoehe(t):
    w = {"4k": 2160, "2160": 2160, "2160p": 2160, "uhd": 2160, "1080": 1080, "1080p": 1080, "hd": 1080, "fullhd": 1080}.get(t.lower())
    if w is None:
        raise argparse.ArgumentTypeError(f"{t} geht nicht, möglich sind 4k und 1080")
    return w


def _geprueft(f):
    def pruefe(t):
        try:
            return f(t)
        except ValueError as x:
            raise argparse.ArgumentTypeError(str(x))
    return pruefe


_format, _rate = _geprueft(waehle), _geprueft(waehle_rate)


def parser():
    h = argparse.ArgumentParser(prog="monk", description="Ordner mit Videos und Musik + ein Satz = fertiges Video.")
    h.add_argument("--version", action="version", version=__version__)
    u = h.add_subparsers(dest="befehl")

    def neu(name, f, hilfe):
        x = u.add_parser(name, help=hilfe, description=hilfe)
        x.set_defaults(f=f)
        return x
    ki.melde_an(neu, None)

    def look(x):
        x.add_argument("--look", "--stil", dest="stil", metavar="NAME", help="z. B. cinematic, vhs, doku (alle: monk katalog Stil)")
        x.add_argument("--regie", metavar="NAME", help="Schnitt-Handschrift, z. B. tarkowski, godard (alle: monk katalog Handschrift)")
        x.add_argument("--filter", action="append", metavar="NAME[:STÄRKE]", help="Stärke 0 bis 1, mehrfach möglich; \"aus\" entfernt alle")
        x.add_argument("--lut", metavar="DATEI", help=".cube-Datei im Projektordner")
        x.add_argument("--logo", metavar="DATEI", help="Bild im Projektordner, liegt über dem ganzen Video. \"aus\" nimmt es weg")
        x.add_argument("--schrift", metavar="DATEI", help="Schriftdatei (.ttf, .otf) im Projektordner für Titel und Abspann. \"aus\" für die übliche")
        x.add_argument("--angleichen", action="store_true", help="Helligkeit und Farbstich der Szenen angleichen")
    def bildform(x):
        x.add_argument("--format", type=_format, metavar="|".join(MASSE))
        x.add_argument("--fps", type=_rate, metavar="|".join(map(str, RATEN)), help="Bilder je Sekunde, ohne Angabe passend zum Material")
    ohne = lambda x: x.add_argument("--ohne-bildmodell", action="store_true", help="nur Dateinamen, Schärfe und Bewegung nutzen")
    x = neu("start", start, "Im Gespräch ein Video machen: monk fragt nach und verbessert mit dir")
    x.add_argument("projekt", nargs="?", metavar="ordner")
    x.add_argument("--gefuehrt", action="store_true", help="feste Fragen, auch wenn ein Sprachmodell eingerichtet ist")
    ohne(x)
    x = neu("mach", mach, "Aus Ordner und Auftrag ein fertiges Video machen")
    x.add_argument("ordner")
    x.add_argument("auftrag", nargs="*", help="Auftrag in normaler Sprache, sonst aus auftrag.txt im Ordner")
    x.add_argument("--dauer", type=float, help="Länge in Sekunden")
    bildform(x)
    x.add_argument("--tempo", type=float, help="1 = normal, 2 = doppelt so schnell geschnitten")
    x.add_argument("--anfang", action="append", metavar="BILD", help="was am Anfang zu sehen sein soll (mehrfach möglich)")
    x.add_argument("--mitte", action="append", metavar="BILD")
    x.add_argument("--ende", action="append", metavar="BILD")
    x.add_argument("--titel")
    x.add_argument("--aufloesung", type=_hoehe, metavar="4k|1080", help="Größe des fertigen Videos, ohne Angabe 1080")
    x.add_argument("--musik", metavar="NAME", help="Dateiname oder ein Teil davon, mehrere mit \" + \" dazwischen, oder \"alle\"")
    x.add_argument("--ohne-musik", action="store_true", help="nur Originalton")
    x.add_argument("--musik-ab", type=float, metavar="SEKUNDE", help="Startstelle im Song")
    x.add_argument("--uebergang", metavar="NAME")
    x.add_argument("--art", help="Videoart fürs Gedächtnis, z. B. \"tattoo-reel\"")
    x.add_argument("--sicher", action="store_true", help="nur Bewährtes, kein Versuch")
    x.add_argument("--ohne-erfahrung", action="store_true", help="Gedächtnis nicht benutzen")
    look(x)
    x.add_argument("--vorschau", action="store_true", help="klein und schnell")
    x.add_argument("--ohne-nummern", action="store_true", help="keine Szenennummer und Zeit in der Vorschau")
    x.add_argument("--nur-plan", action="store_true")
    x.add_argument("--regisseur", choices=("ki", "eingebaut", "aus"), help="wer den Ablauf plant. Ohne Angabe die KI, wenn eine eingerichtet ist, sonst monk selbst")
    x.add_argument("--ablauf", metavar="DATEI", help="Ablauf aus einem Chat oder von einem Agenten, siehe monk ablauf")
    x.add_argument("--zweiter-blick", action="store_true", help="Bildmodell über MONK_LLM_URL prüft den Schnitt (Standbilder verlassen den Rechner)")
    ohne(x)
    x = neu("aendere", aendere, "Letzten Schnitt ändern")
    x.add_argument("ordner")
    x.add_argument("wunsch", nargs="*", help='z. B. "Szene 7 raus, statt Szene 3 die Drehbank", "45 Sekunden lang", "hochkant", "Titel Neubau"')
    x.add_argument("--austauschen", "--weg", dest="weg", action="append", metavar="NR", help="Szene durch eine andere Stelle ersetzen, gleiche Länge")
    x.add_argument("--raus", action="append", metavar="NR", help="Szene entfernen, das Video wird kürzer")
    x.add_argument("--laenge", action="append", nargs=2, metavar=("NR", "SEKUNDEN"), help="Szene so lang zeigen, z. B. 3 2.5 oder 3 +1, einrastend auf den Takt")
    x.add_argument("--setze", action="append", nargs=2, metavar=("NR", "CLIP@SEKUNDE"), help="genau diese Stelle in Szene NR zeigen")
    x.add_argument("--untertitel", dest="wortlaut", action="append", nargs=2, metavar=("NR", "TEXT"), help="Untertitel NR (siehe monk untertitel) oder ein verhörtes Wort berichtigen")
    x.add_argument("--sprecher", metavar="DATEI", help="Tondatei im Projektordner über die Musik legen, \"aus\" nimmt sie weg")
    x.add_argument("--tausche", action="append", nargs=2, metavar=("NR", "BILD"))
    x.add_argument("--tempo", type=float, help="Faktor, z. B. 1.3 = schneller")
    x.add_argument("--titel")
    bildform(x)
    x.add_argument("--effekt", action="append", nargs=2, metavar=("NR", "NAME"), help="z. B. 5 zeitlupe; \"aus\" entfernt")
    x.add_argument("--uebergang", nargs="+", metavar="[NR] NAME", help="für alle Szenen oder nur vor Szene NR")
    look(x)
    x.add_argument("--neu", action="store_true", help="alles neu auswählen")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="von dieser Fassung ausgehen, sonst von der letzten")
    x.add_argument("--vorschau", action="store_true")
    ohne(x)
    rede.melde_an(neu, bildform)
    kameras.melde_an(neu, bildform)
    drehbuch.melde_an(neu, bildform, ohne)
    personen.melde_an(neu)
    x = neu("looks", looks, "Alle Farblooks an einem Bild aus deinem Material zeigen")
    x.add_argument("ordner")
    x.add_argument("szene", nargs="?", type=int, help="an dieser Szene zeigen, sonst an der längsten")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
    x.add_argument("--lut", metavar="LOOK|BILD", help="aus einem Look oder einem Vorbild eine Farbtabelle (.cube) machen")
    varianten.melde_an(neu, bildform, ohne)
    regisseur.melde_an(neu, ohne)
    wortlaut.melde_an(neu)
    x = neu("warum", warum, "Erklären, warum monk eine Szene gewählt hat")
    x.add_argument("ordner")
    x.add_argument("szene", nargs="*", help="Nummer der Szene, auch mehrere. Ohne Nummer: alle in Kurzform")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
    x = neu("blick", blick, "Letzten Schnitt vom Bildmodell über MONK_LLM_URL prüfen und verbessern lassen (Standbilder verlassen den Rechner)")
    x.add_argument("ordner")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
    x.add_argument("--vorschau", action="store_true")
    ohne(x)
    x = neu("zeig", zeig, "Material beschreiben und Kontaktbogen anlegen")
    x.add_argument("ordner")
    ohne(x)
    x = neu("suche", suche, "Stelle im Material suchen: Inhalt, Zeit, Ort, Farbe, Eigenschaft, auch gemischt")
    x.add_argument("ordner")
    x.add_argument("text", nargs="+")
    x.add_argument("--anzahl", type=int, default=8)
    x.add_argument("--alle", action="store_true", help="in allen bekannten Projekten suchen")
    ohne(x)
    x = neu("bibliothek", bibliothek, "Alle bekannten Projekte zeigen oder darin suchen")
    x.add_argument("text", nargs="*", help='z. B. "rote Autos vom Samstag"')
    x.add_argument("--alle", action="store_true", help="in allen Projekten suchen (Vorgabe, sobald ein Text dasteht)")
    x.add_argument("--anzahl", type=int, default=5)
    x.add_argument("--vergiss", metavar="ORDNER", help="Projekt aus der Liste nehmen, die Dateien bleiben")
    ohne(x)
    x = neu("render", render, "Plan (auch von Hand bearbeitet) rendern")
    x.add_argument("ordner")
    x.add_argument("--plan", help="Pfad zu einer Plandatei")
    x.add_argument("--ziel", help="qualitaet (Vorgabe), ausgewogen, klein, schnell, youtube, social, web, h265, av1, prores, archiv")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
    x.add_argument("--vorschau", action="store_true")
    x.add_argument("--aufloesung", type=_hoehe, metavar="4k|1080", help="Größe ändern, z. B. nach der Vorschau in 4K rechnen")
    x.add_argument("--ohne-nummern", action="store_true", help="keine Szenennummer und Zeit in der Vorschau")
    x = neu("shotlist", shotlist, "Prüfen, welche gewünschten Bilder im Material fehlen")
    x.add_argument("ordner")
    x.add_argument("auftrag", nargs="+")
    ohne(x)
    x = neu("messbild", messbild, "RGB-Parade, Vektorskop, Histogramm, Falschfarben und Zebra zu einer Stelle")
    x.add_argument("ordner")
    x.add_argument("--zeit", type=float, default=1.0)
    x.add_argument("--szene", type=int)
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
    x = neu("sichern", sichern, "Speicherkarte oder Ordner kopieren und jede Datei per Prüfsumme prüfen")
    x.add_argument("quelle")
    x.add_argument("ziel")
    x = neu("archiv", archiv, "Projekt mit allen benutzten Quellen geprüft wegsichern")
    x.add_argument("ordner")
    x.add_argument("ziel")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
    aufraeumen.melde_an(neu)
    x = neu("bewerte", bewerte, "Video bewerten, damit das nächste besser wird")
    x.add_argument("ordner")
    x.add_argument("urteil", nargs="+", help='z. B. 4 "Tempo super, Übergänge nerven"')
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="diese Fassung, sonst die letzte")
    x = neu("vorbild", vorbild, "Aus Videos lernen, die dir gefallen: eine Datei oder ein Ordner mit Stilrichtungen")
    x.add_argument("video")
    x.add_argument("grund", nargs="*", help="was daran gut ist und was du nicht übernehmen willst")
    x.add_argument("--art", help="Videoart, für die es gelten soll")
    x.add_argument("--schlecht", action="store_true", help="als abschreckendes Beispiel merken")
    x = neu("merke", merke, "Merksatz fürs Gedächtnis")
    x.add_argument("text", nargs="+")
    x.add_argument("--art", help="gilt nur für diese Videoart")
    x = neu("gedaechtnis", gedaechtnis, "Zeigen, was sich bei welcher Videoart bewährt hat")
    x.add_argument("--vergiss", type=int, metavar="NR", help="Merksatz löschen")
    x.add_argument("--loesche", type=int, metavar="NR", help="eine Bewertung, Korrektur oder ein Vorbild löschen")
    x.add_argument("--annehmen", type=int, metavar="NR", help="Regelvorschlag annehmen")
    x.add_argument("--sichern", metavar="ZIEL", help="alles Gelernte in einen Ordner sichern, oder verschlüsselt mit restic: restic:ABLAGE")
    x.add_argument("--holen", metavar="DATEI", help="eine Sicherung zurückspielen")
    x.add_argument("--vergiss-regel", type=int, metavar="NR", help="Regel löschen")
    tagebuch.melde_an(neu)
    aktuell.melde_an(neu)
    erlaubnis.melde_an(neu)
    sichten.melde_an(neu, ohne)
    mcp.melde_an(neu)
    lexikon.melde_an(neu)
    x = neu("saetze", saetze, "Zeigen, welche Sätze monk nicht verstanden hat")
    x.add_argument("--loeschen", action="store_true", help="Liste leeren")
    x = neu("katalog", katalog, "Nachschlagen: Begriffe, Filter, Effekte, Stile und was davon ausführbar ist")
    x.add_argument("begriff", nargs="*")
    x = neu("lerne", lerne, "Im Schnittprogramm korrigierte Timeline auswerten")
    x.add_argument("ordner")
    x.add_argument("timeline", help=".otio oder .xml")
    x.add_argument("--fassung", "--version", dest="version", type=int, metavar="NR", help="Fassung, von der die Korrektur ausging")
    x = neu("regel", zeige_regel, "Gelernte Handschrift zeigen oder annehmen")
    x.add_argument("--ja", action="store_true", help="Vorschläge annehmen")
    x.add_argument("--vergiss", action="store_true", help="alles Gelernte löschen")
    x = neu("app", app, "Oberfläche im Browser, auch fürs Handy über Tailscale")
    x.add_argument("--ordner", dest="haupt", metavar="ORDNER", help="Hauptordner, darin ist jeder Ordner ein Projekt (Vorgabe: MONK_PROJEKTE oder der aktuelle Ordner)")
    x = neu("wirkung", wirkung, "Letzten Schnittplan mit dem Wirkungslabor analysieren (fest im Workflow)")
    x.add_argument("wert", nargs="?", help="Projektordner (Vorgabe: aktueller Ordner)")
    x.add_argument("--port", type=int, default=8420)
    x.add_argument("--tailscale", action="store_true", help="auch über die Tailscale-Adresse erreichbar, sonst nur auf diesem Rechner")
    x.add_argument("--offen", action="store_true", help="Vorsicht: im ganzen Netz erreichbar, unverschlüsselt")
    x.add_argument("--name", action="append", metavar="NAME", help="weiterer Rechnername, unter dem die Oberfläche aufgerufen werden darf")
    x.add_argument("--code", action="store_true", help="Zugangscode zeigen")
    x.add_argument("--neuer-code", action="store_true", help="neuen Zugangscode erzeugen, alle Geräte müssen sich neu anmelden")
    x.add_argument("--dienst", action="store_true", help="Datei anlegen, mit der die Oberfläche beim Einschalten von selbst startet")
    ohne(x)
    neu("doktor", doktor, "Installation prüfen")
    return h


def lies_befehl(argv):
    """Wie parse_args, nur darf freier Text überall stehen. Älteres Python nimmt in „mach ORDNER --vorschau "Wunsch"“ den Wunsch sonst nicht an."""
    h = parser()
    a, rest = h.parse_known_args(argv)
    if rest:
        befehl = next(x for x in h._actions if isinstance(x, argparse._SubParsersAction)).choices.get(a.befehl)
        feld = next((x.dest for x in befehl._actions if x.nargs == "*" and not x.option_strings), None) if befehl else None
        text = [x for i, x in enumerate(rest) if x != "--" or i]
        if text[0] == "--":
            text = text[1:]
        elif any(x.startswith("-") for x in text):
            feld = None
        if not feld:
            h.error(f"unrecognized arguments: {' '.join(rest)}")
        setattr(a, feld, [*(getattr(a, feld) or []), *text])
    return a


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv and sys.stdin.isatty():
        argv = ["start"]            # einfach "monk" eintippen genügt
    a = lies_befehl(argv)
    if not a.befehl:
        parser().print_help()
        return 2
    from .auftrag import lade_einstellungen
    lade_einstellungen()
    try:
        from .projekt import sperre
        with sperre(getattr(a, "ordner", None), lesen=a.f in (suche, zeig)) as frei:
            a.nebenher = not frei
            if a.f in (start, app, mcp.mcp):         # reden mit dem Menschen und passen selbst auf
                return a.f(a)
            from .bau import lebenszeichen
            with lebenszeichen():
                return a.f(a)
    except BrokenPipeError:
        return 0
    except OSError as f:
        if os.environ.get("MONK_DEBUG"):
            raise
        print(f"Fehler: {grund(f)}" + (f" ({f.filename})" if f.filename else ""), file=sys.stderr)
        return 2
    except MonkFehler as f:
        print(f"Fehler: {f}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130
    except Exception:
        if os.environ.get("MONK_DEBUG"):
            raise
        print(f"Fehler: Damit habe ich nicht gerechnet.{_protokoll(argv)}", file=sys.stderr)
        return 2


def _protokoll(argv):
    """Unerwartete Fehler für die Fehlersuche ablegen. Die Datei bleibt auf dem Rechner und klein."""
    from .projekt import einstellungsdatei
    p = einstellungsdatei().parent / "fehler.log"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        alt = p.read_text(encoding="utf-8", errors="replace")[-100_000:] if p.exists() else ""
        with open(os.open(p, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(f"{alt}--- {time.strftime('%Y-%m-%d %H:%M:%S')}, monk {__version__}, Befehl {argv[0] if argv else ''}\n{traceback.format_exc()}\n")
        return f" Genaueres steht in {p}"
    except OSError:
        return " Mehr dazu zeigt: MONK_DEBUG=1 monk ..."


if __name__ == "__main__":
    sys.exit(main())
