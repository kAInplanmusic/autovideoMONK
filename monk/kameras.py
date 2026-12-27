"""Mehrere Kameras oder mehrere Playback-Takes: über den Ton auf dieselbe Zeit legen und umschneiden. Rechnet nur auf diesem Rechner.

Erst grob über den Lautstärkeverlauf, dann fein über den Klang selbst. Wer nicht sicher passt, bleibt draußen und wird genannt.
"""
import re

import numpy as np

from . import MonkFehler
from . import sprache as sp

SR, HOP, FENSTER = sp.SR, 80, 400       # Lautstärkeverlauf alle 5 ms
BAENDER = (120, 300, 600, 1200, 2400, 4000, 7000)
MEHRDEUTIG = 1.3
SICHER = 1.25                       # so viel stärker als die zweitbeste Lage muss die beste sein
DEUTLICH = .25                       # so ähnlich muss der Klang sein, wenn mehrere Lagen gleich gut passen
MIN_GEMEINSAM = 4.0                 # Sekunden


def gemeint(text):
    """„Mit zwei Kameras gefilmt, hochkant“, „Multicam“ -> was sonst noch gewünscht ist. None, wenn es um etwas anderes geht."""
    from .rede import _finde, ohne_treffer
    zahl = r"(?:mehrere[nr]?|verschiedene[nr]?|alle[nr]?|beide[nr]?|zwei|drei|vier|fünf|[2-9]|multiple|several|two|three|four|both|all)"
    m = _finde(text, rf"\b(?:(?:mit|aus|von|die|den|meine[nr]?|with|from|on|the|my)\s+)*{zahl}\s+"
                     r"(?:kameras|kamera-?perspektiven|cameras|cams)\b(?!\s+(?:auf|im|am|an|in|neben|unter|hinter|vor|von|on|at)\b)"
                     rf"|\b(?:mit|von|with|on)\s+{zahl}\s+(?:handys|smartphones|iphones|phones)\s+(?:gefilmt|aufgenommen|gedreht|filmed|recorded)\b"
                     r"|\bmulti-?cam(?:era)?\b(?:[\s-](?:schnitt|video|edit))?|\bmehr-?kamera-?\w*"
                     r"|\b(?:die\s+)?kameras\s+(?:über\s+den\s+ton\s+)?(?:gleich\s?setz\w*|synchron\w*|umschneid\w*|zusammenschneid\w*)(?:\s+und\s+umschneid\w*)?")
    return ohne_treffer(text, *m.span()) if m else None


def _verlauf(x):
    """Einsätze: wo es plötzlich lauter wird, getrennt nach sechs Tonhöhenbereichen. Rauschen und Hall einer Kamera stören dann nur einen Teil davon."""
    n, fenster = max(0, (len(x) - FENSTER) // HOP + 1), np.hanning(FENSTER).astype(np.float32)
    if n < 100:
        return np.zeros((len(BAENDER) - 1, 100), np.float32)
    e = np.empty((len(BAENDER) - 1, n), np.float32)
    grenzen = [round(f * FENSTER / SR) for f in BAENDER]
    stuecke = np.lib.stride_tricks.sliding_window_view(x, FENSTER)[::HOP]
    for a in range(0, n, 20000):                # in Portionen, eine Stunde Ton braucht sonst Gigabytes
        k = np.abs(np.fft.rfft(stuecke[a:a + 20000] * fenster)) ** 2
        e[:, a:a + 20000] = [k[:, u:o].sum(1) for u, o in zip(grenzen, grenzen[1:])]
    e = np.log(e + np.percentile(e, 20, axis=1, keepdims=True) + 1e-9)          # was unter dem Grundrauschen liegt, zählt kaum
    d = np.zeros_like(e)
    d[:, 6:-6] = (e[:, 9:-3] - e[:, 3:-9])          # die Ränder bleiben leer: Dass eine Datei anfängt, ist kein Einsatz
    d -= d.mean(1, keepdims=True)
    s = d.std(1, keepdims=True) + 1e-9
    return np.clip(d / s, -4, 4)


def _kreuz(a, b):
    """Kreuzkorrelation: Wert k gehört zu b, das k - (len(b) - 1) Schritte nach a beginnt"""
    n = 1 << int(np.ceil(np.log2(a.shape[1] + b.shape[1])))
    return sum(np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(y[::-1], n), n) for x, y in zip(a, b))[:a.shape[1] + b.shape[1] - 1]


