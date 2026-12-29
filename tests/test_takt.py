"""Wo der Takt beginnt, und ob er drei oder vier Schläge hat. Die Lieder sind gerechnet, ihre Einsen also genau bekannt."""
import numpy as np
import pytest
from hilfen import ff

from monk import musik, plan as pl

SR = 22050
AKKORDE = [(0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14)]


def lied(pfad, je_takt, bpm, auftakt=0, art="band", dauer=30):
    """art: band (Bass auf 1 und 3 gleich laut, im Walzer auf der 1), vier (jeder Schlag gleich, laute Hi-Hat dazwischen), klavier. Liefert die Zeiten der Einsen."""
    r, x, s, einsen = np.random.default_rng(0), np.zeros(int((dauer + 3) * SR)), 60 / bpm, []

    def dazu(t, y, g):
        a = int(t * SR)
        x[a:a + len(y)] += g * y[:max(0, len(x) - a)]

    def ton(halb, d):
        n, f = np.arange(int(d * SR)) / SR, 220 * 2 ** (halb / 12)
        return sum(np.sin(2 * np.pi * f * k * n) / k for k in range(1, 5)) * np.exp(-n * 3) * np.minimum(1, n * 200)
    n = np.arange(int(.18 * SR)) / SR
    bass = np.sin(2 * np.pi * np.cumsum(50 + 80 * np.exp(-n * 40)) / SR) * np.exp(-n * 18)
    rausch = lambda d, k: r.normal(size=int(d * SR)) * np.exp(-np.arange(int(d * SR)) / SR * k)
    for schlag, t in enumerate(np.arange(.3, dauer, s)):
        lage, akkord = (schlag - auftakt) % je_takt, AKKORDE[(schlag - auftakt) // je_takt % 4]
        if lage == 0:
            einsen.append(t)
        if art == "klavier":
            dazu(t, ton(akkord[0] - 12, s * 1.5), .35) if lage == 0 else [dazu(t, ton(h, s * .8), .12) for h in akkord]
            continue
        if art == "vier":
            dazu(t, bass, 1), dazu(t + s / 2, rausch(.05, 60), .3)
        else:
            dazu(t, bass, .9) if lage in ((0, 2) if je_takt == 4 else (0,)) else dazu(t, *((rausch(.12, 30), .5) if je_takt == 4 else (rausch(.1, 30), .4)))
            dazu(t, rausch(.03, 120), .15), dazu(t + s / 2, rausch(.03, 120), .1)
        if lage == 0:
            [dazu(t, ton(h, s * je_takt), .1) for h in akkord]
    x = (x[:dauer * SR] / np.abs(x).max() * .8).astype(np.float32)
    x.tofile(pfad.with_suffix(".raw"))
    ff("-f", "f32le", "-ar", SR, "-ac", 1, "-i", pfad.with_suffix(".raw"), pfad)
    return np.array(einsen)


def richtig(m, einsen):
    """Anteil der gefundenen Taktanfänge, die wirklich welche sind"""
    da = [t for t in (m["schlaege"][i] for i in musik.einsen(m)) if 1 < t < m["dauer"] - 1]
    return np.mean([np.abs(einsen - t).min() < .09 for t in da])


@pytest.mark.parametrize("je_takt, bpm, auftakt, art", [(3, 110, 0, "band"), (3, 110, 2, "klavier"), (3, 144, 0, "klavier"), (4, 100, 2, "band"), (4, 128, 0, "vier"), (4, 128, 2, "vier")])
def test_taktanfang(tmp_path, je_takt, bpm, auftakt, art):
    einsen = lied(tmp_path / "x.wav", je_takt, bpm, auftakt, art)
    m = musik.analysiere(tmp_path / "x.wav", tmp_path)
    assert m["je_takt"] == je_takt and abs(m["bpm"] - bpm) < 4 and richtig(m, einsen) > .9


def test_walzer_wird_auf_der_eins_geschnitten(tmp_path):
    einsen = lied(tmp_path / "x.wav", 3, 120, 1)
    m = musik.analysiere(tmp_path / "x.wav", tmp_path)
    schnitte = [a / 25 for a, _, _ in pl.raster(m, 0.0, 28, 25)[1:]]
    lang = [s for s, n in zip(schnitte, schnitte[1:]) if n - s > .8]
    assert len(schnitte) >= 5 and len(lang) >= 4 and np.mean([np.abs(einsen - s).min() < .1 for s in lang]) > .9


def test_walzer_und_marsch_hintereinander(tmp_path):
    a, b = lied(tmp_path / "a.wav", 3, 110), lied(tmp_path / "b.wav", 4, 120)
    ma, mb = (musik.analysiere(tmp_path / f"{x}.wav", tmp_path) for x in "ab")
    folge = musik.plane_folge([ma, mb], 30)
    e = musik.verbinde([((tmp_path / "a.wav", tmp_path / "b.wav")[k], ab, bis) for k, ab, bis in folge], tmp_path / "z" / "ab.wav", tmp_path)
    grenze, lage = e["uebergaenge"][0], musik.taktlage(e)
    vorn, hinten = ([z for t, (_, z, _) in zip(e["schlaege"], lage) if ja(t)] for ja in (lambda t: 2 < t < grenze - .05, lambda t: t > grenze + .05))
    assert set(vorn) == {3} and set(hinten) == {4} and len(b) and len(a)
    assert lage[int(np.argmin(np.abs(np.array(e["schlaege"]) - grenze)))][0] == 0


def test_alte_analyse_ohne_taktart_gilt_als_vier_und_wird_erneuert(tmp_path):
    alt = {"schlaege": [0.0, .5, 1.0, 1.5, 2.0, 2.5, 3.0], "phase": 1}
    assert musik.einsen(alt) == [1, 5] and [x[0] for x in musik.taktlage(alt)] == [3, 0, 1, 2, 3, 0, 1]
    lied(tmp_path / "x.wav", 3, 110)
    musik.analysiere(tmp_path / "x.wav", tmp_path)
    f = next(tmp_path.glob("musik_*.json"))
    f.write_text(f.read_text().replace('"je_takt"', '"frueher"'))
    assert musik.analysiere(tmp_path / "x.wav", tmp_path)["je_takt"] == 3


# --- Aufbau des Lieds --------------------------------------------------------------------------------
def strophe_refrain(pfad, aufbau, bpm=120):
    """aufbau: je Buchstabe vier Takte. s Strophe (leise), r Refrain (laut), k ein einmaliger lauter Krach"""
    rng, s = np.random.default_rng(1), 60 / bpm
    teile = []
    for i, c in enumerate(aufbau):
        n = int(16 * s * SR)
        t, x = np.arange(n) / SR, np.zeros(n)
        akkorde = {"s": [0, 5, 0, 7], "r": [9, 5, 2, 7], "k": [1 + i, 6, 3, 10]}[c]
        for k, h in enumerate(akkorde):
            w = (t >= k * 4 * s) & (t < (k + 1) * 4 * s)
            for halb in (0, 4, 7):
                x[w] += np.sin(2 * np.pi * 220 * 2 ** ((h + halb) / 12) * t[w]) * {"s": .1, "r": .25, "k": .2}[c]
        if c == "k":
            x += rng.normal(size=n) * .25
        for b in range(16):
            a = int(b * s * SR)
            m = np.arange(int(.12 * SR)) / SR
            x[a:a + len(m)] += np.sin(2 * np.pi * 60 * m) * np.exp(-m * 25) * (1.2 if b % 4 == 0 else .5) * (.4 if c == "s" else 1)
            h = rng.normal(size=int(.04 * SR)) * np.exp(-np.arange(int(.04 * SR)) / SR * 90)
            for wo in (a, a + int(s * SR / 2)):
                x[wo:wo + len(h)] += h * (.12 if c == "s" else .3)
        teile.append(x)
    x = np.concatenate(teile)
    (x / np.abs(x).max() * .8).astype(np.float32).tofile(pfad.with_suffix(".raw"))
    ff("-f", "f32le", "-ar", SR, "-ac", 1, "-i", pfad.with_suffix(".raw"), pfad)
    return pfad


def test_refrain_schlaegt_einmaligen_krach(tmp_path):
    """Beide sind gleich laut. Der Refrain kommt wieder, der Krach nicht."""
    m = musik.analysiere(strophe_refrain(tmp_path / "l.wav", "sskssrssr"))
    bei = lambda t: int(np.argmin(np.abs(np.array(m["takt_ab"]) - t)))
    assert len(m["wieder"]) == len(m["neu"]) == len(m["takt_ab"])
    assert m["wieder"][bei(40)] > m["wieder"][bei(16)] + .1 and m["neu"][bei(40)] > np.median(m["neu"])
    assert abs(musik.hoehepunkt(m, 0, 60) - 40) < .3
