"""5.5: Nahtlose Schleife für Reels."""
from monk import plan as pl, verstehen as vs, katalog


def test_satz_wird_verstanden():
    for s in ["als Schleife", "mit Loop", "nahtlos wiederholbar"]:
        e = vs.aenderung(s)
        assert e["felder"].get("schleife") is True, e


def test_katalog_auf_wunsch():
    e = katalog.suche("Loop")[0]
    assert e["art"] == "auf Wunsch"


def test_schleife_anpassen_setzt_quelle():
    plan = {"auftrag": {"schleife": True}, "fps": 25, "plaetze": [
        {"nr": 1, "von": 0, "bis": 50, "quelle": "a.mp4", "ab_s": 1.0},
        {"nr": 2, "von": 50, "bis": 100, "quelle": "b.mp4", "ab_s": 0.0},
    ], "hinweise": []}
    class C:
        name = "a.mp4"
        info = {"foto": False}
    pl.schleife_anpassen(plan, [C()])
    assert plan["plaetze"][-1]["quelle"] == "a.mp4"
    assert plan["plaetze"][-1]["ab_s"] < 1.0
