# Wegplan autovideoMONK

Stand: 27. Dezember 2026. Grundlage ist der Prüfbericht „autovideoMONK Methodik von außen“. Fehler und Lücken aus der Prüfung vom 24. Dezember stehen in `TODO.md`.

**Ziel:** Videos und Musik in einen Ordner, mit monk reden, fertiges Video. Lokal, ohne Grafikkarte, ohne Schlüssel.

**Regeln für jede Etappe**

1. Erst reparieren, was Arbeit verliert oder still das Falsche tut. Dann Neues.
2. Jeder Fehler bekommt zuerst einen Test, der ihn zeigt.
3. Nichts Unsicheres still übernehmen: nachfragen.
4. Am Ende jeder Etappe: Ideenspeicher unten durchgehen. Was passt jetzt, was ist überholt, was fehlt?
5. Auf `main` kommt nur, was mit `./testen.sh` auf beiden Ubuntu-Ständen grün ist.

## Etappe 1: Zuhören (fertig 24.12.)

- [x] „Super, aber Szene 2 raus“ und „ok, aber hochkant“ sind Änderungen, kein Ja
- [x] Antworten sofort sichern, nach Abbruch weitermachen
- [x] Zahlwörter, „die erste“, „eins“, „brauch ich nicht“, Verneinungen, „Szene 3 bis 5“
- [x] „Die Maschine am Ende“ genauso wie „am Ende die Maschine“
- [x] Nach der Vorschau ändern: Länge, Format, Musik, Titel
- [x] Nach jeder Änderung ein Satz: was neu ist, was gleich blieb
- [x] Unklares nachfragen, nie dieselbe Rückfrage im Kreis
- [x] Sprachmodell: Aussetzer überstehen, falsche Antworten abfangen

## Etappe 2: Material und Ausgabe (fertig 24.12.)

- [x] 4K ausgeben, wenn das Material es hergibt
- [x] Mehrere Songs hintereinander, Schnitt am Übergang der Songs
- [x] „Ohne Musik“ und nur Originalton
- [x] Als Zeitlupe gefilmte Clips erkennen und weich abspielen
- [x] Ton bleibt auch bei schwankender Bildrate am Bild
- [x] Alte Camcorder nicht verzerrt
- [x] Sichtung überlebt Umzug der Platte und neue Clips
- [x] Halb geschriebene Zwischenspeicher blockieren nichts
- [x] Restzeit anzeigen
- [x] Szenennummer und Zeit in der Vorschau eingeblendet

## Etappe 3: Bild, Looks und Lernen (fertig 24.12.)

- [x] Titel: umbrechen, passende Größe, Lage, Abstand zu den Knöpfen von Reels und TikTok
- [x] Kontaktbogen hochkant lesbar
- [x] Feste Werte fürs Bild an einer Stelle
- [ ] Feste Wörter an einer Stelle
- [x] Film-Looks: angenäherte Filmmaterialien und Kameracharakter, ohne fremde Dateien
- [x] Ehrlicher lernen: eine Note lobt nicht vier Dinge, „bewährt“ erst ab drei Belegen, Versuch nur ab und zu
- [x] Gedächtnis sicher bei gleichzeitigen Läufen, einzelne Noten löschbar
- [x] README sagt klar, was an ein Sprachmodell geht; Schlüsseldatei nur für dich lesbar

## Etappe 3b: Von vorn gedacht (fertig 24.12.)

Frage: Was fehlt gegenüber Kaufprogrammen und anderen Projekten, wenn man rückwärts vom fertigen Video denkt?

- [x] 4K ohne Grafikkarte bewiesen und gemessen
- [x] Bibliothek: Aufnahmezeit, Ort, Farben, ähnliche Aufnahmen, Suche über alle Projekte, Fotos, alle FFmpeg-Formate
- [x] Oberfläche im Browser fürs Handy mit Szenenstreifen
- [x] KI-Server ganz genutzt: beschreiben, mitschreiben, Stimme, Bild, Film
- [x] Bilder zwischen zwei Standbildern, lokal
- [x] Untertitel, Sprecherstimme, Lautstärke
- [x] Skill für Hermes und alle anderen Agenten, `AGENTS.md`

