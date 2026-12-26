"""Wie viele Sätze aus saetze.json versteht monk? python tests/saetze_messen.py [v] zeigt die Zahlen, mit v auch jeden Fehler.

Je Satz steht in "soll", was herauskommen muss. Verglichen wird nur, was dort steht, dazu: kein Look, den niemand wollte."""
import json
import sys
from pathlib import Path

from monk import auftrag as at, englisch, verstehen as vs

DATEI = Path(__file__).parent / "saetze.json"
GLEICH = {"warm": ["warm", "wärm"], "schwarzweiß": ["sw", "schwarz", "noir"], "16mm": ["16mm", "korn"], "düster": ["dunkel", "düster", "noir"], "kühl": ["kalt", "kühl", "kuehl"], "kalt": ["kalt", "kühl", "kuehl"],
          "bunt": ["bunt", "kräftig", "sättig", "saettig"], "heller": ["hell"], "dunkler": ["dunk"]}


def drin(wort, text):
    wort, text = wort.lower(), str(text).lower()
    return wort in text or wort[:max(4, len(wort) - 2)] in text


def _js(x):
    return json.dumps(x, ensure_ascii=False).lower()


def _look(w, felder):
    return drin(w, _js(felder)) or any(x in _js(felder) for x in GLEICH.get(w.lower(), []))


def _nr(liste):
    return {n if n > 0 else 13 + n for n in liste}


def auftrag(satz, soll):
    a, f = at.regeln(satz), []
    for k, w in soll.items():
        if k in ("anfang", "mitte", "ende"):
            orte = (k,) if k != "mitte" else ("mitte", "danach", "anfang", "ueberall", None)
            ok = all(any(drin(m, z["suche"]) and z.get("wo") in orte for z in a["szenen"]) for m in w)
        elif k == "meiden":
            ok = all(any(drin(m, y) for y in a["meiden"]) for m in w)
        elif k in ("titel", "abspann"):
            ok = (a[k] or "").lower() == w.lower()
        elif k == "look":
            ok = _look(w, [a[q] for q in ("stil", "filter", "effekte", "regie")])
        elif k == "tempo":
            t = (a["tempo"], a["tempo_anfang"], a["tempo_ende"])
            ok = max(t) > 1 if w == "schneller" else min(t) < 1
        elif k == "uebergang":
            ok = a["uebergang"] != "schnitt" or "hart" in w or "schnitt" in w
        elif k == "ohne_musik":
            ok = bool(a.get("ohne_musik") or a["stille"] or a["musik"] in (False, "keine") or any(x in str(a["musik"]) for x in ("aus", "kein", "ohne")))
        elif k in ("originalton", "chronologisch", "stabil", "ton_rein", "untertitel", "logo"):
            ok = bool(a.get(k)) == bool(w)
        elif k == "aufloesung":
            ok = str(w) in str(a.get(k))
        else:
            ok = k == "nichts_verstanden" or a.get(k) == w
        if not ok:
            f.append(k)
    return f + (["look, den niemand wollte"] if "look" not in soll and (a["stil"] or a["filter"]) else [])


def aenderung(satz, soll):
    e, f = vs.aenderung(satz, (), 12), []
    fe, alles = e["felder"], _js(e)
    p = e["pegel"] or ()
    db = {k.split("@")[0]: v for k, v in zip(p[::2], p[1::2])}
    for k, w in soll.items():
        if k in ("raus", "austauschen"):
            ok = set(w) <= _nr(e["raus" if k == "raus" else "weg"])
        elif k == "tausche_plaetze":
            ok = any(set(w) == {abs(q) for q in x if isinstance(q, int)} for x in e["platz"])
        elif k == "ersetze":
            ok = all(any(n == int(a) and drin(b, m) for n, m in [*e["tausche"], *e["szene_wo"]]) for a, b in w.items())
        elif k in ("laenger", "kuerzer"):
            ok = set(w) <= _nr(x[0] for x in e["laengen"])
        elif k == "dauer_s":
            ok = w in (e["laenge"], fe.get("dauer_s")) or str(w) in str(e["laenge"])
        elif k == "format":
            ok = w in alles
        elif k == "tempo":
            t = [q for q in (e["tempo"], e["anfang_tempo"], e["ende_tempo"]) if q]
            ok = bool(t) and ((t[0] > 1) == (w == "schneller") if isinstance(t[0], (int, float)) else w[:5] in str(t[0]))
        elif k in ("titel", "abspann"):
            ok = w.lower() in alles
        elif k == "look":
            ok = _look(w, [e["stil"], e["filter"], e["effekt"], e["schon"]])
        elif k in ("musik", "originalton"):
            x = db.get(k + "_db", 0)
            ok = x > 0 if w == "lauter" else x < 0 if w == "leiser" else k in _js([e["pegel"], fe, e["schon"], e["nicht_mehr"]])
        elif k == "stabil":
            ok = bool(fe.get("stabil")) if w is True else set(w) <= {n for n, _ in e["stabil"]}
        elif k == "effekt":
            ok = all(any(_nr([n]) == {int(a)} and b[:4] in str(q).lower() for n, *q in e["effekt"]) for a, b in w.items())
        elif k in ("anfang", "mitte", "ende", "meiden"):
            ok = all(drin(m, alles) and m.lower()[:4] not in _js(e["offen"]) for m in w)
        elif k == "unveraendert":
            ok = not vs.verstanden(e) or vs.ist(satz, "fertig", "ja")
        elif k == "nichts_verstanden":
            ok = bool(e["offen"]) or not vs.verstanden(e)
        elif k == "mehr":
            ok = drin(w if isinstance(w, str) else w[0], _js(e["mehr_davon"]))
        else:
            ok = k in fe and bool(fe[k]) == bool(w)
        if not ok:
            f.append(k)
    return f


def miss(datei=DATEI):
    """(Fehler je Satz, Zahlen je Sprache und Bereich)"""
    fehler, zahlen = {}, {}
    for x in json.loads(Path(datei).read_text(encoding="utf-8")):
        f = (auftrag if x["art"] == "auftrag" else aenderung)(x["satz"], x["soll"])
        if f:
            fehler[x["satz"]] = f
        for g in ("alle", x["sprache"], x["bereich"]):
            gut, von = zahlen.get(g, (0, 0))
            zahlen[g] = gut + (not f), von + 1
    return fehler, zahlen


if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if x != "v"]
    fehler, zahlen = miss(*args)
    if "v" in sys.argv:
        for satz, f in fehler.items():
            print(f"{satz}\n    -> {englisch.deutsch(satz)}\n    fehlt: {', '.join(f)}")
    print(", ".join(f"{g} {gut}/{von} = {gut / von:.0%}" for g, (gut, von) in zahlen.items()))
