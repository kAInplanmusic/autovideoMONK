"""„Mehr Effekte“, „mehr individuelle Schnitte“, „es fehlt der Wow-Moment“: verstehen und auf den fertigen Schnittplan legen.

Hier entsteht kein neuer Schnitt. monk sucht im Plan die Szenen aus, denen ein Effekt oder ein besonderer Übergang steht, und lässt den Rest in Ruhe:
Effekte wirken nur, solange sie selten sind. Was von hier kommt, ist an der Szene vermerkt, deshalb geht es mit „weniger Effekte“ wieder weg.
"""
import re

import numpy as np

from . import klang

_VOR = (r"(?:(?:ich\s+(?:brauche?|will|möchte|hätte\s+gern\w*|wünsche?\s+mir)|(?:es|mir|uns|dem\s+video|da|hier|noch)\s+fehl(?:t|en)|fehl(?:t|en)|(?:es|das\s+video|da)\s+brauch\w*|brauch\w*"
        r"|(?:(?:i|it|we)\s+)?(?:needs?|wants?|lacks?)|(?:it'?s\s+)?missing|gib\s+mir|bau\w*|mach\w*|mit|with|add|bitte|noch|mir|etwas|viel|deutlich|einfach)\s+)*")
_ENDE = r"(?=\s*(?:$|[,;.!?\n]|\b(?:und|aber|and|but|bitte|please|noch|rein|einbauen|dazu)\b))"
_ART = r"(?:individuell|abwechslungsreich|kreativ|ausgefallen|besonder|interessant|spannend|verschieden|unterschiedlich|cool|creativ|interesting|varied|different)\w*"
_TOLL = r"(?:coole?|fette?|krasse?|geile?|spektakuläre?|verschiedene?|besondere?|visuelle?|starke?|tolle?|schöne?)[nr]?"
_NEIN = r"\b(?:nicht|kein\w*|ohne|nie|weniger|zu\s+viele?|no|not|without)\s+(?:\w+\s+)?$"

_NOMEN = r"(?:schnitte?n?|übergänge?n?|schnittarten|cuts|transitions)"
_ARTIKEL = r"(?:der|den|die|das|ein(?:en|em)?|a|the|so|richtige\w*|echte\w*|große\w*|kleine\w*|mehr|more|some)"
_SCHLUSS = r"\s+(?:am|zum|at\s+the)\s+(?:ende|schluss|end)"
_MACH = r"(?:mach\w*|soll\w*|es|das|video|bitte|noch|viel|etwas|insgesamt|alles|make|it|more)"

_MUSTER = (
    ("weg", r"\b(?:(?:bitte|etwas|viel|deutlich)\s+)*(?:(?:weniger|zu\s+viele?|too\s+many|fewer|less)\s+effe[ck]te?n?s?"
            r"|(?:die\s+)?effekte\s+(?:bitte\s+)?wieder\s+(?:weg|raus|rausnehmen))\b"),
    ("effekte", rf"\b{_VOR}(?:mehr|more|viele?n?|ein\s+paar|some|lots\s+of|zusätzliche)\s+(?:{_TOLL}\s+)*(?:video\s?)?effe[ck]te?n?s?\b{_ENDE}"),
    ("effekte", rf"\b(?:mit|with)\s+(?:{_TOLL}\s+)+effe[ck]te?n?s?\b{_ENDE}"),
    ("schnitte", rf"\b{_VOR}(?:mehr|more)\s+(?:{_ART}\s+)*(?:übergänge?n?|transitions)\b{_ENDE}"),
    ("schnitte", rf"\b{_VOR}(?:(?:mehr|more|viele?)\s+)?(?:{_ART}\s+)+{_NOMEN}\b{_ENDE}"),
    ("schnitte", rf"\b{_VOR}(?:(?:es|das|das\s+video|den\s+film)\s+)?(?:mehr\s+|more\s+)?{_ART}\s+(?:geschnitten|schneiden|geschnitten\s+sein)\b{_ENDE}"),
    ("schnitte", rf"\b(?:der\s+|den\s+)?schnitt\s+(?:(?:soll\w*|muss|könnte|darf|bitte|noch|etwas|machen?)\s+)*{_ART}er(?:\s+(?:sein|werden|machen))?\b{_ENDE}"),
    ("schnitte", rf"\b{_VOR}(?:mehr|more)\s+(?:abwechslung|variation|variety)\b(?:\s+(?:im|in\s+den|beim|in\s+the)\s+(?:schnitt\w*|video|cut|edit))?{_ENDE}"),
    ("wow", rf"\b{_VOR}(?:{_ARTIKEL}\s+)*wow[\s-]?(?:moment\w*|effe[ck]t\w*|faktor|factor)(?P<ende>{_SCHLUSS})?\b{_ENDE}"),
    ("wow", rf"\b{_VOR}(?:mehr|more)\s+(?:wow|wumms|wucht|bäm+)\b{_ENDE}"),
    ("wow", rf"\b(?:(?:mir|uns|es|da|hier|dem\s+video)\s+)?(?:fehl(?:t|en)|brauch\w*|needs?|lacks?|missing|will|möchte)\s+(?:noch\s+)?(?:{_ARTIKEL}\s+)*"
            rf"(?:wow|höhepunkt|highlight|climax|knaller)(?P<ende>{_SCHLUSS})?\b{_ENDE}"),
    ("wow", rf"\b(?:{_MACH}\s+)*(?:spektakulärer|krasser|epischer|beeindruckender|eindrucksvoller|spectacular|epic)(?:\s+(?:machen|sein|werden))?\b{_ENDE}"),
)


