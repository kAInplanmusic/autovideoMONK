"""Grob nach fein: springt von Vollbild zu Vollbild und muss dasselbe finden wie das gründliche Verfahren."""
import subprocess

import numpy as np
import pytest

from monk import material
from monk.ff import sonde

# Vier Szenen, Schnitte bei 3.4, 6.2 und 9.8 s, in jeder bewegt sich ein Kasten. Vollbild jede Sekunde wie bei Kameras.
QUELLE = "".join(f"color={f}:s=640x360:r=30:d={d}[f{i}];color=white:s=60x60:r=30:d={d}[k{i}];[f{i}][k{i}]overlay=x='40+90*t':y={40 + 60 * i}[v{i}];"
                 for i, (f, d) in enumerate([("darkred", 3.4), ("darkgreen", 2.8), ("navy", 3.6), ("olive", 2.2)])) + "[v0][v1][v2][v3]concat=n=4:v=1"


@pytest.fixture(scope="module")
def film(tmp_path_factory):
    z = tmp_path_factory.mktemp("film")

    def baue(name, *kodierer):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", QUELLE, *kodierer, "-pix_fmt", "yuv420p", z / name], check=True)
        return z / name
    return baue


def beide(pfad, monkeypatch):
    i = sonde(pfad)
    monkeypatch.setenv("MONK_GRUENDLICH", "0")
    a = material._sichte(pfad, i, 1.0)
    monkeypatch.setenv("MONK_GRUENDLICH", "1")
    return i, a, material._sichte(pfad, i, 1.0)


@pytest.mark.parametrize("extra", [["-bf", "0"], ["-bf", "3"]])
def test_findet_dieselben_schnitte(film, monkeypatch, extra):
    f = film(f"bf{extra[1]}.mp4", "-c:v", "libx264", "-g", "30", "-keyint_min", "30", "-sc_threshold", "0", *extra)
    assert material._grob_fein(f, sonde(f), 1.0)
    i, a, b = beide(f, monkeypatch)
    assert np.allclose([s[0] for s in a["szenen"]], [0, 3.4, 6.2, 9.8], atol=.04)
    assert np.allclose([s[0] for s in b["szenen"]], [0, 3.4, 6.2, 9.8], atol=.05)
    assert np.allclose(a["t"], b["t"][:len(a["t"])], atol=.05)
    assert np.abs(a["klein"].astype(int) - b["klein"][:len(a["klein"])]).mean() < 3
    assert np.abs(a["hell"] - b["hell"][:len(a["hell"])]).max() < 3


def test_seltene_vollbilder_gehen_den_gruendlichen_weg(film):
    f = film("lang.mp4", "-c:v", "libx264", "-g", "300", "-sc_threshold", "0")
    assert material._grob_fein(f, sonde(f), 1.0) is None


@pytest.mark.parametrize("grad", [90, 180, 270])
def test_gedrehte_handyvideos_stehen_richtig(film, tmp_path, monkeypatch, grad):
    f = film("roh.mp4", "-c:v", "libx264", "-g", "30", "-keyint_min", "30", "-sc_threshold", "0")
    z = tmp_path / "gedreht.mp4"
    if subprocess.run(["ffmpeg", "-y", "-v", "error", "-display_rotation", str(grad), "-i", f, "-c", "copy", z]).returncode:
        pytest.skip("dieses FFmpeg kann Drehungen nicht setzen")
    i, a, b = beide(z, monkeypatch)
    assert np.abs(a["klein"].astype(int) - b["klein"][:len(a["klein"])]).mean() < 3


def test_messbild_gehoert_zur_genannten_sekunde(tmp_path, monkeypatch):
    """Früher zeigte das Bild für Sekunde 1 den Inhalt kurz vor Sekunde 2."""
    z = tmp_path / "heller.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=30:d=7,geq=lum='16+30*T':cb=128:cr=128",
                    "-c:v", "libx264", "-qp", "0", "-g", "30", "-pix_fmt", "yuv420p", z], check=True)
    _, a, b = beide(z, monkeypatch)
    for d in (a, b):
        assert np.allclose(np.diff(d["hell"][:6]), 35, atol=2) and d["hell"][0] < 3
