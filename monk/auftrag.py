"""Macht aus einem deutschen Satz einen Auftrag mit festen Feldern.

Ohne Sprachmodell greifen feste Regeln. Ist MONK_LLM_URL gesetzt (OpenAI-kompatibel, z. B. FreeLLMAPI,
Ollama, DeepSeek), übernimmt das Modell. Beim Auftrag gehen nur Text und Stichworte raus, nie Bild oder Ton.
"""
import json
import os
import re
import urllib.request
from pathlib import Path

from . import effekte as ef

LEER = {"dauer_s": None, "format": None, "szenen": [], "meiden": [], "tempo": 1.0, "tempo_anfang": 1.0, "tempo_ende": 1.0, "titel": None, "abspann": None,
        "originalton": False, "uebergang": "schnitt", "chronologisch": False, "musik": None,
        "stil": None, "filter": [], "effekte": [], "schnittart": None, "tonschnitt": None, "farbangleich": False, "stimme_klar": False,
        "balken": None, "wackeln_ok": False, "ein_take": False, "hook": False, "stille": False, "regie": None,
        "aufloesung": None, "ohne_musik": False}       # aufloesung: 1080 oder 2160; musik: Name, mehrere mit " + " oder "alle"
WO = ("anfang", "mitte", "ende", "ueberall")
ZAHL = {"eine": 1, "einer": 1, "ein": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "zehn": 10, "halbe": .5, "halben": .5,
        "anderthalb": 1.5, "eineinhalb": 1.5, "zwanzig": 20, "dreißig": 30, "vierzig": 40, "sechzig": 60, "neunzig": 90}
_N = r"(?<![\wäöüß])(\d+(?:[.,]\d+)?|" + "|".join(sorted(ZAHL, key=len, reverse=True)) + ")"
FUELL = set("""mach mache mir bitte ein eine einen einer eines das der die den dem des daraus aus und dann danach mit von vom zum zur für über
video videos clip clips film musikvideo filmchen lang langes langer länge sekunden sekunde minuten minute sek min kurzes kurz kurzen schönes schön cooles cool
geiles geil ordner meinem meinen meine mein unserem unsere unser davon dazu soll sollen sein ist sind wird werden ich will möchte hätte gern gerne lieber eher stattdessen doch
klein kleine kleines kleinen tolles tolle neues neue einfaches einfach nettes lustiges witziges spannendes gutes professionelles
schnitt schnitte schneide schnell schnelle schneller schnellen ruhig ruhige ruhiger ruhigen langsam langsame langsamer beat takt musik auf im in am
hochkant hochformat querformat quadratisch reel reels tiktok shorts short story youtube instagram fürs als etwas so sehr viel viele alles alle
zeig zeige zeigen soll sieht sehen man wie es kommen kommt komm sollte refrain strophe drop dauer laut leise verwackelte verwackelten sollte erst zuerst zunächst format material szenen szene bilder bild insgesamt circa ca etwa ungefähr
dynamisch dynamische dynamischer weiche weichen weich überblendungen überblendung übergang übergänge übergängen chronologisch originalton o-ton
filter effekt effekte look stil style optik farben farbe übergängen schluss ende anfang mitte beginn start los geht beginnt endet weiter richtig ordentlich mal doch noch auch nur nun jetzt da hier wo wenn""".split())


def _sekunden(text):
    m = re.search(r"\b(\d{1,2}):(\d{2})\b(?!\s*(?:format|\d))", text)
    if m and int(m[2]) < 60 and (int(m[1]), int(m[2])) not in ((9, 16), (16, 9), (4, 5)):
        return int(m[1]) * 60 + int(m[2])
    wert = lambda s: float(ZAHL.get(s, 0) or s.replace(",", "."))
    ges = 0.0
    m = re.search(_N + r"[\s-]*(?:minuten?|min\b|minütig\w*)", text)
    if m:
        ges += wert(m[1]) * 60
    m = re.search(_N + r"[\s-]*(?:sekunden?|sek\b|s\b|sekündig\w*)", text)
    if m:
        ges += wert(m[1])
    return ges or None


def _kern(s):
    """Wirft Füllwörter an den Rändern weg, damit eine brauchbare Suchanfrage übrig bleibt."""
    s = re.sub(r"[\"„“”»«]", " ", s)
    w = [x.strip(".,;:!?()") for x in s.split()]
    w = [x for x in w if x]
    # Zahlen vor Zeiteinheiten sind keine Bildinhalte
    w = [x for i, x in enumerate(w) if not (re.fullmatch(r"[\d:.,]+s?", x) or (x.lower() in ZAHL and i + 1 < len(w) and re.match(r"(sek|min)", w[i + 1].lower())))]
    while w and w[0].lower() in FUELL:
        w.pop(0)
    while w and w[-1].lower() in FUELL:
        w.pop()
    return " ".join(w)