def deute(text):
    """„mehr Effekte, Drehbank“ -> (["effekte"], [Wortlaut], "Drehbank")"""
    was, klar = [], []
    for name, muster in _MUSTER:
        ab = 0
        while m := re.compile(muster, re.I).search(text, ab):
            if name != "weg" and re.search(_NEIN, text[:m.start()], re.I):
                ab = m.end()
                continue
            name_ = "wow_ende" if m.groupdict().get("ende") else name
            was += [name_] if name_ not in was else []
            klar.append(m[0].strip())
            text, ab = text[:m.start()] + " , " + text[m.end():], m.start()
    return (["weg"] if "weg" in was else was), klar, text


def dazu(au, neu):
    """Noch einmal „mehr Effekte“ heißt noch mehr, höchstens dreifach. Ein Höhepunkt genügt."""
    da = au.get("wirkung") or []
    if neu == ["weg"]:
        au["wirkung"] = []
    elif neu:
        au["wirkung"] = [*da, *(x for x in neu if x not in da or x[:3] != "wow" and da.count(x) < 3)]


NAME = {"effekte": "mehr Effekte", "schnitte": "abwechslungsreiche Schnitte", "wow": "ein deutlicher Höhepunkt", "wow_ende": "ein deutlicher Höhepunkt am Ende"}


# --- Auf den Plan legen -----------------------------------------------------------
JE_EFFEKT, JE_SCHNITT = 4, 4            # auf so viele Szenen kommt je Wunsch ein Effekt, ein besonderer Übergang
FLOTT, RUHIG = ("reissschwenk", "blitz", "reisszoom", "lichteinfall"), ("schwarz", "verwischen", "weich")


def _merke(s, was):
    s["wirkung"] = sorted({*s.get("wirkung", []), was})


def _passt(plan, clip, s, effekt):
    """Reicht die Aufnahme für diesen Effekt, ohne in eine andere Szene zu geraten?"""
    from . import plan as pl
    d = lambda x: pl.quellzeit(x, clip.info, plan["fps"])
    ab, bis = s["ab_s"], s["ab_s"] + d({**s, "effekt": effekt})
    ende = next((b for a, b in clip.szenen if a - .01 <= ab < b), clip.info["dauer"])
    return bis <= ende - pl.RAND and not any(x is not s and x["quelle"] == s["quelle"] and x["ab_s"] < bis and ab < x["ab_s"] + d(x) for x in plan["plaetze"])


def _bewegung(clip, s, dauer):
    da = (clip.t >= s["ab_s"]) & (clip.t <= s["ab_s"] + dauer)
    return float(clip.bewegung[da].mean()) if da.any() else 0.0


def _moeglich(plan, clip, s, unruhig):
    """Effekte, die dieser Szene stehen, der beste zuerst"""
    from . import begleit
    d, i = (s["bis"] - s["von"]) / plan["fps"], clip.info
    aus = []
    if not s.get("originalton"):            # alles andere nähme der Szene den Ton
        if not i.get("foto") and d >= .8 and i["fps"] >= 1.96 * plan["fps"] and not begleit.verlangsamt(i):
            aus.append("zeitlupe")
        if not i.get("foto") and d >= 1.2 and unruhig:
            aus.append("rampe")
        if not i.get("foto") and d >= 1.4:
            aus.append("haltebild")
    return [x for x in [*aus, "blitz"] if x == "blitz" or _passt(plan, clip, s, x)]


