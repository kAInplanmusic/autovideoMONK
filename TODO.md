# To-do aus der Prüfung vom 24. Dezember 2026

Geprüft: Idee, alte Reste, Umsetzung, Aufbau, Fehler, Lücken und Ausbau. Stand des Programms: `c7e572e`. Alle 936 Tests liefen dabei durch (Python 3.13, FFmpeg 6.1). Die Fehler unten deckte also noch kein Test ab.

**Stand jetzt:** A1 bis A3, A5 bis A10, D1, D3 und D4 sind erledigt, jeweils mit Tests. Im gemeinsamen Lauf waren 1435 Tests grün und 2 rot (Python 3.13, FFmpeg 6.1). Beide scheiterten an Einstellungen, die ältere Tests zurückließen, nicht am Programm. Das ist behoben, danach liefen alle 1437 durch. Neu dazugekommen sind A17 und A18, B13 und B14.

**Kurz gesagt:** Die Idee trägt und der Kern läuft. Am dringendsten ist Etappe A: Dort geht Arbeit verloren, oder monk tut still etwas anderes, als gesagt wurde. Danach lohnt das Aufteilen der vier großen Dateien, sonst wird jede Änderung am Sprachverstehen riskanter.

**So liest du die Liste**

- *Nachgestellt*: Ich habe es ausgeführt und gesehen. *Gelesen*: steht so im Code, nicht ausgeführt.
- Aufwand: klein (unter einer Stunde), mittel (ein halber Tag), groß (mehrere Tage). Das ist geschätzt.
- Jeder Fehler bekommt zuerst einen Test, der ihn zeigt (Regel aus `WEGPLAN.md`).
- Was schon im `WEGPLAN.md` offen war, steht ganz unten nur als Verweis.

## A. Zuerst: Arbeit geht verloren oder es passiert still das Falsche

- [x] **A1. Nach einem Fehlschlag hängt das Projekt fest.** *Nachgestellt.* `monk aendere P --lut fehlt.cube` meldet richtig, dass die Datei fehlt, hat die Fassung aber schon gespeichert. Danach scheitert auch „Szene 1 raus“ mit derselben Meldung, weil jede Änderung auf der letzten Fassung aufbaut. Ebenso legt `MONK_AUSGABE=quatsch monk render P` bei jedem Versuch eine leere Fassung an. Stelle: `monk/cli.py:181`. Vorschlag: Ziel, LUT und Musik vor dem Speichern prüfen. Scheitert das Rendern trotzdem, die neue Fassung wieder wegnehmen oder als „nicht fertig“ kennzeichnen und beim Weiterarbeiten überspringen. Aufwand klein bis mittel. **Erledigt:** Eine Fassung wird erst gespeichert, wenn ihr Video fertig ist.
- [x] **A2. Ein falscher KI-Schlüssel lässt sich nicht ersetzen.** *Nachgestellt.* monk sagt „Neu eintragen: monk ki --einrichten“. Dieser Befehl nimmt aber immer den alten Schlüssel und scheitert wieder. Stelle: `monk/ki.py:50`. Vorschlag: Beim Einrichten den alten Schlüssel nur als Vorschlag anbieten und nach einer Ablehnung neu fragen. Aufwand klein. **Erledigt:** Nach einer Ablehnung fragt monk neu, bis zu dreimal.
- [x] **A3. Der alte Schlüssel geht an eine fremde Adresse.** *Nachgestellt.* `monk ki --einrichten --url http://anderer-server` schickt den gespeicherten Schlüssel ungefragt dorthin. Stelle: `monk/ki.py:50`. Vorschlag: Bei neuer Adresse immer neu fragen. Aufwand klein, zusammen mit A2. **Erledigt:** Ein gespeicherter Schlüssel geht nur noch an seinen eigenen Server.
- [ ] **A4. Zwei verschiedene Videos werden verwechselt.** *Nachgestellt.* Gleicher Name, gleiche Größe und gleiche Zeit in zwei Unterordnern: Beim zweiten Lauf hielt monk den roten Clip für den blauen. Selten, aber möglich bei mehreren Karten mit `C0001`. Betrifft auch Beschreibungen, Mitschriften und Fotos. Stellen: `monk/material.py:47`, `monk/bibliothek.py:698`. Vorschlag: Ein kleines Stück vom Anfang und Ende der Datei mitrechnen, wie es die Handyseite beim Hochladen schon tut. Aufwand mittel, weil alte Zwischenspeicher gültig bleiben sollen.
- [x] **A5. Alter Übergang nach getauschtem Clip.** *Nachgestellt.* Wird ein Clip durch einen gleich großen ersetzt, bemerkt das zwar seine eigene Szene, nicht aber der Übergang danach. Stelle: `monk/rendern.py:103`, dort fehlt die Änderungszeit. Aufwand klein. **Erledigt:** Die Änderungszeit zählt jetzt mit.

