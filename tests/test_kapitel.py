"""Kapitel: verstehen, aufteilen, bauen, ändern, Marken in der Datei. Die Clips sind einfarbig, damit sich nachmessen lässt, was in welchem Kapitel zu sehen ist."""
import json
import re
import subprocess
import zipfile

import pytest
from hilfen import bilder, klick, plan_von
from test_gespraech import spiele

from monk import MonkFehler, aufraeumen, auftrag, cli, drehbuch, formate, kapitel as kap
from monk.projekt import Projekt
from monk.verstehen import aenderung

OHNE = ["--ohne-musik", "--ohne-bildmodell", "--ohne-nummern"]


def kurz(kapitel):
    """[(Titel, Bilder, übrige Angaben)]"""
    return [(k["titel"], [s["suche"] for s in k["szenen"]], {a: b for a, b in k.items() if a not in ("titel", "szenen")}) for k in kapitel]


# --- Verstehen --------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, soll, dauer", [
    ("Kapitel 1: Werkstatt, Kapitel 2: das Fest, 3 Minuten", [("Werkstatt", ["Werkstatt"], {}), ("Das Fest", ["Fest"], {})], 180),
    ("Kapitel 1: Werkstatt, 40 Sekunden, ruhig, Kapitel 2: Fest, 1 Minute", [("Werkstatt", ["Werkstatt"], {"dauer_s": 40, "tempo": .65}), ("Fest", ["Fest"], {"dauer_s": 60})], None),
    ("2 Minuten, drei Kapitel: Anfahrt, Werkstatt und Fest", [("Anfahrt", ["Anfahrt"], {}), ("Werkstatt", ["Werkstatt"], {}), ("Fest", ["Fest"], {})], 120),
    ("Doku mit den Kapiteln Anfahrt und Fest, 4 Minuten", [("Anfahrt", ["Anfahrt"], {}), ("Fest", ["Fest"], {})], 240),
    ("Kapitel: Anfahrt (20 Sekunden), Werkstatt (40 Sekunden, Drehbank, Funken)", [("Anfahrt", ["Anfahrt"], {"dauer_s": 20}), ("Werkstatt", ["Drehbank", "Funken"], {"dauer_s": 40})], None),
    ("erstes Kapitel Anfahrt, zweites Kapitel Montage, letztes Kapitel Fest", [("Anfahrt", ["Anfahrt"], {}), ("Montage", ["Montage"], {}), ("Fest", ["Fest"], {})], None),
    ("in Kapitel 1 die Werkstatt, in Kapitel 2 das Fest, 90 Sekunden", [("Die Werkstatt", ["Werkstatt"], {}), ("Das Fest", ["Fest"], {})], 90),
    ("Kapitel:\n- Anfahrt\n- Hände und Füße, 40 Sekunden\n- Fest\n2 Minuten", [("Anfahrt", ["Anfahrt"], {}), ("Hände und Füße", ["Hände und Füße"], {"dauer_s": 40}), ("Fest", ["Fest"], {})], 120),
    ("Kapitel 1: \"Der Weg\" mit der Straße, Kapitel 2: \"Das Ziel\"", [("Der Weg", ["Straße"], {}), ("Das Ziel", [], {})], None),
    ("Teil 1: Anfahrt, Teil 2: Fest", [("Anfahrt", ["Anfahrt"], {}), ("Fest", ["Fest"], {})], None),
    ("3 Minuten, in 3 Kapitel aufteilen", [("Kapitel 1", [], {}), ("Kapitel 2", [], {}), ("Kapitel 3", [], {})], 180),
    ("3 minutes, chapter 1: workshop, chapter 2: the party", [("Workshop", ["workshop"], {}), ("The party", ["party"], {})], 180),
    ("Kapitel 1 (Anfahrt), Kapitel 2 (Werkstatt), 2 Minuten", [("Anfahrt", ["Anfahrt"], {}), ("Werkstatt", ["Werkstatt"], {})], 120),
    ("Erst Kapitel Anfahrt, dann Kapitel Werkstatt, dann Kapitel Fest", [("Anfahrt", ["Anfahrt"], {}), ("Werkstatt", ["Werkstatt"], {}), ("Fest", ["Fest"], {})], None),
    ("5 minutes with chapters intro, build and finale", [("Intro", ["intro"], {}), ("Build", ["build"], {}), ("Finale", ["finale"], {})], 300),
    ("Kapitel 1: Anfahrt, Kapitel 2: Werkstatt, mit Song1.mp3", [("Anfahrt", ["Anfahrt"], {}), ("Werkstatt", ["Werkstatt"], {})], None),
    ("three chapters: arrival, workshop and party, 2 minutes", [("Arrival", ["arrival"], {}), ("Workshop", ["workshop"], {}), ("Party", ["party"], {})], 120),
])
def test_aufbau_im_ersten_satz(text, soll, dauer):
    a = auftrag.regeln(text)
    assert kurz(a["kapitel"]) == soll
    assert a["dauer_s"] == dauer and not a["unklar"] and ("mp3" in text or not a["szenen"])


