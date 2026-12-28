# Was noch zu tun ist

Stand: 28. Dezember 2026. **Das ist die einzige Liste mit offenen Punkten.** Sie wird von oben nach unten abgearbeitet.

Zusammengeführt aus der Prüfliste vom 27.12., dem Rest der Prüfung vom 24.12., `WEGPLAN.md` und `STATUS.md`. Die ausführlichen Berichte stehen unverändert in [archiv/PRUEFUNGEN_2026-12.md](archiv/PRUEFUNGEN_2026-12.md). „Prüfliste 8“ meint dort Punkt 8.

**So wird gearbeitet:** Jeder Fehler bekommt zuerst einen Test. Eine Etappe wird am Stück gebaut, einmal mit `./testen.sh` auf beiden Ständen geprüft und kommt dann auf `main`. Erledigtes wird abgehakt und kommt in `CHANGELOG.md`.

**Belege:** *Ausprobiert* heißt: am 28.12. nachgestellt und gesehen. *Gelesen* heißt: steht so im Code. Aufwand: klein, mittel, groß, geschätzt.

| Etappe | Worum es geht | Punkte |
|---|---|---|
| 1 | Reparieren: Hier geht heute etwas schief | 9 |
| 2 | Sicher und verlässlich im Alltag | 5 |
| 3 | Bequemer und schneller | 7 |
| 4 | Bessere Schnitte | 7 |
| Nebenher | Mit echten Aufnahmen prüfen, das geht nur mit dir | 8 |

## Etappe 1: Reparieren

- [ ] **1.1 Zwei Vorgänge schreiben dieselbe Datei.** *Ausprobiert:* Schreiben zwei Vorgänge pausenlos in dieselbe Datei, scheitern über 40 % der Versuche, und neunmal in 3000 war die Datei beim Lesen kaputt. Im Alltag trifft es vor allem die Liste aller Projekte, wenn Handyseite, Hermes und das Ansehen zu festen Zeiten zugleich laufen. Ist sie kaputt, vergisst monk alle Projekte. Lösung: eigene Zwischendatei je Vorgang, danach auch den Ordner sichern, und die Projektliste nur unter einer Sperre ändern. `projekt.py`, `bibliothek.py`, klein (Prüfliste 8)
- [ ] **1.2 Abmelden am Handy wirkt nicht richtig.** *Ausprobiert:* Die alte Anmeldung gilt danach weiter, bis zu 90 Tage. Lösung: Abmelden macht sie auf dem Rechner ungültig, dazu „alle Geräte abmelden“, und wer 30 Tage nicht da war, meldet sich neu an. Bis dahin hilft `monk app --neuer-code`, das wirft alle hinaus. `app.py`, klein (Prüfliste 2)
- [ ] **1.3 Schlüssel für KI-Dienste gehen unverschlüsselt ins Internet**, wenn die Adresse mit `http://` beginnt. *Gelesen.* Lösung: `http://` nur noch für den eigenen Rechner, das eigene Heimnetz und Tailscale, sonst nur `https://`. `router.py`, `ki.py`, klein (Prüfliste 3)
- [ ] **1.4 Eine beschädigte Fassung verschwindet am Handy ohne ein Wort.** *Ausprobiert,* und im Terminal kommt in zwei von drei Fällen nur „Damit habe ich nicht gerechnet“. Lösung: „Fassung 2 ist beschädigt“ anzeigen, die anderen bleiben benutzbar. `projekt.py`, `app.py`, klein (Prüfliste 10)
- [ ] **1.5 Abgebrochener Zwischenclip bleibt liegen.** *Ausprobiert:* Im Videoordner liegt dann eine 48 Byte große Datei, die monk für einen Clip hält. Lösung: erst unter `tmp_` schreiben, dann umbenennen, bei jedem Fehler aufräumen und FFmpeg beenden. Bei Fotos fehlt dieses Aufräumen auch, dort liegt der Rest aber nicht zwischen deinen Aufnahmen. `wissen.py`, `bibliothek.py`, klein (Prüfliste 6)
- [ ] **1.6 Ein kaputtes PDF kann monk für immer aufhalten.** *Gelesen.* Lösung: Zeitgrenze für `pdftotext`. `drehbuch.py`, klein (Prüfliste 6)
- [ ] **1.7 Aufgeblähte Word-Datei.** *Ausprobiert:* 0,4 MB auf der Platte werden zu 0,8 GB im Speicher. Lösung: Größe vorher ansehen und ablehnen. `drehbuch.py`, klein (Prüfliste 9)
- [ ] **1.8 Abbruch beim Hochladen im letzten Augenblick** hinterlässt eine leere Datei mit richtigem Namen. *Gelesen.* Sehr selten, betroffen ist nur der Moment des Umbenennens. Der Vorschlag aus der Prüfliste geht auf exFAT-Platten nicht, dort braucht es einen zweiten Weg. `app.py`, klein (Prüfliste 12)
- [ ] **1.9 Eine gelernte Person mit beschädigter Datei gilt still als unbekannt.** *Gelesen.* Lösung: sagen, wen monk neu lernen muss. `personen.py`, klein (Rest von Prüfliste 11)

