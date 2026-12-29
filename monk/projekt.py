"""Projektordner: Quellen bleiben unberührt, alles Eigene liegt in <ordner>/autovideomonk/."""
import contextlib
import fcntl
import json
import os
import re
import secrets
import signal
import time
from pathlib import Path

from . import MonkFehler

VIDEO = {".mp4", ".mov", ".qt", ".mkv", ".avi", ".webm", ".m4v", ".mts", ".m2ts", ".m2t", ".ts", ".tod", ".mod", ".mpg", ".mpeg", ".mpe", ".m2v", ".vob", ".3gp", ".3g2", ".mxf", ".wmv", ".asf",
         ".flv", ".f4v", ".ogv", ".divx", ".dv", ".dif", ".mj2", ".gxf", ".nut", ".rm", ".rmvb", ".insv", ".360", ".lrv", ".braw", ".r3d", ".crm", ".ari", ".nev"}
UNKLAR = {".ts", ".mod", ".ari", ".dif", ".nut", ""}      # heißen auch andere Dateien so (Programmtexte, Musikmodule): nur mit passendem Inhalt
MUSIK = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma", ".aif", ".aiff"}
TEXT = {".txt", ".md", ".docx", ".pdf"}
BILD = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
STIMME = re.compile(r"(?<![a-zäöüß])sprecher(?!text)|voice[ _-]?over|sprachaufnahme|(?:^|[\W_])off[ _-]?(?:stimme|ton)", re.I)        # sprecher.mp3, KI_Sprecher_01.wav
KLANGORT = re.compile(r"ger(?:ä|a\u0308|ae)usche?|sounds?|sfx|sound[ _-]?effects?|soundeffekte", re.I)
LOGO = re.compile(r"logo(?![a-zäöüß])", re.I)        # logo.png, Logo_weiß.png, firmenlogo.png
EIGEN = "autovideomonk"
SICHTET = ".sichtet"          # hier sieht monk gerade von selbst neues Material an, siehe sichten.py


def ist_video(pfad):
    """Erkennt die gängigen Behälter an den ersten Bytes"""
    try:
        with open(pfad, "rb") as f:
            k = f.read(400)
    except OSError:
        return False
    return len(k) > 16 and (
        k[4:8] in (b"ftyp", b"moov", b"mdat", b"wide")
        or k[:4] in (b"\x1aE\xdf\xa3", b"\0\0\1\xba", b"\0\0\1\xb3", b"0&\xb2u", b"ARRI", b"nut/")
        or k[:4] == b"RIFF"
        and k[8:11] == b"AVI"
        or k[:3] == b"FLV"
        or k[:4] == b"\x1f\x07\x00\x3f"
        or k[0] == 0x47
        and k[188:189] == b"G"
        and k[376:377] == b"G"
        or k[4] == 0x47
        and k[196:197] == b"G"
        and k[388:389] == b"G"
    )


def einstellungsdatei():
    return Path(os.environ.get("MONK_EINSTELLUNGEN", Path.home() / ".config" / "autovideomonk" / "einstellungen.env"))


def gehoert_monk(eigen, pfad):
    """Liegt pfad wirklich in monks eigenem Ordner, ohne Umweg über eine Verknüpfung oder ".."? Nur dann darf er gelöscht werden."""
    try:
        ort = eigen.parent.resolve() / eigen.name
        return pfad.name != ".." and pfad.parent.resolve() == ort / pfad.parent.relative_to(eigen)
    except (OSError, RuntimeError, ValueError):
        return False


def _wer_sperrt(datei):
    """Welcher Lauf die Sperre hält und wie man ihn beendet. Die Datei selbst zu löschen, hilft nicht: Der andere Lauf arbeitet weiter, und beide überschreiben sich."""
    warte = ". Bitte warten, bis der andere Lauf fertig ist."
    try:
        nr = str(datei.stat().st_ino)
        for z in Path("/proc/locks").read_text().splitlines():
            t = z.split()
            if "FLOCK" not in t or "->" in t or t[5].rpartition(":")[2] != nr or int(t[4]) in (0, os.getpid()):
                continue
            p = Path("/proc") / t[4]
            if any(os.readlink(f) == str(datei.resolve()) for f in (p / "fd").iterdir()):
                seit = int((p / "stat").read_text().rpartition(")")[2].split()[19]) / os.sysconf("SC_CLK_TCK")
                min_ = (float(Path("/proc/uptime").read_text().split()[0]) - seit) / 60
                return f", seit {f'{min_:.0f} Minuten' if min_ >= 1.5 else 'gerade eben'} (Nummer {t[4]}){warte} Hängt er, beendet ihn dieser Befehl: kill {t[4]}"
    except (OSError, ValueError, IndexError):
        pass
    return warte


