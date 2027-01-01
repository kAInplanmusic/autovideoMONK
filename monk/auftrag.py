"""Macht aus einem deutschen Satz einen Auftrag mit festen Feldern.

Ohne Sprachmodell greifen feste Regeln. Ist MONK_LLM_URL gesetzt (OpenAI-kompatibel, z. B. FreeLLMAPI,
Ollama, DeepSeek), übernimmt das Modell. Beim Auftrag gehen nur Text und Stichworte raus, nie Bild oder Ton.
"""
import json
import os
import re

from . import beiwerk, englisch, bibliothek as bib, effekte as ef, formate as fo, kamera, kapitel, verstehen as vs
from .projekt import einstellungsdatei, ohne_endung

LEER = {
    "dauer_s": None,
    "format": None,
    "szenen": [],
    "kapitel": [],
    "kapiteltitel": True,
    "meiden": [],
    "tempo": 1.0,
    "tempo_anfang": 1.0,
    "tempo_ende": 1.0,
    "bogen": None,
    "verbessern": False,
    "titel": None,
    "abspann": None,
    "originalton": False,
    "uebergang": "schnitt",
    "chronologisch": False,
    "musik": None,
    "stil": None,
    "filter": [],
    "effekte": [],
    "schnittart": None,
    "tonschnitt": None,
    "farbangleich": False,
    "stimme_klar": False,
    "stimme_sanft": False,
    "ton_rein": False,
    "stabil": False,
    "balken": None,
    "wackeln_ok": False,
    "ein_take": False,
    "hook": False,
    "stille": False,
    "unsichtbar": True,  # subtile Korrekturen nur unter der Wahrnehmungsschwelle
    "schleife": False,
    "wirkung": [],
    "regie": None,
    "musik_db": 0,
    "originalton_db": 0,
    "teilpegel": {},
    "sprecher": None,
    "untertitel": False,
    "logo": None,
    "logo_ecke": "oben rechts",
    "schrift": None,
    "titel_groesse": 1.0,
    "titel_lage": "oben",
    "stellen": [],  # logo, schrift: Dateien im Projektordner, logo "?" heißt: such eine
    "aufloesung": None,
    "fps": None,
    "ausgabe": None,
    "ohne_musik": False,  # aufloesung: 1080 oder 2160; fps: Bilder je Sekunde, None = passend zum Material; musik: Name, mehrere mit " + " oder "alle"
    "nur": [],
    "ohne": [],
    "kamera_nur": [],
    "kamera_ohne": [],
    "gruen": None,
    "blau": None,
    "vorbild": None,
    "geraeusche": None,
    "geraeusche_db": 0,
    "untertitel_art": None,
    "musik_passend": False,
    "fotos": False,
    "takes": False,  # nur, ohne: Listen von {"art", "wert"}, siehe bibliothek.deute; takes: gleiche Aufnahmen dürfen nebeneinander
    "fest": [],
    "unklar": [],
    "schon": [],
}       # fest: ausdrücklich gewünscht, auch wenn es der Standard ist; unklar: Worte, die nicht umgesetzt sind; schon: Hinweise auf das, was monk ohnehin tut


_WEGMACHEN = r"(?:weg|raus|entfernen|rausnehmen|wegmachen|mindern|reduzieren|ausgleichen)"
_STOER = r"(?:(?:hintergrund|grund|wind)?rauschen|(?:hintergrund|stör|wind)geräusche|brummen)"
_STABIL = (
    r"\b(?:(?:das|die|den|alle)\s+)?(?:(?:ganze\s+)?(?:video|film|bild(?:er)?|aufnahmen?|clips?|szenen?|kamera|handkamera|alles)\s+)?(?:bitte\s+)?(?:etwas\s+|mehr\s+)?"
    r"(?:(?:bild)?stabilisier(?:en|t|ung)|entwackeln|entwackelt|beruhigen|beruhigt|weniger wackeln|weniger wackelig|(?:wackelt|wackeln) (?:zu (?:sehr|stark|viel)|so(?: sehr| stark)?))\b"
    r"|\b(?:das\s+|die\s+)?(?:wackeln|wackler|gewackel|verwacklung(?:en)?)\s+(?:bitte\s+)?" + _WEGMACHEN + r"\b|\bohne\s+(?:wackeln|wackler|gewackel)\b"
    r"|\b(?:beruhige?|stabilisiere?)\s+(?:bitte\s+)?(?:das|die|den|alle)\s+(?:video|film|bild(?:er)?|aufnahmen?|clips?|szenen?|kamera)\b"
)
_TONREIN = (rf"\b(?:(?:den|die|der)\s+)?(?:original)?(?:ton|sprache|stimmen?)\s+(?:bitte\s+)?(?:entrauschen|entrauscht|säubern|reinigen|sauberer|ohne rauschen)\b"
            rf"|\b(?:das\s+|die\s+)?{_STOER}\s+(?:im|vom|aus dem|beim)\s+(?:original)?ton\s*{_WEGMACHEN}?\b"
            rf"|\b(?:die\s+|das\s+)?(?:(?:hintergrund|grund|wind)rauschen|(?:hintergrund|stör|wind)geräusche|brummen)\s+(?:bitte\s+)?{_WEGMACHEN}\b"
            r"|\bohne\s+(?:(?:hintergrund|grund|wind)rauschen|störgeräusche|brummen)\b")


def ruhe_und_ton(feld, text):
    """„Wackler raus“, „Ton entrauschen“ -> (True, False oder None, übriger Text)"""
    muster = {"stabil": _STABIL, "ton_rein": _TONREIN}[feld]
    m = re.search(rf"\b(?:nicht(?: mehr)?|kein(?:e|en)?)\s+(?:{muster})|(?:{muster})", text, re.I)
    if not m:
        return None, text
    rest = text[:m.start()] + " , " + text[m.end():]
    return not re.match(r"nicht|kein", m[0], re.I) and not re.search(r"\bnicht(?: mehr)?\s*$", text[:m.start()], re.I), re.sub(r"\bnicht(?: mehr)?\s*,", " , ", rest)


def _saetze_datei():
    return einstellungsdatei().with_name("unverstanden.txt")


def merke_unverstanden(saetze):
    """Was monk nicht versteht, in eine Liste auf diesem Rechner schreiben. Daraus werden neue Regeln und Tests. Geht nie ins Netz."""
    f = _saetze_datei()
    try:
        alt = f.read_text(encoding="utf-8", errors="replace").splitlines() if f.exists() else []
        neu = [x for x in dict.fromkeys(" ".join(s.split())[:200] for s in saetze) if x and x not in alt]
        if neu:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f"{f.name}.{os.getpid()}")
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as d:
                d.write("\n".join([*alt, *neu][-500:]) + "\n")
            os.replace(tmp, f)
    except OSError:
        pass            # die Liste ist nur eine Hilfe, sie darf nie stören


def unverstanden():
    f = _saetze_datei()
    return f.read_text(encoding="utf-8", errors="replace").splitlines() if f.exists() else []


def vergiss_unverstanden():
    _saetze_datei().unlink(missing_ok=True)


WO = ("anfang", "mitte", "ende", "ueberall", "hoehepunkt")
FUELL = set(
    """mach mache mir bitte ein eine einen einer eines das der die den dem des daraus aus und dann danach mit von vom zum zur für über video videos clip
clips film musikvideo filmchen lang langes langer länge sekunden sekunde minuten minute sek min kurzes kurz kurzen schönes schön cooles cool geiles
geil ordner meinem meinen meine mein unserem unsere unser davon dazu soll sollen sein ist sind wird werden ich will möchte hätte gern gerne lieber
eher stattdessen doch klein kleine kleines kleinen tolles tolle neues einfaches einfach nettes lustiges witziges spannendes gutes professionelles
schnitt schnitte schneide schnell schnelle schneller schnellen ruhig ruhige ruhiger ruhigen langsam langsame langsamer beat takt musik auf im in am
hochkant hochformat querformat quadratisch reel reels tiktok shorts short story youtube instagram fürs als etwas so sehr viel viele alles alle zeig
zeige zeigen soll sieht sehen man wie es kommen kommt komm sollte refrain strophe drop dauer laut leise verwackelte verwackelten sollte erst zuerst
zunächst format material szenen szene bilder bild insgesamt circa ca etwa ungefähr dynamisch dynamische dynamischer weich überblendungen überblendung
übergang übergänge übergängen chronologisch originalton o-ton filter effekt effekte look stil style optik farben farbe übergängen schluss ende anfang
mitte beginn start los geht beginnt endet weiter richtig ordentlich mal doch noch auch nur nun jetzt da hier wo wenn ja also hätt so ne nen n brauch
brauche bräuchte was du halt einfach irgendwie irgendwas irgendetwas sowas bisschen titel instagram doku dokumentation dokumentarfilm reportage
kurzfilm imagefilm werbevideo trailer tutorial vlog aftermovie film filme wir uns dir mich dich euch ganz wär wäre könnte könnten können kannst kann
könntest glaub glaube denke okay ok na ach äh ähm hm naja tja quasi eigentlich vielleicht danke gemacht würde würd wirds wird's gut super voll total
halbwegs einigermaßen drin drauf rein sonst nichts nicht kein keine nochmal bild vom pro jede jeder jedes hält halten haben hat habe hab bin bist sag
sagen fertig abspann egal gerade sofort gleich immer davor aber wieder machen macht gehen geschnitten hallo hi hey servus moin monk allen beste besten
bestes außer ausser nimm nehmen nehme draus drunter drüber einblenden eingeblendet lauter leiser laute ausgabe gemütlich zusammen zusammenschneiden
dass zwar gemischt gefilmt gedreht aufgenommen wurde wurden höchstens maximal mindestens hart sonst hauptsache unbedingt vor allem möglichst passend
passt dafür dabei mehr weniger reichen genügen weitem lied song songs lieder wünsche brauchst zeigst weiß weißt nein nee nö quatsch moment durchs ins flott flotter flotte
reicht genügt langt sondern""".split()
)


WOERTLICH = r"[\"„“”»«]([^\"“”„«»]+)[\"“”„«»]|(?<!\w)['‚‘]([^'‚‘’\n]+)['‘’](?!\w)"


def _kern(s):
    """Wirft Füllwörter an den Rändern weg, damit eine brauchbare Suchanfrage übrig bleibt. Nur Füllwörter ergeben nichts."""
    s = re.sub(r"[\"„“”»«]", " ", s)
    w = [x.strip(".,;:!?()-–+") for x in s.split()]
    w = [x for x in w if x and not re.fullmatch(r"[\d:.,]+s?", x)]
    while w and w[0].lower() in FUELL:
        w.pop(0)
    while w and w[-1].lower() in FUELL:
        w.pop()
    return " ".join(w)


_KEIN_TITEL = (
    r"(?:weg|raus|am|im|in|an|auf|ans|soll\w*|nicht|kein\w*|ohne|brauch\w*|will|möchte|klein\w*|größer\w*|groß\w*|gross\w*|länger|kürzer|später|früher"
    r"|ander\w*|anders|ändern|zu|weiter|oben|unten|rein|einblenden|"
    r"einfügen|dazu|lass\w*|bleib\w*|und|oder|aber|sondern|ist|sind|mit|von|für|aus|doch|gefällt|passt|steht|stört|nervt|falsch|wäre|hätte|sieht|finde|fett"
    r"|weiß|rot|bunt|noch|auch|dafür|gibt|kommt|entfern\w*|lösch\w*|ausblend\w*|ausgeblendet|kann|muss|welch\w*|was|wo|wie|doof|blöd|schlecht|hässlich|gut"
    r"|super|okay|schön|zuerst|dann)"
)


_TITELENDE = (
    r"(?=\s+(?:am\s+(?:anfang|ende|schluss|beginn)|zu\s+beginn|zum\s+schluss|dann|danach|abspann|titel|und\s+(?:am|dann|zum|im|mit|abspann|titel|ohne|szene)"
    r"|hochkant|querformat|\d+\s?(?:sek|min)|(?:(?:in|mit)\s+)?\d+\s?(?:fps|bilde\w+\s+(?:pro|je)))\b|\s+(?:(?:in|im|mit)\s+)?(?:format\s+)?(?:16:9|9:16|1:1"
    r"|4:5|4:3|21:9)(?!\d))|\s*[,;.!?\n]|\s*$"
)