## Etappe 2: Sicher und verlässlich im Alltag

- [ ] **2.1 Lange Aufnahmen brauchen zu viel Speicher.** *Ausprobiert mit drei Stunden:* Kamerabewegung 4,9 GB, Musik 1,9 GB, Mitschreiben 1,4 GB allein für den Ton. Das Ansehen selbst ist mit 0,8 GB in Ordnung. Lösung: stückweise rechnen, zuerst bei der Kamerabewegung. `kamera.py`, `sprache.py`, `musik.py`, mittel (Prüfliste 7)
- [ ] **2.2 Deine Zustimmung kommt wirklich von dir.** *Gelesen:* Bevor Bilder den Rechner verlassen, muss der Agent nur behaupten, dass du Ja gesagt hast. Lösung: Du erlaubst es je Projekt selbst, am Handy oder im Terminal, und monk führt Buch, was hinausging. Ein Agent mit eigenem Terminal könnte auch das umgehen, es schützt also vor Versehen und nicht vor Absicht. `mcp.py`, `app.py`, mittel (Prüfliste 4)
- [ ] **2.3 Nur geprüfte Stände holen.** `monk aktualisieren` nimmt heute, was gerade auf `main` liegt. Lösung: Jeder Stand, der `./testen.sh` bestanden hat, bekommt eine Marke, und geholt werden nur markierte. Von selbst läuft das nur, wenn du es eingeschaltet hast. `aktuell.py`, mittel (Prüfliste 1 und 21)
- [ ] **2.4 Feste Paketversionen.** Heute holt die Installation die neuesten passenden Pakete. Ein fehlerhaftes neues Paket trifft dich dann sofort. Lösung: genau die geprüften Versionen samt Prüfsumme festhalten, für Python 3.10 und 3.12. `install.sh`, mittel (Prüfliste 1)
- [ ] **2.5 Prüfsumme für Bildmodell und Spracherkennung,** wie sie die Gesichtserkennung schon hat. `sehen.py`, `sprache.py`, klein (Prüfliste 5)

## Etappe 3: Bequemer und schneller

- [ ] **3.1 Schnelle Testrunde.** Reine Logiktests in ein bis zwei Minuten, dazu ein Test, der die Handyseite in einem echten Browser öffnet. Der volle Lauf bleibt Pflicht vor `main`. `pyproject.toml`, `tests/`, mittel (Prüfliste 14)
- [ ] **3.2 Kleine Kopien für schnellere Vorschau bei 4K.** Mittel
- [ ] **3.3 Varianten am Handy und im Gespräch.** „Zeig mir drei Varianten“, ansehen, eine antippen. Bisher nur im Terminal und über Agenten. `gespraech.py`, `app.html`, mittel
- [ ] **3.4 Die volle Größe behält die Nummer der Vorschau.** Klein bis mittel
- [ ] **3.5 Morgens liegt eine Vorschau bereit.** Das nächtliche Ansehen gibt es schon (`monk sichten`), das Schneiden fehlt. Nur, wenn du es einschaltest. Mittel
- [ ] **3.6 Untertitel vor dem Rendern verbessern** können. Mittel
- [ ] **3.7 Zweimal dieselbe Kritik:** Den Vorschlag für eine Regel auch im Gespräch machen, nicht nur im Terminal. Klein

## Etappe 4: Bessere Schnitte

- [ ] **4.1 Übergänge zwischen Szenen bewerten,** nach Bewegung und Farbe. Mittel
- [ ] **4.2 Taktanfang genauer erkennen, Dreivierteltakt.** Mittel
- [ ] **4.3 Schon verlangsamt gespeicherte Handyclips erkennen.** Klein
- [ ] **4.4 Szene zusätzlich an beliebiger Stelle einfügen.** Bisher wird ersetzt oder verschoben. Mittel
- [ ] **4.5 Titel und die übrigen Übergänge an andere Schnittprogramme geben.** Mittel
- [ ] **4.6 „Keine Gesichter mehr“** findet die Szenen selbst. Mittel
- [ ] **4.7 Aufnahmen von DJI und Sony:** Begleitdateien lesen, Zeitzone aus dem Aufnahmeort. Klein