def _hoert_auf(eigen, f):
    """Sieht monk hier nur von selbst neues Material an, geht der Mensch vor: beenden und die Sperre übernehmen"""
    try:
        nr = int((eigen / SICHTET).read_text())
        if b"--einer" not in (Path("/proc") / str(nr) / "cmdline").read_bytes().split(b"\0") or os.getpgid(nr) != nr:
            return False
        os.killpg(nr, signal.SIGKILL)           # Fertiges ist schon gespeichert, Halbes fängt neu an
    except (OSError, ValueError):
        return False
    for _ in range(100):
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            (eigen / SICHTET).unlink(missing_ok=True)
            return True
        except OSError:
            time.sleep(.05)
    return False


@contextlib.contextmanager
def sperre(ordner, lesen=False):
    """Zwei Läufe im selben Ordner würden sich die Fassungen überschreiben. Die Sperre endet auch bei Absturz von selbst.

    Liefert False, wenn gerade ein anderer Lauf arbeitet und mit lesen=True nur nachgesehen werden soll."""
    eigen = Path(ordner).expanduser() / EIGEN if ordner else None
    if eigen is None or not eigen.parent.is_dir() or not os.access(eigen.parent, os.W_OK):
        yield True
        return
    eigen.mkdir(exist_ok=True)
    with open(eigen / ".sperre", "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if lesen:
                yield False
                return
            if not _hoert_auf(eigen, f):
                raise MonkFehler(f"In diesem Ordner arbeitet monk gerade schon{_wer_sperrt(eigen / '.sperre')}")
        for rest in [*eigen.glob("cache/szenen/tmp_*"), *eigen.glob("fertig/tmp_*"), *eigen.glob("cache/sicht/*.tmp.npz"), *eigen.glob("cache/fotos/tmp_*"),
                     *eigen.glob("cache/kopien/tmp_*")]:
            if gehoert_monk(eigen, rest):
                rest.unlink(missing_ok=True)        # Reste abgebrochener Läufe
        yield True


def ohne_endung(text):
    """„am Anfang drehbank.mp4“ -> „am Anfang drehbank“: Der Punkt würde den Satz teilen, und gesucht wird nach dem Namen."""
    return re.sub(rf"(?<=[\w)])(?:{'|'.join(map(re.escape, sorted(VIDEO - UNKLAR - {'.360', '.rm', '.dv'}, key=len, reverse=True)))})(?!\w)", "", text, flags=re.I)


def lies_text(pfad):
    """Textdatei, auch aus dem alten Windows-Editor."""
    roh = Path(pfad).read_bytes()
    if roh[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return roh.decode("utf-16", "replace")
    try:
        return roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        return roh.decode("cp1252", "replace")


def nummer(plan_datei):
    m = re.fullmatch(r"plan_v(\d+)", Path(plan_datei).stem)
    return int(m[1]) if m else 0


def lies_json(pfad, was):
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise MonkFehler(f"{was} fehlt: {pfad}")
    except (ValueError, UnicodeDecodeError):
        raise MonkFehler(f"{was} ist beschädigt oder kein gültiges JSON: {pfad}")
    if not isinstance(d, dict):
        raise MonkFehler(f"{was} hat das falsche Format: {pfad}")
    return d


def pruefe_plan(plan, was):
    """Steht alles darin, womit überall gerechnet wird? Sonst kommt später nur ein unverständlicher Fehler."""
    zahl = lambda x: type(x) in (int, float) and abs(x) < 1e9         # NaN fällt hier auch durch
    szene = lambda s: (isinstance(s, dict) and isinstance(s.get("quelle"), str) and zahl(s.get("ab_s")) and type(s.get("nr")) is int
                       and type(s.get("von")) is int and type(s.get("bis")) is int and 0 <= s["von"] < s["bis"])
    if not (zahl(plan.get("fps")) and plan["fps"] > 0 and type(plan.get("bilder")) is int and plan["bilder"] > 0 and isinstance(plan.get("format"), str)
            and isinstance(plan.get("auftrag"), dict) and isinstance(plan.get("musik"), dict)
            and isinstance(plan.get("plaetze"), list) and plan["plaetze"] and all(map(szene, plan["plaetze"]))):
        raise MonkFehler(f"{was} ist beschädigt oder unvollständig.")
    return plan


def _heil(datei):
    try:
        return bool(pruefe_plan(lies_json(datei, "Schnittplan"), "Schnittplan"))
    except (MonkFehler, OSError):
        return False


class Projekt:
    def __init__(self, ordner):
        self.wurzel = Path(ordner).expanduser().resolve()
        if not self.wurzel.is_dir():
            raise MonkFehler(f"Ordner nicht gefunden: {self.wurzel}")
        self.eigen = self.wurzel / EIGEN
        self.cache = self.eigen / "cache"
        self.stimme = None          # Sprachaufnahme dieses Videos, siehe drehbuch.py
        self.doppelt = None         # Kennungen, die auf mehrere Dateien passen, siehe eckdaten.doppelte
        self.unlesbar = []          # Dateinamen in alter Kodierung, mit denen kein Werkzeug sicher umgehen kann

    def pfad(self, *teile):
        p = self.eigen.joinpath(*teile)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def _dateien(self, endungen):
        gefunden, self.unlesbar, gesehen = [], [], set()

        def neu(pfad):
            """Verlinkte Ordner zählen mit, aber jeder nur einmal und nie einer, in dem das Projekt selbst liegt: sonst ginge es im Kreis"""
            if not pfad.is_symlink():
                return True
            try:
                ziel = pfad.resolve(strict=True)
            except (OSError, RuntimeError):
                return False
            if ziel.is_relative_to(self.wurzel) or self.wurzel.is_relative_to(ziel) or any(ziel.is_relative_to(g) or g.is_relative_to(ziel) for g in gesehen):
                return False
            gesehen.add(ziel)
            return True
        for wurzel, ordner, dateien in os.walk(self.wurzel, followlinks=True):
            ordner[:] = sorted(o for o in ordner if o != EIGEN and not o.startswith(".") and neu(Path(wurzel) / o))
            for d in dateien:
                if Path(d).suffix.lower() in endungen and not d.startswith("."):
                    p = Path(wurzel) / d
                    if p.suffix.lower() in UNKLAR and not ist_video(p):
                        continue
                    try:
                        self.rel(p).encode("utf-8")
                        gefunden.append(p)
                    except UnicodeEncodeError:
                        self.unlesbar.append(os.fsencode(self.rel(p)).decode("cp1252", "replace"))
        return sorted(gefunden, key=lambda p: [int(t) if t.isdigit() else t.lower()
                                               for t in re.split(r"(\d+)", str(p.relative_to(self.wurzel)))])

    def videos(self):
        return self._dateien(VIDEO | {""})

    def musik(self):
        return [f for f in self._dateien(MUSIK) if not STIMME.search(f.stem) and self.rel(f) != self.stimme and not self._klang(f)]     # gesprochener Text ist keine Musik

    def _klang(self, f):
        return any(KLANGORT.fullmatch(x) for x in f.relative_to(self.wurzel).parts[:-1])

    def geraeusche(self):
        """Eigene Klänge für die Schnitte, aus dem Unterordner „Geräusche“"""
        return [f for f in self._dateien(MUSIK) if self._klang(f)]

    def stimmen(self):
        """Sprachaufnahmen, erkannt am Namen"""
        return [f for f in self._dateien(MUSIK) if STIMME.search(f.stem)]

    def bilder(self):
        return [f for f in self._dateien(BILD) if not LOGO.search(f.stem)]          # ein Logo ist kein Urlaubsfoto

    def logo(self):
        """Das Logo im Ordner, erkannt am Namen"""
        alle = [f for f in self._dateien(BILD) if LOGO.search(f.stem)]
        if not alle:
            raise MonkFehler("Ich finde kein Logo. Leg es als PNG in den Projektordner und nenn die Datei logo.png.")
        return self.rel(min(alle, key=lambda f: (f.suffix.lower() != ".png", len(f.stem))))

    def beigabe(self, name, was, ohne):
        """Logo oder Schriftdatei. Fehlt sie, dann mit einem Weg heraus."""
        f = (self.wurzel / name).resolve()
        if not f.is_file() or not f.is_relative_to(self.wurzel):
            raise MonkFehler(f"{was} fehlt: {name}. Leg die Datei in den Projektordner oder mach ohne weiter: monk aendere ORDNER {ohne}")
        return f

    def lut(self, name):
        """Datei mit Farbtabelle. Fehlt sie, dann mit einem Weg heraus: Der Name steht in der Fassung und käme bei jeder Änderung wieder."""
        f = self.wurzel / name
        if not f.is_file():
            raise MonkFehler(f"LUT-Datei fehlt: {name}. Leg sie in den Projektordner oder mach ohne sie weiter: monk aendere ORDNER --lut \"\"")
        return f

    def rel(self, p):
        return str(Path(p).relative_to(self.wurzel))

    # --- Plan-Versionen -------------------------------------------------
    def plaene(self):
        return sorted((p for p in (self.eigen / "plaene").glob("plan_v*.json") if nummer(p)), key=nummer)

    def fertige(self, version):
        """Fertige Videos einer Fassung, neuestes zuletzt. Die Nummer steht hinten, der Ordnername davor kann alles enthalten."""
        return sorted((f for f in (self.eigen / "fertig").glob("*.m*") if not f.name.startswith("tmp_")
                       and re.search(rf"_v0*{version}(?:_(?!v\d)[a-z0-9]+)?$", f.stem)), key=lambda f: f.stat().st_mtime)

    def plan_laden(self, version=None):
        alle = self.plaene()
        if not alle:
            raise MonkFehler("Es gibt noch keinen Schnittplan. Erst: monk mach <ordner> \"<auftrag>\"")
        p = alle[-1] if version is None else self.eigen / "plaene" / f"plan_v{version:03}.json"
        if not p.exists():
            raise MonkFehler(f"Plan v{version} gibt es nicht. Vorhanden: {', '.join(str(nummer(x)) for x in alle)}")
        try:
            return pruefe_plan(lies_json(p, "Schnittplan"), "Schnittplan")
        except MonkFehler:
            pass
        andere = [nummer(x) for x in alle if x != p and _heil(x)]
        raise MonkFehler(f"Fassung {nummer(p)} ist beschädigt und lässt sich nicht öffnen. " + (
            f"Nimm eine andere, zum Beispiel mit --fassung {andere[-1]}, oder lösch sie: monk aufraeumen ORDNER --fassung {nummer(p)}" if andere else
            f"Lösch sie, dann geht es neu los: monk aufraeumen ORDNER --fassung {nummer(p)}"))

    def naechste_nummer(self):
        """Nummern gelöschter Fassungen kommen nie wieder, sonst passen Noten im Gedächtnis zum falschen Video."""
        try:
            weg = lies_json(self.eigen / "geloescht.json", "Liste")["hoechste"]
        except (MonkFehler, KeyError):
            weg = 0
        return max([nummer(x) for x in self.plaene()] + [weg if type(weg) is int else 0]) + 1

    def merke_geloescht(self, nr):
        """Vor dem Löschen des Plans aufrufen"""
        schreibe_json(self.pfad("geloescht.json"), {"hoechste": max(nr, self.naechste_nummer() - 1)})

    def plan_speichern(self, plan, nr=None):
        """nr: diese Fassung ist es schon, sie bekommt nur ihr Video in voller Größe"""
        plan["version"] = nr or self.naechste_nummer()
        p = self.pfad("plaene", f"plan_v{plan['version']:03}.json")
        schreibe_json(p, plan)
        return p


def schreibe_json(pfad, daten):
    """Erst vollständig schreiben, dann umbenennen: ein Abbruch hinterlässt nie eine halbe Datei.

    Jeder Vorgang hat seine eigene Zwischendatei. Bei einer gemeinsamen schreibt der zweite in die des ersten hinein."""
    inhalt = json.dumps(daten, ensure_ascii=False, indent=1).encode("utf-8")
    tmp = Path(f"{pfad}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_bytes(inhalt)
        fest(tmp)
        tmp.replace(pfad)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    _ordner_fest(tmp.parent)


def _ordner_fest(ordner):
    """Auch den neuen Namen auf die Platte schreiben. Manche Dateisysteme können das nicht, dann bleibt es beim Inhalt."""
    try:
        f = os.open(ordner, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return
    try:
        os.fsync(f)
    except OSError:
        pass
    finally:
        os.close(f)


@contextlib.contextmanager
def dateisperre(pfad):
    """Lesen, ändern und schreiben in einem Zug, auch wenn mehrere Läufe dieselbe Datei ändern. Wartet, bis der andere fertig ist."""
    with open(f"{pfad}.sperre", "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX)
        except OSError:         # manche Netzlaufwerke kennen keine Sperren
            pass
        yield


def fest(pfad):
    """Wirklich auf die Platte schreiben. Sonst kann nach dem Abziehen eine leere Datei unter dem richtigen Namen stehen."""
    with open(pfad, "rb+") as f:
        os.fsync(f.fileno())