def versatz(haupt, x, va=None):
    """(Beginn, Gang, Sicherheit): Zeitpunkt in haupt, zu dem x beginnt. Sicherheit unter SICHER heißt: passt nicht zusammen."""
    a, b = va if va is not None else _verlauf(haupt), _verlauf(x)
    k = _kreuz(a, b)
    lage = np.arange(len(k)) - (b.shape[1] - 1)
    gemeinsam = np.minimum(a.shape[1], lage + b.shape[1]) - np.maximum(0, lage)
    roh = k
    k = np.where(gemeinsam >= min(MIN_GEMEINSAM * SR / HOP, .8 * min(a.shape[1], b.shape[1])), k / np.sqrt(np.maximum(gemeinsam, 1)), 0)
    i = int(np.argmax(k))
    rest = k.copy()
    rest[max(0, i - 40):i + 41] = 0
    sicher = float(k[i] / max(rest.max(), 1e-9))
    if sicher < SICHER and gemeinsam[i] > 10 * SR / HOP and roh[i] / (len(a) * max(1, gemeinsam[i])) > DEUTLICH:
        sicher = MEHRDEUTIG         # derselbe Klang, aber der Song wiederholt sich Ton für Ton
    grob = lage[i] * HOP / SR
    return (*_fein(haupt, x, grob), sicher)


def _fein(haupt, x, grob, je=2.0, spiel=.15):
    """(Beginn, Gang) auf den Ton genau, an den lautesten Stellen gemessen. Mittlerer Wert, damit eine gestörte Stelle nicht zählt.
    Gang: So viele Sekunden je Sekunde läuft die Uhr dieser Kamera anders. Über eine Stunde kommen leicht ein paar Bilder zusammen."""
    von, bis = max(0, grob), min(len(haupt) / SR, grob + len(x) / SR)
    stellen = np.arange(von + spiel, bis - je - spiel, max(je, (bis - von) / 12))
    if not len(stellen):
        return grob, 0.0
    laut = lambda t: float(np.abs(haupt[int(t * SR):int((t + je) * SR)]).mean())
    werte = []
    for t in sorted(stellen, key=laut)[-9:]:
        h = haupt[int((t - spiel) * SR):int((t + je + spiel) * SR)]
        y = x[int((t - grob) * SR):int((t - grob + je) * SR)]
        if len(y) < SR or len(h) <= len(y):
            continue
        n = 1 << int(np.ceil(np.log2(len(h) + len(y))))
        s = np.fft.rfft(h, n) * np.conj(np.fft.rfft(y, n))
        k = np.fft.irfft(s / (np.abs(s) + 1e-3 * np.abs(s).max() + 1e-12), n)[:len(h) - len(y) + 1]
        werte.append((t, grob - spiel + int(np.argmax(k)) / SR))
    if not werte:
        return grob, 0.0
    mitte = float(np.median([w for _, w in werte]))
    steil = [(w2 - w1) / (t2 - t1) for i, (t1, w1) in enumerate(werte) for t2, w2 in werte[i + 1:] if abs(t2 - t1) > 60]
    gang = float(np.median(steil)) if len(steil) >= 6 else 0.0
    if not 1e-6 < abs(gang) < 3e-4 or abs(gang) * (bis - von) < .008:
        return mitte, 0.0
    return float(np.median([w - gang * t for t, w in werte])), gang


def beginn(lage, t):
    """Wann die Aufnahme angefangen hat, so gerechnet, dass sie zum Zeitpunkt t der Hauptzeit genau passt"""
    return lage[0] + lage[1] * t


