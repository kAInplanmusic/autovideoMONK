#!/usr/bin/env python3
"""regula.py - Kern von autovideoMONK (Machbarkeitsnachweis, kein fertiges Produkt)
  schnitt  woerter.json medium.mp4 regel.json aus.otio   Rohschnitt nach Regel, jeder Schnitt mit Grund
  lerne    woerter.json maschine.otio mensch.otio regel.json neu.json   Widerspruch -> neue Regel
  hoere    medium.mp4 woerter.json                        Transkript mit Wortzeiten (lokal)
  render   schnitt.otio aus.mp4                           bildgenau, Ton synchron (ein FFmpeg-Filtergraph)
woerter.json: [{"t":"Wort","a":Start_s,"b":Ende_s}, ...]   Annahme: 25 fps, ein Quellmedium.
Braucht: FFmpeg und pip install opentimelineio OpenTimelineIO-Plugins faster-whisper "av<17"
"""
import json, sys, statistics as st
import opentimelineio as otio
FPS = 25
MIN_BELEGE, MIN_EINIG = 5, 0.8      # ab wann aus Korrekturen eine Regel wird
START = {"version": 1, "pause_ab_s": 0.6, "regeln": {
    k: {"nachklang_f": 3, "vorlauf_f": 3, "pause_stehen_lassen": False, "belege": 0}
    for k in ("satzende", "frage", "satzmitte")}}

def pausen(w, ab):
    """Alle Luecken zwischen Woertern samt Kontext."""
    for i in range(len(w) - 1):
        if w[i+1]["a"] - w[i]["b"] >= ab:
            e = w[i]["t"][-1]
            yield i, w[i]["b"], w[i+1]["a"], "frage" if e == "?" else "satzende" if e in ".!" else "satzmitte"

def schneide(w, regel):
    start, out, grund = max(0, w[0]["a"] - .12), [], "Anfang"
    for i, b, a, k in pausen(w, regel["pause_ab_s"]):
        r = regel["regeln"][k]
        if r["pause_stehen_lassen"]: continue
        ende, neu = b + r["nachklang_f"]/FPS, a - r["vorlauf_f"]/FPS
        if neu - ende < 2/FPS: continue
        out.append((start, ende, grund))
        start, grund = neu, f"{k}: Pause {a-b:.2f}s nach '{w[i]['t']}' (Regel v{regel['version']}, {r['belege']} Belege)"
    return out + [(start, w[-1]["b"] + .3, grund)]

def schreibe(cuts, medium, ziel):
    import pathlib
    tl = otio.schema.Timeline("autovideoMONK"); url = pathlib.Path(medium).resolve().as_uri()
    for art in ("Video", "Audio"):
        tr = otio.schema.Track(name=art[0] + "1", kind=art)
        for n, (a, b, g) in enumerate(cuts):
            f0, f1 = round(a*FPS), round(b*FPS)
            tr.append(otio.schema.Clip(f"schnitt_{n+1:03}", otio.schema.ExternalReference(url,
                otio.opentime.TimeRange(otio.opentime.RationalTime(0, FPS), otio.opentime.RationalTime(round(cuts[-1][1]*FPS)+50, FPS))),
                otio.opentime.TimeRange(otio.opentime.RationalTime(f0, FPS), otio.opentime.RationalTime(f1-f0, FPS)),
                metadata={"monk": {"grund": g}}))
        tl.tracks.append(tr)
    otio.adapters.write_to_file(tl, ziel)

def lies(pfad):
    """Benutzte Quellbereiche in Frames. Nur Zeiten zaehlen, damit jeder NLE-Umweg funktioniert."""
    tl = otio.adapters.read_from_file(pfad)
    tr = next(t for t in tl.tracks if t.kind == "Video")
    return [(int(c.source_range.start_time.rescaled_to(FPS).value), int(c.source_range.end_time_exclusive().rescaled_to(FPS).value)) for c in tr if isinstance(c, otio.schema.Clip)]

