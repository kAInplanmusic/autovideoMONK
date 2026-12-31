"""Was zu einer Szene dazukommt: Name im Bild, zweites Bild daneben, neuer Hintergrund statt Grün, Farben nach einem Vorbild, Geräusche auf den Schnitten.

Hier steht, wie man es sagt (deute) und wie es in den Schnittplan kommt (setze). Gerechnet wird in zusammen.py, titel.py und klang.py.
"""
import re

from . import klang, wirkung

_SZ = r"(?:(?:in|bei|zu|an|auf|at|in|on|für|for)\s+)?(?:der\s+|die\s+|the\s+)?(?:(?:szene|scene|shot)\s+(?P<nr>\d+)|(?P<ord>erste[nr]?|letzte[nr]?|first|last)\s+(?:szene|scene|shot))"
_ENDE = r"(?=\s*(?:$|[,.;!?\n]|\b(?:und|and|aber|but|dann|then)\b))"
_DATEI = r"[\w äöüÄÖÜß()&+-]*[\w)]\.(?:jpe?g|png|webp|bmp|heic|mp4|mov|mkv|webm|avi|m4v)"
_WEG = r"(?:wieder\s+)?(?:weg|raus|aus|entfernen|löschen|off|away|remove)"
_NAMEN = r"(?:name(?:ns)?(?:n|\s?schild(?:er)?|\s?einblendung(?:en)?|\s?tags?)?|bauchbinden?|lower[\s-]?thirds?)"
_GRUEN = r"(?:(?:grüne?[nrsm]?|blaue?[nrsm]?|green|blue)\s*(?:hintergrund|background|wand|tuch|fläche|screens?)|green\s?screens?|blue\s?screens?|chroma\s?key)"
_NEBEN = {"nebeneinander": "neben", "side by side": "neben", "übereinander": "ueber", "untereinander": "ueber",
          "gleichzeitig": None, "zugleich": None, "at the same time": None, "geteilt": None}
_TEILEN = r"(?:nebeneinander|side\s+by\s+side|übereinander|untereinander|gleichzeitig|zugleich|at\s+the\s+same\s+time|geteilt)"
_VIELE = {"vier": 4, "sechs": 4, "neun": 9, "four": 4, "nine": 9}
FARBEN = {"schwarz": "black", "weiß": "white", "weiss": "white", "grau": "gray",
          "schwarzen": "black", "weißen": "white", "grauen": "gray", "black": "black", "white": "white", "gray": "gray", "grey": "gray"}


def _nr(m):
    return int(m["nr"]) if m["nr"] else 1 if m["ord"][0].lower() in "ef" else -1


def _sauber(t):
    t = re.sub(r"^[\s„“”\"'‚‘:,-]+|[\s„“”\"'‚‘,.;:!-]+$", "", " ".join(t.split()))
    return re.sub(r"^(?:der|die|das|dem|den|einem?|einer?n?|the|a|an)\s+(?=\S)", "", t, flags=re.I)


def _name(text):
    """„Maria Muster, Tätowiererin aus Köln und Szene 5 heller“ -> (["Maria Muster", "Tätowiererin aus Köln"], Rest)"""
    if m := re.match(r"\s*[„“\"]([^„“”\"]+)[“”\"]", text):
        rest, text = text[m.end():], m[1]
    else:
        m = re.search(r"\s*(?:[;!?\n]|\.(?:\s|$)|,?\s*(?:\b(?:und|and|dann|then)\s+)?(?=\b(?:szene|scene)\s+\d))", text, re.I)
        rest, text = (text[m.start():], text[:m.start()]) if m else ("", text)
    teile = [_sauber(x) for x in re.split(r"\s*,\s*|\s+[–—|/-]\s+", text, maxsplit=1)]
    return ([teile[0], teile[1] if len(teile) > 1 else ""], rest) if teile[0] else (None, rest)


def _teile(n):
    return 9 if n and n > 6 else 4


