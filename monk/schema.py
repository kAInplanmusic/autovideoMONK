"""Was im Auftrag und im Schnittplan steht. Beide sind einfache Wörterbücher (JSON), hier sind ihre Felder beschrieben.

Zeiten in Sekunden stehen in Feldern mit _s, alles andere auf der Zeitleiste zählt Bilder (Plan.fps je Sekunde).
Wer ein Feld dazutut, beschreibt es hier: Die Tests lesen jeden Plan mit abweichung() und scheitern an Unbekanntem.
"""
from typing import TypedDict

Filter = list          # [Name, Stärke 0 bis 1], Namen siehe effekte.FILTER


class Merkmal(TypedDict):
    """Auswahl nach Zeit, Ort, Farbe oder Eigenschaft, siehe bibliothek.deute"""
    art: str            # zeit, tageszeit, ort, farbe, eigenschaft
    wert: str           # "Stuttgart", "wochentag:samstag", "2026-12-01..2026-12-24", "mit ton"


class Wunsch(TypedDict, total=False):
    """Ein Bildwunsch im Auftrag"""
    wo: str             # anfang, mitte, ende, ueberall, hoehepunkt, zeit
    zeit: list[float]   # nur bei wo = zeit: [von, bis] in Sekunden, siehe drehbuch.py
    suche: str          # "Drehbank"
    effekt: str
    neben: str          # zweites Motiv im selben Bild
    art: str | None     # "neben", "ueber", siehe zusammen.felder
    geprueft: bool      # nur im Gespräch: liegt sicher im Material


class Kapitel(TypedDict, total=False):
    """Ein Kapitel im Auftrag, siehe kapitel.py. Welche Szene dazugehört, steht an der Szene."""
    titel: str
    szenen: list[Wunsch]    # Bilder nur für dieses Kapitel, ohne "wo"
    dauer_s: float          # gewünschte Länge
    tempo: float            # Faktor fürs Schnitttempo nur hier
    filter: list[Filter]    # Farben nur hier
    anteil: float           # so viel vom Video ist es geworden, 0 bis 1. Ohne dauer_s gilt das bei der nächsten Fassung
    ab_s: float             # fester Beginn, bei einem Drehbuch


