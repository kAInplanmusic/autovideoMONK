"""Nachschlagewerk: jeder Begriff mit ehrlicher Angabe, ob er ausführbar ist."""
from pathlib import Path

ARTEN = {"auto": "automatisch", "befehl": "auf Wunsch", "wissen": "Wissen", "nein": "nicht umsetzbar", "zukunft": "Zukunft", "unsinn": "Unsinn"}


def alle():
    aus, gruppe = [], None
    for z in (Path(__file__).parent / "katalog.txt").read_text(encoding="utf-8").splitlines():
        if z.startswith("# "):
            gruppe = z[2:].strip()
        elif z.strip():
            name, art, text = (x.strip() for x in z.split(" | ", 2))
            aus.append({"gruppe": gruppe, "name": name, "art": ARTEN[art], "text": text})
    return aus


def suche(text=""):
    t = text.lower().strip()
    e = alle()
    for k in ARTEN.values():
        if t == k.lower():
            return [x for x in e if x["art"] == k]
    return [x for x in e if t in x["gruppe"].lower()] or [x for x in e if t in x["name"].lower()] or [x for x in e if t in x["text"].lower()]
