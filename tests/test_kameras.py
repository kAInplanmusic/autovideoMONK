"""Mehrere Kameras über den Ton gleichsetzen und umschneiden."""
import numpy as np
import pytest
from hilfen import ff, laute, plan_von, ton_von, verschoben, video_mit_ton

from monk import cli, kameras


def gespraech(dauer, seed=5):
    r, t, w = np.random.default_rng(seed), .5, []
    while t < dauer - 1:
        d = r.uniform(.12, .45)
        w.append([t, t + d, "x"])
        t += d + (r.uniform(.5, .9) if r.random() < .15 else r.uniform(.03, .12))
    return laute(w, dauer, seed=seed)


def kamera(x, von, bis, rauschen, seed):
    h = np.zeros(3000)
    h[0], h[700], h[1900] = 1, .4, .25
    y = np.convolve(x, h)[int(von * 16000):int(bis * 16000)] * .4
    return (y + np.random.default_rng(seed).normal(0, rauschen, len(y))).astype(np.float32)


def test_versatz_genau_trotz_hall_und_rauschen():
    x = gespraech(40)
    for von in (3.37, 11.0):
        o, _, sicher = kameras.versatz(x, kamera(x, von, von + 20, .01, 2))
        assert abs(o - von) < .004 and sicher > kameras.SICHER
    o, _, sicher = kameras.versatz(x, np.concatenate([np.random.default_rng(1).normal(0, .002, int(5.81 * 16000)), kamera(x, 0, 30, .002, 3)]).astype(np.float32))
    assert abs(o + 5.81) < .004 and sicher > kameras.SICHER


def test_fremder_ton_passt_nicht():
    assert kameras.versatz(gespraech(30), gespraech(30, 77))[2] < kameras.SICHER
    assert kameras.versatz(gespraech(30), np.random.default_rng(4).normal(0, .1, 30 * 16000).astype(np.float32))[2] < kameras.SICHER


def test_uhr_laeuft_anders():
    x = gespraech(400)
    t = np.arange(int(370 * 16000)) / 16000
    lage = kameras.versatz(x, np.interp(10 + t * (1 + 50e-6), np.arange(len(x)) / 16000, x).astype(np.float32))
    for stelle in (30, 200, 370):
        assert abs(stelle - kameras.beginn(lage[:2], stelle) - (stelle - 10) / (1 + 50e-6)) < .003


@pytest.fixture
def dreh(tmp_path):
    o = tmp_path / "Zwei Kameras"
    o.mkdir()
    x = gespraech(26)
    x.astype(np.float32).tofile(o / "r.raw")
    ff("-f", "f32le", "-ar", 16000, "-ac", 1, "-i", o / "r.raw", o / "rekorder.wav")
    (o / "r.raw").unlink()
    video_mit_ton(o / "nah.mp4", kamera(x, 2.4, 26, .004, 1))
    video_mit_ton(o / "weit.mp4", np.concatenate([np.zeros(int(1.6 * 16000)), kamera(x, 0, 24, .006, 2)]).astype(np.float32), bild="smptebars")
    video_mit_ton(o / "fremd.mp4", gespraech(20, 99), bild="rgbtestsrc")
    return o, x


def test_kameras_von_anfang_bis_ende(dreh, capsys):
    o, x = dreh
    assert cli.main(["kameras", str(o), "--vorschau"]) == 0
    p = plan_von(o)
    assert set(p["kameras"]) == {"nah.mp4", "weit.mp4"} and any("fremd.mp4" in h for h in p["hinweise"])
    assert {s["quelle"] for s in p["plaetze"]} == {"nah.mp4", "weit.mp4"}
    soll = {"nah.mp4": 2.4, "weit.mp4": -1.6}
    for s in p["plaetze"]:                          # jedes Bild gehört zu dem Augenblick, den man gerade hört
        t = p["musik"]["ab_s"] + s["von"] / p["fps"]
        assert abs(s["ab_s"] - (t - soll[s["quelle"]])) < .021, s
    fertig = next((o / "autovideomonk" / "fertig").glob("*.mp4"))
    y = ton_von(fertig)
    assert abs(verschoben(x, y) / 16000 + p["musik"]["ab_s"]) < .003           # der Ton des Rekorders, nicht verrutscht
    vorher = [s["quelle"] for s in p["plaetze"]]
    assert cli.main(["aendere", str(o), "Szene 2 austauschen", "--vorschau"]) == 0
    neu = plan_von(o)
    assert neu["plaetze"][1]["quelle"] != vorher[1] and neu["bilder"] == p["bilder"]
    s = neu["plaetze"][1]
    assert abs(s["ab_s"] - (neu["musik"]["ab_s"] + s["von"] / neu["fps"] - soll[s["quelle"]])) < .021
    capsys.readouterr()
    assert cli.main(["aendere", str(o), "20 Sekunden lang", "--vorschau"]) == 2
