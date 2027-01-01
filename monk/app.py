"""Oberfläche im Browser: monk vom Handy aus bedienen.

Der Server braucht nur die Standardbibliothek. Jedes Gespräch läuft in einem eigenen Prozess (python -m monk.app kind ORDNER)
und spricht zeilenweise JSON. So stören sich zwei Projekte nicht, und Abbrechen beendet wirklich alles, was dazugehört.
Alles, was vom Browser kommt, gilt als unsicher: Namen, Pfade, Nummern.
"""
import base64
import filecmp
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unicodedata
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from . import MonkFehler, aufraeumen, erlaubnis, grund, router, varianten
from .ablage import Ablage, Nein, _hochgeladen, lege_hin, loesche_datei, merke_upload, ohne_pfade, saubere_datei, vom_handy
from .bibliothek import falsches_datum
from .router import gespeichert, speichere
from .projekt import BILD, EIGEN, MUSIK, TEXT, VIDEO, dateisperre, einstellungsdatei, fest, nummer, schreibe_json

TYP = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".webm": "video/webm",
    ".mts": "video/mp2t",
    ".m2ts": "video/mp2t",
    ".mpg": "video/mpeg",
    ".mpeg": "video/mpeg",
    ".3gp": "video/3gpp",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".opus": "audio/ogg",
    ".wma": "audio/x-ms-wma",
    ".aif": "audio/aiff",
    ".aiff": "audio/aiff",
    ".jpg": "image/jpeg",
}
MB, GB = 1 << 20, 1 << 30
TEIL, GROESSTE, RESERVE = 8 * MB, 100 * GB, 2 * GB     # Stück beim Hochladen, größte Datei, so viel Platz bleibt immer frei
GESPRAECHE, UNTAETIG, STROEME = 2, 2 * 3600, 24
ANGEMELDET = 30 * 86400            # so lange darf man wegbleiben, siehe Zugang.verlaengert
ARTEN = {"standard": "Beste Qualität", "ausgewogen": "Ausgewogen", "klein": "Klein", "schnell": "Schnell"}


def medien_url(name, rel, pfad, **mehr):
    return "/medien?" + urlencode({"p": name, "d": rel, "z": int(pfad.stat().st_mtime), **mehr})


def _im_browser(d):
    """monk schreibt H.264 in mp4, nur für besondere Ziele etwas anderes."""
    return d.suffix == ".mp4" and not d.stem.endswith(("_h265", "_av1"))


def _fertiges(name, p, f):
    rel = p.rel(f)
    ziel = (re.search(r"_v\d+_([a-z0-9]+)$", f.stem) or [0, "standard"])[1]
    return {"name": f.name, "datei": rel, "mb": round(f.stat().st_size / 1e6, 1), "ziel": ARTEN.get(ziel, ziel), "direkt": _im_browser(f), "url": medien_url(name, rel, f)}


def _bilder_wie(plan):
    return (
        [(s["quelle"], s["ab_s"], s["von"], s["bis"], s.get("effekt"), s.get("filter")) for s in plan["plaetze"]],
        [plan["auftrag"].get(k) for k in ("titel", "abspann", "filter", "stil", "balken")],
        plan["musik"].get("datei"),
        plan["format"],
    )


def projekt_stand(name, p):
    hoch = _hochgeladen(p)
    datei = lambda f: {"datei": p.rel(f), "mb": round(f.stat().st_size / 1e6, 1), "zeit": int(f.stat().st_mtime), "weg": vom_handy(p, p.rel(f), hoch)}
    fassungen, wie, kaputt = [], [], []
    for x in p.plaene():
        try:
            plan = p.plan_laden(nummer(x))
            alle = p.fertige(plan["version"])
            vor = [f for f in alle if "_vorschau" in f.name]
            gleich, von = _bilder_wie(plan), None
            if not vor:         # volle Größe bekommt eine neue Nummer, zeigt aber dasselbe wie die Vorschau davor
                von, vor = next(((n, v) for n, g, v in reversed(wie) if g == gleich and v), (None, []))
            wie.append((plan["version"], gleich, vor))
            fassungen.append(
                {
                    "von": von,
                    "nr": plan["version"],
                    "variante": varianten.name_von(plan),
                    "dauer": round(plan["bilder"] / plan["fps"], 2),
                    "szenen": len(plan["plaetze"]),
                    "groesse": plan.get("groesse"),
                    "format": plan["format"],
                    "vorschau": medien_url(name, p.rel(vor[-1]), vor[-1]) if vor else None,
                    "fertig": [_fertiges(name, p, f) for f in alle if "_vorschau" not in f.name][::-1],
                }
            )
        except (MonkFehler, KeyError, TypeError, ZeroDivisionError, OSError):
            kaputt.append(nummer(x))
    return {
        "name": name,
        "kaputt": kaputt,
        "videos": [datei(f) for f in p.videos()],
        "musik": [datei(f) for f in p.musik()],
        "fotos": [datei(f) for f in p.bilder()],
        "fassungen": fassungen,
        "frei_gb": round(shutil.disk_usage(p.wurzel).free / 1e9),
    }


# Was die Knöpfe unter einer Szene tun dürfen. Gibt der Ton oder ein Text den Schnitt vor, geht nicht alles (bau._eigener_schnitt)
GEHT = {None: ["austauschen", "suchen", "raus", "laenger", "kuerzer", "zeitlupe", "behalten"],
        "rede": ["raus"], "kameras": ["austauschen"], "drehbuch": ["austauschen", "suchen", "zeitlupe", "behalten"]}


def fassung_stand(name, p, nr):
    from . import fassung, kameras, looks, rede, warum, wortlaut
    plan = p.plan_laden(nr)
    art = plan["auftrag"].get("bauart")
    fps, alle = plan["fps"], [nummer(x) for x in p.plaene()]
    vorher = max((x for x in alle if x < plan["version"]), default=None)
    alt = p.plan_laden(vorher) if vorher else None
    satz, neu = None, set()
    if alt:
        try:
            satz = fassung.satz(alt, plan).split(": ", 1)[-1]
            bekannt = {(s["quelle"], round(s["ab_s"], 1), s.get("effekt"), json.dumps(s.get("filter"))) for s in alt["plaetze"]}
            neu = {s["nr"] for s in plan["plaetze"] if (s["quelle"], round(s["ab_s"], 1), s.get("effekt"), json.dumps(s.get("filter"))) not in bekannt}
        except (KeyError, TypeError):
            pass
    return {"nr": plan["version"], "looks": [{"id": k, "name": n, "satz": looks.satz(k)} for k, n in looks.NAMEN.items()],
            "vorher": vorher, "satz": satz, "vierk": plan["auftrag"].get("aufloesung") == 2160,
            "geht": GEHT.get(art, GEHT[None]), "saetze": rede.stand(plan) if art == "rede" else [],
            "untertitel": [{"nr": i, "bei": z[0], "text": z[2].replace("\n", " ")} for i, z in enumerate(wortlaut.karten(p, plan), 1)],
            "szenen": [{"nr": s["nr"], "von": round(s["von"] / fps, 3), "bis": round(s["bis"] / fps, 3), "quelle": Path(s["quelle"]).name, "suche": s.get("suche"), "effekt": s.get("effekt"),
                        **({"kameras": sorted(kameras.laufende(plan, s)), "kamera": s["quelle"]} if art == "kameras" else {}),
                        "kapitel": next((k["titel"] for i, k in enumerate(plan["auftrag"].get("kapitel") or [], 1) if i == s.get("kapitel")), None),
                        "fest": bool(s.get("fest")), "neu": s["nr"] in neu, "warum": " ".join(warum.saetze(plan, s["nr"]))} for s in plan["plaetze"]]}


