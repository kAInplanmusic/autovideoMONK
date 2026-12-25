"""Handyseite: löschen, umbenennen, Upload abbrechen, Fotos zeigen. Originale bleiben dabei immer liegen."""
import io
import json
from urllib.parse import quote

import pytest
from hilfen import klick
from PIL import Image

from monk import app as ap


def hoch(drin, projekt, name, inhalt):
    d = drin.json("POST", "/api/hoch", {"p": projekt, "name": name, "groesse": len(inhalt), "kennung": "ab"})[1]
    s, a = drin.json("PUT", f"/api/hoch?p={quote(projekt)}&id={d['id']}&ab=0", roh=inhalt)
    assert s == 200 and a["fertig"], a
    return a["name"]


def stand(drin, name="A"):
    return drin.json("GET", f"/api/projekt?p={quote(name)}")[1]


@pytest.fixture
def a(drin):
    drin.json("POST", "/api/projekte", {"name": "A"})
    return drin.app.ablage.haupt / "A"


def plan(o, nr, quelle="clip.mp4"):
    (o / "autovideomonk" / "plaene").mkdir(parents=True, exist_ok=True)
    (o / "autovideomonk" / "fertig").mkdir(exist_ok=True)
    (o / "autovideomonk" / "fertig" / f"A_v{nr:03}_vorschau.mp4").write_bytes(b"v")
    (o / "autovideomonk" / "plaene" / f"plan_v{nr:03}.json").write_text(json.dumps(
        {"version": nr, "bilder": 50, "fps": 25, "format": "9:16", "auftrag": {}, "musik": {}, "plaetze": [{"nr": 1, "quelle": quelle, "ab_s": 0, "von": 0, "bis": 50}]}))


def test_nur_was_vom_handy_kam_darf_weg(drin, a):
    hoch(drin, "A", "clip.mp4", b"vom handy")
    (a / "original.mp4").write_bytes(b"original")
    (a / "tief").mkdir()
    (a / "tief" / "clip.mp4").write_bytes(b"original")
    assert {x["datei"]: x["weg"] for x in stand(drin)["videos"]} == {"clip.mp4": True, "original.mp4": False, "tief/clip.mp4": False}
    weg = lambda d, **k: drin("POST", "/api/loeschen", {"p": "A", "datei": d, **k})[0]
    assert weg("original.mp4") == weg("tief/clip.mp4") == weg("original.mp4", trotzdem=True) == 409
    assert weg("../A/clip.mp4") == weg("autovideomonk/vom_handy.json") == weg("gibtsnicht.mp4") == 404
    assert weg("clip.mp4") == 200 and not (a / "clip.mp4").exists()
    assert (a / "original.mp4").read_bytes() == (a / "tief" / "clip.mp4").read_bytes() == b"original"


def test_am_rechner_ersetzte_datei_bleibt(drin, a):
    hoch(drin, "A", "clip.mp4", b"vom handy")
    (a / "clip.mp4").write_bytes(b"selbst geschnitten")
    assert drin("POST", "/api/loeschen", {"p": "A", "datei": "clip.mp4"})[0] == 409 and (a / "clip.mp4").exists()


def test_benutzte_datei_nur_nach_zweiter_frage(drin, a):
    hoch(drin, "A", "clip.mp4", b"vom handy")
    plan(a, 1), plan(a, 2)
    s, d = drin.json("POST", "/api/loeschen", {"p": "A", "datei": "clip.mp4"})
    assert s == 409 and d["benutzt"] == [1, 2] and "Fassung 1, 2" in d["fehler"] and (a / "clip.mp4").exists()
    assert drin("POST", "/api/loeschen", {"p": "A", "datei": "clip.mp4", "trotzdem": True})[0] == 200 and not (a / "clip.mp4").exists()


def test_fassung_loeschen(drin, a):
    (a / "clip.mp4").write_bytes(b"x")
    plan(a, 1), plan(a, 2)
    assert drin("POST", "/api/loeschen", {"p": "A", "fassung": 1})[0] == 200
    assert [x["nr"] for x in stand(drin)["fassungen"]] == [2] and [f.name for f in (a / "autovideomonk" / "fertig").iterdir()] == ["A_v002_vorschau.mp4"]
    assert drin("POST", "/api/loeschen", {"p": "A", "fassung": 9})[0] == 409
    for x in ({}, {"fassung": 2, "datei": "clip.mp4"}, {"fassung": "2; rm"}):
        assert drin("POST", "/api/loeschen", {"p": "A", **x})[0] in (400, 404), x
    assert (a / "clip.mp4").exists()


