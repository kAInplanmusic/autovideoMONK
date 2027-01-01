"""Optionales Auto-Editor-Backend für Silence- und Motion-Cuts.

Nur aktiv, wenn auto-editor im PATH liegt. Sonst wird der Aufruf still übersprungen.
Ideal für die „unsichtbare Verarbeitung“ langer Rohaufnahmen.
"""
import shutil
import subprocess
from pathlib import Path

from . import MonkFehler


def verfuegbar() -> bool:
    return shutil.which("auto-editor") is not None


def schneide(eingabe: Path, ausgabe: Path, modus: str = "audio", schwelle: str = "4%",
             rand: str = "0.4sec", motion: bool = False) -> bool:
    """Schneidet Stille (oder Motionlessness) heraus. Gibt True zurück, wenn erfolgreich.

    modus: "audio" oder "motion"
    schwelle: z.B. "4%" oder "-40dB"
    """
    if not verfuegbar():
        return False
    befehl = ["auto-editor", str(eingabe), "--output", str(ausgabe),
              "--margin", rand, "--edit", f"{modus}:{schwelle}"]
    if motion and modus == "audio":
        befehl = ["auto-editor", str(eingabe), "--output", str(ausgabe),
                  "--margin", rand, "--edit", "audio:threshold=4%", "--edit:2", "motion:threshold=0.02"]
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, timeout=600)
        return r.returncode == 0 and ausgabe.exists()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def vorschlag(eingabe: Path) -> str | None:
    """Kurzer Hinweis, wenn Auto-Editor verfügbar ist und das Video lang wirkt."""
    if not verfuegbar():
        return None
    try:
        info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                               "-of", "default=noprint_wrappers=1:nokey=1", str(eingabe)],
                              capture_output=True, text=True, timeout=10)
        dauer = float(info.stdout.strip() or 0)
        if dauer > 120:
            return "Langes Material erkannt. Auto-Editor kann Stille automatisch entfernen (optional)."
    except Exception:
        pass
    return None
