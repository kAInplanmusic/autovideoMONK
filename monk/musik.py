"""Musik: Schläge, Takteins, Lautstärkeverlauf."""
import contextlib
import fcntl
import hashlib
import json
import os
import warnings
from pathlib import Path

import numpy as np

from . import MonkFehler
from .ff import ffmpeg, ffmpeg_zahlen, tonspur
from .projekt import fest, schreibe_json

SR = 22050


def lade(pfad, sr=SR, kanaele=1, ab=None, anzahl=None, filter=""):
    """Ton als Zahlen. Mit ab und anzahl nur dieser Ausschnitt: Eine Stunde Musik belegt sonst über ein Gigabyte. filter: weitere FFmpeg-Filter für diesen Ausschnitt."""
    if ab is not None:
        roh = ffmpeg("-i", pfad, "-map", f"0:a:{tonspur(pfad)}", "-af", f"aformat=flt:{sr}:{'mono' if kanaele == 1 else 'stereo'},atrim=start_sample={ab}:end_sample={ab + max(1, anzahl)}{filter}",
                     "-ac", kanaele, "-ar", sr, "-f", "f32le", "-", roh=True)
        x = np.frombuffer(roh, np.float32)
        return x if kanaele == 1 else x.reshape(-1, kanaele)
    x = ffmpeg_zahlen("-i", pfad, "-map", f"0:a:{tonspur(pfad)}", "-ac", kanaele, "-ar", sr, "-f", "f32le", "-")
    if len(x) < sr * kanaele:
        raise MonkFehler(f"Musikdatei ist leer oder zu kurz: {pfad}")
    return x if kanaele == 1 else x.reshape(-1, kanaele)


def _aus_ablage(f):
    """Gespeicherte Analyse, oder None wenn sie fehlt oder nur halb geschrieben wurde."""
    try:
        e = json.loads(f.read_text())
        return e if {"dauer", "bpm", "takt_sicher", "schlaege", "phase", "takt_ab", "energie"} <= set(e) else None
    except (OSError, ValueError, TypeError):
        return None


