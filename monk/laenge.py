"""Einzelne Szenen entfernen, verschieben, verlängern, kürzen oder durch eine bestimmte Stelle ersetzen. Die übrigen rücken nach, die Schnitte bleiben auf dem Schlag."""
import copy

import numpy as np

from . import MonkFehler, fassung, kapitel, plan as pl

MIN_S = .32


def _platz_fuer(clip, s, bild, fps):
    """Startzeit, ab der bild Bilder in die Aufnahme passen, sonst None"""
    return fassung._start(clip, s["ab_s"], bild / fps * pl.bedarf(s.get("effekt"), clip.info["fps"], fps))


def aendere(plan, clips, m, raus=(), laengen=(), schieben=(), folge=None):
    """raus: Nummern. schieben: (Nummer, "anfang"|"ende"|"vor"|"nach", andere Nummer). laengen: (Nummer, "auf"|"um"|"mal", Wert).
    Alle Nummern meinen die Fassung davor. Schreibt plan["umbau"], was geschah."""
    plan.setdefault("hinweise", [])
    fps, alt, idx = plan["fps"], list(plan["plaetze"]), {c.name: c for c in clips}
    raus, mit = set(raus), bool(plan["musik"].get("datei")) and not plan["auftrag"].get("bauart")        # in Sprechvideos gibt das Gesprochene die Länge vor
    if len(raus) >= len(alt):
        raise MonkFehler("Dann bliebe keine Szene übrig. Sag mir, was stattdessen zu sehen sein soll.")
    schlag = np.round((np.array(m["schlaege"]) - plan["musik"]["ab_s"]) * fps).astype(int) if mit else np.array([], int)
    ende = int((m["dauer"] - plan["musik"]["ab_s"]) * fps + 1e-6) if mit else 10 ** 9
    mind, wunsch, texte = max(6, round(MIN_S * fps)), {}, []
    for nr, art, x in laengen:
        s = alt[nr - 1]
        d = wunsch.get(nr, s["bis"] - s["von"])
        wunsch[nr] = max(mind, round(x * fps if art == "auf" else d + x * fps if art == "um" else d * x))
    if folge:           # chronologisch, aber jede Szene bleibt in ihrem Kapitel
        folge = sorted(folge, key=lambda nr: alt[nr - 1].get("kapitel") or 0)
    geordnet, folge = folge, list(folge or range(1, len(alt) + 1))
    for nr, wohin, ziel in schieben:
        if nr in raus or nr == ziel or wohin in ("vor", "nach") and ziel in raus:
            raise MonkFehler("Verschieben und Entfernen passen hier nicht zusammen. Sag es bitte nacheinander.")
        folge.remove(nr)
        neben = folge[0] if wohin == "anfang" else folge[-1] if wohin == "ende" else ziel
        folge.insert(0 if wohin == "anfang" else len(folge) if wohin == "ende" else folge.index(ziel) + (wohin == "nach"), nr)
        if "kapitel" in alt[neben - 1]:         # gehört jetzt zum Kapitel am neuen Ort
            alt[nr - 1] = {**alt[nr - 1], "kapitel": alt[neben - 1]["kapitel"]}
    neu, pos, grenze, letzter = [], 0, [], [n for n in folge if n not in raus][-1]
    for nr in folge:
        s = alt[nr - 1]
        if nr in raus:
            plan.setdefault("gesperrt", []).append({"quelle": s["quelle"], "ab_s": s["ab_s"], "dauer_s": round(pl.quellzeit(s, idx[s["quelle"]].info, fps), 3)})
            continue
        d, z, clip, letzte = s["bis"] - s["von"], copy.deepcopy(s), idx[s["quelle"]], nr == letzter
        ziel = pos + wunsch.get(nr, d)
        # Schnitte, die auf einem Schlag lagen, suchen sich nach dem Nachrücken den nächsten. Das Ende des Videos ist frei.
        moeglich = schlag[(schlag >= pos + mind) & (schlag <= ende)]
        auf = lambda t, wo: int(wo[np.argmin(np.abs(wo - t))]) if len(wo) else t
        if not letzte and len(moeglich) and (nr in wunsch or nr == len(alt) or np.abs(schlag - s["bis"]).min() <= 1):
            if nr in wunsch:        # wer länger sagt, bekommt mindestens einen Schlag mehr
                moeglich = moeglich[moeglich > pos + d + 1] if wunsch[nr] > d else moeglich[moeglich < pos + d - 1] if wunsch[nr] < d else moeglich
            ziel = auf(ziel, moeglich)
        ziel = min(ziel, ende)
        if nr in wunsch and wunsch[nr] > d:
            ab = _platz_fuer(clip, s, ziel - pos, fps)
            for t in sorted((int(x) for x in moeglich if pos + d < x < ziel), reverse=True) if ab is None and not letzte else ():
                if (ab := _platz_fuer(clip, s, t - pos, fps)) is not None:
                    ziel = t
                    break
            if ab is None or ziel - pos <= d:
                raise MonkFehler(f"Szene {nr} geht nicht länger: " + ("Der Song ist dafür zu kurz." if ziel - pos <= d and ziel >= ende else
                                 f"Die Aufnahme gibt an dieser Stelle nicht mehr her. Sag zum Beispiel: Szene {nr} austauschen, oder Szene {nr} in Zeitlupe."))
            z["ab_s"] = ab
            if wunsch[nr] - (ziel - pos) > max(.6 * fps, .2 * wunsch[nr]):
                plan["hinweise"].append(
                    f"Szene {nr} steht {fassung.komma((ziel - pos) / fps)} statt der gewünschten {fassung.komma(wunsch[nr] / fps)} Sekunden, mehr gibt "
                    f"{'der Song' if ziel >= ende else 'die Aufnahme'} nicht her."
                )
        elif ziel - pos > d and (ab := _platz_fuer(clip, s, ziel - pos, fps)) is not None:
            z["ab_s"] = ab          # durchs Einrasten ein paar Bilder länger
        elif ziel - pos > d:
            ziel = pos + d
        if ziel - pos < mind:
            raise MonkFehler("Der Song ist dafür zu kurz. Kürze oder entferne erst eine andere Szene.")
        if nr in wunsch:
            if ziel - pos == d:
                raise MonkFehler(f"Szene {nr} ist mit {fassung.komma(d / fps)} Sekunden schon so kurz, wie es im Takt geht.")
            texte.append(f"Szene {nr} {'länger' if ziel - pos > d else 'kürzer'} ({fassung.komma((ziel - pos) / fps)} statt {fassung.komma(d / fps)} Sekunden)")
        z.update(nr=len(neu) + 1, von=pos, bis=ziel)
        z["uebergang"] = fassung.erlaubt(z["uebergang"] if nr > 1 else plan["auftrag"].get("uebergang") or "schnitt", z, fps) if neu else "schnitt"
        grenze.append((s["von"], pos))
        neu.append(z)
        pos = ziel
    if pos < 2 * fps:
        raise MonkFehler("Dann wäre das Video kürzer als 2 Sekunden.")
    da = [n for n in folge if n not in raus]
    texte += [f"Szene {nr} verschoben, jetzt Szene {da.index(nr) + 1}" for nr, *_ in schieben if da.index(nr) + 1 != nr]
    if geordnet:
        texte.append("chronologisch geordnet" if folge != list(range(1, len(alt) + 1)) else "war schon chronologisch")
    if raus:
        texte.insert(0, f"{fassung.nenne(sorted(raus))} entfernt")
    if plan.get("stille"):          # sitzt direkt vor einem Schnitt und wandert mit ihm
        von, bis = plan["stille"]
        ort = next((n for a, n in grenze if a == bis and n), None)
        plan["stille"] = [max(0, ort - (bis - von)), ort] if ort else None
    davor = {**plan, "plaetze": alt}
    plan.update(plaetze=neu, bilder=pos, umbau=[*plan.get("umbau", []), *texte])
    plan["auftrag"]["dauer_s"] = pos / fps
    kapitel.ordne(plan)
    pl._zuschnitt(plan, clips, neu, davor)