def test_was_fuers_ganze_video_gilt_bleibt_dort():
    a = auftrag.regeln("Kapitel 1: Werkstatt, Kapitel 2: Fest, 3 Minuten, hochkant, am Ende das Logo")
    assert a["format"] == "9:16" and a["dauer_s"] == 180 and a["szenen"][0]["wo"] == "ende"
    a = auftrag.regeln("three chapters: arrival, workshop and party, black and white")
    assert [k["titel"] for k in a["kapitel"]] == ["Arrival", "Workshop", "Party"] and a["filter"]
    a = auftrag.regeln("drei Kapitel: Anfahrt, Werkstatt und Fest, warmer Look, insgesamt 2 Minuten")
    assert [k["titel"] for k in a["kapitel"]] == ["Anfahrt", "Werkstatt", "Fest"] and a["filter"] and a["dauer_s"] == 120


def test_kapiteltitel_abschalten():
    a = auftrag.regeln("Kapitel: rot, blau, ohne Kapiteltitel")
    assert not a["kapiteltitel"] and len(a["kapitel"]) == 2 and auftrag.regeln("Kapitel: rot, blau")["kapiteltitel"]


@pytest.mark.parametrize("text", ["2 Minuten, mit Kapiteln", "2 minutes with chapters", "2 Minuten mit Kapitelmarken für YouTube", "2 Minuten mit Kapiteln für YouTube", "mit Kapiteln bitte, 2 Minuten"])
def test_ohne_namen_wird_nachgefragt_statt_geraten(text):
    a = auftrag.regeln(text)
    assert not a["kapitel"] and a["dauer_s"] == 120 and a["unklar"] == [kap.OHNE_NAMEN]
    assert "Kapitel: Anfahrt" in formate.absage(a["unklar"][0])


@pytest.mark.parametrize("text", ["Titel \"Kapitel 1: Der Weg\", 30 Sekunden", "30 Sekunden, der zweite Teil ruhiger", "30 Sekunden Werkstatt", "ohne Kapitel, 30 Sekunden"])
def test_kein_aufbau_gemeint(text):
    assert not auftrag.regeln(text)["kapitel"] and auftrag.regeln(text)["dauer_s"] == 30


def test_in_worten_versteht_monk_wieder():
    k = auftrag.regeln("Kapitel 1: Werkstatt (40 Sekunden, Drehbank, Hände in Zeitlupe), Kapitel 2: \"Und dann?\", Kapitel 3: Fest")["kapitel"]
    assert auftrag.regeln(kap.in_worten(k))["kapitel"] == k


def test_kapitel_vom_sprachmodell():
    assert kap.gueltig([{"titel": "A", "szenen": ["x", {"suche": "y", "effekt": "quatsch"}], "dauer_s": 20}, "B", {"szenen": ["z"]}, 3, {"titel": "C", "dauer_s": True}]) == [
        {"titel": "A", "szenen": [{"suche": "x"}, {"suche": "y"}], "dauer_s": 20.0}, {"titel": "B", "szenen": [{"suche": "B"}]}, {"titel": "C", "szenen": [{"suche": "C"}]}]
    assert kap.gueltig("Unsinn") == []


