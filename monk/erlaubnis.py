"""Darf etwas aus diesem Projekt den Rechner verlassen? Das sagt der Mensch selbst, am Handy oder im Terminal, und monk führt Buch.

Ein Agent kann die Erlaubnis über seinen Werkzeugkasten nur nutzen, nicht geben. Hat er ein eigenes Terminal, kommt er auch daran vorbei:
Das schützt vor Versehen, nicht vor Absicht.
"""
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

from . import MonkFehler
from .projekt import dateisperre, einstellungsdatei, schreibe_json


def _datei():
    return einstellungsdatei().with_name("erlaubnis.json")


def _alle():
    try:
        d = json.loads(_datei().read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if isinstance(v, str)} if isinstance(d, dict) else {}
    except (OSError, ValueError):       # im Zweifel nein
        return {}


def _name(ordner):
    return str(Path(ordner).expanduser().resolve())


def erlaubt(ordner):
    return _name(ordner) in _alle()


def setze(ordner, an):
    _datei().parent.mkdir(parents=True, exist_ok=True)
    with dateisperre(_datei()):
        d = _alle()
        d.pop(_name(ordner), None)
        schreibe_json(_datei(), {**d, _name(ordner): time.strftime("%Y-%m-%d %H:%M")} if an else d)


def ziehe_um(alt, neu):
    """Das Projekt heißt jetzt anders, die Erlaubnis gilt weiter. neu=None: Es ist gelöscht, ein neues mit demselben Namen fängt ohne an."""
    if erlaubt(alt):
        setze(alt, False)
        if neu:
            setze(neu, True)


def brauche(ordner, was, mensch=True):
    """Tippt ein Mensch den Befehl selbst ins Terminal, ist das die Erlaubnis. Sonst muss er sie vorher gegeben haben. mensch=False: Hier fragt sicher ein Agent."""
    if not erlaubt(ordner) and not (mensch and sys.stdin.isatty()):
        raise MonkFehler(f"Dabei verlassen {was} den Rechner, und das ist für dieses Projekt nicht erlaubt. Das kann nur der Mensch selbst: "
                         f"am Handy unter Material, „Bilder und Ton an die KI“, oder im eigenen Terminal mit: monk erlaube \"{_name(ordner)}\"")


def _rechner(adresse):
    """Nur Name und Anschluss: In der Adresse selbst können Zugangsdaten stehen"""
    try:
        t = urllib.parse.urlsplit(adresse.strip())
        return f" ({t.hostname}{f':{t.port}' if t.port else ''})" if t.hostname else ""
    except ValueError:
        return ""


def geht_hinaus(ordner, was):
    """Ins Tagebuch, bevor es losgeht. So steht es auch da, wenn die Verbindung mittendrin abbricht."""
    from . import router, tagebuch
    wohin = ", sonst ".join(n + _rechner(os.environ["MONK_LLM_URL"]) if k == "router" else n for k, n in router.quellen())
    tagebuch.halte_fest("ausgang", _name(ordner), None, f"{was} an {wohin or 'den KI-Server'}")


def erlaube(a):
    if not a.ordner:
        print("\n".join(f"{o}  seit {w}" for o, w in sorted(_alle().items())) or "Kein Projekt darf Bilder oder Ton hinausgeben.")
        print("Was hinausging: monk erinnere Hinausgegangen")
        return 0
    if not Path(a.ordner).expanduser().is_dir():
        raise MonkFehler(f"Den Ordner {a.ordner} gibt es nicht.")
    if a.weg:
        setze(a.ordner, False)
        print("Ab jetzt verlässt von selbst nichts mehr aus diesem Projekt den Rechner.")
        return 0
    if not sys.stdin.isatty():
        raise MonkFehler("Das muss ein Mensch selbst im Terminal bestätigen.")
    print(f"Agenten wie Hermes dürfen dann Standbilder und Ton aus {_name(a.ordner)} an deine KI-Quellen schicken, wenn ein Befehl das braucht.")
    if input("Erlauben? [ja/nein] ").strip().lower() not in ("ja", "j"):
        print("Es bleibt, wie es war.")
        return 0
    setze(a.ordner, True)
    print(f"Erlaubt. Zurücknehmen: monk erlaube \"{a.ordner}\" --weg")
    return 0


def melde_an(neu):
    x = neu("erlaube", erlaube, "Erlauben, dass Standbilder und Ton eines Projekts an die KI-Quellen gehen. Ohne Ordner: zeigen, was erlaubt ist")
    x.add_argument("ordner", nargs="?")
    x.add_argument("--weg", action="store_true", help="Erlaubnis zurücknehmen")
