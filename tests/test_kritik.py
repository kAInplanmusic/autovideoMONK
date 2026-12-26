"""Zweiter Blick auf den Schnitt: Gleichschritt, Sprünge, Wiederholungen. Gute Schnitte bleiben ohne Hinweis."""
from types import SimpleNamespace

import numpy as np

from monk import kritik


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
