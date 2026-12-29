"""Was zu einer Szene dazukommt: verstehen, eintragen, rechnen. Alles mit künstlichen Bildern, damit sich das Ergebnis nachmessen lässt."""
import json

import numpy as np
import pytest
from hilfen import bilder, ff, plan_von

from monk import MonkFehler, auftrag, beiwerk, cli, farbe, klang, musik, wissen, zusammen
from monk.verstehen import aenderung

FF = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]


# --- Verstehen --------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, szenen, rest", [
    ("Szene 3 Name: Erika Beispiel, Tätowiererin", [(3, "name", ["Erika Beispiel", "Tätowiererin"])], ""),
    ("bei Szene 3 Name Erika Beispiel, Tätowiererin und Szene 5 heller", [(3, "name", ["Erika Beispiel", "Tätowiererin"])], "und Szene 5 heller"),
    ("letzte Szene Bauchbinde „Erika Beispiel – Inhaberin“, hochkant", [(-1, "name", ["Erika Beispiel", "Inhaberin"])], "hochkant"),
    ("Namen in Szene 3 weg", [(3, "name", None)], ""),
    ("alle Namenseinblendungen weg", [(None, "name", None)], ""),
    ("Szene 3 und 5 nebeneinander", [(3, "dazu", {"art": "neben", "szene": 5})], ""),
    ("Szene 4 geteilt mit der Drehbank", [(4, "dazu", {"art": None, "suche": "Drehbank"})], ""),
    ("Szene 4 als Mosaik mit 9 Bildern", [(4, "dazu", {"art": "gitter", "n": 9})], ""),
    ("Szene 2 Bild im Bild mit Szene 6", [(2, "dazu", {"art": "klein", "szene": 6})], ""),
    ("Szene 4 wieder allein", [(4, "dazu", None)], ""),
    ("Szene 3: grünen Hintergrund durch schwarz ersetzen", [(3, "hinten", "schwarz")], ""),
])
def test_an_einer_szene(text, szenen, rest):
    d = beiwerk.deute(text)
    assert d["szenen"] == szenen and d["rest"] == rest
    e = aenderung(text)
    assert e["beiwerk"] == szenen and not e["offen"]


@pytest.mark.parametrize("text, felder", [
    ("ersetze den grünen Hintergrund durch das Meer", {"gruen": "Meer"}), ("statt Greenscreen die Werkstatt", {"gruen": "Werkstatt"}), ("Bluescreen durch strand.jpg ersetzen", {"blau": "strand.jpg"}),
    ("Farben wie muster.jpg", {"vorbild": "muster.jpg"}), ("Farben wie in Szene 4", {"vorbild": 4}), ("Look wie im Vorbild", {"vorbild": "?"}),
    ("mit Geräuschen auf den Schnitten", {"geraeusche": ["wusch", "manche"]}), ("Klick auf allen Schnitten", {"geraeusche": ["klick", "jeder"]}), ("ohne Soundeffekte", {"geraeusche": None}),
    ("Untertitel Wort für Wort", {"untertitel": True, "originalton": True, "untertitel_art": "wort"}), ("Musik passend kürzen", {"musik_passend": True}),
    ("der Song soll richtig enden", {"musik_passend": True}),
])
def test_fuers_ganze_video(text, felder):
    assert beiwerk.deute(text)["felder"] == felder and beiwerk.deute(text)["rest"] == ""
    e = aenderung(text)
    assert not e["offen"] and e["felder"] == felder
    a = auftrag.regeln("30 Sekunden, " + text)
    assert a["dauer_s"] == 30 and not a["unklar"] and all(a[k] == v for k, v in felder.items())


@pytest.mark.parametrize("text", ["Szene 3 austauschen", "die Farben wärmer", "grüne Wiese am Anfang", "harter Schnitt auf den Schlag", "Schläge auf den Sandsack", "Musik leiser",
                                  "Kinder und Hunde, links und rechts Bäume", "Name Erika als Titel", "der Hintergrund soll unscharf sein", "Schnitt auf jeden Schlag"])
def test_nicht_gemeint(text):
    d = beiwerk.deute(text)
    assert not d["felder"] and not d["szenen"] and not d["wuensche"] and d["rest"] == text


def test_zwei_bilder_im_ersten_satz():
    a = auftrag.regeln("30 Sekunden, am Ende links die leere Wand, rechts die fertige Wand, hochkant")
    assert a["szenen"] == [{"wo": "ende", "suche": "leere Wand", "neben": "fertige Wand", "art": "neben"}] and a["format"] == "9:16"
    assert beiwerk.deute("am Ende links die leere Wand, rechts die fertige")["wuensche"][0]["neben"] == "fertige Wand"
    a = auftrag.regeln("am Anfang das Haus und der Garten nebeneinander")
    assert a["szenen"][0]["neben"] == "Garten" and not a["unklar"]


