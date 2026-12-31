"""Dünne Hülle um ffmpeg/ffprobe."""
import contextlib
import copy
import functools
import glob
import json
import os
import select
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from . import MonkFehler

GEDULD = 120        # Sekunden, in denen ein Programm weder rechnet noch liest. Danach hängt es, etwa an einem Netzlaufwerk


class Haengt(MonkFehler):
    pass


def _regung(nr):
    """Rechenzeit und gelesene Bytes. Ändert sich beides nicht, wartet das Programm auf etwas, das nicht kommt. None: hier nicht messbar."""
    try:
        t = Path(f"/proc/{nr}/stat").read_text().rpartition(")")[2].split()
        return t[11], t[12], Path(f"/proc/{nr}/io").read_text().split("\n")[0]
    except (OSError, IndexError):
        return None


class _Aufsicht:
    """Sagt, ob ein Programm hängt. Langsam ist erlaubt, Stillstand nicht."""

    def __init__(self, p):
        self.p, self.stand, self.seit = p, _regung(p.pid), time.monotonic()

    def haengt(self):
        neu, jetzt = _regung(self.p.pid), time.monotonic()
        if neu is None or neu != self.stand:
            self.stand, self.seit = neu, jetzt
        return jetzt - self.seit > GEDULD


def lauf(befehl, **k):
    """Wie subprocess.run mit eingesammelter Ausgabe, wartet aber nicht ewig auf ein hängendes Laufwerk."""
    p = subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **k)
    wacht = _Aufsicht(p)
    try:
        while True:
            try:
                aus, fehler = p.communicate(timeout=min(2, GEDULD))
                return subprocess.CompletedProcess(befehl, p.returncode, aus, fehler)
            except subprocess.TimeoutExpired:
                if wacht.haengt():
                    raise Haengt("Eine Datei antwortet nicht. Liegt sie auf einem Netzlaufwerk oder einem defekten Stick?")
    except BaseException:
        p.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):       # hängt das Laufwerk ganz, lässt sich nicht einmal beenden
            p.communicate(timeout=5)
        raise


def ffmpeg(*args, ein=None, roh=False):
    """Führt ffmpeg aus. roh=True liefert stdout als Bytes, sonst stderr als Text."""
    if not shutil.which("ffmpeg"):
        raise MonkFehler("ffmpeg fehlt. Installieren mit: sudo apt install ffmpeg")
    befehl = ["ffmpeg", "-hide_banner", "-nostdin", "-y"] + ([] if not roh else ["-v", "error"]) + [str(a) for a in args]
    r = lauf(befehl, cwd=ein)
    if r.returncode:
        raise MonkFehler("ffmpeg-Fehler:\n" + r.stderr.decode("utf-8", "replace")[-900:])
    return r.stdout if roh else r.stderr.decode("utf-8", "replace")


