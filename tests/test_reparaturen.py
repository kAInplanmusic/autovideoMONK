"""Etappe 1 aus TODO.md: Fehler, die im Alltag wirklich vorkommen konnten. Jeder Test war vor der Reparatur rot."""
import json
import os
import re
import socket
import subprocess
import threading
import time
import zipfile

import numpy as np
import pytest
from hilfen import Browser, ff

from monk import MonkFehler, ablage, app as ap, bibliothek as bib, cli, drehbuch, personen, projekt, router, wissen
from monk.projekt import Projekt, schreibe_json


# --- 1.1 Zwei Vorgänge schreiben dieselbe Datei ---------------------------------------------------
def test_viele_schreiben_dieselbe_datei(tmp_path):
    ziel, fehler = tmp_path / "liste.json", []

    def schreibe(n):
        for _ in range(60):
            try:
                schreibe_json(ziel, {"n": n, "x": [n] * 800})
                d = json.loads(ziel.read_text())
                assert d["x"] == [d["n"]] * 800
            except Exception as f:
                fehler.append(repr(f))
    alle = [threading.Thread(target=schreibe, args=(n,)) for n in range(4)]
    [t.start() for t in alle], [t.join() for t in alle]
    assert not fehler, fehler[:3]
    assert [f.name for f in tmp_path.iterdir()] == ["liste.json"]


def test_fehler_beim_schreiben_laesst_nichts_liegen(tmp_path):
    ziel = tmp_path / "a.json"
    schreibe_json(ziel, {"gut": 1})
    with pytest.raises(TypeError):
        schreibe_json(ziel, {"geht nicht": object()})
    with pytest.raises(UnicodeEncodeError):
        schreibe_json(ziel, {"geht nicht": "\udcff"})
    assert json.loads(ziel.read_text()) == {"gut": 1} and [f.name for f in tmp_path.iterdir()] == ["a.json"]


def test_projektliste_verliert_keinen_eintrag(tmp_path, monkeypatch):
    """Mehrere Läufe tragen sich zugleich ein. Ohne Sperre überschreibt der letzte die anderen."""
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e" / "einstellungen.env"))
    orte = [tmp_path / f"p{i}" for i in range(24)]
    alle = [threading.Thread(target=bib.merke_projekt, args=(o,)) for o in orte]
    [t.start() for t in alle], [t.join() for t in alle]
    assert sorted(bib.projekte()) == sorted(orte)
    assert cli.main(["bibliothek", "--vergiss", str(orte[3])]) == 0
    assert orte[3] not in bib.projekte() and len(bib.projekte()) == 23


def test_kaputte_projektliste_wird_aufgehoben_und_genannt(tmp_path, monkeypatch, capsys):
    e = tmp_path / "e"
    e.mkdir()
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(e / "einstellungen.env"))
    (e / "projekte.json").write_text('["/srv/a", "/srv/')
    bib.merke_projekt(tmp_path / "neu")
    assert bib.projekte() == [tmp_path / "neu"]
    assert "Projektliste" in capsys.readouterr().err
    assert [f.read_text() for f in e.glob("projekte_kaputt*.json")] == ['["/srv/a", "/srv/']


# --- 1.2 Abmelden ---------------------------------------------------------------------------------
@pytest.fixture
def zugang(haupt, tmp_path, monkeypatch):
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e.env"))
    return ap.Zugang()


def test_abmelden_gilt_auch_auf_dem_rechner(zugang, web):
    web.app.zugang = zugang
    web.anmelden(zugang.code)
    erstes, zweites = web.keks, Browser(web.port)
    zweites.anmelden(zugang.code)
    assert web("POST", "/api/abmelden", {})[0] == 200
    assert web.keks == erstes and web("GET", "/api/projekte")[0] == 401
    assert zweites("GET", "/api/projekte")[0] == 200          # andere Geräte bleiben
    assert not ap.Zugang().gilt(erstes)                       # auch nach einem Neustart


