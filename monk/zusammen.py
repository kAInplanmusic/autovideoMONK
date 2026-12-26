"""Eine Szene aus mehreren Quellen: zwei Bilder zugleich, Bild im Bild, Mosaik, oder ein neuer Hintergrund statt Grün.

Daraus wird vorab ein Stück Film in der Größe des Videos. Alles Weitere (Blenden, Looks, Titel) behandelt es wie jede andere Aufnahme.
"""
import hashlib
import json
import os
from types import SimpleNamespace

import cv2
import numpy as np

from . import MonkFehler
from .ff import ffmpeg
from .projekt import BILD, fest

FARBTON = {"gruen": (36, 88), "blau": (96, 128)}       # Farbkreis von OpenCV, 0 bis 180
NACHBARN = {"neben": (2, 1), "ueber": (1, 2)}


# --- Grün erkennen --------------------------------------------------------------------
def hintergrundfarbe(clip, ab, dauer=1.0):
    """{"farbe": "0x3fb24a", "art": "gruen", "weite": .12} für eine einfarbige grüne oder blaue Wand, sonst None"""
    b, h = 160, max(16, round(160 * clip.info["hoehe"] / max(1, clip.info["breite"]) / 2) * 2)
    roh = ffmpeg("-v", "error", "-ss", max(0, ab), "-t", max(.4, dauer), "-i", clip.pfad, "-map", "0:v:0", "-an", "-vf", f"fps=4,scale={b}:{h}:flags=area,format=bgr24", "-frames:v", 4,
                 "-f", "rawvideo", "-", roh=True)
    n = len(roh) // (b * h * 3)
    if not n:
        return None
    x = np.frombuffer(roh, np.uint8, n * b * h * 3).reshape(-1, b, 3)
    hsv = cv2.cvtColor(x, cv2.COLOR_BGR2HSV)
    rand = np.zeros(x.shape[:2], bool)
    r = max(3, b // 14)
    rand[:, :r] = rand[:, -r:] = True
    rand.reshape(n, h, b)[:, :max(3, h // 12)] = True
    for art, (von, bis) in FARBTON.items():
        da = (hsv[..., 0] >= von) & (hsv[..., 0] <= bis) & (hsv[..., 1] > 70) & (hsv[..., 2] > 40)
        if da.mean() < .2 or da[rand].mean() < .55 or hsv[..., 0][da].std() > 7:       # Wiese und Bäume streuen im Farbton viel stärker
            continue
        farbe = np.median(x[da], 0)
        uv = lambda p: cv2.cvtColor(np.uint8(p).reshape(-1, 1, 3), cv2.COLOR_BGR2YUV).reshape(-1, 3)[:, 1:].astype(float)
        abstand = np.linalg.norm(uv(x[da]) - uv(farbe), axis=1) / (255 * 2 ** .5)          # so misst auch FFmpeg
        return {"farbe": "0x{:02x}{:02x}{:02x}".format(*(int(v) for v in farbe[::-1])), "art": art, "weite": round(float(np.clip(np.percentile(abstand, 97) + .035, .07, .2)), 3)}
    return None


# --- Vorab rechnen -----------------------------------------------------------------------
def gebraucht(s):
    return bool(s.get("dazu") or s.get("hinten"))


def felder(art, n, b, h):
    """[(x, y, Breite, Höhe)] der einzelnen Bilder, mit schmaler Fuge dazwischen"""
    fuge = max(2, round(min(b, h) * .006 / 2) * 2)
    sp, ze = NACHBARN.get(art) or ((3, 3) if n > 4 else (2, 2))
    fb, fh = (b - fuge * (sp - 1)) // sp // 2 * 2, (h - fuge * (ze - 1)) // ze // 2 * 2
    return [(i % sp * (fb + fuge), i // sp * (fh + fuge), fb, fh) for i in range(sp * ze)][:n]


def masse(s, b, h):
    """Größe, in der die Hauptquelle zu sehen ist"""
    d = s.get("dazu")
    return felder(d["art"], len(d["teile"]) + 1, b, h)[0][2:] if d and d["art"] != "klein" else (b, h)


def _datei(projekt, name):
    return projekt.beigabe(name, "Hintergrundbild", "\"Greenscreen nicht ersetzen\"")


def vorab(projekt, clips, plan, b, h, schnell=False, fein=False):
    """(clips, plan) fürs Rendern: Szenen mit mehreren Quellen sind durch ein fertiges Stück Film ersetzt. Der Plan selbst bleibt, wie er ist."""
    if not any(gebraucht(s) for s in plan["plaetze"]):
        return clips, plan
    from .rendern import _blendlaenge
    clips, neu = dict(clips), {**plan, "plaetze": list(plan["plaetze"])}
    for i, s in enumerate(plan["plaetze"]):
        if not gebraucht(s):
            continue
        n = s["bis"] - s["von"] + _blendlaenge(plan, i + 1)
        c = _stueck(projekt, clips, s, n, b, h, plan["fps"], schnell, fein)
        clips[c.name] = c
        neu["plaetze"][i] = {**{k: v for k, v in s.items() if k not in ("dazu", "hinten", "nah", "ganz", "korrektur", "kurve", "wandert")},
                             "quelle": c.name, "ab_s": 0.0, "effekt": None, "ausschnitt": .5, "stabil": False}
    return clips, neu


def _stueck(projekt, clips, s, n, b, h, fps, schnell, fein):
    from .rendern import _ab, _bildfilter
    d, hinten = s.get("dazu") or {"art": None, "teile": []}, s.get("hinten")
    lagen = [(0, 0, b, h)] if not d["teile"] else [(0, 0, b, h), _ecke(b, h, clips[d["teile"][0]["quelle"]].info)] if d["art"] == "klein" else felder(d["art"], len(d["teile"]) + 1, b, h)
    quellen = [{k: s.get(k) for k in ("quelle", "ab_s", "effekt", "ausschnitt", "wandert", "ganz", "nah", "korrektur", "kurve") if s.get(k) is not None}] + d["teile"]
    if hinten and hinten.get("quelle"):
        quellen = quellen + [hinten]
    stand = lambda f: (f.name, f.stat().st_size, f.stat().st_mtime_ns // 2_000_000_000)
    bild = _datei(projekt, hinten["bild"]) if hinten and hinten.get("bild") else None
    schluessel = json.dumps([3, quellen, d["art"], hinten, n, b, h, fps, schnell, fein, [stand(clips[q["quelle"]].pfad) for q in quellen], bild and stand(bild)], sort_keys=True)
    ziel = projekt.pfad("cache", "szenen", hashlib.sha1(schluessel.encode()).hexdigest()[:24] + ".mkv")
    fertig = SimpleNamespace(name="zusammen/" + ziel.stem, pfad=ziel, info={"breite": b, "hoehe": h, "fps": fps, "dauer": n / fps, "start": 0, "ton": False, "hdr": None})
    if ziel.exists() and ziel.stat().st_size:
        return fertig
    halt, ein, kette = "tpad=stop_mode=clone:stop_duration=600", [], []
    vorn = quellen[:len(lagen)]
    for k, (q, (_, _, qb, qh)) in enumerate(zip(vorn, lagen)):
        c = clips[q["quelle"]]
        e, null = _ab(c, q["ab_s"])
        ein += e
        kette.append(f"[{k}:v:0]{null}{_bildfilter(c.info, qb, qh, fps, q, n / fps, f'z{k}', fein)},{halt},trim=end_frame={n},setpts=N/({fps}*TB)[t{k}]")
    if hinten:
        kette += _tausche_grund(clips[s["quelle"]], hinten, bild, clips, len(vorn), ein, lagen[0], n, fps, fein, s["ab_s"])
    vorn_an = "g0" if hinten else "t0"
    if len(vorn) == 1:
        kette.append(f"[{vorn_an}]null[v]")
    elif d["art"] == "klein":
        x, y, kb, kh = lagen[1]
        r = max(2, round(min(b, h) * .004 / 2) * 2)
        kette.append(f"[t1]pad={kb + 2 * r}:{kh + 2 * r}:{r}:{r}:white[k];[{vorn_an}][k]overlay={x - r}:{y - r}[v]")
    else:
        letzt = "grund"
        kette.append(f"color=black:s={b}x{h}:r={fps}:d={n / fps + 1:.3f}[grund]")
        for k, (x, y, _, _) in enumerate(lagen):
            kette.append(f"[{letzt}][{vorn_an if not k else f't{k}'}]overlay={x}:{y}[u{k}]")
            letzt = f"u{k}"
        kette.append(f"[{letzt}]null[v]")
    tmp = ziel.with_name(f"tmp_{os.getpid()}_{ziel.name}")
    ffmpeg("-v", "error", "-copyts", *ein, "-filter_complex", ";".join(kette) + f";[v]trim=end_frame={n},setpts=N/({fps}*TB),format=yuv420p[aus]", "-map", "[aus]", "-an", "-frames:v", n, "-r", fps,
           "-c:v", "libx264", "-preset", "ultrafast" if schnell else "veryfast", "-crf", 20 if schnell else 6 if fein else 12, "-g", fps, "-bf", 0, tmp)
    fest(tmp)
    tmp.replace(ziel)
    return fertig


def _ecke(b, h, info):
    """Kleines Bild unten rechts, in der Form seiner Quelle, weg von den Rändern"""
    from .gestaltung import freiraum
    form = min(1.8, max(.56, info["breite"] / max(1, info["hoehe"])))
    kb = round(min(b * .34, h * .34 * form) / 2) * 2
    kh = round(kb / form / 2) * 2
    _, unten, _, rechts = freiraum(b, h)
    return round(b * (1 - rechts)) - kb, round(h * (1 - unten)) - kh, kb, kh


def _tausche_grund(c, hinten, bild, clips, k, ein, lage, n, fps, fein, ab):
    """Filter, die das Grün aus [t0] nehmen und den neuen Hintergrund darunterlegen. Ergebnis heißt [g0]."""
    from .rendern import _ab, _bildfilter
    farbe = hintergrundfarbe(c, ab, n / fps)
    if farbe is None:
        raise MonkFehler(f"In {c.name} sehe ich keine einfarbige grüne oder blaue Wand. Sag zum Beispiel: Greenscreen nicht ersetzen")
    _, _, b, h = lage
    if hinten.get("quelle"):
        cq = clips[hinten["quelle"]]
        e, null = _ab(cq, hinten["ab_s"])
        ein += e
        grund = (f"[{k}:v:0]{null}{_bildfilter(cq.info, b, h, fps, hinten, n / fps, 'zh', fein)},"
                 f"tpad=stop_mode=clone:stop_duration=600,trim=end_frame={n},setpts=N/({fps}*TB)[hg]")
    elif bild:
        ein += ["-loop", 1, "-framerate", fps, "-t", f"{n / fps + 1:.3f}", "-i", bild]
        grund = f"[{k}:v:0]scale={b}:{h}:force_original_aspect_ratio=increase,crop={b}:{h},setsar=1,setpts=N/({fps}*TB),format=yuv420p[hg]"
    else:
        grund = f"color={hinten['farbe']}:s={b}x{h}:r={fps}:d={n / fps + 1:.3f}[hg]"
    schimmer = "green" if farbe["art"] == "gruen" else "blue"
    # Erst durchsichtig machen, dann den grünen Schimmer von Haaren und Kanten nehmen
    return [f"[t0]format=yuva444p,chromakey={farbe['farbe']}:{farbe['weite']}:0.06,despill=type={schimmer}:mix=0.5:expand=0.1[fg]", grund,
            "[hg][fg]overlay=shortest=0:eof_action=pass,format=yuv420p[g0]"]


# --- In den Plan eintragen -------------------------------------------------------------------
def finde(plan, clips, augen, text, dauer, weg=(), aw=None):
    """Eine Stelle, die den Text zeigt: (Clip, ab_s) oder None"""
    from . import plan as pl
    au = plan["auftrag"]
    aw = pl.Auswahl(clips, augen, list(au.get("meiden") or []), nur=au.get("nur"), ohne=au.get("ohne"), takes=True)
    if text and aw.sicherheit(text) < pl.SCHWELLE:
        return None
    idx = {c.name: i for i, c in enumerate(clips)}
    aw.belegt = [(idx[q], a, a + dauer) for q, a in weg if q in idx]
    f = aw.waehle(dauer, wunsch=aw.wunsch(text, dauer) if text else None) or (aw.waehle(min(dauer, .8), wunsch=aw.wunsch(text, .8) if text else None))
    return (clips[f[0]], round(f[1], 3)) if f else None


def setze_dazu(plan, clips, augen, s, wert):
    """Trägt zweite, vierte oder neunte Bilder in Szene s ein. Liefert eine Meldung oder None."""
    from .material import bildlage
    s.pop("dazu", None)
    if wert is None:
        return None
    b, h = plan["groesse"]
    lang, idx = (s["bis"] - s["von"]) / plan["fps"], {c.name: c for c in clips}
    art = wert.get("art") or ("neben" if b >= h else "ueber")
    teile, weg = [], [(s["quelle"], s["ab_s"])]
    if art == "gitter":
        weg += [(x["quelle"], x["ab_s"]) for x in plan["plaetze"]]
        for _ in range(wert.get("n", 4) - 1):
            f = finde(plan, clips, augen, None, lang, weg)
            if f is None:
                break
            weg.append((f[0].name, f[1]))
            teile.append({"quelle": f[0].name, "ab_s": f[1]})
        if len(teile) < 3:
            return f"Für ein Mosaik in Szene {s['nr']} fehlen mir genug verschiedene Aufnahmen."
        teile = teile[:8 if len(teile) >= 8 else 3]
    elif wert.get("szene"):
        if not 1 <= wert["szene"] <= len(plan["plaetze"]) or wert["szene"] == s["nr"]:
            return f"Szene {wert['szene']} kann ich nicht dazustellen."
        z = plan["plaetze"][wert["szene"] - 1]
        teile = [{"quelle": z["quelle"], "ab_s": z["ab_s"]}]
    else:
        f = finde(plan, clips, augen, wert["suche"], lang, weg)
        if f is None:
            return f"„{wert['suche']}“ finde ich im Material nicht sicher, deshalb bleibt Szene {s['nr']} ein einzelnes Bild."
        teile = [{"quelle": f[0].name, "ab_s": f[1]}]
    s["dazu"] = {"art": art, "teile": teile}
    _, _, fb, fh = _ecke(b, h, idx[teile[0]["quelle"]].info) if art == "klein" else felder(art, len(teile) + 1, b, h)[-1]
    for t in teile:
        t["ausschnitt"], ganz = bildlage(idx[t["quelle"]], t["ab_s"], lang, fb / fh)
        if ganz:
            t["ganz"] = True
    if s.get("effekt") in ("rueckwaerts", "standbild"):
        s["effekt"] = None
    return None


def setze_hinten(projekt, plan, clips, augen, s, wert, nur=None):
    """Trägt den neuen Hintergrund in Szene s ein. nur: Bloß Wände in dieser Farbe zählen, und fehlt sie, bleibt es still. Sonst wird es gesagt."""
    s.pop("hinten", None)
    c = next((c for c in clips if c.name == s["quelle"]), None)
    if wert is None or c is None:
        s["hinten"] = False         # ausdrücklich nicht, auch wenn sonst jedes Grün ersetzt wird
        return None
    lang = (s["bis"] - s["von"]) / plan["fps"]
    wand = hintergrundfarbe(c, s["ab_s"], lang)
    if wand is None or nur and wand["art"] != nur:
        return None if nur else f"In Szene {s['nr']} sehe ich keine einfarbige grüne oder blaue Wand, der Hintergrund bleibt."
    from .beiwerk import FARBEN
    if wert.lower() in FARBEN:
        s["hinten"] = {"farbe": FARBEN[wert.lower()]}
        return None
    datei = next((f for f in [*projekt.bilder(), *projekt.videos()] if f.name.lower() == wert.lower() or projekt.rel(f).lower() == wert.lower()), None)
    if datei is not None and datei.suffix.lower() in BILD:
        s["hinten"] = {"bild": projekt.rel(datei)}
        return None
    if "." in wert and datei is None and wert.rsplit(".", 1)[1].lower() in ("jpg", "jpeg", "png", "webp", "mp4", "mov"):
        raise MonkFehler(f"Den Hintergrund {wert} finde ich nicht im Projektordner.")
    f = (next(x for x in clips if x.name == projekt.rel(datei)), 0.0) if datei is not None and any(x.name == projekt.rel(datei) for x in clips) else finde(
        plan, clips, augen, wert, lang, [(s["quelle"], s["ab_s"])])
    if f is None:
        return f"„{wert}“ finde ich im Material nicht sicher, deshalb bleibt der Hintergrund in Szene {s['nr']}."
    from .material import bildlage
    s["hinten"] = {"quelle": f[0].name, "ab_s": f[1], "ausschnitt": bildlage(f[0], f[1], lang, plan["groesse"][0] / plan["groesse"][1])[0]}
    return None


def trage_ein(projekt, plan, clips, augen, szenen=()):
    """Nach dem Planen und nach jeder Änderung: Hintergrund in allen grünen Szenen, zweite Bilder aus den Wünschen. Liefert Meldungen."""
    au, meldungen = plan["auftrag"], []
    nach_nr = lambda n: plan["plaetze"][n - 1 if n > 0 else n]
    for nr, was, wert in szenen:
        ziele = plan["plaetze"] if nr is None else [nach_nr(nr)]
        for s in ziele:
            if was == "name":
                s.pop("name", None)
                if wert:
                    s["name"] = wert
            elif was == "dazu":
                meldungen.append(setze_dazu(plan, clips, augen, s, wert))
            elif was == "hinten":
                meldungen.append(setze_hinten(projekt, plan, clips, augen, s, wert))
    for w in au.get("szenen") or []:
        if w.get("neben"):
            for s in plan["plaetze"]:
                if s.get("suche") == w["suche"] and not s.get("dazu"):
                    meldungen.append(setze_dazu(plan, clips, augen, s, {"art": w.get("art"), "suche": w["neben"]}))
    offen = [s for s in plan["plaetze"] if s.get("hinten") is None]
    for art, wort in (("gruen", "grüne"), ("blau", "blaue")):         # Himmel ist auch einfarbig blau: Blau nur, wenn es jemand sagt
        if au.get(art):
            neu = [setze_hinten(projekt, plan, clips, augen, s, au[art], art) for s in offen]
            meldungen += neu
            if not any(s.get("hinten") for s in plan["plaetze"]) and not any(neu):
                meldungen.append(f"Keine der gewählten Szenen hat eine einfarbige {wort} Wand, deshalb ist nichts ersetzt.")
    return list(dict.fromkeys(m for m in meldungen if m))