def beschriftung(t, feld="titel"):
    """Titel oder Abspann aus dem Text, mit oder ohne Anführungszeichen: 'Titel Neubau', 'der Titel soll Neubau heißen'. (Text oder None, Rest)"""
    wort = r"(?:titel|überschrift|schriftzug|text)" if feld == "titel" else r"abspann"
    if m := re.search(rf"\b{wort}[^\"„“»'‚‘,;]{{0,25}}?(?:{WOERTLICH})", t, re.I):
        return (m[1] or m[2]).strip(), t[:m.start()] + " " + t[m.end():]
    wort = r"(?:titel|überschrift|schriftzug)" if feld == "titel" else r"abspann"
    if m := re.search(rf"(?:^|[,;.!]|\bund\b)\s*([^,;.!]+?)\s+als\s+{wort}\b", t, re.I):
        x = _kern(re.sub(r"^(?:mach|nimm|schreib)\w*\s+", "", m[1].strip(), flags=re.I))
        if x and not re.search(r"\b(?:sek\w*|min\w*)\b", x):
            return x, t[:m.start()] + " , " + t[m.end():]
    ende = _TITELENDE
    for m in re.finditer(
        rf"(?:\bmit\s+)?(?:\b(?:dem|der|den|einem|einen|als|neuer|neuen|anderer)\s+)*\b{wort}\b\s*(?::\s*)?(?P<verb>(?:(?:bitte|lieber|besser|jetzt|doch|da|dort"
        rf"|stehen|soll\w*|heißt|heißen|lautet|lauten|wird|ist|ändern|ändere|wechseln)\s+(?:in\s+|zu\s+|auf\s+)?)*)(?P<x>[^\s,;].*?)(?:{ende})",
        t,
        re.I,
    ):
        x = re.sub(r"\s+(?:heißen|lauten|sein|nennen|einblenden|einfügen|anzeigen|schreiben|bitte|haben|dazu|rein)$", "", m["x"].strip(), flags=re.I).strip(" .:\"'„“”")
        if x and (re.search(r"heiß|laut", m["verb"] + m["x"], re.I) and not re.match(r"nicht\b", x, re.I) or not re.match(_KEIN_TITEL + r"\b", x, re.I)):
            return x[:120], re.sub(r"\s+und\s*$", " ", t[:m.start()]) + " , " + t[m.end():]
    return None, t


def ohne_groesse(x):
    """'Neubau größer' -> 'Neubau'. Ist mit dem letzten Wort wohl die Schrift gemeint und nicht der Titel? 'Alles wird größer' ist ein Titel."""
    m = re.fullmatch(
        r"(\S+(?:\s+\S+)?)\s+(?:(?:bitte|etwas|viel|noch|deutlich)\s+)*(?:größer|grösser|kleiner|dicker|dünner|fetter|breiter|höher|tiefer|weiter\s+(?:oben|unten|links|rechts))",
        x.strip(),
        re.I,
    )
    return m[1] if m and not re.search(r"\b(?:wird|werden|immer|noch|ist|sind|und|höher|schneller|besser|alles|wir|mehr)\b", m[1], re.I) else None


def text_an_stelle(t):
    """'am Ende der Text Danke' -> (Titel, Abspann, Rest). 'am Ende ein Text an der Wand' ist ein Bild."""
    m = re.search(
        rf"\b(?:am|zum|zu)\s+(anfang|beginn|ende|schluss)\s+(?:(?:bitte|noch|soll|sollte|mit|der|den|dem|kommt)\s+)*(?:text|schriftzug|satz"
        rf"|worte?n?)\s*:?\s+(?:{WOERTLICH}|(?!{_KEIN_TITEL}\b|(?:vom|der|die|das|den|dem|ein\w*)\b)(\S.*?)(?:{_TITELENDE}))",
        t,
        re.I,
    )
    if not m:
        return None, None, t
    x = re.sub(r"\s+(?:stehen|stehn|kommen|erscheinen|einblenden|anzeigen|zeigen|rein|bitte|hin|haben|sein)$", "", (m[2] or m[3] or m[4]).strip(" .:"), flags=re.I)
    rest = t[:m.start()] + " , " + re.sub(r"^\s+(?:stehen|kommen|erscheinen|einblenden|zeigen|bitte)\b", " ", t[m.end():], flags=re.I)
    return (x, None, rest) if m[1].lower() in ("anfang", "beginn") else (None, x, rest)


def woertlich(text):
    """Was im Bild stehen soll, wird nicht als Tippfehler verbessert: Titel I love you -> Titel "I love you\""""
    for feld in ("titel", "abspann"):
        x = beschriftung(vs.ordnungspunkte(text), feld)[0]
        x = x and x.replace("\u2024", ".")
        if x and vs.glatt(x) != x and f'"{x}"' not in text and (beschriftung(vs.ordnungspunkte(vs.glatt(text)), feld)[0] or "").replace("\u2024", ".") == vs.glatt(x):
            text = text.replace(x, f'"{x}"', 1)
    return text


def schrift_an_stelle(t):
    """'am Ende soll Danke stehen', 'schreib am Anfang Neubau' -> (Titel, Abspann, Rest). 'Am Ende soll die Maschine stehen' ist ein Bild."""
    ort = r"(?:am|zum)\s+(anfang|ende|schluss)"
    m = (
        re.search(rf"\b{ort}\s+soll(?:te)?\s+(?!(?:die|der|das|den|ein|eine|man)\b)([^,;.!?]+?)\s+(?:stehen|geschrieben\s+stehen)\b", t, re.I)
        or re.search(rf"\b{ort}\s+soll(?:te)?\s+(?:da\s+|dort\s+)?stehen\s*:?\s+([^,;.!?]+)", t, re.I)
        or re.search(
            rf"\b{ort}\s+(?:bitte\s+|noch\s+)?(?!(?:die|der|das|den|dem|ein\w*|kein\w*|bitte|noch|titel|text|schrift|abspann|(?:schwarz|musik|ton"
            rf"|bild)\s+ein\w+)\b)([^,;.!?]+?)\s+(?:einblenden|eingeblendet|hinschreiben|reinschreiben|anzeigen)\b",
            t,
            re.I,
        )
        or re.search(rf"\bschreib\w*\s+(?:bitte\s+|noch\s+)?{ort}\s+(?:bitte\s+|noch\s+)?([^,;.!?]+)", t, re.I)
        or re.search(rf"\b{ort}\s+(?:bitte\s+|noch\s+)?schreib\w*\s+(?:bitte\s+|noch\s+)?([^,;.!?]+)", t, re.I)
    )
    if not m:
        return None, None, t
    x, rest = m[2].strip(" \"'„“”"), t[:m.start()] + " , " + t[m.end():]
    return (x, None, rest) if m[1].lower() == "anfang" else (None, x, rest)


_FEED = r"\b(?:insta(?:gram)?|facebook|fb)[- ]*(?:feed|post(?:ing)?|beitrag)\b|\b(?:für|in|im)\s+(?:den\s+|meinen\s+)?feed\b|\bbeitrag\s+(?:für|auf|bei)\s+insta(?:gram)?\b"
_FORMAT = (
    ("9:16", 3, r"hochkant|hochformat"),
    ("1:1", 3, r"quadratisch(?:es|em)?(?=\s+(?:video|format|bild|clip))|quadratisch(?!e)|quadratformat|im quadrat"),
    ("16:9", 3, r"querformat|\bquer\b(?=\s*(?:$|[,.;!?]|und|bitte|statt|video|format|lieber|machen|sein|drehen|haben|wäre))"),
    (
        "21:9",
        3,
        r"\b(?:breitbild|breitwand|cinemascope)[- ]?(?:format|video|film)\b|\bkino[- ]?format\b"
        r"|\b(?:breitbild|breitwand|cinemascope|ultra[- ]?(?:wide|breit))\b(?!\s+angle|\s+lens|\s+shot)(?![- ]?(?:tv|fernseh))",
    ),
    ("16:9", 1, r"\bbreitbild[- ]?(?:tv|fernseh\w*)"),
    ("4:5", 2, _FEED),
    (
        "9:16",
        2,
        r"\breels?\b|tiktok|\bshorts\b"
        r"|\bshort\b(?!\s+(?!(?:about|of|for|from|with|on|in|and|over|über|von|vom|für|fürs|mit|aus|und|am|zum|im|bitte|please|\d\w*|reel|video|film|clip)\b)\w)"
        r"|\b(?:insta(?:gram)?|whatsapp|meine|für die)[ -]+(?:story|status)\b|\bstory\b(?!\s+(?:von|über|der|des|vom|hinter|zu))|\bfürs? (?:das )?handy\b",
    ),
    ("16:9", 1, r"youtube|\bf(?:ür|ürs|ürn)\s+(?:den\s+|das\s+)?(?:fernseher|tv|beamer|fernsehen)\b"),
    ("9:16", 1, r"\binstagram\b"),
)


def zwei_formate(t):
    """'quadratisch und hochkant' -> (Wortlaut, [Formate]), sonst None. 'hochkant statt quer' und 'erst hochkant, dann quer' nennen auch zwei, meinen aber eines."""
    zitate = [m.span() for m in re.finditer(WOERTLICH, t)]
    orte = [(m.start(), m.end(), f) for f, rang, muster in _FORMAT if rang == 3 for m in re.finditer(muster, t, re.I)]
    orte += [(a, b, v.fmt) for a, b, _ in fo.stellen(t) if (v := fo.verhaeltnis(t[a:b])).fmt]
    orte = sorted(x for x in orte if not vs.verneint(t, x[0]) and not any(a <= x[0] < b for a, b in zitate))
    for (a, b, f), (c, d, g) in zip(orte, orte[1:]):
        if (
            f != g
            and re.fullmatch(
                r"\s*(?:/|&|\+|,?\s*(?:und|oder|sowie|als auch))\s*(?:(?:auch|noch|einmal|mal|in|im|als|ein|eine|video|version|zusätzlich)\s+)*", t[b:c], re.I
            )
            and not re.search(r"\b(?:von|zwischen)\s+$", t[:a], re.I)
        ):
            return t[a:d].strip(), [f, g]
    return None


def format_und_groesse(t, v=None):
    """(Format, Auflösung, Rest). Verneintes zählt nicht, 'nicht hochkant' heißt quer. Ein genanntes Seitenverhältnis (v) geht vor allen Wörtern."""
    if v is None:
        v = fo.verhaeltnis(t)
        t = v.rest
    t = re.sub(r"\b(?:insta(?:gram)?|tiktok|youtube)[- ]*(?:handle|name|account|profil\w*|adresse|kanal|user\w*)\b", "Kontoname", t, flags=re.I)        # kein Format, sondern eine Aufschrift
    treffer, nein, groesse, weg = [], [(3, 0, f) for f in v.nein], None, []
    for f, rang, muster in _FORMAT:
        for m in re.finditer(muster, t, re.I):
            (nein if vs.verneint(t, m.start()) else treffer).append((rang, m.start(), f))
            weg.append(m.span())
    fmt = max(treffer)[2] if treffer else {"9:16": "16:9", "16:9": "9:16"}.get(nein[0][2]) if nein and max(nein)[0] > 1 else None
    if fmt == "9:16" and max(treffer, default=(0,))[0] == 3 and any(x[2] == "4:5" for x in treffer):
        fmt = "4:5"         # "hochkant für den Instagram-Feed"
    fmt = v.fmt or v.fremd and fo.naechste(*fo._zahlen(v.fremd.replace("x", ":")))[0] or fmt
    for h, muster in ((1080, r"\b(?:full ?hd|fhd|1080p?|hd)\b"), (2160, r"\b(?:4\s?k|uhd|ultra ?hd|2160p?|vier k)\b")):
        for m in re.finditer(muster, t, re.I):
            quelle = re.match(r"[ -]?(?:material|aufnahmen|clips|videos|dateien|kamera|quellen)", t[m.end():], re.I) or re.search(r"\b(?:aus|meine[nm]?|vom)\s+$", t[:m.start()], re.I)
            if not quelle:
                groesse = (1080 if h == 2160 else groesse) if vs.verneint(t, m.start()) else h
            weg.append(m.span())
    bis = len(t)
    for a, b in sorted(set(weg), key=lambda x: (-x[1], x[0])):         # „Insta Story“ und „Instagram“ überlappen: nichts doppelt wegnehmen
        if a < bis:
            t, bis = t[:a] + " " + t[min(b, bis):], a
    return fmt, groesse, re.sub(rf"\b{vs._NEG}(?=\s*(?:[,.;!?]|$|\blieber\b|\bsondern\b))", " ", t, flags=re.I) if nein else t


