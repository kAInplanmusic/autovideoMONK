"""Von Fassung zu Fassung: behalten, was schon gut war, und aus dem Vergleich der Pläne sagen, was sich geändert hat."""
import copy

import numpy as np

from . import MonkFehler, bibliothek as bib, kamera, kapitel, plan as pl
from .effekte import FILTER, STIL, SZENENEFFEKT, UEBERGANG, stilname
from .formate import NAME as FORMAT, absage
from .material import RAND
from .musik import energie_bei
from .verstehen import nenne

FARBE = {
    "belichtung": "heller",
    "dunkler": "dunkler",
    "kontrast": "mehr Kontrast",
    "warm": "wärmer",
    "kuehl": "kühler",
    "saettigung": "sattere Farben",
    "dynamik": "lebendigere Farben",
    "entsaettigt": "blassere Farben",
    "schwarzweiss": "schwarzweiß",
    "korn": "Filmkorn",
    "sepia": "Sepia",
    "vignette": "dunkle Ränder",
    "schaerfe": "schärfer",
    "unschaerfe": "weichgezeichnet",
    "gluehen": "weiches Leuchten",
    "kino": "Kinofarben",
    "verblasst": "verblasste Farben",
    "farbsaum": "Farbsäume",
}
BOGEN = {"steigend": "Spannung baut sich auf", "mitte": "Höhepunkt in der Mitte", "wellen": "Tempo in Wellen", "ausklingend": "klingt ruhig aus"}
BLENDE = {
    "schnitt": "harte Schnitte",
    "weich": "weiche Blende",
    "schwarz": "Schwarzblende",
    "weiss": "Weißblende",
    "farbe": "Farbblende",
    "wischen": "Wischblende",
    "reissschwenk": "Reißschwenk",
    "reisszoom": "Reißzoom",
    "stoerung": "Bildstörung",
    "lichteinfall": "Lichteinfall",
    "filmbrand": "Filmbrand",
    "blitz": "Blitz",
    "zoom": "Zoom",
    "drehen": "Drehung",
}
EFFEKT = {"zeitlupe": "Zeitlupe", "zeitraffer": "Zeitraffer", "rampe": "Tempo-Rampe", "rueckwaerts": "rückwärts", "standbild": "Standbild", "haltebild": "angehaltenes Bild", "blitz": "Blitz"}

GERAEUSCH_WO = {"jeder": "jedem Schnitt", "hoehepunkt": "dem Höhepunkt"}


def farbe(n):
    return FARBE.get(n) or FILTER[n][0][-1] if n in FILTER else n


def zeit(s):
    s = round(s)
    return f"{s} Sekunden" if s < 100 and s != 60 else "1 Minute" if s == 60 else f"{s // 60} Minuten" if s % 60 == 0 else f"{s // 60}:{s % 60:02} Minuten"


def _name(datei):
    return datei.rsplit("/", 1)[-1].rsplit(".", 1)[0]


def _bedarf(s, bis_von, fps):
    return bis_von / fps * (SZENENEFFEKT[s["effekt"]][1] if s.get("effekt") else 1)


def _start(clip, ab, d):
    """Startzeit, ab der d Sekunden in dieselbe Aufnahme passen. Notfalls etwas früher, sonst None."""
    for a, b in clip.szenen:
        if a - 1e-3 <= ab < b:
            if ab + d <= b - RAND + 1e-6:
                return ab
            frueh = b - RAND - d
            return round(frueh, 3) if frueh >= (a + RAND if a > 0 else 0) - 1e-6 else None
    return None


def _wichtig(s):
    return bool(s.get("fest") or s.get("grund", "").startswith("ausgetauscht"))


