"""Sichtet alle Clips einmal: Szenen, Schärfe, Helligkeit, Bewegung, Wackeln, Bildinhalt. Danach aus dem Cache."""
import hashlib
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import BadZipFile

import cv2
import numpy as np

from . import MonkFehler
from .ff import ffmpeg, sonde
from .sehen import ETIKETTEN, Augen

STAND = 5          # erhöhen, wenn sich die Sichtung ändert: alter Cache wird dann verworfen
RASTER_FPS = 25
RAND = 0.12        # Sicherheitsabstand zu Szenengrenzen in Sekunden


@dataclass
class Clip:
    pfad: Path
    name: str
    info: dict
    szenen: list
    t: np.ndarray                 # Messzeitpunkte
    schaerfe: np.ndarray
    hell: np.ndarray
    bewegung: np.ndarray
    wackeln: np.ndarray
    kontrast: np.ndarray
    farbe: np.ndarray
    vek: np.ndarray = field(default=None)


def _schluessel(p):
    s = p.stat()
    return hashlib.sha1(f"{STAND}|{p}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest()[:20]


def _bewegung(proxy, n_erwartet):
    """Je Proxybild: Bildänderung und ruckartige Kamerabewegung."""
    cap, vor, diff, sx, sy = cv2.VideoCapture(str(proxy)), None, [], [], []
    while True:
        ok, b = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, (160, max(16, round(160 * g.shape[0] / g.shape[1]))), interpolation=cv2.INTER_AREA)
        if vor is None:
            diff.append(0.0), sx.append(0.0), sy.append(0.0)
        else:
            diff.append(float(cv2.absdiff(g, vor).mean()))
            (dx, dy), guete = cv2.phaseCorrelate(vor.astype(np.float32), g.astype(np.float32))
            gut = guete > .15 and abs(dx) < 25 and abs(dy) < 25
            sx.append(dx if gut else 0.0), sy.append(dy if gut else 0.0)
        vor = g
    cap.release()
    if not diff:
        return np.zeros(max(1, n_erwartet)), np.zeros(max(1, n_erwartet))
    # Wackeln = Richtungswechsel der Kamerabewegung, ein ruhiger Schwenk zählt nicht
    ruck = np.abs(np.diff(sx, prepend=sx[0])) + np.abs(np.diff(sy, prepend=sy[0]))
    return np.array(diff), ruck


def _szenen(proxy, dauer):
    from scenedetect import AdaptiveDetector, detect
    liste = detect(str(proxy), AdaptiveDetector(min_scene_len=8))
    grenzen = [0.0] + [a.frame_num / RASTER_FPS for a, _ in liste[1:]] + [dauer]
    return [[round(a, 3), round(b, 3)] for a, b in zip(grenzen, grenzen[1:]) if b - a > .3] or [[0.0, dauer]]


def _sichte(pfad, info, schritt):
    d = info["dauer"]
    with tempfile.TemporaryDirectory() as tmp:
        proxy, roh = Path(tmp) / "p.mp4", Path(tmp) / "b.rgb"
        b = 480
        h = max(2, round(b * info["hoehe"] / max(1, info["breite"]) / 2) * 2)
        ffmpeg("-v", "error", "-i", pfad, "-filter_complex",
               f"[0:v:0]setpts=PTS-STARTPTS,split=2[x][y];[x]fps={RASTER_FPS},scale=320:-2[p];"
               f"[y]fps=1/{schritt}:round=down:start_time=0,scale={b}:{h}:flags=area[q]",
               "-map", "[p]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p", proxy,
               "-map", "[q]", "-f", "rawvideo", "-pix_fmt", "rgb24", roh)
        bilder = np.fromfile(roh, np.uint8)
        n = len(bilder) // (b * h * 3)
        if not n:
            raise MonkFehler("keine Bilder lesbar")
        bilder = bilder[:n * b * h * 3].reshape(n, h, b, 3)
        diff, ruck = _bewegung(proxy, int(d * RASTER_FPS))
        szenen = _szenen(proxy, d)
    t = np.arange(n) * schritt
    grau = [cv2.cvtColor(x, cv2.COLOR_RGB2GRAY) for x in bilder]

    def fenster(w, zeit, f):
        i = int(zeit * RASTER_FPS)
        x = w[max(0, i - 8):i + 18]
        return float(f(x)) if len(x) else 0.0
    return dict(szenen=szenen, t=t,
                schaerfe=np.array([cv2.Laplacian(g, cv2.CV_64F).var() for g in grau]),
                hell=np.array([g.mean() for g in grau]), kontrast=np.array([g.std() for g in grau]),
                farbe=bilder.reshape(n, -1, 3).mean(1),
                bewegung=np.array([fenster(diff, z, np.median) for z in t]),
                wackeln=np.array([fenster(ruck, z, np.mean) for z in t]),
                klein=np.stack([cv2.resize(x, (224, 224), interpolation=cv2.INTER_AREA) for x in bilder]))