# --- Rechnen ----------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def studio(tmp_path_factory):
    """Rote, blaue und weiße Fläche, dazu eine Person als grauer Kasten vor grüner Wand"""
    o = tmp_path_factory.mktemp("studio")
    for n, f in (("rot", "0xc02020"), ("blau", "0x2030c0"), ("hell", "0xe8e0d8")):
        ff("-f", "lavfi", "-i", f"color={f}:s=640x360:r=25:d=8,noise=alls=6:allf=t", *FF, o / f"{n}.mp4")
    ff("-f", "lavfi", "-i", "color=0x30b045:s=640x360:r=25:d=8,noise=alls=8:allf=t,drawbox=x=250:y=90:w=140:h=270:color=0x909090:t=fill", *FF, o / "wand.mp4")
    return o


def _mach(o, satz, *mehr):
    assert cli.main(["mach", str(o), "--vorschau", "--ohne-musik", "--ohne-bildmodell", "--ohne-nummern", *mehr, satz]) == 0
    return plan_von(o)


def _aendere(o, satz):
    assert cli.main(["aendere", str(o), "--vorschau", "--ohne-bildmodell", satz]) == 0
    p = plan_von(o)
    return p, sorted((o / "autovideomonk" / "fertig").glob("*.mp4"), key=lambda f: f.stat().st_mtime)[-1]


