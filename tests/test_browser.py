"""Die Handyseite in einem echten Browser: Lässt sie sich bedienen, und kommt an, was man antippt? Ohne Playwright oder ohne Browser werden die Tests übersprungen."""
import json
import os
from contextlib import contextmanager

import pytest
from hilfen import ff

from monk import cli, erlaubnis, material
from monk.projekt import Projekt

pw = pytest.importorskip("playwright.sync_api")
HANDY = {"viewport": {"width": 375, "height": 740}, "has_touch": True, "is_mobile": True, "locale": "de-DE"}


@contextmanager
def _seite(port):
    """Eine Seite auf dem Handy. Am Ende darf kein Skriptfehler dagewesen sein."""
    with pw.sync_playwright() as p:
        ort = p.chromium.executable_path
        ort = ort if os.path.exists(ort) else "/opt/pw-browsers/chromium"
        if not os.path.exists(ort):
            pytest.skip("kein Browser da: playwright install chromium")
        b = p.chromium.launch(executable_path=ort)
        try:
            s, fehler = b.new_context(**HANDY).new_page(), []
            s.set_default_timeout(20000)
            s.on("pageerror", lambda f: fehler.append(str(f)))
            s.goto(f"http://127.0.0.1:{port}/")
            yield s
            assert not fehler
        finally:
            b.close()


def _melde_an(s, web):
    s.get_by_label("Zugangscode vom Rechner").fill(web.app.zugang.code)
    s.get_by_role("button", name="Anmelden", exact=True).click()
    s.get_by_role("heading", name="Projekte", exact=True).wait_for()


def _passt(s):
    """Nichts ragt seitlich hinaus, sonst wackelt die Seite beim Wischen"""
    assert s.evaluate("document.documentElement.scrollWidth <= innerWidth"), s.url


def test_anmelden_und_projekt_anlegen(web):
    with _seite(web.port) as s:
        s.get_by_label("Zugangscode vom Rechner").fill("0000 0000 0000")
        s.get_by_role("button", name="Anmelden", exact=True).click()
        s.locator("#codefehler:not(:empty)").wait_for()
        _melde_an(s, web)
        _passt(s)
        s.get_by_label("Neues Projekt").fill("Küche & 'Bad'")
        s.get_by_role("button", name="Anlegen").click()
        s.get_by_role("button", name="Videos, Fotos, Musik und Texte hochladen").wait_for()
        assert s.locator("#titel").inner_text() == "Küche & 'Bad'" and (web.app.ablage.haupt / "Küche & 'Bad'").is_dir()
        for ort in ("Gespräch", "Schnitt", "Rendern", "Material"):
            s.locator("#tabs").get_by_role("button", name=ort).click()
            s.locator(f"section[aria-label='{ort}']").wait_for()
            _passt(s)


def test_schnitt_ansehen_und_untertitel_verbessern(web, monkeypatch):
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:9")            # ein KI-Server ist eingetragen, antwortet aber nie
    o = web.app.ablage.haupt / "Werkstatt"
    o.mkdir()
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=8", "-f", "lavfi", "-i", "sine=300:d=8", "-c:v", "libx264", "-g", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", o / "rede.mp4")
    p = Projekt(o)
    p.pfad("gesprochen.json").write_text(json.dumps({material._schluessel(o / "rede.mp4"): {
        "datei": "rede.mp4", "stellen": [{"von": 0.0, "bis": 8.0, "text": " ".join(["Mong schneidet Videos."] * 6)}]}}))
    assert not cli.main(["mach", str(o), "4 Sekunden, Originalton, mit Untertiteln", "--vorschau", "--ohne-bildmodell"])
    with _seite(web.port) as s:
        _melde_an(s, web)
        s.locator("#projektliste").get_by_role("button").filter(has_text="Werkstatt").click()
        s.get_by_role("heading", name="Fassung 1").wait_for()
        _passt(s)
        s.get_by_text("Untertitel verbessern").click()
        feld = s.get_by_label("Untertitel 1", exact=True)
        knopf = s.get_by_role("button", name="Übernehmen")
        assert "Mong" in feld.input_value() and knopf.is_disabled()
        feld.fill(feld.input_value().replace("Mong", "monk"))
        _passt(s)
        knopf.click()
        s.get_by_role("heading", name="Fassung 2").wait_for(timeout=120000)
        assert "monk" in s.get_by_label("Untertitel 1", exact=True).input_value()
        assert p.plan_laden()["auftrag"]["wortlaut"][0]["neu"].startswith("monk")
        s.locator("#tabs").get_by_role("button", name="Rendern").click()
        s.get_by_role("group", name="Welches Format?").wait_for()
        _passt(s)
        s.locator("#tabs").get_by_role("button", name="Material").click()
        knopf = s.get_by_role("button", name="Für dieses Projekt erlauben")
        s.once("dialog", lambda d: d.dismiss())
        knopf.click()
        assert not erlaubnis.erlaubt(o)         # ohne Ja geht nichts hinaus
        s.once("dialog", lambda d: d.accept())
        knopf.click()
        s.get_by_role("button", name="Nicht mehr erlauben").wait_for()
        assert erlaubnis.erlaubt(o)