# Was beim Rechnen in voller Größe zählt. Ohne Angabe: beste Qualität.
AUSGABE = {"standard": "Beste Qualität", "ausgewogen": "Ausgewogen", "klein": "Kleine Datei", "schnell": "Schnell fertig", "web": "Für die Webseite (WebM mit Titelbild)"}
_AUSGABE = (
    ("web", r"\b(?:(?:für|auf)\s+(?:die|der|meine[rn]?|unsere[rn]?|eine[rn]?)\s+(?:web\s?seite|website|homepage|internetseite)|fürs\s+(?:web|internet)"
     r"|for\s+(?:(?:the|my|our)\s+)?(?:website|web\s?page|homepage)|(?:als|as)\s+webm)\b"),
    (
        "klein",
        r"(?:(?:als|eine?|mit)\s+)?\bklein(?:e|ere|er|en)?\s+datei(?:en|größe)?\b|\bdatei(?:größe)?\s+(?:soll\s+|muss\s+|bitte\s+)?(?:möglichst\s+)?klein(?:er)?(?:\s+(?:sein|werden|bleiben))?\b"
        r"|\b(?:zum|fürs)\s+verschicken\b|\b(?:fürs?|per|über)\s+(?:whats ?app|e-?mail|mail|telegram|signal)\b|\bwenig(?:er)?\s+speicher(?:platz)?\b",
    ),
    (
        "standard",
        r"(?:\b(?:in|mit)\s+)?(?:\bder\s+)?\b(?:beste|höchste|maximale|volle|top|hohe|gute)[rn]?\s+(?:bild)?qualität\b|\bqualität\s+(?:ist\s+)?(?:(?:mir"
        r"|am)\s+)*(?:wichtig(?:er|sten)?|zuerst|vor größe)\b"
        r"|\bdateigröße\s+(?:ist\s+)?(?:mir\s+)?egal\b",
    ),
    ("ausgewogen", r"\bausgewogen(?:e[rn]?)?(?:\s+(?:qualität|größe))?\b"),
    (
        "schnell",
        r"\b(?:muss|soll)\s+schnell\s+(?:gehen|fertig\s+(?:sein|werden))\b|\bschnell(?:er)?\s+(?:fertig|rechnen|gerechnet|rendern)\b|\b(?:rechne|render)\w*\s+schnell(?:er)?\b",
    ),
)


def ausgabe(t):
    """(Ziel oder None, Rest des Satzes)"""
    for ziel, muster in _AUSGABE:
        if (m := re.search(muster, t, re.I)) and not vs.verneint(t, m.start()):
            return ziel, t[:m.start()] + " , " + t[m.end():]
    return None, t


HARTE_SCHNITTE = r"\b(?:nur\s+|mit\s+)*harte[nr]?\s+(?:schnitte?n?|cuts?)\b(?=\s*(?:$|[,.;!?]|\b(?:und|and|bitte|am|zwischen|auf)\b))"


_KNALL = r"(?:knall|knaller|paukenschlag|kracher)\b"


_TRAURIG = r"(?:traurig|melancholisch|wehmütig|schwermütig|sad|melancholic|emotional|gefühlvoll|rührend|touching)"
_DUESTER = r"(?:düster|duester|finster|bedrückend|beklemmend|gloomy|dark(?=\s*(?:,|and\b|video|film|clip|reel|mood)))"
_FREUDIG = r"(?:freudig|fröhlich|happy|joyful|heiter|lustig|cheerful|uplifting|positiv)"
_SPANNEND = r"(?:spannend|aufregend|exciting|thrilling|dramatisch|intensiv|packend)"
_RUHIG = r"(?:ruhig|calm|peaceful|entspannt|sanft|gentle|beruhigend)"
_GEMUET = rf"(?:(?:sehr|richtig|eher|etwas|ganz|leicht|ziemlich|very|really)\s+)?(?:{_TRAURIG}|{_DUESTER}|{_FREUDIG}|{_SPANNEND}|{_RUHIG})(?:e[nrsm]?|er\w?)?"
_GEMUETER = rf"(?:(?:ein(?:en|em|e)?|im|in|als|mit|a|eher)\s+)*{_GEMUET}(?:\s*(?:,|\bund\b|\band\b|\baber\b)?\s*(?:auch\s+)?{_GEMUET})*(?!\w|-(?!(?:look|stil|style|optik)\b))"


def stimmung(t):
    """„trauriges, düsteres Video“ -> ("duester", Rest). „trauriger Hund“ ist ein Bild und bleibt stehen."""
    for m in re.finditer(_GEMUETER, t, re.I):
        if re.search(rf"{_DUESTER}|dark", m[0], re.I):
            stil = "duester"
        elif re.search(rf"{_FREUDIG}", m[0], re.I):
            stil = "freudig"
        elif re.search(rf"{_SPANNEND}", m[0], re.I):
            stil = "spannend"
        elif re.search(rf"{_RUHIG}", m[0], re.I):
            stil = "ruhig"
        else:
            stil = "traurig"
        if d := re.match(r"\s*,?\s*(?:[- ]?(?:look|stil|style|optik)|stimmung|atmosphäre|mood|feeling|gefühl|grundstimmung|musikvideo|video|film|clip|reel|kurzfilm|edit|farben)\b", t[m.end():], re.I):
            return stil, t[:m.start()] + " , " + t[m.end() + d.end():]
        if ef.allein(t, m) and not re.search(r"\b(?:nicht|kein\w*|weniger|zu)\s*$", t[:m.start()], re.I):
            return stil, t[:m.start()] + " , " + t[m.end():]
    return None, t


def _gestaltung(a, t):
    """Stil, Filter, Übergänge und Effekte aus dem Text holen. Gibt den Text ohne diese Wörter zurück."""
    stil, t = stimmung(t)
    if re.search(HARTE_SCHNITTE, t, re.I):
        a["uebergang"], t = "schnitt", re.sub(HARTE_SCHNITTE, " , ", t, flags=re.I)
        a["fest"].append("uebergang")
    klein = t.lower()
    # das längste Wort zuerst: „16 mm Film Look“ ist 16 mm und nicht Kino
    for w, k, eindeutig in sorted(((w, k, v[1]) for k, v in ef.STIL.items() for w in v[0] if w in klein), key=lambda x: -len(x[0])):
        e = re.escape(w)
        m = re.search(
            rf"(?:\b(?:im|in|als|mit)\s+)?(?:\bstil(?:e)?\s+(?:von\s+|eines\s+|einer\s+)?{e}\b(?:[- ]?(?:stil|look|style))?|(?<![\w-]){e}(?:s|r|e[nrs]?)?[- ]?(?:stil|look|style|optik)\b)",
            t,
            re.I,
        ) or (
            re.search(rf"(?:\b(?:im|als|mit)\s+)?(?<![\w-]){e}(?:e[nrs]?)?(?![\w-])", t, re.I)
            if eindeutig or w in ("cinematic", "filmisch", "minimalistisch", "dokumentarisch")
            else None
        )
        if m and w in ef.STIL_VAGE and not re.search(r"stil|look|style|optik", m[0], re.I) and not ef.allein(t, m):
            m = None        # "ein Vintage Motorrad" ist ein Bildwunsch
        if m and w in ef.STIL_STRENG and not re.search(r"stil|look|style|optik", m[0], re.I):
            m = None
        if m and stil is None:
            stil, t = k, t.replace(m[0], " , ")
    if stil is None and (m := re.search(r"\bwie (?:im|in einem) (?:kino|kinofilm)\b(?:\s+so\b)?", t, re.I)):
        stil, t = "cinematic", t.replace(m[0], " , ")
    for feld, muster in (("hook", r"(?:mit )?(?:einem )?(?:starke[mnr]?|kräftige[mnr]?) (?:einstieg|hook|anfang)|(?:mit )?hook\b"
                          rf"|am anfang (?:mit )?(?:richtig )?(?:einem?|einen) (?:richtigen |großen |lauten )?{_KNALL}"
                          rf"|(?:fang\w*|start\w*|beginn\w*|los\w*) (?:\w+ )?mit einem (?:\w+ )?{_KNALL}(?: an)?"),
                         ("stille", r"(?:mit )?(?:einer? )?(?:kurze[rn]? )?(?:stille|musikpause)(?: vor (?:dem|der) (?:höhepunkt|drop|refrain))")):
        if re.search(muster, t, re.I):
            a[feld], t = True, re.sub(muster, " , ", t, flags=re.I)
    if re.search(r"farben? (?:angleichen|anpassen|korrigieren)|farbkorrektur|color correction|farbangleich", t, re.I):
        a["farbangleich"] = True
        t = re.sub(r"(?:die )?farben? (?:angleichen|anpassen|korrigieren)|farbkorrektur|color correction|farbangleich", " , ", t, flags=re.I)
    if re.search(r"(?:klare|verständliche|deutliche)r? (?:stimmen?|sprache)", t, re.I):
        a["stimme_klar"] = a["originalton"] = True
        t = re.sub(r"(?:klare|verständliche|deutliche)r? (?:stimmen?|sprache)", " , ", t, flags=re.I)
    for tab, feld in ((ef.TONSCHNITT, "tonschnitt"), (ef.SCHNITTART, "schnittart")):
        f, t = ef.im_text(tab, t)
        a[feld] = f[0] if f else None
    if a["tonschnitt"]:
        a["originalton"] = True
    f, t = ef.im_text(ef.UEBERGANG, t)
    if f:
        a["uebergang"] = f[0]
    f, t = ef.im_text(ef.FILTER, t)
    a["filter"] = [[x, .5] for x in f]
    if stil:
        ef.wende_stil_an(a, stil)
    for w in sorted((w for w in ef.REGIE_AUCH if w in t.lower()), key=len, reverse=True):
        t = re.sub(rf"\b(im stil von|wie (?:bei|von)|à la|a la|wie(?=\s+{re.escape(w)}\s*(?:$|[,.;!?]|und\b|and\b)))\s+{re.escape(w)}(?!\w)", lambda m: f"{m[1]} {ef.REGIE_AUCH[w]}", t, flags=re.I)
    for k, (name, _, _) in ef.REGIE.items():
        nach = re.escape(name.split(" ", 1)[1].split()[0])
        m = re.search(rf"\b(?:im stil von|im stil|wie(?: bei| von)?|à la|a la)\s+(?:{re.escape(name)}|{nach}|{k})(?![\w])(?:[- ]kar-wai|[- ]joon-ho|[- ]ford coppola)?", t, re.I)
        if m:
            ef.wende_regie_an(a, k)
            t = t.replace(m[0], " , ")
            break
    return t


_VERBMIT = r"(?:\s+(?:es|bitte|wir|soll|das|video|an|auf))*\s+mit"
_MARKE = re.compile(
    r"(?:\b(?:und|aber)\s+)?(?:"
    r"(?P<anfang>\b(?:(?:ganz\s+)?(?:am|zum|als)\s+(?:anfang|beginn|start|einstieg|auftakt)|zu beginn|als erstes|zuerst|erst|zunächst|anfangs)\b"
    r"|\b(?:fang\w*|beginn\w*|start\w*|anfangen|los(?:\s*geht\w*)?|geht\w*\s+los|einstieg|anfang)"
    + _VERBMIT
    + r"\b)"
    r"|(?P<ende>\b(?:ganz\s+)?(?:am|zum|als)\s+(?:ende|schluss|abschluss|finale)\b(?!\s+des\s+(?!videos?\b|films?\b|clips?\b|reels?\b)\w+s\b)|\b(?:als "
    r"letztes|zuletzt)\b|\b(?:hör\w*|end(?:e|et|en)|aufhör\w*|schluss)"
    + _VERBMIT
    + r"\b)"
    r"|(?P<mitte>\b(?:in der mitte|mittendrin|zwischendrin|zwischendurch|dazwischen|dann|danach|anschließend)\b))",
    re.I,
)
_TUT = (r"(?:kommt|kommen|geht|gehen|fährt|fahren|liegt|liegen|steht|stehen|sitzt|sitzen|läuft|laufen|springt|springen|fliegt|fliegen|hängt|hängen|fällt|fallen|rollt|rollen|schwimmt|schwimmen"
        r"|verschwindet|verschwinden|landet|landen|taucht|tauchen|ist|sind)")
