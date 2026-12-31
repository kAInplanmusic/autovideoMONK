# Alle Befehle

`monk BEFEHL --help` zeigt jeden Schalter. ORDNER ist der Projektordner mit Videos, Fotos und Musik.

## Schneiden

| Befehl | Tut |
|---|---|
| `monk mach ORDNER "Wunsch"` | neue Fassung. `--vorschau` klein und schnell, `--nur-plan` ohne Rendern |
| `monk drehbuch ORDNER "Wunsch"` | Video nach einem Text im Ordner, zu jedem Satz das passende Bild. `--liste` zeigt nur, was da ist und was fehlt. `--text DATEI`, `--stimme DATEI`, `--dauer SEKUNDEN`, `--musik NAME`, `--untertitel`, `--ohne-text`, `--ki` (Bildideen vom Sprachmodell, der Text geht hinaus), `--sprache de` |
| `monk rede ORDNER` | Sprechvideo: Pausen, Füllwörter, doppelte Anläufe heraus. `--text` zeigt nur die Sätze. `--raus`, `--nur`, `--rein NR`, `--skript DATEI`, `--auswahl "Wunsch"` (Sprachmodell, nur Text geht hinaus), `--alles`, `--mit-fuellwoertern`, `--pausen 0.35`, `--naeher`, `--untertitel`, `--musik NAME`, `--ton-rein`, `--stimme-klar`, `--sprache de` |
| `monk kameras ORDNER` | Kameras oder Takes über den Ton gleichsetzen und umschneiden. `--ton DATEI`, `--laenge SEKUNDEN`, `--sprecher`, `--von`, `--bis` |
| `monk aendere ORDNER "Wunsch"` | letzte Fassung ändern. `--fassung N` geht von Fassung N aus, `--neu` wählt alles neu |
| `monk render ORDNER` | letzte Fassung in voller Größe |
| `monk looks ORDNER` | alle Farblooks auf einem Blatt, an der längsten Szene. `monk looks ORDNER 3` nimmt Szene 3. `--lut super8` oder `--lut vorbild.jpg` macht daraus eine Farbtabelle (`.cube`) |
| `monk varianten ORDNER "Auftrag"` | drei Vorschauen als eigene Fassungen, mit Messwerten. `--anzahl 2` bis `4`. Die Wahl trifft der Mensch. Was danach mit `--fassung NR` in voller Qualität gerechnet wird, merkt sich monk als seinen Geschmack |
| `monk untertitel ORDNER` | alle Untertitel mit Nummer und Zeit. Verbessern: `monk aendere ORDNER --untertitel 3 "So ist es richtig"` oder `--untertitel Fräße Fräse` für ein Wort überall |
| `monk warum ORDNER 5` | warum Szene 5 gewählt wurde. Ohne Nummer alle Szenen kurz. Ändert nichts |
| `monk blick ORDNER` | Bildmodell prüft den Schnitt (KI-Server, Standbilder verlassen den Rechner) |

Schalter bei `mach`: `--dauer SEKUNDEN`, `--format 16:9|9:16|1:1|4:5|4:3|21:9`, `--fps 24|25|30|50|60` (ohne Angabe passend zum Material), `--anfang/--mitte/--ende BILD` (mehrfach), `--titel`, `--musik "A + B"`, `--musik alle`, `--ohne-musik`, `--musik-ab SEKUNDE`, `--tempo 1.3`, `--look`, `--regie`, `--filter NAME:0.4`, `--uebergang`, `--lut DATEI.cube`, `--angleichen`, `--aufloesung 4k`, `--art NAME`, `--sicher`.

Schalter bei `aendere`: `--raus NR` (entfernen, Video wird kürzer), `--austauschen NR` (anderes Bild, gleiche Länge), `--tausche NR BILD`, `--laenge NR 2.5` oder `NR +1`, `--setze NR clip.mp4@12.5`, `--effekt NR zeitlupe`, `--uebergang NR NAME`, `--sprecher DATEI` (oder `aus`), dazu Format, Bildrate, Tempo, Titel, Stil, Filter wie oben.

`--ziel` bei `render`: `qualitaet` (Vorgabe), `ausgewogen`, `klein`, `schnell`, `youtube`, `social`, `web` (WebM mit Titelbild), `h265`, `av1`, `prores`, `archiv`.

## Was der Satz versteht

