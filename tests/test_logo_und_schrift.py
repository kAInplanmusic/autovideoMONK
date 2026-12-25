"""Logo, eigene Schrift, Größe und Platz des Titels. Gemessen wird im fertigen Bild."""
import shutil

import numpy as np
import pytest
from hilfen import bilder, plan_von
from PIL import Image, ImageDraw

from monk import auftrag as at, cli, gestaltung as g, titel, verstehen as vs
from monk.projekt import Projekt


def aend(t):
    return {k: v for k, v in vs.aenderung(t, (), 9).items() if v not in (None, [], {}, False) and k != "klar"}


@pytest.mark.parametrize("text,auf,aendern", [
    ("mit Logo", {"logo": "?"}, {"felder": {"logo": "?"}}),
    ("Logo unten links", {"logo": "?", "logo_ecke": "unten links"}, {"felder": {"logo": "?", "logo_ecke": "unten links"}}),
    ("unser Logo oben links, hochkant", {"logo": "?", "logo_ecke": "oben links", "format": "9:16"}, {"felder": {"logo": "?", "logo_ecke": "oben links", "format": "9:16"}}),
    ("ohne Logo", {}, {"felder": {"logo": None}}), ("das Logo weg", {}, {"felder": {"logo": None}}),
    ("am Ende das Logo", {"szenen": [{"wo": "ende", "suche": "Logo"}]}, {"szene_wo": [("ende", "Logo")]}),
    ("Titel größer", {"titel_groesse": 1.3}, {"schild": {"mal": 1.3}}), ("der Titel ist zu groß", {"titel_groesse": .77}, {"schild": {"mal": .77}}),
    ("Titel Neubau, Titel unten", {"titel": "Neubau", "titel_lage": "unten"}, {"titel": "Neubau", "schild": {"lage": "unten"}}),
    ("am Ende das Auto mit Logo", {"szenen": [{"wo": "ende", "suche": "Auto mit Logo"}]}, {"szene_wo": [("ende", "Auto mit Logo")]}),
    ("mit Firmenlogo", {"logo": "?"}, {"felder": {"logo": "?"}}),
    ("Titel kleiner und unten", {"titel_groesse": .77, "titel_lage": "unten"}, {"schild": {"mal": .77, "lage": "unten"}}),
    ("Titel in die Mitte", {"titel_lage": "mitte"}, {"schild": {"lage": "mitte"}}),
])
def test_saetze(text, auf, aendern):
    assert {k: v for k, v in at.regeln(text).items() if v != at.LEER[k] and k != "fest"} == auf and aend(text) == aendern


@pytest.fixture
def mit_logo(ordner):
    x = Image.new("RGBA", (400, 300))           # viel durchsichtiger Rand, der nicht mitzählen darf
    ImageDraw.Draw(x).rectangle((100, 100, 299, 199), fill=(255, 0, 255, 255))
    x.save(ordner / "Logo_weiß.png")
    return ordner


