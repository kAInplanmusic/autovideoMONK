"""Sprechvideo und mehrere Kameras mit einem Satz: im Gespräch, auf der Handyseite und als Änderung („Satz 3 raus“)."""
import json
import pathlib

import pytest
from hilfen import plan_von
from test_kameras import dreh  # noqa: F401
from test_rede import werkstatt  # noqa: F401

from monk import app, bau, cli, kameras, rede, sprache, verstehen
from monk.gespraech import Gespraech
from monk.projekt import Projekt


@pytest.mark.parametrize("text, rest", [
    ("Sprechvideo", ""), ("Mach ein Sprechvideo daraus, hochkant, mit Untertiteln", "hochkant, mit Untertiteln"), ("Schneide die Pausen und Ähms raus", ""),
    ("Pausen weg, Titel Werkstatt", "Titel Werkstatt"), ("Bitte Füllwörter und Versprecher entfernen, quadratisch", "quadratisch"), ("ein Video ohne Ähms", ""),
    ("Kannst du aus meinem Interview die Ähms rausschneiden?", ""), ("Schneid mir bitte die ganzen Pausen raus und mach es hochkant", "hochkant"), ("Entferne alle Ähs und Öhs", ""),
    ("cut out the pauses and ums, vertical", "vertical"), ("talking head video with subtitles", "with subtitles"), ("Ich rede in die Kamera, schneid die Sprechpausen raus", ""),
])
def test_sprechvideo_verstanden(text, rest):
    assert rede.gemeint(text) == rest


@pytest.mark.parametrize("text, rest", [
    ("mehrere Kameras", ""), ("Schneide die zwei Kameras zusammen, 16:9", "16:9"), ("Das Interview ist mit 3 Kameras gefilmt, hochkant", "hochkant"), ("Multicam, Titel Abend", "Titel Abend"),
    ("Wir haben mit zwei Handys gefilmt", ""), ("Schneide zwischen den beiden Kameras hin und her", ""), ("Konzert mit 4 Kameras gefilmt, Titel Live", "Titel Live"),
    ("two cameras, vertical", "vertical"), ("Kameras gleichsetzen und umschneiden", ""),
])
def test_mehrere_kameras_verstanden(text, rest):
    assert kameras.gemeint(text) == rest


@pytest.mark.parametrize("text", [
    "30 Sekunden, am Anfang die Werkstatt", "am Anfang ein Talking Head, dann die Hände", "Kamerafahrten, feste Kamera", "nur ruhige Kamera", "kurze Pause vor dem Höhepunkt", "Pause in der Mitte",
    "die Kamera soll wackeln", "Szene 3 raus", "ohne Pause durchgehend schnell", "alte Kameras zeigen", "am Ende zwei Kameras auf dem Tisch", "Titel „Mehrere Kameras“", "statt Szene 3 Sprechvideo",
])
def test_etwas_anderes_gemeint(text):
    assert rede.gemeint(text) is None and kameras.gemeint(text) is None


def test_kein_satz_aus_der_sammlung_wird_verwechselt():
    for datei in ("saetze.json", "saetze_blind.json"):
        for s in json.loads((pathlib.Path(__file__).parent / datei).read_text(encoding="utf-8")):
            t = s["satz"] if isinstance(s, dict) else s[0]
            assert rede.gemeint(t) is None and kameras.gemeint(t) is None, t


@pytest.mark.parametrize("text, soll", [
    ("Satz 3 raus", {"raus": [3]}), ("Sätze 3, 5 und 7 bis 9 raus", {"raus": [3, 5, 7, 8, 9]}), ("Satz 4 wieder rein", {"rein": [4]}), ("Satz 3 und 5 weg, Satz 4 zurück", {"raus": [3, 5], "rein": [4]}),
    ("nur Satz 1 und 4-6", {"nur": [1, 4, 5, 6]}), ("sentence 2 out", {"raus": [2]}), ("nimm Satz 2 raus", {"raus": [2]}), ("lass Satz 2 weg und hol Satz 3 zurück", {"raus": [2], "rein": [3]}),
    ("den dritten Satz raus", {"raus": [3]}), ("Satz drei kann weg", {"raus": [3]}), ("der letzte Satz raus", {"raus": [-1]}), ("ohne Satz 3", {"raus": [3]}),
    ("Satz 3 doch behalten", {"rein": [3]}), ("alle Sätze wieder rein", {"rein": "alle"}),
])
def test_saetze_als_aenderung(text, soll):
    e = verstehen.aenderung(text)
    assert not e["offen"] and e["saetze"] == {"raus": [], "rein": [], "nur": [], **soll} and not e["raus"]


def test_satz_und_anderes_zusammen():
    e = verstehen.aenderung("Satz 3 raus, schwarzweiß, Titel Neubau")
    assert e["saetze"]["raus"] == [3] and e["filter"] and e["titel"] == "Neubau" and not e["offen"]
    e = verstehen.aenderung("Szene 3 raus, Titel „Satz 3 raus“")
    assert not e["saetze"] and e["raus"] == [3] and e["titel"] == "Satz 3 raus"


