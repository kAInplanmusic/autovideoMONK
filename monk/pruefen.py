"""Prüft das fertige Video gegen den Plan und legt Kontaktbögen an."""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

from . import MonkFehler, gestaltung as g
from .effekte import UEBERGANG
from .ff import ffmpeg, lauf, sonde
from .rendern import lautheit, ziel_lautheit


def _bild(pfad, t, b, h):
    roh = ffmpeg("-ss", max(0, t), "-i", pfad, "-frames:v", 1, "-vf", f"scale={b}:{h}:force_original_aspect_ratio=decrease,pad={b}:{h}:(ow-iw)/2:(oh-ih)/2",
                 "-pix_fmt", "rgb24", "-f", "rawvideo", "-", roh=True)
    return Image.frombytes("RGB", (b, h), roh[:b * h * 3]) if len(roh) >= b * h * 3 else Image.new("RGB", (b, h))


def _bilder(auftraege):
    """Mehrere Standbilder [(Pfad, Zeit, Breite, Höhe)] gleichzeitig holen"""
    with ThreadPoolExecutor(min(6, (os.cpu_count() or 1) + 1)) as pool:
        return list(pool.map(lambda a: _bild(*a), auftraege))


def bogenform(b, h):
    """Die Zelle des Kontaktbogens, die am besten passt"""
    return min(g.ZELLE, key=lambda f: abs(np.log(b / h * g.ZELLE[f][1] / g.ZELLE[f][0])))


def _kurz(d, text, schrift, breite):
    if d.textlength(text, font=schrift) <= breite:
        return text
    while len(text) > 1 and d.textlength(text + "…", font=schrift) > breite:
        text = text[:-1]
    return text + "…"


def bogen(bilder, ziel, form="quer", spalten=None):
    """bilder: Liste (Bild, Nummer, Zeile daneben, Zeile darunter). Nummer und Zeit groß, damit es auch am Handy lesbar ist."""
    (b, h), spalten = g.ZELLE[form], spalten or g.SPALTEN[form]
    hoch = g.BOGEN_NUMMER + g.BOGEN_TEXT + 24
    z = (len(bilder) + spalten - 1) // spalten
    aus = Image.new("RGB", (spalten * (b + 10) + 10, z * (h + hoch) + 10), g.BOGEN_GRUND)
    gross, klein = g.schrift(g.BOGEN_NUMMER), g.schrift(g.BOGEN_TEXT)
    d = ImageDraw.Draw(aus)
    for i, (bild, nr, zusatz, unten) in enumerate(bilder):
        x, y = 10 + i % spalten * (b + 10), 10 + i // spalten * (h + hoch)
        aus.paste(bild, (x, y))
        grund = y + h + g.BOGEN_NUMMER
        d.text((x + 2, grund), nr, fill=g.BOGEN_SCHRIFT, font=gross, anchor="ls")
        nach = x + 2 + (d.textlength(nr, font=gross) + 12 if nr else 0)
        d.text((nach, grund), _kurz(d, zusatz, klein, x + b - nach), fill=g.BOGEN_SCHRIFT, font=klein, anchor="ls")
        d.text((x + 2, grund + g.BOGEN_TEXT + 10), _kurz(d, unten, klein, b - 4), fill=g.BOGEN_SCHRIFT, font=klein, anchor="ls")
    aus.save(ziel, quality=88)
    return ziel


