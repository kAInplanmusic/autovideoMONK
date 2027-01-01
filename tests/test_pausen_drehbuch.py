"""5.4: Pausen im Sprechertext – nur Musik und Bild, nur bei monk drehbuch."""
import re

from monk import drehbuch as db, klauseln, verstehen as vs


def test_absage_bleibt_fuer_normale_videos():
    for s in ["lass die Musik zwischen den Absätzen wirken", "nach dem zweiten Absatz 3 Sekunden nur Musik"]:
        e = vs.aenderung(s)
        assert e.get("offen") or any("Pausen" in str(v) for v in e.get("rat", {}).values()), s


def test_pausen_werden_erkannt():
    assert db._pausen_aus_wunsch("lass die Musik zwischen den Absätzen wirken", 3)
    assert db._pausen_aus_wunsch("nach dem zweiten Absatz 3 Sekunden nur Musik", 4)
    assert not db._pausen_aus_wunsch("normales Video", 2)


def test_zeiten_werden_verschoben():
    abschnitte = [[{"von": 0.5, "bis": 3.0, "text": "eins"}], [{"von": 3.5, "bis": 6.0, "text": "zwei"}]]
    extra = db._fuege_pausen_ein(abschnitte, [(0, 2.5)])
    assert extra == 2.5
    assert abschnitte[1][0]["von"] > 5.0   # verschoben