_ART_ZU_ZEIGEN = r"(?:(?:ganz|sehr|richtig)\s+)?(?:nah|groß|komplett|vollständig|(?:von|aus)\s+(?:ganz\s+)?(?:nahem|weitem|oben|unten|hinten|vorne?|der\s+(?:ferne|nähe|seite|luft)))"
_LEERTEIL = set("bitte dann und kommt kommen soll sollen sein zu sehen zeigen stehen noch auch lieber stattdessen ist sind hin rein wäre schön gut aber".split())


def _ordne(satz):
    """Teilsatz -> [[wo oder None, Text]]. Die Ortsangabe darf vor oder nach dem Motiv stehen: 'die Maschine am Ende'."""
    if m := re.match(r"\s*(anfang|start|beginn|ende|schluss|mitte)\b\s*:?\s+(?!mit\b)(?=\S)", satz, re.I):
        wo = {"anfang": "anfang", "start": "anfang", "beginn": "anfang", "mitte": "mitte"}.get(m[1].lower(), "ende")
        satz = {"anfang": "am Anfang ", "mitte": "in der Mitte ", "ende": "am Ende "}[wo] + satz[m.end():]
    teile, bis = [[None, None, ""]], 0
    for m in _MARKE.finditer(satz):
        teile[-1][2] = satz[bis:m.start()]
        teile.append([m.lastgroup, m[0].strip().lower(), ""])
        bis = m.end()
    teile[-1][2] = satz[bis:]
    leer = lambda s: not [w for w in re.findall(r"\w+", s.lower()) if w not in _LEERTEIL]
    nur_effekt = lambda s: not leer(s) and leer(re.sub(r"\b(?:in|im|als)\b", " ", ef.im_text(ef.SZENENEFFEKT, s)[1], flags=re.I))
    for i in range(len(teile) - 1, 0, -1):
        wo, marke, s = teile[i]
        if teile[i - 1][0] is None and wo != "mitte" and (m := re.match(rf"(.*\S)\s+{_TUT}\s*$", teile[i - 1][2], re.I | re.S)) and re.match(
                r"\s*(?:aus|in|im|ins|auf|an|unter|über|vom|von|zum|zur|durch|hinter|vor|neben|beim?)\b", s, re.I):         # "das Brot kommt am Ende aus dem Ofen"
            teile[i][2], teile[i - 1][2] = m[1] + " " + s, ""
            continue
        if teile[i - 1][0] is None and wo != "mitte" and re.search(r"\b[A-ZÄÖÜ][\w-]+\s+[a-zäöüß]{3,}(?:t|en)\s*$", teile[i - 1][2]) and re.match(
                r"\s*(?:(?:direkt|genau|mitten)\s+)?(?:aus|in|im|ins|auf|an|unter|über|durch|hinter|vor|neben|beim?)\b", s, re.I):         # "die Katze schläft am Ende auf dem Sofa"
            teile[i][2], teile[i - 1][2] = teile[i - 1][2].strip() + " " + s.strip(), ""
            continue
        if teile[i - 1][0] is None and not leer(teile[i - 1][2]) and re.fullmatch(rf"\s*{_ART_ZU_ZEIGEN}\s*", s, re.I):          # "der Sänger am Anfang ganz nah"
            teile[i][2], teile[i - 1][2] = teile[i - 1][2] + " " + s, ""
            continue
        if not (leer(s) or nur_effekt(s)) or not re.search(r"am |zum |zu beginn|als |zuerst|zuletzt|mitte", marke):
            continue
        vor = teile[i - 1]
        if leer(vor[2]) or nur_effekt(vor[2]):
            continue
        nachgestellt = re.match(r"\s*und\b", vor[2], re.I) or i > 1 and teile[i - 2][0] is None and not leer(teile[i - 2][2])      # "A am Anfang und B am Ende"
        if vor[0] is None or nachgestellt or vor[0] == "mitte" and not re.search("mitte", vor[1]):      # freies Motiv davor
            teile[i][2], vor[2] = vor[2] + " " + s, ""
        elif m := re.search(r"^(.*\S)\s+und\s+(\S.*)$", vor[2], re.I) or re.search(r"^(.*\w.*?)\s+((?:die|der|das|den|ein|eine|einen)\s+\S.*)$", vor[2], re.I):
            vor[2], teile[i][2] = m[1], m[2] + " " + s
    return [[wo, s] for wo, _, s in teile if not leer(s)]


def _trage_verneint_ein(a, was, kern):
    """'ohne ...' trifft oft keine Bilder, sondern Einstellungen. Was davon keine Wirkung hat, ist auch kein Ausschluss."""
    if re.search(r"überblend|übergäng|\bblende", was, re.I):
        a["uebergang"] = "schnitt"
        a["fest"].append("uebergang")
    elif re.search(r"\b(?:filter|effekte?|look|farbfilter)\b", was, re.I):
        a["fest"].append("look")
    elif re.search(r"\b(?:titel|text|überschrift)\b", was, re.I):
        a["fest"].append("titel")
    elif re.search(r"\babspann\b", was, re.I):
        a["fest"].append("abspann")
    elif re.search(r"\bhektik\b", was, re.I):
        a["tempo"] = .8
    elif (
        any(ef.im_text(tab, was)[0] for tab in (ef.FILTER, ef.UEBERGANG, ef.SZENENEFFEKT))
        or any(re.search(rf"\b{re.escape(w)}\b", was, re.I) for v in ef.STIL.values() for w in v[0])
        and re.search(r"stil|look|\bvhs\b", was, re.I)
    ):
        pass
    elif re.search(r"originalton|o-ton|\bton\b|verwackel|unscharf|wackel|dunkle|doppel|zu (?:lang|schnell|hektisch)", was, re.I):
        if re.search(r"\bton\b|\bzu lang", was, re.I):
            a["unklar"].append(was.strip())
    elif kern:
        a["meiden"].append(kern)


_TEMPONOMEN = (
    r"(?:schnitt\w*|video\w*|clip\w*|film\w*|reel\w*|tempo|rhythmus|musik\w*|beat\w*|übergäng\w*|stimmung|look|trailer|einstieg|anfang|ende|schluss|finale"
    r"|start|beginn|einstellung\w*|sache|ding|nummer|art|weise|gefühl|atmosphäre)"
)
_RASCH = r"schnell|hektisch|dynamisch|rasant|knackig|energiegeladen|flott|zackig"
_SACHT = r"ruhig|langsam|entspannt|gemütlich|gemächlich|sanft"


def _tempowort(s, muster):
    """'schnelle Schnitte' meint das Tempo, 'ein schnelles Auto' ein Motiv."""
    for m in re.finditer(rf"\b(?:{muster})(\w*)", s, re.I):
        endung, danach = m[1].lower(), re.match(r"\s+(\w+)", s[m.end():])
        if endung not in ("", "e", "es", "en", "em", "er", "ere", "eren", "erer", "eres"):
            continue
        davor = re.search(r"\b(?:ein|eine|einen|einem|einer|der|die|das|dem|den|mein\w*|kein\w*|viele?)\s+$", s[:m.start()], re.I)
        beugung = endung in ("e", "es", "en", "em", "ere", "eren", "erer", "eres") or endung == "er" and davor
        if beugung and danach and not re.fullmatch(_TEMPONOMEN + r"|und|aber|mit|am|im|bitte|für", danach[1], re.I):
            continue
        if not beugung and danach and re.match(r"\s+(?:fahrend|laufend|drehend|bewegt)\w+", s[m.end():], re.I):
            continue
        return True
    return False


_STELLEN = r"(?=\b(?:ganz\s+)?(?:am|zum)\s+(?:anfang|beginn|ende|schluss)\b)"


def _schluss(a, t):
    """'am Ende ausblenden', 'am Ende abrupt': kein Bild. Was monk ohnehin tut, steht in "schon", was es nicht kann, in "unklar"."""
    if not re.search(rf"{vs._BLENDET}|{vs._AUF}|{vs._HART}|leiser|dunkler|schwarz|dunkel|weiß", t, re.I):
        return t

    def lies(s):
        r = vs.schlussblende(s)
        if r is None:
            return False
        if isinstance(r, tuple):
            a["unklar"].append(s.strip())
        elif r not in a["schon"]:
            a["schon"].append(r)
        return True
    aus = []
    for satz in re.split(r"([,.;!?\n]|\b(?:und|aber)\b)", vs.bild_und_ton(t), flags=re.I):
        if lies(satz):
            aus.append(" , ")
            continue
        teile = [" , " if lies(x) else x for x in re.split(rf"{_STELLEN}|(?=\bdann\b)|(?=\b\d)", satz, flags=re.I)]
        aus.append("".join(teile))
    t = "".join(aus)
    if re.search(vs._BLENDET, t, re.I) and re.search(vs._END, t, re.I):          # "am Ende die Katze ausblenden"
        a["schon"] = [vs.SCHLUSS]
        t = re.sub(vs._BLENDET, " ", t, flags=re.I)
    return t


def _stelle_verneinungen_um(t):
    """'alles außer den Autos', 'nicht die Flasche sondern das Auto': so umstellen, dass vor dem Unerwünschten "ohne" steht"""
    # "darf nicht fehlen" ist ein Wunsch, kein Ausschluss
    t = re.sub(r"\b(?:darf|dürfen|soll|sollen|sollte|sollten)\s+(?:auch\s+|auf keinen fall\s+)?nicht\s+fehlen\b|\b(?:bitte\s+)?nicht\s+(?:zu\s+)?vergessen\b:?|\bnicht\s+nur\b", " ", t, flags=re.I)
    t = re.sub(r"\b(?:bitte\s+)?auf\s+(?:gar\s+)?keinen\s+fall\s+(?!\d|zu\b|so\b|nicht\b|länger|kürzer|mehr\b|weniger\b)([^,.;!?]+?)"
               r"(?:\s+(?:zeigen|sehen|rein|nehmen|verwenden|zu\s+sehen))?(?=\s*(?:[,.;!?]|$))",
               lambda m: f" , ohne {m[1]} , " if _kern(m[1]) else m[0], t, flags=re.I)
    t = re.sub(r"(?:(?<=^)|(?<=[,.;!?]))\s*(?:(?:die|der|mein\w*|unser\w*)\s+)?[A-ZÄÖÜ][\w-]+\s+(?:will|wollen|möchten?|mag|mögen)\s+"
               r"(?:(?:ihr|sein)\w*\s+|(?=(?:die|der|das|den)\b))(?=[^,.;!?]+\bnicht\b)", " ", t)
    t = re.sub(          # "die Nadel nicht in Nahaufnahme": nur dieses Bild meiden
        r"(?:(?<=^)|(?<=[,.;!?]))([^,.;!?]+?)\s+(?:(?:bitte|aber|lieber)\s+)*nicht\s+(?:so\s+|zu\s+|ganz\s+)*(?:(?:in|als)\s+(?:der\s+)?(?:nah|groß|detail|makro)aufnahme|von\s+(?:ganz\s+)?nahe?m?"
        r"|aus\s+der\s+nähe|nah)\b(?:\s+(?:zeigen|filmen|sehen))?",
        lambda m: f" , ohne {_kern(m[1])} in Nahaufnahme , " if _kern(m[1]) and not _MARKE.search(m[1]) else m[0], t, flags=re.I)
    t = re.sub(r"\b(?:alles|alle\s+(?:clips|videos|aufnahmen|szenen))\s+(?:(?:nehmen|bitte|zeigen)\s+)*(?:außer|ausser|bis\s+auf)\s+(?!\d)", " ohne ", bib._umgestellt(t), flags=re.I)
    t = re.sub(
        r"\b(?:bis\s+auf|außer|ausser)\s+(?!\d)([^,.;!?]+?)\s+alles(?:\s+(?:zeigen|nehmen))?\b|\bnur\s+((?:die|der|das|den|dem)\s+[^,.;!?]+?)\s+nicht(?=\s*(?:[,.;!?]|$))",
        lambda m: f" , ohne {m[1] or m[2]} , ",
        t,
        flags=re.I,
    )
    t = re.sub(
        r"(?:\bich\s+)?(?:\b(?:will|möchte|mag)\s+)?\bnicht\s*,?\s+dass\s+(?:man\s+)?([^,.;!?]+?)\s+(?:vorkomm\w*|zu\s+sehen\s+(?:ist|sind)|sieht|drin\s+(?:ist|sind)|auftauch\w*|gezeigt\s+w\w+)\b"
        r"|\bzeig\w*\s+(?:(?:mir|bitte|uns)\s+)*((?:die|der|das|den|dem)\s+[^,.;!?]+?)\s+(?:bitte\s+)?nicht(?=\s*(?:[,.;!?]|$|und\b|aber\b))",
        lambda m: f" , ohne {m[1] or m[2]} , ",
        t,
        flags=re.I,
    )
    t = re.sub(r"\bnichts\s+(\w+)es\b", lambda m: f" keine {m[1]}en Aufnahmen " if bib.deute(m[1] + "e")[0] else m[0], t, flags=re.I)
    # "am Ende nicht die Flasche sondern das Auto": es zählt, was nach "sondern" kommt
    t = re.sub(r"\bnicht\s+((?:die|der|das|den|dem|ein\w*|mit|vom|aus)\s+[^,.;!?]+?)\s*,?\s+sondern\s+", lambda m: "nur " if bib.deute(m[1], streng=True)[0] else "", t, flags=re.I)
    t = re.sub(
        r"([^,.;!?]+?)\s+(?:(?:soll|sollen|darf|dürfen|möchte ich|will ich|bitte)\s+)?nicht\s+(?:zu\s+sehen|sehen|zeigen|gezeigt|drauf|drin|vorkommen|mit\s+rein"
        r"|mit\s+drauf|dabei)(?:\s+(?:sein|werden|haben))?\b",
        lambda m: re.sub(r"^(\s*(?:und|aber)\b|)\s*(.*)$", r"\1 , ohne \2 , ", m[1], flags=re.S) if _kern(m[1]) and not _MARKE.search(m[1]) else m[0],
        t,
        flags=re.I,
    )
    t = re.sub(
        r"\b(?:(?:direkt|gleich|sofort)\s+)?mit\s+((?:dem|der|den|einem|einer|meine[mr]|unsere[mr])\s+[^,.;!?]+?)\s+(starten|anfangen|beginnen|losgehen|loslegen|aufhören|enden)\b",
        lambda m: f" am {'Ende' if m[2].lower() in ('aufhören', 'enden') else 'Anfang'} {m[1]} ",
        t,
        flags=re.I,
    )
    return t