def setze_gleich(p, clips, haupt=None, melde=print):
    """Legt alle Clips mit Ton auf eine Zeit. Liefert (Hauptton: (Name, Reihe), {Clip: (Beginn, Gang, Sicherheit)}, [nicht passende])."""
    from .musik import lade
    mit = [c for c in clips if c.info["ton"] and not c.info.get("foto")]
    if not mit:
        raise MonkFehler("Zum Gleichsetzen brauche ich Clips mit Ton.")
    toene = {}
    for c in mit:
        melde(f"höre {c.name} ...")
        toene[c.name] = sp.ton(c)
    lieder = {p.rel(f): f for f in p.musik()}
    if haupt:
        nah = [n for n in [*lieder, *toene] if haupt.lower() in n.lower()]
        if len(nah) != 1:
            raise MonkFehler(f"„{haupt}“ " + (f"passt auf mehrere Dateien: {', '.join(nah[:5])}." if nah else "finde ich hier nicht.") + f" Vorhanden: {', '.join([*lieder, *toene][:12])}")
        kandidaten = nah
    else:           # ein eigener Tonmitschnitt oder der Song des Playbacks klingt besser als jede Kamera
        kandidaten = [*lieder, max(toene, key=lambda n: len(toene[n]))]
    bestes = None
    for k in kandidaten:
        x = lade(lieder[k], SR, 1).reshape(-1) if k in lieder else toene[k]
        va = _verlauf(x)
        lage = {n: versatz(x, y, va) if n != k else (0.0, 0.0, 99.0) for n, y in toene.items()}
        gut = {n: v for n, v in lage.items() if v[2] >= SICHER}
        if gut and (bestes is None or len(gut) > len(bestes[1])):
            bestes = ((k, x), gut)
    fehlt = [n for n in toene if bestes is None or n not in bestes[1]]
    if bestes is None or bestes[0][0] not in lieder and len(bestes[1]) < 2:
        raise MonkFehler("Die Aufnahmen passen vom Ton her nicht zusammen. Zeigen sie wirklich dieselbe Zeit, und ist überall Ton drauf? Sonst nenn die Tondatei: --ton DATEI")
    return bestes[0], bestes[1], fehlt


def bereich(lage, dauer, ende):
    """Längstes Stück der Hauptzeit, in dem immer mindestens eine Kamera läuft"""
    stuecke = []
    for a, b in sorted((max(0, o), min(ende, o + dauer[n])) for n, (o, *_) in lage.items()):
        if stuecke and a <= stuecke[-1][1] + .02:
            stuecke[-1][1] = max(stuecke[-1][1], b)
        elif b > a:
            stuecke.append([a, b])
    return max(stuecke, key=lambda s: s[1] - s[0])


def _gespraech(x):
    """Im Gespräch gibt es ständig kurze Stille, in Musik fast nie. Sprache hat sonst für die Takterkennung manchmal einen „Takt“."""
    from .rede import Ton
    still = Ton(x)
    still = np.concatenate([[False], still.db <= still.grenze, [False]])
    kanten = np.flatnonzero(still[1:] != still[:-1])
    return sum(b - a >= 30 for a, b in zip(kanten[::2], kanten[1::2])) > len(x) / SR / 12


def _punkte_gespraech(ton, von, bis, laenge):
    """Umschneiden in Sprechpausen, nie mitten im Wort. Ohne Pause nach der doppelten Zeit an der leisesten Stelle."""
    aus, t = [von], von
    while bis - t > laenge * 1.4:
        a, b = ton.luecke(t + laenge * .6, min(bis - 1, t + laenge * 1.6))
        t = (a + b) / 2
        aus.append(t)
    return [*aus, bis]


