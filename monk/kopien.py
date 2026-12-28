"""Kleine Kopien von 4K-Aufnahmen, nur für die Vorschau. Eine Szene rechnet damit etwa zehnmal so schnell.

Sie entstehen nur, wenn der Mensch nicht wartet (sichten.py), denn eine Kopie dauert länger als eine Vorschau. Das fertige Video nimmt immer das Original.
Jedes Bild der Kopie steht an derselben Stelle wie im Original. Nur der Anfang ist 0 statt info["start"].
"""
import copy

from . import MonkFehler
from .ff import ffmpeg, hdr_filter, sonde
from .material import _schluessel
from .projekt import fest

AB = 1920 * 1200        # kleinere Aufnahmen sind auch so schnell
KURZ = 720              # kurze Seite der Kopie: reicht für die Vorschau, auch hochkant aus querem Bild
VERSUCHE = 5


def lohnt(info):
    return info["breite"] * info["hoehe"] > AB


def ziel(projekt, pfad):
    return projekt.eigen / "cache" / "kopien" / f"{_schluessel(pfad)}.mp4"


def _versuche(z):
    try:
        return int(z.with_suffix(".versuch").read_text())
    except (OSError, ValueError):
        return 0


def offen(projekt):
    """Große Videos, von denen eine kleine Kopie fehlt. Woran es mehrmals gescheitert ist, zählt nicht."""
    aus = []
    for f in projekt.videos():
        try:
            if (i := sonde(f)) and i["video"] and lohnt(i) and not (z := ziel(projekt, f)).exists() and _versuche(z) < VERSUCHE:
                aus.append(f)
        except OSError:
            continue
    return aus


def mache(projekt, pfad):
    """Rechnet die Kopie. Liefert ihren Ort."""
    i, z = sonde(pfad), ziel(projekt, pfad)
    projekt.pfad("cache", "kopien", "x")
    z.with_suffix(".versuch").write_text(str(_versuche(z) + 1))        # zählt auch, wenn der Rechner dabei ausgeht
    b, h = i["breite"], i["hoehe"]
    k = min(1, KURZ / min(b, h))
    f = (["bwdif=mode=send_frame:parity=auto:deint=interlaced"] if i.get("halbbilder") else []) + hdr_filter(i)
    f += [f"scale={round(b * k / 2) * 2}:{round(h * k / 2) * 2}:flags=bicubic", "setsar=1", "format=yuv420p"]
    tmp = z.with_name(f"tmp_{z.name}")
    try:
        ffmpeg("-v", "error", "-y", "-i", pfad, "-map", "0:v:0", "-vf", ",".join(f), "-an", "-sn", "-dn", "-map_metadata", -1, "-vsync", "passthrough", "-enc_time_base", -1,
               "-c:v", "libx264", "-preset", "veryfast", "-crf", 20, "-g", 12, "-bf", 0, tmp)
        neu = sonde(tmp)
        if not neu or neu["dauer"] < (i["dauer"] - max(0, i["start"])) * .98 - .5:         # MKV rechnet den späten Anfang in die Dauer hinein
            raise MonkFehler("Die kleine Kopie ist nicht vollständig.")
        fest(tmp)
        tmp.replace(z)
    finally:
        tmp.unlink(missing_ok=True)
    z.with_suffix(".versuch").unlink(missing_ok=True)
    return z


def fuer(projekt, clip):
    """Der Clip, wie ihn die Vorschau lesen soll: die kleine Kopie, wenn es sie gibt"""
    if not lohnt(clip.info):
        return clip
    z = ziel(projekt, clip.pfad)
    if not z.exists() or not (i := sonde(z)):
        return clip
    neu = copy.copy(clip)
    neu.pfad = z
    neu.info = {**clip.info, "start": 0.0, "breite": i["breite"], "hoehe": i["hoehe"], "pixel": i["pixel"], "behaelter": i["behaelter"], "codec": i["codec"],
                "hdr": False, "halbbilder": False, "gestaucht": False}
    return neu
