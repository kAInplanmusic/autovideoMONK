"""autovideoMONK: Ordner + Musik + Satz = fertiges Video."""
__version__ = "0.2.0"


class MonkFehler(Exception):
    """Fehler, den der Nutzer verstehen und beheben kann."""


GRUND = {28: "Der Datenträger ist voll.", 13: "Keine Schreibrechte in diesem Ordner.", 30: "Der Datenträger ist schreibgeschützt."}


def grund(fehler, sonst=None):
    """Ein Lese- oder Schreibfehler in einfachen Worten."""
    return GRUND.get(getattr(fehler, "errno", None), sonst or str(fehler))
