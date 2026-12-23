"""Musik: Schläge, Takteins, Lautstärkeverlauf."""
import hashlib
import json
import warnings

import numpy as np

from . import MonkFehler
from .ff import ffmpeg

SR = 22050


def lade(pfad, sr=SR, kanaele=1):
    roh = ffmpeg("-i", pfad, "-map", "0:a:0", "-ac", kanaele, "-ar", sr, "-f", "f32le", "-", roh=True)
    x = np.frombuffer(roh, np.float32)
    if len(x) < sr * kanaele:
        raise MonkFehler(f"Musikdatei ist leer oder zu kurz: {pfad}")
    return x if kanaele == 1 else x.reshape(-1, kanaele)


def analysiere(pfad, ablage=None):
    st = pfad.stat()
    if ablage is not None:
        f = ablage / f"musik_{hashlib.sha1(f'2|{pfad}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()[:16]}.json"
        if f.exists():
            return json.loads(f.read_text())
    import librosa
    y = lade(pfad)
    dauer = len(y) / SR
    hop = 256
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        an = librosa.onset.onset_strength(y=y, sr=SR, hop_length=hop, aggregate=np.median)
        tempo, schlaege = librosa.beat.beat_track(onset_envelope=an, sr=SR, hop_length=hop, trim=False)
        tief = librosa.onset.onset_strength(S=librosa.power_to_db(
            librosa.feature.melspectrogram(y=y, sr=SR, hop_length=hop, fmax=160, n_mels=12)), sr=SR, hop_length=hop)
        laut = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    zeit = librosa.frames_to_time(schlaege, sr=SR, hop_length=hop)
    bpm = float(np.atleast_1d(tempo)[0])
    sicher = True
    if len(zeit) < 8:      # Fläche, Rauschen, Sprache: festes Raster ist besser als erfundene Schläge
        bpm, sicher = 120.0, False
        zeit = np.arange(0, dauer, .5)
    # Raster nach vorn und hinten bis an die Ränder fortsetzen
    ab = float(np.median(np.diff(zeit)))
    vorn = np.arange(zeit[0] - ab, 0, -ab)[::-1]
    hinten = np.arange(zeit[-1] + ab, dauer, ab)
    zeit = np.concatenate([vorn, zeit, hinten])
    # Takteins: Phase mit dem stärksten Bass-Einsatz (4/4 angenommen)
    fr = np.clip(librosa.time_to_frames(zeit, sr=SR, hop_length=hop), 0, len(tief) - 1)
    kraft = np.array([tief[max(0, i - 3):i + 4].max() for i in fr]) + .5 * np.array([an[max(0, i - 3):i + 4].max() for i in fr])
    phase = int(np.argmax([np.mean(kraft[p::4]) if len(kraft[p::4]) else 0 for p in range(4)]))
    # Energie je Takt, geglättet über vier Takte
    db = 20 * np.log10(np.maximum(laut, 1e-5))
    grenzen = np.append(zeit[phase::4], dauer)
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
    energie = np.full(len(glatt), .5) if o - u < 2.5 else np.clip((glatt - u) / (o - u), 0, 1)
    e = {"dauer": round(dauer, 3), "bpm": round(bpm, 1), "takt_sicher": sicher,
         "schlaege": np.round(zeit, 4).tolist(), "phase": phase,
         "takt_ab": np.round(grenzen[:-1], 3).tolist(), "energie": np.round(energie, 3).tolist()}
    if ablage is not None:
        ablage.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(e))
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
    eins = [t for t in m["schlaege"][m["phase"]::4] if t + dauer <= m["dauer"]] or [0.0]

    def wert(s):
        x = [energie_bei(m, s + dauer * k / 24) for k in range(24)]
        return np.mean(x[8:20]) + .5 * (np.mean(x[8:20]) - np.mean(x[:5])) + (.1 if s < 2 else 0)
    return float(max(eins, key=wert))


def ohne_musik(dauer):
    zeit = np.arange(0, dauer + .5, .5)
    return {"dauer": dauer, "bpm": 120.0, "takt_sicher": False, "schlaege": zeit.tolist(), "phase": 0,
            "takt_ab": zeit[::4].tolist(), "energie": [.4] * len(zeit[::4])}