def _behalte(alt, n):
    """Welche n der alten Szenen bleiben, wenn es weniger werden? Erste, letzte, Ausgetauschtes und Gewünschtes zuerst, der Rest gleichmäßig."""
    stufe, gesehen = [], set()
    for i, s in enumerate(alt):
        w = s.get("suche")
        stufe.append(4 if i in (0, len(alt) - 1) else 3 if _wichtig(s) else 2 if w and w not in gesehen else 0)      # Wiederholungen eines Wunschbilds sind nicht wichtiger als der Rest
        gesehen.add(w)
    weg = []
    while len(alt) - len(weg) > n:
        rest = [i for i in range(len(alt)) if i not in weg]
        unten = min(stufe[i] for i in rest)
        weg.append(max((i for i in rest if stufe[i] == unten), key=lambda i: (min([abs(i - w) for w in weg] or [0]), -abs(i - len(alt) / 2))))
    return [i for i in range(len(alt)) if i not in weg]


def _zuordnung(alt, neu):
    """Neuer Platz -> alte Szene, Reihenfolge bleibt."""
    if len(neu) <= len(alt):
        return dict(enumerate(_behalte(alt, len(neu))))
    vorn = 0
    while vorn < len(alt) - 1 and (alt[vorn]["von"], alt[vorn]["bis"]) == (neu[vorn]["von"], neu[vorn]["bis"]):
        vorn += 1
    z, a, n = {i: i for i in range(vorn)}, len(alt) - vorn, len(neu) - vorn
    for i in range(a):
        z[vorn + (round(i * (n - 1) / (a - 1)) if a > 1 else n - 1 if vorn else 0)] = vorn + i
    return z


def bei_fps(plan, fps):
    """Derselbe Plan in Bildern einer anderen Bildrate, nur zum Vergleichen"""
    if plan["fps"] == fps:
        return plan
    r = lambda x: round(x * fps / plan["fps"])
    return {**plan, "fps": fps, "bilder": r(plan["bilder"]), "plaetze": [{**s, "von": r(s["von"]), "bis": r(s["bis"])} for s in plan["plaetze"]]}


def gleich_geschnitten(alt, neu):
    a, b, tol = bei_fps(alt, neu["fps"])["plaetze"], neu["plaetze"], 0 if alt["fps"] == neu["fps"] else 1 + neu["fps"] / alt["fps"]
    return len(a) == len(b) and all(abs(x[k] - y[k]) <= tol for x, y in zip(a, b) for k in ("von", "bis"))


