"""Projekte und Dateien für die Oberfläche im Browser: finden, benennen, löschen.

Alles, was vom Browser kommt, gilt als unsicher: Namen, Pfade, Nummern. Gelöscht wird nur, was vom Handy hochgeladen
wurde und seitdem gleich geblieben ist, oder was monk selbst angelegt hat. Alles andere sind Originale.
"""
import ctypes
import errno
import os
import re
import shutil
import threading
import unicodedata
from pathlib import Path

from . import MonkFehler
from .projekt import BILD, EIGEN, MUSIK, TEXT, VIDEO, Projekt, lies_json, schreibe_json, sperre


class Nein(Exception):
    """Abgelehnt, mit einem Satz für den Menschen"""

    def __init__(self, status, text, **mehr):
        super().__init__(text)
        self.status, self.text, self.mehr = status, text, mehr


def ohne_pfade(text, *ordner):
    for o in ordner:
        text = text.replace(f"{o}/", "").replace(str(o), Path(o).name)
    return re.sub(r"(?<![\w.:/])/(?:[^\s/\"']+/)+", "", text)


def _renameat2(alt, neu):
    """Umbenennen, das nie etwas überschreibt, in einem einzigen Schritt. Liefert die Fehlernummer, 0 heißt geklappt."""
    try:
        f = ctypes.CDLL(None, use_errno=True).renameat2
    except (OSError, AttributeError):
        return errno.ENOSYS
    ordner, nicht_ueberschreiben = -100, 1          # AT_FDCWD, RENAME_NOREPLACE
    return ctypes.get_errno() or errno.EIO if f(ordner, os.fsencode(alt), ordner, os.fsencode(neu), ctypes.c_uint(nicht_ueberschreiben)) else 0


