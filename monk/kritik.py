"""Zweiter Blick auf den fertigen Schnitt: eintönig, springend oder wiederholt? Nur Handwerk, keine Note. Ob ein Video berührt, kann niemand ausrechnen."""
import numpy as np

from . import kamera
from .effekte import bedarf
from .ff import ffmpeg_stuecke, sonde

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


FARBSTICH, HELLER = .1, 1.4         # so verschieden müssen zwei Szenen am selben Ort mindestens aussehen
SELBER_ORT = .86                    # wie bibliothek.AEHNLICH


def farbsprung(plan, clips):
    """Zwei Szenen hintereinander zeigen fast dasselbe Motiv, aber mit anderem Farbstich oder anderer Helligkeit. Ohne Bildmodell weiß monk das nicht."""
    au, idx, aus = plan.get("auftrag") or {}, {c.name: c for c in clips}, []
    if au.get("farbangleich") or au.get("vorbild"):
        return aus
    for a, b in zip(plan["plaetze"], plan["plaetze"][1:]):
        x, y = idx.get(a["quelle"]), idx.get(b["quelle"])
        if x is None or y is None or x is y or any(getattr(c, "vek", None) is None for c in (x, y)):
            continue
        i, j = int(np.argmin(np.abs(x.t - _strecke(a, x.info, plan["fps"])[1]))), int(np.argmin(np.abs(y.t - b["ab_s"])))
        if float(x.vek[i] @ y.vek[j]) < SELBER_ORT * float(np.linalg.norm(x.vek[i]) * np.linalg.norm(y.vek[j])):
            continue
        f, g = np.maximum(x.farbe[i], 4), np.maximum(y.farbe[j], 4)
        if np.abs(f / f.mean() - g / g.mean()).max() > FARBSTICH or max(f.mean(), g.mean()) / min(f.mean(), g.mean()) > HELLER:
            aus.append((a["nr"], b["nr"]))
    return aus


NAH_S = .28             # so weit vor und nach dem Schnitt wird die Bewegung gemessen
_WOHIN = {(0, 1): "nach rechts", (0, -1): "nach links", (1, 1): "nach oben", (1, -1): "nach unten"}


def _wohin(v):
    """Schwenk oder Zoom aus (seitlich, hoch, Zoom) je Sekunde: (Achse, Richtung), None: steht, unklar oder schräg"""
    if np.isnan(v).any():
        return None
    k = int(np.argmax(np.abs(v[:2])))
    if abs(v[2]) > max(kamera.ZOOM, .8 * abs(v[k])):
        return 2, int(np.sign(v[2]))
    return (k, int(np.sign(v[k]))) if abs(v[k]) > kamera.BEWEGT and abs(v[k]) > 2 * abs(v[1 - k]) else None


def gegenlaeufig(plan, video):
    """Harte Schnitte, an denen die Kamera erst in die eine und sofort danach in die andere Richtung geht. Gemessen am fertigen Bild, also samt Zuschnitt und Effekten."""
    fps, i = plan["fps"], sonde(video)
    d = max(2, round(NAH_S * fps))
    stellen = {b["von"]: (a["nr"], b["nr"]) for a, b in zip(plan["plaetze"], plan["plaetze"][1:])
               if b.get("uebergang", "schnitt") == "schnitt" and min(a["bis"] - a["von"], b["bis"] - b["von"]) >= d + 2}
    if not stellen:
        return []
    br, h = kamera.BREITE, max(16, round(kamera.BREITE * i["hoehe"] / i["breite"] / 2) * 2)
    if h > 1.3 * br:
        br, h = max(16, round(kamera.BREITE ** 2 / h / 2) * 2), kamera.BREITE
    will = {n + x for n in stellen for x in (-1 - d, -1, 0, d)}
    film = ffmpeg_stuecke(br * h, "-i", video, "-map", "0:v:0", "-an", "-vf", f"scale={br}:{h}:flags=area,format=gray", "-f", "rawvideo", "-")
    da = {n: np.frombuffer(roh, np.uint8).reshape(h, br) for n, roh in enumerate(film) if n in will and len(roh) == br * h}
    aus = []
    for n, nrn in stellen.items():
        if not all(n + x in da for x in (-1 - d, -1, 0, d)):
            continue
        vor, nach = (_wohin(np.array(kamera._schritt(da[x], da[y])) * fps / d * (-1, 1, 1)) for x, y in ((n - 1 - d, n - 1), (n, n + d)))
        if vor and nach and vor[0] == nach[0] and vor[1] == -nach[1]:
            aus.append((*nrn, "Die Kamera fährt erst " + ("heran und dann weg" if vor[1] > 0 else "weg und dann heran") if vor[0] == 2 else
                        f"Die Kamera schwenkt erst {_WOHIN[vor]} und dann {_WOHIN[nach]}"))
    return aus



def wirkung_hinweise(plan):
    """Messbare Hinweise gegen die Wirkung. Keine Note."""
    aus, pl = [], plan.get("plaetze") or []
    if len(pl) < 2:
        return aus
    # Höhepunkt kürzer als die Szene davor
    for i, s in enumerate(pl[1:], 1):
        if s.get("rolle") == "hoehepunkt":
            davor = pl[i - 1]
            if (s["bis"] - s["von"]) < (davor["bis"] - davor["von"]):
                aus.append(f"Der Höhepunkt (Szene {s['nr']}) ist kürzer als die Szene davor. Zum Beispiel: \"Szene {s['nr']} länger\".")
    # Erstes Bild deutlich ruhiger/dunkler (vereinfacht über Länge)
    if pl and (pl[0]["bis"] - pl[0]["von"]) > 1.5 * np.mean([s["bis"] - s["von"] for s in pl]):
        aus.append(f"Die erste Szene ist deutlich länger als der Rest. Zum Beispiel: \"Szene 1 kürzer\".")
    return aus




