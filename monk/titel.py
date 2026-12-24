"""Titel und Abspann: mit Pillow gesetzt und über das Bild gelegt, damit Umbruch und Breite genau stimmen."""
import re
import unicodedata

from PIL import Image, ImageDraw, ImageFilter

from . import gestaltung as g

VOKALE = "aeiouyäöü"
UNTRENNBAR = ("sch", "ch", "ck", "ph", "th")


def _fehlt(f, z):
    leer = f.getmask("\U000ffffd")
    m = f.getmask(z)
    return m.size == leer.size and bytes(m) == bytes(leer)


def waehle_schrift(text):
    """(Datei oder None, Text ohne nicht darstellbare Zeichen). Nimmt die erste Schrift, die alles kann."""
    text = "".join(z for z in re.sub(r"\s+", " ", text).strip() if unicodedata.category(z) not in ("Cc", "Cf", "Mn"))
    alle = g.schriften() or [None]
    for datei in alle:
        f = g.schrift(40, datei)
        if not any(_fehlt(f, z) for z in set(text) - {" "}):
            return datei, text
    f = g.schrift(40, alle[0])
    return alle[0], re.sub(r" +", " ", "".join(z for z in text if z == " " or not _fehlt(f, z))).strip()


def _trennstellen(wort):
    """Grobe deutsche Silbentrennung: V-KV und VK-KV, ch/sch/ck/ph/th bleiben zusammen."""
    w, aus = wort.lower(), []
    for i in range(2, len(w) - 2):
        if w[i - 1] == "-":
            aus.append(i)
            continue
        if not w[i - 1].isalpha() or not w[i].isalpha() or any(0 < i - a < len(t) for t in UNTRENNBAR for a in range(max(0, i - 2), i) if w.startswith(t, a)):
            continue
        folge = next((t for t in UNTRENNBAR if w.startswith(t, i)), w[i])
        vor, nach = w[i - 1], w[i + len(folge):i + len(folge) + 1]
        if folge[0] not in VOKALE and nach and nach in VOKALE and (vor in VOKALE or w[i - 2] in VOKALE):
            aus.append(i)
    return aus


def _breite(f, text, sperrung):
    return f.getlength(text) + sperrung * max(0, len(text) - 1)


def _fuelle(worte, f, sperrung, breite, trenne):
    """Zeilen der Reihe nach füllen. None, wenn ein Wort nicht passt und nicht getrennt werden darf."""
    zeilen, z = [], ""
    for wort in worte:
        while True:
            neu = f"{z} {wort}".strip()
            if _breite(f, neu, sperrung) <= breite:
                z = neu
                break
            if _breite(f, wort, sperrung) <= breite:
                zeilen.append(z)
                z = wort
                break
            if not trenne:
                return None
            vorn = f"{z} " if z else ""
            passt = [i for i in _trennstellen(wort) if _breite(f, vorn + wort[:i].rstrip("-") + "-", sperrung) <= breite]
            if passt:
                i = passt[-1]
            elif z:
                zeilen.append(z)
                z = ""
                continue
            else:       # keine Silbengrenze passt: hart trennen
                i = max(1, next((i for i in range(len(wort), 0, -1) if _breite(f, wort[:i] + "-", sperrung) <= breite), 1))
            zeilen.append(vorn + wort[:i].rstrip("-") + "-")
            z, wort = "", wort[i:]
    return zeilen + [z] if z else zeilen


def _ausgewogen(worte, f, sperrung, breite, trenne):
    """So wenige Zeilen wie möglich, und diese möglichst gleich lang."""
    z = _fuelle(worte, f, sperrung, breite, trenne)
    if z is None or len(z) < 2:
        return z
    unten, oben, getrennt = 0, breite, sum(x.endswith("-") for x in z)
    while oben - unten > 4:
        m = (unten + oben) / 2
        neu = _fuelle(worte, f, sperrung, m, trenne)
        if neu is not None and len(neu) <= len(z) and sum(x.endswith("-") for x in neu) <= getrennt:
            oben, z = m, neu
        else:
            unten = m
    return z


def setze(text, form, rolle, b, h):
    """Umbruch und Größe in Bezugsmaßen (kurze Seite 1080). Liefert (Zeilen, Schriftgröße, Datei, breite, höhe des Bezugsbilds)."""
    k = 1080 / min(b, h)
    bb, hh = round(b * k), round(h * k)
    art = g.FORMEN[form]
    datei, text = waehle_schrift(text.upper() if art["gross"] else text)
    stufe = 3 if len(text) <= g.KURZ else 2 if len(text) <= g.MITTEL else 1
    stufe = max(1, min(4, stufe + art["stufe"] - (rolle == "abspann")))
    frei = g.FREI_HOCH if hh > bb * 1.1 else g.FREI_SONST
    platz = bb * (1 - frei[2] - frei[3])
    start, klein = round(g.STUFEN[stufe] * 1080), round(g.STUFEN[0] * 1080)
    worte = re.sub(r" (?=[–—&|-](?: |$))", "\u00a0", text).split(" ")      # Gedankenstrich beginnt keine Zeile
    groessen = list(range(start, klein, -3)) + [klein]
    versuche = [(gr, False) for gr in groessen] + [(gr, True) for gr in groessen] + [(gr, True) for gr in range(klein - 3, 8, -3)]
    for gr, trenne in versuche:
        f = g.schrift(gr, datei)
        sperrung = art["sperrung"] * gr
        breite = platz - 2 * gr * (g.RANDBREITE + g.SCHATTEN)
        zeilen = _ausgewogen(worte, f, sperrung, breite, trenne)
        if zeilen is not None and len(zeilen) <= g.ZEILEN:
            break
    return zeilen, gr, datei, bb, hh