def _effekte(plan, idx, soll):
    pl_, fps = plan["plaetze"], plan["fps"]
    weg = {s["nr"]: _bewegung(idx[s["quelle"]], s, (s["bis"] - s["von"]) / fps) for s in pl_}
    mitte = float(np.median(list(weg.values())))
    frei = [s for s in pl_ if not s.get("effekt") and not s.get("fest") and "effekt" not in s.get("wirkung", []) and 1 < s["nr"] < len(pl_)]          # Anfang und Schluss bleiben ruhig
    # zuerst dort, wo die Musik umschlägt oder laut ist und sich im Bild etwas tut
    wert = lambda s: (s.get("stufe") == "laut") + (s["nr"] > 1 and s.get("stufe") != pl_[s["nr"] - 2].get("stufe")) + .8 * (weg[s["nr"]] >= mitte)
    neu = []
    while frei and len(neu) < soll:
        belegt = [s["nr"] for s in pl_ if s.get("effekt")]
        abstand = lambda s: min((abs(s["nr"] - n) for n in belegt), default=9)
        frei = [s for s in frei if abstand(s) > 1]
        if not frei:
            break
        s = max(frei, key=lambda s: (wert(s) + min(abstand(s), 6) * .4, -s["nr"]))
        frei.remove(s)
        da = [x.get("effekt") for x in pl_]
        if wahl := _moeglich(plan, idx[s["quelle"]], s, weg[s["nr"]] >= mitte):
            s["effekt"] = min(wahl, key=lambda x: (da.count(x), wahl.index(x)))         # Abwechslung geht vor
            _merke(s, "effekt")
            neu.append(s)
    return neu


def _schnitte(plan, soll):
    from .fassung import erlaubt
    pl_, au, fps = plan["plaetze"], plan["auftrag"], plan["fps"]
    arten = RUHIG if au.get("tempo", 1) < .8 else FLOTT
    besonders = lambda s: s["uebergang"] not in ("schnitt", au.get("uebergang"))
    neu = []
    frei = [s for s in pl_[1:] if not besonders(s) and not s.get("fest") and "uebergang" not in s.get("wirkung", [])
            and not any(abs(s["nr"] - x["nr"]) < 2 for x in pl_ if "moment" in x.get("wirkung", []))]           # neben dem Höhepunkt nichts, das ihm die Schau stiehlt
    wert = lambda s: 2 * (s.get("stufe") != pl_[s["nr"] - 2].get("stufe")) + (s.get("teil") != pl_[s["nr"] - 2].get("teil"))
    while frei and len(neu) < soll:
        belegt = [s["nr"] for s in pl_ if besonders(s)]
        abstand = lambda s: min((abs(s["nr"] - n) for n in belegt), default=9)
        frei = [s for s in frei if abstand(s) > 1]
        if not frei:
            break
        s = max(frei, key=lambda s: (wert(s) + min(abstand(s), 6) * .5, -s["nr"]))
        frei.remove(s)
        da = [x["uebergang"] for x in pl_]
        wahl = [x for x in arten if x != au.get("uebergang") and erlaubt(x, s, fps) == x and not (x == "blitz" and s.get("effekt") == "blitz")]
        if wahl:
            s["uebergang"] = min(wahl, key=lambda x: (da.count(x), wahl.index(x)))
            _merke(s, "uebergang")
            neu.append(s)
    return neu


