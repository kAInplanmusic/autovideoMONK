"""„Warum Szene 5?“: monk nennt die Gründe, die beim Auswählen wirklich gezählt haben."""
import copy

import numpy as np
import pytest
from hilfen import plan_von
from test_gespraech import spiele

from monk import MonkFehler, cli, plan as pl, verstehen as vs, warum


# --- Fragen erkennen --------------------------------------------------------------------------------
@pytest.mark.parametrize("text,fragen,rest", [
    ("Warum Szene 5?", [[5]], ""), ("wieso hast du Szene 3 genommen", [[3]], ""), ("warum ist Szene 5 drin?", [[5]], ""), ("Erklär mir Szene 2 und 4", [[2, 4]], ""),
    ("warum die letzte Szene?", [[-1]], ""), ("Warum Szene drei?", [[3]], ""), ("Szene 5: warum diese Szene?", [[5]], ""), ("warum diese Szene?", ["welche"], ""),
    ("warum diese Szenen?", ["alle"], ""), ("Warum Szene 5? Und Szene 3 raus", [[5]], "Szene 3 raus"),
])
def test_frage_wird_erkannt(text, fragen, rest):
    assert warum.trenne(text) == (fragen, rest)


@pytest.mark.parametrize("text", ["warum ist Szene 3 so dunkel?", "warum ist das so lang?", "warum nicht Szene 3?", "Szene 3 raus", "warum so viele Szenen?", "warum wackelt Szene 2?",
                                  "warum", "Titel „Warum Szene 5“", "Titel „Na? Warum Szene 5?“, Szene 2 raus", "Wer?Wo", "warum ist Szene 5 so lang?"])
def test_klage_bleibt_klage(text):
    assert warum.trenne(text) == ([], text)
    assert not vs.verstanden(vs.aenderung(text, (), 9)) or text.startswith(("Szene", "Titel"))


# --- Gründe beim Auswählen --------------------------------------------------------------------------
class Clip:
    def __init__(self, name, schaerfe, wackeln=0., n=8):
        self.name, self.t, self.szenen = name, np.arange(n) * 1., [(0, n)]
        self.info = {"dauer": float(n), "fps": 25, "breite": 1920, "hoehe": 1080}
        self.schaerfe, self.wackeln = np.full(n, float(schaerfe)), np.full(n, float(wackeln))
        self.bewegung, self.hell, self.kontrast = np.full(n, 1.), np.full(n, 120.), np.full(n, 60.)
        self.farbe, self.vek, self.worte, self.gesprochen, self.merkmale = np.full((n, 3), 120.), None, [], [], None


def test_gruende_kommen_aus_der_rechnung():
    a = pl.Auswahl([Clip("scharf.mp4", 900), Clip("weich.mp4", 90), Clip("wackelt.mp4", 500, 9)], None)
    assert a.waehle(1.)[0] == 0 and "scharf" in a.warum["fuer"] and not a.warum["gegen"]
    assert a.warum["dahinter"]["quelle"] in ("scharf.mp4", "weich.mp4")
    nur = pl.Auswahl([Clip("wackelt.mp4", 500, 9)], None)
    nur.waehle(1.)
    assert "wackel" in nur.warum["gegen"]


def plan_aus(**x):
    s = dict(nr=1, von=0, bis=50, quelle="a.mp4", ab_s=4., stufe="laut", suche="Drachen", grund="laute Musikstelle, gesucht: Drachen (Wert 2.0)",
             warum={"fuer": ["wunsch", "energie"], "gegen": [], "dahinter": {"quelle": "b.mp4", "ab_s": 67., "knapp": True}})
    return {"fps": 25, "plaetze": [s | x, dict(nr=2, von=50, bis=100, quelle="c.mp4", ab_s=0., suche=None, grund="", stufe="laut")]}


