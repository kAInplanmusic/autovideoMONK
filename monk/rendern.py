"""Rendern: jede Szene einzeln mit exakter Bildzahl, Ton getrennt samplegenau gemischt, am Ende ein Zusammenbau.

Bild und Ton entstehen getrennt und werden nur über Bildnummern verbunden. Dadurch kann sich kein Versatz aufsummieren.
Unveränderte Szenen kommen beim nächsten Rendern aus dem Cache.
"""
import hashlib
import json
import os
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

from . import MonkFehler, kapitel
from . import effekte as ef
from . import gestaltung as g
from . import wissen
from . import titel
from . import farbe, klang, kopien, zusammen
from .ff import Restzeit, ffmpeg, ffmpeg_mit_stand, filter_da, hardware, hdr_filter, kodierer, option_da, rauschfilter_verzug, xfades
from .musik import lade
from .projekt import fest

SR = 48000

# Ausgabeziele: Endung, Bildkodierung, Tonkodierung, benötigter Kodierer
ZIELE = {
    "standard": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", 14, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "320k"], "libx264"),      # beste Qualität, Größe egal
    "ausgewogen": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", 18, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "256k"], "libx264"),
    "schnell": ("mp4", ["-c:v", "libx264", "-preset", "veryfast", "-crf", 20, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "256k"], "libx264"),
    "youtube": ("mp4", ["-c:v", "libx264", "-preset", "slow", "-crf", 15, "-bf", 2, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "384k"], "libx264"),
    "social": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-b:v", "8M", "-maxrate", "10M", "-bufsize", "16M", "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "192k"], "libx264"),
    "klein": ("mp4", ["-c:v", "libx264", "-preset", "slow", "-crf", 27, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "128k"], "libx264"),
    "h265": ("mp4", ["-c:v", "libx265", "-preset", "medium", "-crf", 21, "-tag:v", "hvc1", "-pix_fmt", "yuv420p", "-x265-params", "log-level=error"], ["-c:a", "aac", "-b:a", "256k"], "libx265"),
    "av1": ("mp4", ["-c:v", "libsvtav1", "-preset", 7, "-crf", 30, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "256k"], "libsvtav1"),
    "web": ("webm", ["-c:v", "libvpx-vp9", "-crf", 31, "-b:v", 0, "-row-mt", 1, "-deadline", "good", "-cpu-used", 3, "-pix_fmt", "yuv420p"], ["-c:a", "libopus", "-b:a", "128k"], "libvpx-vp9"),
    "prores": ("mov", ["-c:v", "prores_ks", "-profile:v", 3, "-vendor", "apl0", "-pix_fmt", "yuv422p10le"], ["-c:a", "pcm_s24le"], "prores_ks"),
    "archiv": ("mkv", ["-c:v", "ffv1", "-level", 3, "-g", 1, "-slicecrc", 1, "-pix_fmt", "yuv420p"], ["-c:a", "pcm_s24le"], "ffv1"),
}
DECKEL = {"ausgewogen": 20, "schnell": 25, "klein": 5}       # höchstens so viele Mbit/s bei Full HD
FEIN = ("standard", "youtube", "prores", "archiv")          # Zwischenbilder fast verlustfrei, sorgfältiger verkleinert
SANFT = "equalizer=f=3200:t=o:w=1.6:g=-5,treble=g=-2.5:f=7500,acompressor=threshold=-24dB:ratio=2.2:attack=12:release=220"          # nimmt der Stimme die Schärfe
STIMME = "highpass=f=85,acompressor=threshold=-22dB:ratio=3:attack=8:release=160,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=250:t=q:w=1:g=-2"
UNGENAU = ("mpegts", "mpeg", "flv", "asf")
VERSATZ_S = .5      # so weit ragt der Ton bei J- und L-Cut über den Bildschnitt


def _anlauf(c, ab):
    """MTS und MPG springen ungenau, manchmal hinter das Ziel. Dort etwas früher anfangen. Der Inhalt zählt, nicht die Endung."""
    return min(ab, 2.0) if c.info.get("behaelter") in UNGENAU or c.pfad.suffix.lower() in (".mts", ".m2ts", ".mpg", ".mpeg") else 0.0


def _ab(c, ab, vor=()):
    """(Eingang, Zeitfilter) für die Bilder ab einer Zeit: 0 ist genau ab. Frühere Bilder laufen mit Zeiten unter null mit. So steht
    bei schwankender Bildrate am Anfang das Bild, das dort wirklich zu sehen war, und nicht das nächste. Gerechnet wird mit den
    Zeiten aus der Datei (-copyts), weil FFmpeg sie beim Springen je nach Version und Spur verschieden verrückt."""
    return [*vor, "-noaccurate_seek", "-ss", f"{ab - _anlauf(c, ab):.6f}", "-i", c.pfad], f"setpts=PTS-{c.info.get('start', 0) + ab:.6f}/TB,"


