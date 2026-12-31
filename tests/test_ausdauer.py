"""Lange Läufe: monk sagt immer, woran es arbeitet, hängt nie still und lässt sich fortsetzen."""
import hashlib
import re
import sys
import time

import numpy as np
import pytest
from hilfen import ff

from monk import MonkFehler, bau, material, sehen
from monk.projekt import Projekt


# --- Lebenszeichen ----------------------------------------------------------------------------------
def test_lange_stille_wird_gemeldet():
    zeilen = []
    bau.sag_an(lambda *a: zeilen.append(" ".join(a)))
    try:
        with bau.lebenszeichen(.2):
            time.sleep(.5)
            assert not zeilen                   # vor der ersten Meldung könnte gerade eine Frage offen sein
            bau.melde("Rendere 13 Szenen ...")
            time.sleep(1.2)
            n = len(zeilen)
        time.sleep(.5)
    finally:
        bau.sag_an(bau._ausgeben)
    assert zeilen[0] == "Rendere 13 Szenen ..." and "noch dabei" in zeilen[1] and "Rendere 13 Szenen" in zeilen[1]
    assert 2 <= n <= 4 and len(zeilen) == n     # wird seltener und hört am Ende auf


def test_langer_film_zeigt_den_fortschritt(tmp_path, monkeypatch):
    ff("-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=150", "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", tmp_path / "lang.mp4")
    echt = material.Restzeit

    class Schnell(echt):
        def stand(self, fertig, was):
            self.naechste, self.start = 0, min(self.start, self.uhr() - 4)
            super().stand(fertig, was)
    monkeypatch.setattr(material, "Restzeit", Schnell)
    monkeypatch.setattr(material, "wait", lambda f, _: __import__("concurrent.futures").futures.wait(f, .05))
    zeilen = []
    material.einlesen(Projekt(tmp_path), None, zeilen.append)
    prozent = [int(m[1]) for z in zeilen if (m := re.search(r"lang.mp4 zu (\d+) % angesehen, noch etwa", z))]
    assert "zusammen 2 Minuten" in zeilen[0] and prozent and prozent == sorted(prozent) and prozent[-1] <= 100


# --- Viel Material ----------------------------------------------------------------------------------
def test_viel_material_wird_weiter_abgetastet(monkeypatch):
    film = lambda n, d: [(f"{i}", {"dauer": float(d)}) for i in range(n)]
    blicke = lambda infos: sum(i["dauer"] / x for (_, i), x in zip(infos, material._schrittweiten(infos).values()))
    assert set(material._schrittweiten(film(20, 60)).values()) == {1.0} and set(material._schrittweiten(film(20, 5)).values()) == {.5}
    assert set(material._schrittweiten(film(31, 60)).values()) == {2.0}         # wie bisher ab einer halben Stunde
    for infos in (film(4, 1800), film(1, 7200), film(100, 90)):
        assert blicke(infos) <= material.PUNKTE
    kurz = material._schrittweiten(film(2000, 5))
    assert set(kurz.values()) == {1.0}          # auch kurze Clips werden mehr als einmal angesehen
    assert set(material._schrittweiten(film(1, 90000)).values()) == {6.0}
    monkeypatch.setenv("MONK_GRUENDLICH", "1")
    assert set(material._schrittweiten(film(1, 90000)).values()) == {2.0}


@pytest.mark.parametrize("abstand", [30, 240])
def test_grosser_abstand_findet_dieselben_schnitte(tmp_path, abstand):
    teile = "".join(f"color={f}:s=640x360:r=30:d={d},noise=alls=10:allf=t[{f}];" for f, d in (("red", 7.3), ("blue", 5.5), ("green", 9.2), ("yellow", 8)))
    ff("-filter_complex", teile + "[red][blue][green][yellow]concat=n=4[v]", "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", "-g", abstand, "-sc_threshold", "0", tmp_path / "a.mp4")
    i = material.sonde(tmp_path / "a.mp4")
    d = material._sichte(tmp_path / "a.mp4", i, 6.0)
    assert len(d["t"]) <= 8 and [round(a, 1) for a, _ in d["szenen"]] == [0, 7.3, 12.8, 22.0]


