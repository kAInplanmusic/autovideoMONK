"""Tagebuch: alles wiederfinden, sichern, zurückholen."""
import json
import sqlite3
import stat
import zipfile
from datetime import date, timedelta

import pytest
from hilfen import plan_von

from monk import MonkFehler, bibliothek, cli, tagebuch


def test_alles_steht_drin_und_laesst_sich_zurueckholen(ordner, capsys):
    cli.main(["mach", str(ordner), "6 Sekunden, schwarzweiß, Titel Drehbank", "--vorschau"])
    erste = plan_von(ordner)
    cli.main(["aendere", str(ordner), "Szene 1 austauschen", "--vorschau"])
    cli.main(["bewerte", str(ordner), "5", "tolle Farben"])
    cli.main(["merke", "Bei Reels immer hochkant"])
    alle, _ = tagebuch.suche()
    assert sorted(x["art"] for x in alle) == ["aenderung", "fassung", "fassung", "merksatz", "note"]
    capsys.readouterr()
    cli.main(["erinnere", "Drehbank", "schwarzweiss"])
    aus = capsys.readouterr().out
    assert "Fassung 1" in aus and "Fassung 2" in aus and "tolle Farben" not in aus
    assert [x["art"] for x in tagebuch.suche("hochkanten Reel")[0]] == ["merksatz"]
    assert tagebuch.suche("heute")[1] == 5 and tagebuch.suche("gestern")[1] == 0 and tagebuch.suche("Raumschiff") == ([], 0)
    nr = next(x["nr"] for x in alle if x["fassung"] == 1 and x["art"] == "fassung")
    cli.main(["erinnere", "--zurueckholen", str(nr)])
    neu = plan_von(ordner)
    assert neu["version"] == 3 and neu["plaetze"] == erste["plaetze"]
    assert stat.S_IMODE(tagebuch.pfad().stat().st_mode) == 0o600


def test_alte_projekte_kommen_beim_ersten_mal_dazu(ordner):
    cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"])
    tagebuch.pfad().unlink()                    # wie vor dieser Version
    cli.main(["merke", "Test"])
    assert sorted(x["art"] for x in tagebuch.suche()[0]) == ["fassung", "merksatz"]
    assert tagebuch.lies_alte_projekte() == 0           # nichts doppelt


def test_kaputtes_tagebuch_haelt_den_bau_nicht_auf(ordner, capsys):
    tagebuch.pfad().parent.mkdir(parents=True, exist_ok=True)
    tagebuch.pfad().write_text("kein Tagebuch, sondern Unsinn " * 50)
    assert cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"]) == 0
    a = capsys.readouterr()
    assert "Ins Tagebuch konnte ich das nicht schreiben" in a.out + a.err
    assert cli.main(["erinnere"]) == 2


def test_sichern_und_holen(ordner, tmp_path, monkeypatch, capsys):
    e = tmp_path / "e" / "einstellungen.env"
    e.parent.mkdir()
    e.write_text("MONK_LLM_KEY=streng-geheim\n")
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(e))
    cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"])
    cli.main(["merke", "Immer mit Abspann"])
    ziel = tmp_path / "Stick"
    ziel.mkdir()
    assert cli.main(["gedaechtnis", "--sichern", str(ziel)]) == 0
    z = next(ziel.glob("*.zip"))
    assert stat.S_IMODE(z.stat().st_mode) == 0o600
    with zipfile.ZipFile(z) as f:
        assert {"tagebuch.sqlite", "gedaechtnis.json", "projekte.json"} <= set(f.namelist())
        assert not any(b"streng-geheim" in f.read(n) for n in f.namelist())
    assert len(list(tagebuch.sicherungen().glob("gedaechtnis_*.zip"))) == 1           # die tägliche
    tagebuch.pfad().write_bytes(b"kaputt")
    bibliothek._liste().unlink()
    assert cli.main(["gedaechtnis", "--holen", str(z)]) == 0
    assert tagebuch.suche("Abspann")[1] == 1 and bibliothek.projekte() == [ordner]
    assert list(tagebuch.pfad().parent.glob("tagebuch_kaputt_*"))
    cli.main(["merke", "noch einer"])
    assert cli.main(["gedaechtnis", "--holen", str(z)]) == 0
    assert tagebuch.suche("noch einer")[1] == 0
    davor = next(tagebuch.sicherungen().glob("vor_dem_holen_*.zip"))
    cli.main(["gedaechtnis", "--holen", str(davor)])
    assert tagebuch.suche("noch einer")[1] == 1
    assert cli.main(["gedaechtnis", "--sichern", str(tmp_path / "gibtsnicht")]) == 2


@pytest.mark.parametrize("inhalt", [None, {}, {"fremd.txt": "x"}, {"tagebuch.sqlite": "Unsinn"}, {"gedaechtnis.json": "{"}])
def test_fremde_datei_wird_nicht_geholt(tmp_path, inhalt):
    cli.main(["merke", "bleibt"])
    z = tmp_path / "x.zip"
    if inhalt is None:
        z.write_text("kein Archiv")
    else:
        with zipfile.ZipFile(z, "w") as f:
            for n, t in inhalt.items():
                f.writestr(n, t)
    with pytest.raises(MonkFehler):
        tagebuch.hole(z)
    assert tagebuch.suche("bleibt")[1] == 1


def test_nur_vierzehn_tage(tmp_path):
    o = tagebuch.sicherungen()
    o.mkdir(parents=True)
    for i in range(1, 21):
        (o / f"gedaechtnis_{date.today() - timedelta(i)}.zip").write_text("alt")
    (o / "vor_dem_holen_2020-01-01_000000.zip").write_text("bleibt")
    cli.main(["merke", "x"])
    da = sorted(o.glob("gedaechtnis_*.zip"))
    assert len(da) == tagebuch.BEHALTE and da[-1].name == f"gedaechtnis_{date.today()}.zip" and len(list(o.glob("vor_*"))) == 1


def test_restic_bekommt_die_ablage_und_nie_ein_passwort(tmp_path, monkeypatch):
    rufe = tmp_path / "rufe"
    (tmp_path / "bin").mkdir()
    r = tmp_path / "bin" / "restic"
    r.write_text(f'#!/bin/sh\necho "$@" >> "{rufe}"\n')
    r.chmod(0o755)
    monkeypatch.setenv("PATH", f"{r.parent}:/usr/bin:/bin")
    cli.main(["merke", "x"])
    assert cli.main(["gedaechtnis", "--sichern", f"restic:{tmp_path / 'ablage'}"]) == 0
    z = rufe.read_text().splitlines()
    assert z[0].endswith("init") and " backup " in z[1] and z[1].endswith(".zip")
    rufe.unlink()
    assert cli.main(["gedaechtnis", "--sichern", "restic:sftp:nutzer@rechner:/ablage"]) == 0
    assert "init" not in rufe.read_text()           # entfernte Ablagen legt monk nicht ungefragt an


def test_gleichzeitig_schreiben(tmp_path):
    import threading
    cli.main(["merke", "Anfang"])
    t = [threading.Thread(target=tagebuch.halte_fest, args=("merksatz", "", None, f"Nummer {i}")) for i in range(12)]
    [x.start() for x in t], [x.join() for x in t]
    assert tagebuch.suche("Nummer", 50)[1] == 12
    with sqlite3.connect(tagebuch.pfad()) as db:
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"


def test_beschreibung_ohne_fremdes(ordner):
    cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"])
    t = tagebuch.suche()[0][0]["text"]
    assert "6 Sekunden" in t and "Musik lied.wav" in t and str(ordner) not in t and json.dumps(t)
