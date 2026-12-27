"""Aus der Wahl einer Variante lernen: Was du in voller Qualität rechnen lässt, zählt als Wahl."""
import time

import pytest
from hilfen import plan_von

from monk import app, auftrag, cli, fassung, gedaechtnis as gd, mcp
from monk.projekt import Projekt

REEL = {"format": "hochkant", "laenge": "kurz", "art": "reel"}
GRUPPE = [{"nr": 1, "name": "wie gesagt", "wahl": dict(gd.STANDARD)},
          {"nr": 2, "name": "ruhig", "wahl": {**gd.STANDARD, "tempo": "ruhig", "uebergang": "weich", "bogen": "steigend"}},
          {"nr": 3, "name": "schnell", "wahl": {**gd.STANDARD, "tempo": "schnell", "bogen": "wellen"}}]


def waehle(g, wurzel, nr, wahl=None, k=REEL):
    plan = {"version": 9, "variante": {"nr": nr, "gruppe": GRUPPE}, "erfahrung": {"kontext": k, "wahl": wahl or GRUPPE[nr - 1]["wahl"]}}
    return gd.auswahl(g, wurzel, plan)


def belege(g):
    return [b for b in g["belege"] if b["quelle"] == "auswahl"]


# --- Gedächtnis -----------------------------------------------------------------------------------
def test_zweimal_ruhig_gewaehlt_heisst_naechstes_mal_ruhig():
    g = gd.lade()
    assert waehle(g, "a", 2) == {"tempo": "ruhig", "uebergang": "weich", "bogen": "steigend"}
    assert gd.empfehle(g, REEL, sicher=True)[0] == gd.STANDARD, "einmal ist noch kein Geschmack"
    waehle(g, "b", 2)
    assert gd.empfehle(g, REEL, sicher=True)[0] == {**gd.STANDARD, "tempo": "ruhig", "uebergang": "weich", "bogen": "steigend"}


def test_andere_videoart_bleibt_unberuehrt():
    g = gd.lade()
    for w in "abc":
        waehle(g, w, 2)
    assert gd.empfehle(g, {"format": "quer", "laenge": "lang", "art": "youtube"}, sicher=True)[0] == gd.STANDARD


def test_umentschieden_zaehlt_nur_die_letzte_wahl():
    g, h = gd.lade(), gd.lade()
    waehle(g, "a", 3)
    waehle(g, "a", 2)
    waehle(h, "a", 2)
    ohne_nr = lambda x: [{k: v for k, v in b.items() if k != "nr"} for b in belege(x)]
    assert ohne_nr(g) == ohne_nr(h)


def test_gleiche_verlierer_zaehlen_nur_einmal():
    """Zwei nicht gewählte Varianten mit hartem Schnitt sind nicht doppelt so viel Kritik am harten Schnitt."""
    g = gd.lade()
    waehle(g, "a", 2)
    assert sum(b["wahl"].get("uebergang") == "schnitt" for b in belege(g)) == 1


def test_was_ueberall_gleich_war_lernt_nichts():
    g = gd.lade()
    assert "look" not in waehle(g, "a", 2) and "einstieg" not in waehle(g, "b", 3)
    assert not any({"look", "einstieg"} & b["noten"].keys() for b in belege(g))


def test_nachtraeglich_geaendertes_zaehlt_nicht_als_gewaehlt():
    """Ruhig gewählt, dann „schneller“ gesagt: Das ruhige Tempo hat gerade nicht gefallen."""
    g = gd.lade()
    assert waehle(g, "a", 2, {**GRUPPE[1]["wahl"], "tempo": "zügig"}) == {"uebergang": "weich", "bogen": "steigend"}


def test_unbekanntes_tempo_wird_uebergangen():
    g = gd.lade()
    assert "tempo" not in waehle(g, "a", 1, {**gd.STANDARD, "tempo": None})


def test_wahl_loeschen_nimmt_alles_mit():
    g = gd.lade()
    waehle(g, "a", 2)
    waehle(g, "b", 3)
    n = len(belege(g))
    gd.loesche(g, belege(g)[0]["nr"])
    assert 0 < len(belege(g)) < n and all(b["wahl"].get("tempo") != "ruhig" or b["noten"]["tempo"] < 3 for b in belege(g))
    assert "Variante" in gd.als_text(g)


# --- Spannungsbogen im Gedächtnis -----------------------------------------------------------------
@pytest.mark.parametrize("text, note", [("Spannung super", 5), ("der Höhepunkt nervt", 1), ("Spannungsbogen gefällt mir", 5)])
def test_bogen_in_der_begruendung(text, note):
    assert gd.deute(text)[0] == {"bogen": note}