# --- Abspielfassungen und Standbilder ---------------------------------------------------
class Rechner:
    """Rechnet Abspielfassungen, eine nach der anderen und mit niedrigem Vorrang."""

    def __init__(self):
        self.stand, self.reihe, self.schloss = {}, Queue(), threading.Lock()
        self.bilder, self.streifen = threading.Semaphore(2), threading.Lock()
        threading.Thread(target=self._lauf, daemon=True).start()

    @staticmethod
    def ziel(p, d, endung=None):
        s = d.stat()
        k = hashlib.sha1(f"{p.rel(d)}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest()[:24]
        return p.eigen / "cache" / "spiel" / (k + (endung if endung is not None else ".m4a" if d.suffix.lower() in MUSIK else ".mp4"))

    def hole(self, p, d):
        z = self.ziel(p, d)
        if z.is_file():
            return {"stand": "fertig"}
        with self.schloss:
            s = self.stand.get(z)
            if s is None or s["stand"] == "fertig":
                s = self.stand[z] = {"stand": "wartet", "prozent": 0}
                self.reihe.put((z, d))
            elif s["stand"] == "fehler":
                del self.stand[z]           # beim nächsten Antippen neuer Versuch
        return dict(s)

    def _lauf(self):
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)      # vererbt sich an ffmpeg
        except OSError:
            pass
        while True:
            z, d = self.reihe.get()
            try:
                self.rechne(z, d)
                self.stand.pop(z, None)
            except Exception as f:
                print(f"Abspielfassung: {type(f).__name__}", file=sys.stderr)
                self.stand[z] = {"stand": "fehler", "text": grund(f, "Diese Datei kann ich nicht lesen. Vielleicht ist sie beschädigt.")}

    def rechne(self, z, d):
        from .ff import ffmpeg_mit_stand, hdr_filter, sonde
        i = sonde(d)
        if not i:
            raise MonkFehler("unlesbar")
        z.parent.mkdir(parents=True, exist_ok=True)
        tmp = z.with_name("tmp_" + z.name)
        a = ["-map", f"0:a:{i['tonspur']}", "-c:a", "aac", "-b:a", "160k", "-ac", 2, "-ar", 48000] if i["ton"] else ["-an"]
        v = ["-vn"]
        if z.suffix == ".mp4":
            f = hdr_filter(i)
            b, h = i["breite"], i["hoehe"]
            k = min(1, 720 / max(1, min(b, h)), 1920 / max(1, b, h))
            f += [f"scale={max(2, round(b * k / 2) * 2)}:{max(2, round(h * k / 2) * 2)}", "setsar=1", f"fps={min(30, i['fps'] or 30):.5g}", "format=yuv420p"]
            v = [
                "-map",
                "0:v:0",
                "-vf",
                ",".join(f),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                23,
                "-maxrate",
                "5M",
                "-bufsize",
                "10M",
                "-g",
                60,
                "-colorspace",
                "bt709",
                "-color_primaries",
                "bt709",
                "-color_trc",
                "bt709",
            ]
        bilder = max(1, i["dauer"] * min(30, i.get("fps") or 30))

        def melde(n):
            self.stand[z] = {"stand": "rechnet", "prozent": min(99, int(n * 100 / bilder))}
        melde(0)
        try:
            ffmpeg_mit_stand(melde, "-v", "error", "-i", d, *v, *a, "-sn", "-dn", "-map_metadata", -1, "-movflags", "+faststart", tmp)
            tmp.replace(z)
        finally:
            tmp.unlink(missing_ok=True)

    def bild(self, p, d, t=None):
        """Standbild einer Quelle, mit t von genau dieser Stelle"""
        from .ff import ffmpeg, sonde
        z = self.ziel(p, d, ".jpg" if t is None else f"_{t:.2f}.jpg")
        if not z.is_file():
            with self.bilder:
                i = sonde(d)
                if not i or not i["video"]:
                    raise Nein(404, "Kein Bild.")
                z.parent.mkdir(parents=True, exist_ok=True)
                tmp = z.with_name(f"tmp_{secrets.token_hex(4)}.jpg")
                try:
                    ffmpeg(
                        "-v",
                        "error",
                        "-ss",
                        i["dauer"] * 0.3 if t is None else min(t, max(0, i["dauer"] - 0.2)),
                        "-i",
                        d,
                        "-map",
                        "0:v:0",
                        "-frames:v",
                        1,
                        "-vf",
                        "scale=320:320:force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuvj420p",
                        tmp,
                    )
                    if tmp.is_file():
                        tmp.replace(z)
                finally:
                    tmp.unlink(missing_ok=True)
        if not z.is_file():
            raise Nein(404, "Kein Bild.")
        return z

    def look(self, p, d, t, name):
        from . import looks
        z = self.ziel(p, d, f"_{t:.2f}_{name or 'normal'}.jpg")
        if not z.is_file():
            with self.bilder:
                z.parent.mkdir(parents=True, exist_ok=True)
                tmp = z.with_name(f"tmp_{secrets.token_hex(4)}.jpg")
                try:
                    looks.bild(d, t, name, tmp, 320)
                    tmp.replace(z)
                finally:
                    tmp.unlink(missing_ok=True)
        return z

    def foto(self, p, d, gross=False):
        """Foto als kleines JPEG, richtig herum und ohne die Angaben darin (Ort, Gerät)"""
        z = self.ziel(p, d, "_1.00.jpg" if gross else ".jpg")
        if not z.is_file():
            from PIL import Image, ImageOps
            with self.bilder:
                z.parent.mkdir(parents=True, exist_ok=True)
                tmp = z.with_name(f"tmp_{secrets.token_hex(4)}.jpg")
                try:
                    if d.suffix.lower() in (".heic", ".heif"):
                        import pillow_heif
                        pillow_heif.register_heif_opener()
                    with Image.open(d) as b:
                        b.draft("RGB", (1600, 1600))
                        b = ImageOps.exif_transpose(b).convert("RGB")
                        b.thumbnail((1600, 1600) if gross else (320, 320))
                        Image.frombytes("RGB", b.size, b.tobytes()).save(tmp, quality=85)
                    tmp.replace(z)
                except (OSError, ValueError, SyntaxError, ImportError, Image.DecompressionBombError):
                    raise Nein(404, "Kein Bild.")
                finally:
                    tmp.unlink(missing_ok=True)
        return z

    @staticmethod
    def vergiss(p, k):
        """Alles Gerechnete zu einer gelöschten Datei. k: ziel(p, datei, "") von vorher"""
        for f in k.parent.glob(f"{k.name}*"):
            aufraeumen._weg(p, f)

    def szene(self, p, nr, szene):
        """Standbild aus der Mitte einer Szene. Alle Szenen einer Fassung entstehen in einem Durchgang."""
        from .ff import ffmpeg
        plan, videos = p.plan_laden(nr), p.fertige(nr)
        if not videos or not 1 <= szene <= len(plan["plaetze"]):
            raise Nein(404, "Kein Bild.")
        v = next((f for f in videos[::-1] if "_vorschau" in f.name), videos[-1])
        ordner = self.ziel(p, v, "")
        with self.streifen:
            if not ordner.is_dir():
                tmp = ordner.with_name("tmp_" + ordner.name)
                shutil.rmtree(tmp, ignore_errors=True)
                tmp.mkdir(parents=True)
                mitten = "+".join(f"eq(n,{(s['von'] + s['bis']) // 2})" for s in plan["plaetze"])
                ffmpeg("-v", "error", "-i", v, "-map", "0:v:0", "-vf", f"select='{mitten}',setpts=N/25/TB,scale=-2:200,format=yuvj420p", "-r", 25, "-q:v", 4, tmp / "%d.jpg")
                tmp.rename(ordner)
        z = ordner / f"{szene}.jpg"
        if not z.is_file():
            raise Nein(404, "Kein Bild.")
        return z


# --- Suchen ---------------------------------------------------------------------------
TREFFER, WARTEN = 12, 30


