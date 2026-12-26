"""Englische und gemischte Wünsche in die deutsche Form bringen, die die Regeln in auftrag.py, verstehen.py und klauseln.py schon kennen.

Übersetzt werden nur Satzbau und Befehle. Was zu sehen sein soll, bleibt, wie es ist: Das Bildmodell versteht beide Sprachen.
Reines Deutsch geht unverändert hindurch. Wörtliches in Anführungszeichen wird nie angefasst.
"""
import difflib
import re

EINS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
ZEHN = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
ZAHL = {w: i for i, w in enumerate(EINS, 1)} | ZEHN | {f"{z}{t}{e}": n + i for z, n in ZEHN.items() for i, e in enumerate(EINS[:9], 1) for t in (" ", "-", "")}
_Z = "|".join(sorted(ZAHL, key=len, reverse=True))
ORDNUNG = {"first": "erste", "second": "zweite", "third": "dritte", "fourth": "vierte", "fifth": "fünfte", "sixth": "sechste", "seventh": "siebte", "eighth": "achte", "ninth": "neunte",
           "tenth": "zehnte", "last": "letzte", "final": "letzte", "second to last": "vorletzte", "second-to-last": "vorletzte", "penultimate": "vorletzte"}
_O = "|".join(sorted(ORDNUNG, key=len, reverse=True))

# Wörter, die im Deutschen nicht vorkommen. Bewusst nicht dabei: die, also, so, in, am, was, war, hat, man, not, fast, still, kind, bad, rot, gut, will, handy, start, video, clip
_NUR_EN = set("""the a an and of with without from this that these those it its is are be to for on at by into my your our me us i we you they please can could would should want need like let lets make makes making
give show shows showing put add adds remove delete drop replace swap switch move keep use take turn get cut trim open close begin start end finish then after before between next followed first last second third middle beginning
opening ending longer shorter faster slower quicker snappier louder quieter softer brighter darker warmer cooler colder bigger smaller scene scenes shot shots footage picture pictures photo photos vertical portrait landscape
square widescreen seconds second minute minutes half long music sound audio song voice subtitles captions title titles black white slow motion speed fade transition transitions shaky shake noise noisy
no don't dont not never avoid any only just more less very too really bit little whole entire everything everybody nothing something where when who which while there here
looks look great perfect awesome good nice love yes yeah yep nope okay maybe back up out off down over under close-up closeup wide during through all every each other another different same new old deleten removen skippen cutten swappen replacen stabilizen cleanen smoother calmer tighter original subs caption outline healed shading linework machine needle
chronological order secs mins weekend smooth steady louder chuck them their wedding travel street morning evening night day girl boy woman people friends""".split())
_AUCH_DE = set("""a an in so am was war hat man not fast still kind bad rot gut will handy start video clip clips reel song songs look looks sound title intro outro story post feed shot shots cut cuts slow motion voice
speed fade square second end back up out off down over it be on by us me i first all no use last wide new old black white portrait landscape open audio okay footage love good perfect great nice closeup close-up next original healed shading linework outline machine needle""".split())
_DE = set("""der die das den dem des ein eine einen einem einer und mit ohne für auf aus bei nach von vor zu zum zur im ins ist sind sein soll sollen bitte mach mache machen nicht kein keine keinen dann danach
am anfang ende mitte schluss szene szenen länger kürzer schneller ruhiger langsamer lauter leiser sekunden minuten minute raus weg rein statt tausche austauschen mehr weniger auch noch nur ganz ich du wir es
bild bilder musik ton hochkant quer schwarzweiß titel über unter wie wo wenn aber oder als dem beim vom letzte erste zweite dritte lang kurz alle alles jede zwei drei vier fünf dreißig zwanzig halbe behalten""".split())

_MOTIV = r"(?!scenes?\b|shots?\b|clips?\b|szenen?\b)[^,;.!?\n\x02]+?"
_SZ = r"(?:scenes?|shots?|clips?|szenen?|cuts?)"
_NR = r"\d+(?:\s*(?:,(?:\s*and\b)?|and|und|&|through|thru|to|bis|-)\s*(?:scenes?\s+|shots?\s+|clips?\s+)?\d+)*"
_S = rf"(?:the\s+|die\s+|der\s+)?(?P<s>Szene {_NR}|(?:{'|'.join(set(ORDNUNG.values()))}) Szene)"
_ENDE = r"(?=\s*(?:$|[,;.!?\n\x02]|\b(?:and|und|then|dann|but|aber|please|bitte|with|mit|at the|am)\b))"
_WEG = r"(?:remove|delete|drop|lose|ditch|kill|scrap|take\s+out|cut\s+out|cut(?!\s+(?:of|to|on)\b)|get\s+rid\s+of|leave\s+out|throw\s+out|kick\s+out|kick|skip|chuck|bin|axe|nix|omit|exclude)"
_NEU = r"(?:replace|swap\s+out|swap|change|exchange|switch\s+out|switch|substitute)"
_MACH = r"(?:make|have|get|keep|set|turn|let|mach|macht?|i(?:'d| would)? (?:want|like|need|love)|should be|needs? to be|could be|can be|has to be)"
_ES = r"(?:it|this|that|the\s+(?:whole\s+)?(?:video|thing|edit|film|movie|reel|clip|cut)|everything|the\s+pace|the\s+pacing|the\s+tempo)"
_ETWAS = r"(?:a\s+(?:little\s+)?bit|a\s+little|a\s+tad|slightly|somewhat|much|way|a\s+lot|a\s+touch|a\s+notch|a\s+hair|a\s+smidge|far|even|just|really|bit)"
_FORM = r"(?:vertical|portrait|landscape|horizontal|square|widescreen|hochkant|quer|quadratisch|\d+:\d+)"
_NICHTS = r"(?:no|without|w/o|zero|don't\s+(?:add|use|want|need|put|include|play|have|show|burn)(?:\s+(?:in|on))?|(?:remove|delete|drop|lose|kill|ditch|cut|take\s+out|get\s+rid\s+of|(?:turn|switch)\s+off))(?:\s+(?:any|the|my|a|an|all))*"
_GUT = r"(?:fine|good|great|perfect|okay|ok|nice|awesome|lovely|amazing|cool)"

def _austauschen(m):
    """„Szene 3 ..., nimm was anderes“. Geht es um Titel, Ton oder Lob, ist nicht das Bild gemeint."""
    kein_bild = re.search(r"\b(?:titel|title|text|schrift|logo|musik|music|ton|sound|song|gut|super|good|great|behalten|bleibt|keep)\b", m[0], re.I)
    return re.sub(r"\b(?:was|etwas)\s+anderes|something\s+(?:else|different)", "\\g<0>\u00a0", m[0]) if kein_bild else f"{m['s']} austauschen"


# „portrait“, „landscape“ und „square“ sind oft das Motiv. Formate sind sie nur allein oder neben „format“, „make it“, „in“
_ALLEIN = (r"(?:\b(?:make|turn|flip|keep)\s+it\s+(?:(?:in|to|into|a)\s+)*|\b(?:in|to|as|format:?)\s+(?:a\s+)?|(?<=^)\s*|(?<=,)\s*|(?<=and)\s+|(?<=und)\s+|(?<=bitte)\s+|(?<=nicht)\s+|(?<=keine)\s+|(?<=not)\s+|(?<=\d)\s+)WORT"
           r"(?:\s+(?:format|mode|orientation|version))?(?=\s*(?:$|[,.;!?]|\b(?:and|und|for|für|please|bitte|video|reel|\d)\b))|\bWORT\s+(?:format|mode|orientation|version)\b")