class _Immer(TypedDict):
    dauer_s: float | None
    format: str | None              # "16:9", siehe formate.MASSE. None: passend zum Material
    fps: int | None                 # None: passend zum Material
    aufloesung: int | None          # 1080 oder 2160
    ausgabe: str | None             # Qualität des fertigen Videos, siehe auftrag.AUSGABE
    szenen: list[Wunsch]
    kapitel: list[Kapitel]          # Aufbau längerer Videos, leer: keiner
    kapiteltitel: bool              # Name des Kapitels an seinem Beginn ins Bild
    meiden: list[str]               # Motive, die nicht vorkommen sollen
    nur: list[Merkmal]
    ohne: list[Merkmal]
    kamera_nur: list[str]           # nur diese Kamerabewegungen, siehe kamera.NAMEN
    kamera_ohne: list[str]
    gruen: str | None               # was statt grüner Wände zu sehen ist: Suchtext, Datei oder Farbe
    blau: str | None                # dasselbe für blaue Wände
    vorbild: dict | None            # {"name", "kanal", "satt"}: gemessene Farben, siehe farbe.py
    geraeusche: list[str] | None    # [Klang, "jeder", "manche" oder "hoehepunkt"]: Geräusche auf den Schnitten, siehe klang.py
    geraeusche_db: float
    untertitel_art: str | None      # "wort": das gerade gesprochene Wort ist farbig
    musik_passend: bool             # Lied so kürzen, dass es mit seinem echten Ende aufhört
    fotos: bool                     # auch Fotos als kurze Clips
    takes: bool                     # gleiche Aufnahmen dürfen nebeneinander
    chronologisch: bool
    wackeln_ok: bool
    tempo: float                    # 0.3 sehr ruhig, 1 normal, 2.5 sehr schnell
    tempo_anfang: float             # Faktor nur für diesen Teil
    tempo_ende: float
    bogen: str | None               # Spannungsbogen: "steigend", "mitte", "wellen", "ausklingend", siehe plan.bogen
    verbessern: bool                # Rauschen und Schärfe je Szene nach Messung, siehe farbe.verbesserung
    titel: str | None
    abspann: str | None
    titel_groesse: float            # 1 ist die Größe, die monk wählt. Gilt auch für den Abspann
    titel_lage: str                 # oben, mitte, unten. Der Abspann steht immer in der Mitte
    schrift: str | None             # Schriftdatei im Projektordner
    logo: str | None                # Bilddatei im Projektordner
    logo_ecke: str                  # "oben rechts"
    stellen: list[list]             # ["anfang" oder "ende", Filter, Stärke]: nur für diese Szene. Nach dem ersten Bau leer, dann steht es bei der Szene
    stil: str | None                # effekte.STIL
    regie: str | None               # effekte.REGIE
    filter: list[Filter]
    farbangleich: bool
    balken: float | None            # Seitenverhältnis der schwarzen Balken, 2.39
    uebergang: str                  # effekte.UEBERGANG oder "schnitt"
    effekte: list[dict]             # {"wo", "name"}: Szeneneffekte ohne Bildwunsch
    schnittart: str | None          # match, smash, jump, parallel, bewegung
    tonschnitt: str | None          # J- und L-Cut
    ein_take: bool
    hook: bool                      # das stärkste Bild zuerst
    stille: bool                    # kurze Stille vor dem Höhepunkt
    wirkung: list[str]              # "effekte", "schnitte", "wow", "wow_ende": mehr davon, siehe wirkung.py. Zweimal heißt doppelt so viel
    musik: str | None               # Dateiname, mehrere mit " + ", oder "alle"
    ohne_musik: bool
    originalton: bool
    stimme_klar: bool
    stimme_sanft: bool              # Schärfe herausnehmen, gilt auch für die Sprecherdatei
    ton_rein: bool                  # Rauschen im Originalton mindern
    stabil: bool                    # alle Szenen beruhigen
    untertitel: bool
    sprecher: str | None            # Datei mit gesprochenem Text
    musik_db: float
    originalton_db: float
    teilpegel: dict[str, float]     # "musik_db@ende": -6, nur für den Anfang oder das Ende
    fest: list[str]                 # ausdrücklich gewünscht, auch wenn es der Standard ist
    unklar: list[str]               # Worte, die nicht umgesetzt sind
    schon: list[str]                # Hinweise auf das, was monk ohnehin tut


class Auftrag(_Immer, total=False):
    """Was der Nutzer will. Die Vorgaben stehen in auftrag.LEER, die folgenden Felder kommen erst beim Bauen dazu"""
    musik_ab: float | None          # fester Einstieg in die Musik in Sekunden
    lut: str                        # Datei mit Farbtabelle im Projektordner
    bauart: str                     # "rede" (rede.py), "kameras" (kameras.py) oder "drehbuch" (drehbuch.py): Ton oder Text bestimmt den Schnitt, monk baut ihn nicht nach Musik um
    wort: str                       # Zusammenschnitt nach einem gesprochenen Wort, siehe rede.fundstellen
    drehbuch: list[list]            # [von_s, bis_s, Satz]: was wann gesprochen wird
    wortlaut: list[dict]            # berichtigte Untertitel, der Reihe nach, siehe wortlaut.py