def plan(clips, haupt, lage, fps, fmt, m, datei, von, bis, laenge=None, sprecher=False):
    """Schnittplan: durchgehender Hauptton, dazu wechselnde Kameras"""
    import json
    from .auftrag import LEER
    from .formate import MASSE
    from .plan import raster
    from .rede import Ton
    von = round(von, 4)
    bilder, idx = int((bis - von) * fps), {c.name: c for c in clips}
    if bilder < fps:
        raise MonkFehler("Die Aufnahmen überschneiden sich zu kurz.")
    musik = m["takt_sicher"] and not sprecher and not _gespraech(haupt[1])
    if musik:
        slots = [(a, b, s) for a, b, s in raster(m, von, bilder / fps, fps, 2 / laenge if laenge else .7)]
    else:
        p = [round((t - von) * fps) for t in _punkte_gespraech(Ton(haupt[1]), von, von + bilder / fps, laenge or 6)]
        slots = [(a, b, "mittel") for a, b in zip(p, p[1:]) if b > a]
    pegel, ab_wann = _pegel(idx, lage) if sprecher else None, lambda n, t: beginn(lage[n], t)
    plaetze, davor, dran = [], None, dict.fromkeys(lage, 0)
    for a, b, stufe in slots:
        t0, t1 = von + a / fps, von + b / fps
        da = [n for n in lage if ab_wann(n, t0) <= t0 + .5 / fps and ab_wann(n, t0) + idx[n].info["dauer"] >= t1 - .5 / fps]
        if not da:          # hier endet oder beginnt gerade eine Kamera: die nehmen, die am meisten davon zeigt
            da = [max(lage, key=lambda n: min(t1, ab_wann(n, t0) + idx[n].info["dauer"]) - max(t0, ab_wann(n, t0)))]
        def note(n):
            c, o = idx[n], ab_wann(n, t0)
            i = (c.t >= t0 - o - .5) & (c.t <= t1 - o + .5)
            ruhe = -float(np.median(c.wackeln[i])) * .15 if i.any() else 0
            if pegel is not None:
                return pegel(n, t0, t1) + (.8 if n == davor else 0)
            return ruhe - dran[n] / max(1, sum(dran.values())) - (9 if n == davor else 0)
        n = max(da, key=note)
        ab = min(max(0, t0 - ab_wann(n, t0)), idx[n].info["dauer"] - 1 / fps)
        if plaetze and n == davor and plaetze[-1]["quelle"] == n:
            plaetze[-1]["bis"] = b
            continue
        grund = "hier ist es an dieser Kamera am lautesten" if sprecher else "Wechsel auf dem Takt" if musik else "Wechsel in einer Sprechpause"
        plaetze.append({"nr": len(plaetze) + 1, "von": a, "bis": b, "stufe": stufe, "quelle": n, "ab_s": round(ab, 6), "suche": None, "grund": grund, "warum": None,
                        "uebergang": "schnitt", "effekt": None, "originalton": False})
        dran[n] += b - a
        davor = n
    au = {**json.loads(json.dumps(LEER)), "bauart": "kameras", "musik": datei, "format": fmt, "fps": fps, "dauer_s": bilder / fps, "musik_ab": von}
    return {"schema": "autovideomonk/1", "version": 0, "text": "Mehrere Kameras", "auftrag": au, "format": fmt, "fps": fps, "groesse": list(MASSE[fmt]), "bilder": bilder,
            "musik": {"datei": datei, "ab_s": von, "bpm": m["bpm"], "takt_sicher": bool(musik)},
            "kameras": {n: [round(x[0], 6), x[1], round(idx[n].info["dauer"], 3)] for n, x in lage.items()}, "plaetze": plaetze, "stille": None, "hinweise": []}


def _pegel(idx, lage):
    """Wie laut ist es an dieser Kamera, verglichen mit ihrem eigenen Mittel? Das Mikrofon am Sprecher steigt am stärksten."""
    from .rede import Ton
    t = {n: Ton(sp.ton(idx[n])) for n in lage}

    def f(n, a, b):
        d = t[n].db[max(0, int((a - beginn(lage[n], a)) * 100)):max(1, int((b - beginn(lage[n], a)) * 100))]
        return (float(np.percentile(d, 75)) - float(np.percentile(t[n].db, 75))) / 6 if len(d) else -9.0
    return f


def tonspur(p, clip):
    """Ton eines Clips als eigene Datei, genau ab seinem ersten Bild. Liegt in monks Ordner, das Original bleibt, wie es ist."""
    from .ff import ffmpeg
    ziel = p.pfad("ton", re.sub(r"[^\w.-]+", "_", clip.name) + ".flac")
    ffmpeg("-v", "error", "-y", "-copyts", "-i", clip.pfad, "-map", f"0:a:{clip.info.get('tonspur', 0)}",
           "-af", f"asetpts=PTS-{clip.info.get('start', 0):.6f}/TB,aresample=48000:async=1:first_pts=0", "-ac", 2, "-c:a", "flac", ziel)
    return p.rel(ziel)


def laufende(plan, s, dauer=None):
    """{Kamera: Stelle in ihrer Datei} für alle, die während der ganzen Szene s laufen. dauer: {Kamera: Sekunden}, sonst wie im Schnittplan gemerkt"""
    t0, d = plan["musik"]["ab_s"] + s["von"] / plan["fps"], (s["bis"] - s["von"]) / plan["fps"]
    aus = {}
    for n, x in (plan.get("kameras") or {}).items():
        lang = dauer.get(n) if dauer is not None else x[2] if len(x) > 2 else 1e9          # Pläne bis 0.4.0 kennen die Dauer nicht
        if lang is not None and -.02 <= t0 - beginn(x, t0) <= lang - d + .1:
            aus[n] = t0 - beginn(x, t0)
    return aus


