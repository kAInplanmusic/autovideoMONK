"""Der Moment, in dem etwas passiert: der Hammer trifft, die Tür geht auf, jemand springt. Er gehört auf den Schlag.

monk sucht in jeder gewählten Szene die stärkste kurze Bewegung vor dem ruhigen Hintergrund. Gibt es eine klare, verschiebt es den Anfang der Szene
um höchstens einen halben Schlag, sodass sie genau auf einen Schlag fällt. Der Schnitt selbst bleibt, wo er ist. Gibt es keine, ändert sich nichts.
"""
import os
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from . import MonkFehler
from .ff import ffmpeg

JE_S, BREITE, HOEHE = 25, 160, 90
KLAR = 2.5              # so viel stärker als die übliche Bewegung der Szene muss der Moment sein
MINDESTENS = 1.2        # und so viel Bildänderung (0 bis 255, Mittel übers Bild) muss er haben
VORLAUF, NACHLAUF = .24, .3             # so viel vom Ansatz und vom Ausklang soll man sehen
WEITESTENS = .45        # Sekunden, um die sich eine Szene verschieben darf


def kurve(bilder):
    """Bewegung je Bild ohne die der Kamera"""
    aus, vor = [0.0], None
    for b in bilder:
        b = b.astype(np.float32)
        if vor is not None:
            (dx, dy), guete = cv2.phaseCorrelate(vor, b)
            if guete > .15 and max(abs(dx), abs(dy)) > .3 and max(abs(dx), abs(dy)) < 25:
                vor = cv2.warpAffine(vor, np.float32([[1, 0, dx], [0, 1, dy]]), (b.shape[1], b.shape[0]), borderMode=cv2.BORDER_REPLICATE)
            r = max(2, b.shape[1] // 16)
            aus.append(float(np.abs(b - vor)[r:-r, r:-r].mean()))
        vor = b
    return np.array(aus)


def spitze(k):
    """Nummer des Bildes mit dem klaren Höhepunkt der Bewegung, sonst None"""
    if len(k) < 8:
        return None
    k = np.convolve(np.pad(k[1:], 1, mode="edge"), (.25, .5, .25), "valid")
    i, ruhe = int(np.argmax(k)), float(np.median(k))
    if k[i] < max(MINDESTENS, KLAR * ruhe):
        return None
    weit = np.ones(len(k), bool)
    weit[max(0, i - 7):i + 8] = False               # ein zweiter, gleich starker Moment woanders: dann ist keiner der eine
    return None if weit.any() and k[weit].max() > .8 * k[i] else i + 1


def finde(clip, ab, dauer):
    """Sekunde im Clip, in der zwischen ab und ab + dauer am meisten passiert, sonst None"""
    try:
        roh = ffmpeg("-ss", round(ab, 3), "-t", round(dauer, 3), "-i", clip.pfad, "-map", "0:v:0", "-an", "-vf", f"fps={JE_S},scale={BREITE}:{HOEHE}:flags=area,format=gray", "-f", "rawvideo", "-",
                     roh=True)
    except MonkFehler:
        return None
    x = np.frombuffer(roh, np.uint8)
    i = spitze(kurve(x[:len(x) // (BREITE * HOEHE) * BREITE * HOEHE].reshape(-1, HOEHE, BREITE)))
    return None if i is None else ab + i / JE_S


def auf_den_schlag(plan, clips, m, plaetze, frei):
    """Verschiebt Szenen so, dass ihr Moment auf einen Schlag fällt. frei(Szene) -> (frühester, spätester Anfang im Clip)."""
    if not m.get("takt_sicher"):
        return
    idx, fps, musik_ab = {c.name: c for c in clips}, plan["fps"], plan["musik"]["ab_s"]
    offen = [s for s in plaetze if not s.get("effekt") and not idx[s["quelle"]].info.get("foto") and s["bis"] - s["von"] >= (VORLAUF + NACHLAUF + .3) * fps]
    grenzen = {s["nr"]: frei(s) for s in offen}
    offen = [s for s in offen if grenzen[s["nr"]][1] - grenzen[s["nr"]][0] > .04]
    with ThreadPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
        momente = list(pool.map(lambda s: finde(idx[s["quelle"]], s["ab_s"], (s["bis"] - s["von"]) / fps), offen))
    schlaege = np.asarray(m["schlaege"]) - musik_ab
    for s, t in zip(offen, momente):
        if t is None:
            continue
        von, bis = s["von"] / fps, s["bis"] / fps
        ziele = schlaege[(schlaege >= von + VORLAUF) & (schlaege <= bis - NACHLAUF)]
        anfaenge = [round(float(t - (z - von)), 3) for z in ziele]
        lo, hi = grenzen[s["nr"]]
        gut = [a for a in anfaenge if lo - 1e-6 <= a <= hi + 1e-6 and abs(a - s["ab_s"]) <= WEITESTENS]
        if gut:
            s["ab_s"] = min(gut, key=lambda a: abs(a - s["ab_s"]))
            if s.get("warum"):
                s["warum"]["fuer"] = [*s["warum"].get("fuer", []), "moment"]