# --- Zeit aufteilen --------------------------------------------------------------------------------
def test_laengen():
    k = lambda *d: [{"titel": "x", "szenen": [], **({"dauer_s": x} if x else {})} for x in d]
    assert kap.laengen(k(0, 0, 0), 90) == [30, 30, 30]
    assert kap.laengen(k(20, 0, 0), 90) == [20, 35, 35]
    assert kap.laengen(k(20, 40), 30) == [10, 20] and kap.passt_nicht(k(20, 40), 30) and not kap.passt_nicht(k(20, 40), 60)
    assert sum(kap.laengen(k(50, 50, 0), 60)) == pytest.approx(60) and min(kap.laengen(k(50, 50, 0), 60)) >= kap.MIN_S
    assert kap.gesamtlaenge(k(20, 40), 1000) == 60 and kap.gesamtlaenge(k(0, 0, 0, 0), 1000) == 120 and kap.gesamtlaenge(k(0, 0), 50) == 40
    with pytest.raises(MonkFehler, match="zu kurz"):
        kap.beginne(k(0, 0, 0), 4)


# --- Bauen ------------------------------------------------------------------------------------------
def _mach(o, satz, *mehr, vorschau=True):
    cli.main(["mach", str(o), *(["--vorschau"] if vorschau else []), *(mehr or OHNE), satz])
    return plan_von(o)


def _aendere(o, satz, *mehr):
    cli.main(["aendere", str(o), "--vorschau", *mehr, satz])
    return plan_von(o)


def _farben(plan):
    """Je Kapitel die Clips darin"""
    aus = {}
    for s in plan["plaetze"]:
        aus.setdefault(s["kapitel"], set()).add(re.search(r"rot|gruen|blau|gelb", s["quelle"])[0])
    return aus


def _beginnt_mit(plan):
    return [re.search(r"rot|gruen|blau|gelb", plan["plaetze"][a - 1]["quelle"])[0] for a, _ in kap.bereiche(plan)]


def _titel(plan):
    return [k["titel"] for k in plan["auftrag"]["kapitel"]]


@pytest.fixture
def studio(ordner):
    (ordner / "lied.wav").unlink()
    return ordner


def _video(o):
    p = Projekt(o)
    return max((x for x in p.eigen.rglob("*.mp4")), key=lambda x: x.stat().st_mtime)


def test_jedes_kapitel_zeigt_seine_bilder(studio):
    p = _mach(studio, "Kapitel 1: rot, Kapitel 2: blau, Kapitel 3: gelb, 24 Sekunden")
    assert _farben(p) == {1: {"rot"}, 2: {"blau"}, 3: {"gelb"}} and _titel(p) == ["Rot", "Blau", "Gelb"]
    assert p["bilder"] == 24 * p["fps"] and all(abs(x - 8) < 1.6 for x in kap.sekunden(p))
    assert [s["kapitel"] for s in p["plaetze"]] == sorted(s["kapitel"] for s in p["plaetze"])


def test_laenge_tempo_und_farbe_gelten_nur_im_kapitel(studio):
    p = _mach(studio, "Kapitel 1: rot, 6 Sekunden, schnell, Kapitel 2: blau, 14 Sekunden, ruhig, schwarzweiß, ohne Kapiteltitel")
    a, b = kap.sekunden(p)
    assert abs(a - 6) < 1.1 and p["bilder"] == 20 * p["fps"]
    je = [[(s["bis"] - s["von"]) / p["fps"] for s in p["plaetze"] if s["kapitel"] == k] for k in (1, 2)]
    assert sum(je[0]) / len(je[0]) < .7 * sum(je[1]) / len(je[1])


def test_motiv_fehlt_wird_gesagt_und_nichts_fremdes_gezeigt(studio, capsys):
    p = _mach(studio, "Kapitel 1: rot, Kapitel 2: Montage, 16 Sekunden")
    assert "Kapitel 2: „Montage“ finde ich im Material nicht sicher" in capsys.readouterr().out
    assert "rot" not in _farben(p)[2] and _titel(p) == ["Rot", "Montage"]


def test_name_steht_am_beginn_im_bild(studio):
    p = _mach(studio, "Kapitel 1: \"Alpha\" mit rot, Kapitel 2: \"Omega\" mit blau, 16 Sekunden")
    video, hell = bilder(_video(studio), 64, 36), []
    grenze = p["plaetze"][kap.bereiche(p)[1][0] - 1]["von"]
    for i in (int(.9 * p["fps"]), grenze + int(.9 * p["fps"]), grenze - 5):
        hell.append(int(video[i].min(axis=2).max()))
    assert hell[0] > 120 and hell[1] > 120 and hell[2] < 90, hell
    video2 = bilder(_video(studio), 64, 36) if _aendere(studio, "ohne Kapiteltitel") else None
    assert int(video2[int(.9 * p["fps"])].min(axis=2).max()) < 90


