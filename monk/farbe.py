"""Farben nach einem Vorbild: dunkelste, mittlere und hellste Stelle je Farbkanal messen und die Szenen dorthin schieben, dazu die Sattheit."""
import re
import tempfile
from pathlib import Path

import numpy as np

from . import MonkFehler
from .ff import ffmpeg

STAERKE = .7            # nicht ganz bis zum Vorbild, sonst sieht jede Szene gleich eingefärbt aus
GRENZE, STICH = .2, .09  # so weit darf ein Punkt höchstens wandern: in der Helligkeit, und als Farbstich darüber hinaus
STUFEN = (2, 25, 50, 75, 98)


def miss(bild):
    """bild: RGB, 0 bis 255 -> {"kanal": 3 x 5 Werte von 0 bis 1, "satt": Sattheit}"""
    x = bild.reshape(-1, 3).astype(np.float32) / 255
    hell = x.max(1)
    satt = (hell - x.min(1))[hell > .08]
    return {"kanal": np.percentile(x, STUFEN, axis=0).T, "satt": float(satt.mean()) if len(satt) else 0.0}


def _aus_datei(f, ab=0.0, dauer=None):
    b, h = 240, 136
    bilder = ["-ss", ab, "-t", dauer] if dauer else []
    roh = ffmpeg("-v", "error", *bilder, "-i", f, "-map", "0:v:0", "-an", "-vf", (f"fps={3 / dauer:.4f}," if dauer else "") + f"scale={b}:{h}:flags=area,format=rgb24", "-frames:v", 3,
                 "-f", "rawvideo", "-", roh=True)
    n = len(roh) // (b * h * 3)
    if not n:
        raise MonkFehler(f"Das Vorbild kann ich nicht lesen: {getattr(f, 'name', f)}")
    return np.frombuffer(roh, np.uint8, n * b * h * 3).reshape(-1, 3)


def lies_vorbild(projekt, plan, clips, wunsch):
    """Wunsch (Dateiname, „?“ oder Szenennummer) -> {"name", "kanal", "satt"} zum Merken im Auftrag"""
    if isinstance(wunsch, int):
        if not 1 <= wunsch <= len(plan["plaetze"]):
            raise MonkFehler(f"Szene {wunsch} gibt es nicht. Das Video hat {len(plan['plaetze'])} Szenen.")
        s = plan["plaetze"][wunsch - 1]
        c = next(c for c in clips if c.name == s["quelle"])
        w, name = miss(_aus_datei(c.pfad, s["ab_s"], (s["bis"] - s["von"]) / plan["fps"])), f"Szene {wunsch}"
    else:
        alle = [*projekt.bilder(), *projekt.videos()]
        f = next((f for f in alle if (f.stem.lower().startswith(("vorbild", "referenz", "reference")) if wunsch == "?" else wunsch.lower() in (f.name.lower(), projekt.rel(f).lower()))), None)
        if f is None:
            raise MonkFehler("Leg ein Bild mit den gewünschten Farben in den Projektordner und nenn es vorbild.jpg." if wunsch == "?" else f"Das Vorbild {wunsch} finde ich nicht im Projektordner.")
        c = next((c for c in clips if c.name == projekt.rel(f)), None)
        w, name = miss(_aus_datei(f, 0, c.info["dauer"]) if c else _aus_foto(f)), projekt.rel(f)
    return {"name": name, "kanal": np.round(w["kanal"], 4).tolist(), "satt": round(w["satt"], 4)}


def _aus_foto(f):
    from PIL import Image, ImageOps
    try:
        with Image.open(f) as x:
            return np.asarray(ImageOps.exif_transpose(x).convert("RGB").resize((240, 160))).reshape(-1, 3)
    except (OSError, ValueError):
        raise MonkFehler(f"Das Vorbild kann ich nicht lesen: {f.name}")


def kurve(ist, soll):
    """{"kanal": je Farbe [[von, nach]], "satt": Faktor}. Steigt immer, damit nichts kippt."""
    aus, ist_k, soll_k = [], np.asarray(ist["kanal"]), np.asarray(soll["kanal"])
    hell = np.clip(STAERKE * (soll_k - ist_k).mean(0), -GRENZE, GRENZE)
    stich = np.clip(STAERKE * ((soll_k - ist_k) - (soll_k - ist_k).mean(0)), -STICH, STICH)
    for i, d in zip(ist_k, stich):
        punkte, letzt = [], (-1.0, -1.0)
        for a, weg in zip(i, hell + d):
            y = float(np.clip(a + weg, 0, 1))
            if a - letzt[0] < .04:
                continue
            y = float(np.clip(y, letzt[1] + .35 * (a - max(0, letzt[0])), letzt[1] + 2.5 * (a - max(0, letzt[0])))) if letzt[0] >= 0 else y
            letzt = (float(a), min(1.0, y))
            punkte.append([round(letzt[0], 3), round(letzt[1], 3)])
        aus.append(punkte)
    satt = np.clip((soll["satt"] / max(.02, ist["satt"])) ** (.6 * STAERKE), .3, 1.45) if soll["satt"] > .02 else 0.0       # ein graues Vorbild macht grau
    return {"kanal": aus, "satt": round(float(satt), 3)}