class Sucher:
    """Die Suche aus `monk suche` für die Oberfläche. Sie sichtet nie selbst: Was noch nicht angeschaut ist, fehlt, mit Ansage.
    Das Bildmodell gibt es höchstens einmal, ab der ersten Suche, solange die App läuft."""

    def __init__(self, ohne_modell=False):
        self.ohne, self.augen, self.merk, self.schloss = ohne_modell, None, {}, threading.Lock()

    @staticmethod
    def _angeschaut(p, videos):
        """{Video: Sichtungsdatei}. Legt nichts an."""
        from .material import gesichtet
        return {v: d for v in videos if (d := gesichtet(p, v))}

    def _modell(self, dateien):
        """Augen nur, wenn das Modell schon da ist und alles damit gesichtet wurde: Hier wird weder geladen noch nachgerechnet."""
        import numpy as np
        from .sehen import Augen
        if self.ohne or os.environ.get("MONK_OHNE_BILDMODELL") or not Augen.vorhanden():
            return None
        for d in dateien:
            try:
                with np.load(d) as z:
                    if "vek" not in z.files:
                        return None
            except Exception:       # beschädigte Ablage: ohne Modell kostet sie am wenigsten
                return None
        self.augen = self.augen or Augen()
        return self.augen

    def _clips(self, p, videos, da, augen):
        from . import material
        stempel = lambda f: (str(f), f.stat().st_size, f.stat().st_mtime_ns) if f.exists() else str(f)
        k = (augen is None, *(stempel(f) for f in [*videos, *(p.eigen / n for n in ("beschreibung.json", "gesprochen.json"))]), *sorted(d.name for d in da.values()))
        alt = self.merk.pop(p.wurzel, None)
        if not alt or alt[0] != k:
            alt = (k, *material.einlesen(p, augen, lambda *a: None, fotos=False, nur_gesichtet=True))
        self.merk[p.wurzel] = alt
        while len(self.merk) > 2:
            del self.merk[next(iter(self.merk))]
        return alt[1], alt[2]

    def suche(self, p, faden, text):
        videos = [v for v in p.videos() if v.suffix.lower() != ".lrv"]
        if not videos:
            return {"stand": "fehlt", "text": "Hier sind noch keine Videos. Lade zuerst welche hoch."}
        da = self._angeschaut(p, videos)
        try:        # material.json entsteht, wenn die Sichtung eines Gesprächs durch ist
            fertig = (p.eigen / "material.json").stat().st_mtime >= faden.seit
        except OSError:
            fertig = False
        dabei = faden.laeuft() and not fertig
        if not da:
            if dabei:
                return {"stand": "laeuft", "text": "Ich schaue dein Material gerade noch an. Such gleich noch einmal."}
            return {"stand": "fehlt", "text": "Dein Material habe ich noch nicht angeschaut. Fang unter Gespräch an, dabei schaue ich mir alles an."}
        if not self.schloss.acquire(timeout=WARTEN):
            raise Nein(409, "Es läuft noch eine andere Suche. Gleich noch einmal.")
        try:
            return self._finde(p, videos, da, dabei, text)
        finally:
            self.schloss.release()

    def _finde(self, p, videos, da, dabei, text):
        from . import bibliothek as bib
        augen = self._modell(da.values())
        try:
            clips, probleme = self._clips(p, videos, da, augen)
        except MonkFehler as f:
            return {"stand": "fehlt", "text": ohne_pfade(str(f), p.wurzel)[:500]}
        try:
            liste, nur, ohne, inhalt, sicher = bib.suche(clips, augen, text, TREFFER)
        except Exception as f:
            if augen is None:
                raise
            print(f"Bildmodell: {type(f).__name__}", file=sys.stderr)
            self.augen, augen = None, None
            clips, probleme = self._clips(p, videos, da, None)
            liste, nur, ohne, inhalt, sicher = bib.suche(clips, None, text, TREFFER)
        if augen is not None and len(augen._merk) > 200:
            augen._merk.clear()
        hinweise = bib.begruende(clips, nur, ohne) if nur or ohne else []
        if n := len(videos) - len(da):
            hinweise.append(f"{n} von {len(videos)} Videos habe ich noch nicht angeschaut, {'es fehlt' if n == 1 else 'sie fehlen'} in der Suche." + (" Ich bin noch dabei." if dabei else ""))
        if p.bilder():
            hinweise.append("Fotos durchsucht diese Seite noch nicht.")
        if augen is None and inhalt:
            hinweise.append("Ohne Bildverständnis erkenne ich Motive nur an Dateinamen und Beschreibungen.")
        hinweise += [ohne_pfade(x, p.wurzel)[:300] for x in probleme[:3]]
        return {"stand": "fertig", "gesucht": ", ".join(x for x in (inhalt, bib.satz(nur, ohne)) if x), "hinweise": hinweise, "unsicher": bool(liste) and not sicher,
                "treffer": [{"datei": t["datei"], "ab": t["ab_s"], "was": t["was"], "zeit": int((p.wurzel / t["datei"]).stat().st_mtime)} for t in liste]}


