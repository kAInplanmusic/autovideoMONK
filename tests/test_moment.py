"""Bewegung auf den Schlag, der Ruck am Anfang einer Aufnahme, Zeitlupe am Höhepunkt, weicher Zeitraffer."""
from pathlib import Path

import numpy as np
import pytest
from hilfen import bilder, ff

from monk import effekte as ef, moment, plan as pl, regisseur as rg
from monk.material import Clip


def bildfolge(n, wann=None, schwenk=0.0):
    """Graues Muster. Ab Bild `wann` schlägt für drei Bilder ein helles Rechteck durchs Bild."""
    muster = np.random.default_rng(0).integers(40, 160, (moment.HOEHE, 400)).astype(np.uint8)
    import cv2
    muster = cv2.GaussianBlur(muster, (0, 0), 3)
    aus = []
    for i in range(n):
        x = round(i * schwenk)
        b = muster[:, x:x + moment.BREITE].copy()
        if wann is not None and i >= wann:
            y = 10 + 15 * min(i - wann, 3)
            b[y:y + 25, 60:110] = 250
        aus.append(b)
    return aus


def test_klarer_moment_wird_gefunden():
    assert abs(moment.spitze(moment.kurve(bildfolge(50, 30))) - 31) <= 2


def test_schwenk_oder_ruhe_ist_kein_moment():
    assert moment.spitze(moment.kurve(bildfolge(50))) is None
    assert moment.spitze(moment.kurve(bildfolge(50, schwenk=3))) is None


def test_zwei_gleiche_momente_sind_keiner():
    k = np.full(60, .5)
    k[10:13] = k[40:43] = 9
    assert moment.spitze(k) is None


def clip(name="a.mp4", dauer=10, fps=25, szenen=None, wackeln=None, bewegung=None):
    n = dauer * 2
    return Clip(Path("/x") / name, name, {"dauer": float(dauer), "fps": fps, "breite": 1920, "hoehe": 1080, "ton": False}, szenen or [(0.0, float(dauer))], np.arange(n) * .5 + .25,
                np.full(n, 400.), np.full(n, 110.), np.full(n, 5.) if bewegung is None else bewegung, np.zeros(n) if wackeln is None else wackeln, np.full(n, 50.), np.full((n, 3), 110.))


def plan(*szenen, fps=25):
    aus, von = [], 0
    for i, (quelle, ab, lang) in enumerate(szenen):
        aus.append({"nr": i + 1, "von": von, "bis": von + round(lang * fps), "quelle": quelle, "ab_s": ab, "effekt": None, "originalton": False, "warum": {"fuer": []}})
        von += round(lang * fps)
    return {"fps": fps, "musik": {"ab_s": 0.0}, "plaetze": aus, "hinweise": []}


M = {"takt_sicher": True, "schlaege": np.arange(0, 60, .5).tolist()}


@pytest.mark.parametrize("wo,ab", [(3.1, 2.1), (3.3, 1.8), (3.6, 2.1)])
def test_moment_kommt_auf_den_schlag(monkeypatch, wo, ab):
    monkeypatch.setattr(moment, "finde", lambda *_: wo)
    c, p = [clip()], plan(("a.mp4", 2.0, 2.0))
    moment.auf_den_schlag(p, c, M, p["plaetze"], lambda s: pl._spielraum(p, c, s))
    s = p["plaetze"][0]
    assert s["ab_s"] == pytest.approx(ab) and abs((wo - s["ab_s"] + .25) % .5 - .25) < .001 and "moment" in s["warum"]["fuer"]


def test_moment_aendert_nichts_wo_es_nicht_geht(monkeypatch):
    monkeypatch.setattr(moment, "finde", lambda *_: 3.2)
    c = [clip(szenen=[(0.0, 2.0), (2.0, 4.1), (4.1, 10.0)])]
    p = plan(("a.mp4", 2.08, 1.9))                    # die Einstellung ist genau so lang wie gebraucht
    moment.auf_den_schlag(p, c, M, p["plaetze"], lambda s: pl._spielraum(p, c, s))
    assert p["plaetze"][0]["ab_s"] == 2.08
    p = plan(("a.mp4", 5.0, 2.0))
    moment.auf_den_schlag(p, c, {**M, "takt_sicher": False}, p["plaetze"], lambda s: pl._spielraum(p, c, s))
    assert p["plaetze"][0]["ab_s"] == 5.0


