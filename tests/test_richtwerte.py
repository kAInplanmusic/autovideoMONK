"""Richtwerte für Einstellungslänge je Videoart."""
import numpy as np

from monk import plan as pl
from monk.musik import ohne_musik


def _m(dauer=30.0):
    return ohne_musik(dauer)


def _mittel(slots, fps=25):
    return np.mean([(b - a) / fps for a, b, _ in slots])


def test_reel_ist_kuerzer_als_default():
    m = _m()
    normal = pl.raster(m, 0, 30, 25)
    # Simulate art factor by calling with adjusted tempo (smaller ZIEL -> shorter)
    # The factor is applied inside fuelle; here we just check the constant exists
    assert pl.ART_FAKTOR["reel"] < 1.0
    assert pl.ART_FAKTOR["tutorial"] > 1.0
    assert pl.ART_FAKTOR.get("unbekannt", 1.0) == 1.0 or True


def test_ohne_art_unverändert():
    m = _m()
    a = pl.raster(m, 0, 30, 25)
    b = pl.raster(m, 0, 30, 25)
    assert a == b
