"""Was monk über das Material weiß: wann, wo, womit gefilmt, Farben, Licht, Bewegung, ähnliche Aufnahmen. Und die Suche darin.

Alles bleibt auf dem Rechner. Koordinaten verlassen dieses Modul nur als Ortsname.
"""
import datetime as dt
import functools
import hashlib
import json
import lzma
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

from . import MonkFehler, begleit, ff

from . import eckdaten
from .projekt import dateisperre, einstellungsdatei, fest, ist_video, schreibe_json

FARBEN = ("rot", "orange", "gelb", "grün", "blau", "lila", "braun", "schwarz", "weiß", "grau")
TAGE = ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")
MONATE = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember")
ZEITEN = {"morgens": (5, 11), "mittags": (11, 17), "abends": (17, 22), "nachts": (22, 5)}
JAHRESZEIT = {"frühling": (3, 4, 5), "sommer": (6, 7, 8), "herbst": (9, 10, 11), "winter": (12, 1, 2)}
LAENDER = dict(
    DE="Deutschland",
    AT="Österreich",
    CH="Schweiz",
    IT="Italien",
    FR="Frankreich",
    ES="Spanien",
    PT="Portugal",
    NL="Niederlande",
    BE="Belgien",
    LU="Luxemburg",
    GB="Großbritannien",
    IE="Irland",
    DK="Dänemark",
    SE="Schweden",
    NO="Norwegen",
    FI="Finnland",
    IS="Island",
    PL="Polen",
    CZ="Tschechien",
    SK="Slowakei",
    HU="Ungarn",
    SI="Slowenien",
    HR="Kroatien",
    RS="Serbien",
    BA="Bosnien",
    ME="Montenegro",
    AL="Albanien",
    GR="Griechenland",
    TR="Türkei",
    BG="Bulgarien",
    RO="Rumänien",
    UA="Ukraine",
    RU="Russland",
    MT="Malta",
    CY="Zypern",
    LI="Liechtenstein",
    US="USA",
    CA="Kanada",
    MX="Mexiko",
    BR="Brasilien",
    AR="Argentinien",
    EG="Ägypten",
    MA="Marokko",
    TN="Tunesien",
    ZA="Südafrika",
    IN="Indien",
    TH="Thailand",
    VN="Vietnam",
    JP="Japan",
    CN="China",
    ID="Indonesien",
    AU="Australien",
    NZ="Neuseeland",
    AE="Emirate",
    IL="Israel",
    CU="Kuba",
    KR="Südkorea",
)
TAKE, AEHNLICH = .96, .86       # Vektorähnlichkeit, gemessen: dieselbe Szene noch einmal gefilmt ab 0,97, verschiedene Szenen am selben Ort bis 0,94


# --- Aufnahmezeit, Ort, Kamera ----------------------------------------------------
def _jetzt():
    return dt.datetime.now()


def _echt(z):
    """Kameras mit leerer Uhr schreiben 1904, 1970 oder irgendetwas in der Zukunft."""
    return z if z and 1990 <= z.year and z.replace(tzinfo=None) <= _jetzt() + dt.timedelta(days=2) else None


def _iso(text):
    m = re.match(r"\s*(\d{4})[-:/](\d\d)[-:/](\d\d)[T ](\d\d):(\d\d):(\d\d)(?:[.,]\d+)?\s*(Z|[+-]\d\d:?\d\d)?", str(text or ""))
    if not m:
        return None
    zone = None if not m[7] else dt.timezone.utc if m[7] == "Z" else dt.timezone((1 if m[7][0] == "+" else -1) * dt.timedelta(hours=int(m[7][1:3]), minutes=int(m[7][-2:])))
    try:
        return _echt(dt.datetime(*map(int, m.groups()[:6]), tzinfo=zone))
    except ValueError:
        return None


def _aus_name(name):
    """(Zeit, genau, Weltzeit?) aus Namen wie VID_20261224_153000, PXL_..., 2026-12-24 15.30.00 oder IMG-20261224-WA0003"""
    m = re.search(r"(?<!\d)((?:19|20)\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?([0-2]\d|3[01])(?:[-_ T.]*(?:at |um )?([01]\d|2[0-3])[-_.:h]?([0-5]\d)[-_.:m]?([0-5]\d)(?:\d{3})?(?!\d)|(?!\d))", name)
    if not m:
        return None, "", False
    try:
        z = _echt(dt.datetime(int(m[1]), int(m[2]), int(m[3]), *(int(x) for x in (m[4] or 12, m[5] or 0, m[6] or 0))))
    except ValueError:
        return None, "", False
    return z, "sekunde" if m[4] else "tag", name.upper().startswith("PXL_")


def _koordinate(text):
    """ISO 6709: +48.7758+009.1829/ oder in Grad und Minuten"""
    m = re.match(r"\s*([+-])(\d+)(\.\d+)?([+-])(\d+)(\.\d+)?", str(text or ""))
    if not m:
        return None

    def grad(vz, ganz, rest, n):
        x = float(ganz[:n] or 0) if len(ganz) > n else float(ganz + (rest or ""))
        if len(ganz) == n + 2:
            x += float(ganz[n:] + (rest or "")) / 60
        elif len(ganz) == n + 4:
            x += float(ganz[n:n + 2]) / 60 + float(ganz[n + 2:] + (rest or "")) / 3600
        return -x if vz == "-" else x
    b, l = grad(m[1], m[2], m[3], 2), grad(m[4], m[5], m[6], 3)
    return (b, l) if abs(b) <= 90 and abs(l) <= 180 and (abs(b) > .01 or abs(l) > .01) else None


def aufnahme(pfad, tags):
    """Wann, wo und womit. Die Zeit ist immer die Uhrzeit am Ort der Aufnahme, soweit die Datei sie hergibt."""
    pfad, t = Path(pfad), tags or {}
    vom_namen, genau, welt = _aus_name(pfad.stem)
    apple, utc, quelle, sicher = _iso(t.get("com.apple.quicktime.creationdate")), _iso(t.get("creation_time")), "Metadaten", True
    gopro = "gopro" in " ".join(t.get(k, "") for k in ("handler_name", "make", "com.apple.quicktime.make")).lower() or re.match(r"G[HXOL](?:PR)?\d{4,6}$", pfad.stem, re.I)
    if gopro and utc:
        utc = utc.replace(tzinfo=None)      # GoPro schreibt die Uhrzeit der Kamera und behauptet, es sei Weltzeit
    foto = _iso(t.get("foto_zeit"))
    zeit = foto or apple or begleit.ortszeit(t) or utc
    wo = next((k for x in ("com.apple.quicktime.location.iso6709", "location", "location-eng", "foto_ort") if (k := _koordinate(t.get(x)))), None)
    dort = begleit.zone(wo, ort((round(wo[0], 1), round(wo[1], 1)))[1]) if wo and (zeit is None or zeit.tzinfo in (None, dt.timezone.utc)) else None
    if vom_namen and genau == "sekunde" and not welt and zeit is utc and utc is not None and not gopro and abs(vom_namen - utc.replace(tzinfo=None)) < dt.timedelta(hours=26):
        zeit = vom_namen                    # Handys schreiben die Ortszeit in den Namen und nur die Weltzeit in die Datei
    elif not zeit and vom_namen:
        zeit, quelle, sicher = (
            vom_namen.replace(tzinfo=dt.timezone.utc) if welt else vom_namen,
            "Dateiname",
            genau == "sekunde" and "whatsapp" not in pfad.stem.lower(),
        )  # dort steht, wann es ankam
    elif not zeit:
        zeit, quelle, sicher = dt.datetime.fromtimestamp(pfad.stat().st_mtime), "Dateidatum", False
    if quelle != "Dateiname":
        genau = "sekunde"
    if zeit.tzinfo is dt.timezone.utc:
        zeit = zeit.astimezone(dort)        # nur Weltzeit bekannt: Zeitzone am Ort der Aufnahme, sonst die dieses Rechners
    elif zeit.tzinfo is None and dort and quelle == "Metadaten":
        zeit = zeit.replace(tzinfo=dort)
    marke = next((t[k] for k in ("com.apple.quicktime.make", "com.android.manufacturer", "make") if t.get(k)), "GoPro" if gopro else "")
    modell = next((t[k] for k in ("com.apple.quicktime.model", "com.android.model", "model") if t.get(k)), "")
    return {"zeit": zeit.replace(tzinfo=None, microsecond=0), "unix": zeit.timestamp(), "genau": genau, "zeit_quelle": quelle, "zeit_sicher": sicher,
            "wo": wo,
            "kamera": (modell if modell.lower().startswith(marke.lower()) else f"{marke} {modell}").strip() or None}