def lege_hin(alt, neu):
    """alt bekommt den Namen neu. False: Den Namen gibt es schon, nichts ist geschehen."""
    nr = _renameat2(alt, neu)
    if nr == errno.EEXIST:
        return False
    if nr not in (0, errno.EINVAL, errno.ENOSYS, errno.ENOTSUP, errno.EPERM):
        raise OSError(nr, os.strerror(nr), str(neu))
    if nr:          # manche Dateisysteme können das nicht: erst den Namen sichern, dann ablegen
        try:
            os.close(os.open(neu, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
        except FileExistsError:
            return False
        try:
            Path(alt).replace(neu)
        except BaseException:
            Path(neu).unlink(missing_ok=True)
            raise
    return True


# --- Ordner und Dateien ---------------------------------------------------------------
def saubere_datei(name):
    """Dateiname vom Handy -> ungefährlicher Name mit bekannter Endung"""
    n = unicodedata.normalize("NFC", str(name)).replace("\\", "/").rsplit("/", 1)[-1]
    n = "".join("_" if c in '<>:"|?*' else c for c in n if unicodedata.category(c)[0] != "C").strip(" .")
    stamm, punkt, endung = n.rpartition(".")
    if not punkt or not stamm.strip() or "." + endung.lower() not in VIDEO | MUSIK | BILD | TEXT:
        raise Nein(415, "Das geht nicht: Nur Videos, Fotos, Musik und Texte.")
    while len(stamm.encode()) > 150:
        stamm = stamm[:-1]
    return f"{stamm.strip()}.{endung}"


def sauberer_ordner(name):
    n = unicodedata.normalize("NFC", str(name))
    n = "".join("-" if c in '/\\<>:"|?*' else c for c in n if unicodedata.category(c)[0] != "C").strip(" .-")
    while len(n.encode()) > 100:
        n = n[:-1]
    if not n or n == EIGEN:
        raise Nein(400, "Gib dem Projekt einen Namen.")
    return n


class Ablage:
    """Der Hauptordner. Nichts außerhalb ist erreichbar, auch nicht über Verweise."""

    def __init__(self, haupt):
        self.haupt = Path(haupt).expanduser().resolve()
        if not self.haupt.is_dir():
            raise MonkFehler(f"Ordner nicht gefunden: {self.haupt}")

    def projekt(self, name):
        n = str(name or "")
        if not n or n[0] == "." or n == EIGEN or "/" in n or "\0" in n:
            raise Nein(404, "Dieses Projekt gibt es nicht.")
        try:
            o = (self.haupt / n).resolve()
            if o.parent != self.haupt or not o.is_dir():
                raise OSError
        except (OSError, RuntimeError, ValueError):
            raise Nein(404, "Dieses Projekt gibt es nicht.")
        return Projekt(o)

    def liste(self):
        aus = []
        for o in self.haupt.iterdir():
            try:
                p = self.projekt(o.name)
                o.name.encode()
                pl = p.plaene()
                aus.append({"name": o.name, "videos": len(p.videos()), "musik": len(p.musik()), "fassungen": len(pl), "zeit": max(o.stat().st_mtime, pl[-1].stat().st_mtime if pl else 0)})
            except (Nein, OSError, UnicodeEncodeError):
                continue
        return sorted(aus, key=lambda x: -x["zeit"])

    def anlegen(self, name):
        n = sauberer_ordner(name)
        try:
            (self.haupt / n).mkdir()
        except FileExistsError:
            raise Nein(409, "Ein Projekt mit diesem Namen gibt es schon.")
        return n

    @staticmethod
    def datei(p, rel, arten=VIDEO | MUSIK):
        """Mediendatei im Projekt. Aus monks eigenem Ordner nur fertige Videos."""
        rel = str(rel or "")
        teile = rel.split("/")
        if not rel or "\0" in rel or any(t in ("", "..") or t[0] == "." for t in teile) or Path(rel).suffix.lower() not in arten:
            raise Nein(404, "Diese Datei gibt es nicht.")
        if teile[0] == EIGEN and (len(teile) != 3 or teile[1] != "fertig" or teile[2].startswith("tmp_")):
            raise Nein(404, "Diese Datei gibt es nicht.")
        try:
            d = (p.wurzel / rel).resolve()
            if not d.is_relative_to(p.wurzel) or not d.is_file() or d.suffix.lower() not in arten:
                raise OSError
            if d.relative_to(p.wurzel).parts[0] == EIGEN and teile[0] != EIGEN:       # Verweis in monks eigenen Ordner
                raise OSError
        except (OSError, RuntimeError, ValueError):
            raise Nein(404, "Diese Datei gibt es nicht.")
        return d

    def umbenennen(self, name, neu):
        p, n = self._echt(name), sauberer_ordner(neu)
        if n == name:
            return n
        ziel = self.haupt / n
        try:
            ziel.mkdir()            # den Namen erst sichern: auf einen leeren Ordner darf umbenannt werden, auf einen vollen nie
        except FileExistsError:
            raise Nein(409, "Ein Projekt mit diesem Namen gibt es schon.")
        try:
            with sperre(p.wurzel):
                p.wurzel.rename(ziel)
        except BaseException:
            if ziel.is_dir() and p.wurzel.is_dir():
                ziel.rmdir()
            raise
        return n

    def loeschen(self, name):
        """Ein ganzes Projekt, aber nur wenn nichts Fremdes darin liegt"""
        p = self._echt(name)
        with sperre(p.wurzel):
            hoch = [f for f in p.wurzel.iterdir() if f.name != EIGEN]
            fremd = [f.name for f in hoch if not vom_handy(p, f.name)]
            if fremd or p.eigen.is_symlink():
                raise Nein(409, f"In diesem Projekt liegt etwas, das nicht vom Handy kam{f', zum Beispiel „{sorted(fremd)[0]}“' if fremd else ''}. Lösch es am Rechner.")
            for f in hoch:
                f.unlink()
            shutil.rmtree(p.eigen, ignore_errors=False)
        p.wurzel.rmdir()

    def _echt(self, name):
        p = self.projekt(name)
        if (self.haupt / name).is_symlink():
            raise Nein(409, "Dieses Projekt ist nur eine Verknüpfung. Ändere es am Rechner.")
        return p


# --- Was vom Handy kam ----------------------------------------------------------------
_liste = threading.Lock()


def _hochgeladen(p):
    try:
        d = lies_json(p.eigen / "vom_handy.json", "Liste der Uploads")
        return d if isinstance(d, dict) else {}
    except (MonkFehler, OSError):
        return {}


def merke_upload(p, datei):
    s = datei.stat()
    with _liste:
        schreibe_json(p.pfad("vom_handy.json"), {**_hochgeladen(p), datei.name: [s.st_size, s.st_mtime_ns]})


def vom_handy(p, rel, liste=None):
    """Kam genau diese Datei über das Handy und ist seitdem unverändert? Nur dann ist sie eine Kopie und darf weg."""
    f = p.wurzel / rel
    try:
        s = f.lstat()
        return "/" not in rel and not f.is_symlink() and f.is_file() and (_hochgeladen(p) if liste is None else liste).get(rel) == [s.st_size, s.st_mtime_ns]
    except OSError:
        return False


def benutzt(p, rel):
    """Nummern der Fassungen, in denen diese Datei vorkommt"""
    aus = []
    for f in p.plaene():
        try:
            plan = lies_json(f, "Schnittplan")
            if rel in [s.get("quelle") for s in plan["plaetze"]] or rel == plan["musik"].get("datei"):
                aus.append(plan["version"])
        except (MonkFehler, OSError, KeyError, TypeError, AttributeError):
            continue
    return aus


def loesche_datei(p, rel, trotzdem=False):
    if not vom_handy(p, rel):
        raise Nein(409, "Diese Datei kam nicht vom Handy. Sie ist vielleicht das einzige Original, lösch sie am Rechner.")
    if (n := benutzt(p, rel)) and not trotzdem:
        raise Nein(409, f"Diese Datei steckt in Fassung {', '.join(map(str, n))}. Ohne sie lässt sich daran nichts mehr ändern.", benutzt=n)
    with sperre(p.wurzel), _liste:
        (p.wurzel / rel).unlink()
        schreibe_json(p.pfad("vom_handy.json"), {k: v for k, v in _hochgeladen(p).items() if k != rel})
