"""Austausch mit Schnittprogrammen: XML für Premiere, OTIO für Resolve und Kdenlive, EDL für alles andere. Was kein Format mitnimmt, steht als Marke an der Szene.

Schnittprogramme zählen in einer Datei ab dem Timecode, den die Kamera hineingeschrieben hat, nicht ab null. Fehlt er in OTIO oder EDL,
zeigt das Programm falsche Stellen oder eine leere Timeline.
"""
import hashlib
import json
import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import opentimelineio as otio

from . import MonkFehler, fassung, kapitel
from . import effekte as ef, gestaltung as g

RT, TR = otio.opentime.RationalTime, otio.opentime.TimeRange
RATEN = (23.976, 24, 25, 29.97, 30, 47.952, 48, 50, 59.94, 60, 100, 119.88, 120, 200, 239.76, 240)


# --- Zeiten --------------------------------------------------------------------------------------
def rate(fps):
    """Gemessene Bildrate -> übliche Bildrate. Handys schwanken um ein paar Hundertstel."""
    nah = min(RATEN, key=lambda x: abs(x - fps))
    return nah if abs(nah - fps) < .01 * fps else max(1, round(fps))


def _basis(r):
    """(ganze Zahl, NTSC?), wie es im XML steht"""
    return round(r), abs(r - round(r)) > .01