def test_umbenennen_ueberschreibt_nichts(drin, a):
    (a / "clip.mp4").write_bytes(b"x")
    plan(a, 1)
    (a.parent / "B").mkdir()
    um = lambda p, n: drin.json("POST", "/api/umbenennen", {"p": p, "name": n})
    assert um("A", "B")[0] == 409 and (a / "clip.mp4").exists() and (a.parent / "B").is_dir()
    assert um("A", "../Bau")[1]["name"] == "Bau" and not a.exists()
    assert len(stand(drin, "Bau")["fassungen"]) == 1 and um("Bau", "Bau")[0] == 200
    assert um("Bau", "")[0] == 400 and um("..", "x")[0] == 404
    (a.parent / "L").symlink_to(a.parent / "B")
    assert um("L", "M")[0] == 409


def test_projekt_loeschen_nur_ohne_fremdes(drin, a):
    hoch(drin, "A", "clip.mp4", b"vom handy")
    plan(a, 1)
    (a / "notiz.txt").write_text("wichtig")
    s, d = drin.json("POST", "/api/loeschen", {"p": "A", "projekt": True})
    assert s == 409 and "notiz.txt" in d["fehler"] and (a / "clip.mp4").exists() and len(stand(drin)["fassungen"]) == 1
    (a / "notiz.txt").unlink()
    assert drin("POST", "/api/loeschen", {"p": "A", "projekt": True})[0] == 200 and not a.exists()
    drin.json("POST", "/api/projekte", {"name": "leer"})
    assert drin("POST", "/api/loeschen", {"p": "leer", "projekt": True})[0] == 200 and not list(a.parent.iterdir())


def test_waehrend_monk_rechnet_bleibt_alles(drin, a, monkeypatch):
    (a / "clip.mp4").write_bytes(b"x")
    plan(a, 1)
    f = drin.app.faden("A")
    monkeypatch.setattr(f, "laeuft", lambda: True)
    for weg, d in (("/api/loeschen", {"fassung": 1}), ("/api/loeschen", {"projekt": True}), ("/api/umbenennen", {"name": "C"})):
        assert drin("POST", weg, {"p": "A", **d})[0] == 409
    assert (a / "autovideomonk" / "plaene" / "plan_v001.json").exists()


def test_upload_abbrechen(drin, a, monkeypatch):
    monkeypatch.setattr(ap, "TEIL", 1000)
    d = drin.json("POST", "/api/hoch", {"p": "A", "name": "a.mp4", "groesse": 2500, "kennung": "ab"})[1]
    drin.json("PUT", f"/api/hoch?p=A&id={d['id']}&ab=0", roh=b"x" * 1000)
    assert drin("POST", "/api/hochweg", {"p": "A", "id": d["id"]})[0] == 200
    assert not list((a / "autovideomonk" / "hochladen").iterdir()) and drin("PUT", f"/api/hoch?p=A&id={d['id']}&ab=1000", roh=b"x")[0] == 404
    assert drin("POST", "/api/hochweg", {"p": "A", "id": "../../x"})[0] == 404


def test_fotos_kommen_klein_richtig_herum_und_ohne_ort(drin, a):
    b, roh = Image.new("RGB", (4000, 3000), "red"), io.BytesIO()
    e = Image.Exif()
    e[0x0112], e[0x010F] = 6, "GeheimKamera"
    e.get_ifd(0x8825)[1] = "N"
    b.save(roh, "JPEG", exif=e)
    hoch(drin, "A", "bild.jpg", roh.getvalue())
    x = stand(drin)["fotos"]
    assert [(y["datei"], y["weg"]) for y in x] == [("bild.jpg", True)]
    for gross, soll in (("", (240, 320)), ("&gross=1", (1200, 1600))):
        s, k, j = drin("GET", "/bild?p=A&d=bild.jpg" + gross)
        j2 = Image.open(io.BytesIO(j))
        assert s == 200 and k["Content-Type"] == "image/jpeg" and j2.size == soll and not j2.getexif() and b"GeheimKamera" not in j
    assert drin("GET", "/medien?p=A&d=bild.jpg")[0] == 404
    (a / "kaputt.png").write_bytes(b"kein bild")
    assert drin("GET", "/bild?p=A&d=kaputt.png")[0] == 404
    assert drin("POST", "/api/loeschen", {"p": "A", "datei": "bild.jpg"})[0] == 200 and not list((a / "autovideomonk" / "cache" / "spiel").iterdir())


def test_musik_vom_handy_loeschen(drin, a, tmp_path):
    klick(tmp_path / "x.wav", 3)
    hoch(drin, "A", "lied.wav", (tmp_path / "x.wav").read_bytes())
    assert drin("POST", "/api/loeschen", {"p": "A", "datei": "lied.wav"})[0] == 200 and not stand(drin)["musik"]