### Sätze, die monk still falsch versteht

Alle *nachgestellt*. Das verletzt die eigene Regel „Nicht still raten“. Am besten zuerst als Tests in `tests/begriffe.txt` oder `tests/test_verstehen.py`.

- [x] **A6. „jede zweite Szene raus“** entfernt nur Szene 2, „jede dritte Szene austauschen“ tauscht nur Szene 3. **Erledigt:** Gilt jetzt bis zum Ende des Videos, auch mit „außer 4“.
- [x] **A7. „das Auto in Szene 4 weg“** und „den Mann in Szene 2 raus“ werfen die ganze Szene raus. monk sollte sagen, dass es nichts aus einem Bild entfernen kann, und Austauschen anbieten. **Erledigt:** monk sagt, dass es aus einem Bild nichts entfernen kann, und bietet zwei Wege an.
- [x] **A8. „am Ende ausblenden“, „am Ende schwarz“, „am Ende abrupt“, „am Ende Musik ausblenden“** suchen ein Bildmotiv mit diesem Namen. Dabei blendet monk am Schluss ohnehin aus. **Erledigt:** Ausblenden erkennt monk als etwas, das es immer tut. Ein hartes Ende lehnt es ehrlich ab.
- [x] **A9. „Untertitel kleiner“, „Untertitel gelb“** schalten Untertitel samt Originalton ein. „Text am Anfang kleiner“ sucht ein Bild namens „kleiner“. **Erledigt:** monk sagt, dass sich die Schrift nicht einstellen lässt, und schaltet nichts um.
- [x] **A10. „4:5 für Instagram“** wird ohne Hinweis zu 9:16, „im Format 4:5“ und „21:9“ verschwinden ganz. Mindestens melden, besser gleich können (siehe D4). **Erledigt:** 4:5, 21:9 und 4:3 gehen. Andere Formate lehnt monk ab und nimmt das nächstliegende.
- [ ] **A11. „2 Minuten 30 im Kino-Look“** ergibt 2:00 statt 2:30. „2 Minuten 30, hochkant“ stimmt dagegen.
- [ ] **A12. „mit Titel Sommer 2026 und Abspann Danke“** ergibt den Titel „Sommer 2026 und“.
- [ ] **A13. „Musik von Queen, 1 Minute“** sucht am Satzanfang ein Bild von „Queen“. Mit „mit“ davor klappt es.
- [ ] **A14. „am Anfang bitte nicht so dunkel“** macht das ganze Video heller, nicht nur den Anfang.
- [ ] **A15. „letzte Weihnachten“** bei der Suche meint jedes Jahr, und „letzte“ wird als Bildinhalt gesucht. „31. Februar“ sucht im ganzen Februar.
- [ ] **A16. Lob wird als Tadel gelernt.** „Tempo perfekt zu dem Lied“ zählt als schlechte Note fürs Tempo, weil „zu “ als Kritik gilt. Stelle: `monk/gedaechtnis.py:32`. Vorschlag: „zu“ nur vor einem Eigenschaftswort wie „schnell“ oder „lang“ werten.
- [ ] **A17. „quadratisch und hochkant“** wird ohne Hinweis zu hochkant. *Nachgestellt.* Bei zwei verschiedenen Formaten sollte monk nachfragen.
- [ ] **A18. „Titel Neubau größer“** macht „Neubau größer“ zum Titel. „Szene 2 raus“ im allerersten Auftrag sucht ein Bild namens „raus“, „am Ende der Text Danke“ ein Bild namens „Text“. *Nachgestellt.*

## B. Kleinere Fehler