def bildnummer(tc, r):
    """„14:23:10:00“ -> Bilder seit Mitternacht. Mit Strichpunkt lässt die Zählung jede Minute Nummern aus (Drop Frame)."""
    try:
        h, m, s, f = (int(x) for x in tc.replace(";", ":").replace(".", ":").split(":"))
    except (ValueError, AttributeError):
        return 0
    b, aus = round(r), 0
    if ";" in tc:
        aus = round(b / 15) * (60 * h + m - (60 * h + m) // 10)
    return (3600 * h + 60 * m + s) * b + f - aus


def als_tc(n, r, drop=False):
    """Umkehrung von bildnummer"""
    b, n = round(r), max(0, round(n))
    if drop:
        weg = round(b / 15)
        d, rest = divmod(n, b * 600 - 9 * weg)
        n += 9 * weg * d + (weg * ((rest - weg) // (b * 60 - weg)) if rest >= weg else 0)
    return f"{n // b // 3600 % 24:02}:{n // b // 60 % 60:02}:{n // b % 60:02}{';' if drop else ':'}{n % b:02}"


class _Quelle:
    """Was ein Schnittprogramm über eine Datei wissen muss"""
    def __init__(self, pfad, info, fps, kanaele=2):
        self.pfad, self.info, self.name = pfad, info, pfad.name
        self.bild = bool(info.get("video"))
        self.rate = rate(info["fps"]) if self.bild and info.get("fps") else fps
        tc = (info.get("tags") or {}).get("timecode") or ""
        self.tc = tc if self.bild and bildnummer(tc, self.rate) else "00:00:00:00"
        self.start = bildnummer(self.tc, self.rate)         # Nummer des ersten Bildes
        self.kanaele = kanaele


def _kanaele(pfad, tonspur):
    from .ff import lauf
    r = lauf(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=channels", "-of", "json", str(pfad)], text=True)
    ton = [s.get("channels") or 2 for s in json.loads(r.stdout or "{}").get("streams", [])]
    return ton[min(tonspur, len(ton) - 1)] if ton else 2


# --- Der Schnitt, unabhängig vom Format ----------------------------------------------------------
def _tempo(s, c, fps):
    """Gleichmäßige Zeitlupe und Zeitraffer kommen mit, alles andere ist Handarbeit"""
    return ef.bedarf(s["effekt"], c.info["fps"], fps) if s.get("effekt") in ("zeitlupe", "zeitraffer") else 1.0


def _aufbau(projekt, plan, clips):
    """[(Quelle, Szene, Tempo, Bilder der Überblendung davor)], [(Name, [(Quelle, von, bis, ab_s, Tempo)])] für Bild und Tonspuren"""
    from . import rendern
    from .ff import sonde
    fps, nach, quellen = plan["fps"], {c.name: c for c in clips}, {}

    def quelle(name, clip=None):
        if name not in quellen:
            pfad = clip.pfad if clip else projekt.wurzel / name          # Fotos liegen als kleiner Film im Zwischenspeicher
            info = clip.info if clip else sonde(pfad) or {"dauer": plan["bilder"] / fps + 1, "ton": True}
            quellen[name] = _Quelle(pfad, info, fps, _kanaele(pfad, info.get("tonspur") or 0))
        return quellen[name]
    bild, ton = [], []
    for i, s in enumerate(plan["plaetze"]):
        c = nach[s["quelle"]]
        q, k = quelle(c.name, c), rendern._blendlaenge(plan, i)
        bild.append((q, s, _tempo(s, c, fps), k))
        if s.get("originalton") and c.info.get("ton"):
            von, bis, ab, art = s["von"], s["bis"], s["ab_s"], plan["auftrag"].get("tonschnitt") or ""
            if "J" in art and von:
                v = min(round(rendern.VERSATZ_S * fps), int(ab * fps), von)
                von, ab = von - v, ab - v / fps
            if "L" in art and bis < plan["bilder"]:
                bis = min(plan["bilder"], bis + round(rendern.VERSATZ_S * fps), von + int((c.info["dauer"] - ab) * fps))
            ton.append((q, von, bis, ab, 1.0))
    # Was sich überlappt (J- und L-Schnitt), kommt abwechselnd auf zwei Spuren
    spuren = [("Originalton", ton)] if all(a[2] <= b[1] for a, b in zip(ton, ton[1:])) else [("Originalton 1", ton[::2]), ("Originalton 2", ton[1::2])]
    if plan["auftrag"].get("sprecher") and (projekt.wurzel / plan["auftrag"]["sprecher"]).is_file():
        q, a = quelle(plan["auftrag"]["sprecher"]), round(fps / 2)
        spuren.append(("Sprecher", [(q, a, min(plan["bilder"], a + int(q.info["dauer"] * fps)), 0.0, 1.0)]))
    if plan["musik"].get("datei"):
        q = quelle(plan["musik"]["datei"])
        ende = min(plan["bilder"], int((q.info["dauer"] - plan["musik"]["ab_s"]) * fps))
        spuren.append(("Musik", [(q, 0, ende, plan["musik"]["ab_s"], 1.0)]))
    return bild, [(n, x) for n, x in spuren if x]


def _titel(projekt, plan):
    """[[(Quelle, von, bis, Text)] je Spur]: Titel, Kapitel, Namen und Abspann als kleine durchsichtige Filme, genau wie im fertigen Video. Was sich überschneidet, kommt auf eine eigene Spur."""
    from . import titel
    from .ff import ffmpeg, sonde
    fps, (b, h), au = plan["fps"], plan["groesse"], plan["auftrag"]
    still = {**plan, "hinweise": []}            # die Hinweise dazu standen schon beim Rendern da
    spuren, ort = [], projekt.pfad("export", "titel", "x").parent
    text = {"titel": au.get("titel"), "abspann": au.get("abspann"), **{f"kapitel{k['nr']}": k["titel"] for k in kapitel.liste(plan)},
            **{f"name{s['nr']}": ", ".join(x for x in s["name"] if x) for s in plan["plaetze"] if s.get("name")}}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        logo_da = titel.logo(plan, projekt.beigabe(au["logo"], "Logo", "--logo aus"), tmp, b, h)[1] if au.get("logo") else None
        eigene = projekt.beigabe(au["schrift"], "Schriftdatei", "--schrift aus") if au.get("schrift") else None
        for rolle, png, x, y, ab, zu, ein in sorted(titel.schilder(still, b, h, eigene, logo_da), key=lambda t: t[4]):
            von, bis = round(ab * fps), min(plan["bilder"], round(zu * fps))
            n = bis - von
            if n < 2:
                continue
            kennung = hashlib.sha256(repr((png.size, x, y, n, fps, b, h, ein)).encode() + png.tobytes()).hexdigest()[:10]
            datei = ort / f"{rolle}_{kennung}.mov"
            if not datei.is_file():
                links, oben = max(0, -x), max(0, -y)            # der weiche Schatten kann über den Rand hinausgehen
                png.crop((links, oben, min(png.width, b - x), min(png.height, h - y))).save(tmp / "t.png")
                aus, d = min(g.BLENDE_AUS, n / fps / 2), n / fps
                ffmpeg("-v", "error", "-loop", 1, "-framerate", fps, "-i", tmp / "t.png", "-filter_complex",
                       f"[0:v]format=rgba,fade=t=in:st=0:d={min(ein, d / 2):.3f}:alpha=1,fade=t=out:st={d - aus:.3f}:d={aus:.3f}:alpha=1,"
                       f"pad={b}:{h}:{x + links}:{y + oben}:color=black@0,format=yuva444p10le[v]",
                       "-map", "[v]", "-frames:v", n, "-c:v", "prores_ks", "-profile:v", "4444", "-alpha_bits", 8, "-qscale:v", 9, tmp / "t.mov")
                neben = ort / f"tmp_{os.getpid()}_{datei.name}"          # erst ganz ablegen, dann umbenennen: Ein halber Film gälte sonst beim nächsten Mal als fertig
                shutil.move(tmp / "t.mov", neben)
                neben.replace(datei)
            q = (_Quelle(datei, sonde(datei), fps), von, bis, text.get(rolle) or rolle)
            if frei := next((s for s in spuren if s[-1][2] <= von), None):
                frei.append(q)
            else:
                spuren.append([q])
    return spuren


# --- XML für Premiere ----------------------------------------------------------------------------
def _e(eltern, name, text=None, **attr):
    x = ET.SubElement(eltern, name, attr)
    if text is not None:
        x.text = str(text).upper() if isinstance(text, bool) else str(text)
    return x


def _rate(eltern, r):
    x, (basis, ntsc) = _e(eltern, "rate"), _basis(r)
    _e(x, "timebase", basis)
    _e(x, "ntsc", ntsc)


def _effekt(clip, name, kennung, **werte):
    x = _e(_e(clip, "filter"), "effect")
    _e(x, "name", name)
    _e(x, "effectid", kennung)
    _e(x, "effectcategory", "motion")
    _e(x, "effecttype", "motion")
    _e(x, "mediatype", "video")
    for k, w in werte.items():
        p = _e(x, "parameter")
        _e(p, "parameterid", k)
        _e(p, "name", k)
        if isinstance(w, tuple):
            v = _e(p, "value")
            _e(v, "horiz", f"{w[0]:.6f}")
            _e(v, "vert", f"{w[1]:.6f}")
        else:
            _e(p, "value", w if isinstance(w, bool) else f"{w:.4f}".rstrip("0").rstrip("."))


class _Xml:
    def __init__(self, plan):
        self.plan, self.fps, self.dateien, self.nr = plan, plan["fps"], {}, 0

    def datei(self, clip, q, dauer=None):
        """Die volle Beschreibung steht nur beim ersten Mal, danach reicht die Kennung"""
        neu = q.pfad not in self.dateien
        x = _e(clip, "file", id=self.dateien.setdefault(q.pfad, f"datei-{len(self.dateien) + 1}"))
        if not neu:
            return
        _e(x, "name", q.name)
        _e(x, "pathurl", q.pfad.as_uri())
        _rate(x, q.rate)
        _e(x, "duration", dauer or max(1, int(q.info["dauer"] * q.rate)))
        tc = _e(x, "timecode")
        _rate(tc, q.rate)
        _e(tc, "string", q.tc)
        _e(tc, "frame", q.start)
        _e(tc, "displayformat", "DF" if ";" in q.tc else "NDF")
        m = _e(x, "media")
        if q.bild:
            sc = _e(_e(m, "video"), "samplecharacteristics")
            _rate(sc, q.rate)
            _e(sc, "width", q.info["breite"])
            _e(sc, "height", q.info["hoehe"])
        if q.info.get("ton"):
            a = _e(m, "audio")
            sc = _e(a, "samplecharacteristics")
            _e(sc, "depth", 16)
            _e(sc, "samplerate", 48000)
            _e(a, "channelcount", q.kanaele)

    def clip(self, spur, q, von, bis, ab_s, tempo, start=None, ende=None, vor=0, nach=0):
        """in und out zählen im Takt der Timeline, bei Zeitlupe schon verlangsamt: So schreibt es Premiere selbst."""
        self.nr += 1
        x = _e(spur, "clipitem", id=f"clip-{self.nr}")
        _e(x, "name", q.name)
        _e(x, "enabled", True)
        _e(x, "duration", max(1, int(q.info["dauer"] * self.fps / tempo)))
        _rate(x, self.fps)
        _e(x, "start", von if start is None else start)
        _e(x, "end", bis if ende is None else ende)
        rein = round(ab_s * self.fps / tempo)
        _e(x, "in", rein - vor)
        _e(x, "out", rein + bis - von + nach)
        self.datei(x, q)
        return x

    def bildspur(self, video, bild):
        spur, b, h = _e(video, "track"), *self.plan["groesse"]
        for i, (q, s, tempo, k) in enumerate(bild):
            danach = bild[i + 1][3] if i + 1 < len(bild) else 0
            if k:       # monk blendet nach dem Schnitt: Die alte Szene läuft so lange weiter
                t = _e(spur, "transitionitem")
                _e(t, "start", s["von"])
                _e(t, "end", s["von"] + k)
                _e(t, "alignment", "start")
                _rate(t, self.fps)
                f = _e(t, "effect")
                for a, w in (("name", "Cross Dissolve"), ("effectid", "Cross Dissolve"), ("effectcategory", "Dissolve"), ("effecttype", "transition"), ("mediatype", "video"),
                             ("wipecode", 0), ("wipeaccuracy", 100), ("startratio", 0), ("endratio", 1), ("reverse", False)):         # ohne 0 bis 1 spielt Resolve sie nicht ab
                    _e(f, a, w)
            x = self.clip(spur, q, s["von"], s["bis"], s["ab_s"], tempo, start=-1 if k else None, ende=-1 if danach else None, nach=danach)
            if tempo != 1:
                _effekt(x, "Time Remap", "timeremap", variablespeed=0, speed=100 * tempo, reverse=False, frameblending=False)
            qb, qh = q.info["breite"], q.info["hoehe"]
            ganz = b / h > 1.2 and qb / max(1, qh) < .9 or s.get("ganz")
            nah = 1 if ganz else min(1.5, max(1.0, float(s.get("nah") or 1)))
            mal = (min if ganz else max)(b / qb, h / qh) * nah
            lage = .5 if ganz else min(1, max(0, float(s.get("ausschnitt", .5))))
            mitte = (qb * mal - b) * (.5 - lage) / qb, (qh * mal - h) * (.5 - (.35 if nah > 1 else .5)) / qh        # gemessen an der Größe der Quelle
            if abs(mal - 1) > .001 or any(abs(m) > .0005 for m in mitte):
                _effekt(x, "Basic Motion", "basic", scale=100 * mal, center=mitte)
            _e(_e(x, "comments"), "mastercomment1", s["grund"])

    def titelspur(self, video, stuecke):
        spur = _e(video, "track")
        for q, von, bis, text in stuecke:
            x = self.clip(spur, q, von, bis, 0.0, 1.0)
            x.find("name").text = text
            _e(x, "alphatype", "straight")

    def tonspuren(self, audio, name, stuecke):
        """Ein Spurpaar für links und rechts, damit beide Seiten ankommen"""
        paare = []
        for kanal in range(1, 1 + max(min(2, q.kanaele) for q, *_ in stuecke)):
            spur = _e(audio, "track", currentExplodedTrackIndex=str(kanal - 1), totalExplodedTrackCount="2", premiereTrackType="Stereo")
            reihe = []
            for q, von, bis, ab, tempo in stuecke:
                if kanal <= q.kanaele:
                    x = self.clip(spur, q, von, bis, ab, tempo)
                    st = _e(x, "sourcetrack")
                    _e(st, "mediatype", "audio")
                    _e(st, "trackindex", kanal)
                    reihe.append((von, x))
            _e(spur, "outputchannelindex", kanal)
            paare.append(reihe)
        if len(paare) == 2:         # links und rechts gehören zusammen
            for von, x in paare[0]:
                for v, y in paare[1]:
                    if v == von:
                        for ziel in (x, y):
                            for z in (x, y):
                                _e(_e(ziel, "link"), "linkclipref", z.get("id"))


def _xml(ziel, plan, bild, schrift, ton, hand):
    fps, (b, h) = plan["fps"], plan["groesse"]
    wurzel, bau = ET.Element("xmeml", version="4"), _Xml(plan)
    seq = _e(wurzel, "sequence", id="monk")
    _e(seq, "name", f"autovideoMONK v{plan['version']}")
    _e(seq, "duration", plan["bilder"])
    _rate(seq, fps)
    tc = _e(seq, "timecode")
    _rate(tc, fps)
    for a, w in (("string", "00:00:00:00"), ("frame", 0), ("displayformat", "NDF")):
        _e(tc, a, w)
    medien = _e(seq, "media")
    video = _e(medien, "video")
    sc = _e(_e(video, "format"), "samplecharacteristics")
    _rate(sc, fps)
    for a, w in (("width", b), ("height", h), ("anamorphic", False), ("pixelaspectratio", "square"), ("fielddominance", "none")):
        _e(sc, a, w)
    bau.bildspur(video, bild)
    for stuecke in schrift:
        bau.titelspur(video, stuecke)
    audio = _e(medien, "audio")
    _e(audio, "numOutputChannels", 2)
    for name, stuecke in ton:
        bau.tonspuren(audio, name, stuecke)
    for s in plan["plaetze"]:
        if s["nr"] in hand:
            m = _e(seq, "marker")
            for a, w in (("name", "Von Hand"), ("comment", hand[s["nr"]]), ("in", s["von"]), ("out", -1)):
                _e(m, a, w)
    for k in kapitel.liste(plan):
        m = _e(seq, "marker")
        for a, w in (("name", k["titel"]), ("comment", f"Kapitel {k['nr']}"), ("in", round(k["von_s"] * fps)), ("out", -1)):
            _e(m, a, w)
    ET.indent(wurzel, " ")
    ziel.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + ET.tostring(wurzel, "unicode") + "\n", encoding="utf-8")
    return ziel


# --- OTIO für Resolve und Kdenlive ---------------------------------------------------------------
def _otio(ziel, plan, bild, schrift, ton, hand):
    fps, S = plan["fps"], otio.schema
    tl = S.Timeline(f"autovideoMONK v{plan['version']}", global_start_time=RT(0, fps))
    tl.metadata["monk"] = {"version": plan["version"]}

    def clip(name, q, von, bis, ab_s, tempo, **mehr):
        r = float(q.rate)          # der Pfad steht nackt da, so schreibt es Resolve selbst
        ref = S.ExternalReference(str(q.pfad), TR(RT(q.start, r), RT(max(1, int(q.info["dauer"] * r)), r)))
        ref.name = q.name
        x = S.Clip(name, ref, TR(RT(q.start + round(ab_s * r), r), RT((bis - von) / fps * r, r)), metadata={"monk": mehr})
        if tempo != 1:
            x.effects.append(S.LinearTimeWarp(name="Tempo", time_scalar=tempo))
        return x
    for k in kapitel.liste(plan):
        tl.tracks.markers.append(S.Marker(k["titel"], TR(RT(round(k["von_s"] * fps), fps), RT(1, fps)), "GREEN", metadata={"monk": {"kapitel": k["nr"]}}))
    v = S.Track(name="Video 1", kind="Video")
    for q, s, tempo, k in bild:
        if k:
            v.append(S.Transition("Cross Dissolve", S.TransitionTypes.SMPTE_Dissolve, in_offset=RT(0, fps), out_offset=RT(k, fps)))
        x = clip(q.name, q, s["von"], s["bis"], s["ab_s"], tempo, nr=s["nr"], grund=s["grund"], stufe=s["stufe"])
        if s["nr"] in hand:
            x.markers.append(S.Marker("Von Hand", TR(x.source_range.start_time, RT(1, x.source_range.start_time.rate)), "YELLOW", metadata={"monk": {"text": hand[s["nr"]]}}))
        v.append(x)
    tl.tracks.append(v)

    def reihe(spur, stuecke):
        pos = 0
        for name, q, von, bis, ab, tempo in stuecke:
            if von > pos:
                spur.append(S.Gap(source_range=TR(RT(0, fps), RT(von - pos, fps))))
            spur.append(clip(name, q, von, bis, ab, tempo))
            pos = bis
        tl.tracks.append(spur)
    for i, stuecke in enumerate(schrift, 2):
        reihe(S.Track(name=f"Video {i}", kind="Video", metadata={"monk": {"name": "Titel"}}), [(text, q, von, bis, 0.0, 1.0) for q, von, bis, text in stuecke])
    for i, (name, stuecke) in enumerate(ton, 1):         # Resolve ist bei Spurnamen eigen
        reihe(S.Track(name=f"Audio {i}", kind="Audio", metadata={"monk": {"name": name}}), [(q.name, q, *x) for q, *x in stuecke])
    otio.adapters.write_to_file(tl, str(ziel))
    return ziel


# --- EDL -----------------------------------------------------------------------------------------
def _edl(ziel, plan, bild):
    """EDL (CMX 3600), die Schnittliste, die wirklich jedes Programm liest. Nur die Szenen, ohne Titel, harte Schnitte und gleichmäßiges Tempo, mehr kennt das Format nicht."""
    fps = plan["fps"]
    # Bei 50 und 60 Bildern reicht die Zählung im Format trotzdem: zwei Stellen, 00 bis 59
    z = [f"TITLE: autovideoMONK v{plan['version']}", "FCM: NON-DROP FRAME", ""]
    for i, (q, s, tempo, _) in enumerate(bild, 1):
        n = s["bis"] - s["von"]
        # Stunden, Minuten und Sekunden so, wie sie in der Datei stehen. Nur die Bilder dahinter zählen im Takt der Timeline
        *hms, f = als_tc(q.start + round(s["ab_s"] * q.rate), q.rate, ";" in q.tc).replace(";", ":").split(":")
        ab = bildnummer(":".join(hms) + ":00", fps) + min(fps - 1, round(int(f) * fps / round(q.rate)))
        # auch bei Zeitlupe gleich lang: Das Tempo steht in der Zeile darunter, Resolve rechnet es selbst ein
        z += [f"{i:03}  AX       V     C        {als_tc(ab, fps)} {als_tc(ab + n, fps)} {als_tc(s['von'], fps)} {als_tc(s['bis'], fps)}"]
        z += [f"M2   AX       {fps * tempo:05.1f}                {als_tc(ab, fps)}"] if tempo != 1 else []
        z += [f"* FROM CLIP NAME: {q.name}".replace("\n", " "), ""]
    ziel.write_text("\n".join(z), encoding="utf-8")
    return ziel


_EFFEKTE = {"rampe": "Tempo-Rampe", "rueckwaerts": "Clip rückwärts laufen lassen", "standbild": "Bild einfrieren",
            "haltebild": "Bild nach gut der Hälfte anhalten", "blitz": "kurzer weißer Blitz am Anfang"}


def _handarbeit(s):
    """Was an dieser Szene kein Austauschformat zuverlässig mitnimmt"""
    was = [_EFFEKTE[s["effekt"]]] if s.get("effekt") in _EFFEKTE else []
    if s["uebergang"] not in ("schnitt", "weich"):
        # Die Programme nennen ihre Übergänge verschieden. Eine weiche Blende verstehen alle, also steht sie an der richtigen Stelle und in der richtigen Länge
        name = fassung.BLENDE.get(s["uebergang"]) or ef.UEBERGANG.get(s["uebergang"], [[s["uebergang"]]])[0][-1]
        was.append(f"Übergang davor: {name[:1].upper() + name[1:]}, hier vorläufig eine weiche Blende")
    if s.get("dazu"):
        was.append("zweites Bild dazu: " + ", ".join(t["quelle"] for t in s["dazu"]["teile"]))
    if s.get("hinten"):
        was.append("grüne Wand ersetzen durch: " + (s["hinten"].get("quelle") or s["hinten"].get("bild") or s["hinten"]["farbe"]))
    if s.get("wandert"):
        was.append("Ausschnitt läuft mit")
    if s.get("kurve"):
        was.append("Farben ans Vorbild angleichen")
    if s.get("filter"):
        was.append("Look: " + ", ".join(f[0] for f in s["filter"]))
    return ", ".join(was + ["beruhigen"] * bool(s.get("stabil")))


def exportiere(projekt, plan, clips, titel=True):
    """titel=False für die Vorschau: Die Titelfilme zu rechnen dauert je Titel ein paar Sekunden, dafür steht dann eine Marke da."""
    name = f"schnitt_v{plan['version']:03}"
    schrift = _titel(projekt, plan) if titel else []
    ort, (bild, ton), szenen, hand = projekt.pfad("export", name).parent, _aufbau(projekt, plan, clips), plan["plaetze"], {}
    for s in szenen:
        texte = [] if titel else [f"{was}: {plan['auftrag'][k]}" for k, was, x in (("titel", "Titel", szenen[0]), ("abspann", "Abspann", szenen[-1])) if x is s and plan["auftrag"].get(k)]
        texte += [] if titel or not s.get("name") else ["Name im Bild: " + ", ".join(x for x in s["name"] if x)]
        if w := ", ".join([*texte, *filter(None, [_handarbeit(s)])]):
            hand[s["nr"]] = w
    return [_otio(ort / f"{name}.otio", plan, bild, schrift, ton, hand), _xml(ort / f"{name}.xml", plan, bild, schrift, ton, hand), _edl(ort / f"{name}.edl", plan, bild)]


def laengen(pfad, fps):
    """Szenenlängen der ersten Videospur in Bildern, als (start, laenge)."""
    try:
        tl = otio.adapters.read_from_file(str(pfad), **({"rate": fps} if str(pfad).lower().endswith(".edl") else {}))
    except Exception as f:
        raise MonkFehler(f"Timeline nicht lesbar: {pfad} ({type(f).__name__})")
    spur = next((t for t in tl.tracks if t.kind == "Video" and len(t)), None)
    if spur is None:
        raise MonkFehler("Die Timeline enthält keine Videospur mit Clips.")
    aus, pos = [], 0
    for c in spur:
        if isinstance(c, otio.schema.Transition):
            continue
        n = round(c.duration().rescaled_to(fps).value)
        if isinstance(c, otio.schema.Clip):
            aus.append((pos, n))
        pos += n
    return aus