def test_marken_in_der_datei_und_text_fuer_youtube(studio, capsys):
    p = _mach(studio, "Kapitel 1: rot, Kapitel 2: \"Blau = schön; ja\", Kapitel 3: gelb, 33 Sekunden", vorschau=False)
    v = _video(studio)
    r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-show_streams", "-of", "json", str(v)], capture_output=True, text=True, check=True).stdout)
    assert [k["tags"]["title"] for k in r["chapters"]] == ["Rot", "Blau = schön; ja", "Gelb"]
    von = [k["von_s"] for k in kap.liste(p)]
    assert [float(k["start_time"]) for k in r["chapters"]] == pytest.approx(von, abs=.01)
    text = v.with_name(v.stem + "_kapitel.txt").read_text(encoding="utf-8").splitlines()
    assert text[0] == "0:00 Rot" and len(text) == 3 and all(re.fullmatch(r"\d+:\d\d .+", z) for z in text)
    assert "YouTube" not in capsys.readouterr().out


def test_youtube_hinweis():
    plan = {"fps": 25, "bilder": 1000, "auftrag": {"kapitel": [{"titel": "A", "szenen": []}, {"titel": "B", "szenen": []}]}, "plaetze": [{"von": 0, "bis": 500, "kapitel": 1}, {"von": 500, "bis": 1000, "kapitel": 2}]}
    assert "erst ab 3" in kap.youtube_hinweis(plan) and kap.fuer_youtube(plan) == ["0:00 A", "0:20 B"]
    assert kap.uhr(3725) == "1:02:05" and kap.uhr(65) == "1:05"


def test_mit_musik_beginnt_ein_kapitel_auf_dem_takt_und_der_song_laeuft_weiter(ordner, capsys):
    p = _mach(ordner, "Kapitel 1: rot, Kapitel 2: blau, 44 Sekunden", "--ohne-bildmodell", "--ohne-nummern")
    assert p["bilder"] >= 43 * p["fps"] and "läuft der Song mehrmals" in capsys.readouterr().out
    assert _beginnt_mit(p) == ["rot", "blau"] and "blau" not in _farben(p)[1] and "rot" not in _farben(p)[2]       # 22 Sekunden je Kapitel, 14 je Clip


def test_mehrere_songs_nacheinander(ordner, capsys):
    klick(ordner / "zweites.wav", 100, 25)
    p = _mach(ordner, "Kapitel 1: rot, Kapitel 2: blau, 44 Sekunden", "--ohne-bildmodell", "--ohne-nummern")
    assert p["bilder"] >= 43 * p["fps"] and "Nacheinander laufen" in capsys.readouterr().out
    assert len({x["datei"] for x in p["musik"]["folge"]}) == 2


def test_zu_kurz_fuer_die_kapitel(studio, capsys):
    assert cli.main(["mach", str(studio), "--vorschau", *OHNE, "Kapitel: rot, blau, gelb, 4 Sekunden"])
    assert "zu kurz" in "".join(capsys.readouterr())


# --- Ändern ----------------------------------------------------------------------------------------
STAND = {"kapitel": [{"titel": t, "szenen": [{"suche": t}]} for t in ("Anfahrt", "Werkstatt", "Fest")], "bereiche": [(1, 3), (4, 6), (7, 9)], "sekunden": [10.0, 10.0, 10.0], "gesamt": 30.0}


@pytest.mark.parametrize("text, soll", [
    ("Kapitel 2 raus", {"raus": [4, 5, 6]}), ("Kapitel Werkstatt raus", {"raus": [4, 5, 6]}), ("das letzte Kapitel weg", {"raus": [7, 8, 9]}), ("remove chapter 2", {"raus": [4, 5, 6]}),
    ("Kapitel 1 und 2 raus", {"raus": [1, 2, 3, 4, 5, 6]}), ("Kapitel 2 austauschen", {"weg": [4, 5, 6]}),
])
def test_ein_ganzes_kapitel(text, soll):
    e = aenderung(text, (), 9, STAND)
    assert not e["offen"] and all(sorted(e[k]) == v for k, v in soll.items()), e["offen"]


