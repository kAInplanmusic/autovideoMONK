"""Zweiter Blick auf den Schnitt: Gleichschritt, Sprünge, Wiederholungen. Gute Schnitte bleiben ohne Hinweis."""
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from hilfen import ff

from monk import kritik, plan as pl


def clip(name, dauer=60, szenen=None):
    t = np.arange(0, dauer, .5)
    return SimpleNamespace(name=name, info={"fps": 25, "dauer": dauer}, t=t, vek=None, farbe=np.full((len(t), 3), .5), szenen=szenen or [[0, dauer]])


def plan(stuecke, **mehr):
    pl, pos = [], 0
    for i, (q, ab, s, *stufe) in enumerate(stuecke):
        n = round(s * 25)
        pl.append({"nr": i + 1, "von": pos, "bis": pos + n, "quelle": q, "ab_s": ab, "stufe": stufe[0] if stufe else "mittel", "uebergang": "schnitt", "effekt": None})
        pos += n
    return {"fps": 25, "plaetze": pl, "musik": {"datei": None}, "auftrag": {}, **mehr}


def test_gleichschritt():
    c = [clip(f"{i}.mp4") for i in range(12)]
    p = plan([(f"{i}.mp4", 1, 2) for i in range(12)])
    assert "Szene 1 bis 12" in kritik.hinweise(p, c)[0]
    p["musik"] = {"datei": "a.mp3", "takt_sicher": True}
    assert kritik.hinweise(p, c) == []                       # auf den Schlag geschnitten: gewollt
    for s in p["plaetze"][6:]:
        s["stufe"] = "laut"
    assert kritik.hinweise(p, c)                             # die Musik wird lauter, der Schnitt geht nicht mit
    assert kritik.hinweise(plan([(f"{i}.mp4", 1, 1.2 + i % 3) for i in range(12)]), c) == []


def test_sprung():
    c = [clip("a.mp4"), clip("b.mp4")]
    assert "Szene 1 und 2" in kritik.hinweise(plan([("a.mp4", 1, 2), ("a.mp4", 6, 3), ("b.mp4", 1, 1)]), c)[0]
    assert kritik.hinweise(plan([("a.mp4", 1, 2), ("a.mp4", 3, 3)]), c) == []            # läuft nahtlos weiter
    assert kritik.hinweise(plan([("a.mp4", 1, 2), ("b.mp4", 3, 3), ("a.mp4", 6, 1)]), c) == []
    c[0].farbe[12:] = .9
    assert kritik.hinweise(plan([("a.mp4", 1, 2), ("a.mp4", 7, 3)]), c) == []            # sieht ganz anders aus
    c[0].farbe[:] = .5
    c[0].szenen = [[0, 5], [5, 60]]
    assert kritik.hinweise(plan([("a.mp4", 1, 2), ("a.mp4", 6, 3)]), c) == []            # dazwischen wechselt die Einstellung


def test_wiederholung():
    c = [clip("a.mp4"), clip("b.mp4")]
    assert "Szene 1 und 3" in kritik.hinweise(plan([("a.mp4", 1, 2), ("b.mp4", 1, 3), ("a.mp4", 1.5, 2)]), c)[0]
    assert kritik.hinweise(plan([("a.mp4", 1, 2), ("b.mp4", 1, 3), ("a.mp4", 4, 2)]), c) == []


def test_mehrere_kameras_und_sprechvideo():
    c = [clip("a.mp4")]
    p = plan([("a.mp4", 1, 2), ("a.mp4", 4, 3)], auftrag={"bauart": "kameras"})
    assert kritik.hinweise(p, c) == []
    p["auftrag"] = {"bauart": "rede"}
    assert "--naeher" in kritik.hinweise(p, c)[0]
    p["plaetze"][1]["nah"] = 1.12
    assert kritik.hinweise(p, c) == []


# --- Übergänge: Bewegung und Farbe -----------------------------------------------------
def _farbclip(name, farbe, vek):
    c = clip(name)
    c.farbe, c.vek = np.tile(np.array(farbe, float), (len(c.t), 1)), np.tile(np.array(vek, float), (len(c.t), 1))
    return c


