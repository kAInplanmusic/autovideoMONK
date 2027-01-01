"""Rhythmus zum Höhepunkt: vor dem Anker schneller, danach länger halten."""
import numpy as np

from monk import plan as pl
from monk.musik import ohne_musik


def _kunst_musik(dauer=40.0, bpm=120.0, hoehe=22.0):
    m = ohne_musik(dauer)
    m["bpm"] = bpm
    m["takt_sicher"] = True
    schlaege = np.arange(0, dauer, 60 / bpm).tolist()
    m["schlaege"] = schlaege
    takt = 4 * 60 / bpm
    m["takt_ab"] = [t for t in schlaege if abs(t % takt) < 0.05]
    m["energie"] = [0.3 if t < hoehe - 1 else 0.8 for t in m["takt_ab"]]
    m["wieder"] = [0.0] * len(m["takt_ab"])
    m["neu"] = [1.0 if abs(t - hoehe) < 0.5 else 0.0 for t in m["takt_ab"]]
    return m


def _laengen(slots, fps=25):
    return np.array([(b - a) / fps for a, b, _ in slots])


def test_wow_macht_schneller_vor_dem_anker():
    m = _kunst_musik()
    dauer, fps = 40.0, 25
    auftrag = {"tempo": 1.0, "wirkung": ["wow"], "szenen": [], "meiden": [], "chronologisch": False}
    # Ohne
    slots_ohne = pl.raster(m, 0, dauer, fps)
    # Mit (über fuelle-Logik simuliert)
    def wow_tempo(x):
        t = x * dauer
        anker = 22.0
        if anker - 12 < t < anker:
            return 1 + (t - (anker - 12)) / 12
        if anker <= t < anker + 4:
            return 0.6
        return 1.0
    slots_mit = pl.raster(m, 0, dauer, fps, tempo_bei=wow_tempo)
    l_ohne = _laengen(slots_ohne)
    l_mit = _laengen(slots_mit)
    # Vor dem Anker sollten die Schnitte im Mittel kürzer sein
    anker_bild = int(22 * fps)
    vor_ohne = l_ohne[np.cumsum([s[1]-s[0] for s in slots_ohne]) < anker_bild]
    vor_mit = l_mit[np.cumsum([s[1]-s[0] for s in slots_mit]) < anker_bild]
    assert len(vor_mit) > len(vor_ohne) or np.mean(vor_mit[-3:]) < 0.85 * np.mean(vor_ohne[-3:] or [1]), "Kein Aufbau"


def test_ohne_wow_kein_unterschied():
    m = _kunst_musik()
    slots = pl.raster(m, 0, 30, 25)
    slots2 = pl.raster(m, 0, 30, 25, tempo_bei=lambda x: 1.0)
    assert slots == slots2