class Platz(TypedDict, total=False):
    """Eine Szene auf der Zeitleiste"""
    nr: int
    von: int                        # erstes Bild
    bis: int                        # erstes Bild danach, gleich "von" der nächsten Szene
    stufe: str                      # Musik an dieser Stelle: ruhig, mittel, laut
    kapitel: int                    # Nummer des Kapitels ab 1, fehlt ohne Kapitel
    quelle: str                     # Datei, vom Projektordner aus
    ab_s: float                     # Beginn in der Datei
    suche: str | None               # der Wunsch dahinter
    teil: str                       # Name des Teils, zu dem die Szene im Ablauf gehört, siehe regisseur.py
    rolle: str                      # Aufgabe im Ablauf, siehe regisseur.ROLLE
    grund: str                      # warum diese Stelle, für Menschen
    warum: dict | None              # {"fuer": [Stichwort], "gegen": [Stichwort], "dahinter": {"quelle", "ab_s", "knapp"}}, in Worten: warum.py
    uebergang: str                  # Übergang in diese Szene hinein
    effekt: str | None              # effekte.SZENENEFFEKT
    filter: list[Filter]            # nur für diese Szene, dazu kommen die des Auftrags
    originalton: bool
    ausschnitt: float               # Lage des Bildausschnitts, 0 links oder oben, .5 Mitte, 1 rechts oder unten
    wandert: list[list[float]]      # [[Anteil der Szene, Lage]]: Der Ausschnitt läuft mit dem Motiv mit
    besser: list                    # [[Filter, Stärke]] aus der Messung, siehe farbe.verbesserung
    kurve: dict                     # Farben zum Vorbild hin, siehe farbe.kurve
    name: list[str]                 # [Name, Aufgabe], unten links eingeblendet
    dazu: dict                      # {"art": neben, ueber, klein, gitter, "teile": [{"quelle", "ab_s", "ausschnitt"}]}: weitere Bilder zugleich
    hinten: dict | bool             # neuer Hintergrund statt Grün: {"quelle", "ab_s"}, {"bild"} oder {"farbe"}. False: ausdrücklich keiner
    ganz: bool                      # ganzes Bild vor unscharfem Rand, weil sonst Schrift abgeschnitten würde
    nah: float                      # 1.1: zehn Prozent näher heran, verdeckt den Sprung zwischen zwei Sätzen
    stabil: bool                    # diese Szene beruhigen, False: ausdrücklich nicht
    korrektur: list[float]          # Farbangleich: Helligkeit, Rot, Grün, Blau
    wirkung: list[str]              # "effekt", "uebergang", "gipfel", "moment": hat monk nach „mehr Effekte“ gesetzt, geht mit „weniger Effekte“ wieder weg
    fest: bool                      # von Hand gewählt oder festgehalten, monk tauscht sie nicht von selbst


class Plan(TypedDict, total=False):
    """plan_v001.json. Eine neue Fassung ist eine neue Datei, alte werden nie geändert (Ausnahme: „fest“, „variante“, die Ausgabe und die Größe, wenn das Video in voller Größe dazukommt)."""
    schema: str                     # "autovideomonk/1"
    version: int
    text: str                       # der Satz des Nutzers
    auftrag: Auftrag
    format: str
    fps: int
    groesse: list[int]              # Breite, Höhe
    bilder: int                     # Länge in Bildern
    musik: dict                     # datei, folge (mehrere Songs), ab_s, bpm, takt_sicher, passend (endet mit dem echten Schluss)
    plaetze: list[Platz]
    ablauf: dict                    # {"wer", "idee"}: wer den Ablauf geplant hat und mit welchem Gedanken, siehe regisseur.py
    stille: list[int] | None        # [von, bis] in Bildern: kurz ohne Musik vor dem Höhepunkt
    gesperrt: list[dict]            # {"quelle", "ab_s", "dauer_s"}: schon abgelehnte Stellen
    umbau: list[str]                # was sich an Reihenfolge und Längen geändert hat, für den Bericht
    hinweise: list[str]
    kameras: dict                   # nur bei mehreren Kameras: {Clip: [Beginn auf der Hauptzeit, Gangunterschied, Dauer]}, siehe kameras.beginn
    rede: dict                      # nur im Sprechvideo: saetze [{nr, quelle, von_s, bis_s, text, raus: Grund}], pause, fueller, naeher, sprache, siehe rede.umschneiden
    erfahrung: dict                 # was das Gedächtnis dazu beigetragen hat, siehe gedaechtnis.py
    variante: dict                  # {"nr", "gruppe": [{"nr", "name", "wahl"}]}: aus welcher Variante sie kommt und was es sonst gab, siehe varianten.py


def abweichung(plan):
    """Felder, die hier nicht beschrieben sind. Leer heißt: alles bekannt."""
    aus = [f"Plan: {k}" for k in plan.keys() - Plan.__annotations__.keys()]
    aus += [f"Auftrag: {k}" for k in (plan.get("auftrag") or {}).keys() - Auftrag.__annotations__.keys()]
    return sorted({*aus, *(f"Szene: {k}" for s in plan.get("plaetze") or [] for k in s.keys() - Platz.__annotations__.keys())})
