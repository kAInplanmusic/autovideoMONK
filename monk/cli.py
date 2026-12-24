"""monk: Kommandozeile."""
import argparse
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

from . import MonkFehler, __version__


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


def _fertig(p, clips, plan, vorschau, ziel="standard", nummern=True):
    from . import pruefen, rendern, timeline
    from .effekte import filterkette
    from .plan import pruefe, setze_aufloesung
    fehler = pruefe(plan, clips)                         # Fehler melden, bevor eine neue Version entsteht
    if fehler:
        raise MonkFehler("Der Schnittplan ist fehlerhaft:\n- " + "\n- ".join(fehler))
    setze_aufloesung(plan, clips)
    filterkette(plan["auftrag"].get("filter", []))
    m = _musikdaten(p, plan)
    pfad = p.plan_speichern(plan)
    video = rendern.rendere(p, clips, plan, vorschau, melde, ziel, nummern)
    melde("Prüfe das Ergebnis ...")
    b = pruefen.pruefe_video(p, plan, video, m)
    exporte = timeline.exportiere(p, plan, clips)
    for x in b["punkte"]:
        print(f"  {'ok    ' if x['ok'] else 'FEHLER'} {x['was']}: {x['wert']}")
    for h in plan.setdefault("hinweise", []) + b["hinweise"]:
        print(f"  Hinweis: {h}")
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
    print(f"Verstanden ({wer}): " + json.dumps({k: v for k, v in au.items() if v not in (None, [], False) and (k[:6] != "tempo_" or v != 1)}, ensure_ascii=False))
    plan = pl.baue(clips, m, au, augen, regel.lade())
    plan["text"] = text
    plan["erfahrung"] = notizen
    plan["musik"]["datei"] = p.rel(f) if f else None
    if folge:
        plan["musik"]["folge"] = folge
    plan["hinweise"] = probleme + hinweise + plan["hinweise"]
    if f and not m["takt_sicher"]:
        plan["hinweise"].append("Kein klarer Takt in der Musik, schneide auf ein festes Raster.")
    if p.bilder():
        plan["hinweise"].append(f"{len(p.bilder())} Fotos im Ordner werden noch nicht unterstützt.")
    if a.nur_plan:
        print(f"Plan: {p.plan_speichern(plan)}")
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
    raise MonkFehler(f"Szene {nr} gibt es nicht. Der Plan hat {len(plan['plaetze'])} Szenen.")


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
    return {"kontext": k, "wahl": _wahl_von(au), "versuch": versuch, "gewuenscht": sorted(gesetzt)}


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


def deute_aenderung(text):
    """Einfache deutsche Änderungswünsche -> feste Felder. Unverstandenes wird gemeldet, nie geraten."""
    from . import auftrag, effekte as ef
    e = {"weg": [], "tausche": [], "tempo": None, "anfang_tempo": None, "ende_tempo": None, "titel": None, "stil": None, "filter": [], "uebergang": None, "effekt": [], "offen": []}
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
        eff, rest = ef.im_text(ef.SZENENEFFEKT, k)
        if eff and re.search(r"szene\s*\d+", rest):
            e["effekt"] += [(n, eff[0]) for n in _nummern([rest])]
            continue
        if re.search(r"hart(?:e|en)? schnitt|(?:keine|ohne) (?:übergäng|blend|überblend)", k):
            e["uebergang"] = (None, "schnitt")
            continue
        a = auftrag.regeln(s.strip())
        if a["stil"] or a["filter"] or a["uebergang"] != "schnitt" or a["farbangleich"]:
            nr = re.search(r"szene\s*(\d+)", k)
            e["stil"] = a["stil"] or e["stil"]
            e["filter"] += [] if a["stil"] else [(int(nr[1]) if nr else None, *x) for x in a["filter"]]
            e["angleichen"] = a["farbangleich"]
            if a["uebergang"] != "schnitt":
                e["uebergang"] = (int(nr[1]) if nr else None, a["uebergang"])
            continue
        f = 1.4 if re.search(r"schneller|flotter|dynamischer|kürzere|zu (?:langsam|lahm|ruhig|träge)|langweilig", k) \
            else .65 if re.search(r"ruhiger|langsamer|gemütlicher|längere|zu (?:schnell|hektisch|wild)", k) else None
        if f:
            e["anfang_tempo" if re.search(r"anfang|beginn|einstieg|intro", k) else "ende_tempo" if re.search(r"ende|schluss|finale", k) else "tempo"] = f
            continue
        e["offen"].append(s.strip())
    return e