# (Muster, Ersatz, Stufe). 0: nur in englischen Sätzen, 1: auch in gemischten, 2: immer. Von oben nach unten: Ganzes vor Teilen.
_REGELN = [
    # Höfliches und Füllwörter
    (r"\b(?:(?:i|we)\s+)?(?:would|i'd|we'd)\s+love\s+(?:to\s+(?:have|see|get)\s+)?(?=(?:about|around|a\b|an\b|the\b|some|\d))", "", 1),
    (r"\b(?:can|could|would|will)\s+(?:you|we)\s+(?:please\s+|maybe\s+|just\s+|also\s+)*", "", 1),
    (r"\b(?:i(?:'d| would)\s+(?:like|love|prefer)|i\s+(?:want|need|wanna)|we\s+(?:want|need)|i'm\s+(?:looking\s+for|after)|i\s+think\s+we\s+should|let'?s|lets)\s+(?:to\s+(?:have\s+|see\s+)?|you\s+to\s+)?", "", 1),
    (r"\b(?:please|pls|plz|thanks|thank you|cheers|kindly|if possible|if you can|for me|mate|dude|bro)\b", " ", 1),
    (r"^\s*(?:hey|hi|hello|ok|okay|alright|right|well|so|hmm|yeah|yes|cool|nice|great|good|love it|looks (?:good|great)|perfect|awesome|sick|brilliant|lovely|amazing)\s*[,.!]+\s*(?=\w)", "", 0),
    (r"\b(?:do\s+not|please\s+don'?t|dont|never)\b(?=\s+[a-z])", "don't", 1),
    (r"\b(?:i|we)\s+don't\s+(?:want|need|like\s+to\s+see)\s+(?:to\s+(?:see|have|use)\s+)?", "don't use ", 1),
    (r"\b(?:don't|please\s+don't)\s+change\s+(?:anything|a\s+thing)\s+(?:but|except|besides|apart\s+from)\s+", "change ", 1),
    (r"\bchange\s+nothing\s+(?:but|except)\s+", "change ", 1),
    (rf"\b({_FORM})\s*,?\s+(?:instead\s+of|rather\s+than|not)\s+(?:in\s+)?{_FORM}(?![\w:])", r"\1", 1),
    (rf"\bone\s+(?=(?:in\s+)?{_FORM}\b)", "", 1),
    (rf"\b(music|song|sound|title|intro|ending|(?:scene|shot|clip)\s+\d+)'s\s+(?={_ETWAS}|too|not|so|very|really|boring|bad|fine|great)", r"\1 is ", 1),
    (r"\b(?:what\s+if|how\s+about)\s+(?:we\s+|you\s+|it\s+)?(?=(?:start|end|open|finish|clos))", "", 1), (r"\b(start|end|open|finish|clos)ed\s+(?=with\b)", r"\1 ", 1),
    (r"\b(scene|shot|clip)\s+(\d+)\s*:\s*(?:(?:replace|swap)(?:\s+it)?\s+with|(?:with|use|show))\s+", r"replace \1 \2 with ", 1), (r"\b(scene|shot|clip)\s+(\d+)\s*:\s*(?=[a-z])", r"\1 \2 ", 1),
    (r"\b(?:one|1)[\s-]thirty\b(?:\s+long)?", "90 seconds", 1), (r"\b(?:one|1)[\s-]fifteen\b(?:\s+long)?(?=\s*(?:$|[,.]))", "75 seconds", 1),
    (r"\b(shorter|longer|faster|slower|brighter|darker|louder|quieter)\s*,?\s+not\s+(?:shorter|longer|faster|slower|brighter|darker|louder|quieter)\b", r"\1", 1),
    (r"\b(?:clips?|shots?|footage|bits|parts|it)\s+(?:is|are|looks?)\s+(?:\w+\s+)?(?:shaky|wobbly|jittery)\s*[,.]?\s*(?:and\s+|so\s+|please\s+)*(?:smooth|steady|fix|stabili[sz]e|calm)\s+(?:them|it|those|that)(?:\s+(?:out|down|up))?\b", "footage, stabilisieren", 1),
    (r"\b(?:lol|haha+|omg|tbh|btw|fyi|yo)\b", "", 1),
    (r"\b(?:and\s+)?(?:the\s+)?(?:otherwise\s+)?(?:whatever\s+you\s+(?:think|want|like)|(?:the\s+)?rest\s+is\s+up\s+to\s+you|surprise\s+me)(?:\s+(?:is\s+)?(?:best|fine|works))?\b", "", 0),
    (r"\s*\b(?:(?:that|which)\s+)?(?:i|we)\s+(?:did|made|shot|filmed|took|recorded|finished|tattooed)\b(?:\s+(?:today|yesterday|last\s+\w+|this\s+\w+))?", "", 0),
    (r"\bblack\s*(?:and|&|n)\s*gr[ea]y\b", "Black-and-Grey", 1),
    (r"\bstart(?:ing)?\s+line\b", "Startlinie", 1), (r"\bfinish(?:ing)?\s+line\b", "Ziellinie", 1),
    (r"\bbetween\s+(?:the\s+|all\s+|all\s+the\s+)?(?:shots|scenes|clips|cuts)\b", "", 0),
    (r"\bwider\b,?\s*(?=(?:like\s+|maybe\s+)?\d+:\d+)|\b(?:like|maybe)\s+(?=\d+:\d+)", "", 1),
    (r"\bfürn\s+feed\b|\bfor\s+(?:the\s+|my\s+)?feed\b", "für den Instagram-Feed", 2),
    (r"\btoo\s+(?=[a-zäöü]+(?:isch|ig|lich|ell|sam)\b)", "zu ", 1),
    (r"\b(?:i'd|i\s+would)\s+rather\s+(?:see|have)\s+(.+?)\s+(?:in|for|as)\s+(?:scene|shot|clip)\s+(\d+)\b", r"replace scene \2 with \1", 0),
    (r"\b(?:do|make)\s+(?:like\s+)?(?:a|an)\s+(?=\d|short|quick|nice|vertical|video)", "", 0),
    (r"\b(?:don'?t|do\s+not)\s+(?:touch|change)\s+(?:anything|a\s+thing|it)\b|\bleave\s+(?:it|everything)\s+(?:as\s+(?:it\s+)?is|alone|like\s+that)\b", "passt so", 0),
    (r"\b(?:and\s+)?(?:make|have|keep|turn|get)\s+it\s+(?=(?:about\s+|around\s+|under\s+)?(?:an?\s+|\d+\s*|half\s+a\s+)(?:sec|min|s\b)|\d+:\d+)", ", ", 1),
    (r"^\s*(?:(?:make|create|build|edit|give|do|produce|put together)\s+(?:me\s+|us\s+)?(?:a|an|the|this|it|my|our)|cut\s+(?:(?:me|us)\s+)?(?:a|an|this|it))\s+(?:into\s+(?:a|an)\s+)?", "", 0),

    # Zeit
    (r"\b(?:the\s+)?((?:19|20)?[2-9]0)'?s\b(?=\s*(?:look|style|vibe|feel|film|movie|tape|camcorder|retro|aesthetic|video|tv|footage|home))|\b(?:the|early|late)\s+((?:19|20)?[2-9]0)'?s\b", lambda m: f"{m[1] or m[2]}er", 1),
    (r"\b((?:19|20)?[2-9]0)'?s\b(?=\s*(?:look|style|vibe|feel|retro|aesthetic))", r"\1er", 2),
    (r"\b(?:in\s+)?(four|4)\s+(?:by|x)\s+(five|5)\b", "4:5", 1),
    (r"\b(?:in\s+)?(nine|9)\s+(?:by|x)\s+(sixteen|16)\b", "9:16", 1),
    (r"\b(?:in\s+)?(sixteen|16)\s+(?:by|x)\s+(nine|9)\b", "16:9", 1),
    (r"\b(?:in\s+)?(one|1)\s+(?:by|x)\s+(one|1)\b", "1:1", 1),
    (r"\bhalf\s+a\s+min(?:ute)?s?\b|\bhalf\s+min(?:ute)?\b", "30 Sekunden", 1),
    (r"\b(?:a|one|1)\s+(?:and\s+a\s+half|and\s+1/2)\s+min(?:ute)?s?\b|\b(?:a|one|1)\s+min(?:ute)?\s+and\s+a\s+half\b", "90 Sekunden", 1),
    (r"\b(?:two|2)\s+and\s+a\s+half\s+min(?:ute)?s?\b", "150 Sekunden", 1),
    (r"\b(?:a|one|1)\s+min(?:ute)?\s+(?:and\s+)?(\d+)(?:\s*(?:seconds?|secs?|s))?\b", lambda m: f"{60 + int(m[1])} Sekunden", 1),
    (r"\b(\d+)\s+min(?:ute)?s?\s+(?:and\s+)?(\d+)(?:\s*(?:seconds?|secs?|s))?\b(?!\s*(?:min|scene|shot|clip))", lambda m: f"{60 * int(m[1]) + int(m[2])} Sekunden", 1),
    (r"\b(?:a|one|1)[\s-]min(?:ute)?\b", "60 Sekunden", 1),
    (r"\ba\s+couple\s+of\s+minutes\b", "2 Minuten", 1),
    (r"\b(\d+(?:[.,]\d+)?)[\s-]*(?:seconds?|secs?|sec|s)\b(?:\s+long\b|\s+in\s+length\b)?", r"\1 Sekunden", 1),
    (r"\b(\d+(?:[.,]\d+)?)[\s-]*(?:minutes?|mins?)\b(?:\s+long\b|\s+in\s+length\b)?", r"\1 Minuten", 1),
    (r"\b(?:no\s+(?:longer|more)\s+than|not\s+(?:longer|more)\s+than|at\s+most|under|less\s+than|max(?:imum)?(?:\s+of)?|up\s+to|shorter\s+than)\s+(?=\d+ (?:Sek|Min))", "höchstens ", 1),
    (r"\b(?:cut|trim|bring|shorten|get|take)\s+" + _ES + r"\s+(?:down\s+)?to\s+(?=\d+ (?:Sek|Min))", "Länge ", 1),
    (r"\b(?:trim|cut|shorten)\s+(?:down\s+)?to\s+(?=\d+ (?:Sek|Min))", "Länge ", 1),
    (r"\b(?:about|around|roughly|approximately|approx|ish)\s+(?=\d+ (?:Sek|Min))", "etwa ", 1),

    (r"\bbetween\s+(\d+)\s+and\s+(?=\d+ (?:Sek|Min))", r"\1 bis ", 1),
    (r"\b(\d+)(?:\s+(Sekunden|Minuten))?\s+(?:instead\s+of|rather\s+than|not)\s+\d+\s+(Sekunden|Minuten)\b", lambda m: f"{m[1]} {m[2] or m[3]}", 1),
    (rf"\b(?:(?:cut|lose|trim|shave|knock|drop|remove|take)\s+(?:about\s+)?(\d+)\s+Sekunden(?:\s+(?:off|out))?){_ENDE}(?!\s+(?:at|from)\b)", r"\1 Sekunden kürzer", 1),
    (rf"\badd\s+(?:another\s+|about\s+|an\s+extra\s+)?(\d+)\s+(?:more\s+|extra\s+)?Sekunden{_ENDE}(?!\s+(?:at|to)\b)", r"\1 Sekunden länger", 1),
    (r"\b(\d+)\s+Sekunden\s+(longer|shorter)\b", lambda m: f"{m[1]} Sekunden {'länger' if m[2].lower() == 'longer' else 'kürzer'}", 1),

    # Szenen benennen
    (r"\b(?:(?:make|cut|trim|shorten|set|keep|hold|get|bring)\s+)?(?:the\s+)?(?:scenes?|shots?|clips?|szenen?)\s+(\d+(?:\s*(?:,(?:\s*and\b)?|and|und|&)\s*\d+)*)\s+(?:is\s+|are\s+)?(?:down\s+)?(?:(?:to|for|at|auf|only)\s+)?(\d+(?:[.,]\d+)?)\s+Sekunden\b(?!\s+(?:kürzer|länger|longer|shorter|more|earlier|later))",
     lambda m: f"Szene {_nummern(m[1])} auf {m[2]} Sekunden", 1),
    (r"\b(\d+)\s+to\s+(?=\d+ (?:Sek|Min))", r"\1 bis ", 1),
    (rf"\b(?:the\s+)?({_O})\s+(?:{_SZ}\s+)?and\s+(?:the\s+)?({_O})\s+{_SZ}\b", lambda m: f"{ORDNUNG[m[1].lower()]} und {ORDNUNG[m[2].lower()]} Szene", 1),
    (rf"\b(?:{_WEG})\s+(?:the\s+)?(first|last)\s+(\d+)\s+(?:scenes|shots|clips)\b", lambda m: f"die {'ersten' if m[1].lower() == 'first' else 'letzten'} {m[2]} Szenen raus", 1),
    (rf"\b(?:the\s+|die\s+|der\s+)?({_O})\s+(?:one|{_SZ})\b", lambda m: f"{ORDNUNG[m[1].lower()]} Szene", 1),
    (rf"\b(?:the\s+)?(?:scenes?|shots?|clips?|szenen?)\s+(?:number\s+|no\.?\s*|nr\.?\s*|#)?({_NR})(?!\s*(?:Sekunden|Minuten))", lambda m: "Szene " + _nummern(m[1]), 1),
    (rf"\b(?:scenes?|shots?|clips?)\s+({_Z})\b", lambda m: f"Szene {ZAHL[m[1].lower()]}", 1),
    (r"(?<=\bSzene )(\d+) and (?=\d+\b)", r"\1 und ", 1),

    (r"\bSzene\s+(\d+)\s*(?:and|und|&)\s*Szene\s+(\d+)\b", r"Szene \1 und \2", 1),
    (rf"\b(?:{_WEG})\s+(?:the\s+)?((?:{'|'.join(set(ORDNUNG.values()))}) und (?:{'|'.join(set(ORDNUNG.values()))}) Szene)\b", r"\1 raus", 1),
    # Szenen: erst, was nicht sein soll
    (rf"\b(?:don't|nicht)\s+(?:cut|remove|delete|drop|lose|kill|touch|change|swap|switch|replace|move|trim|shorten|skip)\s+(?:out\s+)?{_S}(?:\s+out)?", r"\g<s> behalten", 1),
    (rf"\bdon't\s+(?:show|use|include|zeig\w*|nimm|keep|put\s+in|have)\s+{_S}", r"\g<s> raus", 1),
    (r"\bdon't\s+zeig\w*\s+(szene\s+\d+)\b", r"\1 raus", 1),
    (rf"\b{_WEG}\s+(?:everything|all|all\s+scenes|anything)\s+(?:except|but|besides|apart\s+from)\s+(?:for\s+)?{_S}|\b(?:everything|all)\s+(?:except|but|besides|apart\s+from)\s+(?:for\s+)?{_S.replace('?P<s>', '?P<s2>')}\s+(?:can\s+|should\s+|has\s+to\s+|must\s+)?(?:go|out|raus|weg)\b", lambda m: f"alles außer {m['s'] or m['s2']} raus", 1),
    (rf"\b(?:only\s+(?:keep|use|show)|(?:keep|use|show)\s+only|just\s+keep)\s+{_S}", r"nur \g<s> behalten", 1),
    (r"\b(?:everything|all)\s+(?:except|but)\s+(?=Szene)|\b(?:except|besides|apart\s+from)\s+(?:for\s+)?(?=Szene)", "alles außer ", 1),
    # und was an einer Szene anders werden soll
    (rf"\b(?:keep\s+)?{_S}\b(?:\s+(?:is|looks?|feels?|seems?|runs?)\b[^,;.!?0-9]{{0,40}}?)?(?:\s*,|\s+(?:but|and|so|aber|und)\b)+\s*(?:so\s+|just\s+|please\s+)*(?:make|cut|trim|get|turn)\s+it\s+(?:{_ETWAS}\s+)*(shorter|longer|in\s+half|brighter|darker|warmer|colder|cooler)\b",
     lambda m: f"{m['s']} " + _wie(m[2]), 1),
    (rf"\b(?:make\s+|cut\s+|trim\s+)?{_S}\s+(?:by\s+half|in\s+half|half\s+as\s+long)\b", r"\g<s> halb so lang", 1),
    (rf"\b(?:change|switch|set|put)\s+{_S}\s+(?:in)?to\s+(?=slow|black\s*(?:and|&)|b\s*&|time|reverse)", r"make \g<s> ", 1),
    (rf"\b(?:take|remove|lose|drop|kill|get)\s+(?:the\s+)?slow[\s-]?mo(?:tion)?\s+(?:off|from|in|on|out\s+of)\s+(?:of\s+)?{_S}", r"\g<s> ohne Zeitlupe", 1),
    (rf"\b{_S}\s+(?:is|looks?|seems?)\s+(?:{_ETWAS}\s+|pretty\s+|quite\s+|very\s+|so\s+)+(dark|bright)\b", lambda m: f"{m['s']} {'heller' if m[2].lower() == 'dark' else 'dunkler'}", 1),
    (rf"\b(?:{_ETWAS}\s+)*(brighter|darker|warmer|colder|cooler|shorter|longer)\s+(?:in|for|on)\s+{_S}", lambda m: f"{m['s']} " + _wie(m[1]), 1),
    (rf"\b{_S}\s+(?:can\s+|should\s+|has\s+to\s+|must\s+)?stays?\b(?:\s+in)?", r"\g<s> behalten", 1),
    (rf"(?:(?<=^)|(?<=,\s))(?:[^,;.!?0-9]{{1,40}}?\s+in\s+)?{_S}\s+(?:is|looks)\s+(?:really\s+|so\s+|just\s+|totally\s+)*{_GUT}\b(?:\s+as\s+(?:it\s+)?is)?", r"\g<s> ist gut", 1),
    (rf"\b(?:replace|swap)\s+{_S}\s+with\s+nothing\b", r"\g<s> raus", 1),
    # Szenen: Reihenfolge und Tausch
    (r"\b(?:swap|switch|exchange|trade)\s+[^,;.!?]*?\bin\s+(?:Szene\s+)?(\d+)\s+(?:with|for|and)\s+[^,;.!?]*?\bin\s+(?:Szene\s+)?(\d+)\b", r"tausche Szene \1 und \2", 1),
    (r"\bSzene\s+(\d+)\s*(?:and|und|&)\s*(?:Szene\s+)?(\d+)\s+(?:should\s+|need\s+to\s+|have\s+to\s+)?(?:trade|swap|switch|change)(?:\s+(?:places|positions|spots))?\b", r"tausche Szene \1 und \2", 1),
    (r"\b(?:swap|switch|exchange|flip)\s+(?:the\s+)?(?:places\s+of\s+|order\s+of\s+)?Szene\s+(\d+)\s*(?:and|und|with|for|&|/)\s*(?:Szene\s+)?(\d+)\b(?:\s+around)?", r"tausche Szene \1 und \2", 1),
    (rf"\b(?:move|put|bring|shift|place|stick)\s+{_S}\s+(?:(?:right\s+)?(?:to|at|in)\s+)?(?:the\s+)?(?:very\s+)?(?:start|beginning|front|top|opening|first)(?:\s+position)?\b", r"\g<s> an den Anfang", 1),
    (rf"\b(?:move|put|bring|shift|place|stick)\s+{_S}\s+(?:(?:right\s+)?(?:to|at|in)\s+)?(?:the\s+)?(?:very\s+)?(?:end|back|close|last)(?:\s+position)?\b", r"\g<s> ans Ende", 1),
    (rf"\b(?:move|put|bring|shift|place|stick)\s+{_S}\s+(?:right\s+)?(before|after|behind|in\s+front\s+of)\s+(?:Szene\s+)?(\d+)\b",
     lambda m: f"{m['s']} {'vor' if re.match('before|in', m[2], re.I) else 'nach'} Szene {m[3]}", 1),
    (rf"\b(?:use|show|put|try|give\s+me|find|get|pick|choose|take)\s+(?:a\s+|an\s+)?(?:different|another|other|better|new|alternative)\s+(?:shot|clip|scene|picture|image|take|footage|one|angle)\s+(?:for|in|at|instead\s+of|on)\s+{_S}",
     r"\g<s> austauschen", 1),
    (rf"\b(?:use|show|put|try|find|get|pick|choose|take)\s+(?:something|anything)\s+(?:else|different|better)\s+(?:for|in|at|instead\s+of|on)\s+{_S}", r"\g<s> austauschen", 1),
    (rf"\b{_NEU}\s+{_S}\s+(?:with|for|by|to|durch|mit)\s+(?:(?:something|anything)\s+(?:else|different|better|new)|(?:a\s+|an\s+)?(?:different|another|other|better)\s+(?:one|shot|clip|scene|take|picture|angle))\b", r"\g<s> austauschen", 1),
    (rf"\b{_NEU}\s+{_S}\s+(?:with|for|by|to|durch|mit)\s+(?:the\s+|a\s+|an\s+|some\s+|one\s+of\s+)?(?:shot\s+of\s+|clip\s+of\s+)?(?:the\s+|a\s+|an\s+)?({_MOTIV}){_ENDE}", r"statt \g<s> \2", 1),
    (rf"\b(?:instead\s+of|in\s+place\s+of)\s+{_S}\s*,?\s*(?:show|use|put|i\s+want|take)?\s*(?:the\s+|a\s+|an\s+|some\s+)?", r"statt \g<s> ", 1),
    (rf"\b(?:use|show|put|take)\s+(?:the\s+|a\s+|an\s+|some\s+)?({_MOTIV})\s+instead\s+of\s+{_S}", r"statt \g<s> \1", 1),
    (rf"\b{_NEU}\s+{_S}(?:\s+out)?\b", r"\g<s> austauschen", 1),
    (rf"\b{_S}\s+(?:should\s+be|needs?\s+to\s+be|must\s+be)\s+(?:replaced|swapped|changed|different)\b", r"\g<s> austauschen", 1),
    (rf"\b{_S}\s+(?:(?:is|looks?|seems?)\s+(?:kind\s+of\s+|a\s+bit\s+|pretty\s+|really\s+|so\s+)?(?:boring|bad|ugly|weird|terrible|awful|crap|rubbish|blurry|out\s+of\s+focus)|sucks|doesn'?t\s+(?:work|fit)|does\s+not\s+(?:work|fit))\b",
     r"\g<s> austauschen", 1),
    (rf"\b{_S}\s+(?:needs?|wants?|could\s+use|deserves)\s+(?:a\s+|an\s+)?(?:different|another|other|better|new)\s+(?:one|shot|clip|scene|take|picture|image|angle)\b", r"\g<s> austauschen", 1),
    (rf"(?:\b(?:i\s+)?(?:don'?t|do\s+not)\s+like\s+|\b[^,;.!?0-9]{{0,40}}?\b(?:ruins|spoils|in|with)\s+)?\b{_S}\b[^;.!?0-9]{{0,60}}?[,;.]?\s*\b(?:show|pick|use|put|find|give\s+me|get|take|choose|zeig|nimm|such|mach)\s+(?:me\s+|mir\s+|da\s+|dort\s+|there\s+)*(?:something\s+(?:else|different)|(?:a\s+|an\s+)?(?:different|another|other|better)\s+(?:one|shot|clip|scene|take|picture|angle)|(?:was|etwas)\s+anderes|(?:ein|einen?|nen?|mal)\s+(?:nen?\s+)?andere[sn]?\s+(?:bild|shot|clip|szene|aufnahme|einstellung))(?:\s+(?:there|instead|for\s+it|for\s+that|dafür|da))?", _austauschen, 2),
    (rf"\b(?:i\s+)?(?:don'?t|do\s+not)\s+like\s+{_S}", r"\g<s> austauschen", 1),
    (rf"\b{_WEG}\s+{_S}(?:\s+out)?\b(?!\s+(?:on|to|by|with|down|into|in|at|from|auf|a\s+bit|sooner|earlier|later|{_ETWAS}|shorter|longer)\b|\s*(?:,|and|und|&)\s*\d)", r"\g<s> raus", 1),
    (rf"\b(?:take|leave|throw|kick)\s+{_S}\s+(?:out|away)\b", r"\g<s> raus", 1),
    (rf"\b{_S}\s+(?:has\s+to\s+go|needs?\s+to\s+go|must\s+go|can\s+go|should\s+go|out|gone|off|isn'?t\s+needed|is\s+not\s+needed)\b", r"\g<s> raus", 1),
    (rf"\b{_S}\b[^,;.!?0-9]*?\b(?:take|kick|cut|leave|throw|chuck)\s+(?:it|that|this|them|those|one|\s)+\s*(?:out|away)\b", r"\g<s> raus", 1),
    (rf"\b{_S}\b[^,;.!?0-9]*?\b(?:remove|delete|drop|lose|ditch|skip|deleten|löschen|skippen)\s*(?:it|that|this|them|those)?(?=\s*(?:$|[,;.!?]|and\b|und\b))", r"\g<s> raus", 1),
    (rf"\b(?:trim|cut|shave|take|knock)\s+(\d+(?:[.,]\d+)?)\s+Sekunden\s+(?:off|from|of)\s+(?:of\s+)?{_S}", r"\g<s> \1 Sekunden kürzer", 1),
    (rf"\b(?:add|give)\s+(?:another\s+)?(\d+(?:[.,]\d+)?)\s+(?:more\s+)?Sekunden\s+(?:to|on)\s+{_S}", r"\g<s> \1 Sekunden länger", 1),
    (rf"\b(?:make\s+)?{_S}\s+(?:should\s+be\s+|be\s+)?(?:twice|double)\s+(?:as\s+long|the\s+length)\b", r"\g<s> doppelt so lang", 1),
    (rf"\b(?:make\s+|cut\s+)?{_S}\s+(?:should\s+be\s+|be\s+)?(?:half\s+(?:as\s+long|the\s+length)|in\s+half)\b", r"\g<s> halb so lang", 1),
    (rf"\b(?:hold|keep|let|show|stay\s+on)\s+[^,;.!?]*?\b(longer|shorter)\b[^,;.!?]*?[,(]\s*{_S}\)?", lambda m: f"{m['s']} {'länger' if m[1].lower() == 'longer' else 'kürzer'}", 1),
    (rf"\b(?:hold|let|show|keep|stay\s+on)\s+[^,;.!?]*?\s+(?:in|on)\s+{_S}\s+(?:run\s+|for\s+)?(?:{_ETWAS}\s+)*(longer|shorter)\b", lambda m: f"{m['s']} {'länger' if m[2].lower() == 'longer' else 'kürzer'}", 1),
    (rf"(?:\b(?:das|die|der|den|the)\s+)?\b[\w-]+\s+in\s+{_S}\s+(?:as\s+(?:a\s+)?|als\s+|in\s+)(slow[\s-]?mo(?:tion)?|time[\s-]?lapse|zeitraffer|zeitlupe)\b", lambda m: f"{m['s']} {_wie(m[2])}", 2),
    (rf"\b(?:keep|leave)\s+{_S}(?:\s+(?:in|as\s+(?:it\s+is|is)))?\b", r"\g<s> behalten", 1),
    (rf"\b(?:i\s+)?(?:love|like)\s+{_S}", r"\g<s> ist gut", 1),
    (rf"\b(?:make|keep|hold|let|extend|stretch|show|play|run)\s+{_S}\s+(?:run\s+|play\s+|be\s+|for\s+|stay\s+)?(?:{_ETWAS}\s+)*(?:for\s+)?(?:longer|on\s+longer)\b", r"\g<s> länger", 1),
    (rf"\b(?:extend|lengthen|stretch)\s+{_S}\b", r"\g<s> länger", 1),
    (rf"\b(?:make|keep|let|cut|trim)\s+{_S}\s+(?:run\s+|be\s+)?(?:{_ETWAS}\s+)*(?:shorter|tighter|quicker)\b|\b(?:shorten|trim|tighten)\s+{_S.replace('?P<s>', '?P<s2>')}\b",
     lambda m: f"{m['s'] or m['s2']} kürzer", 1),
    (rf"\b{_S}\s+(?:is|feels?|seems?|runs?)\s+(?:{_ETWAS}\s+)*too\s+(long|short|dark|bright|fast|slow)\b",
     lambda m: f"{m['s']} " + {"long": "kürzer", "short": "länger", "dark": "heller", "bright": "dunkler", "fast": "langsamer", "slow": "schneller"}[m[2].lower()], 1),
    (rf"\b(?:make|show|play|put|have|run|do|turn)\s+{_S}\s+(?:in(?:to)?\s+|to\s+)?(?:a\s+)?(slow[\s-]?mo(?:tion)?|black\s+(?:and|&|n)\s+white|b\s*(?:&|/|and)\s*w|time[\s-]?lapse|reverse|backwards|a\s+freeze\s+frame|freeze\s+frame|brighter|darker|warmer|colder|cooler)\b",
     lambda m: f"{m['s']} {_wie(m[2])}", 1),
    (rf"\b(?:slow\s+down\s+{_S}|slow\s+{_S.replace('?P<s>', '?P<s2>')}\s+down)\b", lambda m: f"{m['s'] or m['s2']} in Zeitlupe", 1),
    (rf"\b(?:reverse|play\s+backwards)\s+{_S}\b", r"\g<s> rückwärts", 1),
    (rf"\bfreeze\s+{_S}\b", r"\g<s> als Standbild", 1),
    (rf"\b(?:stabili[sz]e|steady|de-?shake)\s+{_S}\b|\b{_S.replace('?P<s>', '?P<s2>')}\s+(?:is|looks?)\s+(?:{_ETWAS}\s+|too\s+|so\s+|very\s+)*(?:shaky|wobbly|jittery)\b(?:\s*(?:,|and)\s*(?:please\s+)?(?:stabili[sz]e|steady|fix)\s+(?:it|that)\b)?", lambda m: f"{m['s'] or m['s2']} beruhigen", 1),
    (rf"\bwhy\s+(?:did\s+you\s+(?:pick|choose|use|take)\s+|is\s+)?{_S}(?:\s+in\s+(?:there|here|it))?", r"warum \g<s>", 1),

    (rf"\bdon't\s+(?:(?:make|turn|have|use|add|want)\s+)?(?:{_ES}\s+)?(?:in\s+|into\s+)?(?:black\s*(?:and|&|n)\s*white|b\s*(?:&|/)\s*w)\b", "nicht schwarzweiß", 1),
    # Ton
    (r"\b(?:music|musik|song)\s+(up|down)\b(?:\s+a\s+(?:notch|bit|touch|little))?", lambda m: "Musik " + ("lauter" if m[1].lower() == "up" else "leiser"), 1),
    (r"\bturn\s+(up|down)\s+(?:the\s+)?(?:original|natural|nat|live|ambient|machine)\s+(?:sound|audio|noise)\b", lambda m: "Originalton " + ("lauter" if m[1].lower() == "up" else "leiser"), 1),
    (rf"\b{_NICHTS}\s+(?:music|song|soundtrack)\b", "ohne Musik", 1),
    (rf"\b{_NICHTS}\s+(?:subtitles|subs|captions)\b|\b(?:subtitles|subs|captions)\s+(?:off|out|away)\b", "ohne Untertitel", 1),
    (rf"\b{_NICHTS}\s+(?:title|headline)(?:\s+on\s+(?:it|there))?\b|\btitle\s+(?:off|out|away)\b", "ohne Titel", 1),
    (rf"\b{_NICHTS}\s+(?:end\s*card|end\s*credits?|credits)\b", "ohne Abspann", 1),
    (rf"\b{_NICHTS}\s+logo\b|\blogo\s+(?:off|out|away)\b", "ohne Logo", 1), (r"\blogo\s+off\b", "ohne Logo", 2), (r"\btitle\s+off\b", "ohne Titel", 2),
    (rf"\b{_NICHTS}\s+(?:photos|pictures|stills)\b", "ohne Fotos", 1),
    (rf"\b{_NICHTS}\s+(?:hard|harsh)\s+cuts\b", "weiche Übergänge", 1),
    (rf"\b{_NICHTS}\s+(?:transitions|fades|dissolves)\b", "harte Schnitte", 1),
    (rf"\b{_NICHTS}\s+slow[\s-]?mo(?:tion)?\b", "keine Zeitlupe", 1),
    (r"\bkeine?n?\s+original\s*(?:sound|audio|ton)\b(?:\s+dazu)?", "kein Originalton", 2),
    (r"\bkeine\s+hard\s+cuts\b", "keine harten Schnitte", 2), (r"\bkeine\s+(?:fast|quick)\s+cuts\b", "keine schnellen Schnitte", 2),
    (r"\b(?:turn|bring|put)\s+(?:(?:the|die|den|das)\s+)?(?:music|musik|song|track)\s+(?:down|lower)\b|\b(?:turn|bring)\s+down\s+(?:(?:the|die|den|das)\s+)?(?:music|musik|song|track)\b|\blower\s+(?:(?:the|die|den|das)\s+)?(?:music|musik|song)\b", "Musik leiser", 1),
    (r"\b(?:turn|bring|crank|pump)\s+(?:(?:the|die|den|das)\s+)?(?:music|musik|song|track)\s+(?:up|higher)\b|\b(?:turn|crank|pump)\s+up\s+(?:(?:the|die|den|das)\s+)?(?:music|musik|song|track)\b", "Musik lauter", 1),
    (r"\b(?:(?:the|die|den|das)\s+)?(?:music|musik|song|track)\s+(?:(?:is|should\s+be|needs?\s+to\s+be|could\s+be|a)\s+)*(?:(?:" + _ETWAS + r")\s+)*(?:too\s+loud|quieter|softer|lower|less\s+loud)\b", "Musik leiser", 1),
    (r"\b(?:quieter|softer|lower|less)\s+music\b", "Musik leiser", 1),
    (r"\b(?:(?:the|die|den|das)\s+)?(?:music|musik|song|track)\s+(?:(?:is|should\s+be|needs?\s+to\s+be|could\s+be|a)\s+)*(?:(?:" + _ETWAS + r")\s+)*(?:too\s+(?:quiet|soft|low)|louder|higher)\b|\blouder\s+music\b", "Musik lauter", 1),
    (r"\b(?:(?:with\s*)?(?:no|without|w/o)\s+(?:any\s+|the\s+)?(?:music|song|soundtrack)|(?:remove|kill|drop|cut|mute|lose|delete)\s+(?:(?:the|die|den|das)\s+)?(?:music|musik|song|soundtrack)|(?:music|song)\s+off)\b", "ohne Musik", 1),
    (rf"\b(?:use\s+)?(?:a\s+)?(?:different|another|other|new)\s+(?:song|music|track|tune)\b|\b(?:change|swap|switch|replace)\s+(?:out\s+)?(?:(?:the|die|den|das)\s+)?(?:music|musik|song|track)\b{_ENDE}", "andere Musik", 1),
    (r"\b(?:the\s+)?(?:original|natural|nat|live|ambient|camera|raw|room)\s+(?:sound|audio|noise)\s+(?:(?:is|should\s+be|a)\s+)*(?:(?:" + _ETWAS + r")\s+)*(louder|quieter|softer)\b", lambda m: "Originalton " + ("lauter" if m[1].lower() == "louder" else "leiser"), 1),
    (r"\b(?:no|without|mute|remove|kill)\s+(?:the\s+)?(?:original|natural|nat|live|ambient|camera|raw|room)\s+(?:sound|audio|noise)\b", "ohne Originalton", 1),
    (r"\b(?:(?:with|keep|use|include|add|leave|bring\s+in)\s+)?(?:the\s+)?(?:original|natural|nat|live|ambient|camera|raw|room)\s+(?:sound|audio|sounds)\b(?:\s+(?:in|on))?", "mit Originalton", 1),
    (r"\b(?:remove|reduce|clean\s+up|get\s+rid\s+of|kill|no|less|without)\s+(?:the\s+|any\s+)?(?:background\s+|wind\s+|room\s+)?(?:noise|hiss|hum)(?:\s+(?:in|from)\s+the\s+(?:audio|sound))?\b", "Hintergrundrauschen entfernen", 1),
    (r"\b(?:de-?noise|clean\s+up)\s+(?:the\s+)?(?:audio|sound|voice)\b", "Ton entrauschen", 1),
    (r"\b(?:make\s+)?(?:the\s+)?(?:voice|voices|speech|dialogue|dialog)\s+(?:should\s+be\s+|more\s+)?(?:clearer|clear|easier\s+to\s+understand)\b", "Stimme klarer", 1),
    (r"\b(?:with\s+|add\s+|include\s+|put\s+(?:in|on)\s+|burn\s+in\s+|turn\s+on\s+)?(?:some\s+|the\s+)?(?:subtitles|subs|captions|closed\s+captions)\b(?:\s+on)?(?!\s+(?:off|weg|raus|aus))", lambda m: "mit Untertiteln", 1),

    (r"(?<=\b(?:lauter|leiser))\s+(?:a\s+(?:little\s+|tiny\s+)?bit|a\s+(?:little|touch|notch|tad)|slightly|some)\b", "", 1),

    (r"\b(?:turn|bring|crank)\s+(?:mit\s+Originalton|the\s+voices?|voices?)\s+(up|down)\b", lambda m: "Originalton " + ("lauter" if m[1].lower() == "up" else "leiser"), 1),
    (r"\boriginal\s+(?:crowd|street|machine|room|studio|location)\s+(?:audio|sound|noise)\b(?:\s+stays?(?:\s+in)?)?", "mit Originalton", 1),
    (r"\b(?:den\s+)?(?:original|natural)\s*(?:sound|audio)\s+(?:behalten|lassen|an|dazu|rein)\b|(?:(?<=,\s)|^)original\s+sound(?=\s*(?:,|$))", "mit Originalton", 2),
    (r"\b(?:den\s+)?(?:ton|sound|audio)\s+clean(?:en)?\b|\bclean(?:er|en)?\s+(?:ton|sound|audio)\b", "Ton entrauschen", 2),

    # Ruhe im Bild
    (r"\b(?:die\s+|alle\s+)?(?:shaky|wackligen?|wackeligen?)\s+(?:clips?|shots?|szenen|aufnahmen|stellen)\s+(?:bitte\s+)?(?:stabili[sz]\w*|beruhigen|ruhiger)\b", "stabilisieren", 2),
    (r"\b(?:stabili[sz]e|steady|smooth\s+out|de-?shake)\s+(?:the\s+)?(?:whole\s+)?(?:video|footage|clips?|shots?|everything|it|camera|image|handheld)\b|\b(?:remove|reduce|less|fix|no|without|get\s+rid\s+of)\s+(?:the\s+|any\s+|camera\s+)*(?:shake|shakes|shaking|shakiness|wobble|jitter)\b|\bstabili[sz]ed\b|\btoo\s+shaky\b",
     "stabilisieren", 1),
    (r"\bno\s+shaky\s+(?:shots?|clips?|footage|bits)\b|\bskip\s+(?:the\s+)?shaky\s+(?:shots?|clips?|footage|bits)\b", "ohne verwackelte Clips", 1),

    # Format
    (r"\bin\s+(?=(?:vertical|widescreen|black)\b)", "", 1),
    (r"\b(?:make\s+it\s+|turn\s+it\s+|flip\s+it\s+)?(?:vertical(?:ly)?|upright)(?:\s+(?:format|mode|video|orientation|version))?\b(?!\s+(?:of|shot|lens|photo|film|look))", "hochkant", 1),
    (_ALLEIN.replace("WORT", "portrait"), " hochkant", 1), (_ALLEIN.replace("WORT", "(?:horizontal(?:ly)?|landscape)"), " quer", 1), (_ALLEIN.replace("WORT", "square"), " quadratisch", 1),
    (r"\bwide\s?screen\b|\bcinemascope\b", "Breitbild", 1),
    (r"\bfor\s+(?:the\s+)?(?:my\s+)?(?:insta(?:gram)?|ig)\s+(?:feed|post)\b", "für den Instagram-Feed", 1),
    (r"\bfor\s+(?:my\s+|our\s+)?(tik\s?tok|insta(?:gram)?(?:\s+(?:reels?|stor(?:y|ies)))?|ig\s+(?:reels?|stor(?:y|ies))|reels?|youtube(?:\s+shorts?)?|shorts?)\b", r"für \1", 1),
    (r"\b(?:frames\s+per\s+second)\b", "fps", 1),

    # Schrift
    (r"\b(?:no|without|remove|drop|delete|lose)\s+(?:the\s+|a\s+|any\s+)?title\b", "ohne Titel", 1),
    (r"\b(?:make\s+)?the\s+title\s+(?:should\s+be\s+)?(?:(?:" + _ETWAS + r")\s+)*(bigger|larger|smaller)\b", lambda m: "Titel " + ("kleiner" if m[1].lower() == "smaller" else "größer"), 1),
    (r"\b(?:with\s+|add\s+|put\s+|use\s+)?(?:the\s+|a\s+)?(?:new\s+)?(?:title|headline)(?:\s+(?:card|saying|that\s+says|reading|called|should\s+(?:say|be|read)|is|to|:))*\s*(?=\x02)", "Titel ", 1),
    (r"\b(?:call\s+it|name\s+it|titled|entitled|called)\s*(?=\x02)", "Titel ", 1),
    (r"\b(?:with\s+|add\s+)?(?:the\s+|a\s+)?(?:end\s*card|end\s*credits?|credits?|outro\s+text|closing\s+title)(?:\s+(?:saying|that\s+says|reading|should\s+(?:say|be|read)|:))*\s*(?=\x02)", "Abspann ", 1),
    (r"\b(?:with|add|put|include|use)\s+(?:my\s+|our\s+|the\s+|a\s+)?logo\b(?:\s+(?:on\s+(?:it|top|there)|in))?", "mit Logo", 1),
    (r"\b(top|bottom|upper|lower)\s+(left|right)(?:\s+corner)?\b", lambda m: ("oben " if m[1].lower() in ("top", "upper") else "unten ") + ("links" if m[2].lower() == "left" else "rechts"), 1),

    # Farbe
    (r"\b(?:turn\s+it\s+|make\s+it\s+|go\s+)?(?:in(?:to)?\s+)?(?:black\s*(?:and|&|n|'n')\s*white|b\s*(?:&|/|and)\s*w|monochrome|greyscale|grayscale)\b", "schwarzweiß", 1),
    (r"\b(?:more\s+colou?rful|more\s+vibrant|more\s+saturated|more\s+saturation|punchier\s+colou?rs|make\s+(?:it|the\s+colou?rs)\s+pop)\b", "bunter", 1),
    (r"\b(?:less\s+colou?rful|less\s+saturated|less\s+saturation|desaturate(?:d)?|muted\s+colou?rs|more\s+muted)\b", "blasser", 1),
    (r"\bmore\s+contrast\b|\bmore\s+contrasty\b", "mehr Kontrast", 1),
    (r"\bless\s+contrast\b", "weniger Kontrast", 1),
    (r"\b(?:it'?s\s+)?(?:a\s+bit\s+|much\s+|way\s+)?too\s+dark\b|\bbrighter\b|\bbrighten(?:\s+(?:it|everything))?(?:\s+up)?\b|\blighter\b", "heller", 1),
    (r"\b(?:it'?s\s+)?(?:a\s+bit\s+|much\s+|way\s+)?too\s+bright\b|\bdarker\b|\bdarken(?:\s+(?:it|everything))?\b", "dunkler", 1),
    (r"\bwarmer(?:\s+(?:colou?rs|tones?|look))?\b|\bwarm\s+(?:colou?rs|tones?|look|grade|grading)\b", "wärmer", 0),
    (r"\b(?:colder|cooler)(?:\s+(?:colou?rs|tones?|look))?\b|\bcold\s+(?:colou?rs|tones?|look)\b", "kühler", 1),
    (r"\b(?:match|even\s+out|unify|balance)\s+(?:the\s+)?colou?rs\b|\bcolou?r[\s-]?correct(?:ion|ed)?\b|\bcolou?r[\s-]?match(?:ed|ing)?\b", "Farben angleichen", 1),
    (r"\b(?:no|without)\s+(?:film\s+)?grain\b", "ohne Korn", 1),
    (r"\b(?:in\s+(?:a\s+|an\s+)?|with\s+(?:a\s+|an\s+)|give\s+it\s+(?:a\s+|an\s+))([\w-]+(?:\s+\d+)?)\s+(?:look|style|vibe|feel|aesthetic)\b", r"im \1-Look", 1),
    (r"\b(?:no|remove\s+the|without\s+(?:the|a|any)?)\s*(?:look|filter|effect|effects|filters)\b", "ohne Look", 1),

    (r"(?:\b(?:es|das|alles|it|everything)\s+)?(?:\b(?:soll|sollte|should)\s+)?\b(?:aussehen|look)\s+(?=(?:like|wie)\b)", "", 2),
    (r"\b(?:like|wie|as)\s+(?:(?:an?|ein\w*|auf|from|aus)\s+)*(?:(?:old|alte\w*|vintage)\s+)?(vhs|camcorder|polaroid|super\s?8|16\s?mm|8\s?mm)(?:[\s-]*(?:tape|kassette|footage|video|movie|photo|foto|film|"
     r"aufnahme|recording|shot))?(?:\s+(?:from|aus)\s+(?:the\s+|den\s+)?(?:(?:19|20)?\d0(?:'?s|er\w*)))?(?![\w-])", r"\1 Look", 2),

    # Übergänge und Schnitt
    (r"\b(?:is|are|was|looks?|it's|that's)\s*(?:not|n't)\s+too\s+|\b(?:isn't|aren't|wasn't)\s+too\s+", "ist nicht zu ", 1),
    (r"\bnot\s+too\s+(long|short|dark|bright)\b", lambda m: "nicht zu " + {"long": "lang", "short": "kurz", "dark": "dunkel", "bright": "hell"}[m[1].lower()], 1),
    (rf"\b(?:don't\s+(?:make|get|turn|have|want)\s+(?:{_ES}\s+)?|don't\s+|not\s+|nicht\s+)(?:{_ETWAS}\s+)*(?:too\s+(long|short|dark|bright|fast|slow)|(longer|shorter|faster|slower|brighter|darker)(?!\s+than))\b",
     lambda m: "nicht " + {"long": "zu lang", "short": "zu kurz", "dark": "zu dunkel", "bright": "zu hell", "fast": "zu schnell", "slow": "zu langsam", "longer": "länger", "shorter": "kürzer", "faster": "schneller", "slower": "langsamer", "brighter": "heller", "darker": "dunkler"}[(m[1] or m[2]).lower()], 1),
    (r"\b(slow|calm|fast|quick)\s+(?=(?:at|in|towards)\s+the\s+(?:start|beginning|end)\b)", lambda m: ", ruhig " if m[1].lower() in ("slow", "calm") else ", schnell ", 1),
    (rf"\b(?:swap|switch|exchange)\s+(?:the\s+)?(?=(?:{'|'.join(set(ORDNUNG.values()))}) und (?:{'|'.join(set(ORDNUNG.values()))}) Szene\b)", "tausche ", 1),
    (r"\b(slow\s+down|speed\s+up)\s+(?:at\s+)?(?:the\s+)?(start|beginning|intro|opening|end|ending|outro)\b", lambda m: ("am Ende " if m[2].lower() in ("end", "ending", "outro") else "am Anfang ") + ("ruhiger" if m[1].lower()[1] == "l" else "schneller"), 1),
    (rf"\b(?:move|put|bring|place|stick)\s+(?:the\s+|my\s+|a\s+)?(?!it\b|that\b|this\b|them\b|Szene\b|\w+\s+Szene\b)({_MOTIV})\s+(?:to|at)\s+the\s+(?:very\s+)?(start|beginning|front|end)\b", lambda m: f"am {'Ende' if m[2].lower() == 'end' else 'Anfang'} {m[1]}", 1),
    (r"\b(?:with\s+|use\s+|add\s+)?(?:soft|smooth|gentle)\s+transitions?\b|\bcross\s?fades?\b|\bcross\s+dissolves?\b|\bdissolves\b", "weiche Übergänge", 1),
    (r"\b(?:with\s+|use\s+|only\s+)*(?:hard|straight|clean)\s+cuts\b|\bno\s+transitions\b", "harte Schnitte", 1),
    (r"\b(?:with\s+)?(?:fast|quick|rapid|snappy|punchy|tight)\s+(?:cuts?|cutting|editing|edits?|pacing|pace)\b|\b(?:fast|quick)[\s-]paced\b|\bupbeat\b|\benergetic\b|\bhigh[\s-]energy\b", "schnelle Schnitte", 1),
    (r"\b(?:with\s+)?(?:slow|calm|relaxed|gentle|chill|chilled)\s+(?:cuts?|cutting|editing|edits?|pacing|pace|tempo)\b|\bslow[\s-]paced\b|\blaid[\s-]back\b", "ruhig geschnitten", 1),
    (r"\bnot\s+too\s+(?:fast|quick|hectic|frantic)\b", "nicht zu schnell", 1),
    (r"\bnot\s+too\s+(?:slow|boring|calm)\b", "nicht zu langsam", 1),
    (r"\bcut\s+(?:to|on)\s+(?:the\s+)?(?:beat|music)\b|\b(?:on|to)\s+the\s+beat\b|\bbeat[\s-]?sync(?:ed)?\b|\bsync(?:ed)?\s+to\s+the\s+(?:music|beat)\b", "auf den Takt", 1),
    (r"\b(?:in\s+)?chronological(?:ly)?(?:\s+order)?\b|\bin\s+(?:the\s+)?(?:order\s+(?:it|they)\s+(?:was|were)\s+(?:shot|filmed)|shooting\s+order)\b", "chronologisch", 1),
    (r"\b(?:can\s+|could\s+)?(?:the\s+|das\s+|den\s+|am\s+)?(start|beginning|opening|intro|end|ending|outro|anfang|ende)\s+(?:(?:is|should\s+be|feels?|needs?\s+to\s+be|could\s+be|be)\s+)*(?:(?:" + _ETWAS + r")\s+)*(faster|quicker|snappier|punchier|too\s+slow|slower|calmer|too\s+fast)\b",
     lambda m: ("Anfang" if m[1].lower() in ("start", "beginning", "opening", "intro", "anfang") else "Ende") + (" schneller" if re.search("faster|quick|snap|punch|slow$", m[2], re.I) else " ruhiger"), 1),
    (rf"\b(?:{_MACH}\s+)?(?:{_ES}\s+)?(?:(?:is|feels?|should\s+be|needs?\s+to\s+be)\s+)?(?:{_ETWAS}\s+)*(?:faster|quicker|snappier|punchier|pacier|tighter|more\s+(?:dynamic|energetic|energy|pace|punch)|too\s+slow)\b|\bspeed\s+(?:it|things|everything|the\s+(?:whole\s+)?(?:thing|video|cut|edit))\s+up\b|\bpick\s+up\s+the\s+pace\b", "schneller", 1),
    (rf"\b(?:{_MACH}\s+)?(?:{_ES}\s+)?(?:(?:is|feels?|should\s+be|needs?\s+to\s+be)\s+)?(?:{_ETWAS}\s+)*(?:slower|calmer|more\s+(?:relaxed|chill|calm)|less\s+(?:hectic|frantic|busy)|too\s+(?:fast|hectic|frantic|busy))\b|\bslow\s+(?:it|things|everything|the\s+(?:whole\s+)?(?:thing|video|cut|edit))\s+down\b|\bcalm\s+it\s+down\b", "ruhiger", 1),
    (rf"\b(?:{_MACH}\s+)?(?:{_ES}\s+)?(?:(?:is|feels?|should\s+be|needs?\s+to\s+be)\s+)?(?:{_ETWAS}\s+)*(?:shorter|too\s+long)\b", "kürzer", 1),
    (rf"\b(?:{_MACH}\s+)?(?:{_ES}\s+)?(?:(?:is|feels?|should\s+be|needs?\s+to\s+be)\s+)?(?:{_ETWAS}\s+)*(?:longer|too\s+short)\b", "länger", 1),
    (r"\b(?:start\s+over|start\s+from\s+scratch|redo\s+(?:it|everything|the\s+whole\s+thing)|do\s+it\s+all\s+again)\b", "alles neu", 1),
    (r"\b(?:in\s+)?slow[\s-]?mo(?:tion)?\b", "in Zeitlupe", 1),
    (r"\b(?:as\s+a\s+|in\s+)?time[\s-]?lapse\b", "Zeitraffer", 1),
    (r"\b(?:include|with|use|add)\s+(?:the\s+|my\s+|some\s+)?(?:photos|pictures|stills)\b", "mit Fotos", 1),
    (r"\bfade\s+(?:out\s+)?to\s+black\b", "am Ende schwarz ausblenden", 1),

    (r"\b(?:quick|fast|snappy|schnelle)\s+cuts\b", "schnelle Schnitte", 2),
    (r"\b(?:hard|harte)\s+cuts\b", "harte Schnitte", 2),
    (r"(?:(?<=^)|(?<=,)|(?<=,\s))(?:im\s+|in\s+)?landscape(?=\s*(?:,|$|format))", "quer", 2),
    (r"(?:(?<=^)|(?<=,)|(?<=,\s))(?:im\s+|in\s+)?square(?=\s*(?:,|$|format))", "quadratisch", 2),
    (r"\b(?:ganz\s+|schön\s+|sehr\s+)?(?:chillig|chilled)(?:\s+(?:und|and)\s+slow)?\b", "ruhig geschnitten", 2),
    (r"\b(?:calm|quiet|gentle|slow|relaxed|chill|mellow|peaceful|unhurried)\b(?:\s*(?:,|and|&)\s*(?:calm|quiet|gentle|slow|relaxed|chill|mellow|peaceful|soft)\b)*(?=(?:\s*,?\s*[\w-]+)?\s+(?:video|reel|film|edit|clip|montage|story|short|movie)\b|\s*(?:[,.]|$))", "ruhiges", 0),
    (r"\b(?:fast|quick|snappy|punchy|dynamic|lively|energetic|hyped?)\b(?:\s*(?:,|and|&)\s*(?:fast|quick|snappy|punchy|dynamic|lively|energetic|fun)\b)*(?=(?:\s*,?\s*[\w-]+)?\s+(?:video|reel|film|edit|clip|montage|story|short|movie)\b|\s*(?:[,.]|$))", "schnelles", 0),

    # Wo im Video. Zuletzt, damit Befehle Vorrang haben
    (r"\bdon't\s+(start|open|begin|end|finish|close)\s+(?:it\s+)?(?:with|on)\s+(?:the\s+|a\s+|my\s+)?", lambda m: ("nicht am Ende " if m[1].lower() in ("end", "finish", "close") else "nicht am Anfang "), 1),
    (r"\b(?:it\s+should\s+)?(?:start(?:s|ing)?|open(?:s|ing)?|begin(?:s|ning)?|kick(?:s|ing)?\s+off|lead(?:s|ing)?)\s+(?:off\s+|it\s+|out\s+)?(?:with|on|at|in|from)\s+", ", am Anfang ", 1),
    (r"\b(?:it\s+should\s+)?(?:end(?:s|ing)?|finish(?:es|ing)?|clos(?:e|es|ing)|wrap(?:s|ping)?\s+(?:it\s+)?up)\s+(?:off\s+|it\s+|out\s+)?(?:with|on|at|in)\s+", ", am Ende ", 1),
    (r"(?:(?<=^)|(?<=,)|(?<=,\s)|(?<=\bund\s)|(?<=\band\s))(?:opening|start|intro|anfang)\s+(?:mit|with)\s+(?!(?:\w+\s+)?(?:logo|text|titel|title)\b)", "am Anfang ", 2),
    (r"(?:(?<=^)|(?<=,)|(?<=,\s)|(?<=\bund\s)|(?<=\band\s))(?:ending|outro|end)\s+(?:mit|with)\s+(?!(?:\w+\s+)?(?:logo|text|titel|title)\b)", "am Ende ", 2),
    (rf"(?:(?<=^)|(?<=[,.;])|(?<=\band\b)|(?<=\bthen\b))\s*(?:the\s+)?(?!am\b|and\b)({_MOTIV})\s+(?:comes?\s+|goes\s+|right\s+)?first(?=\s*(?:$|[,.;]|and\b|then\b))", r" am Anfang \1", 1),
    (rf"(?:(?<=^)|(?<=[,.;])|(?<=\band\b)|(?<=\bthen\b))\s*(?:the\s+)?(?!am\b|and\b)({_MOTIV})\s+(?:comes?\s+|goes\s+|right\s+)?last(?=\s*(?:$|[,.;]))", r" am Ende \1", 1),
    (r"\b(?:(?:right\s+)?at|in|for|from|to)\s+(?:the\s+)?(?:very\s+)?(?:start|beginning|opening|intro|top|outset)\b(?!\s+of\s+(?!(?:the\s+|my\s+)?(?:video|reel|film|clip|edit|movie|short)\b))(?:\s+(?:show|we\s+see|there'?s|have|put|i\s+want|comes?|use))*", "am Anfang", 1),
    (r"\b(?:(?:right\s+)?at|in|for|to)\s+(?:the\s+)?(?:very\s+)?(?:end|ending|close|outro|finish)\b(?!\s+of\s+(?!(?:the\s+|my\s+)?(?:video|reel|film|clip|edit|movie|short)\b))(?:\s+(?:show|we\s+see|there'?s|have|put|i\s+want|comes?|use))*|\b(?:and\s+)?(?:finally|lastly|to\s+finish(?:\s+off)?|to\s+close)\b,?", "am Ende", 1),
    (r"\b(?:in|somewhere\s+in|for)\s+the\s+middle\b(?!\s+of\s+(?!(?:the\s+|my\s+)?(?:video|reel|film|clip|edit|movie|short)\b))(?:\s+(?:show|we\s+see|have|put|i\s+want))*", "in der Mitte", 1),
    (r"\bfirst(?:ly|\s+of\s+all|\s+up)?\b,?\s+(?:show\s+)?(?=the\b|a\b|some\b)", "am Anfang ", 1),
    (r",?\s*\b(?:and\s+)?(?:then|after\s+that|afterwards|next(?:\s+up)?|followed\s+by|after\s+which)\b,?(?:\s+(?:show|we\s+see|there'?s|have|cut\s+to|go\s+to|comes?|i\s+want))*", ", dann", 1),
    (r"\bin\s+between\b", "dazwischen", 1),

    # Auswahl, Verneinung
    (r"\b(?:everything|all|anything)\s+(?:except|but|besides|apart\s+from)\s+(?:for\s+)?(?:the\s+|my\s+)?(?!Szene)", "alles außer ", 0),
    (r"\b(?:only|just)\s+(?:use\s+|show\s+)?(?:mit\s+Fotos|(?:the\s+|my\s+)?(?:photos|pictures))\b", "nur Fotos", 0),
    (r"\s+only(?=\s*(?:$|,))", "", 0),
    (r"\bonly\s+(?:use\s+)?(?:stuff|clips|shots|footage|material|scenes)?\s*from\s+", "nur vom ", 1),
    (r"\bfrom\s+(?=(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b)", "vom ", 1),
    (rf"\b(?:show\s+|with\s+|i\s+want\s+|add\s+|need\s+)?more\s+(?:shots\s+of\s+|of\s+)?(?:the\s+)?({_MOTIV}){_ENDE}", r"mehr \1", 0),
    (rf"\b(?:there(?:'s|\s+is|\s+are)\s+)?(?:less|fewer|too\s+(?:much|many))\s+(?:shots\s+of\s+|of\s+)?(?:the\s+)?({_MOTIV}){_ENDE}", r"weniger \1", 0),
    (r"\b(?:(?:video|reel|film|edit|clip|montage|movie|cut|story|short)\s+(?:of|about|from|on|showing|with|for)|(?<=Sekunden)\s+(?:of|from|about|video\s+of)|(?<=Minuten)\s+(?:of|from|about))\s+(?:(?:my|our|the|a|an|this|today'?s)\s+)*", ", ", 0),
    (r"\s*\b(?:squeezed|condensed|cut\s+down|boiled\s+down|compressed)\s+(?:in)?to\s+(?=(?:etwa\s+|höchstens\s+)?\d+ (?:Sek|Min))", ", ", 0),
    (rf"\b(?:(?:please\s+)?(?:don'?t|do\s+not|never)\s+(?:show|use|include|add|want|need|put(?:\s+in)?|have|zeig\w*)|{_WEG}|avoid|no|zero|without|not)\s+(?:(?:all|any|every|anything|everything|stuff|the|a|an|my|our|shots?|clips?|scenes?|footage|of|with|bits?|parts?|showing|where\s+you\s+(?:can\s+)?see)\s+)*({_MOTIV}){_ENDE}",
     lambda m: f"keine {m[1]}{' mehr' if re.match(_WEG, m[0], re.I) else ''}", 0),
]
_REGELN = [(re.compile(m, re.I), e, mix) for m, e, mix in _REGELN]
_TAGE = dict(zip("monday tuesday wednesday thursday friday saturday sunday".split(), "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag".split()))
_FARBE = {"red": "rote", "blue": "blaue", "green": "grüne", "yellow": "gelbe", "orange": "orange", "purple": "lila", "pink": "pinke", "white": "weiße", "black": "schwarze", "brown": "braune", "grey": "graue", "gray": "graue"}
SAETZE = {      # ganze Antworten im Gespräch
    "ja": "yes|yes please|yep|yeah|yea|sure|sure thing|sounds good|absolutely|definitely|of course|correct|right|exactly|do it|go for it|that works|works for me|fine|go ahead",
    "nein": "no|nope|nah|no thanks|no thank you|not really|none|nothing|i don't need one|don't need it|no need|skip it|without",
    "egal": "whatever|don't care|i don't care|doesn't matter|i don't mind|up to you|you decide|you choose|your call|surprise me|no idea|not sure|i don't know|dunno|idk|anything|any|no preference",
    "los": "go|let's go|lets go|just do it|start|get going|build it|make it|show me the preview|preview|preview please|enough questions|no more questions|just make it",
    "fertig": "done|we're done|i'm done|perfect|looks good|looks great|looks perfect|looks amazing|that's it|that's great|that's perfect|love it|i love it|it's perfect|it's great|great|great job|good job|awesome|amazing|"
              "nice|nice one|very nice|good|all good|sick|brilliant|lovely|beautiful|stunning|killer|dope|fire|lit|well done|nailed it|you nailed it|spot on|passt so|cheers|cheers mate|thanks|thank you|thanks mate|thanks a lot|leave it like that|leave it as it is|keep it like that|ship it|finish it|render it|export it|final|i'm happy|i'm happy with it|nothing to change|no changes",
    "zurück": "back|go back|undo|undo that|revert|previous version|the previous one was better|it was better before|go back to the previous version",
    "hilfe": "help|help me|what can i say|what can you do|what are my options",
    "stand": "status|what do we have|what do we have so far|where are we",
    "schluss": "quit|exit|bye|goodbye|stop|stop it|i'm done for today|see you|see you later|cancel",
}
SAETZE = {s: k for k, v in SAETZE.items() for s in v.split("|")}


