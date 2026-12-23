"""Rendern: jede Szene einzeln mit exakter Bildzahl, Ton getrennt samplegenau gemischt, am Ende ein Zusammenbau.

Bild und Ton entstehen getrennt und werden nur über Bildnummern verbunden. Dadurch kann sich kein Versatz aufsummieren.
Unveränderte Szenen kommen beim nächsten Rendern aus dem Cache.
"""
import hashlib
import os
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import MonkFehler
from .ff import ffmpeg, filter_da
from .musik import lade

SR = 48000
UEBERBLENDUNG_S = .4


def _bildfilter(info, b, h, fps, lage=.5):
    f = ["setpts=PTS-STARTPTS"]
    if info.get("hdr") and filter_da("zscale") and filter_da("tonemap"):
        f += ["zscale=t=linear:npl=100", "format=gbrpf32le", "zscale=p=bt709", "tonemap=hable:desat=0", "zscale=t=bt709:m=bt709:r=tv"]
    f += [f"fps={fps}"]
    quelle, ziel = info["breite"] / max(1, info["hoehe"]), b / h
    if ziel > 1.2 and quelle < .9:      # Hochkant in Querformat: unscharfer Hintergrund statt schwarzer Balken
        return ",".join(f) + (f",split=2[hg][vg];[hg]scale={b // 8}:{h // 8}:force_original_aspect_ratio=increase,crop={b // 8}:{h // 8},"
                              f"boxblur=6:2,scale={b}:{h},eq=brightness=-0.12[hi];[vg]scale=-2:{h}[vo];[hi][vo]overlay=(W-w)/2:0,setsar=1,format=yuv420p")
    f += [f"scale={b}:{h}:force_original_aspect_ratio=increase:flags=bicubic", f"crop={b}:{h}:(iw-ow)*{min(1, max(0, float(lage)))}:(ih-oh)/2", "setsar=1", "format=yuv420p"]
    return ",".join(f)