def _bild(p, video, nr):
    s = p["plaetze"][nr - 1]
    return bilder(video, 160, 90)[(s["von"] + s["bis"]) // 2].astype(int)


FARBE = {"rot": 0, "blau": 2}


def test_wand_und_nebeneinander(studio, monkeypatch):
    monkeypatch.setenv("MONK_OHNE_NUMMERN", "1")
    p = _mach(studio, "8 Sekunden")
    nr = {s["quelle"][:-4]: s["nr"] for s in p["plaetze"]}
    assert {"wand", "rot", "blau"} <= nr.keys()
    p, v = _aendere(studio, f"ersetze den grünen Hintergrund durch rot, Szene {nr['rot']} und {nr['blau']} nebeneinander, Szene {nr['hell']} Name: Erika Beispiel, Malerin")
    s = p["plaetze"][nr["wand"] - 1]
    assert s["hinten"]["quelle"] == "rot.mp4" and not any(x.get("hinten") for x in p["plaetze"] if x["quelle"] != "wand.mp4")
    b = _bild(p, v, nr["wand"])
    h, w = b.shape[:2]
    ecke, mitte = b[h // 4, w // 12], b[h * 3 // 4, w // 2]
    assert ecke[0] > 150 and ecke[1] < 70, ecke                              # Rot statt Grün
    assert np.ptp(mitte) < 30, mitte                                       # die Person bleibt grau, ohne grünen Schimmer
    b = _bild(p, v, nr["rot"])
    assert b[h // 2, w // 4][0] > 150 and b[h // 2, 3 * w // 4][2] > 150
    b = _bild(p, v, nr["hell"])
    assert b[int(h * .6):, :w // 2].min() < 130 and b[:h // 2].min() > 150           # Schrift nur unten links
    p, v = _aendere(studio, "Greenscreen nicht ersetzen, Namen weg")
    assert not any(x.get("hinten") or x.get("name") for x in p["plaetze"]) and _bild(p, v, nr["wand"])[h // 4, w // 12][1] > 140
    assert p["plaetze"][nr["rot"] - 1]["dazu"]                          # bleibt, bis jemand es zurücknimmt
    p, _ = _aendere(studio, f"Szene {nr['rot']} wieder allein")
    assert not p["plaetze"][nr["rot"] - 1].get("dazu")


def test_hintergrund_sagt_wenn_nichts_gruen_ist(studio, capsys):
    p = _mach(studio, "8 Sekunden")
    nr = next(s["nr"] for s in p["plaetze"] if s["quelle"] == "rot.mp4")
    cli.main(["aendere", str(studio), "--vorschau", "--ohne-bildmodell", f"Szene {nr} Hintergrund: schwarz"])
    aus = capsys.readouterr().out
    assert "keine einfarbige grüne" in aus


def test_gruene_wiese_ist_keine_wand(tmp_path):
    from monk import material
    from monk.projekt import Projekt
    r = np.random.default_rng(1)
    import cv2
    x = np.zeros((360, 640, 3), np.uint8)
    x[..., 0] = cv2.resize(r.integers(28, 70, (45, 80), np.uint8), (640, 360))
    x[..., 1], x[..., 2] = 150, cv2.resize(r.integers(60, 200, (45, 80), np.uint8), (640, 360))
    cv2.imwrite(str(tmp_path / "w.png"), cv2.cvtColor(x, cv2.COLOR_HSV2BGR))
    ff("-loop", 1, "-t", 4, "-i", tmp_path / "w.png", *FF, tmp_path / "wiese.mp4")
    clips, _ = material.einlesen(Projekt(tmp_path))
    assert zusammen.hintergrundfarbe(clips[0], 1) is None


def test_mosaik_und_blende(studio, monkeypatch):
    monkeypatch.setenv("MONK_OHNE_NUMMERN", "1")
    p = _mach(studio, "8 Sekunden, weiche Übergänge")
    p, v = _aendere(studio, "Szene 2 als Mosaik")
    d = p["plaetze"][1]["dazu"]
    assert d["art"] == "gitter" and len(d["teile"]) == 3
    b, (hh, ww) = _bild(p, v, 2), _bild(p, v, 2).shape[:2]
    farben = {tuple((b[int(hh * y), int(ww * x)] // 60).tolist()) for x in (.25, .75) for y in (.25, .75)}
    assert len(farben) >= 3


# --- Farbe ------------------------------------------------------------------------------------------
def test_vorbild(studio, tmp_path):
    from PIL import Image
    r = np.random.default_rng(2)
    warm = np.clip(np.stack([r.normal(170, 40, (90, 160)), r.normal(120, 35, (90, 160)), r.normal(70, 25, (90, 160))], -1), 0, 255).astype(np.uint8)
    Image.fromarray(warm).save(studio / "vorbild.png")
    _mach(studio, "8 Sekunden")
    p, _ = _aendere(studio, "Farben wie im Vorbild")
    assert p["auftrag"]["vorbild"]["name"] == "vorbild.png" and all(s.get("kurve") for s in p["plaetze"])
    p, _ = _aendere(studio, "ohne Vorbild")
    assert not p["auftrag"]["vorbild"] and not any(s.get("kurve") for s in p["plaetze"])
    (studio / "vorbild.png").unlink()
    with pytest.raises(MonkFehler):
        farbe.lies_vorbild(__import__("monk.projekt", fromlist=["Projekt"]).Projekt(studio), p, [], "?")


def test_kurve_steigt_immer_und_bleibt_massvoll():
    r = np.random.default_rng(4)
    for _ in range(30):
        ist, soll = (farbe.miss(np.clip(r.normal(r.uniform(20, 230), r.uniform(5, 70), (500, 3)), 0, 255)) for _ in range(2))
        k = farbe.kurve(ist, soll)
        for p in k["kanal"]:
            assert all(b[0] > a[0] and b[1] >= a[1] for a, b in zip(p, p[1:])), p
        ff("-f", "lavfi", "-i", "color=gray:s=32x32:d=0.1", "-vf", farbe.als_filter(k), "-f", "null", "-")
    kalt, warm = np.tile([60, 90, 160], (400, 1)) + r.normal(0, 20, (400, 3)), np.tile([170, 120, 70], (400, 1)) + r.normal(0, 20, (400, 3))
    k = farbe.kurve(farbe.miss(np.clip(kalt, 0, 255)), farbe.miss(np.clip(warm, 0, 255)))
    mitte = lambda i: np.interp([60, 90, 160][i] / 255, *zip(*k["kanal"][i])) * 255
    assert mitte(0) > 72 and mitte(2) < 150                    # Rot hoch, Blau herunter


# --- Ton --------------------------------------------------------------------------------------------
def _plan(n=8, sekunden=1.0):
    k = round(25 * sekunden)
    return {"fps": 25, "bilder": n * k, "plaetze": [{"nr": i + 1, "von": i * k, "bis": (i + 1) * k, "stufe": "mittel", "uebergang": "schnitt"} for i in range(n)], "auftrag": {}}


@pytest.mark.parametrize("name", klang.ARTEN)
def test_geraeusch_sitzt_auf_dem_schnitt(name):
    p = _plan()
    p["auftrag"]["geraeusche"] = [name, "jeder"]
    x = np.abs(klang.spur(p, 8 * klang.SR, .1)).max(1)
    assert x.max() <= .5
    for k in range(1, 8):
        um = x[int((k - .3) * klang.SR):int((k + .3) * klang.SR)]
        schwer = (np.arange(len(um)) * um ** 2).sum() / (um ** 2).sum() / klang.SR - .3
        assert abs(schwer) < .13 and um.max() > .05, (name, k, schwer)
    assert x[:int(.4 * klang.SR)].max() < .02                # am Anfang ist kein Schnitt


def test_nicht_auf_jedem_schnitt():
    p = _plan(12, .6)
    p["plaetze"][6]["stufe"] = "laut"
    da = klang.stellen(p, "manche")
    assert len(klang.stellen(p, "jeder")) == 11 and p["plaetze"][6]["von"] in da and all(b - a >= 1.4 * 25 for a, b in zip(da, da[1:]))


def _lied(ziel, aufbau, bpm=120):
    """Aus Bausteinen: A und B sind verschiedene Harmonien, E ist der Schluss. Je Buchstabe vier Takte."""
    sr, schlag, r = 44100, 60 / bpm, np.random.default_rng(0)
    klaenge, x = {"A": (220, 277, 330), "B": (196, 247, 294), "C": (174, 220, 262), "E": (110, 220, 330)}, []
    for teil in aufbau:
        for s in range(16):
            n = int(schlag * sr)
            t = np.arange(n) / sr
            y = .5 * np.sin(2 * np.pi * (50 if s % 4 else 60) * t) * np.exp(-t / .07) * (1.6 if s % 4 == 0 else 1)
            y += sum(.1 * np.sin(2 * np.pi * f * t) for f in klaenge[teil]) + .06 * r.normal(size=n) * np.exp(-t / .02)
            x.append(y * (1 if teil != "E" else max(0, 1 - s / 14)))
    x = np.concatenate(x).astype(np.float32)
    x.tofile(ziel.with_suffix(".f32"))
    ff("-f", "f32le", "-ar", sr, "-ac", 1, "-i", ziel.with_suffix(".f32"), ziel)
    ziel.with_suffix(".f32").unlink()


def test_lied_kuerzen(tmp_path):
    _lied(tmp_path / "lied.wav", "ABABABABE")
    m = musik.analysiere(tmp_path / "lied.wav", None, rand=True)
    (st, gleich) = musik.kuerze(tmp_path / "lied.wav", m, 30)
    (a, b), (c, d) = st
    assert gleich > .8 and abs(b - a + d - c - 30) <= 2.5 and d > m["hoerbar"][1] - .1
    assert abs((c - b) / 16 - round((c - b) / 16)) < .08              # A folgt auf A: Der Sprung ist ein Vielfaches von A und B zusammen
    assert musik.kuerze(tmp_path / "lied.wav", m, 71) is None


def test_video_endet_mit_dem_lied(studio, tmp_path):
    _lied(studio / "lied.wav", "ABABE")
    try:
        assert cli.main(["mach", str(studio), "--vorschau", "--ohne-bildmodell", "24 Sekunden, der Song soll richtig enden"]) == 0
        p = plan_von(studio)
        assert p["musik"]["passend"] and p["musik"]["folge"][-1]["bis_s"] > 38 and abs(p["bilder"] / p["fps"] - 24) <= 2.6
        assert cli.main(["aendere", str(studio), "--vorschau", "--ohne-bildmodell", "Szene 2 austauschen, mit Geräuschen auf den Schnitten"]) == 0
        assert plan_von(studio)["musik"]["passend"] and plan_von(studio)["auftrag"]["geraeusche"] == ["wusch", "manche"]
    finally:
        (studio / "lied.wav").unlink()


# --- Untertitel -------------------------------------------------------------------------------------
def test_wort_fuer_wort():
    karten = wissen._karten([[1.0, 1.3, "Heute"], [1.4, 1.9, "zeige"], [2.0, 2.4, "ich"], [2.5, 3.0, "das."]], 0, 5, 24)
    t = wissen.ass(karten, 1080, 1920, True)
    zeilen = [z for z in t.splitlines() if z.startswith("Dialogue")]
    assert len(zeilen) == 4 and all(z.count(wissen.WORTFARBE) == 1 for z in zeilen) and "0:00:01.40" in zeilen[1]
    import re
    assert {re.sub(r"\{[^}]*\}", "", z.split(",", 4)[4]) for z in zeilen} == {karten[0][2].replace("\n", r"\N")}
    assert wissen.ass(karten, 1080, 1920).count("Dialogue") == len(karten) and wissen.srt(karten)
    assert wissen.ass([(1, 2, "ohne Zeiten {x}")], 1080, 1920, True).count("Dialogue") == 1


# --- Ausschnitt -------------------------------------------------------------------------------------
def test_ausschnitt_wandert_mit(tmp_path, monkeypatch):
    from monk import material
    from monk.projekt import Projekt
    monkeypatch.setenv("MONK_OHNE_NUMMERN", "1")
    r = np.random.default_rng(5)
    import cv2
    cv2.imwrite(str(tmp_path / "g.png"), cv2.resize(r.integers(90, 130, (36, 64, 3), np.uint8), (640, 360)))
    for name, x in (("lauf", "40+t*85"), ("steht", "300+8*sin(t*3)"), ("zappelt", "280+240*sin(t*9)")):
        ff("-loop", 1, "-framerate", 25, "-t", 6, "-i", tmp_path / "g.png", "-f", "lavfi", "-i", "color=0xf0f0f0:s=60x200:r=25:d=6", "-filter_complex", f"[0][1]overlay='{x}':90", "-t", 6, *FF, tmp_path / f"{name}.mp4")
    clips = {c.name: c for c in material.einlesen(Projekt(tmp_path))[0]}
    weg = {n: material.bildweg(clips[f"{n}.mp4"], .2, 5, 9 / 16)[2] for n in ("lauf", "steht", "zappelt")}
    assert weg["lauf"] and weg["lauf"][0][1] < .25 and weg["lauf"][-1][1] > .7 and all(b[1] >= a[1] - .02 for a, b in zip(weg["lauf"], weg["lauf"][1:]))
    assert not weg["steht"] and not weg["zappelt"]
    for n in ("steht", "zappelt"):
        (tmp_path / f"{n}.mp4").unlink()
    p = _mach(tmp_path, "5 Sekunden, ein einziger Take", "--format", "9:16")
    assert json.dumps(p["plaetze"][0].get("wandert"))
    if len(p["plaetze"]) == 1 and p["plaetze"][0].get("wandert"):
        v = bilder(sorted((tmp_path / "autovideomonk" / "fertig").glob("*.mp4"))[-1])
        for i in (15, len(v) // 2, len(v) - 30):         # der Mensch bleibt im Bild
            assert (v[i].min(2) > 200).mean() > .04, i


def test_bericht_nennt_was_dazukam():
    from monk import fassung
    a = _plan(4)
    a.update(version=1, auftrag=dict(auftrag.LEER), musik={"datei": None}, format="16:9", fassung=1, groesse=[1920, 1080])
    for i, s in enumerate(a["plaetze"]):
        s.update(quelle=f"{i}.mp4", ab_s=0.0, grund="")
    b = json.loads(json.dumps(a)) | {"version": 2}
    b["plaetze"][0]["name"], b["plaetze"][1]["dazu"], b["plaetze"][2]["hinten"] = ["Erika", ""], {"art": "neben", "teile": [{"quelle": "3.mp4", "ab_s": 0}]}, {"farbe": "black"}
    t = fassung.satz(a, b)
    assert "Szene 1 mit Namen" in t and "Szene 2 mit mehreren Bildern" in t and "Szene 3 mit neuem Hintergrund" in t
    assert "nichts geändert" not in t and "Szene 1 ohne Namen" in fassung.satz(b, a)


@pytest.mark.parametrize("text, szenen", [
    ("am Anfang panzer.mp4, am Ende IMG_2034.MOV, 20 Sekunden", [("anfang", "panzer"), ("ende", "IMG_2034")]), ("10 Sekunden, nur panzer.mp4", [("ueberall", "panzer")]),
    ("der Höhepunkt ist GX010012.MP4", [("hoehepunkt", "GX010012")]),
])
def test_dateiname_mit_endung_bleibt_ein_wort(text, szenen):
    a = auftrag.regeln(text)
    assert [(s["wo"], s["suche"]) for s in a["szenen"]] == szenen and not a["unklar"]


def test_dateiname_beim_aendern():
    e = aenderung("Szene 2 durch panzer.mp4 ersetzen", (), 9)
    assert e["tausche"] == [(2, "panzer")] and not e["offen"]
    assert aenderung("ohne panzer.mp4", (), 9)["nicht_mehr"] == ["panzer"]
    assert auftrag.regeln("ersetze den grünen Hintergrund durch strand.mp4")["gruen"] == "strand.mp4"


def test_hintergrundvideo_ist_keine_eigene_szene(studio, tmp_path):
    import shutil
    [shutil.copy(studio / n, tmp_path) for n in ("wand.mp4", "rot.mp4", "blau.mp4")]
    assert cli.main(["mach", str(tmp_path), "6 Sekunden, ersetze den grünen Hintergrund durch rot.mp4", "--nur-plan", "--ohne-bildmodell"]) == 0
    p = plan_von(tmp_path)
    assert "rot.mp4" not in {s["quelle"] for s in p["plaetze"]} and any((s.get("hinten") or {}).get("quelle") == "rot.mp4" for s in p["plaetze"]), p["plaetze"]