def aendere(a):
    from . import effekte as ef, material, plan as pl, regel
    from .projekt import Projekt
    p = Projekt(a.ordner)
    plan = p.plan_laden(a.version)
    e = deute_aenderung(" ".join(a.wunsch))
    e["weg"] += _nummern(a.weg)
    e["tausche"] += [(int(n), t) for n, t in a.tausche or []]
    e["tempo"] = a.tempo or e["tempo"]
    if a.titel is not None:
        e["titel"] = a.titel
    e["effekt"] += [(int(n), None if t.lower() in ("aus", "keiner") else ef.finde(ef.SZENENEFFEKT, t, "Effekt")) for n, t in a.effekt or []]
    if a.uebergang:
        *nr, n = a.uebergang
        if len(a.uebergang) > 2:
            raise MonkFehler("--uebergang erwartet NAME oder NR NAME")
        e["uebergang"] = (int(nr[0]) if nr else None, "schnitt" if n.lower() in ("schnitt", "keiner") else ef.finde(ef.UEBERGANG, n, "Übergang"))
    from .auftrag import LEER
    au = plan["auftrag"] = {**json.loads(json.dumps(LEER)), **plan["auftrag"]}      # Pläne aus älteren Versionen ergänzen
    a.stil = a.stil or e["stil"]
    a.angleichen = a.angleichen or e.get("angleichen", False)
    if a.regie:
        raise MonkFehler("Eine Handschrift ändert den ganzen Schnitt. Bitte neu bauen: monk mach ORDNER \"...\" --regie " + a.regie)
    look = bool(a.stil or a.filter or a.lut is not None or a.angleichen or e["filter"] or e["uebergang"] or e["effekt"])
    if e["offen"]:
        print("Nicht verstanden und deshalb NICHT geändert: " + " | ".join(e["offen"]))
    if not (e["weg"] or e["tausche"] or e["tempo"] or e["anfang_tempo"] or e["ende_tempo"] or e["titel"] is not None or a.neu or look):
        raise MonkFehler("Keine Änderung erkannt. Beispiele: \"Szene 7 raus\", \"statt Szene 3 die Drehbank\", \"Anfang ruhiger\", \"insgesamt schneller\", \"Titel \"Neu\"\"")
    augen = _augen_von(a)
    clips, _ = material.einlesen(p, augen, melde)
    r, m = regel.lade(), _musikdaten(p, plan)
    plan["hinweise"] = []
    vorher = _wahl_von(au)
    platz = lambda nr: plan["plaetze"][nr - 1] if 1 <= nr <= len(plan["plaetze"]) else _keine_szene(nr, plan)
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
        for nr, n, v in e["filter"]:
            if nr is None:
                au["filter"] = [x for x in au.get("filter", []) if x[0] != n] + [[n, v]]
            else:
                s = platz(nr)
                s["filter"] = [x for x in s.get("filter") or [] if x[0] != n] + [[n, v]]
        if e["uebergang"]:
            nr, n = e["uebergang"]
            for s in ([platz(nr)] if nr else plan["plaetze"][1:]):
                s["uebergang"] = n if nr or n == "schnitt" or s["bis"] - s["von"] > max(.6, 2.2 * ef.UEBERGANG[n][1]) * plan["fps"] else "schnitt"
            if nr is None:
                au["uebergang"] = n
        for nr, n in e["effekt"]:
            s = platz(nr)
            s["effekt"], s["originalton"] = n, bool(s["originalton"] and n in (None, "blitz"))
        pl._farbangleich(plan, {c.name: c for c in clips})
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
    if plan.get("erfahrung"):
        from . import gedaechtnis as gd
        nachher = _wahl_von(au)
        geaendert = [d for d in nachher if vorher[d] and nachher[d] and vorher[d] != nachher[d]]
        if geaendert:
            with gd.offen() as g:
                for d in geaendert:
                    gd.korrektur(g, p.wurzel, plan, d, vorher[d], nachher[d])
        plan["erfahrung"].update(wahl=nachher, versuch=None, gewuenscht=sorted({*plan["erfahrung"].get("gewuenscht", []), *geaendert}))
    return _fertig(p, clips, plan, a.vorschau)


def blick(a):
    from . import material
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), _augen_von(a)
    plan = p.plan_laden(a.version)
    if not (p.eigen / "boegen" / f"schnitt_v{plan['version']:03}.jpg").exists():
        raise MonkFehler("Diese Fassung wurde noch nicht gerendert.")
    clips, _ = material.einlesen(p, augen, melde)
    return _urteil(p, clips, plan, augen, a.vorschau) or 0


