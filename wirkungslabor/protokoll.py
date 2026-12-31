"""Protokollvorlage (Vorabregistrierung) für Experimente.

Hypothese, primäre Konstrukte und Analyseplan werden vor den Sitzungen
festgehalten. Jede Aussage ist als deskriptiv, validiert oder kausal
gekennzeichnet. In der Alpha ist alles deskriptiv. Keine Gesamtnote.
"""
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .model import KONSTRUKTE

VORLAGE = """# Protokoll: {titel}

- Experiment: `{experiment_id}`
- Design: {design} (Seed {seed})
- Erstellt: {erstellt}
- Code: wirkungslabor {code}
- Stand: {stand}
- Status: Entwurf — vor den Sitzungen ausfüllen und einfrieren.

## 1. Hypothese

{hypothese}

## 2. Primäre Konstrukte (aus: {konstrukte})

- [ ] orientation
- [ ] anticipation
- [ ] attention
- [ ] arousal
- [ ] valence
- [ ] dominance
- [ ] comprehension
- [ ] engagement
- [ ] credibility
- [ ] retention

Primär (vorab festgelegt, nur diese zählen für die Hauptfrage):

- …

Sekundär (explorativ, deskriptiv):

- …

## 3. Design und Randomisierung

- Design: {design}
- Verfahren: {verfahren}
- Seed: {seed}
- Audit: Jede Zuordnung wird mit Seed, Verfahren und Codeversion protokolliert.

## 4. Stichprobe

- Zielgröße (Sitzungen): …
- Begründung: …
- Einschluss: …
- Ausschluss (vorab festgelegt): …
- Kontext (wo, wann, auf welchem Gerät): …

## 5. Varianten

| ID | Name | Ableitung (was ist anders?) | Artefaktmerkmale |
|---|---|---|---|
| … | … | … | Schnittdichte, Shot-Längen, Übergänge, Effekte, Format |

Varianten sind abgeleitete Fassungen derselben Szene oder desselben Auftrags.
Der Unterschied ist vorab beschrieben, nicht nachträglich erklärt.

## 6. Messungen

- Skalen (Anker, Richtung, Einheit): …
- Quellen: Selbstauskunft / Artefakt / Verhalten / Wahrnehmung / Physiologie / Beobachtung
- Zeitfenster (explizit, je Konstrukt): …
- Zeitabhängige Kurven: „Spannung“ ist ein Muster über die Zeit, kein einzelner Score.

## 7. Analyseplan

- Aggregationsregel: erst Mittel innerhalb jeder Sitzung, dann Gruppierung nach Variante.
- Wiederholte Messpunkte zählen nicht als unabhängige Probanden.
- Keine Gesamtnote, kein einzelner Gefühlswert.
- Alpha: nur deskriptiv (Mittel, Min, Max, Streuung, n). Keine p-Werte, keine Mixed-Effects-Modelle.
- Spätere inferenzstatistische Modelle sind separat testbar und werden hier ergänzt, nicht still vorausgesetzt.

## 8. Validität

- Construct-Validität: …
- Criterion-Validität: …
- External Validität: …
- Inter-Rater-Reliability (falls Beobachtung): …
- Benchmark-Clips: …

## 9. Datenschutz

- Pseudonyme Sitzungs-IDs, keine Namen, keine Gesichter, keine Rohdaten im Repo.
- Aufbewahrung und Löschung: …
- Eye-Tracking/Physiologie nur mit Einwilligung und Qualitätskontrollen (Adapter in Alpha noch nicht).

## 10. Reproduzierbarkeit

- Codeversion, Seed, Audit-Protokoll, Protokolldatei.
- Rohdaten oder versionierte Aggregate: …
- Normdatensätze getrennt für Film, Social Video, Werbung, Dokumentation (später).

## 11. Grenzen

- Deskriptiv, nicht kausal. Validiert nur, was ausdrücklich als validiert markiert ist.
- Geschmack, kulturelle Kontexte und einzelne Signale sind nicht absolut objektivierbar.
- ML ist Prognostiker, nicht „Gefühlsorakel“.

## 12. Freigabe

- Datum: …
- Unterschrift: …
"""


def protokoll_text(experiment):
    protokoll = experiment.protokoll or {}
    hypothese = protokoll.get("hypothese") or experiment.hypothese or "…"
    return VORLAGE.format(titel=experiment.titel, experiment_id=experiment.id, design=experiment.design, seed=experiment.seed, erstellt=experiment.erstellt or "—",
                          code=__version__, stand=datetime.now(timezone.utc).isoformat(), hypothese=hypothese, konstrukte=", ".join(KONSTRUKTE),
                          verfahren="sha256(seed:sitzung) % n" if experiment.design == "between" else "sortiert nach sha256(seed:sitzung:variante)")


def protokoll_speichern(root, experiment, out=None):
    from .storage import root_aus_env
    root = root_aus_env(root)
    if out:
        pfad = Path(out).expanduser()
        pfad.parent.mkdir(parents=True, exist_ok=True)
    else:
        pfad = root / "protokoll" / f"{experiment.id}_protokoll.md"
        pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(protokoll_text(experiment), encoding="utf-8")
    return pfad