def material_bogen(projekt, clips, augen=None, je_clip=3):
    bilder, ziele = [], []
    for c in clips:
        n = min(je_clip, max(1, int(c.info["dauer"] // 2)))
        bilder += [(c, c.info["dauer"] * (k + .5) / n) for k in range(n)]
    formen = [bogenform(c.info["breite"], c.info["hoehe"]) for c, _ in bilder]
    form = max(g.ZELLE, key=formen.count)
    je = g.SPALTEN[form] * 6
    for s in range(0, len(bilder), je):
        ziel = projekt.pfad("boegen", f"material_{s // je + 1:02}.jpg")
        teil = bilder[s:s + je]
        ziele.append(bogen([(x, "", f"ab {t:.0f} s", c.name) for x, (c, t) in zip(_bilder([(c.pfad, t, *g.ZELLE[form]) for c, t in teil]), teil)], ziel, form))
    return ziele


def _paare(alt, neu):
    """[(alte Szene, neue Szene)]: gleich viele nach der Nummer, sonst nach derselben Stelle im Material"""
    a, b = alt["plaetze"], neu["plaetze"]
    if len(a) == len(b):
        return list(zip(a, b))
    da = {(s["quelle"], round(s["ab_s"], 1)): s for s in a}
    return [(da[k], s) for s in b if (k := (s["quelle"], round(s["ab_s"], 1))) in da]


def vergleich(projekt, alt, neu, hoechstens=6):
    """Vorher und nachher nebeneinander, nur Szenen, die sichtbar anders sind. None, wenn es nichts zu zeigen gibt."""
    videos = [min(projekt.fertige(p["version"]), key=lambda f: f.stat().st_size, default=None) for p in (alt, neu)]         # die Vorschau ist schneller gelesen
    if alt["version"] == neu["version"] or not all(v and v.stat().st_size for v in videos):
        return None
    form, paare, holen = bogenform(*neu["groesse"]), _paare(alt, neu), []
    for a, b in paare:
        halb = min((s["bis"] - s["von"]) / p["fps"] for s, p in ((a, alt), (b, neu))) / 2
        holen += [(v, s["von"] / p["fps"] + halb, *g.ZELLE[form]) for v, s, p in zip(videos, (a, b), (alt, neu))]
    try:
        bilder = _bilder(holen)
    except MonkFehler:          # Das alte Video ist beschädigt. Die Änderung selbst ist fertig und darf daran nicht scheitern.
        return None

    def anders(x, y):
        d = np.abs(np.asarray(x, int) - np.asarray(y, int)).max(2) > 24
        d[:d.shape[0] // 8, :d.shape[1] // 3] = False           # die Uhr der Vorschau
        return float(d.mean())
    gezeigt = sorted(sorted((i for i in range(len(paare)) if anders(*bilder[2 * i:2 * i + 2]) > .005), key=lambda i: -anders(*bilder[2 * i:2 * i + 2]))[:hoechstens])
    if not gezeigt:
        return None
    zeilen = [(bilder[2 * i + k], str(paare[i][k]["nr"]), wort, paare[i][k]["quelle"]) for i in gezeigt for k, wort in enumerate(("vorher", "nachher"))]
    return bogen(zeilen, projekt.pfad("boegen", f"vergleich_v{neu['version']:03}.jpg"), form, 2 if g.SPALTEN[form] < 4 else 4)


def pruefe_video(projekt, plan, video, m):
    """Ton messen, Bild auf Schwarz und Stillstand prüfen und Kontaktbogen holen laufen nebeneinander."""
    with ThreadPoolExecutor(3) as pool:
        # Die eingeblendete Uhr der Vorschau würde stehende und schwarze Bilder verdecken
        uhr = "drawbox=0:0:iw*0.35:'max(ih*0.1,iw*0.06)':black:fill," if "_vorschau" in video.name else ""
        bild = pool.submit(ffmpeg, "-i", video, "-vf", uhr + "blackdetect=d=0.25:pix_th=0.06,freezedetect=n=-55dB:d=1.2", "-an", "-f", "null", "-")
        klang = pool.submit(lautheit, "-i", video) if sonde(video)["ton"] else None
        form = bogenform(*plan["groesse"])
        bilder = pool.submit(_bilder, [(video, (p["von"] + p["bis"]) / 2 / plan["fps"], *g.ZELLE[form]) for p in plan["plaetze"]])
        return _werte_aus(projekt, plan, video, m, bild, klang, form, bilder)


def _werte_aus(projekt, plan, video, m, bild, klang, form, bilder):
    fps, soll = plan["fps"], plan["bilder"]
    r = lauf(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets,start_time",
                        "-of", "json", str(video)], text=True)
    s = json.loads(r.stdout)["streams"][0]
    ist = int(s["nb_read_packets"])
    punkte = [("Bildzahl", ist == soll, f"{ist} von {soll}")]
    i, (gb, gh) = sonde(video), plan["groesse"]
    b, h = i["pixel"]           # gespeicherte Bildpunkte, "breite" ist bei gestauchten Bildern schon umgerechnet
    klein = "_vorschau" in video.name           # die Vorschau ist kleiner, aber gleich geformt
    k = max(b, h) / max(gb, gh) if klein else 1
    punkte.append(("Bildgröße", not i["gestaucht"] and max(abs(b - gb * k), abs(h - gh * k)) <= klein * 1.01, f"{b}x{h}"))
    if klang:
        r = lauf(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(video)], text=True)
        lang = r.stdout.strip().strip(",")          # MKV nennt nur die Gesamtdauer
        ab = abs((float(lang) if lang not in ("", "N/A") else sonde(video)["dauer"]) - soll / fps) * 1000
        punkte.append(("Tonlänge gleich Bildlänge", ab < 45, f"{ab:.0f} ms Unterschied"))
        i, tp = klang.result()
        punkte.append(("Lautheit", i < -60 or ziel_lautheit(plan) - 5 <= i <= -12.5, f"{i:.1f} LUFS, Spitze {tp:.1f} dBTP"))
        punkte.append(("Keine Übersteuerung", tp <= -.5, f"{tp:.1f} dBTP"))
    elif plan["musik"].get("datei"):
        punkte.append(("Ton vorhanden", False, "Tonspur fehlt"))
    elif any(p.get("originalton") for p in plan["plaetze"]):
        punkte.append(("Ton", True, "die gewählten Stellen sind stumm"))
    if plan["musik"].get("datei") and not (plan["auftrag"].get("bauart") and not plan["musik"].get("takt_sicher")):
        sch = np.array(m["schlaege"]) - plan["musik"]["ab_s"]
        a = [np.abs(sch - p["von"] / fps).min() * 1000 for p in plan["plaetze"][1:]]
        grenze = 1000 / fps / 2 + 1
        aus = sum(x > grenze for x in a)
        punkte.append(("Schnitte auf dem Schlag", aus == 0, f"größte Abweichung {max(a, default=0):.0f} ms, {aus} daneben"))
    t = bild.result()
    blenden = [(p["von"] / fps - .1, p["von"] / fps + UEBERGANG["schwarz"][1] + .1) for p in plan["plaetze"] if p.get("uebergang") == "schwarz"]      # gewolltes Schwarz
    schwarz = [float(x) for x, y in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", t)
               if float(x) < soll / fps - 1.2 and not any(a <= float(x) and float(y) <= b for a, b in blenden)]
    punkte.append(("Keine Schwarzbilder", not schwarz, "bei " + ", ".join(f"{x:.1f}s" for x in schwarz) if schwarz else "keine"))
    starr = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", t)]
    stand = [p["nr"] for p in plan["plaetze"] if any(p["von"] / fps - .05 <= x < p["bis"] / fps for x in starr)]
    if klang and ziel_lautheit(plan) - 5 <= i < ziel_lautheit(plan) - 1.5:
        stand_ton = [f"Ton bleibt mit {i:.1f} LUFS leiser als üblich (-14), weil die Musik starke Spitzen hat."]
    else:
        stand_ton = []
    hinweise = stand_ton + [f"Szene {n} bewegt sich kaum (Standbild?)" for n in stand]
    breit = g.ZELLE[form][0] >= 320
    b = bogen([(x, str(p["nr"]),
                f"{p['von'] / fps:.1f} s" + (f" · {(p['bis'] - p['von']) / fps:.1f} s lang" if breit else ""),
                (f"{(p['bis'] - p['von']) / fps:.1f} s · " if not breit else "") + p["quelle"]) for x, p in zip(bilder.result(), plan["plaetze"])],
              projekt.pfad("boegen", f"schnitt_v{plan['version']:03}.jpg"), form)
    return {"bestanden": all(p[1] for p in punkte), "punkte": [{"was": a, "ok": bool(o), "wert": w} for a, o, w in punkte],
            "hinweise": hinweise, "bogen": str(b)}