def als_filter(k):
    teile = []
    for f, punkte in zip("rgb", k["kanal"]):
        p = list(punkte)
        if p[0][0] > .02:
            p.insert(0, [0, max(0.0, round(p[0][1] - p[0][0], 3))])
        if p[-1][0] < .98:
            p.append([1, min(1.0, round(p[-1][1] + (1 - p[-1][0]), 3))])
        teile.append(f"{f}='" + " ".join(f"{a}/{b}" for a, b in p) + "'")
    return "curves=" + ":".join(teile) + (f",eq=saturation={k['satt']}" if k["satt"] != 1 else "")


def nach_vorbild(plan, idx):
    """Setzt je Szene die Kurve zum gemessenen Vorbild, oder nimmt sie wieder weg"""
    soll = plan["auftrag"].get("vorbild")
    for s in plan["plaetze"]:
        lang = max(.4, (s["bis"] - s["von"]) / plan["fps"])
        alle = [s, *(s.get("dazu") or {}).get("teile", []), *([s["hinten"]] if (s.get("hinten") or {}).get("quelle") else [])]
        for x in alle:
            x.pop("kurve", None)
        if not isinstance(soll, dict) or soll["name"] == f"Szene {s['nr']}":
            continue
        for x in alle:
            if c := idx.get(x["quelle"]):
                x["kurve"] = kurve(miss(_aus_datei(c.pfad, x["ab_s"], lang)), soll)


# --- Aufnahmen verbessern ---------------------------------------------------------------
RAUSCHT = 1.6          # ab hier sieht man das Rauschen, gemessen in Helligkeitsstufen von 255


