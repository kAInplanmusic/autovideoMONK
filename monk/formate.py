"""Bildformate und Bildraten: was es gibt, wie es heißt und wie man es sagt."""
import math
import re
from collections import namedtuple

from . import verstehen as vs

# Höchstens 1920 breit, damit aus Full-HD-Aufnahmen nichts hochgerechnet wird. 4K ist genau das Doppelte.
MASSE = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350), "4:3": (1440, 1080), "21:9": (1920, 822)}
NAME = {"9:16": "hochkant", "16:9": "Querformat", "1:1": "quadratisch", "4:5": "Hochformat 4:5", "4:3": "Querformat 4:3", "21:9": "Breitbild 21:9"}
LAGE = {"9:16": "hochkant", "4:5": "hochkant", "16:9": "quer", "4:3": "quer", "21:9": "quer", "1:1": "quadrat"}       # so ordnet das Gedächtnis ein
RATEN = (24, 25, 30, 50, 60)


def masse(fmt, aufloesung=None):
    """[Breite, Höhe]. aufloesung: 1080 (Vorgabe) oder 2160 für 4K."""
    return [x * (2 if aufloesung == 2160 else 1) for x in MASSE[fmt]]


def _abstand(b, h, fmt):
    x, y = fmt if isinstance(fmt, tuple) else map(int, fmt.split(":"))
    return abs(math.log(b / h * y / x))


def naechste(b, h):
    """Alle Formate, das ähnlichste zuerst"""
    return sorted(MASSE, key=lambda f: _abstand(b, h, f))


def naechste_rate(n):
    return min(RATEN, key=lambda r: abs(math.log(r / n)))


def _zahlen(fremd):
    return [float(x.replace(",", ".")) for x in fremd.split(":")]


# --- Im Satz finden -----------------------------------------------------------------
Verhaeltnis = namedtuple("Verhaeltnis", "fmt fremd rest nein")        # fremd: genannt, aber nicht machbar; nein: ausdrücklich abgelehnt
Bildrate = namedtuple("Bildrate", "fps fremd rest")
_WORT = r"(?:(?:bild|video|seiten)?format|(?:seiten|bild)?verhältnis)"
_VOR = re.compile(rf"(?:\b(?:im|in|als|mit|auf|das|ein|einem)\s+)*(?:\b{_WORT}\s*(?:von\s+|in\s+|ist\s+|auf\s+|:\s*|=\s*)?)?$", re.I)
_NACH = re.compile(rf"[\s-]*{_WORT}\b", re.I)
_STELLE = re.compile(
    r"(?<![\w:/])(?<!\d[.,])(?:(?P<a>\d{1,2}(?:[.,]\d{1,2})?)(?P<z>\s:\s|:|\s?[x×/]\s?|\szu\s)(?P<b>\d{1,2})(?![\d:])|(?P<pb>\d{4})\s?[x×]\s?(?P<ph>\d{3,4})(?!\d)(?:\s?(?:px|pixel)\b)?"
    r"|(?P<wa>[a-zäöüß]{3,16})\s+zu\s+(?P<wb>[a-zäöüß]{3,8})\b)",
    re.I,
)
_ZEIT_VOR = r"\b(?:um|gegen|ab|bis|seit|nach|vor|bei|minute|szenen?|von|tausch\w*)\s+$"
_ZEIT_NACH = r"\s*(?:uhr|h|s|sek\w*|min\w*|std|stunden?|lang)\b"
_KEIN_BILD = r"\b(?:tor|treffer|sieg|spiel|spielstand|endstand|ergebnis|elfmeter|gewonnen|verloren|gewinn\w*|maßstab|mischung|tausch\w*)\b"       # "das Tor zum 3:2", "im Maßstab 1:5"


def _wie(m):
    """(Breite, Höhe, Schreibweise) einer Fundstelle oder None"""
    if m["pb"]:
        b, h = int(m["pb"]), int(m["ph"])
        return (b, h, f"{b}x{h}") if min(b, h) in (1080, 2160) or any([b, h] in (masse(f), masse(f, 2160)) for f in MASSE) else None
    if m["wa"]:
        z = [vs.zahl(x, True) for x in (m["wa"], m["wb"])]
        return (*z, f"{z[0]:g}:{z[1]:g}") if all(z) else None
    b, h = float(m["a"].replace(",", ".")), int(m["b"])
    return (b, h, f"{m['a']}:{m['b']}") if b and h else None


