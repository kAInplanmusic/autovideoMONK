"""Lokale App-Alpha: Dashboard, Experimente, Varianten, Sitzungen, Auswertung.

Nur Standardbibliothek, statisches HTML/CSS/JavaScript, native
Video-Wiedergabe, inline SVG, keine externen Abhängigkeiten (kein CDN).
Standardbindung 127.0.0.1. LAN nur ausdrücklich mit --offen und Zugangscode.
"""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import signal
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .analysis import auswertung_komplett
from .experiment import audit_eintrag, zuordnung
from .model import Experiment, Messung, Sitzung, Variante, pruefe_id
from .protokoll import protokoll_text
from .report import bericht_markdown
from .storage import (audit, audit_lesen, experiment_laden, experiment_speichern, experimente_liste, root_aus_env, sitzung_laden, sitzung_speichern,
                      sitzungen_fuer_experiment, sitzungen_liste)

ANGEMELDET = 30 * 86400
VIDEO_ENDUNGEN = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mts", ".m2ts", ".mpg", ".mpeg", ".3gp", ".ogv"}
TYP = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".mkv": "video/x-matroska", ".webm": "video/webm", ".avi": "video/x-msvideo",
       ".mts": "video/mp2t", ".m2ts": "video/mp2t", ".mpg": "video/mpeg", ".mpeg": "video/mpeg", ".3gp": "video/3gpp", ".ogv": "video/ogg"}


class Nein(Exception):
    def __init__(self, status, text):
        super().__init__(text)
        self.status = status
        self.text = text


class Zugang:
    def __init__(self, code=None):
        code = code or os.environ.get("WIRKUNGSLABOR_APP_CODE", "")
        code = re.sub(r"\D", "", str(code))
        if len(code) < 6:
            raise ValueError("Zugangscode muss mindestens 6 Ziffern haben (für --offen).")
        self.code = code
        self._schluessel = (os.environ.get("WIRKUNGSLABOR_APP_GEHEIM", "") or code).encode()
        self.fehl, self.schloss = {}, threading.Lock()

    def _zeichen(self, bis, zufall):
        return hmac.new(self._schluessel, f"{bis}.{zufall}".encode(), "sha256").hexdigest()

    def anmelden(self, code, von):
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
        bis, zufall = int(time.time()) + ANGEMELDET, secrets.token_hex(8)
        return f"{bis}.{zufall}.{self._zeichen(bis, zufall)}"

    def gilt(self, keks):
        m = re.fullmatch(r"(\d{1,12})\.([0-9a-f]{16})\.([0-9a-f]{64})", keks or "")
        return bool(m and hmac.compare_digest(self._zeichen(m[1], m[2]), m[3]) and int(m[1]) > time.time())