def _hoehepunkt(plan, idx, am_ende):
    """Kurze Stille, tiefer Schlag und Zeitlupe: So merkt man, dass das jetzt der Moment ist"""
    from . import regisseur
    pl_, fps, au = plan["plaetze"], plan["fps"], plan["auftrag"]
    if len(pl_) < 2:
        return []
    da = next((x for x in pl_ if "moment" in x.get("wirkung", [])), None)
    if da and am_ende and da is not pl_[-1]:            # soll jetzt doch ans Ende
        if "gipfel" in da["wirkung"]:
            da["effekt"] = None
        da["wirkung"] = [x for x in da["wirkung"] if x not in ("gipfel", "moment")]
        da = None
    nr = da["nr"] if da else len(pl_) if am_ende else max(2, regisseur.gipfel(plan))
    s, teile = pl_[nr - 1], []
    for x in pl_:
        if x is not s and x.get("rolle") == "hoehepunkt":
            x.pop("rolle")
    s["rolle"] = "hoehepunkt"
    if plan["musik"].get("datei", True) and not au.get("ohne_musik") or au.get("sprecher"):
        n = max(4, round(min(.6, 60 / (plan["musik"].get("bpm") or 120)) * fps))
        plan["stille"] = [max(0, s["von"] - n), s["von"]]
        teile.append("davor kurz Stille")
    if da:              # steht schon, nur die Stille gehört zu jedem neuen Schnitt neu dazu
        return []
    _merke(s, "moment")
    if not au.get("geraeusche"):
        au["geraeusche"] = ["tief", klang.GIPFEL]
        teile.append("darauf ein tiefer Schlag")
    if not s.get("effekt") and not s.get("fest"):
        wahl = _moeglich(plan, idx[s["quelle"]], s, True)
        s["effekt"] = "zeitlupe" if "zeitlupe" in wahl else "blitz"
        _merke(s, "gipfel")
    if s.get("effekt"):
        from .fassung import EFFEKT
        teile.append(EFFEKT[s["effekt"]])
    return [f"Szene {nr} ist jetzt der Höhepunkt: {', '.join(teile)}. Soll es etwas anderes sein, sag zum Beispiel: der Höhepunkt ist das fertige Teil."]


def setze(plan, clips):
    """Trägt ein, was im Auftrag unter „wirkung“ steht und noch fehlt. Liefert Sätze für den Bericht."""
    from . import plan as pl
    will, idx, pl_ = plan["auftrag"].get("wirkung") or [], {c.name: c for c in clips}, plan["plaetze"]
    if not will:
        return []
    texte, vorher = [], {s["nr"]: s.get("effekt") for s in pl_}
    if {"wow", "wow_ende"} & set(will):
        texte += _hoehepunkt(plan, idx, "wow_ende" in will)
    gibt = lambda was: sum(was in s.get("wirkung", []) for s in pl_)
    for was, je, dazu in (("effekte", JE_EFFEKT, lambda n: _effekte(plan, idx, n)), ("schnitte", JE_SCHNITT, lambda n: _schnitte(plan, n))):
        if n := will.count(was):
            merk = "effekt" if was == "effekte" else "uebergang"
            soll = n * max(1, round(len(pl_) / je)) - gibt(merk)
            if soll > 0 and not dazu(soll):
                texte.append(f"Für noch einen {'Effekt' if was == 'effekte' else 'besonderen Übergang'} finde ich keine passende Szene. Nenn mir eine, zum Beispiel: Szene 3 in Zeitlupe.")
    neu = [s for s in pl_ if s.get("effekt") != vorher[s["nr"]]]
    for s in neu:
        s["originalton"] = pl.mit_ton(plan["auftrag"], idx[s["quelle"]].info["ton"], s["effekt"])
    if neu:
        pl._zuschnitt(plan, clips, neu)
    return texte


def nimm_weg(plan, clips):
    """Alles zurück, was von hier kam. Von Hand gewählte Effekte bleiben. False: Es gab nichts."""
    from . import plan as pl
    au, neu, da = plan["auftrag"], [], bool(plan["auftrag"].get("wirkung"))
    idx = {c.name: c for c in clips}
    for s in plan["plaetze"]:
        merk = s.pop("wirkung", [])
        if {"effekt", "gipfel"} & set(merk) and s.get("effekt"):
            s["effekt"] = None
            s["originalton"] = pl.mit_ton(au, idx[s["quelle"]].info["ton"], None)
            neu.append(s)
        if "uebergang" in merk:
            from .fassung import erlaubt
            s["uebergang"] = erlaubt(au.get("uebergang") or "schnitt", s, plan["fps"]) if s["nr"] > 1 else "schnitt"
        da = da or bool(merk)
    if {"wow", "wow_ende"} & set(au.get("wirkung") or []):
        if not au.get("stille"):
            plan["stille"] = None
        if au.get("geraeusche") == ["tief", klang.GIPFEL]:
            au["geraeusche"] = None
    au["wirkung"] = []
    if neu:
        pl._zuschnitt(plan, clips, neu)
    return da
