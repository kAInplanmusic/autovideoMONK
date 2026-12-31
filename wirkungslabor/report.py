"""Markdown-Reports ohne Gesamtnote oder einzelnen Gefühlswert.

Jeder Bericht sagt ausdrücklich, dass er deskriptiv ist, keine Kausalität
belegt und keine Validierung ersetzt. Unsicherheit steht dabei (n, Min, Max,
Streuung). Artefaktmerkmale kommen aus dem Adapter, nicht aus dem Gefühl.
"""
from datetime import datetime, timezone

from . import __version__
from .analysis import auswertung_komplett
from .model import KONSTRUKT_BESCHREIBUNG


def _zahl(x):
    return f"{x:.2f}".replace(".", ",")


def bericht_markdown(experiment, sitzungen, auswertung=None):
    if auswertung is None:
        auswertung = auswertung_komplett(sitzungen)
    gruppen = auswertung.get("gruppen", {})
    zeilen = []
    zeilen.append(f"# Wirkungslabor-Bericht: {experiment.titel}")
    zeilen.append("")
    zeilen.append(f"- Experiment: `{experiment.id}`")
    zeilen.append(f"- Design: {experiment.design} (Seed {experiment.seed})")
    zeilen.append(f"- Erstellt: {experiment.erstellt or '—'}")
    zeilen.append(f"- Hypothese: {experiment.hypothese or '—'}")
    zeilen.append(f"- Code: wirkungslabor {__version__}")
    zeilen.append(f"- Stand: {datetime.now(timezone.utc).isoformat()}")
    zeilen.append("")
    zeilen.append("## Varianten")
    zeilen.append("")
    if not experiment.varianten:
        zeilen.append("Noch keine Varianten.")
    else:
        zeilen.append("| ID | Name | Beschreibung |")
        zeilen.append("|---|---|---|")
        for v in experiment.varianten:
            zeilen.append(f"| `{v.id}` | {v.name} | {v.beschreibung or '—'} |")
    zeilen.append("")
    zeilen.append("## Artefaktmerkmale (aus dem Schnittplan, nicht aus dem Gefühl)")
    zeilen.append("")
    hat_artefakt = any(v.artefakt for v in experiment.varianten)
    if not hat_artefakt:
        zeilen.append("Keine Plan-Dateien hinterlegt. Mit `variant add --plan …` werden sie gelesen.")
    else:
        zeilen.append("| Variante | Szenen | Dauer (s) | Schnittdichte | Mittlere Länge (s) | Formate |")
        zeilen.append("|---|---|---|---|---|---|")
        for v in experiment.varianten:
            a = v.artefakt or {}
            if not a:
                zeilen.append(f"| `{v.id}` | — | — | — | — | — |")
            else:
                zeilen.append(f"| `{v.id}` | {a.get('szenen', '—')} | {_zahl(float(a.get('dauer_s') or 0))} | "
                              f"{_zahl(float(a.get('schnittdichte') or 0))} | {_zahl(float(a.get('mittlere_laenge_s') or 0))} | {a.get('format') or '—'} |")
    zeilen.append("")
    zeilen.append("## Stichprobe")
    zeilen.append("")
    zeilen.append(f"{len(sitzungen)} Sitzung(en): " + (", ".join(f"`{s.id}` → `{s.variante_id or '—'}`" for s in sitzungen) or "keine"))
    zeilen.append("")
    zeilen.append("## Deskriptive Ergebnisse (Sitzungsmittel, dann nach Variante)")
    zeilen.append("")
    zeilen.append("Jede Sitzung zählt einmal je Konstrukt. Wiederholte Messpunkte sind keine unabhängigen Probanden.")
    zeilen.append("")
    if not gruppen:
        zeilen.append("Noch keine Messungen mit zugeordneter Variante.")
    else:
        zeilen.append("| Konstrukt | Variante | n (Sitzungen) | Mittel | Min | Max | Streuung |")
        zeilen.append("|---|---|---|---|---|---|---|")
        for variante_id in sorted(gruppen):
            for konstrukt in sorted(gruppen[variante_id]):
                g = gruppen[variante_id][konstrukt]
                zeilen.append(f"| {konstrukt} | `{variante_id}` | {g['n']} | {_zahl(g['mittel'])} | {_zahl(g['min'])} | {_zahl(g['max'])} | {_zahl(g['streuung'])} |")
    zeilen.append("")
    zeilen.append("## Konstrukte")
    zeilen.append("")
    for k in sorted(KONSTRUKT_BESCHREIBUNG):
        zeilen.append(f"- **{k}**: {KONSTRUKT_BESCHREIBUNG[k]}")
    zeilen.append("")
    zeilen.append("## Hinweise")
    zeilen.append("")
    zeilen.append("- Deskriptiv, nicht kausal. Keine Gesamtnote, kein einzelner Gefühlswert.")
    zeilen.append("- Keine inferenzstatistischen Modelle, keine p-Werte in der Alpha.")
    zeilen.append("- Physiologie misst primär Erregung/Regulation, nicht direkt Freude oder Traurigkeit.")
    zeilen.append("- Verhalten ist kein direkter Gefühlsersatz. Triangulation über Artefakt, Wahrnehmung, Selbstauskunft und Verhalten ist nötig.")
    zeilen.append("- Geschmack, kulturelle Kontexte und einzelne Signale lassen sich nicht absolut objektivieren.")
    zeilen.append("- ML ist als Prognostiker gedacht, nicht als „Gefühlsorakel“.")
    zeilen.append("")
    return "\n".join(zeilen) + "\n"
