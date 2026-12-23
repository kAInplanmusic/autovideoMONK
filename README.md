# autovideoMONK

Ordner mit Videos und Musik + ein Satz = fertiges Video. Läuft lokal, kostenlos, ohne API-Schlüssel und ohne Grafikkarte.

```bash
monk mach ~/meinvideo "60 Sekunden, am Anfang die Werkstatt, dann Hände bei der Arbeit, am Ende die fertige Maschine. Titel \"Neubau\""
```

Das Programm schaut sich jeden Clip an, versteht den Inhalt, findet Takt und Dynamik der Musik, wählt passende Stellen, schneidet auf den Schlag, mischt den Ton und prüft das Ergebnis.

## Installieren (Linux Mint, Ubuntu, Debian)

```bash
sudo apt install ffmpeg python3-venv git
git clone https://github.com/kAInplanmusic/autovideoMONK.git
cd autovideoMONK
./install.sh
```

Beim ersten Video lädt es einmal das Bildmodell (rund 750 MB). Danach geht alles offline. `monk doktor` prüft die Installation.

## Benutzen

1. Einen Ordner anlegen, Videos und einen Song hineinlegen. Unterordner sind erlaubt.
2. `monk mach ORDNER "dein Wunsch"`. Alternativ den Wunsch in `auftrag.txt` in den Ordner schreiben.
3. Das Video liegt in `ORDNER/autovideomonk/fertig/`. Deine Originale werden nie verändert.

| Du willst | Befehl |
|---|---|
| Schnell probieren | `monk mach ORDNER "..." --vorschau` |
| Szene austauschen | `monk aendere ORDNER "Szene 7 raus, statt Szene 3 die Drehbank"` |
| Tempo ändern | `monk aendere ORDNER "Anfang ruhiger"` |
| Letzten Stand in voller Größe | `monk render ORDNER` |
| Sehen, was im Material steckt | `monk zeig ORDNER` |
| Eine Stelle finden | `monk suche ORDNER "Funken beim Schweißen"` |

Die Szenennummern stehen auf dem Kontaktbogen in `autovideomonk/boegen/`.

**Was der Wunsch versteht:** Länge ("60 Sekunden", "1:30"), Format ("hochkant", "Reel", "16:9"), Reihenfolge ("am Anfang", "dann", "am Ende"), Ausschlüsse ("keine Gesichter"), Tempo ("ruhig", "schnelle Schnitte"), Übergänge ("weiche Übergänge"), Ton ("mit Originalton"), "chronologisch", Titel und Abspann in Anführungszeichen. Alles geht auch als fester Schalter: `monk mach --help`.

## Mit einem Agenten

`install.sh` verlinkt den Skill automatisch, wenn Hermes (`~/.hermes`) oder Claude Code (`~/.claude`) vorhanden ist. Danach reicht im Terminal-Chat: „Mach aus ~/meinvideo ein Reel mit den besten Funkenszenen.“ Ein MCP-Server ist nicht nötig.

## FreeLLMAPI anschließen (freiwillig)

Datei `~/.config/autovideomonk/einstellungen.env` anlegen:

```
MONK_LLM_URL=http://localhost:3001/v1
MONK_LLM_KEY=dein-schluessel-aus-dem-dashboard
MONK_LLM_MODEL=auto
```

- Damit versteht das Programm frei formulierte Wünsche besser. Es gehen dabei nur dein Text, Dateinamen und Stichworte raus.
- `monk mach ... --zweiter-blick` oder `monk blick ORDNER` lässt ein Bildmodell den Schnitt beurteilen und ersetzt beanstandete Szenen. **Dabei verlassen Standbilder deines Videos den Rechner.** Ohne diesen Schalter passiert das nie.
- Jeder andere OpenAI-kompatible Server geht auch, zum Beispiel Ollama. Fällt der Server aus, arbeitet das Programm mit eingebauten Regeln weiter.

## Es lernt deine Handschrift

Jeder Tempowunsch ist ein Beleg. Du kannst den Schnitt auch in DaVinci Resolve oder Kdenlive öffnen (`autovideomonk/export/*.otio` oder `*.xml`), korrigieren, wieder als OTIO speichern und auswerten lassen:

```bash
monk lerne ORDNER korrigiert.otio
monk regel        # zeigt, was aufgefallen ist
monk regel --ja   # übernimmt es
```

Eine Regel braucht mindestens fünf Belege, die sich zu 80 % einig sind, und immer dein Ja. Sie liegt als lesbare Datei in `~/.config/autovideomonk/regel.json` und enthält kein Material.

## Wie es arbeitet

| Schritt | Womit |
|---|---|
| Szenen, Schärfe, Wackeln, Bewegung | PySceneDetect, OpenCV |
| Bildinhalt, deutsche Suche | SigLIP 2 (Google) als ONNX |
| Schläge, Takteins, Dynamik | librosa |
| Szenenwahl | Bewertung aus Inhalt, Schärfe, Bewegung passend zur Musik, Abwechslung |
| Rendern | FFmpeg, jede Szene mit exakter Bildzahl, Ton getrennt gemischt |
| Prüfung | Bildzahl, Tonlänge, Lautheit (−14 LUFS), Schwarzbilder, Schnitt auf Schlag |

Bild und Ton werden nur über Bildnummern verbunden. Dadurch summiert sich kein Versatz auf, egal wie viele Schnitte.

## Grenzen

- Es liefert einen guten Rohschnitt, keine Regiearbeit. Geschichte, Humor und Anschlüsse beurteilt weiterhin ein Mensch.
- Die Takterkennung nimmt 4/4 an. Bei Walzer liegt die Eins oft daneben, die Schnitte bleiben auf dem Schlag.
- Songteile wie „Refrain“ kennt es nicht beim Namen, es folgt der Lautstärke.
- Reden und Interviews schneidet es nicht nach Sinn. Für Sprechpausen liegt ein Versuch in `labor/regula.py`.
- Fotos werden noch nicht eingebaut.
- Der erste Durchlauf dauert: rund eine halbe Minute je Minute Material auf zwei CPU-Kernen. Danach kommt alles aus dem Zwischenspeicher.
- Musikrechte klärst du selbst, bevor du etwas veröffentlichst.

Messwerte: [tests/messung.md](tests/messung.md). Tests: `pip install -e ".[test]" && pytest`.
