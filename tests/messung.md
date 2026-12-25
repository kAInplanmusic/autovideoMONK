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

## Genauigkeit (automatische Tests)

- Jedes einzelne Bild stammt aus der geplanten Quelle, gemischte Bildraten 25, 30, 29,97 und 60.
- Blitz und Piep aus derselben Aufnahme liegen nach dem Schnitt höchstens ein Bild auseinander.
- Erkannte Schläge weichen bei 90, 120 und 140 BPM höchstens 35 ms vom Klick ab.
- Ein Cutter ohne festen Geschmack löst in höchstens 6 von 300 Läufen einen Regelvorschlag aus.

Nicht getestet: echte Schnittprogramme (nur die OTIO-Bibliothek), ein echter FreeLLMAPI-Server (nur nachgestellt), Handyaufnahmen aus dem Alltag.