def _nummern(t):
    t = re.sub(r"\b(?:scenes?|shots?|clips?)\s+", "", t, flags=re.I)
    return re.sub(r"\s*(?:\bthrough\b|\bthru\b|\bto\b|-)\s*", " bis ", re.sub(r"\s*(?:,\s*and|\band\b|&)\s*", " und ", t, flags=re.I), flags=re.I)


def _wie(t):
    t = t.lower()
    return ("in Zeitlupe" if t.startswith(("slow", "zeitl")) else "schwarzweiß" if t.startswith("b") and "ack" not in t[3:] and "right" not in t else "als Zeitraffer" if t.startswith(("time", "zeitr"))
            else "rückwärts" if t.startswith(("rev", "back")) else "als Standbild" if "freeze" in t
            else "halb so lang" if "half" in t
            else {"shorter": "kürzer", "longer": "länger", "brighter": "heller", "darker": "dunkler", "warmer": "wärmer", "colder": "kühler", "cooler": "kühler"}[t])


def _worte(t):
    return re.findall(r"[a-zäöüß]+(?:['’][a-z]+)?(?:-[a-zäöüß]+)*", t.lower().replace("’", "'"))


def sprache(text):
    """„de“, „en“ oder „mix“"""
    w = _worte(text)
    en = sum(x in _NUR_EN and x not in _AUCH_DE for x in w) + bool(re.search(r"\d[\s-]*second\b", text, re.I))
    de = sum(x in _DE or bool(re.search(r"[äöüß]", x)) for x in w)
    if not de and (en or w and all(x in _NUR_EN for x in w) and len(w) > 1):
        return "en"
    return "de" if not en else "en" if en > 1.5 * de else "mix"