def setze(plan, clips, nr, stelle):
    """Szene nr zeigt ab jetzt genau diese Stelle: "clip.mp4@12.5" """
    name, _, t = stelle.rpartition("@")
    treffer = [c for c in clips if c.name == name] or [c for c in clips if c.name.rsplit("/", 1)[-1] == name]
    try:
        t = float(t.replace(",", "."))
    except ValueError:
        t = -1
    if len(treffer) != 1 or not 0 <= t < treffer[0].info["dauer"]:
        raise MonkFehler(f"Die Stelle {stelle} finde ich nicht. Richtig ist zum Beispiel: clip.mp4@12.5")
    c, s, fps = treffer[0], plan["plaetze"][nr - 1], plan["fps"]
    d = (s["bis"] - s["von"]) / fps * pl.bedarf(s.get("effekt"), c.info["fps"], fps)
    ab = fassung._start(c, t, d)
    if ab is None:      # über einen Schnitt im Clip hinweg, sonst so spät es geht
        if d > c.info["dauer"]:
            raise MonkFehler(f"{c.name} ist mit {fassung.komma(c.info['dauer'])} Sekunden zu kurz für Szene {nr}.")
        ab = round(min(t, c.info["dauer"] - d), 3)
    s.update(quelle=c.name, ab_s=ab, suche=None, grund="ausgetauscht, von Hand gewählt", warum=None, fest=True,
             originalton=pl.mit_ton(plan["auftrag"], c.info["ton"], s.get("effekt")))
    pl._zuschnitt(plan, clips, [s])