def test_mach_baut_ein_sprechvideo(werkstatt, capsys):  # noqa: F811
    o, *_ = werkstatt
    assert cli.main(["mach", str(o), "Sprechvideo, quadratisch, Titel Meine Werkstatt, schwarzweiß, 20 Sekunden, am Anfang rot", "--vorschau"]) == 0
    p, aus = plan_von(o), capsys.readouterr().out
    assert p["auftrag"]["bauart"] == "rede" and p["format"] == "1:1" and p["auftrag"]["titel"] == "Meine Werkstatt" and p["auftrag"]["filter"]
    assert "Länge" in aus and "bestimmte Szenen" in aus            # was nicht geht, wird gesagt
    s = p["rede"]["saetze"]
    assert [x["nr"] for x in s] == [1, 2, 3, 4, 5] and [x["nr"] for x in s if x.get("raus")] == [3] and s[0]["text"].startswith("Hallo")


def test_saetze_raus_und_rein(werkstatt, capsys):  # noqa: F811
    o, _, gehoert = werkstatt
    assert cli.main(["rede", str(o), "--vorschau", "--naeher"]) == 0
    alt = plan_von(o)
    assert cli.main(["aendere", str(o), "Szene 1 schwarzweiß, Titel Werkstatt", "--vorschau"]) == 0
    assert cli.main(["aendere", str(o), "Satz 5 raus", "--vorschau"]) == 0
    p, text = plan_von(o), lambda x: " ".join(s["grund"] for s in x["plaetze"])
    assert "Danke" in text(alt) and "Danke" not in text(p) and "Geduld" in text(p) and p["bilder"] < alt["bilder"]
    assert p["auftrag"]["titel"] == "Werkstatt" and p["plaetze"][0].get("filter") and not p["plaetze"][1].get("filter")        # bleibt an seiner Szene
    assert p["bilder"] == p["plaetze"][-1]["bis"] and abs(p["auftrag"]["dauer_s"] - p["bilder"] / p["fps"]) < .001
    assert "Satz 5 entfernt" in capsys.readouterr().out
    assert cli.main(["aendere", str(o), "Satz 5 wieder rein, Satz 1 raus", "--vorschau"]) == 0
    p, aus = plan_von(o), capsys.readouterr().out
    assert "Satz 5 wieder drin" in aus and "neuem Bild" not in aus
    assert "Danke" in text(p) and "Hallo" not in text(p) and {x["nr"] for x in p["rede"]["saetze"] if x.get("raus")} == {1, 3}
    assert len(gehoert) == 1                                                                # nicht noch einmal mitgeschrieben
    v = p["version"]
    capsys.readouterr()
    assert cli.main(["aendere", str(o), "Satz 1 raus", "--vorschau"]) == 0 and plan_von(o)["version"] == v and "schon so" in capsys.readouterr().out
    assert cli.main(["aendere", str(o), "Satz 99 raus", "--vorschau"]) == 2 and "1 bis 5" in capsys.readouterr().err
    assert cli.main(["aendere", str(o), "nur Satz 3", "--vorschau"]) == 0 and "Zuerst" in text(plan_von(o))
    assert cli.main(["aendere", str(o), "Satz 3 raus", "--vorschau"]) == 2 and plan_von(o)["version"] == v + 1          # nichts bliebe übrig


def test_weggelassene_szene_kommt_nicht_zurueck(werkstatt):  # noqa: F811
    o, *_ = werkstatt
    cli.main(["rede", str(o), "--vorschau"])
    cli.main(["aendere", str(o), "Szene 1 raus", "--vorschau"])
    cli.main(["aendere", str(o), "Satz 5 raus", "--vorschau"])
    t = " ".join(s["grund"] for s in plan_von(o)["plaetze"])
    assert "Hallo" not in t and "Danke" not in t and "Geduld" in t


def test_saetze_nur_im_sprechvideo(ordner, capsys):
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    capsys.readouterr()
    assert cli.main(["aendere", str(ordner), "Satz 3 raus", "--vorschau"]) == 2
    assert "Sprechvideo" in capsys.readouterr().err and plan_von(ordner)["version"] == 1


def test_mach_baut_mehrere_kameras(dreh, capsys):  # noqa: F811
    o, _ = dreh
    assert cli.main(["mach", str(o), "zwei Kameras, quadratisch, Titel Abend, jede Kamera etwa 3 Sekunden", "--vorschau"]) == 0
    p = plan_von(o)
    assert p["auftrag"]["bauart"] == "kameras" and p["format"] == "1:1" and p["auftrag"]["titel"] == "Abend" and "Länge" not in capsys.readouterr().out
    d = app.fassung_stand("x", Projekt(o), p["version"])
    s = d["szenen"][1]
    assert d["geht"] == ["austauschen"] and set(s["kameras"]) <= {"nah.mp4", "weit.mp4"} and s["kameras"]
    ziel = next(k for k in ("nah.mp4", "weit.mp4") if k != s["quelle"])
    assert cli.main(["aendere", str(o), f"statt Szene 2 {ziel}", "--vorschau"]) == 0 and plan_von(o)["plaetze"][1]["quelle"] == ziel


