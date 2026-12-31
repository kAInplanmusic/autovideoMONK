"""Gilt für alle Tests."""
import os
import subprocess
import threading
from pathlib import Path

import pytest
from hilfen import FARBEN, Browser, ff, klick


def pytest_addoption(parser):
    parser.addoption("--schnell", action="store_true", help="nur Tests ohne FFmpeg, für zwischendurch. Vor main zählt nur der volle Lauf")


def pytest_configure(config):
    """Mit --schnell wird ein Test übersprungen, sobald er FFmpeg oder ein zweites monk starten will. So muss niemand eine Liste pflegen."""
    if not config.getoption("--schnell"):
        return
    echt = subprocess.Popen

    class Popen(echt):
        def __init__(self, args, *a, **k):
            erstes = Path(os.fspath(args if isinstance(args, (str, os.PathLike)) else args[0])).name
            if "PYTEST_CURRENT_TEST" in os.environ and (erstes in ("ffmpeg", "ffprobe") or erstes.startswith("python")):
                config.brauchte_ffmpeg = True
                pytest.skip("braucht FFmpeg")
            super().__init__(args, *a, **k)
    subprocess.Popen = Popen


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """Mit --schnell: Wollte die Handyseite in ihrem eigenen Faden FFmpeg starten, kommt das Überspringen hier nicht an, nur ein Fehler."""
    item.config.brauchte_ffmpeg = False
    try:
        return (yield)
    except Exception:
        if item.config.brauchte_ffmpeg:
            pytest.skip("braucht FFmpeg")
        raise


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    """Einstellungen, die ein Test setzt, dürfen den nächsten nicht treffen. monk merkt sich gelesene Einstellungen im laufenden Programm."""
    vorher = dict(os.environ)
    try:
        return (yield)
    finally:
        for k in set(os.environ) - set(vorher) - {"PYTEST_CURRENT_TEST"}:
            del os.environ[k]
        os.environ.update(vorher)


@pytest.fixture(autouse=True)
def sauber(monkeypatch, tmp_path):
    monkeypatch.setenv("MONK_OHNE_BILDMODELL", "1")
    monkeypatch.setenv("MONK_REGEL", str(tmp_path / "regel" / "regel.json"))
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "gibtsnicht.env"))
    monkeypatch.setenv("MONK_GEDAECHTNIS", str(tmp_path / "regel" / "gedaechtnis.json"))
    monkeypatch.setenv("MONK_PERSONEN", str(tmp_path / "regel" / "personen"))
    monkeypatch.delenv("MONK_LLM_URL", raising=False)


@pytest.fixture
def ordner(tmp_path):
    o = tmp_path / "Mein Dreh ä'ö"          # Leerzeichen, Umlaute, Apostroph
    (o / "Clips").mkdir(parents=True)
    for i, (n, f) in enumerate(FARBEN.items()):
        fps = [25, 30, "30000/1001", 60][i]
        ff("-f", "lavfi", "-i", f"color={f}:s=320x180:r={fps}:d=14,noise=alls=12:allf=t", "-c:v", "libx264", "-preset", "ultrafast", o / "Clips" / f"{n} {i}.mp4")
    klick(o / "lied.wav")
    return o


@pytest.fixture
def haupt(tmp_path, monkeypatch):
    for k in ("MONK_APP_CODE", "MONK_APP_GEHEIM"):
        monkeypatch.setenv(k, "")           # merkt sich monkeypatch, damit der Test nichts zurücklässt
        monkeypatch.delenv(k)
    h = tmp_path / "projekte"
    h.mkdir()
    return h


@pytest.fixture
def web(haupt):
    from monk import app as ap
    a = ap.App(haupt, ap.Zugang(), ohne_modell=True)
    s = ap.server(a, "127.0.0.1", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    b = Browser(s.server_address[1])
    b.app = a
    yield b
    s.shutdown()
    a.ende()
    s.server_close()


@pytest.fixture
def drin(web):
    assert web.anmelden(web.app.zugang.code)[0] == 200
    return web
