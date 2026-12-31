# Was noch zu tun ist

Stand: 29. Dezember 2026. **Das ist die einzige Liste mit offenen Punkten.** Sie wird von oben nach unten abgearbeitet.

Zusammengeführt aus der Prüfliste vom 27.12., dem Rest der Prüfung vom 24.12., `WEGPLAN.md` und `STATUS.md`. Die ausführlichen Berichte stehen unverändert in [archiv/PRUEFUNGEN_2026-12.md](archiv/PRUEFUNGEN_2026-12.md). „Prüfliste 8“ meint dort Punkt 8.

**So wird gearbeitet:** Jeder Fehler bekommt zuerst einen Test. Eine Etappe wird am Stück gebaut, einmal mit `./testen.sh` auf beiden Ständen geprüft und kommt dann auf `main`. Erledigtes wird abgehakt und kommt in `CHANGELOG.md`.

**Belege:** *Ausprobiert* heißt: am 28.12. nachgestellt und gesehen. *Gelesen* heißt: steht so im Code. Aufwand: klein, mittel, groß, geschätzt.

| Etappe | Worum es geht | Punkte |
|---|---|---|
| 1 | Reparieren: Hier ging etwas schief | fertig |
| 2 | Sicher und verlässlich im Alltag | fertig |
| 3 | Bequemer und schneller | fertig |
| 4 | Bessere Schnitte | fertig |
| Nebenher | Mit echten Aufnahmen prüfen, das geht nur mit dir | 9 |

## Etappe 1: Reparieren (fertig 28.12.)

- [x] **1.1 Zwei Vorgänge schreiben dieselbe Datei:** eigene Zwischendatei je Vorgang, Sperre für die Projektliste (Prüfliste 8)
- [x] **1.2 Abmelden am Handy,** alle Geräte abmelden, 30 statt 90 Tage. Dabei gefunden: `monk app --neuer-code` wirkte erst nach dem nächsten Start der Oberfläche, jetzt sofort (Prüfliste 2)
- [x] **1.3 Schlüssel nie unverschlüsselt ins Internet** (Prüfliste 3)
- [x] **1.4 Beschädigte Fassung** wird genannt und lässt sich am Handy löschen (Prüfliste 10)
- [x] **1.5 Abgebrochener Zwischenclip** und halbe Fotoclips werden weggeräumt (Prüfliste 6)
- [x] **1.6 Kaputtes PDF:** Schluss nach 60 Sekunden (Prüfliste 6)
- [x] **1.7 Aufgeblähte Word-Datei:** höchstens 30 MB ausgepackt (Prüfliste 9)
- [x] **1.8 Abbruch beim Hochladen:** Umbenennen in einem Schritt. Auf Dateisystemen, die das nicht können, bleibt der alte Weg, der bei Fehlern aufräumt. Nur ein Stromausfall in genau diesem Moment kann dort noch eine leere Datei hinterlassen (Prüfliste 12)
- [x] **1.9 Beschädigte gelernte Person** wird genannt (Prüfliste 11)

## Etappe 2: Sicher und verlässlich im Alltag (fertig 28.12.)

- [x] **2.1 Lange Aufnahmen brauchen viel weniger Speicher.** Nachgemessen mit drei Stunden: Kamerabewegung 0,07 statt 4,9 GB, Mitschreiben 0,23 statt 1,4 GB, Musik 1,0 statt 1,9 GB (Prüfliste 7)
- [x] **2.2 Deine Zustimmung kommt wirklich von dir:** `monk erlaube`, am Handy unter „Material“, und ein Eintrag im Tagebuch, sobald etwas hinausgeht. Gilt auch für Befehle, die ein Agent ohne Menschen davor eintippt. Es schützt vor Versehen, nicht vor Absicht (Prüfliste 4)
- [x] **2.3 Nur geprüfte Stände holen:** Marke `geprueft-...` nach dem grünen Lauf. Ohne jede Marke gilt `main` (Prüfliste 1 und 21)
- [x] **2.4 Feste Paketversionen** mit Prüfsummen, geschrieben von `./pakete.sh` (Prüfliste 1)
- [x] **2.5 Prüfsumme für Bildmodell und Spracherkennung** beim Laden. Was schon auf der Platte liegt, wird nicht noch einmal geprüft (Prüfliste 5)

## Etappe 3: Bequemer und schneller (fertig 28.12.)