def zeig(a):
    from . import material, pruefen
    from .projekt import Projekt
    p, augen = Projekt(a.ordner), _augen_von(a)
    clips, probleme = material.einlesen(p, augen, melde)
    tags = material.etiketten(clips, augen)
    material.speichere_uebersicht(p, clips, tags)
    for c in clips:
        print(f"{c.name}: {c.info['dauer']:.0f} s, {len(c.szenen)} Szene(n), {c.info['breite']}x{c.info['hoehe']}, "
              f"{c.info['fps']:.3g} Bilder/s{' (als Zeitlupe gefilmt)' if material.als_zeitlupe(c.info) else ''}, "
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
    p, augen = Projekt(a.ordner), _augen_von(a)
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
    from .projekt import Projekt, lies_json
    p = Projekt(a.ordner)
    plan = lies_json(a.plan, "Plandatei") if a.plan else p.plan_laden(a.version)
    clips, _ = material.einlesen(p, None, melde)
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
    import subprocess
    from . import gestaltung as gs
    from .ff import filter_da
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
        enc = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        z("H.264-Kodierer (libx264)", "libx264" in enc)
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
    u = os.environ.get("MONK_LLM_URL")
    z("Sprachmodell für Aufträge", bool(u), u or "nicht gesetzt, eingebaute Regeln werden genutzt", muss=False)
    e = Path(os.environ.get("MONK_EINSTELLUNGEN", Path.home() / ".config" / "autovideomonk" / "einstellungen.env"))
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


def _hoehe(t):
    w = {"4k": 2160, "2160": 2160, "2160p": 2160, "uhd": 2160, "1080": 1080, "1080p": 1080, "hd": 1080, "fullhd": 1080}.get(t.lower())
    if w is None:
        raise argparse.ArgumentTypeError(f"{t} geht nicht, möglich sind 4k und 1080")
    return w


def parser():
    h = argparse.ArgumentParser(prog="monk", description="Ordner mit Videos und Musik + ein Satz = fertiges Video.")
    h.add_argument("--version", action="version", version=__version__)
    u = h.add_subparsers(dest="befehl")

    def neu(name, f, hilfe):
        x = u.add_parser(name, help=hilfe, description=hilfe)
        x.set_defaults(f=f)
        return x
    def look(x):
        x.add_argument("--stil", metavar="NAME", help="z. B. cinematic, vhs, doku (alle: monk katalog Stil)")
        x.add_argument("--regie", metavar="NAME", help="Schnitt-Handschrift, z. B. tarkowski, godard (alle: monk katalog Handschrift)")
        x.add_argument("--filter", action="append", metavar="NAME[:STÄRKE]", help="Stärke 0 bis 1, mehrfach möglich; \"aus\" entfernt alle")
        x.add_argument("--lut", metavar="DATEI", help=".cube-Datei im Projektordner")
        x.add_argument("--angleichen", action="store_true", help="Helligkeit und Farbstich der Szenen angleichen")
    ohne = lambda x: x.add_argument("--ohne-bildmodell", action="store_true", help="nur Dateinamen, Schärfe und Bewegung nutzen")
    x = neu("start", start, "Im Gespräch ein Video machen: monk fragt nach und verbessert mit dir")
    x.add_argument("projekt", nargs="?", metavar="ordner")
    x.add_argument("--gefuehrt", action="store_true", help="feste Fragen, auch wenn ein Sprachmodell eingerichtet ist")
    ohne(x)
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
    x.add_argument("wunsch", nargs="*", help='z. B. "Szene 7 raus, statt Szene 3 die Drehbank"')
    x.add_argument("--weg", action="append", metavar="NR", help="Szene durch eine andere Stelle ersetzen")
    x.add_argument("--tausche", action="append", nargs=2, metavar=("NR", "BILD"))
    x.add_argument("--tempo", type=float, help="Faktor, z. B. 1.3 = schneller")
    x.add_argument("--titel")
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
    x = neu("suche", suche, "Stelle im Material suchen")
    x.add_argument("ordner")
    x.add_argument("text", nargs="+")
    x.add_argument("--anzahl", type=int, default=8)
    ohne(x)
    x = neu("render", render, "Plan (auch von Hand bearbeitet) rendern")
    x.add_argument("ordner")
    x.add_argument("--plan", help="Pfad zu einer Plandatei")
    x.add_argument("--ziel", default="standard", help="standard, youtube, social, klein, h265, av1, prores, archiv")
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
        with sperre(getattr(a, "ordner", None)):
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


if __name__ == "__main__":
    sys.exit(main())
