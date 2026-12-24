"""Bildformate und Bildrate: im Satz, als Schalter, nach der Vorschau, beim Rendern, in der Oberfläche."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from monk import auftrag, cli, fassung, gedaechtnis as gd, gestaltung as g, plan as pl, pruefen, titel, verstehen as vs, wissen
from monk.ff import sonde
from monk.projekt import Projekt
from tests.test_monk import bilder, ff, klick, ordner, plan_von, sauber  # noqa: F401  Fixtures

NEU = {"4:5": (1080, 1350), "21:9": (1920, 822), "4:3": (1440, 1080)}


def video(o, vorschau=False):
    return max((f for f in (o / "autovideomonk" / "fertig").glob("*.mp4") if ("_vorschau" in f.name) == vorschau), key=lambda f: f.stat().st_mtime)


def felder(text, *namen):
    a = auftrag.regeln(text)
    return tuple(a[k] for k in namen)


# --- Der Satz ----------------------------------------------------------------------------
@pytest.mark.parametrize("text,fmt,dauer", [
    ("4:5 für Instagram, 30 sek", "4:5", 30), ("Instagram Reel in 4:5, 30 sek", "4:5", 30), ("hochkant 4:5, 20 Sekunden", "4:5", 20), ("Ein Video im Format 4:5 vom Bau", "4:5", None),
    ("im Seitenverhältnis 4:5", "4:5", None), ("4:5-Format, 20 sek", "4:5", 20), ("vier zu fünf, 20 Sekunden", "4:5", 20), ("4 zu 5, 20 Sekunden", "4:5", 20), ("4x5 für den Feed", "4:5", None),
    ("30 Sekunden in 1080x1350", "4:5", 30), ("20 sek für den Instagram-Feed", "4:5", 20), ("Insta Feed, 20 sek", "4:5", 20), ("Instagram-Beitrag 30 Sekunden", "4:5", 30), ("hochkant für den Instagram-Feed", "4:5", None),
    ("quadratisch für den Instagram-Feed", "1:1", None), ("Querformat für den Instagram Feed", "16:9", None), ("1:1 für den Feed", "1:1", None),
    ("21:9, 20 Sekunden", "21:9", 20), ("Breitbild 1 Minute", "21:9", 60), ("Cinemascope, 20 sek", "21:9", 20), ("im Kinoformat", "21:9", None), ("Breitbild 16:9", "16:9", None), ("2.39:1, 30 sek", "21:9", 30), ("2,35:1", "21:9", None),
    ("21:9 für YouTube", "21:9", None), ("4:3 bitte", "4:3", None), ("4:3 wie früher im Fernsehen, 20 sek", "4:3", 20),
    ("16:9 für Instagram", "16:9", None), ("9:16", "9:16", None), ("1:1", "1:1", None), ("hochkant", "9:16", None), ("Querformat", "16:9", None), ("Instagram, 30 sek", "9:16", 30), ("Instagram Story", "9:16", None),
    ("statt 16:9 lieber 4:5", "4:5", None), ("4:5 statt 16:9", "4:5", None), ("nicht 4:5 sondern 21:9", "21:9", None), ("erst 16:9, nein doch 4:5", "4:5", None), ("nicht 16:9", "9:16", None), ("nicht 4:5", None, None), ("wie ein Kinofilm, 20 sek", None, 20),
    ("4:5 - 30 Sekunden", "4:5", 30), ("16:9 - 30 Sekunden", "16:9", 30),
    # Uhrzeiten, Längen, Spielstände und Maßstäbe sind kein Format
    ("1:30 lang", None, 90), ("4:05", None, 245), ("4:05 lang, 4:5", "4:5", 245), ("16:09 lang", None, 969), ("2:39", None, 159), ("21:09", None, 1269), ("9:16 Minuten lang", None, 556),
    ("Abfahrt um 9:16 Uhr", None, None), ("Szene 4: 5 Sekunden", None, None), ("das Tor zum 3:2, 20 Sekunden", None, 20), ("das Tor zum 4:3, 20 Sekunden", None, 20), ("Modell im Maßstab 1:5", None, None),
])
def test_format_im_satz(text, fmt, dauer):
    a = auftrag.regeln(text)
    assert a["format"] == fmt and (dauer is None or a["dauer_s"] == dauer), (a["format"], a["dauer_s"])
    assert not any(re.search(r"feed|beitrag|format|breitbild|scope|verhältnis|\d", s["suche"], re.I) for s in a["szenen"] if "Maßstab" not in text)
    assert not a["unklar"] and not a["meiden"]


@pytest.mark.parametrize("text,fremd,nah,dauer", [
    ("im Format 3:2, 20 sek", "3:2", "4:3", 20), ("3:2, 20 sek", "3:2", "4:3", 20), ("2:1 Format, 20 Sekunden", "2:1", "16:9", 20), ("Seitenverhältnis 16:10, 20 sek", "16:10", "16:9", 20),
    ("3:4 für Instagram", "3:4", "4:5", None), ("20 Sekunden in 1.85:1", "1.85:1", "16:9", 20), ("Format 9:21", "9:21", "9:16", None)])
def test_unmoegliches_format_wird_gesagt(text, fremd, nah, dauer):
    worte = []
    a, _ = auftrag.verstehe(text, melde=worte.append)
    assert a["format"] == nah and a["dauer_s"] == dauer and not a["szenen"]
    assert len(worte) == 1 and fremd in worte[0] and nah in worte[0]


@pytest.mark.parametrize("text,soll", [
    ("mit 60 fps", 60), ("60fps, 30 sek", 60), ("60 Bilder pro Sekunde", 60), ("in 24 fps", 24), ("mit 50 Bildern je Sekunde, 20 sek", 50), ("sechzig Bilder pro Sekunde", 60), ("Bildrate 50", 50),
    ("30 frames pro sekunde", 30), ("23,976 fps", 24), ("29.97 fps", 30), ("in 1080p60", 60), ("in 4k60", 60), ("nicht 30 sondern 60 fps", 60), ("keine 60 fps", None), ("mit 60 fps gefilmt", None), ("meine Clips sind mit 60 fps", None), ("20 Sekunden", None)])
def test_bildrate_im_satz(text, soll):
    a = auftrag.regeln(text)
    assert a["fps"] == soll and not a["szenen"] and not a["unklar"] and not a["meiden"], a


def test_bildrate_reisst_nichts_mit():
    a = auftrag.regeln("30 sek mit 60 fps in 4:5, am Anfang die Werkstatt, in 4k")
    assert (a["dauer_s"], a["fps"], a["format"], a["aufloesung"]) == (30, 60, "4:5", 2160) and a["szenen"] == [{"wo": "anfang", "suche": "Werkstatt"}]
    assert felder("in 4k60", "aufloesung", "fps") == (2160, 60) and felder("in 1080p60", "aufloesung", "fps") == (1080, 60)


def test_unmoegliche_bildrate_wird_gesagt():
    for text, nah in (("120 fps, 20 sek", 60), ("mit 48 Bildern pro Sekunde", 50), ("12 fps", 24), ("mit mehr fps", None)):
        worte = []
        a, _ = auftrag.verstehe(text, melde=worte.append)
        assert a["fps"] == nah and len(worte) == 1 and "24, 25, 30, 50" in worte[0] and not a["szenen"], (text, a, worte)


def test_titel_schluckt_das_format_nicht():
    for text in ("Titel Neubau in 4:5", "20 sek, Titel Neubau 4:5", "Titel Neubau im Format 4:5"):
        assert felder(text, "titel", "format") == ("Neubau", "4:5"), text
    assert felder("Titel Neubau mit 60 fps", "titel", "fps") == ("Neubau", 60)
    assert felder('Titel "Sieg in 4:5"', "titel", "format") == ("Sieg in 4:5", None)


# --- Änderung nach der Vorschau ------------------------------------------------------------
@pytest.mark.parametrize("text,soll,laenge", [
    ("in 4:5", {"format": "4:5"}, None), ("Format 4:5", {"format": "4:5"}, None), ("mach es in 21:9", {"format": "21:9"}, None), ("lieber Breitbild", {"format": "21:9"}, None), ("4:5 für Instagram", {"format": "4:5"}, None),
    ("fürs Insta-Feed", {"format": "4:5"}, None), ("in 4:5 und 4K", {"format": "4:5", "aufloesung": 2160}, None), ("4:5 in 4K", {"format": "4:5", "aufloesung": 2160}, None),
    ("30 Sekunden in 4:5", {"format": "4:5"}, ("auf", 30)), ("30 Sekunden hochkant", {"format": "9:16"}, ("auf", 30)), ("statt 16:9 lieber 4:5", {"format": "4:5"}, None),
    ("mit 60 fps", {"fps": 60}, None), ("60 Bilder pro Sekunde", {"fps": 60}, None), ("in 24 fps, 30 Sekunden lang", {"fps": 24}, ("auf", 30)), ("4:05 lang", {}, ("auf", 245)), ("auf 12 Sekunden kürzen", {}, ("auf", 12)), ("30 Sekunden schneller", {}, ("auf", 30))])
def test_format_als_aenderung(text, soll, laenge):
    e = vs.aenderung(text)
    assert e["felder"] == soll and e["laenge"] == laenge and not e["offen"], e


def test_aenderung_verliert_nichts_neben_dem_format():
    assert vs.aenderung("schneller in 4:5")["tempo"] and vs.aenderung("schneller in 4:5")["felder"] == {"format": "4:5"}
    e = vs.aenderung("in 4:5 ohne Musik")
    assert e["felder"] == {"format": "4:5", "ohne_musik": True}
    assert vs.aenderung("in 4:5 dunkler")["filter"] and vs.aenderung("in 4:5 dunkler")["felder"] == {"format": "4:5"}
    e = vs.aenderung("4:5 mit dem roten Bagger")            # was monk nicht versteht, sagt es
    assert e["offen"] and "roten Bagger" in e["rat"][e["offen"][0]][0]
    for x in ("4:5 wäre besser", "können wir 4:5 probieren", "16:9 zu 4:5 ändern", "noch eine Version in 4:5", "in 4:5 umwandeln"):
        assert vs.aenderung(x)["felder"] == {"format": "4:5"} and not vs.aenderung(x)["offen"], x
    assert "ganze Video" in vs.aenderung("Szene 3 in 4:5")["rat"]["Szene 3 in 4:5"][0]
    assert not vs.aenderung("4 zu 5 tauschen")["felder"]
    e = vs.aenderung('Titel "Sieg in 4:5"')
    assert e["titel"] == "Sieg in 4:5" and not e["felder"]


@pytest.mark.parametrize("text,sagt,rat", [("in 3:2", "3:2", "Format 4:3"), ("Format 2:1", "2:1", "Format 16:9"), ("30 Sekunden im Format 3:2", "30 Sekunden im Format 3:2", "Format 4:3"), ("120 fps", "120", "mit 60 fps")])
def test_unmoegliche_aenderung_bietet_das_naechste_an(text, sagt, rat):
    e = vs.aenderung(text)
    grund, a, b = e["rat"][e["offen"][0]]
    assert sagt in grund and a == rat and not e["felder"] and not e["laenge"]
    assert all(vs.verstanden(vs.aenderung(x)) for x in (a, b))


# --- Sprachmodell ----------------------------------------------------------------------------
def test_sprachmodell_ueberstimmt_das_genannte_format_nicht(monkeypatch):
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(auftrag, "chat", lambda *a, **k: {"format": "9:16", "fps": 25})
    a, wer = auftrag.verstehe("4:5 für Instagram mit 60 fps", melde=lambda *_: None)
    assert wer == "Sprachmodell" and (a["format"], a["fps"]) == ("4:5", 60)
    for f in NEU:
        assert auftrag.pruefe({"format": f})["format"] == f and f in auftrag.ANWEISUNG
    assert auftrag.pruefe({"format": "3:2", "fps": 61})["format"] is None and auftrag.pruefe({"fps": 61})["fps"] is None and auftrag.pruefe({"fps": 50})["fps"] == 50


# --- Maße, Ränder, Kleinigkeiten --------------------------------------------------------------
def test_masse_sind_gerade_und_stimmen():
    for f, soll in NEU.items():
        assert tuple(pl.masse(f)) == soll and tuple(pl.masse(f, 2160)) == tuple(2 * x for x in soll)
    for f in pl.MASSE:
        for x in (pl.masse(f), pl.masse(f, 2160)):
            b, h = map(int, f.split(":"))
            assert not x[0] % 2 and not x[1] % 2 and x[0] / x[1] == pytest.approx(b / h, rel=.002)
        assert max(pl.masse(f)) <= 1920 < max(pl.masse(f, 2160))       # daran hängt, was als 4K gilt


@pytest.mark.parametrize("fmt", list(pl.MASSE))
@pytest.mark.parametrize("text", ["DREHTAG", "Richtfest bei Familie Schönberger", "Donaudampfschifffahrtsgesellschaft"])
def test_titel_passt_in_jedes_format(fmt, text):
    b, h = pl.masse(fmt)
    p = {"bilder": 300, "fps": 25, "groesse": [b, h], "auftrag": {"titel": text, "abspann": "Danke", "stil": None}}
    for rolle, bild, x, y, *_ in titel.schilder(p, b, h):
        x0, y0, x1, y1 = bild.getbbox()
        assert 0 <= x + x0 and x + x1 <= b and 0 <= y + y0 and y + y1 <= h
        frei = g.FREI_HOCH if fmt == "9:16" else g.FREI_SONST       # nur Reels haben Knöpfe über dem Bild
        assert y + y1 <= h * (1 - frei[1]) + 25 and y + y0 >= h * frei[0] - 25
        assert abs(x + (x0 + x1) / 2 - b * (1 + frei[2] - frei[3]) / 2) < 12


def test_kinobalken_nicht_doppelt():
    hoehe = lambda b, h: g.balken({"auftrag": {"balken": 2.39}, "groesse": [b, h]}, h)
    assert hoehe(1920, 1080) == round(1080 * (1 - 16 / 9 / 2.39) / 2) and hoehe(320, 180)
    assert not hoehe(1920, 822) and not hoehe(3840, 1644) and not hoehe(1080, 1350) and not hoehe(1080, 1920) and not hoehe(1080, 1080)
    assert not hoehe(1440, 1080)        # in 4:3 bliebe sonst fast nur Schwarz


def test_kontaktbogen_kennt_die_formen():
    zelle = {f: g.ZELLE[pruefen.bogenform(*pl.MASSE[f])] for f in pl.MASSE}
    for f, (b, h) in zelle.items():
        assert b / h == pytest.approx(pl.MASSE[f][0] / pl.MASSE[f][1], rel=.02), f
    assert set(g.ZELLE) == set(g.SPALTEN) and all(320 * 3 <= g.SPALTEN[k] * b <= 1000 for k, (b, _) in g.ZELLE.items() if k != "hochkant")


def test_gedaechtnis_kennt_alle_formate():
    art = {f: gd.kontext({}, 30, f)["format"] for f in pl.MASSE}
    assert art == {"16:9": "quer", "21:9": "quer", "4:3": "quer", "9:16": "hochkant", "4:5": "hochkant", "1:1": "quadrat"}
    assert set(fassung.FORMAT) == set(pl.MASSE) and len(set(fassung.FORMAT.values())) == len(pl.MASSE)


def test_untertitel_bleiben_im_bild(tmp_path):
    from monk.projekt import Projekt
    t = "Wir haben wochenlang gemeinsam mit unserem Nachbarn am großen Holzrahmen gearbeitet"
    from types import SimpleNamespace as N
    for fmt in pl.MASSE:
        b, h = (x // 2 for x in pl.masse(fmt))
        c = N(name="a", gesprochen=[{"von": 0, "bis": 6, "text": t}])
        z = wissen.untertitel({"fps": 25, "groesse": pl.masse(fmt), "plaetze": [{"von": 0, "bis": 150, "quelle": "a", "ab_s": 0, "originalton": True}]}, [c])
        (tmp_path / "u.ass").write_text(wissen.ass(z, b, h), encoding="utf-8")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={b // 2 * 2}x{h // 2 * 2}:r=1:d=5", "-vf", "ass=u.ass", "-pix_fmt", "gray", "-f", "rawvideo", "x.gray"], cwd=tmp_path, check=True)
        x = np.fromfile(tmp_path / "x.gray", np.uint8).reshape(-1, h // 2 * 2, b // 2 * 2).max(0) > 128
        spalten, zeilen = np.flatnonzero(x.any(0)), np.flatnonzero(x.any(1))
        assert spalten[0] > b * .03 and spalten[-1] < b * .97, fmt
        assert zeilen[-1] < h * (.78 if fmt == "9:16" else .96) and (fmt == "9:16" or zeilen[-1] > h * .85), fmt


# --- Schalter --------------------------------------------------------------------------------
def test_schalter_kennt_formate_und_sagt_nein_auf_deutsch(capsys):
    for f in pl.MASSE:
        assert cli.parser().parse_args(["mach", "x", "--format", f]).format == f and cli.parser().parse_args(["aendere", "x", "--format", f]).format == f
    assert cli.parser().parse_args(["mach", "x", "--fps", "60"]).fps == 60
    for a, worte in ((["--format", "3:2"], ("3:2", "4:3")), (["--fps", "48"], ("48", "50"))):
        with pytest.raises(SystemExit):
            cli.parser().parse_args(["mach", "x", *a])
        aus = capsys.readouterr().err
        assert all(w in aus for w in worte) and "invalid" not in aus


# --- Rendern -----------------------------------------------------------------------------------
@pytest.fixture
def quadrate(tmp_path):
    """Weißes Quadrat in der Mitte, in Quer-, Hoch- und altem Fernsehformat: Bleibt es quadratisch, ist nichts verzerrt."""
    for n, b, h in (("wagen", 1280, 720), ("leiter", 720, 1280), ("ofen", 640, 480)):
        k = min(b, h) // 3
        ff("-f", "lavfi", "-i", f"color=0x204060:s={b}x{h}:r=25:d=6,drawbox={(b - k) // 2}:{(h - k) // 2}:{k}:{k}:white:fill", "-c:v", "libx264", "-preset", "ultrafast", tmp_path / f"{n}.mp4")
    return tmp_path


@pytest.mark.parametrize("fmt", list(NEU))
def test_neues_format_echt_gerendert(quadrate, fmt):
    assert cli.main(["mach", str(quadrate), f"9 Sekunden in {fmt}, am Anfang Wagen, dann Leiter, am Ende Ofen", "--ohne-erfahrung"]) in (0, 3)
    p, v = plan_von(quadrate), video(quadrate)
    i = sonde(v)
    assert (i["breite"], i["hoehe"]) == NEU[fmt] == tuple(p["groesse"]) and p["format"] == fmt
    b, h = (x // 6 * 2 for x in NEU[fmt])
    x = bilder(v, b, h)
    quellen = set()
    for s in p["plaetze"]:
        w = x[(s["von"] + s["bis"]) // 2].mean(2) > 235          # der weiche Rand neben Hochkantclips ist dunkler
        zeile, spalte = w.any(1).sum(), w.any(0).sum()
        assert spalte / zeile == pytest.approx(1 * (b / h) / (NEU[fmt][0] / NEU[fmt][1]), abs=.05), (fmt, s["quelle"])
        assert abs(np.flatnonzero(w.any(1)).mean() - (h - 1) / 2) < 3
        quellen.add(s["quelle"])
    assert len(quellen) == 3
    ber = json.loads(next((quadrate / "autovideomonk" / "berichte").glob("*.json")).read_text())
    assert next(q for q in ber["punkte"] if q["was"] == "Bildgröße")["ok"]


def test_vorschau_behaelt_das_verhaeltnis(quadrate):
    for fmt, soll in (("4:5", (512, 640)), ("21:9", (640, 274)), ("4:3", (640, 480))):
        assert cli.main(["mach", str(quadrate), "3 Sekunden", "--format", fmt, "--vorschau"]) in (0, 3)
        i = sonde(video(quadrate, True))
        assert (i["breite"], i["hoehe"]) == soll


def test_endpruefung_merkt_falsche_bildgroesse(quadrate):
    assert cli.main(["mach", str(quadrate), "3 Sekunden in 4:5", "--vorschau"]) in (0, 3)
    p, v = plan_von(quadrate), video(quadrate, True)
    falsch, gestaucht = v.with_name("falsch_vorschau.mp4"), v.with_name("gestaucht_vorschau.mp4")
    ff("-i", v, "-vf", "scale=640:360,setsar=1", falsch)
    ff("-i", v, "-vf", "setsar=4/3", gestaucht)
    punkt = lambda f, plan: next(q for q in pruefen.pruefe_video(Projekt(quadrate), plan, f, {"schlaege": []})["punkte"] if q["was"] == "Bildgröße")["ok"]
    assert punkt(v, p) and not punkt(falsch, p) and not punkt(gestaucht, p)


def test_kino_look_im_breitbild_ohne_balken(quadrate):
    assert cli.main(["mach", str(quadrate), "3 Sekunden in 21:9 im Kino-Look", "--vorschau", "--ohne-nummern"]) in (0, 3)
    p = plan_von(quadrate)
    assert p["auftrag"]["stil"] == "cinematic" and p["auftrag"]["balken"] and p["format"] == "21:9"
    x = bilder(video(quadrate, True), 32, 14)[10].mean((1, 2))
    assert x[0] > 25 and x[-1] > 25


def test_format_wechsel_nach_der_vorschau(quadrate, capsys):
    klick(quadrate / "lied.wav", dauer=20)
    assert cli.main(["mach", str(quadrate), "8 Sekunden", "--vorschau"]) in (0, 3)
    a = plan_von(quadrate)
    assert cli.main(["aendere", str(quadrate), "in 4:5", "--vorschau"]) in (0, 3)
    b = plan_von(quadrate)
    kern = lambda p: [(s["von"], s["bis"], s["quelle"], s["ab_s"]) for s in p["plaetze"]]
    assert b["version"] == a["version"] + 1 and b["groesse"] == [1080, 1350] and kern(a) == kern(b)
    assert "4:5" in capsys.readouterr().out.splitlines()[-1]
    assert cli.main(["render", str(quadrate), "--aufloesung", "4k", "--ziel", "schnell"]) in (0, 3)
    i = sonde(video(quadrate))
    assert (i["breite"], i["hoehe"]) == (2160, 2700)
    assert cli.main(["aendere", str(quadrate), "--format", "21:9", "--vorschau"]) in (0, 3)
    assert plan_von(quadrate)["groesse"] == [3840, 1644]


def test_alte_plaene_laufen_weiter(quadrate):
    """Pläne von früher kennen weder fps im Auftrag noch neue Formate."""
    assert cli.main(["mach", str(quadrate), "4 Sekunden quer", "--vorschau"]) in (0, 3)
    p = plan_von(quadrate)
    del p["auftrag"]["fps"]
    (quadrate / "p.json").write_text(json.dumps(p))
    assert cli.main(["render", str(quadrate), "--plan", str(quadrate / "p.json"), "--vorschau"]) in (0, 3)
    assert cli.main(["aendere", str(quadrate), "in 4:5", "--vorschau"]) in (0, 3)
    assert plan_von(quadrate)["groesse"] == [1080, 1350]


# --- Bildrate ----------------------------------------------------------------------------------
def _rate(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=r_frame_rate,avg_frame_rate", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout
    return r.strip().strip(",").split(",")


@pytest.mark.parametrize("fps", [24, 60])
def test_bildrate_echt_gerendert(ordner, fps, capsys):
    assert cli.main(["mach", str(ordner), f"6 Sekunden mit {fps} fps, mit weichen Übergängen", "--vorschau"]) == 0
    p, v = plan_von(ordner), video(ordner, True)
    assert p["fps"] == fps and p["bilder"] == 6 * fps == len(bilder(v)) and _rate(v) == [f"{fps}/1"] * 2
    assert ("weniger Bilder" in capsys.readouterr().out) == (fps == 60)          # die meisten Clips haben 25 oder 30


def test_bildrate_wechseln_behaelt_schnitt_und_takt(ordner, capsys):
    assert cli.main(["mach", str(ordner), "10 Sekunden", "--vorschau"]) == 0
    a = plan_von(ordner)
    assert a["fps"] in (25, 30) and a["auftrag"]["fps"] is None
    for wunsch, fps in (("mit 60 fps", 60), ("in 24 fps", 24)):
        assert cli.main(["aendere", str(ordner), wunsch, "--vorschau"]) == 0        # 0: auch die Schnitte liegen noch auf dem Schlag
        b = plan_von(ordner)
        assert b["fps"] == fps and b["bilder"] == 10 * fps and [s["quelle"] for s in a["plaetze"]] == [s["quelle"] for s in b["plaetze"]]
        assert all(abs(x["von"] / a["fps"] - y["von"] / fps) < .05 and x["ab_s"] == y["ab_s"] for x, y in zip(a["plaetze"], b["plaetze"]))
        satz = capsys.readouterr().out.splitlines()[-1]
        assert f"{fps} Bilder je Sekunde" in satz and "gleich geblieben" in satz, satz


# --- Gespräch und Oberfläche ---------------------------------------------------------------------
def test_gespraech_bietet_die_neuen_formate(ordner):
    from monk.gespraech import Gespraech
    for antwort, soll, art in (("4", "4:5", None), ("5", "21:9", None), ("4:5", "4:5", None), ("4:3", "4:3", None), ("21:9", "21:9", None), ("3:2", "4:3", None), ("3", "1:1", None), ("1", "9:16", "reel"), ("Instagram", "9:16", None), ("breitbild", "21:9", None)):
        aus = []
        x = Gespraech(str(ordner), True, ein=lambda _: antwort, aus=lambda t="": aus.append(t))
        x.p, x.art = Projekt(ordner), None
        x._f_zweck()
        assert (x.au["format"], x.art) == (soll, art), antwort
        assert soll in x.zusammenfassung() or soll in ("1:1", "9:16")
        if antwort == "3:2":
            assert any("3:2" in t and "4:3" in t for t in aus)


def test_oberflaeche_waehlt_format():
    from monk import app
    html = (Path(app.__file__).parent / "app.html").read_text(encoding="utf-8")
    assert "Fotos" in re.search(r'id="hochladen">([^<]+)<', html)[1]
    werte = re.findall(r'name="format" value="([\d:]+)"', html)
    assert sorted(werte) == sorted(pl.MASSE)
    assert all(vs.aenderung(f"Format {f}")["felder"] == {"format": f} for f in werte)


def test_oberflaeche_kennt_das_format_jeder_fassung(quadrate):
    from monk import app
    assert cli.main(["mach", str(quadrate), "3 Sekunden in 4:5", "--vorschau"]) in (0, 3)
    assert app.projekt_stand("x", Projekt(quadrate))["fassungen"][-1]["format"] == "4:5"
