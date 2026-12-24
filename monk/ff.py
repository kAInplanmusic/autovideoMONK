"""Dünne Hülle um ffmpeg/ffprobe."""
import functools
import json
import shutil
import subprocess
import tempfile
import time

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


def ffmpeg_mit_stand(stand, *args, ein=None):
    """Wie ffmpeg(), ruft aber laufend stand(fertige Bilder) auf."""
    befehl = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-nostats", "-progress", "pipe:1"] + [str(a) for a in args]
    with tempfile.TemporaryFile() as fehler:        # Datei statt Röhre: viele Meldungen können nichts blockieren
        with subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=fehler, cwd=ein, text=True) as r:
            try:
                for z in r.stdout:
                    if z.startswith("frame=") and z[6:].strip().isdigit():
                        stand(int(z[6:]))
            except BaseException:
                r.kill()
                raise
        if r.returncode:
            fehler.seek(0)
            raise MonkFehler("ffmpeg-Fehler:\n" + fehler.read().decode("utf-8", "replace")[-900:])


class Restzeit:
    """Schätzt aus der bisherigen Geschwindigkeit. Sagt nichts, solange es noch zu wenig weiß, und mit der Zeit seltener."""

    def __init__(self, gesamt, melde=None, uhr=time.monotonic):
        self.gesamt, self.fertig, self.melde, self.uhr = gesamt, 0.0, melde, uhr
        self.start, self.naechste = uhr(), 5.0

    def text(self):
        t = self.uhr() - self.start
        if t < 3 or self.fertig <= 0 or self.fertig >= self.gesamt:
            return ""
        s = t / self.fertig * (self.gesamt - self.fertig)
        return "noch etwa " + (f"{max(5, round(s / 5) * 5)} s" if s < 55 else f"{round(s / 60)} min" if s < 5400 else f"{s / 3600:.1f} Stunden".replace(".", ","))

    def stand(self, fertig, was):
        self.fertig = fertig
        t = self.uhr() - self.start
        if self.melde and t >= self.naechste and self.text():
            self.naechste = t * 1.25 + 5
            self.melde(f"  {was}, {self.text()}")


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
    start = d.get("format", {}).get("start_time")
    e = {"start": float(start) if start not in (None, "N/A") else 0.0, "dauer": dauer, "ton": ton, "video": v is not None}
    if v:
        b, h = v.get("width", 0), v.get("height", 0)
        sar = _zahl(str(v.get("sample_aspect_ratio", "")).replace(":", "/"))
        sar = sar if .2 < sar < 5 else 1.0
        pixel = (b, h)
        b = round(b * sar)              # alte Camcorder speichern gestaucht: ab hier zählt, wie das Bild aussehen soll
        dreh = next((s.get("rotation", 0) for s in v.get("side_data_list", []) if "rotation" in s), 0)
        if round(abs(float(dreh))) % 180 == 90:
            b, h, pixel = h, b, pixel[::-1]
        e.update(pixel=pixel, gestaucht=abs(sar - 1) > .01, breite=b, hoehe=h, dreh=round(float(dreh)) % 360, fps=_zahl(v.get("avg_frame_rate")) or _zahl(v.get("r_frame_rate")),
                 hdr=v.get("color_transfer") in ("smpte2084", "arib-std-b67"))
    return e