def andere(plan, clips, nr, wunsch=None):
    """Szene nr zeigt denselben Augenblick mit einer anderen Kamera. wunsch: ihr Name oder ein Teil davon."""
    s, lage = plan["plaetze"][nr - 1], plan.get("kameras") or {}
    laeuft = laufende(plan, s, {c.name: c.info["dauer"] for c in clips})
    if wunsch:
        wahl = [n for n in lage if n == wunsch] or [n for n in lage if wunsch.lower() in n.lower()]
        if len(wahl) != 1:
            raise MonkFehler(f"„{wunsch}“ {'passt auf mehrere Kameras' if wahl else 'ist keine der Kameras'}. Es gibt: {', '.join(lage)}.")
        if wahl[0] not in laeuft:
            raise MonkFehler(f"{wahl[0]} läuft bei Szene {nr} nicht durch.")
    else:
        namen = list(lage)
        ab = namen.index(s["quelle"]) if s["quelle"] in namen else 0
        wahl = [n for n in namen[ab + 1:] + namen[:ab] if n in laeuft]
        if not wahl:
            raise MonkFehler(f"Bei Szene {nr} läuft keine andere Kamera.")
    s.update(quelle=wahl[0], ab_s=round(max(0, laeuft[wahl[0]]), 6), grund="Kamera von dir gewählt")


def kameras(a):
    """Befehl monk kameras"""
    from . import musik
    from .bau import erfahrung_ohne_wahl, fertig_rechnen, melde
    from .material import einlesen
    from .plan import form_und_rate
    from .projekt import Projekt
    p = Projekt(a.ordner)
    clips, probleme = einlesen(p, None, melde)
    haupt, lage, fehlt = setze_gleich(p, clips, a.ton, melde)
    idx = {c.name: c for c in clips}
    ende = len(haupt[1]) / SR
    print(f"Hauptton: {haupt[0]}")
    for n, (o, gang, _) in lage.items():
        if n != haupt[0]:
            print(f"  {n}: {'beginnt' if o >= 0 else 'lief schon'} {abs(o):.2f} s {'später' if o >= 0 else 'vorher'}"
                  + (f", die Uhr läuft anders, {abs(gang) * 6e4:.1f} ms je Minute sind ausgeglichen" if gang else ""))
    mehr = [n for n, x in lage.items() if x[2] == MEHRDEUTIG]
    von, bis = bereich(lage, {n: idx[n].info["dauer"] for n in lage}, ende)
    von, bis = max(von, a.von or 0), min(bis, a.bis or ende)
    datei = haupt[0] if haupt[0] not in idx else tonspur(p, idx[haupt[0]])
    fmt, fps = form_und_rate([idx[n] for n in lage], a.format, a.fps)
    m = musik.analysiere(p.wurzel / datei, p.cache)
    pl = plan(clips, haupt, lage, fps, fmt, m, datei, von, bis, a.laenge, a.sprecher)
    pl["hinweise"] = [*probleme, *([f"Der Song wiederholt sich, {', '.join(mehr)} könnte auch an eine andere Stelle gehören. Bitte Lippen prüfen."] if mehr else []),
                      *([f"Vom Ton her passt nicht dazu und bleibt draußen: {', '.join(fehlt)}."] if fehlt else []),
                      *([f"Ohne Ton und deshalb draußen: {', '.join(stumm)}."] if (stumm := [c.name for c in clips if not c.info["ton"]]) else [])]
    pl["auftrag"].update(getattr(a, "dazu", {}))
    pl["erfahrung"] = erfahrung_ohne_wahl(pl, "mehrere Kameras")
    r = fertig_rechnen(p, clips, pl, a.vorschau)
    if not getattr(a, "knapp", False):
        print("Andere Kamera an einer Stelle: monk aendere ORDNER \"Szene 3 austauschen\"")
    return r


def melde_an(neu, bildform):
    x = neu("kameras", kameras, "Mehrere Kameras oder Playback-Takes über den Ton gleichsetzen und umschneiden")
    x.add_argument("ordner")
    x.add_argument("--ton", metavar="DATEI", help="diese Tondatei oder der Ton dieses Clips zählt, sonst sucht monk den besten")
    x.add_argument("--laenge", type=float, metavar="SEKUNDEN", help="so lang bleibt eine Kamera etwa im Bild")
    x.add_argument("--sprecher", action="store_true", help="immer die Kamera, deren Mikrofon gerade am lautesten ist")
    x.add_argument("--von", type=float, metavar="SEKUNDE", help="erst ab hier, gerechnet im Hauptton")
    x.add_argument("--bis", type=float, metavar="SEKUNDE")
    bildform(x)
    x.add_argument("--vorschau", action="store_true")
