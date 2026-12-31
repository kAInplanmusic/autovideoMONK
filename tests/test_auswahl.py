"""Webausgabe, Übergänge, Spannungsbogen, bessere Aufnahmen, Farbtabellen und Varianten"""
import json

import numpy as np
import pytest
from hilfen import bilder, ff, plan_von

from monk import MonkFehler, auftrag, cli, effekte as ef, farbe, plan as pl, varianten, wissen
from monk.ff import kodierer, sonde, xfades
from monk.projekt import Projekt
from monk.verstehen import aenderung


# --- Übergänge ------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", [*ef.EIGENE, "luma"])
def test_gerechnete_uebergaenge_ohne_stoerstreifen(name, tmp_path):
    """Jeder Bildpunkt liegt zwischen altem und neuem Bild. Früher überschrieben sich die Rechenkerne gegenseitig die Zwischenwerte."""
    ziel, k = tmp_path / "x.mkv", 12
    g = f"format=yuv420p,trim=end_frame={k},setpts=PTS-STARTPTS,settb=1/30"
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30", "-f", "lavfi", "-i", "color=0x2030C0:s=640x360:r=30", "-filter_complex",
       f"[0:v]hue=s=0,{g}[alt];[1:v]{g}[neu];{ef.blende(name, k, 30, 640, 360, xfades())}", "-map", "[blende]", "-frames:v", k, "-c:v", "ffv1", ziel)
    x = bilder(ziel, 640, 360).astype(int)
    assert len(x) == k
    # Alt ist grau, Neu ist blau: Rot über Blau kommt nur durch Rechenfehler zustande
    assert (x[..., 0] - x[..., 2]).max() < 30
    anteil = [(np.abs(b - [32, 48, 192]).max(-1) < 14).mean() for b in x]
    assert anteil[0] < .2 and anteil[-1] > .7 and anteil[6] > anteil[1]


@pytest.mark.parametrize("satz, name", [("mit Tintenblende", "tinte"), ("Herz-Übergang", "herz"), ("Kachelblenden", "kacheln"), ("mit Pixel-Übergang", "pixel")])
def test_neue_uebergaenge_beim_namen(satz, name):
    assert aenderung(satz)["uebergang"] == (None, name) and auftrag.regeln("30 Sekunden, " + satz)["uebergang"] == name


@pytest.mark.parametrize("satz", ["Herz aus Holz", "Tinte auf Haut", "Nacht in der Stadt", "neon Schild", "Jalousie öffnen"])
def test_bilder_bleiben_bilder(satz):
    a = auftrag.regeln("30 Sekunden, am Anfang " + satz)
    assert a["szenen"] == [{"wo": "anfang", "suche": satz}] and not a["filter"] and not a["stil"] and a["uebergang"] == "schnitt"


# --- Spannungsbogen -------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, form", [("mit Spannungsbogen", "steigend"), ("Höhepunkt in der Mitte", "mitte"), ("Tempo in Wellen", "wellen"), ("ruhig ausklingen lassen", "ausklingend"),
                                        ("ohne Spannungsbogen", None), ("das Tempo soll langsam schneller werden", "steigend")])
def test_bogen_verstehen(satz, form):
    e = aenderung(satz)
    assert e["felder"] == {"bogen": form} and not e["offen"] and auftrag.regeln("30 Sekunden, " + satz)["bogen"] == form


