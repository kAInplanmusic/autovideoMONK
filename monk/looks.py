"""Looks nach Augenschein wählen: dasselbe Bild aus deinem Material in allen Farbstimmungen. Rechnet nur Standbilder, kein Video."""
import os
import re
from concurrent.futures import ThreadPoolExecutor

from . import MonkFehler, effekte as ef

# Nur Stile, die man sieht. Name in effekte.STIL: so heißt der Look für Menschen, "im NAMEN-Look" versteht monk
NAMEN = {
    "cinematic": "Kino", "reise": "Reise", "hochzeit": "Hochzeit", "mode": "Mode", "minimal": "Minimal", "portraetfilm": "Porträtfilm", "diafilm": "Diafilm",
    "kinofilm_tag": "Tageslicht-Kinofilm", "kinofilm_kunstlicht": "Kunstlicht-Kinofilm", "film16mm": "16-mm-Film", "super8": "Super-8", "sofortbild": "Sofortbild",
    "vintage": "Vintage", "digicam": "Digicam", "camcorder": "Camcorder", "vhs": "VHS", "koernig_sw": "Körniges Schwarzweiß", "noir": "Film noir", "horror": "Horror",
    "hartes_sw": "Hartes Schwarzweiß", "weiches_sw": "Weiches Schwarzweiß", "rotfilter_sw": "Rotfilter-Schwarzweiß", "nur_rot": "Nur-Rot", "goldene_stunde": "Goldene Stunde",
    "traurig": "Traurig", "duester": "Düster", "nacht": "Nacht", "neon": "Neon", "pastell": "Pastell", "technicolor": "Technicolor",
}
_WUNSCH = r"\W*(?:(?:bitte|mal|kannst du|zeig\w*|mir|uns|welche|was für|die|alle|deine|verschiedene|gibt es|hast du|für|von|an|szene|\d+|looks?|farblooks|farbstimmungen|stile)\W*)+"


def satz(name):
    """So sagt man monk, dass man diesen Look will"""
    return f"im {NAMEN[name]}-Look"


def gewuenscht(text):
    """„Zeig mir die Looks“ -> True, mit Szene -> ihre Nummer, sonst None"""
    t = text.lower()
    if not re.search(r"\b(?:looks|farblooks|farbstimmungen|stile)\b", t) or not re.fullmatch(_WUNSCH, t):
        return None
    m = re.search(r"szene (\d+)", t)
    return int(m[1]) if m else True


def stelle(p, plan=None, nr=None):
    """(Datei, Sekunde) des Bildes, an dem verglichen wird: die gewünschte Szene, sonst die längste. Ohne Fassung das erste Video."""
    from .ff import sonde
    if plan is None:
        for d in p.videos():
            if (i := sonde(d)) and i["video"]:
                return d, i["dauer"] / 2
        raise MonkFehler("In diesem Ordner ist noch kein Video, an dem ich die Looks zeigen kann.")
    l = plan["plaetze"]
    s = next((x for x in l if x["nr"] == nr), None) if nr else max(l, key=lambda x: x["bis"] - x["von"])
    if s is None:
        raise MonkFehler(f"Szene {nr} gibt es nicht. Das Video hat {len(l)} Szenen.")
    return p.wurzel / s["quelle"], s["ab_s"] + (s["bis"] - s["von"]) / plan["fps"] / 2


def bild(quelle, t, name, ziel, groesse=360):
    """Ein Standbild im Look name (None: wie gefilmt). Erst groß rechnen, dann verkleinern, sonst stimmt das Korn nicht."""
    from .ff import ffmpeg, hdr_filter, sonde
    i = sonde(quelle)
    if not i or not i["video"]:
        raise MonkFehler(f"{quelle.name} kann ich nicht lesen.")
    klein = lambda n: f"scale={n}:{n}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    f = [*hdr_filter(i), klein(2 * groesse), "format=yuv420p"]
    if name:
        kurz = 2 * groesse * min(i["breite"], i["hoehe"]) / max(i["breite"], i["hoehe"])
        f.append(ef.filterkette(ef.STIL[name][2]["filter"], skala=kurz / 1080))
    ffmpeg("-v", "error", "-ss", max(0, min(t, i["dauer"] - .2)), "-i", quelle, "-map", "0:v:0", "-frames:v", 1, "-vf", ",".join([*f, klein(groesse), "format=yuvj420p"]), ziel)
    if not ziel.is_file():
        raise MonkFehler(f"Aus {quelle.name} bekomme ich an dieser Stelle kein Bild.")
    return ziel


def uebersicht(p, plan=None, nr=None):
    """Alle Looks auf einem Blatt -> Pfad des Bildes"""
    import tempfile
    from pathlib import Path

    from PIL import Image, ImageOps

    from . import gestaltung as g, pruefen
    quelle, t = stelle(p, plan, nr)
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        def eins(name):
            try:
                with Image.open(bild(quelle, t, name, Path(tmp) / f"{name}.jpg")) as b:
                    return name, b.convert("RGB")
            except MonkFehler:
                if name is None:
                    raise
                return name, None           # dieses FFmpeg kann den Filter nicht
        fertig = [(n, b) for n, b in pool.map(eins, [None, *NAMEN]) if b]
    form = pruefen.bogenform(*fertig[0][1].size)
    return pruefen.bogen([(ImageOps.pad(b, g.ZELLE[form]), "", NAMEN.get(n, "wie gefilmt"), "") for n, b in fertig], p.pfad("boegen", "looks.jpg"), form)
