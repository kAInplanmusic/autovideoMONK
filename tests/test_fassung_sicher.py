"""Eine Fassung gibt es erst, wenn ihr Video fertig ist. Scheitert etwas, bleibt alles beim Alten und das Projekt benutzbar."""
import pytest
from test_monk import ff, klick, ordner, plan_von, sauber  # noqa: F401

from monk import MonkFehler, cli, pruefen, rendern
from monk.projekt import Projekt


@pytest.fixture
def fertig(ordner):
    assert cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau"]) in (0, 3)
    return ordner


def nummern(o):
    return [plan["version"] for plan in [Projekt(o).plan_laden(int(x.stem[6:])) for x in Projekt(o).plaene()]]


def test_fehlende_lut_haengt_das_projekt_nicht_auf(fertig, capsys):
    assert cli.main(["aendere", str(fertig), "--lut", "fehlt.cube", "--vorschau"]) == 2
    assert "LUT-Datei fehlt: fehlt.cube" in capsys.readouterr().err and nummern(fertig) == [1]
    assert cli.main(["mach", str(fertig), "4 Sekunden", "--lut", "fehlt.cube", "--nur-plan"]) == 2 and nummern(fertig) == [1]
    assert cli.main(["aendere", str(fertig), "Titel Hallo", "--vorschau"]) in (0, 3)
    assert nummern(fertig) == [1, 2] and not plan_von(fertig)["auftrag"].get("lut")


def test_spaeter_geloeschte_lut_nennt_den_ausweg(fertig, capsys):
    (fertig / "look.cube").write_text("LUT_3D_SIZE 2\n" + "\n".join(f"{r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1)) + "\n")
    assert cli.main(["aendere", str(fertig), "--lut", "look.cube", "--vorschau"]) in (0, 3)
    (fertig / "look.cube").unlink()
    capsys.readouterr()
    assert cli.main(["aendere", str(fertig), "Titel Hallo", "--vorschau"]) == 2
    assert '--lut ""' in capsys.readouterr().err and nummern(fertig) == [1, 2]
    assert cli.main(["aendere", str(fertig), "Titel Hallo", "--lut", "", "--vorschau"]) in (0, 3)
    assert nummern(fertig) == [1, 2, 3]


def test_kaputte_lut_hinterlaesst_keine_fassung(fertig):
    (fertig / "kaputt.cube").write_text("das ist keine Farbtabelle")
    assert cli.main(["aendere", str(fertig), "--lut", "kaputt.cube", "--vorschau"]) == 2 and nummern(fertig) == [1]


def test_unbekannte_ausgabe_hinterlaesst_keine_fassung(fertig, monkeypatch):
    monkeypatch.setenv("MONK_AUSGABE", "quatsch")
    assert cli.main(["render", str(fertig), "--vorschau"]) == 2 and nummern(fertig) == [1]


@pytest.mark.parametrize("fehler, code", [(MonkFehler("geht nicht"), 2), (OSError(28, "voll"), 2), (KeyboardInterrupt(), 130)])
def test_abbruch_beim_rechnen_hinterlaesst_keine_fassung(fertig, monkeypatch, fehler, code):
    def platzt(*a, **k):
        raise fehler
    with monkeypatch.context() as m:
        m.setattr(rendern, "rendere", platzt)
        assert cli.main(["aendere", str(fertig), "Titel Hallo", "--vorschau"]) == code
    assert nummern(fertig) == [1]
    assert cli.main(["aendere", str(fertig), "Titel Hallo", "--vorschau"]) in (0, 3) and nummern(fertig) == [1, 2]


def test_fertiges_video_behaelt_seine_fassung(fertig, monkeypatch):
    """Geht erst die Prüfung danach schief, ist das Video da. Dann muss auch der Plan dazu da sein."""
    def platzt(*a, **k):
        raise MonkFehler("Prüfung geht nicht")
    monkeypatch.setattr(pruefen, "pruefe_video", platzt)
    assert cli.main(["aendere", str(fertig), "Titel Hallo", "--vorschau"]) == 2
    assert nummern(fertig) == [1, 2] and Projekt(fertig).fertige(2)
