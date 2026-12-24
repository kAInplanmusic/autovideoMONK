"""Die Regel: gelernte Handschrift als lesbare Datei. Sie enthält nur Zahlen und Stichworte, nie Material.

Eine Korrektur ist ein Beleg. Erst wiederholte, eindeutige Belege werden ein Vorschlag, und erst ein Ja macht daraus eine Regel.
Wer gewinnt beim Tempo: der Auftrag, dann diese Regel aus korrigierten Timelines, dann die Noten im Gedächtnis.
"""
import json
import os
import statistics as st
from pathlib import Path

from .projekt import lies_json, schreibe_json

LEER = {"schema": "autovideomonk-regel/1", "tempo": {"ruhig": 1.0, "mittel": 1.0, "laut": 1.0}, "meiden": [], "belege": []}
MIN_BELEGE, MIN_EINIG = 5, .8


def pfad():
    return Path(os.environ.get("MONK_REGEL", Path.home() / ".config" / "autovideomonk" / "regel.json"))


def lade():
    p = pfad()
    r = json.loads(json.dumps(LEER))
    if p.exists():
        r.update(lies_json(p, "Regeldatei"))
    return r


def gilt(r):
    """Gibt es eine angenommene Handschrift beim Tempo?"""
    return any(x != 1 for x in r["tempo"].values())


def speichere(r):
    pfad().parent.mkdir(parents=True, exist_ok=True)
    schreibe_json(pfad(), r)


def beleg(r, art, stufe, faktor):
    r["belege"] = (r["belege"] + [{"art": art, "stufe": stufe, "faktor": round(faktor, 3)}])[-400:]


def aus_timeline(r, plan, mensch):
    """Vergleicht Szenenlängen je Musikstufe zwischen Vorschlag und Korrektur. mensch: [(start, laenge)] in Bildern."""
    n = 0
    for start, lang in mensch:
        mitte = start + lang / 2
        s = next((p for p in plan["plaetze"] if p["von"] <= mitte < p["bis"]), None)
        if s and lang > 0:
            beleg(r, "schnittlaenge", s["stufe"], lang / (s["bis"] - s["von"]))
            n += 1
    return n


def vorschlaege(r):
    """Muster, die stark genug sind: genug Belege, einig in der Richtung, Wirkung größer als die Streuung."""
    aus = []
    for s in ("ruhig", "mittel", "laut"):
        x = [b["faktor"] for b in r["belege"] if b["stufe"] == s and b["art"] != "tempowunsch"]         # die legten ältere Versionen bei "schneller" an
        if len(x) < MIN_BELEGE:
            continue
        med = st.median(x)
        einig = sum((f > 1.05) == (med > 1) and abs(f - 1) > .05 for f in x) / len(x)
        streu = st.median(abs(f - med) for f in x)
        if abs(med - 1) >= .12 and abs(med - 1) > streu and einig >= MIN_EINIG:
            aus.append({"stufe": s, "faktor": round(max(.4, min(2.5, r["tempo"][s] * med)), 2), "belege": len(x), "einig": round(einig, 2),
                        "text": f"An {s}en Musikstellen schneidest du {'länger' if med > 1 else 'kürzer'} als der Vorschlag "
                                f"(Faktor {med:.2f}, {len(x)} Belege, {einig:.0%} einig)."})
    return aus


def annehmen(r):
    v = vorschlaege(r)
    for x in v:
        r["tempo"][x["stufe"]] = x["faktor"]
        r["belege"] = [b for b in r["belege"] if b["stufe"] != x["stufe"]]   # verbraucht: neue Belege messen gegen die neue Regel
    return v
