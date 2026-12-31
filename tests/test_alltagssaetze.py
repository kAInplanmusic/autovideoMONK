"""Alltagssätze und was monk daraus machen muss. Eine Zeile je Satz: Neue Missverständnisse einfach unten anfügen.

Auftrag: was vor dem ersten Video gesagt wird. Änderung: was nach der Vorschau gesagt wird. Genannt sind nur die Felder, auf die es ankommt.
"""
import datetime as dt

import pytest

from monk import auftrag, bibliothek as bib, gedaechtnis as gd, verstehen as vs

AUFTRAG = [
    # Länge ohne "Sekunden" am Ende
    ("2 Minuten 30 im Kino-Look", {"dauer_s": 150, "stil": "cinematic", "szenen": []}),
    ("2 Minuten 30 hochkant", {"dauer_s": 150, "format": "9:16"}),
    ("1 Minute 30 mit Musik", {"dauer_s": 90}),
    ("1 Minute 30 in 4K", {"dauer_s": 90, "aufloesung": 2160}),
    ("2 Minuten 30 am Anfang rot", {"dauer_s": 150, "szenen": [("anfang", "rot")]}),
    ("2 Minuten 30 fps", {"dauer_s": 120, "fps": 30}),
    ("2 Minuten 30 Bilder vom Urlaub", {"dauer_s": 120}),
    ("2 Minuten 30, hochkant", {"dauer_s": 150}),
    # Titel und Abspann
    ("mit Titel Sommer 2026 und Abspann Danke", {"titel": "Sommer 2026", "abspann": "Danke"}),
    ("Titel Sommer und Abspann Danke, 20 Sekunden", {"titel": "Sommer", "abspann": "Danke", "dauer_s": 20}),
    ("Titel Rock und Roll", {"titel": "Rock und Roll"}),
    ("am Ende der Text Danke", {"abspann": "Danke", "szenen": []}),
    ("am Anfang der Text Hallo Welt, 20 Sekunden", {"titel": "Hallo Welt", "szenen": []}),
    ("am Ende der Schriftzug Danke", {"abspann": "Danke", "titel": None}),
    ("am Ende ein Text an der Wand", {"abspann": None, "szenen": [("ende", "Text an der Wand")]}),
    ("Titel Neubau größer", {"titel": "Neubau", "titel_groesse": 1.3, "unklar": []}),
    ("Titel \"Neubau größer\"", {"titel": "Neubau größer", "unklar": []}),
    ("Titel Alles wird größer", {"titel": "Alles wird größer", "unklar": []}),
    # Musik
    ("Musik von Queen, 1 Minute", {"musik": "Queen", "dauer_s": 60, "szenen": []}),
    ("20 Sekunden, Musik von Queen", {"musik": "Queen", "szenen": []}),
    ("mit Musik von Queen", {"musik": "Queen"}),
    # Zwei Formate
    ("quadratisch und hochkant", {"format": "9:16", "unklar": ["quadratisch und hochkant"]}),
    ("hochkant oder quer, 20 Sekunden", {"unklar": ["hochkant oder quer"], "dauer_s": 20}),
    ("nicht quer sondern hochkant", {"format": "9:16", "unklar": []}),
    ("hochkant statt quer", {"format": "9:16", "unklar": []}),
    # Einzelne Szenen gibt es vor dem ersten Video nicht
    ("Szene 2 raus", {"szenen": [], "unklar": ["Szene 2 raus"]}),
    ("Szene 3 austauschen, 20 Sekunden", {"szenen": [], "dauer_s": 20, "unklar": ["Szene 3 austauschen"]}),
    # Ein Satz um „am Ende“ herum ist ein einziges Bild
    ("der Zug fährt am Ende in den Tunnel", {"szenen": [("ende", "Zug in den Tunnel")]}),
    ("am Anfang das Meer, das Boot liegt am Ende im Hafen", {"szenen": [("anfang", "Meer"), ("ende", "Boot im Hafen")]}),
    ("die Werkstatt, am Ende im Garten", {"szenen": [("ueberall", "Werkstatt"), ("ende", "Garten")]}),
    # „mit dem neuen“: das Hauptwort steht davor
    ("fang mit dem alten Motor an und hör mit dem neuen auf", {"szenen": [("anfang", "alten Motor"), ("ende", "neuen Motor")]}),
    ("am Anfang die alte Küche, am Ende die fertige", {"szenen": [("anfang", "alte Küche"), ("ende", "fertige Küche")]}),
    # Nicht in Nahaufnahme heißt: dieses Bild meiden, nicht alle Nahaufnahmen
    ("das Gesicht nicht in Nahaufnahme, 20 Sekunden", {"szenen": [], "meiden": ["Gesicht in Nahaufnahme"]}),
    ("die Werkstatt, die Wunde bitte nicht von nahem", {"szenen": [("ueberall", "Werkstatt")], "meiden": ["Wunde in Nahaufnahme"]}),
    ("nicht in Nahaufnahme, 20 Sekunden", {"szenen": [], "meiden": ["Nahaufnahme"]}),
    # Gründe und Beiwerk sind keine Bilder
    ("die Drehbank, 25 Sekunden reichen", {"szenen": [("ueberall", "Drehbank")], "dauer_s": 25}),
    ("die Drehbank, mein Chef schimpft sonst", {"szenen": [("ueberall", "Drehbank")]}),
    # „Start“ ist mit Ort ein Bild
    ("erst der Start, dann die Kurve, am Ende das Ziel", {"szenen": [("anfang", "Start"), ("mitte", "Kurve"), ("ende", "Ziel")]}),
    ("zum Start die Werkstatt", {"szenen": [("anfang", "Werkstatt")]}),
    ("Schrankbau, los mit dem rohen Holz, dann die Säge", {"szenen": [("ueberall", "Schrankbau"), ("anfang", "rohen Holz"), ("mitte", "Säge")]}),
    # Wie es gezeigt wird, gehört zum Bild davor
    ("Sänger am Anfang ganz nah, 20 Sekunden", {"szenen": [("anfang", "Sänger ganz nah")]}),
    ("die Werkstatt, der Rücken am Ende komplett", {"szenen": [("ueberall", "Werkstatt"), ("ende", "Rücken komplett")]}),
    ("die Halle am Anfang von oben", {"szenen": [("anfang", "Halle von oben")]}),
    # Verbote in ganzen Sätzen
    ("auf keinen Fall Blut zeigen, 20 Sekunden", {"szenen": [], "meiden": ["Blut"]}),
    ("bitte auf gar keinen Fall den Hund", {"szenen": [], "meiden": ["Hund"]}),
    ("die Kundin will ihr Gesicht nicht sehen, 20 Sekunden", {"szenen": [], "meiden": ["Gesicht"]}),
    ("mein Chef möchte seinen Schreibtisch nicht zeigen", {"szenen": [], "meiden": ["Schreibtisch"]}),
    # Wieder normal ist kein schneller Schnitt
    ("Schweißen in Zeitlupe am Anfang, danach normal schnell die Werkstatt", {"tempo": 1.0, "szenen": [("anfang", "Schweißen"), ("mitte", "Werkstatt")]}),
    # „Thema: A, B, C“
    ("Reel vom Messerbau: Schmiedefeuer, Schleifen, fertiges Messer", {"szenen": [("ueberall", "Messerbau"), ("ueberall", "Schmiedefeuer"), ("ueberall", "Schleifen"), ("ueberall", "fertiges Messer")]}),
    ("am Anfang: Eingang, am Ende: Garten", {"szenen": [("anfang", "Eingang"), ("ende", "Garten")]}),
    # Was sein muss und was egal ist
    ("20 Sekunden, die Funken müssen rein, der Rest egal", {"dauer_s": 20, "szenen": [("ueberall", "Funken")], "unklar": []}),
    ("der Hund muss unbedingt vorkommen, alles andere ist mir egal", {"szenen": [("ueberall", "Hund")], "unklar": []}),
    ("alles was mit dem Motorrad zu tun hat, 30 Sekunden", {"dauer_s": 30, "szenen": [("ueberall", "Motorrad")]}),
    ("nur die besten Momente vom Konzert, eine Minute", {"dauer_s": 60, "szenen": [("ueberall", "Konzert")]}),
    ("nur die schönsten Stellen, eine Minute", {"dauer_s": 60, "szenen": []}),
    ("man soll sehen wie sauber wir arbeiten", {"szenen": [("ueberall", "arbeiten")]}),
    ("dann drei Tattoos hintereinander", {"szenen": [("mitte", "drei Tattoos")]}),
    # „Hochzeitsvideo“: gesucht wird die Hochzeit
    ("Hochzeitsvideo, 1 Minute", {"szenen": [("ueberall", "Hochzeit")]}),
    ("Fitnessvideo, erst die Hanteln", {"szenen": [("ueberall", "Fitness"), ("anfang", "Hanteln")]}),
    # Was monk nicht weiß oder nicht kann, sagt es, statt danach zu suchen
    ("wie das letzte aber kürzer und mit anderer Musik", {"szenen": [], "unklar": ["wie das letzte aber kürzer"]}),
    ("genauso wie beim letzten Mal, 20 Sekunden", {"szenen": [], "dauer_s": 20, "unklar": ["genauso wie beim letzten Mal"]}),
    ("die Werkstatt, Musik setzt erst später ein", {"szenen": [("ueberall", "Werkstatt")], "unklar": ["Musik setzt erst später ein"]}),
    ("die Werkstatt, bisschen dreckiger look", {"szenen": [("ueberall", "Werkstatt")], "unklar": ["bisschen dreckiger look"]}),
    ("die Werkstatt, der Schluss, der soll bunt sein", {"unklar": ["der soll bunt sein"]}),
    ("die Werkstatt, Outro mit Adresse", {"szenen": [("ueberall", "Werkstatt")], "abspann": None, "unklar": ["Outro mit Adresse"]}),
    ("Intro mit Logo, dann die Werkstatt", {"szenen": [("mitte", "Werkstatt")], "logo": "?", "unklar": []}),
    ("Intro, die Werkstatt, 20 Sekunden", {"szenen": [("ueberall", "Werkstatt")], "unklar": ["Intro"]}),
    ("erste Hälfte Werkstatt, zweite Hälfte schwarzweiß", {"szenen": [], "filter": [], "unklar": ["erste Hälfte Werkstatt", "zweite Hälfte schwarzweiß"]}),
    ("die zweite Hälfte vom Spiel", {"szenen": [("ueberall", "zweite Hälfte vom Spiel")], "unklar": []}),
    ("harte Schnitte auf die Snare, die Bühne", {"szenen": [("ueberall", "Bühne")], "unklar": ["auf die Snare"]}),
    # Starker Anfang
    ("das Video soll mit einem Knall anfangen und ruhig ausklingen", {"szenen": [], "hook": True}),
    # „danach langsam“ gilt nur dort
    ("Zeitraffer vom Aufbau, danach ganz langsam das fertige Teil", {"tempo": 1.0, "szenen": [("anfang", "Aufbau"), ("mitte", "fertige Teil")]}),
    # Wer etwas tut, ist mit dem Ort zusammen ein Bild
    ("der Sänger schreit am Anfang direkt in die Kamera", {"szenen": [("anfang", "Sänger schreit direkt in die Kamera")]}),
    ("die Katze schläft am Ende auf dem Sofa", {"szenen": [("ende", "Katze schläft auf dem Sofa")]}),
    # Datum, das es nicht gibt
    ("nur vom 31. Februar, 20 Sekunden", {"nur": [], "szenen": [], "dauer_s": 20, "unklar": ["31. Februar"]}),
]


