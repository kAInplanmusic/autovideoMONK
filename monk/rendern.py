"""Rendern: jede Szene einzeln mit exakter Bildzahl, Ton getrennt samplegenau gemischt, am Ende ein Zusammenbau.

Bild und Ton entstehen getrennt und werden nur über Bildnummern verbunden. Dadurch kann sich kein Versatz aufsummieren.
Unveränderte Szenen kommen beim nächsten Rendern aus dem Cache.
"""
import hashlib
import json
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import MonkFehler
from . import effekte as ef
from .ff import ffmpeg, filter_da, kodierer, option_da, xfades
from .musik import lade

SR = 48000

# Ausgabeziele: Endung, Bildkodierung, Tonkodierung, benötigter Kodierer
ZIELE = {
    "standard": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", 18, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "256k"], "libx264"),
    "youtube": ("mp4", ["-c:v", "libx264", "-preset", "slow", "-crf", 15, "-bf", 2, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "384k"], "libx264"),
    "social": ("mp4", ["-c:v", "libx264", "-preset", "medium", "-b:v", "8M", "-maxrate", "10M", "-bufsize", "16M", "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "192k"], "libx264"),
    "klein": ("mp4", ["-c:v", "libx264", "-preset", "slow", "-crf", 27, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "128k"], "libx264"),
    "h265": ("mp4", ["-c:v", "libx265", "-preset", "medium", "-crf", 21, "-tag:v", "hvc1", "-pix_fmt", "yuv420p", "-x265-params", "log-level=error"], ["-c:a", "aac", "-b:a", "256k"], "libx265"),
    "av1": ("mp4", ["-c:v", "libsvtav1", "-preset", 7, "-crf", 30, "-pix_fmt", "yuv420p"], ["-c:a", "aac", "-b:a", "256k"], "libsvtav1"),
    "prores": ("mov", ["-c:v", "prores_ks", "-profile:v", 3, "-vendor", "apl0", "-pix_fmt", "yuv422p10le"], ["-c:a", "pcm_s24le"], "prores_ks"),
    "archiv": ("mkv", ["-c:v", "ffv1", "-level", 3, "-g", 1, "-slicecrc", 1, "-pix_fmt", "yuv420p"], ["-c:a", "pcm_s24le"], "ffv1"),
}
STIMME = "highpass=f=85,acompressor=threshold=-22dB:ratio=3:attack=8:release=160,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=250:t=q:w=1:g=-2"
VERSATZ_S = .5      # so weit ragt der Ton bei J- und L-Cut über den Bildschnitt


def _bildfilter(info, b, h, fps, s, d, marke):
    """Quelle -> fertiges Szenenbild: Zeit, HDR, Größe, Zuschnitt, Farbangleich, Szenenfilter."""
    vor, nach = ef.zeitfilter(s.get("effekt"), d, fps, info["fps"])
    f = ["setpts=PTS-STARTPTS"] + ([vor] if vor else [])
    if info.get("hdr") and filter_da("zscale") and filter_da("tonemap"):
        f += ["zscale=t=linear:npl=100", "format=gbrpf32le", "zscale=p=bt709", "tonemap=hable:desat=0", "zscale=t=bt709:m=bt709:r=tv"]
    f += [f"fps={fps}"]
    quelle, ziel = info["breite"] / max(1, info["hoehe"]), b / h
    if ziel > 1.2 and quelle < .9:      # Hochkant in Querformat: unscharfer Hintergrund statt schwarzer Balken
        m = marke
        f += [f"split=2[{m}g][{m}v];[{m}g]scale={b // 8}:{h // 8}:force_original_aspect_ratio=increase,crop={b // 8}:{h // 8},"
              f"boxblur=6:2,scale={b}:{h},eq=brightness=-0.12[{m}h];[{m}v]scale=-2:{h}[{m}o];[{m}h][{m}o]overlay=(W-w)/2:0"]
    else:
        lage = min(1, max(0, float(s.get("ausschnitt", .5))))
        f += [f"scale={b}:{h}:force_original_aspect_ratio=increase:flags=bicubic", f"crop={b}:{h}:(iw-ow)*{lage}:(ih-oh)/2"]
    f += ["setsar=1"]
    if s.get("korrektur"):
        g, *rgb = s["korrektur"]
        f += [f"eq=gamma={g}", "colorchannelmixer=rr={}:gg={}:bb={}".format(*rgb)]
    if s.get("filter"):
        f += [ef.filterkette(s["filter"])]
    return ",".join(f) + ",format=yuv420p" + nach


def _szene(projekt, clips, plan, i, b, h, schnell):
    fps, s = plan["fps"], plan["plaetze"][i]
    n = s["bis"] - s["von"]
    vor = plan["plaetze"][i - 1] if i else None
    art = s["uebergang"] if s["uebergang"] in ef.UEBERGANG and vor is not None else None
    k = min(max(2, round(ef.UEBERGANG[art][1] * fps)), n // 2) if art else 0
    if k < 2:
        art = None
    c = clips[s["quelle"]]
    teile = [str(c.pfad), c.pfad.stat().st_mtime_ns, n, b, h, fps, schnell, 6, json.dumps(
        [s["ab_s"]] + [s.get(x) for x in ("ausschnitt", "effekt", "korrektur", "filter")])]
    if art:
        cv = clips[vor["quelle"]]
        bedarf = ef.SZENENEFFEKT[vor["effekt"]][1] if vor.get("effekt") else 1
        vor_ab = vor["ab_s"] + (vor["bis"] - vor["von"]) / fps * bedarf
        vs = {x: vor.get(x) for x in ("korrektur", "filter")} | {"ausschnitt": vor.get("ausschnitt", .5), "effekt": None}
        teile += [str(cv.pfad), vor_ab, k, art, json.dumps(vs, sort_keys=True)]
    ziel = projekt.pfad("cache", "szenen", hashlib.sha1("|".join(map(str, teile)).encode()).hexdigest()[:24] + ".mkv")
    if ziel.exists():
        return ziel
    tmp = ziel.with_name(f"tmp_{os.getpid()}_{i}_{ziel.name}")
    halt = "tpad=stop_mode=clone:stop_duration=600"       # Quelle zu kurz: letztes Bild hält an, Bildzahl bleibt exakt
    ein = ["-ss", s["ab_s"], "-i", c.pfad]
    haupt = f"[0:v:0]{_bildfilter(c.info, b, h, fps, s, n / fps, 'x')},{halt},trim=end_frame={n},setpts=PTS-STARTPTS"
    if art:
        # Vorgänger läuft k Bilder weiter. Die Blende ersetzt genau die ersten k Bilder, die Szenenlänge ändert sich nie.
        ein += ["-ss", max(0, min(vor_ab, cv.info["dauer"] - 2 / max(1, cv.info["fps"]))), "-i", cv.pfad]
        gleich = f"settb=1/{fps},fps={fps},format=yuv420p"
        kette = (f"{haupt},split=2[n1][n2];[n1]trim=end_frame={k},setpts=PTS-STARTPTS,{gleich}[neu];[n2]trim=start_frame={k},setpts=PTS-STARTPTS[rest];"
                 f"[1:v:0]{_bildfilter(cv.info, b, h, fps, vs, k / fps, 'y')},{halt},trim=end_frame={k},setpts=PTS-STARTPTS,{gleich}[alt];"
                 f"{ef.blende(art, k, fps, b, h, xfades())};[blende]format=yuv420p,setsar=1,{halt},trim=end_frame={k},setpts=PTS-STARTPTS[bl];"
                 f"[bl][rest]concat=n=2:v=1:a=0,{halt}[v]")
    else:
        kette = f"{haupt}[v]"
    ffmpeg("-v", "error", *ein, "-filter_complex", kette, "-map", "[v]", "-an", "-frames:v", n, "-r", fps, "-c:v", "libx264",
           "-preset", "ultrafast" if schnell else "veryfast", "-crf", 24 if schnell else 15, "-g", fps, "-bf", 0, tmp)
    tmp.replace(ziel)
    return ziel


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


def ton(projekt, clips, plan, ziel):
    """Mischt Musik und Originalton in einer Spur, exakt so lang wie das Bild."""
    fps = plan["fps"]
    n = round(plan["bilder"] / fps * SR)
    mix, spur = np.zeros((n, 2), np.float32), np.zeros((n, 2), np.float32)
    duck = np.ones(n, np.float32)
    if plan["musik"].get("datei"):
        x = lade(projekt.wurzel / plan["musik"]["datei"], SR, 2)
        a = round(plan["musik"]["ab_s"] * SR)
        x = x[a:a + n]
        mix[:len(x)] = x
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
        roh = ffmpeg("-ss", ab, "-t", (b - a) / SR + .1, "-i", c.pfad, "-map", "0:a:0", *(["-af", STIMME] if plan["auftrag"].get("stimme_klar") else []),
                     "-ac", 2, "-ar", SR, "-f", "f32le", "-", roh=True)
        x = np.frombuffer(roh, np.float32).reshape(-1, 2)[:b - a].copy()
        if not len(x):
            continue
        r = min(lang, len(x) // 2)
        if r:
            x[:r] *= np.linspace(0, 1, r)[:, None]
            x[-r:] *= np.linspace(1, 0, r)[:, None]
        pegel = float(np.sqrt(np.mean(x ** 2)))
        if pegel > 10 ** (-55 / 20):  # Stille nicht hochziehen
            spur[a:a + len(x)] += x * min(8.0, 10 ** (-19 / 20) / pegel)
            _rampe(duck, a, b, 10 ** (-9 / 20), int(.25 * SR))
    if plan.get("stille"):
        _rampe(duck, *(round(x / fps * SR) for x in plan["stille"]), 0.0, int(.02 * SR))
    mix = mix * duck[:, None] + spur
    ein, aus = min(n // 4, int(.03 * SR)), min(n // 3, int((1.5 if plan["musik"].get("datei") else .3) * SR))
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
    gain = -14.0 - lufs if lufs > -60 else 0.0
    for _ in range(3):
        ffmpeg("-v", "error", *ein_args, "-af", f"volume={gain:.3f}dB,aresample=192000,{_begrenzer(n / SR)},aresample={SR}",
               "-ar", SR, "-c:a", "pcm_s24le", ziel)
        ist = lautheit("-i", ziel)[0]
        if lufs <= -60 or abs(ist + 14) < .3:
            break
        gain += max(-3, min(3, -14 - ist))
    roh.unlink()
    return ziel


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


def _zeit(s):
    c = max(0, round(s * 100))
    return f"{c // 360000}:{c // 6000 % 60:02}:{c // 100 % 60:02}.{c % 100:02}"


def _titel(plan, ziel):
    b, h = plan["groesse"]
    d, zeilen = plan["bilder"] / plan["fps"], []
    for text, a, e in ((plan["auftrag"].get("titel"), 0 if plan["format"] == "9:16" else .3, min(d * .4, 3.8)), (plan["auftrag"].get("abspann"), max(d * .6, d - 3.5), d - .1)):
        if text:
            t = re.sub(r"[{}\\]", "", text).replace("\n", " ")
            zeilen.append(f"Dialogue: 0,{_zeit(a)},{_zeit(e)},T,,0,0,0,,{{\\fad({80 if a == 0 else 350},450)}}{t}")
    if not zeilen:
        return False
    gr = round(min(b, h) * .085)
    ziel.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {b}
PlayResY: {h}
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: T,Sans,{gr},&H00FFFFFF,&H64000000,&H96000000,1,0,1,{gr * .035:.1f},{gr * .05:.1f},5,{b // 12},{b // 12},{h // 10}
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(zeilen) + "\n", encoding="utf-8")
    return True


def _abschluss(projekt, plan, arbeit, h):
    """Look über dem ganzen Video: Filter, LUT, Kinobalken."""
    liste = [tuple(f) for f in plan["auftrag"].get("filter", [])]
    lut = plan["auftrag"].get("lut")
    if lut:
        q = projekt.wurzel / lut
        if not q.is_file():
            raise MonkFehler(f"LUT-Datei fehlt: {lut}")
        shutil.copyfile(q, arbeit / "look.cube")
        liste.insert(0, ("lut", 1))
    f = [ef.filterkette(liste) + ",format=yuv420p"] if liste else []
    balken, (gb, gh) = plan["auftrag"].get("balken"), plan["groesse"]
    if balken and gb / gh < balken - .05 and gb > gh:
        y = round(h * (1 - gb / gh / balken) / 2)
        f.append(f"drawbox=0:0:iw:{y}:black:fill,drawbox=0:ih-{y}:iw:{y}:black:fill")
    return f


def rendere(projekt, cliplist, plan, vorschau=False, melde=print, ziel_art="standard"):
    from .plan import pruefe
    if ziel_art not in ZIELE:
        raise MonkFehler(f"Ziel \"{ziel_art}\" kenne ich nicht. Vorhanden: {', '.join(ZIELE)}")
    endung, vc, ac, kod = ZIELE[ziel_art]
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
    melde(f"Rendere {len(plan['plaetze'])} Szenen in {b}x{h} ...")
    with ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 2) // 2))) as pool:
        szenen = list(pool.map(lambda i: _szene(projekt, clips, plan, i, b, h, vorschau), range(len(plan["plaetze"]))))
    arbeit = projekt.pfad("cache", "bau", "x").parent
    (arbeit / "liste.txt").write_text("".join(f"file '../szenen/{s.name}'\n" for s in szenen), encoding="utf-8")
    fps, dauer = plan["fps"], plan["bilder"] / plan["fps"]
    f = ",".join([f"setpts=N/({fps}*TB)"] + _abschluss(projekt, plan, arbeit, h))      # Zeitstempel allein aus der Bildnummer
    if _titel(plan, arbeit / "titel.ass"):
        f += ",ass=titel.ass"
    f += f",fade=t=out:st={max(0, dauer - .8):.3f}:d=0.8"
    audio = ton(projekt, clips, plan, arbeit / "ton.wav")
    name = re.sub(r"[^\w.-]+", "_", projekt.wurzel.name).strip("_") or "video"
    ziel = projekt.pfad("fertig", f"{name}_v{plan['version']:03}{'_vorschau' if vorschau else '' if ziel_art == 'standard' else '_' + ziel_art}.{endung}")
    tmp = ziel.with_name("tmp_" + ziel.name)
    if vorschau:
        vc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", 26, "-pix_fmt", "yuv420p"]
    ffmpeg("-v", "error", "-f", "concat", "-safe", 0, "-i", "liste.txt", *(["-i", "ton.wav"] if audio else []),
           "-filter_complex", f"[0:v:0]trim=end_frame={plan['bilder']},{f}[aus]", "-map", "[aus]", *(["-map", "1:a:0", *ac] if audio else []),
           "-r", fps, *vc,      # kein -frames:v: FFmpeg 4 bricht damit auch die Tonspur zu früh ab
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           *(["-movflags", "+faststart"] if endung in ("mp4", "mov") else []), tmp, ein=arbeit)
    tmp.replace(ziel)
    return ziel
