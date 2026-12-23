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

## Genauigkeit (automatische Tests)

- Jedes einzelne Bild stammt aus der geplanten Quelle, gemischte Bildraten 25, 30, 29,97 und 60.
- Blitz und Piep aus derselben Aufnahme liegen nach dem Schnitt höchstens ein Bild auseinander.
- Erkannte Schläge weichen bei 90, 120 und 140 BPM höchstens 35 ms vom Klick ab.
- Ein Cutter ohne festen Geschmack löst in höchstens 6 von 300 Läufen einen Regelvorschlag aus.

Nicht getestet: echte Schnittprogramme (nur die OTIO-Bibliothek), ein echter FreeLLMAPI-Server (nur nachgestellt), Handyaufnahmen aus dem Alltag.