def _blendlaenge(plan, i):
    """So viele Bilder blendet Szene i (ab 0 gezählt) aus der vorigen heraus"""
    s = plan["plaetze"][i] if 0 < i < len(plan["plaetze"]) else None
    if s is None or s["uebergang"] not in ef.UEBERGANG:
        return 0
    k = min(max(2, round(ef.UEBERGANG[s["uebergang"]][1] * plan["fps"])), (s["bis"] - s["von"]) // 2)
    return k if k >= 2 else 0


def _beruhigt(c, ab, s, n, fps, hw, ordner, datei="weg.trf"):
    """Erster Durchgang fürs Beruhigen: misst die Bewegung der Kamera an genau den Bildern, die später gezeigt werden. Liefert den Filter für den zweiten."""
    if not (filter_da("vidstabdetect") and filter_da("vidstabtransform")):
        raise MonkFehler("Zum Beruhigen fehlt deinem FFmpeg der Teil „vidstab“. Das FFmpeg aus Ubuntu hat ihn: sudo apt install ffmpeg")
    d = n / fps
    vor, _ = ef.zeitfilter(s.get("effekt"), d, fps, c.info["fps"])
    ein, null = _ab(c, ab, hw)
    zeit = ",".join((["bwdif=mode=send_frame:parity=auto:deint=interlaced"] if c.info.get("halbbilder") else []) + ([vor] if vor else []) + [f"fps={fps}:start_time=0"])
    ffmpeg("-v", "error", "-copyts", *ein, "-filter_complex", f"[0:v:0]{null}{zeit},vidstabdetect=result={datei}:shakiness=7:accuracy=12,format=yuv420p[v]",
           "-map", "[v]", "-an", "-frames:v", n, "-f", "null", "-", ein=ordner)
    rand = round(min(c.info["breite"], c.info["hoehe"]) * .08)
    return f"vidstabtransform=input={datei}:smoothing={max(8, round(fps * .6))}:maxshift={rand}:maxangle=0.08:optzoom=1:interpol=bicubic,unsharp=5:5:0.5:3:3:0"


def _wandern(weg, bilder):
    """Stützpunkte [[Anteil, Lage]] als Formel über der Bildnummer n, dazwischen gleichmäßig"""
    punkte = [(round(a * max(1, bilder - 1), 2), l) for a, l in weg]
    aus = f"{punkte[-1][1]}"
    for (n0, l0), (n1, l1) in reversed(list(zip(punkte, punkte[1:]))):
        aus = f"if(lt(n,{n1}),{l0}+{round((l1 - l0) / max(.01, n1 - n0), 6)}*(n-{n0}),{aus})"
    return aus


def _bildfilter(info, b, h, fps, s, d, marke, fein=False, ruhig=None):
    """Quelle -> fertiges Szenenbild: Zeit, HDR, Größe, Zuschnitt, Farbangleich, Szenenfilter."""
    vor, nach = ef.zeitfilter(s.get("effekt"), d, fps, info["fps"])
    f = (["bwdif=mode=send_frame:parity=auto:deint=interlaced"] if info.get("halbbilder") else []) + ([vor] if vor else []) + [f"fps={fps}:start_time=0"]
    f += [ruhig] if ruhig else []
    f += hdr_filter(info)
    besser = dict(map(tuple, s.get("besser") or []))
    if "entrauschen" in besser:         # vor dem Vergrößern, sonst wächst das Rauschen mit
        f += [farbe.entrausche(besser["entrauschen"])]
    if info.get("gestaucht"):
        f += ["scale=trunc(iw*sar/2)*2:ih,setsar=1"]
    quelle, ziel = info["breite"] / max(1, info["hoehe"]), b / h
    if ziel > 1.2 and quelle < .9 or s.get("ganz"):      # Hochkant in Querformat, oder breite Schrift: unscharfer Hintergrund statt schwarzer Balken
        m, voll = marke, f"{b}:-2" if quelle > ziel else f"-2:{h}"
        f += [f"split=2[{m}g][{m}v];[{m}g]scale={b // 8}:{h // 8}:force_original_aspect_ratio=increase,crop={b // 8}:{h // 8},"
              f"boxblur={min(6, min(b, h) // 32)}:2,scale={b}:{h},eq=brightness=-0.12[{m}h];[{m}v]scale={voll}[{m}o];[{m}h][{m}o]overlay=(W-w)/2:(H-h)/2"]
    else:
        lage = min(1, max(0, float(s.get("ausschnitt", .5))))
        nah = min(1.5, max(1.0, float(s.get("nah") or 1)))
        gb, gh, hoch = (b, h, .5) if nah == 1 else (round(b * nah / 2) * 2, round(h * nah / 2) * 2, .35)       # näher heran eher oben: dort sind die Gesichter
        if s.get("wandert"):
            f += [f"scale={gb}:{gh}:force_original_aspect_ratio=increase:flags={'lanczos+accurate_rnd+full_chroma_int' if fein else 'bicubic'},format=yuv444p",
                  f"crop={b}:{h}:'(iw-ow)*({_wandern(s['wandert'], d * fps)})':(ih-oh)*{hoch}"]
        else:
            f += [f"scale={gb}:{gh}:force_original_aspect_ratio=increase:flags={'lanczos+accurate_rnd+full_chroma_int' if fein else 'bicubic'}",
                  f"crop={b}:{h}:(iw-ow)*{lage}:(ih-oh)*{hoch}"]
    f += ["setsar=1"]
    if "schaerfe" in besser:
        f += [ef.filterkette([("schaerfe", besser["schaerfe"])])]
    if s.get("korrektur"):
        g, *rgb = s["korrektur"]
        f += [f"eq=gamma={g}", "colorchannelmixer=rr={}:gg={}:bb={}".format(*rgb)]
    if s.get("kurve"):
        f += [farbe.als_filter(s["kurve"])]
    if s.get("filter"):
        f += [ef.filterkette(s["filter"], skala=min(b, h) / 1080)]
    return ",".join(f) + ",format=yuv420p" + nach


def _szene(projekt, clips, plan, i, b, h, schnell, nur_name=False, fein=False, hw=(), klein=True):
    """klein: für die Vorschau die kleinen Kopien nehmen. Der Name der Szene hängt nur am Original."""
    fps, s = plan["fps"], plan["plaetze"][i]
    n = s["bis"] - s["von"]
    vor = plan["plaetze"][i - 1] if i else None
    k = _blendlaenge(plan, i)
    art = s["uebergang"] if k else None
    c = clips[s["quelle"]]
    teile = [c.name, c.pfad.stat().st_size, c.pfad.stat().st_mtime_ns // 2_000_000_000, n, b, h, fps, schnell, 8 if c.info.get("hdr") else 7, json.dumps(
        [s["ab_s"]] + [s.get(x) for x in ("ausschnitt", "effekt", "korrektur", "filter")] + ([True] if s.get("ganz") else []))]
    teile += [f"{x}{json.dumps(s[x])}" for x in ("wandert", "kurve", "besser") if s.get(x)]
    if s.get("effekt") == "blitz":
        teile.append("420")          # früher in einem anderen Farbformat gespeichert, das zerriss das fertige Video
    if fein:
        teile.append("fein")
    if c.info.get("halbbilder"):
        teile.append("bwdif")
    ruhig = lambda x: bool(x.get("stabil", plan.get("auftrag", {}).get("stabil")) and x.get("effekt") not in ("standbild", "haltebild"))
    if s.get("nah"):
        teile.append(f"nah{s['nah']}")
    if ruhig(s):
        teile.append(f"ruhig{_blendlaenge(plan, i + 1)}")
    if art:
        cv = clips[vor["quelle"]]
        vor_ab = vor["ab_s"] + (vor["bis"] - vor["von"]) / fps * ef.bedarf(vor.get("effekt"), cv.info["fps"], fps)
        vs = {x: vor.get(x) for x in ("korrektur", "filter")} | {"ausschnitt": vor.get("ausschnitt", .5), "effekt": None} | ({"ganz": True} if vor.get("ganz") else {})
        vs |= {"nah": vor["nah"]} if vor.get("nah") else {}
        vs |= {x: vor[x] for x in ("kurve", "besser") if vor.get(x)}
        vs |= {"ausschnitt": vor["wandert"][-1][1]} if vor.get("wandert") else {}         # am Ende angekommen
        if ruhig(vor) and not vor.get("effekt"):
            teile.append(f"ruhig vorher {vor['bis'] - vor['von']}")
        teile += [cv.name, cv.pfad.stat().st_size, cv.pfad.stat().st_mtime_ns // 2_000_000_000, vor_ab, k, art, json.dumps(vs, sort_keys=True)]
    ziel = projekt.pfad("cache", "szenen", hashlib.sha1("|".join(map(str, teile)).encode()).hexdigest()[:24] + ".mkv")
    if nur_name or ziel.exists() and ziel.stat().st_size:
        return ziel
    tmp = ziel.with_name(f"tmp_{os.getpid()}_{i}_{ziel.name}")
    halt = "tpad=stop_mode=clone:stop_duration=600"       # Quelle zu kurz: letztes Bild hält an, Bildzahl bleibt exakt
    if klein := klein and schnell:
        c, cv = (x and kopien.fuer(projekt, x) for x in (c, cv if art else None))
        klein = c is not clips[s["quelle"]] or bool(art) and cv is not clips[vor["quelle"]]
    ein, null = _ab(c, s["ab_s"], hw)
    messung = tempfile.TemporaryDirectory(prefix="monk_") if ruhig(s) else None
    weg = _beruhigt(c, s["ab_s"], s, n + _blendlaenge(plan, i + 1), fps, hw, messung.name) if messung else None
    haupt = f"[0:v:0]{null}{_bildfilter(c.info, b, h, fps, s, n / fps, 'x', fein, weg)},{halt},trim=end_frame={n},setpts=PTS-STARTPTS"
    if art:
        nv, ruhig_vor, start = vor["bis"] - vor["von"], None, "trim=start_frame=0"
        if ruhig(vor) and not vor.get("effekt"):       # genauso beruhigt wie in seiner eigenen Szene, sonst springt das Bild beim Überblenden
            messung = messung or tempfile.TemporaryDirectory(prefix="monk_")
            ruhig_vor = _beruhigt(cv, vor["ab_s"], vor, nv + k, fps, hw, messung.name, "vor.trf")
            vor_ab, start = vor["ab_s"], f"trim=start_frame={nv}"
        # Vorgänger läuft k Bilder weiter. Die Blende ersetzt genau die ersten k Bilder, die Szenenlänge ändert sich nie.
        ein2, null = _ab(cv, max(0, min(vor_ab, cv.info["dauer"] - 2 / max(1, cv.info["fps"]))), hw)
        ein += ein2
        gleich = f"settb=1/{fps},fps={fps},format=yuv420p"
        kette = (f"{haupt},split=2[n1][n2];[n1]trim=end_frame={k},setpts=PTS-STARTPTS,{gleich}[neu];[n2]trim=start_frame={k},setpts=PTS-STARTPTS[rest];"
                 f"[1:v:0]{null}{_bildfilter(cv.info, b, h, fps, vs, k / fps, 'y', fein, ruhig_vor)},{halt},{start},setpts=PTS-STARTPTS,trim=end_frame={k},setpts=PTS-STARTPTS,{gleich}[alt];"
                 f"{ef.blende(art, k, fps, b, h, xfades())};[blende]format=yuv420p,setsar=1,{halt},trim=end_frame={k},setpts=PTS-STARTPTS[bl];"
                 f"[bl][rest]concat=n=2:v=1:a=0,{halt}[v]")
    else:
        kette = f"{haupt}[v]"
    try:
        _rechne_szene(ein, kette, n, fps, schnell, fein, tmp, messung and messung.name)
    except MonkFehler:
        if not hw and not klein:
            raise
        return _szene(projekt, clips, plan, i, b, h, schnell, fein=fein, klein=False)       # der Grafikchip konnte es nicht oder die Kopie ist kaputt: ohne
    fest(tmp)
    tmp.replace(ziel)
    return ziel


def _rechne_szene(ein, kette, n, fps, schnell, fein, tmp, ordner=None):
    ffmpeg("-v", "error", "-copyts", *ein, "-filter_complex", kette, "-map", "[v]", "-an", "-frames:v", n, "-r", fps, "-pix_fmt", "yuv420p", "-c:v", "libx264",
           "-preset", "ultrafast" if schnell else "veryfast", "-crf", 24 if schnell else 6 if fein else 15, "-g", fps, "-bf", 0, tmp, ein=ordner)


def _rampe(huelle, a, b, wert, fade):
    """Senkt huelle zwischen a und b auf wert, mit weichen Flanken."""
    n = len(huelle)
    x = np.full(max(0, min(n, b) - max(0, a)), wert, np.float32)
    huelle[max(0, a):min(n, b)] = np.minimum(huelle[max(0, a):min(n, b)], x)
    for von, bis, r in ((a - fade, a, False), (b, b + fade, True)):
        v, z = max(0, von), min(n, bis)
        if z > v:
            f = (np.arange(v, z) - von) / fade
            f = wert + (1 - wert) * (f if r else 1 - f)
            huelle[v:z] = np.minimum(huelle[v:z], f.astype(np.float32))


def entrauscht(c):
    """Filter gegen Lüfter, Klimaanlage und Vorverstärker, eingestellt auf das Grundrauschen genau dieses Clips. Leer, wenn es nichts zu tun gibt."""
    roh = ffmpeg("-t", 300, "-i", c.pfad, "-map", f"0:a:{c.info.get('tonspur', 0)}", "-ac", 1, "-ar", 16000, "-f", "f32le", "-", roh=True)
    x = np.frombuffer(roh, np.float32)
    x = np.sqrt((x[:len(x) // 800 * 800].reshape(-1, 800) ** 2).mean(1))
    x = x[x > 1e-5]
    leise = 20 * np.log10(np.percentile(x, 8)) if len(x) else -99
    # Gibt der Filter den Ton zu spät heraus, wird das vorn abgeschnitten. Hinten verschluckt er bis zu 1200 Werte, deshalb wird vorher etwas angehängt
    return "" if leise < -62 else f",apad=pad_len=1200,highpass=f=70,afftdn=nr=16:nf={max(-79.0, min(-20.0, leise + 5)):.1f},atrim=start_sample={rauschfilter_verzug()},asetpts=PTS-STARTPTS"


def ton(projekt, clips, plan, ziel):
    """Mischt Musik und Originalton in einer Spur, exakt so lang wie das Bild."""
    fps = plan["fps"]
    n = round(plan["bilder"] / fps * SR)
    mix, spur = np.zeros((n, 2), np.float32), np.zeros((n, 2), np.float32)
    duck, reden = np.ones(n, np.float32), []
    klar = "".join("," + f for k, f in (("stimme_klar", STIMME), ("stimme_sanft", SANFT)) if plan["auftrag"].get(k))
    rein = {q: entrauscht(clips[q]) for q in {s["quelle"] for s in plan["plaetze"] if s.get("originalton")}} if plan["auftrag"].get("ton_rein") else {}
    if plan["musik"].get("datei"):
        x = lade(projekt.wurzel / plan["musik"]["datei"], SR, 2, round(plan["musik"]["ab_s"] * SR), n)
        mix[:len(x)] = x * 10 ** (plan["auftrag"].get("musik_db", 0) / 20)
        del x
    for s in plan["plaetze"]:
        if not s.get("originalton"):
            continue
        a, b = round(s["von"] / fps * SR), round(s["bis"] / fps * SR)
        c, ab, art = clips[s["quelle"]], s["ab_s"], plan["auftrag"].get("tonschnitt") or ""
        lang = 480                    # 10 ms Blende gegen Knackser
        if "J" in art and s["von"]:   # Ton kommt vor dem Bild
            v = min(VERSATZ_S, ab)
            a, ab, lang = a - round(v * SR), ab - v, int(.2 * SR)
        if "L" in art and s["bis"] < plan["bilder"]:     # Ton bleibt über den Bildschnitt hinaus
            b, lang = min(n, b + round(VERSATZ_S * SR)), int(.2 * SR)
        # Beginnt der Ton später als das Bild oder fehlt ein Stück, wird mit Stille aufgefüllt statt nach vorn gerückt
        vor = _anlauf(c, ab)
        roh = ffmpeg("-copyts", "-ss", ab - vor, "-t", vor + (b - a) / SR + .1, "-i", c.pfad, "-map", f"0:a:{c.info.get('tonspur', 0)}",
                     "-af", f"asetpts=PTS-{c.info.get('start', 0) + ab - vor:.6f}/TB,aresample={SR}:async=1:first_pts=0" + rein.get(s["quelle"], "") + klar,
                     "-ac", 2, "-ar", SR, "-f", "f32le", "-", roh=True)
        x = np.frombuffer(roh, np.float32).reshape(-1, 2)[round(vor * SR):][:b - a].copy()
        if not len(x):
            continue
        r = min(lang, len(x) // 2)
        if r:
            x[:r] *= np.linspace(0, 1, r)[:, None]
            x[-r:] *= np.linspace(1, 0, r)[:, None]
        if plan["auftrag"].get("bauart") == "rede":        # alle Sätze eines Clips gleich stark anheben, sonst pumpt die Lautstärke von Satz zu Satz
            spur[a:a + len(x)] += x
            reden.append((s["quelle"], a, a + len(x), float(np.sum(x ** 2))))
            _rampe(duck, a, b, 10 ** (-13 / 20), int(.25 * SR))
            continue
        pegel = float(np.sqrt(np.mean(x ** 2)))
        if pegel > 10 ** (-55 / 20):  # Stille nicht hochziehen
            spur[a:a + len(x)] += x * min(8.0, 10 ** (-19 / 20) / pegel) * 10 ** (plan["auftrag"].get("originalton_db", 0) / 20)
            _rampe(duck, a, b, 10 ** (-9 / 20), int(.25 * SR))
    for q in {r[0] for r in reden}:
        teile = [r for r in reden if r[0] == q]
        pegel = float(np.sqrt(sum(r[3] for r in teile) / (2 * sum(r[2] - r[1] for r in teile))))
        for _, a, b, _ in teile:
            spur[a:b] *= min(10.0, 10 ** (-19 / 20) / max(pegel, 1e-5)) * 10 ** (plan["auftrag"].get("originalton_db", 0) / 20)
    _stelle_ein(mix, plan, "musik_db")
    _stelle_ein(spur, plan, "originalton_db")
    if plan["auftrag"].get("sprecher"):      # Stimme vorn, alles andere tritt zurück
        q = (projekt.wurzel / plan["auftrag"]["sprecher"]).resolve()
        if not q.is_file() or not q.is_relative_to(projekt.wurzel.resolve()):
            raise MonkFehler(f"Die Sprecherdatei fehlt: {plan['auftrag']['sprecher']}")
        x, a = lade(q, SR, 2, 0, max(0, n - SR // 2), klar), SR // 2
        pegel = float(np.sqrt(np.mean(x[np.abs(x).max(1) > .01] ** 2))) if len(x) and np.abs(x).max() > .01 else 0
        if pegel:
            # 5.4: bei Pausen die Stimme in Segmente teilen und Lücken ohne Ducking lassen
            pausen = plan.get("pausen") or []
            if pausen and plan["auftrag"].get("bauart") == "drehbuch":
                # Vereinfacht: Stimme ganz platzieren, Ducking nur außerhalb der Pausen
                staerke = 10 ** (-10 / 20) if plan["auftrag"].get("unsichtbar", True) else 10 ** (-13 / 20)
            _rampe(duck, a, a + len(x), staerke, int(.4 * SR))
                for von, bis in pausen:
                    va, vb = int(von * SR), int(bis * SR)
                    duck[va:vb] = 1.0   # Musik nicht absenken
            else:
                staerke = 10 ** (-10 / 20) if plan["auftrag"].get("unsichtbar", True) else 10 ** (-13 / 20)
            _rampe(duck, a, a + len(x), staerke, int(.4 * SR))
            spur *= .35
            stimme = np.zeros_like(spur)
            stimme[a:a + len(x)] = x * min(8.0, 10 ** (-17 / 20) / pegel) * 10 ** (plan["auftrag"].get("originalton_db", 0) / 20)
            _stelle_ein(stimme, plan, "originalton_db")
            spur += stimme
            del stimme
    laut = float(np.sqrt(np.mean(mix ** 2))) if plan["musik"].get("datei") else 0.0
    if plan.get("stille"):
        _rampe(duck, *(round(x / fps * SR) for x in plan["stille"]), 0.0, int(.02 * SR))
    if plan["auftrag"].get("unsichtbar", True) and plan["auftrag"].get("sprecher"):
        plan.setdefault("hinweise", []).append("Unsichtbare Verarbeitung: Musik unter der Stimme nur leicht abgesenkt.")
    mix *= duck[:, None]        # an Ort und Stelle: bei 15 Minuten zählt jede Kopie
    mix += spur
    del spur, duck
    if plan["auftrag"].get("geraeusche"):
        mix += klang.spur(plan, n, laut or .1, projekt.geraeusche(), lambda f: lade(f, SR, 2))
    passend = plan["musik"].get("passend")          # der Song hört von selbst auf, Ausblenden würde seinen Schluss verschlucken
    ein, aus = min(n // 4, int(.03 * SR)), min(n // 3, int((1.5 if plan["musik"].get("datei") and not passend else .3) * SR))
    if ein:
        mix[:ein] *= np.linspace(0, 1, ein, dtype=np.float32)[:, None]
    if aus:
        mix[-aus:] *= np.linspace(1, 0, aus, dtype=np.float32)[:, None] ** 1.5
    if not np.any(np.abs(mix) > 1e-5):
        return None
    roh = ziel.with_suffix(".f32")
    mix.astype(np.float32).tofile(roh)
    ein_args = ["-f", "f32le", "-ar", SR, "-ac", 2, "-i", roh]
    # Zwei Durchgänge: messen, dann linear anheben. Begrenzer fängt nur Spitzen.
    lufs = lautheit(*ein_args)[0]
    ziel_lufs = ziel_lautheit(plan)
    gain = ziel_lufs - lufs if lufs > -60 else 0.0
    for _ in range(3):
        ffmpeg("-v", "error", *ein_args, "-af", f"volume={gain:.3f}dB,aresample=192000,{_begrenzer(n / SR)},aresample={SR}",
               "-ar", SR, "-c:a", "pcm_s24le", ziel)
        ist = lautheit("-i", ziel)[0]
        if lufs <= -60 or abs(ist - ziel_lufs) < .3:
            break
        gain += max(-3, min(3, ziel_lufs - ist))
    roh.unlink()
    return ziel


def _stelle_ein(spur, plan, was):
    """Lauter, leiser oder aus nur am Anfang oder Ende: ein Fünftel des Videos, höchstens 10 Sekunden, mit weicher Flanke."""
    n = len(spur)
    lang = min(round(n * .2), 10 * SR)
    fade = max(1, min(SR, lang // 2))
    for wo in ("anfang", "ende"):
        db = (plan["auftrag"].get("teilpegel") or {}).get(f"{was}@{wo}")
        if not db or not lang:
            continue
        w = 0.0 if db <= -60 else 10 ** (db / 20)
        h = np.full(lang, w, np.float32)
        h[-fade:] = np.linspace(w, 1, fade, dtype=np.float32)
        if wo == "anfang":
            spur[:lang] *= h[:, None]
        else:
            spur[-lang:] *= h[::-1, None]


def ziel_lautheit(plan):
    """-14 LUFS wie bei den Plattformen. Läuft nur Musik und soll sie leiser sein, wird das ganze Video leiser: Sonst höbe das Angleichen den Wunsch wieder auf."""
    au = plan["auftrag"]
    allein = not au.get("sprecher") and not any(s.get("originalton") for s in plan["plaetze"])
    return -14.0 + (min(0, au.get("musik_db", 0)) if allein else 0)


def _begrenzer(dauer):
    """Fängt Spitzen ab. Er verzögert um seine Anstiegszeit (3 ms). Ältere FFmpeg-Versionen gleichen das nicht selbst aus."""
    g = "alimiter=limit=0.82:attack=3:release=60:level=0"
    return g + ":latency=1" if option_da("alimiter", "latency") else f"apad=pad_dur=0.02,{g},atrim=start=0.003:duration={dauer:.6f},asetpts=PTS-STARTPTS"


def lautheit(*ein):
    """(LUFS, True Peak) nach EBU R128"""
    t = ffmpeg(*ein, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-")
    t = t[t.rfind("Summary:"):]
    z = lambda m: float(m[1]) if m and "inf" not in m[1] else -99.0
    return z(re.search(r"I:\s+(-?[\d.]+|-?inf) LUFS", t)), z(re.search(r"Peak:\s+(-?[\d.]+|-?inf) dBFS", t))


def _abschluss(projekt, plan, arbeit, h, zeilen=()):
    """Über dem ganzen Video: Filter, LUT, Kinobalken, Titel und Abspann."""
    liste = [tuple(f) for f in plan["auftrag"].get("filter", [])]
    lut = plan["auftrag"].get("lut")
    if lut:
        shutil.copyfile(projekt.lut(lut), arbeit / "look.cube")
        liste.insert(0, ("lut", 1))
    f = [ef.filterkette(liste, skala=h * min(1, plan["groesse"][0] / plan["groesse"][1]) / 1080) + ",format=yuv420p"] if liste else []
    gb, gh = plan["groesse"]
    if y := g.balken(plan, h):
        f.append(f"drawbox=0:0:iw:{y}:black:fill,drawbox=0:ih-{y}:iw:{y}:black:fill")
    br, au, logo_da = round(gb * h / gh / 2) * 2, plan["auftrag"], None
    if au.get("logo"):
        kette, logo_da = titel.logo(plan, projekt.beigabe(au["logo"], "Logo", "--logo aus"), arbeit, br, h)
        f.append(kette)
    schrift = titel.filter(plan, arbeit, br, h, projekt.beigabe(au["schrift"], "Schriftdatei", "--schrift aus") if au.get("schrift") else None, logo_da)
    if schrift:     # "alt" liegt unter dem Look und bekommt Korn und Farbsaum ab
        f.insert(0 if g.FORMEN[titel.form_von_plan(plan)]["unter"] else len(f), schrift)
    if plan["auftrag"].get("untertitel") and zeilen:
        (arbeit / "untertitel.ass").write_text(wissen.ass(zeilen, br, h, plan["auftrag"].get("untertitel_art") == "wort"), encoding="utf-8")
        f.append("ass=untertitel.ass")
    return f


def _zeit(s):
    c = max(0, round(s * 100))
    return f"{c // 360000}:{c // 6000 % 60:02}:{c // 100 % 60:02}.{c % 100:02}"


def _nummern(plan, ziel, b, h):
    """Untertiteldatei für die Vorschau: Szenennummer und laufende Zeit oben links. Damit lässt sich sagen, was gemeint ist."""
    fps, gr, zeilen = plan["fps"], max(13, round(min(b, h) * .05), round(b * .028)), []
    for s in plan["plaetze"]:
        punkte = [s["von"]] + [x for x in range(s["von"] // fps * fps + fps, s["bis"], fps) if x > s["von"]] + [s["bis"]]
        for a, e in zip(punkte, punkte[1:]):
            zeilen.append(f"Dialogue: 0,{_zeit(a / fps - .005)},{_zeit(e / fps - .005)},N,,0,0,0,,{{\\b1}}{s['nr']}{{\\b0}}  {a // fps // 60}:{a // fps % 60:02}")
    ziel.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {b}
PlayResY: {h}
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: N,Sans,{gr},&H20FFFFFF,&H40000000,&H40000000,1,1.4,0,7,{round(gr * .5)},0,{round(gr * .3)}
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(zeilen) + "\n", encoding="utf-8")


def rendere(projekt, cliplist, plan, vorschau=False, melde=print, ziel_art="standard", nummern=True):
    from .plan import pruefe
    if ziel_art not in ZIELE:
        raise MonkFehler(f"Ziel \"{ziel_art}\" kenne ich nicht. Vorhanden: {', '.join(ZIELE)}")
    endung, vc, ac, kod = ZIELE[ziel_art]
    if ziel_art in DECKEL:      # Korn und Rauschen blähen die Datei sonst auf das Zehnfache auf
        mbit = DECKEL[ziel_art] * max(1, plan["groesse"][0] * plan["groesse"][1] / (1920 * 1080)) ** .75
        vc = vc + ["-maxrate", f"{mbit:.0f}M", "-bufsize", f"{2 * mbit:.0f}M"]
    if not kodierer(kod):
        raise MonkFehler(f"Dein FFmpeg kann {kod} nicht. Nimm ein anderes Ziel.")
    fehler = pruefe(plan, cliplist)
    if fehler:
        raise MonkFehler("Der Schnittplan ist fehlerhaft:\n- " + "\n- ".join(fehler))
    clips = {c.name: c for c in cliplist}
    b, h = plan["groesse"]
    if vorschau:
        k = 640 / max(b, h)
        b, h = round(b * k / 2) * 2, round(h * k / 2) * 2

    # Optionale Auto-Editor-Vorstufe bei langen Quellvideos
    from . import autoeditor
    if autoeditor.verfuegbar() and not vorschau:
        for c in cliplist:
            try:
                dauer = float(c.info.get("dauer") or 0)
                if dauer > 180:  # länger als 3 Minuten
                    vor = c.pfad.with_name(c.pfad.stem + "_ae.mp4")
                    if autoeditor.schneide(c.pfad, vor, rand="0.3sec"):
                        melde(f"Auto-Editor: Stille in {c.name} entfernt.")
                        c.pfad = vor  # temporär auf das geschnittene Material zeigen
            except Exception:
                pass


    # Optionale LUFS-Normalisierung (MONK_LUFS=1)
    if os.environ.get("MONK_LUFS") and not vorschau:
        try:
            ziel_lufs = float(os.environ.get("MONK_LUFS_ZIEL", "-14"))
            for c in cliplist:
                if not c.info.get("ton"):
                    continue
                temp = c.pfad.with_name(c.pfad.stem + "_lufs.mp4")
                # Messung + Normalisierung in einem Durchgang
                r = ffmpeg("-hide_banner", "-y", "-i", str(c.pfad),
                           "-af", f"loudnorm=I={ziel_lufs}:TP=-1.5:LRA=11:print_format=summary",
                           "-c:v", "copy", str(temp))
                if temp.exists() and temp.stat().st_size > 1000:
                    melde(f"LUFS-Normalisierung auf {ziel_lufs} für {c.name}")
                    c.pfad = temp
        except Exception as e:
            melde(f"LUFS-Normalisierung übersprungen: {e}")

    melde(f"Rendere {len(plan['plaetze'])} Szenen in {b}x{h} ...")
    chip = hardware() if vorschau or ziel_art == "schnell" else None       # beste Qualität rechnet immer x264
    hw = chip["entpacken"] if chip and os.environ.get("MONK_HARDWARE", "").lower() == "alles" else ()
    nrn, fein = range(len(plan["plaetze"])), ziel_art in FEIN and not vorschau
    lang = [s["bis"] - s["von"] for s in plan["plaetze"]]
    ganz, (clips, plan) = (clips, plan), zusammen.vorab(projekt, clips, plan, b, h, vorschau, fein)
    neu = [i for i in nrn if not _szene(projekt, clips, plan, i, b, h, vorschau, nur_name=True, fein=fein).exists()]
    rest, fertig = Restzeit(sum(lang[i] for i in neu), melde), set()
    szenen = [None] * len(nrn)
    with ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 2) // 2))) as pool:
        auftraege = {pool.submit(_szene, projekt, clips, plan, i, b, h, vorschau, fein=fein, hw=hw): i for i in nrn}
        try:
            for a in as_completed(auftraege):
                i = auftraege[a]
                szenen[i] = a.result()
                fertig.add(i)
                rest.stand(sum(lang[j] for j in neu if j in fertig), f"Szene {len(fertig)} von {len(nrn)}")
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise
    clips, plan = ganz          # Ton, Untertitel und Titel gehen vom eigentlichen Plan aus
    arbeit = projekt.pfad("cache", "bau", "x").parent
    (arbeit / "liste.txt").write_text("".join(f"file '../szenen/{s.name}'\n" for s in szenen), encoding="utf-8")
    fps, dauer = plan["fps"], plan["bilder"] / plan["fps"]
    zeilen = wissen.untertitel(plan, clips.values())
    f = ",".join([f"setpts=N/({fps}*TB)"] + _abschluss(projekt, plan, arbeit, h, zeilen))      # Zeitstempel allein aus der Bildnummer
    if vorschau and nummern and os.environ.get("MONK_OHNE_NUMMERN") != "1" and filter_da("ass"):
        _nummern(plan, arbeit / "nummern.ass", b, h)
        f += ",ass=nummern.ass"
    if not plan["auftrag"].get("schleife"):
        f += f",fade=t=out:st={max(0, dauer - .8):.3f}:d=0.8"
    audio = ton(projekt, clips, plan, arbeit / "ton.wav")
    if aufbau := kapitel.liste(plan):
        (arbeit / "kapitel.txt").write_text(kapitel.marken(plan), encoding="utf-8")
    name = re.sub(r"[^\w.-]+", "_", projekt.wurzel.name).strip("_") or "video"
    ziel = projekt.pfad("fertig", f"{name}_v{plan['version']:03}{'_vorschau' if vorschau else '' if ziel_art == 'standard' else '_' + ziel_art}.{endung}")
    tmp = ziel.with_name("tmp_" + ziel.name)
    if vorschau:
        vc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", 26, "-pix_fmt", "yuv420p"]
    elif max(b, h) > 1920 and "-b:v" in vc:       # feste Datenrate gilt für 1080, 4K braucht mehr
        vc = [re.sub(r"^(\d+)M$", lambda m: f"{int(m[1]) * 3}M", str(x)) for x in vc]
    rest = Restzeit(plan["bilder"], melde)
    bau = lambda vor, nach, vc: ffmpeg_mit_stand(
        lambda n: rest.stand(n, f"Zusammenbau {n * 100 // plan['bilder']} %"),
        "-v",
        "error",
        *vor,
        "-f",
        "concat",
        "-safe",
        0,
        "-i",
        "liste.txt",
        *(["-i", "ton.wav"] if audio else []),
        *(["-f", "ffmetadata", "-i", "kapitel.txt"] if aufbau else []),
        "-filter_complex",
        f"[0:v:0]trim=end_frame={plan['bilder']},{f}{nach}[aus]",
        "-map",
        "[aus]",
        *(["-map", "1:a:0", *ac] if audio else []),
        *(["-map_chapters", 1 + bool(audio)] if aufbau else []),
        "-r",
        fps,
        *vc,  # kein -frames:v: FFmpeg 4 bricht damit auch die Tonspur zu früh ab
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        *(["-movflags", "+faststart"] if endung in ("mp4", "mov") else []),
        tmp,
        ein=arbeit,
    )
    try:
        bau(chip["vor"], chip["nach"], chip["kodierer"]) if chip else bau([], "", vc)
    except MonkFehler:
        if not chip:
            raise
        bau([], "", vc)
    tmp.replace(ziel)
    if zeilen and not vorschau:         # auch lose, für YouTube und andere Programme
        ziel.with_suffix(".srt").write_text(wissen.srt(zeilen), encoding="utf-8")
        ziel.with_suffix(".vtt").write_text(wissen.vtt(zeilen), encoding="utf-8")        # dasselbe für Webseiten
    if aufbau and not vorschau:         # für die Beschreibung bei YouTube
        ziel.with_name(ziel.stem + "_kapitel.txt").write_text("\n".join(kapitel.fuer_youtube(plan)) + "\n", encoding="utf-8")
        if x := kapitel.youtube_hinweis(plan):
            plan.setdefault("hinweise", []).append(x)
    if ziel_art == "web" and not vorschau:          # Titelbild, bis jemand auf Abspielen tippt
        mitte = plan["plaetze"][0]
        ffmpeg("-v", "error", "-y", "-ss", f"{(mitte['von'] + mitte['bis']) / 2 / fps:.3f}", "-i", ziel, "-frames:v", 1, "-vf", "format=yuvj420p", ziel.with_suffix(".jpg"))
    return ziel
