"""Was ein Agent im echten Einsatz gemeldet hat: fremde Python-Pakete, verlinkte Ordner, wer sperrt gerade."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from monk import MonkFehler, cli
from monk.projekt import Projekt, sperre

WURZEL = Path(__file__).resolve().parent.parent


def test_fremde_python_pakete_stoeren_nicht(tmp_path):
    """Agenten geben über PYTHONPATH oft die Pakete ihres eigenen Python weiter. Das falsche NumPy ließ jeden Aufruf abstürzen."""
    fremd, eigen = tmp_path / "agent" / "lib" / "python3.9" / "site-packages", tmp_path / "helfer"
    (fremd / "numpy").mkdir(parents=True)
    (fremd / "numpy" / "__init__.py").write_text("raise ImportError(\"No module named 'numpy._core._multiarray_umath'\")")
    eigen.mkdir()
    umgebung = {**os.environ, "PYTHONPATH": os.pathsep.join([str(fremd), str(WURZEL), str(eigen)])}
    r = subprocess.run([sys.executable, "-c", "import sys, os; from monk.cli import main; import numpy; print(numpy.__version__, os.environ['PYTHONPATH']); sys.exit(main(['--version']))"],
                       env=umgebung, capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert str(fremd) not in r.stdout and str(eigen) in r.stdout             # eigene Ordner ohne Pakete bleiben


def test_installation_nimmt_keine_fremden_pakete():
    s = (WURZEL / "install.sh").read_text()
    assert s.index("unset PYTHONPATH") < s.index("python3 -c")


def test_verlinkte_ordner_werden_gelesen(ordner, tmp_path, capsys):
    fern = tmp_path / "platte" / "Denver"
    (fern / "tief").mkdir(parents=True)
    (ordner / "Clips" / "rot 0.mp4").rename(fern / "tief" / "a.mp4")
    (fern / "autovideomonk").mkdir()
    (fern / "autovideomonk" / "alt.mp4").write_bytes(b"x")
    (ordner / "Denver").symlink_to(fern)
    (fern / "kreis").symlink_to(fern)
    (ordner / "oben").symlink_to(tmp_path)                                  # enthält das Projekt selbst
    (ordner / "doppelt").symlink_to(ordner / "Clips")
    p = Projekt(ordner)
    n = [p.rel(v) for v in p.videos()]
    assert "Denver/tief/a.mp4" in n and len(n) == 4 and len(set(n)) == 4
    vorher = sorted(str(x) for x in fern.rglob("*"))
    capsys.readouterr()
    assert cli.main(["zeig", str(ordner)]) == 0 and cli.main(["suche", str(ordner), "Denver"]) == 0
    assert "Denver/tief/a.mp4" in capsys.readouterr().out.split("Kontaktbogen")[-1]
    assert cli.main(["mach", str(ordner), "8 Sekunden, am Anfang Denver", "--nur-plan"]) == 0
    assert sorted(str(x) for x in fern.rglob("*")) == vorher                # dort nichts angelegt


def test_sperre_nennt_den_anderen_lauf(ordner):
    code = f"import sys, time; sys.path.insert(0, {str(WURZEL)!r}); from monk.projekt import sperre\nwith sperre({str(ordner)!r}):\n    print('da', flush=True); time.sleep(60)"
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "da"
        with pytest.raises(MonkFehler) as f, sperre(ordner):
            pass
        t = str(f.value)
        assert "arbeitet monk gerade schon" in t and f"kill {p.pid}" in t and "seit" in t
    finally:
        p.kill()
        p.wait()
    time.sleep(.1)
    with sperre(ordner):                    # nach dem Beenden ist frei, ohne eine Datei zu löschen
        pass


def test_anleitung_raet_nicht_zum_loeschen_der_sperre():
    for f in (WURZEL / "skill").rglob("*.md"):
        t = f.read_text(encoding="utf-8")
        assert "rm -f" not in t and "<<<<" not in t, f
