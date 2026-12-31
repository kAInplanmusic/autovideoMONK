"""Deskriptive Auswertung: erst Mittel innerhalb jeder Sitzung, dann nach Variante.

Wiederholte Messpunkte werden nicht als unabhängige Probanden gezählt. Es gibt
keine p-Werte, keine Signifikanz, keine Kausalität und keine Gesamtnote.
Alle Zahlen sind deskriptiv und mit Unsicherheit (n, Min, Max, Streuung).
"""
import statistics

ART = "deskriptiv"
HINWEIS = "Deskriptiv, nicht kausal. Keine Gesamtnote. Wiederholte Messpunkte zählen nicht als unabhängige Probanden."


def _mittel(werte):
    return sum(werte) / len(werte) if werte else 0.0


def _streuung(werte):
    if len(werte) < 2:
        return 0.0
    return statistics.stdev(werte)


def sitzungs_mittel(sitzung):
    """Mittel je Konstrukt innerhalb einer Sitzung. Leer heißt: nichts gemessen."""
    nach_konstrukt = {}
    for m in sitzung.messungen:
        nach_konstrukt.setdefault(m.konstrukt, []).append(m.wert)
    return {k: _mittel(v) for k, v in sorted(nach_konstrukt.items())}


def gruppen_auswertung(sitzungen):
    """Gruppiert Sitzungsmittel nach Variante. n zählt Sitzungen, nicht Messpunkte."""
    nach_variante = {}
    for s in sitzungen:
        if not s.variante_id:
            continue
        mittel = sitzungs_mittel(s)
        for konstrukt, wert in mittel.items():
            nach_variante.setdefault(s.variante_id, {}).setdefault(konstrukt, []).append(wert)
    aus = {}
    for variante_id in sorted(nach_variante):
        aus[variante_id] = {}
        for konstrukt in sorted(nach_variante[variante_id]):
            werte = nach_variante[variante_id][konstrukt]
            aus[variante_id][konstrukt] = {"n": len(werte), "mittel": round(_mittel(werte), 4), "min": round(min(werte), 4), "max": round(max(werte), 4),
                                           "streuung": round(_streuung(werte), 4)}
    return aus


def zeit_verlauf(sitzungen):
    """Messpunkte mit Zeitangabe, sortiert. Für zeitabhängige Muster, kein Score."""
    nach_variante = {}
    for s in sitzungen:
        if not s.variante_id:
            continue
        for m in s.messungen:
            if m.zeit_s is None:
                continue
            nach_variante.setdefault(s.variante_id, {}).setdefault(m.konstrukt, []).append({"sitzung": s.id, "zeit_s": m.zeit_s, "wert": m.wert, "quelle": m.quelle})
    for variante_id in nach_variante:
        for konstrukt in nach_variante[variante_id]:
            nach_variante[variante_id][konstrukt] = sorted(nach_variante[variante_id][konstrukt], key=lambda x: (x["zeit_s"], x["sitzung"]))
    return nach_variante


def auswertung_komplett(sitzungen):
    return {"art": ART, "hinweis": HINWEIS, "gruppen": gruppen_auswertung(sitzungen), "zeit_verlauf": zeit_verlauf(sitzungen), "sitzungen": len(sitzungen)}
