"""Einzelne Szenen entfernen, verlängern, kürzen, genau setzen"""
from types import SimpleNamespace as N

import numpy as np
import pytest

from monk import MonkFehler, fassung, laenge, plan as pl, verstehen as vs
from monk.auftrag import LEER


@pytest.fixture(autouse=True)
def ohne_zuschnitt(monkeypatch):
    monkeypatch.setattr(pl, "_zuschnitt", lambda *a: None)


def clip(name, dauer=20., szenen=None):
    return N(name=name, info={"dauer": dauer, "fps": 25, "ton": False}, szenen=szenen or [(0., dauer)])


def fassung_1(schlaege=(8, 4, 4, 8), schlag=.5, dauer=30.):
    """Song mit 120 Schlägen je Minute, Schnitte auf den Schlägen"""
    m = {"schlaege": np.arange(0, dauer, schlag).tolist(), "dauer": dauer}
    plaetze, pos = [], 0
    for i, n in enumerate(schlaege):
        bis = pos + n
        plaetze.append({"nr": i + 1, "von": round(pos * schlag * 25), "bis": round(bis * schlag * 25), "quelle": f"{i}.mp4", "ab_s": 2., "uebergang": "schnitt", "effekt": None})
        pos = bis
    return {"auftrag": {**LEER}, "fps": 25, "musik": {"datei": "song.ogg", "ab_s": 0.}, "plaetze": plaetze, "bilder": plaetze[-1]["bis"], "version": 1, "format": "16:9"}, m, [clip(f"{i}.mp4") for i in range(len(schlaege))]


def auf_schlag(plan, m):
    return all(min(abs(s["von"] - round(t * 25)) for t in m["schlaege"]) == 0 for s in plan["plaetze"])


def test_raus_kuerzt_und_bleibt_auf_dem_schlag():
    plan, m, clips = fassung_1()
    vorher = plan["bilder"]
    laenge.aendere(plan, clips, m, raus=[2])
    assert [s["quelle"] for s in plan["plaetze"]] == ["0.mp4", "2.mp4", "3.mp4"] and [s["nr"] for s in plan["plaetze"]] == [1, 2, 3]
    assert plan["bilder"] == vorher - 50 == plan["plaetze"][-1]["bis"] and auf_schlag(plan, m) and not pl.pruefe({**plan, "groesse": [1920, 1080]}, clips)
    assert plan["umbau"] == ["Szene 2 entfernt"] and plan["gesperrt"][0]["quelle"] == "1.mp4"


@pytest.mark.parametrize("art,wert,neu", [("mal", 1.5, 75), ("auf", 1., 25), ("um", .1, 62), ("um", 1., 75), ("mal", .9, 38)])
def test_laenge_rastet_auf_den_takt_und_bewegt_sich_immer(art, wert, neu):
    plan, m, clips = fassung_1()
    laenge.aendere(plan, clips, m, laengen=[(2, art, wert)])
    s = plan["plaetze"][1]
    assert abs(s["bis"] - s["von"] - neu) <= 1 and auf_schlag(plan, m)
    assert ("länger" if neu > 50 else "kürzer") in plan["umbau"][0]


def test_ohne_musik_gilt_die_laenge_genau():
    plan, m, clips = fassung_1()
    plan["musik"] = {"ab_s": 0.}
    laenge.aendere(plan, clips, {"schlaege": [0], "dauer": 1}, laengen=[(2, "auf", 2.72)])
    assert plan["plaetze"][1]["bis"] - plan["plaetze"][1]["von"] == 68


def test_grenzen_werden_gesagt():
    plan, m, clips = fassung_1()
    clips[1] = clip("1.mp4", szenen=[(0., 1.8), (1.8, 4.1), (4.1, 20.)])
    with pytest.raises(MonkFehler, match="Aufnahme gibt"):
        laenge.aendere(plan, clips, m, laengen=[(2, "um", 2.)])
    plan, m, clips = fassung_1(dauer=12.)
    with pytest.raises(MonkFehler, match="Song"):
        laenge.aendere(plan, clips, m, laengen=[(4, "um", 2.)])
    plan, m, clips = fassung_1()
    with pytest.raises(MonkFehler, match="keine Szene"):
        laenge.aendere(plan, clips, m, raus=[1, 2, 3, 4])
    with pytest.raises(MonkFehler, match="kürzer als 2"):
        laenge.aendere(fassung_1((2, 2, 2))[0], clips, m, raus=[1, 2])