@pytest.mark.parametrize("text, titel, laenge", [
    ("Kapitel 2 heißt Montage", ["Anfahrt", "Montage", "Fest"], None), ("nenn Kapitel 2 lieber Montage", ["Anfahrt", "Montage", "Fest"], None),
    ("Kapitel 2 heißt Sonne und Meer, Kapitel 3 heißt Schluss", ["Anfahrt", "Sonne und Meer", "Schluss"], None),
    ("Kapitel 3 vor Kapitel 1", ["Fest", "Anfahrt", "Werkstatt"], None), ("Kapitel 1 und 3 tauschen", ["Fest", "Werkstatt", "Anfahrt"], None), ("Kapitel 1 ans Ende", ["Werkstatt", "Fest", "Anfahrt"], None),
    ("Kapitel 2 auf 20 Sekunden", ["Anfahrt", "Werkstatt", "Fest"], 40), ("Kapitel 2 5 Sekunden länger", ["Anfahrt", "Werkstatt", "Fest"], 35), ("Kapitel 2 doppelt so lang", ["Anfahrt", "Werkstatt", "Fest"], 40),
    ("Kapitel 2 kürzer", ["Anfahrt", "Werkstatt", "Fest"], 27), ("Kapitel 2 ruhiger", ["Anfahrt", "Werkstatt", "Fest"], None),
    ("neues Kapitel Abschied", ["Anfahrt", "Werkstatt", "Fest", "Abschied"], 40), ("neues Kapitel Pause nach Kapitel 1", ["Anfahrt", "Pause", "Werkstatt", "Fest"], 40),
    ("alle Kapitel 20 Sekunden", ["Anfahrt", "Werkstatt", "Fest"], 60), ("jedes Kapitel ruhiger", ["Anfahrt", "Werkstatt", "Fest"], None),
    ("alle Kapitel gleich lang", ["Anfahrt", "Werkstatt", "Fest"], None),
    ("mit den Kapiteln Hof und Garten", ["Hof", "Garten"], None),
    ("Kapitel: Anfang, Ende der Reise", ["Anfang", "Ende der Reise"], None),
])
def test_aufbau_aendern(text, titel, laenge):
    e = aenderung(text, (), 9, STAND)
    assert not e["offen"] and [k["titel"] for k in e["felder"]["kapitel"]] == titel, e
    assert e["felder"].get("dauer_s") == laenge and not e["raus"] and not e["laengen"]
    assert STAND["kapitel"][1] == {"titel": "Werkstatt", "szenen": [{"suche": "Werkstatt"}]}


def test_andere_wuensche_im_selben_satz():
    e = aenderung("Kapitel 2 ruhiger, Musik leiser und Titel größer", (), 9, STAND)
    assert not e["offen"] and e["felder"]["kapitel"][1]["tempo"] == .7 and len(e["klar"]) == 3
    e = aenderung("Kapitel 2 schwarzweiß", (), 9, STAND)
    assert not e["offen"] and "kapitel" not in e["felder"]


def test_nicht_geraten():
    e = aenderung("Kapitel 5 raus", (), 9, STAND)
    assert e["offen"] and "gibt es nicht" in str(e["rat"]) and not e["raus"]
    leer = {"kapitel": [], "bereiche": [], "sekunden": [], "gesamt": 30.0}
    e = aenderung("Kapitel 2 raus", (), 9, leer)
    assert e["offen"] and "noch keine Kapitel" in str(e["rat"])
    assert aenderung("Kapitel 2 raus")["jede"] == ["Kapitel 2 raus"]
    e = aenderung("Kapitel 2 mit anderer Musik", (), 9, STAND)
    assert e["offen"] and not e["weg"] and "ganze Video" in str(e["rat"])
    e = aenderung("Kapitel 2 raus und Kapitel 3 länger", (), 9, STAND)
    assert e["offen"] and not e["raus"]


