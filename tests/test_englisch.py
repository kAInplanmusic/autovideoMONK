"""Englisch, gemischt und lockeres Deutsch: ganze Sätze und die Stellen, an denen schon einmal etwas schiefging."""
from pathlib import Path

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


def test_die_saetze_der_blindprobe():
    """saetze_blind.json: 133 Sätze, die beim Bauen niemand kannte. Gemessen wurde einmal vorher (tests/messung.md), seitdem gehören sie dazu."""
    fehler, zahlen = miss(Path(__file__).parent / "saetze_blind.json")
    assert zahlen["alle"][1] == 133 and zahlen["alle"][0] >= 129, fehler


@pytest.mark.parametrize("satz,suche", [("am Anfang die Farben", "Farben"), ("am Anfang sieht man wie die Farben gemischt werden, am Ende das Haus", "Farben mischen")])
def test_farben_am_anfang_gehen_nicht_verloren(satz, suche):
    assert {"wo": "anfang", "suche": suche} in at.regeln(satz)["szenen"]


def test_weglassen_heisst_ohne():
    assert at.regeln("das Blut bitte weglassen, der See")["meiden"] == ["Blut"]
    assert at.regeln("die offenen Wunden lieber weglassen")["szenen"] == []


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


def _was(satz, n=12):
    e = vs.aenderung(satz, (), n)
    return {k: v for k, v in e.items() if v not in (None, [], {}, "", False) and k not in ("klar", "rat")}


@pytest.mark.parametrize("satz", [
    "don't make it shorter", "do not make it faster", "don't add another scene 3", "the title in scene 1 is too small, do something else", "scene 4 isn't too dark", "it's not too long", "blur the face in scene 3",
    "zoom in on scene 3", "move it to the end", "drop that one", "trim 3 seconds off the end", "cut the last 3 seconds", "except scene 3 make everything black and white", "cut scene 3 on the beat",
    "alles außer Szene 3 schwarzweiß", "Der Titel in Szene 1 ist zu klein, mach was anderes", "In Szene 3 ist die Musik zu laut, mach was anderes", "die Musik übertönt meine Stimme nicht",
    "lösche 3 Szenen", "entferne 4 Clips", "lösche 5 Fotos", "streiche 10 Prozent", "lösche 2 von den Hundeszenen", "entferne die 2 verwackelten Szenen", "streiche 5 davon",
    "alles vom Samstag ans Ende", "den ganzen Kram ans Ende", "den Hund nicht ans Ende", "more of that", "Untertitel ans Ende",
])
def test_im_zweifel_wird_gefragt_statt_getan(satz):
    w = _was(satz)
    assert w.pop("offen") and not w, w


