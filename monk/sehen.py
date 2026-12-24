"""Bildverständnis: SigLIP 2 (Apache-2.0) als ONNX auf der CPU. Versteht deutsche Suchtexte.

Lädt beim ersten Mal rund 750 MB nach ~/.cache/autovideomonk. Danach läuft alles offline.
"""
import os
import warnings
import zipfile
from pathlib import Path

import numpy as np

REPO = "onnx-community/siglip2-base-patch16-224-ONNX"
STAND = "dedd1e35000301332db9d8d769b3c0f9d5af72ad"   # fest, damit Ergebnisse wiederholbar bleiben
DATEIEN = {"bild": "onnx/vision_model_fp16.onnx", "text": "onnx/text_model_fp16.onnx", "worte": "tokenizer.model"}
SCHWELLE = 0.07   # darunter ist ein Treffer unsicher (Erfahrungswert aus tests/messung.md)

ETIKETTEN = """Person;Frau;Mann;Kind;Baby;Gruppe von Menschen;Menschenmenge;Gesicht in Nahaufnahme;Hände bei der Arbeit;
lachende Menschen;tanzende Menschen;Band auf der Bühne;Sängerin am Mikrofon;Gitarre;Schlagzeug;Klavier;DJ am Mischpult;Konzert;Party;
Hochzeit;Geburtstag;Sport;Fußball;Laufen;Fahrrad;Motorrad;Auto;Auto fahren;Straße;Autobahn;Zug;Flugzeug;Boot;Stadt;Hochhäuser;altes Gebäude;
Dorf;Haus;Garten;Wohnzimmer;Küche;Büro;Klassenzimmer;Werkstatt;Fabrikhalle;Fließband;Maschine;Werkzeug;Metall bearbeiten;Schrauben;Holz sägen;
Schweißen mit Funken;Elektronik und Platinen;Computerbildschirm;Lautsprecher;Tätowieren;Tätowierung;Supermarkt;Geschäft;Essen;Kochen;Obst und Gemüse;
Getränk;Flaschen;Kaffee;Hund;Katze;Pferd;Vogel;Wald;Berge;Strand;Meer;Wellen;See;Fluss;Wasserfall;Schnee;Regen;Himmel mit Wolken;Sonnenuntergang;
Sonnenaufgang;Nacht;Lichter in der Nacht;Feuerwerk;Feuer;Rauch;Blumen;Wiese;Luftaufnahme;Bildschirmaufnahme;Text und Schrift;leerer Raum;dunkles Bild"""
ETIKETTEN = [e.strip() for e in ETIKETTEN.replace("\n", "").split(";") if e.strip()]


class Augen:
    def __init__(self):
        self._bild = self._text = self._worte = None
        self._merk, self._gelesen = {}, False

    @staticmethod
    def ordner():
        return Path(os.environ.get("MONK_MODELL", Path.home() / ".cache" / "autovideomonk" / "siglip2"))

    @classmethod
    def vorhanden(cls):
        return all((cls.ordner() / f).exists() for f in DATEIEN.values())

    @classmethod
    def laden(cls, melde=print):
        if cls.vorhanden():
            return
        from huggingface_hub import hf_hub_download
        melde("Lade Bildmodell (einmalig, rund 750 MB) ...")
        import logging
        logging.getLogger("huggingface_hub").setLevel(logging.ERROR)        # sonst englische Hinweise auf ein Konto, das niemand braucht
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for f in DATEIEN.values():
                hf_hub_download(REPO, f, revision=STAND, local_dir=cls.ordner())

    def _sitzung(self, was):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.log_severity_level = 3
        return ort.InferenceSession(str(self.ordner() / DATEIEN[was]), o, providers=["CPUExecutionProvider"])

    @staticmethod
    def _norm(x):
        x = np.asarray(x, np.float32)
        return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)

    def bilder(self, rgb):
        """rgb: (n, 224, 224, 3) uint8 -> normierte Vektoren"""
        self._bild = self._bild or self._sitzung("bild")
        aus = []
        for i in range(0, len(rgb), 8):
            x = rgb[i:i + 8].transpose(0, 3, 1, 2).astype(np.float32) / 127.5 - 1
            aus.append(self._bild.run(["pooler_output"], {"pixel_values": x})[0])
        return self._norm(np.concatenate(aus))

    def _ablage(self):
        return self.ordner() / f"textvektoren_{STAND[:8]}.npz"

    def _hole_ablage(self):
        """Schon einmal gesuchte Wörter. Spart das Laden des Textmodells, rund zwei Sekunden je Änderung."""
        self._gelesen = True
        try:
            with np.load(self._ablage(), allow_pickle=False) as z:
                if z["vektoren"].shape == (len(z["texte"]), 768) and np.isfinite(z["vektoren"]).all():
                    self._merk = {**dict(zip(map(str, z["texte"]), z["vektoren"])), **self._merk}
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
            pass

    def _lege_ab(self):
        tmp = self._ablage().with_suffix(f".{os.getpid()}.tmp.npz")
        letzte = dict(list(self._merk.items())[-3000:])
        try:
            np.savez(tmp, texte=np.array(list(letzte)), vektoren=np.array(list(letzte.values()), np.float32))
            os.replace(tmp, self._ablage())
        except OSError:
            tmp.unlink(missing_ok=True)

    def texte(self, texte):
        if not self._gelesen and any(t not in self._merk for t in texte):
            self._hole_ablage()
        fehlt = [t for t in dict.fromkeys(texte) if t not in self._merk]
        if fehlt:
            if self._text is None:
                import sentencepiece
                self._worte = sentencepiece.SentencePieceProcessor(model_file=str(self.ordner() / DATEIEN["worte"]))
                self._text = self._sitzung("text")
            ids = np.array([(self._worte.encode(t.lower())[:63] + [1] + [0] * 64)[:64] for t in fehlt], np.int64)
            for t, v in zip(fehlt, self._norm(np.concatenate(
                    [self._text.run(["pooler_output"], {"input_ids": ids[i:i + 16]})[0] for i in range(0, len(ids), 16)]))):
                self._merk[t] = v
            self._lege_ab()
        return np.array([self._merk[t] for t in texte])