- Länge, Format, Reihenfolge („am Anfang … dann … am Ende“), Titel und Abspann in Anführungszeichen („Titel größer“, „Titel unten“), „mit Logo unten links“ (Datei `logo.png` im Ordner, sonst `--logo DATEI`), eigene Schrift mit `--schrift DATEI`, Tempo, Übergänge, Looks, „in 4K“
- Format: „hochkant“, „quer“, „quadratisch“, „4:5“ oder „für den Instagram-Feed“, „Breitbild“ oder „21:9“, „4:3“. Eine Zahl geht vor Wörtern wie „Instagram“. Andere Formate sagt monk ab und nimmt das ähnlichste. „mit 60 fps“ geht auch
- Auswahl: „nur vom Samstag“, „nur aus Schwäbisch Gmünd“, „ohne verwackelte Clips“, „keine Gesichter“, „mit Fotos“, „chronologisch“
- Je Szene: „am Anfang das Auto aus Schwäbisch Gmünd“. Ort und Zeit gelten dann nur dort
- Nach der Vorschau: „nach Szene 3 noch eine Szene mit der Drehbank“, „Szene 4 raus“, „Szene 4 austauschen“, „Szene 4 länger“, „Szene 4 zwei Sekunden lang“, „tausche Szene 3 und 5“, „Szene 5 an den Anfang“, „Szene 5 vor Szene 2“, „kein Obst mehr“ und „ohne Stuttgart“ (findet die Szenen selbst, tauscht nur sie), „keine Gesichter mehr“ (braucht einmal `monk personen laden`), „mehr Marschkapelle“ und „am Ende mehr Marschkapelle“ (zeigt mehr Szenen davon, gleiche Länge)
- Kapitel: im Auftrag „Kapitel: Anfahrt, Werkstatt, Fest, 3 Minuten“ oder „Kapitel 1: Werkstatt, 40 Sekunden, ruhig, Kapitel 2: Fest“, „in 3 Kapitel aufteilen“, „ohne Kapiteltitel“. Danach „Kapitel 2 heißt Montage“, „Kapitel 2 raus“, „Kapitel 2 länger“, „Kapitel 2 auf 40 Sekunden“, „Kapitel 3 vor Kapitel 1“, „neues Kapitel Abschied“, „ohne Kapitel“. Zeiten für YouTube stehen in `..._kapitel.txt` neben dem fertigen Video
- Dazu in eine Szene: „Szene 3 Name: Erika Beispiel, Tätowiererin“, „Szene 3 und 5 nebeneinander“, „Szene 4 geteilt mit der Drehbank“, „Szene 2 Bild im Bild mit Szene 6“, „Szene 6 als Mosaik“, „Szene 3 wieder allein“
- Hintergrund und Farbe: „ersetze den grünen Hintergrund durch das Meer“ (oder `bild.jpg`, „schwarz“), „Farben wie vorbild.jpg“, „Farben wie in Szene 4“, „ohne Vorbild“
- Kamera: „am Anfang ein Schwenk“, „nur feste Einstellungen“, „keine Zooms“
- Personen und Tiere, die `monk personen` gelernt hat: „am Anfang Erika“, „ohne Bello“
- Ruhe und Ton: „Wackler raus“, „Szene 3 beruhigen“, „Ton entrauschen“, „Stimme klarer“
- Ton: „ohne Musik“, „mit Originalton“, „Musik leiser“, „Originalton lauter“, „Musik am Ende leiser“, „am Anfang ohne Musik“, „mit Untertiteln“, „Untertitel Wort für Wort“, „Musik passend kürzen“ (endet mit dem echten Schluss), „mit Geräuschen auf den Schnitten“, „Klick auf jedem Schnitt“

## Material

