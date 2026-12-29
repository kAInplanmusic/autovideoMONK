# Messwerte (23. Dezember 2026)

Rechner: 2 CPU-Kerne, 2,3 GHz, keine Grafikkarte, Python 3.13, FFmpeg 6.1.

## Bildsuche mit deutschen Begriffen

102 Bilder aus 17 Videos (intel-iot-devkit/sample-videos), neun Suchanfragen wie „Obst und Gemüse“ oder „ein Mann fährt Auto“. Wert: mittlere Treffgenauigkeit (mAP, 1 = perfekt).

| Bildteil | Textteil | mAP | je Bild |
|---|---|---|---|
| int8 | int8 | 0,73 | 0,10 s |
| fp16 | int8 | 0,78 | 0,32 s |
| **fp16** | **fp16** | **0,85** | 0,32 s |

Die Stichprobe ist klein. Die Schwelle 0,07 für „unsicher“ ist ein Erfahrungswert aus denselben Bildern: Treffer lagen meist bei 0,08 bis 0,14, „Sonnenuntergang am Meer“ (nicht vorhanden) bei 0,02.

## Ganzer Ablauf

10 Clips mit neutralen Namen, zusammen 15 Minuten, 40-Sekunden-Video in 1080p: 451 s beim ersten Mal. Zwei Szenen austauschen als Vorschau: 15 s.

## Sichten: grob nach fein (24. Dezember 2026)

Zeit ohne Bildmodell, gegen das gründliche Verfahren, gleiche Dateien:

| Material | gründlich | grob nach fein | Faktor |
|---|---|---|---|
| 4K, eine ruhige Einstellung, 7 s | 9,0 s | 2,1 s | 4,4 |
| 4K, Schnitt etwa alle 7 s, 24 s | 27,7 s | 11,4 s | 2,4 |
| 4K, viel Wackeln und Schwenk, 60 s | 71,4 s | 37,6 s | 1,9 |
| Full HD, 76 s | 14,5 s | 2,3 s | 6,3 |

Alle sechs echten Schnitte im 60-s-Film gefunden, höchstens ein Bild daneben. Die 4K-Dateien sind hochgerechnet und mit Rauschen versehen, kein echtes Handymaterial.

## Bildqualität der Ausgabe (24. Dezember 2026)

Fertiges Video gegen eine verlustfreie Fassung desselben Schnitts, 15 s, 1080 × 1920. SSIM 1 und hoher PSNR sind besser.

| Ausgabe | SSIM | PSNR | Größe |
|---|---|---|---|
| früher Standard | 0,9944 | 42,8 dB | 21 MB |
| **beste Qualität (Vorgabe)** | **0,9973** | **45,1 dB** | 33 MB |
| klein | 0,9889 | 40,1 dB | 5 MB |
| früher, mit Korn | 0,9482 | 38,2 dB | 272 MB |
| **beste Qualität, mit Korn** | **0,9787** | **41,4 dB** | 403 MB |
| ausgewogen, mit Korn | 0,7673 | 33,4 dB | 39 MB |

Korn ist für die Kompression reines Rauschen. Ein Deckel spart dort viel Platz, glättet das Korn aber sichtbar.

## Motiv, Vorrat und Schrift (25. Dezember 2026)

Zwanzig fremde Clips aus dem Netz (Bogenschießen, Kegeln, Drachen, Hochsprung, Marschkapelle), von Hand angesehen. AUC 1 heißt: trennt immer richtig, 0,5 heißt: rät.

| „Drachen am Himmel“ gegen leeren Himmel | AUC |
|---|---|
| ganzer Satz | 0,60 |
| nur „Drachen“ | 0,82 |
| **Satz mit Abzug, wo „leerer Himmel“ besser passt als „Drachen“** | **1,00** |

Im fertigen Schnitt zeigen alle 7 Drachen-Szenen einen Drachen, zwei davon nur am Bildrand. Der Abzug wurde an denselben Clips gefunden, an denen er gemessen ist.

