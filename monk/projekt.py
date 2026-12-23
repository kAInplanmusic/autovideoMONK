"""Projektordner: Quellen bleiben unberührt, alles Eigene liegt in <ordner>/autovideomonk/."""
import json
import os
import re
from pathlib import Path

from . import MonkFehler

VIDEO = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mts", ".m2ts", ".mpg", ".mpeg", ".3gp"}
MUSIK = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma", ".aif", ".aiff"}
BILD = {".jpg", ".jpeg", ".png", ".heic", ".webp"}
EIGEN = "autovideomonk"


class Projekt:
    def __init__(self, ordner):
        self.wurzel = Path(ordner).expanduser().resolve()
        if not self.wurzel.is_dir():
            raise MonkFehler(f"Ordner nicht gefunden: {self.wurzel}")
        self.eigen = self.wurzel / EIGEN
        self.cache = self.eigen / "cache"

    def pfad(self, *teile):
        p = self.eigen.joinpath(*teile)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def _dateien(self, endungen):
        gefunden = []
        for wurzel, ordner, dateien in os.walk(self.wurzel):
            ordner[:] = sorted(o for o in ordner if o != EIGEN and not o.startswith("."))
            gefunden += [Path(wurzel) / d for d in dateien
                         if Path(d).suffix.lower() in endungen and not d.startswith(".")]
        return sorted(gefunden, key=lambda p: [int(t) if t.isdigit() else t.lower()
                                               for t in re.split(r"(\d+)", str(p.relative_to(self.wurzel)))])

    def videos(self):
        return self._dateien(VIDEO)

    def musik(self):
        return self._dateien(MUSIK)

    def bilder(self):
        return self._dateien(BILD)

    def rel(self, p):
        return str(Path(p).relative_to(self.wurzel))

    # --- Plan-Versionen -------------------------------------------------
    def plaene(self):
        return sorted((self.eigen / "plaene").glob("plan_v*.json"))

    def plan_laden(self, version=None):
        alle = self.plaene()
        if not alle:
            raise MonkFehler("Es gibt noch keinen Schnittplan. Erst: monk mach <ordner> \"<auftrag>\"")
        p = alle[-1] if version is None else self.eigen / "plaene" / f"plan_v{version:03}.json"
        if not p.exists():
            raise MonkFehler(f"Plan v{version} gibt es nicht. Vorhanden: {', '.join(x.stem[-3:] for x in alle)}")
        return json.loads(p.read_text(encoding="utf-8"))

    def plan_speichern(self, plan):
        alle = self.plaene()
        plan["version"] = int(alle[-1].stem[-3:]) + 1 if alle else 1
        p = self.pfad("plaene", f"plan_v{plan['version']:03}.json")
        schreibe_json(p, plan)
        return p


def schreibe_json(pfad, daten):
    """Erst vollständig schreiben, dann umbenennen: ein Abbruch hinterlässt nie eine halbe Datei."""
    tmp = Path(str(pfad) + ".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(pfad)