- [ ] **B1.** Bei falschem Schlüssel fragt das Gespräch dreimal nach statt einmal. *Nachgestellt.* `monk/gespraech.py:1228` vergleicht `code` (ein Wort) statt `status` (die Zahl).
- [ ] **B2.** Während monk rechnet, sind auch reine Lesebefehle wie `monk suche` und `monk zeig` gesperrt. *Nachgestellt.* Stelle: `monk/projekt.py:31`. Lesen sollte immer gehen.
- [ ] **B3.** Unerwartete Fehler erscheinen als langer englischer Programmtext. *Gelesen.* `monk/cli.py:1159` fängt nur bekannte Fehler ab. Ein kurzer Satz und eine Protokolldatei wären besser, `MONK_DEBUG=1` zeigt dann alles.
- [ ] **B4.** Eine Untertitelzeit kann „0:00:60.00“ heißen statt „0:01:00.00“. *Nachgestellt* an der Rechenformel, `monk/wissen.py:156`.
- [ ] **B5.** Die Handyseite wählt die Tonspur einfacher aus als der Schnitt und kann bei iPhone-Raumklang die falsche nehmen. *Gelesen.* `monk/app.py:199` gegen `monk/ff.py:102`.
- [ ] **B6.** Beim Speichern von Gedächtnis und Einstellungen fehlt die Absicherung gegen Stromausfall, die Schnittpläne schon haben. *Gelesen.* `monk/gedaechtnis.py:69`, `monk/router.py:257`, `monk/app.py:670`.
- [ ] **B7.** `monk suche P ""` liefert irgendeinen Treffer statt zu fragen, was gesucht wird. *Nachgestellt.*
- [ ] **B8.** Aufrufe von FFmpeg haben kein Zeitlimit. Eine hängende Datei oder ein Netzlaufwerk hält monk für immer an. *Gelesen*, rund 20 Stellen.
- [ ] **B9.** Hinter `tailscale serve` kommen alle Anmeldungen von derselben Adresse. Vertippt sich ein Gerät zu oft, sind alle ausgesperrt. *Gelesen*, `monk/app.py`.
- [ ] **B10.** Beim Laden des Bildmodells erscheinen englische Warnungen des Anbieters. *Nachgestellt.*
- [ ] **B11.** `monk blick` verweist für `MONK_LLM_URL` auf die README, dort steht der Name nicht. *Nachgestellt*, `monk/urteil.py:22`. Besser auf `monk ki --einrichten` verweisen.
- [ ] **B12. Viele Clips machen jeden Befehl langsam.** *Nachgestellt* mit 500 kurzen Clips, alles schon gesichtet: Eine Suche dauert 30 Sekunden, davon 27 nur dafür, jede Datei erneut mit `ffprobe` zu vermessen. Stelle: `monk/ff.py:140`. Die Eckdaten gehören zum Zwischenspeicher (steht auch im Wegplan, ist hier aber der größte Hebel). Sonst lief es mit 500 Clips gut: höchstens 385 MB Arbeitsspeicher. Der Rechner war beim Messen durch Tests ausgelastet, allein wird es schneller sein. Aufwand klein.
- [ ] **B13. Ein Dateiname im Wunsch trifft die falsche Datei.** Ohne Bildmodell nahm „am Anfang quer1“ ohne Hinweis `quer2.mp4`. Beim Umbau der Formate aufgefallen, noch nicht untersucht.
- [ ] **B14. Ein Test scheitert manchmal.** `test_app.py::test_handlung_verdraengt_offene_frage` meldete in einem Lauf „h264 kann dieses FFmpeg nicht lesen“, in vier weiteren lief er durch. Eine mögliche Ursache ist abgesichert (eine leere Antwort von FFmpeg wird nicht mehr gemerkt), bewiesen ist sie nicht.

## C. Aufbau und alte Reste

