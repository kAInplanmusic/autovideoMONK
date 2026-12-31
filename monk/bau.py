"""Das Herz von monk: aus Ordner und Auftrag ein Video bauen, eine Fassung ändern, fertig rechnen.
Befehle, Gespräch und Handyseite benutzen genau diese Funktionen."""
import contextlib
import json
import os
import re
import sys
import threading
import time
import unicodedata
from pathlib import Path

from . import MonkFehler

_ausgeben = lambda *a: print(*a, file=sys.stderr, flush=True)
_ziel = _ausgeben
_zuletzt = None          # (wann, was) der letzten Meldung, solange lebenszeichen() aufpasst


def melde(*a):
    """Zwischenstand sagen. Wohin, bestimmt die Oberfläche mit sag_an."""
    global _zuletzt
    _zuletzt = time.monotonic(), " ".join(map(str, a)).strip()
    _ziel(*a)


def _lang(s):
    return f"{s:.0f} s" if s < 90 else f"{s / 60:.0f} min"


@contextlib.contextmanager
def lebenszeichen(stille=30):
    """Dauert ein Schritt länger als stille Sekunden, sagt monk von selbst, dass es noch arbeitet und woran. Erst nach der ersten Meldung,
    damit nichts in eine Frage hineinredet."""
    global _zuletzt
    _zuletzt, ende = None, threading.Event()

    def wache():
        gemeint, warten = None, stille
        while not ende.wait(min(1, stille / 4)):
            z = _zuletzt
            if z != gemeint:
                gemeint, warten = z, stille
            if z and time.monotonic() - z[0] >= warten:
                _ziel(f"  Ich bin noch dabei, seit {_lang(time.monotonic() - z[0])}: {z[1]}")
                warten += 2 * stille
    t = threading.Thread(target=wache, daemon=True)
    t.start()
    try:
        yield
    finally:
        ende.set()
        t.join(2)


def sag_an(wohin):
    global _ziel
    _ziel = wohin


def bildmodell(aus, sag=None):
    """Bildmodell, oder None mit klarer Ansage. Ohne Modell zählt der Dateiname."""
    if aus or os.environ.get("MONK_OHNE_BILDMODELL"):
        return None
    from .sehen import Augen
    try:
        Augen.laden(sag or melde)
        return Augen()
    except Exception as f:
        if type(f).__name__ == "Ende":          # Gespräch beendet, während geladen wurde
            raise
        warum = f": {f}" if isinstance(f, MonkFehler) else f" ({type(f).__name__})."
        (sag or melde)(f"Bildmodell nicht verfügbar{warum} Ich arbeite ohne Bildverständnis weiter: Dateinamen, Schärfe und Bewegung zählen.")
        return None


def bildmodell_von(a):
    return a.augen if hasattr(a, "augen") else bildmodell(a.ohne_bildmodell)


def _song(alle, wunsch):
    """(Datei, Hinweis). Der genaue Name geht vor, Teiltreffer nur mit Ansage, wenn mehrere passen."""
    from .projekt import MUSIK
    glatt = lambda t: " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", t).lower()))
    stamm = lambda t: t[:-len(Path(t).suffix)] if Path(t).suffix.lower() in MUSIK else t       # "Mix Vol.2" hat keine Endung
    w = Path(wunsch.strip()).name
    for g in (lambda t: t, str.lower, lambda t: glatt(stamm(t))):
        treffer = [f for f in alle if g(w) in (g(f.name), g(f.stem))]
        if treffer and g(w):
            return treffer[0], None
    w = glatt(stamm(w))
    treffer = [f for f in alle if w and re.search(rf"\b{re.escape(w)}\b", glatt(f.stem))] or [f for f in alle if w and w in glatt(f.stem)]
    if len(treffer) > 1:
        return treffer[0], f"\"{wunsch}\" passt auf {len(treffer)} Songs, nehme {treffer[0].name}. Auch möglich: {', '.join(f.name for f in treffer[1:4])}"
    return (treffer[0], None) if treffer else (None, f"Musik \"{wunsch}\" nicht gefunden.")


def musik_wahl(p, wunsch):
    """(Liste der Songs in Reihenfolge, Hinweise, alle?)"""
    alle = p.musik()
    if not alle:
        return [], [], False
    if not wunsch:
        return alle[:1], [f"{len(alle)} Musikdateien vorhanden, nehme {alle[0].name}. Andere wählen: --musik NAME"] if len(alle) > 1 else [], False
    if wunsch.strip().lower() in ("alle", "alles", "alle songs"):
        return alle, [], len(alle) > 1
    f, h = _song(alle, wunsch)
    if f and not h or " + " not in wunsch:
        return [f or alle[0]], [h if f else f"{h[:-1]}, nehme {alle[0].name}."] if h else [], False
    songs, hinweise = [], []
    for teil in wunsch.split(" + "):
        f, h = _song(alle, teil)
        songs += [f] if f else []
        hinweise += [h] if h else []
    return songs or alle[:1], hinweise, False


def _folge(p, songs, dauer, alle, ab):
    """Mehrere Songs zu einer Musikdatei verbinden. Liefert (Datei, Analyse, Stücke für den Plan)."""
    from . import musik
    daten = []
    for f in songs:
        melde(f"Höre {f.name} ...")
        daten.append(musik.analysiere(f, p.cache, rand=True))
        if alle and sum(m["hoerbar"][1] - m["hoerbar"][0] for m in daten) > dauer + 20:
            break       # reicht schon
    stuecke = [(songs[k], a, b) for k, a, b in musik.plane_folge(daten, dauer, alle, ab)]
    f = p.pfad("musik", musik.folgename(stuecke))
    m = musik.verbinde(stuecke, f, p.cache)
    return f, m, [{"datei": p.rel(q), "ab_s": a, "bis_s": b} for q, a, b in stuecke]


def _musik_reicht(p, songs, alle, dauer, genannt):
    """Ein Video mit Kapiteln soll nicht am Ende des ersten Songs aufhören: Es kommen weitere dran, reicht auch das nicht, laufen sie noch einmal.
    Liefert (Songs, alle?, Hinweise)."""
    from . import musik
    from .fassung import zeit
    lang, vorrat = 0.0, songs if genannt else p.musik()
    nimm = []
    while lang < dauer + musik.MIN_SONG and len(nimm) < 40:          # beim Wechsel auf die nächste Eins geht etwas verloren
        for q in vorrat:
            m = musik.analysiere(q, p.cache)
            if not nimm and m["dauer"] >= dauer:
                return songs, alle, []
            nimm.append(q)
            lang += max(1.0, m["dauer"] - 2.5)
            if lang >= dauer + musik.MIN_SONG:
                break
    if len(set(nimm)) == 1:
        return nimm, False, [f"{nimm[0].name} ist kürzer als {zeit(dauer)}, deshalb läuft der Song mehrmals."]
    reihe = ", ".join(q.name for q in dict.fromkeys(nimm))
    return nimm, True, [f"Für {zeit(dauer)} reicht ein Song nicht. Nacheinander laufen: {reihe}" + (", danach noch einmal von vorn." if len(nimm) > len(set(nimm)) else ".")]


def _passend(p, f, m, dauer):
    """Lied mit seinem echten Ende. Liefert (Datei, Analyse, Stücke) oder den Grund, warum es beim Ausblenden bleibt."""
    from . import musik
    if m["dauer"] <= dauer + 2.5:
        return "Der Song ist nicht länger als das Video, er spielt ohnehin bis zum Schluss."
    melde("Suche im Song Stellen, die gleich klingen ...")
    m = musik.analysiere(f, p.cache, rand=True)
    k = musik.kuerze(f, m, dauer)
    if k is None or k[1] < musik.SPRUNG_GUT:
        return "In diesem Song klingen keine zwei passenden Stellen gleich genug für einen unhörbaren Sprung, deshalb blende ich ihn am Ende aus."
    stuecke = [(f, a, b) for a, b in k[0]]
    ziel = p.pfad("musik", musik.folgename(stuecke))
    return ziel, musik.verbinde(stuecke, ziel, p.cache), [{"datei": p.rel(q), "ab_s": a, "bis_s": b} for q, a, b in stuecke]


def musikdaten(p, plan):
    from . import musik
    d, folge = plan["musik"].get("datei"), plan["musik"].get("folge")
    if d:
        f = p.wurzel / d
        fehlt = [] if f.exists() else [s["datei"] for s in folge if not (p.wurzel / s["datei"]).exists()] if folge else [d]
        if fehlt:
            raise MonkFehler(f"Musikdatei fehlt: {', '.join(fehlt)}")
        if folge:
            return musik.verbinde([(p.wurzel / s["datei"], s["ab_s"], s["bis_s"]) for s in folge], f, p.cache)
        return musik.analysiere(f, p.cache)
    return musik.ohne_musik(plan["bilder"] / plan["fps"])


