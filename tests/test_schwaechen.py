"""Was am Versuch mit fremden Clips aufgefallen ist: leerer Himmel, „mehr davon“, Reste nach „kein … mehr“, abgeschnittene Schrift."""
import cv2
import numpy as np
import pytest
from hilfen import bilder, ff, plan_von

from monk import cli, material, plan as pl, rendern, verstehen as vs


def aend(t, n=9):
    e = vs.aenderung(t, (), n)
    return {k: v for k, v in e.items() if v not in (None, [], {}, False) and k not in ("klar", "rat")}


class Augen:
    """Bildmodell aus Pappe: Jede Achse ist ein Inhalt"""
    ACHSEN = ("Drachen", "Himmel", "Kapelle")

    def texte(self, texte):
        aus = []
        for t in texte:
            v = np.array([.12 * (a.lower() in t.lower()) for a in self.ACHSEN] + [0.])
            aus.append(v)
        return np.array(aus, np.float32)


class Clip:
    """Clip aus Pappe: vek je halbe Sekunde"""

    def __init__(self, name, inhalte, schaerfe=400.):
        n = len(inhalte)
        self.name, self.t, self.foto, self.etiketten = name, np.arange(n) * .5 + .25, False, []
        self.info = {"dauer": n * .5, "fps": 25, "breite": 1920, "hoehe": 1080, "ton": False}
        self.vek = np.array(inhalte, np.float32)
        self.schaerfe = np.full(n, schaerfe)


# --- Leerer Himmel --------------------------------------------------------------------------------
@pytest.mark.parametrize("text,motiv", [("Drachen am Himmel", "Drachen"), ("Vogel in der Luft", "Vogel"), ("Flugzeug vor blauem Himmel", "Flugzeug"), ("Marschkapelle", "Marschkapelle"),
                                        ("blauer Himmel", None), ("Sonnenuntergang", None), ("Wolken am Himmel", None), ("Blick über das Meer", None)])
def test_motiv_vor_dem_himmel(text, motiv):
    assert pl._motiv_vor_himmel(text) == motiv


def test_leerer_himmel_ist_kein_drachen():
    a = pl.Auswahl.__new__(pl.Auswahl)
    a.augen, a.vek = Augen(), np.array([[.8, .3, 0, 0], [0, .9, 0, 0]], np.float32)
    a.t = np.zeros(2)
    mit, leer = a._naehe("Drachen am Himmel")
    assert mit > .1 and leer < mit / 4
    assert np.allclose(a._naehe("blauer Himmel"), a._sim("blauer Himmel"))        # wer Himmel will, bekommt Himmel


class Vorrat:
    def __init__(self, **s):
        self.s = s

    def gute(self, text):
        return self.s.get(text)

    def sekunden(self, g):
        return g / .8


def test_wunsch_gibt_plaetze_ab_wenn_das_material_nicht_reicht():
    slots = [(k * 50, k * 50 + 50, "mittel") for k in range(10)]           # zehn Plätze zu zwei Sekunden
    grob = {i: (t, None) for i, t in enumerate(["Drachen"] * 6 + ["Kapelle"] * 4)}
    neu, hinweise = pl._nach_vorrat(grob, slots, 25, Vorrat(Drachen=4, Kapelle=60))
    folge = [neu[i][0] for i in range(10)]
    assert folge == ["Drachen"] * 2 + ["Kapelle"] * 8                     # die Reihenfolge bleibt
    assert len(hinweise) == 1 and "Drachen" in hinweise[0] and "4 s" in hinweise[0]


def test_ohne_ersatz_bleiben_plaetze_frei():
    slots = [(k * 50, k * 50 + 50, "mittel") for k in range(6)]
    neu, hinweise = pl._nach_vorrat({4: ("Drachen", None), 5: ("Drachen", None)}, slots, 25, Vorrat(Drachen=2))
    assert neu == {5: ("Drachen", None)} and hinweise                      # am Ende gewünscht heißt: am Ende bleibt es


def test_genug_oder_unbekannt_aendert_nichts():
    slots = [(k * 50, k * 50 + 50, "mittel") for k in range(4)]
    grob = {0: ("Drachen", None), 1: ("Drachen", None), 2: ("Einhorn", None), 3: ("Einhorn", None)}
    assert pl._nach_vorrat(grob, slots, 25, Vorrat(Drachen=60)) == (grob, [])


def test_hinweise_passen_zur_letzten_fassung():
    """Nach einer Änderung setzt monk die alten Szenen wieder ein. Die Hinweise müssen das Ergebnis beschreiben, nicht den Zwischenstand"""
    szene = lambda nr, suche, **x: dict(nr=nr, von=nr * 50 - 50, bis=nr * 50, suche=suche, **x)
    plan = {"fps": 25, "plaetze": [szene(1, "Drachen", ganz=True), szene(2, "Drachen"), szene(3, None, ganz=True)],
            "hinweise": ["Anderes", pl._knapp("Drachen", 9), pl._knapp("Hund", 3), "Szene 2: " + pl.GANZ]}
    pl._szenenhinweise(plan)
    assert plan["hinweise"] == ["Anderes", pl._knapp("Drachen", 4), "Szene 1, 3: " + pl.GANZ]


# --- Mehr davon -----------------------------------------------------------------------------------
@pytest.mark.parametrize("text,wo,motiv", [
    ("mehr Marschkapelle", None, "Marschkapelle"), ("am Ende mehr Marschkapelle", "ende", "Marschkapelle"), ("noch mehr von der Katze bitte", None, "Katze"),
    ("ich will mehr Hände sehen", None, "Hände"), ("am Anfang mehr Funken", "anfang", "Funken"), ("mehr Szenen mit dem Hund", None, "Hund"),
])
def test_mehr_davon_wird_verstanden(text, wo, motiv):
    assert aend(text) == {"mehr_davon": [(wo, motiv)]}