def test_viel_zu_grobe_sichtung_gilt_nicht_fuer_wenig_material(ordner):
    p = Projekt(ordner)
    q = p.videos()[0]
    f, x = material._ablage(p, q, 6.0)
    assert x == 6.0
    f.write_bytes(b"x")
    assert material._ablage(p, q, 4.0) == (f, 6.0) and material._ablage(p, q, 1.0)[1] == 1.0


def test_abbruch_im_bildmodell_behaelt_die_bilder(tmp_path):
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=220", "-c:v", "libx264", "-preset", "ultrafast", "-g", "10", tmp_path / "lang.mp4")

    class Augen:
        kaputt = True

        def bilder(self, b):
            if self.kaputt:
                raise KeyboardInterrupt
            return np.ones((len(b), 768), np.float32)
    a, p = Augen(), Projekt(tmp_path)
    with pytest.raises(KeyboardInterrupt):
        material.einlesen(p, a, lambda *_: None)
    a.kaputt, vorher = False, material._sichte
    material._sichte = lambda *_: pytest.fail("noch einmal entpackt")
    try:
        assert material.einlesen(p, a, lambda *_: None)[0][0].vek.shape[1] == 768
    finally:
        material._sichte = vorher


# --- Bildmodell laden -------------------------------------------------------------------------------
@pytest.fixture
def lader(tmp_path, monkeypatch):
    monkeypatch.setenv("MONK_MODELL", str(tmp_path / "modell"))
    monkeypatch.delenv("MONK_OHNE_BILDMODELL", raising=False)
    monkeypatch.setattr(sehen, "SUMMEN", dict.fromkeys(sehen.SUMMEN, hashlib.sha256(b"x" * 1000).hexdigest()))         # passend zu FERTIG
    return lambda text: monkeypatch.setattr(sehen, "LADER", "import sys, time, pathlib\nort = pathlib.Path(sys.argv[3])\n" + text)


FERTIG = "for f in sys.argv[4:]:\n    (ort / f).parent.mkdir(parents=True, exist_ok=True); (ort / f).write_bytes(b'x' * 1000)\n"


def test_haengender_download_wird_beendet(lader, monkeypatch):
    monkeypatch.setattr(sehen, "STILLSTAND", 1.5)
    lader("(ort / 'teil').write_bytes(b'x' * 100)\ntime.sleep(600)")
    zeilen, t = [], time.monotonic()
    assert bau.bildmodell(False, zeilen.append) is None and time.monotonic() - t < 20
    assert "steht still" in zeilen[-1] and "ohne Bildverständnis weiter" in zeilen[-1]


def test_download_zeigt_stand_und_setzt_fort(lader, monkeypatch):
    monkeypatch.setattr(sehen, "GROESSE", 40e6)
    lader("for i in range(10):\n    open(ort / 'teil', 'ab').write(b'x' * 3000000); time.sleep(.7)\nsys.exit('weg')")
    zeilen = []
    with pytest.raises(MonkFehler, match="im Internet"):
        sehen.Augen.laden(zeilen.append)
    assert not sehen.Augen.vorhanden() and any(re.search(r"Bildmodell: \d+ von 750 MB, noch etwa", z) for z in zeilen)
    lader(FERTIG)
    zeilen.clear()
    sehen.Augen.laden(zeilen.append)
    assert "weiter" in zeilen[0] and "30 von 750 MB" in zeilen[0] and sehen.Augen.vorhanden() and not (sehen.Augen.ordner() / "laden").exists()


def test_download_ohne_internet_und_ohne_platz(lader, monkeypatch):
    lader("sys.exit('ConnectionError: https://geheim')")
    zeilen = []
    assert bau.bildmodell(False, zeilen.append) is None
    assert "im Internet?" in zeilen[-1] and "geheim" not in "".join(zeilen)
    monkeypatch.setattr(sehen, "GROESSE", 1e18)
    with pytest.raises(MonkFehler, match="zu wenig Platz"):
        sehen.Augen.laden(zeilen.append)


def test_lader_ist_gueltiges_python():
    compile(sehen.LADER, "lader", "exec")
    assert sys.executable
