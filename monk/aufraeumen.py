"""Platz schaffen: monk aufraeumen. Gelöscht wird nur, was monk selbst angelegt hat, erkannt an Ordner und Dateiname.

Pfade aus Plänen werden nie benutzt, Verknüpfungen nie verfolgt. Was gelöscht wird, geht durch _weg.
"""
import os
import re
import shutil
import stat
import sys
import time

from . import MonkFehler
from .projekt import EIGEN, Projekt, gehoert_monk, lies_json, nummer, sperre

STUNDE, TAG = 3600, 86400
H = "[0-9a-f]"
SZENEN = [("cache/szenen", rf"{H}{{24}}\.mkv"), ("cache/bau", r"[\w.]+\.(?:txt|wav|f32|cube|ass|png)"), ("cache/spiel", rf"{H}{{24}}(?:(?:_\d+\.\d+)?\.(?:mp4|m4a|jpg))?")]
SICHTUNG = [("cache/sicht", rf"{H}{{20}}_(?:[\d.]+|kamera|wer|gesicht)\.npz"), ("cache", rf"musik_{H}{{16}}\.json|laengen\.json|eckdaten\.json"),
            ("cache/kopien", rf"{H}{{20}}\.(?:mp4|versuch)")]
ZWISCHEN = rf"\.json(?:\.{H}{{8}})?\.tmp"            # projekt.schreibe_json, bis 0.4.0 ohne Zufallszahl
RESTE = [("cache", rf"\w+{ZWISCHEN}"), ("plaene", rf"plan_v\d+{ZWISCHEN}"), ("musik", rf"tmp_folge_{H}+\.flac|folge_{H}+(?:\.f32|{ZWISCHEN})")]
WISSEN = ("beschreibung.json", "gesprochen.json")       # kostet Anfragen an den KI-Server oder langes Zuhören


# --- Finden -----------------------------------------------------------------------------
def _alter(f):
    return time.time() - f.lstat().st_mtime


def _finde(p, ordner, muster):
    """Eigene Dateien, deren ganzer Name passt. Verknüpfungen und alles mit KI_ im Namen zählen nie dazu."""
    o, aus = p.eigen / ordner, []
    if not o.is_dir() or not gehoert_monk(p.eigen, o / "x"):
        return []
    for f in sorted(o.iterdir()):
        try:
            art = f.lstat().st_mode
        except OSError:         # die Handyseite hat sie gerade selbst weggeräumt
            continue
        if re.fullmatch(muster, f.name) and not f.name.startswith("KI_") and (stat.S_ISREG(art) or stat.S_ISDIR(art) and ordner == "cache/spiel"):
            aus.append(f)
    return aus


def _alle(p, liste):
    return [f for ordner, muster in liste for f in _finde(p, ordner, muster)]


def _reste(p):
    """Die Handyseite rechnet und empfängt ohne Sperre. Was gerade erst angefasst wurde, kann noch in Arbeit sein."""
    aus = _alle(p, RESTE) + [f for f in _finde(p, "cache/spiel", r"tmp_[\w.]+") + _finde(p, "", rf"\w+{ZWISCHEN}") if _alter(f) > STUNDE]
    uploads = _finde(p, "hochladen", rf"{H}{{24}}(?:\.teil|\.json|{ZWISCHEN})")
    frisch = {f.name[:24] for f in uploads if _alter(f) <= 14 * TAG}         # so lange lässt sich ein Upload fortsetzen
    return aus + [f for f in uploads if f.name[:24] not in frisch]


def _fotos(p):
    """Clips aus Fotos, außer es hängt eine Beschreibung daran: Die findet nur, wer genau diese Datei hat."""
    alle, bekannt = _finde(p, "cache/fotos", rf"{H}{{20}}_\d+\.(?:mp4|json)"), set()
    if not alle:
        return []
    try:
        for n in WISSEN:
            if (p.eigen / n).exists():
                bekannt |= set(lies_json(p.eigen / n, n))
    except MonkFehler:
        return []
    if bekannt:
        from .material import _schluessel, _schluessel_frueher
        fest = {f.stem for f in alle if f.suffix == ".mp4" and {_schluessel(f), _schluessel_frueher(f)} & bekannt}
        alle = [f for f in alle if f.stem not in fest]
    return alle


