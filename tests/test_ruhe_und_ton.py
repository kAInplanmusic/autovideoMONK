"""Wackeln beruhigen und Rauschen mindern, ohne dass Bild und Ton auseinanderlaufen."""
import re

import numpy as np
import pytest
from hilfen import ff, laute, plan_von, ton_von, verschoben, video_mit_ton

from monk import auftrag, cli, rendern
from monk.bau import deute_aenderung
from monk.material import einlesen
from monk.projekt import Projekt


@pytest.mark.parametrize("satz,stabil,rein", [
    ("30 Sekunden, stabilisiert", True, None), ("Hochzeit, 40 Sekunden, ohne Wackler", True, None), ("Reel, bitte Wackeln entfernen", True, None),
    ("beruhige das Bild", True, None), ("20 Sekunden, Originalton entrauschen", None, True), ("eine Minute, ohne Rauschen im Ton", None, True), ("30 Sekunden ruhig geschnitten", None, None),
])
def test_erster_auftrag(satz, stabil, rein):
    a = auftrag.regeln(satz)
    assert (a["stabil"] or None, a["ton_rein"] or None) == (stabil, rein), a
    assert not a["meiden"]


def werte(f):
    """Wie stark das Bild von Bild zu Bild zittert, in Bildpunkten bei 320 Breite"""
    import subprocess
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-vf", "scale=320:180,format=gray,setpts=N/(25*TB)", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    b = np.frombuffer(r, np.uint8).reshape(-1, 180, 320).astype(np.float32)
    import cv2
    d = np.array([cv2.phaseCorrelate(x, y)[0] for x, y in zip(b, b[1:])])
    return len(b), float(np.sqrt((np.diff(d, axis=0) ** 2).sum(1).mean()))


@pytest.fixture
def wackel(tmp_path):
    import cv2
    r = np.random.default_rng(3)
    gross = cv2.GaussianBlur(r.integers(0, 255, (700, 1200, 3)).astype(np.uint8), (0, 0), 5)
    gross = ((gross.astype(np.float32) - 127) * 5 + 127).clip(0, 255).astype(np.uint8)
    roh = tmp_path / "w.raw"
    with open(roh, "wb") as f:
        for i in range(100):
            x, y = 200 + i + r.normal(0, 3), 150 + r.normal(0, 3)
            f.write(cv2.warpAffine(gross, np.float32([[1, 0, -x], [0, 1, -y]]), (640, 360)).tobytes())
    o = tmp_path / "Wackel"
    o.mkdir()
    ff("-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "640x360", "-r", 25, "-i", roh, "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p", o / "hand.mp4")
    return o


@pytest.mark.parametrize("uebergang", ["schnitt", "weich"])
def test_beruhigen_wirkt_und_haelt_die_bildzahl(wackel, uebergang):
    p = Projekt(wackel)
    idx = {c.name: c for c in einlesen(p, None, lambda *a: 0)[0]}
    pl = {"auftrag": {"stabil": False}, "fps": 25, "plaetze": [{"nr": 1, "von": 0, "bis": 40, "quelle": "hand.mp4", "ab_s": 0.0, "uebergang": "schnitt"},
                                                             {"nr": 2, "von": 40, "bis": 80, "quelle": "hand.mp4", "ab_s": 1.8, "uebergang": uebergang}]}
    roh = werte(rendern._szene(p, idx, pl, 1, 640, 360, False))
    pl["plaetze"][1]["stabil"] = True
    ruhig = werte(rendern._szene(p, idx, pl, 1, 640, 360, False))
    assert roh[0] == ruhig[0] == 40 and ruhig[1] < roh[1] / 3, (roh, ruhig)


def test_entrauschen_verschiebt_den_ton_nicht(tmp_path):
    """Neueres FFmpeg gibt den Ton nach afftdn 25 ms zu spät heraus, älteres nicht. Ungleich ausgeglichen wären das bei jedem Gesicht falsche Lippen."""
    w = [[.8, 1.2, "a"], [1.3, 1.9, "b"], [3.0, 3.4, "c"], [3.5, 4.2, "d"]]
    x = laute(w, 6, grund=.004)
    video_mit_ton(tmp_path / "a.mp4", x)
    c = einlesen(Projekt(tmp_path), None, lambda *a: 0)[0][0]
    kette = rendern.entrauscht(c).lstrip(",")
    assert "afftdn" in kette
    ff("-i", tmp_path / "a.mp4", "-vn", "-af", f"aresample=48000,{kette}", tmp_path / "rein.wav")
    ff("-i", tmp_path / "a.mp4", "-vn", "-ar", 48000, tmp_path / "roh.wav")
    a, b = ton_von(tmp_path / "roh.wav", 48000), ton_von(tmp_path / "rein.wav", 48000)
    assert abs(verschoben(a, b)) <= 48 and -48 <= len(a) - len(b) < 1200          # älteres FFmpeg lässt am Ende des Clips bis zu 25 ms weg
    db = lambda y, u, o: 20 * np.log10(np.sqrt((y[int(u * 48000):int(o * 48000)] ** 2).mean()) + 1e-9)
    assert db(b, 2.2, 2.8) < db(a, 2.2, 2.8) - 6 and abs(db(b, 3.0, 4.2) - db(a, 3.0, 4.2)) < 1.5


def test_aendern_nennt_beides(ordner, capsys):
    cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"])
    capsys.readouterr()
    cli.main(["aendere", str(ordner), "Szene 2 beruhigen", "--vorschau"])
    p = plan_von(ordner)
    assert p["plaetze"][1]["stabil"] is True and "Szene 2 beruhigt" in capsys.readouterr().out
    cli.main(["aendere", str(ordner), "das ganze Video stabilisieren", "--vorschau"])
    assert plan_von(ordner)["auftrag"]["stabil"] and "Wackeln beruhigt" in capsys.readouterr().out


def test_rauschen_ohne_wort_ton_oder_bild_fragt_nach():
    assert re.search("Ton|Bild", str(deute_aenderung("Rauschen weg")))