@functools.lru_cache(maxsize=1)
def _orte():
    """Rund 235.000 Orte ab 500 Einwohnern, die größten zuerst. Quelle: GeoNames, CC BY 4.0 (siehe ORTE_QUELLE.txt)"""
    z = [x.split("\t") for x in lzma.decompress((Path(__file__).parent / "orte.tsv.xz").read_bytes()).decode().splitlines()]
    return [x[0] for x in z], [x[1] for x in z], np.array([[float(x[2]), float(x[3])] for x in z], np.float32)


def _norm(name):
    return re.sub(r"[\s-]+", " ", name.lower().replace("ß", "ss")).strip()


@functools.lru_cache(maxsize=1)
def _verzeichnis():
    aus = {}
    for i, n in enumerate(_orte()[0]):
        k = _norm(n)
        aus.setdefault(k, []).append(i)
        kurz = re.sub(r" (?:am|an der|im|in der|ob der|bei|\().*$", "", k)
        if kurz != k and i < 30000:
            aus.setdefault(kurz, []).append(i)
    return aus


def _km(wo, punkte):
    b, l = np.radians(wo[0]), np.radians(wo[1])
    p = np.radians(np.asarray(punkte, float).reshape(-1, 2))
    h = np.sin((p[:, 0] - b) / 2) ** 2 + np.cos(b) * np.cos(p[:, 0]) * np.sin((p[:, 1] - l) / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


@functools.lru_cache(maxsize=4096)
def ort(wo):
    """(Name, Land) des nächsten Orts. Weit draußen heißt es "bei ..."."""
    namen, land, punkte = _orte()
    d = _km(wo, punkte)
    i = int(np.argmin(d))
    return ("" if d[i] < 25 else "bei ") + namen[i], land[i]


def _umkreis(i):
    """Große Städte sind groß: so weit reicht "aus Stuttgart". Die Tabelle ist nach Einwohnern sortiert."""
    return 15 if i < 1200 else 8 if i < 6000 else 5 if i < 30000 else 3


def liegt_in(wo, name):
    if wo is None:
        return False
    k = _norm(name)
    kuerzel = next((c for c, n in LAENDER.items() if _norm(n) == k), None)
    if kuerzel:
        return ort(wo)[1] == kuerzel
    i = _verzeichnis().get(k, [])
    return bool(i) and (_norm(ort(wo)[0]) == k or bool((_km(wo, _orte()[2][i]) <= [_umkreis(x) for x in i]).any()))


# --- Farbe, Licht, Bewegung ----------------------------------------------------------
def farbanteile(bilder):
    """Anteil jeder Farbe aus FARBEN je Bild. Grenzen in HSV, nach Augenschein gelegt."""
    aus = []
    for b in bilder:
        h, s, v = cv2.split(cv2.cvtColor(cv2.resize(b, (56, 56), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2HSV))
        w = np.full(h.shape, 0)
        for grenze, n in ((8, 0), (20, 1), (34, 2), (86, 3), (129, 4), (161, 5), (181, 0)):
            w[(h < grenze) & (w == 0)] = n + 1
        w[(h >= 5) & (h < 24) & ((v < 165) | (s < 110)) & (w > 0)] = 7
        blass = (s < 50) | (v < 70) & (s < 90)
        w[blass] = 10
        w[(s < 40) & (v > 195)] = 9
        w[v < 45] = 8
        aus.append(np.bincount(w.ravel(), minlength=11)[1:] / w.size)
    return np.array(aus)


def farbworte(anteil):
    bunt = anteil[:7]
    w = [FARBEN[i] for i in np.argsort(-anteil) if anteil[i] >= (.12 if i < 7 else .4)]
    if (bunt >= .06).sum() >= 4 and bunt.sum() > .4:
        w.append("bunt")
    warm = anteil[[0, 1, 2, 6]].sum() - anteil[[4, 5]].sum()
    if abs(warm) > .3:
        w.append("warm" if warm > 0 else "kühl")
    return w


def _tageszeit(m):
    if m["genau"] != "sekunde" or m["zeit_quelle"] == "Dateidatum":
        return None
    h = m["zeit"].hour
    return next(k for k, (a, b) in ZEITEN.items() if (a <= h < b if a < b else h >= a or h < b))


def merkmale(clip, klein):
    """Alles über einen Clip in einem Feld, je Szene Farben, Licht und Bewegung. klein: die 224er Bilder der Sichtung."""
    i = clip.info
    m = aufnahme(i.get("original") or clip.pfad, i.get("tags"))
    anteile = farbanteile(klein)
    m.update(tageszeit=_tageszeit(m), foto=bool(i.get("foto")), szenen=[],
             ausrichtung="hochkant" if i["hoehe"] > 1.1 * i["breite"] else "quer" if i["breite"] > 1.1 * i["hoehe"] else "quadratisch")
    winzig = np.stack([cv2.resize(b, (16, 16), interpolation=cv2.INTER_AREA) for b in klein]).astype(np.float32)
    for a, b in clip.szenen:
        k = np.flatnonzero((clip.t >= a - 1e-6) & (clip.t < b + 1e-6))
        k = k if len(k) else np.array([np.argmin(np.abs(clip.t - a))])
        an, hell, bew, wack = anteile[k].mean(0), clip.hell[k].mean(), np.median(clip.bewegung[k]), np.median(clip.wackeln[k])
        m["szenen"].append({"farben": farbworte(an), "anteile": an, "licht": "dunkel" if hell < 60 else "hell" if hell > 150 else "", "schaerfe": float(np.median(clip.schaerfe[k])),
                            "bewegung": "wild" if bew > 4 or wack > 2.5 else "ruhig" if bew < 1 and wack < .6 else "",
                            "abdruck": clip.vek[k].mean(0) if clip.vek is not None else None, "winzig": winzig[k].mean(0)})
    return m


# --- Reihenfolge und ähnliche Aufnahmen -------------------------------------------------
def reihenfolge(clips):
    """Clipnummern nach Aufnahmezeit. Wo nur das Dateidatum bekannt ist, zählt der Platz im Ordner: Kopieren ändert das Datum."""
    m = [c.merkmale for c in clips]
    if any(x is None for x in m):
        return list(range(len(clips)))
    feste = [i for i, x in enumerate(m) if x["zeit_quelle"] != "Dateidatum"]
    if not feste:
        return list(range(len(clips)))
    zeit = [m[max((j for j in feste if j <= i), default=feste[0])]["unix"] - (i < feste[0]) for i in range(len(clips))]
    return sorted(range(len(clips)), key=lambda i: (zeit[i], i))


def verwandte(clips):
    """(Gruppe je (Clip, Szene), beste Szene je Gruppe, ähnliche Clips). Eine Gruppe ist dieselbe Einstellung, mehrmals gefilmt."""
    sz = [(i, j) for i, c in enumerate(clips) for j in range(len(c.merkmale["szenen"]))] if all(c.merkmale for c in clips) else []
    if len(sz) < 2:
        return {}, {}, {}
    daten = [clips[i].merkmale["szenen"][j] for i, j in sz]
    ci, unix = np.array([i for i, _ in sz]), np.array([clips[i].merkmale["unix"] for i, _ in sz])
    kurz = np.array([clips[i].szenen[j][1] - clips[i].szenen[j][0] <= 120 for i, j in sz])
    mit = daten[0]["abdruck"] is not None
    x = np.stack([(d["abdruck"] if mit else d["winzig"] - d["winzig"].mean()).ravel() for d in daten]).astype(np.float32)
    roh = np.stack([d["winzig"].ravel() for d in daten]) if not mit else None
    lebt = np.ones(len(x), bool) if mit else x.std(1) > 6          # einfarbige Bilder sagen ohne Bildmodell nichts
    x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
    von = list(range(len(sz)))

    def wurzel(a):
        while von[a] != a:
            von[a] = a = von[von[a]]
        return a
    nah = {}
    for a in range(len(sz) - 1):
        s = x[a + 1:] @ x[a]
        andere = (ci[a + 1:] != ci[a]) & lebt[a + 1:] & lebt[a]
        grenze = np.where(np.abs(unix[a + 1:] - unix[a]) > 86400, TAKE + .015, TAKE)       # an anderen Tagen strenger
        gleich = andere & kurz[a + 1:] & kurz[a] & (s >= grenze)
        if not mit:
            gleich &= np.abs(roh[a + 1:] - roh[a]).mean(1) < 15
        for b in np.flatnonzero(gleich):
            von[wurzel(a + 1 + int(b))] = wurzel(a)
        for b in np.flatnonzero(andere & (s >= (AEHNLICH if mit else TAKE))):
            nah.setdefault(int(ci[a]), {}).setdefault(int(ci[a + 1 + b]), 0)
            nah.setdefault(int(ci[a + 1 + b]), {}).setdefault(int(ci[a]), 0)
            for p, q in ((ci[a], ci[a + 1 + b]), (ci[a + 1 + b], ci[a])):
                nah[int(p)][int(q)] = max(nah[int(p)][int(q)], float(s[b]))
    mitglieder = {}
    for k in range(len(sz)):
        mitglieder.setdefault(wurzel(k), []).append(k)
    gruppe, beste = {}, {}
    for g, l in mitglieder.items():
        if len(l) > 1:
            gruppe.update({sz[k]: g for k in l})
            beste[g] = sz[max(l, key=lambda k: daten[k]["schaerfe"])]
    return gruppe, beste, {i: sorted(d, key=lambda k: -d[k])[:5] for i, d in nah.items()}


def uebersicht(clips, tags):
    """Zusatzfelder für material.json, je Clip. Nur der Ortsname, nie die Koordinate."""
    gruppe, beste, nah = verwandte(clips)
    aus = []
    for i, c in enumerate(clips):
        m = c.merkmale
        if not m:
            aus.append({})
            continue
        o = ort(m["wo"]) if m["wo"] else None
        farben = list(dict.fromkeys(f for s in m["szenen"] for f in s["farben"]))
        takes = sorted({clips[k].name for (k, j), g in gruppe.items() if k != i and g in {gruppe.get((i, n)) for n in range(len(c.szenen))} - {None}})
        eigen = eigenschaften(c)
        worte = [
            *tags.get(c.name, []),
            *farben,
            *eigen,
            m["tageszeit"],
            TAGE[m["zeit"].weekday()] if m["zeit_quelle"] != "Dateidatum" else None,
            *(o and (o[0], LAENDER.get(o[1], o[1])) or ()),
            m["kamera"],
        ]
        aus.append({"aufgenommen": m["zeit"].isoformat(" ") if m["genau"] == "sekunde" else m["zeit"].date().isoformat(), "zeit_aus": m["zeit_quelle"], "zeit_unsicher": not m["zeit_sicher"],
                    "ort": o and o[0], "land": o and LAENDER.get(o[1], o[1]), "kamera": m["kamera"], "tageszeit": m["tageszeit"], "ausrichtung": m["ausrichtung"], "foto": m["foto"], "farben": farben,
                    "stichworte": list(dict.fromkeys(w for w in worte if w)), "aehnlich": [clips[k].name for k in nah.get(i, [])], "gleiche_aufnahme": takes,
                    **({"bester_take": any(b[0] == i for b in beste.values())} if takes else {}),
                    "szenen_einzeln": [{"von": a, "bis": b, "farben": s["farben"], "licht": s["licht"], "bewegung": s["bewegung"]} for (a, b), s in zip(c.szenen, m["szenen"])]})
    return aus


def eigenschaften(clip, j=None):
    from .material import als_zeitlupe
    i, m = clip.info, clip.merkmale
    w = (
        [m["ausrichtung"], "mit ton" if i["ton"] else "ohne ton"]
        + ["zeitlupe"] * als_zeitlupe(i)
        + ["foto"] * m["foto"]
        + ["4k"] * (min(i["breite"], i["hoehe"]) >= 2100)
        + ["hdr"] * bool(i.get("hdr"))
    )
    for s in m["szenen"] if j is None else m["szenen"][j:j + 1]:
        w += [x for x in (s["licht"], s["bewegung"]) if x]
    return list(dict.fromkeys(w))


# --- Zeit, Ort, Farbe und Eigenschaft in Worten --------------------------------------------
_TZ = {"morgen": "morgens", "früh": "morgens", "vormittag": "morgens", "mittag": "mittags", "nachmittag": "mittags", "abend": "abends", "nacht": "nachts"}
_MON = "|".join([*MONATE, "jan", "feb", "mär", "apr", "jun", "jul", "aug", "sept?", "okt", "nov", "dez"])
_VOR = r"(?:\b(?:vom|von|am|im|in|aus|an|den|dem|der|zu|über|seit)\s+)*"
_NOMEN = r"(?:clips?|videos?|aufnahmen?|material|szenen?|bilder[n]?|stellen|filme?|dateien)"
_WORTE = {
    "farbe": {
        **{f: rf"{f}(?:e[nrsm]?)?" for f in FARBEN if f not in ("lila", "orange")},
        "lila": r"(?:lila|violett)(?:e[nrsm]?|farbene[nrsm]?)?",
        "orange": r"orange(?:ne?[nrsm]?|farbene[nrsm]?|[nrsm])?",
        "bunt": r"bunte?[nrsm]?",
        "warm": r"warme?[nrsm]?(?:\s+farben)?",
        "kühl": r"kühle?[nrsm]?(?:\s+farben)?",
    },
    "tageszeit": {
        "morgens": r"(?:früh)?morgens|vormittags|am (?:frühen )?(?:morgen|vormittag)|morgendliche[nrsm]?",
        "mittags": r"(?:nach)?mittags|am (?:nach)?mittag",
        "abends": r"abends|am (?:späten )?abend|abendliche[nrsm]?",
        "nachts": r"nachts|in der nacht|nächtliche[nrsm]?|nachtaufnahmen?",
    },
    "eigenschaft": {
        "zeitlupe": r"(?:in\s+)?zeitlupen?(?:[- ]?" + _NOMEN + r")?|slow[- ]?mo(?:tion)?|slomos?",
        "hochkant": r"hochkant(?:e[nrsm]?)?(?:[- ]" + _NOMEN + r")?|hochformat",
        "quer": r"quer(?:format)?|querformatige[nrsm]?",
        "quadratisch": r"quadratische?[nrsm]?",
        "mit ton": r"mit\s+(?:original)?ton",
        "ohne ton": r"ohne\s+(?:original)?ton|stumme?[nrsm]?",
        "4k": r"(?:in\s+)?4k",
        "hdr": r"(?:in\s+)?hdr",
        "dunkel": r"dunkel|dunkle[nrsm]?",
        "hell": r"helle?[nrsm]?",
        "ruhig": r"ruhige?[nrsm]?",
        "wild": r"wilde?[nrsm]?|verwackelte?[nrsm]?",
        "foto": r"fotos?|standbilder",
    },
}
_LEER = set(
    """clip clips video videos aufnahme aufnahmen material szene szenen bilder bild bildern stellen stelle film filme dateien sachen zeug alles nur von vom
aus im in am an dem den der die das mit und oder bitte alle allen was wo ich wir mir uns zeig zeige zeigen such suche finde gefilmt gefilmte gefilmten
gefilmtes gedreht gedrehte gedrehten gedrehtes zusammen zusammenschneiden aufgenommen geschossen entstanden gemacht habe hab haben wurde wurden sind
ist war waren es noch auch halt mal zu sehen verwende verwenden nimm nehmen farben""".split()
)


def _tag(t, m, j, heute):
    ohne_jahr = j is None
    if ohne_jahr:           # gefilmt wird in der Vergangenheit; den 29. Februar gibt es nicht jedes Jahr
        return next((d for y in range(heute.year, heute.year - 9, -1) if (d := _tag(t, m, y, heute)) and d <= heute), None)
    try:
        return dt.date(j + 2000 if j < 100 else j, m, t)
    except ValueError:
        return None


def falsches_datum(text):
    """'31. Februar' oder '31.2.': ein Tag, den es nicht gibt. None, wenn alles stimmt."""
    for m in re.finditer(rf"(?<![\d.,:])(\d{{1,2}})\.(?:\s*({_MON})\b\.?|(\d{{1,2}})\.)(?:\s*((?:19|20)\d\d)\b)?", text, re.I):
        mon = _monat(m[2]) if m[2] else int(m[3])
        if 1 <= mon <= 12:
            try:
                dt.date(int(m[4] or 2024), mon, int(m[1]))          # 2024 hatte einen 29. Februar
            except ValueError:
                return m[0].strip()
    return None


def _monat(w):
    return next((i for i, n in enumerate(MONATE, 1) if n.startswith(w.lower()[:3])), None)


def _zeitworte(t, heute):
    """Liefert (Filter, Rest). Zeiten wie "gestern" werden sofort zum Datum, damit sie morgen noch dasselbe meinen."""
    f = []
    spanne = lambda a, b=None: f.append({"art": "zeit", "wert": a.isoformat() + (f"..{b.isoformat()}" if b and b != a else "")})
    tag = lambda n: heute - dt.timedelta(days=n)

    def nimm(muster, tue):
        nonlocal t
        def ersetze(m):
            n = len(f)
            tue(m)
            return " " if len(f) > n else m[0]
        t = re.sub(_VOR + r"(?<!\w)(?:" + muster + r")(?!\w)", ersetze, t, flags=re.I)
    monat_ende = lambda j, m: dt.date(j + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)
    tz = lambda w: f.append({"art": "tageszeit", "wert": _TZ[w.lower()]}) if w else None

    def datum(m, i):
        """(Tag, mit Jahr?) aus den drei Gruppen ab i"""
        mon = int(m[i + 1]) if m[i + 1].isdigit() else _monat(m[i + 1])
        return (_tag(int(m[i]), mon, int(m[i + 2]) if m[i + 2] else None, heute) if 1 <= mon <= 12 else None), bool(m[i + 2])
    D = rf"(\d{{1,2}})\.\s*(\d{{1,2}}(?=\.)|{_MON})\.?\s*((?:20|19)\d\d|(?<=\.)\d\d)?"

    def von_bis(m):
        (a, ja), (b, jb) = datum(m, 1), datum(m, 4)
        if a and b:
            if jb and not ja:
                a = a.replace(year=b.year)
            spanne(min(a, b), max(a, b))

    def kurz_bis(m):
        b = _tag(int(m[2]), _monat(m[3]), int(m[4]) if m[4] else None, heute)
        if b and 1 <= int(m[1]) <= b.day:
            spanne(b.replace(day=int(m[1])), b)

    def einer(m):
        d, jahr = datum(m, 1)
        if d:
            spanne(d) if jahr else f.append({"art": "zeit", "wert": f"tag:{d.month:02}-{d.day:02}"})

    def tagname(m):
        n = TAGE.index("samstag" if m[2].lower() == "sonnabend" else m[2].lower())
        spanne(tag((heute.weekday() - n - 1) % 7 + 1)) if m[1] else f.append({"art": "zeit", "wert": f"wochentag:{TAGE[n]}"})
        tz(m[3])
    nimm(rf"(?:zwischen\s+(?:dem\s+)?)?{D}\s*(?:bis|und|-|–)\s*(?:zum\s+|dem\s+)?{D}", von_bis)
    nimm(rf"(?:zwischen\s+(?:dem\s+)?)?(\d{{1,2}})\.\s*(?:bis|und|-|–)\s*(?:zum\s+|dem\s+)?(\d{{1,2}})\.\s*({_MON})\s*((?:20|19)\d\d)?", kurz_bis)
    nimm(r"((?:19|20)\d\d)-(\d\d)-(\d\d)", lambda m: (d := _tag(int(m[3]), int(m[2]), int(m[1]), heute)) and spanne(d))
    nimm(D, einer)
    nimm(r"(heute|gestern|vorgestern)(?:\s+(morgen|früh|vormittag|mittag|nachmittag|abend|nacht))?", lambda m: (spanne(tag({"heute": 0, "gestern": 1, "vorgestern": 2}[m[1].lower()])), tz(m[2])))
    nimm(r"vor\s+(\d{1,3}|einem|zwei|drei|vier|fünf|sechs)\s+tag(?:en)?", lambda m: spanne(tag(int(m[1]) if m[1].isdigit() else "einem zwei drei vier fünf sechs".split().index(m[1].lower()) + 1)))
    L = r"(?:letzte[nrsm]?|vergangene[nrsm]?|vorige[nrsm]?)"
    mo = tag(heute.weekday())
    nimm(L + r"\s+wochenende", lambda m: spanne(mo - dt.timedelta(days=2), mo - dt.timedelta(days=1)) if heute.weekday() < 6 else spanne(tag(1), heute))
    nimm(L + r"\s+woche", lambda m: spanne(mo - dt.timedelta(days=7), mo - dt.timedelta(days=1)))
    nimm(r"diese[rnm]?\s+woche", lambda m: spanne(mo, heute))
    ende_vor = heute.replace(day=1) - dt.timedelta(days=1)
    nimm(L + r"\s+monat", lambda m: spanne(ende_vor.replace(day=1), ende_vor))
    nimm(r"diese[nrsm]?\s+monat", lambda m: spanne(heute.replace(day=1), heute))
    nimm(L + r"\s+jahr", lambda m: spanne(dt.date(heute.year - 1, 1, 1), dt.date(heute.year - 1, 12, 31)))
    nimm(r"diese[mns]\s+jahr", lambda m: spanne(dt.date(heute.year, 1, 1), heute))
    feste = ((r"weihnacht(?:en|sfest)", "12-24", "12-26"), ("heiligabend", "12-24", "12-24"), ("silvester", "12-31", "12-31"), ("neujahr", "01-01", "01-01"))

    def zuletzt(dieses, von, laenge):
        """'letzte Weihnachten' ist vorbei, 'dieses Weihnachten' darf noch laufen. von(Jahr) -> erster Tag"""
        for j in range(heute.year, heute.year - 3, -1):
            a = von(j)
            b = laenge(a)
            if (a <= heute if dieses else b < heute):
                return spanne(a, b)
    ref = rf"(?:{L}|(diese[nrsm]?))\s+"
    for wort, von, bis in feste:
        nimm(ref + wort, lambda m: zuletzt(m[1], lambda j: dt.date.fromisoformat(f"{j}-{von}"), lambda a: dt.date.fromisoformat(f"{a.year}-{bis}")))
    nimm(
        ref + rf"({'|'.join(JAHRESZEIT)}|frühjahr)s?",
        lambda m: zuletzt(
            m[1],
            lambda j: dt.date(j, JAHRESZEIT[m[2].lower().replace("frühjahr", "frühling")][0], 1),
            lambda a: monat_ende(a.year + (a.month == 12), (a.month + 1) % 12 + 1),
        ),
    )
    nimm(ref + rf"({'|'.join(MONATE)})", lambda m: zuletzt(m[1], lambda j: dt.date(j, _monat(m[2]), 1), lambda a: monat_ende(a.year, a.month)))
    nimm(rf"({L}\s+)?({'|'.join(TAGE)}|sonnabend)s?[- ]?(morgen|früh|vormittag|mittag|nachmittag|abend|nacht)?s?", tagname)
    nimm(r"wochenenden?", lambda m: f.extend({"art": "zeit", "wert": f"wochentag:{x}"} for x in ("samstag", "sonntag")))
    for wort, von, bis in feste:
        nimm(
            wort + r"(?:\s+((?:19|20)\d\d))?",
            lambda m: (
                spanne(dt.date.fromisoformat(f"{m[1]}-{von}"), dt.date.fromisoformat(f"{m[1]}-{bis}")) if m[1] else f.append({"art": "zeit", "wert": f"tag:{von}..{bis}"})
            ),
        )
    nimm(
        rf"({'|'.join(MONATE)})(?:\s+((?:19|20)\d\d))?",
        lambda m: (
            spanne(dt.date(int(m[2]), _monat(m[1]), 1), monat_ende(int(m[2]), _monat(m[1]))) if m[2] else f.append({"art": "zeit", "wert": f"monat:{_monat(m[1])}"})
        ),
    )
    nimm(rf"({'|'.join(JAHRESZEIT)}|frühjahr)", lambda m: f.append({"art": "zeit", "wert": "jahreszeit:" + m[1].lower().replace("frühjahr", "frühling")}))
    nimm(r"(?:jahr\s+)?((?:19[89]|20[0-4])\d)(?!\s*(?:sek|min|bild|x))", lambda m: spanne(dt.date(int(m[1]), 1, 1), dt.date(int(m[1]), 12, 31)))
    return f, t


def _ortswort(t, da, streng):
    """Findet "aus Stuttgart". da(name) sagt, ob dort etwas gefilmt wurde (None: unbekannt)."""
    def pruefe(x):
        k = _norm(x)
        if any(_norm(n) == k for n in LAENDER.values()):
            return True
        i = _verzeichnis().get(k)
        if k in ("holz", "metall", "stahl", "glas", "leder", "stoff", "papier", "beton", "stein"):
            return False
        return bool(i) and (da is None or da(x) or i[0] < 30000)
    for m in re.finditer(r"\b(?:(aus|in|bei|von|um)\s+(?:der\s+)?)?(?=(\w[\w.-]*(?: \w[\w.-]*){0,4}))", t):
        w = m[2].split()
        if not m[1] and (streng or da is None):
            continue
        for n in range(len(w), 0, -1):
            x = " ".join(w[:n]).strip(".-")
            if len(x) < 3 or x.lower() in _LEER or not (pruefe(x) if m[1] else da(x) and _norm(x) in {_norm(v) for v in LAENDER.values()} | set(_verzeichnis())):
                continue
            richtig = next((v for v in LAENDER.values() if _norm(v) == _norm(x)), None) or _orte()[0][_verzeichnis()[_norm(x)][0]]
            return [{"art": "ort", "wert": richtig}], t[:m.start()] + " " + t[m.start(2) + len(" ".join(w[:n])):]
    return [], t


def deute(text, heute=None, da=None, streng=False):
    """Text -> (Filter, Rest). Filter sind {"art": zeit|tageszeit|ort|farbe|eigenschaft, "wert": ...}. Der Rest ist Bildinhalt."""
    f, t = _zeitworte(f" {text} ", heute or _jetzt().date())
    for art, tab in _WORTE.items():
        for wert, muster in tab.items():
            m = re.search(rf"(?<![\w-])(?:{muster})(?![\w-])", t, re.I)
            if m:
                f.append({"art": art, "wert": wert})
                t = t[:m.start()] + " " + t[m.end():]
    while True:
        o, t = _ortswort(t, da, streng)
        if not o:
            break
        f += o
    rest = [w for w in re.findall(r"[\w'’-]+", t)]
    while rest and rest[0].lower() in _LEER:
        rest.pop(0)
    while rest and rest[-1].lower() in _LEER:
        rest.pop()
    return [x for i, x in enumerate(f) if x not in f[:i]], " ".join(rest)


def in_worten(x):
    a, w = x["art"], x["wert"]
    if a == "ort":
        return f"aus {w}"
    if a != "zeit":
        return {"mit ton": "mit Ton", "ohne ton": "ohne Ton", "zeitlupe": "Zeitlupe", "foto": "Fotos", "4k": "4K", "hdr": "HDR"}.get(w, w)
    d = lambda s: dt.date.fromisoformat(s).strftime("%d.%m.%Y")
    art, _, y = w.partition(":")
    if art == "wochentag":
        return f"vom {y.capitalize()}"
    if art == "monat":
        return f"im {MONATE[int(y) - 1].capitalize()}"
    if art == "jahreszeit":
        return f"im {y.capitalize()}"
    if art == "tag":
        return "vom " + " bis ".join(f"{int(s[3:])}.{int(s[:2])}." for s in y.split(".."))
    von, _, bis = w.partition("..")
    if bis and von.endswith("-01-01") and bis.endswith("-12-31") and von[:4] == bis[:4]:
        return f"aus {von[:4]}"
    return f"vom {d(von)}" + (f" bis {d(bis)}" if bis else "")


def gueltig(liste):
    """Nur Filter, die in_worten() und passt() verstehen, etwa aus einer von Hand bearbeiteten Datei"""
    aus = []
    for x in liste if isinstance(liste, list) else []:
        try:
            if x["art"] in ("zeit", "tageszeit", "ort", "farbe", "eigenschaft") and isinstance(x["wert"], str) and in_worten(x):
                if x["art"] not in _WORTE or x["wert"] in _WORTE[x["art"]]:
                    if x["art"] != "zeit" or x["wert"].split(":")[0] in ("wochentag", "monat", "jahreszeit", "tag") or dt.date.fromisoformat(x["wert"][:10]):
                        aus.append({"art": x["art"], "wert": x["wert"]})
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return aus


def passt(x, clip, j):
    """Trifft der Filter auf Szene j zu? None heißt: Die Datei verrät es nicht."""
    m, a, w = clip.merkmale, x["art"], x["wert"]
    s = m["szenen"][j]
    if a == "farbe":
        return w in s["farben"]
    if a == "ort":
        return liegt_in(m["wo"], w) if m["wo"] else None
    if a == "eigenschaft":
        return w in eigenschaften(clip, j)
    if a == "tageszeit":
        if w == "nachts" and s["licht"] == "dunkel" and (m["tageszeit"] is None or m["zeit"].hour >= 17 or m["zeit"].hour < 7):
            return True
        return None if m["tageszeit"] is None else m["tageszeit"] == w
    d = m["zeit"].date()
    art, _, y = w.partition(":")
    if art == "wochentag":
        return TAGE[d.weekday()] == y
    if art == "monat":
        return d.month == int(y)
    if art == "jahreszeit":
        return d.month in JAHRESZEIT[y]
    if art == "tag":
        von, _, bis = y.partition("..")
        return von <= d.strftime("%m-%d") <= (bis or von)
    von, _, bis = w.partition("..")
    return von <= d.isoformat() <= (bis or von)


def erlaubt(clips, nur=(), ohne=()):
    """Je Clip eine Liste: Darf die Szene ins Video? Samstag und Sonntag gelten beide, Samstag und Stuttgart müssen zusammen zutreffen."""
    gruppen = {}
    for x in nur or ():
        gruppen.setdefault((x["art"], x["wert"].split(":")[0] if x["art"] == "zeit" and ":" in x["wert"] else x["wert"] if x["art"] == "eigenschaft" else ""), []).append(x)
    return [
        [all(any(passt(x, c, j) for x in g) for g in gruppen.values()) and not any(passt(x, c, j) for x in ohne or ()) for j in range(len(c.szenen))]
        if c.merkmale
        else [not gruppen] * len(c.szenen)
        for c in clips
    ]


def begruende(clips, nur, ohne):
    """Hinweise, was die Einschränkung bedeutet hat"""
    aus = []
    if any(x["art"] == "ort" for x in [*nur, *ohne]) and (n := sum(c.merkmale["wo"] is None for c in clips)):
        aus.append(f"{n} von {len(clips)} Clips verraten nicht, wo sie gefilmt wurden" + (". Sie sind nicht dabei." if any(x["art"] == "ort" for x in nur) else "."))
    if any(x["art"] in ("zeit", "tageszeit") for x in [*nur, *ohne]) and (n := sum(not c.merkmale["zeit_sicher"] for c in clips)):
        aus.append(f"Bei {n} von {len(clips)} Clips ist die Aufnahmezeit unsicher, dort zählt nur das Dateidatum oder der Dateiname.")
    return aus


def auswahl_dazu(au, felder):
    """Neue Auswahlwünsche mit den bisherigen im Auftrag verbinden. Der neue gilt: "ohne Sonntag" hebt "nur vom Sonntag" auf und umgekehrt."""
    felder, alt = dict(felder), lambda k: au.get(k) or []
    nur, ohne = felder.get("nur"), felder.get("ohne")
    weg = [*(ohne or []), *([{"art": "eigenschaft", "wert": "foto"}] if felder.get("fotos") is False else [])]
    if ohne:                # "keine verwackelten Clips" kommt dazu, "nur vom Samstag" ersetzt
        felder["ohne"] = [x for x in alt("ohne") if x not in ohne] + ohne
    if nur is None and any(x in weg for x in alt("nur")):
        felder["nur"] = [x for x in alt("nur") if x not in weg]
    if ohne is None and nur and any(x in nur for x in alt("ohne")):
        felder["ohne"] = [x for x in alt("ohne") if x not in nur]
    return felder


def satz(nur, ohne):
    return ", ".join(([("nur " + ", ".join(map(in_worten, nur)))] if nur else []) + (["nicht " + " und nicht ".join(map(in_worten, ohne))] if ohne else []))


_FEST = r"(?:\d{1,2}\.|[^,.;!?\n])+?"


def _umgestellt(t, heute=None):
    """"alles außer Sonntag", "aus Stuttgart nichts", "die vom Sonntag raus" -> "ohne ...", aber nur, wenn wirklich eine Auswahl gemeint ist"""
    def wenn(m):
        f, rest = deute(m[1], heute, streng=True)
        return f" ohne {m[1]}" if f and not rest else m[0]

    t = re.sub(
        rf"\b(?:(?:nimm|zeig|verwende|benutze?)\s+)?(?:bitte\s+)?(?:alles|alle(?:\s+{_NOMEN})?)\s+(?:(?:nehmen|verwenden|benutzen|bitte|rein)\s*)*,?\s*(?:außer"
        rf"|ausser|bis\s+auf)\s+({_FEST})(?=[,.;!?\n]|\s*$)",
        wenn,
        t,
        flags=re.I,
    )
    t = re.sub(rf"\b((?:aus|vom|von|am|im)\s+{_FEST})\s+(?:bitte\s+)?nichts\b", wenn, t, flags=re.I)
    t = re.sub(
        r"\b((?:alles|alle|nur)\b[^,.;!?\n]*?\baus\s+[^,.;!?\n]+?)\s+(?:außer|ausser)\s+(?:aus\s+)?(?=(\w[^,.;!?\n]*))",
        lambda m: f"{m[1]} , ohne aus " if deute("aus " + m[2], heute, streng=True)[0] else m[0],
        t,
        flags=re.I,
    )
    t = re.sub(
        rf"\bnur\s+(?:die\s+)?({_NOMEN})\s+(mit\s+[^,.;!?\n]+?)\s+((?:vom|von|aus)\s+{_FEST})(?=[,.;!?\n]|\s*$)",
        lambda m: f"nur {m[1]} {m[3]} {m[2]}" if (f := deute(m[3], heute, streng=True))[0] and not f[1] else m[0],
        t,
        flags=re.I,
    )
    return re.sub(
        rf"(?:\b(?:schmeiß|wirf|nimm|lass|hau|lösch)\w*\s+)?(?:bitte\s+)?\b(?:alles|alle|die)(?:\s+{_NOMEN})?\s+((?:vom|von|aus|am|im)\s+{_FEST})\s+(?:(?:bitte|wieder)\s+)*(?:raus|weg)\w*\b",
        wenn,
        t,
        flags=re.I,
    )


def fotowunsch(t):
    """(True: Fotos dazu, False: ohne Fotos, "nur": Diashow, None: kein Wort davon, Rest)"""
    bei = r"(?:(?:sollen|können|dürfen|bitte|auch|noch|wieder|doch|mit|alle)\s+)*"
    for wert, muster in (
        ("nur", r"\b(?:eine?\s+)?(?:diashow|fotoshow|slideshow)\b(?:\s+(?:aus|mit|von)\s+(?:(?:den|meinen|allen|unseren)\s+)*(?:fotos|bildern))?"),
        (
            False,
            rf"\b(?:ohne|keine|nicht)\s+(?:mit\s+)?(?:die\s+|den\s+)?fotos\b(?:\s+mehr)?(?!\s+(?:an|auf|von|vom|in|über)\b)|\b(?:die\s+)?fotos\s+{bei}(?:raus|weg)\b",
        ),
        (
            True,
            rf"(?:\b(?:dafür|und|aber|bitte|nimm)\s+)*(?:\b(?:die|meine|auch|noch)\s+)*\b(?:fotos|standbilder)\s+{bei}(?:rein|dazu|dabei|ein|einbauen|nehmen|verwenden|benutzen)\b"
            r"|\bbau\w*\s+(?:(?:bitte|auch|noch|die|meine)\s+)*(?:fotos|bilder)\s+(?:mit\s+)?ein\b"
            r"|\b(?:mit|auch|und|samt|plus|inklusive|nimm|zeig\w*)\s+(?:(?:auch|die|den|meine[nm]?|alle[nm]?|noch)\s+)*(?:fotos"
            r"|standbilder[n]?)\b(?:\s+(?:mit\s+)?(?:ein|rein|dazu|einbauen|verwenden|zeigen))?(?!\s+(?:an|auf|von|vom|in|über)\b)",
        ),
    ):
        if m := re.search(muster, t, re.I):
            vorn = re.sub(r"\bnur\s*$", "", t[:m.start()], flags=re.I) if wert else t[:m.start()]
            return "nur" if vorn != t[:m.start()] else wert, vorn + " , " + t[m.end():]
    return None, t


def wuensche(t, heute=None, ersatz=None):
    """Einschränkungen im Auftrag: (nur, ohne, Rest). Nur klare Wendungen zählen, "ein rotes Auto" bleibt ein Bildwunsch.

    ersatz: Funktion, die für jede Fundstelle einen Platzhalter liefert, damit sie beim Zerlegen des Satzes ganz bleibt"""
    nur, ohne = [], []
    t = _umgestellt(t, heute)
    ende = (
        r"(?=[,.;!?\n]|\s+(?:aber|dann|danach|sondern|hochkant(?!e)|querformat|mit\s+(?!ton)|am\s+(?:anfang|ende|schluss)|zum\s+schluss|\d+\s*(?:sek|min)|ohne"
        r"|kein\w*|und\s+(?:am\s+(?:anfang|ende)|dann|mit|zum|ohne|kein))\b|\s*$)"
    )

    def region(m, kopf=None):
        kopf, x, dahinter = (kopf or m[1]).lower(), m[2], ""
        nein = kopf.startswith(("kein", "ohne", "nicht"))
        if nein and re.match(r"(?:(?:mehr|bloß)\s+)*nur\b", x, re.I):       # "nicht nur vom Samstag" ist kein Ausschluss
            return m[0]
        x = re.sub(r"\b(aus|in|bei)(\s+[^,.;]+?\s+)(und|oder)\s+(?!(?:aus|in|bei|vom|von|am|mit|die|der|das|den|dem|dann)\b)(?=\w)", r"\1\2\3 \1 ", x, flags=re.I)
        f, rest = deute(x, heute, streng=True)
        if rest:        # "nur vom Samstag und das Auto am Anfang": Nach dem "und" kommt schon etwas anderes
            for u in reversed(list(re.finditer(r"\s+und\s+", x, re.I))):
                g, uebrig = deute(x[:u.start()], heute, streng=True)
                if g and not uebrig and all(y["art"] in ("zeit", "tageszeit", "ort") for y in g) and not deute(x[u.end():], heute, streng=True)[0]:
                    f, rest, dahinter, x = g, "", x[u.end():], x[:u.start()]
                    break
        nomen = re.search(rf"(?:\b|-){_NOMEN}\b|zeitlupen", x, re.I)
        # Ruhig, warm, hochkant, Ton oder Zeitlupe sind sonst Wünsche an Schnitt und Look, nicht an die Auswahl
        weich = [y for y in f if y["art"] in ("farbe", "eigenschaft")]
        schnitt = [y for y in weich if y["wert"] != "foto" and (y["art"] == "eigenschaft" or y["wert"] in ("warm", "kühl", "bunt"))]
        if not f or schnitt and not nomen or weich and kopf not in ("nur", "ausschließlich", "bloß", "lediglich") and not kopf.startswith(("kein", "ohne")) \
                or nein and re.match(r"\s*(?:original)?ton\b", x, re.I) or rest and (weich or nein or not nomen and kopf != "clips"):
            return m[0]
        if ersatz and rest:
            return m[0]
        (ohne if nein else nur).extend(f)
        if ersatz:
            return f" , {ersatz(('ohne ' if nein else 'nur ') + x)} , {dahinter}"
        return f" , {rest} , {dahinter}" if rest or dahinter else " , "
    def schluss(m):         # "ein Reel vom Samstag": Das Reel sagt auch das Format
        x = region(m, "clips")
        return "reel " + x if x != m[0] and "reel" in m[1].lower() else x
    t = re.sub(rf"\b(nur|ausschließlich|bloß|lediglich|alles|alle|keine?[nrsm]?|ohne|nichts|nicht)\s+(?:die\s+|noch\s+)?((?:\d{{1,2}}\.|[^,.;!?\n])+?){ende}", region, t, flags=re.I)
    t = re.sub(
        rf"((?:\b(?:mit|aus|von)\s+)?(?:\b(?:den|die|meinen|allen)\s+)?\b(?:clips|videos?|film|reel|aufnahmen|material|szenen))\s+((?:vom|von|aus|am|im)\s+(?:\d{{1,2}}\.|[^,.;!?\n])+?){ende}",
        schluss,
        t,
        flags=re.I,
    )
    eins = lambda l: [x for i, x in enumerate(l) if x not in l[:i]]
    return eins(nur), eins(ohne), t


# --- Suche ---------------------------------------------------------------------------------
def suche(clips, augen, text, n=8, heute=None):
    """(Treffer, Filter, Bildinhalt, sicher?). Treffer: Datei, Zeit im Clip und was dort bekannt ist."""
    from . import plan as pl, sehen
    if not re.search(r"\w", text):
        raise MonkFehler("Was soll ich suchen? Zum Beispiel: rote Autos vom Samstag")
    if x := falsches_datum(text):
        raise MonkFehler(f"Den {x} gibt es nicht.")
    da = lambda x: any(liegt_in(c.merkmale["wo"], x) for c in clips)
    ohne = []

    def nein(m):
        f, rest = deute(m[1], heute, da)
        if not f or rest or re.match(r"(?:original)?ton\b", m[1], re.I):
            return m[0]
        ohne.extend(f)
        return " "
    t = re.sub(r"\b(?:ohne|nicht|keine?[nrsm]?)\s+([^,;]+)", nein, text, flags=re.I)
    nur, inhalt = deute(t, heute, da)
    farben = [x for x in nur if x["art"] == "farbe"]
    if inhalt and farben:           # "rote Autos": Das Rot darf klein sein, den Rest entscheidet der Bildinhalt
        inhalt = " ".join(w for w in re.findall(r"[\w'’-]+", t) if w.lower() in inhalt.lower().split() or any(re.fullmatch(_WORTE["farbe"][x["wert"]], w, re.I) for x in farben))
    hart = [x for x in nur if not (inhalt and x["art"] == "farbe")]
    aw = pl.Auswahl(clips, augen, nur=hart, ohne=ohne)
    for x in farben if inhalt else []:
        if x["wert"] in FARBEN:
            k = FARBEN.index(x["wert"])
            aw.erlaubt &= np.array([clips[c].merkmale["szenen"][s]["anteile"][k] > .02 for c, s in zip(aw.ci, aw.sz)])
    aus = aw.suche(inhalt, n) if aw.erlaubt.any() else []
    nr = {c.name: i for i, c in enumerate(clips)}
    for x in aus:
        c = clips[nr[x["datei"]]]
        j = next((k for k, (a, b) in enumerate(c.szenen) if a - 1e-6 <= x["ab_s"] < b), len(c.szenen) - 1)
        x["was"] = beschreibe(c, j)
    return aus, nur, ohne, inhalt, bool(aus) and (not inhalt or aw.sicherheit(inhalt) >= sehen.SCHWELLE)


def beschreibe(clip, j=None):
    m = clip.merkmale
    z = m["zeit"]
    zeit = f"{TAGE[z.weekday()][:2].capitalize()} {z:%d.%m.%Y}" + (f" {z:%H:%M}" if m["genau"] == "sekunde" else "") + ("" if m["zeit_sicher"] else " (unsicher)")
    farben = m["szenen"][j]["farben"] if j is not None else dict.fromkeys(f for s in m["szenen"] for f in s["farben"])
    return ", ".join([zeit] + ([ort(m["wo"])[0]] if m["wo"] else []) + list(farben) + [in_worten({"art": "eigenschaft", "wert": e}) for e in eigenschaften(clip, j) if e not in ("quer", "ohne ton")])


# --- Alle Projekte ------------------------------------------------------------------------------
def _liste():
    return einstellungsdatei().parent / "projekte.json"


def projekte():
    try:
        d = json.loads(_liste().read_text(encoding="utf-8"))
        return [Path(x) for x in d if isinstance(x, str)] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def merke_projekt(ordner):
    """Nur der Pfad, sonst nichts. Klappt das Schreiben nicht, geht die Arbeit trotzdem weiter."""
    if Path(ordner) in projekte():
        return
    try:
        _liste().parent.mkdir(parents=True, exist_ok=True)
        with dateisperre(_liste()):
            _hebe_kaputte_auf()
            alle = projekte()           # noch einmal lesen: inzwischen kann ein anderer Lauf etwas eingetragen haben
            if Path(ordner) not in alle:
                schreibe_json(_liste(), [str(x) for x in alle] + [str(ordner)])
    except (OSError, UnicodeError):
        pass


def _hebe_kaputte_auf():
    """Eine beschädigte Liste nicht still überschreiben: Darin stehen vielleicht noch alle Projekte."""
    try:
        if isinstance(json.loads(_liste().read_text(encoding="utf-8")), list):
            return
    except FileNotFoundError:
        return
    except ValueError:
        pass
    weg = _liste().with_name(f"projekte_kaputt_{dt.datetime.now():%Y-%m-%d_%H%M%S}.json")
    _liste().replace(weg)
    print(f"Die Projektliste war beschädigt, ich fange eine neue an. Die alte liegt in {weg}. Ältere Projekte kommen wieder dazu, sobald du darin arbeitest.", file=sys.stderr)


def vergiss_projekt(ordner):
    """Aus der Liste nehmen, der Ordner bleibt. Liefert, wie viele Einträge es waren."""
    with dateisperre(_liste()):
        alle = projekte()
        rest = [x for x in alle if x != ordner]
        if len(rest) < len(alle):
            schreibe_json(_liste(), [str(x) for x in rest])
    return len(alle) - len(rest)


# --- Lesbar oder nicht, und warum --------------------------------------------------------------------
ROH = {".braw": "Blackmagic RAW", ".r3d": "RED RAW", ".crm": "Canon Cinema RAW", ".ari": "ARRIRAW", ".nev": "Nikon N-RAW"}
KENNUNG = {"braw": "Blackmagic RAW", "aprn": "ProRes RAW", "aprh": "ProRes RAW", "apv1": "APV", "vvc1": "H.266 (VVC)", "vvi1": "H.266 (VVC)", "av02": "AV2", "r3d ": "RED RAW", "cran": "Canon RAW"}
WANDELN = "bitte im Programm des Kameraherstellers oder in DaVinci Resolve als MP4 oder ProRes ausgeben"


def _abdruck(pfad):
    return eckdaten.abdruck(pfad)[:20]


def _foto_ziel(projekt, pfad, fps):
    """Wohin der Clip aus einem Foto gehört. Ein früher gerechneter bleibt unter seinem Namen, alte Fassungen verweisen darauf."""
    ort = lambda k: projekt.pfad("cache", "fotos", f"{k}_{fps}.mp4")
    if projekt.doppelt is None:
        projekt.doppelt = eckdaten.doppelte([*projekt.videos(), *projekt.bilder()])
    alt = ort(hashlib.sha1(eckdaten.frueher(pfad).encode()).hexdigest()[:20])
    neu = ort(_abdruck(pfad))
    return alt if not neu.exists() and alt.exists() and eckdaten.frueher(pfad) not in projekt.doppelt else neu


def grund(pfad, info):
    """Warum sich eine Datei nicht verwenden lässt, in einem Satz. None: alles gut."""
    pfad = Path(pfad)
    if pfad.stat().st_size == 0:
        return "Die Datei ist leer (0 Byte)"
    e, k = pfad.suffix.lower(), (info or {}).get("kennung", "").lower()
    name = ROH.get(e) or KENNUNG.get(k)
    if name:
        return f"{name} kann FFmpeg hier nicht lesen, {WANDELN}"
    if e in (".insv", ".360"):
        return "Rohdatei einer 360-Grad-Kamera, bitte erst in der App des Herstellers als normales Video ausgeben"
    if str(pfad) in ff.haengend:
        return "Die Datei antwortet nicht. Liegt sie auf einem Netzlaufwerk oder einem defekten Stick?"
    if info is None:
        r = ff.lauf(["ffprobe", "-v", "error", str(pfad)], text=True, errors="replace").stderr
        if "moov atom not found" in r and ist_video(pfad):
            return "Die Aufnahme ist abgeschnitten, das Inhaltsverzeichnis am Ende fehlt (Akku leer, Karte zu früh gezogen oder nicht fertig kopiert). Bitte noch einmal kopieren"
        return "Das ist kein Video oder die Datei ist beschädigt"
    if not info["video"]:
        return "Nur Ton, kein Bild" if info["ton"] else "Kein Bild darin"
    if k in ("encv", "drmi") or info["tags"].get("encryption"):
        return "Die Datei ist verschlüsselt (Kopierschutz)"
    if info["dolby"] == 5:
        return "Dolby Vision Profil 5 kommt ohne Spezialprogramm in falschen Farben (grün und lila), bitte ohne Dolby Vision ausgeben"
    if not info["lesbar"]:
        x = info["codec"] if info["codec"] not in (None, "none", "unknown") else k if re.fullmatch(r"[\w ]{4}", k) else "unbekannt"
        return f"Das Bildformat {({'apv': 'APV', 'vvc': 'H.266 (VVC)', 'prores_raw': 'ProRes RAW'}).get(x, x)} kann dieses FFmpeg nicht lesen, {WANDELN}"
    if not info["breite"] or not info["hoehe"]:
        return "Die Datei ist beschädigt, die Bildgröße fehlt"
    if info["dauer"] < .5:
        return "Kürzer als eine halbe Sekunde oder ohne Längenangabe"
    return None


def ende(projekt, pfad, info):
    """Bis zu welcher Sekunde wirklich Bilder da sind. Halb kopierte Dateien versprechen im Kopf mehr. Einmal gemessen, dann gemerkt."""
    art = info["behaelter"]
    if "mov" not in art and "matroska" not in art:
        return info["dauer"]
    ablage, k = projekt.pfad("cache", "laengen.json"), _abdruck(pfad)
    try:
        merk = json.loads(ablage.read_text(encoding="utf-8"))
        if k in merk:
            return min(info["dauer"], float(merk[k])) if merk[k] else info["dauer"]
    except (OSError, ValueError, TypeError):
        merk = {}
    echt = None
    try:
        import av
        with av.open(str(pfad)) as f:
            s = f.streams.video[0]
            if "mov" in art:
                groesse = pfad.stat().st_size
                e = [x for x in s.index_entries]
                gut = [x.timestamp for x in e if x.pos + x.size <= groesse]
                if len(gut) < len(e):
                    echt = max(0.0, float((max(gut) - e[0].timestamp) * s.time_base)) if gut else 0.0
            else:
                f.seek(round(max(0, info["dauer"] - 1) * 1e6))
                letzte = max((float(p.pts * s.time_base) for p in f.demux(s) if p.pts is not None), default=0)
                if letzte < info["dauer"] - 1.5:
                    echt = letzte
    except Exception:       # im Zweifel gilt, was im Kopf steht
        echt = None
    if echt == 0.0:
        echt = .001
    merk = merk if isinstance(merk, dict) else {}
    merk[k] = echt
    schreibe_json(ablage, merk)
    return info["dauer"] if echt is None else min(info["dauer"], echt)


def kleine_kopie(pfad, alle):
    """GoPro und DJI legen neben jedes Video eine kleine Vorschau (LRV). Gibt es das große Video, ist sie überflüssig."""
    n = re.sub(r"\D", "", pfad.stem)
    return any(x.suffix.lower() in (".mp4", ".mov") and x.parent == pfad.parent and re.sub(r"\D", "", x.stem) == n for x in alle)


# --- Fotos ------------------------------------------------------------------------------------------------
FOTO_S, FOTO_BREIT = 8, 2400


def _foto_lesen(pfad):
    """(RGB-Bild, Angaben wie bei Videos)"""
    from PIL import Image, ImageCms, ImageOps
    if pfad.suffix.lower() in (".heic", ".heif"):
        import pillow_heif
        pillow_heif.register_heif_opener()
    with Image.open(pfad) as b:
        x, tags = b.getexif(), {}
        d, g = x.get_ifd(0x8769), x.get_ifd(0x8825)
        if d.get(36867):
            tags["foto_zeit"] = str(d[36867]) + str(d.get(36881) or "")
        try:
            grad = lambda k: sum(float(z) / 60 ** i for i, z in enumerate(g[k]))
            tags["foto_ort"] = f"{'-' if g[1] == 'S' else '+'}{grad(2):.6f}{'-' if g[3] == 'W' else '+'}{grad(4):.6f}/"
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            pass
        tags.update({k: str(x[n]).strip("\0 ") for k, n in (("make", 271), ("model", 272)) if x.get(n)})
        icc = b.info.get("icc_profile")
        b.draft("RGB", (FOTO_BREIT, FOTO_BREIT))
        b = ImageOps.exif_transpose(b)
        if b.mode in ("RGBA", "LA", "P"):
            b = b.convert("RGBA")
            b = Image.alpha_composite(Image.new("RGBA", b.size, "black"), b)
        if icc and b.mode == "RGB":
            try:
                import io
                b = ImageCms.profileToProfile(b, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"))
            except (ImageCms.PyCMSError, OSError):
                pass
        return np.asarray(b.convert("RGB")), tags


def foto_clip(projekt, pfad, fps):
    """Macht aus einem Foto einmalig einen ruhigen Clip mit leichter Fahrt. (Videodatei, Angaben aus dem Foto)"""
    ziel = _foto_ziel(projekt, pfad, fps)
    k = ziel.stem.split("_")[0]
    angaben = ziel.with_suffix(".json")
    if ziel.exists() and ziel.stat().st_size and angaben.exists():
        try:
            return ziel, json.loads(angaben.read_text(encoding="utf-8"))
        except ValueError:
            pass
    bild, tags = _foto_lesen(pfad)
    h, b = bild.shape[:2]
    f = min(1, FOTO_BREIT / max(b, h))
    zb, zh = max(16, round(b * f / 2) * 2), max(16, round(h * f / 2) * 2)
    bild = cv2.resize(bild, (zb, zh), interpolation=cv2.INTER_AREA)
    n, rein = FOTO_S * fps, int(k, 16) % 2
    tmp = ziel.with_name("tmp_" + ziel.name)
    # Bild für Bild auf Bruchteile von Bildpunkten genau, sonst zittert die langsame Fahrt
    p = subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-nostdin",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{zb}x{zh}",
            "-r",
            str(fps),
            "-i",
            "pipe:0",
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "12",
            "-g",
            str(fps),
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            str(tmp),
        ],
        stdin=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:
        for i in range(n):          # bricht etwas ab, bleibt weder FFmpeg noch ein halber Clip zurück
            z = 1 + .06 * (i / (n - 1) if rein else 1 - i / (n - 1))
            m = np.array([[z, 0, (1 - z) * (zb - 1) / 2], [0, z, (1 - z) * (zh - 1) / 2]])
            p.stdin.write(cv2.warpAffine(bild, m, (zb, zh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).tobytes())
    except BrokenPipeError:
        pass
    except BaseException:
        p.kill()
        p.communicate()
        tmp.unlink(missing_ok=True)
        raise
    p.communicate()
    if p.returncode:
        tmp.unlink(missing_ok=True)
        raise ValueError("Umwandlung fehlgeschlagen")
    fest(tmp)
    tmp.replace(ziel)
    schreibe_json(angaben, tags)
    return ziel, tags


def fotos(projekt, fps, melde=print):
    """[(Foto, Videodatei, Angaben)], Probleme"""
    aus, probleme = [], []
    for p in projekt.bilder():
        try:
            if not _foto_ziel(projekt, p, fps).exists():
                melde(f"Bereite Foto {projekt.rel(p)} vor ...")
            aus.append((p, *foto_clip(projekt, p, fps)))
        except ImportError:
            probleme.append(f"{projekt.rel(p)}: HEIC-Fotos brauchen ein Zusatzpaket (pip install pillow-heif), übersprungen")
        except Exception:       # beschädigte Bilder werfen je nach Format alles Mögliche
            probleme.append(f"{projekt.rel(p)}: Das Foto ist nicht lesbar, übersprungen")
    return aus, probleme
