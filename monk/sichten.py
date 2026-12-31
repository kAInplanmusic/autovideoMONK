"""Neues Rohmaterial von selbst ansehen: zu festen Zeiten durch alle Projektordner gehen und fertig sichten, was noch keiner angesehen hat.

Von 4K-Aufnahmen entstehen dabei kleine Kopien für schnellere Vorschauen (kopien.py). Geschnitten wird nur mit --vorschau, und nur in
Projekten, in denen es noch keine Fassung gibt. Je Projekt läuft ein eigener Prozess. Braucht der Mensch den Ordner, wird er beendet: Fertige Clips sind schon
gespeichert, der Rest kommt beim nächsten Mal dran.
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from . import MonkFehler, aktuell, grund, vorbilder
from .projekt import EIGEN, SICHTET, VIDEO, Projekt, einstellungsdatei, schreibe_json, sperre

NAME = "monk-sichten"
ZEITEN = "0-2, 10-12, 16-18"
FRISCH = 120                # so lange nach der letzten Änderung könnte eine Datei noch kopiert werden
NACHLAUF = 30 * 60          # so lange darf der angefangene Clip nach dem Ende der Zeit noch brauchen
BELEGT, GESTOPPT = 4, 5     # Rückgabe des Prozesses für einen Ordner


class _Schluss(Exception):
    pass


# --- Zeiten --------------------------------------------------------------------------------------
def zeiten(text):
    """„0-2, 10-12, 16:30 bis 18 Uhr“ -> [(0, 120), (600, 720), (990, 1080)] in Minuten. 22-2 geht über Mitternacht."""
    aus = []
    for teil in re.split(r"\s*(?:,|;|\bund\b)\s*", text.strip()):
        m = re.fullmatch(r"(?:von\s+)?(\d{1,2})(?:[:.](\d\d))?\s*(?:uhr)?\s*(?:-|–|bis)\s*(\d{1,2})(?:[:.](\d\d))?\s*(?:uhr)?", teil, re.I)
        a, b = (int(m[1]) * 60 + int(m[2] or 0), int(m[3]) * 60 + int(m[4] or 0)) if m else (0, 0)
        if not m or a >= 1440 or b > 1440 or a % 1440 == b % 1440 or int(m[2] or 0) > 59 or int(m[4] or 0) > 59:
            raise MonkFehler(f"Die Zeit „{teil}“ verstehe ich nicht. So geht es: --zeiten \"{ZEITEN}\"")
        aus.append((a, b))
    return aus


def uebrig(fenster, jetzt=None):
    """So viele Sekunden dauert die Zeit noch, in der gesichtet werden darf. 0: gerade nicht."""
    t = time.localtime(jetzt)
    s = t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
    return max([(b * 60 - s) % 86400 or 86400 for a, b in fenster if (s - a * 60) % 86400 < (b - a) * 60 % 86400] or [0])


def _stunden(fenster):
    """Alle Stunden, in denen ein Blick lohnt"""
    return sorted({h for h in range(24) for a, b in fenster if any((h * 60 + m - a) % 1440 < (b - a) % 1440 for m in range(0, 60, 15))})


def _in_worten(fenster):
    z = lambda m: f"{m // 60}" + (f":{m % 60:02}" if m % 60 else "")
    t = [f"{z(a)} bis {z(b)}" for a, b in fenster]
    return (", ".join(t[:-1]) + " und " if t[:-1] else "") + t[-1] + " Uhr"


# --- Was ist zu tun? -----------------------------------------------------------------------------
def _hat_videos(o):
    try:
        return bool(Projekt(o).videos())
    except (MonkFehler, OSError):
        return False


def projekte(haupt):
    """Die Projektordner im Hauptordner. Liegen die Videos direkt darin, ist er selbst das Projekt."""
    haupt = Path(haupt).expanduser().resolve()
    if not haupt.is_dir():
        raise MonkFehler(f"Ordner nicht gefunden: {haupt}")
    unter = sorted((o for o in haupt.iterdir() if o.is_dir() and o.name != EIGEN and o.name.lower() != vorbilder.NAME and not o.name.startswith(".")), key=lambda o: o.name.lower())
    selbst = (haupt / EIGEN).is_dir() or any(f.suffix.lower() in VIDEO and f.is_file() for f in haupt.iterdir())
    if selbst and not any((o / EIGEN).is_dir() for o in unter):
        return [haupt]
    return [o for o in unter if _hat_videos(o)]


def _merkzettel(p):
    return p.eigen / "cache" / "sichten.json"


def _gemerkt(p):
    try:
        d = json.loads(_merkzettel(p).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _merke_dir(p, neu):
    """{Datei: [Größe, Zeit, 0 oder wann]}: daran ist monk gescheitert. Mit wann versucht er es nach einem Tag wieder, sonst erst, wenn die Datei eine andere ist."""
    schreibe_json(p.pfad("cache", "sichten.json"), neu)


def _merkmal(f):
    s = f.stat()
    return [s.st_size, s.st_mtime_ns]


def _ohne_vektoren(ablage):
    try:
        with zipfile.ZipFile(ablage) as z:
            return "vek.npy" not in z.namelist()
    except (OSError, zipfile.BadZipFile):
        return True


def _mit_modell(ohne):
    return not (ohne or os.environ.get("MONK_OHNE_BILDMODELL"))


def offen(p, modell=True, alles=False):
    """Videos, die noch nicht fertig angesehen sind. Woran monk schon gescheitert ist, zählt nur mit alles=True."""
    from . import eckdaten
    from .material import gesichtet
    dateien = p.videos()
    eckdaten.lade(p, dateien)
    gemerkt, aus = _gemerkt(p), []
    for f in dateien:
        try:
            m = gemerkt.get(p.rel(f)) if not alles else None
            if m and m[:2] == _merkmal(f) and (not m[2] or time.time() - m[2] < 86400):
                continue
            ablage = gesichtet(p, f)
            if ablage is None or modell and _ohne_vektoren(ablage):
                aus.append(f)
        except OSError:         # gerade verschwunden oder nicht lesbar
            continue
    return aus


def _vorschau_zettel(p):
    return p.eigen / "cache" / "vorschau.versuch"


def braucht_vorschau(p):
    """Noch keine Fassung da und heute noch nicht daran gescheitert?"""
    try:
        frisch = time.time() - _vorschau_zettel(p).stat().st_mtime < 86400
    except OSError:
        frisch = False
    return not frisch and not p.plaene() and bool(p.videos())


def _wird_kopiert(dateien):
    grenze = time.time() - FRISCH
    for f in dateien:
        with contextlib.suppress(OSError):
            if f.stat().st_ctime > grenze:
                return True
    return False


# --- Ein Projekt, im eigenen Prozess ---------------------------------------------------------------
def _einer(ordner, bis, ohne_modell, wunsch=None):
    """Sichtet einen Ordner. Nach der Zeit bis fängt er keinen neuen Clip mehr an. wunsch: danach eine Vorschau bauen, wenn es noch keine Fassung gibt"""
    from . import bau, kamera, kopien, material, personen
    p = Projekt(ordner)
    with sperre(p.wurzel, lesen=True) as frei:
        if not frei:
            return BELEGT
        zeichen = p.pfad(SICHTET)
        zeichen.write_text(str(os.getpid()))
        try:
            def melde(*a):
                t = " ".join(map(str, a))
                if bis and t.startswith("[") and time.time() >= bis:
                    raise _Schluss
                print(t, flush=True)
            augen = bau.bildmodell(ohne_modell, melde)
            probleme = []
            try:
                clips, probleme = material.einlesen(p, augen, melde)
                material.speichere_uebersicht(p, clips, material.etiketten(clips, augen))
                for c in clips:                 # Kamerabewegung, damit „nur Schwenks“ später sofort geht
                    if bis and time.time() >= bis:
                        break
                    kamera.arten(c)
                    if any(x["art"] == "person" for x in personen.bekannte().values()):
                        personen._gesichter(c)
            except MonkFehler as f:         # kein einziger Clip brauchbar
                probleme = str(f).splitlines()[1:] or [str(f)]
            except _Schluss:
                zeichen.unlink(missing_ok=True)
                sys.stdout.flush()
                os.killpg(os.getpgrp(), signal.SIGKILL)         # vorgezogene Clips laufen in anderen Fäden weiter, sie sollen nicht nachlaufen
            from .material import gesichtet
            rest = {p.rel(f): [*_merkmal(f), int(time.time()) if gesichtet(p, f) else 0] for f in offen(p, _mit_modell(ohne_modell), alles=True)}
            _merke_dir(p, rest)            # nicht alle Viertelstunde wieder daran scheitern
            for x in probleme:
                print(f"  Hinweis: {x}")
            if wunsch is not None and not offen(p, _mit_modell(ohne_modell)) and braucht_vorschau(p) and not (bis and time.time() >= bis):
                _baue_vorschau(p, wunsch, ohne_modell)
            for f in kopien.offen(p):
                if bis and time.time() >= bis:
                    break
                try:
                    kopien.mache(p, f)
                except (MonkFehler, OSError) as x:
                    print(f"  Hinweis: {p.rel(f)}: {grund(x) if isinstance(x, OSError) else x}")
        finally:
            zeichen.unlink(missing_ok=True)
    return 0


def _baue_vorschau(p, wunsch, ohne_modell):
    """Dieselbe Vorschau wie mit monk mach. Die Sperre hält schon _einer."""
    from . import cli
    zettel = p.pfad("cache", _vorschau_zettel(p).name)
    zettel.touch()
    a = cli.lies_befehl(["mach", str(p.wurzel), "--vorschau", "--sicher", *(["--ohne-bildmodell"] if ohne_modell else []), "--", wunsch])
    try:
        a.f(a)
    except (MonkFehler, OSError) as f:
        print(f"  Hinweis: Eine Vorschau ging noch nicht. {grund(f) if isinstance(f, OSError) else f}")
        return
    zettel.unlink(missing_ok=True)


def _starte(o, bis, ohne_modell, wunsch=None):
    """Liefert die Rückgabe. GESTOPPT: Der Mensch brauchte den Ordner. None: Die Zeit war um."""
    with tempfile.TemporaryDirectory(prefix="monk_sichten_") as tmp:         # bleibt nach einem harten Ende nichts liegen
        k = subprocess.Popen([sys.executable, "-m", "monk.cli", "sichten", "--einer", str(o), "--bis", str(int(bis)), *(["--ohne-bildmodell"] if ohne_modell else []),
                              *(["--vorschau", "--wunsch", wunsch] if wunsch is not None else [])],
                             env={**os.environ, "TMPDIR": tmp}, start_new_session=True)
        try:
            r = k.wait(max(1, bis - time.time()) + NACHLAUF if bis else None)
        except subprocess.TimeoutExpired:
            r = None
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(k.pid, signal.SIGKILL)
            k.wait()
    if r is None or r >= 0 or bis and time.time() >= bis:
        return r if r is None or r >= 0 else None
    zeichen = Path(o) / EIGEN / SICHTET         # wer den Ordner braucht, räumt es weg. Liegt es noch da, war es ein Absturz
    for _ in range(20):
        if not zeichen.exists():
            return GESTOPPT
        time.sleep(.1)
    zeichen.unlink(missing_ok=True)
    return 1


# --- Der Rundgang --------------------------------------------------------------------------------
def _notiz():
    return einstellungsdatei().with_name("sichten.json")


def letzter():
    try:
        d = json.loads(_notiz().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _notiere(**neu):
    _notiz().parent.mkdir(parents=True, exist_ok=True)
    alt = letzter() or {}
    schreibe_json(_notiz(), {**alt, **neu, "wann": time.strftime("%Y-%m-%d %H:%M"), "zuletzt": [*neu.pop("zuletzt", []), *alt.get("zuletzt", [])][:20]})


def _groesse(dateien):
    aus = 0
    for f in dateien:
        with contextlib.suppress(OSError):
            aus += f.stat().st_size
    return aus


def _getan(o, bis, r, p, modell, d, klein, bauen):
    """(was in diesem Ordner geschehen ist als Satz, was offen blieb)"""
    from . import kopien
    p.doppelt = None
    teile, rest, fertig = [], offen(p, modell), 0
    if d:
        kaputt = [p.rel(f) for f in offen(p, modell, alles=True) if f not in rest]
        fertig = len([f for f in d if f not in rest and p.rel(f) not in kaputt])
        teile.append(f"{fertig} von {len(d)} fertig angesehen" + (f", nicht lesbar: {', '.join(kaputt[:4])}{' und mehr' if len(kaputt) > 4 else ''}" if kaputt else ""))
    if bauen:
        teile.append("Eine erste Vorschau liegt bereit" if p.plaene() else "" if rest else "Eine Vorschau gibt es noch nicht")
    if n := len(set(klein) - set(kopien.offen(p))):
        teile.append(f"{n} kleine {'Kopie' if n == 1 else 'Kopien'} für schnellere Vorschauen gemacht")
    text = ". ".join(filter(None, teile)) or "Nichts geschafft"
    if rest:
        text += (". Du brauchtest den Ordner, der Rest kommt später dran" if r == GESTOPPT else ". Die Zeit war um, der Rest kommt beim nächsten Mal dran" if bis and time.time() >= bis
                 else ". Da ging etwas schief, ich versuche es morgen noch einmal")
        if r is None and not fertig:
            text += f". Kommt das wieder, reicht die Zeit für ein langes Video nicht. Dann einmal von Hand: monk sichten \"{o}\""
    return text, rest


def rundgang(haupt, bis=0, ohne_modell=False, leise=False, wunsch=None):
    """Geht einmal durch alle Ordner. leise: nur sagen, was getan wurde. wunsch: Projekten ohne Fassung eine erste Vorschau bauen"""
    from . import kopien
    sag = (lambda *a: None) if leise else print
    modell, arbeit, getan, wartet = _mit_modell(ohne_modell), [], [], 0
    alle = list(dict.fromkeys(o for h in haupt for o in projekte(h)))
    for o in alle:
        try:
            p = Projekt(o)
            d, klein, bauen = offen(p, modell), kopien.offen(p), wunsch is not None and braucht_vorschau(p)
            if (d or klein or bauen) and _wird_kopiert([*d, *klein, *(p.videos() if bauen else [])]):
                wartet += 1
                sag(f"{o.name}: Hier wird vielleicht noch kopiert, das kommt in ein paar Minuten dran.")
            elif d or klein or bauen:
                arbeit.append((_groesse(d), o, p, d, klein, bauen))
        except (MonkFehler, OSError) as f:
            sag(f"{o.name}: {grund(f) if isinstance(f, OSError) else f}")
    for v in (o for h in haupt for o in Path(h).expanduser().iterdir() if o.is_dir() and o.name.lower() == vorbilder.NAME):
        try:
            if _wird_kopiert(f for f in v.rglob("*") if f.is_file()):         # ein halbes Video ergäbe falsche Werte
                sag(f"{v.name}: Hier wird vielleicht noch kopiert, das kommt in ein paar Minuten dran.")
                continue
            n, m, _ = vorbilder.lerne(v, sag)
            if n or m:
                print(f"{v.name}: {n} neue Vorbilder und {m} Links mit Notiz gelernt.", flush=True)
        except (MonkFehler, OSError) as f:
            sag(f"{v.name}: {grund(f) if isinstance(f, OSError) else f}")
    if not arbeit and not wartet:
        sag(f"Nichts Neues. {len(alle)} Projekt{'e' if len(alle) != 1 else ''} durchgesehen.")
    for _, o, p, d, klein, bauen in sorted(arbeit, key=lambda x: x[0]):          # Kleines zuerst, dann hält ein langer Film nicht alles auf
        if bis and time.time() >= bis:
            break
        was = f"{len(d)} {'neue Datei' if len(d) == 1 else 'neue Dateien'}" if d else "Ich baue eine erste Vorschau" if bauen else "Ich mache kleine Kopien für schnellere Vorschauen"
        print(f"{o.name}: {was}", flush=True)
        r = _starte(o, bis, ohne_modell, wunsch if bauen else None)
        if r == BELEGT:
            print(f"{o.name}: Hier arbeitet gerade jemand, das kommt später dran.")
            continue
        text, rest = _getan(o, bis, r, p, modell, d, klein, bauen)
        print(f"{o.name}: {text}", flush=True)
        if rest and r not in (0, None, GESTOPPT):           # abgestürzt: erst morgen wieder versuchen, sonst scheitert es alle Viertelstunde
            _merke_dir(p, {p.rel(f): [*_merkmal(f), int(time.time())] for f in rest if f.exists()})
        getan.append({"wann": time.strftime("%Y-%m-%d %H:%M"), "ordner": str(o), "text": text})
        if r == GESTOPPT:
            break               # der Mensch ist da und arbeitet
    _notiere(zuletzt=getan[::-1])
    return 0


def _zeig_stand():
    n = letzter() or {}
    if n.get("haupt"):
        if n.get("wunsch") is not None:
            print("Projekte ohne Fassung bekommen dabei eine erste Vorschau" + (f": „{n['wunsch']}“" if n["wunsch"] else "") + ".")
        print(f"An: Ich sehe jeden Tag von {_in_worten(zeiten(n['zeiten']))} nach, in {', '.join(n['haupt'])}")
    else:
        print("Aus. Einschalten: monk sichten HAUPTORDNER --automatisch an")
    print(f"Zuletzt nachgesehen: {n['wann']}" if n.get("wann") else "Ich habe noch nie nachgesehen.")
    for x in n.get("zuletzt", [])[:10]:
        print(f"  {x['wann']}  {Path(x['ordner']).name}: {x['text']}")
    return 0


def _automatisch(an, haupt, text, wunsch=None):
    if an and not haupt:
        raise MonkFehler("Sag mir, in welchem Ordner deine Projekte liegen: monk sichten HAUPTORDNER --automatisch an")
    fenster = zeiten(text)
    for h in haupt if an else []:
        projekte(h)             # sagt gleich, wenn es den Ordner nicht gibt
    h = _stunden(fenster)
    befehl = ["sichten", *haupt, "--zeiten", text, "--von-selbst", *(["--vorschau", "--wunsch", wunsch] if wunsch is not None else [])]
    aktuell.stelle_uhr(NAME, an, "autovideoMONK neues Material ansehen", befehl, f"*-*-* {','.join(f'{x:02}' for x in h)}:00/15:00", f"*/15 {','.join(map(str, h))} * * *")
    _notiere(haupt=haupt if an else [], zeiten=text, wunsch=wunsch if an else None)
    if an:
        if wunsch is not None:
            print("Hat ein Projekt noch keine Fassung, baue ich dort auch gleich eine erste Vorschau. Projekte, an denen du schon arbeitest, lasse ich in Ruhe.")
        print(f"Ab jetzt sehe ich jeden Tag von {_in_worten(fenster)} nach, ob es neues Rohmaterial gibt, und sehe es fertig an.\n"
              "Der Rechner muss dafür an sein und du angemeldet. Willst du selbst an einem Projekt arbeiten, höre ich dort sofort auf.\n"
              "Nachsehen, was passiert ist: monk sichten --stand. Ausschalten: monk sichten --automatisch aus")
    else:
        print("Ich sehe nicht mehr von selbst nach. Von Hand: monk sichten HAUPTORDNER")
    return 0


def sichten(a):
    """Befehl monk sichten"""
    wunsch = (a.wunsch or "") if a.vorschau or a.wunsch is not None else None
    if a.einer:
        return _einer(a.einer, a.bis, a.ohne_bildmodell, wunsch)
    if a.stand:
        return _zeig_stand()
    haupt = [str(Path(x).expanduser().resolve()) for x in a.haupt or ([os.environ["MONK_PROJEKTE"]] if os.environ.get("MONK_PROJEKTE") else [])]
    if a.automatisch:
        return _automatisch(a.automatisch == "an", haupt, a.zeiten or ZEITEN, wunsch)
    if not haupt:
        raise MonkFehler("Sag mir, in welchem Ordner deine Projekte liegen: monk sichten HAUPTORDNER")
    dauer = uebrig(zeiten(a.zeiten)) if a.zeiten else 0
    if a.zeiten and not dauer:
        if not a.von_selbst:
            print(f"Gerade ist nicht die Zeit dafür ({_in_worten(zeiten(a.zeiten))}). Sofort: ohne --zeiten")
        return 0
    _notiz().parent.mkdir(parents=True, exist_ok=True)
    with open(_notiz().with_suffix(".sperre"), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if a.von_selbst:
                return 0
            raise MonkFehler("Ich sehe gerade schon neues Material an. Wie weit ich bin: monk sichten --stand")
        if a.von_selbst:
            haupt = [h for h in haupt if Path(h).is_dir()]          # Platte gerade nicht angesteckt
        return rundgang(haupt, time.time() + dauer if dauer else 0, a.ohne_bildmodell, a.von_selbst, wunsch)


def melde_an(neu, ohne):
    x = neu("sichten", sichten, "Neues Rohmaterial in allen Projektordnern ansehen, auf Wunsch jeden Tag von selbst. Geschnitten wird nur mit --vorschau")
    x.add_argument("haupt", nargs="*", metavar="HAUPTORDNER", help="darin ist jeder Ordner ein Projekt (Vorgabe: MONK_PROJEKTE)")
    x.add_argument("--automatisch", choices=("an", "aus"), help="jeden Tag von selbst")
    x.add_argument("--zeiten", help=f'nur dann, z. B. "{ZEITEN}" (das ist die Vorgabe bei --automatisch)')
    x.add_argument("--vorschau", action="store_true", help="Projekten ohne Fassung gleich eine erste Vorschau bauen")
    x.add_argument("--wunsch", help='was die Vorschau werden soll, z. B. "30 Sekunden, hochkant", ohne Angabe entscheidet monk')
    x.add_argument("--stand", action="store_true", help="zeigen, wann zuletzt nachgesehen wurde und was dabei herauskam")
    x.add_argument("--von-selbst", action="store_true", help=argparse.SUPPRESS)
    x.add_argument("--einer", help=argparse.SUPPRESS)
    x.add_argument("--bis", type=float, default=0, help=argparse.SUPPRESS)
    ohne(x)