| Befehl | Tut |
|---|---|
| `monk sichten HAUPTORDNER` | neue Videos in allen Projektordnern ansehen, geschnitten wird nur mit `--vorschau`. `--automatisch an` oder `aus`, `--zeiten "0-2, 10-12, 16-18"`, `--stand`. Nur auf Wunsch des Menschen: `--vorschau` baut Projekten ohne Fassung gleich eine erste Vorschau, `--wunsch "30 Sekunden, hochkant"` sagt, was es werden soll. Von 4K-Aufnahmen entstehen kleine Kopien, damit Vorschauen schneller gehen |
| `monk personen lerne ORDNER` | Personen und Tiere lernen, je Name ein Unterordner mit Beispielbildern. `--name NAME`: der ganze Ordner zeigt einen. `zeige PROJEKT`, `vergiss NAME`, ohne alles: wer bekannt ist |
| `monk zeig ORDNER` | Zeit, Ort, Farben, Inhalt je Clip, Kontaktbogen |
| `monk suche ORDNER "..."` | nach Inhalt, Zeit, Ort, Farbe, Eigenschaft, auch gemischt |
| `monk bibliothek ["..."]` | bekannte Projekte zeigen oder in allen suchen, `--vergiss ORDNER` |
| `monk beschreibe ORDNER` | Bildmodell beschreibt Clips für bessere Suche (KI-Server) |
| `monk erlaube ORDNER` | **nur der Mensch selbst:** Standbilder und Ton dieses Projekts dürfen an die KI-Quellen. `--weg` nimmt es zurück, ohne Ordner: was erlaubt ist |
| `monk mitschreiben ORDNER` | Sprache zu Text auf diesem Rechner, braucht einmal `bash install.sh --sprache`. `--genau`: größeres Modell holen und alles neu mitschreiben. `--server`: der KI-Server hört zu, der Ton verlässt den Rechner |
| `monk shotlist ORDNER "..."` | welche Bilder noch fehlen |
| `monk sichern KARTE ZIEL`, `monk archiv ORDNER ZIEL` | geprüft kopieren |
| `monk saetze` | was monk nicht verstanden hat, nur auf diesem Rechner, `--loeschen` leert die Liste |
| `monk messbild ORDNER --szene 5` | Farben und Helligkeit messen |

## Aufräumen

| Befehl | Tut |
|---|---|
| `monk aufraeumen ORDNER` | zeigt nur, was wegkann: Zwischenstände und Reste. Löscht nach Rückfrage oder mit `--ja` |
| `... --alles` | auch die Sichtung und Musikanalyse. Der nächste Lauf dauert dann wieder so lange wie der erste |
| `... --fassung 2 4` | nur diese Fassungen mit Videos, Untertiteln, Kontaktbogen, Bericht und Export |
| `... --behalte 3` | alle Fassungen außer den letzten drei |

`--ja` **nur, wenn der Mensch die gezeigte Liste gesehen und zugestimmt hat**, Gelöschtes kommt nicht zurück. Die letzte brauchbare Fassung geht nur mit `--fassung NR --auch-letzte`. Nummern gelöschter Fassungen werden nicht neu vergeben. Beschreibungen, Mitschriften und `KI_...` bleiben immer. Während ein Gespräch oder die Handyseite in diesem Ordner arbeitet, geht es nicht.

## Erzeugen

| Befehl | Tut |
|---|---|
| `monk zwischen ORDNER A@ende B@0 --sekunden 1.5` | Bilder zwischen zwei Standbildern, lokal |
| `monk erzeuge ORDNER bild "..."` | Bild, mit `--vorlage clip@3.5` ein vorhandenes verändern (KI-Server) |
| `monk erzeuge ORDNER film "..."` | kurzer Film (KI-Server) |
| `monk sprich ORDNER "..."` | Sprecherstimme (KI-Server) |

Alles Erzeugte heißt `KI_...`, damit es erkennbar bleibt.

## Ablauf planen

| Befehl | Tut |
|---|---|
| `monk ablauf ORDNER "AUFTRAG"` | Liste der Einstellungen und Frage an ein Sprachmodell, in `autovideomonk/ablauf/frage.txt`. Baut nichts |
| `monk mach ORDNER "AUFTRAG" --ablauf DATEI` | baut nach der Antwort. Derselbe Auftrag wie oben |
| `--regisseur ki`, `eingebaut`, `aus` | wer plant. Vorgabe: Sprachmodell, wenn eines eingerichtet ist, sonst eingebaut |

## Lernen und Nachschlagen

`monk bewerte ORDNER 4 "Grund"`, `monk vorbild DATEI "Grund"`, `monk vorbild ORDNER` (Unterordner = Stilrichtung, `NAME.txt` = Notiz), `monk merke "Satz"`, `monk gedaechtnis`, `monk lerne ORDNER korrigiert.otio`, `monk regel`, `monk katalog BEGRIFF`, `monk lexikon WORT`, `monk lexikon "NAME" "was man sieht"`, `monk lexikon --weg NAME`, `monk doktor`.