def uebernimm(alt, neu, clips, m, augen=None, regel=None, nur_feste=False, war=None):
    """Trägt die Szenen der alten Fassung in den neuen Plan ein, soweit sie hineinpassen. Gesperrte Stellen bleiben gesperrt. war: Auftrag vor der Änderung."""
    au, idx, fps = neu["auftrag"], {c.name: c for c in clips}, neu["fps"]
    alt = bei_fps(alt, fps)
    neu["gesperrt"] = copy.deepcopy(alt.get("gesperrt", []))
    A, N = alt["plaetze"], neu["plaetze"]
    gemessen = [dict(s) for s in N]
    if au.get("ein_take"):
        return neu
    da, war = set(), war or alt["auftrag"]

    def darf(auftrag):
        """(Clip, Zeit) -> gehört die Stelle zur Auswahl dieses Auftrags?"""
        frei = dict(zip(idx, bib.erlaubt(clips, auftrag.get("nur"), auftrag.get("ohne"))))

        def ja(name, t):
            c = idx[name]
            j = next((j for j, (a, b) in enumerate(c.szenen) if a - 1e-6 <= t < b), len(c.szenen) - 1)
            return frei[name][j] and (auftrag.get("fotos") or not c.info.get("foto"))
        return ja

    def dreht(auftrag):
        nur, ohne = auftrag.get("kamera_nur") or [], auftrag.get("kamera_ohne") or []

        def ja(name, t):
            if not nur and not ohne:
                return True
            c = idx[name]
            i = int(np.argmin(np.abs(c.t - t)))
            da_ = {a for a, feld in kamera.arten(c).items() if feld[i]}
            return (not nur or bool(da_ & set(nur))) and not da_ & set(ohne)
        return ja
    # Hat sich die Auswahl geändert, fliegt nur raus, was nicht mehr passt, und nur das kommt rein, was vorher nicht erlaubt war
    if any((au.get(k) or []) != (war.get(k) or []) for k in ("nur", "ohne", "fotos", "kamera_nur", "kamera_ohne")):
        (j1, k1), (j0, k0) = (darf(au), dreht(au)), (darf(war), dreht(war))
        jetzt, vorher = lambda name, t: j1(name, t) and k1(name, t), lambda name, t: j0(name, t) and k0(name, t)
    else:
        jetzt = vorher = lambda name, t: True
    for j, i in kapitel.zuordnung({**alt, "auftrag": war}, neu, _zuordnung).items():
        s, z = A[i], N[j]
        if s["quelle"] not in idx or nur_feste and not s.get("fest"):
            continue
        if not s.get("fest") and (not jetzt(s["quelle"], s["ab_s"]) or z["quelle"] in idx and not vorher(z["quelle"], z["ab_s"])):
            continue
        ab = _start(idx[s["quelle"]], s["ab_s"], _bedarf(s, z["bis"] - z["von"], fps))
        if ab is None:
            z["suche"] = s.get("suche")
            continue
        z.update(quelle=s["quelle"], ab_s=ab, suche=s.get("suche"), effekt=s.get("effekt"), grund=s.get("grund", ""), warum=s.get("warum"),
                 originalton=pl.mit_ton(au, idx[s["quelle"]].info["ton"], s.get("effekt")))
        if au["uebergang"] == alt["auftrag"].get("uebergang"):
            z["uebergang"] = erlaubt(s["uebergang"], z, fps) if j else "schnitt"
        z.pop("teil", None)
        for k in ("filter", "fest", "name", "dazu", "hinten", "teil", "wirkung"):
            if s.get(k) is not None and (k != "dazu" or alt.get("groesse") == neu.get("groesse")):
                z[k] = s[k]
        da.add(j)
    aw = pl.Auswahl(clips, augen, list(au["meiden"]) + list((regel or {}).get("meiden", [])), False, au.get("wackeln_ok", False),
                    nur=au.get("nur"), ohne=au.get("ohne"), takes=au.get("takes")).nur_kamera(au)
    nr = {c.name: i for i, c in enumerate(clips)}
    aw.belegt = [(nr[N[j]["quelle"]], N[j]["ab_s"], N[j]["ab_s"] + _bedarf(N[j], N[j]["bis"] - N[j]["von"], fps)) for j in da]
    aw.belegt += [(nr[q["quelle"]], q["ab_s"], q["ab_s"] + q["dauer_s"]) for q in neu["gesperrt"] if q["quelle"] in nr]
    for j, z in enumerate(N):
        if j in da:
            continue
        d, c = _bedarf(z, z["bis"] - z["von"], fps), nr[z["quelle"]]
        if any(c == q and z["ab_s"] < b and z["ab_s"] + d > a for q, a, b in aw.belegt):
            w = z.get("suche")
            f = aw.waehle(d, wunsch=aw.wunsch(w, d), energie=energie_bei(m, neu["musik"]["ab_s"] + z["von"] / fps),
                          nachbarn=[nr[N[k]["quelle"]] for k in (j - 1, j + 1) if 0 <= k < len(N)])
            if f:
                z.update(quelle=clips[f[0]].name, ab_s=round(f[1], 3), warum=aw.warum, originalton=pl.mit_ton(au, clips[f[0]].info["ton"], z.get("effekt")))
                c = f[0]
        aw.belegt.append((c, z["ab_s"], z["ab_s"] + d))
    if alt.get("groesse") == neu.get("groesse"):
        gemessen = A + gemessen
    pl._zuschnitt(neu, clips, N, {"groesse": neu.get("groesse"), "fps": fps, "plaetze": gemessen})
    return neu


def erlaubt(uebergang, s, fps):
    """Zu kurze Szenen bekommen einen harten Schnitt."""
    return uebergang if uebergang == "schnitt" or s["bis"] - s["von"] > max(.6, 2.2 * UEBERGANG[uebergang][1]) * fps else "schnitt"