def lila(video, b=160, h=90):
    """Rahmen (links, oben, rechts, unten) der Logofarbe im ersten, mittleren und letzten Bild vor der Schlussblende"""
    f = bilder(video, b, h).astype(int)
    aus = []
    for x in (f[0], f[len(f) // 2], f[-26]):
        y, z = np.nonzero((x[..., 0] > 170) & (x[..., 2] > 170) & (x[..., 1] < 90))
        aus.append((z.min() / b, y.min() / h, (z.max() + 1) / b, (y.max() + 1) / h) if len(z) else None)
    return aus


def video(o):
    return max((o / "autovideomonk" / "fertig").glob("*.mp4"), key=lambda f: f.stat().st_mtime)


def test_logo_liegt_ueber_dem_ganzen_video(mit_logo, capsys):
    assert cli.main(["mach", str(mit_logo), "4 Sekunden, 16:9, mit Logo", "--vorschau", "--ohne-nummern"]) in (0, 3)
    p = plan_von(mit_logo)
    assert p["auftrag"]["logo"] == "Logo_weiß.png" and "Fotos im Ordner" not in " ".join(p["hinweise"])
    orte = lila(video(mit_logo))
    assert all(orte) and all(abs(x[2] - .95) < .02 and abs(x[1] - .05) < .025 for x in orte), orte
    assert orte[0][3] - orte[0][1] == pytest.approx(.10, abs=.025)          # 2 zu 1, ein Fünftel der kurzen Seite breit
    # Ecke wechseln baut nur den Schluss neu, "ohne Logo" nimmt es weg
    assert cli.main(["aendere", str(mit_logo), "Logo unten links", "--vorschau"]) in (0, 3) and "Logo unten links" in capsys.readouterr().out
    assert all(abs(x[0] - .05) < .02 and abs(x[3] - .95) < .025 for x in lila(video(mit_logo)))
    assert cli.main(["aendere", str(mit_logo), "ohne Logo", "--vorschau"]) in (0, 3) and lila(video(mit_logo)) == [None] * 3


def test_logo_fehlt_oder_ist_kaputt(ordner, capsys):
    assert cli.main(["mach", str(ordner), "4 Sekunden, mit Logo", "--vorschau"]) == 2 and "logo.png" in capsys.readouterr().err
    (ordner / "logo.png").write_bytes(b"kein Bild")
    assert cli.main(["mach", str(ordner), "4 Sekunden, mit Logo", "--vorschau"]) == 2 and "nicht lesen" in capsys.readouterr().err
    assert cli.main(["mach", str(ordner), "4 Sekunden", "--logo", "../../etc/passwd", "--vorschau"]) == 2 and not Projekt(ordner).plaene()


def test_logo_bleibt_auf_dem_bild_und_neben_den_knoepfen(tmp_path):
    x = Image.new("RGBA", (300, 100), (255, 0, 255, 255))
    x.save(tmp_path / "x.png")
    for (b, h), extra in (((1920, 1080), {"balken": 2.39}), ((1080, 1920), {})):
        for ecke in ("oben rechts", "unten links"):
            p = {"bilder": 10, "fps": 25, "groesse": [b, h], "auftrag": {"logo_ecke": ecke, **extra}}
            kette, (x0, y0, lb, lh) = titel.logo(p, tmp_path / "x.png", tmp_path, b, h)
            assert f"overlay={x0}:{y0}:" in kette and Image.open(tmp_path / "logo.png").size == (lb, lh)
            frei, rest = g.freiraum(b, h), g.balken(p, h)
            assert x0 >= b * frei[2] - 1 and x0 + lb <= b * (1 - frei[3]) + 1 and y0 >= max(rest, h * frei[0] - 1) and y0 + lh <= min(h - rest, h * (1 - frei[1]) + 1)


def test_titel_groesse_platz_und_schrift():
    p = lambda **a: {"bilder": 250, "fps": 25, "groesse": [1920, 1080], "auftrag": {"titel": "Neubau", **a}}
    s = lambda **a: titel.schilder(p(**a), 1920, 1080)[0]
    normal, gross, unten, mitte = s(), s(titel_groesse=1.3), s(titel_lage="unten"), s(titel_lage="mitte")
    assert gross[1].height == pytest.approx(1.3 * normal[1].height, rel=.03) and s(titel_groesse=.5)[1].height < .6 * normal[1].height
    lage = lambda x: (x[3] + x[1].height / 2) / 1080
    assert lage(normal) < .3 < lage(mitte) < .55 < .7 < lage(unten) < .95
    assert titel.schilder(p(titel="Ein sehr langer Titel mit vielen Worten für den Film", titel_groesse=2.0), 1920, 1080)[0][1].width <= 1920


def test_groesser_ohne_titel_und_eigene_schrift(ordner, capsys):
    assert cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau"]) in (0, 3)
    assert cli.main(["aendere", str(ordner), "Titel größer", "--vorschau"]) == 2 and "noch keinen Titel" in capsys.readouterr().err
    (ordner / "kaputt.ttf").write_bytes(b"x")
    assert cli.main(["aendere", str(ordner), "Titel Neubau", "--schrift", "kaputt.ttf", "--vorschau"]) == 2 and "keine Schrift" in capsys.readouterr().err
    if not g.schriften():
        pytest.skip("keine Schrift auf diesem Rechner")
    shutil.copy(g.schriften()[-1], ordner / "meine.ttf")
    assert cli.main(["aendere", str(ordner), "Titel Neubau größer", "--schrift", "meine.ttf", "--vorschau"]) in (0, 3)
    t, p = capsys.readouterr().out, plan_von(ordner)
    assert p["auftrag"]["schrift"] == "meine.ttf" and p["auftrag"]["titel_groesse"] == 1.3 and "Schrift größer" in t and "eigene Schrift" in t
    assert titel.waehle_schrift("Neubau", ordner / "meine.ttf")[0] == str(ordner / "meine.ttf")


def test_logo_im_gespraech(mit_logo, monkeypatch, capsys):
    from monk import gespraech
    g_ = object.__new__(gespraech.Gespraech)
    g_.au, g_.p, g_.wunsch, gesagt = dict(at.LEER), Projekt(mit_logo), [], []
    g_.sage = lambda *t: gesagt.extend(t)
    g_._lieder = lambda: []
    assert g_._andere_antwort("Titel Neubau größer, mit Logo unten links") and g_.au["logo"] == "Logo_weiß.png"
    assert "Schrift: größer" in g_.zusammenfassung() and "Logo: unten links" in g_.zusammenfassung()
    g_._uebernimm("ohne Logo, am Ende die blaue Fläche")
    assert g_.au["logo"] is None
    (mit_logo / "Logo_weiß.png").unlink()
    g_._andere_antwort("mit Logo")
    assert g_.au["logo"] is None and "Ich finde kein Logo" in " ".join(gesagt)


@pytest.mark.parametrize("masse", [(1920, 1080), (1080, 1920), (1080, 1080)])
@pytest.mark.parametrize("lage", ["oben", "unten"])
def test_langer_titel_weicht_dem_logo_aus(tmp_path, masse, lage):
    Image.new("RGBA", (200, 100), (255, 0, 255, 255)).save(tmp_path / "x.png")
    for seite in ("links", "rechts"):
        p = {"bilder": 250, "fps": 25, "groesse": list(masse), "auftrag": {"titel": "Der große Umbau unserer alten Werkstatt in Stuttgart", "titel_lage": lage, "logo_ecke": f"{lage} {seite}"}}
        _, (x, y, b, h) = titel.logo(p, tmp_path / "x.png", tmp_path, *masse)
        _, bild, tx, ty, *_ = titel.schilder(p, *masse, logo_da=(x, y, b, h))[0]
        a, d = tx + np.array(bild.getchannel("A").getbbox())[[0, 2]], ty + np.array(bild.getchannel("A").getbbox())[[1, 3]]
        assert a[1] <= x or x + b <= a[0] or d[1] <= y or y + h <= d[0], (a, d, (x, y, b, h))
        assert 0 <= d[0] and d[1] <= masse[1]
