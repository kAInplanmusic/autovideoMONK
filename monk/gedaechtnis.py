"""Erfahrungsgedächtnis: Was hat sich bei welcher Art Video bewährt?

Jede Bewertung, jede Korrektur, jede gewählte Variante und jedes Vorbild ist ein Beleg. Daraus entsteht für jede Videoart eine Matrix aus Entscheidung und Note.
Beim nächsten Video nimmt monk das Bewährte und probiert höchstens EINE Sache neu, sonst wüsste niemand, woran es lag.
Gutgeschrieben wird nur, was genannt, selbst geändert oder ausdrücklich gewünscht wurde. Eine bloße Note bleibt Gesamtnote.
Gespeichert werden nur Zahlen und Stichworte, nie Bild oder Ton.
"""
import contextlib
import fcntl
import hashlib
import json
import math
import os
import re
import time
from pathlib import Path

from . import MonkFehler
from .formate import LAGE, naechste
from .projekt import fest, lies_json

OPTIONEN = {
    "tempo": {"ruhig": .7, "normal": 1.0, "zügig": 1.3, "schnell": 1.6},
    "einstieg": {"ruhig": .7, "normal": 1.0, "sofort": 1.6},
    "uebergang": {"schnitt": "schnitt", "weich": "weich", "reissschwenk": "reissschwenk", "blitz": "blitz", "zoom": "zoom"},
    "look": {"natur": [], "kräftig": [["kontrast", .3], ["dynamik", .4]], "kino": [["kino", .4], ["kontrast", .25]], "warm": [["warm", .35], ["dynamik", .2]]},
    "bogen": {"gleichmäßig": None, "steigend": "steigend", "mitte": "mitte", "wellen": "wellen", "ausklingend": "ausklingend"},      # siehe plan.bogen
}
STANDARD = {"tempo": "normal", "einstieg": "normal", "uebergang": "schnitt", "look": "natur", "bogen": "gleichmäßig"}
NAME = {"tempo": "Schnitttempo", "einstieg": "Einstieg", "uebergang": "Übergang", "look": "Look", "bogen": "Spannungsbogen"}
WORTE = {"tempo": r"tempo|schnell|langsam|hektisch|lahm|rhythmus|schnittfolge|zieht sich|langweilig", "einstieg": r"anfang|einstieg|beginn|start|intro|hook",
         "uebergang": r"übergang|übergäng|überblend|blende", "look": r"farb|look|filter|kontrast|bild(?:stil|wirkung)|optik|stimmung", "bogen": r"spannung|höhepunkt|dramaturgie"}
GUT = r"super|gut|gute[rnsm]?|geil|toll|top|perfekt|stark|passt|passen\w*|mag|liebe|klasse|schön|genau richtig|gefällt|treffer|mega|richtig"
# "zu schnell" ist Kritik, "passt zu dem Lied" nicht
ZU = (
    r"\bzu\s+(?:\w+ig(?:e[nrs]?)?|\w+(?:lich|isch|haft|iert)|viele?[nrs]?|wenige?[nrs]?|sehr|oft|selten|schnell|langsam|lahm|lang|kurz|früh|spät|laut|leise"
    r"|dunkel|hell|bunt|blass|grau|grell|kalt|warm|kühl|rot|gelb|grün|blau|"
    r"hart|weich|scharf|unscharf|stark|schwach|krass|wild|abrupt|glatt|nah|weit|groß|klein|eng|platt|matt|düster|sanft|zahm|fad|öde|träge|flach|extrem|simpel|brav|orange|rosa|lila)\b"
)
SCHLECHT = rf"schlecht|nerv\w*|doof|blöd|{ZU}|nicht|kein|mies|langweilig|hektisch|lahm|störend|stört|schrecklich|unpassend|hass\w*|übertrieben|zieht sich"
VORWISSEN, NEUTRAL = 2.0, 3.0      # so viele gedachte neutrale Belege hat jede Option am Anfang
BEWAEHRT = 3.35
MIN_BELEGE = 3           # erst dann heißt es "bewährt", vorher "erster Eindruck"
VERSUCH_ABSTAND = 2      # so viele Videos ohne Versuch dazwischen
SCHNITTE_JE_S = .5       # so oft schneidet monk bei Tempo 1 im Mittel (gemessen .44 bei gleichförmiger, .53 bei wechselnder Musik)