_DABEI = r"(?:zu\s+sehen|vorkommen|dabei|drin|drauf|rein)(?:\s+sein)?"
_BEIWERK = [          # Sagt etwas über das Bild oder den Rest, ist aber selbst keins
    (r"\b(?:der|alles)\s+(?:rest|andere|übrige)\s+(?:(?:ist|wäre|mir|uns|dabei|dann)\s+)*(?:egal|wurs(?:ch)?t|beliebig|nicht\s+(?:so\s+)?wichtig)\b", " , "),
    (rf"(?<!fotos)(?<!bilder)\s+(?:muss|müssen|soll|sollen|sollte|sollten)\s+(?:(?:unbedingt|auf\s+jeden\s+fall|auch|noch|bitte|mit)\s+)*{_DABEI}(?=\s*(?:[,.;!?]|$|und\b|aber\b))", " "),
    (r"\balles\s*,?\s+was\s+(?:\w+\s+)?mit\s+([^,.;!?]+?)\s+zu\s+tun\s+hat\b", r" \1 "),
    (r"(?:\bnur\s+)?(?:\bdie\s+)?\b(?:aller)?(?:besten|schönsten|coolsten|geilsten|lustigsten|stärksten|wichtigsten)\s+(?:momente|stellen|szenen|ausschnitte|aufnahmen|bilder|clips)\b"
     r"(?:\s+(?:vom|von|aus|beim?)\b)?", " "),
    (r"\bwie\s+(?:[a-zäöüß]+\s+)?(?:wir|ich)\s+([a-zäöüß]+en?)(?=\s*(?:[,.;!?]|$))", r" \1 "),
    (r"(?<=\w)(?<!takes)(?<!take)\s+(?:hintereinander|nacheinander)\b", ""),
]
_WIE_DAS_LETZTE = (r"\b(?:genau\s*so\s+|genauso\s+|so\s+)?wie\s+(?:(?:das|beim|im)\s+)?(?:letzte[ns]?|vorige[ns]?)(?:\s+(?:video|mal|film|reel))?(?=\s*(?:[,.;!?]|$|und\b|aber\b|nur\b))"
                   r"(?:\s*,?\s*(?:aber|nur)\s+(?:(?:etwas|ein|bisschen|viel|deutlich)\s+)*(?:kürzer|länger)\b)?")
_NICHT_SO = [          # Verstanden, geht hier aber nicht: sagen, statt danach zu suchen
    _WIE_DAS_LETZTE,
    r"\b(?:die\s+)?musik\s+(?:setzt|beginnt|startet|kommt|fängt)\s+(?:erst\s+)?(?:(?:etwas|viel)\s+)?(?:später|nach\s+[^,.;!?]+?)(?:\s+(?:ein|an|dazu))?(?=\s*(?:[,.;!?]|$))",
    r"(?<=schnitte)\s+(?:genau\s+)?auf\s+(?:die|der|den|jede[nr]?)\s+(?:snare|kick|bass-?\s?drum|hi-?hat|trommel|becken)\b",
    r"(?:(?<=^)|(?<=[,.;!?]))\s*(?:und\s+)?intro\b(?=\s*(?:mit\s*)?(?:[,.;!?]|$))",
    r"(?:(?<=^)|(?<=[,.;!?]))\s*(?:(?:und|dann)\s+)*(?:in\s+der\s+|die\s+)?(?:erste|zweite)[nr]?\s+hälfte\b(?!\s+(?:vom|von|des)\b)[^,.;!?]*",
]


def _kein_bild(a, t):
    """„der Rest egal“, „wie das letzte“: danach darf monk nicht suchen"""
    for muster, neu in _BEIWERK:
        t = re.sub(muster, neu, t, flags=re.I)
    for muster in _NICHT_SO:
        t = re.sub(muster, lambda m: a["unklar"].append(m[0].strip()) or " , ", t, flags=re.I)
    if a["logo"]:           # „Intro mit Logo“ meint das Logo
        a["unklar"] = [x for x in a["unklar"] if x.lower() != "intro"]
    return t


def _haelften(t):
    """„erste Hälfte Aufbau, zweite Hälfte Party“: zwei gleich lange Kapitel ohne Überschrift"""
    m = re.search(r"(?:\bin\s+der\s+|\bdie\s+)?\berste[nr]?\s+hälfte\b\s*:?\s+([^,.;:!?\"„“”»«]+?)\s*(?:,|\bund\b|\bdann\b)[\s,]*(?:(?:und|dann)\s+)?"
                  r"(?:in\s+der\s+|die\s+)?zweite[nr]?\s+hälfte\b\s*:?\s+([^,.;:!?\"„“”»«]+)", t, re.I)
    namen = [_kern(x) for x in m.groups()] if m else []
    if not namen or not all(re.search(r"\b[A-ZÄÖÜ]", x) and not re.search(r"\b(?:musik|ton|songs?|lied|look|zeitlupe|zeitraffer)\b", x, re.I) for x in namen):
        return t
    return f"{t[:m.start()].rstrip(' ,')} {t[m.end():]}".strip() + f". Kapitel: {namen[0]}, {namen[1]}, ohne Kapiteltitel"


def _logo_titel_abspann(a, t):
    """Was als Schrift oder Logo über dem Bild liegt"""
    an, ecke, t = vs.logo(t)
    a["logo"], a["logo_ecke"] = "?" if an else None, ecke or a["logo_ecke"]
    if an is False:
        a["fest"].append("logo")
    if vs.SCHRIFTWUNSCH.search(t) or vs._FREMDSPRACHE.search(t):
        def schrift(m):
            if w := vs.schild(m[0]):
                stelle_schild(a, w)
                return " , "
            a["unklar"].append(m[0].strip())
            return " , mit Untertiteln , " if re.search(r"\bmit\b.*untertitel", m[0], re.I) else " , "
        t = vs.SCHRIFTWUNSCH.sub(schrift, vs._FREMDSPRACHE.sub(schrift, t))
    x, y, t = schrift_an_stelle(t)
    a["titel"], a["abspann"] = a["titel"] or x, a["abspann"] or y
    if not a["abspann"]:
        a["abspann"], t = beschriftung(t, "abspann")
    if not a["titel"]:
        a["titel"], t = beschriftung(t)
        if a["titel"] and (x := ohne_groesse(a["titel"])):
            if w := vs.schild(a["titel"][len(x):]):
                stelle_schild(a, w)
            else:
                a["unklar"].append("Titel " + a["titel"][len(x):].strip())
            a["titel"] = x
    a["titel"], a["abspann"], t = *(x and x.replace("\u2024", ".") for x in (a["titel"], a["abspann"])), t.replace("\u2024", ".")
    return t


def _geht_nicht_oder_noch_nicht(a, t):
    """Widersprüche und Wünsche, für die es erst Szenen geben muss. Dazu Farben an einer Stelle"""
    if z := zwei_formate(t):
        a["unklar"].append(z[0])
    if x := bib.falsches_datum(t):
        a["unklar"].append(x)
        t = re.sub(rf"(?:\b(?:nur|alles|clips|videos?|aufnahmen|bilder|material|vom|von|am|ab|bis|zum|den|dem|seit)\s+)*{re.escape(x)}", " , ", t, flags=re.I)
    t = re.sub(  # das geht erst, wenn es Szenen gibt
        r"(?:\b(?:die|der|den|bitte)\s+)*\bszenen?\s+\d+\b[^,.;!?\n]*?\b(?:raus\w*|weg\w*|\w*tausch\w*|ersetz\w*|lösch\w*|entfern\w*|länger|kürzer|heller|dunkler)\b",
        lambda m: a["unklar"].append(m[0].strip()) or " , ",
        t,
        flags=re.I,
    )
    a["stellen"], t = look_an_stelle(t)
    return t


def _bildrate_und_verhaeltnis(a, t):
    """Vor Länge und Bildwünschen, sonst wird aus "60 fps" ein Bild und aus "4:5 - 30 Sekunden" ein Bereich"""
    rate = fo.bildrate(t)
    form = fo.verhaeltnis(rate.rest)
    a["fps"], t = rate.fps, form.rest
    a["unklar"] += [f"Format {form.fremd}"] * bool(form.fremd) + [rate.fremd] * bool(rate.fremd)
    return t, form


def _ton_und_musik(a, t, lieder):
    """Lautstärke, Stimmen, Musik"""
    if m := re.search(rf"[^,.;!?\n]*\bjede[nrsm]?\s+(?:{vs._ORD}|\d+\.)\s+(?:szene|bild|clip|einstellung)\b[^,.;!?\n]*", t, re.I):         # das geht erst, wenn es Szenen gibt
        a["unklar"].append(m[0].strip())
        t = t[:m.start()] + " , " + t[m.end():]
    if m := re.search(r"\b(?:titel|überschrift|abspann)\s+(?:bitte\s+)?(?:ausblend\w*|ausgeblendet)\b", t, re.I):
        a["unklar"].append(m[0].strip())
        t = t[:m.start()] + " , " + t[m.end():]
    t = _schluss(a, t)
    if m := re.search(r"\b(?:ganz\s+)?stumm\b|\bton\s+(?:ganz\s+)?aus\b", t, re.I):
        a["unklar"].append(m[0].strip())
        t = t[:m.start()] + " , " + t[m.end():]
    db, t = vs.pegel(t)
    if m := re.search(vs.TEILPEGEL, t, re.I):       # "am Ende nicht leiser"
        a["unklar"].append(m[0].strip())
        t = t[:m.start()] + " , " + t[m.end():]
    a.update(stelle_ein(a, db))
    for k, x in zip(db[::2], db[1::2]):
        if k.startswith("originalton_db") and x != vs.STUMM:
            a["originalton"] = True
            a["fest"].append("originalton")
    if m := re.search(
        r"\b(?:damit\s+)?man\s+(?:(?:soll|muss|will|möchte|noch|gut|auch)\s+)*(?:(?:die|den|das|uns|unsere)\s+)*(?:stimmen?|sprache|leute|gesprochene"
        r"|uns)\s+(?:(?:noch|gut|auch)\s+)*(?:hör\w*|versteh\w*)(?:\s+(?:kann|können))?",
        t,
        re.I,
    ):
        a["originalton"] = True
        a["fest"].append("originalton")
        t = t[:m.start()] + " , " + t[m.end():]
    t = re.sub(r"\b(?:mit\s+)?(?:musik\s+im\s+hintergrund|hintergrundmusik)\b", " , ", t, flags=re.I)
    name, ohne, t = vs.musik(t, lieder)
    if ohne is not None:
        a["ohne_musik"] = ohne
        a["fest"].append("musik")
        a["originalton"] = ohne
    if name and name != "?andere":
        a["musik"] = name
    return t