def test_mehrere_nummern_meinen_die_alte_fassung_und_die_stille_wandert_mit():
    plan, m, clips = fassung_1()
    plan["stille"] = [190, 200]     # direkt vor Szene 4
    laenge.aendere(plan, clips, m, raus=[1], laengen=[(3, "mal", 2)])
    assert [(s["quelle"], s["bis"] - s["von"]) for s in plan["plaetze"]] == [("1.mp4", 50), ("2.mp4", 100), ("3.mp4", 100)]
    assert plan["stille"] == [140, 150]


def test_genau_diese_stelle():
    plan, m, clips = fassung_1()
    laenge.setze(plan, clips, 2, "3.mp4@7,5")
    assert (plan["plaetze"][1]["quelle"], plan["plaetze"][1]["ab_s"], plan["plaetze"][1]["fest"]) == ("3.mp4", 7.5, True)
    laenge.setze(plan, clips, 2, "3.mp4@19.9")
    assert plan["plaetze"][1]["ab_s"] <= 18
    for x in ("3.mp4", "gibtsnicht.mp4@1", "3.mp4@99", "3.mp4@x"):
        with pytest.raises(MonkFehler):
            laenge.setze(plan, clips, 2, x)


def test_satz_nennt_entfernt_und_neue_laenge():
    alt, m, clips = fassung_1()
    import copy
    neu = copy.deepcopy(alt)
    laenge.aendere(neu, clips, m, raus=[2], laengen=[(3, "mal", 2)])
    neu["version"], neu["plaetze"][2]["effekt"] = 2, "zeitlupe"
    s = fassung.satz(alt, neu)
    assert "Szene 2 entfernt" in s and "Szene 3 länger (4 statt 2 Sekunden)" in s and "Szene 3 in Zeitlupe" in s and "neuem Bild" not in s


@pytest.mark.parametrize("text,soll", [("Szene 3 zwei Sekunden lang", ("auf", 2.)), ("Szene 3 eine Sekunde kürzer", ("um", -1.)), ("Szene 3 soll 3 Sekunden dauern", ("auf", 3.)), ("die dritte Szene ist zu lang", ("mal", 1 / 1.5)),
                                       ("lass Szene 3 etwas länger drin", ("mal", 1.25)), ("Szene 3 doppelt so lang", ("mal", 2)), ("Szene 3 steht zu lange", ("mal", 1 / 1.5))])
def test_laengenwunsch(text, soll):
    assert vs.aenderung(text)["laengen"] == [(3, *soll)]


def test_raus_und_austauschen_sind_verschieden():
    a = vs.aenderung("Szene 3 raus, Szene 5 austauschen, Szene 7 gefällt mir nicht und Szene 8 brauch ich nicht")
    assert a["raus"] == [3, 8] and a["weg"] == [5, 7]
    assert vs.aenderung("Szene 3 raus, dafür die Drehbank")["tausche"] == [(3, "Drehbank")]
    assert not vs.aenderung("Szene 3 nicht länger")["laengen"]


def test_wortvektoren_werden_wiederverwendet(tmp_path, monkeypatch):
    from monk import sehen
    monkeypatch.setattr(sehen.Augen, "ordner", staticmethod(lambda: tmp_path))
    a = sehen.Augen()
    a._gelesen, a._merk = True, {"Auto": np.ones(768, np.float32)}
    a._lege_ab()
    assert (sehen.Augen().texte(["Auto"]) == 1).all()          # ohne Modell: Es liegt keines im Ordner
    a._ablage().write_bytes(b"kaputt")
    b = sehen.Augen()
    b._hole_ablage()
    assert b._merk == {}


