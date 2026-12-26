"""Nachschlagewerk: jeder Begriff mit ehrlicher Angabe, ob er ausführbar ist."""
import re
from pathlib import Path

ARTEN = {"auto": "automatisch", "befehl": "auf Wunsch", "wissen": "Wissen", "nein": "nicht umsetzbar", "zukunft": "Zukunft", "unsinn": "Unsinn"}


def alle():
    """Zeilen: Name = andere Namen | Art | Text"""
    aus, gruppe = [], None
    for z in (Path(__file__).parent / "katalog.txt").read_text(encoding="utf-8").splitlines():
        if z.startswith("# "):
            gruppe = z[2:].strip()
        elif z.strip():
            name, art, text = (x.strip() for x in z.split(" | ", 2))
            name, _, auch = name.partition(" = ")
            aus.append({"gruppe": gruppe, "name": name, "auch": [x.strip() for x in auch.split(",") if x.strip()], "art": ARTEN[art], "text": text})
    return aus


def _form(t):
    return re.sub(r"[\s-]+", " ", t.lower()).strip()


def suche(text=""):
    t = _form(text)
    e = alle()
    if not t:
        return e
    for k in ARTEN.values():
        if t == k.lower():
            return [x for x in e if x["art"] == k]
    namen = lambda x: [_form(x["name"]), *map(_form, x["auch"])]
    if genau := [x for x in e if t in namen(x)]:
        weitere = [x for x in e if x not in genau and any(t in n for n in namen(x))]
        return genau + weitere
    return [x for x in e if t in _form(x["gruppe"])] or [x for x in e if any(t in n for n in namen(x))] or [x for x in e if t in _form(x["text"])]
