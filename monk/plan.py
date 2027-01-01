"""Schnittplan: Raster aus der Musik, dann für jeden Platz die beste Stelle im Material."""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import MonkFehler, begleit, bibliothek as bib, kamera, kapitel as kap, lexikon, moment, personen, regisseur
from .effekte import SZENENEFFEKT, UEBERGANG, bedarf
from .formate import LAGE, MASSE, RATEN, masse
from .material import RAND, als_zeitlupe, bildweg
from .musik import energie_bei, hoehepunkt, stufe, taktlage
from .sehen import SCHWELLE

LEERES_BILD, LEER_ABZUG = "leerer Himmel", 1.5     # gemessen an echten Drachenclips, siehe tests/messung.md
_WEITE = (r"himmel|wolke|sonne|mond|stern|gewitter|blitz|regenbogen|abendrot|morgenrot|horizont|aussicht|ausblick|panorama|landschaft|luftaufnahme|meer|küste|strand|"
          r"\bsee\b|\bberge?\b|gebirge|wüste|\bfeld|wiese|schnee|nebel|\bblick|\bweite")


def _motiv_vor_himmel(text):
    """„Drachen am Himmel“ -> „Drachen“. None, wenn Himmel oder Landschaft selbst gemeint sind."""
    m = re.fullmatch(r"(.+?)\s+(?:am|im|in|vor|unter|über|gegen)\s+(?:\w+\s+){0,2}(?:\w*himmel|luft|wolken|horizont)\W*", text.strip(), re.I)
    motiv = m[1] if m else text
    return None if re.search(_WEITE, motiv, re.I) else motiv



# Wirkungsziele: wenige Einstellungen je Ziel (Vorrang hat, was der Mensch selbst sagt)
ZIEL_EINSTELLUNG = {
    "spannend": {"tempo": 1.15, "bogen": "steigend", "stille": True},
    "gefuehlvoll": {"tempo": 0.85, "bogen": "ruhig", "stille": False},
    "lernen": {"tempo": 0.7, "untertitel": True},
    "social": {"tempo": 1.2, "format_hint": "9:16"},
    "werbung": {"tempo": 1.1, "hook": True},
}

def wirkungsziel(text):
    t = (text or "").lower()
    if any(w in t for w in ("spannend", "aufregend", "exciting")):
        return "spannend"
    if any(w in t for w in ("gefühlvoll", "emotional", "rührend", "touching")):
        return "gefuehlvoll"
    if any(w in t for w in ("zum lernen", "tutorial", "erklär", "lernen")):
        return "lernen"
    if any(w in t for w in ("für social", "social media", "instagram", "tiktok", "reel")):
        return "social"
    if any(w in t for w in ("werbung", "werbe", "advert", "commercial")):
        return "werbung"
    return None

ZIEL_S = {"ruhig": 4.0, "mittel": 2.3, "laut": 1.6}

# Richtwerte für mittlere Einstellungslänge je Videoart (Startwerte, noch ungeprüft)
# Faktor relativ zum heutigen Default (ca. 1.6–4 s)
ART_FAKTOR = {
    "reel": 0.55, "short": 0.55, "tiktok": 0.55, "story": 0.55,
    "trailer": 0.65,
    "vlog": 0.9, "youtube": 0.9,
    "werbung": 1.1,
    "tutorial": 1.6,
    "hochzeit": 1.8,
}


def dreissiger(f):
    """Passt diese Bildrate besser zu 30 als zu 25 Bildern je Sekunde? Handys schwanken, 27,8 im Schnitt sind gefilmte 30."""
    return f > 26 and not any(abs(f - x) < .02 * x for x in (48, 50, 96, 100, 200))


def form_und_rate(clips, fmt=None, fps=None):
    """Bildformat und Bildrate: der Wunsch, sonst was zum Material passt"""
    fpsn = [c.info["fps"] for c in clips if not c.info.get("foto")] or [c.info["fps"] for c in clips]
    return (fmt or ("9:16" if np.mean([c.info["hoehe"] > c.info["breite"] for c in clips]) > .6 else "16:9"),
            fps or (30 if np.mean([dreissiger(f) for f in fpsn]) > .5 else 25))


def raster(m, ab, dauer, fps, tempo=1.0, faktor=None, tempo_bei=None, zwang=()):
    """Schnittpunkte in Bildern. Jeder Punkt wird einzeln aus der Musikzeit gerundet, Fehler summieren sich nie."""
    faktor = faktor or {}
    n = round(dauer * fps)
    idx = [i for i, t in enumerate(m["schlaege"]) if ab - .02 <= t < ab + dauer]
    if not idx:
        return [(0, n, "mittel")]
    lagen = taktlage(m)
    lage = lambda i: lagen[i][0]
    wechsel = [i for i in idx if any(abs(m["schlaege"][i] - t) < .01 for t in m.get("uebergaenge", []))]      # neuer Song, neues Bild
    for t in zwang:         # hier muss ein Schnitt hin, etwa zu Beginn eines Kapitels: auf der nächsten Eins, sonst auf dem nächsten Schlag
        eins = [i for i in idx if lage(i) == 0 and abs(m["schlaege"][i] - t) <= 1.1]
        wechsel.append(min(eins or idx, key=lambda i: abs(m["schlaege"][i] - t)))
    rest_s = 0.0
    punkte, i, ende = [(0, stufe(energie_bei(m, ab)))], idx[0], idx[-1]
    if m["schlaege"][i] - ab > .4:
        punkte.append((round((m["schlaege"][i] - ab) * fps), stufe(energie_bei(m, m["schlaege"][i]))))
    while i <= ende:
        t = m["schlaege"][i]
        s = stufe(energie_bei(m, t))
        takt = np.median(np.diff(m["schlaege"][max(0, i - 4):i + 5]))
        tp = tempo * (tempo_bei((t - ab) / dauer) if tempo_bei else 1)
        ziel = ZIEL_S[s] * faktor.get(s, 1.0) / tp
        if s == "laut" and lagen[i][2] % 2:
            ziel /= 2       # jeder zweite Takt doppelt so schnell: Wechsel statt Dauerfeuer
        # Zwischenwerte entstehen durch Abwechseln der beiden Nachbarn (z. B. 4 und 2 Schläge), der Rest wird mitgenommen
        rest_s = max(-ziel, min(ziel, rest_s))
        lang = lagen[i][1]
        leiter = (1, 3, 6, 12) if lang == 3 else (1, 2, 4, 8, 16)         # im Walzer ein Schlag oder ganze Takte
        unten = max([k for k in leiter if k * takt <= ziel * 1.02], default=1)
        schritt = min((unten, leiter[min(leiter.index(unten) + 1, len(leiter) - 1)]), key=lambda k: abs(ziel + rest_s - k * takt))
        # auf Taktgrenzen einrasten: lange Einstellungen beginnen auf der Eins
        block = min(schritt, lang)
        rest = lage(i) % block
        weiter = schritt - rest if rest else schritt
        weiter = min([weiter] + [w - i for w in wechsel if w > i])
        rest_s += ziel - weiter * takt
        i += weiter
        if i <= ende:
            punkte.append((round((m["schlaege"][i] - ab) * fps), stufe(energie_bei(m, m["schlaege"][i]))))
    mind = max(6, round(.32 * fps))
    sauber = [punkte[0]]
    for p in punkte[1:]:
        if p[0] - sauber[-1][0] >= mind and n - p[0] >= max(mind, round(.7 * fps)):
            sauber.append(p)
    g = [p[0] for p in sauber] + [n]
    return [(a, b, s) for (a, s), b in zip(sauber, g[1:])]


def _rang(x):
    x = np.asarray(x, float)
    if len(x) < 2 or np.ptp(x) == 0:
        return np.full(len(x), .5)
    return np.argsort(np.argsort(x, kind="stable"), kind="stable") / (len(x) - 1)


def mit_ton(auftrag, hat_ton, effekt):
    """Ist in dieser Szene der Originalton zu hören? In Zeitlupe und anderen Zeiteffekten nicht."""
    return bool(auftrag["originalton"] and hat_ton and effekt in (None, "blitz"))


def _schritt(clip):
    """Abstand der Messpunkte in Sekunden"""
    return float(np.median(np.diff(clip.t))) if len(clip.t) > 1 else clip.info["dauer"]


LICHTSPRUNG = .7        # ab etwa doppelt so hell oder halb so hell wie die Szene daneben


