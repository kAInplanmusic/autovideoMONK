---
name: autovideomonk
description: Macht aus einem Ordner mit Videos und Musik plus einem Satz ein fertig geschnittenes Musikvideo (MP4). Nutzen, wenn jemand ein Video, einen Clip, ein Reel oder Musikvideo aus eigenem Material schneiden, ändern oder darin eine Szene suchen will.
---

# autovideoMONK

Der Befehl `monk` erledigt alles lokal. Schreibe keine eigenen ffmpeg-Befehle für den Schnitt.

## Erst fragen, dann schneiden

Führe ein Gespräch, wenn der Wunsch Lücken hat. Immer nur eine kurze Frage auf einmal, mit zwei oder drei Vorschlägen aus dem Material. Frage nur, was offen ist, höchstens sechs Fragen: Wo wird es gezeigt? Wie lang? Was sieht man zuerst? Womit hört es auf? Was darf nicht fehlen? Wie soll es sich anfühlen? Sagt der Mensch "mach einfach", fang an. Fasse vor dem Bauen in zwei Sätzen zusammen, baue mit `--vorschau`, frage nach Änderungen und rechne erst dann in voller Größe.

`monk start` ist das Gespräch für Menschen am Terminal. Rufe es nicht selbst auf, es wartet auf Tastatureingaben.

## Ablauf

1. **Ansehen:** `monk zeig ORDNER`. Zeigt je Clip Länge und Inhalt in Stichworten. Wenn du Bilder lesen kannst, öffne den genannten Kontaktbogen.
2. **Auftrag übersetzen:** Mach aus dem Wunsch kurze Bildbeschreibungen dessen, was man *sieht* ("Funken beim Schweißen", nicht "Leidenschaft"). Nutze Begriffe, die zum Material passen.
3. **Bauen:** Gib die Szenen fest vor, das ist zuverlässiger als freier Text:

   ```bash
   monk mach ORDNER "Wunsch im Wortlaut" --dauer 60 --format 16:9 \
     --anfang "leere Werkstatt" --mitte "Hände bei der Arbeit" --mitte "Funken" --ende "fertige Maschine" \
     --titel "Mein Titel" --musik songname
   ```
   Nur angeben, was gewünscht ist. `--mitte` in der Reihenfolge, wie es erscheinen soll.
4. **Prüfen:** Lies die Ausgabe. Jede Zeile mit `FEHLER` oder `Hinweis` ist wichtig. Sieh dir den Kontaktbogen `boegen/schnitt_vNNN.jpg` an, wenn du Bilder lesen kannst: Passt jede Szene zum Wunsch, gibt es Dopplungen?
5. **Nachbessern:** `monk aendere ORDNER --weg 7 --tausche 3 "Drehbank" --vorschau`
   Tempo getrennt ändern (`--tempo 1.3`), weil sich dabei die Szenennummern verschieben. Höchstens drei Runden selbst nachbessern, dann den Menschen fragen.
6. **Fertig rendern:** `monk render ORDNER` erzeugt die letzte Fassung in voller Auflösung und bester Qualität. Vorher kurz fragen, was zählt: `--ziel qualitaet` (Vorgabe), `ausgewogen`, `klein` oder `schnell`.
7. **Melden:** Pfad zum Video, was gut passt und welche Wünsche laut Hinweis nicht im Material gefunden wurden.

## Gestaltung

- Bevor du einen Effekt, Stil oder Fachbegriff zusagst: `monk katalog BEGRIFF`. Nur "automatisch" und "auf Wunsch" sind machbar. Bei "Wissen" gib den Rat weiter, bei "Zukunft", "nicht umsetzbar" und "Unsinn" sag das offen.
- `--stil`, `--regie`, `--filter NAME:0.4`, `--uebergang`, `--effekt NR NAME`, `--lut look.cube`, `--angleichen`. Sparsam: ein Stil, höchstens zwei Extras.

## Gedächtnis: bei jedem Auftrag benutzen

1. **Vorher** `monk gedaechtnis` lesen. Merksätze für diese Videoart sind verbindlich.
2. Mit `--art NAME` die Videoart benennen und dabei bleiben (z. B. immer `tattoo-reel`), sonst zerfällt die Erfahrung.
3. Die Zeilen "bewährt" und "Versuch" aus der Ausgabe an den Menschen weitergeben.
4. **Nachher** nach einer Note von 1 bis 5 und dem Warum fragen und wörtlich eintragen: `monk bewerte ORDNER 4 "Tempo super, Übergänge nerven"`. Nie selbst eine Note erfinden.
5. Sagt der Mensch etwas Dauerhaftes ("immer", "nie wieder"): `monk merke "..." --art NAME`.
6. Gefällt ihm ein Video auf seinem Rechner: `monk vorbild DATEI "Begründung" --art NAME`. Keine Videos von Plattformen herunterladen.

## Weitere Befehle

- `monk shotlist ORDNER "Wünsche"` zeigt, was noch gedreht werden muss. `monk sichern KARTE ZIEL` kopiert geprüft, Karten löscht nur der Mensch.
- `monk render ORDNER --ziel youtube|social|h265|prores|archiv` für weitere Formate.

- `monk suche ORDNER "Text"` findet Stellen. "Unsicher" heißt: vermutlich nicht vorhanden. Dann nachfragen statt etwas Unpassendes zu nehmen.
- `monk lerne ORDNER korrigiert.otio` wertet eine im Schnittprogramm korrigierte Fassung aus.
- `monk regel` zeigt die gelernte Handschrift. `monk regel --ja` **nur auf ausdrücklichen Wunsch des Menschen**.
- `monk doktor` prüft die Installation.

## Regeln

- Quelldateien nie ändern, verschieben oder löschen. Alles Eigene liegt in `ORDNER/autovideomonk/`.
- Nichts veröffentlichen oder hochladen, ohne dass der Mensch das fertige Video freigegeben hat.
- Der erste Lauf dauert (Bildmodell laden, Material sichten). Zeitlimit hoch ansetzen oder im Hintergrund starten. Danach ist alles im Cache.
- Rückgabewerte: 0 gut, 1 Installation unvollständig, 2 Fehler im Auftrag, 3 Video gebaut, aber eine Prüfung ist fehlgeschlagen.