@pytest.mark.parametrize("satz, soll", AUFTRAG, ids=[s for s, _ in AUFTRAG])
def test_auftrag(satz, soll):
    a = auftrag.regeln(satz, ["lied.wav"])
    a["szenen"] = [(x["wo"], x["suche"]) for x in a["szenen"]]
    assert {k: a[k] for k in soll} == soll


HELL, DUNKLER = "belichtung", "dunkler"
AENDERUNG = [
    ("am Anfang bitte nicht so dunkel", {"filter": [(1, HELL)]}),
    ("am Anfang heller", {"filter": [(1, HELL)]}),
    ("am Ende dunkler", {"filter": [(-1, DUNKLER)]}),
    ("am Ende in schwarzweiß", {"filter": [(-1, "schwarzweiss")]}),
    ("nicht so dunkel", {"filter": [(None, HELL)]}),
    ("am Anfang der dunkle Wald", {"filter": [], "szene_wo": [("anfang", "dunkle Wald")]}),
    ("am Anfang rot", {"filter": [], "szene_wo": [("anfang", "rot")]}),
    ("am Ende ruhiger", {"filter": [], "ende_tempo": .65}),
    ("Titel Neubau größer", {"titel": "Neubau", "schild": {"mal": 1.3}, "offen": []}),
    ("Titel Haus groß", {"titel": "Haus groß"}),
    ("Titel Neubau", {"titel": "Neubau"}),
    ("am Ende der Text Danke", {"abspann": "Danke", "szene_wo": []}),
    ("hochkant und quadratisch", {"felder": {}, "offen": ["hochkant und quadratisch"]}),
    ("hochkant und Szene 2 raus", {"felder": {"format": "9:16"}, "raus": [2]}),
    ("nur vom 31. Februar", {"felder": {}, "offen": ["nur vom 31. Februar"]}),
]


