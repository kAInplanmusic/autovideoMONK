"""Sichtet alle Clips einmal: Szenen, Schärfe, Helligkeit, Bewegung, Wackeln, Bildinhalt. Danach aus dem Cache."""
import hashlib
import json
import math
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import BadZipFile
from zlib import error as ZlibFehler

import cv2
import numpy as np

from . import MonkFehler, begleit, bibliothek as bib, eckdaten
from .ff import Restzeit, ffmpeg, ffmpeg_mit_stand, sonde
from .projekt import fest
from .sehen import ETIKETTEN

STAND = 6          # erhöhen, wenn sich die Sichtung ändert: alter Cache wird dann verworfen
RASTER_FPS = 25
STOSS = .14         # so lange wird je Stützpunkt entpackt, genug für Bewegung und Wackeln
PUNKTE = 1800       # so oft schaut monk bei viel Material höchstens hin, sonst dauert das Sichten Stunden
SCHRITTE = tuple(x / 2 for x in range(1, 13))       # mögliche Abstände in Sekunden
LESER = max(2, min(4, (os.cpu_count() or 2) // 2))
WECHSEL = .5       # ab diesem Anteil geänderter Bildfläche wird genau nachgesehen. Gemessen: Mensch läuft durchs Bild bis 0,38, Schnitt ab 0,81
RAND = 0.12        # Sicherheitsabstand zu Szenengrenzen in Sekunden


@dataclass
class Clip:
    pfad: Path
    name: str
    info: dict
    szenen: list
    t: np.ndarray                 # Messzeitpunkte
    schaerfe: np.ndarray
    hell: np.ndarray
    bewegung: np.ndarray
    wackeln: np.ndarray
    kontrast: np.ndarray
    farbe: np.ndarray
    vek: np.ndarray = field(default=None)
    worte: list = field(default_factory=list)           # (von, bis, Text): Beschreibung und Gesprochenes, siehe wissen.py
    gesprochen: list = field(default_factory=list)
    merkmale: dict = field(default=None)      # siehe bibliothek.merkmale
    tafel: np.ndarray = field(default=None)   # Messpunkte mit Texttafel statt gefilmtem Bild
    ablage: Path = field(default=None)        # Datei der Sichtung, daneben liegen kamera.py und personen.py ihre Messwerte ab
    kamera: dict = field(default=None)        # siehe kamera.arten, erst auf Nachfrage gemessen
    gesichter: tuple = field(default=None)    # siehe personen.py, ebenso


def _schluessel(p):
    """Kennung einer Datei, siehe eckdaten.abdruck"""
    return hashlib.sha1(f"{STAND}|{eckdaten.abdruck(p)}".encode()).hexdigest()[:20]


def _schluessel_frueher(p):
    """Kennung aus 0.1.0. Fällt mit Version 0.5.0 weg, dann wird Altes einmal neu gesichtet."""
    return hashlib.sha1(f"{STAND}|{eckdaten.frueher(p)}".encode()).hexdigest()[:20]


def _schluessel_alt(p):
    """Kennung von vor 0.1.0. Fällt mit Version 0.5.0 weg."""
    s = p.stat()
    return hashlib.sha1(f"{STAND}|{p}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest()[:20]


def kennungen(projekt, p):
    """Die heutige Kennung zuerst, dann die von früher, wenn sie nur auf diese eine Datei passt."""
    if projekt.doppelt is None:
        projekt.doppelt = eckdaten.doppelte([*projekt.videos(), *projekt.bilder()])
    return _schluessel(p), *([] if eckdaten.frueher(p) in projekt.doppelt else [_schluessel_frueher(p)])


def gesichtet(projekt, p, schritte=SCHRITTE):
    """Vorhandene Sichtungsdatei zu einem Video oder None. Legt nichts an."""
    ort = projekt.eigen / "cache" / "sicht"
    return next((d for k in (*kennungen(projekt, p), _schluessel_alt(p)) for x in schritte if (d := ort / f"{k}_{x}.npz").exists()), None)


def _ablage(projekt, p, schritt):
    """(Datei, Schrittweite). Was schon gesichtet ist, bleibt gültig, auch wenn heute eine andere Schrittweite gewählt würde."""
    ziel = lambda x: projekt.pfad("cache", "sicht", f"{_schluessel(p)}_{x}.npz")
    for x in (x for x in SCHRITTE if x <= max(2, 2 * schritt)):         # viel gröber als gewünscht zählt nicht, etwa wenn das meiste Material inzwischen weg ist
        if not ziel(x).exists() and (alt := gesichtet(projekt, p, [x])):
            alt.replace(ziel(x))        # aus einer älteren Version übernehmen
        if ziel(x).exists():
            return ziel(x), x
    return ziel(schritt), schritt


def _schrittweiten(infos):
    """Wie dicht jeder Clip angesehen wird. Je mehr Material, desto größer der Abstand, aber nie unter vier Blicke je Clip."""
    fein = {p: .5 if i["dauer"] < 6 else 1.0 for p, i in infos}
    mal = min(6, math.ceil(sum(i["dauer"] / fein[p] for p, i in infos) / PUNKTE))
    if os.environ.get("MONK_GRUENDLICH") == "1":
        mal = min(mal, 2)
    return {p: max(fein[p], math.floor(2 * min(fein[p] * mal, i["dauer"] / 4)) / 2) for p, i in infos}


def _bewegung(proxy, n_erwartet):
    """Je Proxybild: Bildänderung und ruckartige Kamerabewegung."""
    cap, vor, diff, sx, sy = cv2.VideoCapture(str(proxy)), None, [], [], []
    while True:
        ok, b = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, (160, max(16, round(160 * g.shape[0] / g.shape[1]))), interpolation=cv2.INTER_AREA)
        if vor is None:
            diff.append(0.0), sx.append(0.0), sy.append(0.0)
        else:
            diff.append(float(cv2.absdiff(g, vor).mean()))
            (dx, dy), guete = cv2.phaseCorrelate(vor.astype(np.float32), g.astype(np.float32))
            gut = guete > .15 and abs(dx) < 25 and abs(dy) < 25
            sx.append(dx if gut else 0.0), sy.append(dy if gut else 0.0)
        vor = g
    cap.release()
    if not diff:
        return np.zeros(max(1, n_erwartet)), np.zeros(max(1, n_erwartet))
    # Wackeln = Richtungswechsel der Kamerabewegung, ein ruhiger Schwenk zählt nicht
    ruck = np.abs(np.diff(sx, prepend=sx[0])) + np.abs(np.diff(sy, prepend=sy[0]))
    return np.array(diff), ruck


def _szenen(proxy, dauer):
    from scenedetect import AdaptiveDetector, detect
    liste = detect(str(proxy), AdaptiveDetector(min_scene_len=8))
    grenzen = [0.0] + [a.frame_num / RASTER_FPS for a, _ in liste[1:]] + [dauer]
    return [[round(a, 3), round(b, 3)] for a, b in zip(grenzen, grenzen[1:]) if b - a > .3] or [[0.0, dauer]]


def _stoss(spur, behaelter, ab, bis, mass, dreh):
    """Entpackt ab einem Vollbild bis zur Zeit bis und liefert [(Zeit, Bild)]. Teuer ist das Entpacken, nicht das Springen."""
    basis = spur.time_base
    null = spur.start_time or 0
    behaelter.seek(round(float(ab / basis)) + null, stream=spur, backward=True)      # abrunden landet ein Vollbild zu früh
    aus = []
    for bild in behaelter.decode(spur):
        z = float((bild.pts - null) * basis) if bild.pts is not None else 0
        if z > bis + 1e-4:
            break
        if z >= ab - 1e-4 and (not aus or z - aus[-1][0] > .03):       # 60 Bilder je Sekunde: jedes zweite reicht
            b, h = mass if dreh % 180 == 0 else mass[::-1]
            x = bild.to_ndarray(format="rgb24", width=b, height=h, interpolation="AREA")
            aus.append((z, np.ascontiguousarray(np.rot90(x, dreh // 90)) if dreh else x))
    return aus


def _grob_fein(pfad, info, schritt, fort=lambda x: None, leser=LESER):
    """Erst grob, dann fein: springt von Vollbild zu Vollbild und entpackt nur dort ein paar Bilder.

    Kameras speichern meist jede Sekunde ein Vollbild, alles dazwischen sind Unterschiede dazu. Nur wo sich zwei
    Stützpunkte deutlich unterscheiden, wird der Abschnitt dazwischen ganz entpackt und der Schnitt genau gesucht.
    None, wenn die Vollbilder zu weit auseinander liegen: dann lohnt es nicht.
    """
    try:
        import av
    except ImportError:
        return None
    d, dreh = info["dauer"], info.get("dreh", 0)
    hoch = lambda b: max(2, round(b * info["hoehe"] / max(1, info["breite"]) / 2) * 2)
    with av.open(str(pfad)) as f:
        s = f.streams.video[0]
        null, basis = s.start_time or 0, float(s.time_base)
        voll = np.array(sorted(e.timestamp for e in s.index_entries if e.is_keyframe and not e.is_discard), float)
        if len(voll) < 2:
            return None
        # Das Verzeichnis nennt die Entpackzeit, gesprungen wird nach Anzeigezeit. Der Abstand ist über die Datei gleich.
        voll = (voll - voll[0] + next(f.decode(s)).pts - null) * basis
    voll = voll[(voll >= -1e-3) & (voll < d)]
    if len(voll) < 2 or np.diff(np.append(voll, d)).max() > (10 if schritt >= 3 else 1.6 * max(1.0, schritt)):
        return None
    punkte = [voll[0]]
    for z in voll[1:]:
        if z - punkte[-1] >= schritt * .75:
            punkte.append(z)

    def hole(stuecke, werte, von, bis, genau=True):
        """Ein Leser je Rechenkern, jeder mit eigenem Entpacker: bei kurzen Stücken schneller als ein Entpacker mit vielen Kernen"""
        n, da = min(leser, len(stuecke)), []

        def eins(s, f, x):
            w = werte(_stoss(s, f, *x, dreh))
            da.append(1)
            fort(von + (bis - von) * len(da) / len(stuecke))
            return w

        def lies(k):
            with av.open(str(pfad)) as f:
                s = f.streams.video[0]
                s.codec_context.thread_type, s.codec_context.thread_count = "NONE", 1
                if not genau:           # für den Vergleich reicht das Bild ohne Kantenglättung, spart ein Zehntel
                    s.codec_context.options = {"skip_loop_filter": "all"}
                return [eins(s, f, x) for x in stuecke[k::n]]        # nur Messwerte behalten, nie die großen Bilder
        with ThreadPoolExecutor(n) as pool:
            teile = list(pool.map(lies, range(n)))
        return [teile[i % n][i // n] for i in range(len(stuecke))]

    def messe(b):
        return (b[0][0], _messwerte(b[0][1]), cv2.resize(b[0][1], (16, 9), interpolation=cv2.INTER_AREA), *_regung(b)) if b else None
    proben = [x for x in hole([(z, z + STOSS, (480, hoch(480))) for z in punkte], messe, 0, .8) if x]
    if len(proben) < 2:
        return None
    # Fein: nur Abschnitte, an deren Enden deutlich Verschiedenes zu sehen ist
    def anders(reihe):
        return [(a, b) for a, b in zip(reihe, reihe[1:]) if (cv2.absdiff(a[1], b[1]).max(2) > 12).mean() > WECHSEL]
    lagen = anders([(x[0], x[2]) for x in proben])
    # Bei großem Abstand erst die Vollbilder dazwischen ansehen, statt viele Sekunden ganz zu entpacken
    mitten = [z for a, b in lagen for z in voll if a[0] + .05 < z < b[0] - .05]
    if mitten:
        neu = hole([(z, z, (160, hoch(160))) for z in mitten], lambda b: (b[0][0], cv2.resize(b[0][1], (16, 9), interpolation=cv2.INTER_AREA)) if b else None, .8, .9, False)
        neu = sorted((x for x in neu if x), key=lambda x: x[0])
        lagen = [y for a, b in lagen for y in anders([a, *(x for x in neu if a[0] < x[0] < b[0]), b])]
    alle = [0.0]
    for g in sorted(x for stueck in (hole([(a[0], b[0] + STOSS, (320, hoch(320))) for a, b in lagen], _schnitte, .9, 1, False) if lagen else []) for x in stueck):
        if g - alle[-1] > .3:
            alle.append(g)
    alle.append(d)
    return proben, [[round(a, 3), round(b, 3)] for a, b in zip(alle, alle[1:]) if b - a > .3] or [[0.0, d]]


def _schnitte(bilder):
    """Genaue Schnittstellen in einem kurzen, voll entpackten Stück. Regel wie AdaptiveDetector in PySceneDetect:
    ein Sprung zählt nur, wenn er mindestens dreimal so groß ist wie die Änderung drumherum (Schwenks zählen nicht)."""
    hsv = [cv2.cvtColor(x, cv2.COLOR_RGB2HSV).astype(np.int16) for _, x in bilder]
    w = [float(np.abs(a - b).mean()) for a, b in zip(hsv, hsv[1:])]
    aus = []
    for i, x in enumerate(w):
        um = w[max(0, i - 2):i] + w[i + 1:i + 3]
        if x >= 15 and um and x >= 3 * max(np.mean(um), 1e-5) and (not aus or bilder[i + 1][0] - aus[-1] >= .3):
            aus.append(bilder[i + 1][0])
    return aus


def _regung(stoss):
    """Bildänderung und Ruckeln aus den paar Bildern eines Stützpunkts, umgerechnet auf den Bildabstand des genauen Verfahrens"""
    diff, sx, sy = [], [], []
    klein = [(z, cv2.resize(cv2.cvtColor(x, cv2.COLOR_RGB2GRAY), (160, max(16, round(160 * x.shape[0] / x.shape[1]))), interpolation=cv2.INTER_AREA)) for z, x in stoss]
    for (za, a), (zb, b) in zip(klein, klein[1:]):
        k = 1 / RASTER_FPS / max(zb - za, 1e-3)
        diff.append(float(cv2.absdiff(b, a).mean()) * min(k, 1.5))
        (dx, dy), guete = cv2.phaseCorrelate(a.astype(np.float32), b.astype(np.float32))
        gut = guete > .15 and abs(dx) < 25 and abs(dy) < 25
        sx.append(dx * k if gut else 0.0), sy.append(dy * k if gut else 0.0)
    if len(diff) < 2:
        return (diff or [0.0])[0], 0.0
    return float(np.median(diff)), float(np.mean(np.abs(np.diff(sx)) + np.abs(np.diff(sy))))


def _sichte(pfad, info, schritt, fort=lambda x: None, leser=LESER):
    """fort: bekommt laufend, welcher Anteil geschafft ist"""
    try:
        gf = _grob_fein(pfad, info, schritt, fort, leser) if os.environ.get("MONK_GRUENDLICH") != "1" else None
    except Exception:           # ungewöhnliche Datei: das gründliche Verfahren kommt mit fast allem zurecht
        gf = None
    if gf:
        proben, szenen = gf
        t, werte, _, bewegung, wackeln = zip(*proben)
        return _werte(np.array(t), werte, szenen, bewegung, wackeln)
    d = info["dauer"]
    with tempfile.TemporaryDirectory() as tmp:
        proxy, roh = Path(tmp) / "p.mp4", Path(tmp) / "b.rgb"
        b = 480
        h = max(2, round(b * info["hoehe"] / max(1, info["breite"]) / 2) * 2)
        ffmpeg_mit_stand(lambda n: fort(min(.9, .9 * n / RASTER_FPS / d)), "-v", "error", "-i", pfad, "-filter_complex",
               f"[0:v:0]setpts=PTS-STARTPTS,split=2[x][y];[x]fps={RASTER_FPS},scale=320:-2[p];"
               f"[y]fps=1/{schritt}:round=up:start_time=0,scale={b}:{h}:flags=area[q]",
               "-map", "[p]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p", proxy,
               "-map", "[q]", "-f", "rawvideo", "-pix_fmt", "rgb24", roh)
        n = roh.stat().st_size // (b * h * 3)
        if not n:
            raise MonkFehler("keine Bilder lesbar")
        werte = [_messwerte(np.fromfile(roh, np.uint8, b * h * 3, offset=i * b * h * 3).reshape(h, b, 3)) for i in range(n)]
        diff, ruck = _bewegung(proxy, int(d * RASTER_FPS))
        szenen = _szenen(proxy, d)
    t = np.arange(n) * schritt

    def fenster(w, zeit, f):
        i = int(zeit * RASTER_FPS)
        x = w[max(0, i - 8):i + 18]
        return float(f(x)) if len(x) else 0.0
    return _werte(t, werte, szenen, [fenster(diff, z, np.median) for z in t], [fenster(ruck, z, np.mean) for z in t])


def _messwerte(bild):
    g = cv2.cvtColor(bild, cv2.COLOR_RGB2GRAY)
    return dict(schaerfe=cv2.Laplacian(g, cv2.CV_64F).var(), hell=g.mean(), kontrast=g.std(), farbe=bild.reshape(-1, 3).mean(0),
                klein=cv2.resize(bild, (224, 224), interpolation=cv2.INTER_AREA))


def _werte(t, werte, szenen, bewegung, wackeln):
    return dict(szenen=szenen, t=t, bewegung=np.array(bewegung), wackeln=np.array(wackeln),
                **{k: np.stack([w[k] for w in werte]) for k in werte[0]})


def _vektoren(augen, bilder, fort=lambda x: None):
    """Rechnet nur Bilder, die sich vom letzten berechneten sichtbar unterscheiden. Spart bei ruhigen Aufnahmen viel Zeit."""
    klein = np.stack([cv2.resize(b, (16, 16), interpolation=cv2.INTER_AREA).astype(np.int16) for b in bilder])
    nimm, von = [0], [0]
    for i in range(1, len(klein)):
        if np.abs(klein[i] - klein[nimm[-1]]).max() > 14:
            nimm.append(i)
        von.append(len(nimm) - 1)
    aus = []
    for i in range(0, len(nimm), 32):
        aus.append(augen.bilder(bilder[nimm[i:i + 32]]))
        fort(min(1, (i + 32) / len(nimm)))
    return np.concatenate(aus)[von]


class _Voraus:
    """Sichtet die nächsten Clips schon, während der aktuelle noch verarbeitet wird. Hält nie mehr als eine Handvoll im Speicher."""

    def __init__(self, auftraege):
        self.n = max(1, min(4, (os.cpu_count() or 2) // 3))
        self.pool, self.rest, self.laufend, self.anteil = ThreadPoolExecutor(self.n), list(auftraege), {}, {}
        self.leser = LESER if len(self.rest) > 1 else max(LESER, min(8, os.cpu_count() or 2))      # ein einzelner Film bekommt alle Kerne

    def hole(self, p, fort=lambda x: None):
        while self.rest and len(self.laufend) <= self.n:
            a = self.rest.pop(0)
            self.laufend[a[0]] = self.pool.submit(_sichte, *a, lambda x, q=a[0]: self.anteil.__setitem__(q, x), self.leser)
        f = self.laufend.pop(p)
        while not wait([f], 2).done:
            fort(self.anteil.get(p, 0))
        return f.result()

    def ende(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


def _aus_cache(ablage):
    try:
        with np.load(ablage) as z:
            return {k: z[k] for k in z.files}
    except (OSError, ValueError, EOFError, KeyError, BadZipFile, ZlibFehler):
        return None


def _fotos_gewuenscht(projekt):
    try:
        return bool(projekt.plan_laden()["auftrag"].get("fotos"))
    except (MonkFehler, KeyError, AttributeError):
        return False


def _mit_fotos(projekt, infos, probleme, melde):
    from .plan import dreissiger
    fps = 30 if not infos or np.mean([dreissiger(i["fps"]) for _, i in infos]) > .5 else 25       # wie das fertige Video, sonst ruckelt die Fahrt
    liste, p = bib.fotos(projekt, fps, melde)
    probleme += p
    return [(v, {**sonde(v), "foto": True, "original": q, "tags": t}) for q, v, t in liste]


def einlesen(projekt, augen=None, melde=print, fotos=None, nur_gesichtet=False):
    """Liefert (clips, probleme). Bereits gesichtete Dateien kommen aus dem Cache.

    fotos: Fotos als kurze Clips dazunehmen. None: nur wenn es keine Videos gibt oder die letzte Fassung welche benutzt.
    nur_gesichtet: neue Dateien auslassen, für die schnelle Suche über viele Projekte."""
    dateien, unlesbar = projekt.videos(), projekt.unlesbar         # gleich merken, jede weitere Suche füllt die Liste neu
    projekt.doppelt = eckdaten.doppelte([*dateien, *projekt.bilder()])
    eckdaten.lade(projekt, dateien)
    infos, probleme = [], [f"{n}: Dateiname in alter Kodierung, übersprungen. Bitte die Datei einmal umbenennen." for n in unlesbar]
    for p in dateien:
        if p.suffix.lower() == ".lrv":
            if not bib.kleine_kopie(p, dateien):
                probleme.append(f"{projekt.rel(p)}: Das ist nur die kleine Vorschau der Kamera, das große Video dazu fehlt im Ordner")
            continue
        i = sonde(p)
        warum = bib.grund(p, i)
        if not warum:
            lang = bib.ende(projekt, p, i)
            if lang < i["dauer"] and lang < .5:
                warum = "Die Datei ist abgeschnitten, es sind keine Bilder angekommen. Bitte noch einmal kopieren"
            elif lang < i["dauer"]:
                probleme.append(f"{projekt.rel(p)}: abgeschnitten, nur die ersten {lang:.0f} von {i['dauer']:.0f} s sind da. Ich nutze, was da ist")
                i["dauer"] = lang
        if warum:
            probleme.append(f"{projekt.rel(p)}: {warum}, übersprungen")
        else:
            i["tags"] = {**(i.get("tags") or {}), **begleit.lies(p)}
            if begleit.verlangsamt(i):
                i["ton"] = False            # auch der Ton ist gedehnt, das will niemand hören
            infos.append((p, i))
    if not nur_gesichtet:
        eckdaten.sichere(projekt, dateien)
    if fotos or fotos is None and projekt.bilder() and (not infos or _fotos_gewuenscht(projekt)):
        infos += _mit_fotos(projekt, infos, probleme, melde)
    if not infos:
        raise MonkFehler("\n".join(["Keine der Videodateien ist lesbar:" if dateien else f"Keine Videos in {projekt.wurzel} gefunden."] + probleme))
    clips, schritte = [], _schrittweiten(infos)
    ablagen = {}
    for p, _ in infos:
        ablagen[p], schritte[p] = _ablage(projekt, p, schritte[p])
    if nur_gesichtet:
        infos = [(p, i) for p, i in infos if ablagen[p].exists()]
    voraus = _Voraus((p, i, schritte[p]) for p, i in infos if not ablagen[p].exists())
    try:
        _lies_clips(projekt, augen, melde, infos, schritte, ablagen, voraus, clips, probleme)
    finally:
        voraus.ende()
    if not clips:
        raise MonkFehler("Kein Clip konnte gesichtet werden:\n" + "\n".join(probleme))
    from . import wissen
    wissen.lade(projekt, clips)
    bib.merke_projekt(projekt.wurzel)
    return clips, probleme


def _aufwand(info, augen):
    """Grobes Gewicht eines Clips fürs Schätzen: Entpacken wächst mit den Bildpunkten, das Bildmodell nur mit der Dauer. Verhältnis gemessen."""
    return info["dauer"] * (3.5 * info["breite"] * info["hoehe"] / 1e6 + (20 if augen is not None else 1))


def _lege_ab(ablage, d):
    tmp = ablage.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **d)
    fest(tmp)
    tmp.replace(ablage)


def _ansage(infos, offen, schritte, melde):
    """Vor dem Sichten sagen, was kommt. Bei wenig Material nichts."""
    dauer = sum(i["dauer"] for p, i in infos if p in offen)
    if dauer < 120:
        return
    melde(f"{len(offen)} neue {'Clips' if len(offen) > 1 else 'Datei'}, zusammen {dauer / 60:.0f} Minuten. Beim ersten Mal sehe ich mir alles an, danach geht es schnell. "
          "Abbrechen schadet nicht, Fertiges bleibt gemerkt.")
    weit = max(schritte[p] for p in offen)
    if weit > 2:
        abstand = f"{weit:g}".replace(".", ",")
        melde(f"Das ist viel Material, deshalb schaue ich nur alle {abstand} Sekunden hin. Genauer, aber viel langsamer: MONK_GRUENDLICH=1 vor den Befehl schreiben.")


def _lies_clips(projekt, augen, melde, infos, schritte, ablagen, voraus, clips, probleme):
    offen = {p: _aufwand(i, augen) for p, i in infos if not ablagen[p].exists()}
    rest = Restzeit(sum(offen.values()), melde)
    _ansage(infos, offen, schritte, melde)
    for nr, (p, i) in enumerate(infos, 1):
        ablage, lag_vor = ablagen[p], p not in voraus.laufend and not any(a[0] == p for a in voraus.rest)
        d, name = _aus_cache(ablage) if lag_vor else None, projekt.rel(i.get("original") or p)
        neu, vor = d is None, rest.fertig
        lesen = _aufwand(i, None) / _aufwand(i, augen)              # Anteil des Entpackens, der Rest ist das Bildmodell

        def stand(x, p=p, name=name, vor=vor):
            rest.stand(vor + x * offen.get(p, 0), f"{name} zu {x * 100:.0f} % angesehen")
        if neu:
            melde(f"[{nr}/{len(infos)}] sichte {name} ({i['dauer']:.0f} s)" + (f", {rest.text()}" if rest.text() else ""))
            try:
                d = _sichte(p, i, schritte[p]) if lag_vor else voraus.hole(p, lambda x: stand(x * lesen))      # lag vor, war aber beschädigt: neu
            except MonkFehler as f:
                probleme.append(f"{name}: Beim Entpacken gescheitert, die Datei ist beschädigt ({str(f).splitlines()[-1][:120]}), übersprungen")
                rest.fertig = vor + offen.get(p, 0)
                continue
            d["szenen"] = np.array(d["szenen"], float)
        if augen is not None and "vek" not in d:
            if neu and len(d["t"]) > 200:
                _lege_ab(ablage, d)         # langer Film: Nach einem Abbruch muss nur noch das Bildmodell ran
            d["vek"] = _vektoren(augen, d["klein"], lambda x: stand(lesen + x * (1 - lesen)))
            neu = True
        if neu:
            _lege_ab(ablage, d)
            rest.fertig = vor + offen.get(p, 0)
        clips.append(Clip(p, name, i, d["szenen"].tolist(), d["t"], d["schaerfe"], d["hell"],
                          d["bewegung"], d["wackeln"], d["kontrast"], d["farbe"], d.get("vek") if augen is not None else None))
        clips[-1].ablage = ablage
        clips[-1].merkmale = bib.merkmale(clips[-1], d["klein"])
        clips[-1].tafel = _tafeln(clips[-1], d["klein"])


def als_zeitlupe(info):
    """Mit hoher Bildrate gefilmt. fps ist hier Bilderzahl durch echte Zeit, nicht der Wert aus dem Dateikopf."""
    return info["fps"] >= 95 or begleit.verlangsamt(info) is not None


def _schriftzeilen(g):
    """Zeilen aus mindestens fünf ähnlich hohen Zeichen auf einer Linie: [(links, oben, rechts, unten)]. g: Graubild, 360 hoch"""
    aus = []
    for art in (cv2.MORPH_TOPHAT, cv2.MORPH_BLACKHAT):          # helle Schrift, dunkle Schrift
        for groesse in (9, 21):
            t = cv2.morphologyEx(g, art, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (groesse, groesse)))
            # Die zweite Stufe trennt Buchstaben mit Schatten. Kurz oder dunkel sind dort fast nur Menschenreihen und Fahnen
            for grenze, zeichen in ((45, 5), (90, 8))[:2 if art == cv2.MORPH_TOPHAT else 1]:
                _, _, st, _ = cv2.connectedComponentsWithStats((t > grenze).astype(np.uint8), connectivity=8)
                z = sorted(tuple(int(v) for v in q) for q in st[1:] if 6 <= q[3] <= g.shape[0] * .3 and .08 * q[3] <= q[2] <= 3.5 * q[3] and q[4] >= max(10, .18 * q[2] * q[3]))
                frei = list(range(len(z))) if len(z) < 2000 else []
                while frei:
                    reihe = [z[frei.pop(0)]]
                    while True:
                        x, y, w, h, _ = reihe[-1]
                        hoch = float(np.median([q[3] for q in reihe]))
                        n = next((k for k in frei if -.45 * hoch <= z[k][0] - (x + w) <= .9 * hoch and abs(z[k][1] + z[k][3] - y - h) <= .22 * hoch and .55 <= z[k][3] / hoch <= 1.6), None)
                        if n is None:
                            break
                        frei.remove(n)
                        reihe.append(z[n])
                    if len(reihe) < zeichen:
                        continue
                    q = np.array(reihe, float)
                    grund = q[:, 1] + q[:, 3]
                    lage = np.polyfit(q[:, 0], grund, 1)
                    krumm = np.median(np.abs(np.polyval(lage, q[:, 0]) - grund))
                    form = q[:, 2] / q[:, 3]                    # Zaunlatten sind schmal und alle gleich, Buchstaben nicht
                    if np.median(form) >= .3 and form.std() >= .1 and krumm <= .08 * np.median(q[:, 3]) + .6 and q[:, 3].std() < .3 * q[:, 3].mean() and abs(lage[0]) < .12:
                        aus.append((q[:, 0].min(), q[:, 1].min(), (q[:, 0] + q[:, 2]).max(), grund.max()))
    return aus


def _einfarbig(bild):
    """Anteil der größten genau einfarbigen Fläche. Schwarze Balken am Rand zählen nicht mit. Gefilmtes hat immer etwas Rauschen."""
    leer = lambda x, achse: (x.max(achse).astype(int) - x.min(achse)).max(-1) <= 6
    y, x = np.flatnonzero(~leer(bild, 1)), np.flatnonzero(~leer(bild, 0))
    if not len(y) or not len(x):
        return 0.0
    b = bild[y[0]:y[-1] + 1, x[0]:x[-1] + 1].reshape(-1, 3).astype(int)
    stufe = (b // 4) @ (4096, 64, 1)
    farbe = np.median(b[stufe == np.bincount(stufe).argmax()], axis=0)
    return float((np.abs(b - farbe).max(1) <= 2).mean())


def _tafeln(clip, klein):
    """Messpunkte, an denen eine Texttafel steht: große einfarbige Fläche und dazu eine Zeile Schrift. Nachthimmel und Feuerwerk haben keine Schrift."""
    da = np.zeros(len(clip.t), bool)
    if clip.info.get("foto"):
        return da
    flach = np.flatnonzero([_einfarbig(k) > .2 for k in klein])
    for teil in np.split(flach, np.flatnonzero(np.diff(flach) > 1) + 1) if len(flach) else []:
        for i in dict.fromkeys((teil[len(teil) // 2], teil[0], teil[-1])):          # drei Bilder je Abschnitt reichen
            try:
                roh = ffmpeg("-ss", clip.t[i], "-i", clip.pfad, "-map", "0:v:0", "-frames:v", 1, "-vf", "scale=640:360:flags=area,format=gray", "-f", "rawvideo", "-", roh=True)
            except MonkFehler:
                continue
            if len(roh) == 640 * 360 and _schriftzeilen(np.frombuffer(roh, np.uint8).reshape(360, 640)):
                da[teil] = True
                break
    return da


def schrift(bilder):
    """Eingeblendete Schrift: Zeilen, die in den meisten Bildern (Graustufen, 360 hoch) etwa an derselben Stelle stehen. [(links, rechts, Luft)] als Anteil der Breite.
    Luft: So viel kann an den Rändern übersehen sein, etwa ein Buchstabe.
    Lieber eine übersehen als eine erfunden: Zäune und Menschenmengen sehen auf einem einzelnen Bild auch nach Schrift aus."""
    if len(bilder) < 2:
        return []
    alle = [_schriftzeilen(np.asarray(b, np.uint8)) for b in bilder]
    gleich = lambda a, b: min(a[2], b[2]) - max(a[0], b[0]) > .3 * min(a[2] - a[0], b[2] - b[0]) and abs(a[1] + a[3] - b[1] - b[3]) < 8
    da = [z for zeilen in alle for z in zeilen if sum(any(gleich(z, x) for x in andere) for andere in alle) >= max(2, .6 * len(alle))]
    breite, aus = bilder[0].shape[1], []
    for x0, y0, x1, y1 in sorted(da):           # Bruchstücke einer Zeile zusammenfassen
        luft = 1.2 * (y1 - y0)
        n = next((a for a in aus if abs(a[2] - (y0 + y1) / 2) < .6 * (y1 - y0) and x0 - 2 * luft <= a[1]), None)
        if n:
            n[1], n[3] = max(n[1], x1), max(n[3], luft)
        else:
            aus.append([x0, x1, (y0 + y1) / 2, luft])
    return [tuple(float(v) / breite for v in (a, b, luft)) for a, b, _, luft in aus]


def ausschnitt(clip, ab, dauer, ziel):
    return bildlage(clip, ab, dauer, ziel)[0]


def bildlage(clip, ab, dauer, ziel):
    """(Waagerechte Lage des Bildausschnitts, ganzes Bild zeigen?), wenn die Quelle breiter als das Ziel ist. Lage: 0 links, 1 rechts."""
    return bildweg(clip, ab, dauer, ziel)[:2]


def _weg(x, w, fest):
    """Läuft das Motiv aus dem festen Ausschnitt hinaus, wandert der Ausschnitt mit: [[Anteil der Szene, Lage]]. None, wenn er besser stehen bleibt.
    x: Bilder klein und grau, w: Breite des Ausschnitts, fest: seine Lage, wenn er steht"""
    b, n = x.shape[2], len(x)
    if n < 6 or b - w < 4:
        return None
    ab = np.abs(x - np.median(x, axis=0))
    ab = np.maximum(0, ab - np.median(ab, axis=(1, 2), keepdims=True) - 6).sum(1)            # je Bild und Spalte
    kraft = ab.sum(1)
    da = kraft > max(40, .15 * np.median(kraft[kraft > 0]) if (kraft > 0).any() else 40)
    if da.mean() < .7:
        return None
    spalten, orte = np.arange(b), np.arange(n)
    mitte = np.array([(p * spalten).sum() / max(1e-6, p.sum()) for p in ab])
    mitte = np.interp(orte, orte[da], mitte[da])
    breit = max(1.0, n / 7)
    kern = np.exp(-.5 * (np.arange(-n, n + 1) / breit) ** 2)
    glatt = np.convolve(np.pad(mitte, n, mode="edge"), kern / kern.sum(), "valid")[:n]
    lage = np.clip(glatt - w / 2, 0, b - w)
    drin = lambda l: float(np.mean([p[int(round(a)):int(round(a)) + w].sum() / max(1e-6, p.sum()) for p, a in zip(ab[da], l[da])]))
    steht, geht = drin(np.full(n, fest * (b - w))), drin(lage)
    strecke = np.abs(np.diff(lage)).sum()
    hektisch = np.abs(np.diff(mitte)).sum() > 3 * max(1, np.ptp(mitte)) or strecke > 1.6 * max(1, np.ptp(lage))
    if hektisch or geht < steht + .15 or geht < .6 or np.ptp(lage) < .08 * b:
        return None
    return [[round(k / 8, 3), round(float(np.interp(k / 8 * (n - 1), orte, lage) / (b - w)), 3)] for k in range(9)]


def bildweg(clip, ab, dauer, ziel):
    """(Lage, ganzes Bild zeigen?, Weg des Ausschnitts oder None)

    Folgt dem, was sich vor dem ruhigen Hintergrund bewegt. Bewegt sich alles (Kameraschwenk), bleibt es bei der Mitte.
    Eingeblendete Schrift soll ganz zu sehen sein oder gar nicht. Ist eine Zeile breiter als der Ausschnitt, bleibt das Bild ganz.
    """
    quelle = clip.info["breite"] / max(1, clip.info["hoehe"])
    if quelle < ziel * 1.12:
        return .5, False, None
    h, H = 54, 360
    b, B = max(8, round(h * quelle / 2) * 2), max(8, round(H * quelle / 2) * 2)
    dauer = max(dauer, .4)
    try:
        roh = ffmpeg("-ss", ab, "-t", dauer, "-i", clip.pfad, "-map", "0:v:0", "-vf",
                     f"fps={min(6, 90 / dauer):.4f},scale={B}:{H}:flags=area,format=gray", "-f", "rawvideo", "-", roh=True)
    except MonkFehler:
        return .5, False, None
    gross = np.frombuffer(roh, np.uint8)
    gross = gross[:len(gross) // (B * H) * B * H].reshape(-1, H, B)
    if len(gross) < 2:
        return .5, False, None
    anteil = ziel / quelle                      # so viel der Breite bleibt sichtbar
    zeilen = schrift([gross[i] for i in sorted({round(k * (len(gross) - 1) / 6) for k in range(7)})])
    if any(r - l > anteil for l, r, _ in zeilen):
        return .5, True, None
    x = np.stack([cv2.resize(g, (b, h), interpolation=cv2.INTER_AREA) for g in gross]).astype(np.float32)
    abw = np.abs(x - np.median(x, axis=0)).mean(0) + np.abs(np.diff(x, axis=0)).mean(0)
    spalten = np.maximum(0, abw - np.median(abw) - 1.5).sum(0)
    w = max(1, round(h * ziel))
    lage = np.linspace(0, 1, max(1, b - w + 1))
    if spalten.sum() < 25 or (abw > 6).mean() > .6:         # nichts oder alles bewegt sich
        if not zeilen:
            return .5, False, None
        wert = -.25 * np.abs(lage - .5)
    else:
        summe = np.convolve(spalten, np.ones(w), "valid") / spalten.sum()
        # unter gleich guten Lagen die, in der das Geschehen mittig liegt
        schwer = (np.arange(b) * spalten).sum() / spalten.sum()
        wert = summe - .25 * np.abs(np.arange(len(summe)) + w / 2 - schwer) / b
    geschnitten = np.zeros(len(lage), bool)
    for l, r, luft in zeilen:
        luft = min(luft, (anteil - (r - l)) / 2)
        l, r = max(0., l - luft), min(1., r + luft)
        links = lage * (1 - anteil)
        drin, halb = (links <= l + .005) & (r <= links + anteil + .005), (links < r) & (l < links + anteil)
        geschnitten |= halb & ~drin
    steht = round(float(lage[np.argmax(wert - .2 * geschnitten)]), 3)
    return steht, False, _weg(x, w, steht) if not zeilen else None      # das Geschehen geht vor, sonst fiele neben einem Werbeschild der Mensch heraus


def etiketten(clips, augen, n=4):
    """Was ist drin? Kurzbeschreibung je Clip, damit auch reine Textmodelle Bescheid wissen."""
    if augen is None or any(c.vek is None for c in clips):
        return {c.name: [] for c in clips}
    T = augen.texte(ETIKETTEN)
    alle = np.concatenate([c.vek for c in clips]) @ T.T
    mitte = alle.mean(0) if len(clips) > 3 else 0
    aus = {}
    for c in clips:
        s = np.sort(c.vek @ T.T, axis=0)[-max(1, len(c.vek) // 3):].mean(0)
        wert = s + .5 * (s - mitte)
        aus[c.name] = [ETIKETTEN[i] for i in np.argsort(-wert)[:n] if s[i] > max(.06, .6 * s.max())]
    return aus


def speichere_uebersicht(projekt, clips, tags):
    p = projekt.pfad("material.json")
    p.write_text(json.dumps([{"datei": c.name, "dauer_s": round(c.info["dauer"], 1), "szenen": len(c.szenen),
                              "ton": c.info["ton"], "format": f"{c.info['breite']}x{c.info['hoehe']}",
                              "bilder_je_s": round(c.info["fps"], 2), "als_zeitlupe_gefilmt": als_zeitlupe(c.info),
                              "zu_sehen": tags.get(c.name, []), **mehr} for c, mehr in zip(clips, bib.uebersicht(clips, tags))], ensure_ascii=False, indent=1), encoding="utf-8")
    return p
