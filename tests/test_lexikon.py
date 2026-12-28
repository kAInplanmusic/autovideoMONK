"""Fachwörter, eigene Namen und das Nachschlagewerk"""
import re

import numpy as np
import pytest

from monk import MonkFehler, cli, effekte as ef, katalog, lexikon as lx, plan


@pytest.fixture(autouse=True)
def eigener_rechner(tmp_path, monkeypatch):
    monkeypatch.setattr(lx, "einstellungsdatei", lambda: tmp_path / "config" / "einstellungen.env")
    return tmp_path


def test_liste_ist_sauber():
    gesehen, worte = {}, 0
    for e in lx._mitgeliefert():
        assert e["gebiet"] in lx.NAME and len(e["bild"]) > 2 and e["suche"], e
        assert all(len(s.split()) <= 40 and "|" not in s for s in e["suche"]), e["name"]         # das Bildmodell liest höchstens 64 Stücke
        for w, vage in e["worte"]:
            k = lx._form(w)
            assert k and (k not in gesehen or gesehen[k][1] or vage or gesehen[k][0] == e["name"]), (w, e["name"], gesehen.get(k))
            gesehen[k] = (e["name"], vage)
            worte += 1
    assert worte > 1500


def test_deutsch_und_englisch_fuehren_zum_selben_bild():
    for a, b in (("Froschperspektive", "low angle"), ("Stencil", "Matrize"), ("Großaufnahme", "close-up"), ("Zukunft", "future")):
        x, y = lx.finde(a, ("tattoo", "film")), lx.finde(b, ("tattoo", "film"))
        assert x and y and x[0][0]["name"] == y[0][0]["name"], (a, b)


@pytest.mark.parametrize("wort,name", [("Oberfräse", "Oberfräse"), ("dovetail joint", "Holzverbindung"), ("Damaststahl", "Messerbau"), ("plasma cutter", "Plasmaschneider"), ("Boombox", "Ghettoblaster"),
                                       ("sound check", "Soundcheck"), ("Diskokugel", "Discokugel"), ("Frequenzweiche", "Frequenzweiche"), ("skull", "Totenkopf"), ("Vocals aufnehmen", "Gesangsaufnahme")])
def test_werkstatt_und_musikvideo(wort, name):
    assert [e["name"] for e, _, _ in lx.finde(wort)] == [name]


@pytest.mark.parametrize("satz", ["meine Mutter im Garten", "wir essen Brot", "ich esse Kuchen", "die Feder vom Vogel", "Körner im Brot", "Drachen steigen lassen"])
def test_neue_fachwoerter_stoeren_den_alltag_nicht(satz):
    fach = {"Sechskantmutter", "Schmiedefeuer", "Anreißen", "Drachenmotiv", "Kugellager"}
    assert not fach & {e["name"] for e, _, _ in lx.finde(satz)}


def test_mehrdeutiges_nur_im_passenden_gebiet():
    assert [e["name"] for e, _, _ in lx.finde("Flash am Himmel")] == ["Himmel"] and lx.suchtexte("Flash") == [[("Flash", 1)]]
    assert lx.finde("Flash", ("tattoo",)) and lx.finde("Flash neben dem Tattoo")


def test_gefuehl_nur_allein():
    assert len(lx.suchtexte("Zukunft")) > 1 and len(lx.suchtexte("die Hoffnung")) > 1
    (teile,) = lx.suchtexte("Hoffnung Straße 5")
    assert teile[0][0] == "Hoffnung Straße 5" and len(teile) == 2


def test_namen_sind_keine_motive():
    assert [e["name"] for e, _, _ in lx.finde("Frau Müller lacht")] == ["Frau", "Lachen"] and not lx.finde("Herr Bäcker")


def test_zusatz_im_wunsch_bleibt_erhalten():
    (teile,) = lx.suchtexte("Stencil auf dem Unterarm im Studio")
    assert teile[0][0] == "Stencil auf dem Unterarm im Studio" and teile[0][1] >= teile[1][1]


def test_eigenes_wort(capsys):
    assert cli.main(["lexikon", "Bello", "brauner Hund mit weißer Pfote"]) == 0
    assert lx.suchtexte("Bello am Strand") == [[("brauner Hund mit weißer Pfote am Strand", 1)]]
    assert cli.main(["lexikon", "Bello", "schwarzer Hund"]) == 0          # das Neue gilt
    assert lx.suchtexte("Bello") == [[("schwarzer Hund", 1)]] and lx.eigene().read_text(encoding="utf-8").count("Bello") == 1
    assert cli.main(["lexikon"]) == 0 and "Bello" in capsys.readouterr().out
    assert cli.main(["lexikon", "--weg", "Bello"]) == 0
    assert lx.suchtexte("Bello") == [[("Bello", 1)]]


def test_eigenes_wort_geht_vor():
    lx.merke("Stencil", "rotes Schild an der Tür")
    assert lx.suchtexte("Stencil") == [[("rotes Schild an der Tür", 1)]]


