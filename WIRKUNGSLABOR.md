# Wirkungslabor: Filmwirkung als Konstrukte, nicht als eine Zahl

Stand: 31. Dezember 2026. Optional, CLI-first, lokal. Kein Teil des Schnittsystems.
`monk` bleibt unverändert. Es gibt keine Gesamtnote und keinen einzelnen Gefühlswert.

## Was es ist

Ein kleines Labor für kontrollierte Fragen wie: „Erhöht ein schnelleres Schnitttempo
die Erregung, verschlechtert aber Verstehen und Blickführung?“ Emotionale und
intuitive Filmwirkung wird nicht als eine Zahl gemessen, sondern über
operationalisierte, zeitabhängige Konstrukte trianguliert:

- **Artefakt:** Schnittdichte, Shot-Längen, Bildgrößen, Bewegung, Farbe, Ton,
  Informationsdichte, Blickführung.
- **Wahrnehmung/Körper:** Eye-Tracking, EDA, HRV/Puls, optional Mimik. Physiologie
  misst primär Erregung/Regulation, nicht direkt Freude oder Traurigkeit.
- **Subjektive Erfahrung:** SAM/Valenz/Arousal/Dominanz, Emotionsskalen, Narrative
  Transportation, Glaubwürdigkeit, Verstehen, Erinnerung.
- **Verhalten:** Viewtime, Completion, Drop-off, Rewatch, Sharing, Retrieval-Tests.
  Verhalten ist kein direkter Gefühlsersatz.
- **Experiment:** randomisierte, abgeleitete Varianten derselben Szene,
  Vorabregistrierung, dokumentierte Stichprobe, korrigierte Vergleiche (später).

## Konstrukte

| Konstrukt | Bedeutung |
|---|---|
| `orientation` | Orientierung: Wo schaue ich zuerst hin? |
| `anticipation` | Antizipation: Erwartung des Nächsten |
| `attention` | Aufmerksamkeit: Dauer und Konzentration |
| `arousal` | Erregung: Aktivierung |
| `valence` | Valenz: angenehm oder unangenehm |
| `dominance` | Dominanz: Kontrolle oder Ausgeliefertsein |
| `comprehension` | Verstehen |
| `engagement` | Bindung/Anteilnahme |
| `credibility` | Glaubwürdigkeit |
| `retention` | Erinnerung/Transfer |

„Spannung“ ist ein zeitabhängiges Muster, kein einzelner Score.

## Installation

```bash
python3 -m pip install -e . --no-deps
monk-wirkung --help
```

Ablage: `~/.local/share/wirkungslabor`, konfigurierbar über `WIRKUNGSLABOR_HOME`
oder `--root`. Schreiben ist atomar (JSON, erst vollständig, dann umbenennen).
Das Audit-Protokoll (`audit.log`) ist append-only.

## CLI

```bash
monk-wirkung init
monk-wirkung experiment new --titel "Schnittdichte" --hypothese "Ruhiger Schnitt erhöht Verstehen." --design between --seed 42
monk-wirkung variant add exp-001 --id ruhig --name "Ruhig" --plan /pfad/zu/plan_v001.json --bericht /pfad/zu/bericht_v001.json
monk-wirkung variant add exp-001 --id schnell --name "Schnell"
monk-wirkung protokoll new exp-001
monk-wirkung session add exp-001 --id S001 --messung arousal=3 --messung valence=4
monk-wirkung assign exp-001 S001
monk-wirkung report exp-001
monk-wirkung status
```

- `variant add --plan/--bericht` liest nur (Adapter). Es schreibt nie in monk-Dateien.
- `assign` ist reproduzierbar: gleicher Seed und gleiche Sitzungs-ID geben immer
  dieselbe Zuordnung. Verfahren und Seed stehen im Audit.
- `report` gibt Markdown ohne Gesamtnote aus. Mit `--out` wird es in `berichte/` gespeichert.
- `protokoll new` legt die Vorabregistrierung an (Hypothese, primäre Konstrukte,
  Analyseplan, Stichprobe, Validität, Datenschutz, Grenzen).

## Auswertung

Deskriptiv: erst Mittel innerhalb jeder Sitzung, dann Gruppierung nach Variante.
Wiederholte Messpunkte zählen nicht als unabhängige Probanden. Es gibt keine
p-Werte, keine Signifikanz, keine Kausalität und keine Gesamtnote in der Alpha.

Beispiel: Schnelle Schnitte können EDA erhöhen und zugleich zu chaotischer
Blickführung, Stress und schlechterem Verstehen führen. Ein ruhigeres Tempo kann
moderate Erregung, bessere Blickkonzentration und Retention zeigen. Erst die
Triangulation erlaubt eine Interpretation; sie ersetzt keine validierte Studie.

## Framework + Frontend (optional)

```bash
monk-wirkung app --port 8430
```

Kleines Webframework (`wirkungslabor/rahmen.py`), nur Standardbibliothek:
Router mit `{Platzhaltern}`, reine Dispatch-Funktion `handle()` (ohne Netzwerk
testbar), JSON-Helfer, Host-Allowlist, Same-Origin-Guard, Zugangscode per
HMAC-Keks, Video-Range-Streaming und CSP-Hashes für das Ein-Datei-Frontend.
Es lädt nur für `monk-wirkung app`; CLI, Modelle und Auswertung laufen ohne Web.

Frontend (`wirkungslabor/app.html`): eine Datei, kein Build, kein CDN.
Hash-Router (`#/dashboard`, `#/experimente`, `#/sitzungen`, `#/einstellungen`),
API-Client mit Zeitlimit, native Video-Wiedergabe, inline SVG. Dashboard,
Experimente, Varianten, Sitzungen, Auswertung, Einstellungen.
Standardbindung `127.0.0.1`. LAN nur ausdrücklich mit `--offen` und Zugangscode.
Videos nur aus Ordnern, die mit `--videos …` erlaubt sind.

```python
from wirkungslabor.rahmen import Rahmen, Request

app = Rahmen()

@app.get("/api/experimente/{id}")
def detail(req: Request):
    return {"id": req.params["id"]}
```

```bash
monk-wirkung app --host 0.0.0.0 --offen --code 123456 --videos /pfad/zu/videos
```

## Was noch nicht da ist

- Kein fertiges Frontend über die Alpha hinaus; Roadmap in `WIRKUNGSLABOR_APP_PLAN.md`.
- Keine Eye-Tracking- oder Physiologie-Adapter (EDA/HRV).
- Keine inferenzstatistischen Mixed-Effects-, hierarchischen oder State-Space-Modelle.
- Keine validierte Emotionsmessung, keine automatische Kausal- oder Validitätsaussage.
- Keine getrennten Normdatensätze für Film, Social Video, Werbung, Dokumentation.

## Grenzen

Geschmack, kulturelle Kontexte und einzelne physiologische Signale lassen sich
nicht absolut objektivieren. ML ist als Prognostiker gedacht, nicht als
„Gefühlsorakel“. Jede Erweiterung kennzeichnet ausdrücklich, ob eine Aussage
deskriptiv, validiert oder kausal ist. Keine Gesamt-Emotionsnote.