def test_spielraum_achtet_auf_nachbarn_aus_derselben_aufnahme():
    c, p = [clip()], plan(("a.mp4", 1.0, 2.0), ("a.mp4", 4.0, 2.0), ("a.mp4", 6.5, 2.0))
    lo, hi = pl._spielraum(p, c, p["plaetze"][1])
    assert lo == pytest.approx(3.0) and hi == pytest.approx(4.5)


def test_moment_im_echten_video(tmp_path):
    """Nach 3,3 Sekunden springt ein helles Feld ins Bild"""
    f = tmp_path / "a.mp4"
    ff("-f", "lavfi", "-i", "color=0x506070:s=640x360:r=25:d=8,drawbox=x=250:y=100:w=180:h=160:color=white:t=fill:enable='gte(t,3.3)'", "-c:v", "libx264", "-preset", "ultrafast", f)
    c = clip()
    c.pfad = f
    assert moment.finde(c, 2.0, 2.0) == pytest.approx(3.3, abs=.09)
    p = plan(("a.mp4", 2.0, 2.0))
    moment.auf_den_schlag(p, [c], M, p["plaetze"], lambda s: pl._spielraum(p, [c], s))
    s = p["plaetze"][0]
    assert abs((3.3 - s["ab_s"] + .25) % .5 - .25) < .09


# --- Ruck am Anfang und Ende ---------------------------------------------------------------------------
def test_schnitt_nicht_in_den_ruck_beim_einschalten():
    w = np.zeros(20)
    w[0], w[-1] = 4, 4
    aw = pl.Auswahl([clip(wackeln=w)])
    c, ab, _ = aw.waehle(3.0)
    assert .5 < ab < 6.5


# --- Zeitlupe am Höhepunkt ------------------------------------------------------------------------------
@pytest.mark.parametrize("fps,soll", [(120, "zeitlupe"), (50, None), (25, None)])
def test_hoehepunkt_in_zeitlupe_nur_wenn_dafuer_gefilmt(fps, soll):
    p = plan(("a.mp4", 2.0, 2.0), ("a.mp4", 5.0, 2.0))
    p["plaetze"][1]["rolle"] = "hoehepunkt"
    pl._gipfel_in_zeitlupe(p, [clip(fps=fps)])
    assert [s["effekt"] for s in p["plaetze"]] == [None, soll]
    assert bool(p["hinweise"]) == bool(soll) and (not soll or "Szene 2 ohne Zeitlupe" in p["hinweise"][0])


def test_nach_einer_aenderung_kommt_die_zeitlupe_nicht_von_selbst_zurueck():
    class A:
        lupe = False
    assert rg.wer(None, A, "")["lupe"] is False and rg.wer(None, object(), "")["lupe"] is True


# --- Zeitraffer -------------------------------------------------------------------------------------------
def test_zeitraffer_mittelt_statt_zu_flimmern(tmp_path):
    """Jedes vierte Bild ist weiß. Einfach weggelassen wäre das Ergebnis ganz schwarz oder ganz weiß."""
    f, z = tmp_path / "f.mp4", tmp_path / "z.mp4"
    ff("-f", "lavfi", "-i", "color=black:s=160x90:r=25:d=8,drawbox=t=fill:color=white:enable='not(mod(n,4))'", "-c:v", "libx264", "-qp", 0, "-preset", "ultrafast", f)
    ff("-i", f, "-vf", ef.zeitfilter("zeitraffer", 2, 25, 25)[0] + ",fps=25", "-c:v", "libx264", "-qp", 0, z)
    hell = bilder(z)[2:-2].mean((1, 2, 3))
    assert 30 < hell.min() and hell.max() < 120 and np.ptp(hell) < 15
