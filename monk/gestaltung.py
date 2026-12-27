"""Feste Werte für alles, was man sieht: Titel, Abspann, Kontaktbogen, Schrift, Statuswörter.

Maße beziehen sich auf eine kurze Bildseite von 1080 und werden mitskaliert.
"""
import functools
import os
from pathlib import Path

from PIL import ImageFont

# Schriftgröße als Anteil der kurzen Bildseite: Minimum, klein, mittel, groß, sehr groß
STUFEN = (.060, .080, .100, .130, .150)
KURZ, MITTEL = 11, 40               # bis so viele Zeichen groß bzw. mittel
ZEILEN = 3
ZEILENHOEHE = 1.18
RANDBREITE, RANDDECKUNG, SCHATTEN = .06, 217, .05      # 217 = 85 %
LESEN_JE_S, STAND_MIN, STAND_MAX = 15, 2.0, 6.0
BLENDE_EIN, BLENDE_EIN_HOCH, BLENDE_AUS = .35, .08, .45
KAPITEL_MIN = 1.2                           # so lange muss der Name eines Kapitels mindestens stehen, sonst bleibt er weg
NAME_GROSS, NAME_KLEIN = .050, .034         # Name und Aufgabe unten links, Anteil der kurzen Bildseite
NAME_UEBER_UNTERTITEL = .17                 # so viel höher, wenn darunter Untertitel laufen
# freie Ränder (oben, unten, links, rechts) als Anteil: hochkant wegen der Knöpfe von Reels und TikTok
FREI_HOCH = (270 / 1920, 672 / 1920, 120 / 1080, 180 / 1080)
FREI_SONST = (.05, .05, .05, .05)
LOGO_BREITE, LOGO_HOEHE = .20, .11          # höchstens so groß, als Anteil der kurzen Bildseite

# Titelform: Stufe gegenüber "klar", Großbuchstaben, Sperrung (Anteil der Größe), Farbe, liegt unter dem Look
FORMEN = {
    "klar": dict(stufe=0, gross=False, sperrung=0, farbe=(255, 255, 255), unter=False),
    "kino": dict(stufe=-1, gross=True, sperrung=.12, farbe=(255, 255, 255), unter=False),
    "laut": dict(stufe=1, gross=False, sperrung=0, farbe=(255, 255, 255), unter=False),
    "alt": dict(stufe=0, gross=False, sperrung=0, farbe=(242, 233, 208), unter=True),
}
FORM_JE_STIL = {
    **dict.fromkeys(("cinematic", "action", "noir", "horror", "kinofilm_tag", "kinofilm_kunstlicht"), "kino"),
    **dict.fromkeys(("werbung", "musikvideo", "sport", "event"), "laut"),
    **dict.fromkeys(("vhs", "super8", "vintage", "foundfootage", "digicam", "camcorder", "film16mm", "sofortbild"), "alt"),
}

# Kontaktbogen
ZELLE = {"quer": (320, 180), "hochkant": (180, 320), "quadrat": (240, 240), "4:5": (240, 300), "4:3": (320, 240), "21:9": (320, 138)}
SPALTEN = {"quer": 3, "hochkant": 5, "quadrat": 4, "4:5": 4, "4:3": 3, "21:9": 3}
BOGEN_NUMMER, BOGEN_TEXT = 40, 22
BOGEN_GRUND, BOGEN_SCHRIFT = "#17191d", "#ffffff"

# Statuswörter, immer am Zeilenanfang
OK, HINWEIS, FEHLER, FEHLT = "ok", "Hinweis", "Fehler", "fehlt"

# Vorhandene Schriften, der Reihe nach. Es wird keine Datei mitgeliefert.
SCHRIFTEN = ("Inter-Bold.otf", "Inter-Bold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf", "NotoSansCJK-Bold.ttc")
SCHRIFTORTE = ("~/.local/share/fonts", "~/.fonts", "/usr/local/share/fonts", "/usr/share/fonts")


def freiraum(b, h):
    """Freie Ränder für Schrift. Knöpfe liegen nur bei ganz hohen Videos (Reels, TikTok) im Bild, bei 4:5 stehen sie darunter."""
    return FREI_HOCH if h > b * 1.5 else FREI_SONST


def balken(plan, h):
    """Höhe eines schwarzen Kinobalkens bei Bildhöhe h. 0, wenn das Bild schon breit genug ist oder fast nur Schwarz bliebe."""
    will, (b, hoch) = plan["auftrag"].get("balken"), plan["groesse"]
    return round(h * (1 - b / hoch / will) / 2) if will and 1.5 < b / hoch < will * .95 else 0


@functools.lru_cache(maxsize=None)
def _gefunden(eigene):
    """Alle gefundenen Schriftdateien in der Reihenfolge der Vorliebe, die eigene zuerst"""
    da = {}
    for ort in SCHRIFTORTE:
        for wurzel, _, dateien in os.walk(Path(ort).expanduser()):
            for d in dateien:
                if d in SCHRIFTEN:
                    da.setdefault(d, str(Path(wurzel) / d))
    return ([eigene] if eigene and Path(eigene).is_file() else []) + [da[n] for n in SCHRIFTEN if n in da]


def schriften(datei=None):
    """datei: Schrift dieses Projekts. Sonst gilt MONK_SCHRIFT, dann die Liste oben."""
    return _gefunden(str(datei) if datei else os.environ.get("MONK_SCHRIFT"))


@functools.lru_cache(maxsize=256)
def schrift(groesse, datei=None):
    """Datei None: Notbehelf, die in Pillow eingebaute Schrift."""
    datei = datei or next(iter(schriften()), None)
    return ImageFont.truetype(datei, groesse) if datei else ImageFont.load_default(size=groesse)