def _plaene(p):
    """{Nummer: Plan, oder None wenn er sich nicht lesen lässt}"""
    aus = {}
    for f in p.plaene():
        try:
            plan = lies_json(f, "Schnittplan")
            aus[nummer(f)] = plan if isinstance(plan.get("auftrag"), dict) and isinstance(plan.get("plaetze"), list) and plan["plaetze"] else None
        except (MonkFehler, OSError):
            aus[nummer(f)] = None
    return aus


def _mischungen(p, plaene):
    """Aus mehreren Songs gemischte Musik, die keine Fassung mehr benutzt. Ist ein Plan unlesbar, bleibt alles."""
    if None in plaene.values():
        return []
    dabei = {str(x["musik"].get("datei") if isinstance(x.get("musik"), dict) else "").rsplit("/", 1)[-1].rsplit(".", 1)[0] for x in plaene.values()}
    return [f for f in _finde(p, "musik", rf"folge_{H}+\.(?:flac|json)") if f.stem not in dabei]


def _fassung(p, nr):
    """(Videos, Kontaktbogen und so weiter, Pläne) einer Fassung"""
    v = f"v{nr:03}"
    videos = _finde(p, "fertig", rf"(?s:.*)_{v}(?:_(?!v\d)[a-z0-9]+)?(?:\.(?:mp4|mov|mkv|webm|srt|vtt|jpg)|_kapitel\.txt)")
    mehr = _alle(p, [("boegen", rf"(?:schnitt|vergleich)_{v}\.jpg|messbild_{v}_[\d.]+s\.png"), ("berichte", rf"bericht_{v}\.json"), ("export", rf"schnitt_{v}\.(?:otio|xml|edl)")])
    return videos, mehr, [f for f in _finde(p, "plaene", r"plan_v\d+\.json") if nummer(f) == nr]


def _auswahl(p, plaene, a):
    """Nummern der Fassungen, die wegsollen"""
    gut = [n for n, x in plaene.items() if x and p.fertige(n)] or [n for n, x in plaene.items() if x]
    if a.behalte is not None:
        if a.behalte < 1:
            raise MonkFehler("Behalten musst du mindestens 1 Fassung. Einzelne löschst du mit --fassung NR.")
        bleibt, n = set(), 0
        for nr in sorted(plaene, reverse=True):         # Kaputtes und Fassungen ohne Video zählen nicht mit
            if n == a.behalte:
                break
            bleibt.add(nr)
            n += nr in gut
        return sorted(set(plaene) - bleibt)
    weg = sorted(set(a.fassung or []))
    for nr in weg:
        if nr < 1 or nr not in plaene and not any(_fassung(p, nr)):
            raise MonkFehler(f"Fassung {nr} gibt es nicht. Vorhanden: {', '.join(map(str, plaene)) or 'keine'}")
    if weg and gut and not set(gut) - set(weg) and not a.auch_letzte:
        raise MonkFehler("Danach wäre keine brauchbare Fassung mehr da. Wenn du das wirklich willst, nimm --auch-letzte dazu.")
    return weg


# --- Löschen ----------------------------------------------------------------------------
def _weg(p, f):
    """Die einzige Stelle, die löscht. Direkt davor wird noch einmal geprüft, ob die Datei wirklich in monks Ordner liegt."""
    if f == p.eigen or not gehoert_monk(p.eigen, f):
        raise MonkFehler(f"Das gehört nicht mir, ich lösche es nicht: {f}")
    if f.is_dir() and not f.is_symlink():       # Standbilder einer Fassung: erst umbenennen, dann hält sie nach einem Abbruch niemand für vollständig
        if f.parent != p.cache / "spiel":
            raise MonkFehler(f"Diesen Ordner lösche ich nicht: {f}")
        if not f.name.startswith("tmp_"):
            f = f.rename(f.with_name(f"tmp_{os.getpid()}_{f.name}"))
        shutil.rmtree(f)
    else:
        f.unlink(missing_ok=True)


