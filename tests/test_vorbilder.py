"""Der Ordner mit Vorbildern: Notizen lesen, Stilrichtungen auseinanderhalten, nie ein Video holen."""
import shutil

import numpy as np
import pytest
from hilfen import ff, klick

from monk import cli, gedaechtnis as gd, sichten, vorbilder as vb


# --- Notizen ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("notiz,gut,weg", [
    ("Tempo super, Farben nicht übernehmen", {"tempo"}, {"look"}),
    ("gut: Einstieg, Schnitt auf Schlag\nnicht übernehmen: Farben, Schrift", {"einstieg", "tempo"}, {"look"}),
    ("Tempo und Übergänge super, Farben egal", {"tempo", "uebergang"}, {"look"}),
    ("geiler Rhythmus. Farben sind mir zu blau, nicht übernehmen", set(), {"look"}),
    ("Farben ignorieren", set(), {"look"}),
    ("toller Look", {"look"}, set()),
    ("", set(), set()),
])
def test_notiz_sagt_was_zaehlt(notiz, gut, weg):
    f = vb.fokus(notiz)
    assert f["gut"] >= gut and f["weg"] == weg and not f["gut"] & f["weg"]


@pytest.mark.parametrize("notiz,von,bis", [("ab 1:20 bis 2:40 die Montage", 80, 160), ("ab 0:20 perfekt", 20, None), ("Tempo, erste 30 Sekunden", 0, 30), ("0:05-0:15", 5, 15), ("nur bis 0:45", 0, 45), ("alles gut", 0, None)])
def test_nur_ein_ausschnitt(notiz, von, bis):
    f = vb.fokus(notiz)
    assert (f["von"], f["bis"]) == (von, bis)


# --- Der Ordner ------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def film(tmp_path_factory):
    """12 Sekunden, jede halbe Sekunde ein Schnitt genau auf den Schlag"""
    o = tmp_path_factory.mktemp("film")
    klick(o / "k.wav", dauer=12)
    farben = ["0xC02020", "0x20A020", "0x2030C0", "0xC0B020", "0xE0E0E0", "0x303030"]
    teile = ";".join(f"color={farben[i % 6]}:s=320x180:r=30:d={.25 if i == 0 else .5}[v{i}]" for i in range(24))
    ff("-f", "lavfi", "-i", "anullsrc", "-i", o / "k.wav", "-filter_complex", teile + ";" + "".join(f"[v{i}]" for i in range(24)) + "concat=n=24[v]", "-map", "[v]", "-map", "1:a", "-t", 11.7,
       "-c:v", "libx264", "-preset", "ultrafast", o / "film.mp4")
    return o / "film.mp4"


@pytest.fixture
def ordner_vorbilder(tmp_path, film):
    o = tmp_path / "Vorbilder"
    (o / "Werkstatt_Reel").mkdir(parents=True)
    (o / "Doku").mkdir()
    shutil.copy(film, o / "Werkstatt_Reel/funken.mp4")
    (o / "Werkstatt_Reel/funken.txt").write_text("Tempo super, Farben nicht übernehmen", encoding="utf-8")
    shutil.copy(film, o / "Doku/[Einstieg] messe.mp4")
    (o / "Werkstatt_Reel/links.txt").write_text("https://example.org/v/1  # Schnelle Nahaufnahmen zum Schluss\nhttps://example.org/v/2\n", encoding="utf-8")
    return o


def test_ordner_wird_gelernt(ordner_vorbilder, capsys):
    vorher = sorted(ordner_vorbilder.rglob("*"))
    assert cli.main(["vorbild", str(ordner_vorbilder)]) == 0
    t, g = capsys.readouterr().out, gd.lade()
    a, b = (next(x for x in g["belege"] if x["kontext"]["art"] == n) for n in ("werkstatt reel", "doku"))
    assert "look" not in a["noten"] and a["noten"]["tempo"] > 4 and a["wahl"]["tempo"] == "schnell"
    assert b["gewicht"]["einstieg"] > 1 > b["gewicht"]["tempo"]
    assert [(n["art"], "example.org/v/1" in n["text"]) for n in g["notizen"]] == [("werkstatt reel", True)]
    assert "https://example.org/v/2: Schreib dazu" in t and "0,5 s je Einstellung" in t and "auf dem Schlag" in t
    assert sorted(ordner_vorbilder.rglob("*")) == vorher                 # am Ordner selbst ändert sich nichts
    assert cli.main(["vorbild", str(ordner_vorbilder)]) == 0            # beim zweiten Mal ist nichts neu
    assert "Nichts Neues" in capsys.readouterr().out and len(gd.lade()["belege"]) == len(g["belege"])
    (ordner_vorbilder / "Werkstatt_Reel/funken.txt").write_text("Farben super", encoding="utf-8")
    cli.main(["vorbild", str(ordner_vorbilder)])                      # eine andere Notiz ersetzt die alte
    assert "look" in next(x for x in gd.lade()["belege"] if x["kontext"]["art"] == "werkstatt reel")["noten"] and len(gd.lade()["belege"]) == len(g["belege"])


def test_einzelne_datei_achtet_auch_auf_die_notiz(film):
    assert cli.main(["vorbild", str(film), "Tempo top, Farben nicht übernehmen", "--art", "reel"]) == 0
    b = gd.lade()["belege"][-1]
    assert "look" not in b["noten"] and b["noten"]["tempo"] == 5 and b["mass"]["laenge_im_mittel"] < .6


