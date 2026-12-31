"""Lokale App-Alpha auf dem Mini-Framework (``rahmen.py``).

Dashboard, Experimente, Varianten, Sitzungen, Auswertung, Video.
Nur Standardbibliothek, statisches HTML/CSS/JavaScript, native
Video-Wiedergabe, inline SVG, keine externen Abhängigkeiten (kein CDN).
Standardbindung 127.0.0.1. LAN nur ausdrücklich mit --offen und Zugangscode.
"""
import signal
from pathlib import Path

from . import __version__
from .analysis import auswertung_komplett
from .experiment import audit_eintrag, zuordnung
from .model import Experiment, Messung, Sitzung, Variante, pruefe_id
from .protokoll import protokoll_text
from .rahmen import CodeZugang, Nein, Rahmen, Response, bereich, seite_und_regel, serve
from .report import bericht_markdown
from .storage import (audit, audit_lesen, experiment_laden, experiment_speichern, experimente_liste, root_aus_env, sitzung_laden, sitzung_speichern,
                      sitzungen_fuer_experiment, sitzungen_liste)

VIDEO_ENDUNGEN = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mts", ".m2ts", ".mpg", ".mpeg", ".3gp", ".ogv"}
TYP = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".mkv": "video/x-matroska", ".webm": "video/webm", ".avi": "video/x-msvideo",
       ".mts": "video/mp2t", ".m2ts": "video/mp2t", ".mpg": "video/mpeg", ".mpeg": "video/mpeg", ".3gp": "video/3gpp", ".ogv": "video/ogg"}

LOGIN_SEITE = ("<!doctype html><html lang=de><meta charset=utf-8><title>Anmeldung</title>"
               "<p>Bitte den Zugangscode eingeben. "
               "<form method=post action=/api/anmelden>"
               "<input name=code inputmode=numeric autocomplete=one-time-code required autofocus> "
               "<button>Anmelden</button></form></p>")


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


class Labor:
    """Datenlogik der App ohne HTTP: liest und schreibt nur die Ablage."""

    def __init__(self, root, videos=(), zugang=None):
        self.root = root_aus_env(root)
        self.videos = [Path(v).expanduser().resolve() for v in (videos or [])]
        self.zugang = zugang

    def status(self, host, port):
        return {"version": __version__, "root": str(self.root), "experimente": len(experimente_liste(self.root)),
                "sitzungen": len(sitzungen_liste(self.root)), "audit": len(audit_lesen(self.root)),
                "videos": [str(v) for v in self.videos], "host": host, "port": port}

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

    def experimente(self):
        return [{"id": e.id, "titel": e.titel, "design": e.design, "seed": e.seed, "varianten": len(e.varianten)}
                for e in experimente_liste(self.root)]

    def neu_experiment(self, d):
        titel = _text(d, "titel", 200)
        if not titel:
            raise Nein(400, "Titel fehlt.")
        hypothese = _text(d, "hypothese", 2000) if d.get("hypothese") else ""
        design = d.get("design", "between")
        if design not in ("between", "within"):
            raise Nein(400, "Design muss between oder within sein.")
        seed = _seed(d)
        vorhanden = {e.id for e in experimente_liste(self.root)}
        n = 1
        while f"exp-{n:03d}" in vorhanden:
            n += 1
        exp_id = f"exp-{n:03d}"
        experiment_speichern(self.root, Experiment(id=exp_id, titel=titel, hypothese=hypothese, design=design, seed=seed, protokoll={"hypothese": hypothese}))
        audit(self.root, {"art": "experiment", "experiment": exp_id, "titel": titel, "design": design, "seed": seed})
        return {"id": exp_id, "titel": titel}

    def detail(self, exp_id):
        experiment = experiment_laden(self.root, exp_id)
        sitzungen = sitzungen_fuer_experiment(self.root, exp_id)
        return {"id": experiment.id, "titel": experiment.titel, "hypothese": experiment.hypothese, "design": experiment.design, "seed": experiment.seed,
                "varianten": [v.to_dict() for v in experiment.varianten], "sitzungen": [s.to_dict() for s in sitzungen],
                "auswertung": auswertung_komplett(sitzungen)}

    def neue_variante(self, exp_id, d):
        experiment = experiment_laden(self.root, exp_id)
        vid = _text(d, "id", 64)
        name = _text(d, "name", 200)
        pruefe_id(vid, "Varianten-ID")
        if any(v.id == vid for v in experiment.varianten):
            raise Nein(409, "Variante gibt es schon.")
        experiment.varianten.append(Variante(id=vid, name=name))
        experiment_speichern(self.root, experiment)
        audit(self.root, {"art": "variante", "experiment": exp_id, "variante": vid, "name": name})

    def neue_sitzung(self, exp_id, d):
        experiment = experiment_laden(self.root, exp_id)
        sid = _text(d, "id", 64)
        pruefe_id(sid, "Sitzungs-ID")
        try:
            sitzung_laden(self.root, sid)
            raise Nein(409, "Sitzung gibt es schon.")
        except ValueError as e:
            if "fehlt" not in str(e):
                raise
        messungen = []
        for m in (d.get("messungen") or []):
            if not isinstance(m, dict):
                raise Nein(400, "Messung hat das falsche Format.")
            messungen.append(Messung(konstrukt=m.get("konstrukt"), wert=m.get("wert"), quelle=m.get("quelle", "selbstauskunft"), zeit_s=m.get("zeit_s")))
        variante = d.get("variante") or None
        if variante:
            experiment.variante(variante)
        sitzung_speichern(self.root, Sitzung(id=sid, experiment_id=exp_id, variante_id=variante, messungen=messungen))
        audit(self.root, {"art": "sitzung", "experiment": exp_id, "sitzung": sid, "variante": variante, "messungen": len(messungen)})

    def zuordnen(self, exp_id, d):
        experiment = experiment_laden(self.root, exp_id)
        sid = _text(d, "sitzung", 64)
        sitzung = sitzung_laden(self.root, sid)
        if sitzung.experiment_id != exp_id:
            raise Nein(400, "Sitzung gehört nicht zu diesem Experiment.")
        z = zuordnung(experiment, sid, d.get("seed"))
        sitzung.variante_id = z["variante_id"]
        sitzung.zuordnung = z
        sitzung_speichern(self.root, sitzung)
        audit(self.root, audit_eintrag(experiment, sid, z))
        return {"variante_id": z["variante_id"], "reihenfolge": z.get("reihenfolge")}

    def bericht(self, exp_id):
        experiment = experiment_laden(self.root, exp_id)
        return {"markdown": bericht_markdown(experiment, sitzungen_fuer_experiment(self.root, exp_id))}

    def protokoll(self, exp_id):
        return {"markdown": protokoll_text(experiment_laden(self.root, exp_id))}


