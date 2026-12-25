"""Looks nach Augenschein: alle Farbstimmungen an einem Bild aus dem eigenen Material."""
import json

import numpy as np
import pytest
from hilfen import plan_von
from PIL import Image
from test_gespraech import spiele

from monk import cli, effekte as ef, looks, verstehen as vs


def test_jeder_gezeigte_look_laesst_sich_genau_so_sagen():
    for n in looks.NAMEN:
        e = vs.aenderung(looks.satz(n))
        assert ef.STIL[n][2]["filter"] and e["stil"] == n and not e["offen"], looks.satz(n)


@pytest.mark.parametrize("text", ["Look weg", "ohne Look", "den Look bitte weg", "kein Look", "Stil raus", "Der Look soll raus"])
def test_look_weg(text):
    e = vs.aenderung(text)
    assert e["filter_weg"] == [(None, "alle")] and not e["offen"]


def test_nur_der_genannte_look_geht_weg():
    assert vs.aenderung("VHS-Look weg")["filter_weg"] != [(None, "alle")]
    assert vs.aenderung("im VHS-Look")["filter_weg"] == [] and vs.aenderung("im VHS-Look")["stil"] == "vhs"


@pytest.mark.parametrize("text,soll", [("zeig mir die Looks", True), ("Welche Looks gibt es?", True), ("Looks für Szene 3", 3), ("im Kino-Look", None), ("Look weg", None),
                                       ("Szene 3 im VHS-Look", None), ("zeig mir Berge", None)])
def test_frage_nach_den_looks(text, soll):
    assert looks.gewuenscht(text) == soll


def test_uebersicht_vor_und_nach_der_ersten_fassung(ordner, capsys):
    assert not cli.main(["looks", str(ordner)])
    blatt = ordner / "autovideomonk" / "boegen" / "looks.jpg"
    b, h = Image.open(blatt).size
    assert str(blatt) in capsys.readouterr().out and h > 5 * 180 and b > 900
    assert cli.main(["looks", str(ordner), "2"]) == 2 and "noch keine Fassung" in capsys.readouterr().err
    assert not cli.main(["mach", str(ordner), "8 Sekunden, am Anfang rot", "--nur-plan"])
    blatt.unlink()
    assert not cli.main(["looks", str(ordner), "1"]) and blatt.is_file()
    bild = np.asarray(Image.open(blatt).convert("RGB")).astype(int)
    r, g, b = bild[100, 170]                                # Szene 1 ist rot, das erste Bild ist wie gefilmt
    assert r > g + 60 and r > b + 60
    assert cli.main(["looks", str(ordner), "99"]) == 2 and "Szene 99 gibt es nicht" in capsys.readouterr().err
    assert plan_von(ordner)["version"] == 1


def test_im_gespraech_ohne_neue_fassung(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "10 Sekunden, am Anfang rot"),
        ("Wo wird es gezeigt", "los"),
        ("Was soll anders", "zeig mir die Looks"),
        ("looks.jpg.*Was soll anders", "ende"),
    ], oeffne=lambda v: None)
    assert "nicht verstanden" not in t and plan_von(ordner)["version"] == 1


def test_auf_der_handyseite(drin, haupt, ordner):
    ordner.rename(haupt / "Farben")
    assert not cli.main(["mach", str(haupt / "Farben"), "8 Sekunden, am Anfang rot", "--vorschau"])
    l = drin.json("GET", "/api/fassung?p=Farben&v=1")[1]["looks"]
    assert [x["id"] for x in l] == list(looks.NAMEN) and "Look" in json.dumps(l)
    gesehen = {}
    for x in ("", "noir", "vhs"):
        s, k, b = drin("GET", f"/look?p=Farben&v=1&nr=1&look={x}")
        assert s == 200 and k["Content-Type"] == "image/jpeg"
        gesehen[x] = b
    assert len(set(gesehen.values())) == 3
    for schlecht in ("v=1&nr=1&look=../../x", "v=1&nr=1&look=onetake", "v=1&nr=99&look=vhs", "v=7&nr=1&look=vhs"):
        assert drin("GET", f"/look?p=Farben&{schlecht}")[0] == 404, schlecht
