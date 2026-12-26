"""Zweiter Blick auf den fertigen Schnitt: eintönig, springend oder wiederholt? Nur Handwerk, keine Note. Ob ein Video berührt, kann niemand ausrechnen."""
import numpy as np

from .effekte import bedarf

EINTOENIG = 8           # so viele fast gleich lange Szenen hintereinander
GLEICH = .12            # so wenig unterscheiden sich ihre Längen
SPRUNG_S = 20           # zwei Stellen derselben Aufnahme, die so nah beieinander liegen, sehen fast gleich aus
NAHTLOS_S = .12


def _strecke(s, info, fps):
    return s["ab_s"], s["ab_s"] + (s["bis"] - s["von"]) / fps * bedarf(s.get("effekt"), info["fps"], fps)


def _reihe(nrn):
    return ", ".join(map(str, nrn[:-1])) + f" und {nrn[-1]}" if len(nrn) > 1 else str(nrn[0])


def _aehnlich(c, a, b):
    """Sehen zwei Zeitpunkte einer Aufnahme fast gleich aus?"""
    i, j = (int(np.argmin(np.abs(c.t - x))) for x in (a, b))
    if getattr(c, "vek", None) is not None and len(c.vek) == len(c.t):
        x, y = c.vek[i], c.vek[j]
        return float(x @ y / max(1e-9, np.linalg.norm(x) * np.linalg.norm(y))) > .9
    x, y = c.farbe[i], c.farbe[j]
    return float(np.abs(np.asarray(x) - np.asarray(y)).mean()) < .06


def eintoenig(plan):
    """Lange Strecken im Gleichschritt. Folgt der Schnitt einem sicheren Takt, ist er gewollt, solange die Musik gleich bleibt."""
    takt = plan["musik"].get("datei") and plan["musik"].get("takt_sicher")
    pl, aus, i = plan["plaetze"], [], 0
    n = [s["bis"] - s["von"] for s in pl]
    while i < len(n):
        j = i + 1
        while j < len(n) and abs(n[j] - np.mean(n[i:j])) <= max(1.5, GLEICH * np.mean(n[i:j])):
            j += 1
        if j - i >= EINTOENIG and (not takt or len({s.get("stufe") for s in pl[i:j]}) > 1):
            aus.append(f"Szene {pl[i]['nr']} bis {pl[j - 1]['nr']} sind alle fast gleich lang, das kann eintönig wirken. Zum Beispiel: \"Szene {pl[(i + j) // 2]['nr']} doppelt so lang\".")
        i = j
    return aus


def spruenge(plan, clips):
    """Zwei Szenen hintereinander aus derselben Einstellung: Das Bild hüpft, statt zu wechseln"""
    idx, aus = {c.name: c for c in clips}, []
    for a, b in zip(plan["plaetze"], plan["plaetze"][1:]):
        c = idx.get(a["quelle"])
        if a["quelle"] != b["quelle"] or c is None or c.info.get("foto") or b.get("uebergang", "schnitt") != "schnitt" or a.get("nah") != b.get("nah") or a.get("geteilt") or b.get("geteilt"):
            continue
        (a0, a1), (b0, _) = _strecke(a, c.info, plan["fps"]), _strecke(b, c.info, plan["fps"])
        szene = lambda t: next((k for k, (x, y) in enumerate(c.szenen) if x - 1e-6 <= t < y), -1)
        if abs(b0 - a1) <= NAHTLOS_S or min(abs(b0 - a1), abs(b0 - a0)) > SPRUNG_S or szene(min(a1, a0 + .1)) != szene(b0):
            continue
        if _aehnlich(c, max(a0, a1 - .3), b0):
            aus.append((a["nr"], b["nr"]))
    return aus


def wiederholt(plan, clips):
    """Dieselbe Stelle einer Aufnahme kommt noch einmal"""
    idx, aus, pl = {c.name: c for c in clips}, [], plan["plaetze"]
    s = [_strecke(x, idx[x["quelle"]].info, plan["fps"]) if x["quelle"] in idx and not idx[x["quelle"]].info.get("foto") else None for x in pl]
    for i in range(len(pl)):
        for j in range(i + 1, len(pl)):
            if s[i] and s[j] and pl[i]["quelle"] == pl[j]["quelle"]:
                gemeinsam = min(s[i][1], s[j][1]) - max(s[i][0], s[j][0])
                if gemeinsam > .4 * min(s[i][1] - s[i][0], s[j][1] - s[j][0]):
                    aus.append((pl[i]["nr"], pl[j]["nr"]))
    return aus


def hinweise(plan, clips):
    """Was am Schnitt auffällt, in Worten. Leer heißt: nichts Handwerkliches gefunden, nicht: gutes Video."""
    au = plan.get("auftrag") or {}
    if au.get("bauart") == "kameras":           # dort ist jeder Schnitt ein Wechsel der Kamera, die Längen kommen vom Lied
        return []
    aus = [] if au.get("bauart") else eintoenig(plan)
    if (p := spruenge(plan, clips)) and not au.get("wort"):
        if au.get("bauart") == "rede":
            aus.append(f"An {len(p)} Stellen springt das Bild ein wenig, weil etwas herausgeschnitten ist. --naeher verdeckt das." if len(p) > 1 else
                       f"Zwischen Szene {p[0][0]} und {p[0][1]} springt das Bild ein wenig. --naeher verdeckt das.")
        else:
            aus += [f"Szene {a} und {b} zeigen fast dasselbe Bild, der Schnitt dazwischen wirkt wie ein Sprung. Zum Beispiel: \"Szene {b} austauschen\"." for a, b in p[:3]]
            if len(p) > 3:
                aus.append(f"Solche Sprünge gibt es noch {len(p) - 3} Mal.")
    if p := wiederholt(plan, clips):
        aus.append("Dieselbe Stelle kommt zweimal: Szene " + "; Szene ".join(_reihe(list(x)) for x in p[:3]) + (f" und {len(p) - 3} weitere" if len(p) > 3 else "")
                   + ". Mehr Material oder ein kürzeres Video hilft.")
    return aus