def antwort(text):
    """„looks great“ -> „fertig“: die Art einer ganzen Antwort, sonst None"""
    def art(t):
        return SAETZE.get(re.sub(r"\s+", " ", re.sub(r"[^\w' ]", " ", t)).strip())
    t = text.lower().replace("’", "'")
    teile = {art(x) for x in re.split(r"[,.!;]+", t) if x.strip()}
    return art(t) or (teile.pop() if len(teile) == 1 else None)


_GRUND = r"(?:it'?s|its|it\s+is|they'?re|because|cause|cos|'cause|since|that'?s|this\s+is|there'?s|i\s+think|nobody|you\s+can|i\s+can|i'?m|my\s+\w+(?:'s|s)?\s+(?:gonna|going|is|are|was|will|wants?|hates?|loves?|gets?|says?)|he|she|we|they|people|otherwise)\b"
_BEFEHL = r"\b(?:Szene|Musik|Titel|Abspann|Originalton|Sekunden|Minuten|schneller|ruhiger|kürzer|länger|heller|dunkler|wärmer|kühler|keine|ohne|weniger|mehr|hochkant|quer|am Anfang|am Ende|stabilisieren)\b"
_TIPP = {"teh": "the", "hte": "the", "adn": "and", "wiht": "with", "wih": "with", "sceen": "scene", "scence": "scene", "secs.": "secs", "vid": "video", "vids": "videos", "pic": "picture", "pics": "pictures", "u": "you", "ur": "your", "n": "and",
         "wanna": "want to", "gimme": "give me", "lil": "little", "dont": "don't", "doesnt": "doesn't", "isnt": "isn't", "alil": "a little", "abit": "a bit", "alot": "a lot"}