def verhalten(w, cuts, ab):
    """Was wurde in jeder Pause wirklich gemacht? None = stehen gelassen."""
    for i, b, a, k in pausen(w, ab):
        m, fb, fa = (a+b)/2*FPS, b*FPS, a*FPS
        # Schnitt = benachbarte Clips, deren Luecke in dieser Pause liegt
        s = next(((x[1], y[0]) for x, y in zip(cuts, cuts[1:]) if x[1] < y[0] and x[1] >= fb-3 and y[0] <= fa+3), None)
        yield i, k, None if s is None else (s[0]-fb, fa-s[1])

def lerne(w, masch, mensch, regel):
    neu = json.loads(json.dumps(regel)); neu["version"] += 1; log = []
    H = list(verhalten(w, mensch, regel["pause_ab_s"]))
    for k, r in neu["regeln"].items():
        h = [x for _, kk, x in H if kk == k]
        if len(h) < MIN_BELEGE: log.append(f"{k}: nur {len(h)} Belege, bleibt offen"); continue
        still = sum(x is None for x in h) / len(h)
        r["belege"] += len(h)
        if still >= MIN_EINIG: r["pause_stehen_lassen"] = True; log.append(f"{k}: Pause stehen lassen ({still:.0%} von {len(h)})"); continue
        g = [x for x in h if x is not None]
        for name, j in (("nachklang_f", 0), ("vorlauf_f", 1)):
            d = [x[j] - r[name] for x in g]; med = st.median(d)
            einig = sum(abs(x) >= 1 and (x > 0) == (med > 0) for x in d) / len(d)
            streu = st.median(abs(x - med) for x in d)          # Handschrift muss groesser sein als das Zittern
            if abs(med) >= 2 and abs(med) > 1.5*streu and einig >= MIN_EINIG:
                alt = r[name]; r[name] = round(alt + med); log.append(f"{k}.{name}: {alt} -> {r[name]} Frames ({einig:.0%} von {len(d)} einig)")
    neu["protokoll"] = regel.get("protokoll", []) + [{"version": neu["version"], "gelernt": log}]
    return neu

def hoere(medium, ziel):
    from faster_whisper import WhisperModel
    seg, _ = WhisperModel("small", device="cpu", compute_type="int8").transcribe(medium, language="de", word_timestamps=True)
    w = [dict(t=x.word.strip(), a=round(x.start, 3), b=round(x.end, 3)) for s in seg for x in s.words]
    json.dump(w, open(ziel, "w", encoding="utf-8"), ensure_ascii=False, indent=0); print(len(w), "Woerter")

def render(schnitt, ziel):
    import subprocess
    from urllib.parse import urlparse, unquote
    c = lies(schnitt); clip = otio.adapters.read_from_file(schnitt).find_clips()[0]
    f = "".join(f"[0:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={a/FPS}:{b/FPS},asetpts=PTS-STARTPTS,"
        f"afade=t=in:d=0.01,afade=t=out:st={(b-a)/FPS-.01}:d=0.01[a{i}];" for i, (a, b) in enumerate(c))
    f += "".join(f"[v{i}][a{i}]" for i in range(len(c))) + f"concat=n={len(c)}:v=1:a=1[v][a]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", unquote(urlparse(clip.media_reference.target_url).path), "-filter_complex", f,
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-ar", "48000", ziel], check=True)

def main(a):
    J = lambda p: json.load(open(p, encoding="utf-8"))
    if a[0] == "schnitt": schreibe(schneide(J(a[1]), J(a[3]) if a[3] != "-" else START), a[2], a[4])
    elif a[0] == "lerne":
        n = lerne(J(a[1]), lies(a[2]), lies(a[3]), J(a[4]) if a[4] != "-" else START)
        json.dump(n, open(a[5], "w", encoding="utf-8"), ensure_ascii=False, indent=2); print("\n".join(n["protokoll"][-1]["gelernt"]))
    elif a[0] == "hoere": hoere(*a[1:3])
    elif a[0] == "render": render(*a[1:3])
    else: print(__doc__)
if __name__ == "__main__": main(sys.argv[1:] or ["?"])