def test_bogen_im_schnitt(ordner):
    laengen = {}
    for satz in ("", ", mit Spannungsbogen", ", ruhig ausklingen lassen"):
        assert not cli.main(["mach", str(ordner), "20 Sekunden" + satz, "--nur-plan", "--ohne-erfahrung"])
        p = plan_von(ordner)
        l = [(s["bis"] - s["von"]) / p["fps"] for s in p["plaetze"]]
        laengen[satz] = np.mean(l[:3]) / np.mean(l[len(l) // 2:-2])
    assert laengen[", mit Spannungsbogen"] > laengen[""] > laengen[", ruhig ausklingen lassen"]
    assert all(.4 <= pl.bogen(f, x) <= 1.8 for f in ("steigend", "mitte", "wellen", "ausklingend") for x in np.linspace(0, 1, 50)) and pl.bogen(None, .5) == 1


# --- Aufnahmen verbessern -------------------------------------------------------------------------
class _Clip:
    def __init__(self, pfad):
        self.pfad, self.name, self.info = pfad, pfad.name, sonde(pfad)


def test_rauschen_messen_und_mindern(tmp_path):
    werte = {}
    for n, r in (("sauber", 0), ("rauscht", 24)):
        ff("-f", "lavfi", "-i", "gradients=s=1920x1080:r=30:d=2:c0=0x806050:c1=0x304050:n=2:speed=0.01", "-vf", (f"noise=alls={r}:allf=t," if r else "") + "format=yuv420p",
           "-c:v", "libx264", "-preset", "ultrafast", "-crf", 8, tmp_path / f"{n}.mp4")
        c = _Clip(tmp_path / f"{n}.mp4")
        s = {"nr": 1, "von": 0, "bis": 30, "ab_s": 0, "quelle": c.name}
        plan = {"auftrag": {"verbessern": True}, "fps": 30, "groesse": [1920, 1080], "plaetze": [s]}
        werte[n] = farbe.rauschen(c, 0, 1), farbe.verbessere(plan, {c.name: c}), s
    assert werte["sauber"][0] < 1 < farbe.RAUSCHT < werte["rauscht"][0]
    assert "besser" not in werte["sauber"][2] and "nichts nötig" in werte["sauber"][1][0]
    s = werte["rauscht"][2]
    assert s["besser"][0][0] == "entrauschen" and "1 Szene vom Rauschen befreit" in werte["rauscht"][1][0]
    ff("-i", tmp_path / "rauscht.mp4", "-vf", farbe.entrausche(s["besser"][0][1]), "-c:v", "libx264", "-preset", "ultrafast", "-crf", 8, tmp_path / "danach.mp4")
    assert farbe.rauschen(_Clip(tmp_path / "danach.mp4"), .5, 1) < .7 * werte["rauscht"][0]
    plan["auftrag"]["verbessern"] = False
    assert farbe.verbessere(plan, {}) == [] and "besser" not in s


def test_verbessern_im_ganzen_ablauf(ordner):
    assert aenderung("Material verbessern")["felder"] == {"verbessern": True}
    assert not cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    assert not cli.main(["aendere", str(ordner), "Material verbessern", "--vorschau"])
    p = plan_von(ordner)
    assert p["version"] == 2 and all(s["besser"][-1][0] == "schaerfe" for s in p["plaetze"]) and sum(h.startswith("Verbessert") for h in p["hinweise"]) == 1
    assert not cli.main(["aendere", str(ordner), "Material nicht mehr verbessern", "--vorschau"])
    p = plan_von(ordner)
    assert not any(s.get("besser") for s in p["plaetze"]) and not any(h.startswith("Verbessert") for h in p["hinweise"])


# --- Farbtabellen ---------------------------------------------------------------------------------
def test_farbtabelle_aus_einem_look(ordner, capsys, tmp_path):
    assert not cli.main(["looks", str(ordner), "--lut", "super8"])
    aus, datei = capsys.readouterr().out, ordner / "KI_super8.cube"
    z = datei.read_text().split("\n")
    assert z[1] == "LUT_3D_SIZE 33" and len([x for x in z[2:] if x]) == 33 ** 3 and "nicht Korn" in aus
    # Die Tabelle macht dasselbe wie die Filter, aus denen sie entstand
    kette = ef.filterkette([f for f in ef.STIL["super8"][2]["filter"] if f[0] not in farbe.NICHT_IN_TABELLE])
    b = []
    for n, f in (("a", kette), ("b", "lut3d=KI_super8.cube")):
        import subprocess
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "gradients=s=320x180:c0=red:c1=blue:c2=yellow:n=3:seed=1", "-vf", f + ",format=rgb24", "-frames:v", "1", "-c:v", "png",
                        str(tmp_path / f"{n}.png")], check=True, cwd=ordner)
        b.append(bilder(tmp_path / f"{n}.png", 32, 18)[0].astype(int))
    assert np.abs(b[0] - b[1]).mean() < 5
    assert not cli.main(["mach", str(ordner), "8 Sekunden", "--nur-plan", "--lut", "KI_super8.cube"])


