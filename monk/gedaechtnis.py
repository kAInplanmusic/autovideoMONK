"""Erfahrungsgedächtnis: Was hat sich bei welcher Art Video bewährt?

Jede Bewertung, jede Korrektur und jedes Vorbild ist ein Beleg. Daraus entsteht für jede Videoart eine Matrix aus Entscheidung und Note.
Beim nächsten Video nimmt monk das Bewährte und probiert höchstens EINE Sache neu, sonst wüsste niemand, woran es lag.
Gespeichert werden nur Zahlen und Stichworte, nie Bild oder Ton.
"""
import hashlib
import json
import math
import os
import re
import time
from pathlib import Path

from . import MonkFehler
from .projekt import lies_json, schreibe_json

OPTIONEN = {
    "tempo": {"ruhig": .7, "normal": 1.0, "zügig": 1.3, "schnell": 1.6},
    "einstieg": {"ruhig": .7, "normal": 1.0, "sofort": 1.6},
    "uebergang": {"schnitt": "schnitt", "weich": "weich", "reissschwenk": "reissschwenk", "blitz": "blitz", "zoom": "zoom"},
    "look": {"natur": [], "kräftig": [["kontrast", .3], ["dynamik", .4]], "kino": [["kino", .4], ["kontrast", .25]], "warm": [["warm", .35], ["dynamik", .2]]},
}
STANDARD = {"tempo": "normal", "einstieg": "normal", "uebergang": "schnitt", "look": "natur"}
NAME = {"tempo": "Schnitttempo", "einstieg": "Einstieg", "uebergang": "Übergang", "look": "Look"}
WORTE = {"tempo": r"tempo|schnell|langsam|hektisch|lahm|rhythmus|schnittfolge|zieht sich|langweilig", "einstieg": r"anfang|einstieg|beginn|start|intro|hook",
         "uebergang": r"übergang|übergäng|überblend|blende", "look": r"farb|look|filter|kontrast|bild(?:stil|wirkung)|optik|stimmung"}
GUT = r"super|gut|gute[rnsm]?|geil|toll|top|perfekt|stark|passt|mag|liebe|klasse|schön|genau richtig|gefällt|treffer|mega|richtig"
SCHLECHT = r"schlecht|nerv\w*|doof|blöd|zu |nicht|kein|mies|langweilig|hektisch|lahm|störend|stört|schrecklich|unpassend|hass\w*|übertrieben|zieht sich"
VORWISSEN, NEUTRAL = 2.0, 3.0      # so viele gedachte neutrale Belege hat jede Option am Anfang
BEWAEHRT = 3.35


def pfad():
    return Path(os.environ.get("MONK_GEDAECHTNIS", Path.home() / ".config" / "autovideomonk" / "gedaechtnis.json"))


def lade():
    p = pfad()
    if p.exists():
        g = lies_json(p, "Gedächtnisdatei")
        if g.get("schema") != "autovideomonk-gedaechtnis/1":
            raise MonkFehler(f"Gedächtnisdatei hat ein unbekanntes Format: {p}")
        return g
    return {"schema": "autovideomonk-gedaechtnis/1", "belege": [], "notizen": []}


def speichere(g):
    pfad().parent.mkdir(parents=True, exist_ok=True)
    schreibe_json(pfad(), g)
    pfad().with_suffix(".md").write_text(als_text(g), encoding="utf-8")


def kontext(auftrag, dauer, fmt, art=None, text=""):
    m = re.search(r"\b(reel|story|short|tiktok|youtube|trailer|werbung|hochzeit|tutorial|vlog)s?\b", text, re.I)
    return {"format": {"9:16": "hochkant", "16:9": "quer", "1:1": "quadrat"}[fmt],
            "laenge": "kurz" if dauer <= 45 else "mittel" if dauer <= 150 else "lang",
            "art": (art or (m[1] if m else None) or auftrag.get("stil") or "allgemein").strip().lower()}


