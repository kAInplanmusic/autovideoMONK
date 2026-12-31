"""Bewegt sich die Kamera, und wohin? Schwenk, Zufahrt, Wegfahrt oder fest.

monk sucht im Bild markante Punkte und findet sie eine Viertelsekunde später wieder. Wandern alle nach links, schwenkt die Kamera nach rechts.
Laufen sie auseinander, fährt sie heran. Ein Schwenk und eine seitliche Fahrt sehen dabei gleich aus. Gemessen wird erst, wenn jemand danach fragt.
"""
import itertools
import re

import cv2
import numpy as np

from .ff import ffmpeg_stuecke

JE_S, BREITE = 4, 320
FENSTER_S = 1.5                 # so lange muss eine Bewegung anhalten
FEST, BEWEGT, ZOOM = .02, .045, .04         # Bildbreiten je Sekunde, bei der Fahrt Vergrößerung je Sekunde. Gemessen, siehe tests/messung.md
STAND = 1

_WIE = r"(?:langsam\w*|schnell\w*|ruhig\w*|sanft\w*|leicht\w*|lang\w*|kurz\w*|groß\w*|weit\w*|schön\w*|slow|fast|smooth|gentle|nice|einen?|eine[rm]?|der|die|das|den|dem|a|an|the)"
_EINST = r"(?:einstellung(?:en)?|aufnahmen?|bild(?:er)?|clips?|szenen?|shots?|kamera|camera|footage)"
_RICHTUNG = {
    "links": r"(?:nach|to(?: the)?|von rechts nach)\s+(?:links|left)", "rechts": r"(?:nach|to(?: the)?|von links nach)\s+(?:rechts|right)",
    "hoch": r"(?:nach\s+oben|aufwärts|hoch|up(?:wards)?)", "runter": r"(?:nach\s+unten|abwärts|runter|down(?:wards)?)"}
_WOHIN = "(?:" + "|".join(_RICHTUNG.values()) + ")"
# Art -> Wörter. Die Reihenfolge zählt: Genaues zuerst
_ARTEN = (
    ("fest", rf"\b(?:(?:feste[nrs]?|fixe[nrs]?|statische[nrs]?|unbewegte[nrs]?|stehende[nrs]?|static|locked[- ]off|still)\s+{_EINST}|(?:{_EINST}\s+)?(?:vom|mit|auf)\s+(?:dem\s+)?stativ"
             rf"|stativ(?:einstellung|aufnahme)(?:en)?|tripod\s+shots?|(?:ruhige|stehende)\s+kamera)\b"),
    ("zu", r"\b(?:zufahrt(?:en)?|kamera\s+fährt\s+(?:heran|ran|näher)|ranzoomen|heranzoomen|zoom(?:s|t)?\s+(?:in|rein|heran|ran)\b|(?:push|dolly)[- ]?ins?|fahrt(?:en)?\s+(?=auf\s))\b"),
    ("weg", r"\b(?:wegfahrt(?:en)?|rückfahrt(?:en)?|rauszoomen|herauszoomen|kamera\s+fährt\s+(?:weg|zurück)|zoom(?:s|t)?\s+(?:out|raus|heraus|weg)\b|(?:pull|dolly)[- ]?outs?)\b"),
    ("schwenk", rf"\b(?:(?:kamera)?schwenks?|schwenken|schwenkt|(?:camera\s+)?pan(?:s|ning)?(?:\s+shots?)?|tilts?(?:\s+shots?)?|seitliche\s+(?:kamera)?fahrt(?:en)?)\b(?:\s+{_WOHIN}\b)?"),
    ("zoom", r"\b(?:zooms?|zoomen|gezoomt)\b(?!\s*(?:übergang|transition|blende))"),
    ("bewegt", r"\b(?:kamerafahrt(?:en)?|kamerabewegung(?:en)?|bewegte\s+kamera|tracking\s+shots?|dolly\s+shots?|camera\s+mov(?:es?|ements?)|moving\s+camera)\b"),
)
_NICHT = r"reißschwenk\w*|reißzoom\w*|whip[- ]pan\w*|whip[- ]zoom\w*|dolly[- ]zoom\w*|vertigo\w*|zoom[- ](?:übergang|übergänge|transition)\w*|\bpan\s+(?:flute|pizza)\b|\w*pfanne\w*"
NAMEN = {"fest": "feste Einstellungen", "zu": "Fahrten auf etwas zu", "weg": "Fahrten von etwas weg", "zoom": "Zooms", "schwenk": "Schwenks", "bewegt": "Kamerabewegungen",
         "links": "Schwenks nach links", "rechts": "Schwenks nach rechts", "hoch": "Schwenks nach oben", "runter": "Schwenks nach unten"}