def musik_unter_rede(p, plan, wunsch):
    """Legt Musik unter ein Sprechvideo. Ist der Song kürzer als das Video, läuft er noch einmal."""
    from . import musik
    songs, hinweise, _ = musik_wahl(p, wunsch)
    if not songs:
        raise MonkFehler("Im Ordner liegt keine Musik. Leg einen Song hinein, dann nehme ich ihn.")
    dauer, m, folge = plan["bilder"] / plan["fps"], None, None
    if len(songs) == 1:
        m = musik.analysiere(songs[0], p.cache)
        songs *= min(20, int(dauer // max(4, m["dauer"] - 2)) + 1)
    f = songs[0]
    if len(songs) > 1:
        f, m, folge = _folge(p, songs, dauer, False, 0.0)
    plan["musik"] = {"datei": p.rel(f), "ab_s": 0.0, "bpm": m["bpm"], "takt_sicher": False, **({"folge": folge} if folge else {})}
    plan["auftrag"].update(ohne_musik=False, musik=wunsch)
    plan["hinweise"] += hinweise


def erfahrung_ohne_wahl(plan, art):
    """Noten gelten hier dem ganzen Video: Tempo und Übergänge hat nicht das Gedächtnis gewählt"""
    from . import gedaechtnis as gd
    return {"kontext": gd.kontext(plan["auftrag"], plan["bilder"] / plan["fps"], plan["format"], art, art), "wahl": dict.fromkeys(gd.OPTIONEN), "versuch": None, "gewuenscht": []}


def zweiter_blick(p, clips, plan, augen, vorschau):
    """Bildmodell schaut den Schnitt an, beanstandete Szenen werden einmal ersetzt."""
    from . import erlaubnis, plan as pl, regel, urteil
    erlaubnis.brauche(p.wurzel, "Standbilder")
    erlaubnis.geht_hinaus(p.wurzel, f"Bilderbogen mit {len(plan['plaetze'])} Szenen")
    u = urteil.frage(plan, p.eigen / "boegen" / f"schnitt_v{plan['version']:03}.jpg")
    print(f"\nUrteil des Bildmodells: {u['gesamt'] or 'ohne Kommentar'}")
    for s in u["schlecht"]:
        print(f"  Szene {s['nr']}: {s['warum']}" + (f" -> {s['stattdessen']}" if s["stattdessen"] else ""))
    if not u["schlecht"]:
        print("  Nichts zu ersetzen.")
        return None
    m, r = musikdaten(p, plan), regel.lade()
    plan["hinweise"] = []
    for s in u["schlecht"]:
        try:
            pl.tausche(plan, [s["nr"]], clips, m, augen, suche=s["stattdessen"], regel=r)
        except MonkFehler as f:
            plan["hinweise"].append(str(f))
    print("Baue die verbesserte Fassung ...")
    return fertig_rechnen(p, clips, plan, vorschau)


def _gestaltung(au, a):
    """Schalter --stil, --filter, --uebergang, --lut, --angleichen in den Auftrag übernehmen."""
    from . import effekte as ef
    if a.stil:
        ef.wende_stil_an(au, ef.finde(ef.STIL, a.stil, "Stil"))
    if a.regie:
        k = a.regie.strip().lower()
        n = next((x for x, (name, _, _) in ef.REGIE.items() if k == x or k == name.lower() or k == name.lower().split()[-1]), None)
        if n is None:
            raise MonkFehler(f"Handschrift \"{a.regie}\" kenne ich nicht. Vorhanden: {', '.join(ef.REGIE)}")
        ef.wende_regie_an(au, n)
    if au.get("regie"):
        name, _, dreh = ef.REGIE[au["regie"]]
        melde(f"Handschrift nach {name}, nur im Schnitt angedeutet. Beim Dreh hilft: {dreh}")
    for f in a.filter or []:
        n, _, v = f.partition(":")
        if n.strip().lower() in ("aus", "keine"):
            au["filter"] = []
            continue
        try:
            v = float(v.replace(",", ".")) if v else .5
        except ValueError:
            raise MonkFehler(f"Stärke muss eine Zahl von 0 bis 1 sein: {f}")
        n = ef.finde(ef.FILTER, n, "Filter")
        au["filter"] = [x for x in au.get("filter", []) if x[0] != n] + ([[n, min(1, v)]] if v > 0 else [])
    if a.lut is not None:
        au["lut"] = a.lut or None
    for k in ("logo", "schrift"):
        if (x := getattr(a, k, None)) is not None:
            au[k] = None if x.lower() in ("aus", "") else x
    if a.angleichen:
        au["farbangleich"] = True


def _beigaben(p, au):
    """LUT, Logo und Schrift müssen da und lesbar sein, bevor eine Fassung entsteht."""
    from PIL import ImageFont
    if au.get("lut"):
        p.lut(au["lut"])
    if au.get("logo") == "?":
        au["logo"] = p.logo()
    if au.get("logo"):
        p.beigabe(au["logo"], "Logo", "--logo aus")
    if au.get("schrift"):
        f = p.beigabe(au["schrift"], "Schriftdatei", "--schrift aus")
        try:
            ImageFont.truetype(str(f), 20)
        except OSError:
            raise MonkFehler(f"{au['schrift']} ist keine Schrift, die ich lesen kann. Es gehen .ttf und .otf.")


def ausgabe(plan, ziel):
    """Schalter vor Wunsch im Auftrag vor persönlicher Vorgabe (MONK_AUSGABE) vor bester Qualität"""
    from .rendern import ZIELE
    z = ziel or plan["auftrag"].get("ausgabe") or os.environ.get("MONK_AUSGABE") or "standard"
    z = {"qualitaet": "standard", "qualität": "standard"}.get(z.lower(), z.lower())
    if z not in ZIELE:
        raise MonkFehler(f"Ausgabe \"{z}\" kenne ich nicht. Vorhanden: qualitaet, {', '.join(ZIELE)}")
    return z


def _behaelt_nummer(p, nr, plan, vorher, ziel):
    """Kommt das Video in voller Größe zur Fassung nr dazu? Nicht, wenn dabei etwas überschrieben würde: ein fertiges Video oder eine von Hand bearbeitete Timeline."""
    voll = [f for f in p.fertige(nr) if "_vorschau" not in f.name]
    endung = f"_v{nr:03}{'' if ziel == 'standard' else '_' + ziel}"
    if any(f.stem.endswith(endung) for f in voll) or voll and plan.get("groesse") != vorher:
        return False
    bericht = p.eigen / "berichte" / f"bericht_v{nr:03}.json"             # wird nach der Timeline geschrieben
    if not bericht.exists():
        return False
    return not any(f.stat().st_mtime > bericht.stat().st_mtime + 1 for f in (p.eigen / "export").glob(f"schnitt_v{nr:03}.*"))


def fertig_rechnen(p, clips, plan, vorschau, ziel=None, nummern=True, behalte=None):
    """behalte: Nummer der Fassung, die unverändert in voller Größe gerechnet wird"""
    vorher = plan.get("groesse")
    unter = isinstance(plan.get("auftrag"), dict) and plan["auftrag"].get("untertitel")        # von Hand geänderte Pläne prüft erst rendere
    if unter and not plan["auftrag"].get("drehbuch") and not any(c.gesprochen for c in clips):
        plan["hinweise"] = [*plan.get("hinweise", []), f"Untertitel brauchen den Text dazu. Einmal ausführen: monk mitschreiben \"{p.wurzel}\""]
    elif unter:
        from .wissen import untertitel
        if not untertitel(plan, clips):
            plan["hinweise"] = [*plan.get("hinweise", []), "An den gewählten Stellen spricht niemand, deshalb gibt es keine Untertitel."]
    from . import kritik, pruefen, rendern, tagebuch, timeline
    from .effekte import filterkette
    from .plan import pruefe, setze_aufloesung
    fehler = pruefe(plan, clips)                         # Fehler melden, bevor eine neue Version entsteht
    if fehler:
        raise MonkFehler("Der Schnittplan ist fehlerhaft:\n- " + "\n- ".join(fehler))
    setze_aufloesung(plan, clips)
    filterkette(plan["auftrag"].get("filter", []))
    from .farbe import verbessere
    plan["hinweise"] = [h for h in plan.get("hinweise", []) if not h.startswith("Verbessert: ")] + verbessere(plan, {c.name: c for c in clips})
    m = musikdaten(p, plan)
    _beigaben(p, plan["auftrag"])
    ziel = ausgabe(plan, ziel)
    if behalte and (vorschau or not _behaelt_nummer(p, behalte, plan, vorher, ziel)):
        behalte = None
    plan["version"] = behalte or p.naechste_nummer()
    video = rendern.rendere(p, clips, plan, vorschau, melde, ziel, nummern)
    pfad = p.plan_speichern(plan, behalte)          # erst jetzt: Nach einem Fehler oder Abbruch bleibt keine Fassung ohne Video zurück
    melde("Prüfe das Ergebnis ...")
    b = pruefen.pruefe_video(p, plan, video, m)
    b["hinweise"] += kritik.hinweise(plan, clips, video if vorschau else None)          # die Bewegung nur an der kleinen Vorschau, das geht schnell
    exporte = timeline.exportiere(p, plan, clips, titel=not vorschau)
    for x in b["punkte"]:
        print(f"  {'ok    ' if x['ok'] else 'FEHLER'} {x['was']}: {x['wert']}")
    for h in plan.setdefault("hinweise", []) + b["hinweise"]:
        print(f"  Hinweis: {h}")
    if not vorschau:
        mb = video.stat().st_size / 1e6
        kleiner = "" if ziel != "standard" or mb < 100 else ". Mit \"ausgewogen\" oder \"kleine Datei\" wird sie kleiner."
        if kleiner and any(f[0] in ("korn", "grobkorn") for f in plan["auftrag"].get("filter", [])):
            kleiner = ". Das Korn braucht den meisten Platz: \"ohne Korn\" oder \"ausgewogen\" macht sie viel kleiner."
        print(f"  Dateigröße: {mb:.0f} MB{kleiner}")
    tagebuch.halte_fest("fassung", p.wurzel, plan["version"], tagebuch.beschreibe(plan), plan)
    print(f"\nVideo:       {video}\nKontaktbogen: {b['bogen']}\nPlan:        {pfad}\nTimeline:    {exporte[0]}")
    p.pfad("berichte", f"bericht_v{plan['version']:03}.json").write_text(
        json.dumps({"video": str(video), **b, "plan_hinweise": plan["hinweise"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if b["bestanden"] else 3


def nach_text(a, name, wunsch, augen=None):
    """„Nimm filmtext.txt als Drehbuch, hochkant“: derselbe Weg wie monk drehbuch"""
    from .cli import parser
    b = parser().parse_args(["drehbuch", a.ordner, "--text", name, *(["--vorschau"] if a.vorschau else [])])
    b.wunsch, b.augen, b.ohne_bildmodell, b.knapp = [wunsch] if wunsch else [], augen, a.ohne_bildmodell, getattr(a, "knapp", False)
    for k in ("format", "fps", "dauer", "musik"):
        setattr(b, k, getattr(a, k, None))
    return b.f(b)


def nach_wort(a, wort, rest):
    """„Jede Stelle, an der jemand Farbe sagt“: derselbe Weg wie monk rede --wort. Vom übrigen Satz gilt, was dort geht, der Rest wird genannt."""
    from . import auftrag
    from .cli import parser
    b = parser().parse_args(["rede", a.ordner, "--wort", wort, *(["--vorschau"] if a.vorschau else [])])
    au = auftrag.regeln(rest) if rest else auftrag.LEER
    b.format, b.fps = getattr(a, "format", None) or au["format"], getattr(a, "fps", None) or au["fps"]
    b.untertitel, b.musik = bool(au["untertitel"]), getattr(a, "musik", None) or au["musik"]
    geht_nicht = [n for n, ja in (("die Länge", au["dauer_s"]), ("die Farben", au["filter"] or au["stil"]), ("den Titel", au["titel"]), ("bestimmte Szenen", au["szenen"])) if ja]
    if geht_nicht:
        melde(f"Beim Zusammenschnitt nach Worten übergehe ich zuerst {' und '.join(geht_nicht)}. Sag es danach als Änderung.")
    return b.f(b)


def eigener_weg(p, text):
    """Gibt der Ton oder ein Text den Schnitt vor? -> (Art, was dazu gehört …) für nach_wort, nach_ton und nach_text, sonst None"""
    from . import drehbuch, kameras, rede
    if w := rede.wortwunsch(text):
        return ("wort", *w)
    if (r := kameras.gemeint(text)) is not None:
        return "kameras", r
    if (r := rede.gemeint(text)) is not None:
        return "rede", r
    if d := drehbuch.gemeint(p, text):
        return ("text", *d)
    return None


def nach_ton(a, art, rest):
    """„Sprechvideo, hochkant“, „zwei Kameras, Titel Abend“: derselbe Weg wie monk rede und monk kameras. Was dort nicht geht, wird genannt."""
    import re
    from . import auftrag
    from .cli import parser
    b, takt = parser().parse_args([art, a.ordner, *(["--vorschau"] if a.vorschau else [])]), None
    if art == "kameras":
        if m := re.search(r"(?i)\b(?:jede|je|pro|each|per)\s+(?:kamera|camera)\s+(?:(?:etwa|ungefähr|ca\.?|rund|immer|about|for)\s+)*"
                          r"(\d+(?:[.,]\d+)?)\s*(?:s|sek\w*|sec\w*)\b", rest):
            takt, rest = float(m[1].replace(",", ".")), rest[:m.start()] + rest[m.end():]
        if m := re.search(r"(?i)\b(?:nach\s+sprecher\w*|(?:immer\s+)?(?:zeig\w*\s+)?(?:wer|der|den|die)\s+gerade\s+(?:spricht|redet)"
                          r"|immer\s+wer\s+(?:spricht|redet)|whoever\s+is\s+(?:talking|speaking))\b", rest):
            b.sprecher, rest = True, rest[:m.start()] + rest[m.end():]
        b.laenge = takt
    elif m := re.search(r"(?i)\b(?:mit|with)\s+(?:ähms?|öhms?|füllwörtern|ums)\b|\b(?:ähms?|füllwörter)\s+(?:bleiben|behalten|drin\s?lassen)\b", rest):
        b.mit_fuellwoertern, rest = True, rest[:m.start()] + rest[m.end():]
    if art == "rede" and (m := re.search(r"(?i)\b(?:sprünge\s+verdecken|jedes\s+zweite\s+(?:stück|bild)\s+(?:etwas\s+)?näher(?:\s+heran)?)\b", rest)):
        b.naeher, rest = True, rest[:m.start()] + rest[m.end():]
    rest = rest.strip(" ,")
    au = auftrag.regeln(rest) if rest else auftrag.LEER
    auftrag.merke_unverstanden(au["unklar"])
    b.format, b.fps, b.knapp = getattr(a, "format", None) or au["format"], getattr(a, "fps", None) or au["fps"], getattr(a, "knapp", False)
    lied = getattr(a, "musik", None) or au["musik"]
    if art == "kameras":
        b.ton = None if lied == "alle" else lied
    else:
        b.musik, b.untertitel, b.ton_rein, b.stimme_klar = lied, au["untertitel"], au["ton_rein"], au["stimme_klar"]
        b.sprache = "auto" if re.search(r"(?i)\b(?:englisch\w*|english|talking|the|with|cut|remove)\b", " ".join(a.auftrag)) else "de"
    geht = ["titel", "abspann", "titel_groesse", "titel_lage", "stil", "filter", "balken", "farbangleich", "verbessern", "aufloesung", "ausgabe", "stabil", "logo", "logo_ecke", "schrift",
            "originalton_db", *(["untertitel", "ton_rein", "stimme_klar"] if art == "kameras" else ["musik_db"]), "stimme_sanft"]
    b.dazu = {k: au[k] for k in geht if au[k] != auftrag.LEER[k]}
    if b.dazu.get("logo") == "?":
        from .projekt import Projekt
        b.dazu["logo"] = Projekt(a.ordner).logo()
    if getattr(a, "titel", None):
        b.dazu["titel"] = a.titel
    geht_nicht = [n for n, ja in (("die Länge", au["dauer_s"] or getattr(a, "dauer", None)), ("bestimmte Szenen", au["szenen"] or au["nur"] or au["ohne"]), ("die Kapitel", au["kapitel"]),
                                  ("das Tempo", any(au[k] != 1 for k in ("tempo", "tempo_anfang", "tempo_ende"))), ("die Übergänge", au["uebergang"] != "schnitt"),
                                  ("Effekte und Höhepunkt", au["wirkung"])) if ja]
    if geht_nicht:
        print(f"Hier gibt der Ton den Schnitt vor. Deshalb übergehe ich {' und '.join(geht_nicht)}.")
    for x in au["unklar"]:
        print(f"„{x}“ habe ich nicht verstanden, den Rest nehme ich.")
    return b.f(b)


def mach(a):
    from . import auftrag, gedaechtnis, material, musik, plan as pl, regel, regisseur, vorbilder, wirkung, zusammen
    from .projekt import Projekt, lies_text
    t0, p = time.time(), Projekt(a.ordner)
    if a.zweiter_blick:             # vor der langen Arbeit fragen, nicht danach
        from . import erlaubnis
        erlaubnis.brauche(p.wurzel, "Standbilder")
    text = " ".join(a.auftrag).strip()
    if not getattr(a, "fertiger_auftrag", None):
        art, *was = eigener_weg(p, text) or [None]
        if art == "wort":
            return nach_wort(a, *was)
        if art == "text":
            return nach_text(a, *was, augen=getattr(a, "augen", None))
        if art:
            return nach_ton(a, art, *was)
    datei = p.wurzel / "auftrag.txt"
    fertig = getattr(a, "fertiger_auftrag", None)
    if fertig:
        text = fertig[1] or "Gespräch"
    if not text and datei.exists():
        text = lies_text(datei).strip()
    if not text:
        raise MonkFehler("Es fehlt der Auftrag. Beispiel: monk mach meinordner \"60 Sekunden, am Anfang die Werkstatt, am Ende das fertige Teil\"")
    if not a.art:
        a.art, text = vorbilder.stil_im_text(text)
    augen = bildmodell_von(a)
    clips, probleme = material.einlesen(p, augen, melde)
    tags = material.etiketten(clips, augen)
    material.speichere_uebersicht(p, clips, tags)
    au, wer = (fertig[0], "aus dem Gespräch") if fertig else auftrag.verstehe(text, tags, [f.name for f in p.musik()], melde)
    if not fertig:
        auftrag.merke_unverstanden(au["unklar"])
    if a.dauer:
        au["dauer_s"] = a.dauer
    if a.format:
        au["format"] = a.format
    if a.fps:
        au["fps"] = a.fps
    if a.aufloesung:
        au["aufloesung"] = a.aufloesung
    if a.ohne_musik:
        au["ohne_musik"] = True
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
    if au.get("logo") == "?":
        au["logo"] = p.logo()
    au["musik_ab"] = a.musik_ab
    _gestaltung(au, a)
    for k, v in (getattr(a, "variante", None) or {}).items():       # eine Variante ändert nur, was offen gelassen ist
        if au[k] == auftrag.LEER[k] and k not in au["fest"] and not (k == "uebergang" and a.uebergang):
            au[k] = v
    if a.uebergang:
        from . import effekte as ef
        au["uebergang"] = "schnitt" if a.uebergang.lower() in ("schnitt", "keiner") else ef.finde(ef.UEBERGANG, a.uebergang, "Übergang")
    if au.get("fotos") and not any(c.info.get("foto") for c in clips):
        clips, probleme = material.einlesen(p, augen, melde, fotos=True)
        material.speichere_uebersicht(p, clips, material.etiketten(clips, augen))
    stumm = au.get("ohne_musik") and not a.musik          # ein ausdrücklich genannter Song geht vor
    songs, hinweise, alle = ([], [], False) if stumm else musik_wahl(p, a.musik or au["musik"])
    wunschlaenge, f, folge = au["dauer_s"] or pl.uebliche_laenge(au, sum(c.info["dauer"] for c in clips)), None, None
    au["ohne_musik"] = bool(stumm)
    if songs and au["kapitel"]:
        songs, alle, dazu = _musik_reicht(p, songs, alle, wunschlaenge, bool(a.musik or au["musik"]))
        hinweise = dazu or hinweise
    if len(songs) > 1:
        f, m, folge = _folge(p, songs, wunschlaenge, alle, a.musik_ab)
        if alle and len(folge) == 1:
            hinweise.append(f"Für {wunschlaenge:.0f} s reicht ein Song, der nächste käme erst danach.")
        elif not alle and len(folge) < len(songs):
            hinweise.append(f"In {wunschlaenge:.0f} s passen nur {len(folge)} der {len(songs)} Songs.")
    elif songs:
        f = songs[0]
        melde(f"Höre {f.name} ...")
        m = musik.analysiere(f, p.cache)
        if au.get("musik_passend") and a.musik_ab is None and not getattr(a, "slots", None):
            kurz = _passend(p, f, m, wunschlaenge)
            if isinstance(kurz, str):
                hinweise.append(kurz)
            else:
                f, m, folge = kurz
                au["dauer_s"] = m["dauer"]
        mehr = len(p.musik()) - 1
        if au["dauer_s"] and au["dauer_s"] > m["dauer"] + .05 and mehr:
            hinweise.append(f"Im Ordner {'liegt noch ein Song' if mehr == 1 else f'liegen noch {mehr} Songs'}. Damit das Video {au['dauer_s']:.0f} s lang wird: \"alle Songs\" (oder --musik alle).")
    else:
        m = musik.ohne_musik(wunschlaenge)
        if any(c.info["ton"] for c in clips):
            au["originalton"] = True
            hinweise.append("Ohne Musik, nur mit Originalton." if stumm else "Keine Musik im Ordner, nutze den Originalton.")
        else:
            hinweise.append(("Ohne Musik gewünscht" if stumm else "Keine Musik im Ordner") + ", und die Clips haben keinen Ton: Das Video bleibt stumm.")
    notizen = _erfahrung(p, clips, m, au, a, text)
    still = {k for k in ("tempo_anfang", "tempo_ende", "titel_groesse", "titel_lage") if au[k] == auftrag.LEER[k]} | (set() if au["logo"] else {"logo_ecke"})
    print(f"Verstanden ({wer}): " + json.dumps({k: v for k, v in au.items() if v not in (None, [], {}, False) and k not in still}, ensure_ascii=False))
    hinten = {str(au[k]).lower() for k in ("gruen", "blau") if au.get(k)}           # das Bild hinter dem Greenscreen ist keine eigene Szene
    szenig = [c for c in clips if Path(c.name).name.lower() not in hinten] or clips
    plan = pl.baue(szenig, m, au, augen, regel.lade(), melde=melde, slots=getattr(a, "slots", None), slots_fps=getattr(a, "slots_fps", None),
                    ablauf=regisseur.wer(p, a, text))
    plan["text"] = text
    plan["erfahrung"] = notizen
    plan["musik"]["datei"] = p.rel(f) if f else None
    if folge:
        plan["musik"]["folge"] = folge
    if au.get("musik_passend") and folge and len({s["datei"] for s in folge}) == 1 and abs(plan["musik"]["ab_s"]) < .01:
        plan["musik"]["passend"] = True
    plan["hinweise"] = probleme + hinweise + plan["hinweise"]
    if f and not m["takt_sicher"]:
        plan["hinweise"].append("Kein klarer Takt in der Musik, schneide auf ein festes Raster.")
    for wo, n, v in au["stellen"]:
        s = plan["plaetze"][0 if wo == "anfang" else -1]
        s["filter"] = filter_dazu(s.get("filter"), n, v)
    au["stellen"] = []
    if hasattr(a, "uebernimm"):         # Neubau nach einer Änderung: gute Szenen behalten
        a.uebernimm(plan, clips, m, augen)
    if isinstance(au.get("vorbild"), str):
        from . import farbe
        au["vorbild"] = farbe.lies_vorbild(p, plan, clips, au["vorbild"])
        pl._farbangleich(plan, {c.name: c for c in clips})
    plan["hinweise"] += wirkung.setze(plan, clips) + zusammen.trage_ein(p, plan, clips, augen)
    if p.bilder() and not any(c.info.get("foto") for c in clips):
        plan["hinweise"].append(f"{len(p.bilder())} Fotos im Ordner sind nicht dabei. Mit \"auch die Fotos\" werden sie zu ruhigen kurzen Clips.")
    if satz := regisseur.satz(plan):
        print(satz)
    if satz := vorbilder.vergleich(gedaechtnis.lade(), plan):
        print(satz)
    if a.nur_plan:
        _beigaben(p, au)
        print(f"Plan: {p.plan_speichern(plan)}")
        for h in plan["hinweise"]:
            print(f"Hinweis: {h}")
        return 0
    r = fertig_rechnen(p, clips, plan, a.vorschau, nummern=not a.ohne_nummern)
    if a.zweiter_blick:
        try:
            neu = zweiter_blick(p, clips, plan, augen, a.vorschau)
            r = r if neu is None else neu
        except MonkFehler as f:       # das fertige Video von oben bleibt gültig
            print(f"Hinweis: {f}")
    print("Bewerten: monk bewerte ORDNER 1-5 \"was gut oder schlecht war\"")
    print(f"Fertig nach {time.time() - t0:.0f} s.")
    return r


def keine_szene(nr, plan):
    raise MonkFehler(f"Szene {nr} gibt es nicht. Das Video hat {len(plan['plaetze'])} Szenen.")


def _erfahrung(p, clips, m, au, a, text):
    """Füllt nur, was der Nutzer offen gelassen hat, mit dem, was sich bei dieser Art Video bewährt hat."""
    from . import gedaechtnis as gd, regel
    fmt = au["format"] or ("9:16" if sum(c.info["hoehe"] > c.info["breite"] for c in clips) > .6 * len(clips) else "16:9")
    dauer = min(au["dauer_s"] or 60, m["dauer"])
    k, g = gd.kontext(au, dauer, fmt, a.art, text), gd.lade()
    gesetzt = {
        d
        for d, ja in (
            ("tempo", au["tempo"] != 1 or au["ein_take"]),
            ("einstieg", au["tempo_anfang"] != 1 or au["ein_take"]),
            ("uebergang", au["uebergang"] != "schnitt" or a.uebergang or (not getattr(a, "fertiger_auftrag", None) and "schnitt" in text.lower())),
            ("look", au["filter"] or au["stil"] or au.get("lut") or a.filter),
            ("bogen", au["bogen"] or au["ein_take"]),
        )
        if ja
    }
    if au["stil"] or au["regie"]:
        gesetzt |= {"tempo", "uebergang", "bogen"}
    gesetzt |= set(au.get("fest") or []) | set(getattr(a, "fest", ()))        # ausdrücklich verlangt, auch wenn es der Standard ist
    hand = "tempo" not in gesetzt and regel.gilt(regel.lade())         # korrigierte Timelines gehen beim Tempo vor Noten
    wahl, gruende, versuch = gd.empfehle(g, k, gesetzt | ({"tempo"} if hand else set()), a.sicher) if not a.ohne_erfahrung else (dict(gd.STANDARD), [], None)
    if "tempo" not in gesetzt:
        au["tempo"] = gd.OPTIONEN["tempo"][wahl["tempo"]]
    if "einstieg" not in gesetzt:
        au["tempo_anfang"] = gd.OPTIONEN["einstieg"][wahl["einstieg"]]
    if "uebergang" not in gesetzt:
        au["uebergang"] = wahl["uebergang"]
    if "look" not in gesetzt:
        au["filter"] = [list(f) for f in gd.OPTIONEN["look"][wahl["look"]]]
    if "bogen" not in gesetzt:
        au["bogen"] = gd.OPTIONEN["bogen"][wahl["bogen"]]
    print(f"Videoart: {gd.k_text(k)}")
    if hand:
        print("  Schnitttempo: aus deinen korrigierten Timelines, das geht vor Noten. Abschalten: monk regel --vergiss")
    for t in gruende:
        print("  " + t)
    for n in gd.notizen(g, k):
        print(f"  Merksatz: {n['text']}")
    if g["belege"] and not a.ohne_erfahrung and not a.nur_plan:
        with gd.offen() as neu:
            gd.gelaufen(neu, versuch)
    gewaehlt = _wahl_von(au) | ({"tempo": None} if hand or getattr(a, "hand", False) else {})        # sonst lernten die Noten ein Tempo, das gar nicht galt
    return {"kontext": k, "wahl": gewaehlt, "versuch": versuch, "gewuenscht": sorted(getattr(a, "gewuenscht", gesetzt))}


def _wahl_von(au):
    """Was wirklich im Video steckt, in den Stufen des Gedächtnisses. Unbekanntes bleibt None und wird nicht bewertet."""
    from . import gedaechtnis as gd
    return {"tempo": gd.stufe("tempo", au["tempo"]), "einstieg": gd.stufe("einstieg", au.get("tempo_anfang", 1)),
            "uebergang": au["uebergang"] if au["uebergang"] in gd.OPTIONEN["uebergang"] else None, "look": gd.look_von(au.get("filter", [])),
            "bogen": au.get("bogen") or gd.STANDARD["bogen"]}


def nummern(texte):
    return [int(n) for t in texte or [] for n in re.findall(r"\d+", t)]


def deute_aenderung(text, lieder=(), anzahl=None, stand=None):
    """Einfache deutsche Änderungswünsche -> feste Felder. Unverstandenes steht in "offen", nie geraten."""
    from .verstehen import aenderung
    return aenderung(text, lieder, anzahl, stand)


GEGEN = {
    "belichtung": "dunkler",
    "dunkler": "belichtung",
    "warm": "kuehl",
    "kuehl": "warm",
    "saettigung": "entsaettigt",
    "entsaettigt": "saettigung",
    "schaerfe": "unschaerfe",
    "unschaerfe": "schaerfe",
}


def filter_dazu(liste, n, v):
    """Noch einmal "heller" heißt stärker, "dunkler" nach "heller" nimmt erst das Hellere zurück."""
    alt = dict(map(tuple, liste or []))
    if GEGEN.get(n) in alt:
        rest = round(alt.pop(GEGEN[n]) - v, 3)
        if rest > .05:
            alt[GEGEN[n]] = rest
        elif rest < -.05:
            alt[n] = -rest
    else:
        alt[n] = round(min(1, alt[n] + .25), 3) if n in alt and alt[n] >= v - .01 else v
    return [[k, x] for k, x in alt.items()]


def filter_weg(ziel, was, au):
    """Nimmt Filter aus dem Auftrag oder einer Szene. False, wenn davon nichts da ist."""
    from . import effekte as ef
    liste = ziel.get("filter") or []
    if was == "alle" or was[:5] == "stil:":
        if was != "alle" and au.get("stil") != was[5:]:
            return False
        stil = ef.STIL[au["stil"]][2] if au.get("stil") else {}
        da = bool(liste or au.get("stil") or au.get("lut"))
        weg = {x for x, _ in stil.get("filter", [])}
        ziel["filter"] = [] if was == "alle" else [x for x in liste if x[0] not in weg]
        au.update(stil=None, balken=None if stil.get("balken") else au.get("balken"))
        if was == "alle":
            au["lut"] = None
        return da
    halb, n = was[0] == "-", was.lstrip("-")
    n = {"korn", "grobkorn"} if n in ("korn", "grobkorn") else {n}       # wer Korn sagt, meint beide Sorten
    if not n & {x[0] for x in liste}:
        return False
    ziel["filter"] = [[x, round(v * .5, 3)] if x in n else [x, v] for x, v in liste if x not in n or halb]
    return True


def _sprecher(p, name):
    """Nur Dateien im Projektordner"""
    q = (p.wurzel / name).resolve()
    if not q.is_file() or not q.is_relative_to(p.wurzel.resolve()):
        raise MonkFehler(f"Die Tondatei {name} liegt nicht im Projektordner.")
    return q.relative_to(p.wurzel.resolve()).as_posix()


def _neue_musik(p, plan, wunsch):
    """Wunsch -> vorhandene Datei(en). Fehlt der Song, wird das gesagt statt ein anderer genommen."""
    from . import verstehen as vs
    alle = [f.name for f in p.musik()]
    if not alle:
        raise MonkFehler("Im Ordner liegt keine Musik. Leg einen Song hinein, dann nehme ich ihn.")
    if wunsch == "alle":
        return wunsch
    if wunsch == "?andere":
        if len(alle) < 2:
            raise MonkFehler("Im Ordner liegt nur ein Song. Leg einen weiteren dazu, dann nehme ich ihn.")
        jetzt = Path((plan["musik"].get("folge") or [{}])[-1].get("datei") or plan["musik"].get("datei") or "").name
        return alle[(alle.index(jetzt) + 1) % len(alle)] if jetzt in alle else alle[0]
    aus = []
    for x in wunsch.split(" + "):
        t = vs.lied(x, alle)
        if len(t) != 1:
            raise MonkFehler(f"Den Song „{x}“ finde ich nicht. Vorhanden: {', '.join(alle[:6])}." if not t else f"„{x}“ passt auf mehrere Songs: {', '.join(t[:4])}. Welcher?")
        aus += t
    return " + ".join(aus)


def _neubau(a, p, plan, augen, war):
    """Länge, Format oder Musik verschieben alles. Also neu bauen und danach die bisherigen Szenen wieder einsetzen."""
    from . import fassung, gedaechtnis as gd, regel
    from .cli import parser        # dieselben Vorgaben wie auf der Befehlszeile
    au, alt_ab = plan["auftrag"], plan["auftrag"].get("musik_ab")
    ns = parser().parse_args(["mach", a.ordner] + (["--vorschau"] if a.vorschau else []))
    ns.augen, ns.ohne_bildmodell, ns.sicher = augen, a.ohne_bildmodell, True
    ns.fertiger_auftrag = (json.loads(json.dumps(au)), plan.get("text") or "Änderung")
    ns.fest = set(gd.OPTIONEN)        # steht alles schon fest, das Gedächtnis mischt sich nicht mehr ein
    ns.hand = (plan.get("erfahrung") or {}).get("wahl", {"tempo": 1}).get("tempo") is None      # das Tempo kam aus korrigierten Timelines
    ns.gewuenscht = (plan.get("erfahrung") or {}).get("gewuenscht", [])      # fest heißt nicht gewünscht: nur Gewünschtes bekommt später die Note
    ns.lupe = False
    ns.regisseur = "eingebaut"       # die Szenen stehen schon fest, dafür muss keine KI noch einmal nachdenken
    ns.art = ((plan.get("erfahrung") or {}).get("kontext") or {}).get("art")
    if not a.musik_neu and not getattr(a, "kapitel_neu", False):         # von Hand geänderte Längen überleben ein neues Format
        ns.slots = [(s["von"], s["bis"], s.get("stufe", "mittel")) for s in plan["plaetze"]]
        ns.slots_fps = plan["fps"]
    ns.musik_ab = alt_ab if alt_ab is not None else None if a.musik_neu or plan["musik"].get("folge") or not plan["musik"].get("datei") else plan["musik"]["ab_s"]

    def uebernimm(neu, clips, m, augen):
        neu["auftrag"]["musik_ab"] = alt_ab
        if "variante" in plan:
            neu["variante"] = plan["variante"]
        fassung.uebernimm(plan, neu, clips, m, augen, regel.lade(), a.neu, war)
        gleich = fassung.gleich_geschnitten(plan, neu)
        if "ablauf" in plan and not a.neu:
            neu["ablauf"] = plan["ablauf"]
        neu["umbau"] = [x for x in plan.get("umbau") or [] if gleich or x.endswith("entfernt")]
    ns.uebernimm = uebernimm
    return mach(ns)


class _Aenderung:
    """Ein Änderungswunsch auf dem Weg durch die Schritte in aendere(). Jeder Schritt ändert den Plan im Speicher, gespeichert wird erst am Schluss."""

    def __init__(self, a):
        from . import kapitel
        from .auftrag import LEER
        from .projekt import Projekt
        self.a, self.p = a, Projekt(a.ordner)
        self.plan = self.p.plan_laden(a.version)
        self.p.stimme = (self.plan.get("auftrag") or {}).get("sprecher")
        self.anzahl = len(self.plan["plaetze"])
        self.e = deute_aenderung(" ".join(a.wunsch), [f.name for f in self.p.musik()], self.anzahl, kapitel.stand(self.plan))
        self.felder = {
            **self.e["felder"],
            **{k: getattr(a, k) for k in ("format", "fps") if getattr(a, k)},
            **getattr(a, "felder", {}),
        }  # felder: geänderte Auftragsfelder aus dem freien Gespräch
        self._schalter()
        self.au = self.plan["auftrag"] = {**json.loads(json.dumps(LEER)), **self.plan["auftrag"]}      # Pläne aus älteren Versionen ergänzen
        self.fehlt = []         # was nicht ging, für den Bericht

    def nr(self, n):
        return n + 1 + self.anzahl if -self.anzahl <= n < 0 else n if 1 <= n <= self.anzahl else keine_szene(n, self.plan)

    def platz(self, n):
        return self.plan["plaetze"][self.nr(n) - 1]

    def mit_ton(self, s, effekt):
        from .plan import mit_ton
        return mit_ton(self.au, self.ton.get(s["quelle"]), effekt)

    # --- Was gewünscht ist ----------------------------------------------------
    def _schalter(self):
        """Szenennummern aus den Schaltern dazunehmen und alle Nummern prüfen, bevor etwas geändert ist."""
        a, e, plan = self.a, self.e, self.plan
        e["weg"] += nummern(a.weg)
        e["raus"] += nummern(getattr(a, "raus", None))
        for n, x in getattr(a, "laenge", None) or []:
            try:
                e["laengen"].append((int(n), "um" if x[0] in "+-" else "auf", float(x.replace(",", "."))))
            except ValueError:
                raise MonkFehler("--laenge erwartet Szene und Sekunden, zum Beispiel: --laenge 3 2.5 oder --laenge 3 +1")
        self.setzen = [(int(n) if n.isdigit() else keine_szene(n, plan), x) for n, x in getattr(a, "setze", None) or []]
        e["tausche"] += [(int(n), t) for n, t in a.tausche or []]
        for n in [*e["weg"], *e["raus"], *(n for n, *_ in [*e["laengen"], *self.setzen]), *(n for x in e["schieben"] for n in (x[0], x[2]) if n), *(n for _, n, *_ in e["einfuegen"] if n),
                  *e["behalten"], *(n for n, _ in e["tausche"]), *(n for x in e["platz"] for n in x), *(n for n, *_ in e["beiwerk"] if n),
                  *(n for n, *_ in [*e["filter"], *e["filter_weg"], *e["effekt"], *e["stabil"]] if n is not None)]:
            self.nr(n)

    def gestaltung_lesen(self):
        """Tempo, Titel, Effekte und Übergänge aus den Schaltern. Merkt sich, ob sich am Aussehen etwas ändert."""
        from . import effekte as ef
        a, e = self.a, self.e
        if a.tempo:
            e["tempo"] = a.tempo
        elif isinstance(e["tempo"], tuple):
            e["tempo"] = 2 / e["tempo"][1] / self.au["tempo"]            # "jede Szene 3 Sekunden": Tempo 1 schneidet im Mittel alle zwei
        if a.titel is not None:
            e["titel"] = a.titel
        e["effekt"] += [(int(n), None if t.lower() in ("aus", "keiner") else ef.finde(ef.SZENENEFFEKT, t, "Effekt")) for n, t in a.effekt or []]
        if a.uebergang:
            *nr, n = a.uebergang
            if len(a.uebergang) > 2:
                raise MonkFehler("--uebergang erwartet NAME oder NR NAME")
            e["uebergang"] = (int(nr[0]) if nr else None, "schnitt" if n.lower() in ("schnitt", "keiner") else ef.finde(ef.UEBERGANG, n, "Übergang"))
        a.stil, a.angleichen, a.neu = a.stil or e["stil"], a.angleichen or e.get("angleichen", False), a.neu or e["neu"]
        if a.regie:
            raise MonkFehler("Eine Handschrift ändert den ganzen Schnitt. Bitte neu bauen: monk mach ORDNER \"...\" --regie " + a.regie)
        self.look = bool(
            a.stil
            or a.filter
            or a.lut is not None
            or getattr(a, "logo", None) is not None
            or getattr(a, "schrift", None) is not None
            or a.angleichen
            or e["filter"]
            or e["filter_weg"]
            or e["uebergang"]
            or e["effekt"]
        )

    def rueckmeldung(self):
        """Sagt, was monk nicht verstanden hat. False, wenn es nichts zu tun gibt."""
        from . import auftrag, verstehen as vs
        a, e = self.a, self.e
        auftrag.merke_unverstanden(e["offen"])
        for s in e["offen"]:
            grund, x, y = e["rat"][s]
            print(f"Das habe ich nicht verstanden und nicht geändert: „{vs.lesbar(s)}“." if not grund else grund, f"Meinst du „{x}“ oder „{y}“?")
        for x in dict.fromkeys(e["schon"]):
            print(x)
        if vs.verstanden({**e, "felder": self.felder, "schon": []}) or a.neu or self.look or getattr(a, "sprecher", None) or self.setzen or a.wortlaut:
            return True
        if e["schon"]:
            return False
        raise MonkFehler("Keine Änderung erkannt. Beispiele: Szene 7 raus, statt Szene 3 die Drehbank, Anfang ruhiger, 45 Sekunden lang, hochkant, Titel Neubau")

    def felder_setzen(self):
        """Neue Werte in den Auftrag schreiben und entscheiden, ob das Video neu gebaut werden muss."""
        from . import bibliothek as bib
        from . import wirkung
        from .auftrag import LEER, stelle_ein, stelle_schild
        a, e, au, plan, felder = self.a, self.e, self.au, self.plan, self.felder
        if e["saetze"] and au.get("bauart") != "rede":
            raise MonkFehler("Sätze weglassen oder zurückholen geht nur im Sprechvideo. In diesem Video sag: Szene 3 raus")
        for nr, an in e["stabil"]:
            self.platz(nr)["stabil"] = an
        if au.get("bauart"):
            self._eigener_schnitt()
        self.mehr = felder.pop("wirkung", [])
        sekunden = plan["bilder"] / plan["fps"]
        if e["laenge"]:
            art, x = e["laenge"]
            neu = x if art == "auf" else sekunden + x if art == "um" else round(sekunden * x / 5) * 5 if sekunden * x >= 20 else round(sekunden * x)
            if neu < 2:
                raise MonkFehler("Kürzer als 2 Sekunden geht nicht. Sag zum Beispiel: 10 Sekunden lang.")
            felder["dauer_s"] = float(neu)
        if e["pegel"]:
            felder.update(stelle_ein({**au, **felder}, e["pegel"]))
        if e["schild"]:
            felder.update(stelle_schild({**au, **felder}, e["schild"]))
            if not any((felder.get(k) or e[k] or au[k]) and e[k] != "" for k in ("titel", "abspann")):
                raise MonkFehler("Es gibt noch keinen Titel. Sag zum Beispiel: Titel Neubau")
        umgebaut = self._kapitel(au["kapitel"], felder["kapitel"]) if "kapitel" in felder else False
        if felder.get("logo") == "?":
            felder["logo"] = au["logo"] or self.p.logo()
        if getattr(a, "sprecher", None):
            felder["sprecher"] = None if a.sprecher.lower() == "aus" else _sprecher(self.p, a.sprecher)
        if felder.get("musik"):
            felder["musik"] = _neue_musik(self.p, plan, felder["musik"])
        if felder.get("ohne_musik") is False and not au["ohne_musik"] and not felder.get("musik"):
            felder.pop("ohne_musik")
        a.musik_neu = (felder.get("musik", au["musik"]) != au["musik"] and felder.get("musik") != Path(plan["musik"].get("datei") or "").name
                       or felder.get("ohne_musik", au["ohne_musik"]) != au["ohne_musik"])
        felder.update(bib.auswahl_dazu(au, {k: v for k, v in e["felder"].items() if k in ("nur", "ohne", "fotos")}))
        auswahl = any(k in felder and bool(felder[k] or au.get(k)) and felder[k] != au.get(k) for k in ("nur", "ohne", "fotos", "kamera_nur", "kamera_ohne", "musik_passend", "bogen"))
        if self.mehr != ["weg"]:            # sonst räumt wirkung() auf und muss dafür noch wissen, was da war
            wirkung.dazu(au, self.mehr)
        self.bauen = (umgebaut or a.musik_neu or auswahl or felder.get("dauer_s") and abs(felder["dauer_s"] - sekunden) >= .2
                      or felder.get("format") and felder["format"] != plan["format"] or felder.get("fps") and felder["fps"] != plan["fps"])
        if "originalton" in felder:
            au["fest"] = sorted({*au["fest"], "originalton"})
        elif felder.get("ohne_musik") or felder.get("ohne_musik") is False and au["ohne_musik"] and "originalton" not in au["fest"]:
            felder["originalton"] = felder["ohne_musik"]            # der Originalton war nur der Ersatz für die Musik
        if x := felder.pop("geraeusche_db", 0):
            if felder.get("geraeusche") or au["geraeusche"]:
                au["geraeusche_db"] = max(-24, min(12, au["geraeusche_db"] + x))
            else:
                self.fehlt.append("Geräusche auf den Schnitten gibt es noch keine. Sag zum Beispiel: mit Geräuschen auf den Schnitten.")
        for k, gegen in (("stimme_sanft", "stimme_klar"), ("stimme_klar", "stimme_sanft")):         # beides zugleich hebt sich auf
            if felder.get(k) and not au[k]:
                au[gegen] = False
        for k, v in felder.items():
            if k in ("titel", "abspann"):
                e[k] = v or ""
            elif k in LEER:
                au[k] = v
        if self.bauen and not felder.get("dauer_s") and not (au["dauer_s"] and au["dauer_s"] >= sekunden + .5):
            au["dauer_s"] = sekunden                    # gesehen ist gesehen: Die Länge bleibt, auch wenn sie nie genannt war. War nur der Song zu kurz, gilt der Wunsch weiter

    def _kapitel(self, alt, neu):
        """Muss für die neuen Kapitel neu gebaut werden?"""
        from . import kapitel
        if not neu:
            for s in self.plan["plaetze"]:
                s.pop("kapitel", None)
            return False
        if not kapitel.umgebaut(alt, neu):
            return False
        self.a.kapitel_neu = kapitel.braucht_neue_schnitte(alt, neu)
        if all(k.get("dauer_s") for k in neu):
            self.felder["dauer_s"] = sum(k["dauer_s"] for k in neu)
        return True

    def _eigener_schnitt(self):
        """Sprechvideo, Drehbuch und mehrere Kameras: Der Ton gibt den Schnitt vor. Was ihn zerreißen würde, lehnt monk ab, statt das Video neu nach Musik zu bauen."""
        a, e, felder, plan, rede = self.a, self.e, self.felder, self.plan, self.au["bauart"] == "rede"
        befehl = f"monk {'rede' if rede else 'kameras'} ORDNER"
        buch = self.au["bauart"] == "drehbuch"
        if felder.get("kapitel"):
            from . import kapitel
            if kapitel.umgebaut(self.au["kapitel"], felder["kapitel"]):
                raise MonkFehler("Die Kapitel kommen hier aus deinem Text. Schreib dort Überschriften mit # davor, zum Beispiel: # Werkstatt. Dann noch einmal: monk drehbuch ORDNER" if buch else
                                 "In diesem Video gibt der Ton den Schnitt vor, Kapitel kann ich hier nicht anlegen.")
        fremd = (["laenge", "tempo", "anfang_tempo", "ende_tempo", "laengen", "platz"] + ([] if buch else ["szene_wo", "mehr_davon", "nicht_mehr"]) + ["einfuegen"]
                 + (["weg", "tausche"] if rede else ["raus", "schieben"]))
        if buch and e["tempo"] and re.search(r"\blangweilig", " ".join(a.wunsch), re.I):          # das Tempo gibt der Text vor, Wirkung geht trotzdem
            e["tempo"], felder["wirkung"] = None, list(dict.fromkeys([*felder.get("wirkung", []), "effekte", "schnitte", "wow"]))
        if felder.get("wirkung") and not buch:
            raise MonkFehler("Hier läuft der Ton durch, deshalb gehen Zeitlupe und ähnliche Effekte nicht. "
                             "Es geht zum Beispiel: mit tiefen Schlägen auf den Schnitten, Blitz-Übergänge, wärmere Farben.")
        geht_nicht = [k for k in fremd if e[k]] + [
            k for k in ("nur", "ohne", "fotos", "kamera_nur", "kamera_ohne", "dauer_s", "chronologisch", *(() if rede or buch else ("musik", "ohne_musik"))) if felder.get(k)]
        if buch and (geht_nicht or a.neu or felder.get("fps") and felder["fps"] != plan["fps"]):
            raise MonkFehler("Hier gibt dein Text vor, was wann kommt, deshalb bleiben Reihenfolge und Länge. Es geht: Szene 3 austauschen, statt Szene 3 die Drehbank, Farben, Titel, Musik, Format. "
                             "Für alles andere ändere den Text und sag noch einmal: monk drehbuch ORDNER")
        if geht_nicht or a.neu or self.setzen and not buch or felder.get("fps") and felder["fps"] != plan["fps"]:
            raise MonkFehler(
                "In einem Sprechvideo richtet sich der Schnitt nach dem Gesprochenen, das geht hier nicht. "
                "Es geht: Satz 3 raus, Satz 4 wieder rein, Szene 3 raus, Farben, Titel, Untertitel, Musik, Format." if rede else
                f"Hier läuft der Ton durch, deshalb bleiben Reihenfolge und Länge. Es geht: Szene 3 austauschen (andere Kamera), Farben, Titel, Format. "
                f"Länger oder kürzer im Bild: {befehl} --laenge 4")
        if (fmt := felder.pop("format", None)) and fmt != plan["format"]:
            from .formate import masse
            plan["format"] = self.au["format"] = fmt
            plan["groesse"] = masse(fmt, self.au.get("aufloesung"))
        if felder.get("ohne_musik"):
            plan["musik"] = {"datei": None, "ab_s": 0.0, "bpm": 120, "takt_sicher": False}
            self.au.update(ohne_musik=True, musik=None)
        elif felder.get("musik"):
            musik_unter_rede(self.p, plan, _neue_musik(self.p, plan, felder["musik"]))
        for k in ("musik", "ohne_musik"):
            felder.pop(k, None)

    def nur_merken(self):
        """Kleinigkeiten, die kein neues Bild brauchen: Szene behalten, Ausgabe fürs fertige Video. True, wenn damit alles getan ist."""
        from . import verstehen as vs
        from .auftrag import AUSGABE
        from .projekt import schreibe_json
        a, e, au = self.a, self.e, self.au
        nur = {k for k, v in e.items() if k not in ("offen", "rat", "klar", "schon", "felder") and v not in (None, [], {}, False)}
        nur |= {"wirkung"} if self.mehr else set()
        nur |= {k for k in self.felder if self.felder[k] != self.alt["auftrag"].get(k)}
        self.behalte()
        if a.wortlaut or not (nur and nur <= {"behalten", "aufloesung", "ausgabe"} and a.vorschau and not self.look and not a.neu or nur == {"behalten"}):
            return False
        schreibe_json(self.p.eigen / "plaene" / f"plan_v{self.plan['version']:03}.json", self.plan)
        if e["behalten"]:
            print(f"{vs.nenne(e['behalten'])} bleibt so." if len(e["behalten"]) == 1 else f"{vs.nenne(e['behalten'])} bleiben so.")
        if "aufloesung" in nur:
            print(f"Das fertige Video wird {'4K' if au['aufloesung'] == 2160 else 'Full HD'}, die Vorschau bleibt klein.")
        if "ausgabe" in nur:
            print(f"Beim fertigen Video zählt: {AUSGABE[au['ausgabe']]}. Die Vorschau bleibt, wie sie ist.")
        return True

    # --- Umsetzen -------------------------------------------------------------
    def material(self):
        from . import material, regel
        self.augen = bildmodell_von(self.a)
        self.clips, _ = material.einlesen(self.p, self.augen, melde, fotos=self.au.get("fotos") or None)
        self.r, self.m = regel.lade(), musikdaten(self.p, self.plan)
        self.plan["hinweise"], self.ton = [], {c.name: c.info["ton"] for c in self.clips}
        self.vorher = _wahl_von(self.au)

    def aussehen(self):
        """Stil, Farben, Übergänge und Szeneneffekte"""
        from . import fassung, plan as pl
        a, e, au, plan = self.a, self.e, self.au, self.plan
        if a.stil:       # neuer Stil ersetzt den alten vollständig
            au.update(filter=[], balken=None)
            tempo, art = au["tempo"], au["uebergang"]
            au.update(uebergang="schnitt")
        _gestaltung(au, a)
        if a.stil:
            au["tempo"] = tempo       # Szenenlängen bleiben, sonst gingen Handkorrekturen verloren
            neu, au["uebergang"] = au["uebergang"], art
            e["uebergang"] = e["uebergang"] or (None, neu)
        for nr, was in e["filter_weg"]:
            ziele = [self.platz(nr)] if nr else [au] + [s for s in plan["plaetze"] if s.get("filter")]
            if not any([filter_weg(z, was, au) for z in ziele]):
                self.fehlt.append(("Farbfilter" if was == "alle" else f"Stil {was[5:]}" if was[:5] == "stil:" else fassung.farbe(was.lstrip("-"))) + " ist gar nicht eingeschaltet.")
        for nr, n, v in e["filter"]:
            ziel = au if nr is None else self.platz(nr)
            ziel["filter"] = filter_dazu(ziel.get("filter"), n, v)
        if e["uebergang"]:
            nr, n = e["uebergang"]
            for s in ([self.platz(nr)] if nr else plan["plaetze"][1:]):
                s["uebergang"] = n if nr else fassung.erlaubt(n, s, plan["fps"])
            if nr is None:
                au["uebergang"] = n
        for nr, n in e["effekt"]:
            s = self.platz(nr)
            s["effekt"], s["originalton"] = n, self.mit_ton(s, n)
        pl._farbangleich(plan, {c.name: c for c in self.clips})

    def titel_und_ton(self):
        for k in ("titel", "abspann"):
            if self.e[k] is not None:
                self.au[k] = self.e[k] or None
        if self.au["originalton"] != self.alt["auftrag"]["originalton"]:
            for s in self.plan["plaetze"]:
                s["originalton"] = self.mit_ton(s, s.get("effekt"))
            if self.au["originalton"] and not any(self.ton.values()):
                self.fehlt.append("Deine Clips haben keinen Ton.")

    def beiwerk(self):
        """Namen, zweite Bilder, neuer Hintergrund, Farben nach Vorbild. Erst wenn feststeht, welche Szene was zeigt."""
        from . import farbe, plan as pl, zusammen
        au, plan = self.au, self.plan
        for _, was, wert in self.e["beiwerk"]:
            if wert and was == "dazu" and wert.get("szene"):
                self.nr(wert["szene"])
        if {"gruen", "blau"} & self.felder.keys():
            for s in plan["plaetze"]:
                s.pop("hinten", None)
        if isinstance(au.get("vorbild"), (str, int)):
            au["vorbild"] = farbe.lies_vorbild(self.p, self.alt if isinstance(au["vorbild"], int) else plan, self.clips, au["vorbild"])
        self.fehlt += zusammen.trage_ein(self.p, plan, self.clips, self.augen, [(n and self.nr(n), *x) for n, *x in self.e["beiwerk"]])
        if au.get("vorbild") != self.alt["auftrag"].get("vorbild") or au.get("vorbild"):
            pl._farbangleich(plan, {c.name: c for c in self.clips})

    def behalte(self):
        for n in self.e["behalten"]:
            self.platz(n)["fest"] = True

    def ausschluss(self):
        """„Kein Obst mehr“: die Szenen selbst finden, nur sie tauschen und das Motiv auch später meiden"""
        from . import bibliothek as bib, fassung, personen, plan as pl
        au, plan = self.au, self.plan
        for t in self.e["nicht_mehr"]:
            gemeint = lambda s: bool(s) and t.lower() in s.lower()
            alle = pl.szenen_mit(plan, self.clips, self.augen, t)
            if self.augen is not None:          # auch was für dieses Motiv ausgesucht wurde: Vom Drachenclip bliebe sonst der leere Himmel übrig
                alle = sorted({*alle, *(s["nr"] for s in plan["plaetze"] if gemeint(s["suche"]))})
            if not alle:
                sieht = personen.meint_gesichter(t) and personen.gesichter_da(self.clips) is not None
                warum = "" if sieht else f" {personen.FEHLT}." if personen.meint_gesichter(t) else " Ohne Bildmodell kenne ich nur Dateinamen." if self.augen is None else ""
                self.fehlt.append(f"„{t}“ sehe ich in keiner Szene sicher.{warum}"
                                  + " Nenn mir die Nummer, zum Beispiel: Szene 3 austauschen.")
                continue
            f, rest = bib.deute(t, da=lambda x: any(c.merkmale and bib.liegt_in(c.merkmale["wo"], x) for c in self.clips))
            if f and not rest and all(x["art"] in ("ort", "zeit", "tageszeit") for x in f):
                au.update(bib.auswahl_dazu(au, {"ohne": f}))
            elif t not in au["meiden"]:
                au["meiden"] = [*au["meiden"], t]
            au["szenen"] = [s for s in au["szenen"] if not gemeint(s["suche"])]
            for n in alle:
                self.platz(n)["suche"] = None if gemeint(self.platz(n)["suche"]) else self.platz(n)["suche"]
            fest = [n for n in alle if self.platz(n).get("fest")]
            pl.tausche(plan, [n for n in alle if n not in fest], self.clips, self.m, self.augen, regel=self.r)
            if fest:
                self.fehlt.append(f"{fassung.nenne(fest)} zeigt „{t}“ weiter, denn die hast du festgehalten.")
            if noch := [n for n in pl.szenen_mit(plan, self.clips, self.augen, t) if n not in fest]:
                self.fehlt.append(f"Für {fassung.nenne(noch)} gibt es im Material nichts ohne „{t}“.")

    def mehr_davon(self):
        """„Mehr Marschkapelle“: zusätzliche Szenen mit dem Motiv, der Rest bleibt"""
        from . import plan as pl
        for wo, t in self.e["mehr_davon"]:
            self._wieder_erlaubt(t)
            z = pl.mehr_davon(self.plan, self.clips, self.m, self.augen, t, wo, self.r)
            if z is None:
                self.fehlt.append(f"„{t}“ finde ich im Material nicht sicher, deshalb ist es nicht mehr geworden." + (" Ohne Bildmodell kenne ich nur Dateinamen." if self.augen is None else ""))
            elif z[0] == z[1]:
                self.fehlt.append(f"Mehr gute Stellen mit „{t}“ gibt es im Material nicht.")
            else:
                self.fehlt.append(f"„{t}“ kommt jetzt in {z[1]} statt {z[0]} Szenen vor." if z[0] else f"„{t}“ kommt jetzt in {'einer Szene' if z[1] == 1 else f'{z[1]} Szenen'} vor.")
                if not any(t.lower() in s["suche"].lower() for s in self.au["szenen"]):
                    self.au["szenen"] = [*self.au["szenen"], {"wo": "ueberall", "suche": t}]

    def _wieder_erlaubt(self, text):
        self.au["meiden"] = [x for x in self.au["meiden"] if x.lower() not in text.lower()]

    def szenen(self):
        """Einzelne Szenen tauschen, solange die Nummern noch gelten"""
        from . import fassung, laenge, plan as pl, regisseur
        e, au, plan, clips = self.e, self.au, self.plan, self.clips
        for x, y in e["platz"]:
            fassung.vertausche(plan, self.nr(x), self.nr(y), clips)
        if au.get("bauart") == "kameras":
            from . import kameras
            for n, t in [*((n, None) for n in dict.fromkeys(e["weg"])), *e["tausche"]]:
                kameras.andere(plan, clips, self.nr(n), t)
            e = {**e, "weg": [], "tausche": []}
        if e["weg"]:
            pl.tausche(plan, [self.nr(n) for n in dict.fromkeys(e["weg"])], clips, self.m, self.augen, regel=self.r)
        for n, t in e["tausche"]:
            self._wieder_erlaubt(t or "")
            pl.tausche(plan, [self.nr(n)], clips, self.m, self.augen, suche=t, regel=self.r)
        for wo, t in e["szene_wo"]:
            self._wieder_erlaubt(t)
            bisher = {s["suche"] for s in au["szenen"] if s["wo"] == wo}
            au["szenen"] = [s for s in au["szenen"] if s["wo"] != wo] + [{"wo": wo, "suche": t}]
            if wo == "hoehepunkt":
                pl.tausche(plan, [regisseur.gipfel(plan)], clips, self.m, self.augen, suche=t, regel=self.r)
                continue
            ziele = []
            for n in range(1, self.anzahl + 1) if wo == "anfang" else range(self.anzahl, 0, -1):
                if ziele and self.platz(n)["suche"] not in bisher:
                    break
                ziele.append(n)
            pl.tausche(plan, ziele, clips, self.m, self.augen, suche=t, regel=self.r)
        for n, x in self.setzen:
            laenge.setze(plan, clips, self.nr(n), x)
        self.behalte()

    def reihenfolge(self):
        """Weglassen, Längen und Verschieben. Danach gelten andere Nummern."""
        from . import bibliothek as bib, laenge
        e, plan, zeitlich = self.e, self.plan, None
        if self.felder.get("chronologisch"):         # dieselben Bilder, nur nach Aufnahmezeit geordnet
            rang = {self.clips[i].name: r for r, i in enumerate(bib.reihenfolge(self.clips))}
            zeitlich = [s["nr"] for s in sorted(plan["plaetze"], key=lambda s: (rang.get(s["quelle"], 0), s["ab_s"]))]
        nr_ = self.nr
        anker = [(wohin, self.platz(n) if n else {}, was, s) for wohin, n, was, s in e["einfuegen"]]
        if any(nr_(n) in {nr_(x) for x in e["raus"]} for _, n, *_ in e["einfuegen"] if n):
            raise MonkFehler("Einfügen und Entfernen passen hier nicht zusammen. Sag es bitte nacheinander.")
        for k, (_, s, *_) in enumerate(anker):
            s["anker"] = [*s.get("anker", []), k]       # die Nummern ändern sich gleich, die Marke wandert mit
        if e["raus"] or e["laengen"] or e["schieben"] or zeitlich:
            doppelt = {nr_(n) for n in e["raus"]} & {nr_(n) for n in [*e["weg"], *(n for n, _ in e["tausche"])]}
            laenge.aendere(plan, self.clips, self.m, [nr_(n) for n in e["raus"] if nr_(n) not in doppelt], [(nr_(n), *x) for n, *x in e["laengen"]],
                           [(nr_(n), wohin, z and nr_(z)) for n, wohin, z in e["schieben"]], folge=zeitlich)
            if self.bauen and not e["laenge"] and not e["felder"].get("dauer_s"):
                self.au["dauer_s"] = plan["bilder"] / plan["fps"]
        for k, (wohin, _, was, s) in enumerate(anker):
            n = 0 if wohin == "anfang" else len(plan["plaetze"]) if wohin == "ende" else next(s["nr"] for s in plan["plaetze"] if k in s.get("anker", [])) - (wohin == "vor")
            self._wieder_erlaubt(was or "")
            if warum := laenge.fuege_ein(plan, self.clips, self.m, self.augen, n, was, s, self.r):
                self.fehlt.append(warum)
            elif self.bauen and not e["laenge"] and not e["felder"].get("dauer_s"):
                self.au["dauer_s"] = plan["bilder"] / plan["fps"]
        for s in plan["plaetze"]:
            s.pop("anker", None)
        if e["saetze"]:
            from . import rede
            rede.umschneiden(self.p, plan, self.clips, e["saetze"], melde)

    def tempo(self):
        """Neues Tempo oder „alles neu“: neues Raster, bekannte Szenen wieder einsetzen"""
        import copy
        from . import fassung, plan as pl
        e, au, plan, r = self.e, self.au, self.plan, self.r
        if not (e["tempo"] or e["anfang_tempo"] or e["ende_tempo"] or self.a.neu):
            return
        if e["tempo"]:
            au["tempo"] = round(max(.3, min(2.5, au["tempo"] * e["tempo"])), 3)
        for f in ("anfang", "ende"):
            au["tempo_" + f] = round(max(.3, min(2.5, au.get("tempo_" + f, 1) * (e[f + "_tempo"] or 1))), 3)
        if self.a.neu:       # sonst fände die Auswahl genau dieselben Stellen wieder
            plan.setdefault("gesperrt", []).extend({"quelle": s["quelle"], "ab_s": s["ab_s"], "dauer_s": round((s["bis"] - s["von"]) / plan["fps"], 3)}
                                                   for s in plan["plaetze"] if not s.get("fest"))
        if not self.bauen:
            davor, plan["plaetze"] = copy.deepcopy(plan), []
            pl.fuelle(plan, self.clips, self.m, au, self.augen, r)
            fassung.uebernimm(davor, plan, self.clips, self.m, self.augen, r, self.a.neu)
            plan["umbau"] = [x for x in plan.get("umbau") or [] if x.endswith("entfernt")]      # die Längen gibt jetzt das neue Tempo vor

    def wirkung(self):
        """„Mehr Effekte“, „es fehlt der Wow-Moment“: auf die Szenen legen, wie sie jetzt stehen. Bei einem Neubau macht das mach()."""
        from . import wirkung
        if self.mehr == ["weg"]:
            if not wirkung.nimm_weg(self.plan, self.clips):
                self.fehlt.append("Von mir gesetzte Effekte gibt es in diesem Video keine. Nenn mir die Szene, zum Beispiel: Szene 3 ohne Effekt.")
        elif not self.bauen and (self.mehr or self.e["tempo"] or self.e["anfang_tempo"] or self.e["ende_tempo"] or self.a.neu):      # neues Tempo, neue Plätze
            self.fehlt += wirkung.setze(self.plan, self.clips)

    def unveraendert(self):
        ohne = lambda x: {k: v for k, v in x.items() if k not in ("hinweise", "version", "erfahrung", "umbau")}
        return not self.bauen and ohne(self.plan) == ohne(self.alt)

    def lernen(self):
        """Eine Korrektur sagt etwas über den Geschmack. Das merkt sich das Gedächtnis."""
        if not self.plan.get("erfahrung"):
            return
        from . import gedaechtnis as gd
        vorher, nachher = self.vorher, _wahl_von(self.au)
        if self.plan["erfahrung"].get("wahl", {"tempo": 1}).get("tempo") is None:        # das Tempo kam aus korrigierten Timelines, nicht aus dieser Wahl
            vorher, nachher = vorher | {"tempo": None}, nachher | {"tempo": None}
        geaendert = [d for d in nachher if vorher[d] and nachher[d] and vorher[d] != nachher[d]]
        if geaendert:
            with gd.offen() as g:
                for d in geaendert:
                    gd.korrektur(g, self.p.wurzel, self.plan, d, vorher[d], nachher[d])
        self.plan["erfahrung"].update(wahl=nachher, versuch=None, gewuenscht=sorted({*self.plan["erfahrung"].get("gewuenscht", []), *geaendert}))


def aendere(a):
    import copy
    from . import fassung, warum, wissen, wortlaut
    texte, wunsch = wortlaut.trenne(" ".join(a.wunsch))
    a.wortlaut, gesagt = [*(getattr(a, "wortlaut", None) or []), *texte], " ".join(a.wunsch)
    a.wunsch = [wunsch] if wunsch else []
    fragen, rest = warum.trenne(wunsch)
    if fragen:          # "Warum Szene 5?" ändert nichts, steht aber oft vor einem Wunsch
        from .projekt import Projekt
        print("\n".join(warum.antworte(Projekt(a.ordner).plan_laden(a.version), fragen)))
        a.wunsch = [rest] if rest else []
        if not rest and not a.wortlaut:
            return 0
    w = _Aenderung(a)
    w.gestaltung_lesen()
    if not w.rueckmeldung():
        return 0
    w.alt = copy.deepcopy(w.plan)
    w.plan.pop("umbau", None)
    w.felder_setzen()
    if w.nur_merken():
        return 0
    w.material()
    if a.wortlaut:
        w.fehlt += wortlaut.verbessere(w.plan, wissen.untertitel(w.plan, w.clips), a.wortlaut)
    if w.look:
        w.aussehen()
    w.titel_und_ton()
    w.ausschluss()
    w.szenen()
    w.beiwerk()
    w.mehr_davon()
    w.reihenfolge()
    w.tempo()
    w.wirkung()
    if w.unveraendert():
        print(" ".join(w.fehlt) or "Das ist schon so, ich ändere nichts.")
        return 0
    w.lernen()
    w.plan["hinweise"] += w.fehlt
    if w.bauen:
        rueck = _neubau(a, w.p, w.plan, w.augen, w.alt["auftrag"])
        w.plan = w.p.plan_laden()
    else:
        rueck = fertig_rechnen(w.p, w.clips, w.plan, a.vorschau)
    from . import pruefen
    if bild := pruefen.vergleich(w.p, w.alt, w.plan):
        print(f"Vorher und nachher: {bild}")
    satz = fassung.satz(w.alt, w.plan)
    print(satz)
    from . import tagebuch
    tagebuch.halte_fest("aenderung", w.p.wurzel, w.plan["version"], " ".join(filter(None, [f"„{gesagt}“." if gesagt else "", satz])))
    return rueck