def _auswahl_und_laenge(a, t):
    """Welche Aufnahmen, wie lang, wofür"""
    a["nur"], a["ohne"], t = bib.wuensche(t)
    foto = {"art": "eigenschaft", "wert": "foto"}
    art, rest = bib.fotowunsch(t)
    if art is not None:
        a["fotos"], t = bool(art), rest
        a["nur"] += [foto] if art == "nur" and foto not in a["nur"] else []
    a["fotos"], a["ohne"] = a["fotos"] or foto in a["nur"], [x for x in a["ohne"] if x != foto]
    if m := re.search(r"\b(?:alle\s+takes|takes?\s+(?:nebeneinander|hintereinander|vergleichen))\b", t, re.I):
        a["takes"], t = True, t[:m.start()] + " , " + t[m.end():]
    d = vs.dauer(t)
    a["dauer_s"], t = d.wert, d.text
    a["unklar"] += [x for x in (d.unklar, d.stelle) if x]
    if d.je_szene:
        a["tempo"] = round(min(2.5, max(.3, 2 / d.je_szene)), 2)        # Tempo 1 schneidet im Mittel alle zwei Sekunden
    if re.search(r"\bhdr\b|\b8k\b", t, re.I):
        a["unklar"].append("HDR" if re.search("hdr", t, re.I) else "8K")
        t = re.sub(r"\b(?:in\s+)?(?:hdr|8k)\b", " ", t, flags=re.I)
    a["ausgabe"], t = ausgabe(t)
    return t


def _untertitel(a, t):
    """An, aus oder unklar"""
    if m := re.search(r"\b(?:die\s+)?untertitel\s+(?:sind|ist|stör\w*|schöner|besser|anders|nicht\s+(?!mehr|nötig))\b[^,.;!?\n]*", t, re.I):          # weder an noch aus
        a["unklar"].append(m[0].strip())
        t = t[:m.start()] + " , " + t[m.end():]
    if m := re.search(
        rf"(?:\b(?:mit|und|bitte|{vs._NEG})\s+)*\buntertiteln?\b(?:\s+(?:bitte\s+|wieder\s+)?(?:weg\w*|raus\w*|aus\w*|abschalten|entfernen|löschen"
        rf"|nicht\s+(?:mehr|nötig)|brauch\w*(?:\s+\w+)?\s+nicht))?(?!\w)",
        t,
        re.I,
    ):
        if not re.search(rf"\b(?:{vs._NEG}|weg\w*|raus\w*|aus\w*|abschalten|entfernen|löschen|nicht)\b", m[0], re.I):
            a["untertitel"] = a["originalton"] = True
            a["fest"].append("originalton")
        t = t[:m.start()] + " , " + t[m.end():]
    return t


def _originalton_und_reihenfolge(a, t):
    """'mit Ton', 'in der Reihenfolge der Aufnahme'"""
    t = re.sub(r"(?<=\w)\s+(?:statt|anstatt|anstelle)\s+[^,.;!?]+", " ", t, flags=re.I)        # "die Hände statt der Flaschen"
    if m := re.search(r"originalton|o-ton|original-ton|mit (?:dem )?ton(?: der videos)?\b", t, re.I):
        nein = vs.verneint(t, m.start()) or re.match(r"\s+(?:weg|raus|aus)\b", t[m.end():], re.I)
        a["originalton"] = not nein
        a["fest"].append("originalton")
        t = re.sub(rf"(?:\b{vs._NEG}\s+)?(?:(?:den|mit|dem)\s+)*\b(?:originalton|o-ton|original-ton|ton der videos|(?<=mit )ton)\b", " ", t, flags=re.I)
    if m := re.search(
        r"\bin (?:der|dieser|folgender) reihenfolge\s*:?\s+(?!wie\b|der\b|und\b|aber\b|gefilmt)(\w[^.;!?\n]*,[^.;!?\n]*)", t, re.I
    ):  # die genannte Reihenfolge, nicht die der Aufnahme
        t = t[:m.start()] + " , zuerst " + " , dann ".join(x for x in re.split(r"\s*,\s*|\s+und\s+", m[1].strip()) if x.strip()) + " , " + t[m.end():]
    folge = (
        r"(?:chronologisch|der reihe nach|in der (?:(?:richtigen|zeitlichen|echten|gleichen|tatsächlichen|normalen"
        r"|selben)\s+)?reihenfolge)(?:\s+der\s+aufnahmen?)?(?:\s*,?\s+(?:so\s+)?wie\s+(?:es|sie|wir|ich|alles|gefilmt|gedreht|aufgenommen)\b[^,.;!?\n]*)?"
    )
    if m := re.search(folge, t, re.I):
        a["chronologisch"] = not vs.verneint(t, m.start())
        t = re.sub(rf"(?:\b{vs._NEG}\s+)?{folge}", " ", t, flags=re.I)
    return t


def _verneintes(a, t):
    """'nicht so hektisch', 'ohne Autos'. Was vom Verneinten kein Bild ist, trägt sich selbst ein"""
    for muster, f in ((r"nicht (?:so|zu|ganz so) (?:hektisch|schnell|wild|flott)", .8), (r"nicht (?:so|zu|ganz so) (?:langsam|lahm|ruhig|träge)", 1.2)):
        if re.search(muster, t, re.I):
            a["tempo"], t = f, re.sub(muster, " , ", t, flags=re.I)
    for m in re.finditer(r"\b(?:ohne|keine?n?r?|nicht)\s+([^,.;!?]+?)(?=[,.;!?]|\s+(?:und|aber|sondern|am|dann|lieber)\s|\s*$)", t, re.I):
        _trage_verneint_ein(a, m[1], _kern(m[1]))
        t = t.replace(m[0], " , ")
    if "uebergang" not in a["fest"] and re.search(r"überblend|weiche[nrs]? (?:übergäng|schnitt)|sanfte[nrs]? übergäng", t, re.I):
        a["uebergang"] = "weich"
        t = re.sub(r"\b(?:mit\s+)?(?:weiche|sanfte)[nrs]? (?:übergäng\w*|schnitt\w*)", " ", t, flags=re.I)
    if re.search(r"\bhart(?:e|en|er)? (?:schnitt|übergäng)", t, re.I):
        a["fest"].append("uebergang")
    return t


def _tempo(a, k):
    """Tempo nur gesamt, wenn es nicht an eine Stelle gebunden ist"""
    k = re.sub(_NORMAL, " ", k, flags=re.I)
    ganz = " , ".join(s for s in re.split(r"[,.;]", k) if not re.search(r"\b(anfang|beginn|start|ende|schluss|zuerst|erst|einstieg|refrain|strophe|drop|danach|anschließend)\b|dann", s))
    if a["tempo"] in (1.0, REGIE_TEMPO.get(a["regie"]), STIL_TEMPO.get(a["stil"])):
        if _tempowort(ganz, _RASCH):
            a["tempo"] = 1.4
        elif _tempowort(ganz, _SACHT):
            a["tempo"] = .65
    for s in re.split(r"[,.;]|\bdann\b|\bund\b", k):
        f = 1.5 if _tempowort(s, _RASCH) else .6 if _tempowort(s, _SACHT) else None
        if f and re.search(r"\b(anfang|beginn|start|zuerst|erst|einstieg)\b", s):
            a["tempo_anfang"] = f
        elif f and re.search(r"\b(ende|schluss|finale)\b", s):
            a["tempo_ende"] = f


_NORMAL = r"\b(?:wieder\s+)?normal(?:e[mnrs]?)?\s+(?:schnell|tempo|geschwindigkeit)\b"
_DER_NEUE = re.compile(r"\W*(?:mit\s+)?(?:der|die|das|dem|den)\s+((?:neu|alt|fertig|frisch|ander|klein|groß|leer|voll|sauber|dreckig|schmutzig|kaputt|repariert|rot|blau|grün|gelb|schwarz|weiß|bunt)"
                       r"e[nrms]?)\W*")
_GRUND = r"\b[a-zäöüß]{2,}(?:t|en|d)\s+(?:(?:mir|uns|ihm|ihr|ihnen|da|dann|sich|es)\s+)?sonst\b"           # „meine Kundin kippt sonst um“ sagt, warum, nicht was zu sehen ist


def _szenenwuensche(a, t):
    """Was jetzt noch dasteht, sind Bilder: 'am Anfang die Werkstatt, dann Hände'"""
    letzte, folge = None, None
    t = re.sub(          # „Messerbau: Schmiedefeuer, Schleifen“: vor dem Doppelpunkt steht das Thema
        r"(?:(?<=^)|(?<=[,.;!?\n]))([^,.;:!?\n]*\b(?!(?:Motive?|Szenen?|Inhalte?|Reihenfolge|Themen|Bilder|Ablauf|Wunsch|Wünsche|Auftrag)\b)[A-ZÄÖÜ][\w-]{3,}):\s+(?=[^.;!?\n]*,)",
        lambda m: m[1] + ", " if _kern(m[1]) and not _MARKE.search(m[1]) else m[0], t)
    for satz in re.split(r"[,.;!?\n]", t):
        if re.search(_GRUND, satz):
            continue
        for marke, s in _ordne(satz):
            if marke == "mitte":
                s = re.sub(r"\b(?:ganz|sehr|richtig)\s+langsam\b", " in Zeitlupe ", s, flags=re.I)
            eff, s = ef.im_text(ef.SZENENEFFEKT, re.sub(_NORMAL, " ", s, flags=re.I))
            stuecke = re.split(r"\s+und\s+", s)         # "20 Sekunden gehen und hochkant sein und das Auto": vorn steht nur Beiwerk
            while len(stuecke) > 1 and not _kern(stuecke[0]):
                stuecke.pop(0)
            s = " und ".join(stuecke)
            n = s.lower()
            wo = marke or ("ende" if re.search(r"\bendet\b", n) else "anfang" if re.search(r"\bbeginnt\b", n) else "ueberall")
            s = re.sub(r"\b(?:es|fang\w*|hör\w*|an(?= und|\s*$)|auf(?=\s*$)|beginnt?|endet?|anfangen|aufhören|enden)\b", " ", s, flags=re.I)
            kern = _kern(re.sub(rf"\b(?:{_RASCH}|{_SACHT})(?:e[nrsm]?|er[ens]*)?\s+(?={_TEMPONOMEN}\b)", " ", s, flags=re.I))
            davor = (re.fullmatch(r"[a-zäöüß][\w-]*\s+([A-ZÄÖÜ][\w-]+)", x["suche"]) for x in reversed(a["szenen"]))
            if marke and (m := _DER_NEUE.fullmatch(s)) and (haupt := next(filter(None, davor), None)):
                kern = f"{m[1]} {haupt[1]}"         # „am Anfang der alte Motor, am Ende der neue“
            # „Hochzeitsvideo“: zu sehen ist die Hochzeit
            kern = re.sub(r"^(?!Sprech|Musik|Lern|Erklär|Werbe|Image|Kurz|Spiel|Probe|Test)([A-ZÄÖÜ][\w-]{3,}?)(?:(?<=[tkgbh])s)?-?(?:video|film)$", r"\1", kern)
            if kern and (re.fullmatch(r"\W*(?:(?:im|in|mit|eine[mnr]?|bisschen|etwas|leicht)\s+)*[a-zäöüß]+\s+(?i:look|stil|style|optik)\W*", s)
                         or re.fullmatch(r"\W*(?:der|die|das)\s+(?:soll\w*|muss|darf)\s+(?:[a-zäöüß]+\s+)+sein\W*", s)):
                a["unklar"].append(s.strip())           # „dreckiger Look“, „der soll bunt sein“: eine Eigenschaft, kein Bild
                continue
            if re.fullmatch(r"(?:gehen|dauern|werden|laufen)", kern, re.I) or vs.zahl(kern) is not None:
                continue
            if marke and not kern and (m := re.fullmatch(r"\s*(?:der|den|dem)\s+(start)\s*", s, re.I)):
                kern = m[1]
            if marke and not kern and (m := re.search(r"\b(?:(?:die|der|den)\s+)?(farben?)\b(.*\b(?:gemischt|mischen)\b)?", s, re.I)):
                kern = m[1] + (" mischen" if m[2] else "")          # „am Anfang die Farben“: mit Ort ist das ein Bild, sonst Beiwerk
            if len(kern) >= 3 and not ef.nur_filterwort(kern) and not re.fullmatch(_NUR_EIGENSCHAFT, kern, re.I):
                if marke is None and letzte == "mitte" and not re.search(r"\b(?:über|von|zeig\w*|viele?)\b", n):
                    wo = "mitte"        # "dann Hände, Funken": gehört noch zur Aufzählung
                if wo == "mitte" and folge is None:
                    folge = len(a["szenen"])
                a["szenen"].append({"wo": wo, "suche": kern, **({"effekt": eff[0]} if eff else {})})
                letzte = wo
            elif len(kern) >= 3:
                a["unklar"].append(satz.strip())
            elif eff:
                a["effekte"].append({"wo": wo, "name": eff[0]})
    if folge is not None:   # "A, dann B, dann C": auch das erste Glied hat einen festen Platz
        for s in a["szenen"][:folge + 1]:
            if s["wo"] == "ueberall":
                if any(x["wo"] == "anfang" for x in a["szenen"]):
                    break
                s["wo"] = "anfang"


