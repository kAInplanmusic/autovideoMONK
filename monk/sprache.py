"""Sprache zu Text auf dem eigenen Rechner: faster-whisper (MIT), Modell Whisper small (MIT). Kein Ton verlässt den Rechner.

Freiwilliges Zusatzpaket: bash install.sh --sprache. Liefert zu jedem Wort die Zeit, daraus entstehen Untertitel und der Schnitt nach Worten.
"""
import importlib.util
import os
import re
from pathlib import Path

import numpy as np

from . import MonkFehler
from .ff import Restzeit, ffmpeg_zahlen

SR = 16000
REPO, STAND = "Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120"
DATEIEN = {"config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828", "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
           "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab", "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"}
GROESSE = 486e6
STUECK_S, SUCHE_S = 1200, 60            # länger als 20 Minuten hört Whisper nicht am Stück, sonst braucht es Gigabytes. Geschnitten wird in der letzten Minute, wo es am ruhigsten ist
FEHLT = "Zum Mitschreiben auf diesem Rechner fehlt das Sprachpaket. Einmal im Ordner autovideoMONK ausführen: bash install.sh --sprache"
# Whisper lässt Füllwörter gern weg. Wer sie herausschneiden will, muss wissen, wo sie sind: Der Vorspann zeigt, dass sie mitgeschrieben werden sollen.
VORSPANN = {"de": "Ähm, also, äh, ich, hm, ich wollte, ähm, sagen.", "en": "Um, so, uh, I, hmm, I wanted, um, to say."}


def da():
    return importlib.util.find_spec("faster_whisper") is not None


def ordner():
    from .sehen import Augen
    return Path(os.environ.get("MONK_SPRACHMODELL") or Augen.ordner().parent / "whisper-small")


class Ohr:
    """Hält das geladene Modell für alle Clips"""

    def __init__(self, melde=print):
        if not da():
            raise MonkFehler(FEHLT)
        from faster_whisper import WhisperModel
        from .sehen import hole
        ort = ordner()
        if not all((ort / f).exists() for f in DATEIEN):
            hole(REPO, STAND, DATEIEN, ort, GROESSE, "Spracherkennung", melde)
        self.modell = WhisperModel(str(ort), device="cpu", compute_type="int8", cpu_threads=min(8, os.cpu_count() or 2))

    def hoere(self, x, sprache="de", fort=lambda s: None):
        """x: Ton, 16 kHz, eine Spur -> [{von, bis, text, worte: [[von, bis, Wort]]}]"""
        teile, _ = self.modell.transcribe(x, language=None if sprache == "auto" else sprache, word_timestamps=True, vad_filter=True,
                                          vad_parameters={"min_silence_duration_ms": 400, "speech_pad_ms": 200},
                                          condition_on_previous_text=False, initial_prompt=VORSPANN.get(sprache))
        aus = []
        for t in teile:
            fort(t.end)
            worte = [[round(float(w.start), 2), round(float(w.end), 2), w.word.strip()] for w in t.words or [] if w.word.strip()]
            if worte and not _erfunden(t):
                aus.append({"von": worte[0][0], "bis": max(worte[-1][1], worte[0][0] + .05), "text": re.sub(r"\s+", " ", t.text).strip(), "worte": worte})
        return aus


def _erfunden(t):
    """Bei Musik und Stille erfindet Whisper Sätze wie „Untertitel der Amara.org-Community“."""
    return bool(re.search(r"amara\.org|untertitel(?:ung)? (?:der|des|im auftrag|von)|copyright wdr|zdf,? 20\d\d", t.text, re.I)) or t.no_speech_prob > .7 and t.avg_logprob < -.8


def ton(clip, ab=0, dauer=None):
    """Tonspur eines Clips als Zahlenreihe, 0 ist der Anfang des Bildes"""
    # wie in rendern.ton: Beginnt der Ton später als das Bild, steht vorn Stille
    return ffmpeg_zahlen("-copyts", "-ss", ab, *(["-t", dauer] if dauer else []), "-i", clip.pfad, "-map", f"0:a:{clip.info.get('tonspur', 0)}",
                 "-af", f"asetpts=PTS-{clip.info.get('start', 0) + ab:.6f}/TB,aresample={SR}:async=1:first_pts=0", "-ac", 1, "-ar", SR, "-f", "f32le", "-")


def _pause(x):
    """Wo sich x teilen lässt, ohne ein Wort zu zerschneiden: Mitte der ruhigsten halben Sekunde im letzten Stück"""
    h = SR // 20
    ab = max(0, len(x) - SUCHE_S * SR)
    n = (len(x) - ab) // h
    laut = np.convolve(np.sqrt((x[ab:ab + n * h].reshape(n, h) ** 2).mean(1)), np.ones(10) / 10, "valid")
    return ab + (int(laut.argmin()) + 5) * h


def schreibe_mit(clip, ohr, sprache="de", melde=print):
    rest = Restzeit(max(1, round(clip.info["dauer"])), melde)
    dauer, ab, aus = clip.info["dauer"], 0.0, []
    while True:
        weiter = dauer - ab > STUECK_S * 1.25
        x = ton(clip, ab, STUECK_S if weiter else None)
        weiter = weiter and len(x) > (STUECK_S - 1) * SR          # sonst ist der Ton früher zu Ende als das Bild
        ende = _pause(x) if weiter else len(x)
        for z in ohr.hoere(x[:ende], sprache, lambda s: rest.stand(min(round(ab + s), round(dauer)), f"{clip.name} zu {min(100, (ab + s) * 100 / max(1, dauer)):.0f} % gehört")):
            aus.append({**z, "von": round(z["von"] + ab, 2), "bis": round(z["bis"] + ab, 2), "worte": [[round(a + ab, 2), round(b + ab, 2), w] for a, b, w in z["worte"]]} if ab else z)
        if not weiter:
            return aus
        ab += ende / SR