class Auswahl:
    """Bewertet Fenster [t, t+d] im Material. Alle Werte liegen als Felder vor, daher schnell auch bei Stunden an Material."""
    gebiete = ()

    def __init__(self, clips, augen=None, meiden=(), chronologisch=False, wackeln_ok=False, schnittart=None, nur=(), ohne=(), takes=False):
        self.clips, self.augen, self.chrono = clips, augen, chronologisch
        self.ci = np.concatenate([np.full(len(c.t), i) for i, c in enumerate(clips)])
        self.t = np.concatenate([c.t for c in clips]).astype(float)
        self.scharf = _rang(np.concatenate([c.schaerfe for c in clips]))
        self.beweg = _rang(np.concatenate([c.bewegung for c in clips]))
        w = np.concatenate([c.wackeln for c in clips])
        self.wackel = np.clip((w - 1.0) / 2.5, 0, 1) * (.15 if wackeln_ok else 1)
        self.schnittart = schnittart
        self.blickfang = 1.2 * self.beweg + .6 * self.scharf + .6 * _rang(np.concatenate([c.kontrast for c in clips]))
        h = np.concatenate([c.hell for c in clips])
        self.unbrauchbar = (h < 16) | (h > 248)
        self.licht = np.log(np.maximum(h, 0) + 10)
        self.leer = np.clip((22 - np.concatenate([c.kontrast for c in clips])) / 14, 0, 1)   # kaum etwas zu sehen
        self.leer = np.maximum(self.leer, np.clip(1.2 - np.log10(np.concatenate([c.schaerfe for c in clips]) + 1), 0, 1))      # ein Himmel mit Verlauf hat Kontrast, aber keine Kanten
        self.tafel = np.concatenate([np.zeros(len(c.t)) if getattr(c, "tafel", None) is None else c.tafel for c in clips]).astype(float)
        self.vek = np.concatenate([c.vek for c in clips]) if augen is not None else None
        self.gebiete = self._gebiete()
        # Szene zu jedem Messpunkt
        self.sz = np.zeros(len(self.t), int)
        self.sa, self.sb = np.zeros(len(self.t)), np.zeros(len(self.t))
        for i, c in enumerate(clips):
            for j, (a, b) in enumerate(c.szenen):
                k = (self.ci == i) & (self.t >= a - 1e-6) & (self.t < b + 1e-6)
                self.sz[k], self.sa[k], self.sb[k] = j, a, b
        self.ab = np.where(self.sa > 0, np.maximum(self.t, self.sa + RAND), self.t)     # frühester sauberer Start je Messpunkt
        self.meiden = [self._z(self._sim(self._bild(m))) if self._bild(m) else np.zeros(len(self.t)) for m in meiden]
        self._merk = {}
        self.belegt = []            # (clip, von, bis)
        self.reden = False          # gesprochene Stellen bevorzugen
        self.sprache = np.zeros(len(self.t))
        for i, c in enumerate(clips):
            for z in c.gesprochen:
                self.sprache[(self.ci == i) & (self.t >= z["von"] - .6) & (self.t < z["bis"])] = 1
        self.folge = []             # Clip-Reihenfolge
        folge = bib.reihenfolge(clips)
        start, gesamt = np.zeros(len(clips)), sum(c.info["dauer"] for c in clips)
        start[folge] = np.cumsum([0] + [clips[i].info["dauer"] for i in folge[:-1]])
        self.lauf = (start[self.ci] + self.t) / max(gesamt, 1e-6)
        frei = bib.erlaubt(clips, nur, ohne)
        self.erlaubt = np.array([frei[c][s] for c, s in zip(self.ci, self.sz)], bool)
        # Dieselbe Einstellung mehrmals gefilmt: die schärfste bevorzugen, nie zwei nebeneinander
        gruppe, beste, _ = bib.verwandte(clips) if not takes and schnittart not in ("jump", "match") else ({}, {}, {})
        self.gruppe = np.array([gruppe.get((c, s), -1) for c, s in zip(self.ci, self.sz)])
        self.tabu = np.any([self.zeigt(m) for m in meiden], 0) if len(meiden) else np.zeros(len(self.t), bool)
        self.zweite = np.array([g >= 0 and beste[g] != (c, s) for g, c, s in zip(self.gruppe, self.ci, self.sz)], bool)

    # --- Inhalt ---------------------------------------------------------
    def _sim(self, text):
        s = np.zeros(len(self.t))
        if self.augen is not None:
            s = np.max([self.vek @ self._mittel(x) for x in lexikon.suchtexte(text, self.gebiete)], 0)
        return s

    def _mittel(self, texte):
        v = np.average(self.augen.texte([t for t, _ in texte]), 0, [g for _, g in texte])
        return v / max(float(np.linalg.norm(v)), 1e-9)

    def _gebiete(self):
        """Wovon das Material handelt, zum Beispiel vom Tätowieren. Dann heißt „Flash“ nicht Blitz."""
        if self.augen is None:
            return ()
        return tuple(g for g, texte in lexikon.PROBE.items() if ((self.vek @ self.augen.texte(list(texte)).T).max(1) > lexikon.PROBE_SCHWELLE).mean() >= lexikon.ANTEIL)

    def _naehe(self, text):
        """Wie _sim, aber „Drachen am Himmel“ ist kein leerer Himmel: Wo die Umgebung besser passt als das Motiv selbst, zählt der Treffer kaum."""
        s = self._sim(text)
        motiv = _motiv_vor_himmel(text)
        if self.augen is None or not motiv:
            return s
        return s - LEER_ABZUG * np.maximum(0, self._sim(LEERES_BILD) - self._sim(motiv) + .02)

    @staticmethod
    def _z(s):
        return np.clip((s - s.mean()) / s.std(), -2, 4) if s.std() > 1e-9 else np.zeros(len(s))

    def _name(self, text):
        """Dateinamen zählen mit: 'drehbank_01.mp4' passt zu 'Drehbank'."""
        w = [x for x in re.findall(r"[^\W\d_]+", text.lower()) if len(x) >= 3]

        def passt(name):
            teile = re.findall(r"[^\W\d_]+", name.lower())
            return any(x in teile if len(x) < 4 else any(x[:max(4, len(x) - 2)] in y for y in teile) for x in w)
        namen = [c.name.rsplit(".", 1)[0] for c in self.clips]
        genau = self._genau(text, namen)
        treffer = np.array(genau if any(genau) else [passt(n) for n in namen], float)
        if not treffer.any():           # „Stencil“ findet auch matrize_01.mp4
            andere = [[x for x in re.findall(r"[^\W\d_]+", s.lower()) if len(x) >= 3] for s in lexikon.gleiche_worte(text, self.gebiete)]
            klein = [n.lower() for n in namen]
            treffer = np.array([any(s and all(x in n for x in s) for s in andere) for n in klein], float)
        return treffer[self.ci]

    @staticmethod
    def _genau(text, namen):
        """Mit Nummer ist genau diese Datei gemeint: "quer1" ist nicht quer2.mp4, "GoPro 3" nicht GoPro 4."""
        worte = lambda t: re.findall(r"[^\W_]+", t.lower())
        t = worte(text)
        if len(t) == 1 and t[0].isdigit():  # aus "clip 77" bleibt nur die 77 übrig, "Clip" zählt sonst nicht als Bildinhalt
            return [
                re.sub(r"[^\W\d_](?=\d)", r"\g<0> ", Path(n).name.lower()).replace("_", " ").replace("-", " ").split()
                in ([w, t[0]] for w in ("clip", "video", "film", "datei", "aufnahme"))
                for n in namen
            ]
        zahl = {x for x in t if re.search(r"\d", x) and re.search(r"[^\W\d_]{2}|^[a-z]\d{3}", x)}
        ganz = lambda n: len(n) > 1 and re.search(r"\d", "".join(n)) and any(t[i:i + len(n)] == n for i in range(len(t)))
        return [bool(zahl & set(worte(n)) or ganz(worte(Path(n).name))) for n in namen]

    def _fehlt(self, text):
        """"quer9", wenn es nur quer1 und quer2 gibt: Nach dem Namen ist klar, dass genau diese Datei fehlt."""
        namen = [c.name.rsplit(".", 1)[0] for c in self.clips]
        m = re.fullmatch(r"\W*(?:(?:der|die|das|den|dem|datei|clip|video)\s+)*([^\W\d_]{2,})(\d+)(?:\.\w{2,4})?\W*", text, re.I)
        return bool(m) and not any(self._genau(text, namen)) and any(re.search(rf"(?:^|[\W\d_]){m[1]}\d+", n, re.I) for n in namen)

    def _wort(self, text):
        """Anteil der gesuchten Wörter, die in Beschreibung oder Gesprochenem dieser Stelle vorkommen"""
        w = {x for x in re.findall(r"[^\W\d_]+", text.lower()) if len(x) >= 4}
        aus = np.zeros(len(self.t))
        if not w or not any(c.worte for c in self.clips):
            return aus
        for i, c in enumerate(self.clips):
            for von, bis, t in c.worte:
                teile = re.findall(r"[^\W\d_]+", t.lower())
                k = (self.ci == i) & (self.t >= von - .6) & (self.t <= bis + .1)
                aus[k] = np.maximum(aus[k], sum(any(x[:max(4, len(x) - 2)] in y for y in teile) for x in w) / len(w))
        return aus

    def _wann_wo(self, text):
        """"das Auto aus Gmünd" -> ("Auto", Messpunkte aus Gmünd). Nur Zeit und Ort, die im Material vorkommen; None: nichts davon verlangt."""
        if text not in self._merk:
            wer, frei = personen.deute(text)
            f, rest = bib.deute(frei, da=lambda x: any(c.merkmale and bib.liegt_in(c.merkmale["wo"], x) for c in self.clips))
            f = [x for x in f if x["art"] in ("zeit", "tageszeit", "ort")]
            ja = np.array([bool(self.clips[c].merkmale) and all(bib.passt(x, self.clips[c], s) for x in f) for c, s in zip(self.ci, self.sz)], bool)
            rest, ja = (rest, ja) if f and ja.any() else (frei, None)
            if wer:
                da = personen.wo(self.clips, wer, self.augen)
                ja = da if ja is None else da & ja
            arten, ohne = kamera.deute(rest)
            if arten:
                da = kamera.wo(self.clips, arten)
                rest, ja = ohne, da if ja is None else da & ja
            self._merk[text] = (rest, ja)
        return self._merk[text]

    def nur_kamera(self, auftrag):
        """„Nur feste Einstellungen“, „keine Zooms“: Was nicht passt, zählt wie ein unerwünschtes Motiv"""
        nur, ohne = auftrag.get("kamera_nur") or [], auftrag.get("kamera_ohne") or []
        if nur:
            self.tabu = self.tabu | ~kamera.wo(self.clips, nur)
        if ohne:
            self.tabu = self.tabu | kamera.wo(self.clips, ohne)
        return self

    @staticmethod
    def _bild(text):
        """Der Wunsch ohne die Kamerabewegung, die misst das Bildmodell nicht"""
        return kamera.deute(personen.deute(text)[1])[1] if text else text

    def passt(self, text):
        text, ja = self._wann_wo(text)
        s = self._z(self._naehe(text)) + 1.5 * self._name(text) + 1.2 * self._wort(text) if text else np.zeros(len(self.t))
        return s if ja is None else s + 3. * ja

    def sicherheit(self, text):
        """Bester Rohtreffer. Unter SCHWELLE heißt: vermutlich nicht im Material."""
        text, ja = self._wann_wo(text)
        if ja is not None and not ja.any():         # „Schwenk über die Landschaft“, aber nirgends ein Schwenk
            return 0.0
        if not text:
            return 1.0
        if self._fehlt(text):
            return 0.0
        if self._name(text).any() or self._wort(text).max() >= .99:
            return 1.0
        return float(np.sort(self._naehe(text))[-3:].mean()) if self.augen is not None else 0.0

    def zeigt(self, text):
        """Messpunkte, an denen das Motiv ziemlich sicher zu sehen ist (auch Zeit und Ort)"""
        if personen.meint_gesichter(text) and (da := personen.gesichter_da(self.clips)) is not None:
            return da
        rest, ja = self._wann_wo(text)
        if not rest:
            return ja
        da = (self._name(rest) > 0) | (self._wort(rest) >= .99)
        if self.augen is not None and not da.any():         # Name und Beschreibung sind genauer als der Blick
            s = self._sim(rest)
            da = s >= max(SCHWELLE, .6 * s.max())
        return da if ja is None else da & ja

    # --- Fenster ----------------------------------------------------------
    def _fenster(self, w, d):
        """Mittelwert von w über das Fenster der Länge d ab jedem Messpunkt (gleicher Clip)."""
        n, aus, zahl = max(1, int(np.ceil(d / .5))), w.copy(), np.ones(len(w))
        for k in range(1, n):
            if k >= len(w):
                break
            gleich = np.zeros(len(w), bool)
            gleich[:-k] = (self.ci[k:] == self.ci[:-k]) & (self.t[k:] - self.t[:-k] < d)
            aus[gleich] += w[np.flatnonzero(gleich) + k]
            zahl += gleich
        return aus / zahl

    def strenge(self, text):
        """Abzug für Stellen, die deutlich schlechter passen als die besten Treffer."""
        text = self._bild(text)
        if not text:
            return np.zeros(len(self.t))
        if self.augen is None:
            return -2.0 * (self._name(text) == 0) if self._name(text).any() else np.zeros(len(self.t))
        s = self._naehe(text)
        return np.where((s < self._grenze(s)) & (self._name(text) == 0), -2.5, 0.0)

    @staticmethod
    def _grenze(s):
        return (s.mean() + np.sort(s)[-max(3, len(s) // 50):].mean()) / 2

    def wunsch(self, text, d):
        """Wie gut jede Stelle zu einem Wunsch passt, für eine Szene von d Sekunden. None ohne Wunsch.
        Gemessen wird nur etwa jede Sekunde. Deshalb zählt auch, ob das Motiv am Ende der Szene voraussichtlich noch da ist."""
        if not text:
            return None
        w = self.passt(text) + self.strenge(text)
        text = self._bild(text)
        if self.augen is None or not text:
            return w
        s, ende = self._naehe(text), np.zeros(len(self.t))
        for i in range(len(self.clips)):
            k = self.ci == i
            ende[k] = np.interp(self.ab[k] + d, self.t[k], s[k])
        return w - 1.2 * ((ende < self._grenze(s)) & (self._name(text) == 0))

    def gute(self, text):
        """Messpunkte, die das Motiv wirklich zeigen und brauchbar sind. None: Das Motiv ist gar nicht sicher zu finden, dann lässt sich nichts zählen."""
        if self.sicherheit(text) < SCHWELLE:
            return None
        rest, ja = self._wann_wo(text)
        g = self.erlaubt & ~self.unbrauchbar & ~self.tabu & (self.strenge(rest) == 0 if rest else True) & (True if ja is None else ja)
        return g & (self.leer < self.leer[g].min() + .5) if g.any() else g         # Nebel ist überall leer, das ist in Ordnung

    def sekunden(self, punkte):
        """So viel Material steckt in diesen Messpunkten. Wo es daneben aufhört, zählt ein Punkt nur halb: Das Motiv ist dort gerade am Verschwinden."""
        summe = 0.0
        for i, c in enumerate(self.clips):
            k = punkte[self.ci == i]
            am_rand = np.r_[False, ~k[:-1]] | np.r_[~k[1:], False]
            summe += (k & ~am_rand).sum() * _schritt(c) + .5 * (k & am_rand).sum() * _schritt(c)
        return float(summe)

    def bewerte(self, d, wunsch=None, energie=.5, platz=.5, allgemein=(), nachbarn=(), davor=None, hook=False, glatt=None, neben=(), grenzen=None, fremd=None, ziel=None):
        ok = (self.ab + d <= self.sb - RAND + 1e-6) & self.erlaubt
        if grenzen and (enger := ok & (self.lauf >= grenzen[0]) & (self.lauf <= grenzen[1])).any():
            ok = enger
        p, teile, fertig = np.zeros(len(self.t)), {}, False

        def dazu(name, x):
            """Zählt x mit und merkt sich den Anteil unter seinem Namen, für warum.py"""
            nonlocal p
            p = p + x
            teile.setdefault(name, [0, 0])[fertig] += x

        if wunsch is not None:
            dazu("wunsch", 1.3 * wunsch)
        else:
            dazu("tafel", -3 * self.tafel)         # Texttafeln nur, wenn sie jemand haben will
        for a in allgemein:
            dazu("thema", .8 * a / len(allgemein))
        if fremd is not None:
            dazu("fremd", -(3 if wunsch is None else 1) * fremd)
        if ziel is not None:        # was der Regisseur hier vorgesehen hat
            im = (self.ci == ziel[0]) & (self.ab >= ziel[1] - .01) & (self.ab < ziel[2])
        for m in self.meiden:
            dazu("meiden", -1.3 * np.maximum(0, m))
        dazu("scharf", .7 * self.scharf)
        dazu("wackel", -1.2 * self.wackel)
        dazu("leer", -1.5 * self.leer)
        dazu("energie", -.7 * np.abs(self.beweg - energie))
        if self.reden:
            dazu("sprache", 1.5 * self.sprache)
        p, fertig = self._fenster(p, d), True         # ab hier zählt jede Stelle für sich, davor der Durchschnitt über die Szene
        am_ende = np.arange(len(self.t))
        for k in range(1, int(np.ceil(d / .5)) + 1):
            j = np.minimum(np.arange(len(self.t)) + k, len(self.t) - 1)
            am_ende = np.where((self.ci[j] == self.ci) & (self.t[j] <= self.t + d), j, am_ende)
        dazu("wackel", -.7 * np.maximum(self.wackel, self.wackel[am_ende]))           # der Ruck beim Ein- und Ausschalten: am Schnitt stört er am meisten
        dazu("unbrauchbar", -6 * (self._fenster(self.unbrauchbar.astype(float), d) > 0))
        if ziel is not None:
            dazu("ablauf", ziel[3] * im)
        verboten = self._fenster(self.tabu.astype(float), d) > 0
        dazu("meiden", -8 * verboten)        # mehr als für eine Wiederholung: "kein Obst" ist ausdrücklich gesagt
        if self.chrono:
            dazu("folge", -6 * np.abs(self.lauf - platz))
        for c, a, b in self.belegt:
            im = self.ci == c
            dazu("nochmal", -7. * (im & (self.ab < b) & (self.ab + d > a)))
            dazu("abwechslung", -.5 * (im & (np.abs(self.t - a) < 4)))
        zaehler = np.bincount([c for c, *_ in self.belegt], minlength=len(self.clips)) if self.belegt else np.zeros(len(self.clips))
        dazu("abwechslung", -(.35 if wunsch is None else .05) * (zaehler - zaehler.mean() if len(self.belegt) else zaehler)[self.ci])
        if davor is not None and self.vek is not None and self.schnittart in ("match", "smash"):
            c, bis = davor       # Bildinhalt am Ende der vorigen Szene
            j = np.flatnonzero(self.ci == c)
            naehe = self._z(self.vek @ self.vek[j[np.argmin(np.abs(self.t[j] - bis))]])
            dazu("anschluss", (1.1 if self.schnittart == "match" else -1.1) * naehe)
        if hook:        # erstes Bild entscheidet, ob jemand bleibt: Bewegung, Schärfe, Kontrast
            dazu("blickfang", self.blickfang * (.6 if wunsch is not None else 1.2))
        if self.schnittart == "bewegung":
            dazu("bewegung", 1.2 * self.beweg)
        if self.schnittart == "jump":
            nachbarn = ()
            if davor is not None:       # gleiche Einstellung, ein Stück weiter
                dazu("anschluss", 7. * ((self.ci == davor[0]) & (self.ab > davor[1] + .4) & (self.ab < davor[1] + 6)))
        if glatt:       # Zeitlupe: lieber Clips mit genug Bildern
            dazu("glatt", .5 * np.array([c.info["fps"] >= glatt for c in self.clips])[self.ci])
        zweite = np.zeros(len(self.t))
        zweite[self.zweite] = 1.5
        dazu("zweite", -zweite)
        for c, ab in neben:
            j = np.flatnonzero(self.ci == c)
            g = self.gruppe[j[np.argmin(np.abs(self.t[j] - ab))]]
            if g >= 0:
                dazu("aehnlich", -5. * (self.gruppe == g))
            if self.schnittart is None:         # von ganz dunkel nach ganz hell blendet beim Zusehen. Entscheidet nur zwischen sonst gleich guten Stellen
                dazu("licht", -.5 * np.clip((np.abs(self.licht - self.licht[j[np.argmin(np.abs(self.t[j] - ab))]]) - LICHTSPRUNG) / LICHTSPRUNG, 0, 1))
        for c in nachbarn:
            dazu("nachbar", -(1.6 if wunsch is None else .8) * (self.ci == c))
        if verboten.any():          # solange noch etwas anderes frei ist, wiegt keine Abwechslung den ausdrücklichen Wunsch auf
            frei = ok & ~verboten & ~self.unbrauchbar
            for c, a, b in self.belegt:
                frei &= ~((self.ci == c) & (self.ab < b) & (self.ab + d > a))
            ok = frei if frei.any() else ok
        self.teile = teile
        return p, ok

    def waehle(self, d, **kw):
        """(clip, ab, punkte) oder None, wenn kein Fenster lang genug ist. Die Gründe stehen danach in self.warum."""
        self.warum = None
        p, ok = self.bewerte(d, **kw)
        if not ok.any():
            return None
        i = int(np.argmax(np.where(ok, p, -1e9)))
        self.warum = self._gruende(i, d, p, ok)
        return int(self.ci[i]), float(self.ab[i]), float(p[i])

    def _gruende(self, i, d, p, ok):
        """Was für Stelle i sprach und was dagegen: jeder Anteil gemessen am Durchschnitt aller möglichen Stellen. Dazu die nächstbeste Stelle."""
        fuer, gegen = {}, {}
        for name, (roh, einzeln) in self.teile.items():
            x = (self._fenster(roh, d) if np.ndim(roh) else 0) + einzeln
            if not np.ndim(x) or name == "ablauf":        # den nennt warum.py eigens
                continue
            mehr = float(x[i] - x[ok].mean())
            if mehr >= .15 and (name not in ("nachbar", "aehnlich", "nochmal") and x[i] > -.3):
                fuer[name] = mehr
            elif x[i] <= -.5 and mehr < .15:
                gegen[name] = -float(x[i])
        w = {"fuer": sorted(fuer, key=fuer.get, reverse=True)[:3], "gegen": sorted(gegen, key=gegen.get, reverse=True)[:2]}
        frei = ok & ((self.ci != self.ci[i]) | (np.abs(self.ab - self.ab[i]) >= max(d, 2)))
        if frei.any():
            j = int(np.argmax(np.where(frei, p, -1e9)))
            if p[j] > -2:           # was gesperrt, unbrauchbar oder schon vergeben ist, stand nicht wirklich zur Wahl
                w["dahinter"] = {"quelle": self.clips[self.ci[j]].name, "ab_s": round(float(self.ab[j]), 3), "knapp": bool(p[i] - p[j] < .5)}
        return w

    def suche(self, text, n=8, d=2.0):
        p = (self._fenster(self.passt(text), d) if text else 0) + .3 * self.scharf - .5 * self.wackel
        rest = self._bild(text)
        aus, weg, s = [], np.zeros(len(p), bool), self._naehe(rest) if rest else np.zeros(len(p))
        for i in np.argsort(-p):
            if weg[i] or self.unbrauchbar[i] or not self.erlaubt[i]:
                continue
            aus.append({"datei": self.clips[self.ci[i]].name, "ab_s": round(float(self.t[i]), 2),
                        "treffer": round(float(s[i]), 3)})
            weg |= (self.ci == self.ci[i]) & (np.abs(self.t - self.t[i]) < 6)
            if len(aus) >= n:
                break
        return aus


def _wuensche(slots, szenen, parallel=False, fps=25, kapitel=(), anfaenge=()):
    """Verteilt Szenenwünsche auf Plätze: Anfang vorn, Ende hinten, Mitte der Reihe nach dazwischen. Kapitel füllen ihren eigenen Teil."""
    n, aus = len(slots), {}
    if kapitel:
        return _wuensche_je_kapitel(slots, szenen, parallel, fps, kapitel, anfaenge)
    gr = {w: [(s["suche"], s.get("effekt")) for s in szenen if s["wo"] == w] for w in ("anfang", "mitte", "ende")}
    k = lambda l: min(max(len(l), round(n * .18)), max(len(l), n // 2)) if l else 0
    va, ve = min(n, k(gr["anfang"])), k(gr["ende"])
    ve = min(ve, n - va) or (1 if gr["ende"] and n > 1 else 0)
    for liste, von, bis in ((gr["anfang"], 0, va), (gr["mitte"], va, n - ve), (gr["ende"], n - ve, n)):
        platz = list(range(max(0, von), max(von, bis)))
        for j, i in enumerate(platz):
            if liste:
                aus[i] = liste[j % len(liste) if parallel else min(len(liste) - 1, j * len(liste) // len(platz))]
    return _nach_zeit(aus, slots, szenen, fps)


def _wuensche_je_kapitel(slots, szenen, parallel, fps, kapitel, anfaenge):
    """Jedes Kapitel zeigt seine Bilder der Reihe nach. Wünsche fürs ganze Video bekommen dazwischen nur einzelne Plätze."""
    aus, n = {}, len(slots)
    for k, x in enumerate(kapitel):
        platz = [i for i, (a, *_) in enumerate(slots) if kap.nummer(anfaenge, a) == k]
        for j, i in enumerate(platz):
            if x["szenen"]:
                s = x["szenen"][j % len(x["szenen"]) if parallel else min(len(x["szenen"]) - 1, j * len(x["szenen"]) // len(platz))]
                aus[i] = (s["suche"], s.get("effekt"))
    gr = {w: [(s["suche"], s.get("effekt")) for s in szenen if s["wo"] == w][:n] for w in ("anfang", "mitte", "ende")}
    for i, w in enumerate(gr["mitte"], 1):
        aus[min(n - 1, i * n // (len(gr["mitte"]) + 1))] = w
    for i, w in enumerate(gr["anfang"]):
        aus[i] = w
    for i, w in enumerate(gr["ende"], n - len(gr["ende"])):
        aus[i] = w
    return _nach_zeit(aus, slots, szenen, fps)


def _nach_zeit(aus, slots, szenen, fps):
    """Wünsche aus einem Text gelten für genau ihre Sekunden"""
    for s in szenen:
        if s["wo"] == "zeit":
            for i, (a, b, *_) in enumerate(slots):
                if s["zeit"][0] <= (a + b) / 2 / fps < s["zeit"][1]:
                    aus[i] = (s["suche"], s.get("effekt"))
    return aus


GANZ = "Dort steht breite Schrift im Bild. Damit nichts abgeschnitten wird, ist das ganze Bild zu sehen, mit weichem Rand."


def _knapp(text, s):
    return f"Von „{text}“ gibt es nur wenige gute Stellen, deshalb kommt es nur rund {max(1, s):.0f} s lang vor."


def _nach_vorrat(grob, slots, fps, aw, vorn=False):
    """Reicht das gute Material für einen Wunsch nicht, gibt er Plätze ab: erst an den Wunsch daneben, sonst an die beste freie Stelle. (Plätze, Hinweise)
    vorn: Freie Stellen kommen zuletzt, ein Kapitel beginnt mit seinem Bild."""
    lauf, hinweise = [], []
    for i in sorted(grob):
        if lauf and lauf[-1][0] == grob[i] and lauf[-1][1][-1] == i - 1:
            lauf[-1][1].append(i)
        else:
            lauf.append((grob[i], [i]))
    lang = lambda nrn: sum(slots[i][1] - slots[i][0] for i in nrn) / fps
    da = {}
    for (text, _), _ in lauf:
        g = aw.gute(text) if text not in da else None
        da.setdefault(text, None if g is None else .8 * aw.sekunden(g))       # nicht jede gute Sekunde passt genau in einen Platz
    uebrig = lambda j: (1e9 if da[lauf[j][0][0]] is None else da[lauf[j][0][0]] - sum(lang(n) for (t, _), n in lauf if t == lauf[j][0][0]))
    for j, ((text, _), nrn) in enumerate(lauf):
        vorher = len(nrn)
        while uebrig(j) < 0 and len(nrn) > 1:
            nachbar = [(uebrig(k), k) for k, i, n in ((j - 1, nrn[0], nrn[0] - 1), (j + 1, nrn[-1], nrn[-1] + 1))
                       if 0 <= k < len(lauf) and n in lauf[k][1] and da[lauf[k][0][0]] is not None and uebrig(k) >= lang([i])]
            if nachbar:
                k = max(nachbar)[1]
                i = nrn.pop(0 if k < j else -1)
                lauf[k][1].insert(len(lauf[k][1]) if k < j else 0, i)
            else:
                nrn.pop(0 if nrn[-1] == len(slots) - 1 and not vorn else -1)
        if len(nrn) < vorher:
            hinweise.append(_knapp(text, lang(nrn)))
    return {i: w for w, nrn in lauf for i in nrn}, hinweise


def _eingeschraenkt(clips, auftrag):
    """(Clips, brauchbare Sekunden, Hinweise) nach "nur ..." und "ohne ..."."""
    nur, ohne = auftrag.get("nur") or [], auftrag.get("ohne") or []
    if not nur and not ohne:
        return clips, sum(c.info["dauer"] for c in clips), []
    frei = bib.erlaubt(clips, nur, ohne)
    gut = [c for c, f in zip(clips, frei) if any(f)]
    if not gut:
        da = "\n".join(f"  {c.name}: {bib.beschreibe(c)}" for c in clips[:12] if c.merkmale)
        raise MonkFehler(f"Kein Material passt zu „{bib.satz(nur, ohne)}“. Das weiß ich über die Clips:\n{da}" + (f"\n  und {len(clips) - 12} weitere" if len(clips) > 12 else ""))
    s = sum(b - a for c, f in zip(clips, frei) for (a, b), ok in zip(c.szenen, f) if ok)
    return gut, s, [f"Eingeschränkt auf „{bib.satz(nur, ohne)}“: {len(gut)} von {len(clips)} Clips, {s:.0f} s Material."] + bib.begruende(clips, nur, ohne)


def uebliche_laenge(auftrag, vorhanden):
    """Länge, wenn keine genannt ist. vorhanden: Sekunden Material"""
    return kap.gesamtlaenge(auftrag["kapitel"], vorhanden) if auftrag.get("kapitel") else min(60.0, max(8.0, vorhanden * .8))



def schleife_anpassen(plan, clips):
    """Letzte Szene nimmt dieselbe Aufnahme wie die erste und endet dort, wo die erste beginnt.
    Falls nicht möglich: weiche Blende und Hinweis."""
    if not plan["auftrag"].get("schleife") or len(plan["plaetze"]) < 2:
        return
    erste = plan["plaetze"][0]
    letzte = plan["plaetze"][-1]
    idx = {c.name: c for c in clips}
    c = idx.get(erste["quelle"])
    if c is None or c.info.get("foto"):
        plan["hinweise"].append("Schleife: kein passendes Material für nahtlosen Übergang, weiche Blende am Ende.")
        letzte["uebergang"] = "weich"
        return
    # Ende der letzten Szene = Start der ersten Aufnahme
    ziel_ab = erste["ab_s"]
    dauer_s = (letzte["bis"] - letzte["von"]) / plan["fps"]
    # Versuche, die letzte Szene so zu setzen, dass sie bei ziel_ab endet
    if ziel_ab >= dauer_s:
        letzte["quelle"] = erste["quelle"]
        letzte["ab_s"] = round(ziel_ab - dauer_s, 3)
        plan["hinweise"].append("Schleife: letzte Szene endet dort, wo die erste beginnt.")
    else:
        plan["hinweise"].append("Schleife: nicht genug Material vor dem Start, weiche Blende ins erste Bild.")
        letzte["uebergang"] = "weich"

def baue(clips, m, auftrag, augen=None, regel=None, melde=print, slots=None, slots_fps=None, ablauf=None):
    """Kompletter Plan aus Material, Musikdaten und Auftrag. slots: Schnittpunkte einer früheren Fassung (in Bildern bei slots_fps), gelten bei gleicher Länge weiter.
    ablauf: wer den Ablauf plant, siehe regisseur.plane: {"art", "vorlage", "text"}"""
    regel = regel or {}
    if not auftrag.get("fotos"):
        clips = [c for c in clips if not c.info.get("foto")] or clips
    clips, vorhanden, hinweise = _eingeschraenkt(clips, auftrag)
    dauer = auftrag["dauer_s"]
    if dauer is None:
        dauer = min(m["dauer"], uebliche_laenge(auftrag, vorhanden))
        hinweise.append(f"Keine Länge genannt, nehme {dauer:.0f} s.")
    if dauer > m["dauer"] + .05:
        hinweise.append(f"Musik ist nur {m['dauer']:.0f} s lang, Video wird darauf gekürzt.")
        dauer = m["dauer"]
    if dauer < 2:
        raise MonkFehler("Das Video muss mindestens 2 Sekunden lang sein.")
    if vorhanden < dauer and (auftrag.get("nur") or auftrag.get("ohne")):
        rest = f"„{bib.satz(auftrag['nur'], auftrag['ohne'])}“ lässt nur {vorhanden:.0f} s übrig für {dauer:.0f} s Video"
        hinweise.append(f"Zu wenig Material: {rest}, Stellen wiederholen sich. Kürzer wäre besser.")
    elif vorhanden < dauer:
        hinweise.append(f"Nur {vorhanden:.0f} s Material für {dauer:.0f} s Video, Stellen wiederholen sich.")
    fmt, fps = form_und_rate(clips, auftrag["format"], auftrag.get("fps"))
    from .musik import bester_start
    ab = auftrag.get("musik_ab") if auftrag.get("musik_ab") is not None else bester_start(m, dauer)
    ab = max(0.0, min(float(m.get("ab", ab)), m["dauer"] - dauer))
    plan = {"schema": "autovideomonk/1", "auftrag": auftrag, "fps": fps, "format": fmt, "groesse": masse(fmt, auftrag.get("aufloesung")),
            "bilder": round(dauer * fps), "musik": {"ab_s": round(ab, 4), "bpm": m["bpm"], "takt_sicher": m["takt_sicher"]},
            "plaetze": [], "hinweise": hinweise}
    if slots and slots_fps and slots_fps != fps:
        slots = umgerechnet(slots, slots_fps, fps, m, ab)
    return fuelle(plan, clips, m, auftrag, augen, regel, slots if slots and slots[-1][1] == plan["bilder"] else None, ablauf=ablauf, melde=melde)


def umgerechnet(slots, alt, neu, m, ab):
    """Schnittpunkte bei anderer Bildrate. Was auf einem Schlag lag, wird aus der Musikzeit neu gerundet, sonst läge es daneben."""
    schlag = np.array(m["schlaege"]) - ab

    def punkt(x):
        t = x / alt
        nah = schlag[np.argmin(np.abs(schlag - t))] if len(schlag) and 0 < x < slots[-1][1] else t
        return round((nah if abs(nah - t) <= .51 / alt else t) * neu)
    return [(punkt(a), punkt(b), s) for a, b, s in slots]


def bogen(form, x):
    """Faktor fürs Schnitttempo an der Stelle x (0 bis 1) im Video"""
    if form == "steigend":          # aufbauen bis kurz vor Schluss, dann durchatmen
        return .6 + 1.1 * x / .85 if x < .88 else .75
    if form == "mitte":
        return .65 + 1.0 * np.exp(-((x - .5) / .17) ** 2)
    if form == "wellen":
        return 1 - .45 * np.cos(4 * np.pi * x)
    if form == "ausklingend":
        return 1.45 - .9 * x
    return 1


def fuelle(plan, clips, m, auftrag, augen, regel, slots=None, ablauf=None, melde=print):
    ziel = wirkungsziel(auftrag.get("text") or "")
    if ziel and ziel in ZIEL_EINSTELLUNG and not auftrag.get("tempo_anfang"):
        ein = ZIEL_EINSTELLUNG[ziel]
        if "tempo" in ein:
            auftrag = {**auftrag, "tempo": auftrag.get("tempo", 1) * ein["tempo"]}
        if ein.get("untertitel") and auftrag.get("untertitel") is None:
            auftrag = {**auftrag, "untertitel": True}
        plan.setdefault("hinweise", []).append(f"Wirkungsziel „{ziel}“: Tempo und einige Einstellungen angepasst.")
    ta, te = auftrag.get("tempo_anfang", 1), auftrag.get("tempo_ende", 1)
    fps, ab, dauer = plan["fps"], plan["musik"]["ab_s"], plan["bilder"] / plan["fps"]
    if auftrag.get("ein_take"):
        slots = [(0, plan["bilder"], "ruhig")]
        if auftrag.get("kapitel"):
            auftrag["kapitel"] = []
            plan["hinweise"].append("Mit nur einer Einstellung gibt es keine Kapitel.")
    kapitel = auftrag.get("kapitel") or []
    beginn = kap.beginne(kapitel, dauer) if kapitel else []
    los = hoehepunkt(m, ab, dauer)          # hier legt die Musik los, also gehört genau dorthin ein Schnitt
    wow = "wow" in (auftrag.get("wirkung") or [])
    anker = los
    if wow and anker is None:
        anker = 0.7 * dauer   # Fallback wenn kein klarer Sprung
    def wow_tempo(x):
        if not wow or anker is None:
            return 1.0
        t = x * dauer
        vor = 12.0
        if anker - vor < t < anker:
            return 1.0 + 1.0 * (t - (anker - vor)) / vor   # bis 2x
        if anker <= t < anker + 4.0:   # nach dem Anker länger halten (langsamer)
            return 0.6
        return 1.0
    if not slots:
        je_kapitel = kap.tempo_bei(kapitel, dauer) if kapitel else lambda x: 1
        art = (auftrag.get("art") or "").lower()
        art_f = ART_FAKTOR.get(art, 1.0)
        slots = raster(m, ab, dauer, fps, auftrag["tempo"], {**regel.get("tempo", {}), **{k: v * art_f for k, v in (regel.get("tempo") or {}).items()}},
                   lambda x: (ta if x < .25 else te if x > .75 else 1) * bogen(auftrag.get("bogen"), x) * je_kapitel(x) * wow_tempo(x) / art_f,
                   [ab + t for t in [*beginn[1:], *([anker] if anker is not None else [])]])
    anfaenge = kap.auf_schnitte(slots, beginn, fps) if kapitel else []
    if kapitel:
        plan["hinweise"] += kap.passt_nicht(kapitel, dauer)
    aw = Auswahl(clips, augen, list(auftrag["meiden"]) + list(regel.get("meiden", [])), auftrag["chronologisch"],
                 auftrag.get("wackeln_ok", False), auftrag.get("schnittart"), auftrag.get("nur"), auftrag.get("ohne"), auftrag.get("takes"))
    aw.reden = bool(auftrag.get("untertitel"))
    aw.nur_kamera(auftrag)
    parallel = auftrag.get("schnittart") == "parallel"
    allg = [aw.passt(s["suche"]) for s in auftrag["szenen"] if s["wo"] == "ueberall"]
    kapitel, dazu = _sichere_kapitel(kapitel, aw, augen)
    plan["hinweise"] += dazu
    wahl, grob = [None] * len(slots), _wuensche(slots, auftrag["szenen"], parallel, fps, kapitel, anfaenge)
    nach_text = any(s["wo"] == "zeit" for s in auftrag["szenen"])
    for s in auftrag["szenen"]:
        if s["wo"] == "zeit":        # was davon fehlt, steht schon auf der Drehliste
            continue
        g = aw.sicherheit(s["suche"])
        if augen is None and g == 0:
            plan["hinweise"].append(f"\"{s['suche']}\": ohne Bildmodell zählen nur Dateinamen, dort nichts gefunden.")
        elif g < SCHWELLE:
            plan["hinweise"].append(f"\"{s['suche']}\" finde ich im Material nicht sicher (Treffer {g:.2f}).")
    # zu lange Plätze teilen, wenn keine Szene so lang ist
    i = 0
    while i < len(slots):
        a, b, s = slots[i]
        if not aw.bewerte((b - a) / fps)[1].any() and b - a > 2 * round(.4 * fps):
            sch = [round((t - ab) * fps) for t in m["schlaege"]]
            mitte = min((x for x in sch if a < x < b), key=lambda x: abs(x - (a + b) / 2), default=(a + b) // 2)
            if min(mitte - a, b - mitte) < 6:
                mitte = (a + b) // 2
            slots[i:i + 1] = [(a, mitte, s), (mitte, b, s)]
            grob = _wuensche(slots, auftrag["szenen"], parallel, fps, kapitel, anfaenge)
        else:
            i += 1
    if not parallel and not auftrag.get("ein_take") and not nach_text:
        # je Kapitel für sich, sonst rutscht ein Bild ins Kapitel daneben
        for teil in [{i: w for i, w in grob.items() if kap.nummer(anfaenge, slots[i][0]) == k} for k in range(len(kapitel))] or [dict(grob)]:
            for i in teil:
                grob.pop(i, None)
            teil, dazu = _nach_vorrat(teil, slots, fps, aw, bool(kapitel))
            grob.update(teil)
            plan["hinweise"] += dazu
    gipfel, t = [s for s in auftrag["szenen"] if s["wo"] == "hoehepunkt"], los
    hoch = None if t is None else min(range(len(slots)), key=lambda i: abs(slots[i][0] / fps - t))
    if gipfel and len(slots) > 2:
        if hoch is None or not .5 * dauer <= slots[hoch][0] / fps or hoch == len(slots) - 1:         # die Musik legt nirgends oder zu früh los
            hoch = min(range(1, len(slots) - 1), key=lambda i: abs(slots[i][0] / fps - .75 * dauer))
        grob[hoch] = (gipfel[0]["suche"], gipfel[0].get("effekt"))
    fremd = [_fremde(kapitel, k, aw) for k in range(len(kapitel))]
    wahl, warum, eff = [None] * len(slots), {}, _effekte(slots, auftrag, grob)
    blickfang = auftrag.get("hook") or (LAGE.get(plan["format"]) == "hochkant" and dauer <= 60)

    def umstand(i):
        """Was für Platz i feststeht, bevor eine Szene gewählt ist: (Sekunden Quelle, Angaben für bewerte)"""
        a, b, _ = slots[i]
        # so viel Quelle wird gebraucht. Zeitlupe höchstens die Hälfte, aus schnellen Clips noch weniger
        d = (b - a) / fps * (SZENENEFFEKT[eff[i]][1] if eff[i] else 1)
        return d, dict(wunsch=aw.wunsch(grob[i][0], d) if i in grob else None, energie=energie_bei(m, ab + a / fps), platz=i / max(1, len(slots) - 1), allgemein=allg,
                       fremd=fremd[kap.nummer(anfaenge, a)] if kapitel else None, glatt=1.96 * fps if eff[i] == "zeitlupe" else None, hook=i == 0 and blickfang)
    regie = {"ziel": [None] * len(slots), "teil": [None] * len(slots), "rolle": {}}
    ablauf = ablauf or {}
    gipfel_in_zeitlupe = ablauf.get("lupe") and not auftrag.get("effekte")
    if ablauf.get("art") != "aus" and not (auftrag.get("schnittart") or auftrag.get("ein_take") or auftrag["chronologisch"] or nach_text):
        spaeter = _zurueckgehalten(slots, grob, auftrag, kapitel, aw)

        def wert(i):
            d, u = umstand(i)
            p, ok = aw.bewerte(d, **u)
            return p - (spaeter if spaeter is not None and i not in grob and (not gipfel or i < hoch) else 0), ok
        r = regisseur.plane(aw, slots, grob, wert, hoch, blickfang, ablauf.get("art") or "eingebaut", ablauf.get("vorlage"), ablauf.get("text", ""), fps, not kapitel,
                            ablauf.get("zeigen"), melde)
        if r:
            regie, plan["ablauf"] = r
    elif ablauf.get("vorlage") or ablauf.get("zeigen"):
        raise MonkFehler("Bei diesem Auftrag steht die Reihenfolge schon fest, zum Beispiel durch „chronologisch“ oder nur eine Einstellung. Da gibt es keinen Ablauf zu planen.")
    # Wunschplätze zuerst, sonst nimmt ihnen ein beliebiger Platz die beste Stelle weg
    for i in sorted(range(len(slots)), key=lambda i: (i not in grob, i)):
        a, b, s = slots[i]
        d, fest = umstand(i)
        vor = (wahl[i - 1][0], wahl[i - 1][1] + (slots[i - 1][1] - slots[i - 1][0]) / fps * bedarf(eff[i - 1], clips[wahl[i - 1][0]].info["fps"], fps)) if i and wahl[i - 1] else None
        nb = [wahl[j][0] for j in (i - 1, i + 1) if 0 <= j < len(slots) and wahl[j]]
        zeit = None
        if auftrag["chronologisch"]:        # zwischen dem, was davor und danach schon feststeht
            lauf = lambda j: aw.lauf[np.argmin(np.where(aw.ci == wahl[j][0], np.abs(aw.t - wahl[j][1]), 1e9))]
            zeit = max((lauf(j) for j in range(i) if wahl[j]), default=0), min((lauf(j) for j in range(i + 1, len(slots)) if wahl[j]), default=1)
        f = aw.waehle(
            d,
            **fest,
            ziel=regie["ziel"][i],
            nachbarn=nb,
            neben=[wahl[j][:2] for j in (i - 1, i + 1) if 0 <= j < len(slots) and wahl[j]],
            grenzen=zeit,
            davor=vor,
        )
        if f is None:       # alle Szenen kürzer als dieser Platz: längsten Clip nehmen, letztes Bild hält notfalls an
            c = max(range(len(clips)), key=lambda c: clips[c].info["dauer"])
            f, aw.warum = (c, 0.0, -9.0), {"fuer": [], "gegen": ["laengste"]}
        wahl[i], warum[i] = f, aw.warum
        aw.belegt.append((f[0], f[1], f[1] + (b - a) / fps * bedarf(eff[i], clips[f[0]].info["fps"], fps)))
    for i, ((a, b, s), (c, t, p)) in enumerate(zip(slots, wahl)):
        plan["plaetze"].append({"nr": i + 1, "von": a, "bis": b, "quelle": clips[c].name, "ab_s": round(t, 3), "stufe": s,
                                "suche": grob[i][0] if i in grob else None, "effekt": eff[i], "originalton": mit_ton(auftrag, clips[c].info["ton"], eff[i]),
                                "uebergang": auftrag["uebergang"] if i and auftrag["uebergang"] in UEBERGANG and b - a > max(.6, 2.2 * UEBERGANG[auftrag["uebergang"]][1]) * fps else "schnitt",
                                "grund": f"{s}e Musikstelle" + (f", gesucht: {grob[i][0]}" if i in grob else ", beste freie Stelle")
                                         + f" (Wert {p:.1f})", "warum": warum[i]})
        if regie["teil"][i]:
            plan["plaetze"][-1]["teil"] = regie["teil"][i]
        if i in regie["rolle"]:
            plan["plaetze"][-1]["rolle"] = regie["rolle"][i]
        if kapitel:
            nr = kap.nummer(anfaenge, a)
            plan["plaetze"][-1]["kapitel"] = nr + 1
            if kapitel[nr].get("filter"):
                plan["plaetze"][-1]["filter"] = [list(f) for f in kapitel[nr]["filter"]]
    if gipfel_in_zeitlupe:
        _gipfel_in_zeitlupe(plan, clips)
    _schon_langsam(plan, clips)
    moment.auf_den_schlag(plan, clips, m, plan["plaetze"], lambda s: _spielraum(plan, clips, s))
    kap.merke(plan)
    plan["stille"] = _stille(m, ab, slots, fps) if auftrag.get("stille") else None
    if auftrag.get("stille") and not plan["stille"]:
        plan["hinweise"].append("Keine Stelle gefunden, an der die Musik deutlich lauter wird, deshalb keine Stille eingebaut.")
    if auftrag.get("ein_take") and len(slots) > 1:
        plan["hinweise"].append(f"Keine Einstellung ist lang genug für One-Take, das Video braucht {len(slots)} Einstellungen.")
    _kamerahinweis(plan, aw)
    _zuschnitt(plan, clips, plan["plaetze"])
    _hinweise(plan, clips)
    schleife_anpassen(plan, clips)
    return plan


def _zurueckgehalten(slots, grob, auftrag, kapitel, aw):
    """Was erst am Ende zu sehen sein soll, wird vorher nicht gezeigt: Abzug je Messpunkt für die Plätze davor. None: nichts dergleichen."""
    zuletzt = ("ende", "hoehepunkt")
    ende = {s["suche"] for s in auftrag["szenen"] if s["wo"] in zuletzt} - {s["suche"] for s in auftrag["szenen"] if s["wo"] not in zuletzt}
    if kapitel or not ende:
        return None
    da = np.max([aw.zeigt(t).astype(float) if aw.zeigt(t) is not None else np.zeros(len(aw.t)) for t in ende], 0)
    return (5. if da.mean() < .3 else 2.) * da          # „am Ende das Brautpaar“: Das ist überall zu sehen, ganz ohne geht es vorher nicht


def _sichere_kapitel(kapitel, aw, augen):
    """(Kapitel nur mit Bildern, die es im Material gibt, Hinweise). „Montage“ als Überschrift muss nicht zu sehen sein, gesagt wird es trotzdem."""
    aus, hinweise = [], []
    for i, k in enumerate(kapitel, 1):
        da = [s for s in k["szenen"] if aw.sicherheit(s["suche"]) >= (SCHWELLE if augen is not None else 1e-9)]
        if fehlt := [f"„{s['suche']}“" for s in k["szenen"] if s not in da]:
            hinweise.append(f"Kapitel {i}: {' und '.join(fehlt)} finde ich im Material nicht sicher" + (", ohne Bildmodell zählen nur Dateinamen" if augen is None else "")
                            + (". Dort nehme ich gute Bilder, die zu keinem anderen Kapitel gehören." if not da else "."))
        aus.append({**k, "szenen": da})
    return aus, hinweise


def _fremde(kapitel, k, aw):
    """Ein Kapitel zeigt lieber nichts, was zu einem anderen gehört"""
    eigene = {s["suche"] for s in kapitel[k]["szenen"]}
    andere = [np.maximum(0, aw.passt(s["suche"])) for x in kapitel for s in x["szenen"] if s["suche"] not in eigene]
    return np.max(andere, 0) if andere else None


def _kamerahinweis(plan, aw):
    nur, ohne = (plan["auftrag"].get(k) or [] for k in ("kamera_nur", "kamera_ohne"))
    if not nur and not ohne:
        return
    nrn, name = [], {c.name: i for i, c in enumerate(aw.clips)}
    for s in plan["plaetze"]:
        j = np.flatnonzero(aw.ci == name[s["quelle"]])
        da = {a for a, feld in kamera.arten(aw.clips[name[s["quelle"]]]).items() if feld[np.argmin(np.abs(aw.t[j] - s["ab_s"]))]}
        if nur and not da & set(nur) or da & set(ohne):
            nrn.append(str(s["nr"]))
    if nrn:
        was = "Nur " + " und ".join(kamera.NAMEN[a] for a in nur) if nur else "Ganz ohne " + " und ".join(kamera.NAMEN[a] for a in ohne)
        plan["hinweise"].append(f"{was}: So viel gibt das Material nicht her. Nicht passend: Szene {', '.join(nrn)}.")


def vergroesserung(info, b, h):
    """Wie stark ein Clip für b x h hochgerechnet wird, mit Zuschnitt. Über 1 fehlen Bildpunkte."""
    qb, qh = info.get("pixel") or (info["breite"], info["hoehe"])
    if b / h > 1.2 and info["breite"] / max(1, info["hoehe"]) < .9:       # steht vor unscharfem Hintergrund
        return h / max(1, qh)
    voll = max(b / max(1, info["breite"]), h / max(1, info["hoehe"]))       # so groß wird der ganze Clip vor dem Zuschnitt
    return max(voll * info["breite"] / max(1, qb), voll * info["hoehe"] / max(1, qh))


def setze_aufloesung(plan, clips):
    """Der Auftrag bestimmt die Größe, auch wenn sie erst nach dem Planen gewünscht wurde. Von Hand gesetzte Größen bleiben."""
    fmt, will = plan["format"], plan["auftrag"].get("aufloesung")
    if will and fmt in MASSE and list(plan["groesse"]) in (masse(fmt), masse(fmt, 2160)):
        plan["groesse"] = masse(fmt, will)
    _pixelhinweis(plan, clips)
    _szenenhinweise(plan)
    _gesichterhinweis(plan, clips)


def _szenenhinweise(plan):
    """Hinweise, die Szenen nennen, passend zum jetzigen Stand. Nach einer Änderung werden bisherige Szenen erst spät wieder eingesetzt."""
    aus = []
    for h in plan.get("hinweise", []):
        if m := re.fullmatch(re.escape(_knapp("@", 7)).replace("@", "(.+)").replace("7", r"\d+"), h):
            s = sum(s["bis"] - s["von"] for s in plan["plaetze"] if s.get("suche") == m[1]) / plan["fps"]
            aus += [_knapp(m[1], s)] if s else []
        elif not h.endswith(GANZ):
            aus.append(h)
    ganz = [str(s["nr"]) for s in plan["plaetze"] if s.get("ganz")]
    plan["hinweise"] = aus + ([f"Szene {', '.join(ganz)}: {GANZ}"] if ganz else [])


def _pixelhinweis(plan, clips):
    idx, pl = {c.name: c for c in clips}, plan["plaetze"]
    plan["hinweise"] = [h for h in plan.get("hinweise", []) if "genug Bildpunkte für 4K" not in h]
    if max(plan["groesse"]) > 1920:
        gut = sum(vergroesserung(idx[s["quelle"]].info, *plan["groesse"]) <= 1.05 for s in pl if s["quelle"] in idx)
        if gut < len(pl) / 2:
            plan["hinweise"].append(
                f"Nur {gut} von {len(pl)} Szenen haben genug Bildpunkte für 4K, der Rest wird hochgerechnet und bleibt weich. In 1080 sieht es genauso aus und ist schneller fertig."
            )


def _spielraum(plan, clips, s):
    """(frühester, spätester Anfang) im Clip, ohne in eine andere Szene der Aufnahme oder des Plans zu geraten"""
    c = next(c for c in clips if c.name == s["quelle"])
    d = quellzeit(s, c.info, plan["fps"])
    a, b = next(((a, b) for a, b in c.szenen if a - .01 <= s["ab_s"] < b), (s["ab_s"], s["ab_s"] + d))
    lo, hi = a + (RAND if a > 0 else 0), b - RAND - d
    for x in plan["plaetze"]:
        if x is not s and x["quelle"] == s["quelle"]:
            v, n = x["ab_s"], x["ab_s"] + quellzeit(x, c.info, plan["fps"])
            if n <= s["ab_s"] + .01:
                lo = max(lo, n)
            elif v >= s["ab_s"] + d - .01:
                hi = min(hi, v - d)
            else:
                return s["ab_s"], s["ab_s"]
    return min(lo, s["ab_s"]), max(hi, s["ab_s"])


ECHT_LANGSAM = 3.2          # ab so viel mehr Bildern als im Video wird aus einer Aufnahme eine wirklich weiche Zeitlupe


def _gipfel_in_zeitlupe(plan, clips):
    """Der Höhepunkt läuft in Zeitlupe, wenn er dafür gefilmt ist. Wer mit 120 Bildern filmt, will das meist, und gesagt wird es auch."""
    idx = {c.name: c for c in clips}
    for s in plan["plaetze"]:
        i = idx[s["quelle"]].info
        if s.get("rolle") == "hoehepunkt" and not s.get("effekt") and not i.get("foto") and not s["originalton"] and i["fps"] >= ECHT_LANGSAM * plan["fps"] and s["bis"] - s["von"] >= plan["fps"]:
            s["effekt"] = "zeitlupe"
            plan["hinweise"].append(f"Szene {s['nr']} ist der Höhepunkt und läuft in Zeitlupe, sie ist mit {i['fps']:.0f} Bildern je Sekunde gefilmt. "
                                    f"Anders gewünscht: „Szene {s['nr']} ohne Zeitlupe“.")


def _schon_langsam(plan, clips):
    """Zeitlupe gewünscht, und der Clip ist schon verlangsamt gespeichert: dann so zeigen, wie er ist. Fehlt dafür der Platz, bleibt die Zeitlupe."""
    idx, fps = {c.name: c for c in clips}, plan["fps"]
    for s in plan["plaetze"]:
        c = idx[s["quelle"]]
        if s.get("effekt") != "zeitlupe" or not begleit.verlangsamt(c.info):
            continue
        d = (s["bis"] - s["von"]) / fps
        a, b = next(((a, b) for a, b in c.szenen if a - .01 <= s["ab_s"] < b), (0, 0))
        ab = min(s["ab_s"], b - RAND - d)
        andere = [(x["ab_s"], x["ab_s"] + quellzeit(x, c.info, fps)) for x in plan["plaetze"] if x is not s and x["quelle"] == s["quelle"]]
        if ab >= a and not any(v < ab + d and ab < n for v, n in andere):         # sonst käme dasselbe Bild zweimal
            s.update(effekt=None, ab_s=round(ab, 3))


def _hinweise(plan, clips):
    """Sagt, was am Material auffällt. Ändert nichts."""
    _pixelhinweis(plan, clips)
    _szenenhinweise(plan)
    idx, pl = {c.name: c for c in clips}, plan["plaetze"]
    fps = plan["fps"]
    if plan["auftrag"].get("fps"):
        wenig = sum(idx[s["quelle"]].info["fps"] < fps * .97 for s in pl)
        if wenig > len(pl) / 2:
            plan["hinweise"].append(f"Die meisten Aufnahmen haben weniger Bilder je Sekunde als die gewünschten {fps}. Bewegungen werden dadurch nicht flüssiger.")
    langsam = {s["quelle"]: s["nr"] for s in reversed(pl) if begleit.verlangsamt(idx[s["quelle"]].info) and s.get("effekt") != "zeitlupe"}
    for q, nr in list(langsam.items())[:3]:
        plan["hinweise"].append(f"{q} (Szene {nr}) ist schon verlangsamt gespeichert, {begleit.verlangsamt(idx[q].info):g}-fach. Deshalb ohne Originalton und ohne weitere Zeitlupe.")
    lupe = [s for s in pl if als_zeitlupe(idx[s["quelle"]].info) and s["quelle"] not in langsam and not s.get("effekt")]
    if lupe:
        s = lupe[0]
        f = idx[s["quelle"]].info["fps"]
        plan["hinweise"].append(f"{s['quelle']} ist mit {f:.0f} Bildern je Sekunde gefilmt und läuft hier in normalem Tempo. Für weiche Zeitlupe: \"Szene {s['nr']} in Zeitlupe\".")


def quellzeit(s, info, fps):
    """Sekunden aus der Quelle, die Szene s verbraucht"""
    return (s["bis"] - s["von"]) / fps * bedarf(s.get("effekt"), info["fps"], fps)


def _stille(m, ab, slots, fps):
    """Ein Schlag Stille direkt vor dem stärksten Anstieg der Musik. [von, bis] in Bildern oder None."""
    e = lambda x: energie_bei(m, ab + x / fps)
    sprung = [(e(a) - np.mean([e(x) for x in np.linspace(max(0, a - 4 * fps), a - 1, 6)]), a) for a, *_ in slots[1:] if a > 2 * fps]
    if not sprung or max(sprung)[0] < .25:
        return None
    a = max(sprung)[1]
    return [a - max(4, round(min(.6, 60 / m["bpm"]) * fps)), a]


def _effekte(slots, auftrag, grob):
    """Effekt je Platz: aus dem Szenenwunsch, sonst aus den allgemeinen Effektwünschen."""
    n = len(slots)
    aus = [grob[i][1] if i in grob else None for i in range(n)]
    for e in auftrag.get("effekte", []):
        # überall heißt: jede vierte Szene. Effekte wirken nur, solange sie selten sind.
        platz = {"anfang": [0], "ende": [n - 1], "mitte": [n // 2]}.get(e["wo"], range(min(2, n - 1), n, 4))
        for i in platz:
            aus[i] = aus[i] or e["name"]
    return aus


def _zuschnitt(plan, clips, plaetze, alt=None):
    """Bildausschnitt je Szene. alt: Fassung davor, was dort schon dieselbe Stelle zeigt, wird nicht noch einmal gemessen."""
    idx, bekannt = {c.name: c for c in clips}, {}
    if alt and alt.get("groesse") and abs(alt["groesse"][0] / alt["groesse"][1] - plan["groesse"][0] / plan["groesse"][1]) < .01:
        bekannt = {(s["quelle"], s["ab_s"], s.get("effekt")): s for s in alt["plaetze"] if "ausschnitt" in s}
    def setze(s, lage, ganz, weg=None):
        s["ausschnitt"] = lage
        for k, w in (("ganz", ganz), ("wandert", weg if not s.get("effekt") else None)):
            s.pop(k, None)
            if w:
                s[k] = w
    lang, offen = lambda s, p: (s["bis"] - s["von"]) / p["fps"], []
    for s in plaetze:
        x = bekannt.get((s["quelle"], s["ab_s"], s.get("effekt")))
        if x and abs(lang(x, alt) - lang(s, plan)) < .25:
            setze(s, x["ausschnitt"], x.get("ganz"), x.get("wandert"))
        else:
            offen.append(s)
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        for s, w in zip(offen, pool.map(lambda s: bildweg(idx[s["quelle"]], s["ab_s"], quellzeit(s, idx[s["quelle"]].info, plan["fps"]), plan["groesse"][0] / plan["groesse"][1]), offen)):
            setze(s, *w)
    _farbangleich(plan, idx)


def _farbangleich(plan, idx):
    """Primäre Farbkorrektur: Helligkeit und Farbstich der Szenen vorsichtig aneinander angleichen. Mit Vorbild gelten dessen Farben."""
    from . import farbe as fa
    fa.nach_vorbild(plan, idx)
    if plan["auftrag"].get("vorbild"):
        for s in plan["plaetze"]:
            s.pop("korrektur", None)
        return
    if not plan["auftrag"].get("farbangleich"):
        for s in plan["plaetze"]:
            s.pop("korrektur", None)
        return
    farbe = []
    for s in plan["plaetze"]:
        c = idx[s["quelle"]]
        farbe.append(np.maximum(c.farbe[np.argmin(np.abs(c.t - s["ab_s"] - .5))], 4))
    farbe = np.array(farbe)
    ziel = np.clip(np.median(farbe.mean(1)), 70, 150)
    for s, f in zip(plan["plaetze"], farbe):
        gamma = np.clip(np.log(f.mean() / 255) / np.log(ziel / 255), .75, 1.35)
        kanal = np.clip((f.mean() / f) ** .4, .88, 1.12)
        s["korrektur"] = [round(float(x), 3) for x in (gamma, *kanal)]


def pruefe(plan, clips):
    """Harte Prüfung vor dem Rendern. Gibt eine Fehlerliste zurück."""
    f, soll = [], 0
    fehlt = [k for k, t in (("auftrag", dict), ("musik", dict), ("groesse", list), ("format", str)) if not isinstance(plan.get(k), t)]
    if fehlt:
        return ["Es fehlt: " + ", ".join(fehlt)]
    zahl = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if not isinstance(plan.get("plaetze"), list) or not plan["plaetze"] or not isinstance(plan.get("bilder"), int) or plan.get("fps") not in RATEN:
        return ["Es fehlen Szenen, Bildzahl oder eine gültige Bildrate (24, 25, 30, 50, 60)"]
    for i, s in enumerate(plan["plaetze"], 1):
        if not isinstance(s, dict) or not isinstance(s.get("von"), int) or not isinstance(s.get("bis"), int) or not zahl(s.get("ab_s")) or not isinstance(s.get("quelle"), str):
            return [f"Platz {i}: von, bis, ab_s oder quelle fehlt oder ist keine Zahl"]
        if s.get("effekt") and s["effekt"] not in SZENENEFFEKT:
            f.append(f"Platz {i}: unbekannter Effekt {s['effekt']}")
        s.setdefault("uebergang", "schnitt"), s.setdefault("originalton", False), s.setdefault("nr", i)
        if s["uebergang"] != "schnitt" and s["uebergang"] not in UEBERGANG:
            f.append(f"Platz {i}: unbekannter Übergang {s['uebergang']}")
    dauer, infos = {c.name: c.info["dauer"] for c in clips}, {c.name: c.info for c in clips}
    for i, s in enumerate(plan["plaetze"], 1):
        if s["von"] != soll:
            f.append(f"Platz {i}: Lücke oder Überlappung bei Bild {s['von']} (erwartet {soll})")
        if s["bis"] <= s["von"]:
            f.append(f"Platz {i}: Länge ist null oder negativ")
        if s["quelle"] not in dauer:
            f.append(f"Platz {i}: Datei fehlt: {s['quelle']}")
        elif not 0 <= s["ab_s"] < dauer[s["quelle"]]:
            f.append(f"Platz {i}: Startzeit {s['ab_s']} liegt außerhalb von {s['quelle']}")
        elif s.get("effekt") in (None, *SZENENEFFEKT):
            fehlt_s = s["ab_s"] + quellzeit(s, infos[s["quelle"]], plan["fps"]) - dauer[s["quelle"]]
            t = f"Szene {i}: Die Aufnahme ist {fehlt_s:.1f} s zu kurz, so lange steht das letzte Bild."
            if fehlt_s > .15 and t not in plan.setdefault("hinweise", []):
                plan["hinweise"].append(t)
        soll = s["bis"]
    if soll != plan["bilder"]:
        f.append(f"Plan endet bei Bild {soll} statt {plan['bilder']}")
    return f


def szenen_mit(plan, clips, augen, text):
    """Nummern der Szenen, in denen das Motiv zu sehen ist"""
    aw = Auswahl(clips, augen, takes=True)
    da, idx, nrn = aw.zeigt(text), {c.name: i for i, c in enumerate(clips)}, []
    for s in plan["plaetze"]:
        c = idx.get(s["quelle"])
        if c is None:
            continue
        im, bis = aw.ci == c, s["ab_s"] + quellzeit(s, clips[c].info, plan["fps"])
        mitte = np.abs(aw.t - (s["ab_s"] + bis) / 2) + 1e9 * ~im
        treffer = im & (aw.t >= s["ab_s"]) & (aw.t <= bis)
        treffer[mitte.argmin()] = True              # kurze Szene zwischen zwei Messpunkten
        if da[treffer].any():
            nrn.append(s["nr"])
    return nrn


def _gesichterhinweis(plan, clips):
    """Wer keine Gesichter will, muss wissen, wo doch eins ist und wie sicher das ist"""
    wer = next((x for x in plan["auftrag"].get("meiden") or [] if personen.meint_gesichter(x)), None)
    plan["hinweise"] = [h for h in plan.get("hinweise", []) if h != personen.FEHLT and not h.startswith("Ohne Gesichter: ")]
    if not wer:
        return
    if personen.gesichter_da(clips) is None:
        plan["hinweise"].append(personen.FEHLT)
    elif nrn := szenen_mit(plan, clips, None, wer):
        plan["hinweise"].append(f"Ohne Gesichter: In Szene {', '.join(map(str, nrn))} ist trotzdem eins zu sehen, das Material gibt nicht genug anderes her.")
    else:
        plan["hinweise"].append("Ohne Gesichter: Ich habe keins gefunden. Ganz kleine oder abgewandte kann ich übersehen, sieh das Video vor dem Veröffentlichen an.")


def mehr_davon(plan, clips, m, augen, text, wo=None, regel=None):
    """„Mehr Marschkapelle“: Szenen neben den vorhandenen zeigen jetzt auch das Motiv. Liefert (vorher, nachher), None: nicht sicher gefunden."""
    au, pl = plan["auftrag"], plan["plaetze"]
    aw = Auswahl(clips, augen, list(au["meiden"]), nur=au.get("nur"), ohne=au.get("ohne"), takes=True).nur_kamera(au)
    gut = aw.gute(text)
    if gut is None:
        return None
    meint = lambda s: bool(s["suche"]) and text.lower() in s["suche"].lower()
    da = sorted({*szenen_mit(plan, clips, augen, text), *(s["nr"] for s in pl if meint(s))})
    idx = {c.name: i for i, c in enumerate(clips)}
    for q in [*({**s, "dauer_s": quellzeit(s, clips[idx[s["quelle"]]].info, plan["fps"])} for s in pl), *plan.get("gesperrt", [])]:
        if q["quelle"] in idx:
            gut &= ~((aw.ci == idx[q["quelle"]]) & (aw.t > q["ab_s"] - .5) & (aw.t < q["ab_s"] + q["dauer_s"]))
    rest, n = .8 * aw.sekunden(gut), len(pl)
    soll = max(1 if n < 6 else 2, round(len(da) / 2) if da else round(n / 5))
    nah = {"anfang": lambda s: s["nr"], "ende": lambda s: -s["nr"]}.get(wo) or (
        (lambda s: (min(abs(s["nr"] - d) for d in da), -s["nr"])) if da else (lambda s: ((s["nr"] - 1) % max(2, n // soll) != 1, s["nr"])))
    wuensche, ziele = [s["suche"] for s in pl], []
    for s in sorted((s for s in pl if s["nr"] not in da and not s.get("fest")), key=nah):
        d = quellzeit(s, {"fps": plan["fps"]}, plan["fps"])
        if len(ziele) == soll:
            break
        if d > rest or s["suche"] and wuensche.count(s["suche"]) < 2:        # der letzte Rest eines anderen Wunsches bleibt
            continue
        rest -= d
        wuensche.remove(s["suche"])
        ziele.append(s["nr"])
    if ziele:
        tausche(plan, sorted(ziele), clips, m, augen, suche=text, regel=regel)
    return len(da), len(da) + len(ziele)


def freie_auswahl(plan, clips, augen, regel=None):
    """Auswahl, für die alles vergeben ist, was der Plan schon zeigt oder gezeigt hat"""
    au = plan["auftrag"]
    aw = Auswahl(clips, augen, list(au["meiden"]) + list((regel or {}).get("meiden", [])), False, au.get("wackeln_ok", False),
                 nur=au.get("nur"), ohne=au.get("ohne"), takes=au.get("takes")).nur_kamera(au)
    idx = {c.name: i for i, c in enumerate(clips)}
    for s in plan["plaetze"]:
        aw.belegt.append((idx[s["quelle"]], s["ab_s"], s["ab_s"] + quellzeit(s, clips[idx[s["quelle"]]].info, plan["fps"])))
    for q in plan.get("gesperrt", []):
        if q["quelle"] in idx:
            aw.belegt.append((idx[q["quelle"]], q["ab_s"], q["ab_s"] + q["dauer_s"]))
    return aw


def tausche(plan, nummern, clips, m, augen, suche=None, regel=None):
    """Ersetzt einzelne Plätze. Die bisherigen Stellen sind gesperrt, alles andere bleibt unverändert."""
    au, aw, idx = plan["auftrag"], freie_auswahl(plan, clips, augen, regel), {c.name: i for i, c in enumerate(clips)}
    for nr in nummern:
        if not 1 <= nr <= len(plan["plaetze"]):
            raise MonkFehler(f"Szene {nr} gibt es nicht. Der Plan hat {len(plan['plaetze'])} Szenen.")
        s = plan["plaetze"][nr - 1]
        d = (s["bis"] - s["von"]) / plan["fps"] * (SZENENEFFEKT[s["effekt"]][1] if s.get("effekt") else 1)
        w = suche or s["suche"]
        nb = [idx[plan["plaetze"][j]["quelle"]] for j in (nr - 2, nr) if 0 <= j < len(plan["plaetze"])]
        neben = [(idx[plan["plaetze"][j]["quelle"]], plan["plaetze"][j]["ab_s"]) for j in (nr - 2, nr) if 0 <= j < len(plan["plaetze"])]
        f = aw.waehle(d, wunsch=aw.wunsch(w, d), nachbarn=nb, neben=neben, glatt=1.96 * plan["fps"] if s.get("effekt") == "zeitlupe" else None,
                      energie=energie_bei(m, plan["musik"]["ab_s"] + s["von"] / plan["fps"]))
        if f is None:
            raise MonkFehler(f"Für Szene {nr} ({d:.1f} s) gibt es keine andere Stelle, die lang genug ist.")
        plan.setdefault("gesperrt", []).append({"quelle": s["quelle"], "ab_s": s["ab_s"], "dauer_s": round(d, 3)})
        for k in ("dazu", "hinten", "name", "teil"):
            if s.pop(k, None) and k == "name":
                plan.setdefault("hinweise", []).append(f"Szene {nr} zeigt jetzt etwas anderes, deshalb ist der Name dort weg.")
        s.update(quelle=clips[f[0]].name, ab_s=round(f[1], 3), suche=w, grund=f"ausgetauscht{', gesucht: ' + w if w else ''} (Wert {f[2]:.1f})", warum=aw.warum,
                 originalton=mit_ton(au, clips[f[0]].info["ton"], s.get("effekt")))
        aw.belegt.append((f[0], f[1], f[1] + quellzeit(s, clips[f[0]].info, plan["fps"])))
        _zuschnitt(plan, clips, [s])
    return plan