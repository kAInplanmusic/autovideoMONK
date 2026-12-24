"""„Kein Obst mehr“ nach der Vorschau: monk findet die Szenen selbst und tauscht nur sie."""
import pytest
from hilfen import plan_von

from monk import cli, verstehen as vs


def aend(t, n=9):
    e = vs.aenderung(t, (), n)
    return {k: v for k, v in e.items() if v not in (None, [], {}, False) and k not in ("klar", "rat")}


@pytest.mark.parametrize("text,motiv", [
    ("kein Obst mehr", "Obst"), ("bitte kein Obst mehr", "Obst"), ("keine Gesichter mehr", "Gesichter"), ("ohne Stuttgart", "Stuttgart"), ("ohne das Auto", "Auto"),
    ("ich möchte kein Obst mehr sehen", "Obst"), ("das Obst raus", "Obst"), ("die Flaschen bitte weg", "Flaschen"), ("nimm das Obst raus", "Obst"), ("keine roten Autos mehr zeigen", "roten Autos"),
])
def test_satz_wird_verstanden(text, motiv):
    assert aend(text) == {"nicht_mehr": [motiv]}


def test_mehrere_wuensche_auf_einmal():
    assert aend("kein Obst mehr, Musik leiser und Szene 3 raus") == {"nicht_mehr": ["Obst"], "raus": [3], "pegel": ("musik_db", -6)}
    assert aend("kein Obst und keine Autos mehr") == {"nicht_mehr": ["Obst", "Autos"]}


@pytest.mark.parametrize("text", ["keine Übergänge mehr", "ohne Schnickschnack und Effekte", "die Hälfte der Szenen raus", "die Szene mit dem Auto raus", "raus damit", "keine Ahnung",
                                  "nicht mehr so hektische Bilder", "ohne Pause", "keine Lust mehr", "der Rand muss weg", "kein Problem", "das Wackeln weg"])
def test_handwerk_ist_kein_motiv(text):
    assert "nicht_mehr" not in aend(text)


def test_weniger_und_stelle_bekommen_einen_weg():
    for t, weg in (("weniger Obst", "kein Obst mehr"), ("am Ende kein Obst", "kein Obst mehr")):
        e = vs.aenderung(t, (), 9)
        assert not e["nicht_mehr"] and weg in e["rat"][t], e
        assert aend(weg) == {"nicht_mehr": ["Obst"]}


@pytest.fixture
def obst(ordner):
    for f in list((ordner / "Clips").glob("*.mp4")):
        f.rename(f.with_name(f.name.replace("rot", "Obst").replace("gelb", "Auto")))
    assert cli.main(["mach", str(ordner), "16 Sekunden, am Anfang Obst", "--nur-plan"]) == 0
    assert plan_von(ordner)["plaetze"][0]["quelle"].startswith("Clips/Obst")
    return ordner


def test_nur_die_betroffenen_szenen_werden_getauscht(obst, capsys):
    vorher = plan_von(obst)
    dran = [i for i, s in enumerate(vorher["plaetze"]) if s["quelle"].startswith("Clips/Obst")]
    assert cli.main(["aendere", str(obst), "kein Obst mehr", "--vorschau"]) in (0, 3)
    p, t = plan_von(obst), capsys.readouterr().out
    assert dran and not any(s["quelle"].startswith("Clips/Obst") for s in p["plaetze"])
    assert all((a["quelle"], a["ab_s"]) == (b["quelle"], b["ab_s"]) for i, (a, b) in enumerate(zip(vorher["plaetze"], p["plaetze"])) if i not in dran)
    assert p["auftrag"]["meiden"] == ["Obst"] and not p["auftrag"]["szenen"] and "ohne „Obst“" in t
    # Auch wer später neu mischt, bekommt kein Obst zurück. Erst ein neuer Wunsch hebt es auf
    assert cli.main(["aendere", str(obst), "alles schneller", "--vorschau"]) in (0, 3)
    assert not any(s["quelle"].startswith("Clips/Obst") for s in plan_von(obst)["plaetze"])
    assert cli.main(["aendere", str(obst), "am Ende Obst", "--vorschau"]) in (0, 3)
    p = plan_von(obst)
    assert p["plaetze"][-1]["quelle"].startswith("Clips/Obst") and not p["auftrag"]["meiden"]


def test_was_nicht_zu_sehen_ist_sagt_monk(obst, capsys):
    assert cli.main(["aendere", str(obst), "kein Einhorn mehr", "--vorschau"]) == 0
    t = capsys.readouterr().out
    assert "Einhorn" in t and "Szene 3 austauschen" in t and plan_von(obst)["version"] == 1


def test_festgehaltene_szene_bleibt(obst, capsys):
    n = [s["nr"] for s in plan_von(obst)["plaetze"] if s["quelle"].startswith("Clips/Obst")]
    assert cli.main(["aendere", str(obst), f"Szene {n[0]} behalten"]) == 0
    assert cli.main(["aendere", str(obst), "kein Obst mehr", "--vorschau"]) in (0, 3)
    t, p = capsys.readouterr().out, plan_von(obst)
    assert [s["nr"] for s in p["plaetze"] if s["quelle"].startswith("Clips/Obst")] == n[:1] and "festgehalten" in t