- [ ] **C1. Vier Dateien sind zu groß.** `gespraech.py` (1351 Zeilen), `app.py` (1244), `cli.py` (1176), `verstehen.py` (1045). Am schwersten wiegen drei Funktionen: `verstehen._klausel` mit rund 290 Zeilen und 95 Verzweigungen, `cli.aendere` mit 68 und `auftrag.regeln` mit 44. Vorschlag für `_klausel`: eine Liste kleiner Regeln, jede mit Namen, Muster und eigenem Test. Dann sieht man, welche Regel gegriffen hat. Aufwand groß, aber der größte Gewinn für alle Punkte A6 bis A15.
- [ ] **C2. Fachlogik aus `cli.py` herausholen.** Das Gespräch holt sich interne Teile aus `cli` (`gespraech.py:857`), und die Handyseite tauscht dort eine Funktion im laufenden Betrieb aus (`app.py:640`). Besser: ein Modul mit „neu bauen“, „ändern“ und „fertig rechnen“, das alle drei Oberflächen benutzen. Aufwand mittel.
- [ ] **C3. Schnittplan und Auftrag festschreiben.** Beides sind lose Wörterbücher, die Felder stehen nirgends beschrieben. Vorschlag: `dataclass` oder `TypedDict` und eine kurze Beschreibung. Aufwand mittel.
- [ ] **C4. Doppeltes zusammenlegen:** Pfad der Einstellungen (mindestens 4 Stellen), Einstellungen schreiben (2), Tonspur wählen (2), HDR umrechnen (2), Fehlertexte bei voller Platte (3), Fingerabdruck einer Datei (2), Frage „Hat diese Szene Originalton?“ (7).
- [ ] **C5. Zwei Lernsysteme nebeneinander.** `regel.py` lernt aus korrigierten Timelines, `gedaechtnis.py` aus Noten. Beide verändern das Tempo. Zusammenführen oder klar festlegen, wer gewinnt.
- [ ] **C6. Unbenutztes entfernen:** `auftrag._sekunden`, `gestaltung.form_von`, `gestaltung.ACHTUNG`, der doppelte Import in `material.py:18`.
- [ ] **C7. Übergangshilfen für alte Zwischenspeicher** (`material._schluessel_alt`, alter Name in `musik.py:37`) mit Ablaufdatum versehen, dann löschen.
- [ ] **C8. `labor/regula.py` entscheiden.** Es ist der erste Versuch für Sprechpausen und hat keinen Test. Entweder als Grundlage für „Sprache lokal erkennen“ einbauen oder entfernen.
- [ ] **C9. Alte Zweige löschen.** Zehn Zweige auf GitHub sind vollständig in `main` enthalten: neun mal `autovideomonk-...` und `gespraech`. Bitte selbst bestätigen, ich habe nichts gelöscht.
- [ ] **C10. Sehr lange Zeilen umbrechen.** Über 150 Zeilen sind länger als 200 Zeichen, die längste hat 767. Das macht Vergleiche zwischen Fassungen unlesbar.

## D. Was fehlt und was man ausbauen kann

- [x] **D1. Aufräumen.** Der Zwischenspeicher wächst ohne Grenze. In meinem kleinen Versuch lagen für Videos von 10 bis 20 Sekunden schon über 400 MB. Vorschlag: `monk aufraeumen ORDNER` und eine Obergrenze. Fassungen und fertige Videos sollten sich auch löschen lassen. Aufwand mittel. **Erledigt:** `monk aufraeumen ORDNER`, alte Fassungen mit `--behalte 3` oder `--fassung 2 4`. Eine feste Obergrenze gibt es bewusst nicht, auf der Handyseite fehlt das Löschen noch (D2).
- [ ] **D2. Handyseite: löschen, umbenennen, abbrechen.** Projekte, Dateien und Fassungen lassen sich dort nicht entfernen, laufende Uploads nicht anhalten. Hochgeladene Fotos werden nur gezählt, nicht gezeigt. Aufwand mittel.
- [x] **D3. Handyseite: Format und Ziel wählen.** Beim Rendern gibt es nur Qualität und 4K. Der Knopf heißt „Videos und Musik hochladen“, obwohl Fotos auch gehen. **Erledigt:** Das Format ist unter „Rendern“ wählbar, der Knopf nennt jetzt auch Fotos.
- [x] **D4. Weitere Formate:** 4:5 für den Instagram-Feed, 21:9, feste Bildrate wie 60 Bilder je Sekunde. **Erledigt:** 4:5, 21:9, 4:3 und 24, 25, 30, 50 oder 60 Bilder je Sekunde, im Satz und als `--format` und `--fps`.
- [ ] **D5. Logo und eigene Schrift** einblenden, Größe und Platz der Titel ändern.
- [ ] **D6. Lautstärke und Farbe nur für eine Stelle** ändern („am Ende leiser“, „am Anfang heller“).
- [ ] **D7. `monk doktor` erweitern:** freier Platz, Grafikchip, KI-Server wirklich erreichbar, Version von FFmpeg.
- [ ] **D8. Speicherbedarf bei langer Musik.** Der Ton wird ganz in den Arbeitsspeicher geladen. *Gelesen*, `monk/rendern.py:151`.
- [ ] **D9. Mac und Windows.** Sperren, Prozesse und Installation setzen Linux voraus. Entweder so lassen und deutlich sagen oder Docker anbieten.