def _groesse(f):
    try:
        return sum(x.lstat().st_size for x in f.iterdir()) if f.is_dir() else f.lstat().st_size
    except OSError:
        return 0


def _platz(n):
    return f"{n / 1e9:.1f} GB".replace(".", ",") if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else "unter 1 MB"


def _titelfilme(p, weg):
    """Durchsichtige Titel für Schnittprogramme, die in keiner übrigen Timeline mehr vorkommen. weg: Dateien, die gerade mit gelöscht werden"""
    titel = _finde(p, "export/titel", rf"\w+_{H}{{10}}\.mov")
    try:
        text = "".join(f.read_text(encoding="utf-8", errors="replace") for f in (p.eigen / "export").iterdir() if f.suffix in (".otio", ".xml") and f not in weg) if titel else ""
    except OSError:
        return []
    return [f for f in titel if f.name not in text]


def _loesche(p, dateien):
    """(frei gewordener Platz, was sich nicht löschen ließ)"""
    frei, fehler = 0, []
    for f in dateien:
        n = _groesse(f)
        try:
            _weg(p, f)
            frei += n
        except OSError:
            fehler.append(f)
    return frei, fehler


def _loesche_fassungen(p, fassungen):
    """Der Plan geht zuletzt: Bleibt etwas hängen, ist die Fassung noch da und lässt sich noch einmal löschen."""
    frei, fehler, plaene = 0, [], []
    for videos, mehr, pl in fassungen.values():
        n, f = _loesche(p, videos + mehr)
        frei, fehler, plaene = frei + n, fehler + f, plaene + ([] if f else pl)
    p.merke_geloescht(max(fassungen))
    n, f = _loesche(p, plaene)
    return frei + n, fehler + f


def loesche_fassung(p, nr):
    """Eine Fassung mit ihren Videos, für die Oberfläche im Browser. Gefragt wird dort."""
    if p.eigen.is_symlink():
        raise MonkFehler(f"Der Ordner {EIGEN} ist nur eine Verknüpfung an einen anderen Ort. Zur Sicherheit lösche ich dort nichts.")
    with sperre(p.wurzel):
        f = _fassung(p, nr)
        if not any(f):
            raise MonkFehler(f"Fassung {nr} gibt es nicht.")
        if _loesche_fassungen(p, {nr: f})[1]:
            raise MonkFehler(f"Fassung {nr} ließ sich nicht ganz löschen. Vielleicht fehlen auf dem Rechner die Rechte.")


# --- Befehl -----------------------------------------------------------------------------
def _ja(a):
    if a.ja:
        return True
    if not sys.stdin.isatty():
        print("\nGelöscht ist noch nichts. Zum Löschen denselben Befehl noch einmal mit --ja.")
        return False
    try:
        t = input("\nWirklich löschen? Das lässt sich nicht zurückholen. (ja/nein) ")
    except EOFError:
        t = ""
    if t.strip().lower() in ("ja", "j"):
        return True
    print("Nichts gelöscht.")
    return False