def test_nur_der_genannte_ausschnitt_wird_gemessen(film):
    v = vb.vermesse(film, vb.fokus("ab 0:02 bis 0:08"))
    assert v["dauer"] == pytest.approx(6, abs=.2)


# --- Stil im Auftrag --------------------------------------------------------------------------------------
def gelernt(*arten, laenge=1.4):
    with gd.offen() as g:
        for i, a in enumerate(arten):
            gd._beleg(g, f"x{i}", "vorbild", {"art": a, "format": "hochkant", "laenge": "kurz"}, {"tempo": "schnell"}, {"tempo": 5.0}, {"tempo": 1.5}, mass={"laenge_im_mittel": laenge, "auf_dem_schlag": .9})
    return gd.lade()


@pytest.mark.parametrize("text,stil,rest", [
    ("30 Sekunden, hochkant, im Stil Werkstatt_Reel", "werkstatt reel", "30 Sekunden, hochkant"), ("im Stil von Doku, 60 Sekunden", "doku", "60 Sekunden"),
    ("Stil: Doku", "doku", ""), ("30 Sekunden wie meine Doku-Vorbilder", "doku", "30 Sekunden"), ("30 Sekunden im Stil Kino", None, "30 Sekunden im Stil Kino"),
    ("eine Doku über Bienen", None, "eine Doku über Bienen"),
])
def test_stil_im_satz(text, stil, rest):
    gelernt("werkstatt reel", "doku")
    assert vb.stil_im_text(text) == (stil, rest)


def test_nachmessen_gegen_die_vorbilder():
    g = gelernt("reel", "reel", "reel", laenge=1.4)
    plan = {"erfahrung": {"kontext": {"art": "reel"}}, "bilder": 525, "fps": 25, "plaetze": [None] * 10}
    assert vb.vergleich(g, plan) == "Deine Vorbilder „reel“ schneiden im Mittel alle 1,4 s, dieses Video alle 2,1 s."
    assert vb.vergleich(g, {**plan, "erfahrung": {"kontext": {"art": "allgemein"}}}) == ""


def test_tempoverlauf_wird_erkannt():
    rate = lambda f: np.cumsum([1 / f(t) for t in np.linspace(0, 1, 40)])
    steigend = rate(lambda x: .5 + 3 * x)
    assert gd._bogenform(list(steigend[:-1] / steigend[-1] * 60), 60) == "steigend"
    assert gd._bogenform(list(np.arange(1, 60, 1.5)), 60) == "gleichmäßig"
    assert gd._bogenform([1, 2, 30], 60) == "gleichmäßig"


# --- Von selbst mitlesen -----------------------------------------------------------------------------------
def test_sichten_liest_den_ordner_mit_und_haelt_ihn_nicht_fuer_ein_projekt(tmp_path, monkeypatch, capsys):
    (tmp_path / "Vorbilder/Reel").mkdir(parents=True)
    (tmp_path / "Vorbilder/a.mp4").write_bytes(b"x")
    (tmp_path / "Dreh").mkdir()
    (tmp_path / "Dreh/b.mp4").write_bytes(b"x")
    assert [o.name for o in sichten.projekte(tmp_path)] == ["Dreh"]
    gesehen = []
    monkeypatch.setattr(sichten, "FRISCH", -5)
    monkeypatch.setattr(vb, "lerne", lambda o, melde: gesehen.append(o.name) or (2, 1, []))
    monkeypatch.setattr(sichten, "projekte", lambda h: [])
    sichten.rundgang([tmp_path])
    assert gesehen == ["Vorbilder"] and "2 neue Vorbilder" in capsys.readouterr().out


def test_halb_kopiertes_vorbild_wartet(tmp_path, monkeypatch):
    (tmp_path / "Vorbilder/Reel").mkdir(parents=True)
    (tmp_path / "Vorbilder/Reel/a.mp4").write_bytes(b"halb")
    gesehen = []
    monkeypatch.setattr(gd, "vermesse", lambda f, melde=print: gesehen.append(f.name) or {"dauer": 9, "format": "9:16", "laenge_im_mittel": 1., "auf_dem_schlag": None, "wahl": {}})
    monkeypatch.setattr(sichten, "projekte", lambda h: [])
    sichten.rundgang([tmp_path])
    assert not gesehen
    monkeypatch.setattr(sichten, "FRISCH", -5)
    sichten.rundgang([tmp_path])
    assert gesehen == ["a.mp4"]


# --- Im Gespräch -------------------------------------------------------------------------------------------
def test_gespraech_nimmt_den_stil_und_nur_einen_hoehepunkt(tmp_path):
    from monk.gespraech import Gespraech
    from monk.projekt import Projekt
    gelernt("doku")
    (tmp_path / "a.mp4").write_bytes(b"x")
    g = Gespraech(str(tmp_path), ein=lambda p: "ende", aus=lambda t="": None)
    g.p = Projekt(tmp_path)
    assert g._uebernimm("im Stil Doku") and g.art == "doku"
    g._uebernimm("der Höhepunkt ist der Hafen")
    g._uebernimm("der Höhepunkt ist das Feuerwerk")
    assert [(s["wo"], s["suche"]) for s in g.au["szenen"]] == [("hoehepunkt", "Feuerwerk")] and g.art == "doku"