@pytest.mark.parametrize("satz,soll", [
    ("don't cut scene 3", {"behalten": [3]}), ("don't remove scene 3", {"behalten": [3]}), ("don't swap scene 2 and 3", {"behalten": [2, 3]}), ("don't show scene 3", {"raus": [3]}), ("don't zeig Szene 3", {"raus": [3]}),
    ("don't make it black and white", {"filter_weg": [[None, "schwarzweiss"]]}), ("cut scene 3 to 2 seconds", {"laengen": [[3, "auf", 2.0]]}), ("cut scenes 3 and 4 down to 2 seconds", {"laengen": [[3, "auf", 2.0], [4, "auf", 2.0]]}),
    ("make scene 2 4 seconds", {"laengen": [[2, "auf", 4.0]]}), ("cut scene 3 by half", _was("Szene 3 halb so lang")), ("cut scene 3 shorter", _was("Szene 3 kürzer")), ("scene 3 is too long, cut it in half", _was("Szene 3 halb so lang")),
    ("scene 3 is boring, make it shorter", _was("Szene 3 kürzer")), ("keep scene 2 but make it shorter", _was("Szene 2 kürzer")), ("cut 5 seconds", _was("5 Sekunden kürzer")), ("lose 5 seconds", _was("5 Sekunden kürzer")),
    ("take 5 seconds off", _was("5 Sekunden kürzer")), ("add 5 seconds", _was("5 Sekunden länger")), ("make it 5 seconds longer", _was("5 Sekunden länger")), ("make it 30 instead of 60 seconds", _was("30 Sekunden")),
    ("vertical instead of landscape", _was("hochkant")), ("turn off the subtitles", _was("ohne Untertitel")), ("subtitles off", _was("ohne Untertitel")), ("title off", _was("ohne Titel")), ("logo off", _was("ohne Logo")),
    ("the shaky shot in scene 3 is fine", {"behalten": [3]}), ("scene 2 stays", {"behalten": [2]}), ("a touch darker in scene 2", _was("Szene 2 dunkler")), ("change scene 4 to black and white", _was("Szene 4 schwarzweiß")),
    ("change scene 4 to slow motion", _was("Szene 4 in Zeitlupe")), ("take the slow mo off scene 3", _was("Szene 3 ohne Zeitlupe")), ("scene 3 is a bit dark", _was("Szene 3 heller")),
    ("remove the first two scenes", {"raus": [1, 2]}), ("remove the last 3 scenes", {"raus": [-3, -2, -1]}), ("swap the first and last scene", {"platz": [[1, -1]]}), ("move the dog to the start", _was("am Anfang der Hund") | {"szene_wo": [["anfang", "dog"]]}),
    ("change title to Ink and Iron", {"titel": "Ink and Iron"}), ("add a title that says fresh ink", {"titel": "fresh ink"}), ('title "Don\'t Look Back"', {"titel": "Don't Look Back"}), ("slow down the end", _was("am Ende ruhiger")),
    ("don't change anything but the music", _was("andere Musik")), ("bitte keinen original sound dazu", _was("kein Originalton")), ("das ist zu moody", _was("weniger moody")), ("zu viel Korn", _was("weniger Korn")),
    ("Flackern raus", _was("entflackern")), ("keine harten Schnitte", _was("weiche Übergänge")), ("keine hard cuts", _was("weiche Übergänge")), ("weicher Übergang zwischen 3 und 4", _was("weicher Übergang bei Szene 4")),
    ("Szene 3 ist gut, bei Szene 4 nimm was anderes", {"weg": [4], "behalten": [3]}), ("Szene 3 behalten, aber in Szene 5 zeig was anderes", {"weg": [5], "behalten": [3]}), ("die dritte ans Ende", _was("Szene 3 ans Ende")),
    ("remove the second and the fifth scene", {"raus": [2, 5]}), ("den Hund ans Ende und die Katze an den Anfang", {"szene_wo": [["ende", "Hund"], ["anfang", "Katze"]]}),
    ("lösche 3", {"raus": [3]}), ("streiche 4 und 7", {"raus": [4, 7]}), ("tausche 3 gegen den Hund", {"tausche": [[3, "Hund"]]}), ("keine Musik in Zeitlupe", _was("keine Musik in Zeitlupe")),
])
def test_wuensche_nach_der_vorschau(satz, soll):
    j = lambda x: [list(y) if isinstance(y, tuple) else y for y in x] if isinstance(x, list) else x
    assert {k: j(v) for k, v in _was(satz).items()} == {k: j(v) for k, v in soll.items()}


@pytest.mark.parametrize("satz", ["alles außer Szene 2 und 4 raus", "remove everything except scene 2 and 4", "keep only scenes 2 and 4", "nur Szene 2 und 4 behalten"])
def test_alles_ausser(satz):
    assert _was(satz, 6) == {"raus": [1, 3, 5, 6]}
    assert "raus" not in _was(satz, 0)


def _wunsch(satz):
    a = at.regeln(satz)
    return {k: ([(z.get("wo"), z["suche"]) for z in v] if k == "szenen" else v) for k, v in a.items() if v != at.LEER.get(k) and k != "fest"}


