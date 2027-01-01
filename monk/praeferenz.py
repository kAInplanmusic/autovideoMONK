"""Schlanke Präferenz-Vektoren. Kein Modell, nur lokale Zahlen.

Aus Antworten entstehen Werte auf wenigen Achsen. Die App fragt gezielt nach Lücken
und kann die Werte später bei Schnittentscheidungen berücksichtigen.
Alles bleibt auf dem eigenen Rechner.
"""
import json
import os
from pathlib import Path

ACHSEN = (
    "schnitt_tempo",      # Rhythmus / Tempo
    "farbe_warm",         # Color / Look
    "emotion_fokus",      # Emotion
    "personen_fokus",     # Personen
    "ueberraschung",      # Techniken / Unerwartetes
    "effekte_staerke",    # Effekte
    "qualitaet_groesse",  # Größe vs. Qualität
    "geschwindigkeit",    # Laufzeitgeschwindigkeit
)

def _ort():
    return Path(os.environ.get("MONK_PRAEFERENZ", Path.home() / ".config" / "autovideomonk" / "praeferenz.json"))

def laden():
    try:
        d = json.loads(_ort().read_text())
        # fehlende Achsen mit Neutralwert auffüllen
        for a in ACHSEN:
            d.setdefault(a, 0.5)
        return d
    except (OSError, ValueError):
        return {a: 0.5 for a in ACHSEN}

def speichern(d):
    o = _ort()
    o.parent.mkdir(parents=True, exist_ok=True)
    tmp = o.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=0))
    tmp.replace(o)

def luecke(d=None):
    """Achse mit dem wenigsten Vertrauen (am nächsten an 0.5)."""
    d = d or laden()
    return min(ACHSEN, key=lambda a: abs(d.get(a, 0.5) - 0.5))

def frage(d=None):
    """Eine Frage, die die unsicherste Achse bewegt."""
    d = d or laden()
    achse = luecke(d)
    fragen = {
        "schnitt_tempo": ("Schneller oder ruhiger Schnitt?", ["Schneller", "Ruhiger", "Egal"]),
        "farbe_warm": ("Wärmere oder kühlere Farben?", ["Wärmer", "Kühler", "Egal"]),
        "emotion_fokus": ("Mehr auf Gefühl oder auf Inhalt achten?", ["Gefühl", "Inhalt", "Beides"]),
        "personen_fokus": ("Personen stärker hervorheben?", ["Ja", "Nein", "Egal"]),
        "ueberraschung": ("Mehr unerwartete Techniken oder klarer Fluss?", ["Überraschend", "Klar", "Egal"]),
        "effekte_staerke": ("Effekte stärker oder dezenter?", ["Stärker", "Dezenter", "Egal"]),
        "qualitaet_groesse": ("Lieber höhere Qualität oder kleinere Datei?", ["Qualität", "Kleinere Datei", "Egal"]),
        "geschwindigkeit": ("Lieber schneller fertig oder gründlicher rechnen?", ["Schneller", "Gründlicher", "Egal"]),
    }
    t, w = fragen[achse]
    return {"achse": achse, "text": t, "wahl": w}

def antwort(achse, wahl):
    """Verschiebt die Achse leicht in Richtung der Antwort."""
    d = laden()
    ziel = {
        "Schneller": 0.75, "Ruhiger": 0.25,
        "Wärmer": 0.75, "Kühler": 0.25,
        "Gefühl": 0.75, "Inhalt": 0.25, "Beides": 0.5,
        "Ja": 0.75, "Nein": 0.25,
        "Überraschend": 0.75, "Klar": 0.25,
        "Stärker": 0.75, "Dezenter": 0.25,
        "Qualität": 0.75, "Kleinere Datei": 0.25,
        "Gründlicher": 0.75,
    }.get(wahl, 0.5)
    aktuell = d.get(achse, 0.5)
    d[achse] = round(aktuell * 0.7 + ziel * 0.3, 3)
    speichern(d)
    return d
