"""monk: Kommandozeile."""
import argparse
import json
import os
import re
import shutil
import sys
import time
import traceback
import unicodedata
from pathlib import Path

from . import MonkFehler, __version__, aufraeumen, ki
from .formate import MASSE, RATEN, waehle, waehle_rate


def melde(*a):
    print(*a, file=sys.stderr, flush=True)


def _augen(aus, sag=None):
    """Bildmodell, oder None mit klarer Ansage. Ohne Modell zählt der Dateiname."""
    if aus or os.environ.get("MONK_OHNE_BILDMODELL"):
        return None
    from .sehen import Augen
    try:
        Augen.laden(sag or melde)
        return Augen()
    except Exception as f:
        (sag or melde)(f"Bildmodell nicht verfügbar ({type(f).__name__}). Ich arbeite ohne Bildverständnis weiter: Dateinamen, Schärfe und Bewegung zählen.")
        return None


def _augen_von(a):
    return a.augen if hasattr(a, "augen") else _augen(a.ohne_bildmodell)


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


def _musik_wahl(p, wunsch):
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


def _musikdaten(p, plan):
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
    if a.angleichen:
        au["farbangleich"] = True


def _ausgabe(plan, ziel):
    """Schalter vor Wunsch im Auftrag vor persönlicher Vorgabe (MONK_AUSGABE) vor bester Qualität"""
    from .rendern import ZIELE
    z = ziel or plan["auftrag"].get("ausgabe") or os.environ.get("MONK_AUSGABE") or "standard"
    z = {"qualitaet": "standard", "qualität": "standard"}.get(z.lower(), z.lower())
    if z not in ZIELE:
        raise MonkFehler(f"Ausgabe \"{z}\" kenne ich nicht. Vorhanden: qualitaet, {', '.join(ZIELE)}")
    return z


