"""Lokale, atomare JSON-Ablage. Standard: ~/.local/share/wirkungslabor.

Konfigurierbar über WIRKUNGSLABOR_HOME oder --root. Schreiben ist atomar:
erst vollständig schreiben, dann umbenennen. Ein Abbruch hinterlässt nie eine
halbe Datei. Das Audit-Protokoll ist append-only (JSON-Zeilen).
"""
import contextlib
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .model import Experiment, Sitzung

STANDARD = Path.home() / ".local" / "share" / "wirkungslabor"


def root_aus_env(root=None):
    if root:
        return Path(root).expanduser().resolve()
    umgebung = os.environ.get("WIRKUNGSLABOR_HOME", "").strip()
    if umgebung:
        return Path(umgebung).expanduser().resolve()
    return STANDARD


def _verzeichnis_fsync(pfad):
    with contextlib.suppress(OSError):
        with open(pfad, "rb") as f:
            os.fsync(f.fileno())


def schreibe_json_atomar(pfad, daten):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.parent / f".{pfad.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(pfad)
        _verzeichnis_fsync(pfad.parent)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)


def lies_json(pfad, was="Datei"):
    pfad = Path(pfad)
    try:
        d = json.loads(pfad.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"{was} fehlt: {pfad}")
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError(f"{was} ist beschädigt oder kein gültiges JSON: {pfad} ({e})")
    if not isinstance(d, dict):
        raise ValueError(f"{was} hat das falsche Format: {pfad}")
    return d


def _experiment_pfad(root, experiment_id):
    return Path(root) / "experimente" / f"{experiment_id}.json"


def _sitzung_pfad(root, sitzungs_id):
    return Path(root) / "sitzungen" / f"{sitzungs_id}.json"


def experiment_speichern(root, experiment):
    root = root_aus_env(root)
    schreibe_json_atomar(_experiment_pfad(root, experiment.id), experiment.to_dict())
    return _experiment_pfad(root, experiment.id)


def experiment_laden(root, experiment_id):
    root = root_aus_env(root)
    return Experiment.from_dict(lies_json(_experiment_pfad(root, experiment_id), "Experiment"))


def experimente_liste(root):
    root = root_aus_env(root)
    ordner = root / "experimente"
    if not ordner.is_dir():
        return []
    aus = []
    for p in sorted(ordner.glob("*.json")):
        try:
            aus.append(Experiment.from_dict(lies_json(p, "Experiment")))
        except ValueError:
            continue
    return sorted(aus, key=lambda x: x.id)


def sitzung_speichern(root, sitzung):
    root = root_aus_env(root)
    schreibe_json_atomar(_sitzung_pfad(root, sitzung.id), sitzung.to_dict())
    return _sitzung_pfad(root, sitzung.id)


def sitzung_laden(root, sitzungs_id):
    root = root_aus_env(root)
    return Sitzung.from_dict(lies_json(_sitzung_pfad(root, sitzungs_id), "Sitzung"))


def sitzungen_fuer_experiment(root, experiment_id):
    root = root_aus_env(root)
    ordner = root / "sitzungen"
    if not ordner.is_dir():
        return []
    aus = []
    for p in sorted(ordner.glob("*.json")):
        try:
            s = Sitzung.from_dict(lies_json(p, "Sitzung"))
        except ValueError:
            continue
        if s.experiment_id == experiment_id:
            aus.append(s)
    return sorted(aus, key=lambda x: x.id)


def sitzungen_liste(root):
    root = root_aus_env(root)
    ordner = root / "sitzungen"
    if not ordner.is_dir():
        return []
    aus = []
    for p in sorted(ordner.glob("*.json")):
        try:
            aus.append(Sitzung.from_dict(lies_json(p, "Sitzung")))
        except ValueError:
            continue
    return sorted(aus, key=lambda x: (x.experiment_id, x.id))


def audit(root, eintrag):
    root = root_aus_env(root)
    root.mkdir(parents=True, exist_ok=True)
    zeile = {"zeit": datetime.now(timezone.utc).isoformat(), "code": __version__, **eintrag}
    pfad = root / "audit.log"
    with open(pfad, "a", encoding="utf-8") as f:
        f.write(json.dumps(zeile, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    _verzeichnis_fsync(root)
    return zeile


def audit_lesen(root):
    root = root_aus_env(root)
    pfad = root / "audit.log"
    if not pfad.exists():
        return []
    aus = []
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        zeile = zeile.strip()
        if not zeile:
            continue
        try:
            aus.append(json.loads(zeile))
        except ValueError:
            continue
    return aus


def bericht_speichern(root, experiment_id, markdown):
    root = root_aus_env(root)
    ordner = root / "berichte"
    ordner.mkdir(parents=True, exist_ok=True)
    stempel = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    pfad = ordner / f"{experiment_id}_{stempel}.md"
    pfad.write_text(markdown, encoding="utf-8")
    _verzeichnis_fsync(ordner)
    return pfad