def test_neues_format_behaelt_handgemachte_laengen():
    plan, m, clips = fassung_1()
    laenge.aendere(plan, clips, m, laengen=[(2, "um", 1.)])
    slots = [(s["von"], s["bis"], "mittel") for s in plan["plaetze"]]
    gesehen = {}
    alt, pl.fuelle = pl.fuelle, lambda plan, clips, m, au, augen, regel, slots=None, **_: gesehen.update(slots=slots)
    try:
        for c in clips:
            c.info.update(breite=1920, hoehe=1080)
        m.update(bpm=120, takt_sicher=True)
        for dauer, soll in ((plan["bilder"] / 25, slots), (9., None)):
            pl.baue(clips, m, {**LEER, "dauer_s": dauer, "musik_ab": 0.}, slots=slots)
            assert gesehen["slots"] == soll
    finally:
        pl.fuelle = alt


@pytest.mark.parametrize("schieben,soll", [([(4, "anfang", None)], "3012"), ([(1, "ende", None)], "1230"), ([(4, "vor", 2)], "0312"), ([(1, "nach", 3)], "1203")])
def test_verschieben_nimmt_die_laenge_mit(schieben, soll):
    plan, m, clips = fassung_1()
    lang = {s["quelle"]: s["bis"] - s["von"] for s in plan["plaetze"]}
    laenge.aendere(plan, clips, m, schieben=schieben)
    assert "".join(s["quelle"][0] for s in plan["plaetze"]) == soll and all(abs(lang[s["quelle"]] - s["bis"] + s["von"]) <= 1 for s in plan["plaetze"])
    assert auf_schlag(plan, m) and "verschoben" in plan["umbau"][0] and plan["plaetze"][0]["uebergang"] == "schnitt"


@pytest.mark.parametrize("text,soll", [("Szene 5 an den Anfang", (5, "anfang", None)), ("die letzte Szene ganz nach vorne", (-1, "anfang", None)), ("schieb Szene 5 vor Szene 2", (5, "vor", 2)),
                                       ("Szene 2 soll nach Szene 4 kommen", (2, "nach", 4)), ("Szene 3 als letztes", (3, "ende", None))])
def test_schiebewunsch(text, soll):
    assert vs.aenderung(text)["schieben"] == [soll]


def test_alte_letzte_szene_landet_vorn_auf_dem_schlag_und_saetze_bleiben_getrennt():
    plan, m, clips = fassung_1()
    plan["plaetze"][-1]["bis"] = plan["bilder"] = plan["bilder"] + 7          # das Ende des Videos liegt selten auf einem Schlag
    laenge.aendere(plan, clips, m, schieben=[(4, "anfang", None)])
    assert auf_schlag(plan, m)
    e = vs.aenderung("letzte Szene an den Anfang, Szene 3 vor Szene 2 und Szene 4 raus")
    assert e["schieben"] == [(-1, "anfang", None), (3, "vor", 2)] and e["raus"] == [4] and not e["offen"]


def test_chronologisch_nach_der_vorschau():
    plan, m, clips = fassung_1()
    laenge.aendere(plan, clips, m, folge=[3, 1, 4, 2])
    assert "".join(s["quelle"][0] for s in plan["plaetze"]) == "2031" and plan["umbau"] == ["chronologisch geordnet"] and auf_schlag(plan, m)
    assert vs.aenderung("bitte chronologisch")["felder"] == {"chronologisch": True} and vs.aenderung("nicht chronologisch")["offen"]


def test_alltagssaetze_zu_laenge_und_platz():
    a = vs.aenderung
    assert a("Szene 3 raus aber die Länge soll gleich bleiben")["weg"] == [3] and not a("Szene 3 raus, die Länge soll gleich bleiben")["raus"]
    assert a("alle Szenen etwas kürzer")["tempo"] == 1.2 and a("jede Szene länger")["tempo"] == .65 and a("jede Szene länger")["laenge"] is None
    assert a("Szene 5 3 Sek")["laengen"] == [(5, "auf", 3.)]
    assert a("ich hätte gern Szene 2 am Anfang")["schieben"] == [(2, "anfang", None)]
