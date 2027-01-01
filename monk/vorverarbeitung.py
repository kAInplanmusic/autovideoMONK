"""Leichte Vorverarbeitung: lossless Cuts und Hardware-Hinweise.

Alles optional und still, wenn die Voraussetzungen fehlen.
"""
import shutil
import subprocess
from pathlib import Path

from . import MonkFehler


def lossless_schneiden(eingabe: Path, ausgabe: Path, von: float, bis: float) -> bool:
    """Schneidet mit Stream-Copy, wenn möglich. Schnell und verlustfrei."""
    if not shutil.which("ffmpeg"):
        return False
    try:
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-y", "-ss", str(von), "-to", str(bis),
             "-i", str(eingabe), "-c", "copy", str(ausgabe)],
            capture_output=True, text=True, timeout=120
        )
        return r.returncode == 0 and ausgabe.exists() and ausgabe.stat().st_size > 1000
    except Exception:
        return False


def hardware_hinweis() -> str | None:
    """Kurzer Hinweis, wenn die Maschine knapp ist."""
    try:
        import psutil
        ram = psutil.virtual_memory().total / (1024**3)
        if ram < 8:
            return f"Nur etwa {ram:.1f} GB RAM erkannt. Schwerere Filter oder hohe Auflösungen können langsam werden."
    except Exception:
        pass
    # GPU-Check über ffmpeg
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=5)
        if "nvenc" in r.stdout or "qsv" in r.stdout or "videotoolbox" in r.stdout:
            return None  # Hardware-Encoding verfügbar
        return "Kein Hardware-Encoder erkannt. Software-Encoding ist langsamer, aber funktioniert überall."
    except Exception:
        return None