def _vektoren(augen, bilder):
    """Rechnet nur Bilder, die sich vom letzten berechneten sichtbar unterscheiden. Spart bei ruhigen Aufnahmen viel Zeit."""
    klein = np.stack([cv2.resize(b, (16, 16), interpolation=cv2.INTER_AREA).astype(np.int16) for b in bilder])
    nimm, von = [0], [0]
    for i in range(1, len(klein)):
        if np.abs(klein[i] - klein[nimm[-1]]).max() > 14:
            nimm.append(i)
        von.append(len(nimm) - 1)
    return augen.bilder(bilder[nimm])[von]


class _Voraus:
    """Sichtet die nächsten Clips schon, während der aktuelle noch verarbeitet wird. Hält nie mehr als eine Handvoll im Speicher."""

    def __init__(self, auftraege):
        self.n = max(1, min(4, (os.cpu_count() or 2) // 3))
        self.pool, self.rest, self.laufend = ThreadPoolExecutor(self.n), list(auftraege), {}

    def hole(self, p):
        while self.rest and len(self.laufend) <= self.n:
            a = self.rest.pop(0)
            self.laufend[a[0]] = self.pool.submit(_sichte, *a)
        return self.laufend.pop(p).result()

    def ende(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


def _aus_cache(ablage):
    try:
        with np.load(ablage) as z:
            return {k: z[k] for k in z.files}
    except (OSError, ValueError, EOFError, BadZipFile):
        return None


def einlesen(projekt, augen=None, melde=print):
    """Liefert (clips, probleme). Bereits gesichtete Dateien kommen aus dem Cache."""
    dateien = projekt.videos()
    if not dateien:
        raise MonkFehler(f"Keine Videos in {projekt.wurzel} gefunden.")
    infos, probleme = [], []
    for p in dateien:
        i = sonde(p)
        if not i or not i["video"] or i["dauer"] < .5:
            probleme.append(f"{projekt.rel(p)}: nicht lesbar oder kürzer als eine halbe Sekunde, übersprungen")
        else:
            infos.append((p, i))
    if not infos:
        raise MonkFehler("Keine der Videodateien ist lesbar.")
    gesamt = sum(i["dauer"] for _, i in infos)
    grob = 1.0 if gesamt <= 1800 else 2.0
    clips = []
    schritte = {p: grob if i["dauer"] >= 6 else .5 for p, i in infos}
    ablagen = {p: projekt.pfad("cache", "sicht", f"{_schluessel(p)}_{schritte[p]}.npz") for p, _ in infos}
    voraus = _Voraus((p, i, schritte[p]) for p, i in infos if not ablagen[p].exists())
    try:
        _lies_clips(projekt, augen, melde, infos, schritte, ablagen, voraus, clips, probleme)
    finally:
        voraus.ende()
    if not clips:
        raise MonkFehler("Kein Clip konnte gesichtet werden:\n" + "\n".join(probleme))
    return clips, probleme


def _lies_clips(projekt, augen, melde, infos, schritte, ablagen, voraus, clips, probleme):
    for nr, (p, i) in enumerate(infos, 1):
        ablage, lag_vor = ablagen[p], p not in voraus.laufend and not any(a[0] == p for a in voraus.rest)
        d = _aus_cache(ablage) if lag_vor else None
        neu = d is None
        if neu:
            melde(f"[{nr}/{len(infos)}] sichte {projekt.rel(p)} ({i['dauer']:.0f} s)")
            try:
                d = _sichte(p, i, schritte[p]) if lag_vor else voraus.hole(p)      # lag vor, war aber beschädigt: neu
            except MonkFehler as f:
                probleme.append(f"{projekt.rel(p)}: {str(f).splitlines()[-1]}, übersprungen")
                continue
            d["szenen"] = np.array(d["szenen"], float)
        if augen is not None and "vek" not in d:
            d["vek"] = _vektoren(augen, d["klein"])
            neu = True
        if neu:
            tmp = ablage.with_suffix(".tmp.npz")
            np.savez_compressed(tmp, **d)
            tmp.replace(ablage)
        clips.append(Clip(p, projekt.rel(p), i, d["szenen"].tolist(), d["t"], d["schaerfe"], d["hell"],
                          d["bewegung"], d["wackeln"], d["kontrast"], d["farbe"], d.get("vek") if augen is not None else None))


def ausschnitt(clip, ab, dauer, ziel):
    """Waagerechte Lage des Bildausschnitts (0 links, 1 rechts), wenn die Quelle breiter als das Ziel ist.

    Folgt dem, was sich vor dem ruhigen Hintergrund bewegt. Bewegt sich alles (Kameraschwenk), bleibt es bei der Mitte.
    """
    quelle = clip.info["breite"] / max(1, clip.info["hoehe"])
    if quelle < ziel * 1.12:
        return .5
    h = 54
    b = max(8, round(h * quelle / 2) * 2)
    try:
        roh = ffmpeg("-ss", ab, "-t", max(dauer, .4), "-i", clip.pfad, "-map", "0:v:0", "-vf", f"fps=6,scale={b}:{h}:flags=area,format=gray",
                     "-f", "rawvideo", "-", roh=True)
    except MonkFehler:
        return .5
    x = np.frombuffer(roh, np.uint8)
    x = x[:len(x) // (b * h) * b * h].reshape(-1, h, b).astype(np.float32)
    if len(x) < 2:
        return .5
    abw = np.abs(x - np.median(x, axis=0)).mean(0) + np.abs(np.diff(x, axis=0)).mean(0)
    spalten = np.maximum(0, abw - np.median(abw) - 1.5).sum(0)
    if spalten.sum() < 25 or (abw > 6).mean() > .6:
        return .5
    w = max(1, round(h * ziel))
    summe = np.convolve(spalten, np.ones(w), "valid") / spalten.sum()
    lage = np.linspace(0, 1, len(summe))
    # unter gleich guten Lagen die, in der das Geschehen mittig liegt
    schwer = (np.arange(b) * spalten).sum() / spalten.sum()
    mitte = np.arange(len(summe)) + w / 2
    return round(float(lage[np.argmax(summe - .25 * np.abs(mitte - schwer) / b)]), 3)


def etiketten(clips, augen, n=4):
    """Was ist drin? Kurzbeschreibung je Clip, damit auch reine Textmodelle Bescheid wissen."""
    if augen is None or any(c.vek is None for c in clips):
        return {c.name: [] for c in clips}
    T = augen.texte(ETIKETTEN)
    alle = np.concatenate([c.vek for c in clips]) @ T.T
    mitte = alle.mean(0) if len(clips) > 3 else 0
    aus = {}
    for c in clips:
        s = np.sort(c.vek @ T.T, axis=0)[-max(1, len(c.vek) // 3):].mean(0)
        wert = s + .5 * (s - mitte)
        aus[c.name] = [ETIKETTEN[i] for i in np.argsort(-wert)[:n] if s[i] > max(.06, .6 * s.max())]
    return aus


def speichere_uebersicht(projekt, clips, tags):
    p = projekt.pfad("material.json")
    p.write_text(json.dumps([{"datei": c.name, "dauer_s": round(c.info["dauer"], 1), "szenen": len(c.szenen),
                              "ton": c.info["ton"], "format": f"{c.info['breite']}x{c.info['hoehe']}",
                              "zu_sehen": tags.get(c.name, [])} for c in clips], ensure_ascii=False, indent=1), encoding="utf-8")
    return p