## Nebenher: mit echten Aufnahmen prüfen

Alle Tests laufen mit künstlichem Material. Hier zeigt sich, was im Alltag wirklich hakt. **Was dabei auffällt, geht vor allem anderen.** Aufnahmen und Namen bleiben auf deinem Rechner (Prüfliste 13).

- [ ] Sprechvideo, ein bis zwei Minuten: Ist ein Wort abgeschnitten, ein Satz falsch erkannt?
- [ ] Zwei Kameras oder Handys, dieselbe Szene
- [ ] Greenscreen
- [ ] Personen und Tiere mit den echten Beispielbildern anlernen
- [ ] Ein echter Filmtext als Drehbuch
- [ ] Suche am eigenen Material, danach die Grenze „finde ich nicht sicher“ einstellen
- [ ] NVIDIA, DeepSeek und der Film aus Start- und Endbild (LTX) mit echtem Schlüssel
- [ ] Läuft die Vorschau auf deinem Grafikchip? Danach soll `monk doktor` ihn nennen

## Wenn es einmal nötig wird

| Was | Wann |
|---|---|
| Eigene Lizenz, `SECURITY.md`, `CONTRIBUTING.md`, englische Kurzfassung (Prüfliste 17, 19, 22) | sobald das Repo öffentlich wird. Zurzeit ist es privat. Die Lizenz musst du wählen |
| Prüfung auf GitHub bei jedem Hochladen (Prüfliste 18) | sobald andere mitarbeiten. Ein voller Lauf kostet rund 110 Minuten Guthaben, `./testen.sh` nichts |
| Große Dateien wie `bau.py` aufteilen, Typangaben (Prüfliste 20) | nur dort, wo ohnehin umgebaut wird |
| Mehr Tests mit kaputten Dateien (Prüfliste 15) | bei jedem Leser, der ohnehin angefasst wird. Eine Stichprobe mit 15 kaputten Textdateien am 28.12. ergab keinen Absturz |
| FCPXML für neues Final Cut, Klappen lesen, Rollen und Slide, freie Zeitkurven, Hall entfernen, feste Wörter an einer Stelle | wenn du es wirklich brauchst |
| Probeschnitt gegen AgentShot, Vorher und Nachher als Bild, „Bild steht“ | wenn Zeit ist |
| Drei alte Zweige auf GitHub löschen: `testergebniss`, `claude/awesome-fermat-nv4o0t`, `arena/386d243f-autovideomonk` | jederzeit, sie stecken vollständig in `main`. Die zehn älteren sind schon weg |

## Geprüft und verworfen

| Behauptung oder Vorschlag aus der Prüfliste | Warum nicht |
|---|---|
| 1: Alle Installationen führen nachts fremden Code aus | Das Aktualisieren von selbst ist ausgeschaltet, bis man es einschaltet |
| 2: Anmeldung nur noch über `https` | Damit ginge `monk app --tailscale` nicht mehr. Tailscale verschlüsselt selbst |
| 2: Gefälschte Absenderadresse umgeht die Bremse beim Code | Zählt nur bei Zugriffen vom eigenen Rechner, und dort nur die letzte Adresse. Von außen geht das nicht |
| 3: `http://` nur für den eigenen Rechner | Ein KI-Server auf einem anderen Rechner im Heimnetz ist vorgesehen. Daher die weichere Regel in 1.3 |
| 4: Werkzeuge für Agenten als zerstörerisch kennzeichnen | Sie legen nur neue Fassungen an und überschreiben keine Aufnahmen. Das jetzige Zeichen stimmt |
| 6: Zeitgrenze für `restic` | restic fragt nach dem Passwort und lädt vielleicht lange hoch. Eine Grenze würde gute Sicherungen abbrechen |
| 11: Die Suche wird still schlechter, wenn das Bildmodell fehlt | Die Handyseite sagt es: „Ohne Bildverständnis erkenne ich Motive nur an Dateinamen“ |
| 16: Zwei Uploads füllen zusammen die Platte | Der freie Platz wird vor jedem Stück von 8 MB neu geprüft, nicht nur am Anfang. Lasttests lohnen für ein, zwei Geräte nicht |
| 21: Es gibt nur einen Commit | Es sind 130, die Prüfung hatte nur eine verkürzte Kopie. Marken kommen mit 2.3 |

**Bewusst nicht:** KI-Hochrechnen, Freistellen ohne Greenscreen und Objekte entfernen (Grafikkarte nötig), Cloud-Pflicht, Premiere oder Resolve fernsteuern, Schnitt mit einer Note bewerten, Gesichter erzeugen oder tauschen, YouTube-Download.