def test_kapitel_aendern_am_film(studio, capsys):
    p = _mach(studio, "Kapitel 1: rot, Kapitel 2: blau, Kapitel 3: gelb, 24 Sekunden")
    szenen = [(s["quelle"], s["ab_s"]) for s in p["plaetze"]]
    q = _aendere(studio, "Kapitel 2 heißt Himmel")
    assert _titel(q) == ["Rot", "Himmel", "Gelb"] and [(s["quelle"], s["ab_s"]) for s in q["plaetze"]] == szenen
    assert "Kapitel 2 heißt jetzt „Himmel“" in capsys.readouterr().out
    q = _aendere(studio, "Kapitel 3 vor Kapitel 1")
    assert _titel(q) == ["Gelb", "Rot", "Himmel"] and _farben(q) == {1: {"gelb"}, 2: {"rot"}, 3: {"blau"}}
    q = _aendere(studio, "Kapitel 2 auf 12 Sekunden")
    assert abs(kap.sekunden(q)[1] - 12) < 1.6 and _farben(q) == {1: {"gelb"}, 2: {"rot"}, 3: {"blau"}} and abs(q["bilder"] / q["fps"] - 28) < 1.7
    q = _aendere(studio, "Kapitel 2 raus")
    assert _titel(q) == ["Gelb", "Himmel"] and _farben(q) == {1: {"gelb"}, 2: {"blau"}}
    q = _aendere(studio, "hochkant")                                  # der Aufbau bleibt auch bei einem Neubau
    assert q["format"] == "9:16" and _titel(q) == ["Gelb", "Himmel"] and _farben(q) == {1: {"gelb"}, 2: {"blau"}}
    q = _aendere(studio, "ohne Kapitel")
    assert not q["auftrag"]["kapitel"] and not any("kapitel" in s for s in q["plaetze"])


def test_nachtraeglich_einteilen(studio):
    p = _mach(studio, "20 Sekunden")
    szenen = [(s["von"], s["quelle"]) for s in p["plaetze"]]
    q = _aendere(studio, "in zwei Kapitel aufteilen")
    assert _titel(q) == ["Kapitel 1", "Kapitel 2"] and [(s["von"], s["quelle"]) for s in q["plaetze"]] == szenen
    q = _aendere(studio, "Kapitel 1: rot, Kapitel 2: blau")
    assert _beginnt_mit(q) == ["rot", "blau"] and "blau" not in _farben(q)[1] and "rot" not in _farben(q)[2]


def test_verschobene_szene_gehoert_zum_neuen_kapitel():
    plan = {"fps": 25, "bilder": 100, "auftrag": {"kapitel": [{"titel": t, "szenen": []} for t in "ABC"]},
            "plaetze": [{"von": i * 20, "bis": i * 20 + 20, "kapitel": k} for i, k in enumerate([1, 1, 3, 3, 3])]}
    kap.ordne(plan)
    assert [s["kapitel"] for s in plan["plaetze"]] == [1, 1, 2, 2, 2] and _titel(plan) == ["A", "C"]


def test_szene_verschieben_am_film(studio):
    p = _mach(studio, "Kapitel 1: rot, Kapitel 2: blau, 16 Sekunden")
    n = kap.bereiche(p)[0][1]
    q = _aendere(studio, f"Szene 1 nach Szene {n + 1}")
    assert [s["kapitel"] for s in q["plaetze"]] == [1] * (n - 1) + [2] * (len(p["plaetze"]) - n + 1) and "rot" in _farben(q)[2]
    q = _aendere(studio, "Szene 1 raus")
    assert _titel(q) == ["Rot", "Blau"]


# --- Drehbuch --------------------------------------------------------------------------------------
def test_ueberschriften_im_text_werden_kapitel():
    d = drehbuch.zerlege("# Mein Film\n\n## Anfahrt\nWir fahren los.\n\n## Werkstatt\nHier wird gearbeitet.\nEs ist laut.\n")
    assert d["kapitel"] == [["Anfahrt", 0], ["Werkstatt", 1]] and "Anfahrt" not in json.dumps(d["abschnitte"])
    d = drehbuch.zerlege("Vorab ein Satz.\n\nKapitel 1: Anfahrt\nWir fahren los.\n\nKapitel 2\nHier wird gearbeitet.\n")
    assert [t for t, _ in d["kapitel"]] == ["", "Anfahrt", "Kapitel 2"]
    assert drehbuch.zerlege("# Mein Film\nEin Satz.\n\nSzene 1: innen\nNoch ein Satz.\n\nSzene 2: außen\nLetzter Satz.\n")["kapitel"] == []