def deute(text):
    """Text -> {"felder": Auftragsfelder, "szenen": [(Nummer, was, Wert)], "klar": [Wortlaut], "wuensche": [Wunsch mit „neben“], "rest": übriger Text}"""
    aus = {"felder": {}, "szenen": [], "klar": [], "wuensche": []}

    def nimm(muster, f):
        nonlocal text
        ab = 0
        while m := re.compile(muster, re.I).search(text, ab):
            r = f(m)
            if r is False:              # doch nicht gemeint
                ab = m.end()
                continue
            aus["klar"].append(_sauber(m[0]))
            text = text[:m.start()] + (r if isinstance(r, str) else "") + text[m.end():]

    def szene(m, was, wert):
        aus["szenen"].append((_nr(m), was, wert))

    # --- Namen ---
    nimm(rf"(?:{_SZ}\s+(?:bitte\s+)?(?:ohne|without)\s+(?:den\s+|die\s+)?{_NAMEN}|(?:den\s+|die\s+|das\s+)?{_NAMEN}\s+{_SZ.replace('<nr>', '<nr2>').replace('<ord>', '<ord2>')}\s+{_WEG})\b",
         lambda m: aus["szenen"].append((int(m["nr"] or m["nr2"] or 0) or (1 if (m["ord"] or m["ord2"])[0].lower() in "ef" else -1), "name", None)))
    nimm(rf"\b(?:alle\s+|die\s+)?{_NAMEN}\s+(?:alle\s+)?{_WEG}\b"
         r"|\b(?:ohne|keine|no|without)\s+(?:namens?\s?(?:schilder|einblendung(?:en)?)|bauchbinden?|lower[\s-]?thirds?)\b", lambda m: aus["szenen"].append((None, "name", None)))

    def name(m):
        nonlocal text
        wert, rest = _name(text[m.end():])
        if not wert or len(wert[0]) > 60 or not re.search(r"\w", wert[0]) or re.match(r"(?:der|die|das|größer|kleiner|weg|raus|ändern|oben|unten)\b", text[m.end():].strip(), re.I):
            return False
        szene(m, "name", wert)
        text = text[:m.end()] + "\0" + rest
        return None
    nimm(rf"{_SZ}\s*(?:[:,–-]\s*)?(?:(?:mit|with|bitte|den|dem|der|als|the|a)\s+)*{_NAMEN}\s*(?:(?:einblenden|zeigen|ist|is)\b)?\s*[:=]?\s+(?=\S)", name)
    nimm(rf"\b{_NAMEN}\s+{_SZ}\s*(?:(?:einblenden|zeigen|ist|is)\b)?\s*[:=]?\s+(?=\S)", name)
    text = text.replace("\0", "")

    # --- Zwei Bilder ---
    nimm(rf"{_SZ}\s+(?:bitte\s+)?(?:wieder\s+)?(?:allein|einzeln|alone|nur\s+ein\s+bild|ohne\s+(?:teilung|split\s?screen|mosaik|(?:das\s+)?zweite[sn]?\s+bild))\b", lambda m: szene(m, "dazu", None))
    nimm(rf"{_SZ}\s+(?:und|\+|mit|and|with)\s+(?:(?:szene|scene)\s+)?(?P<zwei>\d+)\s+(?:(?:bitte|direkt|im\s+bild|laufen|zeigen)\s+)*(?P<art>{_TEILEN})\b",
         lambda m: szene(m, "dazu", {"art": _NEBEN.get(" ".join(m["art"].lower().split())), "szene": int(m["zwei"])}))
    nimm(rf"{_SZ}\s+(?:(?:als|as|im|in|a|ein)\s+)*(?:mosaik|raster|gitter|bilderwand|mosaic|grid)(?:\s+(?:mit|aus|with|of)\s+(?P<n>\d+|vier|sechs|neun|four|nine)(?:\s+(?:bilder[n]?|clips?|videos?|images|pictures|teilen))?)?\b",
         lambda m: szene(m, "dazu", {"art": "gitter", "n": _teile(_VIELE.get((m["n"] or "4").lower()) or int(m["n"] or 4))}))
    nimm(rf"{_SZ}\s+(?:(?:als|as|im|in|a|ein)\s+)*(?P<art>bild[\s-]+im[\s-]+bild|picture[\s-]+in[\s-]+picture|(?:geteilt(?:es)?(?:\s+bild)?|zweigeteilt|split[\s-]?screen|nebeneinander|übereinander|side\s+by\s+side))"
         rf"\s+(?:mit|with|und|and)\s+(?P<was>[^,.;!?\n]+?){_ENDE}",
         lambda m: szene(m, "dazu", {"art": "klein" if re.match(r"bild|pic", m["art"], re.I) else "ueber" if m["art"].lower().startswith("über") else None,
                                     **({"szene": int(n[1])} if (n := re.fullmatch(r"(?:szene|scene)\s+(\d+)", m["was"].strip(), re.I)) else {"suche": _sauber(m["was"])})}))
    wo = r"(?:(?P<wo>am\s+anfang|zuerst|am\s+ende|zum\s+schluss|in\s+der\s+mitte|at\s+the\s+(?:beginning|start|end)|in\s+the\s+middle)\s+)?"
    ort = lambda m: "ueberall" if not m["wo"] else "anfang" if re.search("anfang|zuerst|beginn|start", m["wo"], re.I) else "mitte" if re.search("mitt|middle", m["wo"], re.I) else "ende"
    was = r"(?:(?!\b(?:und|and|links|rechts|left|right|am|at)\b)[^,.;!?\n])+?"

    def neben(m, art):
        a, b = _sauber(m["a"]), _sauber(m["b"])
        if len(a) < 3 or len(b) < 3 or re.search(r"\b(?:szene|scene|logo|titel|schrift|text)\b|\d", a + " " + b, re.I):
            return False
        if re.search(r"[A-ZÄÖÜ]", a) and not re.search(r"[A-ZÄÖÜ]", b) and " " not in b:
            b += " " + re.findall(r"[A-ZÄÖÜ][\w-]+", a)[-1]          # „links die leere Wand, rechts die fertige“
        aus["wuensche"].append({"wo": ort(m), "suche": a, "neben": b, "art": art})
        return " , "
    nimm(rf"\b{wo}(?:links|on\s+the\s+left|oben)\s+(?P<a>{was})\s*(?:,|\bund\b|\band\b)\s*(?:und\s+|and\s+)?(?:daneben\s+)?(?:rechts|on\s+the\s+right|unten)\s+(?P<b>{was}){_ENDE}",
         lambda m: neben(m, "ueber" if re.search(r"\boben\b.*\bunten\b", m[0], re.I) else "neben" if re.search(r"\blinks\b|left", m[0], re.I) else None))
    nimm(rf"\b{wo}(?P<a>{was})\s+(?:und|and)\s+(?P<b>{was})\s+(?:(?:im\s+bild|direkt|genau)\s+)?(?P<art>nebeneinander|side\s+by\s+side|übereinander|untereinander|gleichzeitig\s+im\s+bild)\b",
         lambda m: neben(m, _NEBEN.get(m["art"].lower())))

    # --- Hintergrund ---
    hinten = rf"(?P<was>{_DATEI}|[^,.;!?\n]+?)"
    nimm(rf"\b(?:(?:den|die|das|the)\s+)?{_GRUEN}\s+(?:bitte\s+)?(?:{_SZ}\s+)?(?:nicht\s+(?:ersetzen|austauschen)|(?:so\s+)?lassen|behalten|keep)\b",
         lambda m: szene(m, "hinten", None) if m["nr"] or m["ord"] else aus["felder"].update(blau=None) if re.search("blau|blue", m[0], re.I) else aus["felder"].update(gruen=None))
    ersatz = r"(?:\s+(?:ersetzen|austauschen|tauschen|auswechseln|setzen|legen|zeigen))?"
    for muster in (rf"(?:{_SZ}\s*:?\s*)?(?:(?:ersetze?|tausche?|replace|swap)\s+)?(?:(?:den|die|das|the)\s+)?(?:{_GRUEN})\s*"
                   rf"(?:(?:durch|gegen|mit|with|by|:)|(?:weg|raus),?\s+(?:und\s+)?(?:dahinter|stattdessen))\s*{hinten}{ersatz}{_ENDE}",
                   rf"(?:{_SZ}\s*:?\s*)?(?:(?:zeig|setz|leg|put)e?\s+)?(?:statt|instead\s+of|hinter|behind|anstelle)\s+(?:(?:des|dem|den|der|the)\s+)?(?:{_GRUEN})s?\s+{hinten}{ersatz}{_ENDE}"):
        nimm(muster, lambda m: szene(m, "hinten", _sauber(m["was"])) if m["nr"] or m["ord"]
             else aus["felder"].update({"blau" if re.search("blau|blue", m[0][:m.start("was") - m.start()], re.I) else "gruen": _sauber(m["was"])}))
    nimm(rf"{_SZ}\s*:?\s*(?:den\s+|the\s+)?(?:hintergrund|background)\s*(?:durch|gegen|mit|with|by|:)\s*{hinten}{ersatz}{_ENDE}", lambda m: szene(m, "hinten", _sauber(m["was"])))

    # --- Farben nach Vorbild ---
    farbe = r"(?:(?:die|den|mit|the|with)\s+)*(?:(?:gleiche[rnsm]?|selbe[rnsm]?|same)\s+)?(?:farben?|farbstimmung|farblook|look|colou?rs?|(?:color\s+)?grading)"
    nimm(rf"\b(?:{farbe}\s+)?(?:ohne\s+(?:das\s+)?vorbild|vorbild\s+{_WEG})\b", lambda m: aus["felder"].update(vorbild=None))
    nimm(rf"\b{farbe}\s+(?:bitte\s+)?(?:(?:so\s+)?wie|nach|von|aus|like|from|as)\s+(?:(?:im|auf|in|dem|der|the|vom|bild|foto|image|photo|from)\s+)*(?P<d>{_DATEI})\b(?:\s+angleichen)?",
         lambda m: aus["felder"].update(vorbild=_sauber(m["d"])))
    nimm(rf"\b{farbe}\s+(?:bitte\s+)?(?:(?:so\s+)?wie|nach|von|like|from)\s+(?:(?:in|bei|der)\s+)*(?:szene|scene)\s+(?P<n>\d+)\b(?:\s+angleichen)?",
         lambda m: aus["felder"].update(vorbild=int(m["n"])))
    nimm(rf"\b{farbe}\s+(?:bitte\s+)?(?:(?:so\s+)?wie|nach|von|like|from)\s+(?:(?:im|auf|dem|the|my|meinem|unserem)\s+)*"
         r"(?:vorbild|referenz(?:bild)?|reference(?:\s+(?:image|photo))?)\b", lambda m: aus["felder"].update(vorbild="?"))

    # --- Geräusche auf den Schnitten ---
    schnitte = r"(?:(?:auf|an|bei|zu|zwischen|on|at|for)\s+(?P<alle>(?:(?:allen?|den|jede[mn]|the|every|each|all)\s+)*)(?:schnitt\w*|übergäng\w*|übergang|cuts?|transitions?|szenenwechsel\w*))"
    nimm(rf"\b(?:(?:ohne|keine?|no|without)\s+(?:(?:schnitt|übergangs)\s?(?:geräusche?|sounds?)|{klang.WORT}\s+{schnitte}|sound\s?effe[ck]ts?|soundeffekte?|sfx|whoosh\w*)"
         rf"|(?:die\s+)?(?:(?:schnitt|übergangs)\s?(?:geräusche?|sounds?)|sound\s?effe[ck]te?s?|whoosh\w*)\s+{_WEG})\b",
         lambda m: aus["felder"].update(geraeusche=None))
    nimm(rf"\b(?:(?:die\s+)?(?:(?:schnitt|übergangs)\s?(?:geräusche?|sounds?)|soundeffekte?|{klang.WORT}\s+{schnitte}))\s+(?:(?:etwas|viel|bitte|a\s+bit)\s+)*(?P<wie>leiser|lauter|quieter|louder)\b",
         lambda m: aus["felder"].update(geraeusche_db=6 if m["wie"].lower() in ("lauter", "louder") else -6))
    nimm(rf"\b(?:(?:mit|with|add|und)\s+)?(?:(?:kurzen?|leisen?|leichten?|dezenten?|ein\s+paar|einen?|subtle|some|short|a)\s+)*(?P<art>{klang.WORT})\s+{schnitte}(?!\s+(?:leiser|lauter))\b(?:\s+(?:legen|setzen|dazu))?",
         lambda m: aus["felder"].update(geraeusche=[klang.art(m["art"]), "jeder" if re.search(r"jede|alle|every|each|all", m["alle"] or "", re.I) else "manche"]))
    nimm(r"\b(?:mit|with|add|bitte|und)\s+(?:(?:passenden|ein\s+paar|kurzen|some|subtle)\s+)*(?P<art>whoosh\w*|wusch\w*|swoosh\w*|sound\s?effe[ck]te?n?s?|sfx|schnittgeräuschen?|übergangsgeräuschen?)\b(?:\s+(?:dazu|einbauen))?",
         lambda m: aus["felder"].update(geraeusche=[klang.art(m["art"]), "manche"]))

    # --- Untertitel Wort für Wort ---
    einzeln = r"(?:wort[\s-]+für[\s-]+wort|wortweise|word[\s-]+(?:by|for)[\s-]+word|karaoke)"
    schrift = r"(?:untertiteln?|captions?|subtitles?)"
    nimm(rf"\b(?:{schrift}\s+(?:wieder\s+)?(?:normal|ohne\s+{einzeln})|(?:ohne|kein|no)\s+{einzeln}(?:[\s-]+{schrift})?)\b", lambda m: aus["felder"].update(untertitel_art=None))
    nimm(rf"\b(?:(?:mit|with|und|add)\s+)?(?:{einzeln}[\s-]*{schrift}|{schrift}\s+(?:bitte\s+)?(?:(?:im|als|in|mit)\s+)?{einzeln}(?:[\s-]*(?:stil|style|effekt|einblenden|zeigen))?)\b",
         lambda m: aus["felder"].update(untertitel=True, originalton=True, untertitel_art="wort"))

    # --- Spannungsbogen ---
    nimm(r"\b(?:ohne|kein(?:en)?|no)\s+spannungsbogen\b", lambda m: aus["felder"].update(bogen=None))
    nimm(r"\b(?:mit\s+)?(?:(?:der|dem|einem)\s+)?(?:höhepunkt|climax|peak)\s+(?:in\s+der\s+mitte|in\s+the\s+middle)\b", lambda m: aus["felder"].update(bogen="mitte"))
    nimm(r"\b(?:(?:tempo|schnitt)\s+)?(?:in\s+wellen|wellenförmig|abwechselnd\s+(?:ruhig\s+und\s+schnell|schnell\s+und\s+ruhig|langsam\s+und\s+schnell))\b",
         lambda m: aus["felder"].update(bogen="wellen"))
    nimm(r"\b(?:(?:soll\s+)?(?:ruhig|sanft|langsam)\s+(?:ausklingen|auslaufen)(?:\s+lassen)?|ausklingend(?:er)?(?:\s+spannungsbogen)?)\b", lambda m: aus["felder"].update(bogen="ausklingend"))
    nimm(r"\b(?:(?:mit|with|a|einem?n?|steigende[mnr]?|klassische[mnr]?|gutem?n?)\s+)*(?:spannungsbogen|spannung\s+(?:langsam\s+)?(?:aufbauen|steigern)"
         r"|(?:langsam\s+)?(?:build(?:ing)?|builds)\s+(?:up\s+)?(?:the\s+)?tension)\b", lambda m: aus["felder"].update(bogen="steigend"))
    nimm(r"\b(?:(?:das\s+)?tempo\s+)?(?:soll\s+)?(?:sich\s+)?(?:langsam|immer\s+mehr|nach\s+und\s+nach|allmählich)\s+(?:steigern|steigernd|schneller\s+werden(?:d)?)\b",
         lambda m: aus["felder"].update(bogen="steigend"))

    # --- Mehr Wirkung ---
    was_, klar, text = wirkung.deute(text)
    if was_:
        aus["felder"]["wirkung"], aus["klar"] = was_, aus["klar"] + klar

    # --- Bild verbessern ---
    material = r"(?:(?:das|die|den|the|mein|alle)\s+)?(?:(?:schlechte[ns]?|altes?|verrauschte[ns]?|old|bad)\s+)?(?:material|bildqualität|qualität|aufnahmen|videoqualität|footage"\
               r"|(?:image|video)\s+quality)"
    nimm(rf"\b{material}\s+(?:bitte\s+)?(?:nicht\s+(?:mehr\s+)?(?:verbessern|aufbessern)|unverändert\s+lassen)\b", lambda m: aus["felder"].update(verbessern=False))
    nimm(rf"\b(?:{material}\s+(?:bitte\s+)?(?:automatisch\s+)?(?:verbessern|aufbessern|optimieren)|(?:verbessere|improve|enhance)\s+{material})\b", lambda m: aus["felder"].update(verbessern=True))

    # --- Musik mit ihrem echten Ende ---
    lied = r"(?:die\s+|der\s+|den\s+|das\s+|the\s+)?(?:musik|song|lied|music|track)"
    nimm(rf"\b{lied}\s+(?:am\s+ende\s+)?(?:einfach|wieder)\s+(?:am\s+ende\s+)?(?:aus|ab)blenden\b", lambda m: aus["felder"].update(musik_passend=False))
    nimm(rf"\b(?:{lied}\s+(?:bitte\s+)?(?:soll\s+|muss\s+)?(?:am\s+(?:ende|schluss)\s+)?(?:passend|sauber|richtig|ordentlich|properly|cleanly)\s+(?:gekürzt|gekuerzt|kürzen|enden|aufhören|zu\s+ende\s+(?:gehen|sein)|schneiden|end|kürzer)"
         rf"|(?:make\s+)?{lied}\s+(?:end|ends)\s+(?:properly|cleanly)|(?:mit|with)\s+(?:dem|the)\s+(?:echten|richtigen|real|actual)\s+(?:ende|schluss|ending|end)\s+(?:des|der|vom|von|of)\s+(?:the\s+)?(?:songs?|lied(?:es|s)?|musik|music))\b",
         lambda m: aus["felder"].update(musik_passend=True))
    aus["klar"] = [x for x in aus["klar"] if x]
    aus["rest"] = re.sub(r"(?:\s*,\s*){2,}", ", ", text).strip(" ,;") if aus["klar"] else text
    if re.fullmatch(r"(?:\W|\b(?:und|and|bitte|please|dann|then|mit|with|also)\b)*", aus["rest"], re.I):
        aus["rest"] = ""
    return aus
