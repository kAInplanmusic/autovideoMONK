"""Was über eine Datei schon bekannt ist: Fingerabdruck und Eckdaten. Beides liegt im Projekt, damit nicht jeder Befehl alle Dateien neu vermisst."""
import hashlib
import json
import os

from . import ff
from .projekt import schreibe_json

STUECK = 65536
STAND = 1           # erhöhen, wenn ff.sonde() andere Angaben liefert
_abdruecke = {}


def _stat(pfad):
    s = os.stat(pfad)
    return str(pfad), s.st_size, s.st_mtime_ns, s.st_ino


def frueher(pfad):
    """So hat monk Dateien früher unterschieden: Name, Größe, Zeit. FAT zählt in 2 Sekunden.
    Bleibt Teil des Abdrucks, nur die Suche nach alten Zwischenspeichern fällt mit Version 0.5.0 weg."""
    s = os.stat(pfad)
    return f"{os.path.basename(pfad)}|{s.st_size}|{s.st_mtime_ns // 2_000_000_000}"


def abdruck(pfad):
    """Dazu ein Stück vom Anfang und vom Ende: Zwei Karten können je ein C0001 mit gleicher Größe und Zeit haben. Ohne Ordner,
    denn die Platte darf woanders eingehängt oder der Ordner umbenannt werden."""
    k = _stat(pfad)
    if k not in _abdruecke:
        h = hashlib.sha1(frueher(pfad).encode())
        with open(pfad, "rb") as f:
            h.update(f.read(STUECK))
            f.seek(max(0, k[1] - STUECK))
            h.update(f.read(STUECK))
        if len(_abdruecke) > 20000:
            _abdruecke.clear()
        _abdruecke[k] = h.hexdigest()
    return _abdruecke[k]


def doppelte(dateien):
    """Frühere Kennungen, die auf mehrere Dateien passen. Was unter ihnen gemerkt ist, gehört nur zu einer davon, und niemand weiß zu welcher."""
    from collections import Counter
    n = Counter()
    for p in dateien:
        try:
            n[frueher(p)] += 1
        except OSError:
            continue
    return {k for k, x in n.items() if x > 1}


def _ablage(projekt):
    return projekt.eigen / "cache" / "eckdaten.json"


def _lies(projekt):
    try:
        d = json.loads(_ablage(projekt).read_text(encoding="utf-8"))
        return d["dateien"] if d["stand"] == [STAND, ff.fassung()] and isinstance(d["dateien"], dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def lade(projekt, dateien):
    """Gemerktes übernehmen, soweit die Dateien noch dieselben sind"""
    for name, x in (_lies(projekt) if any(_stat_oder_nichts(p) not in ff._gemessen for p in dateien) else {}).items():
        try:
            pfad = projekt.wurzel / name
            k = _stat(pfad)
            # Auf Speicherkarten ist die Dateinummer nach jedem Einstecken eine andere. Dann entscheidet der Inhalt.
            if list(k[1:3]) == x["datei"][:2] and (k[3] == x["datei"][2] or abdruck(pfad) == x["abdruck"]):
                e = x["eckdaten"]
                if "pixel" in e:
                    e["pixel"] = tuple(e["pixel"])
                ff._gemessen.setdefault(k, e)
                _abdruecke.setdefault(k, x["abdruck"])
        except (OSError, KeyError, TypeError, IndexError):
            continue


def _stat_oder_nichts(pfad):
    try:
        return _stat(pfad)
    except OSError:
        return None


def sichere(projekt, dateien):
    """Alles merken, was in diesem Lauf vermessen wurde. Klappt das Schreiben nicht, wird eben neu gemessen."""
    neu = {}
    for p in dateien:
        k = _stat_oder_nichts(p)
        if k in ff._gemessen:
            try:
                neu[projekt.rel(p)] = {"datei": list(k[1:]), "abdruck": abdruck(p), "eckdaten": ff._gemessen[k]}
            except (OSError, ValueError):
                continue
    alt = _lies(projekt)
    if alt.keys() != neu.keys() or any(alt[n].get("datei") != x["datei"] for n, x in neu.items()):
        try:
            schreibe_json(projekt.pfad("cache", "eckdaten.json"), {"stand": [STAND, ff.fassung()], "dateien": neu})
        except OSError:
            pass