Schrift im Bild, 127 Stellen aus 50 Clips, Ausschnitt 9:16: Bei 19 Stellen fand monk Schrift. Viermal zeigt es deshalb das ganze Bild, alle vier Male zu Recht. Schilder in der Landschaft zählen mit. Kurze Wörter unter fünf Buchstaben und sehr verschnörkelte Schrift erkennt es nicht.

Texttafeln (mehr als ein Fünftel genau einfarbig, dazu eine Zeile Schrift): Beide Tafeln in den 50 Clips erkannt, kein anderer Clip fälschlich.

## Arbeitsspeicher (29. Dezember 2026)

Vier Kerne, vier künstliche Clips in 4K zu je 20 Sekunden, mit Bildmodell, 15 Sekunden Video. Höchster Stand von monk samt FFmpeg, alle 0,3 Sekunden gemessen.

| Schritt | Speicher | Dauer |
|---|---:|---:|
| Alles ansehen und Vorschau bauen | 2,6 GB | 91 s |
| Volle Größe, Full HD | 0,9 GB | 27 s |
| Volle Größe, 4K | 2,2 GB | 78 s |

Sprechvideos und Rechner mit mehr Kernen sind nicht gemessen.

## Fachwörter und Englisch (26. Dezember 2026)

729 Fotos und Filmbilder in 38 Gruppen, davon 19 zum Tätowieren, dazu 16 Begriffe, die nicht vorkommen. Gezählt wird die mittlere Genauigkeit: 1 heißt, alle passenden Bilder stehen vorn.

| Suche mit | alle | Tattoo | Einstellungsgröße | Film und Foto |
|---|---:|---:|---:|---:|
| deutsches Wort | 0,66 | 0,75 | 0,28 | 0,74 |
| englisches Wort | 0,75 | 0,83 | 0,30 | 0,86 |
| deutsches Wort und deutsche Beschreibung | 0,72 | 0,74 | 0,39 | 0,88 |
| **beide Wörter und englische Beschreibung** | **0,81** | **0,87** | **0,46** | **0,91** |

Mit den Texten aus `lexikon.txt`, gleiche Bilder, 57 Suchwörter: 0,49 vorher, 0,60 nachher, 41 besser, 9 schlechter. Beste Gewichte: deutsch 1, englisch 2, Beschreibung 0,5; bei Einstellungsgrößen alle gleich. Sie sind an denselben Bildern gefunden.

- „Ein Foto von …“ und der Höchstwert statt des Mittels schaden. Deutsche Beschreibungen helfen beim Tätowieren nicht.
- Halbnah, Nah und Halbtotale findet das Bildmodell kaum (höchstens 0,35, Raten wäre 0,14).
- Schwelle 0,07: In 40 fremden Bildern liegt auch bei Fehlendem meist eines darüber. Nur jedes fünfte Fehlende fällt auf. Höher setzen ginge auf Kosten des Vorhandenen.
- Die Tattoo-Stile sind nach Augenschein eingeteilt, ohne Fachmann. Manche Gruppen haben nur 4 bis 8 Bilder.

Sätze verstehen, `saetze.json`, 199 Sätze: 42 % vorher, 98 % nachher. Das sind die Sätze, an denen entwickelt wurde.

**Blindprobe**, `saetze_blind.json`, 133 Sätze, die beim Bauen niemand angesehen hat: 42 % vorher, **80 %** nachher. Das ist die ehrliche Zahl für neue Sätze. Danach wurden die Lücken geschlossen (131 von 133), seitdem ist es keine Blindprobe mehr. Die Sätze hat ein Sprachmodell geschrieben, keine echten Nutzer.

