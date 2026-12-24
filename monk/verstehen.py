"""Gemeinsames Verstehen für Antworten, Aufträge und Änderungen: Diktat, Tippfehler, Zahlwörter, Verneinungen.

Grundsatz: Was nur halb verstanden ist, landet in "offen" und wird nachgefragt. Hier wird nie still geraten.
"""
import difflib
import re
import unicodedata
from collections import namedtuple

# --- Zahlen -------------------------------------------------------------------
_EINER = ["", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun"]
_ZEHNER = {20: "zwanzig", 30: "dreißig", 40: "vierzig", 50: "fünfzig", 60: "sechzig", 70: "siebzig", 80: "achtzig", 90: "neunzig"}


def _ascii(w):
    w = unicodedata.normalize("NFC", w).lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        w = w.replace(a, b)
    return w


def _zahlwoerter():
    z = {w: i for i, w in enumerate(_EINER) if w}
    z.update(eins=1, eine=1, einer=1, einen=1, einem=1, zwo=2, zehn=10, elf=11, zwölf=12, dreizehn=13, vierzehn=14, fünfzehn=15, sechzehn=16, siebzehn=17,
             achtzehn=18, neunzehn=19, fuffzehn=15, fuchzehn=15, fuffzig=50, fuchzig=50)
    for n, w in _ZEHNER.items():
        z[w] = n
        z.update({f"{e}und{w}": n + i for i, e in enumerate(_EINER) if e})
    z.update({v + w: 100 + n for v in ("hundert", "einhundert") for w, n in list(z.items()) if n < 100 and w not in ("eine", "einer", "einen", "einem")})
    z.update(hundert=100, einhundert=100, **{e + "hundert": i * 100 for i, e in enumerate(_EINER) if i > 1})
    z.update({e + "einhalb": i + .5 for i, e in enumerate(_EINER) if e}, anderthalb=1.5, einundeinhalb=1.5, zehneinhalb=10.5)
    z.update(halb=.5, halbe=.5, halben=.5, halbes=.5, halber=.5, dreiviertel=.75, viertel=.25)
    return {_ascii(k): v for k, v in z.items()}


ZAHL = _zahlwoerter()
_EIN = ("ein", "eine", "einer", "einen", "einem")


def zahl(wort, genau=False):
    """'30', '1,5', 'fünfundvierzig', auch 'dreisig'. None, wenn es keine Zahl ist oder zwei Zahlen infrage kommen."""
    w = _ascii(wort.strip())
    if re.fullmatch(r"\d+(?:[.,]\d+)?", w):
        return float(w.replace(",", "."))
    if w in ZAHL:
        return float(ZAHL[w])
    if genau or len(w) < 5 or not w.isalpha():
        return None
    nah = [(difflib.SequenceMatcher(None, w, k).ratio(), ZAHL[k]) for k in difflib.get_close_matches(w, ZAHL, 4, .84)]
    if not nah or any(n != nah[0][1] and r > nah[0][0] - .06 for r, n in nah):
        return None
    return float(nah[0][1])


ORDNUNG = {"erst": 1, "zweit": 2, "dritt": 3, "viert": 4, "fünft": 5, "sechst": 6, "siebt": 7, "siebent": 7, "acht": 8, "neunt": 9, "zehnt": 10, "elft": 11, "zwölft": 12,
           **{w + "t": int(n) for w, n in ((_w, _n) for _w, _n in ZAHL.items() if 13 <= _n < 20 and _w.endswith("zehn"))},
           **{(_EINER[i] + "und" if i else "") + w + "st": n + i for n, w in _ZEHNER.items() for i in range(10)}, "letzt": -1, "vorletzt": -2}
_ORD = r"(?:" + "|".join(sorted(ORDNUNG, key=len, reverse=True)) + r")e[nrsm]?"


def ordnungspunkte(t):
    """Der Punkt in "Omas 80. Geburtstag" beendet keinen Satz. Er wird ersetzt und nach dem Zerlegen zurückgetauscht."""
    if not re.search(r"\b(?:titel|abspann|überschrift|schriftzug|schreib\w*|heißen|nenn\w*|stehen)\b", t, re.I):
        return t
    neu = r"am|im|in|zum|zu|dann|danach|und|bitte|die|der|das|den|mit|ohne|nur|musik|szene|titel|abspann|hochkant|quer\w*|mach\w*|nimm|kein\w*|auch|alles|wir|ich|es|schnell\w*|ruhig\w*|kürzer|länger|als|erst|zuerst"
    return re.sub(rf"\b(\d{{1,3}})\.(?=\s+(?!(?:{neu})\b)[^\W\d_])", "\\1\u2024", t, flags=re.I)


def ordnungszahl(wort):
    """'dritte' -> 3, '4.' -> 4, 'letzte' -> -1"""
    m = re.fullmatch(r"(\d+)\.", wort.strip()) or re.fullmatch(r"(.+?)e[nrsm]?", wort.strip().lower())
    return None if not m else int(m[1]) if m[1].isdigit() else ORDNUNG.get(m[1])


# --- Schreibweise glätten -------------------------------------------------------
TIPP = {}
for _gut, _falsch in {
    "video": "vidio viedo viedeo vidoe vido vidjo wideo", "videos": "vidios viedos", "nicht": "nich net ned nid nit nedd nciht nihct", "nichts": "nix nichs nixs",
    "bisschen": "bisl bissl bissle bisle bissel bisserl bischen bißchen bissle bisserle", "szene": "szehne scene szeene scehne szen scenne szenne", "szenen": "szehnen scenen szeenen szenne",
    "titel": "tittel tietel titl titell tiddel", "musik": "musick mussik musig muski musikk", "tiktok": "tictoc ticktock tiktak tictok", "instagram": "insta instergram instagramm",
    "zurück": "zrück zurrück zurük zurueck zruck", "anfang": "anfank anfng anpfang anfan afang", "schluss": "schlus schluß", "schneller": "schneler schnella schnäller",
    "schnell": "schnel", "ruhiger": "ruiger ruhier ruhigr rühiger ruhicher", "langsamer": "langsammer langsahmer", "kürzer": "kürtzer kürzr kuerzer kürza", "länger": "lenger länga laenger",
    "leiser": "leisser laiser", "heller": "heler hella", "dunkler": "dunkla dunckler", "raus": "rauss rauß rauus nausd naus", "weg": "wegg", "fertig": "fertich ferdig fertg",
    "passt": "passd basst past", "jetzt": "jetz jez jezt", "egal": "egahl ejal eggal", "vielleicht": "vileicht vielleich vieleicht", "kein": "koi koin kei", "keine": "koine kene",
    "nein": "noi neim", "ist": "isch", "ich": "i", "hochkant": "hochkand hochkannt hochkantig", "zeitlupe": "zeitluppe zeitlube zeitluppen", "originalton": "orginalton orginahlton",
    "original": "orginal", "wärmer": "wermer waermer", "bitte": "bidde", "schwarzweiß": "schwarzweis schwartzweiß schwarzweiss schwarzweise", "sekunden": "seckunden sekunten sekundn sekungen sek",
    "minuten": "minutn minudde minudn", "tauschen": "tauschn", "austauschen": "austauschn", "schon": "scho", "übergänge": "übergange uebergänge", "statt": "stat",
}.items():
    TIPP.update({w: _gut for w in _falsch.split()})
_VOKABEL = ["sekunden", "minuten", "hochkant", "querformat", "hochformat", "originalton", "chronologisch", "überblendung", "überblendungen", "zeitlupe", "zeitraffer", "schwarzweiß",
            "langsamer", "austauschen", "schwarzblende", "reißschwenk", "abspann", "übergang", "übergänge", "quadratisch", "instagram"]
_ECHT = {"hochland", "minutiös", "abspannung", "abspannen", "abgespannt", "absprung", "abspannt", "übergab", "umtauschen", "übergangs"}


def glatt(text):
    """Häufige Tippfehler und Mundart richten. Groß- und Kleinschreibung bleibt, unbekannte Wörter bleiben, wie sie sind."""
    text = re.sub(r"(?<!\w)['’`](ne[nmr]?|n)\b", lambda m: {"n": "ein", "ne": "eine", "nen": "einen", "nem": "einem", "ner": "einer"}[m[1].lower()], unicodedata.normalize("NFC", text), flags=re.I)

    def wort(m):
        w, k = m[0], m[0].lower()
        if k in TIPP:
            return TIPP[k]
        if k == "des":              # Mundart für "das", aber "Ende des Weges" ist Genitiv
            n = re.match(r"\s+(\w+)", text[m.end():])
            return w if n and re.search(r"[^s]s$", n[1]) and not re.search(r"^(?:ist|als|alles|muss|das|bis|was)$", n[1], re.I) else "das"
        if len(k) >= 7 and k not in _ECHT and k not in _VOKABEL:
            nah = difflib.get_close_matches(k, _VOKABEL, 1, .87)
            if nah and nah[0][0] == k[0] and not (k.startswith(nah[0]) or nah[0].startswith(k)):
                return nah[0]
        return w
    text = re.sub(r"[^\W\d_]+", wort, re.sub(r"(?<![^\s,])dan(?= )|(?<![^\s,])Dan(?= (?:am|zum|die|das|der|noch|kommt|bitte)\b)", "dann", text))
    return re.sub(r"\btik tok\b|\btick tock\b", "tiktok", re.sub(r"\bschwarz[ -]wei(?:ß|ss|s)\b", "schwarzweiß", text, flags=re.I), flags=re.I)


# --- Zustimmen, ablehnen, egal --------------------------------------------------
SATZ = {
    "ja": "j ja jo jup jep joa jawohl jau jaa jap yo klar|na klar|passt|passt so|ok|okay|okey|oke|gern|gerne|genau|yes|y|sicher|gut|sehr gut|perfekt|stimmt|stimmt so|mhm|machen wir|"
          "mach das|mach es|mach|mach so|so machen wir es|so machen wirs|richtig|alles klar|in ordnung|super|einverstanden|auf jeden fall|logo|von mir aus|freilich|natürlich|prima|top|los|"
          "alles richtig|alles gut|so ist es|haut hin|bau|bau es|baus|will ich|find ich gut|finde ich gut|das passt|ist gut|gut so",
    "nein": "n nein nö ne nee nope no nicht nichts ohne keine keinen keiner kein keins|gar nicht|gar nichts|gar keine|gar keinen|lieber nicht|lieber keinen|lieber keine|nein danke|"
            "brauch ich nicht|brauche ich nicht|brauch nicht|brauche nicht|brauchen wir nicht|braucht es nicht|brauchts nicht|brauch ma nicht|brauch keinen|brauch keine|brauch ich keinen|brauch ich keine|"
            "brauche keinen|brauche keine|brauche ich keinen|brauch nichts|brauch ich nichts|brauchen wir keinen|brauchen wir keine|muss nicht|muss nicht sein|will ich nicht|will keinen|will keine|ich will keinen|"
            "ich will keine|ich brauch keinen|ich brauch keine|ich brauche keinen|ich brauche keine|möchte ich nicht|auf keinen fall|kein bedarf|keinen titel|kein titel|ohne titel|titel brauch ich nicht|"
            "ich brauch keinen titel|ich brauche keinen titel|brauch keinen titel|weglassen|lass weg|lass es weg|lass weg das|nicht nötig|unnötig|eher nicht|weg damit",
    "egal": "egal|ist mir egal|ist egal|mir egal|mir ist egal|mir ist es egal|ist mir wurscht|mir wurscht|wurscht|wurst|weiß nicht|weiss nicht|weiß ich nicht|weiss ich nicht|weiß ich noch nicht|weiß noch nicht|"
            "ich weiß nicht|ich weiß es nicht|keine ahnung|kein plan|ka|k a|du entscheidest|entscheide du|entscheid du|du darfst entscheiden|kannst du entscheiden|such du aus|such dir was aus|such was aus|such du was aus|"
            "mach du|mach du was|mach wie du meinst|mach wie du willst|wie du meinst|wie du willst|was du willst|irgendwas|irgendetwas|irgendwie|irgendeins|irgendeinen|irgendeiner|irgendeine|"
            "überrasch mich|weiter|skip|überspringen|überspring|also pass|pass|ich passe|passe|dir überlassen|überlass ich dir|das überlass ich dir|nimm was passt|was passt|was gut ist|"
            "nichts bestimmtes|nichts besonderes|noch nicht|überleg ich mir noch|später|schnuppe|beliebig|-",
    "los": "los|los gehts|los geht es|mach einfach|mach mal|mach schon|mach los|leg los|leg einfach los|fang an|fang einfach an|start|starte|vorschau|bau die vorschau|bau eine vorschau|mach die vorschau|mach eine vorschau|"
           "zeig die vorschau|genug gefragt|genug fragen|genug|keine fragen mehr|bau los|bau|ab gehts|ab geht es|fertig|mach fertig|zeig mal|passt schon mach|hau rein",
    "fertig": "fertig|ja|jo|passt|passt so|passt alles|das passt|so lassen|lass so|lass es so|lass das so|so lassen wir es|kann so bleiben|bleibt so|das ist gut|ist gut|gut so|gefällt mir|gefällt mir so|gefällt mir gut|gefällt mir sehr|"
              "perfekt|super|nichts mehr|nichts|genau so|genau|final|nehmen wir|den nehmen wir|das nehmen wir|die nehmen wir|nehm ich|nehme ich|ok|okay|gut|sehr gut|top|geil|mega|klasse|toll|prima|schön|sehr schön|alles gut|alles super|sieht gut aus|"
              "sieht super aus|gut gemacht|super gemacht|mach fertig|mach es fertig|fertig machen|kannst fertig machen|kannst du fertig machen|in voller größe|volle größe|rechne es in voller größe|rechne in voller größe|"
              "nichts ändern|nichts zu ändern|ich bin zufrieden|zufrieden|bin zufrieden|so ist es gut|so ist gut|wunderbar|einwandfrei|sauber",
    "zurück": "zurück|geh zurück|einen schritt zurück|einmal zurück|eins zurück|noch mal zurück|nochmal zurück|vorige frage|zurück zur vorigen frage|zurück zur vorigen fassung|zurück zur letzten fassung|vorige fassung|letzte fassung|"
              "rückgängig|mach das rückgängig|mach rückgängig|mach es rückgängig|rückgängig machen|undo|die vorige war besser|vorher war besser|vorher war es besser|davor war besser|die davor war besser",
    "hilfe": "hilfe|help|hilf mir|hilf|was kann ich sagen|was kann ich machen|was geht alles|was kannst du",
    "stand": "stand|zeig den stand|zeig stand|was haben wir|was haben wir bisher|wie ist der stand|was steht bisher fest",
    "schluss": "ende|exit|quit|tschüss|tschüs|ciao|aufhören|beenden|abbrechen|stop|stopp|feierabend|ich hör auf|ich höre auf|hör auf|bis später|bis morgen|schluss für heute|programm beenden",
}
SATZ = {k: {tuple(p.split()) for p in (v.split("|") if k in ("egal", "los", "fertig", "zurück", "hilfe", "stand", "schluss") else [x for i, t in enumerate(v.split("|")) for x in (t.split() if i == 0 else [t])])}
        for k, v in SATZ.items()}
FLOSKEL = set("bitte danke mal halt so also jetzt doch dann erst schon na ach äh ähm hm naja du ey aber wirklich ganz monk einfach das es eigentlich gerade erstmal nur eben".split())


def _woerter(text):
    t = glatt(text).lower().strip()
    if t in ("?", "-"):
        return ["hilfe" if t == "?" else "-"]
    return re.findall(r"\w+", re.sub(r"['’`]", "", t))


def ist(text, *klassen):
    """Besteht die ganze Antwort nur aus Wendungen dieser Art (und Floskeln)? 'ja, aber kürzer' ist kein Ja."""
    w = _woerter(text)
    if not w or len(w) > 12:
        return False
    saetze = set().union(*(SATZ[k] for k in klassen))
    stand = {(0, False)}
    while stand:
        neu = set()
        for i, da in stand:
            if i == len(w):
                if da:
                    return True
                continue
            neu |= {(i + len(s), True) for s in saetze if tuple(w[i:i + len(s)]) == s}
            if w[i] in FLOSKEL:
                neu.add((i + 1, da))
        stand = neu
    return False


_STARK = r"ja|jo|joa|jawohl|jep|jup|ok|okay|nein|nee|nö|na klar|alles klar"
_LOB = r"super|gut|sehr gut|perfekt|passt so|passt|genau|prima|top|schön|sehr schön|klasse|toll|geil|mega|gefällt mir gut|gefällt mir|das ist gut|ist gut|fast|fertig|klar|stimmt|ne"


def einleitung(text):
    """'super, aber Szene 2 raus' -> ('ja', 'Szene 2 raus'). Ohne Einleitung (None, text)."""
    t, art = glatt(text).strip(), None
    while True:
        m = re.match(rf"(?:(?:{_STARK})\b(?:[\s,.!;:–-]+(?:aber|nur|bloß|allerdings|jedoch)\b)?|(?:{_LOB})(?:\s*[,.!;:–]|\s+(?=(?:aber|nur|bloß|allerdings|jedoch|außer)\b))(?:\s*(?:aber|nur|bloß|allerdings|jedoch)\b)?)[\s,.!;:–-]*(?=\S)", t, re.I)
        if not m:
            return art, t
        art = art or ("nein" if re.match(r"nein|nee|nö|ne\b", m[0], re.I) else "ja")
        t = t[m.end():]


def note(text):
    """(1 bis 5 oder None, Begründung). Eine Zahl mitten im Satz ist keine Note."""
    m = re.match(r"\s*(?:(?:ich gebe?|ich würde|das ist|gebe?|eine?|ne|von mir|na|so|also|ja|klare?|gute|glatte|die)\s+)*(?:note\s*:?\s*)?(?:eine?\s+)?(\d+|[a-zäöü]+)\b(?:\s*(?:/|von)\s*(?:5|fünf))?[\s,.:;!-]*(.*)", glatt(text), re.I | re.S)
    if m:
        n = zahl(m[1], True) if m[1].lower() not in _EIN else None
        if n in (1, 2, 3, 4, 5) and not re.match(r"(?:szenen?|sekunden?|minuten?|mal|videos?|bilder|stellen)\b", m[2], re.I):
            return int(n), m[2].strip()
    return None, text.strip()


# --- Auswahl aus einer Liste -------------------------------------------------------
_WAHL_FUELL = set("nummer nr die der das den dem bitte nehm nehme ich nimm würde option variante vorschlag punkt möglichkeit lieber wohl mal also ja gern gerne dann so am besten vielleicht eher bild song lied".split())


def _norm(s):
    return " ".join(re.findall(r"\w+", _ascii(s)))


def wahl(text, moeglich, teilwort=True):
    """(Eintrag, ungültige Nummer). 'eins', 'die erste', 'nummer 1', '1 bitte', 'ruhig'. Beides None: anderer Text."""
    moeglich = list(moeglich)
    for m in moeglich:
        if _norm(m) == _norm(text):
            return m, None
    t = glatt(text).lower().strip(" .!)")
    w = [x for x in re.findall(r"\d+(?:\.(?!\d))?|[^\W\d_]+", t) if x not in _WAHL_FUELL]
    if len(w) == 1:
        n = ordnungszahl(w[0]) or (int(z) if (z := zahl(w[0].rstrip("."))) is not None and z == int(z) and w[0] not in _EIN[1:] else None)
        if n is not None:
            return (moeglich[n - 1 if n > 0 else n], None) if 1 <= abs(n) <= len(moeglich) and n else (None, n)
    if not teilwort or not w or re.search(r"\b(?:nicht|kein\w*|ohne|weniger)\b", t):
        return None, None
    treffer = []
    for m in moeglich:
        teile = [x for x in _norm(m).split() if len(x) > 1]
        if all(any(x == y or (len(x) >= 4 and (y.startswith(x) or x.startswith(y) and len(y) >= 4 or difflib.SequenceMatcher(None, x, y).ratio() >= .86)) for y in teile) for x in map(_ascii, w)):
            treffer.append(m)
    return (treffer[0], None) if len(treffer) == 1 else (None, None)


def mehrere(text, moeglich):
    """'1 und 3', 'erst eins dann zwei' -> Liste der Einträge, sonst None"""
    teile = [x for x in re.split(r",|\+|\bund\b|\bdann\b|\bdanach\b|\berst\b|\bzuerst\b", glatt(text), flags=re.I) if x.strip()]
    e = [wahl(x, moeglich)[0] for x in teile]
    return e if len(e) > 1 and all(e) else None


# --- Länge ------------------------------------------------------------------------
Dauer = namedtuple("Dauer", "wert unklar je_szene relativ text stelle")
_EINHEIT = ((60, r"minuten?|minütchen|mins?|minütig\w*"), (1, r"sekunden?|sekündchen|secs?|s|sekündig\w*"), (3600, r"stunden?|std|h|stündig\w*"))


def _einheit(wort, ziffer):
    k = wort.lower()
    for f, m in _EINHEIT:
        if re.fullmatch(m, k) and (ziffer or k not in ("s", "h")):
            return f
    if ziffer is not None and len(k) >= 6:
        for f, ziel in ((1, "sekunden"), (60, "minuten")):
            if k[0] == ziel[0] and difflib.SequenceMatcher(None, k, ziel).ratio() >= .8:
                return f
    return None


# "2 Minuten 30 im Kino-Look": Danach geht der Satz weiter. "2 Minuten 30 Bilder" oder "30 fps" meint etwas anderes.
_NACH_LAENGE = set("lang bitte video clip film reel im in am zum als mit ohne für und aber vom von aus hochkant hochformat quer querformat quadratisch insgesamt".split())


def _zeiten(t):
    """Alle Zeitangaben als [Anfang, Ende, Sekunden]. 'Eine Minute dreißig' ist eine einzige."""
    from .formate import stellen
    t = re.sub(r"(?i)\b([a-zäöüß]+?)(minütig|sekündig)(?=\w*)", lambda m: f"{m[1]}\0{m[2]}" if zahl(m[1], True) else m[0], t)   # zweiminütig
    w = [(m.start(), m.end(), m[0]) for m in re.finditer(r"\d{1,2}:\d{2}(?!\d)|\d+(?:[.,]\d+)?|[^\W\d_]+|[^\w\s\0]", t)]
    aus, verhaeltnis = [], [(m.start(), m.end()) for *_, m in stellen(t)]
    for i, (a, b, x) in enumerate(w):
        if any(v <= a < e for v, e in verhaeltnis):
            continue            # "4:5" ist ein Format, "4:05" eine Länge
        davor = w[i - 1][2].lower() if i else ""
        if re.fullmatch(r"\d{1,2}:\d{2}", x):
            n = tuple(map(int, x.split(":")))
            if n[1] < 60 and davor not in ("um", "gegen") and not (i + 1 < len(w) and re.match(r"uhr|format", w[i + 1][2], re.I)):
                aus.append([a, b, float(n[0] * 60 + n[1])])
            continue
        j = i - 1
        if j >= 0 and w[j][2] == "-":
            j -= 1
        if j < 0:
            continue
        n = 1.0 if w[j][2].lower() in ("ne", "n") else zahl(w[j][2])
        f = _einheit(x, w[j][2][0].isdigit()) if n is not None else None
        if f is None:
            continue
        if j >= 2 and w[j - 1][2].lower() == "und" and n in _ZEHNER and zahl(w[j - 2][2], True) in range(1, 10) and not w[j - 2][2].isdigit() and not (j >= 3 and w[j - 3][2].lower() == "zwischen"):
            n, j = n + zahl(w[j - 2][2], True), j - 2                      # "fünf und vierzig" beim Diktieren
        if n == .5 and j and w[j - 1][2].lower() in (*_EIN, "ne", "n", "nen"):
            j -= 1
            if j >= 2 and w[j - 1][2].lower() == "und" and zahl(w[j - 2][2], True):
                n, j = n + zahl(w[j - 2][2], True), j - 2                  # "zwei und eine halbe Minute"
        if n == .25 and f == 3600 and j and w[j - 1][2].lower() == "drei":
            n, j = .75, j - 1
        s, e = n * f, b
        if f == 60 and i + 1 < len(w):                                     # "1 min 30"
            k = i + (2 if w[i + 1][2].lower() == "und" and i + 2 < len(w) else 1)
            r = zahl(w[k][2]) if w[k][2].lower() not in _EIN else None
            danach = w[k + 1][2].lower() if k + 1 < len(w) else ""
            if r is not None and 1 <= r < 60 and r == int(r) and (not danach or danach in _NACH_LAENGE or not danach[0].isalnum() and danach != ":"):
                s, e = s + r, w[k][1]
        m = re.match(r"\s*und\s*$|\s*$", t[aus[-1][1]:w[j][0]]) if aus else None
        if m and aus[-1][2] >= 60 and f == 1 and n < 60:
            aus[-1][1:] = [e, aus[-1][2] + s]
        else:
            aus.append([w[j][0], e, s])
    return [[a - t[:a].count("\0"), b - t[:b].count("\0"), s] for a, b, s in aus]


_JE = r"(?:jede[rsn]?|pro|je)\s+(?:szene|bild|clip|einstellung|schnitt|aufnahme)"


def dauer(text):
    """Gesamtlänge aus dem Text. Widerspricht sich etwas, ist wert None und unklar nennt die Stelle."""
    t, normal, gesamt, je, rel, weg, unklar, stelle = text, [], [], None, None, [], None, None
    z = _zeiten(t)
    i = 0
    while i < len(z):
        a, b, s = z[i]
        vor, nach = t[:a], t[b:]
        # Bereiche: "30 bis 60 Sekunden", "zwischen 30 Sekunden und 1 Minute"
        zw = re.search(r"\bzwischen\s+$", vor, re.I)
        if i + 1 < len(z) and re.fullmatch(r"\s*(?:bis|-|–)\s*" if not zw else r"\s*(?:und|bis|-|–)\s*", t[b:z[i + 1][0]], re.I):
            a, b, s, i = zw.start() if zw else a, z[i + 1][1], (s + z[i + 1][2]) / 2, i + 1
            vor, nach = t[:a], t[b:]
        elif i + 1 < len(z) and re.fullmatch(r"\s*oder\s*", t[b:z[i + 1][0]], re.I) and s != z[i + 1][2]:
            unklar = t[a:z[i + 1][1]].strip()
            weg.append((a, z[i + 1][1], " , "))
            i += 2
            continue
        else:
            m = re.search(r"(\bzwischen\s+)?([\wäöüß]+)\s*(bis|und|oder|-|–)\s*$", vor, re.I)
            n = zahl(m[2]) if m and m[2].lower() not in _EIN else None
            if n is not None and (m[3].lower() != "und" or m[1]) and not re.search(r"szenen?\s+$", vor[:m.start(2)], re.I):
                f = 60 if re.search(r"min", t[a:b], re.I) and not re.search(r"sek", t[a:b], re.I) else 1
                if m[3].lower() == "oder":
                    unklar = t[m.start():b].strip()
                    weg.append((m.start(), b, " , "))
                    i += 1
                    continue
                a, s = m.start(), (n * f + s) / 2
                vor = t[:a]
        satz_v, satz_n = re.split(r"[,.;!?\n](?!\d)", vor)[-1], re.split(r"[,.;!?\n](?!\d)", nach)[0]
        i += 1
        if m := re.search(rf"\b(?:{_JE}|alle)\s+(?:\w+\s+){{0,2}}$", satz_v, re.I):
            je = s
            weg.append((len(vor) - len(satz_v) + m.start(), b, " , "))
        elif m := re.match(rf"\s*(?:lang\s+)?{_JE}", satz_n, re.I):
            je = s
            weg.append((a, b + m.end(), " , "))
        elif m := re.search(r"\b(?:in\s+)?(?:die|den)\s+(erst|letzt)en\s+$", satz_v, re.I):
            stelle = m[0].strip() + " " + t[a:b].strip()
            weg.append((len(vor) - len(satz_v) + m.start(), b, " am Anfang " if m[1].lower() == "erst" else " am Ende "))
        elif m := re.match(r"\s*(?:zu\s+)?(kürzer|weniger|kürzen|länger|mehr|dazu|dran|lang|kurz)\b", satz_n, re.I) if not re.match(r"\s*lang\b", satz_n, re.I) and not re.search(r"\bauf\s+(?:\w+\s+)?$", satz_v, re.I) else None:
            rel = s * (-1 if m[1].lower() in ("kürzer", "weniger", "kürzen", "lang") else 1)
            weg.append((a, b + m.end(), " "))
        elif re.search(r"\bum\s+(?:\w+\s+)?$", satz_v, re.I) and (m := re.search(r"\b(kürz\w*|verkürz\w*|läng\w*|verläng\w*)\b", satz_n + " " + satz_v, re.I)):
            rel = s * (-1 if "kürz" in m[1].lower() else 1)
            weg.append((a, b, " "))
        elif re.search(r"\b(?:nach|ab|bei|vor|erst)\s+(?:\w+\s+)?$", satz_v, re.I) or re.search(r"\b(?:am|zum|zu)\s+(?:anfang|ende|schluss|beginn)\s+(?:(?:lieber|noch|so|etwa|ca|circa|für)\s+)*$", satz_v, re.I) and re.search(r"\w", re.sub(r"\b(?:lang|bitte|insgesamt)\b", "", satz_n)):
            stelle = (satz_v.strip() + " " + t[a:b]).strip()
            weg.append((a, b, " "))
        else:
            ges = re.search(r"\b(?:insgesamt|gesamt\w*|zusammen|total|ganze[ns]?|alles)\b", satz_v + " " + satz_n, re.I)
            (gesamt if ges else normal).append((a, b, s))
            grenze = re.search(r"\b(?:nicht\s+(?:länger|mehr|kürzer)\s+als|maximal|höchstens|mindestens|unter|knapp|rund|bis\s+zu)\s+$", satz_v, re.I)
            weg.append((a - len(satz_v) + grenze.start() if grenze else a, b, " , "))
    wert = None
    if gesamt:
        wert = gesamt[-1][2]
    elif normal:
        if len({s for *_, s in normal}) == 1:
            wert = normal[0][2]
        elif any(re.search(r"\b(?:nein|nee|lieber|doch|besser|quatsch|sondern|moment|halt)\b", t[x[1]:y[0]], re.I) for x, y in zip(normal, normal[1:])):
            wert = normal[-1][2]
        else:
            unklar = " oder ".join(t[a:b].strip() for a, b, _ in normal)
    aus, bis = [], 0
    for a, b, e in sorted(weg):
        if a >= bis:
            aus += [t[bis:a], e]
            bis = b
    return Dauer(wert, None if wert else unklar, je, rel, "".join(aus) + t[bis:], stelle)


def laenge_aus_antwort(text):
    """Antwort auf 'Wie lang?': auch 'eine Minute', '45', 'dreißig'. (Sekunden, nachfragen?)"""
    d = dauer(glatt(text))
    if d.wert:
        return d.wert, False
    w = [x for x in re.findall(r"\d+(?:[.,]\d+)?|[^\W\d_]+", glatt(text).lower()) if x not in _WAHL_FUELL and x not in ("so", "circa", "ca", "etwa", "ungefähr", "lang")]
    n = zahl(w[0]) if len(w) == 1 and w[0] not in _EIN else None
    return (n, n < 5 or n > 600) if n else (None, False)


# --- Verneinung ---------------------------------------------------------------------
_NEG = r"(?:nicht|kein(?:e[nrsm]?)?|ohne|statt|anstatt|weder|nie)"


def verneint(text, stelle):
    """Steht direkt vor dieser Stelle eine Verneinung, höchstens durch kleine Wörter getrennt?"""
    return bool(re.search(rf"\b{_NEG}(?:\s+(?:mehr|so|zu|unbedingt|immer|in|im|als|mit|die|der|das|den|dem|diese[nrs]?|solche[nr]?|irgendwelche|ein(?:e[nmr]?)?|weiche[nr]?|harte[nr]?|sanfte[nr]?|bitte|für|auf|noch|alles|wieder))*\s*$", text[:stelle], re.I))


# --- Musik ----------------------------------------------------------------------------
_LIED = r"(?:songs?|lied(?:er)?|tracks?|musikstücke?|musik)"
_SCHNITT = r"(?=\s+(?:am\s+(?:anfang|ende|schluss|beginn)|zu\s+beginn|zum\s+schluss|dann|danach|abspann|titel|und\s+(?:am|dann|zum|im|mit|abspann|titel|der|die|das|ohne)|hochkant|querformat|quadratisch|ohne|in\s+4k|\d+\s?(?:sek|min))\b|\s*[,;.!?\n]|\s*$)"


def _liedname(s):
    s = re.sub(r"\s+(?:bitte|dazu|drunter|drauf|nehmen|nutzen|benutzen|verwenden|sein|laufen|spielen|rein)$", "", s.strip(" .\"'„“”"), flags=re.I)
    kurz = re.sub(rf"^(?:(?:der|die|das|den|dem)\s+)?{_LIED}\s+", "", s, flags=re.I)
    return kurz if len(kurz) >= 3 else s


def lied(name, lieder):
    """Passende Dateinamen: genau, sonst als Teil des Namens."""
    ohne = lambda f: re.sub(r"\.(?:mp3|wav|flac|ogg|m4a|aac|opus|wma|aiff?)$", "", f, flags=re.I)
    n = _norm(ohne(name))
    for k in (n, re.sub(r"^(?:song|lied|track|musik) ", "", n)):
        genau = [f for f in lieder if _norm(ohne(f)) == k]
        if genau:
            return genau[:1]
    return [f for f in lieder if n and re.search(rf"\b{re.escape(n)}\b", _norm(ohne(f)))] or [f for f in lieder if len(n) >= 4 and n in _norm(ohne(f))]


_PEGEL = re.compile(r"(?:\b(?:die|den|das|der|mit|und|aber|mach\w*|kann|kannst|könnte\w*|man|du|bitte)\s+)*(?:"
                    r"\b(?P<was>originalton|o-ton|(?:hintergrund)?musik|lied|song|stimmen?|sprache|geräusche|ton der (?:videos|clips|aufnahmen))\s+"
                    r"(?P<bei>(?:(?:bitte|etwas|ein|bisschen|ganz|viel|deutlich|wesentlich|leicht|eher|doch|noch|mal|wieder|soll\w*|kann|darf|muss|ist|war|mir|finde|ich|einfach|insgesamt)\s+)*)"
                    r"(?P<wie>nicht\s+(?:ganz\s+)?(?:so|zu)\s+(?:laut|leise)|zu\s+(?:laut|leise)|leiser|lauter|leise)\b(?:\s+(?:machen|sein|stellen|drehen|als\s+sonst))*"
                    r"|\b(?P<adj>keine?\s+(?:so\s+|zu\s+)?laute|(?:etwas\s+|ganz\s+|viel\s+|deutlich\s+|eher\s+)?(?:leise[rnm]?|leisere[rnm]?|lautere[rnm]?))\s+(?:hintergrund)?musik\b)", re.I)


TEILPEGEL = (r"\b(?:die\s+)?(?:musik|der\s+song|das\s+lied|originalton)\s+(?:(?:soll\w*|bitte|ist|kann|muss|wird)\s+)*(?:am|zum|zu)\s+(?:anfang|beginn|ende|schluss)\b[^,.;!?\n]*?\b(?:leiser|lauter|leise|laut)\b"
             r"(?:\s+werden)?(?:\s+und\s+(?:dann|danach|später)\s+(?:wieder\s+)?(?:leiser|lauter|leise|laut)\b)?"
             r"|\b(?:am|zum|zu)\s+(?:anfang|beginn|ende|schluss)\s+(?:(?:bitte|die|der|das|den|soll|etwas|bisschen|viel)\s+)*(?:musik|song|lied|originalton|ton)\s+(?:(?:soll|bitte|etwas|ein|bisschen|viel|deutlich)\s+)*(?:leiser|lauter|leise|laut|aus|weg|raus|stopp)\b(?:\s+(?:werden|sein|machen))?"
             r"|\b(?:musik|song|lied|originalton|ton)\s+(?:bitte\s+|soll\s+)?(?:am|zum|zu)\s+(?:anfang|beginn|ende|schluss)\s+(?:bitte\s+)?(?:aus|weg|raus|stopp)\b"
             r"|\b(?:am|zum|zu)\s+(?:anfang|beginn|ende|schluss)\s+(?:bitte\s+)?(?:ohne|keine?n?)\s+(?:musik|ton|originalton)\b"
             r"|\b(?:ohne|keine?n?)\s+(?:musik|ton|originalton)\s+(?:am|zum|zu)\s+(?:anfang|beginn|ende|schluss)(?=\s*(?:$|[,.;!?\n]))")


def frage_heisst_bitte(t):
    """"Kann man das nicht hochkant machen?" ist ein Wunsch, keine Verneinung"""
    return re.sub(r"((?:^|[,.;!?]\s*)(?:und\s+)?(?:kann|könn)\w*\b[^,.;!?]*?)\bnicht\s+(?!(?:ganz\s+)?(?:so|zu)\b)", r"\1", t, flags=re.I)


def pegel(text):
    """Alle Lautstärkewünsche: (("musik_db", -6, "originalton_db", 3), Rest)"""
    aus = []

    def nimm(m):
        wie, bei = (m["wie"] or m["adj"]).lower(), (m["bei"] or m["adj"] or "").lower()
        hoch = bool(re.search(r"lauter|zu leise|so leise", wie))
        aus.extend(("musik_db" if m["adj"] or re.search(r"musik|lied|song", m["was"], re.I) else "originalton_db",
                    (1 if hoch else -1) * (3 if re.search(r"bisschen|etwas|leicht|eher", bei) else 10 if re.search(r"viel|deutlich|ganz|wesentlich", bei) else 6)))
        return " , "
    rest = _PEGEL.sub(nimm, text)
    return tuple(aus), rest


def musik(text, lieder=()):
    """(Musikwunsch, ohne Musik True/False/None, Text ohne diese Worte). Musikwunsch: Name, 'A + B', 'alle' oder '?andere'."""
    t = text
    m = re.search(rf"\b(?:ohne|keine?n?)\s+(?:(?:jegliche|irgendeine|irgendwelche|eine)\s+)?(?:hintergrund)?{_LIED}\b|\b(?:die\s+)?musik\s+(?:bitte\s+|ganz\s+|soll\s+|kann\s+|muss\s+)?(?:weg|raus|aus)\b(?!\s+dem)|\bmusik\s+brauch\w*(?:\s+\w+)?\s+nicht|\bnur\s+(?:mit\s+)?(?:(?:den|dem)\s+)?(?:originalton|o-ton)\b", t, re.I)
    if m:
        return None, True, t[:m.start()] + (" originalton " if re.search(r"o-ton|originalton", m[0], re.I) else " , ") + t[m.end():]
    m = re.search(rf"\b(?:mit\s+)?alle[nr]?\s+(?:(?:meine[nr]?|die|den|der)\s+)?(?:songs?|lieder[n]?|musikstücke[n]?|tracks?|musikdateien)\b(?:\s+(?:hintereinander|nacheinander|der reihe nach))?|\b(?:die\s+)?ganze\s+musik\b", t, re.I)
    if m and not verneint(t, m.start()):
        return "alle", False, t[:m.start()] + " , " + t[m.end():]
    m = re.search(rf"\bandere[nrs]?\s+{_LIED}\b|\b(?:nächste[nrs]?|neue[nrs]?)\s+(?:song|lied|musik)\b|\b{_LIED}\s+(?:wechseln|austauschen|tauschen|ändern|gefällt\s+mir\s+nicht|passt\s+nicht)\b", t, re.I)
    if m:
        return "?andere", False, t[:m.start()] + " , " + t[m.end():]
    folge = re.search(rf"\b(?:erst|zuerst)\s+(?:mit\s+)?(?:(?:den|das|der|dem)\s+)?({_LIED}\s+[^,;.\n]+?)((?:\s*,?\s*(?:und\s+)?(?:dann|danach)\s+(?:(?:den|das|der|dem)\s+)?{_LIED}\s+[^,;.\n]+?)+){_SCHNITT}", t, re.I)
    if folge:
        teile = [folge[1]] + [x for x in re.split(r"\s*,?\s*(?:\bund\s+)?\b(?:dann|danach)\s+", folge[2], flags=re.I) if x.strip()]
        return " + ".join(_liedname(x) for x in teile), False, t[:folge.start()] + " , " + t[folge.end():]
    if lieder and re.search(rf"\b{_LIED}\b", t, re.I):
        stamm = {f: _norm(re.sub(r"\.\w{2,4}$", "", f)) for f in lieder}
        flach = _norm(t)
        da = sorted((flach.index(s), f, s) for f, s in stamm.items() if len(s) >= 3 and s not in ("musik", "song", "lied") and re.search(rf"\b{re.escape(s)}\b", flach))
        if da:
            for _, _, s in da:
                t = re.sub(r"[\W_]+".join(map(re.escape, s.split())), " ", t, flags=re.I) if s.isascii() else t
            t = re.sub(rf"\b(?:erst\s+|dann\s+|und\s+|mit\s+|nimm\s+)*(?:(?:dem|den|das|die|der)\s+)?{_LIED}\b\s*:?", " , ", t, flags=re.I)
            return " + ".join(f for _, f, _ in da), False, t
    m = re.search(r"\b(?:musik|song|lied)\s*:\s*([^,;\n]+)", t, re.I) \
        or re.search(rf"\b(?:mit|nimm|nehme?|spiel|zu)\s+(?:(?:als\s+)?musik|(?:dem|den|das)\s+(?:song|lied|track)|musik\s+von|(?:song|lied))\s+(?:von\s+)?([^,;.!?\n]+?){_SCHNITT}", t, re.I) \
        or re.search(rf"(?:^|[,;.!?\n]|\bund\b)\s*(?:(?:die|bitte)\s+)*musik\s+von\s+([^,;.!?\n]+?){_SCHNITT}", t, re.I) \
        or re.search(rf"\b(?:den|der|das)\s+(?:song|lied)\s+von\s+([^,;.!?\n]+?){_SCHNITT}", t, re.I) \
        or re.search(rf"\b(?:die\s+)?(?:musik|der\s+song|das\s+lied)\s+soll\s+([^,;.!?\n]+?)\s+sein\b", t, re.I)
    if m:
        n = _liedname(m[1])
        if len(n) >= 2 and not re.match(r"(?:im|in|aus|von|am|an|auf|zu|und|die|das|der|unter|leiser|lauter|passend|dazu|leise|laut|hinterlegt|\w+en\s+(?:die|der|das|ich|wir))\b", n, re.I):
            return n, False, t[:m.start()] + " , " + t[m.end():]
    if re.search(r"\b(?:doch\s+|wieder\s+)(?:mit\s+)?musik\b|\bmusik\s+(?:wieder\s+)?(?:an|rein|dazu)\b|^\W*(?:bitte\s+)?mit\s+musik\W*$", t, re.I):
        return None, False, t
    return None, None, t


# --- Schluss und Schrift: was monk immer tut und was es nicht kann ---------------------------
SCHLUSS = "Das mache ich immer: Am Ende wird das Bild schwarz und der Ton leise."
_BLENDET = r"\b(?:aus|ab)(?:zu)?(?:blend|fad)\w*|\b(?:aus|ab)ge(?:blend|fad)et\w*|\bfade[ -]?out\w*|\baus(?:zu)?kling\w*|\bausgeklungen|\bausklang"
_SCHWARZ = r"\b(?:ins?|im|zu|zum|nach|auf|über)\s+schwarze?[nms]?\b|\bschwarze[rnsm]?\s+(?:bild\w*|ende|schluss|abschluss)\b|\bschwarz\b|\bschwarzblenden?\b|\bdunkel\s+werden\b"
_HART = r"\babrupt\w*|\bhart\w*|\bplötzlich\w*|\bschlagartig\w*"
_AUF = r"\b(?:ein|auf)(?:zu)?(?:blend|fad)\w*|\b(?:ein|auf)ge(?:blend|fad)et\w*|\bfade[ -]?in\w*"
_DABEI = set("es das die der den dem des ein eine einen einer eines soll sollen sollte wird werden würde lassen lass lasst mach mache machen alles ganz ganze ganzes ganzen bild bilder bildschirm video videos film films ton musik lied song originalton und mit dann "
             "so schön ruhig sanft weich leise leiser leicht noch auch mal bitte einfach doch lieber man kann könnte könntest kannst du ich wir will möchte hätte gern gerne wäre gut ist sein komplett ins in im zu zum nach auf über am an gehen geht enden endet kommt kommen "
             "schnitt schluss ende abschluss finale outro anfang beginn start aus vom von wieder erst bis hin langsam langsamer länger kürzer schneller lang schnell nicht kein keine keinen ohne".split())


def bild_und_ton(t):
    """'Bild und Ton am Ende ausblenden' ist ein einziger Wunsch"""
    return re.sub(rf"\b(bild|video|ton|musik)\s+und\s+(?:(?:das|der|die|den)\s+)?(bild|ton|musik)\b(?=[^,.;!?\n]*(?:{_BLENDET}))", r"\1 \2", t, flags=re.I)


def schlussblende(s):
    """'am Ende ausblenden', 'am Ende abrupt', 'am Anfang einblenden': ein Satz, der das schon Eingebaute meint (Text), ein Wunsch, der nicht geht (Grund, A, B), sonst None. 'Am Ende schwarze Autos' ist ein Bild."""
    k = re.sub(r"\b(?:szene ~1|(?:die|der|das)?\s*letzte[nsr]?\s+(?:szene|bild))\b", " am ende ", s.lower()) if re.search(_BLENDET, s, re.I) else s.lower()
    ende, anfang = re.search(_END, k), re.search(_ANF, k)
    if ende:
        k = re.sub(r"\b(?:langsam|allmählich|immer|nach und nach) (?:leiser|dunkler)\b", "ausblenden", k)
    blende, schwarz, hart, auf = re.search(_BLENDET, k), re.search(_SCHWARZ, k), re.search(_HART, k), re.search(_AUF, k)
    weiss = re.search(r"\b(?:ins?\s+|nach\s+)?weiße?[ns]?\b|\bweißblende\b", k)
    if not (blende or auf and (anfang or schwarz) or ende and (schwarz or hart or weiss and weiss[0].endswith("blende")) or anfang and schwarz):
        return None
    rest = k
    for m in (_BLENDET, _SCHWARZ, _HART, _AUF, r"\bweißblende\b|\bweiße?[ns]?\b"):
        rest = re.sub(m, " ", rest)
    if [w for w in re.findall(r"\w+", re.sub(r"\d+(?:[.,]\d+)?|\bsekunden?\b", " ", rest)) if w not in _DABEI and zahl(w, True) is None]:
        return None
    if (auf or anfang) and not (ende and (schwarz or blende)):
        return "Einblenden am Anfang kann ich nicht. Das Video fängt sofort an, nur am Ende wird es schwarz.", "Anfang ruhiger", "Szene 1 länger"
    if hart and not blende and re.search(rf"\b{_NEG}\b", k):          # "am Ende nicht so abrupt"
        return SCHLUSS
    if hart or re.search(rf"\b{_NEG}\b", k):
        return "Ein hartes Ende gibt es bei mir nicht: Am Schluss wird das Bild immer schwarz und der Ton leise.", "Ende schneller", "die letzte Szene kürzer"
    if weiss:
        return "Am Ende kann ich nur nach Schwarz ausblenden, nicht nach Weiß. Das mache ich immer.", "am Ende ausblenden", "Ende ruhiger"
    if re.search(r"\d|\bsekunden?\b|\b(?:langsam\w*|länger|kürzer|schneller?|lang)\b", k):
        return "Am Ende blende ich immer kurz aus. Wie lange das dauert, kann ich nicht einstellen.", "am Ende ausblenden", "die letzte Szene länger"
    return SCHLUSS


_SCHRIFTORT = r"(?:am\s+(?:anfang|ende|schluss|beginn)|zu\s+beginn|zum\s+schluss)"
_SCHRIFTDING = r"\b(?:untertiteln?|titels?|überschrift|schriftzug|abspanns?|schrift|text)\b"
_FARBE = r"(?:hell|dunkel)?(?:weiß|schwarz|rot|gelb|blau|grün|orange|pink|rosa|lila|violett|grau|braun|golden|türkis)(?:e[nrsm]?)?"
_GESTALT = (rf"(?:{_FARBE}|(?:andere[nrsm]?|neue[nrsm]?)\s+(?:farbe|größe|stelle|position|schrift\w*)|(?:zu\s+)?(?:klein|groß|gross)(?:e[nrsm]?)?|klein(?:er|ere[nrsm]?)|größ(?:er|ere[nrsm]?)|riesig\w*|winzig\w*|fett\w*|dick\w*|dünn\w*|kursiv\w*|bunt\w*|farbig\w*|"
            r"(?:(?:nach|weiter|ganz|mehr)\s+)*(?:oben|unten|links|rechts|höher|tiefer)|(?:in\s+(?:der|die)\s+)?mitte|mittig|zentriert|lesbar\w*|leserlich\w*|länger|kürzer|zu\s+(?:lang|kurz)|später|früher)\b")
_ZWISCHEN = rf"(?:{_SCHRIFTORT}|bitte|soll\w*|muss|müssen|kann|können|könnte\w*|sind|ist|wäre\w*|mir|noch|etwas|ein|bisschen|viel|deutlich|ganz|sehr|lieber|besser|weiter|nicht|so|in|nach|mach\w*|mal|doch|auch|du)"
_SCHLUSSWORT = r"(?:\s+(?:machen|sein|werden|haben|schreiben|setzen|zeigen|stehen|lassen|anzeigen|bitte|ändern|gemacht|geht))*"
_SATZENDE = rf"(?=\s*(?:$|[,.;!?\n]|\d|(?:und|mit|ohne|hochkant|querformat|{_SCHRIFTORT})\b))"
SCHRIFTWUNSCH = re.compile(rf"(?:\b(?:mit|die|den|der|das|dem|in|eine[rnm]?|mach\w*|etwas|ein|bisschen|viel|sehr|bitte)\s+)*(?:"
                           rf"\b{_GESTALT}\s+{_SCHRIFTDING}(?:\s+{_SCHRIFTORT})?"
                           rf"|{_SCHRIFTDING}(?:\s+{_ZWISCHEN}){{0,7}}\s+{_GESTALT}"
                           rf"|\b(?:andere\s+|neue\s+)?schrift(?:art|größe|grösse|farbe)\b(?:\s+[\w-]+){{0,3}}?"
                           rf"){_SCHLUSSWORT}{_SATZENDE}", re.I)
_FREMDSPRACHE = re.compile(rf"\b(?:mit\s+)?(?:englisch|spanisch|französisch|italienisch|türkisch|russisch|polnisch|arabisch)\w*\s+untertiteln?\b|\buntertiteln?\s+(?:bitte\s+)?(?:auf|in)\s+(?:englisch|spanisch|französisch|italienisch|türkisch|russisch|polnisch|arabisch)\b", re.I)


SCHRIFT_FEST = "Größe, Farbe und Platz der Schrift kann ich nicht einstellen, das wähle ich passend zum Bild."


def schriftwunsch(s):
    """'Untertitel gelb', 'Text am Anfang kleiner' -> (Grund, A, B), sonst None. 'Titel Blaue Stunde' ist ein Titel, 'gelbe Schrift an der Wand' ein Bild."""
    from . import auftrag
    leer = lambda m: not auftrag._kern(s[:m.start()] + " " + s[m.end():])
    if (m := _FREMDSPRACHE.search(s)) and leer(m):
        return "Ich kann nicht übersetzen. Untertitel gibt es nur in der Sprache, die gesprochen wird.", "mit Untertiteln", "ohne Untertitel"
    if not (m := SCHRIFTWUNSCH.search(s)) or not leer(m):
        return None
    if re.search(r"untertitel", m[0], re.I):
        return "Größe, Farbe und Platz der Untertitel kann ich nicht einstellen.", "mit Untertiteln", "ohne Untertitel"
    grund = SCHRIFT_FEST
    if re.search(r"abspann", m[0], re.I):
        return grund, "ohne Abspann", "Titel weg"
    if f := re.fullmatch(rf"titel\s+({_FARBE})", s.strip(), re.I):
        return grund + " Oder soll der Titel so heißen?", f"Titel „{f[1]}“", "Titel weg"
    return grund, "ein anderer Titel", "Titel weg"


_AN = r"an|ein|einschalten|einblenden|anzeigen|anschalten|zeigen|rein|dazu|drunter|drauf|drin|aktivieren|hinzufügen|einfügen|sprache|gesprochene\w*|originalton|ton|wieder|haben|machen"


def untertitel(s):
    """(True, False oder None, übriger Text). None: Es geht um Untertitel, aber ob an oder aus, ist nicht klar."""
    m = re.search(r"(?:\b(?:mit|den|die|und|bitte)\s+)*\buntertiteln?\b", s, re.I)
    rest, k = s[:m.start()] + " , " + s[m.end():], s.lower()
    if re.search(r"\bnicht\s+(?:weg|raus|aus|entfern|lösch)", k):
        return None, rest
    weg = r"\b(?:ohne|keine?r?|weg\w*|raus\w*|aus|ausblend\w*|ausschalt\w*|abschalt\w*|entfern\w*|lösch\w*)\b|\bnicht\s+(?:mehr|nötig|anzeigen|einblenden|zeigen|haben)\b|\b(?:brauch\w*|will|möchte|mag)\b.*\bnicht\b"
    if re.search(weg, k):
        return False, " , ".join(re.split(weg, rest, flags=re.I))
    from . import auftrag
    ohne = re.sub(rf"\b(?:{_AN})\b", " ", rest, flags=re.I)
    return True if re.search(r"\bmit\b", m[0], re.I) or not auftrag._kern(re.sub(r"[,.;:!?]", " ", ohne)) else None, rest


# --- Änderungen nach der Vorschau --------------------------------------------------------
NR = r"szene (~?\d+(?:\+~?\d+)*)"          # ~1 = letzte, ~2 = vorletzte


def _nummern(s):
    """Nummern aus der einheitlichen Schreibweise 'szene 3+4+~1'. Letzte = -1."""
    return [-int(n[1:]) if n[0] == "~" else int(n) for m in re.finditer(NR, s, re.I) for n in m[1].split("+")]


JEDE = r"szene (\d+)%(\d+)(?:/(~?\d+(?:\+~?\d+)*))?"          # jede zweite: 2%2, alle ungeraden: 1%2, jede zweite außer Szene 4: 2%2/4
_LISTE = r"~?\d+(?:(?:\+|\s*,\s*(?:und\s+)?|\s+und\s+)~?\d+(?![\w%+.]|\s*(?:sek|min)))*"
_AUSSER = (r"\s*,?\s*(?:\b(?:aber|und|nur)\s+)*(?:\b(?:außer|ausser|bis\s+auf|nur\s+nicht|aber\s+nicht)\s+(?:die\s+|der\s+)?(?:szene\s+)?(?P<a>" + _LISTE + r")(?![\w%+])(?!\s*(?:sek|min))"
           r"|\bszene\s+(?P<b>~?\d+(?:\+~?\d+)*)\s+(?:aber\s+|bitte\s+)?nicht(?=\s*(?:$|[,.;!?\n])))")


def _jede_text(von, schritt):
    """2, 2 -> 'jede zweite Szene'"""
    if von != schritt:
        return "alle ungeraden Szenen"
    wort = next((w for w, n in ORDNUNG.items() if n == schritt and w not in ("siebent",)), None)
    return f"jede {wort}e Szene" if wort else f"jede {schritt}. Szene"


def _jede_einheitlich(t, ur):
    """'jede zweite Szene', 'jeden 3. Clip', 'alle geraden Szenen' -> 'Szene 2%2'. Wie viele das sind, weiß erst der Schnittplan. ur merkt sich den Wortlaut."""
    t = re.sub(r"(\d)%(?=\d)", r"\1 % ", t)          # die Schreibweise 2%2 gehört uns
    bild = r"(?:szenen?|bild|clip|einstellung|aufnahme)"
    n = rf"(?:{_ORD}|\d+(?:\.|-?te[nrs]?)?)"
    tun = r"(?:raus\w*|weg\w*|austausch\w*|tausch\w*|ersetz\w*|lösch\w*|entfern\w*)"

    def zahl_(w):
        k = int(re.match(r"\d+", w)[0]) if w[0].isdigit() else ordnungszahl(w)
        return k if k and k > 1 else None

    def um(m, von=None, schritt=None):
        schritt = schritt or zahl_(m[1])
        if not schritt:
            return m[0]
        ur.setdefault(f"{von or schritt}%{schritt}", m[0])
        return f"Szene \x02{von or schritt}%{schritt}"        # das Zeichen schützt vor den Regeln für einzelne Nummern
    t = re.sub(rf"\bjede[nrsm]?\s+({n})\s+{bild}\b", um, t, flags=re.I)
    t = re.sub(rf"\bjede[nrsm]?\s+({n})(?=\s+(?:bitte\s+|kann\s+|soll\s+)*{tun}\b)", um, t, flags=re.I)
    return re.sub(r"\b(?:alle|die|jede)\s+(un)?gerade[n]?\s+(?:szenen?|bilder|clips|nummern)\b", lambda m: um(m, 1 if m[1] else 2, 2), t, flags=re.I)


def _nimm_aus(t):
    """'Szene 2 bis 6 raus außer 4', 'jede zweite Szene raus, aber Szene 4 nicht': Was ausgenommen ist, darf nicht mit weg."""
    def um(m):
        ohne = "+".join(re.findall(r"~?\d+", m["a"] or m["b"]))
        if "%" in m["liste"]:
            return f"{m['liste']}/{ohne}{m['tun']}"
        alle, weg = m["liste"].split()[1].split("+"), ohne.split("+")
        return f"Szene {'+'.join(x for x in alle if x not in weg)}{m['tun']}" if set(weg) < set(alle) else m[0]
    return re.sub(rf"(?P<liste>\bszene (?:\d+%\d+|~?\d+(?:\+~?\d+)+))(?![\d%+/])(?P<tun>(?:(?!szene)[^,;.!?\n])*?){_AUSSER}", um, t, flags=re.I)


def _szenen_einheitlich(t, ur=None):
    """'die Szenen drei bis fünf', 'die vierte Szene', '3-6 raus' -> 'szene 3+4+5 ...'"""
    z = r"(?:\d+|" + "|".join(sorted((w for w in [*map(str, _EINER), *_ZEHNER.values(), "eins", "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn"]
                                      + [f"{e}und{w}" for w in _ZEHNER.values() for e in _EINER if e] if w and w != "ein"), key=len, reverse=True)) + r")(?![\wäöüß])"
    zeichen = lambda n: f"~{-n}" if n < 0 else str(n)
    vz = lambda s: int(zahl(s))

    def liste(s, wert):
        teile, aus = re.split(r"\s*(,|\bund\b|&|\+|\bbis\b|-|–)\s*", s.strip(), flags=re.I), []
        for i in range(0, len(teile), 2):
            n = wert(re.sub(r"^(?:zu[mr]?\s+)?(?:(?:die|der|das|szene)\s+)*", "", teile[i], flags=re.I))
            if i and teile[i - 1].lower() in ("bis", "-", "–") and 0 < aus[-1] < n <= aus[-1] + 200:
                aus += range(aus[-1] + 1, n + 1)
            else:
                aus.append(n)
        return "Szene " + "+".join(map(zeichen, aus))
    bild = r"(?:szenen?|bild(?:er)?|clips?|einstellung(?:en)?|aufnahmen?)"
    t = _jede_einheitlich(t, {} if ur is None else ur)
    t = re.sub(rf"\b(szenen?|nummern?|nr\.?|clips?)\s+(?:nummern?\s+|nr\.?\s*)?(?={z})", "Szene ", t, flags=re.I)
    t = re.sub(rf"\b(?:die|den|der)\s+(erst|letzt)en\s+(beiden|{z})(?:\s+{bild})?(?![\wäöüß])(?!\s*(?:sek|min))", lambda m: "Szene " + "+".join(
        zeichen(k) for k in ((lambda n: range(1, n + 1) if m[1].lower() == "erst" else range(-n, 0))(2 if m[2].lower() == "beiden" else vz(m[2])))), t, flags=re.I)
    o = rf"(?:{_ORD}|\d+\.)"
    kette = rf"{o}(?:\s*(?:,|\bund\b|\bbis\b)\s*(?:zu[mr]?\s+)?(?:(?:die|der|das)\s+)?{o})*"
    t = re.sub(rf"(?<![\w]){'(?:(?:die|der|das|den|dem)[ ]+)?'}({kette})\s+{bild}\b", lambda m: liste(m[1], ordnungszahl), t, flags=re.I)
    tun = r"(?:raus|weg|kann|soll|bitte|austausch\w*|tausch\w*|ersetz\w*|gefällt|ist|passt|rausnehmen|lösch\w*|entfern\w*)"
    t = re.sub(rf"\b(?:die|der|das)\s+({kette})(?=\s+{tun}\b)", lambda m: liste(m[1], ordnungszahl), t, flags=re.I)
    t = re.sub(rf"\b((?:ver)?tausche?n?|wechsle?)\s+(?:die\s+)?({z})\s+(?:und|mit)\s+(?:die\s+|der\s+)?({z})(?!\s*(?:sek|min))", lambda m: f"{m[1]} Szene {vz(m[2])}+{vz(m[3])}", t, flags=re.I)
    for _ in range(4):
        t, n = re.subn(rf"(?<!vor )(?<!nach )(?<!hinter )\b(szene\s+{z}(?:\s*(?:,|\bund\b|\bbis\b|&|\+|-|–)\s*{z})*)\s*(,|\bund\b|&|\bbis\b)\s*(?:die\s+|der\s+)?szene\s+(?={z})", r"\1 \2 ", t, flags=re.I)
        if not n:
            break
    t = re.sub(rf"\bszene\s+({z}(?:\s*(?:,|\bund\b|&|\+|\bbis\b|-|–)\s*{z})*)(?!\s*(?:sek|min))", lambda m: liste(m[1], vz), t, flags=re.I)
    t = re.sub(rf"(^|[,.;!]\s*|\b(?:und|aber|die|der|das|nimm|nehme?|mach|schmeiß|wirf|hau|tausche?|lösche?)\s+)({z}(?:\s*(?:,|\bund\b|\bbis\b|-|–)\s*(?:die\s+)?{z})*)(?=\s+(?:kann\s+|soll\s+|muss\s+|bitte\s+)*(?:raus|weg|austausch\w*|rausnehmen|lösch\w*|entfern\w*)\b)",
               lambda m: re.sub(r"\b(?:die|der|das)\s+$", "", m[1], flags=re.I) + liste(m[2], vz), t, flags=re.I)
    def usw(m):             # "Szene 2, 4, 6 und so weiter"
        n = [int(x) for x in m[1].split("+")]
        s = n[1] - n[0]
        if s < 2 or n[0] not in (s, s - 1) or s > 2 and n[0] != s or n != list(range(n[0], n[-1] + 1, s)):
            return m[0]
        ur.setdefault(f"{n[0]}%{s}", _jede_text(n[0], s))
        return f"Szene {n[0]}%{s}"
    ur = {} if ur is None else ur
    t = re.sub(r"\bszene (\d+(?:\+\d+)+)\s*,?\s*(?:usw\b\.?|etc\b\.?|und\s+so\s+weiter\b)", usw, t, flags=re.I)
    return _nimm_aus(t.replace("\x02", ""))


_WEG = r"\b(?:raus\w*|weg\w*|entfern\w*|lösch\w*|austausch\w*|tausch\w*|ersetz\w*|änder\w*|andere[sr]?|anders|doof\w*|blöd\w*|schlecht\w*|hässlich\w*|doppelt\w*|unscharf\w*|verwackelt\w*|langweilig\w*|nervt|stört|schneid\w* raus|verschwinden)\b"
_RAUS = r"\b(?:raus\w*|weg\w*|entfern\w*|lösch\w*|streich\w*|verschwinden)\b"        # entfernen, das Video wird kürzer
_UNNOETIG = r"\b(?:brauch\w*|will|möchte|muss)\b[^,]*\bnicht\b(?! mehr so)|\bnicht\s+(?:gebraucht|nötig)|\b(?:unnötig|überflüssig)\b"
_ANDERS = r"\b(?:austausch\w*|tausch\w*|ersetz\w*|änder\w*|andere[sr]?|anders)\b"
_LOBWORT = r"\b(?:behalt\w*|bleib\w*|lass\w*|gefällt|gut|super|toll|passt|schön|stark|klasse|perfekt|mag|geil|drin|liebe)\b"
_HOCH = r"schneller|flotter|dynamischer|zackiger|knackiger|kürzere|mehr (?:tempo|schnitte|power|action|schwung)|zu (?:langsam|lahm|ruhig|träge)|lahm\b|langweilig|zieht sich|nicht so (?:langsam|lahm|ruhig|träge)"
_RUNTER = r"ruhiger|langsamer|gemütlicher|entspannter|sanfter|längere|weniger (?:schnitte|hektik|hektisch|schnell|wild|tempo)|zu (?:schnell|hektisch|wild|viele schnitte)|nicht (?:ganz )?(?:so|zu) (?:schnell|hektisch|wild)|hektisch"
_ANF, _END = r"\b(?:anfang\w*|beginn|einstieg|intro|start)\b", r"\b(?:ende|schluss|finale|outro)\b"
LEER = {"weg": [], "raus": [], "laengen": [], "schieben": [], "tausche": [], "platz": [], "behalten": [], "tempo": None, "anfang_tempo": None, "ende_tempo": None, "titel": None, "abspann": None, "stil": None, "filter": [], "filter_weg": [], "pegel": None,
        "uebergang": None, "effekt": [], "szene_wo": [], "laenge": None, "neu": False, "felder": {}, "jede": [], "schon": [], "offen": [], "rat": {}, "klar": []}
# jede: Sätze wie "jede zweite Szene raus", solange die Szenenzahl nicht bekannt ist. schon: Hinweise auf das, was monk ohnehin tut
NEUTRAL = ("eine Szene austauschen", "alles ruhiger")


def verstanden(e):
    return any(v not in (None, [], {}, False) for k, v in e.items() if k not in ("offen", "rat", "klar"))


def nenne(nrs):
    """[3, 4, -1] -> 'Szene 3 und 4 und die letzte Szene'"""
    normal, hinten = [str(n) for n in nrs if n > 0], [{-1: "die letzte Szene", -2: "die vorletzte Szene"}.get(n, f"Szene {n}") for n in nrs if n < 0]
    teile = (["Szene " + (", ".join(normal[:-1]) + " und " + normal[-1] if len(normal) > 1 else normal[0])] if normal else []) + hinten
    return " und ".join(teile)


def lesbar(s):
    """Einheitliche Schreibweise wieder als normaler Satz: 'Szene 3+4 raus' -> 'Szene 3 und 4 raus'"""
    return re.sub(NR, lambda m: nenne(_nummern(m[0])), s, flags=re.I)


def _rat(s):
    """Zu einem unklaren Wunsch: (Grund oder None, Vorschlag A, Vorschlag B). Vorschläge sind selbst wieder verständliche Sätze."""
    k, n = s.lower(), re.search(NR, s, re.I)
    sz = nenne(_nummern(n[0])) if n else None
    tausch = f"{sz} austauschen" if n else NEUTRAL[0]
    if n:
        if re.search(r"dunkel|finster", k):
            return None, f"{sz} heller", tausch
        if re.search(r"\bhell\b|grell|überbelichtet", k):
            return None, f"{sz} dunkler", tausch
        if re.search(r"länger|kürzer|zu lang|zu kurz|kurz|lang\b", k):
            return None, f"{sz} {'länger' if re.search(r'länger|zu kurz', k) else 'kürzer'}", tausch
        if re.search(_HOCH + "|schnell|langsam|" + _RUNTER, k):
            schnell = re.search(r"schneller|flotter|zu langsam|lahm", k)
            return "Das Schnitttempo gilt fürs ganze Video, nicht für eine Szene.", f"{sz} in {'Zeitraffer' if schnell else 'Zeitlupe'}", "alles schneller" if schnell else "alles ruhiger"
        if re.search(r"\bab szene|\bbis szene", k):
            return "Ganze Abschnitte kann ich nicht auf einmal ändern.", tausch, "alles kürzer"
        if re.search(r"nach vorne?|nach hinten|\ban den\b|\bans\b|verschieb|vor szene|nach szene|zwischen|zu (?:früh|spät)", k):
            eins = _nummern(n[0])[0]
            return "Wohin genau?", f"{nenne([eins])} an den Anfang", f"{nenne([eins])} ans Ende"
        return None, tausch, f"{sz} heller"
    if re.search(r"lautst|leiser|lauter|\bleise\b|\blaut\b", k):
        return "Was soll lauter oder leiser werden?", *(("Musik lauter", "Originalton lauter") if re.search(r"lauter|zu leise", k) else ("Musik leiser", "Originalton leiser"))
    if re.search(r"untertitel", k):
        return None, "mit Untertiteln", "ohne Untertitel"
    if re.search(r"titel|schrift|\btext\b", k):
        gestalt = re.search(r"klein|groß|größ|gross|farbe|oben|unten|länger|kürzer|später|früher|schriftart|bunt|dick|dünn", k)
        return "Größe, Farbe und Platz der Schrift kann ich nicht einstellen, das wähle ich passend zum Bild." if gestalt else None, "ein anderer Titel", "Titel weg"
    if re.search(r"abspann", k):
        return None, "ohne Abspann", "Titel weg"
    if re.search(_BLENDET, k):
        return "Ausblenden kann ich nur am Ende des Videos. Das mache ich immer.", "Ende ruhiger", NEUTRAL[0]
    if re.search(r"hdr|\b8k\b", k):
        return "HDR und 8K kann ich nicht ausgeben.", "in 4K", "in Full HD"
    if re.search(r"hochkant|quer|format", k):
        return None, "hochkant", "Querformat"
    if re.search(r"überg|blende|schnitt(?:e|en)?\b", k):
        return None, "weiche Übergänge", "harte Schnitte"
    if re.search(r"musik|song|lied|\bton\b", k):
        return None, "andere Musik", "ohne Musik"
    if re.search(r"zeitlupe|zeitraffer|rückwärts|standbild", k):
        return "Solche Effekte gebe ich nur einzelnen Szenen.", "das Ende in Zeitlupe", "alles ruhiger"
    if m := re.match(r"(?:etwas |bisschen |noch |viel )*mehr (?:von (?:der|den|dem) )?(.+)", s.strip(), re.I):
        if (motiv := _motiv(m[1])) and not re.search(r"farb|kontrast|licht|korn", k):
            return None, f"am Ende {motiv}", NEUTRAL[0]
    if re.search(r"dunkel|hell|farb|bunt|grau|blass|kontrast|look|stimmung|filter|korn", k):
        return None, "wärmer", "heller"
    if re.search(_ANF, k):
        return None, "Anfang schneller", "Anfang ruhiger"
    if re.search(_END, k):
        return None, "Ende schneller", "Ende ruhiger"
    if m := re.fullmatch(r"\W*(\d+)\W*", k):
        return None, f"{m[1]} Sekunden lang", f"Szene {m[1]} austauschen"
    if re.search(r"\blang|\bkurz|länge|kürz", k):
        return None, "kürzer", "länger"
    if re.search(r"tempo|schnell|langsam|hektisch|ruhig", k):
        return None, "alles schneller", "alles ruhiger"
    if re.search(_RAUS, k) and not re.search(rf"\b(?:{_SZENENWORT}|damit|alles?)\b", k) and _motiv(re.sub(_RAUS, " ", s, flags=re.I)):
        return "Aus einem Bild kann ich nichts entfernen, ich kann nur ganze Szenen ändern.", *NEUTRAL
    return None, *NEUTRAL


def _tempo(k, hoch):
    f = 1.4 if hoch else .65
    if re.search(r"\b(?:viel|deutlich|wesentlich)\b(?! (?:zu|mehr))", k):
        return 1.7 if hoch else .5
    return (1.2 if hoch else .8) if re.search(r"\b(?:bisschen|etwas|leicht|minimal|tick)\b|nicht (?:ganz )?(?:so|zu) ", k) else f


def _szenenlaenge(k):
    """"etwas länger", "zwei Sekunden kürzer", "auf 3 Sekunden", "zu lang" -> ("mal"|"um"|"auf", Wert), None oder False für eine Verneinung"""
    k = re.sub(NR, " ", k, flags=re.I)
    z = _zeiten(k)
    mehr = re.search(r"\blänger\b|\bzu kurz\b|\bverlänger\w*|\bstrecke?n?\b|\bmehr zeit\b", k)
    weniger = re.search(r"\bkürzer\b|\bzu lang\w*\b(?!sam)|\bkürzen\b|\bkürze?\b|\bverkürze?n?\b|\bnicht (?:so|ganz so) lang\w*\b|\bzieht sich\b", k)
    if not (mehr or weniger):
        allein = len(z) == 1 and not re.sub(r"\b(?:bitte|nur|genau|etwa|ca)\b|\W", "", k[:z[0][0]] + k[z[0][1]:])
        return ("auf", z[0][2]) if allein or len(z) == 1 and re.search(r"\b(?:lang|dauer\w*|auf|soll|nur|mach|zeig\w*|stehen)\b", k) else ("mal", .5) if re.search(r"\bhalb so lang", k) else ("mal", 2) if re.search(r"\b(?:doppelt|zweimal) so lang", k) else None
    if re.search(r"\bnicht\s+(?:\w+\s+)?(?:länger|kürzer|kürzen|verlängern)\b", k):
        return False
    if z:
        return ("auf", z[0][2]) if re.search(r"\bauf\b", k) else ("um", z[0][2] * (1 if mehr else -1))
    f = 1.25 if re.search(r"\b(?:bisschen|etwas|leicht|minimal|tick|bissl|wenig)\b", k) else 2 if re.search(r"\b(?:viel|deutlich|wesentlich)\b", k) else 1.5
    return "mal", f if mehr else 1 / f


_SZENENWORT = r"(?:clips?|szenen?|bild(?:er)?|aufnahmen?|einstellung(?:en)?|stellen?|videos?|dinge?|sachen?)"
_TUWORT = (r"(?:raus\w*|weg\w*|entfern\w*|lösch\w*|streich\w*|verschwinden|schneid\w*|nimm|nehm\w*|mach\w*|hau\w*|schmeiß\w*|wirf|werf\w*|tu|tun|kann\w*|könn\w*|soll\w*|muss|müss\w*|will|möcht\w*|brauch\w*|lass\w*|retuschier\w*|radier\w*|nicht|kein\w*|ohne|"
           r"sehen|unbedingt|komplett|getrost|ruhig|sofort|mehr|doof\w*|blöd\w*|schlecht\w*|hässlich\w*|langweilig\w*|unscharf\w*|verwackelt\w*|doppelt\w*|unnötig|überflüssig|nötig|gebraucht|gefällt|passt|gut|schön|werden|gehört|dort|drin|drauf|sie|dieser?|~?\d+)")


def _aus_dem_bild(s, frei, nrs, e):
    """'das Auto in Szene 4 weg': Aus einem Bild kann monk nichts entfernen. Liefert (Grund, A, B), True oder None, wenn die ganze Szene gemeint ist."""
    from . import auftrag, effekte as ef
    m = re.search(NR, s, re.I)
    davor, danach, sz = s[:m.start()], re.sub(NR, " ", s[m.end():], flags=re.I), nenne(nrs)
    if any(ef.im_text(tab, frei)[0] for tab in (ef.SZENENEFFEKT, ef.FILTER, ef.UEBERGANG)) or re.search(r"\b(?:ab|bis|nach|vor|zwischen)\s+$", davor, re.I):
        return None
    drin = re.search(r"\b(?:in|aus|bei|von|auf|für)\s+(?:der\s+|dieser\s+)?$", davor, re.I)
    if drin:
        text = davor[:drin.start()] + " " + danach
        if re.match(rf"\W*(?:{_TUWORT}\s+|(?:bitte|mal|den|die|das|dem|der|ganzen?|ganzes?|diese[nsr]?)\s+)*{_SZENENWORT}\b(?=\s*(?:$|(?:mit|wo|von|vom|{_TUWORT})\b))", text, re.I):
            return None             # "den Clip mit dem Auto in Szene 4 raus"
    elif x := re.search(r"\b(?:ohne|kein\w*)\b(.*)", danach, re.I) or re.match(r"\s*:(.*)", danach) or re.match(r"\s*((?:den|das|die|der|dem|diese\w*|ein\w*|alle|mein\w*)\s+(?!(?:mit|wo|von|vom|in|auf|an|aus)\b).*)", danach, re.I) \
            or re.search(r"\b((?:den|das|ein|einen|diesen|dieses|meinen?)\s+[^,]+)$", davor, re.I):
        text = x[1]
    else:
        return None                 # "Szene 4 mit dem Auto raus"
    text = re.sub(rf"\b{_TUWORT}(?!\w)", " ", text, flags=re.I)
    if re.search(r"\b(?:nummern?|szenennummern?)\b", text, re.I):
        return "Die Nummern stehen nur in der Vorschau, im fertigen Video sind sie weg.", f"{sz} austauschen", f"{sz} raus"
    if re.search(r"\b(?:anfang|ende|schluss|hälfte|sekunden?|stück|rest|teil)\b", text, re.I) and not auftrag._kern(re.sub(r"\b(?:hälfte|stück|rest|teil|erste[nsr]?|letzte[nsr]?|vordere[nsr]?|hintere[nsr]?|von)\b", " ", text, flags=re.I)):
        return "Ein Stück aus einer Szene herausschneiden kann ich nicht, sie aber kürzer machen.", f"{sz} kürzer", f"{sz} austauschen"
    kern = auftrag._kern(text)
    if re.search(r"\b(?:originalton|o-ton|ton|stimmen?|geräusche?|sprache|gerede|musik|lied|song)\b", text, re.I):
        return "Den Ton kann ich nur im ganzen Video ausschalten, nicht in einer einzelnen Szene.", *(("ohne Musik", "Musik leiser") if re.search(r"musik|lied|song", text, re.I) else ("ohne Originalton", "Originalton leiser"))
    if m := re.search(r"\b(untertitel|titel|abspann|überschrift|schriftzug|schrift|text)\w*\b", text, re.I):
        return "Schrift kann ich nicht nur in einer einzelnen Szene entfernen.", {"untertitel": "ohne Untertitel", "abspann": "ohne Abspann"}.get(m[1].lower(), "Titel weg"), f"{sz} austauschen"
    if not kern and re.search(r"\beffekte?\b", text, re.I):
        e["effekt"] += [(n, None) for n in nrs]
        return True
    if re.fullmatch(r"farbfilter", kern, re.I) or not kern and re.search(r"\b(?:filter|look|farben?)\b", text, re.I):
        return f"Welcher Filter soll dort weg? Sag zum Beispiel: {sz} ohne Schwarzweiß.", "ohne Filter", f"{sz} austauschen"
    return ("Aus einem Bild kann ich nichts entfernen, ich kann nur die ganze Szene ändern.", f"{sz} austauschen", f"{sz} raus") if kern else None


def _klausel(s, e, lieder):
    """Ein Teilsatz. Trägt Verstandenes in e ein und liefert True, sonst False oder (Grund, A, B)."""
    import copy
    from . import auftrag, effekte as ef, formate
    k = s.lower().strip()
    frei = re.sub(rf"(?:\b(?:bei|in|für|an|von)\s+(?:der\s+)?)?{NR}", " ", s, flags=re.I)
    nrs = [] if re.search(r"\bjede[nrsm]?\s+szene\s+\d+\s*(?:s|sek\w*|min\w*)\b", k) else _nummern(s)         # "jede Szene 3 Sekunden"
    if re.match(r"(?:warum|wieso|weshalb|wie (?:lang|viele?|hoch)|ist (?:das|es|der|die)|hat (?:das|es)|sind)\b", k):
        return False
    if r := schriftwunsch(frei if nrs else s) or (schlussblende(s) if not nrs or nrs == [-1] and re.search(_BLENDET, k) else None):
        if isinstance(r, tuple):
            return r
        e["schon"].append(r)
        return True
    if not nrs and (g := auftrag.ausgabe(s)[0]):
        e["felder"]["ausgabe"] = g
        return True
    # --- Seitenverhältnis und Bildrate: vor der Länge, damit "30 Sekunden in 4:5" beides ändert
    if not nrs and (z := auftrag.zwei_formate(s)):
        return "Ein Video hat immer nur ein Format. Das andere geht danach als eigene Fassung.", *(f"Format {f}" for f in z[1][:2])
    r = formate.bildrate(s)
    v = formate.verhaeltnis(r.rest)
    if nrs and (v.fmt or r.fps) and not re.search(r"[^\W\d_]{4,}", re.sub(NR, "", v.rest, flags=re.I)):
        return "Format und Bildrate gelten immer fürs ganze Video.", f"Format {v.fmt}" if v.fmt else f"mit {r.fps} fps", f"{nrs[0]} austauschen"
    if not nrs and not re.fullmatch(r"\W*(?:titel|abspann)\W*", v.rest, re.I):
        if v.fremd or r.fremd:
            return formate.rat(v, r, s)
        if v.fmt or r.fps:
            gilt = {x: y for x, y in (("format", v.fmt), ("fps", r.fps)) if y}
            rest = " ".join(re.sub(rf"^(?:\W|\b(?:{_NEBENBEI})\b)+|\W+$", "", v.rest, flags=re.I).split())
            if len(rest) > 2 and _klausel(rest, e, lieder) is not True and _fremd(rest, r"video|film|clip|ganze?s?|instagram|insta|facebook|wäre|besser|schöner|können|probier\w*|teste?n?|änder\w*|wechs\w*|umwandeln|umstellen|ausgeben|exportier\w*|version|fassung|variante|statt|größe|zu|von|auf"):
                satz = f"Format {v.fmt}" if v.fmt else f"mit {r.fps} fps"
                return f"{'Das Format' if v.fmt else 'Die Bildrate'} geht, aber „{lesbar(rest)}“ verstehe ich dabei nicht.", satz, "eine Szene austauschen"
            e["felder"].update(gilt)
            return True
    # --- welches Material überhaupt vorkommen darf
    if not nrs:
        from . import bibliothek as bib
        if x := bib.falsches_datum(s):
            return f"Den {x} gibt es nicht.", *NEUTRAL
        if re.search(r"\bwieder\b.*\bwie\s+(?:\w+\s+)?(?:anfang|vorher|davor|zuerst|zuvor|vorhin)\b|\bwie\s+(?:am\s+anfang|vorher|vorhin|zuvor)\b.*\bwar", k):
            return "Für eine frühere Fassung sag „zurück“, sobald ich frage, was anders werden soll.", *NEUTRAL
        if re.search(r"\bauswahl\s+(?:weg|aufheben|raus|zurücksetzen)|\bwieder\s+(?:alles|alle|das ganze|das gesamte)(?:\s+(?:material|clips|videos|aufnahmen|tage|szenen))?(?:\s+(?:nehmen|benutzen|verwenden|erlauben))?$|\balles\s+material\b|\balle\s+clips\s+(?:nehmen|benutzen|verwenden|erlauben)", k):
            e["felder"].update(nur=[], ohne=[])
            return True
        if (m := re.search(r"\bnicht\s+(?:mehr\s+)?(?:bloß\s+)?nur\s+(.+)", s, re.I)) and (f := bib.deute(m[1], streng=True))[0] and not f[1]:
            e["felder"]["nur"] = []
            return True
        if re.fullmatch(r"(?:(?:bitte|auch|noch|mit|die|den|meine[nm]?|nimm|bau|wieder)\s+)*(?:fotos|bilder vom handy)(?:\s+(?:auch|mit|dazu|rein|ein|einbauen|nehmen|verwenden|bitte))*", k):
            e["felder"]["fotos"] = True
            return True
        art, rest = bib.fotowunsch(s)
        if art is not None and not _fremd(rest, r"dafür|wieder|nehmen"):
            e["felder"].update({"fotos": bool(art)}, **({"nur": [{"art": "eigenschaft", "wert": "foto"}]} if art == "nur" else {}))
            return True
        nur, ohne, rest = bib.wuensche(re.sub(r"\b(nur|keine?[nrsm]?)\s+(?:noch\s+)?", r"\1 ", re.sub(r"\s+(?:mehr|bitte|nehmen|benutzen|verwenden)\s*$", "", s, flags=re.I), flags=re.I))
        if (nur or ohne) and not re.sub(rf"\b(?:{_NEBENBEI})\b|[\s,.]", "", rest, flags=re.I):
            e["felder"].update({x: y for x, y in (("nur", nur), ("ohne", ohne)) if y})
            if any(x == {"art": "eigenschaft", "wert": "foto"} for x in nur):
                e["felder"]["fotos"] = True
            return True
    # --- mit Szenennummer
    if nrs:
        if re.search(r"\bjede[nrsm]? szene", k):
            if len(nrs) > 1 and min(nrs) > 1:           # "jede zweite und dritte Szene"
                return "Das ist mir zu viel auf einmal.", *(f"{_jede_text(n, n)} {'raus' if re.search(_RAUS, k) else 'austauschen'}" for n in nrs[:2])
            return None, f"{nenne(nrs)} austauschen", f"{nenne(nrs)} raus"          # "jede letzte Szene"
        if re.search(r"\btausch|\bvertausch", k) and len(nrs) == 2 and not re.search(r"austausch|ersetz|\baus$|gegen etwas|durch", k):
            e["platz"].append(tuple(nrs))
            return True
        if m := re.search(rf"\b(?:statt|anstelle(?:\s+von)?|anstatt)\s+(?:der\s+)?{NR}\s*(.*)", s, re.I) or re.search(rf"{NR}\s*(?:bitte\s+|lieber\s+)?(?:durch|gegen)\s+(.*)", s, re.I) \
                or re.search(rf"\b(?:tausch\w*|ersetz\w*)\s+{NR}\s+(?:durch|gegen|mit)\s+(.*)", s, re.I):
            motiv = _motiv(m[2])
            if motiv is None and m[2].strip():
                e["weg"] += nrs
                return True
            if motiv:
                e["tausche"] += [(n, motiv) for n in nrs]
                return True
            return False
        nein = re.search(r"\b(?:nicht|kein\w*|nie|ohne)\b", k)
        ort = re.search(r"\b(ab|bis|nach|vor|zwischen|von)\s+szene", k)
        if not ort and not ef.im_text(ef.SZENENEFFEKT, frei)[0] and (l := _szenenlaenge(k)) is not None:
            if l is False:
                return False
            e["laengen"] += [(n, *l) for n in nrs]
            return True
        fest = r"(?:raus\w*|weg\w*|entfern\w*|lösch\w*|austausch\w*|tausch\w*|ersetz\w*|änder\w*|anfass\w*|anrühr\w*|anders|schlecht\w*|doof|verkehrt|übel|langweilig)"
        if re.search(rf"\bnicht\s+(?:mehr\s+|wieder\s+|so\s+|an)?{fest}\b", k) or re.search(r"\bbleib\w*\b|\bbehalt\w*\b|\blass\w*\s+(?:so|drin|sie|die|wie)\b|\b(?:drin|so)\s*lass\w*", k) and not nein and not re.search(r"\braus|\bweg\b", k):
            e["behalten"] += nrs
            return True
        ue, _ = ef.im_text(ef.UEBERGANG, frei)
        hart = re.search(r"hart\w* (?:schnitt|übergang)|(?:keine?n?|ohne) (?:übergang|blende|überblend)|\b(?:übergang|überblendung|blende)\b.*\b(?:weg|raus)\b", k)
        if ue or hart:
            ziel = [nrs[-1]] if ort and ort[1] == "zwischen" else [n + 1 for n in nrs] if ort and ort[1] == "nach" else nrs
            if nein and not hart or len(ziel) > 1:
                return False
            e["uebergang"] = (ziel[0], "schnitt" if hart else ue[0])
            return True
        if re.search(rf"{_BLENDET}|{_AUF}", k):
            return "Einzelne Szenen kann ich nicht ausblenden. Nur ganz am Ende wird das Bild immer schwarz.", f"{nenne(nrs)} raus", f"{nenne(nrs)} austauschen"
        if re.search(_RAUS, k) and not re.search(_ANDERS, k) or re.search(_UNNOETIG, k) or re.search(r"\b(?:ohne|kein\w*)\b", k):
            if r := _aus_dem_bild(s, frei, nrs, e):
                return r
        if len(nrs) == 1 and (m := re.search(r"\b(?:(an den anfang|ganz nach vorne?|als erste[sr]?|am anfang|zuerst)|(ans ende|an den schluss|an das ende|ganz nach hinten|als letzte[sr]?|am (?:ende|schluss)|zum schluss|zuletzt))\b", k)) and not nein and not re.search(r"schneid|abgeschnitten|kürz|ruckel|wackel|\b(?:anfang|ende|schluss) (?:von|der|in) (?:der )?szene", k):
            e["schieben"].append((nrs[0], "anfang" if m[1] else "ende", None))
            return True
        if len(nrs) == 2 and (m := re.search(rf"{NR}\s+(?:(?:bitte|lieber|soll|sollte|muss|kommt|gehört|noch|direkt|gleich)\s+)*(vor|nach|hinter)\s+(?:die\s+)?{NR}\s*(?:schieb\w*|verschieb\w*|setzen|stellen|packen|kommen|legen|ziehen|zeigen|haben)?\W*$", k)) and not nein:
            e["schieben"].append((nrs[0], "vor" if m[2] == "vor" else "nach", nrs[1]))
            return True
        if ort:
            return False
        if re.search(_UNNOETIG, k) and not re.search(_ANDERS, k):
            e["raus"] += nrs
            return True
        if re.search(r"(?:gefällt|passt|mag|gut|schön|stimmt|will|brauch\w*|muss|möchte)\b[^,]*\bnicht\b|\bnicht\s+(?:so\s+)?(?:gut|schön|toll|passend|mein ding|sein|gebraucht|nötig)", k):
            e["weg"] += nrs
            return True
        eff, rest = ef.im_text(ef.SZENENEFFEKT, frei)
        if eff:
            e["effekt"] += [(n, None if nein or re.search(r"\b(?:weg|raus|aus)\b", rest.lower()) else eff[0]) for n in nrs]
            return True
        if re.search(r"\b(?:normal\w*|ohne effekt)\b", k) and not re.search(_WEG, k):
            e["effekt"] += [(n, None) for n in nrs]
            return True
        if g := _gegenteil(k):
            e["filter"] += [(n, g, .4) for n in nrs]
            return True
        if (f := ef.im_text(ef.FILTER, frei)[0]) and (nein or re.search(r"\b(?:weg|raus|wieder|weniger)\b", k)) or re.search(r"wieder (?:in )?farb|\bin farbe\b", k):
            e["filter_weg"] += [(n, x) for n in nrs for x in f or ["schwarzweiss"]]
            return True
        if nein:
            return False
        if re.search(_WEG, k):
            e["raus" if re.search(_RAUS, k) and not re.search(_ANDERS, k) else "weg"] += nrs
            return True
        if f:
            e["filter"] += [(n, x, .5) for n in nrs for x in f]
            return True
        a = auftrag.regeln(frei)
        if a["stil"]:
            return "Einen Stil gebe ich nur dem ganzen Video.", f"im Stil {a['stil']}", f"{nenne(nrs)} austauschen"
        if re.search(r"schneller|langsamer|ruhiger|flotter|länger|kürzer|zu (?:schnell|langsam|lang|kurz|ruhig|hektisch)|dunkel|\bhell\b|nach vorn|nach hinten|\ban den\b|\bans\b|verschieb|leiser|lauter", k):
            return False
        if re.search(_LOBWORT, k) and not _motiv(re.sub(_LOBWORT, " ", frei, flags=re.I)):
            e["behalten"] += nrs
            return True
        if re.search(r"\bzu \w+\s*$", k):
            return False
        if re.search(r"szene [\d+~]+ (?:ist|sind|war|steht|stehen|sieht man|gibt es)\b", k) and not re.search(r"lieber|soll", k):
            return False            # "in Szene 4 ist ein Auto" beschreibt nur
        motiv = _motiv(re.sub(r"^\W*(?:bitte|soll\w*|zeig\w*|lieber|kommt|kommen|nimm|will|möchte|ich)\b", " ", frei.replace(":", " "), flags=re.I))
        if motiv and re.search(r"\b(?:soll\w*|lieber|stattdessen|zeig\w*|nimm|nehm\w*|rein|möchte|will|besser|kommt|bei|hätte|in szene)\b|szene [\d+~]+\s*:", k):
            e["tausche"] += [(n, motiv) for n in nrs]
            return True
        return False
    if re.search(r"\bchronologisch\w*|\bder reihe nach\b|\bnach (?:der )?(?:aufnahme)?zeit (?:ordnen|sortieren|sortiert|geordnet)\b", k) and not nrs:
        if re.search(r"\bnicht\b", k):
            return False
        e["felder"]["chronologisch"] = True
        return True
    # --- "Szene 3 raus, aber die Länge soll gleich bleiben"
    if e["raus"] and re.search(r"\b(?:länge|dauer|video|gleich lang|genauso lang|so lang)\b", k) and re.search(r"\b(?:gleich|genauso|bleib\w*|behalt\w*|nicht kürzer)\b", k):
        e["weg"], e["raus"] = e["weg"] + e["raus"], []
        return True
    if (m := re.search(r"\b(?:alle|jede|die)\s+(?:einzelne[n]?\s+)?(?:szenen?|bilder|einstellungen?|clips?)\b.*\b(länger|kürzer)\b", k)) and not re.search(r"\bnicht\b|\d", k):
        e["tempo"] = _tempo(k, m[1] == "kürzer")        # gemeint ist der Rhythmus, nicht die Länge des Videos
        return True
    # --- "Szene 3 raus, dafür die Drehbank"
    if re.match(r"(?:dafür|stattdessen)\b", k) and (e["weg"] or e["raus"]) and (motiv := _motiv(re.sub(r"^\w+", "", s.strip()))):
        e["tausche"].append(((e["raus"] or e["weg"]).pop(), motiv))
        return True
    if re.search(r"\b(?:alles|komplett|ganz|nochmal|noch mal)\s+(?:\w+\s+)?neu\b(?!\w)|\b(?:ganz|lauter)\s+andere\s+(?:bilder|szenen|stellen)|\bneu\s+(?:würfeln|mischen|auswählen)", k) and not re.search(r"\bnicht\b|musik|titel", k):
        e["neu"] = True
        return True
    # --- Titel und Abspann
    x, y, _ = auftrag.text_an_stelle(ordnungspunkte(s))
    x, y = (x, y) if x or y else auftrag.schrift_an_stelle(ordnungspunkte(s))[:2]
    if x or y:
        e["titel"], e["abspann"] = (z and z.replace("\u2024", ".") for z in (x or e["titel"], y or e["abspann"]))
        return True
    if re.search(r"\b(?:titel|überschrift|schriftzug|schrift|abspann)\b", k) and not re.search(r"untertitel", k):
        feld = "abspann" if "abspann" in k else "titel"
        if re.search(rf"\b(?:ohne|keine?n?)\s+(?:den\s+)?{feld}|\b{feld}\b.*\b(?:weg\w*|raus\w*|entfern\w*|lösch\w*|aus|nicht)\b|\b(?:weg|raus)\b.*\b{feld}\b|schrift (?:weg|raus)", k):
            if re.search(r"\bheißen\b", k) or re.search(r"\bnicht\s+(?:weg|raus|entfern|lösch)", k) or re.search(r"\bnicht\s+(?:so|zu|gut|schön|lesbar)", k):
                return False
            e[feld] = ""
            return _auch(re.sub(rf"\b(?:(?:ohne|keine?n?|den|der|und|bitte)\s+)*(?:{feld}|schrift)\b(?:\s+(?:weg|raus|aus)\w*)?", " ", s, flags=re.I), e, lieder)
        x, rest = auftrag.beschriftung(ordnungspunkte(s), feld)
        if x and x not in re.findall(r"[\"„“”»«]([^\"“”„«»]+)", s) and (name := auftrag.ohne_groesse(x)):
            name = name.replace("\u2024", ".")
            return f"{SCHRIFT_FEST} Oder soll „{lesbar(x)}“ so dastehen?", f"{feld.capitalize()} „{name}“", f"{feld.capitalize()} „{lesbar(x)}“"
        if x:
            e[feld] = x.replace("\u2024", ".")
            return _auch(rest.replace("\u2024", "."), e, lieder)
        return False
    if m := re.search(r"\b(?:nenn\w*\s+(?:es|das|das video)|(?:es|das video|der film)\s+soll)\s+(.+?)(?:\s+heißen)?$", s.strip(), re.I):
        if re.search(r"^\s*nenn|heißen\s*$", s.strip(), re.I):
            e["titel"] = m[1].strip(" \"'„“”")
            return True
    # --- Musik und Ton
    if re.search(r"\buntertiteln?\b", k):
        an, rest = untertitel(s)
        if an is None and not re.search(r"\bnicht\b", k):         # "Untertitel hochkant": der Rest muss selbst ein Wunsch sein
            an = _klausel(re.sub(r"^[\W]+|\W+$", "", rest), copy.deepcopy(LEER), lieder) is True or None
        if an is None:
            return False
        e["felder"].update({"untertitel": True, "originalton": True} if an else {"untertitel": False})
        return _auch(rest, e, lieder)
    if re.search(TEILPEGEL, s, re.I):
        aus = re.search(r"\b(?:aus|weg|raus|stopp|ohne|kein\w*)\b", k)
        return "Die Lautstärke gilt fürs ganze Video, nicht für eine Stelle.", "Musik leiser", "ohne Musik" if aus else "Musik lauter"
    db, rest = pegel(s)
    if db:
        e["pegel"] = db
        return _auch(rest, e, lieder)
    if m := re.search(r"\b(?:leiser|lauter)\b|(?:zu|so) (?:laut|leise)\b", k):
        was = "originalton_db" if re.search(r"\b(?:originalton|o-ton|sprache|stimmen?|ton der|geräusche)\b", k) else "musik_db" if re.search(r"\bmusik|\blied|\bsong", k) else None
        if was is None or re.search(r"\bnicht\b", k):
            return False
        e["pegel"] = (was, (1 if m[0] in ("lauter", "zu leise", "so leise") else -1) * (3 if re.search(r"bisschen|etwas|leicht", k) else 10 if re.search(r"viel|deutlich|ganz", k) else 6))
        return True
    if re.search(r"\blautstärke\b", k):
        return False
    if re.search(r"\b(?:ohne|kein\w*)\s+(?:den\s+)?(?:originalton|o-ton|ton der videos)|\b(?:originalton|o-ton)\s+(?:weg|raus|aus)\b", k):
        e["felder"]["originalton"] = False
        return True
    name, ohne, rest = musik(s, lieder)
    if name:
        e["felder"].update(musik=name, ohne_musik=False)
        return True
    if ohne is not None:
        e["felder"]["ohne_musik"] = ohne
        return True
    if re.search(r"\boriginalton\b|\bo-ton\b|\bmit (?:dem )?ton\b|\bton (?:der|von den|aus den) (?:videos|clips|aufnahmen)\b", k):
        if re.search(r"\bnicht\b", k):
            return False
        e["felder"]["originalton"] = True
        return True
    # --- Länge
    d = dauer(s)
    if d.unklar:
        return False
    if d.je_szene:
        e["tempo"] = ("je", d.je_szene)
        return True
    if d.relativ or d.wert:
        if re.search(rf"{_ANF}|{_END}", k):
            return False
        e["laenge"] = ("um", d.relativ) if d.relativ else ("auf", d.wert)
        laenge = e["laenge"]
        _auch(d.text, e, lieder)
        e["laenge"] = laenge            # "auf 12 Sekunden kürzen": die Zahl gilt
        return True
    if m := re.search(r"\b(halb|doppelt|dreimal)\s+so\s+(lang|kurz)", k):
        e["laenge"] = ("mal", {"halb": .5, "doppelt": 2.0 if m[2] == "lang" else .5, "dreimal": 3.0}[m[1]])
        return True
    kurz, lang = re.search(r"\b(?:kürzer|kürzen|kürze?|verkürz\w*|knapper|zu lang|kurzer|nicht so lang)\b", k), re.search(r"\b(?:länger|verlänger\w*|zu kurz|nicht so kurz)\b", k)
    if (kurz or lang) and not re.search(rf"{_ANF}|{_END}|szenen|schnitte|einstellungen|\bnicht (?:kürzer|länger|kürzen)", k):
        if _fremd(s, r"kürz\w*|läng\w*|verlänger\w*|verkürz\w*|knapper|lang|kurz\w*|zu"):
            return False            # "die Autos sollen länger zu sehen sein" meint nicht das ganze Video
        w = 1 if re.search(r"\b(?:bisschen|etwas|leicht|tick)\b", k) else 3 if re.search(r"\b(?:viel|deutlich|wesentlich)\b", k) else 2
        e["laenge"] = ("mal", {1: .87, 2: .75, 3: .5}[w] if kurz else {1: 1.15, 2: 1.35, 3: 2.0}[w])
        return True
    if kurz or lang:
        return False
    # --- Format und Auflösung
    f, h, rest = auftrag.format_und_groesse(s)
    if f:
        e["felder"]["format"] = f
    if h:
        e["felder"]["aufloesung"] = h
    if f or h:
        return _auch(rest, e, lieder)
    # --- Farben: weniger, wieder weg, nicht so ...
    stelle = 1 if re.search(_ANF, k) else -1 if re.search(_END, k) else None
    if g := _gegenteil(k):
        e["filter"].append((stelle, g, .2 if "nicht zu" in k else .3 if re.search(r"bisschen|etwas|leicht", k) else .4))
        return True
    nein = re.search(r"\b(?:nicht|kein\w*|ohne|weniger)\b|\bwieder\s+(?:weg|raus|normal)|\b(?:weg|raus)\b", k)
    if re.search(r"\b(?:alle\s+)?(?:filter|effekte|farbfilter)\s+(?:weg|raus|aus)\b|\b(?:ohne|keine)\s+(?:filter|effekte|farbfilter)\b|farben? (?:wieder )?(?:normal|natürlich)|\bnatürliche farben", k):
        e["filter_weg"].append((None, "alle"))
        return True
    if re.search(r"\bwieder (?:in |mit )?farbe?(?:ig)?\b|\bnicht (?:mehr )?schwarzweiß|\bfarbig\b", k):
        e["filter_weg"].append((None, "schwarzweiss"))
        return True
    if re.search(r"hart(?:e|en|er)? (?:schnitt|übergäng)|(?:keine|ohne) (?:weiche[nr]? )?(?:übergäng|blend|überblend)|(?:übergänge|überblendungen|blenden) (?:weg|raus|aus)\b", k):
        e["uebergang"] = (None, "schnitt")
        return True
    if nein:
        t2 = re.sub(r"\b(?:nicht|kein\w*|ohne|weniger|wieder|weg|raus|mehr|so|das|den|die|bitte)\b", " ", s, flags=re.I)
        allein = [n for n, (worte, *_) in ef.FILTER.items() if t2.strip(" .,!?").lower() in (n, *worte)]        # "ohne Korn": hier ist nicht das Getreide gemeint
        for x in ef.im_text(ef.FILTER, s)[0] or allein[:1]:
            e["filter_weg"].append((None, x if "weniger" not in k else "-" + x))
        if stil := auftrag.regeln(t2)["stil"]:
            e["filter_weg"].append((None, "stil:" + stil))
        if e["filter_weg"]:
            return True
    if stelle and not nein:         # "am Anfang heller"
        f, rest = ef.im_text(ef.FILTER, re.sub(rf"(?:\b(?:am|zu|zum|im|der|den|das|die)\s+)*(?:{_ANF}|{_END})", " ", s, flags=re.I))
        if f and not _motiv(rest):
            e["filter"] += [(stelle, x, .3 if re.search(r"bisschen|etwas|leicht", k) else .5) for x in f]
            return True
    # --- Tempo
    wo = "anfang_tempo" if re.search(_ANF, k) else "ende_tempo" if re.search(_END, k) else "tempo"
    if re.search(r"\bnicht\s+(?:noch\s+|mehr\s+)?(?:schneller|langsamer|ruhiger|flotter|dynamischer)", k):
        return False
    runter = re.search(_RUNTER, k)
    if runter or re.search(_HOCH, k):
        if _fremd(s, r"schnell\w*|langsam\w*|ruhig\w*|flott\w*|dynamisch\w*|zackig\w*|knackig\w*|gemütlich\w*|entspannt\w*|sanft\w*|hektisch\w*|hektik|wild\w*|lahm\w*|träge|langweilig\w*|zieht|sich|tempo|power|action|schwung|geschnitten|"
                     r"schnitt\w*|szenen|einstellung\w*|zu|insgesamt|läng\w*|kürz\w*|anfang\w*|einstieg|intro|beginn|start|ende|schluss|finale|outro|musik|rhythmus|teil|drittel|hälfte|wirkt"):
            return False            # "die Autos sollen schneller fahren"
        e[wo] = _tempo(k, not runter)
        return True
    if nein:
        return False
    # --- Stil, Filter, Übergänge, Effekte
    eff, rest = ef.im_text(ef.SZENENEFFEKT, s)
    if eff:
        if wo == "tempo":
            return False
        if not _motiv(re.sub(rf"{_ANF}|{_END}", " ", rest, flags=re.I)):
            e["effekt"].append((1 if wo == "anfang_tempo" else -1, eff[0]))
            return True
    a = auftrag.regeln(s)
    if a["stil"] or a["regie"] or a["filter"] or a["uebergang"] != "schnitt" or a["farbangleich"]:
        if a["regie"] and not a["stil"]:
            return "Eine Regie-Handschrift ändert den ganzen Schnitt, das geht nur in einem neuen Video.", "alles ruhiger", "im Kino-Look"
        e["stil"] = a["stil"] or e["stil"]
        e["filter"] += [] if a["stil"] else [(None, *x) for x in a["filter"]]
        e["angleichen"] = a["farbangleich"] or e.get("angleichen", False)
        if a["uebergang"] != "schnitt" and not a["stil"]:
            e["uebergang"] = (None, a["uebergang"])
        return True
    # --- "am Ende lieber die Flaschen"
    fest = [x for x in a["szenen"] if x["wo"] in ("anfang", "ende")]
    if fest and a["schon"]:
        return "Ausblenden mache ich am Ende immer. Aus einem Bild kann ich nichts ausblenden.", f"am Ende {fest[-1]['suche']}", "Ende ruhiger"
    if fest and not a["unklar"]:
        for x in fest:
            e["szene_wo"].append((x["wo"], x["suche"]))
            if x.get("effekt"):
                e["effekt"].append((1 if x["wo"] == "anfang" else -1, x["effekt"]))
        return True
    return False


_NEBENBEI = r"bitte|und|jetzt|lieber|nimm|nehmen?|zeig\w*|mach\w*|das|es|doch|mal|auch|video|nochmal|verwende\w*|benutze?n?"


def _auch(rest, e, lieder):
    """Ein Teilsatz ohne Komma kann zwei Wünsche enthalten: "hochkant Musik leiser". Der zweite darf nicht still verschwinden."""
    import copy
    rest = re.sub(rf"^(?:\W|\b(?:{_NEBENBEI})\b)+|\W+$", "", rest, flags=re.I)
    if len(rest) > 2:
        neu = copy.deepcopy({**LEER, "felder": {}, "klar": e["klar"]})
        if _klausel(rest, neu, lieder) is True and all(k in ("felder", "pegel", "laenge", "titel", "abspann", "tempo", "stil", "schon", "klar") for k, v in neu.items() if v not in (None, [], {}, False)):
            e["felder"], e["schon"] = {**neu["felder"], **e["felder"]}, e["schon"] + neu["schon"]
            e["pegel"] = (e["pegel"] or ()) + (neu["pegel"] or ()) or None
            e.update({k: neu[k] for k in ("laenge", "titel", "abspann", "tempo", "stil") if neu[k] is not None})
    return True


def _fremd(s, erlaubt):
    """Bleibt nach den erlaubten Wörtern ein eigenes Motiv übrig?"""
    from . import auftrag
    dazu = {"ganze", "ganzen", "deutlich", "wesentlich", "leicht", "tick", "minimal", "finde", "find", "findet", "mir", "nochmal", "noch", "mal", "davon", "wird", "wirkt", "gern", "könntest", "ganzes", "lassen", "lass", "irgendwie", "schon", "nur"}
    return [w for w in re.findall(r"[^\W\d_]+", s.lower()) if w not in auftrag.FUELL and w not in dazu and not re.fullmatch(erlaubt, w)]


def _gegenteil(k):
    """'zu dunkel', 'nicht so dunkel' -> heller"""
    for wort, f in ((r"dunkel|finster|düster", "belichtung"), (r"hell|grell", "dunkler"), (r"bunt|knallig|kräftig", "entsaettigt"), (r"blass|grau|farblos", "saettigung"), (r"kalt|kühl|blau", "warm"), (r"warm|gelb", "kuehl")):
        if re.search(rf"\b(?:zu|nicht so|nicht ganz so|weniger)\s+(?:\w+\s+)?(?:{wort})\b", k):
            return f
    return None


def _motiv(s):
    """Bildinhalt aus einem Teilsatz, "" wenn keiner drin ist, None bei 'was anderes'."""
    from . import auftrag
    if re.fullmatch(r"\W*(?:(?:etwas|was|irgendwas|irgendetwas|ein|eine|einen|nimm|lieber|ganz|bitte|zeig)\W+)*(?:andere[sn]?|irgendwas|irgendetwas|anders)?(?:\s+(?:bild|szene|stelle|clip))?(?:\s+(?:nehmen|zeigen|rein))?\W*", s, re.I) and s.strip():
        return None
    s = re.sub(r"(?<=\w)\s+(?:statt|anstatt|anstelle)\s.*$", "", s, flags=re.I | re.S)
    s = re.sub(r"\s+(?:ersetzen|tauschen|austauschen|zeigen|sein|nehmen|sehen|haben|rein|zu sehen|kommen|hin|machen)\W*$", "", s.strip(), flags=re.I)
    return auftrag._kern(s)


_BINDE = set("statt anstatt anstelle und mit in bei zwischen vor nach ab bis gegen durch für an von die der das den dem tausche tausch vertausche vertausch wechsle lösche entferne ersetze austauschen aus auch nur aber bitte mach lass".split())


def _trenne(t):
    """Diktat ohne Satzzeichen: 'Szene 2 raus Szene 5 in Zeitlupe' -> mit Komma"""
    befehl = r"\b(?:szene|titel|abspann|musik|hochkant|querformat|kürzer|länger|schneller|ruhiger|heller|dunkler|wärmer|4k)\b"

    def davor(m):
        wort = re.search(r"([\w~+]+)\s*$", t[:m.start()])
        if re.match(JEDE, t[m.end() - 6:], re.I) and re.search(r"\b(?:ab|bis|von|nach|vor|zwischen) szene [~\d+]+$", t[:m.start()], re.I):
            return m[0]             # "ab Szene 3 jede zweite raus" bleibt beisammen
        return m[0] if not wort or wort[1].lower() in _BINDE and not re.match(r"\s*(?:an)?statt", m[0], re.I) or not re.search(befehl, t[:m.start()], re.I) else ", " + m[0].lstrip()
    t = re.sub(r"\s+(?:(?:an)?statt\s+)?Szene (?=[~\d])", davor, t)
    return re.sub(r"\b(raus|weg|austauschen|löschen|entfernen)\s+(?!(?:und|nehmen|machen|bitte|lassen|werfen|schneiden|tun|haben|damit|aber|oder|mit|sofort|danke|gehen|das|die|der|den|sein|ist)\b)(?=\w)",
                  lambda m: m[1] + ", " if re.search(befehl, t[:m.start()], re.I) else m[0], t, flags=re.I)


_LOBSATZ = set("ich finds finde find das es ist is sonst schon alles mir gefällt voll echt richtig ganz sehr so war gut super toll schön klasse geil mega top passt soweit eigentlich insgesamt wirklich prima ok okay fast".split())


def _alle_paar(s, e, lieder, anzahl):
    """'Szene 2%2 raus' (jede zweite). Mit anzahl für alle Szenen bis zum Ende eingetragen, sonst nur gemerkt. Rückgabe wie bei _klausel."""
    import copy
    m = re.search(JEDE, s, re.I)
    von, schritt, k = int(m[1]), int(m[2]), s.lower()
    name = _jede_text(von, schritt)
    tausch, raus = f"{name} austauschen", f"{name} raus"
    if re.search(rf"{JEDE}|{NR}", s[:m.start()] + " " + s[m.end():], re.I):
        return "Das ist mir zu viel auf einmal. Nenn mir am besten die Nummern der Szenen.", tausch, raus
    s = re.sub(r"\b(?:ver)?tausch\w*", "austauschen", s, flags=re.I)
    mit = lambda nrs: re.sub(JEDE, "Szene " + "+".join(map(str, nrs)), s, flags=re.I)
    probe, drei = copy.deepcopy(LEER), [von, von + schritt, von + 2 * schritt]       # drei Nummern nur zum Verstehen, sie werden nicht übernommen
    ok = _klausel(mit(drei), probe, lieder)
    if probe["behalten"]:
        rest = "alle ungeraden Szenen" if von == schritt == 2 else "jede zweite Szene" if von != schritt else None
        return ("Sollen die anderen Szenen dafür weg?", f"{rest} raus", raus) if rest else ("Welche Szenen sollen weg? Nenn mir am besten die Nummern.", raus, tausch)
    if ok is not True:
        return tuple(x and x.replace(nenne(drei), name) for x in ok) if ok else (None, tausch, raus)
    if anzahl is None:
        return True
    ohne = {int(x) if x[0] != "~" else anzahl + 1 - int(x[1:]) for x in (m[3] or "").split("+") if x}
    nrs = [n for n in range(von, anzahl + 1, schritt) if n not in ohne]
    if not nrs:
        return f"Dieses Video hat nur {anzahl} Szenen.", "die letzte Szene austauschen", "Szene 1 austauschen" if anzahl > 1 else NEUTRAL[1]
    return _klausel(mit(nrs), e, lieder)


def aenderung(text, lieder=(), anzahl=None):
    """Änderungswunsch -> feste Felder. e['offen'] sind unverstandene Teile, e['rat'] dazu (Grund, A, B), e['klar'] die verstandenen Sätze.

    anzahl: Szenen im Video. Ohne sie stehen Sätze wie "jede zweite Szene raus" nur in e['jede'], Nummern werden nicht erfunden."""
    import copy
    e = copy.deepcopy(LEER)
    from . import auftrag, bibliothek
    halter = []         # Wörtliches in Anführungszeichen schützen, sonst zerlegt es ein Komma

    def halte(m):
        halter.append(m[0])
        return f"\x01{len(halter) - 1}\x01"
    t = re.sub(r"(?i)\bstadt(?= szene)", "statt", frage_heisst_bitte(glatt(re.sub(auftrag.WOERTLICH, halte, auftrag.woertlich(text)))))
    if not re.search(r"\b(?:titel|abspann|überschrift|schriftzug|schreib\w*|heißen|nenn\w*|szenen?)\b", t, re.I):
        from . import bibliothek as bib         # "nur vom 19. Dezember", "nur Samstag und Sonntag" bleiben am Stück
        t = re.sub(rf"(?:\b(?:{_NEBENBEI})\s+)+(?=,\s*\x01)", "", bib.wuensche(t, ersatz=lambda x: halte([x]))[2], flags=re.I)
        t = ", ".join(x for x in t.split(",") if not re.fullmatch(rf"(?:\W|\b(?:{_NEBENBEI})\b)*", x, re.I)) if "\x01" in t else t
    if z := auftrag.zwei_formate(t):            # "hochkant und quadratisch" bleibt beisammen, sonst gewinnt still das letzte
        t = t.replace(z[0], halte([z[0]]), 1)
    if x := bibliothek.falsches_datum(t):
        t = t.replace(x, halte([x]), 1)
    t = bild_und_ton(t)
    t = re.sub(r"(\bszene\s+\S+\s+(?:ist|sind|steht|stehen|sieht man|gibt es)\s+[^,;.!?\n]+),\s*(?=(?:der|die|das|den)\s+(?:(?:muss|müssen|soll|sollen|kann|können|bitte|will ich|möchte ich)\s+)+(?:raus|weg|nicht)\b)", r"\1 ", t, flags=re.I)
    ur, paar = {}, set()        # paar: Nummern, die nur aus "jede zweite" kommen
    t = ordnungspunkte(_trenne(_szenen_einheitlich(t, ur)))
    zurueck = lambda s: re.sub(r"\x01(\d+)\x01", lambda m: halter[int(m[1])], s).replace("\u2024", ".")
    wortlaut = lambda s: re.sub(JEDE, lambda m: ur.get(f"{m[1]}%{m[2]}") + (f" außer {nenne(_nummern('Szene ' + m[3]))}" if m[3] else ""), re.sub(r"(\bjede[nrsm]? )szene (~?)1\b(?!\+)", lambda m: f"{m[1]}{'letzte' if m[2] else 'erste'} Szene", s, flags=re.I), flags=re.I)
    deute = lambda s, e: _alle_paar(s, e, lieder, anzahl) if re.search(JEDE, s, re.I) else _klausel(s, e, lieder)
    # "und" und Komma trennen nur vorläufig: Gehört das Stück zum Motiv davor, wird es wieder angehängt
    stuecke = re.split(r"(\s*(?:[;!?\n]|,(?!\d)|\.(?!\d)|\b(?:aber|sondern|außerdem|dann|dazu noch)\b)\s*|\s+und\s+)", t, flags=re.I)
    for i in range(0, len(stuecke), 2):
        s, trenner = zurueck(stuecke[i]).strip(), stuecke[i - 1].strip().lower() if i else ""
        if not s or ist(s, "ja", "fertig") or all(w in FLOSKEL for w in _woerter(s)) or all(w in _LOBSATZ for w in _woerter(s)) or re.fullmatch(r"(?:nein|nee|nö|sonst (?:passt|gut|super|alles gut|ist alles gut|passt alles))", s, re.I):
            continue
        if re.fullmatch(NR, s, re.I) and i + 2 < len(stuecke) and stuecke[i + 1].strip().lower() == "und" and re.search(r"\b(?:raus|weg|austauschen)\b", stuecke[i + 2], re.I):
            s += " raus" if re.search(JEDE, stuecke[i + 2], re.I) and re.search(_RAUS, stuecke[i + 2], re.I) else " austauschen"         # "Szene 3 und Titel weg"
        neu = copy.deepcopy(LEER)
        neu["weg"], neu["raus"] = list(e["weg"]), list(e["raus"])
        ok = deute(s, neu)
        if ok is not True and trenner == "und" and e["klar"] and (letzte := e.pop("_letzte", None)):
            satz = letzte[1] + " und " + s
            neu = copy.deepcopy(LEER)
            if deute(satz, neu) is True and (neu["tausche"] or neu["titel"] or neu["abspann"] or neu["szene_wo"]):
                e, s, ok = letzte[0], satz, True
                neu["weg"], neu["raus"] = e["weg"] + neu["weg"], e["raus"] + neu["raus"]
            else:
                neu["weg"], neu["raus"] = list(e["weg"]), list(e["raus"])
        if ok is True:
            davor = copy.deepcopy({k: v for k, v in e.items() if k != "_letzte"})
            if re.search(JEDE, s, re.I):
                neu["jede"] = [wortlaut(s)] if anzahl is None else []
                paar |= {*neu["weg"], *neu["raus"]} - {*e["weg"], *e["raus"]}
            e["weg"], e["raus"] = neu["weg"], neu["raus"]
            for f, v in neu.items():
                if f in ("weg", "raus", "offen", "rat", "klar"):
                    continue
                if isinstance(v, list):
                    e[f] = e[f] + v
                elif isinstance(v, dict):
                    e[f] = {**e[f], **v}
                elif f == "pegel" and v and e[f]:
                    e[f] = e[f] + v
                elif v is not None and v is not False:
                    e[f] = v
            e["klar"].append(wortlaut(s))
            e["_letzte"] = (davor, s)
        else:
            rat, s = ok if isinstance(ok, tuple) else _rat(s), wortlaut(s)
            e["offen"].append(s)
            e["rat"][s] = rat
            e.pop("_letzte", None)
    e.pop("_letzte", None)
    fest = paar & {n if n > 0 or anzahl is None else n + 1 + anzahl for n in e["behalten"]}
    if fest:            # "jede zweite Szene raus, aber Szene 4 behalten"
        e["weg"], e["raus"] = ([n for n in x if n not in fest] for x in (e["weg"], e["raus"]))
    return e