## Etappe 4: Doku und Weiterbearbeiten

- [x] Sprache lokal erkennen (freiwilliges Zusatzpaket), Aussagen finden, Versprecher und Pausen kürzen
- [x] Kapitel und Aufbau für längere Videos
- [x] Bauchbinden (Name im Bild)
- [x] Untertitel (über den KI-Server), Text vor dem Rendern verbessern: offen
- [x] Musik unter Sprache automatisch leiser
- [x] Export mit Zeitlupe, Originalton und weichen Blenden
- [ ] Export mit Titeln und den übrigen Übergängen
- [x] Varianten zum Vergleichen (`monk varianten`)
- [x] Aus der Wahl einer Variante lernen: Tempo, Übergang und Spannungsbogen. Der starke Einstieg nicht

## Kleine Schritte dazwischen (aus den Ideen der Helfer, Nutzen hoch, Aufwand klein)

- [x] `monk looks`: alle Looks auf deinem Material, Wahl nach Augenschein
- [x] „Musik leiser“, „Originalton lauter“
- [x] „Warum diese Szene?“
- [x] Unverstandene Sätze lokal sammeln (`monk saetze`). Daraus Tests machen, sobald welche da sind
- [ ] Volle Größe behält die Nummer der Vorschau
- [x] Wählen, was beim fertigen Video zählt: Qualität, ausgewogen, klein, schnell
- [x] Eckdaten der Clips zwischenspeichern (spart Zeit bei hunderten Clips)
- [ ] Vom Handy schon verlangsamt gespeicherte Clips erkennen

## Etappe 4b: Whitepaper (26.12.)

Frage: Was aus dem Whitepaper geht ohne Grafikkarte, mit freien KI-Zugängen und mit Hermes? Die ganze Liste steht in `STATUS.md`.

- [x] Mitschreiben auf dem eigenen Rechner, Sprechvideo nach Sätzen schneiden, Skript
- [x] Text als Drehbuch: zu jedem Satz das passende Bild, Sprachaufnahme, Drehliste
- [x] Mehrere Kameras und Playback-Takes über den Ton
- [x] Wackeln beruhigen, Rauschen mindern, Ton bleibt dabei auf 1 ms am Bild
- [x] Tagebuch über alles Gemachte, tägliche Sicherung, zurückholen
- [x] Selbst aktualisieren mit Probevideo und Rückweg
- [x] MCP für Hermes, lange Arbeiten als Auftrag
- [x] NVIDIA NIM und DeepSeek als weitere Quellen
- [x] Neues Rohmaterial zu festen Zeiten von selbst ansehen
- [ ] NVIDIA und DeepSeek einmal mit echtem Schlüssel ausprobieren
- [ ] Sprechvideo und Kameras mit echten Aufnahmen ausprobieren, nicht nur mit künstlichen
- [x] `rede` und `kameras` auf der Handyseite, dazu „Satz 3 raus“ als Änderung
- [x] Greenscreen
- [x] Musik mitten im Song kürzen
- [x] Kamerabewegung, Schnittprüfung, Wort-Zusammenschnitt
- [x] Mitwandernder Ausschnitt, zwei Bilder zugleich, Namen, Untertitel Wort für Wort, Farben nach Vorbild, Geräusche
- [x] Personen und Tiere beim Namen
- [ ] Personen und Tiere mit den echten Beispielbildern anlernen und nachmessen
- [ ] Greenscreen mit echten Aufnahmen ausprobieren, bisher nur mit künstlichen

## Etappe 4c: Zweite Wunschliste (fertig 27.12.)

