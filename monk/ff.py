"""Dünne Hülle um ffmpeg/ffprobe."""
import functools
import json
import shutil
import subprocess

from . import MonkFehler


def ffmpeg(*args, ein=None, roh=False):
    """Führt ffmpeg aus. roh=True liefert stdout als Bytes, sonst stderr als Text."""
    if not shutil.which("ffmpeg"):
        raise MonkFehler("ffmpeg fehlt. Installieren mit: sudo apt install ffmpeg")
    befehl = ["ffmpeg", "-hide_banner", "-nostdin", "-y"] + ([] if not roh else ["-v", "error"]) + [str(a) for a in args]
    r = subprocess.run(befehl, capture_output=True, cwd=ein)
    if r.returncode:
        raise MonkFehler("ffmpeg-Fehler:\n" + r.stderr.decode("utf-8", "replace")[-900:])
    return r.stdout if roh else r.stderr.decode("utf-8", "replace")


@functools.lru_cache(maxsize=None)
def filter_da(name):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
    return any(z.split()[1:2] == [name] for z in r.stdout.splitlines())


@functools.lru_cache(maxsize=None)
def option_da(filter, option):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-h", f"filter={filter}"], capture_output=True, text=True)
    return any(z.split()[:1] == [option] for z in r.stdout.splitlines())


@functools.lru_cache(maxsize=None)
def xfades():
    r = subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=xfade"], capture_output=True, text=True)
    return frozenset(z.split()[0] for z in r.stdout.splitlines() if len(z.split()) > 1 and z.startswith("     "))


@functools.lru_cache(maxsize=None)
def kodierer(name):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return any(z.split()[1:2] == [name] for z in r.stdout.splitlines())


def _zahl(bruch):
    try:
        a, _, b = str(bruch).partition("/")
        return float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def sonde(pfad):
    """Eckdaten einer Mediendatei. None, wenn sie nicht lesbar ist."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(pfad)],
                       capture_output=True, text=True)
    if r.returncode:
        return None
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    ton = any(s.get("codec_type") == "audio" for s in d.get("streams", []))
    dauer = _zahl((v or {}).get("duration") or d.get("format", {}).get("duration") or 0)
    e = {"dauer": dauer, "ton": ton, "video": v is not None}
    if v:
        b, h = v.get("width", 0), v.get("height", 0)
        dreh = next((s.get("rotation", 0) for s in v.get("side_data_list", []) if "rotation" in s), 0)
        if round(abs(float(dreh))) % 180 == 90:
            b, h = h, b
        e.update(breite=b, hoehe=h, dreh=round(float(dreh)) % 360, fps=_zahl(v.get("avg_frame_rate")) or _zahl(v.get("r_frame_rate")),
                 hdr=v.get("color_transfer") in ("smpte2084", "arib-std-b67"))
    return e