def _szene(projekt, clips, plan, i, b, h, schnell):
    fps, s = plan["fps"], plan["plaetze"][i]
    n = s["bis"] - s["von"]
    vor = plan["plaetze"][i - 1] if i else None
    weich = s["uebergang"] == "weich" and vor is not None
    k = min(round(UEBERBLENDUNG_S * fps), n // 2) if weich else 0
    c = clips[s["quelle"]]
    teile = [str(c.pfad), c.pfad.stat().st_mtime_ns, s["ab_s"], n, b, h, fps, schnell, s.get("ausschnitt", .5), 5]
    if weich:
        cv = clips[vor["quelle"]]
        vor_ab = vor["ab_s"] + (vor["bis"] - vor["von"]) / fps
        teile += [str(cv.pfad), vor_ab, k, vor.get("ausschnitt", .5)]
    ziel = projekt.pfad("cache", "szenen", hashlib.sha1("|".join(map(str, teile)).encode()).hexdigest()[:24] + ".mkv")
    if ziel.exists():
        return ziel
    tmp = ziel.with_name(f"tmp_{os.getpid()}_{i}_{ziel.name}")
    halt = "tpad=stop_mode=clone:stop_duration=600"       # Quelle zu kurz: letztes Bild hält an, Bildzahl bleibt exakt
    ein = ["-ss", s["ab_s"], "-i", c.pfad]
    if weich:
        # Vorgänger läuft k Bilder weiter und wird ausgeblendet
        ein += ["-ss", max(0, min(vor_ab, cv.info["dauer"] - 2 / max(1, cv.info["fps"]))), "-i", cv.pfad]
        kette = (f"[0:v:0]{_bildfilter(c.info, b, h, fps, s.get('ausschnitt', .5))},{halt},trim=end_frame={n},setpts=PTS-STARTPTS[neu];"
                 f"[1:v:0]{_bildfilter(cv.info, b, h, fps, vor.get('ausschnitt', .5)).replace('[hg]', '[hg2]').replace('[vg]', '[vg2]').replace('[hi]', '[hi2]').replace('[vo]', '[vo2]')},"
                 f"{halt},trim=end_frame={k},setpts=PTS-STARTPTS,format=yuva420p,fade=t=out:st=0:d={k / fps}:alpha=1[alt];"
                 f"[neu][alt]overlay=eof_action=pass,format=yuv420p[v]")
    else:
        kette = f"[0:v:0]{_bildfilter(c.info, b, h, fps, s.get('ausschnitt', .5))},{halt}[v]"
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
        c = clips[s["quelle"]]
        roh = ffmpeg("-ss", s["ab_s"], "-t", (b - a) / SR + .1, "-i", c.pfad, "-map", "0:a:0", "-ac", 2, "-ar", SR, "-f", "f32le", "-", roh=True)
        x = np.frombuffer(roh, np.float32).reshape(-1, 2)[:b - a].copy()
        if not len(x):
            continue
        r = min(480, len(x) // 2)     # 10 ms Blende gegen Knackser
        if r:
            x[:r] *= np.linspace(0, 1, r)[:, None]
            x[-r:] *= np.linspace(1, 0, r)[:, None]
        pegel = float(np.sqrt(np.mean(x ** 2)))
        if pegel > 10 ** (-55 / 20):  # Stille nicht hochziehen
            spur[a:a + len(x)] = x * min(8.0, 10 ** (-19 / 20) / pegel)
            _rampe(duck, a, b, 10 ** (-9 / 20), int(.25 * SR))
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
        ffmpeg("-v", "error", *ein_args, "-af", f"volume={gain:.3f}dB,aresample=192000,alimiter=limit=0.82:attack=3:release=60:level=0:latency=1,aresample={SR}",
               "-ar", SR, "-c:a", "pcm_s24le", ziel)
        ist = lautheit("-i", ziel)[0]
        if lufs <= -60 or abs(ist + 14) < .3:
            break
        gain += max(-3, min(3, -14 - ist))
    roh.unlink()
    return ziel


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
    for text, a, e in ((plan["auftrag"].get("titel"), .3, min(d * .4, 3.8)), (plan["auftrag"].get("abspann"), max(d * .6, d - 3.5), d - .1)):
        if text:
            t = re.sub(r"[{}\\]", "", text).replace("\n", " ")
            zeilen.append(f"Dialogue: 0,{_zeit(a)},{_zeit(e)},T,,0,0,0,,{{\\fad(350,450)}}{t}")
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


def rendere(projekt, cliplist, plan, vorschau=False, melde=print):
    from .plan import pruefe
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
    f = f"setpts=N/({fps}*TB)"      # Zeitstempel allein aus der Bildnummer
    if _titel(plan, arbeit / "titel.ass"):
        f += ",ass=titel.ass"
    f += f",fade=t=out:st={max(0, dauer - .8):.3f}:d=0.8"
    audio = ton(projekt, clips, plan, arbeit / "ton.wav")
    name = re.sub(r"[^\w.-]+", "_", projekt.wurzel.name).strip("_") or "video"
    ziel = projekt.pfad("fertig", f"{name}_v{plan['version']:03}{'_vorschau' if vorschau else ''}.mp4")
    tmp = ziel.with_name("tmp_" + ziel.name)
    ffmpeg("-v", "error", "-f", "concat", "-safe", 0, "-i", "liste.txt", *(["-i", "ton.wav"] if audio else []),
           "-vf", f, "-map", "0:v:0", *(["-map", "1:a:0", "-c:a", "aac", "-b:a", "256k"] if audio else []),
           "-frames:v", plan["bilder"], "-r", fps, "-c:v", "libx264", "-preset", "ultrafast" if vorschau else "medium",
           "-crf", 26 if vorschau else 18, "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-movflags", "+faststart", tmp, ein=arbeit)
    tmp.replace(ziel)
    return ziel