def vertausche(plan, a, b, clips):
    """Zwei Szenen wechseln den Platz. Die Längen gibt weiter die Musik vor."""
    idx, x, y = {c.name: c for c in clips}, plan["plaetze"][a - 1], plan["plaetze"][b - 1]
    neu = []
    for ziel, quelle in ((x, y), (y, x)):
        ab = _start(idx[quelle["quelle"]], quelle["ab_s"], _bedarf(quelle, ziel["bis"] - ziel["von"], plan["fps"]))
        if ab is None:
            raise MonkFehler(f"Szene {a} und {b} kann ich nicht tauschen: Eine Aufnahme ist zu kurz für den anderen Platz.")
        neu.append({k: quelle.get(k) for k in ("quelle", "suche", "effekt", "originalton", "filter", "fest", "grund", "warum", "name", "dazu", "hinten", "teil")} | {"ab_s": ab})
    x.update(neu[0]), y.update(neu[1])
    pl._zuschnitt(plan, clips, [x, y])


# --- In Worten --------------------------------------------------------------------
def ohne_kurve(x):
    """Ein zweites Bild ist dasselbe, auch wenn nur seine Farbe angepasst wurde"""
    if isinstance(x, dict):
        return {k: ohne_kurve(v) for k, v in x.items() if k not in ("kurve", "ausschnitt")}
    return [ohne_kurve(v) for v in x] if isinstance(x, list) else x or None


def _gleich(a, b):
    return a["quelle"] == b["quelle"] and abs(a["ab_s"] - b["ab_s"]) < .02


def _musik(plan):
    m = plan["musik"]
    return [s["datei"] for s in m["folge"]] if m.get("folge") else [m["datei"]] if m.get("datei") else []


def _aufzaehlung(x):
    return ", ".join(x)