_FIRMA = r"(?:studio|shop|business|company|caf[eé]|salon|laden|firma|werkstatt|agentur|praxis|geschäft|restaurant)"
_ANREDE = re.compile(          # Namen beginnen groß, sonst ginge „Ich bin gestern Rad gefahren“ verloren
    r"(?:^|(?<=[\n.!?]))\s*(?:(?i:hi|hey|hello|hallo|moin|servus|guten\s+(?:tag|morgen|abend)|dear|liebes?)\b(?:\s+(?:(?i:there|all|zusammen|team|monk)|[A-ZÄÖÜ]\w+))?\s*[,!.\n]"
    rf"|(?i:(?:i|we)\s+(?:run|own|have|work\s+(?:at|in))|(?:ich|wir)\s+(?:habe|haben|führe|führen|betreibe|betreiben))\b[^.!?\n]*\b(?i:{_FIRMA})\b[^.!?\n]*[.!?\n]"
    r"|(?:(?i:(?:und\s+)?ich\s+bin|mein\s+name\s+ist|ich\s+heiße|i'?m|my\s+name\s+is))\s+[A-ZÄÖÜ]\w+[^.!?\n]*[.!?\n]"
    r"|(?i:cheers|thanks(?:\s+a\s+lot)?|thank\s+you|best(?:\s+(?:wishes|regards))?|kind\s+regards|(?:liebe|viele|beste|schöne)\s+grüße|vielen\s+dank|danke(?:\s+dir)?|lg|vg|mfg|gruß)\b"
    r"[,!.]?\s*(?:[A-ZÄÖÜ]\w+)?\s*$)")


def ohne_anrede(text):
    """„Hallo, ich bin Jana aus Leipzig und habe ein Studio. ... Liebe Grüße“: Wer schreibt, ist nicht zu sehen. Nur bei ganzen Absätzen, sonst könnte es der Wunsch sein."""
    if len(re.findall(r"[^.!?\n]{12,}(?:[.!?\n]|$)", text)) < 3:
        return text
    for _ in range(3):
        text = _ANREDE.sub(" ", text)
    return text.strip()


_GIPFEL = r"(?:große[rn]?\s+)?(?:(?:höhepunkt|climax|payoff)\w*|wow[\s-]?moment)"
_HOEHEPUNKT = re.compile(
    rf"(?:^|(?<=[,;.!?\n]))\s*(?:und\s+)?(?:(?:der|den|am|zum|als|beim|the|mein|unser)\s+)?{_GIPFEL}\s*(?::|=|-)?\s*(?:(?:ist|is|soll|kommt|wird|zeig\w*|sieht\s+man|sehen\s+wir)\s+)?"
    r"(?!in\b|mitte\b|am\b|zeit)(?P<was>[^,;.!?\n]{3,}?)(?:\s+(?:sein|zeigen|kommen|zu\s+sehen|sehen))?\s*(?=$|[,;.!?\n]|\bund\s+(?:am|dann|danach|zum)\b)"
    r"|\balles\s+(?:soll|läuft|muss)\s+auf\s+(?P<ziel>[^,;.!?\n]+?)\s+(?:zu(?:laufen|steuern)?|hinaus(?:laufen)?)\b", re.I)


def hoehepunkt(text):
    """„Höhepunkt: der Kuss“, „alles läuft auf die fertige Maschine zu“ -> (["Kuss"], Rest)"""
    aus = []

    def nimm(m):
        if not (kern := _kern(vs.glatt(m["was"] or m["ziel"]))):
            return m[0]
        aus.append(kern)
        return ", "
    return aus, _HOEHEPUNKT.sub(nimm, text)


def regeln(text, lieder=()):
    """Satz -> Auftrag ohne Sprachmodell. lieder: vorhandene Musikdateien, damit ihre Namen erkannt werden."""
    a = json.loads(json.dumps(LEER))
    if vs.ist(text, "egal", "nein"):
        return a
    aufbau = kapitel.deute(_haelften(ohne_anrede(text)))           # zuerst: Längen und Bilder darin gelten nur für ihr Kapitel
    a["kapitel"], a["unklar"] = aufbau["kapitel"] or [], list(aufbau["unklar"])
    a["kapiteltitel"] = aufbau["titel"] is not False
    dazu = beiwerk.deute(aufbau["rest"])
    nicht_so = []
    text = re.sub(r"\b(?:outro|abspann)\s+mit\s+(?:(?:der|den|dem|meine[rnm]?|unsere[rnm]?)\s+)?(?:adresse|telefonnummer|nummer|web(?:seite|site)|homepage|kontakt\w*|öffnungszeiten)\b(?!\s*[:\"„“»])",
                  lambda m: nicht_so.append(m[0]) or ", ", dazu["rest"], flags=re.I)
    text = englisch.deutsch(ohne_endung(text))
    # „Nächte in der Werkstatt, um meinen Traum zu leben“: Wozu, ist nicht zu sehen
    text = re.sub(r"\s*,?\s+um\s+(?:[^\W\d]+\s+){1,5}zu\s+(?!sehen|zeigen)[^\W\d]+en\b(?=\s*(?:$|[,;.!?\n]))|\s*,?\s+um\s+zu\s+zeigen\b[^,;.!?\n]*", " ", text, flags=re.I)
    gipfel, text = hoehepunkt(text)
                       # „nicht mit der Maschine anfangen“, „schwarzweiß außer der roten Tinte“: kann monk nicht, also sagen statt still weglassen
    text = re.sub(r"\bnicht\s+(?:am\s+(?:Anfang|Ende)\s+[^,;.!?]+|mit\s+[^,;.!?]+?\s+(?:anfangen|beginnen|starten|aufhören|enden))(?=\s*(?:$|[,;.!?]|\b(?:sondern|aber|und)\b))(?:\s*,?\s*sondern)?"
                  r"|(?<=schwarzweiß)\s+(?:außer|except|bis\s+auf|aber\s+nicht)\s+[^,;.!?]+", lambda m: nicht_so.append(m[0].strip(" ,")) or ", ", text, flags=re.I)
    t = " " + vs.ordnungspunkte(woertlich(text.strip())) + " "
    a["titel"], a["abspann"], t = text_an_stelle(t)
    a["unklar"] += nicht_so
    x, t = beschriftung(t, "abspann") if re.search(rf"abspann[^,;]{{0,25}}?(?:{WOERTLICH})", t, re.I) else (None, t)
    a["abspann"] = x or a["abspann"]
    x, t = beschriftung(t) if re.search(rf"(?:titel|überschrift|schriftzug|text)[^,;]{{0,25}}?(?:{WOERTLICH})", t, re.I) else (None, t)
    a["titel"] = x or a["titel"]
    t = " " + vs.frage_heisst_bitte(vs.glatt(t).strip()) + " "
    for feld in ("stabil", "ton_rein"):
        an, t = ruhe_und_ton(feld, t)
        if an is not None:
            a[feld] = an
            a["originalton"] = a["originalton"] or feld == "ton_rein" and an
    a["kamera_nur"], a["kamera_ohne"], t = kamera.wunsch(t)
    t = _stelle_verneinungen_um(t)
    t = _logo_titel_abspann(a, t)
    t = _kein_bild(a, _geht_nicht_oder_noch_nicht(a, t))
    t, form = _bildrate_und_verhaeltnis(a, t)
    t = _ton_und_musik(a, t, lieder)
    t = _auswahl_und_laenge(a, t)
    t = _untertitel(a, t)
    a["format"], a["aufloesung"], t = format_und_groesse(t, form)
    t = _schluss(a, t)          # noch einmal, jetzt ohne Länge und Format dazwischen
    t = _originalton_und_reihenfolge(a, t)
    t = _verneintes(a, t)
    t = _gestaltung(a, t)
    _tempo(a, t.lower())
    _szenenwuensche(a, t)
    a["szenen"] = dazu["wuensche"] + a["szenen"] + [{"wo": "hoehepunkt", "suche": x} for x in gipfel[:1]]
    leise = dazu["felder"].pop("geraeusche_db", 0)
    if dazu["felder"].get("wirkung") == ["weg"]:
        dazu["felder"]["wirkung"] = []
    if "schnitte" in dazu["felder"].get("wirkung", []) and not a["bogen"]:
        dazu["felder"].setdefault("bogen", "wellen")            # beim ersten Schnitt wechseln auch die Längen
    a["fest"] += ["bogen"] if "bogen" in dazu["felder"] else []       # auch „ohne Spannungsbogen“ ist ein Wunsch
    a.update(dazu["felder"], **({"geraeusche_db": leise} if leise and dazu["felder"].get("geraeusche") else {}))
    if a["untertitel_art"]:
        a["fest"].append("originalton")
    a["unklar"] += [x for x, (_, was, wert) in zip(dazu["klar"], dazu["szenen"]) if wert]         # „Szene 3 Name ...“ geht erst, wenn es Szenen gibt
    a["fest"] = sorted(set(a["fest"]))
    return a


_NUR_EIGENSCHAFT = r"kleiner|größer|höher|tiefer|schöner|besser|anders|abrupt\w*|plötzlich\w*|gelb|fett"
REGIE_TEMPO = {k: v[1].get("tempo") for k, v in ef.REGIE.items()}
STIL_TEMPO = {k: v[2].get("tempo") for k, v in ef.STIL.items()}


ANWEISUNG = (
    """Du übersetzt einen Videoauftrag in JSON. Antworte NUR mit JSON, ohne Erklärung. Felder:
dauer_s (Zahl oder null), kapitel (Liste aus {"titel":"Überschrift","szenen":["was man sieht"],"dauer_s":Zahl oder null}, nur wenn Kapitel gewünscht sind), format ("""
    + ",".join(f'"{f}"' for f in fo.MASSE)
    + """ oder null), szenen (Liste aus {"wo":"anfang|mitte|ende|ueberall|hoehepunkt","suche":"kurze deutsche Bildbeschreibung, was man SIEHT"}, in Reihenfolge),
meiden (Liste kurzer Bildbeschreibungen), tempo (0.4 sehr ruhig bis 1 normal bis 2 sehr schnell), tempo_anfang und tempo_ende (Faktor nur für diesen Teil, \
sonst 1), titel, abspann (Text oder null), originalton (true/false),
chronologisch (true/false), musik (Dateiname, mehrere mit " + " in Reihenfolge, "alle" oder null), ohne_musik (true bei Wunsch ohne Musik), aufloesung (2160 \
bei Wunsch nach 4K, 1080 oder null), fps (24, 25, 30, 50, 60 oder null),
uebergang ("schnitt" oder einer aus: """
    + ", ".join(ef.UEBERGANG)
    + """),
stil (null oder einer aus: """
    + ", ".join(ef.STIL)
    + """), filter (Liste aus [name, staerke 0 bis 1], Namen: """
    + ", ".join(ef.FILTER)
    + """),
effekte (Liste aus {"wo":"anfang|mitte|ende|ueberall","name": einer aus: """
    + ", ".join(ef.SZENENEFFEKT)
    + """}), farbangleich (true/false), hook (true bei Wunsch nach starkem Einstieg), stille (true bei Wunsch nach Stille vor dem Höhepunkt).
Einschränkungen nach Zeit, Ort oder Farbe der Aufnahmen ("nur Clips vom Samstag", "alles aus Stuttgart") gehören NICHT in szenen, darum kümmert sich das Programm.
Stil, Filter und Effekte nur setzen, wenn sie gewünscht sind.
Erfinde keine Wünsche. Nutze für "suche" möglichst Begriffe, die zum vorhandenen Material passen."""
)