def stellen(t):
    """[(Anfang, Ende, Treffer)] aller Seitenverhältnisse. Uhrzeiten, Längen, Spielstände und Wörtliches in Anführungszeichen zählen nicht."""
    from .auftrag import WOERTLICH
    zitate, aus = [m.span() for m in re.finditer(WOERTLICH, t)], []
    for m in _STELLE.finditer(t):
        w = _wie(m)
        if w is None or any(a <= m.start() < b for a, b in zitate):
            continue
        satz = re.split(r"[,;!?\n]", t[:m.start()])[-1], re.split(r"[,;!?\n]", t[m.end():])[0]
        vor, nach = _VOR.search(t[:m.start()]), _NACH.match(t[m.end():])
        fest = bool(nach or re.search(_WORT, vor[0], re.I))
        if not fest and not m["pb"]:
            genau = w[2] in MASSE
            if re.search(_ZEIT_VOR, t[:m.start()], re.I) or re.match(_ZEIT_NACH, t[m.end():], re.I) or re.search(_KEIN_BILD, " ".join(satz), re.I) or not .4 <= w[0] / w[1] <= 3:
                continue
            if len(m["b"] or "") == 2 and not genau or (m["z"] or " zu ") not in (":", " : ") and not genau or m["wa"] and w[0] == w[1]:
                continue        # "4:05" und "16:10" sind Zeiten, solange niemand Format dazusagt
        aus.append((vor.start(), m.end() + (nach.end() if nach else 0), m))
    return aus


def verhaeltnis(t):
    """Ausdrücklich genanntes Seitenverhältnis aus dem Satz holen. Das letzte zählt."""
    fmt = fremd = None
    nein, weg = [], []
    for a, b, m in stellen(t):
        x, y, wort = _wie(m)
        nah = naechste(x, y)[0]
        gut = nah if min(_abstand(x, y, nah), _abstand(x, y, MASSE[nah])) < .035 else None       # 2,39:1 und 1080x1350 sind nur andere Schreibweisen
        if vs.verneint(t, a) or vs.verneint(t, m.start()):
            a = re.search(rf"\b{vs._NEG}\b(?:(?!\b{vs._NEG}\b).)*$", t[:m.start()], re.I | re.S).start()
            nein += [gut] if gut else []
        else:
            fmt, fremd = gut, None if gut else wort
        weg.append((a, b, " in 4K " if m["pb"] and min(int(m["pb"]), int(m["ph"])) >= 1600 else " "))
    for a, b, neu in reversed(weg):
        t = t[:a] + neu + t[b:]
    return Verhaeltnis(fmt, fremd, t, nein)


_ZAHL = r"(?P<{}>\d{{1,3}}(?:[.,]\d{{1,3}})?|[a-zäöüß]{{4,}})"
_JE_S = r"(?:fps\b|(?:frames?|bilde?r?n?)\s*(?:pro|je|per|/|in\s+der)\s*(?:sekunde|second|sek|sec|s)\b)"
_RATE = re.compile(
    rf"(?:\b(?:in|mit|bei|auf)\s+)?(?:(?<![\w.,:]){_ZAHL.format('n')}[\s-]*{_JE_S}|\b(?:bildrate|framerate|frame\s?rate|bildfrequenz)\s*(?:(?:von|auf|ist"
    rf"|soll|bitte)\s+|:\s*|=\s*)*{_ZAHL.format('m')}(?![\w:])(?:\s*{_JE_S})?"
    r"|\b(?P<h>1080|2160)p(?P<p>24|25|30|50|60)\b|\b4k\s?(?P<k>24|25|30|50|60)(?:p\b|\b(?!\s*(?:sek|min|\w)))|\b(?:\w+\s+)?(?:fps|bildrate|framerate)\b)",
    re.I,
)
_QUELLE_NACH = r"\s*-?(?:gefilmt|gedreht|aufgenommen|material|aufnahmen|kamera)\b"
_QUELLE_VOR = r"\b(?:aufnahmen|clips|videos|material|kamera|dateien)\s+(?:sind|ist|haben|hat|laufen|läuft)\s+(?:alle\s+)?$|\b(?:aus|von)\s+$"


def bildrate(t):
    """Gewünschte Bilder je Sekunde aus dem Satz holen. "Mit 60 fps gefilmt" beschreibt nur das Material."""
    from .auftrag import WOERTLICH
    zitate, fps, fremd, weg = [m.span() for m in re.finditer(WOERTLICH, t)], None, None, []
    for m in _RATE.finditer(t):
        if any(a <= m.start() < b for a, b in zitate):
            continue
        wort = m["n"] or m["m"] or m["p"] or m["k"]
        n, neu, a = wort and vs.zahl(wort, True), " 4K " if m["k"] or m["h"] == "2160" else " 1080p " if m["h"] else " ", m.start()
        if re.search(_QUELLE_VOR, t[:a], re.I) or re.match(_QUELLE_NACH, t[m.end():], re.I):
            weg.append((a, m.end(), " "))
            continue
        if vs.verneint(t, a) or vs.verneint(t, m.start("n") if m["n"] else a):
            a = re.search(rf"\b{vs._NEG}\b(?:(?!\b{vs._NEG}\b).)*$", t[:max(a, m.start("n"))], re.I | re.S).start()
        elif n:
            nah = naechste_rate(n)
            fps, fremd = nah, None if abs(n - nah) <= .011 * nah else f"{n:g} Bilder je Sekunde"       # 29,97 heißt 30
        else:
            fremd = "Bildrate"
        weg.append((a, m.end(), neu))
    for a, b, neu in reversed(weg):
        t = t[:a] + neu + t[b:]
    return Bildrate(fps, fremd, t)


