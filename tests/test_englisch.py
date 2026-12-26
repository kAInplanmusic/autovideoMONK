"""Englisch, gemischt und lockeres Deutsch: ganze Sätze und die Stellen, an denen schon einmal etwas schiefging."""
import pytest
from saetze_messen import miss

from monk import auftrag as at, englisch, verstehen as vs

# Was monk aus saetze.json noch nicht versteht. Hier darf nur etwas verschwinden, nichts dazukommen.
LUECKEN = {
    "quadratisch, 30 Sekunden, das Brot kommt am Ende aus dem Ofen, los gehts mit dem Mehl",
    "ich hab heute ein Cover-up gestochen, fang mit dem alten Tattoo an und hör mit dem neuen auf, halbe Minute",
    "bitte die Nadel nicht in Nahaufnahme, meine Kundin kippt sonst um, 25 Sekunden reichen",
    "Drachenboot-Rennen, eine Minute dreißig, erst der Start, am Ende die Siegerehrung",
}


def test_zweihundert_echte_saetze():
    fehler, zahlen = miss()
    assert set(fehler) <= LUECKEN, {s: f for s, f in fehler.items() if s not in LUECKEN}
    assert zahlen["alle"][1] >= 199


@pytest.mark.parametrize("satz,sprache", [
    ("make it shorter", "en"), ("Musik leiser", "de"), ("Szene 3 raus", "de"), ("remove scene 3", "en"), ("am Anfang mit Hund", "de"), ("mach das Intro snappier", "de"),
])
def test_sprache_erkennen(satz, sprache):
    erkannt = englisch.sprache(satz)
    assert erkannt == sprache or sprache == "de" and erkannt == "mix"


@pytest.mark.parametrize("satz", [
    "am Anfang mit Hund", "am Ende mit Feuerwerk", "am Anfang mit Korn, dann das Haus", "Szene 3 raus und Musik leiser", "60 Sekunden, am Anfang die Drehbank, am Ende das fertige Teil",
    "Titel „The End“", 'Titel "Remove the Music"', "schwarzweiß, hochkant, ohne Musik", "Anna und Tom im Park", "Songs von gestern raus", "der Hund am See",
])
def test_deutsch_und_text_in_anfuehrungszeichen_bleiben_unberuehrt(satz):
    assert englisch.deutsch(satz) == satz


def test_titel_wird_nicht_uebersetzt():
    a = at.regeln('30 seconds, title "Remove the Music", start with the dog')
    assert a["titel"] == "Remove the Music" and a["dauer_s"] == 30 and a["szenen"] == [{"wo": "anfang", "suche": "dog"}]


def test_formatwoerter_loeschen_nichts_vom_naechsten_wort():
    a = at.regeln("Insta Story, 15 Sekunden, Kaffee zuerst")
    assert a["format"] == "9:16" and [z["suche"] for z in a["szenen"]] == ["Kaffee"]


@pytest.mark.parametrize("satz,klasse", [("yes please", "ja"), ("nope", "nein"), ("looks good, we're done", "fertig"), ("undo", "zurück")])
def test_kurze_antworten(satz, klasse):
    assert englisch.antwort(satz) == klasse
    assert vs.ist(satz, klasse)


@pytest.mark.parametrize("satz,stil", [
    ("16 mm film look, am See", "film16mm"), ("wedding film look", "hochzeit"), ("like an old camcorder tape from the 90s", "camcorder"), ("wie eine alte VHS-Kassette", "vhs"), ("polaroid look", "sofortbild"),
])
def test_genaueres_wort_gewinnt(satz, stil):
    assert at.regeln(satz)["stil"] == stil


@pytest.mark.parametrize("satz,suche", [("am Anfang das Festival", "Festival"), ("Workout im Park", "Workout im Park"), ("am Ende das romantische Abendessen", "romantische Abendessen")])
def test_vage_stilwoerter_bleiben_bildwuensche(satz, suche):
    a = at.regeln(satz)
    assert a["stil"] is None and [z["suche"] for z in a["szenen"]] == [suche]


def test_regie_auch_falsch_geschrieben():
    assert at.regeln("im Stil von tarkovsky")["regie"] == "tarkowski"


@pytest.mark.parametrize("satz", ["harte Schnitte, der See", "hard cuts, der See", "nur harte Schnitte und der See"])
def test_harte_schnitte_sind_kein_bild(satz):
    a = at.regeln(satz)
    assert a["uebergang"] == "schnitt" and [z["suche"] for z in a["szenen"]] == ["See"]


def test_weitwinkel_ist_kein_format():
    assert at.regeln("ultra wide angle of the mountains, 30 seconds")["format"] is None


def test_ein_satz_dauert_nicht_lang():
    import time
    at.regeln("Aufwärmen")
    t = time.perf_counter()
    for _ in range(10):
        at.regeln("am Anfang das Stencil, dann Linework, am Ende das fertige Tattoo, 30 Sekunden, hochkant, warmer Look")
    assert (time.perf_counter() - t) / 10 < .15


def test_streicheln_ist_nicht_streichen():
    e = vs.aenderung("Szene 3: Hund streicheln", (), 8)
    assert [3, "Hund streicheln"] in [list(x) for x in [*e["tausche"], *e["szene_wo"]]] and not e["raus"]
    assert vs.aenderung("Szene 3 streichen", (), 8)["raus"] == [3]