def test_farbtabelle_aus_einem_vorbild_und_ohne_farben(ordner, capsys):
    ff("-f", "lavfi", "-i", "color=0xD08040:s=320x180", "-frames:v", 1, ordner / "abend.jpg")
    assert not cli.main(["looks", str(ordner), "--lut", "abend.jpg"]) and (ordner / "KI_abend.cube").is_file()
    assert cli.main(["looks", str(ordner), "--lut", "doku"]) == 2 and "ändert keine Farben" in capsys.readouterr().err


# --- Fürs Web -------------------------------------------------------------------------------------
def test_untertitel_fuer_webseiten():
    t = wissen.vtt([(59.9996, 61.5, "A & B <c>"), (3661, 3662.25, "1,5 Liter")])
    assert t.startswith("WEBVTT\n\n") and "00:01:00.000 --> 00:01:01.500\nA &amp; B &lt;c>" in t and "01:01:01.000 --> 01:01:02.250\n1,5 Liter" in t


@pytest.mark.parametrize("satz", ["für die Webseite", "für unsere Homepage", "als WebM", "for my website"])
def test_webausgabe_verstehen(satz):
    assert auftrag.regeln("30 Sekunden, " + satz)["ausgabe"] == "web"


def test_webausgabe(ordner):
    if not kodierer("libvpx-vp9"):
        pytest.skip("FFmpeg ohne libvpx-vp9")
    assert not cli.main(["mach", str(ordner), "3 Sekunden, für die Webseite"])
    o = ordner / "autovideomonk" / "fertig"
    v, = o.glob("*_web.webm")
    assert sonde(v)["ton"] and sonde(v.with_suffix(".jpg"))["breite"] == sonde(v)["breite"]
    assert not cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    assert not cli.main(["aufraeumen", str(ordner), "--fassung", "1", "--ja"])
    assert not list(o.glob("*_v001*"))


# --- Varianten ------------------------------------------------------------------------------------
def test_varianten_bauen_messen_und_waehlen(ordner, capsys, monkeypatch):
    assert not cli.main(["varianten", str(ordner), "10 Sekunden, am Anfang rot"])
    aus = capsys.readouterr().out
    assert [p["auftrag"]["bogen"] for p in (Projekt(ordner).plan_laden(n) for n in (1, 2, 3))] == [None, "steigend", "wellen"]
    wahl = aus.split("Zur Auswahl:")[1]
    assert all(f"Fassung {n} " in wahl for n in (1, 2, 3)) and "Szenen, im Schnitt" in wahl and "Welche gefällt dir?" in wahl
    assert all(Projekt(ordner).plan_laden(n)["plaetze"][0]["suche"] == "rot" for n in (1, 2, 3))


def test_gewaehlte_variante_wird_fertig_gerechnet(ordner, monkeypatch):
    antworten = iter(["9", "2"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda _: next(antworten))
    assert not cli.main(["varianten", str(ordner), "6 Sekunden", "--anzahl", "2"])
    p = plan_von(ordner)
    assert p["version"] == 2 and p["auftrag"]["bogen"] == "steigend" and any(not f.name.endswith("_vorschau.mp4") for f in Projekt(ordner).fertige(2))


def test_gesagtes_geht_vor(ordner, capsys):
    assert not cli.main(["varianten", str(ordner), "10 Sekunden, schnell geschnitten, harte Schnitte, Höhepunkt in der Mitte"])
    n = [json.loads(f.read_text()) for f in Projekt(ordner).plaene()]
    assert {p["auftrag"]["uebergang"] for p in n} == {"schnitt"} and {p["auftrag"]["bogen"] for p in n} == {"mitte"} and len({p["auftrag"]["tempo"] for p in n}) == 1
    assert "genauso geschnitten" in capsys.readouterr().out


def test_varianten_ohne_auftrag(ordner, capsys):
    assert cli.main(["varianten", str(ordner)]) == 2 and "Es fehlt der Auftrag" in capsys.readouterr().err
    with pytest.raises(MonkFehler):
        varianten.varianten(cli.lies_befehl(["varianten", str(ordner)]))