# --- Hochladen ------------------------------------------------------------------------
class Hochladen:
    """In Stücken, mit Fortsetzen: Was schon da ist, steht in <projekt>/autovideomonk/hochladen/<id>.teil"""

    def __init__(self):
        self.schloss, self.offen = threading.Lock(), {}

    def _teil(self, p, id):
        if not re.fullmatch(r"[0-9a-f]{24}", str(id)):
            raise Nein(404, "Diesen Vorgang gibt es nicht.")
        return p.eigen / "hochladen" / f"{id}.teil"

    def _platz(self, p, noch):
        if shutil.disk_usage(p.wurzel).free - noch < RESERVE:
            raise Nein(507, f"Auf dem Rechner ist zu wenig Platz. Es fehlen {(noch + RESERVE - shutil.disk_usage(p.wurzel).free) / 1e9:.1f} GB.".replace(".", ",", 1))

    def beginne(self, p, d):
        name, groesse, kennung = saubere_datei(d.get("name")), d.get("groesse"), str(d.get("kennung") or "")
        if type(groesse) is not int or groesse < 1 or not re.fullmatch(r"[0-9a-f]{1,40}", kennung):
            raise Nein(400, "Diese Datei ist leer oder nicht lesbar.")
        if groesse > GROESSTE:
            raise Nein(413, f"Die Datei ist zu groß. Höchstens {GROESSTE // GB} GB.")
        id = hashlib.sha256(f"{name}|{groesse}|{kennung}".encode()).hexdigest()[:24]
        t = self._teil(p, id)
        t.parent.mkdir(parents=True, exist_ok=True)
        for alt in t.parent.glob("*"):          # liegengebliebene Stücke
            if time.time() - alt.stat().st_mtime > 14 * 86400:
                alt.unlink(missing_ok=True)
        ab = t.stat().st_size if t.exists() else 0
        self._platz(p, groesse - ab)
        zeit = d.get("zeit")
        schreibe_json(t.with_suffix(".json"), {"name": name, "groesse": groesse, "zeit": zeit / 1000 if type(zeit) in (int, float) and 0 < zeit < time.time() * 1000 + 86400000 else None})
        t.touch()
        return {"id": id, "ab": ab, "teil": TEIL, "name": name}

    def stueck(self, p, id, ab, laenge, lies):
        t = self._teil(p, id)
        try:
            d = json.loads(t.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Nein(404, "Diesen Vorgang gibt es nicht.")
        with self.schloss:
            schloss = self.offen.setdefault(t, threading.Lock())
        if not schloss.acquire(timeout=2):
            raise Nein(409, "Diese Datei wird gerade schon hochgeladen.", ab=t.stat().st_size if t.exists() else 0)
        try:
            da = t.stat().st_size if t.exists() else 0
            if ab != da:
                raise Nein(409, "Es geht an anderer Stelle weiter.", ab=da)
            if laenge > 2 * TEIL or da + laenge > d["groesse"]:
                raise Nein(413, "Das Stück ist zu groß.")
            self._platz(p, laenge)
            with open(t, "ab") as f:
                while laenge:
                    b = lies(min(laenge, 256 * 1024))
                    if not b:
                        raise ConnectionError      # abgerissen: Das Angekommene bleibt
                    f.write(b)
                    laenge -= len(b)
            da = t.stat().st_size
            if da < d["groesse"]:
                return {"ab": da, "fertig": False}
            return {"ab": da, "fertig": True, **self._ablegen(p, t, d)}
        finally:
            schloss.release()

    def verwirf(self, p, id):
        """Angefangenen Upload wegwerfen"""
        t = self._teil(p, id)
        with self.schloss:
            schloss = self.offen.setdefault(t, threading.Lock())
        if not schloss.acquire(timeout=5):
            raise Nein(409, "Diese Datei wird gerade noch hochgeladen. Versuch es gleich noch einmal.")
        try:
            t.unlink(missing_ok=True)
            t.with_suffix(".json").unlink(missing_ok=True)
        finally:
            schloss.release()

    def laeuft(self, p):
        with self.schloss:
            return any(x.locked() and t.is_relative_to(p.wurzel) for t, x in self.offen.items())

    def _ablegen(self, p, t, d):
        from .ff import sonde
        fest(t)
        stamm, _, endung = saubere_datei(d["name"]).rpartition(".")
        for n in range(1, 1000):
            z = p.wurzel / (f"{stamm}.{endung}" if n == 1 else f"{stamm} {n}.{endung}")
            if z.is_file() and not z.is_symlink() and z.stat().st_size == d["groesse"] and filecmp.cmp(z, t, shallow=False):
                t.unlink()
                t.with_suffix(".json").unlink(missing_ok=True)
                return {"name": z.name, "doppelt": True, "lesbar": True}
            if not lege_hin(t, z):
                continue
            if d.get("zeit"):
                os.utime(z, (time.time(), d["zeit"]))
            t.with_suffix(".json").unlink(missing_ok=True)
            merke_upload(p, z)
            return {"name": z.name, "doppelt": False, "lesbar": z.suffix.lower() in TEXT or sonde(z) is not None}
        raise Nein(409, "Es gibt schon zu viele Dateien mit diesem Namen.")


# --- Gespräch ---------------------------------------------------------------------------
class Faden:
    """Der Gesprächsverlauf eines Projekts und, solange es läuft, der Prozess dahinter."""

    def __init__(self, name, ordner, haupt, ohne_modell):
        self.name, self.ordner, self.haupt, self.ohne = name, ordner, haupt, ohne_modell
        self.lauf, self.nr, self.verlauf, self.neues = secrets.token_hex(4), 0, [], threading.Condition()
        self.prozess, self.wartet, self.vorhaben, self.abgebrochen, self.zuletzt = None, None, None, False, time.time()
        self.seit = 0               # Start des laufenden Prozesses
        self.frisch = False         # gerade für eine Handlung gestartet, die erste Frage steht noch aus

    def laeuft(self):
        return self.prozess is not None

    def _merke(self, d):
        """Nur mit gehaltenem Schloss"""
        self.nr += 1
        if d["typ"] == "stand" and self.verlauf and self.verlauf[-1][1]["typ"] == "stand":
            self.verlauf.pop()
        self.verlauf.append((self.nr, d))
        del self.verlauf[:-600]
        self.zuletzt = time.time()
        self.neues.notify_all()

    def starte(self, weiter=False):
        umgebung = {k: v for k, v in os.environ.items() if not k.startswith("MONK_APP_")}
        paket = str(Path(__file__).resolve().parent.parent)
        umgebung.update(MONK_OHNE_NUMMERN="1", PYTHONPATH=os.pathsep.join(x for x in (paket, umgebung.get("PYTHONPATH")) if x), PYTHONUNBUFFERED="1")
        with self.neues:
            if self.prozess:
                return
            self.abgebrochen, self.wartet, self.frisch, self.seit = False, None, weiter, time.time()
            self.prozess = subprocess.Popen([sys.executable, "-m", "monk.app", "kind", str(self.ordner), *(["weiter"] if weiter else []), *(["ohne"] if self.ohne else [])],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd="/", env=umgebung, start_new_session=True)
            self._merke({"typ": "stand", "text": "Einen Moment"})
            threading.Thread(target=self._lies, args=(self.prozess,), daemon=True).start()

    def _lies(self, prozess):
        for z in prozess.stdout:
            try:
                d = json.loads(z)
                assert isinstance(d, dict) and d.get("typ") in ("sagt", "frage", "stand", "fassung", "fehler")
            except (ValueError, AssertionError):
                continue
            if "text" in d:
                d["text"] = ohne_pfade(str(d["text"]), self.ordner, self.haupt)[:4000]
            with self.neues:
                if d["typ"] == "frage":
                    self.wartet, self.frisch = d["phase"], False
                    if self.vorhaben and d["phase"] == "verbessern":
                        v, self.vorhaben = self.vorhaben, None
                        try:
                            self._sende(v)
                        except Nein:        # der Prozess ist gerade gestorben, gleich endet auch diese Schleife
                            pass
                        continue
                self._merke(d)
        prozess.wait()
        with self.neues:
            for r in (prozess.stdin, prozess.stdout):
                try:
                    r.close()
                except OSError:
                    pass
            self.prozess = self.wartet = self.vorhaben = None
            self._merke({"typ": "ende", "text": "Abgebrochen. Deine Fassungen sind noch da." if self.abgebrochen else None})

    def _sende(self, d):
        self.wartet = None
        try:
            self.prozess.stdin.write(json.dumps(d).encode() + b"\n")
            self.prozess.stdin.flush()
        except (OSError, ValueError):
            raise Nein(409, "Das Gespräch ist gerade zu Ende gegangen.")
        self._merke({"typ": "stand", "text": "Einen Moment"})

    def antworte(self, text, anzeige):
        with self.neues:
            if not self.prozess:
                raise Nein(409, "Das Gespräch läuft gerade nicht.")
            if not self.wartet:
                raise Nein(409, "monk arbeitet noch. Einen Moment.")
            self._merke({"typ": "du", "text": anzeige})
            self._sende({"text": text})

    def tue(self, d, anzeige):
        """Handlung aus der Oberfläche. Der Aufrufer hat dafür gesorgt, dass das Gespräch läuft."""
        with self.neues:
            if not self.prozess:
                raise Nein(409, "Das Gespräch ist gerade zu Ende gegangen.")
            if self.vorhaben or not self.wartet and not self.frisch:
                raise Nein(409, "monk arbeitet noch. Einen Moment.")
            if self.wartet == "klaeren":
                raise Nein(409, "monk stellt dir noch Fragen zum neuen Video. Beantworte sie zuerst im Gespräch.")
            self._merke({"typ": "du", "text": anzeige})
            if self.wartet:
                self._sende(d)
            else:
                self.vorhaben = d
                self._merke({"typ": "stand", "text": "Einen Moment"})

    def beende(self):
        """Wie "ende" sagen: monk sichert und hört auf."""
        with self.neues:
            if self.prozess and self.wartet:
                self.wartet = None
                self.prozess.stdin.close()

    def brich_ab(self):
        with self.neues:
            if self.prozess:
                self.abgebrochen = True
                try:
                    os.killpg(self.prozess.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass


def kind(ordner, *wie):
    """Eigener Prozess je Gespräch: dieselbe Klasse wie im Terminal, nur mit JSON statt Tastatur und Bildschirm."""
    aus = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)               # was sonst irgendwo geschrieben wird, darf die Leitung nicht stören
    schloss = threading.Lock()

    def melde(typ, **d):
        with schloss:
            aus.write(json.dumps({"typ": typ, **d}) + "\n")
            aus.flush()
    from . import bau
    from .auftrag import lade_einstellungen
    from .gespraech import Direkt, Ende, Gespraech
    lade_einstellungen()
    stand = lambda *t: melde("stand", text=" ".join(map(str, t)).strip())
    bau.sag_an(stand)

    def ein(_):
        melde("frage", phase=g.phase, knoepfe=g.angebot["knoepfe"], leer=g.angebot["leer"])
        z = sys.stdin.readline()
        if not z:
            raise Ende
        d = json.loads(z)
        if "tu" in d:
            raise Direkt(d.pop("tu"), **d)
        return d["text"]
    g = Gespraech(ordner, "ohne" in wie, ein=ein, aus=lambda t="": melde("sagt", text=t), oeffne=lambda v: melde("fassung", nr=g.version, fertig="_vorschau" not in Path(v).name),
                  stand=stand, knoepfe=True, weiter="weiter" in wie)
    try:
        return g.starte()
    except MonkFehler as f:
        melde("fehler", text=str(f))
    except OSError as f:
        melde("fehler", text=grund(f, "Der Rechner meldet einen Fehler beim Lesen oder Schreiben."))
    except Exception:
        melde("fehler", text="Da ist etwas schiefgegangen. Deine Fassungen sind noch da, du kannst weitermachen.")
        raise
    return 1


# --- Zugang ---------------------------------------------------------------------------
class Zugang:
    def __init__(self, neu=False):
        code, geheim = os.environ.get("MONK_APP_CODE", ""), os.environ.get("MONK_APP_GEHEIM", "")
        self.neu = neu or len(re.sub(r"\D", "", code)) < 8 or len(geheim) < 32
        if self.neu:
            code, geheim = f"{secrets.randbelow(10 ** 12):012}", secrets.token_hex(32)
            speichere(MONK_APP_CODE=code, MONK_APP_GEHEIM=geheim)
        self.fehl, self.schloss, self.stand = {}, threading.RLock(), None
        self._nimm(code, geheim)
        # Steht der Code in der Datei, gilt dort auch ein neuer. Wer ihn beim Start selbst mitgibt, behält seinen.
        self.aus_datei = (gespeichert("MONK_APP_CODE"), gespeichert("MONK_APP_GEHEIM")) == (code, geheim)
        self._frisch()

    def _nimm(self, code, geheim):
        self.code, self.geheim = re.sub(r"\D", "", code), geheim
        self._schluessel = (geheim + self.code).encode()

    def _liste(self):
        """Abgemeldete Geräte: {Kennung: bis wann der letzte Keks gelten könnte}"""
        return einstellungsdatei().with_name("abgemeldet.json")

    def _frisch(self):
        """Übernimmt, was ein zweiter Lauf geändert hat, etwa „monk app --neuer-code“ bei laufender Oberfläche"""
        def stand(f):
            try:
                s = f.stat()
                return s.st_mtime_ns, s.st_size, s.st_ino
            except OSError:
                return None
        with self.schloss:
            if (neu := (stand(einstellungsdatei()), stand(self._liste()))) == self.stand:
                return
            if self.aus_datei:
                code, geheim = gespeichert("MONK_APP_CODE"), gespeichert("MONK_APP_GEHEIM")
                if len(re.sub(r"\D", "", code)) >= 8 and len(geheim) >= 32:
                    self._nimm(code, geheim)
            try:
                d = json.loads(self._liste().read_text(encoding="utf-8"))
                self.weg = {k: v for k, v in d.items() if type(v) in (int, float)}
            except FileNotFoundError:
                self.weg = {}
            except (OSError, ValueError, AttributeError):
                print("Die Liste der abgemeldeten Geräte ist beschädigt. Zur Sicherheit müssen sich alle neu anmelden.", file=sys.stderr)
                self.weg = {}
                self.alle_abmelden()
                return
            self.stand = neu

    def alle_abmelden(self):
        """Ein neues Geheimnis macht jeden Keks ungültig. Der Code bleibt."""
        with self.schloss:
            geheim = secrets.token_hex(32)
            self._nimm(self.code, geheim)
            if self.aus_datei:
                speichere(MONK_APP_GEHEIM=geheim)
            else:
                print("MONK_APP_GEHEIM ist fest vorgegeben. Ändere es dort auch, sonst gelten die alten Anmeldungen nach dem nächsten Start wieder.", file=sys.stderr)
            self._liste().unlink(missing_ok=True)
            self.weg, self.stand = {}, None

    def abmelden(self, keks):
        """Nur dieses Gerät. Gilt auch nach einem Neustart."""
        if not self.gilt(keks):
            return
        bis, kennung, _ = keks.split(".")
        with self.schloss, dateisperre(self._liste()):
            self.stand = None
            self._frisch()
            jetzt = time.time()
            self.weg = {k: v for k, v in self.weg.items() if v > jetzt} | {kennung: max(int(bis), int(jetzt) + ANGEMELDET)}
            schreibe_json(self._liste(), self.weg)

    def lesbar(self):
        return " ".join(self.code[i:i + 4] for i in range(0, len(self.code), 4))

    def _keks(self, kennung):
        bis = int(time.time()) + ANGEMELDET
        return f"{bis}.{kennung}.{self._zeichen(bis, kennung)}"

    def verlaengert(self, keks):
        """Ein neuer Keks für dasselbe Gerät, höchstens einmal am Tag. None: noch nicht nötig. Wer regelmäßig da ist, bleibt so angemeldet."""
        bis, kennung, _ = keks.split(".")
        return self._keks(kennung) if not -86400 <= int(bis) - time.time() - ANGEMELDET <= 0 else None

    def _zeichen(self, bis, zufall):
        return hmac.new(self._schluessel, f"{bis}.{zufall}".encode(), "sha256").hexdigest()

    def anmelden(self, code, von):
        self._frisch()
        with self.schloss:
            jetzt = time.monotonic()
            self.fehl = {k: v for k, v in self.fehl.items() if jetzt - v[1] < 3600}
            n, frei_ab = self.fehl.get(von, (0, 0))
            if jetzt < frei_ab:
                raise Nein(429, f"Zu viele Versuche. Warte {int(frei_ab - jetzt) + 1} Sekunden.")
            if not hmac.compare_digest(re.sub(r"[\s-]", "", str(code)).encode(), self.code.encode()):
                n += 1
                self.fehl[von] = (n, jetzt + (min(900, 5 * 2 ** (n - 5)) if n >= 5 else 0))
                raise Nein(401, "Der Code stimmt nicht.")
            self.fehl.pop(von, None)
        return self._keks(secrets.token_hex(8))

    def gilt(self, keks):
        self._frisch()
        m = re.fullmatch(r"(\d{1,12})\.([0-9a-f]{16})\.([0-9a-f]{64})", keks or "")
        return bool(m and hmac.compare_digest(self._zeichen(m[1], m[2]), m[3]) and int(m[1]) > time.time() and m[2] not in self.weg)


# --- Server ---------------------------------------------------------------------------
def _seite():
    """Das HTML und die passende Inhaltsregel: Nur genau dieses Skript und dieser Stil dürfen laufen."""
    t = (Path(__file__).parent / "app.html").read_text(encoding="utf-8")
    summe = lambda art: "'sha256-" + base64.b64encode(hashlib.sha256(re.search(rf"<{art}>(.*?)</{art}>", t, re.S)[1].encode()).digest()).decode() + "'"
    return t.encode(), (f"default-src 'none'; script-src {summe('script')}; style-src {summe('style')}; img-src 'self' data:; media-src 'self'; connect-src 'self'; "
                        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class App:
    def __init__(self, haupt, zugang, namen=(), offen=False, ohne_modell=False):
        self.ablage, self.zugang, self.offen, self.ohne = Ablage(haupt), zugang, offen, ohne_modell
        self.namen = {"localhost", "127.0.0.1", "::1", *(n.lower().rstrip(".") for n in namen)}
        self.rechner, self.hoch, self.faeden, self.schloss = Rechner(), Hochladen(), {}, threading.Lock()
        self.stroeme = threading.BoundedSemaphore(STROEME)
        self.sucher = Sucher(ohne_modell)
        self.html, self.regel = _seite()
        threading.Thread(target=self._raeume_auf, daemon=True).start()

    def host_ok(self, host):
        m = re.fullmatch(r"(\[[0-9a-fA-F:.]+\]|[\w.-]+)(?::\d{1,5})?", host or "")
        if not m:
            return False
        n = m[1].strip("[]").lower().rstrip(".")
        if n in self.namen:
            return True
        try:
            return self.offen and bool(ipaddress.ip_address(n))       # eine Zahl kann niemand umbiegen, einen Namen schon
        except ValueError:
            return False

    def faden(self, name):
        p = self.ablage.projekt(name)
        with self.schloss:
            return self.faeden.setdefault(name, Faden(name, p.wurzel, self.ablage.haupt, self.ohne))

    def starte(self, name, weiter=False):
        f = self.faden(name)
        if f.laeuft():
            return f
        p = self.ablage.projekt(name)
        if not p.videos():
            raise Nein(409, "Hier sind noch keine Videos. Lade zuerst welche hoch.")
        if weiter and not p.plaene():
            raise Nein(409, "Es gibt noch keine Fassung.")
        with self.schloss:
            laufend = [x for x in self.faeden.values() if x.laeuft()]
            if len(laufend) >= GESPRAECHE:
                ruhend = sorted((x for x in laufend if x.wartet), key=lambda x: x.zuletzt)
                if not ruhend:
                    raise Nein(409, f"monk rechnet gerade an „{laufend[0].name}“. Versuch es danach noch einmal.")
                ruhend[0].beende()
            f.starte(weiter)
        return f

    def ruhe(self, name):
        """Vor dem Löschen und Umbenennen: Ein wartendes Gespräch hört auf, ein rechnendes wird nicht gestört."""
        f = self.faeden.get(name)
        if f and f.laeuft() and f.wartet:
            f.beende()
            bis = time.time() + 10
            while f.laeuft() and time.time() < bis:
                time.sleep(.05)
        if f and f.laeuft():
            raise Nein(409, "monk arbeitet hier gerade. Warte, bis es fertig ist, oder brich ab.")
        if self.hoch.laeuft(self.ablage.projekt(name)):
            raise Nein(409, "Hier wird gerade noch etwas hochgeladen.")

    def _raeume_auf(self):
        while True:
            time.sleep(60)
            for f in list(self.faeden.values()):
                if f.laeuft() and f.wartet and time.time() - f.zuletzt > UNTAETIG:
                    f.beende()

    def ende(self):
        for f in list(self.faeden.values()):
            f.beende()
        bis = time.time() + 8
        while time.time() < bis and any(f.laeuft() for f in self.faeden.values()):
            if not any(f.laeuft() and not f.wartet for f in self.faeden.values()):
                break
            time.sleep(.1)
        for f in list(self.faeden.values()):
            f.brich_ab()


def _text(d, feld, n=1000):
    t = d.get(feld)
    if not isinstance(t, str) or len(t) > n:
        raise Nein(400, "Das ist zu lang." if isinstance(t, str) else "Da fehlt etwas.")
    return " ".join("".join(c if unicodedata.category(c)[0] != "C" else " " for c in t).split())


def _nr(x, wo="Diese Fassung gibt es nicht."):
    if not re.fullmatch(r"\d{1,5}", str(x)) or isinstance(x, bool):
        raise Nein(404, wo)
    return int(x)


def handlung(d):
    """Prüft, was die Oberfläche verlangt -> (Auftrag ans Gespräch, Satz für den Verlauf)"""
    was, v = d.get("was"), _nr(d.get("fassung"))
    if was == "aendern":
        t = _text(d, "text")
        if not t:
            raise Nein(400, "Sag, was anders werden soll.")
        return {"tu": was, "version": v, "text": t}, t
    if was == "rendern":
        if d.get("ziel") not in ARTEN:
            raise Nein(400, "Diese Auswahl gibt es nicht.")
        return ({"tu": was, "version": v, "ziel": d["ziel"], "hoehe": 2160 if d.get("vierk") is True else 1080},
                f"Fassung {v} in voller Größe: {ARTEN[d['ziel']]}{', 4K' if d.get('vierk') is True else ''}")
    if was == "note":
        n, grund = _nr(d.get("note"), "Die Note geht von 1 bis 5."), _text(d, "text")
        if not 1 <= n <= 5:
            raise Nein(400, "Die Note geht von 1 bis 5.")
        return {"tu": was, "version": v, "text": f"{n}, {grund}" if grund else str(n)}, f"Note {n}" + (f": {grund}" if grund else "")
    if was == "freigeben":
        n = _nr(d.get("nr"), "Diese Szene gibt es nicht.")
        return {"tu": was, "version": v, "nr": n}, f"Szene {n} freigeben"
    if was == "kamera":
        n, k = _nr(d.get("nr"), "Diese Szene gibt es nicht."), d.get("kamera")
        if not isinstance(k, str) or not 0 < len(k) <= 1000:
            raise Nein(404, "Diese Kamera gibt es nicht.")
        return {"tu": was, "version": v, "nr": n, "kamera": k}, f"Szene {n}: Kamera {k.rsplit('/', 1)[-1]}"
    if was == "untertitel":
        l = d.get("texte")
        if not isinstance(l, list) or not 0 < len(l) <= 500 or not all(isinstance(x, dict) for x in l):
            raise Nein(400, "Ändere erst einen Untertitel.")
        texte = [[str(_nr(x.get("nr"), "Diesen Untertitel gibt es nicht.")), _text(x, "text", 300)] for x in l]
        return {"tu": was, "version": v, "texte": texte}, "Untertitel berichtigen: " + ", ".join(f"„{t}“" if t else f"Nummer {n} weg" for n, t in texte[:3]) + (" und mehr" if len(texte) > 3 else "")
    if was == "setze":
        n, datei, ab = _nr(d.get("nr"), "Diese Szene gibt es nicht."), d.get("datei"), d.get("ab")
        if not isinstance(datei, str) or len(datei) > 1000 or any(unicodedata.category(c)[0] == "C" for c in datei):
            raise Nein(404, "Diese Datei gibt es nicht.")
        if type(ab) not in (int, float) or not 0 <= ab < 1e6:
            raise Nein(400, "Diese Stelle gibt es nicht.")
        return ({"tu": was, "version": v, "nr": n, "datei": datei, "ab": round(float(ab), 2)},
                f"Szene {n}: {datei.rsplit('/', 1)[-1]} ab {int(ab) // 60}:{int(ab) % 60:02} einsetzen")
    raise Nein(400, "Das kenne ich nicht.")


class Bedienung(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = "HTTP/1.1", "monk", "", 60
    app = None

    def log_message(self, *_):
        pass

    # --- Antworten
    def _kopf(self, status, typ, laenge=None, **mehr):
        self.send_response(status)
        for k, v in {"Content-Type": typ, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "Cross-Origin-Resource-Policy": "same-origin",
                     "Cross-Origin-Opener-Policy": "same-origin", "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'", "Cache-Control": "no-store",
                     **{k.replace("_", "-"): v for k, v in mehr.items()}}.items():
            self.send_header(k, v)
        if laenge is not None:
            self.send_header("Content-Length", str(laenge))
        self.end_headers()

    def _json(self, d, status=200, **mehr):
        b = json.dumps(d, ensure_ascii=False).encode()
        self._kopf(status, "application/json; charset=utf-8", len(b), **mehr)
        if self.command != "HEAD":
            self.wfile.write(b)

    def _datei(self, pfad, name=None, typ=None):
        """Mit Range, sonst spielt kein iPhone ein Video ab."""
        with open(pfad, "rb") as f:
            n = os.fstat(f.fileno()).st_size
            a, b, status, r = 0, n - 1, 200, self.headers.get("Range")
            mehr = {"Accept_Ranges": "bytes", "Cache_Control": "private, max-age=86400"}
            m = re.fullmatch(r"\s*bytes=(\d{0,18})-(\d{0,18})\s*", r or "")
            if m and (m[1] or m[2]):
                a, b = (int(m[1]), min(n - 1, int(m[2])) if m[2] else n - 1) if m[1] else (max(0, n - int(m[2])), n - 1)
                if a >= n or b < a:
                    self._kopf(416, "text/plain", 0, Content_Range=f"bytes */{n}")
                    return
                status = 206
                mehr["Content_Range"] = f"bytes {a}-{b}/{n}"
            if name:
                mehr["Content_Disposition"] = f"attachment; filename*=UTF-8''{quote(name, safe='')}"
            self._kopf(status, typ or TYP.get(pfad.suffix.lower(), "application/octet-stream"), b - a + 1, **mehr)
            if self.command == "HEAD":
                return
            f.seek(a)
            noch = b - a + 1
            while noch:
                t = f.read(min(noch, 256 * 1024))
                if not t:
                    self.close_connection = True
                    return
                self.wfile.write(t)
                noch -= len(t)

    # --- Prüfen
    def _pruefe(self):
        host = self.headers.get("Host", "")
        if len(self.headers.get_all("Host") or []) != 1 or not self.app.host_ok(host):
            raise Nein(421, "Unter diesem Namen bin ich nicht erreichbar.")
        if self.command in ("POST", "PUT"):
            u = urlsplit(self.headers.get("Origin") or "")
            if u.scheme not in ("http", "https") or u.netloc.lower() != host.lower():
                raise Nein(403, "Diese Anfrage kommt von einer fremden Seite.")
        elif self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none") and self.pfad != "/":
            raise Nein(403, "Diese Anfrage kommt von einer fremden Seite.")

    def _angemeldet(self):
        try:
            k = SimpleCookie(self.headers.get("Cookie", "")).get("monk")
        except CookieError:
            k = None
        self.keks = k.value if k else None
        return self.app.zugang.gilt(self.keks)

    def _bleib(self):
        """Kopfzeile, die die Anmeldung verlängert, wenn es Zeit ist"""
        neu = self.app.zugang.verlaengert(self.keks)
        return self._keks(neu, ANGEMELDET) if neu else {}

    def _laenge(self, hoechstens):
        n = self.headers.get("Content-Length", "")
        if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"\d{1,18}", n):
            raise Nein(411, "Die Anfrage ist unvollständig.")
        if int(n) > hoechstens:
            raise Nein(413, "Das ist zu groß.")
        return int(n)

    def _koerper(self):
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            raise Nein(415, "Das verstehe ich nicht.")
        b = self.rfile.read(self._laenge(64 * 1024))
        self.gelesen = True
        try:
            d = json.loads(b)
            assert isinstance(d, dict)
            return d
        except (ValueError, AssertionError, RecursionError):
            raise Nein(400, "Das verstehe ich nicht.")

    # --- Wege
    def _bediene(self):
        self.gelesen = self.command not in ("POST", "PUT")
        try:
            u = urlsplit(self.path)
            self.pfad = u.path
            self.q = {k: v[0] for k, v in parse_qs(u.query, max_num_fields=12).items()}
            self._pruefe()
            if self.command in ("GET", "HEAD") and u.path == "/":
                self._kopf(200, "text/html; charset=utf-8", len(self.app.html), Content_Security_Policy=self.app.regel)
                if self.command == "GET":
                    self.wfile.write(self.app.html)
                return
            weg = {"GET": self.WEGE, "HEAD": self.WEGE, "POST": self.TATEN, "PUT": {"/api/hoch": "p_hoch"}}[self.command].get(u.path)
            if u.path != "/api/anmelden" and not self._angemeldet():
                raise Nein(401, "Bitte melde dich an.")
            if not weg:
                raise Nein(404, "Das gibt es hier nicht.")
            getattr(self, weg)()
        except Nein as f:
            self._fehler(f.status, f.text, **f.mehr)
        except MonkFehler as f:
            self._fehler(409, ohne_pfade(str(f), self.app.ablage.haupt)[:500])
        except (ConnectionError, TimeoutError, socket.timeout):
            self.close_connection = True
        except OSError as f:
            self._fehler(500, grund(f, "Der Rechner meldet einen Fehler beim Lesen oder Schreiben."))
        except Exception as f:
            print(f"Fehler bei {self.command}: {type(f).__name__}: {f}", file=sys.stderr)
            self._fehler(500, "Das hat nicht geklappt.")

    do_GET = do_HEAD = do_POST = do_PUT = _bediene

    def _fehler(self, status, text, **mehr):
        if not self.gelesen:
            self.close_connection = True        # der Rest der Anfrage liegt noch in der Leitung
        try:
            self._json({"fehler": text, **mehr}, status, **({"Connection": "close"} if self.close_connection else {}))
        except (OSError, ValueError):
            self.close_connection = True

    WEGE = {
        "/api/projekte": "g_projekte",
        "/api/praeferenz": "g_praeferenz",
        "/api/personen": "g_personen",
        "/api/projekt": "g_projekt",
        "/api/fassung": "g_fassung",
        "/api/spiel": "g_spiel",
        "/api/strom": "g_strom",
        "/medien": "g_medien",
        "/spiel": "g_spieldatei",
        "/bild": "g_bild",
        "/look": "g_look",
    }
    TATEN = {
        "/api/anmelden": "p_anmelden",
        "/api/abmelden": "p_abmelden",
        "/api/projekte": "p_projekt",
        "/api/praeferenz": "p_praeferenz",
        "/api/hoch": "p_hoch_beginn",
        "/api/start": "p_start",
        "/api/sag": "p_sag",
        "/api/tu": "p_tu",
        "/api/suche": "p_suche",
        "/api/abbrechen": "p_abbrechen",
        "/api/hochweg": "p_hochweg",
        "/api/umbenennen": "p_umbenennen",
        "/api/erlaube": "p_erlaube",
        "/api/loeschen": "p_loeschen",
    }

    def _projekt(self, name=None):
        return self.app.ablage.projekt(self.q.get("p") if name is None else name)

    def _keks(self, wert, dauer):
        sicher = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return {"Set_Cookie": f"monk={wert}; Path=/; Max-Age={dauer}; HttpOnly; SameSite=Strict{sicher}"}

    def _wer(self):
        """Wer sich anmeldet. Hinter `tailscale serve` kommt alles von diesem Rechner, die echte Adresse steht dann hinten in der Kopfzeile."""
        ich = self.client_address[0]
        try:
            if ipaddress.ip_address(ich).is_loopback:
                return str(ipaddress.ip_address((self.headers.get("X-Forwarded-For") or ich).split(",")[-1].strip()))
        except ValueError:
            pass
        return ich

    def p_anmelden(self):
        self._json({"ok": True}, **self._keks(self.app.zugang.anmelden(self._koerper().get("code", ""), self._wer()), ANGEMELDET))

    def p_abmelden(self):
        if self._koerper().get("alle") is True:
            self.app.zugang.alle_abmelden()
        else:
            self.app.zugang.abmelden(self.keks)
        self._json({"ok": True}, **self._keks("", 0))


    def g_personen(self):
        """Liste gelernter Personen und Tiere (nur Namen, keine Bilder)."""
        try:
            from . import personen
            o = personen.ordner()
            namen = []
            if o.is_dir():
                for f in sorted(o.glob("[!.]*.npz")):
                    namen.append(f.stem)
            self._json({"profile": namen})
        except Exception:
            self._json({"profile": []})

    def g_praeferenz(self):
        from . import praeferenz
        self._json(praeferenz.frage())

    def p_praeferenz(self):
        from . import praeferenz
        k = self._koerper()
        praeferenz.antwort(k.get("achse", ""), k.get("wahl", ""))
        self._json({"ok": True})
    def g_projekte(self):
        self._json({"projekte": self.app.ablage.liste()}, **self._bleib())

    def p_projekt(self):
        self._json({"name": self.app.ablage.anlegen(_text(self._koerper(), "name", 200))})

    def g_projekt(self):
        p, f = self._projekt(), self.app.faden(self.q["p"])
        netz = {"da": router.da(), "erlaubt": erlaubnis.erlaubt(p.wurzel)}
        self._json({**projekt_stand(self.q["p"], p), "netz": netz, "laeuft": f.laeuft()}, **self._bleib())

    def g_fassung(self):
        self._json(fassung_stand(self.q.get("p"), self._projekt(), _nr(self.q.get("v"))))

    def g_medien(self):
        d = self.app.ablage.datei(self._projekt(), self.q.get("d"))
        self._datei(d, d.name if self.q.get("laden") else None)

    def g_spiel(self):
        p = self._projekt()
        d = self.app.ablage.datei(p, self.q.get("d"))
        s = self.app.rechner.hole(p, d)
        if s["stand"] == "fertig":
            s["url"] = "/spiel?" + urlencode({"p": self.q["p"], "d": self.q["d"], "z": int(d.stat().st_mtime)})
        self._json(s)

    def g_spieldatei(self):
        p = self._projekt()
        z = self.app.rechner.ziel(p, self.app.ablage.datei(p, self.q.get("d")))
        if not z.is_file():
            raise Nein(404, "Diese Datei gibt es nicht.")
        self._datei(z)

    def g_bild(self):
        p = self._projekt()
        t = self.q.get("t")
        if t is not None and not re.fullmatch(r"\d{1,6}(\.\d{1,3})?", t):
            raise Nein(404, "Kein Bild.")
        try:
            if "v" not in self.q and Path(self.q.get("d") or "").suffix.lower() in BILD:
                d = self.app.ablage.datei(p, self.q["d"], BILD)
                return self._datei(self.app.rechner.foto(p, d, self.q.get("gross") == "1"), typ="image/jpeg")
            z = (
                self.app.rechner.szene(p, _nr(self.q["v"]), _nr(self.q.get("nr")))
                if "v" in self.q
                else self.app.rechner.bild(p, self.app.ablage.datei(p, self.q.get("d")), None if t is None else float(t))
            )
        except MonkFehler:
            raise Nein(404, "Kein Bild.")
        self._datei(z, typ="image/jpeg")

    def g_look(self):
        """Eine Szene im gewünschten Look, als kleines Standbild"""
        from . import looks
        p, name = self._projekt(), self.q.get("look") or None
        if name and name not in looks.NAMEN:
            raise Nein(404, "Diesen Look gibt es nicht.")
        try:
            self._datei(self.app.rechner.look(p, *looks.stelle(p, p.plan_laden(_nr(self.q.get("v"))), _nr(self.q.get("nr"))), name), typ="image/jpeg")
        except MonkFehler:
            raise Nein(404, "Kein Bild.")

    def p_hoch_beginn(self):
        d = self._koerper()
        self._json(self.app.hoch.beginne(self._projekt(d.get("p")), d))

    def p_hoch(self):
        p, n, ab = self._projekt(), self._laenge(2 * TEIL), self.q.get("ab", "")
        if not re.fullmatch(r"\d{1,18}", ab):
            raise Nein(400, "Da fehlt etwas.")
        a = self.app.hoch.stueck(p, self.q.get("id"), int(ab), n, self.rfile.read1)
        self.gelesen = True
        self._json(a)

    def p_hochweg(self):
        d = self._koerper()
        self.app.hoch.verwirf(self._projekt(d.get("p")), d.get("id"))
        self._json({"ok": True})

    # --- Verwalten
    def p_umbenennen(self):
        d = self._koerper()
        alt = self._projekt(d.get("p")).wurzel
        self.app.ruhe(d["p"])
        with self.app.schloss:
            n = self.app.ablage.umbenennen(d["p"], _text(d, "name", 200))
            if n != d["p"]:
                self.app.faeden.pop(d["p"], None)
                erlaubnis.ziehe_um(alt, alt.with_name(n))
        self._json({"name": n})

    def p_erlaube(self):
        """Dürfen Agenten Standbilder und Ton aus diesem Projekt an die KI-Quellen geben?"""
        d = self._koerper()
        p = self._projekt(d.get("p"))
        if not isinstance(d.get("an"), bool):
            raise Nein(400, "Ja oder nein?")
        erlaubnis.setze(p.wurzel, d["an"])
        self._json({"erlaubt": d["an"]})

    def p_loeschen(self):
        """Eine Datei, eine Fassung oder das ganze Projekt"""
        d = self._koerper()
        p = self._projekt(d.get("p"))
        was = [k for k in ("datei", "fassung", "projekt") if d.get(k)]
        if len(was) != 1:
            raise Nein(400, "Was soll weg?")
        self.app.ruhe(d["p"])
        if was == ["datei"]:
            f = self.app.ablage.datei(p, d["datei"], VIDEO | MUSIK | BILD | TEXT)
            k = self.app.rechner.ziel(p, f, "")
            loesche_datei(p, d["datei"], d.get("trotzdem") is True)
            self.app.rechner.vergiss(p, k)
        elif was == ["fassung"]:
            aufraeumen.loesche_fassung(p, _nr(d["fassung"]))
        else:
            with self.app.schloss:
                self.app.ablage.loeschen(d["p"])
                erlaubnis.ziehe_um(p.wurzel, None)
                self.app.faeden.pop(d["p"], None)
        self._json({"ok": True})

    # --- Gespräch
    def p_start(self):
        d = self._koerper()
        self.app.starte(d.get("p"))
        self._json({"ok": True})

    def p_sag(self):
        d = self._koerper()
        t = _text(d, "text")
        self.app.faden(d.get("p")).antworte(t, _text(d, "anzeige", 300) if d.get("anzeige") else t)
        self._json({"ok": True})

    def p_tu(self):
        d = self._koerper()
        tat, satz = handlung(d)
        p = self._projekt(d.get("p"))
        plan = p.plan_laden(tat["version"])        # gibt es die Fassung überhaupt?
        if tat["tu"] == "kamera" and tat["kamera"] not in (plan.get("kameras") or {}):
            raise Nein(404, "Diese Kamera gibt es nicht.")
        if tat["tu"] == "setze":
            z = self.app.ablage.datei(p, tat["datei"])
            if tat["datei"].split("/")[0] == EIGEN or z.suffix.lower() not in VIDEO:
                raise Nein(404, "Diese Datei gibt es nicht.")
            if tat["nr"] not in [s["nr"] for s in plan["plaetze"]]:
                raise Nein(404, "Diese Szene gibt es nicht.")
        self.app.starte(d.get("p"), weiter=True).tue(tat, satz)
        self._json({"ok": True})

    def p_suche(self):
        d = self._koerper()
        t = _text(d, "text", 200)
        if not t:
            raise Nein(400, "Was soll ich suchen?")
        if x := falsches_datum(t):
            raise Nein(400, f"Den {x} gibt es nicht.")
        p = self._projekt(d.get("p"))
        self._json(self.app.sucher.suche(p, self.app.faden(d.get("p")), t))

    def p_abbrechen(self):
        self.app.faden(self._koerper().get("p")).brich_ab()
        self._json({"ok": True})

    def g_strom(self):
        """Verlauf und alles Neue als Server-Sent Events. Nach einem Abriss macht der Browser an der richtigen Stelle weiter."""
        f = self.app.faden(self.q.get("p"))
        lauf, _, nr = self.headers.get("Last-Event-ID", "").partition("-")
        ab = int(nr) if lauf == f.lauf and re.fullmatch(r"\d{1,9}", nr) else -1
        if not self.app.stroeme.acquire(blocking=False):
            raise Nein(503, "Zu viele offene Fenster.")
        try:
            self.close_connection = True
            self._kopf(200, "text/event-stream; charset=utf-8", Connection="close", X_Accel_Buffering="no")
            if self.command == "HEAD":
                return
            if ab < 0:
                self.wfile.write(b'retry: 2000\ndata: {"typ": "anfang"}\n\n')
                ab = 0
            while True:
                with f.neues:
                    if f.nr <= ab:
                        f.neues.wait(15)
                    neu, laeuft = [x for x in f.verlauf if x[0] > ab], f.laeuft()
                if not self.app.zugang.gilt(self.keks):         # inzwischen abgemeldet
                    return
                for n, d in neu:
                    self.wfile.write(f"id: {f.lauf}-{n}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n".encode())
                    ab = n
                self.wfile.write(f'data: {{"typ": "puls", "laeuft": {json.dumps(laeuft)}}}\n\n'.encode())
                self.wfile.flush()
        finally:
            self.app.stroeme.release()


class Server(ThreadingHTTPServer):
    daemon_threads, request_queue_size = True, 32

    def handle_error(self, *_):
        f = sys.exc_info()[1]
        if not isinstance(f, (ConnectionError, TimeoutError)):
            print(f"Verbindung: {type(f).__name__}", file=sys.stderr)


def server(app, adresse, port):
    return Server((adresse, port), type("Bedienung", (Bedienung,), {"app": app}))


def _tailscale(*a):
    if not shutil.which("tailscale"):
        return None
    try:
        r = subprocess.run(["tailscale", *a], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if not r.returncode else None


def tailscale_adresse():
    for z in (_tailscale("ip", "-4") or "").split():
        try:
            if ipaddress.ip_address(z) in ipaddress.ip_network("100.64.0.0/10"):
                return z
        except ValueError:
            pass
    raise MonkFehler("Tailscale ist nicht installiert." if not shutil.which("tailscale") else "Tailscale läuft gerade nicht. Einschalten mit: sudo tailscale up")


def tailscale_name():
    try:
        return str(json.loads(_tailscale("status", "--json") or "{}").get("Self", {}).get("DNSName") or "").rstrip(".")
    except (ValueError, AttributeError):
        return ""


def dienst(a, haupt):
    """Schreibt die systemd-Benutzerdatei. Eingeschaltet wird sie vom Menschen."""
    zitat = lambda x: '"' + str(x).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'
    ziel = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / "monk-app.service"
    befehl = [sys.executable, "-m", "monk.cli", "app", "--ordner", haupt, "--port", a.port] + ["--tailscale"] * a.tailscale + ["--offen"] * a.offen + ["--ohne-bildmodell"] * a.ohne_bildmodell
    for n in a.name or []:
        befehl += ["--name", n]
    umgebung = "".join(f"Environment={zitat(f'{k}={os.environ[k]}')}\n" for k in ("MONK_EINSTELLUNGEN", "MONK_GEDAECHTNIS", "MONK_REGEL", "MONK_MODELL", "PYTHONPATH", "PATH") if os.environ.get(k))
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(f"""[Unit]
Description=monk, Oberfläche im Browser
StartLimitIntervalSec=0

[Service]
ExecStart={' '.join(zitat(x).replace('$', '$$') for x in befehl)}
WorkingDirectory=/
{umgebung}Restart=on-failure
RestartSec=20
TimeoutStopSec=20
UMask=0077

[Install]
WantedBy=default.target
""", encoding="utf-8")
    print(f"""Angelegt: {ziel}
Einschalten:
  systemctl --user daemon-reload
  systemctl --user enable --now monk-app
Damit monk auch ohne Anmeldung am Rechner läuft:
  loginctl enable-linger {os.environ.get('USER') or '$USER'}""")
    return 0


def starte(a):
    haupt = Path(a.haupt or os.environ.get("MONK_PROJEKTE") or ".").expanduser().resolve()
    if a.port not in range(1024, 65536):
        raise MonkFehler("Der Port muss zwischen 1024 und 65535 liegen.")
    zugang = Zugang(a.neuer_code)
    if a.code or a.neuer_code and not a.dienst:
        print(f"Zugangscode: {zugang.lesbar()}")
        return 0
    if not haupt.is_dir():
        raise MonkFehler(f"Ordner nicht gefunden: {haupt}")
    if a.dienst:
        dienst(a, haupt)
        print(f"Zugangscode: {zugang.lesbar()}")
        print(f"Über Tailscale mit https (empfohlen):\n  tailscale serve --bg {a.port}")
        return 0
    adressen, namen = ["127.0.0.1"], [x for x in [tailscale_name(), *(a.name or [])] if x]
    if namen and "." in namen[0]:
        namen.append(namen[0].split(".")[0])
    if a.offen:
        adressen = ["0.0.0.0"]
        print("Achtung: Die Oberfläche ist jetzt für alle Geräte in deinem Netz erreichbar, und die Verbindung ist nicht verschlüsselt. Besser: monk app --tailscale", file=sys.stderr)
    if a.tailscale:
        ts = tailscale_adresse()
        namen.append(ts)
        if not a.offen:
            adressen.append(ts)
    app = App(haupt, zugang, namen, a.offen, a.ohne_bildmodell)
    try:
        alle = [server(app, x, a.port) for x in adressen]
    except OSError as f:
        raise MonkFehler(f"Port {a.port} ist schon belegt. Läuft monk app schon? Sonst: monk app --port {a.port + 1}" if f.errno == 98 else f"Die Adresse ist nicht verfügbar ({f.strerror}).")
    print(f"Projekte in {haupt}")
    for x in adressen if not a.offen else ["127.0.0.1"]:
        print(f"Im Browser öffnen: http://{x}:{a.port}")
    if sys.stdout.isatty() or zugang.neu and not os.environ.get("INVOCATION_ID"):
        print(f"Zugangscode: {zugang.lesbar()}")
    else:
        print("Zugangscode zeigen: monk app --code")
    if not a.tailscale and not a.offen:
        print(f"Vom Handy aus: monk app --tailscale, oder mit https: tailscale serve --bg {a.port}")
    print("Beenden mit Strg+C", flush=True)

    def halt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, halt)
    for s in alle[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        alle[0].serve_forever()
    except KeyboardInterrupt:
        print("Beendet.")
    finally:
        app.ende()
    return 0


if __name__ == "__main__" and sys.argv[1:2] == ["kind"]:
    sys.exit(kind(*sys.argv[2:]))