def rauschen(clip, ab, dauer):
    """Bildrauschen in Helligkeitsstufen: Was sich zwischen zwei Nachbarbildern in glatten Flächen ändert"""
    n, b, h = 4, 480, 270
    roh = ffmpeg("-v", "error", "-ss", max(0, ab), "-t", max(.4, dauer), "-i", clip.pfad, "-map", "0:v:0", "-an", "-vf", f"crop='min(iw,{b})':'min(ih,{h})',format=gray",
                 "-frames:v", n, "-f", "rawvideo", "-", roh=True)
    b, h = min(b, clip.info["breite"]), min(h, clip.info["hoehe"])
    zahl = len(roh) // (b * h)
    if zahl < 1 or min(b, h) < 24:
        return 0.0
    x = np.frombuffer(roh, np.uint8, zahl * b * h).reshape(zahl, h, b).astype(np.float32)
    # Muster, das Flächen, Kanten und Verläufe weglässt und nur das Körnige übrig lässt
    k = x[:, :-2, :-2] - 2 * x[:, :-2, 1:-1] + x[:, :-2, 2:] - 2 * (x[:, 1:-1, :-2] - 2 * x[:, 1:-1, 1:-1] + x[:, 1:-1, 2:]) + x[:, 2:, :-2] - 2 * x[:, 2:, 1:-1] + x[:, 2:, 2:]
    k = np.abs(k[:, :k.shape[1] // 16 * 16, :k.shape[2] // 16 * 16]).reshape(zahl, -1, 16, k.shape[2] // 16, 16).mean((2, 4))
    return float(np.percentile(k, 20) * (np.pi / 2) ** .5 / 6)          # das ruhigste Fünftel der Fläche, sonst zählt Gras als Rauschen


def entrausche(r):
    """Kette gegen gemessenes Rauschen r. Je mehr es rauscht, desto größere Unterschiede zwischen Nachbarn gelten als Rauschen."""
    return f"hqdn3d={1.9 * r:.1f}:{1.4 * r:.1f}:{2.3 * r:.1f}:{1.7 * r:.1f}"


def verbesserung(clip, s, plan):
    """[["entrauschen", gemessenes Rauschen], ["schaerfe", Stärke]] für diese Szene: Rauschen mindern, wo es rauscht, und nachschärfen, wo das Bild vergrößert wird"""
    from .plan import vergroesserung
    aus, eigen = [], {f[0] for f in (s.get("filter") or []) + (plan["auftrag"].get("filter") or [])}
    if clip.info.get("foto") or s.get("dazu") or s.get("hinten"):
        return aus
    if (r := rauschen(clip, s["ab_s"], (s["bis"] - s["von"]) / plan["fps"])) >= RAUSCHT and "entrauschen" not in eigen:
        aus.append(["entrauschen", round(min(r, 16), 1)])
    if (mal := vergroesserung(clip.info, *plan["groesse"]) * float(s.get("nah") or 1)) > 1.15 and "schaerfe" not in eigen:
        aus.append(["schaerfe", round(float(np.clip((mal - 1) * .35, .12, .5)), 2)])
    return aus


def verbessere(plan, idx):
    """Misst jede Szene neu, denn seit der letzten Fassung kann etwas anderes darin stehen. Liefert Meldungen."""
    for s in plan["plaetze"]:
        s.pop("besser", None)
    au = plan.get("auftrag")
    if not isinstance(au, dict) or not au.get("verbessern"):
        return []
    n = {"entrauschen": 0, "schaerfe": 0}
    for s in plan["plaetze"]:
        if (c := idx.get(s["quelle"])) and (neu := verbesserung(c, s, plan)):
            s["besser"] = neu
            for f, _ in neu:
                n[f] += 1
    teile = [f"{n[k]} {'Szene' if n[k] == 1 else 'Szenen'} {w}" for k, w in (("entrauschen", "vom Rauschen befreit"), ("schaerfe", "beim Vergrößern nachgeschärft")) if n[k]]
    return ["Verbessert: " + (" und ".join(teile) + ". Was nicht gefilmt wurde, kommt dadurch nicht dazu." if teile else "nichts nötig, die Aufnahmen rauschen kaum und sind groß genug.")]


# --- Eigene Farbtabellen ------------------------------------------------------------------
NICHT_IN_TABELLE = {"korn", "grobkorn", "vignette", "gluehen", "lichthof", "unschaerfe", "bewegungsunschaerfe", "schaerfe", "entrauschen", "farbsaum", "objektiv", "entflackern", "farbverlaufen",
                    "skizze", "spiegel", "dunst_weg"}


def tabelle(kette, ziel, name, kanten=33):
    """Schreibt eine Farbtabelle (.cube): Jede Farbe läuft einmal durch die Filterkette, das Ergebnis wird abgelesen."""
    n, block = kanten, 8           # je Farbe eine kleine Fläche, damit die gröbere Farbauflösung im Video nichts vermischt
    g = np.round(np.linspace(0, 255, n)).astype(np.uint8)
    farben = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)[:, ::-1]          # Rot läuft am schnellsten
    spalten = n * n
    bild = farben.reshape(n, spalten, 3).repeat(block, 0).repeat(block, 1)
    with tempfile.TemporaryDirectory(prefix="monk_") as o:
        (Path(o) / "farben.rgb").write_bytes(bild.tobytes())
        roh = ffmpeg("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{spalten * block}x{n * block}", "-i", "farben.rgb", "-vf", f"{kette},format=rgb24",
                     "-frames:v", 1, "-f", "rawvideo", "-", roh=True, ein=o)
    x = np.frombuffer(roh, np.uint8).reshape(n * block, spalten * block, 3)[block // 2::block, block // 2::block].reshape(-1, 3) / 255
    ziel.write_text(f'TITLE "{name}"\nLUT_3D_SIZE {n}\n' + "\n".join(f"{r:.5f} {gr:.5f} {b:.5f}" for r, gr, b in x) + "\n", encoding="utf-8")
    return ziel


def tabelle_von(p, wunsch):
    """„super8“, „vhs“ oder „vorbild.jpg“ -> (Datei im Projektordner, was nicht hineinpasst)"""
    from . import effekte as ef
    if re.search(r"\.(?:jpe?g|png|webp|heic|mp4|mov|mkv)$", wunsch, re.I):
        soll = lies_vorbild(p, {"plaetze": []}, [], wunsch)
        neutral = {"kanal": [[.06, .25, .5, .75, .94]] * 3, "satt": .25}        # gewöhnlich belichtete Aufnahme
        kette, weg, name = als_filter(kurve(neutral, soll)), [], wunsch.rsplit(".", 1)[0]
    else:
        n = ef.finde(ef.STIL, wunsch, "Look")
        liste = ef.STIL[n][2].get("filter") or []
        weg = [f[0] for f in liste if f[0] in NICHT_IN_TABELLE]
        liste = [f for f in liste if f[0] not in NICHT_IN_TABELLE]
        if not liste:
            raise MonkFehler(f"Der Look „{wunsch}“ ändert keine Farben, daraus wird keine Farbtabelle.")
        kette, name = ef.filterkette(liste), n
    return tabelle(kette, p.wurzel / f"KI_{re.sub(r'[^A-Za-z0-9ÄÖÜäöüß_-]+', '_', name)}.cube", name), weg