def k_text(k):
    return f"{k['art']}, {k['format']}, {k['laenge']}"


def _naehe(a, b):
    """Wie viel zählt Erfahrung aus Videoart b für Videoart a?"""
    if a["art"] == b["art"]:
        return 1.0 if a["format"] == b["format"] and a["laenge"] == b["laenge"] else .5
    return .35 if a["format"] == b["format"] and a["laenge"] == b["laenge"] else .1


def werte(g, k, dim):
    """Option -> (geschätzte Note, wirksame Zahl der Belege)"""
    summe = {o: [VORWISSEN * NEUTRAL, VORWISSEN] for o in OPTIONEN[dim]}
    for b in g["belege"]:
        o, n = b["wahl"].get(dim), b["noten"].get(dim)
        if o in summe and n is not None:
            w = _naehe(k, b["kontext"]) * b["gewicht"].get(dim, 1)
            summe[o][0] += w * n
            summe[o][1] += w
    return {o: (s / w, w - VORWISSEN) for o, (s, w) in summe.items()}


def empfehle(g, k, gesetzt=(), sicher=False):
    """Liefert (wahl, begründungen, versuch). gesetzt: Bereiche, die der Nutzer selbst bestimmt hat, bleiben unberührt."""
    wahl, text, chancen = dict(STANDARD), [], []
    # zählt nur Videos dieser oder sehr ähnlicher Art
    erfahrung = sum(_naehe(k, b["kontext"]) for b in g["belege"] if b["quelle"] == "note")
    for dim in OPTIONEN:
        if dim in gesetzt:
            continue
        w = werte(g, k, dim)
        best = max(w, key=lambda o: (w[o][0], o == STANDARD[dim]))
        if w[best][1] >= .6 and w[best][0] >= BEWAEHRT:
            wahl[dim] = best
            text.append(f"{NAME[dim]} \"{best}\": bewährt (Note {w[best][0]:.1f} aus {w[best][1]:.1f} Belegen).")
        elif w[STANDARD[dim]][0] < NEUTRAL - .3:
            wahl[dim] = best
        # Versuch lohnt, wo eine andere Option noch besser sein könnte als die gewählte
        for o, (n, z) in w.items():
            if o != wahl[dim]:
                chancen.append((n + 1.3 / math.sqrt(z + 1) - w[wahl[dim]][0], dim, o))
    versuch = None
    if not sicher and erfahrung >= 2 and chancen:
        c, dim, o = max(chancen, key=lambda x: x[0])
        if c > .15:
            versuch = {"bereich": dim, "option": o, "statt": wahl[dim]}
            wahl[dim] = o
            text = [t for t in text if not t.startswith(NAME[dim])]
            text.append(f"Versuch: {NAME[dim]} \"{o}\" statt \"{versuch['statt']}\". Bitte danach bewerten.")
    return wahl, text, versuch


def deute(text, note):
    """'Tempo super, Übergänge nerven' -> Note je Bereich. Ohne Nennung gilt die Gesamtnote für alle, aber schwächer."""
    noten, gewicht, richtung = {}, {}, {}
    for s in re.split(r"[,.;!\n]|\baber\b|\bund\b|\bnur\b|\bweil\b", (text or "").lower()):
        for dim, w in WORTE.items():
            if not re.search(w, s) or (dim == "tempo" and re.search(WORTE["einstieg"], s)):
                continue
            schlecht, gut = re.search(SCHLECHT, s), re.search(GUT, s)
            if re.search(r"nicht zu |nicht schlecht|nervt nicht|stört nicht", s):
                schlecht, gut = None, True
            if schlecht:
                noten[dim] = 1.0
            elif gut:
                noten[dim] = 5.0
            else:
                continue
            gewicht[dim] = 1.5
            if dim in ("tempo", "einstieg") and schlecht:
                if re.search(r"schnell|hektisch", s):
                    richtung[dim] = -1
                elif re.search(r"langsam|lahm|langweilig|zieht sich|ruhig|lang\b", s):
                    richtung[dim] = 1
    for dim in OPTIONEN:
        if dim not in noten and note is not None:
            noten[dim], gewicht[dim] = float(note), .5 if gewicht else .8
    return noten, gewicht, richtung