def test_ohne_spannungsbogen_gilt_trotz_erfahrung(ordner):
    g = gd.lade()
    for i in range(4):
        gd.bewerte(g, i, {"version": 1, "erfahrung": {"kontext": REEL, "wahl": {**gd.STANDARD, "bogen": "wellen"}}}, 5, "Spannung perfekt")
    gd.speichere(g)
    assert "bogen" in auftrag.regeln("Reel, 6 Sekunden, ohne Spannungsbogen")["fest"]
    assert not cli.main(["mach", str(ordner), "Reel, 6 Sekunden", "--nur-plan", "--sicher"])
    p = plan_von(ordner)
    assert p["auftrag"]["bogen"] == "wellen" and p["erfahrung"]["wahl"]["bogen"] == "wellen"
    assert "Tempo in Wellen" in fassung.entschieden({}, p)
    assert not cli.main(["mach", str(ordner), "Reel, 6 Sekunden, ohne Spannungsbogen", "--nur-plan", "--sicher"])
    assert plan_von(ordner)["auftrag"]["bogen"] is None


# --- Der ganze Weg --------------------------------------------------------------------------------
def test_wahl_wird_beim_fertigrechnen_gemerkt(ordner, capsys):
    satz = "Reel, 6 Sekunden, am Anfang rot"
    assert not cli.main(["varianten", str(ordner), satz])
    p, aus = Projekt(ordner), capsys.readouterr().out
    assert app.projekt_stand("x", p)["fassungen"][1]["variante"].startswith("„ruhig“: ruhiger")
    assert "lerne" in aus and [p.plan_laden(n)["variante"]["nr"] for n in (1, 2, 3)] == [1, 2, 3]
    assert not belege(gd.lade())

    assert not cli.main(["render", str(ordner), "--version", "3", "--vorschau"])
    assert not belege(gd.lade()), "eine Vorschau ist noch keine Wahl"

    assert not cli.main(["render", str(ordner), "--version", "2"])
    aus = capsys.readouterr().out
    assert "„ruhig“" in aus and "Schnitttempo" in aus and "gedaechtnis --loesche" in aus
    gut = next(b for b in belege(gd.lade()) if b["noten"]["tempo"] > 3)
    assert gut["wahl"] == {"tempo": "ruhig", "uebergang": "weich", "bogen": "steigend"}

    # Erst ändern, dann fertig rechnen: Die Herkunft bleibt, auch wenn für die neue Länge alles neu gebaut wird
    assert not cli.main(["aendere", str(ordner), "--version", "1", "8 Sekunden", "--vorschau"])
    assert not cli.main(["render", str(ordner)])
    gut = next(b for b in belege(gd.lade()) if b["noten"]["tempo"] > 3)
    assert gut["wahl"]["tempo"] == "normal", "die letzte Wahl gilt"


def test_am_handy_gewaehlt(drin, ordner):
    assert not cli.main(["varianten", str(ordner), "Reel, 6 Sekunden", "--anzahl", "2"])
    ordner.rename(drin.app.ablage.haupt / "Dreh")
    assert drin.json("POST", "/api/tu", {"p": "Dreh", "was": "rendern", "fassung": 2, "ziel": "schnell"})[0] == 200
    ende = time.time() + 180
    while not belege(gd.lade()) and time.time() < ende:
        time.sleep(.3)
    assert next(b for b in belege(gd.lade()) if b["noten"]["tempo"] > 3)["wahl"]["tempo"] == "ruhig"


def test_agent_kann_die_gewaehlte_variante_aendern():
    f = mcp.WERKZEUGE["aendere"][-1]
    assert f({"ordner": "o", "wunsch": "Titel weg", "version": 2})[:2] == ["aendere", "--version=2"] and "--version" not in " ".join(f({"ordner": "o", "wunsch": "Titel weg"}))


def test_ohne_nummer_wird_nicht_geraten(ordner, capsys):
    """Nach den Varianten ist die letzte zufällig die neueste. Das ist keine Wahl."""
    assert not cli.main(["varianten", str(ordner), "Reel, 6 Sekunden", "--anzahl", "2"])
    capsys.readouterr()
    assert not cli.main(["render", str(ordner)])
    assert "--version" in capsys.readouterr().out and not belege(gd.lade())


def test_gelernte_variante_wird_nicht_doppelt_angeboten(ordner, capsys):
    """Ist „ruhig“ schon der eigene Geschmack, kommt dafür eine andere Variante dazu."""
    g = gd.lade()
    for w in "abc":
        waehle(g, w, 2)
    gd.speichere(g)
    assert not cli.main(["varianten", str(ordner), "Reel, 14 Sekunden"])
    wahl = capsys.readouterr().out.split("Zur Auswahl:")[1]
    assert "„wie gesagt“" in wahl and "„schnell“" in wahl and "„höhepunkt“" in wahl and "„ruhig“" not in wahl
