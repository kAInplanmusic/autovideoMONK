"""Schnittplan: Raster aus der Musik, dann für jeden Platz die beste Stelle im Material."""
import re

import numpy as np

from . import MonkFehler
from .material import RAND, ausschnitt
from .musik import energie_bei, stufe
from .sehen import SCHWELLE

ZIEL_S = {"ruhig": 4.0, "mittel": 2.3, "laut": 1.6}
MASSE = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}


def raster(m, ab, dauer, fps, tempo=1.0, faktor=None, tempo_bei=None):
    """Schnittpunkte in Bildern. Jeder Punkt wird einzeln aus der Musikzeit gerundet, Fehler summieren sich nie."""
    faktor = faktor or {}
    n = round(dauer * fps)
    idx = [i for i, t in enumerate(m["schlaege"]) if ab - .02 <= t < ab + dauer]
    if not idx:
        return [(0, n, "mittel")]
    lage = lambda i: (i - m["phase"]) % 4
    punkte, i, ende = [(0, stufe(energie_bei(m, ab)))], idx[0], idx[-1]
    if m["schlaege"][i] - ab > .4:
        punkte.append((round((m["schlaege"][i] - ab) * fps), stufe(energie_bei(m, m["schlaege"][i]))))
    while i <= ende:
        t = m["schlaege"][i]
        s = stufe(energie_bei(m, t))
        takt = np.median(np.diff(m["schlaege"][max(0, i - 4):i + 5]))
        tp = tempo * (tempo_bei((t - ab) / dauer) if tempo_bei else 1)
        ziel = ZIEL_S[s] * faktor.get(s, 1.0) / tp
        if s == "laut" and ((i - m["phase"]) // 4) % 2:
            ziel /= 2       # jeder zweite Takt doppelt so schnell: Wechsel statt Dauerfeuer
        schritt = min((1, 2, 4, 8, 16), key=lambda k: abs(np.log(k * takt / ziel)))
        # auf Taktgrenzen einrasten: lange Einstellungen beginnen auf der Eins
        block = min(schritt, 4)
        rest = lage(i) % block
        i += schritt - rest if rest else schritt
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


class Auswahl:
    """Bewertet Fenster [t, t+d] im Material. Alle Werte liegen als Felder vor, daher schnell auch bei Stunden an Material."""

    def __init__(self, clips, augen=None, meiden=(), chronologisch=False):
        self.clips, self.augen, self.chrono = clips, augen, chronologisch
        self.ci = np.concatenate([np.full(len(c.t), i) for i, c in enumerate(clips)])
        self.t = np.concatenate([c.t for c in clips]).astype(float)
        self.scharf = _rang(np.concatenate([c.schaerfe for c in clips]))
        self.beweg = _rang(np.concatenate([c.bewegung for c in clips]))
        w = np.concatenate([c.wackeln for c in clips])
        self.wackel = np.clip((w - 1.0) / 2.5, 0, 1)
        h = np.concatenate([c.hell for c in clips])
        self.unbrauchbar = (h < 16) | (h > 248)
        self.leer = np.clip((22 - np.concatenate([c.kontrast for c in clips])) / 14, 0, 1)   # kaum etwas zu sehen
        self.vek = np.concatenate([c.vek for c in clips]) if augen is not None else None
        # Szene zu jedem Messpunkt
        self.sz = np.zeros(len(self.t), int)
        self.sa, self.sb = np.zeros(len(self.t)), np.zeros(len(self.t))
        for i, c in enumerate(clips):
            for j, (a, b) in enumerate(c.szenen):
                k = (self.ci == i) & (self.t >= a - 1e-6) & (self.t < b + 1e-6)
                self.sz[k], self.sa[k], self.sb[k] = j, a, b
        self.ab = np.where(self.sa > 0, np.maximum(self.t, self.sa + RAND), self.t)     # frühester sauberer Start je Messpunkt
        self.meiden = [self._z(self._sim(m)) for m in meiden]
        self.belegt = []            # (clip, von, bis)
        self.folge = []             # Clip-Reihenfolge
        gesamt = np.cumsum([0] + [c.info["dauer"] for c in clips])
        self.lauf = (gesamt[self.ci] + self.t) / max(gesamt[-1], 1e-6)

    # --- Inhalt ---------------------------------------------------------
    def _sim(self, text):
        s = np.zeros(len(self.t))
        if self.augen is not None:
            s = self.vek @ self.augen.texte([text])[0]
        return s

    @staticmethod
    def _z(s):
        return np.clip((s - s.mean()) / s.std(), -2, 4) if s.std() > 1e-9 else np.zeros(len(s))

    def _name(self, text):
        """Dateinamen zählen mit: 'drehbank_01.mp4' passt zu 'Drehbank'."""
        w = [x for x in re.findall(r"[^\W\d_]+", text.lower()) if len(x) >= 3]

        def passt(name):
            teile = re.findall(r"[^\W\d_]+", name.lower())
            return any(x in teile if len(x) < 4 else any(x[:max(4, len(x) - 2)] in y for y in teile) for x in w)
        treffer = np.array([passt(c.name.rsplit(".", 1)[0]) for c in self.clips], float)
        return treffer[self.ci]

    def passt(self, text):
        return self._z(self._sim(text)) + 1.5 * self._name(text)

    def sicherheit(self, text):
        """Bester Rohtreffer. Unter SCHWELLE heißt: vermutlich nicht im Material."""
        if self._name(text).any():
            return 1.0
        return float(np.sort(self._sim(text))[-3:].mean()) if self.augen is not None else 0.0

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
        if self.augen is None:
            return -2.0 * (self._name(text) == 0) if self._name(text).any() else np.zeros(len(self.t))
        s = self._sim(text)
        grenze = (s.mean() + np.sort(s)[-max(3, len(s) // 50):].mean()) / 2
        return np.where((s < grenze) & (self._name(text) == 0), -2.5, 0.0)

    def bewerte(self, d, wunsch=None, energie=.5, platz=.5, allgemein=(), nachbarn=()):
        ok = self.ab + d <= self.sb - RAND + 1e-6
        p = np.zeros(len(self.t))
        if wunsch is not None:
            p += 1.3 * wunsch
        for a in allgemein:
            p += .8 * a / len(allgemein)
        for m in self.meiden:
            p -= 1.3 * np.maximum(0, m)
        p += .7 * self.scharf - 1.2 * self.wackel - 1.5 * self.leer - .7 * np.abs(self.beweg - energie)
        p = self._fenster(p, d)
        p -= 6 * (self._fenster(self.unbrauchbar.astype(float), d) > 0)
        if self.chrono:
            p -= 6 * np.abs(self.lauf - platz)
        for c, a, b in self.belegt:
            im = self.ci == c
            p[im & (self.ab < b) & (self.ab + d > a)] -= 7
            p[im & (np.abs(self.t - a) < 4)] -= .5
        zaehler = np.bincount([c for c, *_ in self.belegt], minlength=len(self.clips)) if self.belegt else np.zeros(len(self.clips))
        p -= .35 * (zaehler - zaehler.mean() if len(self.belegt) else zaehler)[self.ci]
        for c in nachbarn:
            p[self.ci == c] -= 1.6 if wunsch is None else .8
        return p, ok

    def waehle(self, d, **kw):
        """(clip, ab, punkte) oder None, wenn kein Fenster lang genug ist."""
        p, ok = self.bewerte(d, **kw)
        if not ok.any():
            return None
        i = int(np.argmax(np.where(ok, p, -1e9)))
        return int(self.ci[i]), float(self.ab[i]), float(p[i])

    def suche(self, text, n=8, d=2.0):
        p = self._fenster(self.passt(text), d) + .3 * self.scharf - .5 * self.wackel
        aus, weg = [], np.zeros(len(p), bool)
        for i in np.argsort(-p):
            if weg[i] or self.unbrauchbar[i]:
                continue
            aus.append({"datei": self.clips[self.ci[i]].name, "ab_s": round(float(self.t[i]), 2),
                        "treffer": round(float(self._sim(text)[i]), 3)})
            weg |= (self.ci == self.ci[i]) & (np.abs(self.t - self.t[i]) < 6)
            if len(aus) >= n:
                break
        return aus


def _wuensche(slots, szenen):
    """Verteilt Szenenwünsche auf Plätze: Anfang vorn, Ende hinten, Mitte der Reihe nach dazwischen."""
    n, aus = len(slots), {}
    gr = {w: [s["suche"] for s in szenen if s["wo"] == w] for w in ("anfang", "mitte", "ende")}
    k = lambda l: min(max(len(l), round(n * .18)), max(len(l), n // 2)) if l else 0
    va, ve = min(n, k(gr["anfang"])), k(gr["ende"])
    ve = min(ve, n - va) or (1 if gr["ende"] and n > 1 else 0)
    for liste, von, bis in ((gr["anfang"], 0, va), (gr["mitte"], va, n - ve), (gr["ende"], n - ve, n)):
        platz = list(range(max(0, von), max(von, bis)))
        for j, i in enumerate(platz):
            if liste:
                aus[i] = liste[min(len(liste) - 1, j * len(liste) // len(platz))]
    return aus


def baue(clips, m, auftrag, augen=None, regel=None, melde=print):
    """Kompletter Plan aus Material, Musikdaten und Auftrag."""
    regel = regel or {}
    vorhanden = sum(c.info["dauer"] for c in clips)
    hinweise = []
    dauer = auftrag["dauer_s"]
    if dauer is None:
        dauer = min(m["dauer"], 60.0, max(8.0, vorhanden * .8))
        hinweise.append(f"Keine Länge genannt, nehme {dauer:.0f} s.")
    if dauer > m["dauer"] + .05:
        hinweise.append(f"Musik ist nur {m['dauer']:.0f} s lang, Video wird darauf gekürzt.")
        dauer = m["dauer"]
    if dauer < 2:
        raise MonkFehler("Das Video muss mindestens 2 Sekunden lang sein.")
    if vorhanden < dauer:
        hinweise.append(f"Nur {vorhanden:.0f} s Material für {dauer:.0f} s Video, Stellen wiederholen sich.")
    fpsn = [c.info["fps"] for c in clips]
    fps = 30 if np.mean([28 < f % 60.5 or f > 58 for f in fpsn]) > .5 else 25
    from .musik import bester_start
    ab = auftrag.get("musik_ab") if auftrag.get("musik_ab") is not None else bester_start(m, dauer)
    ab = max(0.0, min(float(ab), m["dauer"] - dauer))
    fmt = auftrag["format"] or ("9:16" if np.mean([c.info["hoehe"] > c.info["breite"] for c in clips]) > .6 else "16:9")
    plan = {"schema": "autovideomonk/1", "auftrag": auftrag, "fps": fps, "format": fmt, "groesse": list(MASSE[fmt]),
            "bilder": round(dauer * fps), "musik": {"ab_s": round(ab, 4), "bpm": m["bpm"], "takt_sicher": m["takt_sicher"]},
            "plaetze": [], "hinweise": hinweise}
    return fuelle(plan, clips, m, auftrag, augen, regel)


def fuelle(plan, clips, m, auftrag, augen, regel):
    ta, te = auftrag.get("tempo_anfang", 1), auftrag.get("tempo_ende", 1)
    fps, ab, dauer = plan["fps"], plan["musik"]["ab_s"], plan["bilder"] / plan["fps"]
    slots = raster(m, ab, dauer, fps, auftrag["tempo"], regel.get("tempo"),
                   lambda x: ta if x < .25 else te if x > .75 else 1)
    aw = Auswahl(clips, augen, list(auftrag["meiden"]) + list(regel.get("meiden", [])), auftrag["chronologisch"])
    allg = [aw.passt(s["suche"]) for s in auftrag["szenen"] if s["wo"] == "ueberall"]
    wahl, grob = [None] * len(slots), _wuensche(slots, auftrag["szenen"])
    for s in auftrag["szenen"]:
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
            grob = _wuensche(slots, auftrag["szenen"])
        else:
            i += 1
    wahl = [None] * len(slots)
    # Wunschplätze zuerst, sonst nimmt ihnen ein beliebiger Platz die beste Stelle weg
    for i in sorted(range(len(slots)), key=lambda i: (i not in grob, i)):
        a, b, s = slots[i]
        d = (b - a) / fps
        e = energie_bei(m, ab + a / fps)
        nb = [wahl[j][0] for j in (i - 1, i + 1) if 0 <= j < len(slots) and wahl[j]]
        w = aw.passt(grob[i]) + aw.strenge(grob[i]) if i in grob else None
        f = aw.waehle(d, wunsch=w, energie=e, platz=i / max(1, len(slots) - 1), allgemein=allg, nachbarn=nb)
        if f is None:       # alle Szenen kürzer als dieser Platz: längsten Clip nehmen, letztes Bild hält notfalls an
            c = max(range(len(clips)), key=lambda c: clips[c].info["dauer"])
            f = (c, 0.0, -9.0)
        wahl[i] = f
        aw.belegt.append((f[0], f[1], f[1] + d))
    for i, ((a, b, s), (c, t, p)) in enumerate(zip(slots, wahl)):
        plan["plaetze"].append({"nr": i + 1, "von": a, "bis": b, "quelle": clips[c].name, "ab_s": round(t, 3), "stufe": s,
                                "suche": grob.get(i), "originalton": bool(auftrag["originalton"] and clips[c].info["ton"]),
                                "uebergang": auftrag["uebergang"] if i and b - a > fps else "schnitt",
                                "grund": f"{s}e Musikstelle" + (f", gesucht: {grob[i]}" if i in grob else ", beste freie Stelle")
                                         + f" (Wert {p:.1f})"})
    _zuschnitt(plan, clips, plan["plaetze"])
    return plan


def _zuschnitt(plan, clips, plaetze):
    idx = {c.name: c for c in clips}
    for s in plaetze:
        s["ausschnitt"] = ausschnitt(idx[s["quelle"]], s["ab_s"], (s["bis"] - s["von"]) / plan["fps"], plan["groesse"][0] / plan["groesse"][1])


def pruefe(plan, clips):
    """Harte Prüfung vor dem Rendern. Gibt eine Fehlerliste zurück."""
    f, soll = [], 0
    dauer = {c.name: c.info["dauer"] for c in clips}
    for i, s in enumerate(plan["plaetze"], 1):
        if s["von"] != soll:
            f.append(f"Platz {i}: Lücke oder Überlappung bei Bild {s['von']} (erwartet {soll})")
        if s["bis"] <= s["von"]:
            f.append(f"Platz {i}: Länge ist null oder negativ")
        if s["quelle"] not in dauer:
            f.append(f"Platz {i}: Datei fehlt: {s['quelle']}")
        elif not 0 <= s["ab_s"] < dauer[s["quelle"]]:
            f.append(f"Platz {i}: Startzeit {s['ab_s']} liegt außerhalb von {s['quelle']}")
        soll = s["bis"]
    if soll != plan["bilder"]:
        f.append(f"Plan endet bei Bild {soll} statt {plan['bilder']}")
    return f


def tausche(plan, nummern, clips, m, augen, suche=None, regel=None):
    """Ersetzt einzelne Plätze. Die bisherigen Stellen sind gesperrt, alles andere bleibt unverändert."""
    au = plan["auftrag"]
    aw = Auswahl(clips, augen, list(au["meiden"]) + list((regel or {}).get("meiden", [])), False)
    idx = {c.name: i for i, c in enumerate(clips)}
    for s in plan["plaetze"]:
        aw.belegt.append((idx[s["quelle"]], s["ab_s"], s["ab_s"] + (s["bis"] - s["von"]) / plan["fps"]))
    for q in plan.get("gesperrt", []):
        if q["quelle"] in idx:
            aw.belegt.append((idx[q["quelle"]], q["ab_s"], q["ab_s"] + q["dauer_s"]))
    for nr in nummern:
        if not 1 <= nr <= len(plan["plaetze"]):
            raise MonkFehler(f"Szene {nr} gibt es nicht. Der Plan hat {len(plan['plaetze'])} Szenen.")
        s = plan["plaetze"][nr - 1]
        d = (s["bis"] - s["von"]) / plan["fps"]
        w = suche or s["suche"]
        nb = [idx[plan["plaetze"][j]["quelle"]] for j in (nr - 2, nr) if 0 <= j < len(plan["plaetze"])]
        f = aw.waehle(d, wunsch=aw.passt(w) + aw.strenge(w) if w else None, nachbarn=nb,
                      energie=energie_bei(m, plan["musik"]["ab_s"] + s["von"] / plan["fps"]))
        if f is None:
            raise MonkFehler(f"Für Szene {nr} ({d:.1f} s) gibt es keine andere Stelle, die lang genug ist.")
        plan.setdefault("gesperrt", []).append({"quelle": s["quelle"], "ab_s": s["ab_s"], "dauer_s": round(d, 3)})
        s.update(quelle=clips[f[0]].name, ab_s=round(f[1], 3), suche=w, grund=f"ausgetauscht{', gesucht: ' + w if w else ''} (Wert {f[2]:.1f})",
                 originalton=bool(au["originalton"] and clips[f[0]].info["ton"]))
        aw.belegt.append((f[0], f[1], f[1] + d))
        _zuschnitt(plan, clips, [s])
    return plan