_BEFEHLE = "remove delete replace change scene scenes title music sound second seconds minute minutes vertical subtitles captions stencil longer shorter faster slower louder quieter transition transitions beginning without instead original blurry shaky boring healed tattoo".split()


def _tippfehler(t):
    """„remve“, „chnage“, „secnods“: nur Befehlswörter, nur wenn der Rest englisch ist"""
    def wort(m):
        w = m[0].lower()
        if w in _TIPP:
            return _TIPP[w]
        if len(w) < 5 or w in _NUR_EN or w in _BEFEHLE or w in _DE:
            return m[0]
        for x in _BEFEHLE:
            if x[0] == w[0] and (sorted(x) == sorted(w) or abs(len(x) - len(w)) <= 1 and len(x) > 5 and difflib.SequenceMatcher(None, x, w).ratio() >= .9):
                return x
        return m[0]
    return re.sub(r"(?<![\w'\x02])[A-Za-z]+(?![\w'\x02])", wort, t)


_VERTIPPT = {"rauss": "raus", "raus.": "raus", "onhe": "ohne", "ohen": "ohne", "sezne": "szene", "szeen": "szene", "musick": "musik"}
_GENAU = "szene szenen ohne musik titel anfang schluss kürzer länger schneller langsamer lauter leiser austauschen tauschen".split()        # nur verdrehte Buchstaben
_UNGEFAEHR = "sekunden minuten zeitlupe zeitraffer untertitel hochkant video originalton schwarzweiß".split()


