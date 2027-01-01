"""Zusätzliche Hinweise aus kritik.py zur Wirkung."""
from monk import kritik


def test_hoehepunkt_kuerzer_als_davor():
    plan = {"plaetze": [
        {"nr": 1, "von": 0, "bis": 50, "rolle": None},
        {"nr": 2, "von": 50, "bis": 70, "rolle": "hoehepunkt"},
    ]}
    h = kritik.wirkung_hinweise(plan)
    assert any("Höhepunkt" in x and "kürzer" in x for x in h), h


def test_kein_hinweis_wenn_laenger():
    plan = {"plaetze": [
        {"nr": 1, "von": 0, "bis": 30, "rolle": None},
        {"nr": 2, "von": 30, "bis": 80, "rolle": "hoehepunkt"},
    ]}
    assert not kritik.wirkung_hinweise(plan)