## E. Tests, Doku, Drumherum

- [ ] **E1. Das Bildmodell wird nie automatisch geprüft.** Alle Tests schalten es ab. Von Hand geht es: Auto, Baum und Pizza wurden gefunden, der fehlende Hund als „unsicher“ gemeldet. Vorschlag: einmal pro Woche ein Lauf mit Modell und einer Handvoll Bilder. Aufwand klein.
- [ ] **E2. Eine Testreihe für Alltagssätze.** Aus A6 bis A16 eine Tabelle „Satz, erwartetes Ergebnis“ machen und laufend ergänzen. Aufwand klein.
- [ ] **E3. Automatische Codeprüfung** (`ruff`) in die GitHub-Prüfung aufnehmen. Dort fehlen auch Läufe mit Python 3.13 und für Zweige, die mit `claude/` beginnen.
- [ ] **E4. Gemeinsame Testhilfen** in eine `conftest.py`. Heute holen sich elf Testdateien ihre Bausteine aus `test_monk.py`.
- [ ] **E5. Tests schneller machen.** Mit drei Läufen gleichzeitig (`pytest-xdist`, `pytest -n 3`) brauchten alle Tests 24 Minuten statt der genannten Stunde, obwohl nebenher noch anderes rechnete. Allein `test_ausgabe_nach_wunsch` dauert fast fünf Minuten und ließe sich aufteilen.
- [ ] **E6. Feste Versionen der Zusatzpakete.** Es gibt nur Mindestversionen. Ein neues Paket kann eine frische Installation brechen, ohne dass sich hier etwas ändert.
- [ ] **E7. Lizenz festlegen.** Es gibt keine. Solange das Repo privat ist, eilt es nicht, vor einer Veröffentlichung ist es Pflicht. Die README setzt mit `git clone` schon jetzt voraus, dass jemand Zugriff hat.
- [ ] **E8. Versionsnummer und Änderungsliste.** Es steht seit Beginn 0.1.0 da.
- [ ] **E9. Doku nachziehen.** In `AGENTS.md` fehlen neun Dateien (`gestaltung`, `handwerk`, `katalog`, `laenge`, `projekt`, `regel`, `timeline`, `titel`, `urteil`). Nicht beschrieben sind `--ohne-nummern`, `--ohne-erfahrung`, `--ohne-bildmodell`, `--plan` und die meisten `MONK_...`-Einstellungen.

## Schon im Wegplan offen

Nicht doppelt aufgeführt, gilt weiter: siehe `WEGPLAN.md`. Nach dieser Prüfung würde ich dort vorziehen:

1. „Kein Obst mehr“ nach der Vorschau. Heute sagt monk nur, dass es das nicht versteht. „Ohne Stuttgart“ und „keine Gesichter mehr“ gleich mit.
2. Unverstandene Sätze sammeln, denn das füttert E2 von selbst.
3. Export mit Zeitlupe, Originalton, Übergängen und Titeln. Heute kommen nur Bildspur und Musik im Schnittprogramm an.

## Was gut ist und so bleiben soll

- Originale werden nie angefasst, jede Kopie wird geprüft.
- Beschädigte Videos, leere Ordner und kaputte Pläne führten in meinen Versuchen zu klaren, deutschen Meldungen.
- Die Handyseite ist gut abgesichert und lief im Versuch ohne Fehlermeldungen.
- Bild und Ton hängen nur an Bildnummern. In meinen Versuchen gab es keinen Versatz.
- Der `WEGPLAN.md` ist ehrlich und aktuell.

## Vorschlag für die Reihenfolge

1. A16 und B1: wenig Arbeit, und falsch Gelerntes wirkt lange nach.
2. A11 bis A15, A17, A18: weitere Sätze, die monk falsch versteht.
3. B12, B2, A4: schneller bei vielen Clips, Lesen trotz laufender Arbeit, keine verwechselten Dateien.
4. C1 und C2, bevor weitere Wünsche ins Sprachverstehen kommen. `verstehen.py` ist durch A6 bis A9 noch einmal gewachsen.
5. Danach D2 und der Wegplan ab „Kein Obst mehr“.
