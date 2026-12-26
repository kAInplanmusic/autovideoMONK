"""monk aktualisiert sich selbst und geht bei einem Fehler zurück."""
import fcntl
import os
import subprocess

import pytest

from monk import aktuell, bibliothek, cli


@pytest.fixture
def quelle(tmp_path, monkeypatch):
    """„GitHub“ im Kleinen, dazu die Fassung auf dem Rechner"""
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e" / "einstellungen.env"))
    g = lambda *a, o=tmp_path / "github": subprocess.run(["git", "-C", str(o), *a], check=True, capture_output=True, text=True).stdout.strip()
    (tmp_path / "github").mkdir()
    g("init", "-q", "-b", "main")

    def neu(text, install="exit 0"):
        (tmp_path / "github" / "datei").write_text(text)
        (tmp_path / "github" / "install.sh").write_text(f"echo lauf >> '{tmp_path}/laeufe'\n{install}\n")
        g("add", "-A")
        g("commit", "-qm", text)
        return g("rev-parse", "HEAD")
    alt = neu("Anfang")
    subprocess.run(["git", "clone", "-q", str(tmp_path / "github"), str(tmp_path / "hier")], check=True)
    monkeypatch.setattr(aktuell, "ORT", tmp_path / "hier")
    monkeypatch.setattr(aktuell, "_probiere", lambda: None)
    monkeypatch.setattr(aktuell, "_oberflaeche_neu", lambda: None)
    return neu, alt, lambda: g("rev-parse", "HEAD", o=tmp_path / "hier"), tmp_path


def test_holt_den_neuen_stand(quelle, capsys):
    neu, alt, hier, _ = quelle
    assert cli.main(["aktualisieren"]) == 0 and "neuesten Stand" in capsys.readouterr().out
    ziel = neu("Neue Looks")
    assert cli.main(["aktualisieren", "--pruefen"]) == 0
    assert "Neue Looks" in capsys.readouterr().out and hier() == alt
    assert cli.main(["aktualisieren"]) == 0
    assert hier() == ziel and aktuell.letzter()["ok"]


@pytest.mark.parametrize("wo", ["einrichten", "probe"])
def test_geht_bei_einem_fehler_zurueck(quelle, monkeypatch, capsys, wo):
    neu, alt, hier, t = quelle
    neu("Kaputt", "echo geht nicht >&2; exit 1" if wo == "einrichten" else "exit 0")
    if wo == "probe":
        monkeypatch.setattr(aktuell, "_probiere", lambda: "Probevideo: schwarz")
    assert cli.main(["aktualisieren"]) == 2
    assert hier() == alt and "wieder beim alten" in capsys.readouterr().err
    assert (t / "laeufe").read_text().count("lauf") == 2           # nach dem Zurückgehen passen auch die Pakete wieder
    assert cli.main(["aktualisieren", "--von-selbst"]) == 0         # nicht jede Nacht dieselbe Pleite
    assert (t / "laeufe").read_text().count("lauf") == 2 and "warte auf den nächsten" in capsys.readouterr().out
    ziel = neu("Heil")
    monkeypatch.setattr(aktuell, "_probiere", lambda: None)
    assert cli.main(["aktualisieren", "--von-selbst"]) == 0 and hier() == ziel


def test_eigene_aenderungen_bleiben(quelle, capsys):
    neu, alt, hier, t = quelle
    neu("Neues")
    (t / "hier" / "datei").write_text("von mir geändert")
    assert cli.main(["aktualisieren"]) == 2
    assert hier() == alt and (t / "hier" / "datei").read_text() == "von mir geändert"
    subprocess.run(["git", "-C", str(t / "hier"), "commit", "-qam", "meins"], check=True)
    assert cli.main(["aktualisieren"]) == 2 and "eigene Änderungen" in capsys.readouterr().err
    assert (t / "hier" / "datei").read_text() == "von mir geändert"


def test_nicht_waehrend_monk_arbeitet(quelle, tmp_path, capsys):
    neu, alt, hier, _ = quelle
    neu("Neues")
    o = tmp_path / "Projekt"
    (o / "autovideomonk").mkdir(parents=True)
    bibliothek.merke_projekt(o)
    with open(o / "autovideomonk" / ".sperre", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert cli.main(["aktualisieren"]) == 2 and hier() == alt
    assert cli.main(["aktualisieren"]) == 0 and hier() != alt


def test_ohne_netz_klare_auskunft(quelle, capsys):
    _, alt, hier, t = quelle
    (t / "github").rename(t / "weg")
    assert cli.main(["aktualisieren"]) == 2 and hier() == alt and "git meldet" in capsys.readouterr().err
    assert not aktuell.letzter()["ok"]


def test_probevideo_mit_dem_echten_programm(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", os.path.dirname(os.path.dirname(cli.__file__)))
    assert aktuell._probiere() is None
    assert not (tmp_path / "regel").exists()                # das echte Gedächtnis bleibt unberührt


def test_automatisch(tmp_path, monkeypatch, capsys):
    b = tmp_path / "bin"
    b.mkdir()
    (b / "systemctl").write_text(f'#!/bin/sh\necho "$@" >> "{tmp_path}/rufe"\n')
    (b / "systemctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{b}:{os.environ['PATH']}")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "c"))
    assert cli.main(["aktualisieren", "--automatisch", "an"]) == 0
    dienst, uhr = aktuell._dateien()
    assert "aktualisieren --von-selbst" in dienst.read_text() and "Persistent=true" in uhr.read_text()
    assert "enable --now monk-aktualisieren.timer" in (tmp_path / "rufe").read_text()
    assert cli.main(["aktualisieren", "--automatisch", "aus"]) == 0 and not dienst.exists() and not uhr.exists()
    (b / "systemctl").write_text("#!/bin/sh\nexit 1\n")
    capsys.readouterr()
    assert cli.main(["aktualisieren", "--automatisch", "an"]) == 2 and "crontab" in capsys.readouterr().err
