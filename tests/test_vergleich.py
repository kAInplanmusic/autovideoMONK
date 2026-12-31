"""Vorher und nachher als ein Bild: nur die Szenen, die nach einer Änderung sichtbar anders sind"""
import numpy as np
import pytest
from hilfen import ff
from PIL import Image

from monk import cli, pruefen
from monk.projekt import Projekt

FF = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]


def _fassung(p, nr, farben, quellen=None, bis=25):
    """Ein kleines Video aus einfarbigen Szenen, dazu ein Plan wie nach dem Rechnen"""
    video = p.pfad("fertig", f"x_v{nr:03}_vorschau.mp4")
    ein = [y for f in farben for y in ("-f", "lavfi", "-i", f"color={f}:s=320x180:r=25:d={bis / 25}")]
    ff(*ein, "-filter_complex", "".join(f"[{i}]" for i in range(len(farben))) + f"concat=n={len(farben)}", *FF, video)
    q = quellen or [f"{i}.mp4" for i in range(len(farben))]
    return {"version": nr, "fps": 25, "groesse": [1920, 1080], "plaetze": [{"nr": i + 1, "von": i * bis, "bis": (i + 1) * bis, "quelle": x, "ab_s": 0.0} for i, x in enumerate(q)]}


def test_nur_was_sich_aendert(tmp_path):
    p = Projekt(tmp_path)
    alt = _fassung(p, 1, ["red", "green", "blue"])
    neu = _fassung(p, 2, ["red", "yellow", "blue"], ["0.mp4", "neu.mp4", "2.mp4"])
    ziel = pruefen.vergleich(p, alt, neu)
    assert ziel == p.eigen / "boegen" / "vergleich_v002.jpg"
    b = np.asarray(Image.open(ziel).convert("RGB")).astype(int)
    assert b.shape[1] == 2 * 330 + 10 and b.shape[0] < 300                     # ein Paar nebeneinander
    links, rechts = b[90, 170], b[90, 500]
    assert links[1] > 90 > links[0] and min(rechts[:2]) > 200 > rechts[2]     # vorher grün, nachher gelb


def test_ohne_szene_dazwischen_zaehlt_die_quelle(tmp_path):
    """Nach „Szene 2 raus“ rutscht alles vor. Gleich gebliebene Szenen sind kein Unterschied."""
    p = Projekt(tmp_path)
    alt = _fassung(p, 1, ["red", "green", "blue"])
    assert pruefen.vergleich(p, alt, _fassung(p, 2, ["red", "blue"], ["0.mp4", "2.mp4"])) is None


@pytest.mark.parametrize("kaputt", ["fehlt", "leer", "beschädigt"])
def test_ohne_altes_video_kein_bild(tmp_path, kaputt):
    p = Projekt(tmp_path)
    alt, neu = _fassung(p, 1, ["red", "green"]), _fassung(p, 2, ["red", "blue"])
    video = p.eigen / "fertig/x_v001_vorschau.mp4"
    video.unlink() if kaputt == "fehlt" else video.write_bytes(b"" if kaputt == "leer" else b"\x00" * 5000)
    assert pruefen.vergleich(p, alt, neu) is None


def test_nach_einer_aenderung(tmp_path, capsys):
    for n, f in (("rot", "0xc02020"), ("blau", "0x2030c0"), ("hell", "0xe8e0d8")):
        ff("-f", "lavfi", "-i", f"color={f}:s=640x360:r=25:d=8,noise=alls=6:allf=t", *FF, tmp_path / f"{n}.mp4")
    assert cli.main(["mach", str(tmp_path), "6 Sekunden", "--vorschau", "--ohne-bildmodell"]) == 0
    assert "Vorher und nachher" not in capsys.readouterr().out
    assert cli.main(["aendere", str(tmp_path), "schwarzweiß", "--vorschau", "--ohne-bildmodell"]) == 0
    bild = tmp_path / "autovideomonk/boegen/vergleich_v002.jpg"
    zeilen = capsys.readouterr().out.splitlines()
    assert bild.exists() and str(bild) in zeilen[-2] and zeilen[-1].startswith("Fassung 2: ")         # der Satz bleibt das Letzte
    from monk import aufraeumen
    aufraeumen.loesche_fassung(Projekt(tmp_path), 2)
    assert not bild.exists()