def _beleg(g, schluessel, quelle, k, wahl, noten, gewicht, grund=""):
    g["belege"] = [b for b in g["belege"] if b["id"] != schluessel]       # neue Bewertung ersetzt die alte
    g["belege"].append({"id": schluessel, "quelle": quelle, "tag": time.strftime("%Y-%m-%d"), "kontext": k, "wahl": wahl,
                        "noten": noten, "gewicht": gewicht, "grund": grund[:300]})


def _nachbar(dim, option, schritt):
    o = list(OPTIONEN[dim])
    i = o.index(option) + schritt if option in o else -1
    return o[i] if 0 <= i < len(o) else None


def bewerte(g, wurzel, plan, note, grund=""):
    e = plan.get("erfahrung")
    if not e:
        raise MonkFehler("Dieses Video stammt aus einer älteren Version und lässt sich nicht bewerten.")
    if note is not None and not 1 <= note <= 5:
        raise MonkFehler("Die Note geht von 1 (schlecht) bis 5 (super).")
    noten, gewicht, richtung = deute(grund, note)
    if not noten:
        raise MonkFehler("Bitte eine Note von 1 bis 5 angeben, oder sagen, was gut oder schlecht war (Tempo, Anfang, Übergänge, Farben).")
    v = e.get("versuch")
    if v and v["bereich"] in gewicht:
        gewicht[v["bereich"]] *= 1.5            # das war die offene Frage dieses Videos
    s = hashlib.sha1(f"{wurzel}|{plan['version']}".encode()).hexdigest()[:12]
    _beleg(g, s, "note", e["kontext"], e["wahl"], noten, gewicht, grund)
    g["belege"] = [b for b in g["belege"] if not b["id"].startswith(s + "+")]
    for dim, r in richtung.items():             # "zu schnell" ist auch ein Hinweis auf die nächstruhigere Stufe
        o = _nachbar(dim, e["wahl"].get(dim), r)
        if o:
            _beleg(g, f"{s}+{dim}", "hinweis", e["kontext"], {dim: o}, {dim: 4.0}, {dim: .7}, grund)
    return noten


def korrektur(g, wurzel, plan, dim, alt, neu):
    """Der Nutzer hat etwas geändert: die alte Wahl war hier eher falsch, die neue eher richtig."""
    e = plan.get("erfahrung")
    if e and alt != neu:
        s = hashlib.sha1(f"{wurzel}|{plan.get('version')}|{dim}".encode()).hexdigest()[:12]
        _beleg(g, s + "a", "korrektur", e["kontext"], {dim: alt}, {dim: 2.0}, {dim: .6})
        _beleg(g, s + "n", "korrektur", e["kontext"], {dim: neu}, {dim: 4.0}, {dim: .6})


def stufe(dim, wert):
    """Nächstliegende Option zu einem Zahlenwert"""
    return min(OPTIONEN[dim], key=lambda o: abs(math.log(OPTIONEN[dim][o] / wert)))


def look_von(filter):
    n = {f[0] for f in filter}
    if not n:
        return "natur"
    for o in ("kino", "warm"):
        if o in n:
            return o
    return "kräftig" if n <= {"kontrast", "dynamik", "saettigung", "schaerfe"} else None


def merke(g, text, art=None):
    text = text.strip()
    if not text:
        raise MonkFehler("Was soll ich mir merken?")
    n = max([x["nr"] for x in g["notizen"]], default=0) + 1
    g["notizen"].append({"nr": n, "art": art.lower() if art else None, "text": text[:400], "tag": time.strftime("%Y-%m-%d")})
    return n