def test_seite_zeigt_saetze(werkstatt):  # noqa: F811
    o, *_ = werkstatt
    cli.main(["rede", str(o), "--vorschau"])
    d = app.fassung_stand("x", Projekt(o), 1)
    assert d["geht"] == ["raus"] and [s["nr"] for s in d["saetze"]] == [1, 2, 3, 4, 5]
    drin, weg = d["saetze"][0], d["saetze"][2]
    assert drin["raus"] is None and drin["bei"] == pytest.approx(d["szenen"][0]["von"], abs=.2) and "doppelt" in weg["raus"] and weg["bei"] is None
    assert max(s["bei"] for s in d["saetze"] if s["bei"] is not None) < d["szenen"][-1]["bis"]


def test_seite_bei_gewoehnlichem_video(ordner):
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    d = app.fassung_stand("x", Projekt(ordner), 1)
    assert d["saetze"] == [] and "zeitlupe" in d["geht"] and "laenger" in d["geht"] and not d["szenen"][0].get("kameras")


def _rede_mit(o, *saetze):
    saetze, fragen, text = list(saetze), [], []

    def ein(_):
        fragen.append(json.loads(json.dumps(g.angebot)))
        return saetze.pop(0)
    g = Gespraech(str(o), ein=ein, aus=text.append, knoepfe=True)
    g.starte()
    return fragen, "\n".join(text)


def test_im_gespraech_mit_knoepfen(werkstatt, monkeypatch):  # noqa: F811
    o, *_ = werkstatt
    monkeypatch.setattr(sprache, "da", lambda: True)
    fragen, text = _rede_mit(o, "Sprechvideo", "Satz 5 raus", "ende")
    assert ["Sprechvideo: Pausen und Ähms raus", "Sprechvideo"] in fragen[0]["knoepfe"] and not any("Kameras" in k[0] for k in fragen[0]["knoepfe"])        # nur ein Clip
    p = plan_von(o)
    assert p["version"] == 2 and p["auftrag"]["bauart"] == "rede" and "Danke" not in p["plaetze"][-1]["grund"]
    assert "Satz 3 raus" in text and "Anfang ruhiger" not in text and "4 von 5 Sätzen" in text
    assert "willkommen in" not in text              # die Liste steht im Schnitt, nicht im Gespräch
    monkeypatch.setattr(sprache, "da", lambda: False)
    fragen, _ = _rede_mit(o, "nein", "ende")
    assert not any("Sprechvideo" in k[0] for x in fragen for k in x["knoepfe"])


def test_kameras_im_gespraech(dreh):  # noqa: F811
    o, _ = dreh
    fragen, text = _rede_mit(o, "mehrere Kameras", "ende")
    assert ["Mehrere Kameras zusammenschneiden", "mehrere Kameras"] in fragen[0]["knoepfe"]
    assert plan_von(o)["auftrag"]["bauart"] == "kameras" and "Szene 3 austauschen" in text


def test_varianten_lehnen_ab(werkstatt, capsys):  # noqa: F811
    assert cli.main(["varianten", str(werkstatt[0]), "Sprechvideo, hochkant"]) == 2 and "keine Varianten" in capsys.readouterr().err


def test_eigener_weg_nennt_genau_einen(werkstatt):  # noqa: F811
    p = Projekt(werkstatt[0])
    for t, art in (("Sprechvideo", "rede"), ("mehrere Kameras", "kameras"), ("jede Stelle, an der jemand Farbe sagt", "wort"), ("30 Sekunden", None)):
        assert (bau.eigener_weg(p, t) or [None])[0] == art


def test_kamera_antippen(drin, dreh):  # noqa: F811
    import time
    o, _ = dreh
    assert cli.main(["kameras", str(o), "--vorschau"]) == 0
    alt = plan_von(o)
    o.rename(drin.app.ablage.haupt / "Dreh")
    o, tu = drin.app.ablage.haupt / "Dreh", lambda **d: drin.json("POST", "/api/tu", {"p": "Dreh", "was": "kamera", "fassung": 1, **d})[0]
    assert tu(nr=2, kamera="fremd.mp4") == 404 and tu(nr=2, kamera="../x") == 404 and tu(nr="x", kamera="nah.mp4") == 404
    ziel = next(k for k in alt["kameras"] if k != alt["plaetze"][1]["quelle"])
    assert tu(nr=2, kamera=ziel) == 200
    ende = time.time() + 120
    while plan_von(o)["version"] == 1 and time.time() < ende:
        time.sleep(.2)
    assert plan_von(o)["plaetze"][1]["quelle"] == ziel
