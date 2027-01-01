"""Read-only-Adapter für vorhandene monk-Schnittpläne und Prüfberichte.

Liest nur. Schreibt nie in monk-Dateien. Rechnet Artefaktmerkmale aus dem Plan
(Schnittdichte, Shot-Längen, Übergänge, Effekte, Format) und übernimmt
Handwerks-Hinweise aus dem Prüfbericht. Ob ein Video berührt, lässt sich
daraus nicht zählen — das bleibt Aufgabe der Sitzungen.
"""
import json
from collections import Counter
from pathlib import Path

from .model import Variante


def _lies(pfad, was):
    pfad = Path(pfad).expanduser()
    try:
        d = json.loads(pfad.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"{was} fehlt: {pfad}")
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError(f"{was} ist beschädigt oder kein gültiges JSON: {pfad} ({e})")
    if not isinstance(d, dict):
        raise ValueError(f"{was} hat das falsche Format: {pfad}")
    return d


class MonkPlanAdapter:
    """Liest einen Schnittplan und optional seinen Prüfbericht, ohne etwas zu ändern."""

    @staticmethod
    def lese_plan(pfad):
        plan = _lies(pfad, "Schnittplan")
        if not isinstance(plan.get("plaetze"), list) or not plan["plaetze"]:
            raise ValueError(f"Schnittplan ohne Szenen: {pfad}")
        if not isinstance(plan.get("fps"), (int, float)) or not plan["fps"]:
            raise ValueError(f"Schnittplan ohne Bildrate: {pfad}")
        return plan

    @staticmethod
    def lese_bericht(pfad):
        bericht = _lies(pfad, "Prüfbericht")
        if not isinstance(bericht.get("punkte"), list):
            raise ValueError(f"Prüfbericht ohne Punkte: {pfad}")
        return bericht

    @staticmethod
    def artefakt_merkmale(plan):
        plaetze = plan["plaetze"]
        fps = float(plan["fps"])
        bilder = int(plan.get("bilder") or sum(int(s.get("bis", 0)) - int(s.get("von", 0)) for s in plaetze))
        dauer_s = bilder / fps if fps else 0.0
        laengen = [(int(s.get("bis", 0)) - int(s.get("von", 0))) / fps for s in plaetze if fps]
        uebergaenge = Counter(str(s.get("uebergang") or "schnitt") for s in plaetze)
        effekte = Counter(str(s.get("effekt")) for s in plaetze if s.get("effekt"))
                dauer = sum((p.get("bis", 0) - p.get("von", 0)) for p in plaetze) / fps if plaetze else 0
        spm = round(len(plaetze) / (dauer / 60), 1) if dauer > 5 else None
        return {
            "dauer_s": round(dauer_s, 3),
            "szenen": len(plaetze),
            "szenen_pro_minute": spm,
            "schnittdichte": round(len(plaetze) / dauer_s, 4) if dauer_s else 0.0,
            "mittlere_laenge_s": round(sum(laengen) / len(laengen), 3) if laengen else 0.0,
            "min_laenge_s": round(min(laengen), 3) if laengen else 0.0,
            "max_laenge_s": round(max(laengen), 3) if laengen else 0.0,
            "uebergaenge": dict(sorted(uebergaenge.items())),
            "effekte": dict(sorted(effekte.items())),
            "format": plan.get("format"),
            "fps": plan.get("fps"),
            "groesse": plan.get("groesse"),
            "musik_datei": (plan.get("musik") or {}).get("datei"),
            "auftrag_tempo": (plan.get("auftrag") or {}).get("tempo"),
            "version": plan.get("version"),
        }

    @staticmethod
    def messwerte(plan, bericht=None):
        artefakt = MonkPlanAdapter.artefakt_merkmale(plan)
        maengel, hinweise, bestanden = [], [], None
        if bericht is not None:
            maengel = [str(p.get("was")) for p in bericht.get("punkte", []) if not p.get("ok")]
            hinweise = [str(x) for x in bericht.get("hinweise", [])]
            bestanden = bericht.get("bestanden")
        return {"szenen": artefakt["szenen"], "laenge": artefakt["mittlere_laenge_s"], "dauer_s": artefakt["dauer_s"],
                "schnittdichte": artefakt["schnittdichte"], "maengel": maengel, "hinweise": hinweise, "bestanden": bestanden, "artefakt": artefakt}

    @staticmethod
    def variante_aus_plan(variante_id, name, plan_pfad, bericht_pfad=None, beschreibung=""):
        plan = MonkPlanAdapter.lese_plan(plan_pfad)
        artefakt = MonkPlanAdapter.artefakt_merkmale(plan)
        if bericht_pfad:
            messwerte = MonkPlanAdapter.messwerte(plan, MonkPlanAdapter.lese_bericht(bericht_pfad))
            artefakt["pruefbericht"] = {"bestanden": messwerte["bestanden"], "maengel": messwerte["maengel"], "hinweise": messwerte["hinweise"]}
        return Variante(id=variante_id, name=name, beschreibung=beschreibung, plan_pfad=str(plan_pfad), bericht_pfad=str(bericht_pfad) if bericht_pfad else None,
                        artefakt=artefakt)
