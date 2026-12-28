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


# --- „Keine Gesichter mehr“ ------------------------------------------------------------
class Finder:
    def __call__(self, bgr):
        return bool(Blick()(bgr))


@pytest.mark.parametrize("text, ja", [("Gesichter", True), ("ein Gesicht", True), ("die Gesichter", True), ("faces", True), ("erkennbaren Gesichter", True),
                                      ("Gesicht aus Stein", False), ("Schmerzgesicht", False), ("Hund", False), ("", False), (None, False)])
def test_gesichter_gemeint(text, ja):
    assert personen.meint_gesichter(text) is ja


def test_keine_gesichter_mehr(leute, monkeypatch, capsys):
    monkeypatch.setattr(personen, "Finder", Finder)
    o = leute / "Dreh"
    farbe = "testsrc2=s=640x360:r=25:d=6,hue=s=0,eq=contrast=.3"
    ff("-f", "lavfi", "-i", farbe, *FF, o / "e.mp4")
    mal = lambda *a: cli.main([a[0], str(o), "--vorschau", "--ohne-bildmodell", *a[1:]])
    assert mal("mach", "--ohne-musik", "8 Sekunden") == 0
    war = plan_von(o)
    mit = [s["nr"] for s in war["plaetze"] if s["quelle"][0] in "abc"]
    assert mit and len(mit) < len(war["plaetze"])
    capsys.readouterr()
    assert mal("aendere", "keine Gesichter mehr") in (0, 3)
    p, t = plan_von(o), capsys.readouterr().out
    assert {s["quelle"] for s in p["plaetze"]} <= {"d.mp4", "e.mp4"} and p["auftrag"]["meiden"] == ["Gesichter"] and "Ohne Gesichter: Ich habe keins gefunden" in t
    assert all((a["quelle"], a["ab_s"]) == (b["quelle"], b["ab_s"]) for a, b in zip(war["plaetze"], p["plaetze"]) if a["nr"] not in mit)
    # gleich beim ersten Mal gesagt, und was einmal gemessen ist, wird nicht noch einmal gemessen
    monkeypatch.setattr(Finder, "__call__", lambda *_: pytest.fail("noch einmal gemessen"))
    assert mal("mach", "--ohne-musik", "6 Sekunden, ohne Gesichter") == 0
    assert {s["quelle"] for s in plan_von(o)["plaetze"]} <= {"d.mp4", "e.mp4"}


def test_gesichter_wenn_das_material_nichts_anderes_hergibt(leute, monkeypatch, capsys):
    monkeypatch.setattr(personen, "Finder", Finder)
    o = leute / "Dreh"
    (o / "d.mp4").unlink()
    assert cli.main(["mach", str(o), "--vorschau", "--ohne-musik", "--ohne-bildmodell", "6 Sekunden, ohne Gesichter"]) == 0
    assert "ist trotzdem eins zu sehen" in capsys.readouterr().out


def test_ohne_gesichtserkennung_sagt_monk_was_fehlt(leute, monkeypatch, capsys):
    monkeypatch.setenv("MONK_GESICHTER", str(leute / "leer"))
    o = leute / "Dreh"
    assert cli.main(["mach", str(o), "--vorschau", "--ohne-musik", "--ohne-bildmodell", "6 Sekunden, ohne Gesichter"]) == 0
    assert "monk personen laden" in capsys.readouterr().out
    assert cli.main(["mach", str(o), "--vorschau", "--ohne-musik", "--ohne-bildmodell", "6 Sekunden"]) == 0
    capsys.readouterr()
    assert cli.main(["aendere", str(o), "--vorschau", "--ohne-bildmodell", "keine Gesichter mehr"]) == 0
    assert "monk personen laden" in capsys.readouterr().out


def test_lange_clips_werden_stueckweise_gelesen(tmp_path):
    f = tmp_path / "lang.mp4"
    ff("-f", "lavfi", "-i", "color=0x787878:s=320x180:r=10:d=70,drawbox=x=100:y=40:w=80:h=80:color=0xc81e1e:t=fill:enable='between(t,50,53)'", *FF, f)
    clip = type("Clip", (), {"pfad": f, "info": {"dauer": 70.0}, "ablage": None})()
    t, je_s = personen._mit_gesicht(clip, Finder())
    assert je_s == 2 and t.min() == pytest.approx(50, abs=.6) and t.max() == pytest.approx(53, abs=.6)
