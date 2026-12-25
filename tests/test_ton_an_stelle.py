"""Lauter und leiser nur am Anfang oder Ende, dazu lange Musik ohne viel Speicher"""
import json

import numpy as np
import pytest
from hilfen import ff, klick, plan_von

from monk import auftrag as at, cli, fassung, musik, rendern, verstehen as vs

SAETZE = [
    ("Musik am Ende leiser", {"musik_db@ende": -6}),
    ("die Musik soll am Ende leiser werden", {"musik_db@ende": -6}),
    ("am Anfang die Musik etwas lauter", {"musik_db@anfang": 3}),
    ("die Musik ist am Ende zu laut", {"musik_db@ende": -6}),
    ("Originalton am Anfang viel lauter", {"originalton_db@anfang": 10}),
    ("am Ende Musik weg", {"musik_db@ende": -60}),
    ("am Ende Musik leiser", {"musik_db@ende": -6}),
    ("am Anfang ohne Musik", {"musik_db@anfang": -60}),
    ("Musik am Ende aus", {"musik_db@ende": -60}),
    ("am Ende ohne Musik", {"musik_db@ende": -60}),
    ("am Ende keine Musik", {"musik_db@ende": -60}),
    ("am Anfang ohne Ton", {"musik_db@anfang": -60, "originalton_db@anfang": -60}),
    ("Musik am Anfang leiser und dann lauter", {"musik_db@anfang": -6}),
]


@pytest.mark.parametrize("satz, soll", SAETZE)
def test_beide_wege_verstehen_dasselbe(satz, soll):
    e = vs.aenderung(satz, [], 6)
    assert at.stelle_ein(at.LEER, e["pegel"]) == {"teilpegel": soll} and not e["offen"]
    a = at.regeln("30 Sekunden, " + satz)
    assert a["teilpegel"] == soll and not a["unklar"] and not a["ohne_musik"] and not a["musik_db"]
    assert at.LEER["teilpegel"] == {}


def test_verneintes_wird_nicht_geraten():
    assert vs.aenderung("Musik am Ende nicht leiser", [], 6)["offen"]
    assert at.regeln("30 Sekunden, Musik am Ende nicht leiser")["unklar"]


def test_zweimal_leiser_und_wieder_zurueck():
    a = {**at.LEER, **at.stelle_ein(at.LEER, ("musik_db@ende", -6))}
    a.update(at.stelle_ein(a, ("musik_db@ende", -6)))
    assert a["teilpegel"] == {"musik_db@ende": -12} and at.ton_text(a) == ["Musik am Ende leiser"]
    a.update(at.stelle_ein(a, ("musik_db@ende", 12)))
    assert a["teilpegel"] == {}


def test_nur_das_ende_wird_leiser(ordner):
    cli.main(["mach", str(ordner), "10 Sekunden", "--nur-plan"])
    assert cli.main(["aendere", str(ordner), "Musik am Ende leiser"]) == 0
    p = plan_von(ordner)
    assert p["auftrag"]["teilpegel"] == {"musik_db@ende": -6}
    x = np.ones((10 * rendern.SR, 2), np.float32)
    rendern._stelle_ein(x, p, "musik_db")
    sr = rendern.SR
    assert np.all(x[:8 * sr] == 1) and np.allclose(x[int(9.1 * sr):], 10 ** (-6 / 20), atol=1e-5)
    assert abs(np.diff(x[:, 0])).max() < 1e-4                # kein Knacksen
    alt = json.loads(json.dumps(p))
    alt["auftrag"]["teilpegel"] = {}
    assert "Musik am Ende leiser" in fassung.satz(alt, p)


def test_ausschnitt_ist_derselbe_ton(tmp_path):
    f = tmp_path / "lied.mp3"
    ff("-f", "lavfi", "-i", "aevalsrc=.4*sin(2*PI*(200+40*t)*t)|.3*sin(2*PI*330*t):s=44100:d=20", f)
    ganz = musik.lade(f, 48000, 2)
    teil = musik.lade(f, 48000, 2, 96123, 144000)
    assert len(teil) == 144000 and np.abs(teil - ganz[96123:96123 + 144000]).max() < 1e-4
    assert len(musik.lade(f, 48000, 2, len(ganz) - 1000, 48000)) == 1000


def test_spektrum_in_stuecken_gleich_librosa():
    import librosa
    y = np.random.default_rng(1).normal(0, .1, 22050 * 40).astype(np.float32)
    for block in (64, 1000, 8192):
        breit, tief = musik._mel(y, 256, {}, {"fmax": 160, "n_mels": 12}, block=block)
        assert np.allclose(breit, librosa.feature.melspectrogram(y=y, sr=22050, hop_length=256), rtol=1e-3)
        assert np.allclose(tief, librosa.feature.melspectrogram(y=y, sr=22050, hop_length=256, fmax=160, n_mels=12), rtol=1e-3)


def test_erster_lauf_gleichzeitig_in_zwei_projekten(tmp_path):
    """Frischer Rechner, mehrere Läufe zugleich: Früher stürzten sie ab, und danach auch jeder weitere."""
    import os
    import subprocess
    import sys
    from pathlib import Path
    klick(tmp_path / "lied.wav", 12)
    umgebung = {k: v for k, v in os.environ.items() if k != "NUMBA_CACHE_DIR"} | {"XDG_CACHE_HOME": str(tmp_path / "ablage"), "PYTHONPATH": str(Path(musik.__file__).resolve().parent.parent)}
    befehl = [sys.executable, "-c", f"from pathlib import Path; from monk.musik import analysiere; print(analysiere(Path({str(tmp_path / 'lied.wav')!r}))['bpm'])"]
    laeufe = [subprocess.Popen(befehl, env=umgebung, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(3)]
    aus = [x.communicate(timeout=300) + (x.returncode,) for x in laeufe]
    assert [x[2] for x in aus] == [0, 0, 0] and len({x[0] for x in aus}) == 1, aus
    assert (tmp_path / "ablage" / "autovideomonk" / "numba").is_dir()