def baue_app(root, videos=(), zugang=None, offen=False, host="127.0.0.1", port=8430):
    """Rahmen mit allen Routen. Ohne Netzwerk testbar (``rahmen.handle``)."""
    labor = Labor(root, videos, zugang)
    html, csp = seite_und_regel((Path(__file__).parent / "app.html").read_text(encoding="utf-8"))
    app = Rahmen(offen=offen)

    @app.before
    def schutz(req):
        if zugang is None or req.path in ("/", "/api/anmelden"):
            return
        if not zugang.gilt(req.keks("wirkung")):
            raise Nein(401, "Bitte anmelden.")

    @app.get("/")
    def start(req):
        if zugang is not None and not zugang.gilt(req.keks("wirkung")):
            return Response.html(LOGIN_SEITE)
        return Response(body=html, content_type="text/html; charset=utf-8", headers={"Content-Security-Policy": csp})

    @app.post("/api/anmelden")
    def anmelden(req):
        if zugang is None:
            raise Nein(400, "Ohne Code kein Anmelden nötig.")
        token = zugang.anmelden(req.eingabe().get("code", ""), req.client)
        return Response.json_obj({"ok": True}, headers={"Set-Cookie": zugang.keks_kopf(token)})

    @app.get("/api/status")
    def status(req):
        return labor.status(host, port)

    @app.get("/api/experimente")
    def experimente(req):
        return labor.experimente()

    @app.post("/api/experimente")
    def experiment_neu(req):
        return Response.json_obj(labor.neu_experiment(req.json()), 201)

    @app.get("/api/experimente/{id}")
    def detail(req):
        return labor.detail(req.params["id"])

    @app.post("/api/experimente/{id}/varianten")
    def variante_neu(req):
        labor.neue_variante(req.params["id"], req.json())
        return Response.json_obj({"ok": True}, 201)

    @app.post("/api/experimente/{id}/sitzungen")
    def sitzung_neu(req):
        labor.neue_sitzung(req.params["id"], req.json())
        return Response.json_obj({"ok": True}, 201)

    @app.post("/api/experimente/{id}/assign")
    def assign(req):
        return labor.zuordnen(req.params["id"], req.json())

    @app.get("/api/experimente/{id}/bericht")
    def bericht(req):
        return labor.bericht(req.params["id"])

    @app.get("/api/experimente/{id}/protokoll")
    def protokoll(req):
        return labor.protokoll(req.params["id"])

    @app.get("/api/videos")
    def videos(req):
        return {"videos": labor.videos_liste()}

    @app.get("/video")
    def video(req):
        p = labor.video_pfad(req.query_one("pfad"))
        groesse = p.stat().st_size
        typ = TYP.get(p.suffix.lower(), "application/octet-stream")
        if req.method == "GET":
            b = bereich(req.header("range"), groesse)
            if b:
                start, ende = b
                return Response(status=206, content_type=typ, datei=p, start=start, ende=ende,
                                headers={"Content-Range": f"bytes {start}-{ende}/{groesse}", "Accept-Ranges": "bytes"})
        return Response(content_type=typ, datei=p, start=0, ende=groesse - 1, headers={"Accept-Ranges": "bytes"})

    app.labor = labor
    return app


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
    zugang = CodeZugang(code) if (offen or not ist_loopback or code) else None
    app = baue_app(root, videos, zugang, offen, host, port)
    try:
        server = serve(app, host, port)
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
