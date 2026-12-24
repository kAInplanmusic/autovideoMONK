"""Prüft das fertige Video gegen den Plan und legt Kontaktbögen an."""
import json
import re
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .ff import ffmpeg, sonde
from .rendern import lautheit


def _bild(pfad, t, b=320):
    roh = ffmpeg("-ss", max(0, t), "-i", pfad, "-frames:v", 1, "-vf", f"scale={b}:180:force_original_aspect_ratio=decrease,pad={b}:180:(ow-iw)/2:(oh-ih)/2",
                 "-pix_fmt", "rgb24", "-f", "rawvideo", "-", roh=True)
    return Image.frombytes("RGB", (b, 180), roh[:b * 180 * 3]) if len(roh) >= b * 180 * 3 else Image.new("RGB", (b, 180))


def bogen(bilder, ziel, spalten=5):
    """bilder: Liste (Bild, Beschriftung)"""
    z = (len(bilder) + spalten - 1) // spalten
    aus, schrift = Image.new("RGB", (spalten * 330 + 10, z * 212 + 10), "#17191d"), ImageFont.load_default(size=15)
    d = ImageDraw.Draw(aus)
    for i, (b, t) in enumerate(bilder):
        x, y = 10 + i % spalten * 330, 10 + i // spalten * 212
        aus.paste(b, (x, y))
        while d.textlength(t, font=schrift) > 318 and len(t) > 4:
            t = t[:-2]
        d.text((x + 2, y + 182), t, fill="white", font=schrift)
    aus.save(ziel, quality=88)
    return ziel


def material_bogen(projekt, clips, augen=None, je_clip=3):
    bilder, ziele = [], []
    for c in clips:
        n = min(je_clip, max(1, int(c.info["dauer"] // 2)))
        bilder += [(c, c.info["dauer"] * (k + .5) / n) for k in range(n)]
    for s in range(0, len(bilder), 30):
        ziel = projekt.pfad("boegen", f"material_{s // 30 + 1:02}.jpg")
        ziele.append(bogen([(_bild(c.pfad, t), f"{c.name} @ {t:.0f}s") for c, t in bilder[s:s + 30]], ziel))
    return ziele


def pruefe_video(projekt, plan, video, m):
    fps, soll = plan["fps"], plan["bilder"]
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=nb_read_frames,start_time",
                        "-of", "json", str(video)], capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"][0]
    ist = int(s["nb_read_frames"])
    punkte = [("Bildzahl", ist == soll, f"{ist} von {soll}")]
    if sonde(video)["ton"]:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(video)],
                           capture_output=True, text=True)
        lang = r.stdout.strip().strip(",")          # MKV nennt nur die Gesamtdauer
        ab = abs((float(lang) if lang not in ("", "N/A") else sonde(video)["dauer"]) - soll / fps) * 1000
        punkte.append(("Tonlänge gleich Bildlänge", ab < 45, f"{ab:.0f} ms Unterschied"))
        i, tp = lautheit("-i", video)
        punkte.append(("Lautheit", i < -60 or -19 <= i <= -12.5, f"{i:.1f} LUFS, Spitze {tp:.1f} dBTP"))
        punkte.append(("Keine Übersteuerung", tp <= -.5, f"{tp:.1f} dBTP"))
    elif plan["musik"].get("datei") or any(p.get("originalton") for p in plan["plaetze"]):
        punkte.append(("Ton vorhanden", False, "Tonspur fehlt"))
    if plan["musik"].get("datei"):
        sch = np.array(m["schlaege"]) - plan["musik"]["ab_s"]
        a = [np.abs(sch - p["von"] / fps).min() * 1000 for p in plan["plaetze"][1:]]
        grenze = 1000 / fps / 2 + 1
        aus = sum(x > grenze for x in a)
        punkte.append(("Schnitte auf dem Schlag", aus == 0, f"größte Abweichung {max(a, default=0):.0f} ms, {aus} daneben"))
    # Die eingeblendete Uhr der Vorschau würde stehende und schwarze Bilder verdecken
    uhr = "drawbox=0:0:iw*0.35:ih*0.1:black:fill," if "_vorschau" in video.name else ""
    t = ffmpeg("-i", video, "-vf", uhr + "blackdetect=d=0.25:pix_th=0.06,freezedetect=n=-55dB:d=1.2", "-an", "-f", "null", "-")
    schwarz = [float(x) for x in re.findall(r"black_start:([\d.]+)", t) if float(x) < soll / fps - 1.2]
    punkte.append(("Keine Schwarzbilder", not schwarz, "bei " + ", ".join(f"{x:.1f}s" for x in schwarz) if schwarz else "keine"))
    starr = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", t)]
    stand = [p["nr"] for p in plan["plaetze"] if any(p["von"] / fps - .05 <= x < p["bis"] / fps for x in starr)]
    if sonde(video)["ton"] and -19 <= i < -15.5:
        stand_ton = [f"Ton bleibt mit {i:.1f} LUFS leiser als üblich (-14), weil die Musik starke Spitzen hat."]
    else:
        stand_ton = []
    hinweise = stand_ton + [f"Szene {n} bewegt sich kaum (Standbild?)" for n in stand]
    b = bogen([(_bild(video, (p["von"] + p["bis"]) / 2 / fps), f"{p['nr']}  {p['von'] / fps:.1f}s  {p['quelle']}") for p in plan["plaetze"]],
              projekt.pfad("boegen", f"schnitt_v{plan['version']:03}.jpg"))
    return {"bestanden": all(p[1] for p in punkte), "punkte": [{"was": a, "ok": bool(o), "wert": w} for a, o, w in punkte],
            "hinweise": hinweise, "bogen": str(b)}