28. Dezember 2026: `saetze.json` 208 von 208, `saetze_blind.json` 133 von 133. Zwei Sätze der Blindprobe („travel vlog“, „Dokumentarisch und langsam“) galten bis dahin als falsch, weil sie einen Look bekamen. Er ist dort aber verlangt, die Vorgabe wurde berichtigt. An beiden Listen ist inzwischen entwickelt worden, für neue Sätze sagen sie also nichts mehr aus. Die neuen Lexikoneinträge sind nicht mit dem Bildmodell nachgemessen.

## Regisseur (29. Dezember 2026)

Zwei alte, frei verfügbare Filme, in Einstellungen zerlegt, nach Augenschein beurteilt, keine Zählung mit Fremden.

- 40 Sekunden, 18 Szenen: Die Themen bleiben zusammen (Frau, Huhn, Mann, Kuh, Schwein). Gruppen mit vielem Verschiedenen hießen manchmal falsch, etwa „Mann“ für einen Schuppen. Jetzt muss der Name bei mindestens 55 % der Bilder unter den ersten drei liegen (richtige Namen: 60 bis 100 %, falsche: 0 bis 52 %), sonst heißt die Gruppe „Verschiedenes“.
- Gewünschter Höhepunkt „Wasserfall“: liegt genau auf dem Einsatz der Musik und kommt vorher nicht vor.
- Klare Momente für den Schlag: in 3 von 36 Szenen. Alter Film zittert und zeigt wenig einzelne Bewegungen, bei Werkstatt oder Sport dürften es mehr sein. Noch nicht gemessen.
- Sprachmodell auf vier Prozessorkernen: 3 Milliarden Werte 165 s, die Antwort war kaputt und nur nachsichtig lesbar. 8 Milliarden 242 s, gültiger Ablauf. DeepSeek ist nicht mit echtem Schlüssel geprüft.

## Sprechvideo, zwei Kameras, Greenscreen (29. Dezember 2026)

Freie Aufnahmen aus dem Netz, nichts davon liegt im Repo.

- Spracherkennung, 150 s gemeinfreie Lesung mit bekanntem Text: kleines Modell 10,3 % falsche Wörter, genaues 4 bis 5 %. Arbeitsspeicher 0,9 und 2,1 GB.
- Freie Rede, 320 s: Füllwörter gefunden vorher 0 und 1, jetzt je 10.
- Zwei Sprechvideos aus je 110 s echter Rede, Ergebnis noch einmal mitgeschrieben und verglichen: anfangs fehlten „um“, „von“, „aufgrund“ und „Naja“ ganz oder halb. Jetzt fehlen nur noch gewollt entfernte Wiederholungen, dazu Hörunterschiede.
- Zwei Kameras: echte Rede, die zweite Spur mit Hall und Rauschen versehen, also keine echte zweite Kamera. 27 von 27 richtig gelegt, höchstens 0,1 ms daneben, auch bei nur 8 s. Fremder Ton wurde zweimal abgelehnt.
- Greenscreen: ein Computerbild vor Grün, sauber freigestellt. Echter Stoff mit Falten und Haaren ist noch nicht geprüft.
- 112 Fälle mit kaputten Dateien (Texte, Notizen, Ablauf, Farbtabellen, Fotos, Videos, Zwischenspeicher): kein Absturz.

## Genauigkeit (automatische Tests)

- Jedes einzelne Bild stammt aus der geplanten Quelle, gemischte Bildraten 25, 30, 29,97 und 60.
- Blitz und Piep aus derselben Aufnahme liegen nach dem Schnitt höchstens ein Bild auseinander.
- Erkannte Schläge weichen bei 90, 120 und 140 BPM höchstens 35 ms vom Klick ab.
- Ein Cutter ohne festen Geschmack löst in höchstens 6 von 300 Läufen einen Regelvorschlag aus.

Nicht getestet: echte Schnittprogramme (nur die OTIO-Bibliothek), ein echter FreeLLMAPI-Server (nur nachgestellt), Handyaufnahmen aus dem Alltag.
