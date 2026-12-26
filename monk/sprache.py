"""Sprache zu Text auf dem eigenen Rechner: faster-whisper (MIT), Modell Whisper small (MIT). Kein Ton verlässt den Rechner.

Freiwilliges Zusatzpaket: bash install.sh --sprache. Liefert zu jedem Wort die Zeit, daraus entstehen Untertitel und der Schnitt nach Worten.
"""
import importlib.util
import os
import re
from pathlib import Path

import numpy as np

from . import MonkFehler
from .ff import Restzeit, ffmpeg

SR = 16000
REPO, STAND = "Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120"
DATEIEN = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]
GROESSE = 486e6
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
    roh = ffmpeg("-v", "error", "-copyts", "-ss", ab, *(["-t", dauer] if dauer else []), "-i", clip.pfad, "-map", f"0:a:{clip.info.get('tonspur', 0)}",
                 "-af", f"asetpts=PTS-{clip.info.get('start', 0) + ab:.6f}/TB,aresample={SR}:async=1:first_pts=0", "-ac", 1, "-ar", SR, "-f", "f32le", "-", roh=True)
    return np.frombuffer(roh, np.float32)


def schreibe_mit(clip, ohr, sprache="de", melde=print):
    rest = Restzeit(max(1, round(clip.info["dauer"])), melde)
    return ohr.hoere(ton(clip), sprache, lambda s: rest.stand(min(round(s), round(clip.info["dauer"])), f"{clip.name} zu {min(100, s * 100 / max(1, clip.info['dauer'])):.0f} % gehört"))