| Befehl | Tut |
|---|---|
| `monk erinnere ["..."]` | Tagebuch durchsuchen: Videos, Wünsche, Noten, Merksätze aus allen Projekten. Auch „gestern“, „Dezember“, „2026-12-24“. `--anzahl`, `--lang` |
| `monk erinnere --zurueckholen NR` | alten Schnitt als neueste Fassung ins Projekt legen |
| `monk gedaechtnis --sichern ORDNER` | Gedächtnis, Tagebuch und Regeln sichern, `restic:ABLAGE` verschlüsselt. Keine Videos, keine Schlüssel |
| `monk gedaechtnis --holen DATEI` | Sicherung zurückspielen, der jetzige Stand wird vorher gesichert |
| `monk aktualisieren` | neuen geprüften Stand holen, ausprobieren, bei einem Fehler zurück. `--pruefen` schaut nur, `--automatisch an` oder `aus` |
| `monk mcp --einrichten` | zeigt, wie ein Agent monk als Werkzeugkasten bekommt |

Beim Tempo gilt: erst der Auftrag, dann die angenommene `monk regel` aus korrigierten Timelines, dann die Noten.

## Für den Menschen

`monk` oder `monk start` (Gespräch), `monk app` (Browser, mit `--tailscale` auch vom Handy, `--dienst` startet mit dem Rechner), `monk ki --einrichten`.

## Seltener gebraucht

| Schalter | Tut |
|---|---|
| `--ohne-nummern` | keine Szenennummer und Zeit in der Vorschau |
| `--ohne-erfahrung` | Gedächtnis bei diesem Video nicht benutzen. `--sicher` benutzt es, probiert aber nichts Neues |
| `--ohne-bildmodell` | schneller, aber monk kennt dann nur Dateinamen, Schärfe und Bewegung |
| `render --plan DATEI` | einen selbst geänderten Schnittplan (JSON) rendern |

Einstellungen stehen in `~/.config/autovideomonk/einstellungen.env`, je Zeile `NAME=Wert`. Dieselben Namen gehen auch als Umgebungsvariable.

| Name | Bedeutung |
|---|---|
| `MONK_AUSGABE` | Vorgabe fürs fertige Video, zum Beispiel `ausgewogen` |
| `MONK_SCHRIFT` | eigene Schriftdatei für Titel |
| `MONK_MODELL` | Ordner mit dem Bildmodell |
| `MONK_PROJEKTE` | Hauptordner für `monk app` |
| `MONK_HARDWARE` | `aus` schaltet den Grafikchip ab |
| `MONK_GRUENDLICH` | `1` sichtet jedes Bild, langsamer |
| `MONK_LLM_URL`, `MONK_LLM_KEY`, `MONK_LLM_MODEL` | KI-Server, richtet `monk ki --einrichten` ein |
| `MONK_NVIDIA_KEY`, `MONK_NVIDIA_MODELL`, `MONK_DEEPSEEK_KEY`, `MONK_DEEPSEEK_MODELL` | weitere Quellen, richtet `monk ki --einrichten --anbieter NAME` ein. Das Modell sucht monk sonst selbst |
| `MONK_SPRACHMODELL` | `genau`, `klein` oder ein Ordner mit einem eigenen Whisper-Modell |
| `MONK_KI_BILD`, `MONK_KI_FILM`, `MONK_KI_HOEREN`, `MONK_KI_STIMME_MODELL` | festes Modell für Bild, Film, Mitschrift, Stimme |
| `MONK_GEDAECHTNIS`, `MONK_REGEL`, `MONK_EINSTELLUNGEN` | andere Orte für diese Dateien |
| `MONK_DEBUG` | `1` zeigt bei einem Fehler alles. Sonst steht es in `fehler.log` neben den Einstellungen |

## Wo was liegt

`ORDNER/autovideomonk/`: `fertig/` Videos, `.srt` und `.vtt`, `boegen/` Kontaktbögen, `plaene/` Schnittpläne (JSON), `export/` Timeline für DaVinci Resolve und Kdenlive (OTIO, XML, EDL), `ton/` herausgelöster Kameraton, `cache/` Zwischenspeicher, aufräumen mit `monk aufraeumen ORDNER`.
