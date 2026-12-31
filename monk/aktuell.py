"""monk hält sich selbst aktuell: neuen Stand von GitHub holen, einrichten, ausprobieren, und bei einem Fehler zurück auf den alten.

Genommen wird der neueste Stand auf main, der die volle Prüfung bestanden hat. Den erkennt monk an der Marke „geprueft-...“.
Gibt es noch gar keine Marke, gilt main selbst. Es geht nur vorwärts, und nur, was sich sauber anfügen lässt. Eigene Änderungen am Programm werden nie überschrieben.
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import MonkFehler, __version__
from .projekt import EIGEN, einstellungsdatei, schreibe_json

NAME = "monk-aktualisieren"
MARKE = "geprueft-"             # geprueft-2026-12-28-1, die höchste zählt. Gesetzt wird sie nach ./testen.sh, siehe dort
ORT = Path(__file__).resolve().parents[1]


def _git(*a, muss=True, zeit=120):
    u = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}       # nie nach einem Passwort fragen und hängen bleiben
    try:
        r = subprocess.run(["git", "-C", str(ORT), *a], capture_output=True, text=True, env=u, timeout=zeit)
    except FileNotFoundError:
        raise MonkFehler("Dafür fehlt git. Installieren: sudo apt install git")
    except subprocess.TimeoutExpired:
        raise MonkFehler("GitHub antwortet nicht. Ist der Rechner im Internet?")
    if muss and r.returncode:
        raise MonkFehler("git meldet: " + (r.stderr.strip().splitlines() or ["unbekannter Fehler"])[-1])
    return r.stdout.strip() if muss else r


def _merkzettel():
    return einstellungsdatei().with_name("aktuell.json")


def letzter():
    try:
        return json.loads(_merkzettel().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _notiere(ok, text, kaputt=None):
    _merkzettel().parent.mkdir(parents=True, exist_ok=True)
    schreibe_json(_merkzettel(), {"wann": time.strftime("%Y-%m-%d %H:%M"), "ok": ok, "text": text, "kaputt": kaputt})


def neues():
    """(alter Stand, neuer Stand, [Überschriften], Zahl der noch ungeprüften Neuerungen). Gleiche Stände: nichts zu tun."""
    if not (ORT / ".git").exists():
        raise MonkFehler(f"monk liegt in {ORT} ohne git und kann sich dort nicht selbst erneuern. Einmal neu holen mit: git clone")
    _git("fetch", "--quiet", "--prune", "--no-tags", "origin", "+refs/heads/main:refs/monk/main", f"+refs/tags/{MARKE}*:refs/monk/{MARKE}*")
    alt, ganz = _git("rev-parse", "HEAD"), _git("rev-parse", "refs/monk/main")
    marken = _git("for-each-ref", f"--merged={ganz}", "--sort=-version:refname", "--format=%(refname)", f"refs/monk/{MARKE}*").splitlines()
    neu = _git("rev-parse", marken[0] + "^{commit}") if marken else ganz
    drin = not _git("merge-base", "--is-ancestor", neu, alt, muss=False).returncode
    zahl = lambda a, b: len(_git("log", "--no-merges", "--format=%h", f"{a}..{b}").splitlines())
    if alt == neu or drin:
        return alt, alt, [], zahl(alt, ganz)
    return alt, neu, _git("log", "--no-merges", "--format=%s", f"{alt}..{neu}").splitlines(), zahl(neu, ganz)


def _nur_rechte_anders():
    """Auf exFAT und NTFS gilt jede Datei als ausführbar, auch nach dem Kopieren von dort. git hält dann alles für geändert.
    Ist der Inhalt überall gleich, soll git die Rechte hier nicht mehr beachten."""
    if _git("-c", "core.fileMode=false", "status", "--porcelain", "--untracked-files=no"):
        return False
    _git("config", "core.fileMode", "false")
    return True


def _darf(alt, neu):
    if _git("status", "--porcelain", "--untracked-files=no") and not _nur_rechte_anders():
        raise MonkFehler(f"Am Programm in {ORT} wurde etwas geändert. Damit nichts verloren geht, fasse ich es nicht an. Ansehen: git -C \"{ORT}\" status")
    if _git("merge-base", "--is-ancestor", alt, neu, muss=False).returncode:
        raise MonkFehler("Auf diesem Rechner gibt es eigene Änderungen, die nicht auf GitHub sind. Die überschreibe ich nicht.")


def _beschaeftigt():
    """Arbeitet monk gerade in einem Projekt? Ein Wechsel mitten im Rechnen könnte den Lauf zerreißen."""
    from . import bibliothek
    for o in bibliothek.projekte():
        with contextlib.suppress(OSError), open(o / EIGEN / ".sperre") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return o
    return None


def _richte_ein():
    """Pakete passend zum neuen Stand. Liefert einen Fehlertext oder None."""
    u = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    if sys.prefix != sys.base_prefix:           # nie in das Python des Systems einrichten
        u["MONK_VENV"] = sys.prefix
    r = subprocess.run(["bash", str(ORT / "install.sh")], capture_output=True, text=True, env=u, timeout=3600)
    return None if r.returncode == 0 else "Einrichten: " + " ".join((r.stderr or r.stdout).strip().splitlines()[-3:])


def _probiere():
    """Baut mit dem neuen Stand ein winziges Video aus erfundenem Material. Eigene Einstellungen und Gedächtnis bleiben unberührt."""
    with tempfile.TemporaryDirectory(prefix="monk_probe_") as t:
        o = Path(t) / "probe"
        o.mkdir()
        for n, f in (("rot", "red"), ("blau", "blue")):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={f}:s=320x180:r=25:d=6,noise=alls=12:allf=t",
                            "-c:v", "libx264", "-preset", "ultrafast", str(o / f"{n}.mp4")], check=True)
        u = {k: v for k, v in os.environ.items() if not k.startswith("MONK_")} | {"MONK_OHNE_BILDMODELL": "1"}
        u |= {k: str(Path(t) / "eigenes" / v) for k, v in (("MONK_EINSTELLUNGEN", "einstellungen.env"), ("MONK_GEDAECHTNIS", "gedaechtnis.json"), ("MONK_REGEL", "regel.json"))}
        r = subprocess.run([sys.executable, "-m", "monk.cli", "mach", str(o), "4 Sekunden", "--vorschau"], capture_output=True, text=True, env=u, cwd=t, timeout=600)
        return None if r.returncode == 0 else "Probevideo: " + " ".join((r.stderr or r.stdout).strip().splitlines()[-3:])


def _alles_gut():
    for schritt in (_richte_ein, _probiere):
        try:
            if fehler := schritt():
                return fehler
        except (OSError, subprocess.SubprocessError) as f:
            return f"{schritt.__name__[1:]}: {f}"
    return None


def _oberflaeche_neu():
    """Läuft die Handyseite als Dienst, braucht sie einen Neustart, um den neuen Stand zu nehmen"""
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "try-restart", "monk-app"], capture_output=True)


def aktualisieren(a):
    if a.automatisch:
        return automatisch(a.automatisch == "an")
    _merkzettel().parent.mkdir(parents=True, exist_ok=True)
    with open(_merkzettel().with_suffix(".sperre"), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise MonkFehler("Es läuft schon eine Aktualisierung.")
        try:
            return _aktualisiere(a.pruefen, a.von_selbst)
        except MonkFehler as x:
            _notiere(False, str(x), getattr(x, "stand", None) or (letzter() or {}).get("kaputt"))
            raise


def _aktualisiere(nur_pruefen, von_selbst=False):
    alt, neu, was, offen = neues()
    if alt == neu:
        print(f"monk {__version__} ist auf dem neuesten {'geprüften ' if offen else ''}Stand."
              + (f" Auf GitHub {'liegt 1 Neuerung' if offen == 1 else f'liegen {offen} Neuerungen'}, die Prüfung dafür ist noch nicht durch." if offen else ""))
        _notiere(True, "auf dem neuesten Stand")
        return 0
    print(f"Es gibt {len(was)} Neuerungen:" if len(was) != 1 else "Es gibt eine Neuerung:")
    print("\n".join(f"  {x}" for x in was[:15]) + (f"\n  und {len(was) - 15} mehr" if len(was) > 15 else ""))
    if nur_pruefen:
        print("Holen: monk aktualisieren")
        return 0
    if von_selbst and (letzter() or {}).get("kaputt") == neu:
        print("Diesen Stand habe ich schon ausprobiert, er läuft hier nicht. Ich warte auf den nächsten.")
        return 0
    _darf(alt, neu)
    if o := _beschaeftigt():
        raise MonkFehler(f"monk arbeitet gerade in {o}. Ich warte mit der Aktualisierung, bitte später noch einmal.")
    print("Hole den neuen Stand, richte ihn ein und probiere ihn aus. Das dauert ein paar Minuten ...", flush=True)
    _git("merge", "--ff-only", "--quiet", neu)
    if fehler := _alles_gut():
        _git("reset", "--keep", alt)
        zurueck = _richte_ein()
        x = MonkFehler(f"Der neue Stand läuft auf diesem Rechner nicht, ich bin wieder beim alten. Grund: {fehler}" + (f" Achtung, auch das Zurückgehen hakte: {zurueck}" if zurueck else ""))
        x.stand = neu
        raise x
    _oberflaeche_neu()
    _notiere(True, f"{len(was)} Neuerungen geholt")
    print("Fertig, der neue Stand ist eingerichtet und ausprobiert.")
    return 0


def _dateien(name=NAME):
    o = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"
    return o / f"{name}.service", o / f"{name}.timer"


def zitat(x):
    """Ein Wort in einer Befehlszeile von systemd"""
    if re.fullmatch(r"[\w./:@+-]+", str(x)):
        return str(x)
    return '"' + str(x).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def stelle_uhr(name, an, was, befehl, wann, cron, dazu=""):
    """Lässt einen monk-Befehl zu festen Zeiten laufen, über systemd, das auf Linux Mint und Ubuntu schon da ist. Verpasstes holt es nach."""
    dienst, uhr = _dateien(name)
    ruf = lambda *x: subprocess.run(["systemctl", "--user", *x], capture_output=True, text=True)
    monk = Path(sys.prefix) / "bin" / "monk"
    if not shutil.which("systemctl") or ruf("show-environment").returncode:
        raise MonkFehler("Auf diesem Rechner läuft systemd nicht für deinen Nutzer. Trag stattdessen mit „crontab -e“ diese Zeile ein:\n"
                         f"  {cron} {monk} {' '.join(shlex.quote(x) for x in befehl)}")
    if not an:
        ruf("disable", "--now", uhr.name)
        for f in (dienst, uhr):
            f.unlink(missing_ok=True)
        ruf("daemon-reload")
        return
    dienst.parent.mkdir(parents=True, exist_ok=True)
    dienst.write_text(f"[Unit]\nDescription={was}\n\n[Service]\nType=oneshot\nExecStart={' '.join(zitat(x) for x in (monk, *befehl))}\nNice=15\nIOSchedulingClass=idle\n", encoding="utf-8")
    uhr.write_text(f"[Unit]\nDescription={was}\n\n[Timer]\nOnCalendar={wann}\n{dazu}Persistent=true\n\n[Install]\nWantedBy=timers.target\n", encoding="utf-8")
    r = ruf("daemon-reload")
    r = r if r.returncode else ruf("enable", "--now", uhr.name)
    if r.returncode:
        raise MonkFehler(f"Das ließ sich nicht einschalten: {r.stderr.strip()}")


def automatisch(an):
    stelle_uhr(NAME, an, "autovideoMONK aktualisieren", ["aktualisieren", "--von-selbst"], "*-*-* 04:23:00", "23 4 * * *", "RandomizedDelaySec=30min\n")
    print("Ab jetzt schaut monk jeden Tag nach und aktualisiert sich selbst. Läuft ein neuer Stand nicht, geht es zum alten zurück.\nAusschalten: monk aktualisieren --automatisch aus"
          if an else "monk aktualisiert sich nicht mehr von selbst. Von Hand: monk aktualisieren")
    return 0


def melde_an(neu):
    x = neu("aktualisieren", aktualisieren, "Neuen Stand holen, einrichten und ausprobieren. Bei einem Fehler geht es zurück zum alten")
    x.add_argument("--pruefen", action="store_true", help="nur zeigen, was es Neues gibt")
    x.add_argument("--von-selbst", action="store_true", help=argparse.SUPPRESS)
    x.add_argument("--automatisch", choices=("an", "aus"), help="jeden Tag von selbst")
