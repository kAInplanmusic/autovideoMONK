"""Personen und Tiere beim Namen. Gesichter sind hier farbige Kästen, denn echte Gesichter gehören nicht ins Repo."""
import cv2
import numpy as np
import pytest
from hilfen import ff, plan_von

from monk import MonkFehler, cli, material, personen, plan
from monk.projekt import Projekt

ROT, BLAU, GELB = (200, 30, 30), (30, 30, 200), (220, 220, 30)
FF = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]


class Blick:
    """Ein Gesicht ist ein rein roter, blauer oder gelber Fleck"""

    def __init__(self, *_):
        pass

    def __call__(self, bgr):
        aus, x = [], bgr[..., ::-1].astype(int)
        for i, f in enumerate((ROT, BLAU, GELB)):
            da = np.abs(x - f).max(2) < 60
            if da.mean() > .01:
                v = np.zeros(128, np.float32)
                v[i] = 1
                aus.append((float(da.any(0).mean()), v))
        return aus


@pytest.fixture
def leute(tmp_path, monkeypatch):
    monkeypatch.setattr(personen, "Blick", Blick)
    for name, haupt in (("Erika", ROT), ("Waldemar", BLAU)):
        o = tmp_path / "beispiele" / name
        o.mkdir(parents=True)
        for i in range(4):
            x = np.full((200, 300, 3), 120, np.uint8)
            x[40:120, 30:100] = haupt[::-1]
            if i == 0:
                x[40:150, 180:280] = GELB[::-1]         # steht daneben und ist sogar größer
            cv2.imwrite(str(o / f"{i}.png"), x)
    p = tmp_path / "Dreh"
    p.mkdir()
    farbe = lambda f: "0x" + "".join(f"{v:02x}" for v in f)
    for name, wer in (("a", [ROT]), ("b", [BLAU]), ("c", [ROT, BLAU]), ("d", [])):
        kasten = "".join(f",drawbox=x={60 + 250 * i}:y=80:w=120:h=120:color={farbe(f)}:t=fill" for i, f in enumerate(wer))
        ff("-f", "lavfi", "-i", f"testsrc2=s=640x360:r=25:d=6,hue=s=0,eq=contrast=.3{kasten}", *FF, p / f"{name}.mp4")
    return tmp_path


def lerne(o):
    return cli.main(["personen", "lerne", str(o / "beispiele")])


def test_lernen_und_finden(leute, capsys):
    assert lerne(leute) == 0
    aus = capsys.readouterr().out
    assert "Erika: Gesicht auf 4 von 4 Bildern gelernt" in aus and "keine Bilder" in aus
    assert not [f for f in personen.ordner().iterdir() if f.suffix != ".npz"]
    clips, _ = material.einlesen(Projekt(leute / "Dreh"))
    aw = plan.Auswahl(clips)
    sind = lambda text: {clips[i].name[0] for i in aw.ci[aw.zeigt(text)]}
    assert sind("Erika") == {"a", "c"} and sind("Waldemar") == {"b", "c"} and sind("Erika und Waldemar") == {"c"}
    assert aw.sicherheit("Erika") == 1 and {x["datei"] for x in aw.suche("Erika", 2)} == {"a.mp4", "c.mp4"}
    assert cli.main(["personen", "zeige", str(leute / "Dreh")]) == 0
    assert "Erika: in 2 Aufnahmen" in capsys.readouterr().out


def test_im_video_und_ohne(leute, capsys):
    lerne(leute)
    o = leute / "Dreh"
    assert cli.main(["mach", str(o), "--vorschau", "--ohne-musik", "8 Sekunden, am Anfang Erika, ohne Waldemar"]) == 0
    p = plan_von(o)
    assert p["plaetze"][0]["quelle"] == "a.mp4" and not {"b.mp4", "c.mp4"} & {s["quelle"] for s in p["plaetze"]}


def test_vergessen_und_liste(leute, capsys):
    lerne(leute)
    cli.main(["personen"])
    assert "Erika: Person, aus 4 Beispielen" in capsys.readouterr().out
    assert cli.main(["personen", "vergiss", "erika"]) == 0 and list(personen.bekannte()) == ["Waldemar"]
    assert personen.deute("Erika am Fenster") == ([], "Erika am Fenster")
    assert cli.main(["personen", "vergiss", "Niemand"]) == 2


def test_namen_im_satz(leute):
    lerne(leute)
    assert personen.deute("Erika am Fenster") == (["Erika"], "am Fenster") and personen.deute("mit Erika und Waldemar")[1] == ""
    assert personen.deute("Erikas Hände") == (["Erika"], "Hände") and personen.deute("Erikaner")[0] == []


def test_gemessen_wird_nur_einmal(leute, monkeypatch):
    lerne(leute)
    p = Projekt(leute / "Dreh")
    personen.wo(material.einlesen(p)[0], ["Erika"])
    monkeypatch.setattr(personen, "Blick", lambda *_: pytest.fail("noch einmal gemessen"))
    assert personen.wo(material.einlesen(p)[0], ["Waldemar"]).any()


class Augen:
    """Bildmodell für Tiere: Vektor aus der mittleren Farbe. Rot heißt Hund."""

    def bilder(self, rgb):
        v = np.stack([np.r_[x.reshape(-1, 3).mean(0) / 255, np.zeros(5)] for x in rgb]).astype(np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def texte(self, t):
        return np.stack([np.eye(8, dtype=np.float32)[0 if "Hund" in x else 7] for x in t])


def test_tier_ohne_gesicht(tmp_path):
    o = tmp_path / "Bello"
    o.mkdir()
    for i in range(4):
        cv2.imwrite(str(o / f"{i}.png"), np.full((100, 100, 3), (100 + i, 110, 180), np.uint8))
    with pytest.raises(MonkFehler, match="Bildmodell"):
        personen.lerne("Bello", o, None, blick=Blick())
    assert "Bello: als Hund" in personen.lerne("Bello", o, Augen(), blick=Blick())
    p = tmp_path / "D"
    p.mkdir()
    for n, f in (("hund", "0xb43c28"), ("gras", "0x20a030")):
        ff("-f", "lavfi", "-i", f"color={f}:s=320x180:r=25:d=4,noise=alls=9:allf=t", *FF, p / f"{n}.mp4")
    clips, _ = material.einlesen(Projekt(p))
    for c in clips:
        c.vek = Augen().bilder(np.stack([np.full((8, 8, 3), (180, 60, 40) if c.name == "hund.mp4" else (32, 160, 48), np.uint8)] * len(c.t)))
    da = personen.wo(clips, ["Bello"], Augen())
    assert da.any() and not np.concatenate([np.full(len(c.t), c.name != "hund.mp4") for c in clips])[da].any()


def test_kaputtes_und_leeres(tmp_path):
    (tmp_path / "leer").mkdir()
    with pytest.raises(MonkFehler, match="keine lesbaren"):
        personen.lerne("X", tmp_path / "leer", None, blick=Blick())
    (tmp_path / "leer" / "k.jpg").write_bytes(b"kein Bild")
    with pytest.raises(MonkFehler, match="keine lesbaren"):
        personen.lerne("X", tmp_path / "leer", None, blick=Blick())
    personen.ordner().mkdir(parents=True)
    (personen.ordner() / "x.npz").write_bytes(b"kaputt")
    assert personen.bekannte() == {}