def notizen(g, k):
    return [x for x in g["notizen"] if x["art"] in (None, k["art"], k["format"], k["laenge"])]


# --- Vorbilder ------------------------------------------------------------
def _farbsprung(proxy, fps):
    """Schnitte, bei denen sich das ganze Bild auf einmal ändert, davor und danach aber ruhig ist."""
    import cv2
    import numpy as np
    cap, x = cv2.VideoCapture(str(proxy)), []
    while True:
        ok, b = cap.read()
        if not ok:
            break
        x.append(cv2.resize(b, (32, 18), interpolation=cv2.INTER_AREA).astype(np.int16))
    cap.release()
    d = np.array([0] + [np.abs(a - b).mean() for a, b in zip(x, x[1:])])
    return [i / fps for i in range(2, len(d) - 2) if d[i] > 18 and d[i] > 4 * np.median(np.delete(d[max(1, i - 6):i + 7], min(6, i - 1))) + 4]


def vermesse(video, melde=print):
    """Misst Schnittfolge, Takttreue und Farbwirkung eines Vorbilds. Das Video selbst wird nicht gespeichert."""
    import tempfile

    import cv2
    import numpy as np

    from . import musik
    from .ff import ffmpeg, sonde
    from .material import RASTER_FPS, _szenen
    from .plan import raster
    i = sonde(video)
    if not i or not i["video"] or i["dauer"] < 3:
        raise MonkFehler(f"Kein lesbares Video von mindestens 3 Sekunden: {video}")
    d = i["dauer"]
    with tempfile.TemporaryDirectory() as t:
        proxy = Path(t) / "p.mp4"
        roh = ffmpeg("-i", video, "-filter_complex", f"[0:v:0]setpts=PTS-STARTPTS,split=2[a][b];[a]fps={RASTER_FPS},scale=320:-2[p];[b]fps=2,scale=96:54[q]",
                     "-map", "[p]", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", proxy,
                     "-map", "[q]", "-f", "rawvideo", "-pix_fmt", "rgb24", "-", roh=True)
        # zwei Verfahren zusammen: das eine findet Schnitte in Bewegung, das andere ruhige Farbwechsel
        from scenedetect import ContentDetector, detect
        roh_s = sorted([a for a, _ in _szenen(proxy, d)][1:] + [a.frame_num / RASTER_FPS for a, _ in detect(str(proxy), ContentDetector(threshold=22, min_scene_len=6))[1:]])
        roh_s = sorted(roh_s + _farbsprung(proxy, RASTER_FPS))
        schnitte = [s for n, s in enumerate(roh_s) if n == 0 or s - roh_s[n - 1] > .15]
    try:
        m = musik.analysiere(Path(video)) if i["ton"] else musik.ohne_musik(d)
    except MonkFehler:
        m = musik.ohne_musik(d)
    # Welche Tempostufe hätte bei dieser Musik am ehesten so viele Schnitte erzeugt?
    ende = min(d, m["dauer"])
    anzahl = lambda tp, ta=1: [a / 25 for a, *_ in raster(m, 0, ende, 25, tp, None, lambda x: ta if x < .25 else 1)][1:]
    tempo = min(OPTIONEN["tempo"], key=lambda o: abs(len(anzahl(OPTIONEN["tempo"][o])) - len(schnitte)))
    vorn = sum(s < d / 4 for s in schnitte)
    einstieg = min(OPTIONEN["einstieg"], key=lambda o: (abs(sum(s < d / 4 for s in anzahl(OPTIONEN["tempo"][tempo], OPTIONEN["einstieg"][o])) - vorn), o != "normal"))
    rgb = np.frombuffer(roh, np.uint8)
    rgb = rgb[:len(rgb) // (96 * 54 * 3) * 96 * 54 * 3].reshape(-1, 54, 96, 3)
    hsv = np.stack([cv2.cvtColor(b, cv2.COLOR_RGB2HSV) for b in rgb]).astype(float)
    hell = rgb.mean(3)
    warm = float((rgb[..., 0].astype(float) - rgb[..., 2]).mean())
    dunkel, licht = hell < np.percentile(hell, 30), hell > np.percentile(hell, 70)
    stich = lambda w: float((rgb[..., 0].astype(float) - rgb[..., 2])[w].mean())
    satt, kontrast = float(hsv[..., 1].mean() / 255), float(np.mean([b.std() for b in hell]))
    look = "kino" if stich(licht) - stich(dunkel) > 28 and stich(dunkel) < 4 else "warm" if warm > 26 else "kräftig" if satt > .42 and kontrast > 52 else "natur"
    takt = float(np.mean([np.abs(np.array(m["schlaege"]) - s).min() < .09 for s in schnitte])) if schnitte and i["ton"] and m["takt_sicher"] else None
    fmt = "9:16" if i["hoehe"] > i["breite"] * 1.1 else "1:1" if i["hoehe"] > i["breite"] * .9 else "16:9"
    return {"dauer": round(d, 1), "format": fmt, "schnitte": len(schnitte), "laenge_im_mittel": round(d / (len(schnitte) + 1), 2),
            "auf_dem_schlag": None if takt is None else round(takt, 2), "saettigung": round(satt, 2), "kontrast": round(kontrast), "waerme": round(warm),
            "wahl": {"tempo": tempo, "einstieg": einstieg, "look": look}}


def vorbild(g, video, grund="", art=None, schlecht=False, melde=print):
    v = vermesse(video, melde)
    k = kontext({}, v["dauer"], v["format"], art, grund)
    noten, gewicht, _ = deute(grund, 1.5 if schlecht else 4.6)
    noten, gewicht = ({x: y for x, y in t.items() if x in v["wahl"]} for t in (noten, gewicht))
    s = Path(video).stat()
    _beleg(g, hashlib.sha1(f"vorbild|{Path(video).name}|{s.st_size}".encode()).hexdigest()[:12], "vorbild", k, v["wahl"], noten, gewicht, grund)
    return v, k


def als_text(g):
    """Lesbare Fassung für Mensch und Agent"""
    z = ["# Gedächtnis von autovideoMONK", "", "Automatisch erzeugt aus gedaechtnis.json. Änderungen hier haben keine Wirkung.", ""]
    q = [b["quelle"] for b in g["belege"]]
    z += [f"Bewertete Videos: {q.count('note')}, Vorbilder: {q.count('vorbild')}, Korrekturen: {q.count('korrektur') // 2}", ""]
    if g["notizen"]:
        z += ["## Merksätze", ""] + [f"- {n['text']}" + (f" (gilt für: {n['art']})" if n["art"] else "") + f" [Nr. {n['nr']}]" for n in g["notizen"]] + [""]
    gesehen = []
    for b in g["belege"]:
        if b["kontext"] not in gesehen:
            gesehen.append(b["kontext"])
    for k in sorted(gesehen, key=k_text):
        n = sum(b["kontext"] == k and b["quelle"] == "note" for b in g["belege"])
        z += [f"## {k_text(k)} ({n} bewertet)", "", "| Bereich | Option | Note | Belege |", "|---|---|---|---|"]
        for dim in OPTIONEN:
            for o, (note, w) in sorted(werte(g, k, dim).items(), key=lambda x: -x[1][0]):
                if w >= .3:
                    z.append(f"| {NAME[dim]} | {o} | {note:.1f} | {w:.1f} |")
        gr = [f"- Note {max(b['noten'].values()) if b['quelle'] == 'vorbild' else round(sum(b['noten'].values()) / len(b['noten']), 1)}, {b['quelle']}: {b['grund']}"
              for b in g["belege"] if b["kontext"] == k and b["grund"] and b["quelle"] in ("note", "vorbild")][-6:]
        z += ["", *(["Begründungen:", "", *gr, ""] if gr else [])]
    return "\n".join(z) + "\n"