def _auftrag_aenderungen(alt, neu):
    a, b, t = alt["auftrag"], neu["auftrag"], []
    la, lb = alt["bilder"] / alt["fps"], neu["bilder"] / neu["fps"]
    if abs(la - lb) >= .5 and not neu.get("umbau"):
        t.append(f"{zeit(lb)} statt {zeit(la)}")
    if alt["format"] != neu["format"]:
        t.append(FORMAT[neu["format"]])
    if _musik(alt) != _musik(neu):
        t.append("Musik " + " und ".join(map(_name, _musik(neu))) if _musik(neu) else "ohne Musik")
    ta, tb = (any(s.get("originalton") for s in x["plaetze"]) for x in (alt, neu))      # was zu hören ist, nicht was gewünscht war
    if ta != tb and bool(a.get("originalton")) != bool(b.get("originalton")):
        t.append("mit Originalton" if tb else "ohne Originalton")
    for k, an, aus in (("ton_rein", "Rauschen im Ton gemindert", "Ton wieder unbearbeitet"), ("stabil", "Wackeln beruhigt", "Wackeln nicht mehr beruhigt")):
        if bool(a.get(k)) != bool(b.get(k)):
            t.append(an if b.get(k) else aus)
    if (a.get("aufloesung") or 1080) != (b.get("aufloesung") or 1080):
        t.append("4K" if b["aufloesung"] == 2160 else "Full HD")
    if alt["fps"] != neu["fps"]:
        t.append(f"{neu['fps']} Bilder je Sekunde")
    if (a.get("ausgabe") or "standard") != (b.get("ausgabe") or "standard"):
        from .auftrag import AUSGABE
        t.append("fertiges Video: " + AUSGABE[b.get("ausgabe") or "standard"])
    for k, n in (("musik_db", "Musik"), ("originalton_db", "Stimme" if b.get("sprecher") else "Originalton")):
        x = b.get(k, 0) - a.get(k, 0)
        if x:
            t.append(f"{n} {'lauter' if x > 0 else 'leiser'}")
    for k, n in (("stimme_sanft", "sanfter"), ("stimme_klar", "klarer")):
        if b.get(k) and not a.get(k):
            t.append(f"Stimme {n}")
    if (a.get("teilpegel") or {}) != (b.get("teilpegel") or {}):
        from .auftrag import ton_text
        t += ton_text({"teilpegel": {k: v for k, v in b["teilpegel"].items() if v != (a.get("teilpegel") or {}).get(k)}}) or ["Lautstärke wieder überall gleich"]
    if (a.get("nur") or []) != (b.get("nur") or []) or (a.get("ohne") or []) != (b.get("ohne") or []):
        from .bibliothek import satz
        t.append(f"Auswahl: {satz(b.get('nur') or [], b.get('ohne') or [])}" if b.get("nur") or b.get("ohne") else "wieder alles Material")
    if (a.get("gruen") or None) != (b.get("gruen") or None):
        t.append(f"statt der grünen Wand: {b['gruen']}" if b.get("gruen") else "grüne Wand bleibt")
    if (a.get("blau") or None) != (b.get("blau") or None):
        t.append(f"statt der blauen Wand: {b['blau']}" if b.get("blau") else "blaue Wand bleibt")
    if (a.get("bogen") or None) != (b.get("bogen") or None):
        t.append(BOGEN.get(b.get("bogen"), "ohne Spannungsbogen"))
    if bool(a.get("verbessern")) != bool(b.get("verbessern")):
        t.append("Aufnahmen verbessert" if b.get("verbessern") else "Aufnahmen unverändert")
    if (a.get("vorbild") or None) != (b.get("vorbild") or None):
        t.append(f"Farben wie {b['vorbild']['name']}" if b.get("vorbild") else "Farben ohne Vorbild")
    if (a.get("geraeusche") or None) != (b.get("geraeusche") or None):
        t.append(f"Geräusche auf {GERAEUSCH_WO.get(b['geraeusche'][1], 'den Schnitten')}" if b.get("geraeusche") else "ohne Geräusche auf den Schnitten")
    elif x := (b.get("geraeusche_db") or 0) - (a.get("geraeusche_db") or 0):
        t.append(f"Geräusche {'lauter' if x > 0 else 'leiser'}")
    if (a.get("untertitel_art") or None) != (b.get("untertitel_art") or None) and b.get("untertitel"):
        t.append("Untertitel Wort für Wort" if b.get("untertitel_art") else "Untertitel wieder einfach")
    if bool(alt["musik"].get("passend")) != bool(neu["musik"].get("passend")):
        t.append("Song endet mit seinem echten Schluss" if neu["musik"].get("passend") else "Song wird ausgeblendet")
    if any((a.get(k) or []) != (b.get(k) or []) for k in ("kamera_nur", "kamera_ohne")):
        t.append(kamera.satz(b.get("kamera_nur") or [], b.get("kamera_ohne") or []) or "wieder jede Kamerabewegung")
    t += [f"ohne „{x}“" for x in b.get("meiden") or [] if x not in (a.get("meiden") or [])]
    if bool(a.get("fotos")) != bool(b.get("fotos")):
        t.append("mit Fotos" if b.get("fotos") else "ohne Fotos")
    if (a.get("sprecher") or None) != (b.get("sprecher") or None):
        t.append("mit Sprecher" if b.get("sprecher") else "ohne Sprecher")
    if bool(a.get("untertitel")) != bool(b.get("untertitel")):
        t.append("mit Untertiteln" if b.get("untertitel") else "ohne Untertitel")
    elif (a.get("wortlaut") or []) != (b.get("wortlaut") or []):
        t.append("Untertitel berichtigt")
    t += kapitel.aenderungen(alt, neu)
    for k, n in (("titel", "Titel"), ("abspann", "Abspann")):
        if (a.get(k) or None) != (b.get(k) or None):
            t.append(f"{n} „{b[k]}“" if b.get(k) else f"{n} weg")
    if (a.get("logo"), a.get("logo_ecke")) != (b.get("logo"), b.get("logo_ecke")) and (a.get("logo") or b.get("logo")):
        t.append(f"Logo {b['logo_ecke']}" if b.get("logo") else "ohne Logo")
    if (a.get("schrift") or None) != (b.get("schrift") or None):
        t.append("eigene Schrift" if b.get("schrift") else "übliche Schrift")
    if (x := (b.get("titel_groesse") or 1) - (a.get("titel_groesse") or 1)):
        t.append(f"Schrift {'größer' if x > 0 else 'kleiner'}")
    if (a.get("titel_lage") or "oben") != (lage := b.get("titel_lage") or "oben"):
        t.append("Titel " + ("in der Mitte" if lage == "mitte" else lage))
    if a.get("stil") != b.get("stil"):
        t.append(f"Stil {stilname(b['stil'])}" if b.get("stil") else f"Stil {stilname(a['stil'])} weg")
    if a.get("stil") == b.get("stil") or not b.get("stil"):
        fa, fb = dict(map(tuple, a.get("filter") or [])), dict(map(tuple, b.get("filter") or []))
        eigen = {x for x, _ in STIL[a["stil"]][2].get("filter", [])} if a.get("stil") and not b.get("stil") else set()
        t += [farbe(n) if n not in fa else f"{farbe(n)} {'verstärkt' if v > fa[n] else 'abgeschwächt'}" for n, v in fb.items() if fa.get(n) != v]
        t += [f"nicht mehr {farbe(n)}" if n in ("belichtung", "dunkler", "warm", "kuehl", "schwarzweiss", "schaerfe") else f"{farbe(n)} weg" for n in fa if n not in fb and n not in eigen]
    if a.get("farbangleich") != b.get("farbangleich") and b.get("farbangleich"):
        t.append("Farben angeglichen")
    for k, n in (("tempo", "insgesamt"), ("tempo_anfang", "am Anfang"), ("tempo_ende", "am Ende")):
        x, y = a.get(k, 1), b.get(k, 1)
        if abs(x - y) > .01:
            t.append(f"{n} {'schneller' if y > x else 'ruhiger'} geschnitten")
    if a.get("uebergang", "schnitt") != b.get("uebergang", "schnitt"):
        t.append(BLENDE.get(b["uebergang"], b["uebergang"]))
    return t