def _gestaltung(a, t):
    """Stil, Filter, Übergänge und Effekte aus dem Text holen. Gibt den Text ohne diese Wörter zurück."""
    stil = None
    for k, (worte, eindeutig, _) in ef.STIL.items():
        for w in sorted(worte, key=len, reverse=True):
            e = re.escape(w)
            m = re.search(rf"(?:\b(?:im|in|als|mit)\s+)?(?:\bstil(?:e)?\s+(?:von\s+|eines\s+|einer\s+)?{e}\b(?:[- ]?(?:stil|look|style))?|(?<![\w-]){e}(?:s|r|e[nrs]?)?[- ]?(?:stil|look|style|optik)\b)", t, re.I) \
                or (re.search(rf"(?:\b(?:im|als|mit)\s+)?(?<![\w-]){e}(?:e[nrs]?)?(?![\w-])", t, re.I) if eindeutig or w in ("cinematic", "filmisch", "minimalistisch", "dokumentarisch") else None)
            if m and stil is None:
                stil, t = k, t.replace(m[0], " , ")
    for feld, muster in (("hook", r"(?:mit )?(?:einem )?(?:starke[mnr]?|kräftige[mnr]?) (?:einstieg|hook|anfang)|(?:mit )?hook\b"),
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
    for k, (name, _, _) in ef.REGIE.items():
        nach = re.escape(name.split(" ", 1)[1].split()[0])
        m = re.search(rf"\b(?:im stil von|im stil|wie(?: bei| von)?|à la|a la)\s+(?:{re.escape(name)}|{nach}|{k})(?![\w])(?:[- ]kar-wai|[- ]joon-ho|[- ]ford coppola)?", t, re.I)
        if m:
            ef.wende_regie_an(a, k)
            t = t.replace(m[0], " , ")
            break
    return t


def regeln(text):
    a = json.loads(json.dumps(LEER))
    t = " " + text.strip() + " "
    k = t.lower()
    a["dauer_s"] = _sekunden(k)
    if re.search(r"hochkant|hochformat|9:16|\breels?\b|tiktok|\bshorts?\b|\bstory\b", k):
        a["format"] = "9:16"
    elif re.search(r"quadrat|1:1", k):
        a["format"] = "1:1"
    elif re.search(r"querformat|16:9|youtube", k):
        a["format"] = "16:9"
    a["originalton"] = bool(re.search(r"originalton|o-ton|original-ton|mit (?:dem )?ton der videos", k)) and not re.search(r"(?:ohne|kein\w*) (?:originalton|o-ton)", k)
    a["chronologisch"] = bool(re.search(r"chronologisch|der reihe nach|in der reihenfolge", k))
    if re.search(r"überblend|weiche[nrs]? (?:übergäng|schnitt)|sanfte[nrs]? übergäng", k):
        a["uebergang"] = "weich"
    m = re.search(r"\b(?:musik|song|lied)\s*:\s*([^,;\n]+)", t, re.I)
    if m:
        a["musik"] = m[1].strip(" .\"")
        t = t.replace(m[0], " , ")
    if re.search(r"nicht (?:so|zu) (?:hektisch|schnell|wild)", t, re.I):
        a["tempo"] = .8
        t = re.sub(r"nicht (?:so|zu) (?:hektisch|schnell|wild)", " , ", t, flags=re.I)
    m = re.search(r"abspann[^\"„“»]{0,25}[\"„“»]([^\"“”«]+)[\"“”«]", t, re.I)
    if m:
        a["abspann"] = m[1].strip()
        t = t.replace(m[0], " ")
    m = re.search(r"(?:titel|überschrift|schriftzug|text)[^\"„“»]{0,25}[\"„“»]([^\"“”«]+)[\"“”«]", t, re.I)
    if m:
        a["titel"] = m[1].strip()
        t = t.replace(m[0], " ")
    for m in re.finditer(r"\b(?:ohne|keine?n?r?|nicht)\s+([^,.;!?]+?)(?=[,.;!?]|\s+(?:und|aber|sondern|am|dann)\s|\s*$)", t, re.I):
        s = _kern(m[1])
        if s and not re.search(r"originalton|o-ton|überblend|verwackel|unscharf|wackel|dunkle|doppel|titel|text|musik|zu (?:lang|schnell|hektisch)", m[1], re.I):
            a["meiden"].append(s)
        t = t.replace(m[0], " , ")
    k = t.lower()
    t = _gestaltung(a, t)
    k = t.lower()
    # Tempo nur gesamt, wenn es nicht an eine Stelle gebunden ist
    ganz = " ".join(s for s in re.split(r"[,.;]", k) if not re.search(r"\b(anfang|beginn|start|ende|schluss|zuerst|erst|einstieg|refrain|strophe|drop)\b|dann", s))
    if re.search(r"schnell|hektisch|dynamisch|rasant|knackig|energiegeladen", ganz):
        a["tempo"] = 1.4
    elif re.search(r"ruhig|langsam|entspannt|gemütlich|gemächlich|sanft", ganz):
        a["tempo"] = .65
    for s in re.split(r"[,.;]|\bdann\b|\bund\b", k):
        f = 1.5 if re.search(r"schnell|hektisch|dynamisch|rasant", s) else .6 if re.search(r"ruhig|langsam|sanft|gemächlich", s) else None
        if f and re.search(r"\b(anfang|beginn|start|zuerst|erst|einstieg)\b", s):
            a["tempo_anfang"] = f
        elif f and re.search(r"\b(ende|schluss|finale)\b", s):
            a["tempo_ende"] = f
    # Szenenwünsche: an Satzzeichen und "dann/danach/am Ende" trennen
    teile = re.split(r"[,.;!\n]|\b(?=(?:und )?(?:dann|danach|anschließend|am (?:ende|schluss|anfang)|zum (?:schluss|ende|abschluss)|zu beginn|zuerst|erst|zunächst|in der mitte|(?:hör|ende)\w* mit)\b)", t, flags=re.I)
    folge = False
    for s in teile:
        eff, s = ef.im_text(ef.SZENENEFFEKT, s)
        n = s.lower()
        wo = "ueberall"
        if re.search(r"\b(?:am|zum|als) (?:ende|schluss|abschluss|finale)\b|\bzuletzt\b|\bendet\b|\b(?:hör|ende)\w* mit\b", n):
            wo = "ende"
        elif re.search(r"\bam anfang\b|\bzu beginn\b|\bzuerst\b|\berst\b|\bzunächst\b|\bbeginnt?\b|\bfang\w* mit\b|\bstart\w*\b|\beinstieg\b|\banfangen\b", n):
            wo = "anfang"
        elif re.search(r"\bdann\b|\bdanach\b|\banschließend\b|\bin der mitte\b", n):
            wo = "mitte"
        s = re.sub(r"\b(?:am|zum|zu|als)\s+(?=(?:anfang|ende|schluss|beginn|abschluss|finale|start)\b)", " ", s, flags=re.I)
        n = re.sub(r"\b(?:in der(?= mitte)|es|fang\w*|hör\w*|an(?= und|\s*$)|auf(?=\s*$)|erst|beginnt?|endet?|start\w*|anfangen|enden|dann|danach|anschließend|zuerst|zunächst|zuletzt|anfang|beginn|ende|schluss|abschluss|finale|einstieg|mitte)\b", " ", s, flags=re.I)
        kern = _kern(n)
        if len(kern) >= 3:
            folge |= wo == "mitte"
            a["szenen"].append({"wo": wo, "suche": kern, **({"effekt": eff[0]} if eff else {})})
        elif eff:
            a["effekte"].append({"wo": wo, "name": eff[0]})
    if folge:   # "A, dann B, dann C": auch das erste Glied hat einen festen Platz
        for s in a["szenen"]:
            if s["wo"] == "ueberall":
                if any(x["wo"] == "anfang" for x in a["szenen"]):
                    break
                s["wo"] = "anfang"
    return a


ANWEISUNG = """Du übersetzt einen Videoauftrag in JSON. Antworte NUR mit JSON, ohne Erklärung. Felder:
dauer_s (Zahl oder null), format ("16:9","9:16","1:1" oder null), szenen (Liste aus {"wo":"anfang|mitte|ende|ueberall","suche":"kurze deutsche Bildbeschreibung, was man SIEHT"}, in Reihenfolge),
meiden (Liste kurzer Bildbeschreibungen), tempo (0.4 sehr ruhig bis 1 normal bis 2 sehr schnell), tempo_anfang und tempo_ende (Faktor nur für diesen Teil, sonst 1), titel, abspann (Text oder null), originalton (true/false),
chronologisch (true/false), musik (Dateiname oder null),
uebergang ("schnitt" oder einer aus: """ + ", ".join(ef.UEBERGANG) + """),
stil (null oder einer aus: """ + ", ".join(ef.STIL) + """), filter (Liste aus [name, staerke 0 bis 1], Namen: """ + ", ".join(ef.FILTER) + """),
effekte (Liste aus {"wo":"anfang|mitte|ende|ueberall","name": einer aus: """ + ", ".join(ef.SZENENEFFEKT) + """}), farbangleich (true/false), hook (true bei Wunsch nach starkem Einstieg), stille (true bei Wunsch nach Stille vor dem Höhepunkt).
Stil, Filter und Effekte nur setzen, wenn sie gewünscht sind.
Erfinde keine Wünsche. Nutze für "suche" möglichst Begriffe, die zum vorhandenen Material passen."""


def pruefe(d):
    """Übernimmt nur Felder mit gültigen Werten. Ein Sprachmodell darf den Ablauf nie zum Absturz bringen."""
    a = json.loads(json.dumps(LEER))
    if not isinstance(d, dict):
        raise ValueError("kein JSON-Objekt")
    z = d.get("dauer_s")
    if isinstance(z, (int, float)) and not isinstance(z, bool) and z > 0:
        a["dauer_s"] = float(z)
    if d.get("format") in ("16:9", "9:16", "1:1"):
        a["format"] = d["format"]
    for s in d.get("szenen") or []:
        if isinstance(s, dict) and isinstance(s.get("suche"), str) and s["suche"].strip():
            a["szenen"].append({"wo": s.get("wo") if s.get("wo") in WO else "ueberall", "suche": s["suche"].strip()[:120]})
    a["meiden"] = [m.strip()[:120] for m in d.get("meiden") or [] if isinstance(m, str) and m.strip()]
    for f in ("tempo", "tempo_anfang", "tempo_ende"):
        z = d.get(f)
        if isinstance(z, (int, float)) and not isinstance(z, bool):
            a[f] = float(min(2.5, max(.3, z)))
    for f in ("titel", "abspann", "musik"):
        if isinstance(d.get(f), str) and d[f].strip():
            a[f] = d[f].strip()[:120]
    a["originalton"], a["chronologisch"] = d.get("originalton") is True, d.get("chronologisch") is True
    if d.get("uebergang") in ef.UEBERGANG:
        a["uebergang"] = d["uebergang"]
    for f in d.get("filter") if isinstance(d.get("filter"), list) else []:
        n, v = (f[0], f[1] if len(f) > 1 else .5) if isinstance(f, list) and f else (f, .5)
        if isinstance(n, str) and n in ef.FILTER and isinstance(v, (int, float)):
            a["filter"].append([n, float(min(1, max(0, v)))])
    for e in d.get("effekte") if isinstance(d.get("effekte"), list) else []:
        if isinstance(e, dict) and e.get("name") in ef.SZENENEFFEKT:
            a["effekte"].append({"wo": e.get("wo") if e.get("wo") in WO else "ueberall", "name": e["name"]})
    a["farbangleich"], a["hook"], a["stille"] = (d.get(x) is True for x in ("farbangleich", "hook", "stille"))
    if isinstance(d.get("regie"), str) and d["regie"] in ef.REGIE:
        ef.wende_regie_an(a, d["regie"])
    if isinstance(d.get("stil"), str) and d["stil"] in ef.STIL:
        ef.wende_stil_an(a, d["stil"])
    return a


def lade_einstellungen():
    """~/.config/autovideomonk/einstellungen.env: Zeilen wie MONK_LLM_URL=... Umgebungsvariablen haben Vorrang."""
    p = Path(os.environ.get("MONK_EINSTELLUNGEN", Path.home() / ".config" / "autovideomonk" / "einstellungen.env"))
    if p.exists():
        for z in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(MONK_\w+)\s*=\s*(.*?)\s*$", z)
            if m and m[2]:
                os.environ.setdefault(m[1], m[2].strip("\"'"))


def chat(nachrichten, zeit=90):
    """Eine Anfrage an den OpenAI-kompatiblen Server, Antwort als JSON-Objekt."""
    url = os.environ["MONK_LLM_URL"].rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    koerper = {"model": os.environ.get("MONK_LLM_MODEL", "auto"), "temperature": 0, "messages": nachrichten}
    kopf = {"Content-Type": "application/json"}
    if os.environ.get("MONK_LLM_KEY"):
        kopf["Authorization"] = "Bearer " + os.environ["MONK_LLM_KEY"]
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(koerper).encode(), kopf), timeout=zeit) as r:
        antwort = json.load(r)["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", re.sub(r"<think>.*?</think>", "", antwort, flags=re.S), re.S)
    return json.loads(m[0])


def frage_llm(text, material, musik):
    return pruefe(chat([
        {"role": "system", "content": ANWEISUNG},
        {"role": "user", "content": f"Material: {json.dumps(material, ensure_ascii=False)[:6000]}\nMusik: {musik}\nAuftrag: {text}"}]))


def verstehe(text, material=None, musik=None, melde=print):
    if os.environ.get("MONK_LLM_URL"):
        try:
            return frage_llm(text, material or {}, musik or []), "Sprachmodell"
        except Exception as f:   # Netz, falsches JSON, falscher Schlüssel: Arbeit geht trotzdem weiter
            melde(f"Sprachmodell nicht nutzbar ({type(f).__name__}), nehme die eingebauten Regeln.")
    return regeln(text), "eingebaute Regeln"