def lautstaerke_hinweis(video):
    """Leichte Loudness-Prüfung mit ebur128 (falls FFmpeg es kann)."""
    if not video or not Path(video).exists():
        return []
    try:
        import subprocess
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True, timeout=30
        )
        out = r.stderr
        hinweise = []
        # Integrated loudness
        if "I:" in out:
            for line in out.splitlines():
                if "I:" in line and "LUFS" in line:
                    try:
                        lufs = float(line.split("I:")[1].split()[0])
                        if lufs < -30:
                            hinweise.append(f"Sehr leise (ca. {lufs:.1f} LUFS). Vielleicht normalisieren?")
                        elif lufs > -8:
                            hinweise.append(f"Sehr laut (ca. {lufs:.1f} LUFS). Könnte übersteuern.")
                    except Exception:
                        pass
        return hinweise
    except Exception:
        return []

def pausen_hinweis(video):
    """Sucht längere Stille-Abschnitte mit silencedetect."""
    if not video or not Path(video).exists():
        return []
    try:
        import subprocess
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(video), "-af", "silencedetect=noise=-40dB:d=1.5", "-f", "null", "-"],
            capture_output=True, text=True, timeout=40
        )
        stille = [l for l in r.stderr.splitlines() if "silence_end" in l or "silence_duration" in l]
        if len(stille) > 2:
            return [f"Mehrere längere Pausen erkannt ({len(stille)//2} Stellen). Auto-Editor könnte helfen."]
        return []
    except Exception:
        return []

def szenen_pro_minute(plan):
    """Schnittdichte: Szenen je Minute. Zu dicht oder zu dünn fällt auf."""
    plaetze = plan.get("plaetze") or []
    if not plaetze:
        return None
    fps = float(plan.get("fps") or 25)
    dauer = sum((p.get("bis", 0) - p.get("von", 0)) for p in plaetze) / fps
    if dauer < 5:
        return None
    n = len(plaetze)
    pro_min = n / (dauer / 60)
    return round(pro_min, 1)

def hinweise(plan, clips, video=None):
    """Was am Schnitt auffällt, in Worten. Leer heißt: nichts Handwerkliches gefunden, nicht: gutes Video."""
    au = plan.get("auftrag") or {}
    if au.get("bauart") == "kameras":           # dort ist jeder Schnitt ein Wechsel der Kamera, die Längen kommen vom Lied
        return []
    aus = [] if au.get("bauart") else eintoenig(plan)
    if (spm := szenen_pro_minute(plan)) is not None:
        if spm > 40:
            aus.append(f"Sehr dichte Schnitte: etwa {spm} Szenen pro Minute. Das kann unruhig wirken. Zum Beispiel: "ruhiger" oder einzelne Szenen länger lassen.")
        elif spm < 4 and not au.get("bauart"):
            aus.append(f"Wenig Schnitte: etwa {spm} Szenen pro Minute. Das kann langsam wirken. Zum Beispiel: "mehr Schnitte" oder kürzere Einstellungen.")
    aus += wirkung_hinweise(plan)
    aus += lautstaerke_hinweis(video)
    aus += pausen_hinweis(video)
    if (p := spruenge(plan, clips)) and not au.get("wort"):
        if au.get("bauart") == "rede":
            aus.append(f"An {len(p)} Stellen springt das Bild ein wenig, weil etwas herausgeschnitten ist. --naeher verdeckt das." if len(p) > 1 else
                       f"Zwischen Szene {p[0][0]} und {p[0][1]} springt das Bild ein wenig. --naeher verdeckt das.")
        else:
            aus += [f"Szene {a} und {b} zeigen fast dasselbe Bild, der Schnitt dazwischen wirkt wie ein Sprung. Zum Beispiel: \"Szene {b} austauschen\"." for a, b in p[:3]]
            if len(p) > 3:
                aus.append(f"Solche Sprünge gibt es noch {len(p) - 3} Mal.")
    if not au.get("bauart") and not au.get("wort"):
        if p := farbsprung(plan, clips):
            aus.append("Fast dasselbe Motiv, aber andere Farben oder Helligkeit: Szene " + "; Szene ".join(_reihe(list(x)) for x in p[:3]) + (f" und {len(p) - 3} weitere" if len(p) > 3 else "")
                       + ". Zum Beispiel: \"Farben angleichen\".")
        p = gegenlaeufig(plan, video) if video else []
        aus += [f"{was}, von Szene {a} zu {b}. Das kann ruckartig wirken. Zum Beispiel: \"Szene {b} austauschen\"." for a, b, was in p[:3]]
        if len(p) > 3:
            aus.append(f"Solche Richtungswechsel gibt es noch {len(p) - 3} Mal.")
    if p := wiederholt(plan, clips):
        aus.append("Dieselbe Stelle kommt zweimal: Szene " + "; Szene ".join(_reihe(list(x)) for x in p[:3]) + (f" und {len(p) - 3} weitere" if len(p) > 3 else "")
                   + ". Mehr Material oder ein kürzeres Video hilft.")
    return aus
