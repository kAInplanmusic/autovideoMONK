"""Kurze Geräusche auf den Schnitten. monk erzeugt sie selbst, deshalb sind sie frei. Eigene Klänge gehen vor: Dateien im Unterordner „Geräusche“."""
import re

import numpy as np

SR = 48000
ARTEN = {"wusch": "Wusch, ein kurzes Vorbeirauschen", "klick": "Klick, wie ein Fotoapparat", "tief": "tiefer Schlag"}
WORT = (r"(?:geräuschen?|klängen?|sound\s?effe[ck]te?n?s?|sfx|sounds?|whoosh(?:e[sn]?|\w*)?|wusch\w*|swoosh\w*|zisch\w*|klick\w*|clicks?|kamera\s?klick\w*|shutter\w*"
        r"|(?:tiefe[nrs]?\s+)?schläge?n?|(?:bass|deep)\s?(?:schläge?n?|hits?|drops?)|hits?|impacts?|boom\w*)")
GIPFEL = "hoehepunkt"   # nur auf dem Höhepunkt, siehe wirkung.py
ABSTAND_S = 1.4         # auf manchen Schnitten: so weit liegen zwei Geräusche mindestens auseinander


def art(wort):
    w = wort.lower()
    return "klick" if re.search(r"kli|clic|shutter", w) else "tief" if re.search(r"schl|hit|impact|boom|bass|deep|drop", w) else "wusch"


def _band(x, von, bis):
    """Grenzt Rauschen auf einen Bereich ein"""
    f = np.fft.rfft(x)
    hz = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(f / (1 + (hz / np.maximum(bis, 1)) ** 4) * (hz / von) ** 2 / (1 + (hz / von) ** 2), len(x))


def erzeuge(name, saat=0):
    """(Töne als n x 2, Stelle in Samples, die genau auf den Schnitt gehört)"""
    r = np.random.default_rng(saat)
    if name == "klick":
        n = int(.16 * SR)
        t = np.arange(n) / SR
        x = sum(_band(r.normal(size=n), 900, 6000) * np.exp(-np.maximum(0, t - ab) / .006) * (t >= ab) * g for ab, g in ((.004, 1), (.062, .7)))
        x, mitte = np.stack([x, x], 1), int(.004 * SR)
    elif name == "tief":
        n = int(.9 * SR)
        t = np.arange(n) / SR
        x = np.sin(2 * np.pi * (42 * t + 38 * .07 * (1 - np.exp(-t / .07)))) * np.exp(-t / .24) + .25 * _band(r.normal(size=n), 60, 500) * np.exp(-t / .03)
        x, mitte = np.stack([x, x], 1), 0
    else:
        n, mitte = int(.62 * SR), int(.3 * SR)
        t = (np.arange(n) - mitte) / SR
        huelle = np.where(t < 0, np.exp(t / .075), np.exp(-t / .095))
        dumpf, hell = (np.stack([_band(r.normal(size=n), 180, g) for _ in range(2)], 1) for g in (900, 4200))
        hoch = np.clip(1 + t / .3, 0, 1)[:, None] ** 2 if n else 0
        seite = np.stack([np.clip(.75 - t, .3, 1.1), np.clip(.75 + t, .3, 1.1)], 1)       # zieht von links nach rechts
        x = (dumpf * (1 - .6 * hoch) + hell * hoch) * huelle[:, None] * seite * (1 if saat % 2 else 1)
        x = x[:, ::-1] if saat % 2 else x
    blende = min(len(x) // 4, 240)
    x[-blende:] *= np.linspace(1, 0, blende)[:, None]
    x[:min(48, mitte or 1)] *= np.linspace(0, 1, min(48, mitte or 1))[:, None]
    return (x / np.abs(x).max()).astype(np.float32), mitte


def stellen(plan, dichte):
    """Bilder, auf denen ein Geräusch sitzt. „manche“: nicht dichter als ABSTAND_S, zuerst dort, wo die Musik umschlägt oder ein Übergang liegt"""
    pl, fps = plan["plaetze"], plan["fps"]
    if dichte == GIPFEL:
        return [s["von"] for s in pl[1:] if s.get("rolle") == "hoehepunkt"][:1]
    alle = [(s["von"], 2 * (s.get("uebergang", "schnitt") != "schnitt") + (s.get("stufe") != v.get("stufe"))) for v, s in zip(pl, pl[1:])]
    if dichte == "jeder":
        return [a for a, _ in alle]
    aus = []
    for a, _ in sorted(alle, key=lambda x: (-x[1], x[0])):
        if all(abs(a - b) >= ABSTAND_S * fps for b in aus):
            aus.append(a)
    return sorted(aus)


def spur(plan, n, pegel, eigene=(), lade=None):
    """Eigene Tonspur so lang wie das Video. pegel: Lautstärke der Musik, damit die Geräusche dazu passen"""
    wahl, aus = plan["auftrag"].get("geraeusche"), np.zeros((n, 2), np.float32)
    if not wahl:
        return aus
    stuecke = [(lade(f), None) for f in eigene] if eigene else [erzeuge(wahl[0], k) for k in range(4)]
    laut = min(.5, max(.05, 2.2 * pegel)) * 10 ** ((plan["auftrag"].get("geraeusche_db") or 0) / 20)
    for i, bild in enumerate(stellen(plan, wahl[1])):
        x, mitte = stuecke[i % len(stuecke)]
        if not len(x):
            continue
        if mitte is None:               # eigene Datei: Der lauteste Punkt gehört auf den Schnitt, wenn er früh kommt
            mitte = int(np.argmax(np.abs(x).max(1)))
            mitte = mitte if mitte < SR else 0
            x = x / max(1e-4, np.abs(x).max())
        a = round(bild / plan["fps"] * SR) - mitte
        x = x[max(0, -a):][:n - max(0, a)]
        a = max(0, a)
        aus[a:a + len(x)] += x * laut
    return aus
