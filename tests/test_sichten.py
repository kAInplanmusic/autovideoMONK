"""Neues Rohmaterial zu festen Zeiten von selbst ansehen."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from hilfen import ff

from monk import MonkFehler, aktuell, cli, sichten as si
from monk.projekt import EIGEN, SICHTET, Projekt, sperre


def _uhr(h, m=0):
    return time.mktime((2026, 12, 26, h, m, 0, 0, 0, -1))


def _clip(ziel, dauer=2, farbe="red"):
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ff("-f", "lavfi", "-i", f"color={farbe}:s=160x90:r=25:d={dauer},noise=alls=12:allf=t", "-c:v", "libx264", "-preset", "ultrafast", ziel)


@pytest.fixture
def haupt(tmp_path, monkeypatch):
    monkeypatch.setattr(si, "FRISCH", -1)
    h = tmp_path / "Meine Projekte"
    _clip(h / "Anker" / "Clips" / "a.mp4")
    _clip(h / "Boot" / "b 1.mp4")
    _clip(h / "Boot" / "b 2.mp4", farbe="blue")
    (h / "Leer").mkdir()
    return h


def _gesehen(o):
    return len(list((o / EIGEN / "cache" / "sicht").glob("*[0-9].npz")))


# --- Zeiten --------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,erwartet", [
    ("0-2, 10-12, 16-18", [(0, 120), (600, 720), (960, 1080)]), ("0:00 bis 2:00 Uhr und 16.30 – 18 Uhr", [(0, 120), (990, 1080)]), ("von 22 bis 2", [(1320, 120)]), ("20-24", [(1200, 1440)]),
])
def test_zeiten(text, erwartet):
    assert si.zeiten(text) == erwartet


@pytest.mark.parametrize("text", ["", "nachts", "10", "25-26", "10-10", "0-24", "10:75-12", "10-12,"])
def test_unklare_zeiten(text):
    with pytest.raises(MonkFehler, match="verstehe ich nicht"):
        si.zeiten(text)


@pytest.mark.parametrize("text,wann,rest", [
    ("0-2, 10-12", (0, 0), 7200), ("0-2, 10-12", (1, 59), 60), ("0-2, 10-12", (2, 0), 0), ("0-2, 10-12", (9, 59), 0), ("0-2, 10-12", (11, 0), 3600),
    ("22-2", (23, 0), 10800), ("22-2", (1, 0), 3600), ("22-2", (2, 0), 0), ("20-24", (23, 30), 1800), ("20-24", (0, 0), 0),
])
def test_wie_lange_noch(text, wann, rest):
    assert si.uebrig(si.zeiten(text), _uhr(*wann)) == rest


def test_stunden_fuer_die_uhr():
    assert si._stunden(si.zeiten(si.ZEITEN)) == [0, 1, 10, 11, 16, 17]
    assert si._stunden(si.zeiten("22:30-1:15")) == [0, 1, 22, 23]
    assert si._in_worten(si.zeiten("0-2, 10-12, 16:30-18")) == "0 bis 2, 10 bis 12 und 16:30 bis 18 Uhr"


# --- Welche Ordner -------------------------------------------------------------------------------
def test_projekte_finden(haupt, tmp_path):
    assert [o.name for o in si.projekte(haupt)] == ["Anker", "Boot"]
    assert [o.name for o in si.projekte(haupt / "Anker" / "Clips")] == ["Clips"]          # die Videos liegen direkt darin
    (haupt / "Boot" / EIGEN).mkdir()
    shutil.copy(haupt / "Boot" / "b 1.mp4", haupt / "lose.mp4")                             # ein verirrtes Video macht den Hauptordner nicht zum Projekt
    assert [o.name for o in si.projekte(haupt)] == ["Anker", "Boot"]
    with pytest.raises(MonkFehler, match="nicht gefunden"):
        si.projekte(tmp_path / "weg")


# --- Der Rundgang --------------------------------------------------------------------------------
def test_sieht_nur_neues_an_und_schneidet_nichts(haupt, capfd):
    vorher = {f: (f.stat().st_size, f.stat().st_mtime_ns) for f in haupt.rglob("*.mp4")}
    assert cli.main(["sichten", str(haupt)]) == 0
    aus = capfd.readouterr().out
    assert "Boot: 2 von 2 fertig angesehen" in aus and "Anker: 1 von 1" in aus
    assert _gesehen(haupt / "Boot") == 2 and _gesehen(haupt / "Anker") == 1 and not (haupt / "Leer" / EIGEN).exists()
    assert len(json.loads((haupt / "Boot" / EIGEN / "material.json").read_text(encoding="utf-8"))) == 2
    assert not list(haupt.rglob("plan_*.json")) and not list(haupt.rglob(SICHTET))
    assert {f: (f.stat().st_size, f.stat().st_mtime_ns) for f in haupt.rglob("*.mp4")} == vorher
    assert cli.main(["sichten", str(haupt)]) == 0
    assert "Nichts Neues. 2 Projekte" in capfd.readouterr().out
    _clip(haupt / "Boot" / "b 3.mp4", farbe="green")
    assert cli.main(["sichten", str(haupt), "--von-selbst"]) == 0
    aus = capfd.readouterr().out
    assert "Boot: 1 von 1" in aus and "Anker" not in aus
    assert cli.main(["sichten", "--stand"]) == 0
    assert capfd.readouterr().out.count("fertig angesehen") == 3


def test_kaputtes_haelt_nichts_auf_und_wird_gemerkt(haupt, capfd, monkeypatch):
    (haupt / "Boot" / "kaputt.mp4").write_bytes(b"kein Video" * 500)
    assert cli.main(["sichten", str(haupt)]) == 0
    aus = capfd.readouterr().out
    assert "Boot: 2 von 3 fertig angesehen, nicht lesbar: kaputt.mp4" in aus
    monkeypatch.setattr(si, "_starte", lambda *a: pytest.fail("schon einmal gescheitert"))
    assert cli.main(["sichten", str(haupt)]) == 0
    (haupt / "Boot" / "kaputt.mp4").write_bytes(b"immer noch keins" * 500)          # neu kopiert: neuer Versuch
    assert [f.name for f in si.offen(Projekt(haupt / "Boot"), False)] == ["kaputt.mp4"]


def test_nur_kaputtes(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(si, "FRISCH", -1)
    o = tmp_path / "h" / "Projekt"
    o.mkdir(parents=True)
    (o / "x.mp4").write_bytes(b"nichts" * 500)
    assert cli.main(["sichten", str(tmp_path / "h")]) == 0
    assert "nicht lesbar: x.mp4" in capfd.readouterr().out and not si.offen(Projekt(o), False)


def test_was_noch_kopiert_wird_kommt_spaeter(haupt, capfd, monkeypatch):
    monkeypatch.setattr(si, "FRISCH", 120)
    assert cli.main(["sichten", str(haupt)]) == 0
    assert "noch kopiert" in capfd.readouterr().out and not _gesehen(haupt / "Boot")


def test_ordner_in_benutzung_wird_uebersprungen(haupt, capfd):
    with sperre(haupt / "Boot"):
        assert cli.main(["sichten", str(haupt)]) == 0
    aus = capfd.readouterr().out
    assert "Boot: Hier arbeitet gerade jemand" in aus and _gesehen(haupt / "Anker") == 1 and not _gesehen(haupt / "Boot")


def test_der_mensch_geht_vor(tmp_path):
    """Wer den Ordner braucht, bekommt ihn sofort. Das Ansehen hört auf und lässt nichts zurück."""
    o = tmp_path / "h" / "Lang"
    _clip(o / "lang.mp4", 1500)
    env = {**os.environ, "PYTHONPATH": str(Path(cli.__file__).parents[1])}
    k = subprocess.Popen([sys.executable, "-c", "import sys; from monk import cli, sichten; sichten.FRISCH = -1; sys.exit(cli.main(sys.argv[1:]))", "sichten", str(tmp_path / "h")],
                         env=env, stdout=subprocess.PIPE, text=True)
    for _ in range(900):
        if (o / EIGEN / SICHTET).exists():
            break
        time.sleep(.1)
    time.sleep(1)
    t = time.time()
    with sperre(o):
        assert time.time() - t < 5
        aus = k.communicate(timeout=30)[0]
    assert k.returncode == 0 and "Du brauchtest den Ordner" in aus and not (o / EIGEN / SICHTET).exists()
    laufen = b""
    for x in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            laufen += x.read_bytes()
        except OSError:
            pass
    assert str(o / "lang.mp4").encode() not in laufen


def test_absturz_wird_nicht_dauernd_wiederholt(haupt, monkeypatch, capfd):
    monkeypatch.setattr(si, "_starte", lambda *a: 1)
    assert cli.main(["sichten", str(haupt)]) == 0
    assert "Da ging etwas schief" in capfd.readouterr().out
    assert not si.offen(Projekt(haupt / "Boot"), False)
    echt = time.time
    monkeypatch.setattr(si.time, "time", lambda: echt() + 90000)
    assert len(si.offen(Projekt(haupt / "Boot"), False)) == 2


def test_nach_der_zeit_kein_neuer_clip(haupt, capfd):
    r = si._starte(haupt / "Boot", time.time() - 5, True)
    assert r is None and _gesehen(haupt / "Boot") == 0
    assert not (haupt / "Boot" / EIGEN / "cache" / "sichten.json").exists()


def test_ausserhalb_der_zeit_geschieht_nichts(haupt, monkeypatch, capfd):
    monkeypatch.setattr(si, "uebrig", lambda *a: 0)
    assert cli.main(["sichten", str(haupt), "--zeiten", "0-2", "--von-selbst"]) == 0
    assert capfd.readouterr().out == "" and not _gesehen(haupt / "Boot")
    assert cli.main(["sichten", str(haupt), "--zeiten", "0-2"]) == 0
    assert "nicht die Zeit" in capfd.readouterr().out


def test_fehlende_bilderkennung_wird_nachgeholt(haupt):
    """Ohne Bildmodell gesichtet ist nicht fertig gesichtet"""
    cli.main(["sichten", str(haupt)])
    p = Projekt(haupt / "Boot")
    assert not si.offen(p, False) and len(si.offen(p, True)) == 2


# --- Von selbst ----------------------------------------------------------------------------------
def _systemctl(tmp_path, monkeypatch, inhalt):
    b = tmp_path / "bin"
    b.mkdir(exist_ok=True)
    (b / "systemctl").write_text(inhalt)
    (b / "systemctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{b}:{os.environ['PATH']}")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "c"))


def test_automatisch_an_und_aus(haupt, tmp_path, monkeypatch, capsys):
    _systemctl(tmp_path, monkeypatch, f'#!/bin/sh\necho "$@" >> "{tmp_path}/rufe"\n')
    assert cli.main(["sichten", "--automatisch", "an", str(haupt)]) == 0
    dienst, uhr = aktuell._dateien(si.NAME)
    assert f'sichten "{haupt}" --zeiten "0-2, 10-12, 16-18" --von-selbst' in dienst.read_text()
    assert "OnCalendar=*-*-* 00,01,10,11,16,17:00/15:00" in uhr.read_text() and "enable --now monk-sichten.timer" in (tmp_path / "rufe").read_text()
    assert "0 bis 2, 10 bis 12 und 16 bis 18 Uhr" in capsys.readouterr().out
    cli.main(["sichten", "--stand"])
    assert "An: Ich sehe jeden Tag" in capsys.readouterr().out
    if shutil.which("systemd-analyze"):
        assert not subprocess.run(["systemd-analyze", "calendar", "*-*-* 00,01,10,11,16,17:00/15:00"], capture_output=True).returncode
    assert cli.main(["sichten", "--automatisch", "aus"]) == 0 and not dienst.exists() and not uhr.exists()
    cli.main(["sichten", "--stand"])
    assert "Aus. Einschalten" in capsys.readouterr().out


def test_automatisch_braucht_ordner_und_systemd(haupt, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("MONK_PROJEKTE", raising=False)
    _systemctl(tmp_path, monkeypatch, "#!/bin/sh\nexit 1\n")
    assert cli.main(["sichten", "--automatisch", "an"]) == 2 and "HAUPTORDNER" in capsys.readouterr().err
    assert cli.main(["sichten", str(haupt), "--automatisch", "an"]) == 2
    f = capsys.readouterr().err
    assert "crontab" in f and "*/15 0,1,10,11,16,17 * * *" in f and f"'{haupt}'" in f
    assert not si.letzter()
