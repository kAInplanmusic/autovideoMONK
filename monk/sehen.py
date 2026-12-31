"""Bildverständnis: SigLIP 2 (Apache-2.0) als ONNX auf der CPU. Versteht deutsche Suchtexte.

Lädt beim ersten Mal rund 750 MB nach ~/.cache/autovideomonk. Danach läuft alles offline.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np

from . import MonkFehler
from .ff import Restzeit
from .projekt import fest

REPO = "onnx-community/siglip2-base-patch16-224-ONNX"
STAND = "dedd1e35000301332db9d8d769b3c0f9d5af72ad"   # fest, damit Ergebnisse wiederholbar bleiben
DATEIEN = {"bild": "onnx/vision_model_fp16.onnx", "text": "onnx/text_model_fp16.onnx", "worte": "tokenizer.model"}
SUMMEN = {"onnx/vision_model_fp16.onnx": "a1959f7bd3993a607e48839f6d01e25b876fe76afda301b028b78eef68aabd95",
          "onnx/text_model_fp16.onnx": "711da56ada0a4aa11c7dd3320df741081a3cae4f0ae1b5e5c6d5b294738d0eb0",
          "tokenizer.model": "61a7b147390c64585d6c3543dd6fc636906c9af3865a5548f27f31aee1d4c8e2"}
GROESSE = 755e6
STILLSTAND = 120        # Sekunden ohne ein neues Byte, dann geht es ohne Bildmodell weiter
LADER = """import sys, logging
from huggingface_hub import hf_hub_download
logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
for f in sys.argv[4:]:
    hf_hub_download(sys.argv[1], f, revision=sys.argv[2], local_dir=sys.argv[3])
