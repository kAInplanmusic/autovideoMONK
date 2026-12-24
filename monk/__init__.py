"""autovideoMONK: Ordner + Musik + Satz = fertiges Video."""
import sys

__version__ = "0.2.0"
if sys.platform == "win32":         # hier fehlen Dateisperren, ohne diesen Satz käme nur ein unverständlicher Absturz
    raise SystemExit("monk läuft nur unter Linux. Mac und Windows sind nicht vorgesehen.")


class MonkFehler(Exception):
    """Fehler, den der Nutzer verstehen und beheben kann."""


GRUND = {28: "Der Datenträger ist voll.", 13: "Keine Schreibrechte in diesem Ordner.", 30: "Der Datenträger ist schreibgeschützt."}


def grund(fehler, sonst=None):
    """Ein Lese- oder Schreibfehler in einfachen Worten."""
    return GRUND.get(getattr(fehler, "errno", None), sonst or str(fehler))