def test_word_ueberschriften(tmp_path):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    vorlage = lambda stil: f'<w:pPr><w:pStyle w:val="{stil}"/></w:pPr>' if stil else ""
    absatz = lambda t, stil="": f"<w:p>{vorlage(stil)}<w:r><w:t>{t}</w:t></w:r></w:p>"
    with zipfile.ZipFile(tmp_path / "text.docx", "w") as z:
        z.writestr("word/document.xml", f'<w:document {w}><w:body>{absatz("Anfahrt", "berschrift1")}{absatz("Wir fahren los.")}{absatz("Werkstatt", "Heading1")}{absatz("Hier wird gearbeitet.")}</w:body></w:document>')
    assert [t for t, _ in drehbuch.zerlege(drehbuch.lies(tmp_path / "text.docx"))["kapitel"]] == ["Anfahrt", "Werkstatt"]


def test_timeline_bekommt_die_kapitel(studio):
    import opentimelineio as otio
    p = _mach(studio, "Kapitel 1: rot, Kapitel 2: blau, 16 Sekunden")
    o = Projekt(studio).eigen
    tl = otio.adapters.read_from_file(str(next(o.rglob("*.otio"))))
    assert [(m.name, m.marked_range.start_time.value) for m in tl.tracks.markers] == [("Rot", 0), ("Blau", p["plaetze"][kap.bereiche(p)[1][0] - 1]["von"])]
    assert "Kapitel 2" in next(o.rglob("*.xml")).read_text(encoding="utf-8")


def test_drehbuch_mit_kapiteln(studio, capsys):
    (studio / "text.txt").write_text("# Kapitel 1: Morgen\nBild: rot\nAm Morgen fängt alles an.\nEs ist noch ganz still im Haus.\n\n# Kapitel 2: Abend\nBild: blau\nAm Abend wird es ruhig.\nAlle gehen nach Hause.\n", encoding="utf-8")
    assert cli.main(["drehbuch", str(studio), "--vorschau"]) == 0
    p = plan_von(studio)
    assert _titel(p) == ["Morgen", "Abend"] and _beginnt_mit(p) == ["rot", "blau"]
    assert cli.main(["aendere", str(studio), "--vorschau", "Kapitel 2 heißt Nacht"]) == 0 and _titel(plan_von(studio)) == ["Morgen", "Nacht"]
    capsys.readouterr()
    assert cli.main(["aendere", str(studio), "--vorschau", "Kapitel 2 vor Kapitel 1"]) and "aus deinem Text" in capsys.readouterr().err


def test_im_gespraech(ordner):
    t = spiele(str(ordner), [("Was soll das Video werden", "Reel, Kapitel 1: rot, 8 Sekunden, Kapitel 2: blau, 8 Sekunden, schnelle Schnitte, Titel \"Hallo\""),
                             (".", "los"), ("Was soll anders", "Kapitel 2 heißt Himmel"), ("Was soll anders", "Kapitel 7 raus"), ("gibt es nicht", "Kapitel 2 raus"), ("Was soll anders", "ende")])
    p = plan_von(ordner)
    assert "Kapitel 1: Rot" in t and _titel(p) == ["Rot"] and _farben(p) == {1: {"rot"}} and "als Erstes" not in t


def test_text_fuer_youtube_wird_mit_aufgeraeumt_eigene_notizen_nicht(tmp_path):
    f = tmp_path / "autovideomonk" / "fertig"
    f.mkdir(parents=True)
    for n in ("Film_v002.mp4", "Film_v002_kapitel.txt", "Film_v002_web.mp4", "Film_v002_web_kapitel.txt", "Notiz_v002.txt", "Film_v003_kapitel.txt"):
        (f / n).write_text("x")
    assert sorted(x.name for x in aufraeumen._fassung(Projekt(tmp_path), 2)[0]) == ["Film_v002.mp4", "Film_v002_kapitel.txt", "Film_v002_web.mp4", "Film_v002_web_kapitel.txt"]