def test_unsinn_wird_gesagt():
    for schlecht in (("a", "b"), ("Bello", "x")):
        with pytest.raises(MonkFehler):
            lx.merke(*schlecht)
    with pytest.raises(MonkFehler):
        lx.vergiss("Gibtsnicht")
    lx.merke("Be|llo", "ein Hund | mit ; Hut")
    assert [e["name"] for e in lx._eigene_eintraege()] == ["Be llo"]


@pytest.mark.parametrize("satz,soll", [
    ("Bello ist mein brauner Hund", ("Bello", "brauner Hund")), ("Bella ist unsere rote Katze.", ("Bella", "rote Katze")), ("Bei Reels immer hochkant", None), ("Musik ist mir wichtig", None),
    ("Das ist mein Lieblingslook", None), ("Schwarzweiß ist der beste Look", None), ("Bello ist nicht der Hund", None),
])
def test_merksatz_mit_namen(satz, soll):
    assert lx.aus_merksatz(satz) == soll


class Augen:
    """Findet ein Bild nur unter seinem englischen Namen"""
    wege = {"stencil": 0, "road": 1, "horizon": 1}

    def texte(self, texte):
        v = np.zeros((len(texte), 3), np.float32)
        for i, t in enumerate(texte):
            v[i, next((k for w, k in self.wege.items() if w in t.lower() and "matrize" not in t.lower()), 2)] = 1
        return v


def test_suche_nutzt_das_lexikon():
    a = object.__new__(plan.Auswahl)
    a.augen, a.t, a.vek = Augen(), np.arange(2.), np.array([[1, 0, 0], [0, 1, 0]], np.float32)
    assert a._sim("Hektografie")[0] > .5 > a._sim("Hektografie")[1]
    assert a._sim("Zukunft")[1] > .9 and a._sim("Zukunft")[0] < .1


def test_dateiname_mit_anderem_wort():
    a = object.__new__(plan.Auswahl)
    a.clips = [type("C", (), {"name": n}) for n in ("matrize_01.mp4", "strand.mp4")]
    a.ci, a._merk, a.gebiete = np.array([0, 1]), {}, ("tattoo",)
    assert list(a._name("Stencil")) == [1, 0] and list(a._name("Strand")) == [0, 1]


def test_wortlisten_zeigen_auf_echte_looks():
    for k, name in ef.REGIE_AUCH.items():
        assert name in ef.REGIE, k
    assert "wedding film" in ef.STIL["hochzeit"][0] or "bridal" in ef.STIL["hochzeit"][0]
    alle = [w for v in ef.FILTER.values() for w in v[0]]
    assert len(alle) == len(set(alle)), sorted({w for w in alle if alle.count(w) > 1})


def test_katalog_kennt_andere_namen():
    for frage, soll in (("Matrize", "Stencil"), ("frame rate", "Framerate"), ("tripod", "Stativ")):
        assert katalog.suche(frage)[0]["name"] == soll
    namen = [e["name"].lower() for e in katalog.alle()]
    assert len(namen) == len(set(namen)) and len(namen) > 480


def test_beispielsaetze_im_katalog_werden_verstanden():
    from monk import auftrag as at, verstehen as vs
    schlecht = []
    for e in katalog.alle():
        for satz in re.findall(r'Auftrag: "([^"]+)"', e["text"]):
            a = at.regeln(satz)
            if a["unklar"] or {k: v for k, v in a.items() if v != at.LEER.get(k)} == {}:
                schlecht.append((e["name"], satz, a["unklar"]))
        for satz in re.findall(r'Änderung: "([^"]+)"', e["text"]):
            if vs.aenderung(satz, (), 12)["offen"]:
                schlecht.append((e["name"], satz))
    assert not schlecht, schlecht


@pytest.mark.parametrize("wort", ["mager", "leider", "Hip-Hop", "fresh coffee", "Baseball caps", "coming back", "Porsche 911 RS", "chicken wrap", "Blackout im Viertel", "frische Blumen"])
def test_im_tattoovideo_ist_nicht_alles_tattoo(wort):
    assert "tattoo" not in str(lx.suchtexte(wort, ("tattoo",))[0][1:]) and "pain" not in str(lx.suchtexte(wort))


def test_im_tattoovideo_gelten_die_fachwoerter_weiter():
    for wort, bild in (("Nadel", "tattoo needles"), ("Nadel in Nahaufnahme", "tattoo needles"), ("die Linien", "tattoo linework outline"), ("frisch", "fresh tattoo")):
        assert bild in [x for x, _ in lx.suchtexte(wort, ("tattoo",))[0]], wort


def test_nahaufnahme_vom_hund_sucht_kein_gesicht():
    assert "close-up of a dog" in [x for x, _ in lx.suchtexte("Hund in Nahaufnahme")[0]]
    assert "close-up of a face" in [x for x, _ in lx.suchtexte("Nahaufnahme")[0]]
    assert "face" not in str(lx.suchtexte("close-up of the kettle")[0][1:])