def _verschrieben(t):
    """„sezne 3 rauss“, „40 sekunten“, „zeitluppe“: nur Befehlswörter, und nur, wenn kein anderes Wort gemeint sein kann"""
    def wort(m):
        w = m[0].lower()
        if w in _VERTIPPT:
            return _VERTIPPT[w]
        if len(w) < 5 or w in _DE or w in _NUR_EN:
            return m[0]
        for x in _GENAU:
            if len(x) == len(w) and x != w and x[0] == w[0] and x[-1] == w[-1] and sorted(x) == sorted(w):
                return x
        for x in _UNGEFAEHR:
            if x[0] == w[0] and abs(len(x) - len(w)) <= 1 and x[:4] not in (w, x) and not w.startswith(x[:-1]) and difflib.SequenceMatcher(None, x, w).ratio() >= .87:
                return x
        return m[0]
    return re.sub(r"(?<![\w'\x02-])[A-Za-zäöüßÄÖÜ]+(?![\w'\x02-])", wort, t)


def _nackte_nummern(t):
    """„drop 2, 4 and 6“, „swap 3 und 6“, „8 and 2 should trade places“: Bei Änderungen sind das Szenen"""
    kein = r"(?!\s*(?:sek|min|sec|s\b|:|fps|%|x\b|by\b|p\b|k\b|db|er\b|st\b|nd\b|rd\b|th\b|[.,]\d|uhr|bilder|frames|more|times|prozent|percent|davon|von\b|of\b|(?:[a-zäöüß]+(?:en|e|er|y)\s+)?(?:szenen?|scenes?|shots?|clips?|fotos?|photos?|aufnahmen?|pictures?|stück)\b))"
    nr = r"\d{1,2}(?:\s*(?:,(?:\s*(?:and|und)\b)?|and|und|&)\s*\d{1,2})*\b"
    t = re.sub(rf"\b({_WEG}|{_NEU}|keep|don'?t\s+like|stabili[sz]e|freeze|extend|shorten|skippe?|lösche?|streiche?|entferne?|tausche?)\s+((?:bitte|mal|please|out|the|die|der|den|numbers?|nr\.?|no\.?|#|\s)*)({nr}){kein}", r"\1 Szene \3", t, flags=re.I)
    t = re.sub(r"\b((?:tausche?|swap|switch)\s+Szene\s+\d{1,2})\s+(?:mit|gegen|with|und|and|for)\s+(?:der\s+|die\s+|the\s+)?(\d{1,2})\b" + kein, r"\1 und \2", t, flags=re.I)
    t = re.sub(rf"\b(put|play|make|show)\s+({_Z}|\d{{1,2}})\s+(?=(?:in\s+)?(?:slow|reverse|black))", lambda m: f"{m[1]} Szene {ZAHL.get(m[2].lower(), m[2])} ", t, flags=re.I)
    t = re.sub(rf"(?:(?<=^)|(?<=[,;.]\s))({nr})\s+(?=(?:should|must|can|needs?|have|has|is|are|raus|weg|out)\b)", r"Szene \1 ", t, flags=re.I)
    return re.sub(rf"\b(?<=\bin\s)({nr})(?=\s+(?:with|mit|for|as|als|and\b)|\s*(?:$|[?.!]))", r"Szene \1", t, flags=re.I) if re.search(r"\b(?:swap|switch|tausch\w*|als|as|stencil|shot)\b", t, re.I) else t


