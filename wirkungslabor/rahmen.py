"""Kleines Webframework für das Wirkungslabor: nur Standardbibliothek, optional.

Schnell heißt hier: kein Build, kein CDN, keine Abhängigkeit. Die Kernmodule
(model, storage, analysis) importieren dieses Modul nicht; es lädt nur, wenn
``monk-wirkung app`` startet.

Geboten wird:

- Router mit Platzhaltern (``/api/experimente/{id}/bericht``) und Decorator.
- ``Request``/``Response`` als einfache Dataclasses; ``Rahmen.handle`` ist eine
  reine Funktion (Request → Response) und ohne Netzwerk testbar.
- JSON-Helfer, Fehlerantworten als ``{"fehler": …}`` über ``Nein(status, text)``.
- Sicherheits-Guards: Host-Allowlist, Same-Origin für schreibende Methoden,
  Begrenzung der Körpergröße.
- CSP-Helfer für Ein-Datei-Frontends (sha256-Hash der inline <script>/<style>).
- Optionaler Zugangscode per HMAC-Keks mit Versuchsbegrenzung (``CodeZugang``).
- Video-Dateien werden als Bereich (Range) gestreamt, nicht in den Speicher geladen.
"""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

__all__ = ["Nein", "Request", "Response", "Rahmen", "CodeZugang", "Zugang", "bereich", "seite_und_regel", "serve"]

ANGEMELDET = 30 * 86400
JSON_GRENZE = 1_000_000
SCHREIBEND = ("POST", "PUT", "PATCH")


class Nein(Exception):
    """Antwort mit Fehler: wird von ``handle`` in eine JSON-Antwort verwandelt."""

    def __init__(self, status, text):
        super().__init__(text)
        self.status = status
        self.text = text