def aufraeumen(a):
    p = Projekt(a.ordner)
    if p.eigen.is_symlink():
        raise MonkFehler(f"Der Ordner {EIGEN} ist nur eine Verknüpfung an einen anderen Ort. Zur Sicherheit lösche ich dort nichts.")
    plaene = _plaene(p)
    fassungen = {n: _fassung(p, n) for n in _auswahl(p, plaene, a)}
    nur_fassungen = (a.fassung or a.behalte) and not a.alles
    teuer = [("Was ich mir über dein Material gemerkt habe", _alle(p, SICHTUNG) + _fotos(p))]
    posten = [] if nur_fassungen else [("Zwischenstände vom Rechnen", _alle(p, SZENEN)), ("Reste von Abgebrochenem", _reste(p)), *(teuer if a.alles else [])]
    posten.append(("Gemischte Musik, die keine Fassung mehr braucht", _mischungen(p, {n: x for n, x in plaene.items() if n not in fassungen})))
    posten.append(("Titel für Schnittprogramme, die keine Timeline mehr braucht", _titelfilme(p, {f for _, mehr, _ in fassungen.values() for f in mehr})))
    summe = lambda dateien: sum(map(_groesse, dateien))
    zeilen = [f"  {was}: {_platz(summe(d))}" for was, d in posten if d]
    voll = False
    for n, (videos, mehr, pl) in fassungen.items():
        namen = [f.name for f in videos if f.suffix not in (".srt", ".vtt", ".jpg", ".txt")]
        voll |= any("_vorschau" not in x for x in namen)
        zeilen.append(f"  Fassung {n}: {_platz(summe(videos + mehr + pl))}, {', '.join(namen) or 'ohne Video'}")
    verknuepft = [
        x
        for x in (
            "cache",
            "cache/szenen",
            "cache/bau",
            "cache/spiel",
            "cache/sicht",
            "cache/fotos",
            "cache/kopien",
            "fertig",
            "plaene",
            "boegen",
            "berichte",
            "export",
            "export/titel",
            "musik",
            "hochladen",
        )
        if (p.eigen / x).is_symlink()
    ]
    if verknuepft:
        print(f"Übersprungen, weil es nur Verknüpfungen an einen anderen Ort sind: {', '.join(verknuepft)}")
    mehr_platz = 0 if a.alles or nur_fassungen else summe(teuer[0][1])
    tipp = f"Mit --alles gehen noch {_platz(mehr_platz)} mehr weg. Dann sehe ich mir dein Material beim nächsten Mal neu an, das dauert." if mehr_platz else None
    if not zeilen:
        print("Hier gibt es nichts aufzuräumen.", *([tipp] if tipp else []), sep="\n")
        return 0
    print("Das kann weg:", *zeilen, f"Zusammen: {_platz(summe([f for _, d in posten for f in d] + [f for x in fassungen.values() for d in x for f in d]))}", sep="\n")
    print("\nDeine Videos, Fotos und Musik bleiben" + ("." if fassungen else ", alle Fassungen auch."))
    if voll:
        print("Achtung: Darunter sind fertige Videos in voller Größe. Kopiere sie vorher, wenn du sie noch brauchst.")
    if a.alles:
        print("Beim nächsten Mal sehe ich mir dein Material neu an, das dauert. Beschreibungen und Mitschriften bleiben.")
    if tipp:
        print(tipp)
    if not os.access(p.wurzel, os.W_OK):         # dann gibt es auch keine Sperre gegen andere Läufe
        raise MonkFehler("In diesem Ordner darf ich nichts ändern, also auch nichts löschen.")
    if not _ja(a):
        return 0
    frei, fehler = _loesche(p, [f for _, d in posten for f in d])
    if fassungen:
        n, f = _loesche_fassungen(p, fassungen)
        frei, fehler = frei + n, fehler + f
    print(f"\nErledigt: {_platz(frei)} frei gemacht.")
    if fehler:
        raise MonkFehler(f"{p.rel(fehler[0])} ließ sich nicht löschen" + (f", {len(fehler) - 1} weitere auch nicht" if len(fehler) > 1 else "") + ". Vielleicht fehlen dir dort die Rechte.")
    return 0


def melde_an(neu):
    x = neu("aufraeumen", aufraeumen, "Platz schaffen: zeigt, was wegkann, und löscht es erst nach deinem Ja. Deine Originale bleiben")
    x.add_argument("ordner")
    x.add_argument("--ja", action="store_true", help="ohne Rückfrage löschen")
    x.add_argument("--alles", action="store_true", help="auch löschen, was monk sich über dein Material gemerkt hat. Danach sieht es alles neu an, das dauert")
    g = x.add_mutually_exclusive_group()
    g.add_argument("--fassung", type=int, nargs="+", metavar="NR", help="diese Fassungen mit ihren Videos löschen")
    g.add_argument("--behalte", type=int, metavar="ANZAHL", help="nur die letzten Fassungen behalten, ältere löschen")
    x.add_argument("--auch-letzte", action="store_true", help="mit --fassung auch die letzte brauchbare Fassung löschen")