_ANS = (r"(?:(?<=^)|(?<=,\s)|(?<=\bund\s))(?!(?:den|die|das)\s+(?:ganze|alle|beide))(?:(?:den|die|das)\s+)?(?!szene|letzte|erste|vorletzte|musik|titel|untertitel|abspann|logo|text|alles|alle\b|ganze|kein|nicht|nur\b)"
        r"([^\W\d][\w-]*(?:\s+(?!szene|nicht\b)[^\W\d][\w-]*){0,3})\s+(?:bitte\s+)?")

# Lockeres Deutsch, das die Regeln sonst überhören. (Muster, Ersatz, nur bei Änderungen? None: immer)
_LOCKER = [
    (r"(?:(?<=^)|(?<=[,.]\s)|(?<=\bund\s))(?!ohne\b|kein|nicht\b)(?:(?:die|das|den|alle)\s+)?([^\W\d][\w-]*(?:\s+[^\W\d][\w-]*){0,3}?)\s+(?:(?:bitte|lieber|besser|gern|ganz|einfach)\s+)*(?:weg|raus|aus)\s?lassen\b(?=\s*(?:$|[,.!]|und\b))", r"ohne \1", False),
    (r"\bmusic\s+(?=(?:(?:ein\s+|etwas\s+|bitte\s+|viel\s+|noch\s+)*(?:bisschen\s+)?)(?:leiser|lauter|raus|weg|aus)\b)", "Musik ", None),
    (r"\b(?:der|den)?\s*(?:sound|ton)\s+(?:von|der)\s+(?:der\s+)?(?:machine|maschine|tattoomaschine)\s+(?:soll\s+|muss\s+|bitte\s+|etwas\s+)*(lauter|leiser)\b(?:,?\s*also\s+(?:der|den)\s+originalton)?", r"Originalton \1", None),
    (r"\ban\s+stelle\s+(\d+)\s+(?:will|möchte|hätte|nehme)\s+ich\s+(?:gern\w*\s+)?", r"statt Szene \1 ", True),
    (r"\b(?:ver)?tausche?\s+(?:bitte\s+)?(?:die\s+)?(\w+[en])\s+(?:mit|gegen)\s+der\s+(\w+)n\s+szene\b", r"tausche die \1 und die \2 Szene", True),
    (r"\bfang\w*\s+(?:(?:bitte|gleich|lieber|doch|direkt|dann)\s+)*mit\s+([^,.!?]+?)\s+an\b(?=\s*(?:$|[,.!?]|und\b))", r"am Anfang \1", True),
    (r"\b(kürzer|länger|schneller|langsamer|heller|dunkler)\s*,?\s+nicht\s+(?:kürzer|länger|schneller|langsamer|heller|dunkler)\b", r"\1", True),
    (r"\bnicht\s+(?:zu|so)\s+fast\b", "nicht zu schnell", None), (r"\b(?:eine\s+)?dreiviertel\s?minute\b", "45 Sekunden", None),
    (r"\b(?:clips|aufnahmen|videos|bilder|handyvideos)\b([^,.!?]*)\bwackel\w*\b[^,.!?]*[,.]?\s*(?:bitte\s+)?(?:beruhig\w*|stabilisier\w*|glätte\w*)(?:\s+(?:die|sie|das|es|bitte|mal))*", "stabilisieren", False),
    (r"(?:(?<=^)|(?<=[,.]\s))([^,.!?]{3,50}),\s+(?:das|der|die)\s+(?:zuerst|als\s+erstes|ganz\s+am\s+anfang)(?=\s*(?:$|[,.!]))", r"am Anfang \1", False),
    (r"\bstreiche?\s+(?:(?:bitte|mal|doch|die|den)\s+)*(szene\s+\d+(?:\s*(?:,|und|bis)\s*(?:szene\s+)?\d+)*)", r"\1 raus", True),
    (r"\b(szene\s+\d+(?:\s*(?:,|und|bis)\s*(?:szene\s+)?\d+)*)\s+(?:bitte\s+)?(?:ge)?str[ie]+chen\b", r"\1 raus", True),
    (r"\b(szene\s+\d+)\s+(?:ist\s+|sieht\s+)?(?:\w+\s+)?(?:verwackelt|wackelt|wack(?:e)?lig)\b(?:\s+\w+)?\s*(?:,|\bund\b)\s*(?:(?:kannst|könntest|würdest)\s+du\s+)?(?:(?:die|das|sie|es|mal|bitte)\s+)*"
     r"(?:beruhig\w*|stabilisier\w*|glätten|(?:ruhiger|smooth)\s+machen)\b", r"\1 beruhigen", True),
    (r"(?:(?<=^)|(?<=,\s))(?:bitte\s+)?ohne\s+(szene\s+\d+(?:\s*(?:,|und)\s*\d+)*)(?=\s*(?:bitte\s*)?(?:$|[,.!]))", r"\1 raus", True),
    (r"\b(?:die\s+)?musik\s+(?:übertönt|erschlägt|erdrückt)\b(?![^,.!?]*\bnicht\b)[^,.!?]*(?:,\s*(?:bitte\s+)?(?:etwas\s+|viel\s+)?leiser)?", "Musik leiser", True),
    (r"\b(?:das\s+)?(?:flackern|flimmern|geflacker|geflimmer)\s+(?:bitte\s+)?(?:raus|weg|entfernen|beseitigen)\b", "entflackern", None),
    (r"\b(übergang|blende|überblendung)\s+zwischen\s+(\d+)\s+und\s+(\d+)\b", r"\1 zwischen Szene \2 und \3", True),
    (rf"(?:(?<=^)|(?<=,\s)|(?<=\bund\s))(?:die|den|das)\s+({'|'.join(set(ORDNUNG.values()))})n?\s+(ans\s+ende|an\s+den\s+anfang)\b", r"\1 Szene \2", True),
    (_ANS + r"(?:ganz\s+)?ans\s+ende(?=\s*(?:$|[,.!]|bitte|und\b))", r"am Ende \1", None),
    (_ANS + r"(?:ganz\s+)?an\s+den\s+anfang(?=\s*(?:$|[,.!]|bitte|und\b))", r"am Anfang \1", None),
    (r"\bh(?:ö|oe)r\w*\s+(?:(?:dann|lieber|bitte|doch)\s+)*mit\s+([^,.!?]+?)\s+auf\b(?=\s*(?:$|[,.!?]|und\b))", r"am Ende \1", None),
    (r"(?:(?<=^)|(?<=,\s))(?:ganz\s+)?vorne?\s+(?=(?:die|der|das|den|ein\w*)\b)", "am Anfang ", False),
    (r"(?:(?<=^)|(?<=,\s))(?:ganz\s+)?hinten\s+(?=(?:die|der|das|den|ein\w*)\b)", "am Ende ", False),
]