- [x] **3.1 Schnelle Testrunde:** `pytest -n 3 --schnell`, gut 2000 Tests in einer Minute. `tests/test_browser.py` bedient die Handyseite in einem echten Browser. Der volle Lauf bleibt Pflicht vor `main`
- [x] **3.2 Kleine Kopien für schnellere Vorschau bei 4K.** Sie entstehen beim Ansehen von selbst (`monk sichten`)
- [x] **3.3 Varianten am Handy und im Gespräch:** „Zeig mir drei Varianten“ an jeder Stelle oder der Knopf vor dem Bauen, dann eine antippen
- [x] **3.4 Die volle Größe behält die Nummer der Vorschau.** Eine neue Nummer gibt es nur, wenn sonst ein fertiges Video oder eine von Hand bearbeitete Timeline überschrieben würde
- [x] **3.5 Morgens liegt eine Vorschau bereit,** wenn du es einschaltest: `monk sichten HAUPTORDNER --automatisch an --vorschau`
- [x] **3.6 Untertitel vor dem Rendern verbessern:** am Handy, als Satz oder mit `monk untertitel`
- [x] **3.7 Zweimal dieselbe Kritik:** monk fragt im Gespräch, ob daraus eine Regel werden soll

## Etappe 4: Bessere Schnitte (fertig 28.12.)

- [x] **4.1 Übergänge zwischen Szenen bewerten,** nach Bewegung und Farbe
- [x] **4.2 Taktanfang genauer erkennen, Dreivierteltakt.** Offen bleibt: Manchmal hört monk das Tempo doppelt oder halb so schnell
- [x] **4.3 Schon verlangsamt gespeicherte Handyclips erkennen:** Android und Sony. iPhones vermerken es nicht
- [x] **4.4 Szene zusätzlich an beliebiger Stelle einfügen:** „nach Szene 3 noch eine Szene mit der Drehbank“
- [x] **4.5 Titel und die übrigen Übergänge an andere Schnittprogramme geben:** Titel als durchsichtige Filme, Übergänge als weiche Blende mit Marke. In den Programmen selbst noch nicht angesehen, siehe Nebenher
- [x] **4.6 „Keine Gesichter mehr“** findet die Szenen selbst
- [x] **4.7 Aufnahmen von DJI und Sony:** Begleitdateien, Zeitzone aus dem Aufnahmeort

## Nebenher: mit echten Aufnahmen prüfen

Alle Tests laufen mit künstlichem Material. Hier zeigt sich, was im Alltag wirklich hakt. **Was dabei auffällt, geht vor allem anderen.** Aufnahmen und Namen bleiben auf deinem Rechner (Prüfliste 13).

- [ ] Sprechvideo, ein bis zwei Minuten: Ist ein Wort abgeschnitten, ein Satz falsch erkannt? *Vorgeprüft mit zwei fremden Aufnahmen, vier Fehler behoben*
- [ ] Zwei Kameras oder Handys, dieselbe Szene. *Vorgeprüft mit echter Rede und nachgemachter zweiter Spur*
- [ ] Greenscreen mit echtem Stoff und einem Menschen davor. *Vorgeprüft mit einem Computerbild vor Grün*
- [ ] Personen und Tiere mit den echten Beispielbildern anlernen
- [ ] Ein echter Filmtext als Drehbuch
- [ ] Suche am eigenen Material, danach die Grenze „finde ich nicht sicher“ einstellen
- [ ] NVIDIA, DeepSeek und der Film aus Start- und Endbild (LTX) mit echtem Schlüssel
- [ ] Timeline in Resolve, Premiere oder Kdenlive öffnen: Liegen Titel und Übergänge richtig?
- [ ] Läuft die Vorschau auf deinem Grafikchip? Danach soll `monk doktor` ihn nennen

## Wenn es einmal nötig wird

| Was | Wann |
|---|---|
| Eigene Lizenz, `SECURITY.md`, `CONTRIBUTING.md`, englische Kurzfassung (Prüfliste 17, 19, 22) | sobald das Repo öffentlich wird. Zurzeit ist es privat. Die Lizenz musst du wählen |
| Prüfung auf GitHub bei jedem Hochladen (Prüfliste 18) | sobald andere mitarbeiten. Ein voller Lauf kostet rund 110 Minuten Guthaben, `./testen.sh` nichts |
| Beispielvideo und Bilder in der README | sobald ein Video da ist, das du zeigen willst |
| Große Dateien wie `bau.py` aufteilen, Typangaben (Prüfliste 20) | nur dort, wo ohnehin umgebaut wird |
| Mehr Tests mit kaputten Dateien (Prüfliste 15) | bei jedem Leser, der ohnehin angefasst wird. Stichproben am 28. und 29.12. mit zusammen 127 Fällen ergaben keinen Absturz |
| FCPXML für neues Final Cut, Klappen lesen, Rollen und Slide, freie Zeitkurven, Hall entfernen, feste Wörter an einer Stelle | wenn du es wirklich brauchst |
| Zwischenbilder mit Grafikkarte, Blickführung von Schnitt zu Schnitt, Ton schon vor dem Bild als Vorgabe (auf Wunsch geht es) | wenn du es an einem echten Video vermisst |
| Pausen im Sprechertext, in denen nur die Musik spielt | wenn „Musik mehr einbinden“ (lauter) nicht reicht |
| Vorbilder direkt vom Handy an monk teilen | wenn der Ordner dir zu umständlich ist |
| Probeschnitt gegen AgentShot, „Bild steht“ | wenn Zeit ist |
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