def test_gleiches_motiv_andere_farben():
    warm, kalt, dunkel, fremd = _farbclip("a", (150, 120, 90), (1, 0)), _farbclip("b", (100, 120, 150), (1, .1)), _farbclip("c", (75, 60, 45), (1, 0)), _farbclip("d", (40, 60, 200), (0, 1))
    p = plan([("a", 1, 2), ("b", 1, 2), ("d", 1, 2), ("a", 9, 2), ("c", 1, 2)])
    assert kritik.farbsprung(p, [warm, kalt, dunkel, fremd]) == [(1, 2), (4, 5)]
    t = " ".join(kritik.hinweise(p, [warm, kalt, dunkel, fremd]))
    assert "Szene 1 und 2; Szene 4 und 5" in t and "Farben angleichen" in t
    assert not kritik.farbsprung({**p, "auftrag": {"farbangleich": True}}, [warm, kalt, dunkel, fremd])
    for c in (warm, kalt, dunkel, fremd):
        c.vek = None                    # ohne Bildmodell weiß monk nicht, ob es dasselbe Motiv ist
    assert not kritik.farbsprung(p, [warm, kalt, dunkel, fremd])


@pytest.fixture(scope="module")
def fahrten(tmp_path_factory):
    """Je zwei Sekunden: Schwenk nach rechts, nach links, noch einmal nach links, fest, heran, weg"""
    o = tmp_path_factory.mktemp("fahrten")
    r = np.random.default_rng(3)
    gross = cv2.GaussianBlur(cv2.resize(r.integers(0, 255, (90, 200, 3), np.uint8), (1600, 720), interpolation=cv2.INTER_NEAREST), (0, 0), 2)

    def bild(x, zoom=1.0):
        b, h = int(640 / zoom), int(360 / zoom)
        x0, y0 = int(x + 320 - b / 2), int(180 + 180 - h / 2)
        return cv2.resize(gross[y0:y0 + h, x0:x0 + b], (640, 360), interpolation=cv2.INTER_AREA)
    n = 50
    filme = [[bild(100 + 4 * i) for i in range(n)], [bild(700 - 4 * i) for i in range(n)], [bild(600 - 4 * i) for i in range(n)], [bild(300)] * n,
             [bild(300, 1 + .008 * i) for i in range(n)], [bild(350, 1.4 - .008 * i) for i in range(n)]]
    roh = o / "x.raw"
    roh.write_bytes(b"".join(b.tobytes() for f in filme for b in f))
    ff("-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "640x360", "-r", 25, "-i", roh, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", o / "x.mp4")
    return o / "x.mp4"


def test_kamera_laeuft_gegeneinander(fahrten):
    p = plan([(f"{i}", 0, 2) for i in range(6)])
    assert [(a, b) for a, b, _ in kritik.gegenlaeufig(p, fahrten)] == [(1, 2), (5, 6)]
    t = " ".join(kritik.hinweise(p, [], fahrten))
    assert "erst nach rechts und dann nach links, von Szene 1 zu 2" in t and "heran und dann weg, von Szene 5 zu 6" in t
    p["plaetze"][1]["uebergang"] = "blende"         # eine Blende dazwischen nimmt dem Wechsel den Ruck
    assert [(a, b) for a, b, _ in kritik.gegenlaeufig(p, fahrten)] == [(5, 6)]


def test_auswahl_vermeidet_lichtspruenge():
    def c(name, hell):
        n = 40
        return SimpleNamespace(name=name, info={"fps": 25, "dauer": 20.0, "ton": False, "foto": False}, szenen=[(0.0, 20.0)], t=np.arange(0, 20, .5), schaerfe=np.full(n, 300.), bewegung=np.ones(n),
                               wackeln=np.zeros(n), kontrast=np.full(n, 50.), hell=np.full(n, float(hell)), farbe=np.full((n, 3), float(hell)), vek=None, worte=(), gesprochen=(), merkmale=None)
    aw = pl.Auswahl([c("dunkel", 30), c("hell", 200), c("auch_dunkel", 40)])
    aw.belegt = [(0, 5.0, 7.0)]
    assert aw.waehle(2, neben=[(0, 5.0)], nachbarn=[0])[0] == 2
