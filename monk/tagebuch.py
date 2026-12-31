"""Tagebuch: Alles, was mit monk gemacht wurde, bleibt auffindbar. Jede Fassung mit Schnittplan, jeder Wunsch, jede Note, jeder Merksatz.

Liegt als eine Datei (SQLite, in Python schon enthalten) nur auf diesem Rechner. Bilder und Ton stehen nicht darin, nur Text und Schnittpläne.
Jeden Tag, an dem etwas dazukommt, legt monk eine Sicherung daneben. gedaechtnis.py lernt aus Noten, das Tagebuch erinnert sich.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import zipfile
import zlib
from pathlib import Path

from . import MonkFehler
from .projekt import fest

BEHALTE = 14                # so viele Tagessicherungen
ART = {"fassung": "Video", "aenderung": "Änderung", "note": "Note", "wahl": "Wahl", "merksatz": "Merksatz", "ausgang": "Hinausgegangen"}
TAFEL = """create table if not exists eintrag (nr integer primary key, wann text not null, art text not null, projekt text not null, fassung integer,
           text text not null, plan blob, kennung text not null unique)"""


def pfad():
    from . import gedaechtnis
    return gedaechtnis.pfad().with_name("tagebuch.sqlite")


@contextlib.contextmanager
def _offen():
    p = pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    neu = not p.exists()
    if neu:
        os.close(os.open(p, os.O_CREAT | os.O_WRONLY, 0o600))       # von Anfang an nur für den Nutzer lesbar
    db = sqlite3.connect(p, timeout=15)
    try:
        with db:
            db.execute(TAFEL)
            yield db
    except sqlite3.DatabaseError as f:
        raise MonkFehler(f"Das Tagebuch lässt sich nicht benutzen ({f}). Sicherungen liegen in {sicherungen()}, zurückholen: monk gedaechtnis --holen DATEI")
    finally:
        db.close()


def _jetzt(t=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def _trag_ein(db, art, projekt, fassung, text, plan=None, wann=None):
    roh = json.dumps(plan, ensure_ascii=False, sort_keys=True).encode() if plan is not None else b""
    kennung = hashlib.sha1("|".join([art, str(projekt), str(fassung), hashlib.sha1(roh).hexdigest() if roh else f"{wann or time.time()}|{text}"]).encode()).hexdigest()
    db.execute("insert or ignore into eintrag (wann, art, projekt, fassung, text, plan, kennung) values (?,?,?,?,?,?,?)",
               (_jetzt(wann), art, str(projekt), fassung, text, zlib.compress(roh, 9) if roh else None, kennung))


def beschreibe(plan):
    """Eine Fassung in Worten, nach denen man später sucht"""
    au = plan.get("auftrag") or {}
    teile = [plan.get("text") or "", f"{plan['bilder'] / plan['fps']:.0f} Sekunden, {plan.get('format', '')}, {len(plan['plaetze'])} Szenen"]
    teile += [f"Titel {au['titel']}"] if au.get("titel") else []
    teile += ["Kapitel " + ", ".join(k["titel"] for k in au["kapitel"])] if au.get("kapitel") else []
    teile += [f"Stil {au['stil']}"] if au.get("stil") else []
    teile += ["Look " + ", ".join(f[0] for f in au["filter"])] if au.get("filter") else []
    lied = plan.get("musik") or {}
    teile += ["Musik " + ", ".join(dict.fromkeys(Path(x["datei"]).name for x in lied.get("folge") or ([lied] if lied.get("datei") else [])))] if lied.get("datei") else []
    teile += ["Clips " + ", ".join(dict.fromkeys(s["quelle"] for s in plan["plaetze"]))]
    return ". ".join(t for t in teile if t)


def halte_fest(art, projekt, fassung, text, plan=None):
    """Trägt etwas ein. Klappt das nicht, geht die Arbeit trotzdem weiter, monk sagt es nur. Beim allerersten Mal kommen die alten Projekte dazu."""
    try:
        erstes = not pfad().exists()
        with _offen() as db:
            _trag_ein(db, art, projekt, fassung, text, plan)
        if erstes:
            lies_alte_projekte()
        _taegliche_sicherung()
    except (MonkFehler, OSError, sqlite3.Error, zipfile.BadZipFile) as f:
        from .bau import melde
        melde(f"Ins Tagebuch konnte ich das nicht schreiben: {f}")


def lies_alte_projekte():
    """Alle Schnittpläne und Noten aus der Zeit davor. Doppelt trägt sich nichts ein. Liefert die Zahl der neuen Einträge."""
    from . import bibliothek, gedaechtnis
    from .projekt import EIGEN, lies_json, nummer
    with _offen() as db:
        zahl = lambda: db.execute("select count(*) from eintrag").fetchone()[0]
        vorher = zahl()
        for o in bibliothek.projekte():
            for f in sorted((o / EIGEN / "plaene").glob("plan_v*.json")):
                try:
                    plan = lies_json(f, "Schnittplan")
                    _trag_ein(db, "fassung", o, nummer(f), beschreibe(plan), plan, f.stat().st_mtime)
                except (MonkFehler, OSError, KeyError, TypeError, ZeroDivisionError):
                    continue        # von Hand verbogen: Die anderen zählen trotzdem
        da = {t for t, in db.execute("select text from eintrag where art = 'merksatz'")}
        for n in gedaechtnis.lade()["notizen"]:
            if n["text"] not in da:
                _trag_ein(db, "merksatz", "", None, n["text"], wann=1.0)
        return zahl() - vorher


def _stamm(w):
    return re.sub(r"(?:ern|em|en|er|es|e|n|s)$", "", w) if len(w) > 4 else w


def suche(text="", anzahl=12, projekt=None):
    """Neueste zuerst. Alle Wörter müssen vorkommen, die Endung ist egal. Zahlen und Daten gehen auch: „Dezember“, „2026-12-24“, „gestern“."""
    from datetime import date, timedelta
    monate = "januar februar märz april mai juni juli august september oktober november dezember".split()
    worte, tage = [], []
    fuell = set("das die der den dem ein eine einen mit und vom von aus für wie war video videos was wann ich wir habe haben gemacht im am in".split())
    for w in re.findall(r"[\w-]+", text.lower()):
        if w in ("heute", "gestern", "vorgestern"):
            tage.append((date.today() - timedelta(("heute", "gestern", "vorgestern").index(w))).isoformat())
        elif w in monate:
            tage.append(f"-{monate.index(w) + 1:02}-")
        elif re.fullmatch(r"20\d\d(?:-\d\d){0,2}", w):
            tage.append(w)
        elif w not in fuell:
            worte.append(_stamm(w))
    with _offen() as db:
        zeilen = db.execute("select nr, wann, art, projekt, fassung, text, plan is not null from eintrag order by wann desc, nr desc").fetchall()
    aus = []
    for nr, wann, art, p, v, t, hat in zeilen:
        heu = f"{ART.get(art, art)} {Path(p).name} {t}".lower()
        if (projekt is None or p == str(projekt)) and all(w in heu for w in worte) and (not tage or any(x in wann[:10] for x in tage)):
            aus.append({"nr": nr, "wann": wann, "art": art, "projekt": p, "fassung": v, "text": t, "plan": bool(hat)})
    return aus[:anzahl], len(aus)


def hole_fassung(nr):
    """Legt einen alten Schnittplan wieder als neueste Fassung ins Projekt. Liefert (Projektordner, neue Nummer)."""
    from .projekt import Projekt
    with _offen() as db:
        z = db.execute("select projekt, plan from eintrag where nr = ?", (nr,)).fetchone()
    if z is None or z[1] is None:
        raise MonkFehler(f"Unter Nummer {nr} ist kein Schnitt gespeichert. Nummern zeigt: monk erinnere")
    p = Projekt(z[0])
    plan = json.loads(zlib.decompress(z[1]))
    p.plan_speichern(plan)
    return p.wurzel, plan["version"]


# --- Sicherung -----------------------------------------------------------------
def sicherungen():
    return pfad().with_name("sicherung")


def _teile():
    """Was in eine Sicherung gehört. Die Einstellungen mit dem Schlüssel für den KI-Server gehören ausdrücklich nicht dazu."""
    from . import auftrag, bibliothek, gedaechtnis, regel
    return {"gedaechtnis.json": gedaechtnis.pfad(), "regel.json": regel.pfad(), "projekte.json": bibliothek._liste(), "unverstanden.txt": auftrag._saetze_datei()}


def _packe(ziel):
    tmp = ziel.with_name(f".{ziel.name}.{os.getpid()}.tmp")
    kopie = tmp.with_suffix(".sqlite")
    try:
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for name, p in _teile().items():
                if p.is_file():
                    z.write(p, name)
            if pfad().is_file():
                os.close(os.open(kopie, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600))
                with _offen() as db, contextlib.closing(sqlite3.connect(kopie)) as neu:
                    db.backup(neu)          # vollständig, auch wenn gerade ein anderer Lauf schreibt
                z.write(kopie, "tagebuch.sqlite")
        fest(tmp)
        with zipfile.ZipFile(tmp) as z:
            if z.testzip():
                raise MonkFehler("Die Sicherung ließ sich nicht fehlerfrei schreiben. Ist der Datenträger in Ordnung?")
        tmp.replace(ziel)
    finally:
        tmp.unlink(missing_ok=True)
        kopie.unlink(missing_ok=True)
    return ziel


def _taegliche_sicherung():
    o = sicherungen()
    o.mkdir(mode=0o700, exist_ok=True)
    heute = o / f"gedaechtnis_{time.strftime('%Y-%m-%d')}.zip"
    if heute.exists():
        return
    _packe(heute)
    for alt in sorted(o.glob("gedaechtnis_????-??-??.zip"))[:-BEHALTE]:
        alt.unlink()


def sichere(ziel):
    """Sicherung in einen Ordner (Stick, zweite Platte, Nextcloud) oder verschlüsselt mit restic: „restic:ABLAGE“"""
    if ziel.startswith("restic:"):
        return _restic(ziel[7:])
    o = Path(ziel).expanduser()
    if not o.is_dir():
        raise MonkFehler(f"Den Ordner {o} gibt es nicht. Ist der Stick eingesteckt?")
    return _packe(o / f"monk_gedaechtnis_{time.strftime('%Y-%m-%d_%H%M%S')}.zip")


def _restic(ablage):
    """restic (BSD-Lizenz) verschlüsselt alles, bevor es den Rechner verlässt. Das Passwort fragt restic selbst ab, monk sieht es nie."""
    if not shutil.which("restic"):
        raise MonkFehler("Dafür fehlt restic. Installieren: sudo apt install restic")
    ruf = lambda *a: subprocess.run(["restic", "-r", ablage, *a]).returncode
    o = sicherungen()
    o.mkdir(mode=0o700, exist_ok=True)
    f = _packe(o / f"gedaechtnis_{time.strftime('%Y-%m-%d')}.zip")
    if not re.match(r"[a-z0-9]+:", ablage) and not (Path(ablage).expanduser() / "config").exists() and ruf("init"):
        raise MonkFehler("restic konnte die Ablage nicht anlegen.")
    if ruf("backup", "--tag", "autovideomonk", str(f)):
        raise MonkFehler("restic konnte nicht sichern. Gibt es die Ablage schon? Sonst einmal: restic -r ABLAGE init")
    return f"restic, Ablage {ablage}"


def hole(datei):
    """Spielt eine Sicherung zurück. Der jetzige Stand wird vorher selbst gesichert. Liefert (zurückgeholte Teile, Sicherung des alten Stands)."""
    q, teile = Path(datei).expanduser(), {**_teile(), "tagebuch.sqlite": pfad()}
    try:
        with zipfile.ZipFile(q) as z:
            da = [n for n in z.namelist() if n in teile]
            if not da or z.testzip():
                raise MonkFehler(f"{q.name} ist keine heile Sicherung von monk.")
            inhalt = {n: z.read(n) for n in da}
    except (OSError, zipfile.BadZipFile):
        raise MonkFehler(f"Die Sicherung {q} lässt sich nicht lesen.")
    if "tagebuch.sqlite" in inhalt and not inhalt["tagebuch.sqlite"].startswith(b"SQLite format 3\0"):
        raise MonkFehler(f"{q.name} ist keine heile Sicherung von monk.")
    for n in ("gedaechtnis.json", "regel.json", "projekte.json"):
        try:
            json.loads(inhalt.get(n, b"{}"))
        except ValueError:
            raise MonkFehler(f"{q.name} ist keine heile Sicherung von monk.")
    sicherungen().mkdir(mode=0o700, parents=True, exist_ok=True)
    davor = sicherungen() / f"vor_dem_holen_{time.strftime('%Y-%m-%d_%H%M%S')}.zip"
    try:
        _packe(davor)
    except (MonkFehler, OSError):           # der jetzige Stand ist kaputt, gerade deshalb wird ja zurückgeholt
        davor = None
        if pfad().exists():
            pfad().replace(pfad().with_name(f"tagebuch_kaputt_{time.strftime('%Y-%m-%d_%H%M%S')}.sqlite"))
    for n, b in inhalt.items():
        p = teile[n]
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}.neu")
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as f:
            f.write(b)
        fest(tmp)
        tmp.replace(p)
    return da, davor


# --- Befehl --------------------------------------------------------------------
def erinnere(a):
    if a.einlesen:
        print(f"{lies_alte_projekte()} Einträge aus deinen Projekten dazugenommen.")
        return 0
    if a.zurueckholen is not None:
        wurzel, v = hole_fassung(a.zurueckholen)
        print(f"Der alte Schnitt ist jetzt Fassung {v} in {wurzel}.\nAnsehen: monk render \"{wurzel}\" --vorschau")
        return 0
    if not pfad().exists():
        lies_alte_projekte()
    treffer, alle = suche(" ".join(a.text), a.anzahl)
    for x in treffer:
        wo = Path(x["projekt"]).name + (f", Fassung {x['fassung']}" if x["fassung"] else "") if x["projekt"] else ""
        t = x["text"] if a.lang or len(x["text"]) < 170 else x["text"][:165].rsplit(" ", 1)[0] + " …"
        print(f"{x['nr']:4}  {x['wann'][:16] if x['wann'] > '1971' else 'früher':16}  {ART.get(x['art'], x['art'])}{': ' + wo if wo else ''}\n      {t}")
    if not treffer:
        print("Dazu finde ich nichts." if a.text else "Das Tagebuch ist noch leer.")
        return 0
    print(f"\n{len(treffer)} von {alle}." if alle > len(treffer) else "", end="\n" if alle > len(treffer) else "")
    if any(x["plan"] for x in treffer):
        print("Einen alten Schnitt zurückholen: monk erinnere --zurueckholen NR")
    return 0


def melde_an(neu):
    x = neu("erinnere", erinnere, "Im Tagebuch suchen: was habe ich wann mit monk gemacht?")
    x.add_argument("text", nargs="*", help='z. B. "Drehbank schwarzweiß", "gestern", "Dezember". Ohne Text: das Neueste')
    x.add_argument("--anzahl", type=int, default=12)
    x.add_argument("--lang", action="store_true", help="Texte nicht kürzen")
    x.add_argument("--zurueckholen", type=int, metavar="NR", help="einen alten Schnitt wieder als neueste Fassung anlegen")
    x.add_argument("--einlesen", action="store_true", help="alle bekannten Projekte noch einmal nach Fassungen durchsehen")