_EIGNES = r"\b(?:lose|kill|drop|cut|kick|scrap|axe)\b(?!\s+(?:to|on|it|me|us|down|out|together|an?|this|that|between|from|away|with|and|or)\b|\s*(?:$|[,.;!?\x02])|[^,.;!?]*\b(?:shots?|clips?|scenes?|footage|parts?|bits?|stuff|music|song|sound|audio|noise|title|logo|subtitles|captions|talking|boring|shaky|blurry|szenen?)\b)"


def _pfeile(t):
    """„Stencil > Linien > fertig“ ist eine Reihenfolge"""
    x = [y.strip() for y in re.split(r"\s*(?:->|=>|→|\s>\s)\s*", t)]
    return t if len(x) < 3 or not all(x) or any("," in y for y in x[1:-1]) else f"am Anfang {x[0]}, " + "".join(f"dann {y}, " for y in x[1:-1]) + f"am Ende {x[-1]}"


def _locker(t, aendern):
    for muster, ersatz, wann in _LOCKER:
        if wann is None or wann == aendern:
            t = re.sub(muster, ersatz, t, flags=re.I)
    return t


def deutsch(text, aendern=False):
    """Englisches im Satz in monks deutsche Form bringen. Reines Deutsch kommt unverändert zurück. aendern: Das Video gibt es schon."""
    from .auftrag import WOERTLICH
    halter = []

    def halte(m):
        halter.append(m[0])
        return f"\x02{len(halter) - 1}\x02"
    text = re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]", "", text)          # Steuerzeichen aus Kopiertem. \x02 braucht monk unten selbst
    text = re.sub(r"([ \t,;]){20,}", r"\1", text)          # Hunderte Leerzeichen oder Kommas lassen die Muster unten ewig suchen
    t = re.sub(r"(?<=[a-z])[’](?=[a-z])", "'", text, flags=re.I)
    t = re.sub(WOERTLICH, halte, t)
    vorher = t
    t = _verschrieben(t)
    art = sprache(t)
    # Ein Titel ohne Anführungszeichen: bis zum Komma gehört alles dazu
    t = re.sub(r"\b(?:(?:change|set|make)\s+(?:the\s+)?title\s+to|(?:add|put|with|use)\s+(?:a\s+|the\s+)?title\s+(?:that\s+says|saying|reading)|(?<!\w )title:|titled|entitled)\s+([^,;.!?\x02]+?)(?=\s*(?:$|[,;.!?]))", lambda m: "Titel " + halte([f'"{m[1]}"']), t, flags=re.I)
    t = re.sub(r"\btitle(?=:?\s*\x02)", "Titel", re.sub(r"\bend\s*card(?=:?\s*\x02)", "Abspann", t, flags=re.I), flags=re.I)
    if not aendern:
        t = _pfeile(t)
        t = re.sub(_EIGNES, halte, t, flags=re.I) if art != "de" else t         # „kill bill“, „cut the bread“: beim ersten Wunsch ist das ein Bild
    if art == "en":
        t = _tippfehler(t)
        t = re.sub(r"\b(?:um+|uh+|er+m?|like,|you know,?|i mean,?|kind of|sort of)\s+", "", t, flags=re.I)
        t = re.sub(r".*\b(?:no wait|wait no|actually no|scratch that|sorry i mean|i mean|or rather)\b[\s,:]*", "", t, flags=re.I) if not aendern else t
    if art != "de":
        t = re.sub(rf"(?<=\bminute\s)(?:and\s+)?(?:{_Z})\b|\b(?:{_Z})\b(?=[\s-]*(?:seconds?|secs?|minutes?|mins?|and\s+a\s+half|by\b|scenes?|shots?|clips?|,|(?:and\s+)?(?:{_Z}|\d)))",
                   lambda m: m[0] if m[0].lower() == "one" and re.match(r"\s*(?:,|and\b(?!\s+a\s+half))", t[m.end():], re.I) and not re.search(r"\b(?:scenes?|shots?|clips?)\s+$", t[:m.start()], re.I) else str(ZAHL[re.sub(r"\s+", " ", re.sub(r"^and\s+", "", m[0].lower()))]), t, flags=re.I)
    if aendern:
        t = _nackte_nummern(t)
    t = _locker(t, aendern)
    for muster, ersatz, stufe in _REGELN:
        if stufe >= {"en": 0, "mix": 1, "de": 2}[art]:
            t = muster.sub(ersatz, t)
    if art == "de":
        return text if t == vorher else re.sub(r"\x02(\d+)\x02", lambda m: halter[int(m[1])], t)
    if art == "en":
        teile = [x for x in re.split(r"\s*(?:[,;!]|\.(?!\d))\s*", t) if x.strip()]
        if len(teile) > 1:          # „it's blurry“ begründet nur, was schon dasteht, und Lob ist kein Wunsch
            teile = [x for x in teile if antwort(x) != "fertig"] or teile[:1]
        if any(re.search(_BEFEHL, x) for x in teile):
            t = ", ".join(x for x in teile if re.search(_BEFEHL, x) or not re.match(_GRUND, x, re.I) and (aendern or not re.search(r"\b(?:is|are|was)\s+(?:so|too|really|very|pretty)\b", x)))
        elif len(teile) > 1 or aendern:
            t = ", ".join(teile)
    for w, d in _TAGE.items():
        t = re.sub(rf"\b{w}s?\b", d, t, flags=re.I)
    if art == "en":
        t = re.sub(r"\bman\b", "Mann", t)
        t = re.sub(r"\bshort\s+(?=(?:\w+\s+)?(?:video|film|clip|edit|movie|montage)\b)", "kurzes ", re.sub(r"\bkeep\s+it\s+short\b", "kurz", t, flags=re.I), flags=re.I)
        t = re.sub(r"\b(" + "|".join(_FARBE) + r")\s+(?=[a-z])", lambda m: _FARBE[m[1].lower()] + " ", t, flags=re.I)
        t = re.sub(r"(?:(?<=^)|(?<=[\s,]))(?:show\s+(?:me\s+)?|there\s+(?:is|are|should\s+be)\s+|we\s+see\s+)", "", t, flags=re.I)
        t = re.sub(r"\b(?:the|a|an(?=\s+[aeiou])|some|my|our)\s+(?=[a-z\x02])", "", t, flags=re.I)        # Artikel vor dem Motiv stören nur
        t = re.sub(r"\band\s*(?=,|$)|(?:(?<=^)|(?<=,\s))and\s+", "", t, flags=re.I)
        t = re.sub(r"\band\s+(?=(?:am|dann|in der|mit|ohne|keine|Titel|Abspann|Musik|Szene|hochkant|quer|schwarz|schneller|ruhiger|kürzer|länger|tausche|statt|auf den|weiche|harte|schnelle|heller|dunkler"
                   r"|nicht|weniger|mehr|andere|Originalton|stabilisieren|im)\b)", "und ", t, flags=re.I)
        t = re.sub(r"\bbut\b", "aber", re.sub(r"\bwith\s+(?=(?:mit|ohne|weiche|harte|schnelle|keine|Titel|Abspann)\b)", "", t), flags=re.I)
    t = re.sub(r"\x02(\d+)\x02", lambda m: halter[int(m[1])], t)
    return re.sub(r"^[\s,]+", "", re.sub(r"\s*,(?:\s*,)+", ",", re.sub(r"\s+", " ", re.sub(r"\s+,", ",", t)))).strip(" ,")
