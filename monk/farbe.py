"""Farben nach einem Vorbild: dunkelste, mittlere und hellste Stelle je Farbkanal messen und die Szenen dorthin schieben, dazu die Sattheit."""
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