def _seite():
    t = (Path(__file__).parent / "app.html").read_text(encoding="utf-8")
    summe = lambda art: "'sha256-" + base64.b64encode(hashlib.sha256(re.search(rf"<{art}>(.*?)</{art}>", t, re.S)[1].encode()).digest()).decode() + "'"
    return t.encode(), (f"default-src 'none'; script-src {summe('script')}; style-src {summe('style')}; img-src 'self' data:; media-src 'self'; connect-src 'self'; "
                        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class App:
    def __init__(self, root, videos=(), zugang=None, offen=False, host="127.0.0.1", port=8430):
        self.root = root_aus_env(root)
        self.videos = [Path(v).expanduser().resolve() for v in (videos or [])]
        self.zugang = zugang
        self.offen = offen
        self.host = host
        self.port = port
        self.namen = {"localhost", "127.0.0.1", "::1"}
        self.html, self.regel = _seite()

    def host_ok(self, host):
        m = re.fullmatch(r"(\[[0-9a-fA-F:.]+\]|[\w.-]+)(?::\d{1,5})?", host or "")
        if not m:
            return False
        n = m[1].strip("[]").lower().rstrip(".")
        if n in self.namen:
            return True
        try:
            return self.offen and bool(ipaddress.ip_address(n))
        except ValueError:
            return False

    def status(self):
        return {"version": __version__, "root": str(self.root), "experimente": len(experimente_liste(self.root)), "sitzungen": len(sitzungen_liste(self.root)),
                "audit": len(audit_lesen(self.root)), "videos": [str(v) for v in self.videos], "host": self.host, "port": self.port}

    def videos_liste(self):
        aus = []
        for wurzel in self.videos:
            if not wurzel.is_dir():
                continue
            for p in sorted(wurzel.rglob("*")):
                if p.is_file() and p.suffix.lower() in VIDEO_ENDUNGEN and not p.name.startswith("."):
                    aus.append(str(p))
        return sorted(aus)

    def video_pfad(self, pfad):
        p = Path(pfad).expanduser().resolve()
        if p.suffix.lower() not in VIDEO_ENDUNGEN or not p.is_file():
            raise Nein(404, "Video gibt es nicht.")
        for wurzel in self.videos:
            if p.is_relative_to(wurzel):
                return p
        raise Nein(403, "Video liegt nicht in einem erlaubten Ordner (--videos …).")


def _text(d, feld, n=2000):
    t = d.get(feld)
    if not isinstance(t, str) or len(t) > n:
        raise Nein(400, "Das ist zu lang." if isinstance(t, str) else "Da fehlt etwas.")
    return " ".join(t.split())


def _seed(d):
    s = d.get("seed", 42)
    if isinstance(s, bool) or not isinstance(s, int):
        raise Nein(400, "Seed muss eine ganze Zahl sein.")
    return s


class Bedienung(BaseHTTPRequestHandler):
    app = None

    def log_message(self, *_):
        pass

    def _kopf(self, status, typ, laenge=None, **mehr):
        self.send_response(status)
        self.send_header("Content-Type", typ)
        if laenge is not None:
            self.send_header("Content-Length", str(laenge))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.send_header("Cache-Control", "no-store")
        for k, v in mehr.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()

    def _json(self, d, status=200, **mehr):
        b = json.dumps(d, ensure_ascii=False).encode()
        self._kopf(status, "application/json; charset=utf-8", len(b), **mehr)
        if self.command != "HEAD":
            self.wfile.write(b)

    def _fehler(self, status, text):
        self._json({"fehler": text}, status)

    def _pruefe(self):
        if not self.app.host_ok(self.headers.get("Host", "")):
            raise Nein(400, "Unbekannter Host.")
        if self.command in ("POST", "PUT"):
            if self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                raise Nein(403, "Herkunft nicht erlaubt.")
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise Nein(415, "Nur JSON.")

    def _angemeldet(self):
        if self.app.zugang is None:
            return True
        try:
            keks = SimpleCookie(self.headers.get("Cookie", ""))
            return self.app.zugang.gilt(keks.get("wirkung").value if "wirkung" in keks else "")
        except CookieError:
            return False

    def _koerper(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise Nein(400, "Länge falsch.")
        if n < 0 or n > 1_000_000:
            raise Nein(413, "Zu groß.")
        roh = self.rfile.read(n) if n else b"{}"
        try:
            d = json.loads(roh)
        except ValueError:
            raise Nein(400, "Kein gültiges JSON.")
        if not isinstance(d, dict):
            raise Nein(400, "JSON muss ein Objekt sein.")
        return d

    def _bediene(self):
        self.gelesen = self.command not in ("POST", "PUT")
        try:
            self._pruefe()
            u = urlsplit(self.path)
            self.pfad = u.path
            self.q = parse_qs(u.query)
            if self.command in ("GET", "HEAD") and u.path == "/":
                if not self._angemeldet():
                    self._kopf(401, "text/html; charset=utf-8", len(self.app.html))
                    self.wfile.write("<!doctype html><title>Anmeldung</title><p>Code nötig. <form method=post action=/api/anmelden><input name=code></form></p>".encode())
                    return
                self._kopf(200, "text/html; charset=utf-8", len(self.app.html), Content_Security_Policy=self.app.regel)
                if self.command == "GET":
                    self.wfile.write(self.app.html)
                return
            if u.path == "/api/anmelden" and self.command == "POST":
                return self.p_anmelden()
            if not self._angemeldet():
                raise Nein(401, "Bitte anmelden.")
            if self.command in ("GET", "HEAD") and u.path == "/api/status":
                return self._json(self.app.status())
            if self.command in ("GET", "HEAD") and u.path == "/api/experimente":
                return self._json([{"id": e.id, "titel": e.titel, "design": e.design, "seed": e.seed, "varianten": len(e.varianten)} for e in experimente_liste(self.app.root)])
            if self.command in ("GET", "HEAD") and u.path == "/api/videos":
                return self._json({"videos": self.app.videos_liste()})
            if self.command in ("GET", "HEAD") and u.path == "/video":
                return self.g_video()
            m = re.fullmatch(r"/api/experimente/([A-Za-z0-9_-]+)(?:/(varianten|sitzungen|assign|bericht|protokoll))?", u.path)
            if m:
                exp_id, unter = m[1], m[2]
                if self.command == "POST" and u.path == "/api/experimente":
                    return self.p_experiment()
                if self.command == "GET" and not unter:
                    return self.g_experiment(exp_id)
                if self.command == "POST" and unter == "varianten":
                    return self.p_variante(exp_id)
                if self.command == "POST" and unter == "sitzungen":
                    return self.p_sitzung(exp_id)
                if self.command == "POST" and unter == "assign":
                    return self.p_assign(exp_id)
                if self.command in ("GET", "HEAD") and unter == "bericht":
                    return self.g_bericht(exp_id)
                if self.command in ("GET", "HEAD") and unter == "protokoll":
                    return self.g_protokoll(exp_id)
            if self.command == "POST" and u.path == "/api/experimente":
                return self.p_experiment()
            raise Nein(404, "Gibt es nicht.")
        except Nein as f:
            self._fehler(f.status, f.text)
        except ValueError as e:
            self._fehler(400, str(e))
        except Exception:
            self._fehler(500, "Damit habe ich nicht gerechnet.")

    do_GET = do_HEAD = do_POST = _bediene

    def p_anmelden(self):
        if self.app.zugang is None:
            raise Nein(400, "Ohne Code kein Anmelden nötig.")
        d = self._koerper()
        token = self.app.zugang.anmelden(d.get("code", ""), self.client_address[0])
        self._json({"ok": True}, Set_Cookie=f"wirkung={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={ANGEMELDET}")

    def p_experiment(self):
        d = self._koerper()
        titel = _text(d, "titel", 200)
        if not titel:
            raise Nein(400, "Titel fehlt.")
        hypothese = _text(d, "hypothese", 2000) if d.get("hypothese") else ""
        design = d.get("design", "between")
        if design not in ("between", "within"):
            raise Nein(400, "Design muss between oder within sein.")
        seed = _seed(d)
        vorhanden = {e.id for e in experimente_liste(self.app.root)}
        n = 1
        while f"exp-{n:03d}" in vorhanden:
            n += 1
        exp_id = f"exp-{n:03d}"
        experiment = Experiment(id=exp_id, titel=titel, hypothese=hypothese, design=design, seed=seed, protokoll={"hypothese": hypothese})
        experiment_speichern(self.app.root, experiment)
        audit(self.app.root, {"art": "experiment", "experiment": exp_id, "titel": titel, "design": design, "seed": seed})
        self._json({"id": exp_id, "titel": titel}, 201)

    def g_experiment(self, exp_id):
        experiment = experiment_laden(self.app.root, exp_id)
        sitzungen = sitzungen_fuer_experiment(self.app.root, exp_id)
        self._json({"id": experiment.id, "titel": experiment.titel, "hypothese": experiment.hypothese, "design": experiment.design, "seed": experiment.seed,
                    "varianten": [v.to_dict() for v in experiment.varianten], "sitzungen": [s.to_dict() for s in sitzungen], "auswertung": auswertung_komplett(sitzungen)})

    def p_variante(self, exp_id):
        d = self._koerper()
        experiment = experiment_laden(self.app.root, exp_id)
        vid = _text(d, "id", 64)
        name = _text(d, "name", 200)
        pruefe_id(vid, "Varianten-ID")
        if any(v.id == vid for v in experiment.varianten):
            raise Nein(409, "Variante gibt es schon.")
        experiment.varianten.append(Variante(id=vid, name=name))
        experiment_speichern(self.app.root, experiment)
        audit(self.app.root, {"art": "variante", "experiment": exp_id, "variante": vid, "name": name})
        self._json({"ok": True}, 201)

    def p_sitzung(self, exp_id):
        d = self._koerper()
        experiment = experiment_laden(self.app.root, exp_id)
        sid = _text(d, "id", 64)
        pruefe_id(sid, "Sitzungs-ID")
        try:
            sitzung_laden(self.app.root, sid)
            raise Nein(409, "Sitzung gibt es schon.")
        except ValueError as e:
            if "fehlt" not in str(e):
                raise
        messungen = []
        for m in (d.get("messungen") or []):
            if not isinstance(m, dict):
                raise Nein(400, "Messung hat das falsche Format.")
            zeit = m.get("zeit_s")
            messungen.append(Messung(konstrukt=m.get("konstrukt"), wert=m.get("wert"), quelle=m.get("quelle", "selbstauskunft"), zeit_s=zeit))
        variante = d.get("variante") or None
        if variante:
            experiment.variante(variante)
        sitzung = Sitzung(id=sid, experiment_id=exp_id, variante_id=variante, messungen=messungen)
        sitzung_speichern(self.app.root, sitzung)
        audit(self.app.root, {"art": "sitzung", "experiment": exp_id, "sitzung": sid, "variante": variante, "messungen": len(messungen)})
        self._json({"ok": True}, 201)

    def p_assign(self, exp_id):
        d = self._koerper()
        experiment = experiment_laden(self.app.root, exp_id)
        sid = _text(d, "sitzung", 64)
        sitzung = sitzung_laden(self.app.root, sid)
        if sitzung.experiment_id != exp_id:
            raise Nein(400, "Sitzung gehört nicht zu diesem Experiment.")
        z = zuordnung(experiment, sid, d.get("seed"))
        sitzung.variante_id = z["variante_id"]
        sitzung.zuordnung = z
        sitzung_speichern(self.app.root, sitzung)
        audit(self.app.root, audit_eintrag(experiment, sid, z))
        self._json({"variante_id": z["variante_id"], "reihenfolge": z.get("reihenfolge")})

    def g_bericht(self, exp_id):
        experiment = experiment_laden(self.app.root, exp_id)
        sitzungen = sitzungen_fuer_experiment(self.app.root, exp_id)
        self._json({"markdown": bericht_markdown(experiment, sitzungen)})

    def g_protokoll(self, exp_id):
        experiment = experiment_laden(self.app.root, exp_id)
        self._json({"markdown": protokoll_text(experiment)})

    def g_video(self):
        pfad = (self.q.get("pfad") or [""])[0]
        p = self.app.video_pfad(pfad)
        groesse = p.stat().st_size
        typ = TYP.get(p.suffix.lower(), "application/octet-stream")
        bereich = self.headers.get("Range", "")
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", bereich or "")
        if m and self.command == "GET":
            anfang = int(m[1]) if m[1] else 0
            ende = int(m[2]) if m[2] else groesse - 1
            anfang, ende = max(0, anfang), min(groesse - 1, ende)
            if anfang > ende:
                raise Nein(416, "Bereich falsch.")
            self.send_response(206)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(ende - anfang + 1))
            self.send_header("Content-Range", f"bytes {anfang}-{ende}/{groesse}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with open(p, "rb") as f:
                f.seek(anfang)
                rest = ende - anfang + 1
                while rest:
                    stueck = f.read(min(65536, rest))
                    if not stueck:
                        break
                    self.wfile.write(stueck)
                    rest -= len(stueck)
            return
        self._kopf(200, typ, groesse, Accept_Ranges="bytes")
        if self.command == "GET":
            with open(p, "rb") as f:
                while True:
                    stueck = f.read(65536)
                    if not stueck:
                        break
                    self.wfile.write(stueck)


class Server(ThreadingHTTPServer):
    daemon_threads, request_queue_size = True, 32

    def handle_error(self, *_):
        pass


def starte(args):
    host = getattr(args, "host", "127.0.0.1")
    port = getattr(args, "port", 8430)
    offen = getattr(args, "offen", False)
    code = getattr(args, "code", None)
    root = root_aus_env(getattr(args, "root", None))
    videos = getattr(args, "videos", []) or []
    if port not in range(1024, 65536):
        raise ValueError("Der Port muss zwischen 1024 und 65535 liegen.")
    ist_loopback = host in ("127.0.0.1", "localhost", "::1")
    if not ist_loopback and not offen:
        raise ValueError("LAN nur ausdrücklich mit --offen und Zugangscode.")
    zugang = Zugang(code) if (offen or not ist_loopback or code) else None
    app = App(root, videos, zugang, offen, host, port)
    try:
        server = Server((host, port), type("Bedienung", (Bedienung,), {"app": app}))
    except OSError as e:
        raise ValueError(f"Port {port} ist schon belegt oder Adresse nicht verfügbar ({e.strerror}).")
    print(f"Wirkungslabor {__version__} in {root}")
    print(f"Im Browser öffnen: http://{host}:{port}")
    if zugang is not None:
        print(f"Zugangscode: {zugang.code}")
    print("Beenden mit Strg+C", flush=True)

    def halt(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, halt)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Beendet.")
    finally:
        server.server_close()
    return 0