def komma(s):
    """2.0 -> '2', 1.64 -> '1,6'"""
    return f"{s:.1f}".removesuffix(".0").replace(".", ",")


def _effektwort(e):
    return EFFEKT[e] if e == "rueckwaerts" else f"in {EFFEKT[e]}" if e in ("zeitlupe", "zeitraffer") else "mit angehaltenem Bild" if e == "haltebild" else f"mit {EFFEKT[e]}" if e else "ohne Effekt"


def satz(alt, neu):
    """Ein Satz: was neu ist und was gleich blieb. Alles ausgezählt, nichts behauptet."""
    A, B = alt["plaetze"], neu["plaetze"]
    t, kopf = _auftrag_aenderungen(alt, neu), f"Fassung {neu['version']}: "
    if neu.get("umbau"):        # Szenen entfernt oder in der Länge geändert, siehe laenge.py
        t, offen, neue, paar = t + neu["umbau"], list(A), [], {}
        lang = lambda s, plan: (s["bis"] - s["von"]) / plan["fps"]
        for nah in (True, False):       # erst die unveränderten Stellen, dann die, die sich mit der alten überlappen
            for i, z in enumerate(B):
                if i not in paar and (
                    x := next(
                        (
                            o
                            for o in offen
                            if o["quelle"] == z["quelle"]
                            and (abs(o["ab_s"] - z["ab_s"]) < 0.02 if nah else z["ab_s"] - lang(o, alt) < o["ab_s"] < z["ab_s"] + lang(z, neu))
                        ),
                        None,
                    )
                ):
                    paar[i] = x
                    offen.remove(x)
        for i, z in enumerate(B):
            x = paar.get(i)
            if x is None:
                neue.append(z["nr"])
                continue
            t += [f"{nenne([z['nr']])} {_effektwort(z.get('effekt'))}"] if x.get("effekt") != z.get("effekt") else []
            fa, fb = dict(map(tuple, x.get("filter") or [])), dict(map(tuple, z.get("filter") or []))
            t += [f"{nenne([z['nr']])} {farbe(f)}" for f in fb if fa.get(f) != fb[f]] + [f"{nenne([z['nr']])} ohne {farbe(f)}" for f in set(fa) - set(fb)]
        vorher, jetzt = alt["bilder"] / alt["fps"], neu["bilder"] / neu["fps"]
        neue = [] if neu["auftrag"].get("bauart") == "rede" else neue           # dort ist es ein zurückgeholter Satz, das steht schon da
        return (kopf + _aufzaehlung(t) + (f", {nenne(neue)} mit neuem Bild" if neue else "") + "."
                + (f" Das Video ist jetzt {komma(jetzt)} statt {komma(vorher)} Sekunden lang." if abs(jetzt - vorher) >= .05 else ""))
    if gleich_geschnitten(alt, neu):
        n, blende = len(B), alt["auftrag"].get("uebergang", "schnitt") != neu["auftrag"].get("uebergang", "schnitt")
        anders = [i for i in range(n) if not _gleich(A[i], B[i])]
        beruehrt, paare = set(anders), []
        for i in list(anders):
            j = next(
                (
                    j
                    for j in anders
                    if j > i
                    and B[i]["quelle"] == A[j]["quelle"]
                    and B[j]["quelle"] == A[i]["quelle"]
                    and abs(B[i]["ab_s"] - A[j]["ab_s"]) < 3
                    and abs(B[j]["ab_s"] - A[i]["ab_s"]) < 3
                ),
                None,
            )
            if j is not None and not any(i in x or j in x for x in paare) and B[i].get("suche") == A[j].get("suche"):
                paare.append((i, j))
        t += [f"Szene {i + 1} und {j + 1} getauscht" for i, j in paare]
        einzeln = [i + 1 for i in anders if not any(i in x for x in paare)]
        if einzeln:
            t.append(f"{nenne(einzeln)} ausgetauscht" if len(einzeln) < 8 else f"{len(einzeln)} Szenen ausgetauscht")
        gruppen = {}
        for i in range(n):
            if any(i in x for x in paare):
                continue
            ea, eb = A[i].get("effekt"), B[i].get("effekt")
            if ea != eb:
                gruppen.setdefault(_effektwort(eb), []).append(i + 1)
            if (A[i].get("stabil") or False) != (B[i].get("stabil") or False) and bool(alt["auftrag"].get("stabil")) == bool(neu["auftrag"].get("stabil")):
                gruppen.setdefault("beruhigt" if B[i].get("stabil") else "nicht mehr beruhigt", []).append(i + 1)
            for feld, an, aus in (
                    ("name", "mit Namen", "ohne Namen"), ("dazu", "mit mehreren Bildern zugleich", "wieder mit einem Bild"), ("hinten", "mit neuem Hintergrund", "wieder mit eigenem Hintergrund")):
                if ohne_kurve(A[i].get(feld)) != ohne_kurve(B[i].get(feld)):
                    gruppen.setdefault(an if B[i].get(feld) else aus, []).append(i + 1)
            fa, fb = dict(map(tuple, A[i].get("filter") or [])), dict(map(tuple, B[i].get("filter") or []))
            for f in fb:
                if fa.get(f) != fb[f]:
                    gruppen.setdefault(farbe(f), []).append(i + 1)
            for f in set(fa) - set(fb):
                gruppen.setdefault(f"ohne {farbe(f)}", []).append(i + 1)
            if not blende and A[i]["uebergang"] != B[i]["uebergang"]:
                gruppen.setdefault("mit " + ("hartem Schnitt" if B[i]["uebergang"] == "schnitt" else BLENDE.get(B[i]["uebergang"], B[i]["uebergang"])), []).append(i + 1)
        for was, nrs in gruppen.items():
            t.append(f"{nenne(nrs)} {was}" if len(nrs) < 8 else f"{len(nrs)} Szenen {was}")
            beruehrt |= {x - 1 for x in nrs}
        if not t:
            return kopf + "Es hat sich nichts geändert."
        rest = n - len(beruehrt)
        ende = f"Alle {n} Szenen sind gleich geblieben." if not beruehrt and n > 1 else "Die Szene ist gleich geblieben." if not beruehrt else ""
        if ende:
            return kopf + _aufzaehlung(t) + ". " + ende
        return kopf + _aufzaehlung(t) + (f", die anderen {rest} sind gleich." if rest > 1 else ", die andere ist gleich." if rest else ". Sonst ist keine Szene gleich geblieben." if n > 1 else ".")
    offen, treffer = list(A), 0
    for s in B:
        x = next((o for o in offen if o["quelle"] == s["quelle"] and abs(o["ab_s"] - s["ab_s"]) < 3), None)
        if x is not None:
            offen.remove(x)
            treffer += 1
    anzahl = f"{len(B)} statt {len(A)} Szenen" if len(A) != len(B) else f"weiter {len(B)} Szenen, aber andere Schnittpunkte"
    neue = len(B) - treffer
    rest = "alle Bilder kennst du schon" if not neue else f"davon {treffer} wie vorher und {neue} neu" if treffer else "alle neu ausgesucht"
    return kopf + _aufzaehlung(t + [anzahl]) + f", {rest}."


