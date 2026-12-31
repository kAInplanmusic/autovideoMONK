"""Was Kameras und Handys neben oder in der Datei vermerken: Begleitdateien von DJI (.SRT) und Sony (M01.XML), schon verlangsamt gespeicherte Clips, die Zeitzone am Aufnahmeort."""
import datetime as dt
import re
from pathlib import Path

LANGSAM = 1.5           # ab so viel mal mehr gefilmten als abgespielten Bildern gilt ein Clip als Zeitlupe
ZONEN = dict(
    DE="Europe/Berlin", AT="Europe/Vienna", CH="Europe/Zurich", LI="Europe/Vaduz", IT="Europe/Rome", FR="Europe/Paris", GB="Europe/London", IE="Europe/Dublin", NL="Europe/Amsterdam",
    BE="Europe/Brussels", LU="Europe/Luxembourg", DK="Europe/Copenhagen", SE="Europe/Stockholm", NO="Europe/Oslo", FI="Europe/Helsinki", IS="Atlantic/Reykjavik", PL="Europe/Warsaw",
    CZ="Europe/Prague", SK="Europe/Bratislava", HU="Europe/Budapest", SI="Europe/Ljubljana", HR="Europe/Zagreb", BA="Europe/Sarajevo", RS="Europe/Belgrade", ME="Europe/Podgorica",
    MK="Europe/Skopje", AL="Europe/Tirane", GR="Europe/Athens", BG="Europe/Sofia", RO="Europe/Bucharest", TR="Europe/Istanbul", CY="Asia/Nicosia", MT="Europe/Malta", UA="Europe/Kiev",
    EE="Europe/Tallinn", LV="Europe/Riga", LT="Europe/Vilnius", EG="Africa/Cairo", MA="Africa/Casablanca", TN="Africa/Tunis", ZA="Africa/Johannesburg", IN="Asia/Kolkata", TH="Asia/Bangkok",
    VN="Asia/Ho_Chi_Minh", JP="Asia/Tokyo", CN="Asia/Shanghai", KR="Asia/Seoul", AE="Asia/Dubai", IL="Asia/Jerusalem", CU="America/Havana", AR="America/Argentina/Buenos_Aires", NZ="Pacific/Auckland",
)


def zone(wo, land):
    """Zeitzone am Ort der Aufnahme. None, wo ein Land mehrere hat und die Lage sie nicht sicher sagt."""
    from zoneinfo import ZoneInfo
    b, l = wo
    name = ZONEN.get(land)
    if land == "ES":
        name = "Atlantic/Canary" if l < -12 else "Europe/Madrid"
    elif land == "PT":
        name = "Atlantic/Azores" if l < -20 else "Europe/Lisbon"
    try:
        return ZoneInfo(name) if name else None
    except (KeyError, OSError, ValueError):         # auf diesem Rechner fehlen die Zeitzonen
        return None


def verlangsamt(info):
    """Wie viel mal langsamer als in echt läuft dieser Clip schon? None: normales Tempo oder nicht bekannt. iPhones vermerken es beim Weitergeben nicht."""
    for text in ((info.get("tags") or {}).get("com.android.capture.fps"), (info.get("tags") or {}).get("monk.gefilmt_fps")):
        try:
            mal = float(text) / info["fps"]
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if LANGSAM <= mal < 100:
            return round(mal, 1)
    return None


def _lies(pfad, n=200_000):
    try:
        with open(pfad, "rb") as f:
            return f.read(n).decode("utf-8", "replace")
    except OSError:
        return ""


def _neben(pfad, *namen):
    """Erste Datei daneben mit einem dieser Namen, egal ob groß oder klein geschrieben"""
    try:
        da = {f.name.lower(): f for f in pfad.parent.iterdir()}
    except OSError:
        return None
    return next((da[n.lower()] for n in namen if n.lower() in da), None)


def _punkt(b, l):
    return {"location": f"{b:+010.6f}{l:+011.6f}/"} if abs(b) <= 90 and abs(l) <= 180 and (abs(b) > .01 or abs(l) > .01) else {}


def _dji(text):
    aus = {"make": "DJI"}
    if m := re.search(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", text):
        aus["monk.ortszeit"] = m[1]
    if (b := re.search(r"\[\s*latitude\s*:\s*(-?[\d.]+)", text)) and (l := re.search(r"\[\s*long?t?itude\s*:\s*(-?[\d.]+)", text)):
        aus.update(_punkt(float(b[1]), float(l[1])))
    elif m := re.search(r"GPS\s*\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)", text):         # ältere: erst die Länge, dann die Breite
        aus.update(_punkt(float(m[2]), float(m[1])))
    return aus


def _sony(text):
    aus, wert = {}, lambda muster: (m[1] if (m := re.search(muster, text)) else None)
    if z := wert(r"<CreationDate\s+value=\"([^\"]+)\""):
        aus["com.apple.quicktime.creationdate"] = z         # mit Zeitzone, wie bei Apple
    if x := wert(r"<Device\b[^>]*\bmanufacturer=\"([^\"]+)\""):
        aus["make"] = x
    if x := wert(r"<Device\b[^>]*\bmodelName=\"([^\"]+)\""):
        aus["model"] = x
    if x := wert(r"\bcaptureFps=\"([\d.]+)"):
        aus["monk.gefilmt_fps"] = x
    g = {k: wert(rf"<Item\s+name=\"{k}\"\s+value=\"([^\"]+)\"") for k in ("Latitude", "LatitudeRef", "Longitude", "LongitudeRef")}
    if g["Latitude"] and g["Longitude"]:
        try:
            grad = lambda t: sum(float(x) / 60 ** i for i, x in enumerate(t.split(":")))
            aus.update(_punkt(grad(g["Latitude"]) * (-1 if g["LatitudeRef"] == "S" else 1), grad(g["Longitude"]) * (-1 if g["LongitudeRef"] == "W" else 1)))
        except ValueError:
            pass
    return aus


def lies(pfad):
    """Angaben aus einer Begleitdatei in den Namen, die auch in Videodateien vorkommen. {}: keine da oder nichts Bekanntes darin"""
    pfad = Path(pfad)
    if f := _neben(pfad, f"{pfad.stem}M01.XML", f"{pfad.stem}.XML"):
        if "NonRealTimeMeta" in (t := _lies(f)):
            return _sony(t)
    if (f := _neben(pfad, f"{pfad.stem}.SRT")) and re.search(r"\[\s*latitude|GPS\s*\(|FrameCnt|\[iso", t := _lies(f, 20_000), re.I):         # normale Untertitel sind keine Flugdaten
        return _dji(t)
    return {}


def ortszeit(tags):
    try:
        return dt.datetime.strptime(tags.get("monk.ortszeit") or "", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
