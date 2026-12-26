"""Kamerabewegung: verstehen, messen, bei der Auswahl berücksichtigen."""
import numpy as np
import pytest
from hilfen import ff

from monk import auftrag, kamera, material, plan as pl
from monk.projekt import Projekt


@pytest.mark.parametrize("text, arten, rest", [
    ("Schwenk über die Landschaft", ["schwenk"], "Landschaft"),
    ("langsamer Schwenk nach rechts", ["rechts"], ""),
    ("Schwenk von rechts nach links über das Studio", ["links"], "Studio"),
    ("Kameraschwenk nach oben", ["hoch"], ""),
    ("slow pan to the left", ["links"], ""),
    ("feste Einstellungen", ["fest"], ""),
    ("static shots", ["fest"], ""),
    ("Hände vom Stativ", ["fest"], "Hände"),
    ("Fahrt auf das Gesicht", ["zu"], "Gesicht"),
    ("zoom out", ["weg"], ""),
    ("Kamerafahrt durch die Werkstatt", ["bewegt"], "durch die Werkstatt"),
    ("Reißschwenk", [], "Reißschwenk"),
    ("dolly zoom", [], "dolly zoom"),
    ("Zoom-Übergang", [], "Zoom-Übergang"),
    ("Hand mit Nadel", [], "Hand mit Nadel"),
    ("Zoomeffekt", [], "Zoomeffekt"),
])
def test_deute(text, arten, rest):
    assert kamera.deute(text) == (arten, rest)


@pytest.mark.parametrize("text, nur, ohne", [
    ("30 Sekunden, nur Schwenks", ["schwenk"], []),
    ("nur feste Einstellungen und Schwenks", ["fest", "schwenk"], []),
    ("keine Zooms, am Anfang die Werkstatt", [], ["zoom"]),
    ("die Kamera soll sich nicht bewegen", ["fest"], []),
    ("nur ruhige Einstellungen", ["fest"], []),
    ("only static shots", ["fest"], []),
    ("ohne Kamerabewegung", [], ["bewegt"]),
    ("nur Schwenks über die Landschaft", [], []),
    ("nur Clips vom Samstag", [], []),
])
def test_wunsch(text, nur, ohne):
    a, b, _ = kamera.wunsch(text)
    assert (a, b) == (nur, ohne)


def test_auftrag_und_bildwunsch():
    a = auftrag.regeln("30 Sekunden, nur feste Einstellungen, am Anfang die Werkstatt")
    assert a["kamera_nur"] == ["fest"] and [s["suche"].lower() for s in a["szenen"]] == ["werkstatt"] and not a["unklar"]
    a = auftrag.regeln("am Anfang ein Schwenk über die Landschaft, keine Zooms")
    assert a["kamera_ohne"] == ["zoom"] and "schwenk" in a["szenen"][0]["suche"].lower() and not a["meiden"]


BEWEGUNG = {"fest": "x=600:y=300", "rechts": "x=100+t*90:y=300", "links": "x=1000-t*90:y=300", "hoch": "x=600:y=700-t*70", "runter": "x=600:y=50+t*70"}


@pytest.fixture(scope="module")
def dreh(tmp_path_factory):
    o = tmp_path_factory.mktemp("kamera")
    r = np.random.default_rng(3)
    import cv2
    bild = cv2.GaussianBlur(cv2.resize(r.integers(0, 255, (68, 120, 3), np.uint8), (1920, 1088), interpolation=cv2.INTER_NEAREST), (0, 0), 3)
    cv2.imwrite(str(o / "wand.png"), bild)
    ff_ = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    for n, w in BEWEGUNG.items():
        ff("-loop", 1, "-framerate", 25, "-t", 5, "-i", o / "wand.png", "-vf", f"crop=640:360:{w}", *ff_, o / f"a_{n}.mp4")
    ff("-loop", 1, "-framerate", 25, "-t", 5, "-i", o / "wand.png", "-vf", "zoompan=z='1+on*.002':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=640x360:fps=25", "-t", 5, *ff_, o / "a_zu.mp4")
    (o / "wand.png").unlink()
    return o


def test_messen(dreh):
    clips, _ = material.einlesen(Projekt(dreh))
    for c in clips:
        soll = c.name[2:-4]
        da = kamera.arten(c)
        n = len(c.t) - 1
        assert da[soll][:n].mean() >= .7, (c.name, {k: v.tolist() for k, v in da.items()})
        falsch = {"fest": "bewegt"}.get(soll, "fest")
        assert not da[falsch][:n].any(), c.name
    assert len(list((dreh / "autovideomonk/cache/sicht").glob("*_kamera.npz"))) == len(clips)


def test_auswahl(dreh):
    clips, _ = material.einlesen(Projekt(dreh))
    aw = pl.Auswahl(clips)
    assert aw.sicherheit("Schwenk nach links") == 1 and clips[aw.waehle(2, wunsch=aw.wunsch("Schwenk nach links", 2))[0]].name == "a_links.mp4"
    assert clips[aw.waehle(2, wunsch=aw.wunsch("Zufahrt", 2))[0]].name == "a_zu.mp4"
    assert aw.sicherheit("Wegfahrt") == 0
    au = {**auftrag.regeln("8 Sekunden, nur Schwenks"), "ohne_musik": True}
    from monk.musik import ohne_musik
    p = pl.baue(clips, ohne_musik(8), au)
    assert {s["quelle"] for s in p["plaetze"]} <= {"a_links.mp4", "a_rechts.mp4", "a_hoch.mp4", "a_runter.mp4"}
    p = pl.baue(clips, ohne_musik(20), {**au, "dauer_s": 20.0, "kamera_nur": ["weg"]})
    assert any("Fahrten von etwas weg" in h for h in p["hinweise"])


@pytest.mark.parametrize("text, felder", [
    ("nur Schwenks", {"kamera_nur": ["schwenk"]}), ("bitte nur ruhige feste Einstellungen", {"kamera_nur": ["fest"]}), ("keine Zooms mehr", {"kamera_ohne": ["zoom"]}),
    ("die Kamera soll sich nicht bewegen", {"kamera_nur": ["fest"]}), ("wieder jede Kamerabewegung", {"kamera_nur": [], "kamera_ohne": []}),
])
def test_als_aenderung(text, felder):
    from monk.verstehen import aenderung
    e = aenderung(text)
    assert not e["offen"] and {k: v for k, v in e["felder"].items() if k.startswith("kamera")} == felder


def test_neue_fassung(dreh, capsys):
    from hilfen import plan_von
    from monk import cli
    assert cli.main(["mach", str(dreh), "--vorschau", "--ohne-musik", "--ohne-bildmodell", "8 Sekunden"]) == 0
    assert cli.main(["aendere", str(dreh), "--vorschau", "--ohne-bildmodell", "nur Schwenks"]) == 0
    p = plan_von(dreh)
    assert {s["quelle"] for s in p["plaetze"]} <= {"a_links.mp4", "a_rechts.mp4", "a_hoch.mp4", "a_runter.mp4"} and p["auftrag"]["kamera_nur"] == ["schwenk"]