def _fertig(p, clips, plan, vorschau, ziel=None, nummern=True):
    unter = isinstance(plan.get("auftrag"), dict) and plan["auftrag"].get("untertitel")        # von Hand geänderte Pläne prüft erst rendere
    if unter and not any(c.gesprochen for c in clips):
        plan["hinweise"] = [*plan.get("hinweise", []), f"Untertitel brauchen den Text dazu. Einmal ausführen: monk mitschreiben {p.wurzel}"]
    elif unter:
        from .wissen import untertitel
        if not untertitel(plan, clips):
            plan["hinweise"] = [*plan.get("hinweise", []), "An den gewählten Stellen spricht niemand, deshalb gibt es keine Untertitel."]
    from . import pruefen, rendern, timeline
    from .effekte import filterkette
    from .plan import pruefe, setze_aufloesung
    fehler = pruefe(plan, clips)                         # Fehler melden, bevor eine neue Version entsteht
    if fehler:
        raise MonkFehler("Der Schnittplan ist fehlerhaft:\n- " + "\n- ".join(fehler))
    setze_aufloesung(plan, clips)
    filterkette(plan["auftrag"].get("filter", []))
    m = _musikdaten(p, plan)
    if plan["auftrag"].get("lut"):
        p.lut(plan["auftrag"]["lut"])
    ziel = _ausgabe(plan, ziel)
    plan["version"] = p.naechste_nummer()
    video = rendern.rendere(p, clips, plan, vorschau, melde, ziel, nummern)
    pfad = p.plan_speichern(plan)           # erst jetzt: Nach einem Fehler oder Abbruch bleibt keine Fassung ohne Video zurück
    melde("Prüfe das Ergebnis ...")
    b = pruefen.pruefe_video(p, plan, video, m)
    exporte = timeline.exportiere(p, plan, clips)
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
    print(f"\nVideo:       {video}\nKontaktbogen: {b['bogen']}\nPlan:        {pfad}\nTimeline:    {exporte[0]}")
    p.pfad("berichte", f"bericht_v{plan['version']:03}.json").write_text(
        json.dumps({"video": str(video), **b, "plan_hinweise": plan["hinweise"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if b["bestanden"] else 3


def mach(a):
    from . import auftrag, material, musik, plan as pl, regel
    from .projekt import Projekt, lies_text
    t0, p = time.time(), Projekt(a.ordner)
    text = " ".join(a.auftrag).strip()
    datei = p.wurzel / "auftrag.txt"
    fertig = getattr(a, "fertiger_auftrag", None)
    if fertig:
        text = fertig[1] or "Gespräch"
    if not text and datei.exists():
        text = lies_text(datei).strip()
    if not text:
        raise MonkFehler("Es fehlt der Auftrag. Beispiel: monk mach meinordner \"60 Sekunden, am Anfang die Werkstatt, am Ende das fertige Teil\"")
    augen = _augen_von(a)
    clips, probleme = material.einlesen(p, augen, melde)
    tags = material.etiketten(clips, augen)
    material.speichere_uebersicht(p, clips, tags)
    au, wer = (fertig[0], "aus dem Gespräch") if fertig else auftrag.verstehe(text, tags, [f.name for f in p.musik()], melde)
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
    au["musik_ab"] = a.musik_ab
    _gestaltung(au, a)
    if a.uebergang:
        from . import effekte as ef
        au["uebergang"] = "schnitt" if a.uebergang.lower() in ("schnitt", "keiner") else ef.finde(ef.UEBERGANG, a.uebergang, "Übergang")
    if au.get("fotos") and not any(c.info.get("foto") for c in clips):
        clips, probleme = material.einlesen(p, augen, melde, fotos=True)
        material.speichere_uebersicht(p, clips, material.etiketten(clips, augen))
    stumm = au.get("ohne_musik") and not a.musik          # ein ausdrücklich genannter Song geht vor
    songs, hinweise, alle = ([], [], False) if stumm else _musik_wahl(p, a.musik or au["musik"])
    wunschlaenge, f, folge = au["dauer_s"] or min(60.0, max(8.0, sum(c.info["dauer"] for c in clips) * .8)), None, None
    au["ohne_musik"] = bool(stumm)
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
    print(f"Verstanden ({wer}): " + json.dumps({k: v for k, v in au.items() if v not in (None, [], {}, False) and (k[:6] != "tempo_" or v != 1)}, ensure_ascii=False))
    plan = pl.baue(clips, m, au, augen, regel.lade(), slots=getattr(a, "slots", None), slots_fps=getattr(a, "slots_fps", None))
    plan["text"] = text
    plan["erfahrung"] = notizen
    plan["musik"]["datei"] = p.rel(f) if f else None
    if folge:
        plan["musik"]["folge"] = folge
    plan["hinweise"] = probleme + hinweise + plan["hinweise"]
    if f and not m["takt_sicher"]:
        plan["hinweise"].append("Kein klarer Takt in der Musik, schneide auf ein festes Raster.")
    if hasattr(a, "uebernimm"):         # Neubau nach einer Änderung: gute Szenen behalten
        a.uebernimm(plan, clips, m, augen)
    if p.bilder() and not any(c.info.get("foto") for c in clips):
        plan["hinweise"].append(f"{len(p.bilder())} Fotos im Ordner sind nicht dabei. Mit \"auch die Fotos\" werden sie zu ruhigen kurzen Clips.")
    if a.nur_plan:
        if au.get("lut"):
            p.lut(au["lut"])
        print(f"Plan: {p.plan_speichern(plan)}")
        for h in plan["hinweise"]:
            print(f"Hinweis: {h}")
        return 0
    r = _fertig(p, clips, plan, a.vorschau, nummern=not a.ohne_nummern)
    if a.zweiter_blick:
        try:
            neu = _urteil(p, clips, plan, augen, a.vorschau)
            r = r if neu is None else neu
        except MonkFehler as f:       # das fertige Video von oben bleibt gültig
            print(f"Hinweis: {f}")
    print("Bewerten: monk bewerte ORDNER 1-5 \"was gut oder schlecht war\"")
    print(f"Fertig nach {time.time() - t0:.0f} s.")
    return r


def _keine_szene(nr, plan):
    raise MonkFehler(f"Szene {nr} gibt es nicht. Das Video hat {len(plan['plaetze'])} Szenen.")


def _erfahrung(p, clips, m, au, a, text):
    """Füllt nur, was der Nutzer offen gelassen hat, mit dem, was sich bei dieser Art Video bewährt hat."""
    from . import gedaechtnis as gd
    fmt = au["format"] or ("9:16" if sum(c.info["hoehe"] > c.info["breite"] for c in clips) > .6 * len(clips) else "16:9")
    dauer = min(au["dauer_s"] or 60, m["dauer"])
    k, g = gd.kontext(au, dauer, fmt, a.art, text), gd.lade()
    gesetzt = {d for d, ja in (("tempo", au["tempo"] != 1 or au["ein_take"]), ("einstieg", au["tempo_anfang"] != 1 or au["ein_take"]),
                               ("uebergang", au["uebergang"] != "schnitt" or a.uebergang or (not getattr(a, "fertiger_auftrag", None) and "schnitt" in text.lower())), ("look", au["filter"] or au["stil"] or au.get("lut") or a.filter)) if ja}
    if au["stil"] or au["regie"]:
        gesetzt |= {"tempo", "uebergang"}
    gesetzt |= set(au.get("fest") or []) | set(getattr(a, "fest", ()))        # ausdrücklich verlangt, auch wenn es der Standard ist
    wahl, gruende, versuch = gd.empfehle(g, k, gesetzt, a.sicher) if not a.ohne_erfahrung else (dict(gd.STANDARD), [], None)
    if "tempo" not in gesetzt:
        au["tempo"] = gd.OPTIONEN["tempo"][wahl["tempo"]]
    if "einstieg" not in gesetzt:
        au["tempo_anfang"] = gd.OPTIONEN["einstieg"][wahl["einstieg"]]
    if "uebergang" not in gesetzt:
        au["uebergang"] = wahl["uebergang"]
    if "look" not in gesetzt:
        au["filter"] = [list(f) for f in gd.OPTIONEN["look"][wahl["look"]]]
    print(f"Videoart: {gd.k_text(k)}")
    for t in gruende:
        print("  " + t)
    for n in gd.notizen(g, k):
        print(f"  Merksatz: {n['text']}")
    if g["belege"] and not a.ohne_erfahrung and not a.nur_plan:
        with gd.offen() as neu:
            gd.gelaufen(neu, versuch)
    return {"kontext": k, "wahl": _wahl_von(au), "versuch": versuch, "gewuenscht": sorted(getattr(a, "gewuenscht", gesetzt))}


def _wahl_von(au):
    """Was wirklich im Video steckt, in den Stufen des Gedächtnisses. Unbekanntes bleibt None und wird nicht bewertet."""
    from . import gedaechtnis as gd
    return {"tempo": gd.stufe("tempo", au["tempo"]), "einstieg": gd.stufe("einstieg", au.get("tempo_anfang", 1)),
            "uebergang": au["uebergang"] if au["uebergang"] in gd.OPTIONEN["uebergang"] else None, "look": gd.look_von(au.get("filter", []))}


def bewerte(a):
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
    print(f"Gemerkt für: {gd.k_text(plan['erfahrung']['kontext'])}")
    for d, n in noten.items():
        w = plan["erfahrung"]["wahl"].get(d)
        if w:
            print(f"  {gd.NAME[d]} \"{w}\": Note {n:.0f}")
    if not noten:
        print("  Als Gesamtnote abgelegt, keinem einzelnen Bereich gutgeschrieben.\n  Nenne gern, was gut oder schlecht war: Tempo, Anfang, Übergänge, Farben.")
    eintrag = max((b for b in g["belege"] if b["quelle"] == "note"), key=lambda b: g["belege"].index(b))
    for x in gd.vorschlaege(g):
        if eintrag["nr"] in x["aus"]:
            print(f"Vorschlag: {x['text']} Annehmen: monk gedaechtnis --annehmen {x['nr']}")
    return 0


def vorbild(a):
    from . import gedaechtnis as gd
    video = Path(a.video).expanduser()
    gd.lade()                                  # kaputtes Gedächtnis vor dem langen Messen melden
    v = gd.vermesse(video, melde)
    with gd.offen() as g:
        v, k = gd.vorbild(g, video, " ".join(a.grund), a.art, a.schlecht, melde, v)
    print(f"Vermessen: {v['dauer']} s, {v['schnitte']} Schnitte, im Mittel {v['laenge_im_mittel']} s je Einstellung"
          + (f", {v['auf_dem_schlag']:.0%} der Schnitte auf dem Schlag" if v["auf_dem_schlag"] is not None else ""))
    print(f"Farben: Sättigung {v['saettigung']}, Kontrast {v['kontrast']}, Wärme {v['waerme']}")
    print("Eingeordnet als: " + ", ".join(f"{gd.NAME[d]} {o}" for d, o in v["wahl"].items()) + f"\nGemerkt für: {gd.k_text(k)}. Das Video selbst wird nicht gespeichert.")
    return 0


def merke(a):
    from . import gedaechtnis as gd
    with gd.offen() as g:
        n = gd.merke(g, " ".join(a.text), a.art)
    print(f"Gemerkt als Nr. {n}.")
    return 0


def gedaechtnis(a):
    from . import gedaechtnis as gd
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


def _nummern(texte):
    return [int(n) for t in texte or [] for n in re.findall(r"\d+", t)]


def deute_aenderung(text, lieder=(), anzahl=None):
    """Einfache deutsche Änderungswünsche -> feste Felder. Unverstandenes steht in "offen", nie geraten."""
    from .verstehen import aenderung
    return aenderung(text, lieder, anzahl)


GEGEN = {"belichtung": "dunkler", "dunkler": "belichtung", "warm": "kuehl", "kuehl": "warm", "saettigung": "entsaettigt", "entsaettigt": "saettigung", "schaerfe": "unschaerfe", "unschaerfe": "schaerfe"}


def _filter_dazu(liste, n, v):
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


def _filter_weg(ziel, was, au):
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
    from . import fassung, regel
    au, alt_ab = plan["auftrag"], plan["auftrag"].get("musik_ab")
    ns = parser().parse_args(["mach", a.ordner] + (["--vorschau"] if a.vorschau else []))
    ns.augen, ns.ohne_bildmodell, ns.sicher = augen, a.ohne_bildmodell, True
    ns.fertiger_auftrag = (json.loads(json.dumps(au)), plan.get("text") or "Änderung")
    ns.fest = {"tempo", "einstieg", "uebergang", "look"}        # steht alles schon fest, das Gedächtnis mischt sich nicht mehr ein
    ns.gewuenscht = (plan.get("erfahrung") or {}).get("gewuenscht", [])      # fest heißt nicht gewünscht: nur Gewünschtes bekommt später die Note
    ns.art = ((plan.get("erfahrung") or {}).get("kontext") or {}).get("art")
    if not a.musik_neu:         # von Hand geänderte Längen überleben ein neues Format
        ns.slots = [(s["von"], s["bis"], s.get("stufe", "mittel")) for s in plan["plaetze"]]
        ns.slots_fps = plan["fps"]
    ns.musik_ab = alt_ab if alt_ab is not None else None if a.musik_neu or plan["musik"].get("folge") or not plan["musik"].get("datei") else plan["musik"]["ab_s"]

    def uebernimm(neu, clips, m, augen):
        neu["auftrag"]["musik_ab"] = alt_ab
        fassung.uebernimm(plan, neu, clips, m, augen, regel.lade(), a.neu, war)
        gleich = fassung.gleich_geschnitten(plan, neu)
        neu["umbau"] = [x for x in plan.get("umbau") or [] if gleich or x.endswith("entfernt")]
    ns.uebernimm = uebernimm
    return mach(ns)


def aendere(a):
    import copy
    from . import bibliothek as bib, effekte as ef, fassung, laenge, material, plan as pl, regel, verstehen as vs
    from .auftrag import LEER, stelle_ein
    from .projekt import Projekt, schreibe_json
    p = Projekt(a.ordner)
    plan = p.plan_laden(a.version)
    e = deute_aenderung(" ".join(a.wunsch), [f.name for f in p.musik()], len(plan["plaetze"]))
    felder = {**e["felder"], **{k: getattr(a, k) for k in ("format", "fps") if getattr(a, k)}, **getattr(a, "felder", {})}        # felder: geänderte Auftragsfelder aus dem freien Gespräch
    anzahl = len(plan["plaetze"])

    def nr_(n):
        return n + 1 + anzahl if -anzahl <= n < 0 else n if 1 <= n <= anzahl else _keine_szene(n, plan)
    platz = lambda n: plan["plaetze"][nr_(n) - 1]
    e["weg"] += _nummern(a.weg)
    e["raus"] += _nummern(getattr(a, "raus", None))
    for n, x in getattr(a, "laenge", None) or []:
        try:
            e["laengen"].append((int(n), "um" if x[0] in "+-" else "auf", float(x.replace(",", "."))))
        except ValueError:
            raise MonkFehler("--laenge erwartet Szene und Sekunden, zum Beispiel: --laenge 3 2.5 oder --laenge 3 +1")
    setzen = [(int(n) if n.isdigit() else _keine_szene(n, plan), x) for n, x in getattr(a, "setze", None) or []]
    e["tausche"] += [(int(n), t) for n, t in a.tausche or []]
    for n in [*e["weg"], *e["raus"], *(n for n, *_ in [*e["laengen"], *setzen]), *(n for x in e["schieben"] for n in (x[0], x[2]) if n), *e["behalten"], *(n for n, _ in e["tausche"]), *(n for x in e["platz"] for n in x), *(n for n, *_ in [*e["filter"], *e["filter_weg"], *e["effekt"]] if n is not None)]:
        nr_(n)          # falsche Nummern melden, bevor etwas geändert ist
    au = plan["auftrag"] = {**json.loads(json.dumps(LEER)), **plan["auftrag"]}      # Pläne aus älteren Versionen ergänzen
    if a.tempo:
        e["tempo"] = a.tempo
    elif isinstance(e["tempo"], tuple):
        e["tempo"] = 2 / e["tempo"][1] / au["tempo"]            # "jede Szene 3 Sekunden": Tempo 1 schneidet im Mittel alle zwei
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
    look = bool(a.stil or a.filter or a.lut is not None or a.angleichen or e["filter"] or e["filter_weg"] or e["uebergang"] or e["effekt"])
    for s in e["offen"]:
        grund, x, y = e["rat"][s]
        print(f"Das habe ich nicht verstanden und nicht geändert: „{vs.lesbar(s)}“." if not grund else grund, f"Meinst du „{x}“ oder „{y}“?")
    for x in dict.fromkeys(e["schon"]):
        print(x)
    if not (vs.verstanden({**e, "felder": felder, "schon": []}) or a.neu or look or getattr(a, "sprecher", None) or setzen):
        if e["schon"]:
            return 0
        raise MonkFehler("Keine Änderung erkannt. Beispiele: Szene 7 raus, statt Szene 3 die Drehbank, Anfang ruhiger, 45 Sekunden lang, hochkant, Titel Neubau")
    alt = copy.deepcopy(plan)
    plan.pop("umbau", None)
    # --- Was den ganzen Aufbau verschiebt
    sekunden = plan["bilder"] / plan["fps"]
    if e["laenge"]:
        art, x = e["laenge"]
        neu = x if art == "auf" else sekunden + x if art == "um" else round(sekunden * x / 5) * 5 if sekunden * x >= 20 else round(sekunden * x)
        if neu < 2:
            raise MonkFehler("Kürzer als 2 Sekunden geht nicht. Sag zum Beispiel: 10 Sekunden lang.")
        felder["dauer_s"] = float(neu)
    if e["pegel"]:
        felder.update(stelle_ein({**au, **felder}, e["pegel"]))
    if getattr(a, "sprecher", None):
        felder["sprecher"] = None if a.sprecher.lower() == "aus" else _sprecher(p, a.sprecher)
    if felder.get("musik"):
        felder["musik"] = _neue_musik(p, plan, felder["musik"])
    if felder.get("ohne_musik") is False and not au["ohne_musik"] and not felder.get("musik"):
        felder.pop("ohne_musik")
    a.musik_neu = felder.get("musik", au["musik"]) != au["musik"] and felder.get("musik") != Path(plan["musik"].get("datei") or "").name or felder.get("ohne_musik", au["ohne_musik"]) != au["ohne_musik"]
    felder.update(bib.auswahl_dazu(au, {k: v for k, v in e["felder"].items() if k in ("nur", "ohne", "fotos")}))
    auswahl = any(k in felder and bool(felder[k] or au.get(k)) and felder[k] != au.get(k) for k in ("nur", "ohne", "fotos"))
    bauen = a.musik_neu or auswahl or felder.get("dauer_s") and abs(felder["dauer_s"] - sekunden) >= .2 or felder.get("format") and felder["format"] != plan["format"] or felder.get("fps") and felder["fps"] != plan["fps"]
    if "originalton" in felder:
        au["fest"] = sorted({*au["fest"], "originalton"})
    elif felder.get("ohne_musik") or felder.get("ohne_musik") is False and au["ohne_musik"] and "originalton" not in au["fest"]:
        felder["originalton"] = felder["ohne_musik"]            # der Originalton war nur der Ersatz für die Musik
    for k, v in felder.items():
        if k in ("titel", "abspann"):
            e[k] = v or ""
        elif k in LEER:
            au[k] = v
    if bauen and not felder.get("dauer_s") and not (au["dauer_s"] and au["dauer_s"] >= sekunden + .5):
        au["dauer_s"] = sekunden                    # gesehen ist gesehen: Die Länge bleibt, auch wenn sie nie genannt war. War nur der Song zu kurz, gilt der Wunsch weiter
    # --- Kleinigkeiten, die kein neues Bild brauchen
    nur = {k for k, v in e.items() if k not in ("offen", "rat", "klar", "schon", "felder") and v not in (None, [], {}, False)} | {k for k in felder if felder[k] != alt["auftrag"].get(k)}
    for n in e["behalten"]:
        platz(n)["fest"] = True
    if nur and nur <= {"behalten", "aufloesung", "ausgabe"} and a.vorschau and not look and not a.neu or nur == {"behalten"}:
        schreibe_json(p.eigen / "plaene" / f"plan_v{plan['version']:03}.json", plan)
        if e["behalten"]:
            print(f"{vs.nenne(e['behalten'])} bleibt so." if len(e["behalten"]) == 1 else f"{vs.nenne(e['behalten'])} bleiben so.")
        if "aufloesung" in nur:
            print(f"Das fertige Video wird {'4K' if au['aufloesung'] == 2160 else 'Full HD'}, die Vorschau bleibt klein.")
        if "ausgabe" in nur:
            from .auftrag import AUSGABE
            print(f"Beim fertigen Video zählt: {AUSGABE[au['ausgabe']]}. Die Vorschau bleibt, wie sie ist.")
        return 0
    augen = _augen_von(a)
    clips, _ = material.einlesen(p, augen, melde, fotos=plan["auftrag"].get("fotos") or None)
    r, m = regel.lade(), _musikdaten(p, plan)
    plan["hinweise"], ton = [], {c.name: c.info["ton"] for c in clips}
    vorher, fehlt = _wahl_von(au), []
    if look:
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
            ziele = [platz(nr)] if nr else [au] + [s for s in plan["plaetze"] if s.get("filter")]
            if not any([_filter_weg(z, was, au) for z in ziele]):
                fehlt.append(("Farbfilter" if was == "alle" else f"Stil {was[5:]}" if was[:5] == "stil:" else fassung.farbe(was.lstrip("-"))) + " ist gar nicht eingeschaltet.")
        for nr, n, v in e["filter"]:
            ziel = au if nr is None else platz(nr)
            ziel["filter"] = _filter_dazu(ziel.get("filter"), n, v)
        if e["uebergang"]:
            nr, n = e["uebergang"]
            for s in ([platz(nr)] if nr else plan["plaetze"][1:]):
                s["uebergang"] = n if nr else fassung.erlaubt(n, s, plan["fps"])
            if nr is None:
                au["uebergang"] = n
        for nr, n in e["effekt"]:
            s = platz(nr)
            s["effekt"], s["originalton"] = n, bool(au["originalton"] and ton.get(s["quelle"]) and n in (None, "blitz"))
        pl._farbangleich(plan, {c.name: c for c in clips})
    for k in ("titel", "abspann"):
        if e[k] is not None:
            au[k] = e[k] or None
    if au["originalton"] != alt["auftrag"]["originalton"]:
        for s in plan["plaetze"]:
            s["originalton"] = bool(au["originalton"] and ton.get(s["quelle"]) and s.get("effekt") in (None, "blitz"))
        if au["originalton"] and not any(ton.values()):
            fehlt.append("Deine Clips haben keinen Ton.")
    # --- Einzelne Szenen, solange die Nummern noch gelten
    for x, y in e["platz"]:
        fassung.vertausche(plan, nr_(x), nr_(y), clips)
    if e["weg"]:
        pl.tausche(plan, [nr_(n) for n in dict.fromkeys(e["weg"])], clips, m, augen, regel=r)
    for n, t in e["tausche"]:
        pl.tausche(plan, [nr_(n)], clips, m, augen, suche=t, regel=r)
    for wo, t in e["szene_wo"]:
        bisher = {s["suche"] for s in au["szenen"] if s["wo"] == wo}
        au["szenen"] = [s for s in au["szenen"] if s["wo"] != wo] + [{"wo": wo, "suche": t}]
        reihe = range(1, anzahl + 1) if wo == "anfang" else range(anzahl, 0, -1)
        ziele = []
        for n in reihe:
            if ziele and platz(n)["suche"] not in bisher:
                break
            ziele.append(n)
        pl.tausche(plan, ziele, clips, m, augen, suche=t, regel=r)
    for n, x in setzen:
        laenge.setze(plan, clips, nr_(n), x)
    for n in e["behalten"]:
        platz(n)["fest"] = True
    zeitlich = None
    if felder.get("chronologisch"):         # dieselben Bilder, nur nach Aufnahmezeit geordnet
        rang = {clips[i].name: r for r, i in enumerate(bib.reihenfolge(clips))}
        zeitlich = [s["nr"] for s in sorted(plan["plaetze"], key=lambda s: (rang.get(s["quelle"], 0), s["ab_s"]))]
    if e["raus"] or e["laengen"] or e["schieben"] or zeitlich:           # als Letztes, danach gelten andere Nummern
        doppelt = {nr_(n) for n in e["raus"]} & {nr_(n) for n in [*e["weg"], *(n for n, _ in e["tausche"])]}
        laenge.aendere(plan, clips, m, [nr_(n) for n in e["raus"] if nr_(n) not in doppelt], [(nr_(n), *x) for n, *x in e["laengen"]],
                       [(nr_(n), wohin, z and nr_(z)) for n, wohin, z in e["schieben"]], folge=zeitlich)
        if bauen and not e["laenge"] and not e["felder"].get("dauer_s"):
            au["dauer_s"] = plan["bilder"] / plan["fps"]
    # --- Tempo: neues Raster, bekannte Szenen wieder einsetzen
    if e["tempo"] or e["anfang_tempo"] or e["ende_tempo"] or a.neu:
        if e["tempo"]:
            au["tempo"] = round(max(.3, min(2.5, au["tempo"] * e["tempo"])), 3)
            for s in ("ruhig", "mittel", "laut"):
                regel.beleg(r, "tempowunsch", s, 1 / e["tempo"])
        for f in ("anfang", "ende"):
            au["tempo_" + f] = round(max(.3, min(2.5, au.get("tempo_" + f, 1) * (e[f + "_tempo"] or 1))), 3)
        if a.neu:       # sonst fände die Auswahl genau dieselben Stellen wieder
            plan.setdefault("gesperrt", []).extend({"quelle": s["quelle"], "ab_s": s["ab_s"], "dauer_s": round((s["bis"] - s["von"]) / plan["fps"], 3)} for s in plan["plaetze"] if not s.get("fest"))
        if not bauen:
            davor, plan["plaetze"] = copy.deepcopy(plan), []
            pl.fuelle(plan, clips, m, au, augen, r)
            fassung.uebernimm(davor, plan, clips, m, augen, r, a.neu)
            plan["umbau"] = [x for x in plan.get("umbau") or [] if x.endswith("entfernt")]      # die Längen gibt jetzt das neue Tempo vor
        regel.speichere(r)
    ohne = lambda x: {k: v for k, v in x.items() if k not in ("hinweise", "version", "erfahrung", "umbau")}
    if not bauen and ohne(plan) == ohne(alt):
        print(" ".join(fehlt) or "Das ist schon so, ich ändere nichts.")
        return 0
    if plan.get("erfahrung"):
        from . import gedaechtnis as gd
        nachher = _wahl_von(au)
        geaendert = [d for d in nachher if vorher[d] and nachher[d] and vorher[d] != nachher[d]]
        if geaendert:
            with gd.offen() as g:
                for d in geaendert:
                    gd.korrektur(g, p.wurzel, plan, d, vorher[d], nachher[d])
        plan["erfahrung"].update(wahl=nachher, versuch=None, gewuenscht=sorted({*plan["erfahrung"].get("gewuenscht", []), *geaendert}))
    plan["hinweise"] += fehlt
    if bauen:
        rueck, plan = _neubau(a, p, plan, augen, alt["auftrag"]), None
        plan = p.plan_laden()
    else:
        rueck = _fertig(p, clips, plan, a.vorschau)
    print(fassung.satz(alt, plan))
    return rueck


def blick(a):
    from . import material
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), _augen_von(a)
    plan = p.plan_laden(a.version)
    if not (p.eigen / "boegen" / f"schnitt_v{plan['version']:03}.jpg").exists():
        raise MonkFehler("Diese Fassung wurde noch nicht gerendert.")
    clips, _ = material.einlesen(p, augen, melde)
    return _urteil(p, clips, plan, augen, a.vorschau) or 0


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
    p, augen = Projekt(a.ordner), _augen_von(a)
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
    p, augen = Projekt(a.ordner), _augen_von(a)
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
        rest = [x for x in alle if x != Path(a.vergiss).expanduser().resolve()]
        from .projekt import schreibe_json
        schreibe_json(bib._liste(), [str(x) for x in rest])
        print(f"{len(alle) - len(rest)} Projekt aus der Liste genommen, der Ordner bleibt, wie er ist.")
        return 0
    if a.text:
        return _suche_ueberall(a, " ".join(a.text), _augen_von(a))
    for o in alle:
        try:
            m = json.loads((o / "autovideomonk" / "material.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            m = []
        zeiten, orte = sorted(x["aufgenommen"][:10] for x in m if x.get("aufgenommen") and x.get("zeit_aus") != "Dateidatum"), sorted({x["ort"] for x in m if x.get("ort")})
        print(f"{o}: " + ("nicht erreichbar" if not o.is_dir() else ", ".join(x for x in (f"{len(m)} Clips", f"{sum(x['dauer_s'] for x in m) / 60:.0f} min", " bis ".join(dict.fromkeys((zeiten[0], zeiten[-1]))) if zeiten else "", ", ".join(orte[:4])) if x)))
    print("Überall suchen: monk bibliothek --alle \"rote Autos vom Samstag\"")
    return 0


def render(a):
    from . import material
    from .projekt import Projekt, lies_json
    p = Projekt(a.ordner)
    plan = lies_json(a.plan, "Plandatei") if a.plan else p.plan_laden(a.version)
    if isinstance(plan, dict):
        plan.pop("umbau", None)
    clips, _ = material.einlesen(p, None, melde, fotos=isinstance(plan.get("auftrag"), dict) and plan["auftrag"].get("fotos") or None)
    if a.aufloesung and isinstance(plan.get("auftrag"), dict):
        plan["auftrag"]["aufloesung"] = a.aufloesung
    return _fertig(p, clips, plan, a.vorschau, a.ziel, not a.ohne_nummern)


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
        s = plan["plaetze"][a.szene - 1] if 1 <= a.szene <= len(plan["plaetze"]) else _keine_szene(a.szene, plan)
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
    p, augen = Projekt(a.ordner), _augen_von(a)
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
    z("Bildmodell", Augen.vorhanden(), "" if Augen.vorhanden() else "wird beim ersten Lauf geladen (750 MB)", muss=False)
    frei = shutil.disk_usage(Path.cwd()).free / 1e9
    z("Freier Platz hier", frei >= 10, f"{frei:.0f} GB" + ("" if frei >= 10 else ". Für 4K und viele Clips ist das knapp, monk aufraeumen ORDNER schafft Platz"), muss=False)
    u = os.environ.get("MONK_LLM_URL")
    if u:
        from . import router
        try:
            n = len(router.modelle())
            z("Sprachmodell für Aufträge", n > 0, f"{u}, {n} Modelle bereit" if n else f"{u} antwortet, hat aber gerade kein Modell bereit", muss=False)
        except (MonkFehler, OSError, ValueError, AttributeError) as f:
            z("Sprachmodell für Aufträge", False, f"{u} antwortet nicht, eingebaute Regeln werden genutzt. {f}", muss=False)
    else:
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


def start(a):
    from .gespraech import Gespraech
    return Gespraech(a.projekt, a.ohne_bildmodell, a.gefuehrt).starte()


def app(a):
    from . import app as oberflaeche
    return oberflaeche.starte(a)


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
        x.add_argument("--stil", metavar="NAME", help="z. B. cinematic, vhs, doku (alle: monk katalog Stil)")
        x.add_argument("--regie", metavar="NAME", help="Schnitt-Handschrift, z. B. tarkowski, godard (alle: monk katalog Handschrift)")
        x.add_argument("--filter", action="append", metavar="NAME[:STÄRKE]", help="Stärke 0 bis 1, mehrfach möglich; \"aus\" entfernt alle")
        x.add_argument("--lut", metavar="DATEI", help=".cube-Datei im Projektordner")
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
    x.add_argument("--zweiter-blick", action="store_true", help="Bildmodell über MONK_LLM_URL prüft den Schnitt (Standbilder verlassen den Rechner)")
    ohne(x)
    x = neu("aendere", aendere, "Letzten Schnitt ändern")
    x.add_argument("ordner")
    x.add_argument("wunsch", nargs="*", help='z. B. "Szene 7 raus, statt Szene 3 die Drehbank", "45 Sekunden lang", "hochkant", "Titel Neubau"')
    x.add_argument("--austauschen", "--weg", dest="weg", action="append", metavar="NR", help="Szene durch eine andere Stelle ersetzen, gleiche Länge")
    x.add_argument("--raus", action="append", metavar="NR", help="Szene entfernen, das Video wird kürzer")
    x.add_argument("--laenge", action="append", nargs=2, metavar=("NR", "SEKUNDEN"), help="Szene so lang zeigen, z. B. 3 2.5 oder 3 +1, einrastend auf den Takt")
    x.add_argument("--setze", action="append", nargs=2, metavar=("NR", "CLIP@SEKUNDE"), help="genau diese Stelle in Szene NR zeigen")
    x.add_argument("--sprecher", metavar="DATEI", help="Tondatei im Projektordner über die Musik legen, \"aus\" nimmt sie weg")
    x.add_argument("--tausche", action="append", nargs=2, metavar=("NR", "BILD"))
    x.add_argument("--tempo", type=float, help="Faktor, z. B. 1.3 = schneller")
    x.add_argument("--titel")
    bildform(x)
    x.add_argument("--effekt", action="append", nargs=2, metavar=("NR", "NAME"), help="z. B. 5 zeitlupe; \"aus\" entfernt")
    x.add_argument("--uebergang", nargs="+", metavar="[NR] NAME", help="für alle Szenen oder nur vor Szene NR")
    look(x)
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
    x.add_argument("--ziel", help="qualitaet (Vorgabe), ausgewogen, klein, schnell, youtube, social, h265, av1, prores, archiv")
    x.add_argument("--version", type=int)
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
    x.add_argument("--version", type=int)
    x = neu("sichern", sichern, "Speicherkarte oder Ordner kopieren und jede Datei per Prüfsumme prüfen")
    x.add_argument("quelle")
    x.add_argument("ziel")
    x = neu("archiv", archiv, "Projekt mit allen benutzten Quellen geprüft wegsichern")
    x.add_argument("ordner")
    x.add_argument("ziel")
    x.add_argument("--version", type=int)
    aufraeumen.melde_an(neu)
    x = neu("bewerte", bewerte, "Video bewerten, damit das nächste besser wird")
    x.add_argument("ordner")
    x.add_argument("urteil", nargs="+", help='z. B. 4 "Tempo super, Übergänge nerven"')
    x.add_argument("--version", type=int)
    x = neu("vorbild", vorbild, "Aus einem Video lernen, das dir gefällt (Datei auf deinem Rechner)")
    x.add_argument("video")
    x.add_argument("grund", nargs="*", help="was daran gut ist und warum")
    x.add_argument("--art", help="Videoart, für die es gelten soll")
    x.add_argument("--schlecht", action="store_true", help="als abschreckendes Beispiel merken")
    x = neu("merke", merke, "Merksatz fürs Gedächtnis")
    x.add_argument("text", nargs="+")
    x.add_argument("--art", help="gilt nur für diese Videoart")
    x = neu("gedaechtnis", gedaechtnis, "Zeigen, was sich bei welcher Videoart bewährt hat")
    x.add_argument("--vergiss", type=int, metavar="NR", help="Merksatz löschen")
    x.add_argument("--loesche", type=int, metavar="NR", help="eine Bewertung, Korrektur oder ein Vorbild löschen")
    x.add_argument("--annehmen", type=int, metavar="NR", help="Regelvorschlag annehmen")
    x.add_argument("--vergiss-regel", type=int, metavar="NR", help="Regel löschen")
    x = neu("katalog", katalog, "Nachschlagen: Begriffe, Filter, Effekte, Stile und was davon ausführbar ist")
    x.add_argument("begriff", nargs="*")
    x = neu("lerne", lerne, "Im Schnittprogramm korrigierte Timeline auswerten")
    x.add_argument("ordner")
    x.add_argument("timeline", help=".otio oder .xml")
    x.add_argument("--version", type=int, help="Planversion, von der die Korrektur ausging")
    x = neu("regel", zeige_regel, "Gelernte Handschrift zeigen oder annehmen")
    x.add_argument("--ja", action="store_true", help="Vorschläge annehmen")
    x.add_argument("--vergiss", action="store_true", help="alles Gelernte löschen")
    x = neu("app", app, "Oberfläche im Browser, auch fürs Handy über Tailscale")
    x.add_argument("--ordner", dest="haupt", metavar="ORDNER", help="Hauptordner, darin ist jeder Ordner ein Projekt (Vorgabe: MONK_PROJEKTE oder der aktuelle Ordner)")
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


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv and sys.stdin.isatty():
        argv = ["start"]            # einfach "monk" eintippen genügt
    h = parser()
    a = h.parse_args(argv)
    if not a.befehl:
        h.print_help()
        return 2
    from .auftrag import lade_einstellungen
    lade_einstellungen()
    try:
        from .projekt import sperre
        with sperre(getattr(a, "ordner", None), lesen=a.f in (suche, zeig)) as frei:
            a.nebenher = not frei
            return a.f(a)
    except BrokenPipeError:
        return 0
    except OSError as f:
        if os.environ.get("MONK_DEBUG"):
            raise
        grund = {28: "Der Datenträger ist voll.", 13: "Keine Schreibrechte.", 30: "Der Datenträger ist schreibgeschützt."}.get(f.errno, str(f))
        print(f"Fehler: {grund}" + (f" ({f.filename})" if f.filename else ""), file=sys.stderr)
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