def male(zeilen, groesse, datei, form):
    """Textblock als durchsichtiges Bild. Liefert (Bild, Rand um den Text)."""
    art = g.FORMEN[form]
    f, sperrung = g.schrift(groesse, datei), art["sperrung"] * groesse
    rand, versatz = max(1, round(g.RANDBREITE * groesse)), max(1, round(g.SCHATTEN * groesse))
    pad = rand + 3 * versatz
    zh = round(g.ZEILENHOEHE * groesse)
    auf, ab = f.getmetrics()
    b = round(max(_breite(f, z, sperrung) for z in zeilen)) + 2 * pad
    groesse_bild = (b, auf + ab + zh * (len(zeilen) - 1) + 2 * pad)

    def maske(dicke):
        m = Image.new("L", groesse_bild)
        d = ImageDraw.Draw(m)
        for i, z in enumerate(zeilen):
            x, y = (b - _breite(f, z, sperrung)) / 2, pad + auf + i * zh
            for teil in (z if sperrung else [z]):
                d.text((x, y), teil, font=f, fill=255, anchor="ls", stroke_width=dicke, stroke_fill=255)
                x += f.getlength(teil) + sperrung
        return m

    rund = maske(rand)
    schatten = Image.new("L", groesse_bild)
    schatten.paste(rund.point(lambda v: v * 150 // 255), (versatz, versatz))
    bild = Image.new("RGBA", groesse_bild)
    for farbe, m in (((0, 0, 0), schatten.filter(ImageFilter.GaussianBlur(versatz))),
                     ((0, 0, 0), rund.point(lambda v: v * g.RANDDECKUNG // 255)), (art["farbe"], maske(0))):
        lage = Image.new("RGBA", groesse_bild, farbe + (0,))
        lage.putalpha(m)
        bild.alpha_composite(lage)
    return bild, pad


def standzeit(text):
    return min(g.STAND_MAX, max(g.STAND_MIN, 1 + len(text) / g.LESEN_JE_S))


def form_von_plan(plan):
    return g.FORM_JE_STIL.get(plan["auftrag"].get("stil"), "klar")


def schilder(plan, b, h):
    """[(rolle, Bild, x, y, von, bis, einblenden)] für Titel und Abspann."""
    au = plan["auftrag"]
    d = plan["bilder"] / plan["fps"]
    form = form_von_plan(plan)
    texte = [(r, " ".join(au[r].split())) for r in ("titel", "abspann") if au.get(r) and au[r].strip()]
    if not texte:
        return []
    hoch = h > b * 1.1
    ein = 0 if hoch else .3
    dauer = {r: standzeit(t) for r, t in texte}
    platz = d - ein - .1
    if sum(dauer.values()) > platz:       # sehr kurzes Video: beide nacheinander, anteilig
        faktor = platz / sum(dauer.values())
        dauer = {r: x * faktor for r, x in dauer.items()}
    aus = []
    for rolle, text in texte:
        zeilen, gr, datei, bb, hh = setze(text, form, rolle, b, h)
        if not zeilen:
            plan.setdefault("hinweise", []).append(f"{rolle.title()} enthält nur Zeichen, die keine Schrift hier darstellen kann.")
            continue
        if gr < round(g.STUFEN[0] * 1080) or any(z.endswith("-") for z in zeilen):
            plan.setdefault("hinweise", []).append(f"Der {rolle.title()} ist lang, kürzer wäre besser lesbar.")
        k = b / bb
        bild, pad = male(zeilen, max(1, round(gr * k)), datei, form)
        frei = g.FREI_HOCH if hoch else g.FREI_SONST
        oben, unten = h * frei[0], h * (1 - frei[1])
        balken, (gb, gh) = au.get("balken"), plan["groesse"]
        if balken and gb > gh and gb / gh < balken - .05:
            rest = h * (1 - gb / gh / balken) / 2
            oben, unten = max(oben, rest + .02 * h), min(unten, h - rest - .02 * h)
        text_h = bild.height - 2 * pad
        mitte = oben + (unten - oben) / (6 if rolle == "titel" else 2)
        y = max(oben, min(mitte - text_h / 2, unten - text_h))
        x = b * frei[2] + (b * (1 - frei[2] - frei[3]) - bild.width) / 2
        von = ein if rolle == "titel" else d - .1 - dauer[rolle]
        aus.append((rolle, bild, round(x), round(y - pad), von, von + dauer[rolle], g.BLENDE_EIN_HOCH if hoch and von == 0 else g.BLENDE_EIN))
    return aus


def filter(plan, arbeit, b, h):
    """Filterkette, die die Schilder auf das laufende Bild legt, oder ""."""
    fps, teile = plan["fps"], []
    for i, (rolle, bild, x, y, von, bis, ein) in enumerate(schilder(plan, b, h)):
        bild.save(arbeit / f"{rolle}.png")
        aus = min(g.BLENDE_AUS, (bis - von) / 2)
        teile.append(f"null[m{i}];movie={rolle}.png,format=rgba,loop=loop={int(bis * fps) + 1}:size=1,setpts=N/({fps}*TB),"
                     f"fade=t=in:st={von:.3f}:d={min(ein, (bis - von) / 2):.3f}:alpha=1,fade=t=out:st={bis - aus:.3f}:d={aus:.3f}:alpha=1[s{i}];"
                     f"[m{i}][s{i}]overlay={x}:{y}:eof_action=pass:enable='between(t,{von:.3f},{bis:.3f})',format=yuv420p")
    return ",".join(teile)