@dataclass
class Request:
    method: str
    path: str
    query: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)  # Schlüssel in Kleinschreibung
    params: dict = field(default_factory=dict)  # aus {Platzhaltern} der Route
    body: bytes = b""
    client: str = ""

    def header(self, name, default=""):
        return self.headers.get(name.lower(), default)

    def query_one(self, name, default=""):
        werte = self.query.get(name) or [default]
        return werte[0]

    def keks(self, name):
        roh = self.header("cookie")
        if not roh:
            return ""
        try:
            k = SimpleCookie(roh)
            return k[name].value if name in k else ""
        except CookieError:
            return ""

    @property
    def form(self):
        return parse_qs(self.body.decode("utf-8", "replace"))

    def json(self):
        if not self.body:
            return {}
        try:
            d = json.loads(self.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise Nein(400, "Kein gültiges JSON.")
        if not isinstance(d, dict):
            raise Nein(400, "JSON muss ein Objekt sein.")
        return d

    def eingabe(self):
        """Körper als Dict: JSON oder Formular (für Anmeldung ohne JavaScript)."""
        if self.header("content-type").split(";")[0].strip() == "application/x-www-form-urlencoded":
            return {k: v[0] for k, v in self.form.items() if v}
        return self.json()


@dataclass
class Response:
    body: object = b""
    status: int = 200
    content_type: str = "text/plain; charset=utf-8"
    headers: dict = field(default_factory=dict)
    datei: Path = None  # wenn gesetzt, streamt der Adapter start..ende
    start: int = 0
    ende: int = None

    def koerper(self):
        if isinstance(self.body, bytes):
            return self.body
        if isinstance(self.body, str):
            return self.body.encode()
        if self.body is None:
            return b""
        return json.dumps(self.body, ensure_ascii=False).encode()

    @classmethod
    def json_obj(cls, obj, status=200, headers=None):
        return cls(body=obj, status=status, content_type="application/json; charset=utf-8", headers=headers or {})

    @classmethod
    def html(cls, text, status=200, csp=None):
        kopf = {"Content-Security-Policy": csp} if csp else {}
        return cls(body=text, status=status, content_type="text/html; charset=utf-8", headers=kopf)

    @classmethod
    def fehler(cls, status, text):
        return cls.json_obj({"fehler": text}, status)


def _muster_regex(muster):
    """``/api/experimente/{id}`` → Regex mit benannter Gruppe ``id``."""
    teile = []
    for stueck in muster.split("/"):
        m = re.fullmatch(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", stueck)
        teile.append(f"(?P<{m[1]}>[^/]+)" if m else re.escape(stueck))
    return re.compile("/".join(teile) or "/")


class Rahmen:
    """Winziger Router mit Guards. ``handle`` bleibt ohne Netzwerk testbar."""

    def __init__(self, hosts=("localhost", "127.0.0.1", "::1"), offen=False, max_koerper=JSON_GRENZE):
        self.routen = []
        self.vorher = []
        self.hosts = {h.lower() for h in hosts}
        self.offen = offen
        self.max_koerper = max_koerper

    def route(self, method, muster):
        regex = _muster_regex(muster)

        def deko(funktion):
            self.routen.append((method.upper(), regex, funktion))
            return funktion

        return deko

    def get(self, muster):
        return self.route("GET", muster)

    def post(self, muster):
        return self.route("POST", muster)

    def before(self, funktion):
        self.vorher.append(funktion)
        return funktion

    def host_ok(self, host):
        m = re.fullmatch(r"(\[[0-9a-fA-F:.]+\]|[\w.-]+)(?::\d{1,5})?", host or "")
        if not m:
            return False
        name = m[1].strip("[]").lower().rstrip(".")
        if name in self.hosts:
            return True
        try:
            return self.offen and bool(ipaddress.ip_address(name))
        except ValueError:
            return False

    def pruefe(self, req):
        if not self.host_ok(req.header("host")):
            raise Nein(400, "Unbekannter Host.")
        if len(req.body) > self.max_koerper:
            raise Nein(413, "Zu groß.")
        if req.method in SCHREIBEND:
            if req.header("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                raise Nein(403, "Herkunft nicht erlaubt.")
            typ = req.header("content-type").split(";")[0].strip()
            if typ not in ("application/json", "application/x-www-form-urlencoded"):
                raise Nein(415, "Nur JSON oder Formular.")

    def handle(self, req):
        try:
            self.pruefe(req)
            for haken in self.vorher:
                haken(req)
            pfad_gesehen = False
            for method, regex, handler in self.routen:
                m = regex.fullmatch(req.path)
                if not m:
                    continue
                pfad_gesehen = True
                if method != req.method and not (req.method == "HEAD" and method == "GET"):
                    continue
                req.params = m.groupdict()
                antwort = handler(req)
                if antwort is None:
                    antwort = Response()
                elif isinstance(antwort, (dict, list)):
                    antwort = Response.json_obj(antwort)
                elif isinstance(antwort, str):
                    antwort = Response(antwort)
                return antwort
            if pfad_gesehen:
                raise Nein(405, "Das geht hier nicht.")
            raise Nein(404, "Gibt es nicht.")
        except Nein as f:
            return Response.fehler(f.status, f.text)
        except ValueError as e:
            return Response.fehler(400, str(e))
        except Exception:
            return Response.fehler(500, "Damit habe ich nicht gerechnet.")


def bereich(header, groesse):
    """Range-Header → (start, ende) inklusive. None ohne Header, sonst 416-Fehler."""
    if not header:
        return None
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not m or (not m[1] and not m[2]):
        raise Nein(416, "Bereich falsch.")
    if m[1]:
        start = int(m[1])
        ende = int(m[2]) if m[2] else groesse - 1
    else:
        start = max(0, groesse - int(m[2]))
        ende = groesse - 1
    ende = min(groesse - 1, ende)
    if start > ende or start >= groesse:
        raise Nein(416, "Bereich falsch.")
    return start, ende


def seite_und_regel(text):
    """HTML-Text → (Bytes, CSP-Header) mit sha256-Hashes fürs erste <script>/<style>."""
    def hash_fuer(tag):
        m = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S)
        if not m:
            return None
        return "'sha256-" + base64.b64encode(hashlib.sha256(m[1].encode()).digest()).decode() + "'"

    script = hash_fuer("script") or "'none'"
    style = hash_fuer("style") or "'none'"
    regel = (f"default-src 'none'; script-src {script}; style-src {style}; "
             "img-src 'self' data:; media-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    return text.encode(), regel


class CodeZugang:
    """Zugangscode per HMAC-Keks, mit Versuchsbegrenzung pro Adresse."""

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

    def keks_kopf(self, token):
        return f"wirkung={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={ANGEMELDET}"


Zugang = CodeZugang  # früherer Name aus der App-Alpha


class _Server(ThreadingHTTPServer):
    daemon_threads, request_queue_size = True, 32

    def handle_error(self, *_):
        pass


def serve(rahmen, host, port):
    """HTTP-Server zu einem Rahmen. Der Aufrufer steuert serve_forever selbst."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _bediene(self):
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                n = -1
            if n < 0:
                antwort, req = Response.fehler(400, "Länge falsch."), None
            elif n > rahmen.max_koerper:
                antwort, req = Response.fehler(413, "Zu groß."), None
                self.close_connection = True
            else:
                u = urlsplit(self.path)
                req = Request(method=self.command, path=u.path, query=parse_qs(u.query),
                              headers={k.lower(): v for k, v in self.headers.items()},
                              body=self.rfile.read(n) if n else b"", client=self.client_address[0])
                antwort = rahmen.handle(req)
            self._sende(req, antwort)

        def _sende(self, req, antwort):
            self.send_response(antwort.status)
            self.send_header("Content-Type", antwort.content_type)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cache-Control", "no-store")
            if "content-security-policy" not in {k.lower() for k in antwort.headers}:
                self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
            for k, v in antwort.headers.items():
                self.send_header(k, v)
            kopf_only = self.command == "HEAD"
            if antwort.datei is not None:
                groesse = antwort.datei.stat().st_size
                ende = groesse - 1 if antwort.ende is None else min(antwort.ende, groesse - 1)
                self.send_header("Content-Length", str(max(0, ende - antwort.start + 1)))
                self.end_headers()
                if not kopf_only:
                    with open(antwort.datei, "rb") as f:
                        f.seek(antwort.start)
                        rest = ende - antwort.start + 1
                        while rest > 0:
                            stueck = f.read(min(65536, rest))
                            if not stueck:
                                break
                            self.wfile.write(stueck)
                            rest -= len(stueck)
            else:
                koerper = antwort.koerper()
                self.send_header("Content-Length", str(len(koerper)))
                self.end_headers()
                if not kopf_only:
                    self.wfile.write(koerper)

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _bediene

    return _Server((host, port), Handler)