def pfad():
    return Path(os.environ.get("MONK_GEDAECHTNIS", Path.home() / ".config" / "autovideomonk" / "gedaechtnis.json"))


def lade():
    p = pfad()
    g = {"schema": "autovideomonk-gedaechtnis/1", "belege": [], "notizen": []}
    if p.exists():
        g = lies_json(p, "Gedächtnisdatei")
        if g.get("schema") != "autovideomonk-gedaechtnis/1":
            raise MonkFehler(f"Gedächtnisdatei hat ein unbekanntes Format: {p}")
    g.setdefault("regeln", [])
    for b in g["belege"]:           # ältere Dateien haben keine Nummern
        if "nr" not in b:
            b["nr"] = _naechste(g["belege"])
    return g


def _naechste(liste):
    return max([x.get("nr", 0) for x in liste], default=0) + 1


def _schreibe(pfad_, text):
    """Eigene Zwischendatei je Prozess, dann umbenennen."""
    tmp = pfad_.with_name(f"{pfad_.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    fest(tmp)
    tmp.replace(pfad_)


def speichere(g):
    pfad().parent.mkdir(parents=True, exist_ok=True)
    _schreibe(pfad(), json.dumps(g, ensure_ascii=False, indent=1))
    _schreibe(pfad().with_suffix(".md"), als_text(g))


@contextlib.contextmanager
def offen():
    """Lesen, ändern, schreiben unter einer Sperre, damit gleichzeitige Läufe nichts verlieren. Schreibt nur bei Änderung."""
    pfad().parent.mkdir(parents=True, exist_ok=True)
    with open(pfad().with_suffix(".sperre"), "w") as f:
        with contextlib.suppress(OSError):      # manche Netzlaufwerke kennen keine Sperren
            fcntl.flock(f, fcntl.LOCK_EX)
        g = lade()
        vorher = json.dumps(g, sort_keys=True)
        yield g
        if json.dumps(g, sort_keys=True) != vorher:
            speichere(g)


def kontext(auftrag, dauer, fmt, art=None, text=""):
    m = re.search(r"\b(reel|story|short|tiktok|youtube|trailer|werbung|hochzeit|tutorial|vlog)s?\b", text, re.I)
    return {"format": LAGE[fmt],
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


def anzahl(g, k, dim, option):
    """Echte Belege für eine Option bei ähnlichen Videos. Abgeleitete Hinweise zählen nicht."""
    return sum(b["quelle"] != "hinweis" and b["wahl"].get(dim) == option and dim in b["noten"] and _naehe(k, b["kontext"]) >= .35 for b in g["belege"])


def _belege_text(n):
    return f"{n} Beleg" if n == 1 else f"{n} Belege"


def empfehle(g, k, gesetzt=(), sicher=False):
    """Liefert (wahl, begründungen, versuch). gesetzt: Bereiche, die der Nutzer selbst bestimmt hat, bleiben unberührt."""
    wahl, text, chancen = dict(STANDARD), [], []
    # zählt nur Videos dieser oder sehr ähnlicher Art
    erfahrung = sum(_naehe(k, b["kontext"]) for b in g["belege"] if b["quelle"] == "note")
    for dim in OPTIONEN:
        if dim in gesetzt:
            continue
        regel = next((r for r in g.get("regeln", []) if r["dim"] == dim and r["art"] == k["art"]), None)
        if regel:
            wahl[dim] = regel["option"]
            text.append(f"{NAME[dim]} \"{regel['option']}\": Deine Regel Nr. {regel['nr']}.")
            continue
        w = werte(g, k, dim)
        best = max(w, key=lambda o: (w[o][0], o == STANDARD[dim]))
        if w[best][1] >= .6 and w[best][0] >= BEWAEHRT:
            wahl[dim] = best
            n = anzahl(g, k, dim, best)
            stand = f"bewährt ({_belege_text(n)})" if n >= MIN_BELEGE else f"erster Eindruck ({_belege_text(n)})" if n else "aus deiner Kritik abgeleitet"
            text.append(f"{NAME[dim]} \"{best}\": {stand}.")
        elif w[STANDARD[dim]][0] < NEUTRAL - .3:
            wahl[dim] = best
        # Versuch lohnt, wo eine andere Option noch besser sein könnte als die gewählte
        for o, (n, z) in w.items():
            if o != wahl[dim]:
                chancen.append((n + 1.3 / math.sqrt(z + 1) - w[wahl[dim]][0], dim, o))
    versuch = None
    if not sicher and erfahrung >= 2 and chancen and g.get("seit_versuch", VERSUCH_ABSTAND) >= VERSUCH_ABSTAND:
        c, dim, o = max(chancen, key=lambda x: x[0])
        if c > .15:
            versuch = {"bereich": dim, "option": o, "statt": wahl[dim]}
            wahl[dim] = o
            text = [t for t in text if not t.startswith(NAME[dim])]
            text.append(f"Versuch: {NAME[dim]} \"{o}\" statt \"{versuch['statt']}\". Bitte danach bewerten und {NAME[dim]} nennen.")
    return wahl, text, versuch


def gelaufen(g, versuch):
    """Nach jedem gebauten Video: zählt, wie lange der letzte Versuch her ist."""
    g["seit_versuch"] = 0 if versuch else g.get("seit_versuch", VERSUCH_ABSTAND) + 1


def deute(text):
    """'Tempo super, Übergänge nerven' -> Note je genanntem Bereich. Nicht Genanntes bleibt unbewertet."""
    noten, gewicht, richtung = {}, {}, {}

    def note(dim, n):           # "Tempo gut, aber zu wenig Schnitte" liegt dazwischen
        noten.setdefault(dim, []).append(n)
    for s in re.split(r"[,.;!\n]|\baber\b|\bund\b|\bnur\b|\bweil\b", (text or "").lower()):
        if m := re.search(r"(?<!nicht )\bzu (viel|wenig)e? (?:\w+ )?(?:schnitte?|szenenwechsel|bildwechsel|wechsel)\b", s):
            note("tempo", 1.0)
            gewicht["tempo"], richtung["tempo"] = 1.5, -1 if m[1] == "viel" else 1
            continue
        for dim, w in WORTE.items():
            if not re.search(w, s) or (dim == "tempo" and re.search(WORTE["einstieg"], s)):
                continue
            schlecht, gut = re.search(SCHLECHT, s), re.search(GUT, s)
            if re.search(rf"nicht (?:ganz |viel )?{ZU}|nicht schlecht|nervt nicht|stört nicht", s):
                schlecht, gut = None, True
            if schlecht:
                note(dim, 1.0)
            elif gut:
                note(dim, 5.0)
            else:
                continue
            gewicht[dim] = 1.5
            if dim in ("tempo", "einstieg") and schlecht:
                if re.search(r"schnell|hektisch", s):
                    richtung[dim] = -1
                elif re.search(r"langsam|lahm|langweilig|zieht sich|ruhig|lang\b", s):
                    richtung[dim] = 1
    return {d: sum(n) / len(n) for d, n in noten.items()}, gewicht, richtung


def _beleg(g, schluessel, quelle, k, wahl, noten, gewicht, grund="", **extra):
    alt = next((b for b in g["belege"] if b["id"] == schluessel), None)
    nr = alt["nr"] if alt else _naechste(g["belege"])
    g["belege"] = [b for b in g["belege"] if b["id"] != schluessel]       # neue Bewertung ersetzt die alte
    g["belege"].append({"nr": nr, "id": schluessel, "quelle": quelle, "tag": time.strftime("%Y-%m-%d"), "kontext": k, "wahl": wahl,
                        "noten": noten, "gewicht": gewicht, "grund": grund[:300], **extra})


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
    noten, gewicht, richtung = deute(grund)
    if note is None and not noten:
        raise MonkFehler("Bitte eine Note von 1 bis 5 angeben, oder sagen, was gut oder schlecht war (Tempo, Anfang, Übergänge, Farben, Spannung).")
    for dim in e.get("gewuenscht", []):        # ausdrücklich gewünscht oder selbst geändert: die Note gilt auch dafür
        if note is not None and dim not in noten and e["wahl"].get(dim):
            noten[dim], gewicht[dim] = float(note), .5
    v = e.get("versuch")
    if v and v["bereich"] in gewicht:
        gewicht[v["bereich"]] *= 1.5            # das war die offene Frage dieses Videos
    s = hashlib.sha1(f"{wurzel}|{plan['version']}".encode()).hexdigest()[:12]
    g["belege"] = [b for b in g["belege"] if not b["id"].startswith(s + "+")]
    _beleg(g, s, "note", e["kontext"], e["wahl"], noten, gewicht, grund, gesamt=note, richtung=richtung)
    for dim, r in richtung.items():             # "zu schnell" ist auch ein Hinweis auf die nächstruhigere Stufe
        o = _nachbar(dim, e["wahl"].get(dim), r)
        if o:
            _beleg(g, f"{s}+{dim}", "hinweis", e["kontext"], {dim: o}, {dim: 4.0}, {dim: .7}, grund)
    return noten


def vorschlaege(g):
    """Zweimal dieselbe Kritik bei derselben Videoart -> Vorschlag für eine Regel. Gilt erst nach einem Ja."""
    gruppen = {}
    for b in g["belege"]:
        if b["quelle"] != "note":
            continue
        for dim, n in b["noten"].items():
            alt = b["wahl"].get(dim)
            if n <= 2 and alt:
                r = b.get("richtung", {}).get(dim)
                gruppen.setdefault((b["kontext"]["art"], dim, r or alt), []).append((b, alt, r))
    aus = []
    for (art, dim, _), x in gruppen.items():
        if len(x) < 2 or any(r["art"] == art and r["dim"] == dim for r in g.get("regeln", [])):
            continue
        b, alt, r = x[-1]
        option = _nachbar(dim, alt, r) if r else STANDARD[dim] if alt != STANDARD[dim] else None
        if option:
            aus.append({"nr": x[1][0]["nr"], "art": art, "dim": dim, "option": option, "aus": [y[0]["nr"] for y in x],
                        "text": f"Bei {art}-Videos hast du {NAME[dim]} \"{alt}\" {len(x)}-mal kritisiert. Künftig immer \"{option}\"?"})
    return aus


def annehmen(g, nr):
    v = next((v for v in vorschlaege(g) if v["nr"] == nr), None)
    if v is None:
        raise MonkFehler(f"Vorschlag Nr. {nr} gibt es nicht.")
    g["regeln"].append({"nr": _naechste(g["regeln"]), "art": v["art"], "dim": v["dim"], "option": v["option"], "tag": time.strftime("%Y-%m-%d")})
    return g["regeln"][-1]


def loesche(g, nr):
    """Einen Eintrag samt dem, was aus ihm abgeleitet wurde (Hinweis, Gegenstück einer Korrektur)."""
    b = next((b for b in g["belege"] if b["nr"] == nr), None)
    if b is None:
        raise MonkFehler(f"Eintrag {nr} gibt es nicht.")
    stamm = b["id"].split("+")[0]
    if b["quelle"] == "auswahl":
        g["belege"] = [x for x in g["belege"] if x["id"].split("+")[0] != stamm]
    elif b["quelle"] == "korrektur":
        weg = {stamm[:-1] + "a", stamm[:-1] + "n"}
        g["belege"] = [x for x in g["belege"] if x["id"] not in weg]
    else:
        g["belege"] = [x for x in g["belege"] if x is not b and not (b["quelle"] == "note" and x["id"].startswith(b["id"] + "+"))]


def korrektur(g, wurzel, plan, dim, alt, neu):
    """Der Nutzer hat etwas geändert: die alte Wahl war hier eher falsch, die neue eher richtig."""
    e = plan.get("erfahrung")
    if e and alt != neu:
        s = hashlib.sha1(f"{wurzel}|{plan.get('version')}|{dim}".encode()).hexdigest()[:12]
        _beleg(g, s + "a", "korrektur", e["kontext"], {dim: alt}, {dim: 2.0}, {dim: .6})
        _beleg(g, s + "n", "korrektur", e["kontext"], {dim: neu}, {dim: 4.0}, {dim: .6})


def auswahl(g, wurzel, plan):
    """Der Mensch hat eine von mehreren Varianten genommen. Gelernt wird nur, worin sie sich unterschieden. Liefert, wofür die Wahl spricht.

    Eine neue Wahl aus derselben Gruppe ersetzt die alte. Was danach noch geändert wurde, hat gerade nicht gefallen und zählt nicht mit.
    """
    v, e = plan["variante"], plan["erfahrung"]
    genommen = next(x for x in v["gruppe"] if x["nr"] == v["nr"])
    gut, sonst = {}, {}
    for dim in OPTIONEN:
        o = genommen["wahl"].get(dim)
        andere = [x for x in dict.fromkeys(y["wahl"].get(dim) for y in v["gruppe"]) if x and x != o]
        if o and andere and e["wahl"].get(dim) == o:
            gut[dim], sonst[dim] = o, andere
    s = hashlib.sha1(f"{wurzel}|varianten|{v['gruppe'][0]['nr']}".encode()).hexdigest()[:12]
    g["belege"] = [b for b in g["belege"] if b["id"].split("+")[0] != s]
    if gut:
        _beleg(g, s + "+g", "auswahl", e["kontext"], gut, dict.fromkeys(gut, 4.0), dict.fromkeys(gut, .6), f"Variante „{genommen['name']}“ genommen")
    for i in range(max(map(len, sonst.values()), default=0)):       # je Eintrag eine Möglichkeit, damit keine doppelt zählt
        w = {d: o[i] for d, o in sonst.items() if i < len(o)}       # nicht genommen heißt nicht schlecht, deshalb nur knapp unter der Mitte
        _beleg(g, f"{s}+n{i}", "auswahl", e["kontext"], w, dict.fromkeys(w, 2.5), dict.fromkeys(w, .6), "andere Variante genommen")
    return gut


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
    # Schnitte je Sekunde gegen das eigene Normaltempo. Bewusst ohne Lautstärke: Eine Ausblendung würde sie verfälschen.
    rate = lambda s, dauer: max(len(s), .3) / max(dauer, .1)
    tempo = stufe("tempo", rate(schnitte, d) / SCHNITTE_JE_S)
    vorn = [s for s in schnitte if s < d / 4]
    einstieg = stufe("einstieg", rate(vorn, d / 4) / rate(schnitte[len(vorn):], d * .75)) if len(schnitte) >= 8 else "normal"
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
    fmt = naechste(i["breite"], i["hoehe"])[0]
    return {"dauer": round(d, 1), "format": fmt, "schnitte": len(schnitte), "laenge_im_mittel": round(d / (len(schnitte) + 1), 2),
            "auf_dem_schlag": None if takt is None else round(takt, 2), "saettigung": round(satt, 2), "kontrast": round(kontrast), "waerme": round(warm),
            "wahl": {"tempo": tempo, "einstieg": einstieg, "look": look, "bogen": _bogenform(schnitte, d)}}


def _bogenform(schnitte, d):
    """Wo ein Video schnell und wo es ruhig geschnitten ist, als eine der Formen von plan.bogen. Wenige Schnitte sagen nichts."""
    import numpy as np

    from .plan import bogen
    if len(schnitte) < 16 or d < 15:
        return "gleichmäßig"
    x = np.linspace(0, 1, 40)
    dichte = np.array([np.exp(-((np.array(schnitte) / d - s) / .09) ** 2).sum() for s in x]) / np.array([np.exp(-((np.linspace(0, 1, 200) - s) / .09) ** 2).mean() for s in x])
    if dichte.std() < .25 * dichte.mean():
        return "gleichmäßig"
    vorn = x < .85           # der Schluss ist überall anders
    passt = {f: float(np.corrcoef(dichte[vorn], [bogen(f, s) for s in x[vorn]])[0, 1]) for f in OPTIONEN["bogen"].values() if f}
    beste = max(passt, key=passt.get)
    return beste if passt[beste] > .75 else "gleichmäßig"


def vorbild(g, video, grund="", art=None, schlecht=False, melde=print, v=None, fokus=None, marke=None):
    """fokus: was laut Notiz zählt und was nicht, siehe vorbilder.fokus. marke: woran der Ordner erkennt, dass er es schon kennt."""
    if fokus is None:
        from . import vorbilder
        fokus = vorbilder.fokus(grund)
        grund = fokus["text"] if fokus["weg"] else grund
        v = v or vorbilder.vermesse(video, fokus, melde)
    k = kontext({}, v["dauer"], v["format"], art, grund)
    noten, gewicht, _ = deute(grund)         # ein Vorbild zeigt, was gefällt: alles Gemessene zählt
    for dim in v["wahl"]:
        if dim not in noten:
            noten[dim], gewicht[dim] = 1.5 if schlecht else 4.6, .5 if gewicht else .8
    if not schlecht:
        for dim in fokus["gut"]:
            noten[dim], gewicht[dim] = 5.0, 1.5
        for dim in v["wahl"]:           # ohne ein Wort dazu ist unklar, ob es gefällt
            if dim not in fokus["gut"] if fokus["gut"] else marke and not grund:
                gewicht[dim] = min(gewicht[dim], .3)
    noten, gewicht = ({x: y for x, y in t.items() if x in v["wahl"] and x not in fokus["weg"]} for t in (noten, gewicht))
    s = Path(video).stat()
    _beleg(g, hashlib.sha1(f"vorbild|{Path(video).name}|{s.st_size}".encode()).hexdigest()[:12], "vorbild", k, v["wahl"], noten, gewicht, grund,
           mass={x: v[x] for x in ("laenge_im_mittel", "auf_dem_schlag")}, **({"marke": marke} if marke else {}))
    return v, k


def als_text(g):
    """Lesbare Fassung für Mensch und Agent"""
    z = ["# Gedächtnis von autovideoMONK", "", "Automatisch erzeugt aus gedaechtnis.json. Änderungen hier haben keine Wirkung.", ""]
    q = [b["quelle"] for b in g["belege"]]
    z += [f"Bewertete Videos: {q.count('note')}, Vorbilder: {q.count('vorbild')}, Korrekturen: {q.count('korrektur') // 2}, gewählte Varianten: {sum(b['id'].endswith('+g') for b in g['belege'])}", ""]
    if g["notizen"]:
        z += ["## Merksätze", ""] + [f"- {n['text']}" + (f" (gilt für: {n['art']})" if n["art"] else "") + f" [Nr. {n['nr']}]" for n in g["notizen"]] + [""]
    if g.get("regeln"):
        z += ["## Deine Regeln", ""] + [f"- Regel Nr. {r['nr']}: {r['art']}, {NAME[r['dim']]} \"{r['option']}\"" for r in g["regeln"]] + [""]
    v = vorschlaege(g)
    if v:
        z += ["## Vorschläge (gelten erst nach deinem Ja)", ""] + [f"- {x['text']} Annehmen: monk gedaechtnis --annehmen {x['nr']}" for x in v] + [""]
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
                    z.append(f"| {NAME[dim]} | {o} | {note:.1f} | {anzahl(g, k, dim, o)} |")
        z.append("")
    if g["belege"]:
        z += ["## Einträge (löschen: monk gedaechtnis --loesche NR)", ""] + [_eintrag(b) for b in g["belege"]] + [""]
    return "\n".join(z) + "\n"


def _eintrag(b):
    art = {"note": "Bewertung", "vorbild": "Vorbild", "korrektur": "Korrektur", "auswahl": "Wahl", "hinweis": "Abgeleitet"}.get(b["quelle"], b["quelle"])
    teile = [f"Gesamtnote {b['gesamt']}"] if b.get("gesamt") else []
    teile += [f"{NAME[d]} \"{b['wahl'].get(d) or 'eigen'}\" {n:g}" for d, n in b["noten"].items() if d in NAME]
    return f"- Eintrag {b['nr']}: {art} {b['tag']}, {k_text(b['kontext'])}: {', '.join(teile)}" + (f" ({b['grund']})" if b["grund"] else "")