def _texte(x):
    """Liste kurzer Texte. Ein einzelner Text wird an Kommas geteilt, alles andere fällt weg."""
    x = x.split(",") if isinstance(x, str) else x if isinstance(x, list) else []
    return [t.strip()[:120] for t in x if isinstance(t, str) and t.strip()]


def _zahl(z, unten, oben):
    """Echte Zahl im Bereich, sonst None. NaN und true zählen nicht."""
    return float(min(oben, max(unten, z))) if isinstance(z, (int, float)) and not isinstance(z, bool) and z == z else None


def pruefe(d):
    """Übernimmt nur Felder mit gültigen Werten. Ein Sprachmodell darf den Ablauf nie zum Absturz bringen."""
    a = json.loads(json.dumps(LEER))
    if not isinstance(d, dict):
        raise ValueError("kein JSON-Objekt")
    liste = lambda k: d[k] if isinstance(d.get(k), list) else [d[k]] if isinstance(d.get(k), (dict, str)) else []
    name = lambda x, tab: isinstance(x, str) and x in tab
    z = _zahl(d.get("dauer_s"), 0, 6 * 3600)
    a["dauer_s"] = z if z else vs.dauer(d["dauer_s"]).wert if isinstance(d.get("dauer_s"), str) else None
    for k, tab in (("format", tuple(fo.MASSE)), ("fps", fo.RATEN)):
        if d.get(k) in tab:
            a[k] = d[k]
    for s in liste("szenen"):
        s = {"suche": s} if isinstance(s, str) else s
        if isinstance(s, dict) and isinstance(s.get("suche"), str) and s["suche"].strip():
            a["szenen"].append(
                {
                    "wo": s.get("wo") if s.get("wo") in WO else "ueberall",
                    "suche": s["suche"].strip()[:120],
                    **({"effekt": s["effekt"]} if name(s.get("effekt"), ef.SZENENEFFEKT) else {}),
                }
            )
    a["kapitel"], a["kapiteltitel"] = kapitel.gueltig(d.get("kapitel")), d.get("kapiteltitel") is not False
    a["meiden"] = _texte(d.get("meiden"))
    for f in ("tempo", "tempo_anfang", "tempo_ende"):
        a[f] = _zahl(d.get(f), .3, 2.5) or 1.0
    for f in ("titel", "abspann", "musik"):
        if isinstance(d.get(f), str) and d[f].strip():
            a[f] = d[f].strip()[:120]
    if isinstance(d.get("musik"), list):
        a["musik"] = " + ".join(_texte(d["musik"])) or None
    a["aufloesung"] = {2160: 2160, 1080: 1080, "2160": 2160, "1080": 1080, "4k": 2160}.get(
        d["aufloesung"].lower() if isinstance(d.get("aufloesung"), str) else d["aufloesung"] if isinstance(d.get("aufloesung"), int) else None
    )
    for k in ("musik_db", "originalton_db"):
        if isinstance(d.get(k), (int, float)) and not isinstance(d[k], bool):
            a[k] = max(-24, min(12, d[k]))
    a["untertitel"] = d.get("untertitel") is True
    a["ausgabe"] = name(d.get("ausgabe"), AUSGABE) and d["ausgabe"] or None
    a["originalton"], a["chronologisch"], a["ohne_musik"] = d.get("originalton") is True, d.get("chronologisch") is True, d.get("ohne_musik") is True
    if name(d.get("uebergang"), ef.UEBERGANG):
        a["uebergang"] = d["uebergang"]
    for f in liste("filter"):
        n, v = (f[0], f[1] if len(f) > 1 else .5) if isinstance(f, list) and f else (f, .5)
        if name(n, ef.FILTER) and _zahl(v, 0, 1) is not None:
            a["filter"].append([n, _zahl(v, 0, 1)])
    for e in liste("effekte"):
        if isinstance(e, dict) and name(e.get("name"), ef.SZENENEFFEKT):
            a["effekte"].append({"wo": e.get("wo") if e.get("wo") in WO else "ueberall", "name": e["name"]})
    a["nur"], a["ohne"], a["fotos"], a["takes"] = bib.gueltig(d.get("nur")), bib.gueltig(d.get("ohne")), d.get("fotos") is True, d.get("takes") is True
    a["kamera_nur"], a["kamera_ohne"] = kamera.gueltig(d.get("kamera_nur")), kamera.gueltig(d.get("kamera_ohne"))
    a["farbangleich"], a["hook"], a["stille"] = (d.get(x) is True for x in ("farbangleich", "hook", "stille"))
    if name(d.get("regie"), ef.REGIE):
        ef.wende_regie_an(a, d["regie"])
    if name(d.get("stil"), ef.STIL):
        ef.wende_stil_an(a, d["stil"])
    return a


def lade_einstellungen():
    """~/.config/autovideomonk/einstellungen.env: Zeilen wie MONK_LLM_URL=... Umgebungsvariablen haben Vorrang."""
    p = einstellungsdatei()
    if p.exists():
        for z in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(MONK_\w+)\s*=\s*(.*?)\s*$", z)
            if m and m[2]:
                os.environ.setdefault(m[1], m[2].strip("\"'"))


def chat(nachrichten, zeit=90):
    """Eine Anfrage an den OpenAI-kompatiblen Server, Antwort als JSON-Objekt."""
    from .router import frage_json
    return frage_json(nachrichten, zeit)


def frage_llm(text, material, musik):
    return pruefe(chat([
        {"role": "system", "content": ANWEISUNG},
        {"role": "user", "content": f"Material: {json.dumps(material, ensure_ascii=False)[:6000]}\nMusik: {musik}\nAuftrag: {text}"}]))


HANDFEST = (
    "untertitel",
    "musik_db",
    "originalton_db",
    "teilpegel",
    "dauer_s",
    "format",
    "aufloesung",
    "fps",
    "ausgabe",
    "ohne_musik",
    "musik",
    "titel",
    "abspann",
    "logo",
    "logo_ecke",
    "titel_groesse",
    "titel_lage",
    "stellen",
    "szenen",
    "meiden",
    "nur",
    "ohne",
    "fotos",
    "kamera_nur",
    "kamera_ohne",
    "gruen",
    "bogen",
    "verbessern",
    "blau",
    "vorbild",
    "geraeusche",
    "geraeusche_db",
    "wirkung",
    "untertitel_art",
    "musik_passend",
    "takes",
    "kapitel",
    "kapiteltitel",
)


_LOOKWORT = r"\s+(?:(?:etwas|bisschen|viel|deutlich|bitte|ganz|in)\s+)*(?:heller|dunkler|wärmer|kälter|kühler|bunter|blasser|schwarz-?\s?wei(?:ß|ss)|sepia)\s*$"


def look_an_stelle(t):
    """'am Anfang heller', 'am Ende die Maschine in schwarzweiß' -> ([["anfang", "belichtung", .5]], Rest). Gilt nur für die erste oder letzte Szene."""
    aus, stuecke = [], re.split(r"(\s*[,.;!?\n]\s*|\s+(?:und|dann)\s+(?=(?:am|zum|zu)\s))", t)
    for i in range(0, len(stuecke), 2):
        s = stuecke[i]
        anf, end = re.search(vs._ANF, s, re.I), re.search(vs._END, s, re.I)
        if bool(anf) == bool(end) or re.search(r"\b(?:nicht|kein\w*|ohne|weniger|wieder|weg|raus|alles)\b", s, re.I):
            continue
        f, rest = ef.im_text(ef.FILTER, re.sub(rf"(?:\b(?:am|zu|zum|im|der|den|das|die)\s+)*(?:{vs._ANF}|{vs._END})", " ", s, flags=re.I))
        motiv = vs._motiv(rest)
        if not f or motiv and not re.search(_LOOKWORT, s, re.I):          # "am Ende das Haus im Korn" ist ein Bild
            continue
        aus += [["anfang" if anf else "ende", x, .3 if re.search(r"\b(?:bisschen|etwas|leicht)\b", s, re.I) else .5] for x in f]
        stuecke[i] = re.sub(_LOOKWORT, "", s, flags=re.I) if motiv else " "
    return aus, "".join(stuecke) if aus else t


def stelle_schild(a, w):
    """Größe und Platz der Schrift, siehe vs.schild. "Größer" zählt von der jetzigen Größe aus"""
    if "mal" in w:
        a["titel_groesse"] = round(min(2.0, max(.5, a["titel_groesse"] * w["mal"])), 2)
    a["titel_lage"] = w.get("lage", a["titel_lage"])
    return {k: a[k] for k in ("titel_groesse", "titel_lage")}


def stelle_ein(a, paare):
    """Lautstärkewünsche aus vs.pegel auf den Auftrag a: liefert nur die geänderten Felder"""
    neu, teil = {}, dict(a.get("teilpegel") or {})
    for k, db in zip((paare or ())[::2], (paare or ())[1::2]):
        if "@" not in k:
            neu[k] = max(-24, min(12, neu.get(k, a.get(k) or 0) + db))
            continue
        jetzt = teil.get(k, 0)
        teil[k] = vs.STUMM if db == vs.STUMM else max(-24, min(12, (0 if jetzt == vs.STUMM else jetzt) + db))
        neu["teilpegel"] = {x: y for x, y in teil.items() if y}
    return neu


def schild_text(a):
    """['größer', 'unten'], leer bei den üblichen Werten"""
    m = a["titel_groesse"]
    return ["größer" if m > 1 else "kleiner"] * (m != 1) + [{"mitte": "in der Mitte"}.get(a["titel_lage"], a["titel_lage"])] * (a["titel_lage"] != "oben")


def ton_text(a):
    """['Musik leiser', 'Originalton am Ende aus']"""
    was = {"musik_db": "Musik", "originalton_db": "Originalton"}
    aus = [f"{n} {'lauter' if a[k] > 0 else 'leiser'}" for k, n in was.items() if a.get(k)]
    for k, db in (a.get("teilpegel") or {}).items():
        k, wo = k.split("@")
        aus.append(f"{was[k]} am {wo.capitalize()} {'aus' if db == vs.STUMM else 'lauter' if db > 0 else 'leiser'}")
    return aus


def ergaenze(a, text, lieder=()):
    """Was eindeutig im Satz steht, darf das Sprachmodell nicht verschlucken."""
    r = regeln(text, lieder)
    for k in HANDFEST:
        if a[k] == LEER[k] and r[k] != LEER[k]:
            a[k] = r[k]
    if r["stellen"]:            # "am Ende schwarzweiß" meint nicht das ganze Video
        a["filter"] = [f for f in a["filter"] if f[0] in {x[0] for x in r["filter"]} or f[0] not in {x[1] for x in r["stellen"]}]
    if r["format"] and fo.verhaeltnis(text)[:2] != (None, None):         # "4:5 für Instagram": die Zahl gilt, nicht das Wort
        a["format"] = r["format"]
    a["fps"] = r["fps"] or a["fps"]
    a["originalton"] = a["originalton"] or r["ohne_musik"] or r["untertitel"]
    a["fest"], a["unklar"], a["schon"] = r["fest"], r["unklar"], r["schon"]
    a["szenen"] = [s for s in a["szenen"] if s["wo"] != "ende" or not vs.schlussblende("am Ende " + s["suche"])]
    return a


def verstehe(text, material=None, musik=None, melde=print):
    a = None
    from . import router
    ohne = kapitel.deute(text)["rest"]          # die Kapitel sind schon verstanden, sonst kämen ihre Bilder doppelt
    if router.da() and ohne:
        try:
            a, wer = ergaenze(frage_llm(ohne, material or {}, musik or []), text, musik or []), "Sprachmodell"
        except Exception as f:   # Netz, falsches JSON, falscher Schlüssel: Arbeit geht trotzdem weiter
            melde(f"Sprachmodell nicht nutzbar ({type(f).__name__}), nehme die eingebauten Regeln.")
    if a is None:
        a, wer = regeln(text, musik or []), "eingebaute Regeln"
    for x in a.pop("schon"):
        melde(x)
    for x in a["unklar"]:
        melde((fo.absage(x) or f"„{x}“ kann ich so nicht umsetzen, der Rest wird gebaut") + ".")
    return a, wer