# --- In Worten ------------------------------------------------------------------------
_MOEGLICH = f"Möglich sind {', '.join(map(str, RATEN[:-1]))} und {RATEN[-1]} Bilder je Sekunde"


def absage(x):
    """Ganzer Satz zu einem Eintrag aus auftrag["unklar"], ohne Punkt am Ende"""
    from . import kapitel
    from .auftrag import zwei_formate
    from .bibliothek import falsches_datum
    if x == kapitel.OHNE_NAMEN:
        return f"Wie die Kapitel heißen sollen, weiß ich nicht. Sag zum Beispiel: {kapitel.BEISPIEL}"
    if x.startswith("Format ") and ":" in x or x.startswith("Format ") and "x" in x:
        wort = x.removeprefix("Format ")
        return f"Das Format {wort} kann ich nicht, ich nehme {naechste(*_zahlen(wort.replace('x', ':')))[0]}, das kommt am nächsten"
    if z := zwei_formate(x):
        return f"Ein Video hat immer nur ein Format, ich nehme {NAME[z[1][1]]}. Das andere geht danach als eigene Fassung"
    if falsches_datum(x) == x:
        return f"Den {x} gibt es nicht, ich lasse ihn weg"
    if re.search(r"\bwie\s+(?:\w+\s+)?(?:letzte|vorige)", x, re.I):
        return "Welches Video du meinst, weiß ich hier nicht. Frühere findest du mit: monk erinnere \"Stichwort\""
    if re.match(r"(?:outro|abspann)\s+mit\b", x, re.I):
        return f"Den Text für „{x}“ kenne ich nicht. Schreib ihn dazu, zum Beispiel: Abspann „Komm vorbei“"
    if x.lower() == "intro":
        return "Ein eigenes Intro baue ich nicht. Ein Titel am Anfang geht: Titel „Mein Titel“"
    if re.match(r"(?:genau\s+)?auf\s+(?:die|den|der|jede)\b.*(?:snare|kick|drum|hat|trommel|becken)", x, re.I):
        return "Einzelne Trommeln höre ich nicht heraus, ich schneide auf den Takt"
    if x == "Bildrate":
        return f"Welche Bildrate du meinst, weiß ich nicht. {_MOEGLICH}"
    if x.endswith(" Bilder je Sekunde"):
        n = float(x.split()[0])
        return f"{x} kann ich nicht, ich nehme {naechste_rate(n)}. {_MOEGLICH}"
    return None


def rat(v, r, satz):
    """Rückfrage bei einer Änderung, die so nicht geht: (Grund, Vorschlag A, Vorschlag B)"""
    mehr = lambda rest: f" „{vs.lesbar(satz)}“ lasse ich deshalb weg." if re.search(r"\w", re.sub(rf"\b(?:{vs._NEBENBEI}|in|im)\b", "", rest, flags=re.I)) else ""
    if v.fremd:
        a, b = naechste(*_zahlen(v.fremd.replace("x", ":")))[:2]
        return f"Das Format {v.fremd} kann ich nicht.{mehr(v.rest)}", f"Format {a}", f"Format {b}"
    if r.fremd == "Bildrate":
        return _MOEGLICH + ".", "mit 60 fps", "mit 30 fps"
    a = r.fps
    return f"{r.fremd} kann ich nicht.{mehr(r.rest)}", f"mit {a} fps", f"mit {60 if a < 50 else 30} fps"


def waehle(t):
    """Für den Schalter --format: gültiges Format oder ein Satz, der sagt, was geht"""
    v = verhaeltnis(f"Format {t}")
    if v.fmt:
        return v.fmt
    nah = f", am nächsten kommt {naechste(*_zahlen(v.fremd.replace('x', ':')))[0]}" if v.fremd else ""
    raise ValueError(f"{t} geht nicht{nah}. Möglich sind {', '.join(MASSE)}")


def waehle_rate(t):
    r = bildrate(f"{t} fps")
    if r.fps and not r.fremd:
        return r.fps
    raise ValueError(f"{t} geht nicht" + (f", am nächsten kommt {r.fps}" if r.fps else "") + f". Möglich sind {', '.join(map(str, RATEN))}")