def test_alle_geraete_abmelden(zugang, web):
    web.app.zugang = zugang
    zweites = Browser(web.port)
    web.anmelden(zugang.code), zweites.anmelden(zugang.code)
    assert web("POST", "/api/abmelden", {"alle": True})[0] == 200
    assert web("GET", "/api/projekte")[0] == zweites("GET", "/api/projekte")[0] == 401
    assert ap.Zugang().code == zugang.code and web.anmelden(zugang.code)[0] == 200 and web("GET", "/api/projekte")[0] == 200


def test_neuer_code_wirkt_auch_in_der_laufenden_oberflaeche(zugang, web):
    """„monk app --neuer-code“ läuft in einem zweiten Fenster, die Oberfläche davon unabhängig weiter"""
    web.app.zugang = zugang
    alt = zugang.code
    web.anmelden(alt)
    umgebung = {k: v for k, v in os.environ.items() if not k.startswith("MONK_APP_")}
    r = subprocess.run([os.sys.executable, "-m", "monk.cli", "app", "--neuer-code"], capture_output=True, text=True, env=umgebung)
    neu = re.sub(r"\D", "", r.stdout)
    assert r.returncode == 0 and len(neu) == 12 and neu != alt
    assert web("GET", "/api/projekte")[0] == 401 and web.anmelden(alt)[0] == 401
    assert web.anmelden(neu)[0] == 200 and web("GET", "/api/projekte")[0] == 200


def test_wer_30_tage_weg_war_meldet_sich_neu_an(zugang, web, monkeypatch):
    web.app.zugang, uhr, tag = zugang, time.time, 86400
    web.anmelden(zugang.code)
    erstes = web.keks
    assert "Set-Cookie" not in web("GET", "/api/projekte")[1]
    monkeypatch.setattr(ap.time, "time", lambda: uhr() + 20 * tag)
    k = web("GET", "/api/projekte")[1]["Set-Cookie"]          # wer da ist, bleibt angemeldet
    web.keks = re.match(r"monk=([^;]+)", k)[1]
    monkeypatch.setattr(ap.time, "time", lambda: uhr() + 31 * tag)
    assert not zugang.gilt(erstes) and web("GET", "/api/projekte")[0] == 200
    assert web("POST", "/api/abmelden", {})[0] == 200
    monkeypatch.setattr(ap.time, "time", lambda: uhr() + 10 * tag)
    assert not zugang.gilt(erstes) and not zugang.gilt(web.keks)          # Abmelden trifft auch die früheren Kekse desselben Geräts


def test_kaputte_liste_der_abgemeldeten_meldet_alle_ab(zugang, tmp_path):
    keks = zugang.anmelden(zugang.code, "a")
    zugang.abmelden(keks)
    (tmp_path / "abgemeldet.json").write_text("{halb")
    assert not ap.Zugang().gilt(keks)


# --- 1.3 Schlüssel nie unverschlüsselt ins Internet -------------------------------------------------
@pytest.mark.parametrize("adresse, wohin, geht", [
    ("http://localhost:3001/v1", ["127.0.0.1"], True), ("http://rechner:3001/v1", ["192.168.178.20"], True), ("http://10.0.0.7/v1", None, True),
    ("http://brain.tail1.ts.net/v1", ["100.99.1.2"], True), ("http://[fd00::1]:3001/v1", None, True), ("http://rechner.fritz.box/v1", ["2003:e1::5", "192.168.178.20"], True),
    ("http://ki.example.com/v1", ["93.184.216.34"], False), ("http://8.8.8.8/v1", None, False), ("http://[2606:4700::1111]/v1", None, False),
    ("https://ki.example.com/v1", ["93.184.216.34"], True)])
def test_http_nur_zu_hause(monkeypatch, adresse, wohin, geht):
    echt, gerufen = socket.getaddrinfo, []

    def name(host, port, *a, **k):
        if wohin is None:
            return echt(host, port, *a, **k)
        return [(socket.AF_INET6 if ":" in x else socket.AF_INET, socket.SOCK_STREAM, 6, "", (x, port or 0)) for x in wohin]

    def netz(anfrage, timeout=None):
        gerufen.append(anfrage.get_header("Authorization"))
        raise OSError("bis hierher")
    monkeypatch.setattr(socket, "getaddrinfo", name)
    monkeypatch.setattr(router._netz, "open", netz)
    monkeypatch.setenv("MONK_LLM_URL", adresse)
    monkeypatch.setenv("MONK_LLM_KEY", "geheim")
    with pytest.raises(router.RouterFehler, match="bis hierher" if geht else "https://") as f:
        router._ruf("/models", versuche=1)
    assert gerufen == (["Bearer geheim"] if geht else []) and "geheim" not in str(f.value)


