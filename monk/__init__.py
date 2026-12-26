"""autovideoMONK: Ordner + Musik + Satz = fertiges Video."""
import os
import sys

__version__ = "0.3.0"
if sys.platform == "win32":         # hier fehlen Dateisperren, ohne diesen Satz käme nur ein unverständlicher Absturz
    raise SystemExit("monk läuft nur unter Linux. Mac und Windows sind nicht vorgesehen.")


def _nur_eigene_pakete():
    """Agenten und Entwicklungsumgebungen geben über PYTHONPATH oft die Pakete eines anderen Python weiter. Dessen NumPy passt nicht zu unserem,
    und jeder Aufruf stürzt ab. Eigene Ordner ohne Paketsammlung bleiben. Muss laufen, bevor irgendein Paket geladen wird."""
    alle = os.environ.get("PYTHONPATH", "").split(os.pathsep)
    fremd = {os.path.abspath(x) for x in alle if x and {"site-packages", "dist-packages"} & set(os.path.abspath(x).split(os.sep))
             and not os.path.abspath(x).startswith(os.path.abspath(sys.prefix) + os.sep)}
    if fremd:
        sys.path[:] = [x for x in sys.path if os.path.abspath(x) not in fremd]
        os.environ["PYTHONPATH"] = os.pathsep.join(x for x in alle if x and os.path.abspath(x) not in fremd)       # gilt auch für alles, was monk startet


_nur_eigene_pakete()


class MonkFehler(Exception):
    """Fehler, den der Nutzer verstehen und beheben kann."""


GRUND = {28: "Der Datenträger ist voll.", 13: "Keine Schreibrechte in diesem Ordner.", 30: "Der Datenträger ist schreibgeschützt."}


def grund(fehler, sonst=None):
    """Ein Lese- oder Schreibfehler in einfachen Worten."""
    return GRUND.get(getattr(fehler, "errno", None), sonst or str(fehler))