"""
SCHWELLE = 0.07   # darunter ist ein Treffer unsicher (Erfahrungswert aus tests/messung.md)

ETIKETTEN = """Person;Frau;Mann;Kind;Baby;Gruppe von Menschen;Menschenmenge;Gesicht in Nahaufnahme;Hände bei der Arbeit;
lachende Menschen;tanzende Menschen;Band auf der Bühne;Sängerin am Mikrofon;Gitarre;Schlagzeug;Klavier;DJ am Mischpult;Konzert;Party;
Hochzeit;Geburtstag;Sport;Fußball;Laufen;Fahrrad;Motorrad;Auto;Auto fahren;Straße;Autobahn;Zug;Flugzeug;Boot;Stadt;Hochhäuser;altes Gebäude;
Dorf;Haus;Garten;Wohnzimmer;Küche;Büro;Klassenzimmer;Werkstatt;Fabrikhalle;Fließband;Maschine;Werkzeug;Metall bearbeiten;Schrauben;Holz sägen;
Schweißen mit Funken;Elektronik und Platinen;Computerbildschirm;Lautsprecher;Tätowieren;Tätowierung;Supermarkt;Geschäft;Essen;Kochen;Obst und Gemüse;
Getränk;Flaschen;Kaffee;
Hund;Katze;Pferd;Vogel;Kuh;Schwein;Schaf oder Ziege;Huhn;Fisch;Insekt;Zootiere;Bauernhof;Traktor;Acker;Bagger und Baustelle;Roboter;
Drohne;Flughafen;Bahnhof;Brücke;Denkmal;Kirche;Treppe;Spielplatz;spielende Kinder;Paar;Tanzen;Schwimmbad;Klettern;Skifahren;Zelten;
Malen und Zeichnen;Nähen;Friseur;Arzt und Krankenhaus;Markt;Restaurant;Kuchen;Grillen;Pflanzen;Baum;Wüste;Park;Museum;Schild;Landkarte;
Wald;Berge;Strand;Meer;Wellen;See;Fluss;Wasserfall;Schnee;Regen;Himmel mit Wolken;Sonnenuntergang;
Sonnenaufgang;Nacht;Lichter in der Nacht;Feuerwerk;Feuer;Rauch;Blumen;Wiese;Luftaufnahme;Bildschirmaufnahme;Text und Schrift;leerer Raum;dunkles Bild"""
ETIKETTEN = [e.strip() for e in ETIKETTEN.replace("\n", "").split(";") if e.strip()]


def hole(repo, stand_, dateien, ort, groesse, name, melde=print):
    """Lädt Modelldateien von Hugging Face, zeigt den Stand, bricht bei Stillstand ab und macht beim nächsten Mal dort weiter.

    dateien: {Name: Prüfsumme}. Geladen wird nebenan, an ihren Platz kommt eine Datei erst, wenn die Prüfsumme stimmt."""
    neben, dateien = ort / "laden", {f: s for f, s in dateien.items() if not (ort / f).exists()}
    neben.mkdir(parents=True, exist_ok=True)

    def da():
        n = 0
        for f in ort.rglob("*"):
            try:
                n += f.stat().st_size if f.is_file() else 0
            except OSError:         # gerade umbenannt
                pass
        return n
    anfang, voll = da(), round(groesse / 1e6 / 10) * 10 if groesse != GROESSE else 750
    stand = anfang
    if shutil.disk_usage(ort).free < groesse - anfang + 2e8:
        raise MonkFehler(f"Auf der Platte ist zu wenig Platz (nötig: {(groesse + 2e8) / 1e9:.0f} GB in {ort}).")
    melde(f"Lade {name} (einmalig, rund {voll} MB) ..." if anfang < 1e7 else f"Lade {name} weiter, {anfang / 1e6:.0f} von {voll} MB sind schon da ...")
    # Eigener Prozess, damit sich ein hängender Download beenden lässt. Ohne Xet wächst die Datei sichtbar und lässt sich fortsetzen.
    umgebung = {**os.environ, "HF_HUB_DISABLE_XET": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1", "PYTHONWARNINGS": "ignore"}
    rest, seit = Restzeit(groesse - anfang, melde), time.monotonic()
    with tempfile.TemporaryFile() as fehler:
        p = subprocess.Popen([sys.executable, "-c", LADER, repo, stand_, str(neben), *dateien], stdout=subprocess.DEVNULL, stderr=fehler, env=umgebung)
        try:
            while True:
                try:
                    p.wait(min(1, STILLSTAND / 4))
                    break
                except subprocess.TimeoutExpired:
                    pass
                if (neu := da()) != stand:
                    stand, seit = neu, time.monotonic()
                    rest.stand(stand - anfang, f"{name}: {stand / 1e6:.0f} von {voll} MB")
                elif time.monotonic() - seit > STILLSTAND:
                    raise MonkFehler("Das Laden steht still, vermutlich hakt das Internet. Beim nächsten Mal lade ich an derselben Stelle weiter.")
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
        if p.returncode or not all((neben / f).exists() for f in dateien):
            fehler.seek(0)
            grund = fehler.read().decode("utf-8", "replace").strip().splitlines()[-1:]
            if os.environ.get("MONK_DEBUG"):
                melde(*grund)
            raise MonkFehler("Es ließ sich nicht laden. Ist der Rechner im Internet? Beim nächsten Mal versuche ich es wieder.")
    falsch = []
    for f, soll in dateien.items():
        if _summe(neben / f) == soll:
            fest(neben / f)
            (ort / f).parent.mkdir(parents=True, exist_ok=True)
            (neben / f).replace(ort / f)
        else:
            falsch.append(f)
    shutil.rmtree(neben, ignore_errors=True)
    if falsch:
        raise MonkFehler(f"{name}: Die geladene Datei {', '.join(falsch)} ist nicht die erwartete, ich benutze sie nicht. Bitte später noch einmal versuchen.")


def _summe(datei):
    s = hashlib.sha256()
    with open(datei, "rb") as f:
        while b := f.read(1 << 20):
            s.update(b)
    return s.hexdigest()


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
        if not cls.vorhanden():
            hole(REPO, STAND, SUMMEN, cls.ordner(), GROESSE, "Bildmodell", melde)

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
