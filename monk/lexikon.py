"""Fachwörter und Gefühle in Bilder übersetzen: „Stencil“, „Froschperspektive“, „Zukunft“, „Bello“.

Das Bildmodell trifft mit einem englischen Fachwort und einer englischen Beschreibung viel besser als mit dem deutschen Wort (tests/messung.md).
Darum steht in lexikon.txt zu jedem Begriff beides. Eigene Wörter, etwa Namen, kommen mit „monk lexikon“ dazu und bleiben auf dem Rechner.
"""
import re
from functools import lru_cache
from pathlib import Path

from .projekt import MonkFehler, einstellungsdatei

# Womit ein Video von einem Gebiet handelt. Dann zählen auch Wörter in Klammern, die sonst etwas anderes heißen („Flash“, „Nadel“)
PROBE = {"tattoo": ("a person getting a tattoo with a tattoo machine", "a tattoo on skin")}
ANTEIL = .15        # so viele Messpunkte müssen es zeigen
PROBE_SCHWELLE = .1      # gemessen: 86 von 100 Tattoobildern liegen darüber, 2 von 100 anderen
_BEIWORT = set("""der die das den dem des ein eine einen einem einer mein meine meinen meinem unser unsere the a an my our some etwas viel ganz richtig
echte echter echtes wahre wahrer groß große großer großes""".split())
_WOZU = set("am an auf aus bei beim im in ins mit nach über und unter vom von vor zu zum zur of on in at and with from to über neben".split())
ALLGEMEIN = {"Tattoo", "Tätowieren", "Tätowierer"}
_ENDUNG = r"(?:e|en|er|es|em|s|n)?"


def eigene():
    return einstellungsdatei().parent / "lexikon.txt"


def _lies(text):
    aus = []
    for z in text.splitlines():
        if not z.strip() or z.startswith("#"):
            continue
        teile = [x.strip() for x in z.split("|")]
        if len(teile) < 3:
            continue
        haupt, _, rest = teile[0].partition("=")
        worte = [haupt.strip()] + [w.strip() for w in rest.split(",") if w.strip()]
        aus.append({
            "name": haupt.strip().strip("()"), "worte": [(w.strip("()").strip(), w.startswith("(")) for w in worte], "gebiet": teile[1],
            "bild": teile[2], "suche": [x.strip() for x in (teile[3] if len(teile) > 3 else teile[2]).split(";") if x.strip()],
        })
    return aus


@lru_cache(1)
def _mitgeliefert():
    return _lies((Path(__file__).parent / "lexikon.txt").read_text(encoding="utf-8"))


