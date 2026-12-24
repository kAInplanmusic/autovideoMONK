"""Bild zu Bild ohne KI-Dienst: rechnet die Bilder zwischen einem Start- und einem Endbild auf dem eigenen Rechner.

Optischer Fluss (OpenCV DIS): Jeder Bildpunkt wandert von A nach B, dabei wird überblendet. Gut bei ähnlichen Einstellungen
(gleiches Motiv, anderer Winkel oder Zeitpunkt). Haben die Bilder nichts gemeinsam, wird es ein weiches Verlaufen, keine erfundene Handlung.
"""
import cv2
import numpy as np


def aehnlich(a, b):
    """0 bis 1: wie gut sich A nach B verfolgen lässt. Unter etwa 0,35 ist nur noch ein Verlaufen zu erwarten."""
    ga, gb = (cv2.cvtColor(cv2.resize(x, (480, round(480 * x.shape[0] / x.shape[1]))), cv2.COLOR_RGB2GRAY) for x in (a, b))
    orb = cv2.ORB_create(800)
    (ka, da), (kb, db) = orb.detectAndCompute(ga, None), orb.detectAndCompute(gb, None)
    if da is None or db is None or len(ka) < 12 or len(kb) < 12:
        return 0.0
    paare = [m for m, n in (p for p in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2) if len(p) == 2) if m.distance < .75 * n.distance]
    if len(paare) < 8:
        return 0.0
    _, gut = cv2.findHomography(np.float32([ka[m.queryIdx].pt for m in paare]), np.float32([kb[m.trainIdx].pt for m in paare]), cv2.RANSAC, 5)
    return min(1.0, float(gut.sum()) / 60) if gut is not None else 0.0


def _fluss(a, b):
    k = 640 / max(a.shape[:2])
    ga, gb = (cv2.cvtColor(cv2.resize(x, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY) for x in (a, b))
    d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    f = cv2.GaussianBlur(d.calc(ga, gb, None), (0, 0), 3)
    return cv2.resize(f, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR) / k


def bilder(a, b, n):
    """n Bilder von A bis B, beide eingeschlossen. a und b: gleich große RGB-Bilder."""
    if a.shape != b.shape:
        raise ValueError("Start- und Endbild müssen gleich groß sein")
    ab, ba = _fluss(a, b), _fluss(b, a)
    y, x = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32)
    for i in range(n):
        s = i / max(1, n - 1)
        s = s * s * (3 - 2 * s)         # weich anfahren und abbremsen
        if s <= 0 or s >= 1:
            yield a if s <= 0 else b
            continue
        va = cv2.remap(a, x - s * ab[..., 0], y - s * ab[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        vb = cv2.remap(b, x - (1 - s) * ba[..., 0], y - (1 - s) * ba[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        yield cv2.addWeighted(va, 1 - s, vb, s, 0)