@pytest.mark.parametrize("text", ["mehr Tempo", "mehr Kontrast", "mehr Schwung", "mehr Abwechslung", "mehr Musik", "kein Obst mehr", "mehr Korn", "mehr Schnitte", "mehr Zeit", "mehr Farbe",
                                  "mehr als 30 Sekunden", "am Anfang mehr Action", "mehr Bilder", "mehr Originalton", "Szene 3 mehr Licht", "nicht mehr so schnell", "mehr Szenen", "mehr Rot"])
def test_handwerk_ist_kein_motiv(text):
    assert "mehr_davon" not in aend(text)


@pytest.fixture
def obst(ordner):
    for f in list((ordner / "Clips").glob("*.mp4")):
        f.rename(f.with_name(f.name.replace("rot", "Obst")))
    assert cli.main(["mach", str(ordner), "16 Sekunden", "--nur-plan"]) == 0
    return ordner


def zahl(p):
    return sum(s["quelle"].startswith("Clips/Obst") for s in p["plaetze"])


def test_mehr_davon_zeigt_wirklich_mehr(obst, capsys):
    vorher = plan_von(obst)
    fest = next(s["nr"] for s in vorher["plaetze"] if not s["quelle"].startswith("Clips/Obst"))
    assert cli.main(["aendere", str(obst), f"Szene {fest} behalten"]) == 0
    assert cli.main(["aendere", str(obst), "mehr Obst", "--vorschau"]) in (0, 3)
    p, t = plan_von(obst), capsys.readouterr().out
    assert zahl(p) > zahl(vorher), t
    assert f"{zahl(p)} statt {zahl(vorher)}" in t or not zahl(vorher)
    assert p["plaetze"][fest - 1]["quelle"] == vorher["plaetze"][fest - 1]["quelle"]
    assert len(p["plaetze"]) == len(vorher["plaetze"]) and any(s["suche"] == "Obst" for s in p["auftrag"]["szenen"])


def test_mehr_davon_ohne_material_sagt_es(obst, capsys):
    assert cli.main(["aendere", str(obst), "mehr Einhorn", "--vorschau"]) == 0
    t = capsys.readouterr().out
    assert "Einhorn" in t and "nicht" in t and plan_von(obst)["version"] == 1


# --- Schrift im Bild ------------------------------------------------------------------------------
def tafel(text, x, breite=640, groesse=1.1, wandert=0, n=3):
    aus = []
    for k in range(n):
        b = np.random.default_rng(k).integers(60, 80, (360, breite), np.uint8)
        cv2.putText(b, text, (x + k * wandert, 320), cv2.FONT_HERSHEY_DUPLEX, groesse, 250, 2, cv2.LINE_AA)
        aus.append(b)
    return aus


def test_schrift_wird_gefunden_und_erfunden_wird_keine():
    z = material.schrift(tafel("GOVERNOR", 60))
    assert len(z) == 1 and z[0][0] - z[0][2] < .1 and .25 < z[0][1] < .5
    assert material.schrift(tafel("", 60)) == [] and material.schrift(tafel("GOVERNOR", 60, wandert=200)) == []
    zaun = np.full((360, 640), 90, np.uint8)
    zaun[100:200, ::14] = 230
    assert material.schrift([zaun] * 3) == []


def test_ausschnitt_schneidet_keine_schrift(tmp_path):
    from monk.projekt import Projekt
    o = tmp_path / "dreh"
    o.mkdir()
    for name, text, x in (("kurz", "GOVERNOR", 40), ("breit", "GOVERNOR GENERAL OF NEW ZEALAND", 20)):
        cv2.imwrite(str(tmp_path / f"{name}.png"), tafel(text, x, n=1, groesse=1.0)[0])
        ff("-loop", 1, "-i", tmp_path / f"{name}.png", "-t", 3, "-r", 25, "-pix_fmt", "yuv420p", o / f"{name}.mp4")
    clips = {c.name: c for c in material.einlesen(Projekt(o), None, lambda *a: None)[0]}
    lage, ganz = material.bildlage(clips["kurz.mp4"], 0, 2, 9 / 16)
    links = lage * (1 - 9 / 16 / (16 / 9))
    l, r, _ = material.schrift(tafel("GOVERNOR", 40, groesse=1.0))[0]
    assert not ganz and (r <= links + .02 or l >= links + .316 - .02 or (l >= links - .02 and r <= links + .316 + .02)), (lage, l, r)
    assert material.bildlage(clips["breit.mp4"], 0, 2, 9 / 16) == (.5, True)
    assert material.bildlage(clips["breit.mp4"], 0, 2, 16 / 9) == (.5, False)


def test_ganzes_bild_mit_weichem_rand(tmp_path):
    ff("-f", "lavfi", "-i", "color=0xF0F0F0:s=640x360:r=25:d=1", "-vf", "drawbox=0:0:40:360:0xFF0000:fill", "-pix_fmt", "yuv420p", tmp_path / "a.mp4")
    info = {"breite": 640, "hoehe": 360, "fps": 25, "dauer": 1}
    for ganz in (False, True):
        s = {"ausschnitt": .5, **({"ganz": True} if ganz else {})}
        ff("-i", tmp_path / "a.mp4", "-filter_complex", "[0:v]" + rendern._bildfilter(info, 180, 320, 25, s, 1, "x") + "[v]", "-map", "[v]", tmp_path / "b.mp4")
        m = bilder(tmp_path / "b.mp4", 36, 64)[5].astype(int)
        rot = m[32, 0, 0] - m[32, 0, 1] > 100                              # der rote Streifen ganz links ist nur im ganzen Bild zu sehen
        assert rot == ganz, m[32, 0]