@pytest.mark.parametrize("satz,szenen", [
    ("a short hair cut at the barber, 20 seconds", None), ("walk to the end of the pier, 20 seconds", [("ueberall", "walk to end of pier")]), ("drop the bass, club night", None), ("kill bill themed party, 30 seconds", None),
    ("Times Square at night, 20 seconds", [("ueberall", "Times Square at night")]), ("landscape photos from Norway", None), ("realistic portrait tattoo, 20 seconds", [("ueberall", "realistic portrait tattoo")]),
    ("Black and Grey Realistic Portrait", None), ("start with the man, end with the woman", [("anfang", "Mann"), ("ende", "woman")]), ("start with the old one, end with the new one", [("anfang", "old one"), ("ende", "new one")]),
    ("stencil > lines > reveal", [("anfang", "stencil"), ("mitte", "lines"), ("ende", "reveal")]), ("Eiswürfel einfrieren, dann der Drink", [("anfang", "Eiswürfel einfrieren"), ("mitte", "Drink")]),
    ("wie Bergmann im Schacht", None), ("Uhrenblende reparieren", [("ueberall", "Uhrenblende reparieren")]), ("knallige Farben am Obststand", [("ueberall", "knallige Farben am Obststand")]),
])
def test_motive_bleiben_motive(satz, szenen):
    w = _wunsch(satz)
    assert not w.keys() & {"meiden", "format", "uebergang", "stil", "regie", "filter", "effekte"}, w
    assert szenen is None or w["szenen"] == szenen


@pytest.mark.parametrize("satz,soll", [
    ("everything except the shaving, 45 seconds", {"dauer_s": 45, "meiden": ["shaving"]}), ("don't add music, the lake", {"ohne_musik": True, "szenen": [("ueberall", "lake")]}),
    ("a 90 second reel, 4:5", {"dauer_s": 90, "format": "4:5"}), ("slow at the start, fast at the end", _wunsch("am Anfang ruhig, am Ende schnell")), ("fast cuts but slow at the end", _wunsch("schnelle Schnitte, am Ende ruhig")),
    ("don't add subtitles, the lake", {"szenen": [("ueberall", "lake")]}), ("don't use photos, the lake", _wunsch("ohne Fotos") | {"szenen": [("ueberall", "lake")]}), ("no title, no end card, no logo, the lake", {"szenen": [("ueberall", "lake")]}),
    ("30 seconds, titled Ink Therapy", {"dauer_s": 30, "titel": "Ink Therapy"}), ("15 to 20 seconds", _wunsch("15 bis 20 Sekunden")), ("Intro mit dem Logo, dann die Werkstatt", {"logo": "?"}),
])
def test_erster_wunsch(satz, soll):
    w = _wunsch(satz)
    assert {k: v for k, v in w.items() if k in soll} == soll and not w.get("unklar")


def test_verneinter_anfang_wird_nicht_zum_anfang():
    w = _wunsch("don't start with the machine, start with her smile")
    assert w["szenen"] == [("anfang", "her smile")] and w["unklar"]


def test_90er_look_ist_keine_laenge():
    assert at.regeln("90s look, skate video")["dauer_s"] is None


def test_insta_name_ist_kein_format():
    assert not _was("add my insta handle at the end").get("felder") and at.regeln("mein Insta-Name am Ende, der See")["format"] is None


def test_viele_nummern_und_steuerzeichen_haengen_nicht():
    import time
    ab = time.process_time()
    e = vs.aenderung("remove " + ", ".join(str(n) for n in range(1, 60)), (), 80)
    vs.aenderung("Szene " + ", ".join(str(n) for n in range(1, 60)) + " raus", (), 80)
    assert e["raus"] == list(range(1, 60)) and time.process_time() - ab < 5
    assert englisch.deutsch('remove \x025\x02 "a"')


@pytest.mark.parametrize("text", [
    "Hi there,\nI run a small tattoo studio in Leeds.\nWould love about 45 seconds, vertical, start with the stencil, then linework, end with the healed shot. No faces please.\nTitle \"Raven\".\nCheers, Sam",
    "Hallo, ich bin Jana aus Leipzig und habe ein kleines Studio. Ich hätte gern so 45 Sekunden, hochkant, am Anfang das Stencil, dann Linien, am Ende das fertige Tattoo. Bitte keine Gesichter. Titel „Raven“. Liebe Grüße",
])
def test_ganze_nachricht_mit_anrede(text):
    w = _wunsch(text)
    assert w["dauer_s"] == 45 and w["format"] == "9:16" and w["titel"] == "Raven" and w["meiden"] in (["faces"], ["Gesichter"])
    assert [wo for wo, _ in w["szenen"]] == ["anfang", "mitte", "ende"], w["szenen"]


def test_erzaehltes_ist_keine_anrede():
    t = "Ich bin gestern Rad gefahren und am See gewesen. Am Anfang der Wald und die Brücke. Am Ende der See im Abendlicht."
    assert at.ohne_anrede(t) == t