def entschieden(gesagt, plan, songs=1):
    """Was monk selbst festgelegt hat, weil es niemand gesagt hat."""
    a, fest, t = plan["auftrag"], set(gesagt.get("fest") or []), []
    if not gesagt.get("dauer_s"):
        t.append(f"Länge {zeit(plan['bilder'] / plan['fps'])}")
    elif abs(plan["bilder"] / plan["fps"] - gesagt["dauer_s"]) >= .5:
        t.append(f"nur {zeit(plan['bilder'] / plan['fps'])} statt {zeit(gesagt['dauer_s'])}, weil die Musik nicht länger ist")
    if not gesagt.get("format"):
        t.append(FORMAT[plan["format"]])
    if songs > 1 and not gesagt.get("musik") and plan["musik"].get("datei") and "musik" not in fest:
        t.append("Song " + " und ".join(map(_name, _musik(plan))))
    if a["tempo"] != gesagt.get("tempo", 1.0):
        t.append("ruhige Schnitte" if a["tempo"] < 1 else "schnelle Schnitte")
    if a.get("tempo_anfang", 1) != gesagt.get("tempo_anfang", 1):
        t.append("ruhiger Einstieg" if a["tempo_anfang"] < 1 else "schneller Einstieg")
    if a["uebergang"] != gesagt.get("uebergang", "schnitt"):
        t.append(BLENDE.get(a["uebergang"], a["uebergang"]))
    if a.get("bogen") and a["bogen"] != gesagt.get("bogen"):
        t.append(BOGEN[a["bogen"]])
    dazu = [farbe(f[0]) for f in a.get("filter") or [] if f[0] not in {x[0] for x in gesagt.get("filter") or []}]
    t += dazu
    if any(s.get("originalton") for s in plan["plaetze"]) and not gesagt.get("originalton"):
        t.append("Originalton")
    frei = sum(not s.get("suche") for s in plan["plaetze"])
    if frei:
        n = len(plan["plaetze"])
        t.append("alle Szenen" if frei == n else f"{frei} von {n} Szenen")
    return t


def offen_geblieben(plan, sicher=lambda s: True):
    """Wünsche, die im Video nicht oder nicht sicher vorkommen"""
    drin = {s.get("suche") for s in plan["plaetze"]}
    t = [f"„{s['suche']}“ hat keinen Platz gefunden" for s in plan["auftrag"]["szenen"] if s["wo"] != "ueberall" and s["suche"] not in drin]
    t += [f"„{s['suche']}“ ist nicht sicher im Material" for s in plan["auftrag"]["szenen"] if (s["suche"] in drin or s["wo"] == "ueberall") and not sicher(s["suche"])]
    for i, k in enumerate(plan["auftrag"].get("kapitel") or [], 1):
        t += [f"„{s['suche']}“ für Kapitel {i} ist nicht sicher im Material" for s in k["szenen"] if s["suche"] not in drin]
    return t + [absage(x) or f"„{x}“ kann ich so nicht umsetzen" for x in plan["auftrag"].get("unklar") or []]
