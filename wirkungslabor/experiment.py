"""Reproduzierbare Zuordnung: Between-Subject und Within-Subject mit Seed und Audit.

Gleicher Seed und gleiche Sitzungs-ID geben immer dieselbe Zuordnung. Das
Verfahren ist dokumentiert und wird ins Audit-Protokoll geschrieben. Es gibt
keine Kausal- oder Validitätsaussage — nur eine nachvollziehbare Zuordnung.
"""
import hashlib
from datetime import datetime, timezone

from . import __version__
from .model import pruefe_id, pruefe_seed


def _hash(seed, *teile):
    roh = ":".join([str(seed), *[str(t) for t in teile]])
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()


def zuordnung_between(varianten_ids, sitzungs_id, seed):
    if not varianten_ids:
        raise ValueError("Es gibt keine Varianten.")
    pruefe_id(sitzungs_id, "Sitzungs-ID")
    pruefe_seed(seed)
    h = int(_hash(seed, sitzungs_id)[:16], 16)
    return varianten_ids[h % len(varianten_ids)]


def zuordnung_within(varianten_ids, sitzungs_id, seed):
    if not varianten_ids:
        raise ValueError("Es gibt keine Varianten.")
    pruefe_id(sitzungs_id, "Sitzungs-ID")
    pruefe_seed(seed)
    return sorted(varianten_ids, key=lambda v: _hash(seed, sitzungs_id, v))


def zuordnung(experiment, sitzungs_id, seed=None):
    pruefe_id(sitzungs_id, "Sitzungs-ID")
    seed = experiment.seed if seed is None else pruefe_seed(seed)
    ids = [v.id for v in experiment.varianten]
    if not ids:
        raise ValueError("Experiment ohne Varianten. Erst: monk-wirkung variant add …")
    if experiment.design == "between":
        variante_id = zuordnung_between(ids, sitzungs_id, seed)
        return {"design": "between", "seed": seed, "sitzung": sitzungs_id, "variante_id": variante_id, "verfahren": "sha256(seed:sitzung) % n"}
    if experiment.design == "within":
        reihenfolge = zuordnung_within(ids, sitzungs_id, seed)
        return {"design": "within", "seed": seed, "sitzung": sitzungs_id, "reihenfolge": reihenfolge, "variante_id": reihenfolge[0], "verfahren": "sortiert nach sha256(seed:sitzung:variante)"}
    raise ValueError(f"Unbekanntes Design: {experiment.design!r}")


def audit_eintrag(experiment, sitzungs_id, zuordnung_dict):
    return {"art": "zuordnung", "experiment": experiment.id, "sitzung": sitzungs_id, "design": experiment.design, "seed": zuordnung_dict["seed"],
            "variante_id": zuordnung_dict.get("variante_id"), "reihenfolge": zuordnung_dict.get("reihenfolge"), "verfahren": zuordnung_dict.get("verfahren"),
            "code": __version__, "zeit": datetime.now(timezone.utc).isoformat()}
