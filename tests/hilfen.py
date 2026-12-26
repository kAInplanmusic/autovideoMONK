"""Bausteine für alle Tests: künstliches Material, Bilder zählen, ein kleiner Browser."""
import http.client
import json
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np

from monk import schema
from monk.projekt import Projekt

FARBEN = {"rot": "0xC02020", "gruen": "0x20A020", "blau": "0x2030C0", "gelb": "0xC0B020"}


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def klick(pfad, bpm=120, dauer=30):
    sr = 22050
    x = np.zeros(int(dauer * sr), np.float32)
    for k, t in enumerate(np.arange(.25, dauer - .1, 60 / bpm)):
        n = np.arange(int(.05 * sr)) / sr
        s = np.exp(-n * 60) * (np.sin(2 * np.pi * (70 if k % 4 == 0 else 900) * n)) * (1 if k % 4 == 0 else .5)
        x[int(t * sr):int(t * sr) + len(s)] += s.astype(np.float32)
    ff_in = pfad.with_suffix(".raw")
    x.tofile(ff_in)
    ff("-f", "f32le", "-ar", sr, "-ac", 1, "-i", ff_in, pfad)
    ff_in.unlink()


def bilder(video, b=16, h=9):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"scale={b}:{h}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.uint8).reshape(-1, h, b, 3)


def plan_von(o):
    p = Projekt(o).plan_laden()
    assert not schema.abweichung(p), schema.abweichung(p)
    return p


def _llm(antwort, status=200):
    class H(BaseHTTPRequestHandler):
        anfragen = []

        def do_POST(self):
            H.anfragen.append((self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": {"content": antwort}}]}).encode())

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, H


class Browser:
    def __init__(self, port):
        self.port, self.keks, self.wirt = port, None, f"127.0.0.1:{port}"

    def __call__(self, art, weg, d=None, roh=None, **kopf):
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=90)
        k = {"Host": self.wirt, **({"Cookie": "monk=" + self.keks} if self.keks else {}), **({"Origin": f"http://{self.wirt}"} if art in ("POST", "PUT") else {})}
        if d is not None:
            roh, k["Content-Type"] = json.dumps(d).encode(), "application/json"
        k = {a: b for a, b in {**k, **{a.replace("_", "-"): b for a, b in kopf.items()}}.items() if b is not None}
        v.putrequest(art, weg, skip_host=True, skip_accept_encoding=True)
        for a, b in {**k, **({"Content-Length": len(roh)} if roh is not None else {})}.items():
            v.putheader(a, b)
        v.endheaders(roh)
        r = v.getresponse()
        inhalt = r.read() if "event-stream" not in (r.getheader("Content-Type") or "") else b""
        v.close()
        return r.status, dict(r.getheaders()), inhalt

    def json(self, *a, **k):
        s, _, b = self(*a, **k)
        return s, json.loads(b)

    def anmelden(self, code):
        s, k, b = self("POST", "/api/anmelden", {"code": code})
        if s == 200:
            self.keks = re.match(r"monk=([^;]+)", k["Set-Cookie"])[1]
        return s, k, json.loads(b)


def laute(worte, dauer, sr=16000, grund=.0006, seed=1):
    """Künstliches Gesprochenes: je Wort [von, bis, Text] ein Klang mit Silben, dazwischen leises Rauschen"""
    r = np.random.default_rng(seed)
    x = r.normal(0, grund, int(dauer * sr))
    for a, b, _ in worte:
        n = np.arange(int((b - a) * sr)) / sr
        ton = sum(np.sin(2 * np.pi * f * n + r.uniform(0, 6)) for f in r.uniform(150, 3500, 9)) + r.normal(0, .8, len(n))
        x[int(a * sr):int(a * sr) + len(n)] += .03 * ton * np.minimum(1, np.minimum(n, n[::-1]) * 60) * (1 + .5 * np.sin(2 * np.pi * r.uniform(3, 8) * n))
    return x.astype(np.float32)


def video_mit_ton(ziel, x, sr=16000, bild="testsrc2", groesse="320x180", fps=25):
    roh = ziel.with_suffix(".raw")
    x.astype(np.float32).tofile(roh)
    ff("-f", "lavfi", "-i", f"{bild}=s={groesse}:r={fps}:d={len(x) / sr}", "-f", "f32le", "-ar", sr, "-ac", 1, "-i", roh,
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", ziel)
    roh.unlink()


def ton_von(datei, sr=16000):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(datei), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout, np.float32)


def verschoben(a, b):
    """Um so viele Werte kommt b später als a"""
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    k = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    i = int(np.argmax(k))
    return i - n if i > n // 2 else i
