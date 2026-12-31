"""„Nach Szene 3 noch eine Szene mit der Drehbank“: eine Szene kommt dazu, die anderen bleiben und rücken nach."""
import pytest
from hilfen import plan_von

from monk import cli, verstehen as vs


def aend(t, n=9):
    return {k: v for k, v in vs.aenderung(t, (), n).items() if v not in (None, [], {}, False) and k not in ("klar", "rat")}


@pytest.mark.parametrize("satz, soll", [
    ("nach Szene 3 noch eine Szene mit der Drehbank", ("nach", 3, "Drehbank", None)), ("zwischen Szene 3 und 4 die Drehbank einfügen", ("nach", 3, "Drehbank", None)),
    ("füge nach Szene 3 die Drehbank ein", ("nach", 3, "Drehbank", None)), ("vor Szene 2 zusätzlich Hände", ("vor", 2, "Hände", None)), ("noch eine Szene nach Szene 3", ("nach", 3, None, None)),
    ("am Ende noch eine Szene mit der Drehbank", ("ende", None, "Drehbank", None)), ("am Anfang zusätzlich Funken", ("anfang", None, "Funken", None)),
    ("nach Szene 3 noch 2 Sekunden Drehbank", ("nach", 3, "Drehbank", 2.0)), ("nach der dritten Szene die Drehbank einbauen", ("nach", 3, "Drehbank", None)),
    ("nach Szene 3 noch eine Szene mit Funken, 2 Sekunden lang", ("nach", 3, "Funken", 2.0)), ("add a scene with sparks between scene 2 and 3", ("nach", 2, "sparks", None)),
])
def test_satz(satz, soll):
    assert aend(satz) == {"einfuegen": [soll]}


@pytest.mark.parametrize("satz", ["am Ende die Drehbank", "Szene 3 vor Szene 1", "nach Szene 3 noch schneller", "Szene 3 noch heller", "am Anfang noch ruhiger", "nach Szene 3 noch ein Titel",
                                  "nach Szene 3 kein Obst einfügen", "Szene 3 noch eine Sekunde länger", "zwischen Szene 2 und 5 die Drehbank einfügen", "am Ende noch ein Logo", "noch eine Szene mit Funken"])
def test_kein_einfuegen(satz):
    assert "einfuegen" not in aend(satz)


def test_ohne_ort_fragt_monk():
    assert vs.aenderung("noch eine Szene mit Funken", (), 9)["rat"]["noch eine Szene mit Funken"] == ("Wohin damit?", "am Ende noch eine Szene mit Funken", "mehr Funken")
    assert aend("die Musik leiser, 20 Sekunden lang") == {"pegel": ("musik_db", -6), "laenge": ("auf", 20.0)}


kern = lambda p: [(s["quelle"], s["ab_s"]) for s in p["plaetze"]]


def lueckenlos(p):
    pl = p["plaetze"]
    return [s["nr"] for s in pl] == list(range(1, len(pl) + 1)) and pl[0]["von"] == 0 and pl[-1]["bis"] == p["bilder"] and all(a["bis"] == b["von"] for a, b in zip(pl, pl[1:]))


def test_einfuegen_mitten_anfang_ende(ordner, capsys):
    a = lambda *x: cli.main(["aendere", str(ordner), *x, "--vorschau", "--ohne-bildmodell"])
    assert cli.main(["mach", str(ordner), "10 Sekunden, am Anfang rot", "--vorschau", "--ohne-bildmodell"]) == 0
    v1 = plan_von(ordner)
    capsys.readouterr()
    assert a("nach Szene 2 noch eine Szene mit gelb") in (0, 3)
    v2, t = plan_von(ordner), capsys.readouterr().out
    assert lueckenlos(v2) and kern(v2)[:2] + kern(v2)[3:] == kern(v1) and "gelb" in v2["plaetze"][2]["quelle"] and "Szene 3 eingefügt" in t
    assert v2["bilder"] > v1["bilder"] and v2["auftrag"]["dauer_s"] == v2["bilder"] / v2["fps"] and not any("anker" in s for s in v2["plaetze"])
    # zwei auf einmal, dazu etwas anderes: Alle Nummern meinen die Fassung, die man gerade sieht
    n = len(v2["plaetze"])
    assert a(f"am Ende noch eine Szene mit gelb, am Anfang zusätzlich rot, Szene {n} an den Anfang") in (0, 3)
    v3 = plan_von(ordner)
    assert lueckenlos(v3) and len(v3["plaetze"]) == n + 2 and "gelb" in v3["plaetze"][-1]["quelle"] and "rot" in v3["plaetze"][0]["quelle"] and sorted(kern(v2)) == sorted(k for k in kern(v3) if k in kern(v2))


def test_einfuegen_sagt_was_nicht_geht(ordner, capsys):
    a = lambda *x: cli.main(["aendere", str(ordner), *x, "--vorschau", "--ohne-bildmodell"])
    assert cli.main(["mach", str(ordner), "10 Sekunden", "--nur-plan", "--ohne-bildmodell"]) == 0
    capsys.readouterr()
    assert a("nach Szene 2 noch eine Szene mit einem Einhorn") == 0
    assert "Einhorn“ finde ich im Material nicht sicher" in capsys.readouterr().out and plan_von(ordner)["version"] == 1
    assert a("nach Szene 2 noch eine Szene mit gelb, Szene 2 raus") == 2 and "nacheinander" in capsys.readouterr().err
    assert a("nach Szene 2 noch 25 Sekunden gelb") == 2 and "Song ist dafür zu kurz" in capsys.readouterr().err and plan_von(ordner)["version"] == 1