def ffmpeg_stuecke(groesse, *args):
    """Was ffmpeg ausgibt, Stück für Stück zu je groesse Bytes, das letzte kann kürzer sein. So liegt nie eine ganze Aufnahme im Speicher."""
    if not shutil.which("ffmpeg"):
        raise MonkFehler("ffmpeg fehlt. Installieren mit: sudo apt install ffmpeg")
    with tempfile.TemporaryFile() as fehler:
        p = subprocess.Popen(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-v", "error", *map(str, args)], stdout=subprocess.PIPE, stderr=fehler)
        wacht, puffer = _Aufsicht(p), bytearray()
        try:
            while True:
                wacht.seit = time.monotonic()           # nur das Warten auf ffmpeg zählt, nicht die Rechenzeit des Empfängers
                while not select.select([p.stdout], [], [], min(2, GEDULD))[0]:
                    if wacht.haengt():
                        raise Haengt("Eine Datei antwortet nicht. Liegt sie auf einem Netzlaufwerk oder einem defekten Stick?")
                t = os.read(p.stdout.fileno(), 1 << 20)
                if not t:
                    break
                puffer += t
                ganz = len(puffer) // groesse * groesse
                for i in range(0, ganz, groesse):
                    yield bytes(puffer[i:i + groesse])
                del puffer[:ganz]
            if p.wait():
                fehler.seek(0)
                raise MonkFehler("ffmpeg-Fehler:\n" + fehler.read().decode("utf-8", "replace")[-900:])
            if puffer:
                yield bytes(puffer)
        finally:
            if p.poll() is None:
                p.kill()
            p.stdout.close()
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.wait(5)


def ffmpeg_zahlen(*args):
    """Ton als Reihe von Kommazahlen (f32le). Liegt nur einmal im Speicher, nicht doppelt wie beim Einsammeln am Stück."""
    b = bytearray()
    for t in ffmpeg_stuecke(1 << 20, *args):
        b += t
    return np.frombuffer(b, np.float32, len(b) // 4)


def ffmpeg_mit_stand(stand, *args, ein=None):
    """Wie ffmpeg(), ruft aber laufend stand(fertige Bilder) auf."""
    befehl = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-nostats", "-progress", "pipe:1"] + [str(a) for a in args]
    with tempfile.TemporaryFile() as fehler:        # Datei statt Röhre: viele Meldungen können nichts blockieren
        with subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=fehler, cwd=ein, text=True) as r:
            fertig, haengt, wacht = threading.Event(), [], _Aufsicht(r)

            def pass_auf():
                while not fertig.wait(min(2, GEDULD)):
                    if wacht.haengt():
                        haengt.append(True)
                        r.kill()
                        return
            threading.Thread(target=pass_auf, daemon=True).start()
            try:
                for z in r.stdout:
                    if z.startswith("frame=") and z[6:].strip().isdigit():
                        stand(int(z[6:]))
            except BaseException:
                r.kill()
                raise
            finally:
                fertig.set()
        if haengt:
            raise Haengt("Eine Datei antwortet nicht. Liegt sie auf einem Netzlaufwerk oder einem defekten Stick?")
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


def _auskunft(*frage):
    """Was dieses FFmpeg kann, Zeile für Zeile. Bricht es mitten in der Liste ab, wird noch einmal gefragt. Halbe Antworten gelten nie: Die Aufrufer merken sich das Ergebnis."""
    for _ in range(2):
        r = lauf(["ffmpeg", "-hide_banner", *frage], text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.splitlines()
    raise MonkFehler("FFmpeg antwortet nicht. Bitte noch einmal versuchen, sonst hilft: monk doktor")


@functools.lru_cache(maxsize=None)
def filter_da(name):
    zeilen = _auskunft("-filters")
    return any(z.split()[1:2] == [name] for z in zeilen)


@functools.lru_cache(maxsize=None)
def rauschfilter_verzug():
    """Um so viele Werte (bei 48 kHz) gibt afftdn den Ton zu spät heraus. FFmpeg 6.1: 1200, das sind 25 ms. FFmpeg 4.4: 0. Deshalb gemessen statt gewusst."""
    x = np.frombuffer(ffmpeg("-f", "lavfi", "-i", "aevalsrc=if(between(n\\,24000\\,24100)\\,0.8\\,0):s=48000:d=1", "-af", "apad=pad_len=4800,afftdn=nr=16:nf=-40",
                             "-ac", 1, "-f", "f32le", "-", roh=True), np.float32)
    ab = int(np.argmax(np.abs(x) > .4)) - 24000
    return ab if 48 < ab < 4800 else 0


def hdr_filter(info):
    """HDR auf normales Bild umrechnen. Normales Weiß liegt in HDR bei 203 nits (BT.2408). Bis 70 % bleibt alles, wie es ist,
    nur die Lichter darüber werden zusammengeschoben."""
    if not (info.get("hdr") and filter_da("zscale") and filter_da("tonemap")):
        return []
    return ["zscale=t=linear:npl=203", "format=gbrpf32le", "zscale=p=bt709", "tonemap=mobius:param=0.7:desat=0:peak=4.93", "zscale=t=bt709:m=bt709:r=tv"]


@functools.lru_cache(maxsize=None)
def option_da(filter, option):
    zeilen = _auskunft("-h", f"filter={filter}")
    return any(z.split()[:1] == [option] for z in zeilen)


@functools.lru_cache(maxsize=None)
def xfades():
    zeilen = _auskunft("-h", "filter=xfade")
    return frozenset(z.split()[0] for z in zeilen if len(z.split()) > 1 and z.startswith("     "))


@functools.lru_cache(maxsize=None)
def kodierer(name):
    zeilen = _auskunft("-encoders")
    return any(z.split()[1:2] == [name] for z in zeilen)


@functools.lru_cache(maxsize=None)
def entpacker():
    """Namen aller Codecs, die dieses FFmpeg lesen kann"""
    zeilen = _auskunft("-codecs")
    return frozenset(z.split()[1] for z in zeilen if len(z.split()) > 2 and len(z.split()[0]) == 6 and z.split()[0][0] == "D")


@functools.lru_cache(maxsize=None)
def fassung():
    """Erste Zeile von ffmpeg -version. Eine neue Fassung liest vielleicht mehr Dateien."""
    return lauf(["ffmpeg", "-version"], text=True).stdout.split("\n")[0]


def lesbar(spur):
    """Kann diese Spur entpackt werden? Apples Raumklang heißt zwar "apac", FFmpegs apac ist aber ein ganz anderes Format."""
    return spur.get("codec_name") not in (None, "none", "unknown", "apac") and spur.get("codec_tag_string") != "apac" and spur["codec_name"] in entpacker()


def _tonspur(spuren):
    ton = [s for s in spuren if s.get("codec_type") == "audio"]
    return next((i for i, s in enumerate(ton) if lesbar(s)), None)


def tonspur(pfad):
    """Nummer der ersten Tonspur, die sich entpacken lässt. Neue iPhones legen den Raumklang (APAC) davor."""
    r = lauf(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(pfad)], text=True)
    return _tonspur(json.loads(r.stdout or "{}").get("streams", [])) or 0


def _zahl(bruch):
    try:
        a, _, b = str(bruch).partition("/")
        return float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


_gemessen = {}
haengend = set()        # Dateien, auf die FFmpeg vergeblich gewartet hat


def sonde(pfad):
    """Eckdaten einer Mediendatei. None, wenn sie nicht lesbar ist. Unveränderte Dateien werden nur einmal vermessen, bei 500 Clips spart das jedes Mal eine halbe Minute."""
    try:
        s = os.stat(pfad)
    except OSError:
        return _vermesse(pfad)
    k = (str(pfad), s.st_size, s.st_mtime_ns, s.st_ino)
    if k not in _gemessen:
        if (e := _vermesse(pfad)) is None:
            return None
        if len(_gemessen) > 5000:
            _gemessen.clear()
        _gemessen[k] = e
    return copy.deepcopy(_gemessen[k])


def _vermesse(pfad):
    try:
        r = lauf(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(pfad)], text=True)
    except Haengt:
        haengend.add(str(pfad))
        return None
    if r.returncode:
        return None
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    spur = _tonspur(d.get("streams", []))
    dauer = _zahl((v or {}).get("duration") or d.get("format", {}).get("duration") or 0)
    start = d.get("format", {}).get("start_time")
    e = {"start": float(start) if start not in (None, "N/A") else 0.0, "dauer": dauer, "ton": spur is not None, "tonspur": spur or 0, "video": v is not None,
         "behaelter": d.get("format", {}).get("format_name", ""),
         "tags": {k.lower(): str(w) for s in [*d.get("streams", [])[::-1], v or {}, d.get("format", {})] for k, w in (s.get("tags") or {}).items()}}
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
                 codec=v.get("codec_name"), kennung=v.get("codec_tag_string", ""), lesbar=lesbar(v), halbbilder=v.get("field_order") in ("tt", "bb", "tb", "bt"),
                 dolby=next((s["dv_profile"] for s in v.get("side_data_list", []) if "dv_profile" in s), None),
                 hdr=v.get("color_transfer") in ("smpte2084", "arib-std-b67"))
    return e


