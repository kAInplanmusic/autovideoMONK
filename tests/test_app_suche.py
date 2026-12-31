"""Materialsuche auf der Handyseite und "Hier einsetzen"."""
import json
import shutil

import numpy as np
import pytest
from hilfen import plan_von

from monk import app as ap, cli, material, sehen
from monk.gespraech import Direkt, Gespraech
from monk.projekt import Projekt, schreibe_json


@pytest.fixture
def farben(drin, ordner):
    ordner.rename(drin.app.ablage.haupt / "Farben")
    return drin.app.ablage.haupt / "Farben"


def sichte(o, augen=None):
    material.einlesen(Projekt(o), augen, lambda *a: None)


def suche(web, text, p="Farben"):
    return web.json("POST", "/api/suche", {"p": p, "text": text})


def test_ohne_sichtung_sagt_sie_es_und_sichtet_nicht(drin, farben, monkeypatch):
    monkeypatch.setattr(material, "einlesen", lambda *a, **k: pytest.fail("darf nicht sichten"))
    s, d = suche(drin, "rot")
    assert s == 200 and d["stand"] == "fehlt" and "noch nicht angeschaut" in d["text"] and not (farben / "autovideomonk" / "cache").exists()
    monkeypatch.setattr(drin.app.faden("Farben"), "laeuft", lambda: True)
    assert suche(drin, "rot")[1]["stand"] == "laeuft"


def test_treffer_mit_bild_und_ehrlichen_hinweisen(drin, farben):
    sichte(farben)
    shutil.copy(farben / "Clips" / "rot 0.mp4", farben / "neu.mp4")         # kommt nach der Sichtung dazu
    with open(farben / "neu.mp4", "ab") as f:
        f.write(b"\0" * 8)
    s, d = suche(drin, "rot")
    t = d["treffer"][0]
    assert s == 200 and d["stand"] == "fertig" and t["datei"] == "Clips/rot 0.mp4" and "rot" in t["was"] and t["ab"] >= 0 and not d["unsicher"]
    assert any("1 von 5 Videos" in x for x in d["hinweise"]) and all(str(farben) not in x for x in d["hinweise"])
    assert not any(x["datei"] == "neu.mp4" for x in d["treffer"])
    d = suche(drin, "Elefant")[1]
    assert d["unsicher"] and any("Bildverständnis" in x for x in d["hinweise"])
    s, k, b = drin("GET", "/bild?p=Farben&d=Clips%2Frot+0.mp4&t=6.50")
    assert s == 200 and k["Content-Type"] == "image/jpeg" and b[:2] == b"\xff\xd8"
    assert drin("GET", "/bild?p=Farben&d=Clips%2Frot+0.mp4&t=999999")[0] == 200            # hinter dem Ende: letztes Bild
    for t in ("-1", "nan", "1;x", "1" * 20):
        assert drin("GET", f"/bild?p=Farben&d=Clips%2Frot+0.mp4&t={t}")[0] == 404, t


def test_bildmodell_erst_bei_der_suche_und_nur_einmal(drin, farben, monkeypatch):
    gebaut = []

    class Augen:
        def __init__(self):
            gebaut.append(1)
            self._merk = {}

        vorhanden = staticmethod(lambda: True)
        bilder = lambda self, x: np.tile(np.float32([1, 0]), (len(x), 1))
        texte = lambda self, x: np.tile(np.float32([1, 0]), (len(x), 1))
    sichte(farben, Augen())
    gebaut.clear()
    monkeypatch.delenv("MONK_OHNE_BILDMODELL")
    monkeypatch.setattr(sehen, "Augen", Augen)
    drin.app.sucher.ohne = False
    gelesen, echt = [], material.einlesen
    monkeypatch.setattr(material, "einlesen", lambda *a, **k: gelesen.append(1) or echt(*a, **k))
    assert not gebaut
    for text in ("Auto", "Haus", "rot"):
        assert suche(drin, text)[1]["stand"] == "fertig"
    assert len(gebaut) == 1 and len(gelesen) == 1