def deute(text):
    """„Schwenk nach rechts über die Landschaft“ -> (["rechts"], "Landschaft"). Ohne Kamerawort: ([], text)"""
    arten, rest = [], text
    if re.search(_NICHT, text, re.I):
        return [], text
    for art, muster in _ARTEN:
        while m := re.search(rf"(?:\b{_WIE}\s+)*{muster}", rest, re.I):
            wohin = [r for r, x in _RICHTUNG.items() if re.search(rf"\b{x}\b", m[0], re.I)] if art == "schwenk" else []
            if art == "schwenk" and not wohin and re.search(r"\btilt", m[0], re.I):
                wohin = ["hoch", "runter"]
            arten += wohin or [art]
            rest = rest[:m.start()] + " " + rest[m.end():]
    if not arten:
        return [], text
    rest = re.sub(rf"^[\W_]*(?:(?:und|oder|and|or|mit|von|vom|über|auf|entlang|zu|zum|zur|of|over|across|on|to|with|the|die|den|das|der|dem|einem?|einer|eine|einen|nur|{_EINST})\b[\W_]*)+"
                  r"|[\W_]*(?:\b(?:und|oder|and|or|mit|zu|with|of)\b[\W_]*)+$", "", " ".join(rest.split()), flags=re.I)
    return list(dict.fromkeys(arten)), rest.strip(" ,.;!?")


def _bilder(clip):
    """Kleine graue Bilder, eines nach dem anderen"""
    b, h = BREITE, max(16, round(BREITE * clip.info["hoehe"] / max(1, clip.info["breite"]) / 2) * 2)
    if h > 1.3 * b:
        b, h = max(16, round(BREITE * b / h / 2) * 2), BREITE
    for roh in ffmpeg_stuecke(b * h, "-t", clip.info["dauer"], "-i", clip.pfad, "-map", "0:v:0", "-an", "-vf", f"fps={JE_S},scale={b}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"):
        if len(roh) == b * h:
            yield np.frombuffer(roh, np.uint8).reshape(h, b)


def _schritt(a, b):
    """(seitlich, hoch, Zoom) von einem Bild zum nächsten als Anteil der Bildbreite, nan wo sich nichts festhalten lässt"""
    p = cv2.goodFeaturesToTrack(a, 200, .01, 8)
    if p is None or len(p) < 12:
        return np.nan, np.nan, np.nan
    q, da, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(21, 21), maxLevel=3)
    zurueck, da2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, winSize=(21, 21), maxLevel=3)
    gut = (da.ravel() == 1) & (da2.ravel() == 1) & (np.abs(zurueck - p).reshape(-1, 2).max(1) < 1)
    if gut.sum() < 10:
        return np.nan, np.nan, np.nan
    M, drin = cv2.estimateAffinePartial2D(p[gut], q[gut], method=cv2.RANSAC, ransacReprojThreshold=1.5)
    if M is None or drin.mean() < .4:
        return np.nan, np.nan, np.nan
    h, w = a.shape
    mitte = np.array([w / 2, h / 2])
    dx, dy = M[:, :2] @ mitte + M[:, 2] - mitte
    return dx / w, dy / w, float(np.hypot(M[0, 0], M[1, 0])) - 1


def miss(clip):
    """Bewegung je Viertelsekunde: (n, 3) in Bildbreiten je Sekunde. Dreht sich die Kamera nach rechts, wandert das Bild nach links, hier zählt die Kamera."""
    s = [_schritt(a, b) for a, b in itertools.pairwise(_bilder(clip))]
    if not s:
        return np.zeros((1, 3), np.float32)
    s = np.array(s, np.float32) * JE_S
    s[:, 0] *= -1               # nach rechts und nach oben ist plus
    return np.vstack([s, s[-1:]])


def arten(clip):
    """Je Messpunkt des Clips, was die Kamera in den nächsten anderthalb Sekunden tut: {Art: bool-Feld}"""
    if getattr(clip, "kamera", None) is not None:
        return clip.kamera
    ablage = clip.ablage.with_name(re.sub(r"_[\d.]+\.npz$", "_kamera.npz", clip.ablage.name)) if getattr(clip, "ablage", None) else None
    w = None
    if ablage and ablage.exists():
        try:
            with np.load(ablage) as z:
                w = z["weg"] if int(z["stand"]) == STAND else None
        except Exception:       # beschädigt: neu messen
            w = None
    if w is None:
        w = miss(clip)
        if ablage:
            tmp = ablage.with_suffix(".tmp.npz")
            np.savez_compressed(tmp, weg=w, stand=STAND)
            tmp.replace(ablage)
    clip.kamera = _einteilen(w, clip.t, clip.szenen)
    return clip.kamera