# --- Grafikchip ----------------------------------------------------------------
def _geraete():
    """Was nach einem Grafikchip aussieht. Ohne so etwas lohnt kein Probelauf."""
    return sorted(glob.glob("/dev/dri/renderD*") + glob.glob("/dev/nvidia[0-9]*"))


def _varianten(geraete):
    """(Art, Vorspann, Filter am Ende, Kodierer, Vorspann zum Entpacken) in der Reihenfolge, in der sie probiert werden"""
    if any("nvidia" in g for g in geraete):
        yield "nvenc", [], "", ["-c:v", "h264_nvenc", "-cq", 23, "-b:v", 0, "-bf", 0], ["-hwaccel", "cuda"]
    for g in (g for g in geraete if "renderD" in g):
        yield (
            "qsv",
            ["-init_hw_device", f"qsv=q:hw,child_device={g}", "-filter_hw_device", "q"],
            ",format=nv12",
            ["-c:v", "h264_qsv", "-global_quality", 23, "-bf", 0],
            ["-hwaccel", "qsv", "-qsv_device", g],
        )
        yield "vaapi", ["-vaapi_device", g], ",format=nv12,hwupload", ["-c:v", "h264_vaapi", "-qp", 23, "-bf", 0], ["-hwaccel", "vaapi", "-hwaccel_device", g]


def _probelauf(vor, nach, kod):
    """Eine Sekunde wirklich kodieren und nachzählen. Die Liste der Kodierer sagt nur, was FFmpeg kennt, nicht was der Chip kann."""
    with tempfile.TemporaryDirectory() as t:
        z = Path(t) / "probe.mp4"
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, vor), "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=25:d=1", "-vf", "format=yuv420p" + nach, *map(str, kod), str(z)],
                           capture_output=True, timeout=30, check=True)
            r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(z)],
                               capture_output=True, text=True, timeout=30)
            return r.stdout.strip().strip(",") == "25"
        except (OSError, subprocess.SubprocessError):
            return False


def hardware():
    """Geprüfter Grafikchip zum Kodieren, sonst None. {"art", "vor", "nach", "kodierer", "entpacken"}. MONK_HARDWARE=aus schaltet ihn ab."""
    if os.environ.get("MONK_HARDWARE", "").lower() in ("aus", "0", "nein"):
        return None
    geraete = _geraete()
    if not geraete:
        return None
    merk = Path(os.environ.get("MONK_HARDWARE_MERK", Path.home() / ".cache" / "autovideomonk" / "hardware.json"))
    stand = [fassung(), *geraete]
    try:
        d = json.loads(merk.read_text(encoding="utf-8"))
        if d["stand"] == stand:
            return d["chip"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    chip = next((dict(art=a, vor=v, nach=n, kodierer=k, entpacken=e) for a, v, n, k, e in _varianten(geraete) if _probelauf(v, n, k)), None)
    try:
        merk.parent.mkdir(parents=True, exist_ok=True)
        merk.write_text(json.dumps({"stand": stand, "chip": chip}), encoding="utf-8")
    except OSError:
        pass
    return chip