@pytest.mark.parametrize("satz, soll", AENDERUNG, ids=[s for s, _ in AENDERUNG])
def test_aenderung(satz, soll):
    e = vs.aenderung(satz, [], 9)
    e["filter"] = [(n, f) for n, f, _ in e["filter"]]
    assert {k: e[k] for k in soll} == soll
    for _grund, x, y in e["rat"].values():           # Vorschläge müssen selbst verständlich sein
        for v in (x, y):
            assert v in vs.NEUTRAL or not vs.aenderung(v, [], 9)["offen"], v


HEUTE = dt.date(2026, 12, 24)
SUCHE = [
    ("letzte Weihnachten", ["2025-12-24..2025-12-26"], ""),
    ("Baum letztes Weihnachten", ["2025-12-24..2025-12-26"], "Baum"),
    ("Weihnachten", ["tag:12-24..12-26"], ""),
    ("Weihnachten 2024", ["2024-12-24..2024-12-26"], ""),
    ("letztes Silvester", ["2025-12-31"], ""),
    ("letzten Sommer", ["2026-06-01..2026-08-31"], ""),
    ("letzten Winter", ["2025-12-01..2026-02-28"], ""),
    ("letzten Juli", ["2026-07-01..2026-07-31"], ""),
    ("letzten Dezember", ["2025-12-01..2025-12-31"], ""),
    ("im Sommer", ["jahreszeit:sommer"], ""),
    ("am 29.2.", ["tag:02-29"], ""),
    ("am 24.12.", ["tag:12-24"], ""),
]