def test_einrichten_fragt_bei_http_ins_internet_nicht_nach_dem_schluessel(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("getpass.getpass", lambda *a: pytest.fail("nach dem Schlüssel gefragt"))
    assert cli.main(["ki", "--einrichten", "--url", "http://8.8.8.8/v1"]) == 2
    assert "https://" in capsys.readouterr().err


# --- 1.4 Beschädigte Fassung ----------------------------------------------------------------------
PLAN = {"version": 1, "bilder": 50, "fps": 25, "format": "16:9", "auftrag": {}, "musik": {}, "plaetze": [{"nr": 1, "quelle": "a.mp4", "ab_s": 0, "von": 0, "bis": 50}]}
KAPUTT = {"abgeschnitten": '{"version": 2, "bil', "leer": "", "fps als Text": json.dumps({**PLAN, "fps": "25"}), "ohne Szenen": json.dumps({k: v for k, v in PLAN.items() if k != "plaetze"}),
          "Szene ohne Quelle": json.dumps({**PLAN, "plaetze": [{"nr": 1, "ab_s": 0, "von": 0, "bis": 50}]}), "Liste": "[]", "keine Zahl": json.dumps({**PLAN, "fps": float("nan")})}


@pytest.fixture
def zwei(haupt):
    o = haupt / "A"
    o.mkdir()
    p = Projekt(o)
    schreibe_json(p.pfad("plaene", "plan_v001.json"), PLAN)
    return p


@pytest.mark.parametrize("was", KAPUTT)
def test_beschaedigte_fassung_wird_genannt(zwei, was):
    zwei.pfad("plaene", "plan_v002.json").write_text(KAPUTT[was])
    with pytest.raises(MonkFehler, match=r"Fassung 2 ist beschädigt.*--version 1"):
        zwei.plan_laden()
    assert zwei.plan_laden(1)["version"] == 1
    s = ap.projekt_stand("A", zwei)
    assert [f["nr"] for f in s["fassungen"]] == [1] and s["kaputt"] == [2]


def test_beschaedigte_fassung_laesst_sich_am_handy_loeschen(drin, zwei):
    zwei.pfad("plaene", "plan_v002.json").write_text("{")
    assert drin.json("GET", "/api/fassung?p=A&v=2")[1]["fehler"].startswith("Fassung 2 ist beschädigt")
    assert drin.json("GET", "/api/projekt?p=A")[1]["kaputt"] == [2]
    assert drin("POST", "/api/loeschen", {"p": "A", "fassung": 2})[0] == 200
    s = drin.json("GET", "/api/projekt?p=A")[1]
    assert s["kaputt"] == [] and [f["nr"] for f in s["fassungen"]] == [1]


# --- 1.5 Abgebrochener Clip bleibt nicht liegen -----------------------------------------------------
@pytest.fixture
def clip(tmp_path):
    from types import SimpleNamespace

    from monk.ff import sonde
    o = tmp_path / "Dreh"
    o.mkdir()
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=2", "-c:v", "libx264", "-preset", "ultrafast", o / "a.mp4")
    return Projekt(o), SimpleNamespace(pfad=o / "a.mp4", name="a.mp4", info=sonde(o / "a.mp4"))


@pytest.fixture
def prozesse(monkeypatch):
    alle, echt = [], subprocess.Popen

    class P(echt):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            alle.append(self)
    monkeypatch.setattr(subprocess, "Popen", P)
    yield alle
    for p in alle:
        if p.poll() is None:
            p.kill()
            p.wait()


@pytest.mark.parametrize("fehler", [MemoryError, KeyboardInterrupt])
def test_zwischenclip_abgebrochen(clip, prozesse, monkeypatch, fehler):
    from monk import zwischen
    p, c = clip
    echt = zwischen.bilder

    def bilder(*a):
        for i, b in enumerate(echt(*a)):
            if i == 5:
                assert [v.name for v in p.videos()] == ["a.mp4"]          # halb Fertiges zählt nie als Clip
                raise fehler
            yield b
    monkeypatch.setattr(zwischen, "bilder", bilder)
    with pytest.raises(fehler):
        wissen.zwischen(p, (c, 0), (c, 1), 1, lambda *a: None)
    assert [f.name for f in p.wurzel.iterdir() if f.is_file()] == ["a.mp4"]
    assert all(x.poll() is not None for x in prozesse), "FFmpeg läuft noch"
    assert not [f for f in p.eigen.rglob("*") if f.is_file()]


def test_zwischenclip_kommt_fertig_an(clip):
    p, c = clip
    ziel, _ = wissen.zwischen(p, (c, 0), (c, 1), .5, lambda *a: None)
    from monk.ff import sonde
    assert ziel.parent == p.wurzel and ziel.name == "Zwischen_01.mp4" and sonde(ziel)["dauer"] == pytest.approx(.5, abs=.05)


def test_foto_abgebrochen(tmp_path, prozesse, monkeypatch):
    from PIL import Image
    o = tmp_path / "Dreh"
    o.mkdir()
    Image.new("RGB", (640, 360), "red").save(o / "a.jpg")
    p, n, echt = Projekt(o), [0], bib.cv2.warpAffine

    def warp(*a, **k):
        n[0] += 1
        if n[0] == 5:
            raise MemoryError
        return echt(*a, **k)
    monkeypatch.setattr(bib.cv2, "warpAffine", warp)
    machen = next(f for n_, f in vars(bib).items() if callable(f) and getattr(f, "__code__", None) and "warpAffine" in f.__code__.co_names)
    with pytest.raises(MemoryError):
        machen(p, o / "a.jpg", 25)
    assert all(x.poll() is not None for x in prozesse), "FFmpeg läuft noch"
    assert not list((p.eigen / "cache" / "fotos").glob("tmp_*"))


# --- 1.6 und 1.7 PDF und Word ---------------------------------------------------------------------
def test_haengendes_pdf(tmp_path, monkeypatch):
    prog = tmp_path / "bin" / "pdftotext"
    prog.parent.mkdir()
    prog.write_text("#!/bin/sh\nexec sleep 20\n")
    prog.chmod(0o755)
    monkeypatch.setenv("PATH", f"{prog.parent}:{os.environ['PATH']}")
    monkeypatch.setattr(drehbuch, "PDF_ZEIT", .5, raising=False)
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    a = time.monotonic()
    with pytest.raises(MonkFehler, match="a.pdf"):
        drehbuch.lies(tmp_path / "a.pdf")
    assert time.monotonic() - a < 10


def _word(ziel, absaetze):
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z, z.open("word/document.xml", "w") as f:
        f.write(b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">')
        for x in absaetze:
            f.write(b"<w:p><w:r><w:t>" + x + b"</w:t></w:r></w:p>")
        f.write(b"</w:document>")
    return ziel


def test_aufgeblaehte_word_datei(tmp_path):
    """Ein Megabyte auf der Platte, hunderte im Speicher"""
    d = _word(tmp_path / "gross.docx", (b"a" * 10 ** 6 for _ in range(60)))
    assert d.stat().st_size < 10 ** 6
    with pytest.raises(MonkFehler, match="gross.docx.*zu groß"):
        drehbuch.lies(d)
    assert drehbuch.lies(_word(tmp_path / "gut.docx", [b"Ein Satz."] * 5000)).count("Satz") == 5000


def test_word_datei_mit_kaputtem_inhalt(tmp_path):
    d = _word(tmp_path / "a.docx", [os.urandom(4000).hex().encode()])
    b = bytearray(d.read_bytes())
    b[200:260] = b"\xff" * 60
    d.write_bytes(b)
    with pytest.raises(MonkFehler, match="a.docx"):
        drehbuch.lies(d)


# --- 1.8 Hochladen ---------------------------------------------------------------------------------
def _hoch(web, name, inhalt):
    s, d = web.json("POST", "/api/hoch", {"p": "A", "name": name, "groesse": len(inhalt), "kennung": "ab12"})
    assert s == 200
    return web("PUT", f"/api/hoch?p=A&id={d['id']}&ab=0", roh=inhalt)


def test_hochladen_legt_nie_eine_leere_datei_an(drin, haupt, monkeypatch):
    """Bricht es genau beim Umbenennen ab, darf unter dem richtigen Namen nichts Leeres stehen"""
    o = haupt / "A"
    o.mkdir()
    gesehen, echt = [], os.open
    monkeypatch.setattr(os, "open", lambda f, *a, **k: (gesehen.append(str(f)), echt(f, *a, **k))[1])
    assert _hoch(drin, "clip.mp4", b"erster")[0] == 200
    assert str(o / "clip.mp4") not in gesehen and (o / "clip.mp4").read_bytes() == b"erster"
    assert _hoch(drin, "clip.mp4", b"zweiter!")[0] == 200
    assert (o / "clip.mp4").read_bytes() == b"erster" and (o / "clip 2.mp4").read_bytes() == b"zweiter!"


def test_hochladen_auf_platten_die_es_nicht_anders_koennen(drin, haupt, monkeypatch):
    o = haupt / "A"
    o.mkdir()
    monkeypatch.setattr(ablage, "_renameat2", lambda *a: 22, raising=False)          # EINVAL
    assert _hoch(drin, "clip.mp4", b"erster")[0] == 200 and _hoch(drin, "clip.mp4", b"zweiter!")[0] == 200
    assert (o / "clip.mp4").read_bytes() == b"erster" and (o / "clip 2.mp4").read_bytes() == b"zweiter!"
    from pathlib import Path
    echt = Path.replace
    monkeypatch.setattr(Path, "replace", lambda s, z: (_ for _ in ()).throw(OSError(5, "kaputt")) if s.suffix == ".teil" else echt(s, z))
    assert _hoch(drin, "neu.mp4", b"dritter")[0] == 500
    assert not (o / "neu.mp4").exists()


# --- 1.9 Gelernte Person beschädigt -----------------------------------------------------------------
@pytest.fixture
def erika(tmp_path):
    o = personen.ordner()
    o.mkdir(parents=True)
    np.savez_compressed(o / "waldemar.npz", stand=personen.STAND, name="Waldemar", art="person", werte=np.eye(3, 128, dtype=np.float32), sorte="", streng=.4)
    (o / "erika_beispiel.npz").write_bytes(b"PK halb")
    return o


def test_beschaedigte_person_wird_genannt(erika, capsys):
    assert list(personen.bekannte()) == ["Waldemar"]
    assert cli.main(["personen"]) == 0
    aus = capsys.readouterr()
    assert "Waldemar" in aus.out and re.search(r"erika beispiel.*neu lernen", aus.out + aus.err, re.I)
    with pytest.raises(MonkFehler, match="(?i)erika beispiel.*monk personen lerne"):
        personen.deute("am Anfang Erika Beispiel")
    assert personen.deute("Waldemar am Fenster") == (["Waldemar"], "am Fenster")
    assert personen.deute("die Erikas im Garten")[0] == []


def test_beschaedigte_person_laesst_sich_vergessen(erika):
    assert personen.vergiss("Erika Beispiel")
    assert not (erika / "erika_beispiel.npz").exists() and personen.deute("Erika Beispiel")[0] == []


def test_aelterer_stand_einer_person_wird_auch_genannt(erika):
    np.savez_compressed(erika / "bello.npz", stand=personen.STAND - 1, name="Bello", art="tier", werte=np.eye(3, 128, dtype=np.float32), sorte="hund", streng=.4)
    with pytest.raises(MonkFehler, match="Bello"):
        personen.deute("ohne Bello")


def test_ordner_wird_auch_gesichert(tmp_path, monkeypatch):
    """Sonst kann nach einem Stromausfall der alte Name fehlen und der neue noch nicht dastehen"""
    gesichert, echt = [], os.fsync
    monkeypatch.setattr(projekt.os, "fsync", lambda f: (gesichert.append(os.readlink(f"/proc/self/fd/{f}")), echt(f))[1])
    schreibe_json(tmp_path / "a.json", {})
    assert str(tmp_path) in gesichert