def test_in_worten():
    t = " ".join(warum.saetze(plan_aus(), 1))
    assert "„Drachen“" in t and "zur lauten Musik" in t and "Knapp dahinter lag b.mp4 ab 1:07" in t
    assert "ohne „Obst“ und „Autos“" in " ".join(warum.saetze(plan_aus(warum={"fuer": ["meiden"]}) | {"auftrag": {"meiden": ["Obst", "Autos"]}}, 1))
    p = plan_aus()
    p["plaetze"][1].update(quelle="b.mp4", ab_s=66.5)                      # inzwischen ist die Stelle woanders zu sehen
    assert "dahinter" not in " ".join(warum.saetze(p, 1))
    assert "keinen Wunsch" in " ".join(warum.saetze(plan_aus(suche=None), 1)) and "deinem Wunsch" not in " ".join(warum.saetze(plan_aus(suche=None), 1))
    assert "Ganz ideal" in " ".join(warum.saetze(plan_aus(warum={"fuer": [], "gegen": ["wackel"]}), 1))
    assert warum.saetze(plan_aus(grund="ausgetauscht, von Hand gewählt", warum=None), 1) == ["Diese Stelle hast du selbst gewählt."]
    assert "festgehalten" in " ".join(warum.saetze(plan_aus(fest=True), 1))
    assert "älteren" in " ".join(warum.saetze(plan_aus(), 2))               # Pläne von früher kennen keine Gründe
    with pytest.raises(MonkFehler, match="gibt es nicht"):
        warum.saetze(plan_aus(), 7)


def test_jeder_grund_hat_worte():
    import inspect
    import re
    namen = set(re.findall(r'dazu\("(\w+)"', inspect.getsource(pl.Auswahl.bewerte)))
    assert namen <= set(warum.FUER) | set(warum.GEGEN) | {"unbrauchbar", "zweite", "glatt"}, namen


# --- Überall fragen ---------------------------------------------------------------------------------
@pytest.fixture
def geplant(ordner):
    assert cli.main(["mach", str(ordner), "12 Sekunden, am Anfang rot", "--nur-plan"]) == 0
    return ordner


def test_plan_merkt_sich_gruende_und_sie_ziehen_mit_um(geplant):
    p = plan_von(geplant)
    assert all(s["warum"]["fuer"] or s["warum"]["gegen"] or s["warum"]["dahinter"] for s in p["plaetze"])
    alt = copy.deepcopy(p["plaetze"])
    assert cli.main(["aendere", str(geplant), "tausche Szene 2 und 3", "--vorschau"]) in (0, 3)
    neu = plan_von(geplant)["plaetze"]
    assert neu[1]["quelle"] == alt[2]["quelle"] and neu[1]["warum"] == alt[2]["warum"]
    assert cli.main(["aendere", str(geplant), "hochkant", "--vorschau"]) in (0, 3)
    assert plan_von(geplant)["plaetze"][1]["warum"] == alt[2]["warum"]


def test_befehl_und_aendere_antworten_ohne_neue_fassung(geplant, capsys):
    capsys.readouterr()
    assert not cli.main(["warum", str(geplant), "1"])
    t = capsys.readouterr().out
    assert "Szene 1 (Clips/rot" in t and "„rot“" in t and "Szene 1 austauschen" in t
    assert not cli.main(["warum", str(geplant)])
    n, t = len(plan_von(geplant)["plaetze"]), capsys.readouterr().out
    assert t.count("\nSzene ") == n - 1 and "Genauer" in t
    assert not cli.main(["aendere", str(geplant), "Warum die letzte Szene?"])
    assert f"Szene {n} (" in capsys.readouterr().out and plan_von(geplant)["version"] == 1
    assert cli.main(["warum", str(geplant), "99"]) == 2 and "gibt es nicht" in "".join(capsys.readouterr())
    assert cli.main(["aendere", str(geplant), "Warum Szene 1? Und Szene 2 raus", "--vorschau"]) in (0, 3)
    assert "Szene 1 (" in capsys.readouterr().out and len(plan_von(geplant)["plaetze"]) == n - 1


def test_im_gespraech(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "12 Sekunden, am Anfang rot"),
        ("Wo wird es gezeigt", "los"),
        ("Was soll anders", "warum diese Szene?"),
        ("Welche Szene meinst du.*Was soll anders", "Warum Szene 1?"),
        ("Szene 1 \\(Clips/rot.*Was soll anders", "Warum Szene 77?"),
        ("Szene 77 gibt es nicht.*Was soll anders", "ende"),
    ])
    assert "nicht verstanden" not in t and plan_von(ordner)["version"] == 1