@pytest.mark.parametrize("satz, zeiten, rest", SUCHE, ids=[s for s, *_ in SUCHE])
def test_zeit_in_der_suche(satz, zeiten, rest):
    f, r = bib.deute(satz, HEUTE)
    assert [x["wert"] for x in f] == zeiten and r == rest


@pytest.mark.parametrize("satz, was", [("31. Februar", "31. Februar"), ("Hund am 31.2.", "31.2."), ("am 32. Mai 2025", "32. Mai 2025"), ("29.2.2025", "29.2.2025"), ("am 29. Februar", None), ("24.12.", None), ("Version 1.13", None)])
def test_datum_das_es_nicht_gibt(satz, was):
    assert bib.falsches_datum(satz) == was


NOTEN = [
    ("Tempo perfekt zu dem Lied", {"tempo": 5}, {}),
    ("Übergänge passen gut zu der Musik", {"uebergang": 5}, {}),
    ("Farben passen zu dem Thema, super", {"look": 5}, {}),
    ("Tempo war gut aber zu wenig Schnitte", {"tempo": 3}, {"tempo": 1}),
    ("zu viele Schnitte", {"tempo": 1}, {"tempo": -1}),
    ("Tempo zu schnell", {"tempo": 1}, {"tempo": -1}),
    ("Tempo viel zu lahm", {"tempo": 1}, {"tempo": 1}),
    ("Look zu dunkel", {"look": 1}, {}),
    ("Farben etwas zu kräftig", {"look": 1}, {}),
    ("Tempo nicht zu schnell, super", {"tempo": 5}, {}),
    ("Tempo zu dem Lied", {}, {}),
    ("Tempo passt nicht zu dem Lied", {"tempo": 1}, {}),
]


@pytest.mark.parametrize("satz, noten, richtung", NOTEN, ids=[s for s, *_ in NOTEN])
def test_begruendung_einer_note(satz, noten, richtung):
    n, _, r = gd.deute(satz)
    assert n == noten and r == richtung


def test_regeln_verdecken_keine_hilfen():
    from monk import klauseln
    namen = [f.__name__ for f, _ in klauseln.REGELN]
    assert len(set(namen)) == len(namen) and not [n for n in namen if hasattr(vs, n)]
    assert all(f.__doc__ for f, _ in klauseln.REGELN)


def test_zwei_haelften_sind_zwei_gleich_lange_teile():
    for satz in ("zwei Minuten, erste Hälfte Aufbau, zweite Hälfte Party", "in der ersten Hälfte der Aufbau und in der zweiten Hälfte die Party, zwei Minuten"):
        a = auftrag.regeln(satz)
        assert a["dauer_s"] == 120 and a["szenen"] == [] and a["unklar"] == []
        assert [[x["suche"] for x in k["szenen"]] for k in a["kapitel"]] == [["Aufbau"], ["Party"]]
        assert not any(k.get("dauer_s") for k in a["kapitel"]) and a["kapiteltitel"] is False
    assert not auftrag.regeln("erste Hälfte ruhige Musik, zweite Hälfte schneller")["kapitel"]


@pytest.mark.parametrize("wunsch, wort", [("wie das letzte aber kürzer", "erinnere"), ("Outro mit Adresse", "Text"), ("Intro", "Titel"), ("auf die Snare", "Takt")])
def test_absagen_sagen_was_stattdessen_geht(wunsch, wort):
    from monk.formate import absage
    assert wort in absage(wunsch)


@pytest.mark.parametrize("satz", ["die Band, Kapitel sind nicht nötig, zwei Minuten", "die Band, Kapitel brauche ich nicht, zwei Minuten", "die Band, ich brauche keine Kapitel, zwei Minuten",
                                  "die Band, Kapitel müssen nicht sein, zwei Minuten"])
def test_kapitel_nicht_noetig(satz):
    a = auftrag.regeln(satz)
    assert (a["kapitel"], a["dauer_s"], [x["suche"] for x in a["szenen"]], a["unklar"]) == ([], 120, ["Band"], [])