def _einteilen(w, t, szenen):
    aus = {k: np.zeros(len(t), bool) for k in NAMEN}
    for i, x in enumerate(t):
        ende = next((b for a, b in szenen if a - 1e-6 <= x < b), x + FENSTER_S)
        bis = min(x + FENSTER_S, max(ende - 1 / JE_S, x + 2 / JE_S))
        f = w[int(x * JE_S):max(int(x * JE_S) + 2, round(bis * JE_S))]
        klar = ~np.isnan(f[:, 0])
        if klar.sum() < 2 or klar.mean() < .75:         # zu viel Bewegung im Bild: lieber nichts sagen
            continue
        f = f[klar]
        mitte, einig = np.median(f, 0), lambda k, z: (np.sign(f[:, k]) == z).mean() >= .7
        seite, hoch, zoom = mitte
        gross = np.hypot(f[:, 0], f[:, 1])
        aus["fest"][i] = np.percentile(gross, 80) < FEST * 1.5 and np.median(gross) < FEST and abs(zoom) < FEST
        for k, wert, plus, minus in ((0, seite, "rechts", "links"), (1, hoch, "hoch", "runter")):
            if abs(wert) > BEWEGT and einig(k, np.sign(wert)):
                aus[plus if wert > 0 else minus][i] = abs(wert) > .5 * max(abs(seite), abs(hoch))
        if abs(zoom) > max(ZOOM, .8 * max(abs(seite), abs(hoch))) and einig(2, np.sign(zoom)):        # bei einem Schwenk ändert sich die Größe nebenbei
            aus["zu" if zoom > 0 else "weg"][i] = True
    aus["schwenk"] = aus["links"] | aus["rechts"] | aus["hoch"] | aus["runter"]
    aus["zoom"] = aus["zu"] | aus["weg"]
    aus["bewegt"] = aus["schwenk"] | aus["zoom"]
    return aus


def wo(clips, gesucht):
    """Messpunkte aller Clips hintereinander, an denen eine der gesuchten Arten zu sehen ist"""
    return np.concatenate([np.any([arten(c)[a] for a in gesucht], 0) for c in clips])


def satz(nur, ohne):
    """In Worten: „nur Schwenks, keine Zooms“"""
    return ", ".join((["nur " + " und ".join(NAMEN[a] for a in nur if a in NAMEN)] if nur else []) + (["keine " + " und keine ".join(NAMEN[a] for a in ohne if a in NAMEN)] if ohne else []))


def gueltig(liste):
    return [a for a in liste if a in NAMEN] if isinstance(liste, list) else []


def wunsch(text):
    """„Nur Schwenks, keine Zooms“ gilt fürs ganze Video -> (nur, ohne, übriger Text)"""
    nur, ohne = [], []
    text = re.sub(r"\b(?:die\s+)?kamera\s+(?:soll|darf|muss)\s+(?:sich\s+)?(?:bitte\s+)?(?:(?:nicht|nie|gar nicht)\s+(?:bewegen|bewegt\s+werden|wandern)"
                  r"|(?:still|fest|ruhig)\s*(?:stehen|bleiben|sein)|stillstehen)\b"
                  r"|\bnur\s+(?:ganz\s+)?ruhige\s+(?:feste\s+)?(?:einstellungen|kamera)\b", "nur feste Einstellungen", text, flags=re.I)
    for liste, muster in ((nur, r"\b(?:nur|ausschließlich|only|just)\s+"), (ohne, r"\b(?:keine?[nr]?|ohne|no|without)\s+")):
        ab = 0
        while m := re.compile(muster, re.I).search(text, ab):
            satz = re.match(r"[^,.;!?\n]*", text[m.end():])[0]
            teil = re.split(r"\b(?:aber|sondern|but|dann|am|im|at|in)\b", satz)[0]
            a, rest = deute(teil)
            if not a or re.sub(r"\b(?:mehr|bitte|zeigen|nehmen|verwenden|haben|please|und|oder)\b", "", rest, flags=re.I).strip():
                ab = m.end()            # „nur Schwenks über die Landschaft“ ist ein Bildwunsch
                continue
            liste += a
            text = text[:m.start()] + " , " + text[m.end() + len(teil):]
    return list(dict.fromkeys(nur)), list(dict.fromkeys(ohne)), text