def test_suche_ist_geschuetzt(web, farben):
    keks, web.keks = web.keks, None
    assert suche(web, "rot")[0] == 401
    web.keks = keks
    assert web("POST", "/api/suche", {"p": "Farben", "text": "rot"}, Origin="http://boese.example")[0] == 403
    assert suche(web, "x" * 201)[0] == 400 and suche(web, "  ")[0] == 400 and suche(web, "rot", "../x")[0] == 404 and suche(web, "rot", None)[0] == 404


def _plan(o):
    schreibe_json(Projekt(o).pfad("plaene", "plan_v001.json"), {"version": 1, "fps": 25, "bilder": 100, "format": "16:9", "auftrag": {}, "musik": {},
                  "plaetze": [{"nr": n, "von": n * 50 - 50, "bis": n * 50, "quelle": "a.mp4", "ab_s": 0} for n in (1, 2)]})


def test_einsetzen_prueft_alles_und_reicht_weiter(drin, farben, monkeypatch):
    _plan(farben)
    (farben / "lied2.mp3").write_bytes(b"x")
    getan = []
    faden = type("F", (), {"tue": lambda self, *a: getan.append(a)})()
    monkeypatch.setattr(drin.app, "starte", lambda *a, **k: faden)
    tu = lambda **d: drin("POST", "/api/tu", {"p": "Farben", "was": "setze", "fassung": 1, "nr": 2, "datei": "Clips/rot 0.mp4", "ab": 6.5, **d})[0]
    for datei in ("../x.mp4", "/etc/passwd", "lied2.mp3", "autovideomonk/fertig/a.mp4", "Clips/fehlt.mp4", "a\n.mp4", 5, "x" * 2000):
        assert tu(datei=datei) == 404, datei
    assert tu(nr=9) == 404 and tu(nr="x") == 404 and tu(fassung=7) == 409
    for ab in (-1, "3", None, True, 1e9, float("nan")):
        assert tu(ab=ab) == 400, ab
    assert not getan and tu() == 200
    assert getan == [({"tu": "setze", "version": 1, "nr": 2, "datei": "Clips/rot 0.mp4", "ab": 6.5}, "Szene 2: rot 0.mp4 ab 0:06 einsetzen")]


def test_einsetzen_ruft_aendern_mit_setze(ordner, monkeypatch):
    """Der Schalter --setze entsteht in cli.py, hier steht ein Ersatz für den Befehl."""
    assert cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"]) == 0
    gerufen = []

    def ersatz(a):
        gerufen.append((a.version, a.vorschau, a.setze, a.wunsch))
        schreibe_json(Projekt(a.ordner).pfad("plaene", "plan_v002.json"), {**plan_von(ordner), "version": 2})
        return 0
    monkeypatch.setattr(cli, "aendere", ersatz)
    schritte = [Direkt("setze", version=1, nr=2, datei="Clips/rot 0.mp4", ab=6.5), "ende"]

    def ein(_):
        x = schritte.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    Gespraech(str(ordner), ein=ein, aus=lambda t="": None, knoepfe=True, weiter=True).starte()
    assert gerufen == [(1, True, [["2", "Clips/rot 0.mp4@6.50"]], [])]
    assert json.loads((ordner / "autovideomonk" / "gespraech.json").read_text())["fassung"] == 2


def test_szenenknoepfe():
    t = (ap.Path(ap.__file__).parent / "app.html").read_text(encoding="utf-8")
    taten = t[t.index('<div class="taten">'):t.index('<div id="suchort"')]
    assert [x for x in ("Anderes Bild<", "Anderes Bild suchen", "Raus", "Länger", "Kürzer", "Zeitlupe", "Behalten") if x not in taten] == []
    assert "innerHTML" not in t and " onclick=" not in t and "holen beide eine andere Stelle" not in t
    for satz in ("`${n} raus`", "`${n} austauschen`", "`${n} länger`", "`${n} kürzer`"):
        assert satz in t, satz
