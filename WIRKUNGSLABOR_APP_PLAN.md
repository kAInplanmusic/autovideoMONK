# Wirkungslabor: App- und Forschungsplan

Stand: 31. Dezember 2026. Das Wirkungslabor ist optional, CLI-first und lokal.
Diese Datei beschreibt die geplante kleine lokale App und die Forschungs-Roadmap.
Sie erhebt keine Validitäts- oder Kausalansprüche.

## Prinzipien

- Keine Gesamtnote, kein einzelner „Gefühlswert“. Konstrukte bleiben getrennt.
- Jede Aussage ist ausdrücklich als **deskriptiv**, **validiert** oder **kausal**
  gekennzeichnet. Die Alpha ist ausschließlich deskriptiv.
- `monk` (der Video-Generator) wird nicht verändert. Das Wirkungslabor liest
  vorhandene Schnittpläne und Prüfberichte nur über den `MonkPlanAdapter`.
- Keine erfundenen Messwerte, p-Werte oder Signifikanzen.
- Datenschutz zuerst: pseudonyme Sitzungs-IDs, lokale Ablage, keine Telemetrie,
  keine externen Abhängigkeiten (kein CDN).

## Bereits vorhanden (Alpha)

- Datenmodelle: Experimente, Varianten, pseudonyme Sitzungen, Messungen.
- Konstrukte: `orientation`, `anticipation`, `attention`, `arousal`, `valence`,
  `dominance`, `comprehension`, `engagement`, `credibility`, `retention`.
- Lokale atomare JSON-Ablage unter `~/.local/share/wirkungslabor`
  (`WIRKUNGSLABOR_HOME` oder `--root`), append-only Audit-Protokoll.
- Reproduzierbare Between-/Within-Zuordnung mit Seed und Audit-Eintrag.
- Deskriptive Auswertung: erst Sitzungsmittel, dann Gruppierung nach Variante.
  Wiederholte Messpunkte zählen nicht als unabhängige Probanden.
- Markdown-Bericht ohne Gesamtnote.
- Protokollvorlage (Vorabregistrierung).
- CLI `monk-wirkung` mit `init`, `experiment new/list`, `variant add/list`,
  `session add/list`, `assign`, `report`, `status`, `protokoll new`, `app`.
- Lokale App auf eigenem Mini-Framework (`wirkungslabor/rahmen.py`, nur
  Standardbibliothek, optional — lädt nur für `monk-wirkung app`):
  Dashboard, Experimente, Varianten, Sitzungen, Auswertung mit inline SVG,
  native Video-Wiedergabe, Hash-Router-Frontend ohne Build und ohne CDN.
  Standardbindung `127.0.0.1`; LAN nur ausdrücklich mit `--offen` und Code.
  Videos nur aus Ordnern, die mit `--videos …` erlaubt wurden.

## Forschungs-Roadmap

1. **Vorabregistrierung:** Hypothese, primäre Konstrukte und Analyseplan vor den
   Sitzungen festlegen (Protokollvorlage) und einfrieren.
2. **Design:** Randomisierung, ausreichende und dokumentierte Stichprobe,
   Ausschlusskriterien vorab festlegen.
3. **Validität:** Konstrukt-, Kriterium- und externe Validität sowie
   Inter-Rater-Reliabilität prüfen und getrennt berichten.
4. **Zeitabhängige Modelle:** Kontinuierliche Kurven mit transparenter
   Unsicherheit modellieren statt nur Mittelwerte.
5. **Explizite Zeitfenster:** Messungen mit Zeitstempel (`zeit_s`) in definierten
   Fenstern auswerten (z. B. erste 3 s, Anker-Szenen, Ende).
6. **Inferenzstatistik:** Separate, testbare Module für Mixed-Effects-,
   hierarchische und State-Space-Modelle. Erst danach dürfen Aussagen über
   Signifikanz oder Kausalität — und nur mit passendem Design — getroffen werden.
7. **Normdaten:** Getrennte Normdatensätze für Film, Social Video, Werbung und
   Dokumentation. Keine Norm über Formate hinweg.
8. **Adapter:** Eye-Tracking- und Physiologie-Adapter (EDA/HRV) mit
   Datenschutz, Qualitätskontrollen, Kalibrierung und Adapterversionierung.
   Physiologie misst primär Erregung/Regulation, nicht direkt Freude/Traurigkeit.
9. **Berichte:** Validierungs- und Reliabilitätsberichte, versionierte Adapter,
   reproduzierbare Exporte (Rohdaten oder versionierte Aggregate).

## Geplantes Frontend

Kleine lokale App mit Dashboard, Experimenten, Varianten, Sitzungen,
Auswertungen und Einstellungen. Statisches HTML/CSS/JavaScript, native
Video-Wiedergabe, inline SVG-Diagramme, keine CDN-Abhängigkeiten.
Nur Standardbibliothek auf dem Server. Standardbindung `127.0.0.1`;
LAN nur ausdrücklich und mit Zugangsschutz.

## Reihenfolge der Umsetzung

1. Protokollvorlage und App-Alpha (vorhanden).
2. Explizite Zeitfenster für Messungen.
3. Eye-Tracking-/Physiologie-Adapter mit Qualitätskontrollen.
4. Inferenzstatistische Modelle als separate Module.
5. Validierungs-, Reliabilitäts- und Normdaten-Arbeit.

## Grenzen

Geschmack, kulturelle Kontexte und einzelne physiologische Signale lassen sich
nicht absolut objektivieren. ML ist als Prognostiker gedacht, nicht als
„Gefühlsorakel“. Triangulation mehrerer Evidenzlagen (Artefakt, Körper/
Wahrnehmung, Selbstauskunft, Verhalten, Experiment) ersetzt keine validierte
Studie.