- [x] Ausgabe fürs Web (WebM mit Titelbild), Untertitel auch als `.vtt`
- [x] Mehr fertige Stile, Varianten von Schwarz-Weiß, eigene Farbtabellen erzeugen
- [x] Mehr Übergänge und Bildeffekte, fünf Übergänge rechnet monk Bild für Bild selbst
- [x] Spannungsbogen wählbar
- [x] Mehrere Varianten bauen, selbst messen, dich wählen lassen
- [x] Material verbessern: Bildrauschen und Schärfe. Echtes Hochrechnen mit KI braucht eine Grafikkarte und bleibt weg
- [x] Stichworte beim Ansehen: gab es schon, sie stehen in `material.json`, gesucht wird mit `monk suche`
- Weggelassen: Kürzen ohne neu zu rechnen. Das geht nur an wenigen Stellen des Videos genau, der Schnitt läge neben dem Takt. Fertige Szenen verwendet monk ohnehin wieder
- Weggelassen: fertige Vorspänne. Titel, Logo, Abspann und starker Einstieg sind schon da

## Etappe 5: Messen und verfeinern

- [ ] Suche am eigenen Material messen, dann Grenze „finde ich nicht sicher“ anpassen
- [ ] Übergänge zwischen Szenen bewerten (Bewegung, Farbe)
- [ ] Taktanfang genauer erkennen, Dreivierteltakt
- [ ] Probeschnitt gegen AgentShot mit demselben Material

## Ideenspeicher

| Idee | Woher | Stand |
|---|---|---|
| Erst grob, dann fein sichten | Patrick | fertig, 24.12. |
| Vorschau zeigt, was monk selbst entschieden hat | Forschung, cutmatic | fertig, 24.12. |
| Vorher/Nachher je Änderung | AgentShot | als Satz fertig, Bild offen |
| Szenennummer in der Vorschau | Werkzeugvergleich | fertig, 24.12. |
| Zweimal dieselbe Kritik wird ein Regelvorschlag | tastecut | als Befehl fertig, im Gespräch offen |
| „Keine Gesichter mehr“ findet die Szenen selbst | Helfer | offen, mittel |
| Kleine Kopien für schnellere Vorschau bei 4K | Helfer | offen, mittel (Handyseite hat sie zum Ansehen) |
| Zeitzone aus dem Aufnahmeort, Begleitdateien von DJI und Sony lesen, Grafikchip in `monk doktor` | Helfer | offen, klein |
| Zwei Varianten statt einer Note | Forschung | fertig, 27.12., auch das Lernen aus der Wahl |
| Freigabe in Stufen, „Bild steht“ | cutmatic, Profi-Schnitt | Etappe 4 |
| Beat This für den Taktanfang | Forschung | Etappe 5, Nutzen klein |
| Grafikchip nutzen (VAAPI, NVENC) | eigene Messung | eingebaut für die Vorschau, auf echtem Chip ungetestet |
| „Raus“ kürzt wirklich; Szene länger, kürzer, genaue Stelle; Längen überleben ein neues Format | Handyseite | fertig, 24.12. |
| Materialsuche in der Handyseite, gefundene Stelle gegen eine Szene tauschen | Handyseite | fertig, 24.12. |
| Änderungen schneller zeigen: nur neu rechnen, was sich geändert hat | eigene Messung | fertig, 24.12. |
| Fotos vom Handy hochladen, „chronologisch“ nach der Vorschau | Prüfer | fertig, 24.12. |
| „Kein Obst mehr“ nach der Vorschau findet die Szenen selbst | Prüfer | fertig, 24.12. |
| „Ohne Stuttgart“ als Ortsfilter, Abspielfassungen aufräumen | Prüfer | fertig, 24.12. |
| Speicher bei mehrstündigen Clips | Prüfer | offen, klein bis mittel |
| Szene verschieben („Szene 5 an den Anfang“) | Durchsprechen | fertig, 24.12. |
| Sprache lokal mitschreiben (faster-whisper), ohne KI-Server | Recherche | fertig, 26.12. |
| Ordner über Nacht beobachten und morgens Vorschau liefern | Kaufprogramme | Ansehen fertig (`monk sichten`), Vorschau offen |
| Film mit Start- und Endbild über Hugging Face (LTX) | Recherche | ungetestet |
| Cloud-Pflicht, YouTube-Download | | bewusst nicht |