def _eigene_eintraege():
    try:
        return _lies(eigene().read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        return []


def eintraege():
    """Eigenes zuerst, es geht vor"""
    return _eigene_eintraege() + _mitgeliefert()


@lru_cache(4)
def _verzeichnis(stand):
    wo = {}
    for e in eintraege():
        for w, vage in e["worte"]:
            k = _form(w)
            if k and (k not in wo or wo[k][1] and not vage):
                wo[k] = (e, vage)
    muster = re.compile(r"(?<!\w)(" + "|".join(re.escape(k).replace(r"\ ", r"[\s-]+") for k in sorted(wo, key=len, reverse=True)) + rf"){_ENDUNG}(?!\w)")
    return wo, muster


def _form(w):
    return re.sub(r"[\s-]+", " ", w.lower().replace("’", "'")).strip()


def verzeichnis():
    try:
        s = eigene().stat()
        return _verzeichnis((str(eigene()), s.st_mtime_ns, s.st_size))
    except OSError:
        return _verzeichnis(None)


def _passt(m, vage, gebiet):
    """„mager“ ist keine Magnum-Nadel und „leider“ kein Leid: Kurze mehrdeutige Wörter dürfen nur ein s oder n mehr haben"""
    return not (vage or gebiet == "gefuehl") or len(m[1]) > 4 or m.end() - m.end(1) == 0 or m[0][len(m[1]):] in ("s", "n")


def finde(text, gebiete=()):
    """[(Eintrag, von, bis)] im Text, lange Wörter zuerst. Mehrdeutiges nur, wenn das Gebiet feststeht: im Material oder durch ein anderes Wort im Text."""
    wo, muster = verzeichnis()
    t = text.lower().replace("’", "'")
    treffer = [(*wo[_form(m[1])], m) for m in muster.finditer(t) if not re.search(r"\b(?:herrn?|frau|familie|firma|mr|mrs|ms)\s+$", t[:m.start()])]      # „Frau Müller“ ist kein Müll
    treffer = [(e, vage, m.start(), m.end()) for e, vage, m in treffer if _passt(m, vage, e["gebiet"])]
    im_text = {e["gebiet"] for e, vage, _, _ in treffer if not vage}
    if re.search(r"tattoo|tätowier|tatoo", t):
        im_text.add("tattoo")
    aus = []
    for e, vage, a, b in treffer:
        if vage and e["gebiet"] not in im_text and (e["gebiet"] not in gebiete or _fremdes(t, treffer, e["gebiet"])):
            continue
        if e["gebiet"] == "gefuehl" and _rest(t, a, b):          # „auf dem Weg zum Strand“ meint keinen Lebensweg
            continue
        aus.append((e, a, b))
    return aus


def handelt_von(text):
    """Gebiete, um die es in einem langen Text sicher geht. Dort heißt „Maschine“ dann Tattoomaschine."""
    return tuple(g for g in PROBE if any(e["gebiet"] == g for e, _, _ in finde(text)))


def im_satz(text, gebiete=()):
    """Alles aus dem Lexikon, wovon ein ganzer Satz spricht, in der Reihenfolge des Satzes. Anders als bei finde() zählen Gefühle auch mitten im Satz."""
    wo, muster = verzeichnis()
    aus = []
    for m in muster.finditer(text.lower().replace("’", "'")):
        e, vage = wo[_form(m[1])]
        if e["gebiet"] == "gefuehl" and text[m.start()].islower() and any(w[0].isupper() and _form(w) == _form(m[1]) for w, _ in e["worte"]):
            continue            # „ich glaube“ ist nicht der Glaube, „morgen“ nicht der Morgen
        if _passt(m, vage, e["gebiet"]) and (not vage or e["gebiet"] in gebiete or e["gebiet"] == "gefuehl" and text[m.start()].isupper()) and e["gebiet"] != "film" and e not in aus:
            aus.append(e)
    return aus


def _fremdes(t, treffer, gebiet):
    """Im Tattoovideo heißt „Nadel“ Tattoonadel. „Fresh coffee“, „Jam Session“ und „Butter auf dem Brot“ sagen selbst, was gemeint ist."""
    for e, _vage, a, b in sorted(treffer, key=lambda x: -x[2]):
        if e["gebiet"] in (gebiet, "film"):
            t = t[:a] + " " + t[b:]
    return [w for w in re.findall(r"\w+", t) if w not in _BEIWORT and w not in _WOZU]


def _rest(text, a, b):
    return [w for w in re.findall(r"\w+", (text[:a] + " " + text[b:]).lower()) if w not in _BEIWORT]


def suchtexte(text, gebiete=()):
    """Wonach das Bildmodell suchen soll: Liste von Möglichkeiten, die beste zählt. Jede ist eine Liste (Text, Gewicht), deren Mittel gilt."""
    f = finde(text, gebiete)
    nur = [[(text, 1)]]
    if not f:
        return nur
    e, a, b = f[0]
    if e["gebiet"] == "gefuehl":
        return [[(x, 1)] for x in e["suche"]]
    if e["gebiet"] == "eigen":          # „Bello am Strand“ -> „brauner Hund am Strand“
        return [[((text[:a] + x + text[b:]).strip(), 1)] for x in e["suche"]]
    if len(f) == 1 and not _rest(text, a, b):
        # gemessen, siehe tests/messung.md: Beschreibungen helfen bei Einstellungsgrößen, bei Tattoo-Stilen kaum
        wort, lang = (1, 1) if e["gebiet"] == "film" else (2, .5)
        return [[(text, 1), (e["suche"][0], wort), *((x, lang) for x in e["suche"][1:])]]
    genau = [e for e, _, _ in f if e["name"] not in ALLGEMEIN][:3]         # bei „Totenkopf-Tattoo“ zählt der Totenkopf
    was = next((e["suche"][0] for e in genau if e["gebiet"] != "film"), None)
    return [[(text, max(1, len(genau))), *((_von(e, was), 1) for e in genau)]] if genau else nur


def _von(e, was):
    """„close-up of a face“ stimmt nur ohne eigenes Motiv. Bei „Hund in Nahaufnahme“ heißt es „close-up of a dog“."""
    m = re.fullmatch(r"(.+?) of an? (?:face|person|scene|landscape|building)", e["suche"][0]) if e["gebiet"] == "film" else None
    return e["suche"][0] if not m else f"{m[1]} of {was}" if was else m[1]


def gleiche_worte(text, gebiete=()):
    """Andere Namen für dasselbe, für Dateinamen und Beschreibungen: „Stencil“ steht auch als „Matrize“ da"""
    f = finde(text, gebiete)
    if len(f) != 1 or f[0][0]["gebiet"] in ("gefuehl", "motiv"):       # bei Motiven stehen auch Verwandte beisammen: Kies und Stein
        return []
    e, a, b = f[0]
    if _rest(text, a, b):
        return []
    return [w for w, vage in e["worte"] if (not vage or e["gebiet"] in gebiete) and _form(w) != _form(text)]


def suche(text):
    """Einträge zu einem Wort, für „monk lexikon WORT“"""
    k = _form(text)
    genau = [e for e in eintraege() if any(_form(w) == k for w, _ in e["worte"])]
    return genau or [e for e in eintraege() if any(k in _form(w) for w, _ in e["worte"])] or [e for e in eintraege() if k in _form(e["bild"])]


def merke(wort, bild):
    """Ein eigenes Wort, zum Beispiel ein Name. Steht es schon da, gilt das Neue."""
    wort, bild = re.sub(r"[|=;,\n()]+", " ", wort).strip(), re.sub(r"[|\n]+", " ", bild).strip()
    if len(wort) < 2 or len(bild) < 3:
        raise MonkFehler('So geht es: monk lexikon "Bello" "brauner Hund mit weißer Pfote"')
    vergiss(wort, leise=True)
    ziel = eigene()
    ziel.parent.mkdir(parents=True, exist_ok=True)
    alt = ziel.read_text(encoding="utf-8") if ziel.exists() else "# Eigene Wörter: Wort = andere Namen | eigen | was man sieht\n"
    ziel.write_text(alt.rstrip("\n") + f"\n{wort} | eigen | {bild}\n", encoding="utf-8")


def vergiss(wort, leise=False):
    ziel = eigene()
    zeilen = ziel.read_text(encoding="utf-8").splitlines() if ziel.exists() else []
    neu = [z for z in zeilen if z.startswith("#") or not any(_form(w) == _form(wort) for e in _lies(z) for w, _ in e["worte"])]
    if len(neu) == len(zeilen):
        if leise:
            return
        raise MonkFehler(f"„{wort}“ steht nicht in deinen eigenen Wörtern.")
    ziel.write_text("\n".join(neu) + "\n", encoding="utf-8")


def aus_merksatz(text):
    """„Bello ist mein brauner Hund“ -> ("Bello", "brauner Hund"). Nur bei einem Namen vorn, sonst None."""
    m = re.fullmatch(r"\s*([A-ZÄÖÜ][\w-]+)\s+(?:ist|heißt|=)\s+(?:mein|meine|unser|unsere|der|die|das|ein|eine)\s+(.{3,120}?)[.!\s]*", text)
    if not m or m[1].lower() in ("das", "es", "er", "sie", "der", "die", "dies", "hier", "mir", "mein", "meine", "schwarzweiß", "musik", "tempo", "hochkant"):
        return None
    if re.search(r"\b(?:nicht|kein\w*|immer|nie|zu|besser|wichtig\w*|lieblings\w*)\b", m[2], re.I):
        return None
    return m[1], m[2]


NAME = {"tattoo": "Tattoo", "motiv": "Motive", "film": "Film und Kamera", "gefuehl": "Gefühle und Gedanken", "eigen": "Eigene Wörter"}


def befehl(a):
    if a.weg:
        vergiss(a.weg)
        print(f"„{a.weg}“ ist vergessen.")
        return 0
    if len(a.wort) >= 2:
        merke(a.wort[0], " ".join(a.wort[1:]))
        print(f"Gemerkt: Bei „{a.wort[0]}“ suche ich ab jetzt nach „{' '.join(a.wort[1:])}“. Das bleibt auf diesem Rechner.")
        return 0
    if a.wort:
        treffer = suche(a.wort[0])
        if not treffer:
            raise MonkFehler(f"„{a.wort[0]}“ kenne ich nicht als Fachwort. Gesucht wird dann genau danach. Beibringen: monk lexikon \"{a.wort[0]}\" \"was man sieht\"")
        for e in treffer[:12]:
            print(f"{e['name']} ({NAME.get(e['gebiet'], e['gebiet'])}): {e['bild'].replace(' ; ', ', oder ')}")
            if len(treffer) < 4 and len(e["worte"]) > 1:
                print("  auch: " + ", ".join(w for w, _ in e["worte"][1:]))
        if len(treffer) > 12:
            print(f"… und {len(treffer) - 12} weitere")
        return 0
    alle = eintraege()
    for g, name in NAME.items():
        worte = [e["name"] for e in alle if e["gebiet"] == g]
        if worte:
            print(f"\n{name} ({len(worte)}):\n  " + ", ".join(worte))
    print('\nNachsehen: monk lexikon stencil. Eigenes Wort: monk lexikon "Bello" "brauner Hund mit weißer Pfote"')
    return 0


def melde_an(neu):
    x = neu("lexikon", befehl, "Fachwörter: was monk darunter sucht, und eigene Wörter wie Namen beibringen")
    x.add_argument("wort", nargs="*", help='nachsehen, oder "WORT" "was man sieht" zum Merken')
    x.add_argument("--weg", metavar="WORT", help="ein eigenes Wort vergessen")
