"""Etappe 3 aus TODO.md: Varianten im Gespräch, gleiche Nummer für die volle Größe, Regelvorschlag im Gespräch"""
import json
import os
import time

import pytest
from hilfen import plan_von
from test_gespraech import ohne_bildschirm, spiele  # noqa: F401

from monk import app, cli, gedaechtnis as gd, varianten
from monk.projekt import Projekt


# --- 3.4 Die volle Größe behält die Nummer der Vorschau ------------------------------------------------
def namen(ordner):
    return sorted(f.name[-len("v001_vorschau.mp4"):].split("_v")[-1] if "_vorschau" not in f.name else f.name.split("_v0")[-1] for f in (ordner / "autovideomonk" / "fertig").glob("*.mp4"))


def test_volle_groesse_behaelt_die_nummer(ordner, capsys):
    assert not cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"])
    p, plan = Projekt(ordner), plan_von(ordner)
    fertig = lambda n: sorted("_vorschau" in f.name for f in p.fertige(n))
    assert not cli.main(["render", str(ordner), "--ziel", "schnell"])
    assert len(p.plaene()) == 1 and fertig(1) == [False, True]
    assert plan_von(ordner)["plaetze"] == plan["plaetze"]
    f = app.projekt_stand("x", p)["fassungen"]
    assert len(f) == 1 and f[0]["vorschau"] and len(f[0]["fertig"]) == 1 and f[0]["von"] is None
    assert not cli.main(["render", str(ordner), "--ziel", "klein"])           # eine zweite Ausgabe derselben Fassung
    assert len(p.plaene()) == 1 and fertig(1) == [False, False, True]
    assert not cli.main(["render", str(ordner), "--ziel", "klein"])           # überschrieben wird nie
    assert len(p.plaene()) == 2 and fertig(1) == [False, False, True] and fertig(2) == [False]


def test_bearbeitete_timeline_wird_nie_ueberschrieben(ordner):
    assert not cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"])
    t = ordner / "autovideomonk" / "export" / "schnitt_v001.xml"
    t.write_text("von Hand", encoding="utf-8")
    os.utime(t, (time.time() + 60, time.time() + 60))
    assert not cli.main(["render", str(ordner), "--ziel", "schnell"])
    assert t.read_text(encoding="utf-8") == "von Hand" and len(Projekt(ordner).plaene()) == 2


def test_fehler_beim_rechnen_laesst_die_fassung_heil(ordner, monkeypatch):
    from monk import MonkFehler, rendern
    assert not cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"])
    f = ordner / "autovideomonk" / "plaene" / "plan_v001.json"
    vorher = f.read_bytes()

    def kaputt(*a, **k):
        raise MonkFehler("Platte voll")
    monkeypatch.setattr(rendern, "rendere", kaputt)
    assert cli.main(["render", str(ordner), "--aufloesung", "4k"]) == 2
    assert f.read_bytes() == vorher and len(Projekt(ordner).plaene()) == 1


# --- 3.3 Varianten im Gespräch und am Handy ------------------------------------------------------------
@pytest.mark.parametrize("satz, anzahl, rest", [
    ("Zeig mir drei Varianten", 3, ""), ("drei Varianten", 3, ""), ("mach mal 2 Varianten bitte", 2, ""), ("mehrere Varianten zur Auswahl", 3, ""), ("show me 4 variants", 4, ""),
    ("Reel, 8 Sekunden, zeig mir drei Varianten", 3, "Reel, 8 Sekunden"), ("zehn Varianten", 4, ""), ("ich möchte verschiedene Varianten sehen", 3, ""),
    ("Titel weg und zeig mir zwei Varianten", 2, "Titel weg")])
def test_varianten_verstehen(satz, anzahl, rest):
    assert varianten.gemeint(satz) == (anzahl, rest)


@pytest.mark.parametrize("satz", ["Variante 2", "die Variante mit Musik", "nimm die zweite Variante", "keine Varianten", "Reel, 8 Sekunden", "Titel „Drei Varianten“"])
def test_keine_varianten_gemeint(satz):
    assert varianten.gemeint(satz) is None


def test_varianten_im_gespraech(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "Reel, 6 Sekunden, am Anfang rot, am Ende blau, Titel \"Hallo\", zeig mir zwei Varianten"),
        ("dazwischen", "los"),
        ("Welche gefällt dir.*ruhig", "die ruhige"),
        ("Was soll anders", "Titel weg"),
        ("Was soll anders", "fertig"),
        ("voller Größe", "4"),
        ("Note", ""),
    ])
    p = Projekt(ordner)
    assert [p.plan_laden(n)["variante"]["nr"] for n in (1, 2, 3)] == [1, 2, 2] and p.plan_laden(2)["auftrag"]["titel"] == "Hallo"
    assert "Fassung 1" in t and "Fassung 2" in t and "Gemerkt: Von 2 Varianten ist es „ruhig“" in t.replace("\n", " ")
    assert len(p.plaene()) == 3 and [f for f in p.fertige(3) if "_vorschau" not in f.name]


def test_varianten_nach_der_vorschau_und_keine_wahl(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "Reel, 6 Sekunden, am Anfang rot, am Ende blau"),
        ("dazwischen", "los"),
        ("Was soll anders", "zeig mir zwei Varianten"),
        ("Welche gefällt dir", ""),
        ("Was soll anders", "ende"),
    ])
    assert len(Projekt(ordner).plaene()) == 3 and "Fassung 2" in t


def test_varianten_sind_ein_knopf(ordner, monkeypatch):
    from monk.gespraech import Ende, Gespraech
    fragen, gezeigt, rest = [], [], ["Reel, 6 Sekunden, am Anfang rot, am Ende blau, schnell, ohne Titel", "", "", "drei Varianten", "1"]

    def ein(_):
        fragen.append(json.loads(json.dumps(g.angebot)))
        while rest:
            if any(k[1] == "drei Varianten" for k in g.angebot["knoepfe"]) and "drei Varianten" in rest:
                del rest[:rest.index("drei Varianten")]
            return rest.pop(0)
        raise Ende
    g = Gespraech(str(ordner), True, True, ein=ein, aus=lambda t="": None, oeffne=lambda v: gezeigt.append(g.version), knoepfe=True)
    g.starte()
    assert any(["Drei Varianten zum Aussuchen", "drei Varianten"] in f["knoepfe"] for f in fragen)
    assert gezeigt[:3] == [1, 2, 3] and any(len(f["knoepfe"]) == 3 and "ruhig" in str(f["knoepfe"]) for f in fragen)


# --- 3.7 Regelvorschlag im Gespräch ---------------------------------------------------------------------
@pytest.mark.parametrize("antwort", ["ja", "nein"])
def test_zweimal_dieselbe_kritik_fragt_nach_einer_regel(ordner, antwort):
    assert not cli.main(["mach", str(ordner), "Reel, 6 Sekunden", "--vorschau", "--ohne-bildmodell"])
    e = plan_von(ordner)["erfahrung"]
    with gd.offen() as g:           # dieselbe Kritik bei einem früheren Video derselben Art
        gd.bewerte(g, "frueher", {"version": 1, "erfahrung": e}, 2, "zu schnell")
    t = spiele(str(ordner), [("weiterarbeiten", "ja"), ("Was soll anders", "fertig"), ("voller Größe", "4"), ("Note", "2, zu schnell"), ("Künftig immer", antwort)])
    assert "monk gedaechtnis" not in t
    assert len(gd.lade()["regeln"]) == (antwort == "ja")