@contextlib.contextmanager
def _allein():
    """librosa übersetzt beim ersten Mal Teile von sich und legt sie ab. Tun das zwei Läufe zugleich, ist die Ablage kaputt und jeder
    weitere Lauf stürzt ab. Deshalb eine eigene Ablage, und immer nur einer rechnet."""
    ort = Path(os.environ.setdefault("NUMBA_CACHE_DIR", str(Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "autovideomonk" / "numba")))
    try:
        ort.mkdir(parents=True, exist_ok=True)
        f = open(ort / ".sperre", "a")
    except OSError:                 # nichts zu schreiben, dann legt auch librosa nichts ab
        yield
        return
    with f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _mel(y, hop, *arten, n=2048, block=8192):
    """Mel-Spektren in Stücken gerechnet: gleich wie librosa am ganzen Lied, braucht aber bei einer Stunde nicht über 2 GB."""
    import librosa
    y = np.pad(y, n // 2)
    filter_ = [librosa.filters.mel(sr=SR, n_fft=n, **a) for a in arten]
    teile = [[] for _ in arten]
    for i in range(0, 1 + (len(y) - n) // hop, block):
        z = np.abs(librosa.stft(y[i * hop:(i + block - 1) * hop + n], n_fft=n, hop_length=hop, center=False)) ** 2
        for t, f in zip(teile, filter_):
            t.append(f @ z)
    return [np.concatenate(t, axis=1) for t in teile]


def _harmonie(y, hop):
    """Wie stark jeder der zwölf Töne klingt, in Stücken gerechnet"""
    import librosa
    return np.concatenate([librosa.feature.chroma_stft(y=y[i:i + SR * 60 + 2048], sr=SR, hop_length=hop, center=False) for i in range(0, max(1, len(y) - 2048), SR * 60 // hop * hop)], 1)


def _je_schlag(x, zeit, dauer, hop):
    """Mittel der Spalten von x zwischen je zwei Schlägen"""
    g = np.clip(np.round(np.append(zeit, dauer) * SR / hop).astype(int), 0, x.shape[1])
    return np.stack([x[:, a:max(a + 1, b)].mean(1) if a < x.shape[1] else np.zeros(len(x)) for a, b in zip(g, g[1:])])


def _aufbau(v, lang=4):
    """Der Aufbau des Lieds aus dem Vergleich jedes Takts mit jedem anderen. Je Takt: Kommt das, was hier beginnt, noch einmal (1 = genau so)? Beginnt hier etwas Neues?"""
    n = len(v)
    if n < 3 * lang:
        return [0.0] * n, [0.0] * n
    gleich, wieder, neu = v @ v.T, np.zeros(n), np.zeros(n)
    for i in range(n):
        weg = [float(np.mean([gleich[i + k, j + k] for k in range(lang) if i + k < n and j + k < n])) for j in range(n) if abs(i - j) >= lang and min(n - i, n - j) >= 2]
        wieder[i] = max(weg, default=0)
        if 1 <= i < n:
            a, b = v[max(0, i - lang):i].mean(0), v[i:i + lang].mean(0)
            neu[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return np.clip(wieder, 0, 1).round(3).tolist(), np.clip(neu, 0, 1).round(3).tolist()


def _norm(x, spiel=1e-9):
    """Abstand zum Mittel, ohne Ausreißer. spiel: Schwankungen darunter sind Zufall und werden nicht aufgeblasen."""
    mitte = np.median(x)
    return np.clip((x - mitte) / max(x.std(), spiel), -2.5, 2.5)


def _auf_den_bass(zeit, tief, hop):
    """Bei Techno rastet die Erkennung gern auf der Hi-Hat zwischen den Schlägen ein. Sitzt der Bass klar in der Mitte, rücken alle Schläge dorthin."""
    mitte = (zeit[:-1] + zeit[1:]) / 2
    stark = lambda t: np.mean([tief[max(0, i - 3):i + 4].max() for i in np.clip(np.round(t * SR / hop).astype(int), 0, len(tief) - 1)])
    return mitte if stark(mitte) > BASS_DANEBEN * max(stark(zeit), 1e-6) else zeit


BASS_DANEBEN = 1.6      # gemessen: richtig liegende Lieder bis 1.12, um einen halben Schlag verschobene ab 1.97
DREI_VORSPRUNG = .06    # so viel deutlicher muss sich jeder dritte Schlag wiederholen als jeder vierte. Gemessen: Walzer ab +.12, andere Lieder bis +.02. Im Zweifel gelten vier


def _takt(kraft, klang):
    """(Schläge je Takt, Nummer der ersten Eins). Die Eins hat oft den kräftigsten Bass, und dort wechselt die Harmonie:
    Klingen Schlag 1 und 3 gleich laut, entscheidet das."""
    n = len(kraft)
    v = klang - klang.mean(1, keepdims=True)
    v = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-6)
    wechsel = np.full(n, np.nan)        # Am Rand gibt es nichts zu vergleichen
    for i in range(1, n - 1):
        a, b = v[max(0, i - 2):i].sum(0), v[i:i + 2].sum(0)
        wechsel[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6)
    wechsel[np.isnan(wechsel)] = np.nanmedian(wechsel) if n > 2 else 0
    a = _norm(kraft) + _norm(wechsel, .15)
    gleich = lambda k: float(np.mean([np.corrcoef(a[:-j], a[j:])[0, 1] for j in (k, 2 * k, 3 * k)])) if n >= 6 * k and a.std() > 1e-9 else 0.0
    je = 3 if n >= 24 and gleich(3) > max(.15, gleich(4) + DREI_VORSPRUNG) else 4
    return je, int(np.argmax([a[p::je].mean() if len(a[p::je]) else -9 for p in range(je)]))


def einsen(m):
    """Nummern der Schläge, auf denen ein Takt beginnt"""
    return m["eins"] if m.get("eins") else list(range(m["phase"], len(m["schlaege"]), m.get("je_takt", 4)))


def _einszeiten(m):
    return [m["schlaege"][i] for i in einsen(m)]


def taktlage(m):
    """(Platz im Takt, Schläge dieses Takts, Nummer des Takts) je Schlag. Bei mehreren Songs kann sich die Taktart mittendrin ändern."""
    e, n = einsen(m), len(m["schlaege"])
    if not e:
        return [(i % 4, 4, i // 4) for i in range(n)]
    lang = [b - a for a, b in zip(e, e[1:])] or [m.get("je_takt", 4)]
    aus = [((i - e[0]) % lang[0], lang[0], -1) for i in range(min(e[0], n))]
    for k, a in enumerate(e):
        z = lang[min(k, len(lang) - 1)]
        aus += [(i - a, z, k) for i in range(a, e[k + 1] if k + 1 < len(e) else n)]
    return aus


def analysiere(pfad, ablage=None, rand=False):
    """rand=True: auch Beginn und Ende des hörbaren Teils. Das fehlt in Analysen aus älteren Versionen."""
    st = pfad.stat()
    if ablage is not None:      # ohne Ordner im Schlüssel: gilt weiter, wenn die Platte woanders hängt
        name = lambda x: ablage / f"musik_{hashlib.sha1(x.encode()).hexdigest()[:16]}.json"
        f, alt = name(f"3|{pfad.name}|{st.st_size}|{st.st_mtime_ns // 2_000_000_000}"), name(f"2|{pfad}|{st.st_size}|{st.st_mtime_ns}")
        if not f.exists() and alt.exists():         # alter Name, fällt mit Version 0.5.0 weg
            alt.replace(f)
        e = _aus_ablage(f)
        if e and "je_takt" in e and "wieder" in e and (not rand or "hoerbar" in e):       # ohne je_takt oder wieder: aus einer älteren Fassung
            return e
    y = lade(pfad)
    dauer = len(y) / SR
    hop = 256
    with _allein(), warnings.catch_warnings():
        import librosa
        warnings.simplefilter("ignore")
        breit, bass = _mel(y, hop, {}, {"fmax": 160, "n_mels": 12})
        an = librosa.onset.onset_strength(S=librosa.power_to_db(breit), sr=SR, hop_length=hop, aggregate=np.median)
        tempo, schlaege = librosa.beat.beat_track(onset_envelope=an, sr=SR, hop_length=hop, trim=False)
        tief = librosa.onset.onset_strength(S=librosa.power_to_db(bass), sr=SR, hop_length=hop)
        laut = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
        harm = _harmonie(y, 512)
    zeit = librosa.frames_to_time(schlaege, sr=SR, hop_length=hop)
    bpm = float(np.atleast_1d(tempo)[0])
    sicher = True
    if len(zeit) < 8:      # Fläche, Rauschen, Sprache: festes Raster ist besser als erfundene Schläge
        bpm, sicher = 120.0, False
        zeit = np.arange(0, dauer, .5)
    if sicher:
        zeit = _auf_den_bass(zeit, tief, hop)
    # Raster nach vorn und hinten bis an die Ränder fortsetzen
    ab = float(np.median(np.diff(zeit)))
    vorn = np.arange(zeit[0] - ab, 0, -ab)[::-1]
    hinten = np.arange(zeit[-1] + ab, dauer, ab)
    zeit = np.concatenate([vorn, zeit, hinten])
    fr = np.clip(librosa.time_to_frames(zeit, sr=SR, hop_length=hop), 0, len(tief) - 1)
    kraft = np.array([tief[max(0, i - 3):i + 4].max() for i in fr]) + .5 * np.array([an[max(0, i - 3):i + 4].max() for i in fr])
    je_takt, phase = _takt(kraft, _je_schlag(harm, zeit, dauer, 512))
    # Energie je Takt, geglättet über vier Takte
    db = 20 * np.log10(np.maximum(laut, 1e-5))
    grenzen = np.append(zeit[phase::je_takt], dauer)
    if grenzen[0] > 0:
        grenzen = np.insert(grenzen, 0, 0.0)
    takte = []
    for a, b in zip(grenzen, grenzen[1:]):
        x = db[int(a * SR / hop):max(int(a * SR / hop) + 1, int(b * SR / hop))]
        takte.append(float(np.mean(x)) if len(x) else -100.0)
    takte = np.array(takte)
    glatt = np.array([np.median(takte[max(0, i - 1):i + 3]) for i in range(len(takte))])
    hoerbar = glatt[glatt > glatt.max() - 35]
    u, o = np.percentile(hoerbar, [10, 90])
    da = np.flatnonzero(db > np.percentile(db, 95) - 35) * hop / SR
    energie = np.full(len(glatt), .5) if o - u < 2.5 else np.clip((glatt - u) / (o - u), 0, 1)
    farbe, ton = _je_schlag(librosa.power_to_db(breit, top_db=50), grenzen[:-1], dauer, hop), _je_schlag(harm, grenzen[:-1], dauer, 512)
    farbe = (farbe - farbe.mean(0)) / (farbe.std(0) + np.median(farbe.std(0)) + 3)
    ton = ton - ton.mean(1, keepdims=True)
    bild = np.hstack([x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-6) for x in (farbe, ton)]) / 2 ** .5
    wieder, neu = _aufbau(bild)
    e = {"dauer": round(dauer, 3), "hoerbar": [round(float(da[0]), 3), round(min(dauer, float(da[-1])), 3)] if len(da) else [0.0, round(dauer, 3)], "bpm": round(bpm, 1), "takt_sicher": sicher,
         "schlaege": np.round(zeit, 4).tolist(), "phase": phase, "je_takt": je_takt,
         "takt_ab": np.round(grenzen[:-1], 3).tolist(), "energie": np.round(energie, 3).tolist(), "wieder": wieder, "neu": neu}
    if ablage is not None:
        ablage.mkdir(parents=True, exist_ok=True)
        schreibe_json(f, e)
    return e


def energie_bei(m, t):
    i = int(np.searchsorted(m["takt_ab"], t + 1e-6)) - 1
    return m["energie"][max(0, min(i, len(m["energie"]) - 1))]


def stufe(e):
    return "ruhig" if e < .34 else "laut" if e > .67 else "mittel"


def bester_start(m, dauer):
    """Ausschnitt, der auf einer Takteins beginnt und sich steigert: ruhiger Einstieg, kräftige zweite Hälfte."""
    if m["dauer"] - dauer < 1:
        return 0.0
    eins = [t for t in _einszeiten(m) if t + dauer <= m["dauer"]] or [0.0]

    def wert(s):
        x = [energie_bei(m, s + dauer * k / 24) for k in range(24)]
        return np.mean(x[8:20]) + .5 * (np.mean(x[8:20]) - np.mean(x[:5])) + (.1 if s < 2 else 0)
    return float(max(eins, key=wert))


def hoehepunkt(m, ab, dauer):
    """Sekunde im Video, an der die Musik am deutlichsten loslegt: Nach diesem Takt ist sie laut, davor war sie es nicht. None: Sie bleibt gleich.
    Unter ähnlich starken Stellen zählt die, an der ein neuer Teil beginnt, der im Lied wiederkommt. Das ist meistens der Refrain, ein einzelner lauter Takt ist es nicht.
    Nicht im ersten Drittel, sonst wäre das Beste zu früh vorbei, und nicht ganz am Schluss."""
    if not m.get("takt_sicher") or dauer < 8:
        return None
    e, takt = lambda t: energie_bei(m, min(max(t, 0), m["dauer"])), 240 / m["bpm"]
    zeiten, sprung, wert = [x - ab for x in m["takt_ab"]], [], []
    leer = [0.0] * len(zeiten)
    wieder, neu = (m[k] if len(m.get(k) or []) == len(zeiten) else leer for k in ("wieder", "neu"))
    for t, w, u in zip(zeiten, wieder, neu):
        danach, davor = (np.mean([e(ab + t + z * takt * k) for k in (.5, 1.5, 2.5)]) for z in (1, -1))
        sprung.append(float(danach - davor))
        wert.append(float(danach - davor + .3 * danach + .5 * w + .3 * u))
    # nur wo der Sprung am größten ist, nicht einen Takt daneben. Die Energie ist geglättet, zwei Takte können deshalb fast gleichauf liegen
    da = [i for i, t in enumerate(zeiten) if .3 * dauer <= t <= .9 * dauer and sprung[i] >= max(.2, max(sprung[max(0, i - 1):i + 2]) - .05)]
    return zeiten[max(da, key=lambda i: wert[i])] if da else None


def ohne_musik(dauer):
    zeit = np.arange(0, dauer + .5, .5)
    return {"dauer": dauer, "bpm": 120.0, "takt_sicher": False, "schlaege": zeit.tolist(), "phase": 0,
            "takt_ab": zeit[::4].tolist(), "energie": [.4] * len(zeit[::4])}


# --- Mehrere Songs -----------------------------------------------------------
FOLGE_SR = 48000
AUSKLANG = .35      # so lange klingt der alte Song nach dem Übergang noch aus
VORLAUF = .5        # so lange blendet der neue vor seiner Eins ein
MIN_SONG = 8.0      # kürzer lohnt kein Song


def plane_folge(daten, dauer, alle=False, ab=None):
    """Welcher Song von wo bis wo läuft, damit dauer gefüllt ist. daten: Analysen in Reihenfolge.

    Gewechselt wird immer auf der Eins: eine Eins des alten Songs fällt auf die erste Eins des neuen. alle=True spielt die Songs
    aus und nimmt nur so viele, wie das Video braucht. Sonst kommt jeder Song vor und bekommt einen gleichen Anteil.
    Liefert [(Nummer des Songs, ab, bis)] in Songzeit.
    """
    eins = _einszeiten
    kopf = lambda m: next((t for t in eins(m) if t >= m["hoerbar"][0] - .05), 0.0)
    n = len(daten) if alle else max(1, min(len(daten), int(dauer // MIN_SONG)))
    anteile, uebrig = [1e9] * n, dauer
    if not alle:        # kurze Songs geben ihren Rest an die langen ab
        for i, k in enumerate(sorted(range(n), key=lambda k: daten[k]["hoerbar"][1] - kopf(daten[k]))):
            anteile[k] = min(daten[k]["hoerbar"][1] - kopf(daten[k]), uebrig / (n - i))
            uebrig -= anteile[k]
    aus, rest = [], dauer
    for k, m in enumerate(daten[:n]):
        ende, fest_ab = m["hoerbar"][1], k == 0 and ab is not None
        von = max(0.0, min(ab, m["dauer"] - MIN_SONG)) if fest_ab else kopf(m) if k else m["hoerbar"][0] if m["hoerbar"][0] > .3 else 0.0
        letzter = k == n - 1 or alle and ende - von >= rest
        soll = rest if letzter else min(anteile[k], ende - von)
        if alle and not letzter and soll > 2 * MIN_SONG:       # der nächste Song soll nicht nur ein paar Sekunden bekommen
            soll = min(soll, rest - MIN_SONG)
        if not alle and not fest_ab and ende - von > soll + 1:      # Ausschnitt, der auf der Eins beginnt und sich steigert
            von = bester_start(m, soll)
        if letzter:
            aus.append((k, round(von, 4), round(min(m["dauer"], von + rest), 4)))
            break
        punkte = [t for t in eins(m) if von + 1 < t <= ende + .05]
        if punkte:
            bis = next((t for t in punkte if t >= von + soll - .05), punkte[-1])
            aus.append((k, round(von, 4), bis))
            rest -= bis - von
    return aus


def _klangbild(pfad, m):
    """Ein Vektor je Schlag: Klangfarbe und Harmonie, damit sich Stellen im Lied vergleichen lassen"""
    y, hop = lade(pfad), 512
    with _allein(), warnings.catch_warnings():
        import librosa
        warnings.simplefilter("ignore")
        mel = librosa.power_to_db(_mel(y, hop, {"n_mels": 40})[0], top_db=50)         # was niemand hört, darf auch nicht zählen
        harm = _harmonie(y, hop)
    n = min(mel.shape[1], harm.shape[1])
    a, b = (_je_schlag(x[:, :n], m["schlaege"], m["dauer"], hop) for x in (mel, harm))
    a = (a - a.mean(0)) / (a.std(0) + np.median(a.std(0)) + 3)            # Bereiche, in denen nur Rauschen schwankt, zählen weniger
    b = b - b.mean(1, keepdims=True)
    return np.hstack([a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-6), 1.2 * b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-6)])


SPRUNG_GUT = .88        # echte Wiederholungen liegen über .94, nur ähnliche Stellen unter .82


def kuerze(pfad, m, dauer, spiel=2.5):
    """Lied so kürzen, dass es mit seinem echten Ende aufhört: [(von, bis), (von, bis)] und wie ähnlich die Sprungstellen klingen (0 bis 1).

    Gesprungen wird von Takteins zu Takteins, dorthin, wo es ringsum am ähnlichsten klingt. None: Es gibt nichts zu kürzen oder keinen klaren Takt."""
    schluss = min(m["dauer"], m["hoerbar"][1] + .8)
    kopf = m["hoerbar"][0] if m["hoerbar"][0] > .3 else 0.0
    if schluss - kopf <= dauer + spiel or not m["takt_sicher"] or dauer < 8:
        return None
    v, eins = _klangbild(pfad, m), np.array(einsen(m))
    t = np.asarray(m["schlaege"])
    norm = (v * v).sum(1)
    best = None
    anfaenge = [kopf] + [float(t[i]) for i in eins if kopf + 1 < t[i] < schluss - dauer][:40]
    for i in eins[2:]:
        for j in eins:
            if j <= i + 3 or j + 8 > len(t):
                continue
            rest = schluss - t[j]
            if rest < 5 or rest > dauer - 3:
                continue
            for ab in anfaenge:
                lang = t[i] - ab + rest
                if t[i] - ab < 3 or abs(lang - dauer) > spiel:
                    continue
                a, b = np.arange(-6, 6) + i, np.arange(-6, 6) + j
                gut = (a >= 0) & (b < len(t))
                gleich = float(((v[a[gut]] * v[b[gut]]).sum(1) / np.sqrt(norm[a[gut]] * norm[b[gut]])).mean())
                wert = gleich - .02 * abs(lang - dauer) - (.05 if ab != kopf else 0)
                if best is None or wert > best[0]:
                    best = wert, gleich, [(round(ab, 4), round(float(t[i]), 4)), (round(float(t[j]), 4), round(schluss, 4))]
    return (best[2], best[1]) if best else None


def verbinde(stuecke, ziel, ablage=None):
    """Baut aus den Stücken [(Datei, ab, bis)] eine Musikdatei und liefert die gemeinsame Analyse. Vorhandenes wird benutzt."""
    if ziel.exists() and ziel.stat().st_size:
        e = _aus_ablage(ziel.with_suffix(".json"))
        if e:
            return e
    e = {"schlaege": [], "phase": 0, "eins": [], "takt_ab": [], "energie": [], "wieder": [], "neu": [], "uebergaenge": [], "takt_sicher": True, "ab": 0.0}
    pos, daten = 0, [analysiere(f, ablage) for f, *_ in stuecke]
    laengen = [round((bis - ab) * FOLGE_SR) for _, ab, bis in stuecke]
    mix = np.zeros((sum(laengen), 2), np.float32)
    pegel0 = None
    for k, ((f, ab, bis), m, n) in enumerate(zip(stuecke, daten, laengen)):
        bei = pos / FOLGE_SR
        schlag = [(i, t) for i, t in enumerate(m["schlaege"]) if ab - .001 <= t < bis - .02]
        if k == 0 and schlag:
            e["je_takt"], e["bpm"] = m.get("je_takt", 4), m["bpm"]
            e["phase"] = (m["phase"] - schlag[0][0]) % e["je_takt"]
        nr = set(einsen(m))
        e["eins"] += [len(e["schlaege"]) + j for j, (i, _) in enumerate(schlag) if i in nr]
        e["schlaege"] += [round(t - ab + bei, 4) for _, t in schlag]
        e["takt_sicher"] &= m["takt_sicher"]
        e["takt_ab"].append(round(bei, 3)), e["energie"].append(energie_bei(m, ab)), e["wieder"].append(0.0), e["neu"].append(0.0)
        for t, x, w, u in zip(m["takt_ab"], m["energie"], m["wieder"], m["neu"]):
            if ab + .02 < t < bis - .02:
                e["takt_ab"].append(round(t - ab + bei, 3)), e["energie"].append(x), e["wieder"].append(w), e["neu"].append(u)
        if k:
            e["uebergaenge"].append(round(bei, 4))
        x = lade(f, FOLGE_SR, 2)
        pegel = _pegel(x)
        pegel0 = pegel0 or pegel
        vor = min(round(VORLAUF * FOLGE_SR), round(ab * FOLGE_SR), pos) if k else 0
        nach = round(AUSKLANG * FOLGE_SR) if k < len(stuecke) - 1 else 0
        a = round(ab * FOLGE_SR)
        y = x[a - vor:a + n + nach].copy()
        y = y[:len(mix) - (pos - vor)]
        del x
        y *= min(4.0, max(.25, pegel0 / pegel))         # gleiche Lautheit, sonst springt sie am Übergang
        if vor:
            y[:vor] *= np.sin(np.linspace(0, np.pi / 2, vor, dtype=np.float32))[:, None]
        r = max(0, len(y) - vor - n)
        if r:
            y[-r:] *= np.cos(np.linspace(0, np.pi / 2, r, dtype=np.float32))[:, None]
        mix[pos - vor:pos - vor + len(y)] += y
        pos += n
    e["dauer"] = round(pos / FOLGE_SR, 3)
    e.setdefault("bpm", daten[0]["bpm"])
    spitze = float(np.abs(mix).max())
    if spitze > .98:
        mix *= .98 / spitze
    ziel.parent.mkdir(parents=True, exist_ok=True)
    roh, tmp = ziel.with_suffix(".f32"), ziel.with_name("tmp_" + ziel.name)
    try:
        mix.tofile(roh)
        del mix
        ffmpeg("-v", "error", "-f", "f32le", "-ar", FOLGE_SR, "-ac", 2, "-i", roh, "-c:a", "flac", "-sample_fmt", "s16", tmp)
        fest(tmp)
        tmp.replace(ziel)
    finally:
        roh.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)
    schreibe_json(ziel.with_suffix(".json"), e)
    return e


def _pegel(x):
    """Lautheit der lauten Hälfte, leise Einleitungen zählen nicht."""
    n = FOLGE_SR // 2
    y = np.array([np.sqrt(np.mean(np.square(x[i:i + n]))) for i in range(0, max(1, len(x) - n), n)])
    return max(1e-4, float(np.sqrt(np.mean(np.square(np.sort(y)[len(y) // 2:])))))


def folgename(stuecke):
    """Gleiche Stücke, gleicher Name: beim nächsten Rendern liegt die Datei schon da."""
    x = "|".join(f"{f.name};{f.stat().st_size};{ab:.4f};{bis:.4f}" for f, ab, bis in stuecke)
    return f"folge_{hashlib.sha1(('1|' + x).encode()).hexdigest()[:12]}.flac"
