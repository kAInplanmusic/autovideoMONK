# Was monk kann und was nicht

Stand: 26. Dezember 2026. Grundlage ist die Funktionsliste aus dem Whitepaper „Highend-Videoschnitt als Open-Source-Agent nachbauen“.
Maßstab: Es muss ohne Grafikkarte auf einem normalen Rechner gehen.

**ja** = eingebaut und mit Tests geprüft. **teils** = geht, aber weniger als im Whitepaper beschrieben. **nein** = nicht eingebaut.
Die Lizenzen stehen in [LICENSES.md](LICENSES.md). „Kein“ heißt: nichts Neues mit fraglicher Lizenz nötig.

## Schnitt

| ID | Funktion | Stand | Wo | Was fehlt | Lizenzrisiko |
|---|---|---|---|---|---|
| S01 | Einfügen, Überschreiben, Ersetzen | ja | `bau.py`, `laenge.py` | | kein |
| S02 | Trimmen | ja | `laenge.py` | | kein |
| S03 | Rollen, Slip, Slide | teils | `bau.py` (`--setze`) | Rollen und Slide als eigener Befehl | kein |
| S04 | Magnetische Timeline | ja | `laenge.py` | Es gibt nur eine Bildspur | kein |
| S05 | J- und L-Schnitt | teils | `effekte.py`, `rendern.py` | nicht frei in der Länge | kein |
| S06 | Übergänge | ja | `effekte.py`, `rendern.py` | | kein |
| S07 | Tempo und Zeitkurven | teils | `effekte.py`, `zwischen.py` | freie Kurven, Zwischenbilder mit RIFE (Grafikkarte) | RIFE prüfen |
| S08 | Mehrere Bilder zugleich | teils | `zusammen.py` | nebeneinander, Bild im Bild, Mosaik. Frei verschachtelte Timelines nicht | kein |
| S09 | Mehrere Formate | ja | `formate.py` | | kein |
| S10 | Rückgängig und Versionen | ja | `fassung.py`, `tagebuch.py` | | kein |

## Finden und vorschneiden

| ID | Funktion | Stand | Wo | Was fehlt | Lizenzrisiko |
|---|---|---|---|---|---|
| V01 | Schnitterkennung | ja | `material.py` | TransNetV2 für schwierige Blenden | kein |
| V02 | Suche nach Bildinhalt | ja | `sehen.py`, `bibliothek.py` | | kein |
| V02b | Fachwörter und Gefühle, Deutsch und Englisch | ja | `lexikon.py`, `englisch.py` | Einstellungsgrößen wie Halbnah erkennt das Bildmodell kaum | kein |
| V03 | Suche nach Gesprochenem | ja | `wissen.py`, `bibliothek.py` | springt auf den Satz, nicht aufs Wort | kein |
| V04 | Textschnitt | ja | `rede.py`, `sprache.py` | | kein |
| V05 | Rohschnitt aus Skript | ja | `rede.py` (`--skript`) | | kein |
| V05b | Bilder nach Text aussuchen, Drehliste | ja | `drehbuch.py` | sucht je Satz ein Wort, versteht keine Andeutungen | kein |
| V06 | Pausen und Füllwörter | ja | `rede.py` | | kein |
| V07 | Doppelte Takes | teils | `rede.py` | nimmt den letzten vollständigen, bewertet Bild und Stimme nicht | kein |
| V08 | Kameras gleichsetzen | ja | `kameras.py` | Timecode wird nicht gelesen, Kameras ohne Ton gehen nicht | kein |
| V09 | Kamerawechsel nach Sprecher | teils | `kameras.py` (`--sprecher`) | nach dem lautesten Mikrofon, keine Stimmerkennung | pyannote-Modell CC BY 4.0 |
| V10 | Schnitt auf Musik | ja | `musik.py`, `plan.py`, `moment.py` | Songteile beim Namen | kein |
| V11 | Klappen lesen | nein | | ganz | kein |
| V12 | Höhepunkte finden | teils | `rede.py` (`--auswahl`), `regisseur.py`, `plan.py` | Text und Bild gemeinsam bewerten | kein |
| V13 | Personen und Tiere beim Namen | ja | `personen.py` | Tiere nach dem ganzen Bild, ähnliche werden verwechselt | YuNet MIT, SFace Apache 2.0 |
| V14 | Kamerabewegung | ja | `kamera.py` | Schwenk und seitliche Fahrt sehen gleich aus | kein |
| V15 | Schnitt gegenprüfen | teils | `kritik.py` | nur Messbares, kein Urteil über die Geschichte | kein |
| V16 | Ablauf nach Themen planen | ja | `regisseur.py` | versteht nicht, was die Bilder erzählen | kein |
| V17 | Aus Vorbildern lernen | teils | `vorbilder.py`, `gedaechtnis.py` | Schrift, Kamerafahrten und Bildinhalt | kein |

## Bild

| ID | Funktion | Stand | Wo | Was fehlt | Lizenzrisiko |
|---|---|---|---|---|---|
| B01 | Objektmaske und Verfolgung | nein | | braucht eine Grafikkarte | kein |
| B02 | Greenscreen | ja | `zusammen.py` | glatter, gleichmäßig beleuchteter Stoff nötig | kein |
| B03 | Freistellen ohne Greenscreen | nein | | braucht eine Grafikkarte | MatAnyone 2 ungeklärt |
| B04 | Hoch- und Querformat | ja | `material.py`, `rendern.py` | Ausschnitt läuft waagerecht mit, nicht senkrecht | kein |
| B05 | Stabilisieren | ja | `rendern.py` | Kreiseldaten (Gyroflow) | FFmpeg mit vidstab ist GPL |
| B06 | Farbkorrektur | ja | `effekte.py`, `rendern.py` | OpenColorIO, ACES | kein |
| B07 | Farbabgleich | ja | `effekte.py` (`--angleichen`), `farbe.py` (Vorbild) | Farbkarte | kein |
| B08 | Farbe nur auf Maske | nein | | hängt an B01 | kein |
| B09 | Entrauschen, Schärfen, Skalieren | teils | `farbe.py`, `rendern.py` | Hochrechnen mit KI, braucht eine Grafikkarte | Real-ESRGAN prüfen |
| B10 | Objekt entfernen | nein | | braucht eine Grafikkarte | je Modell prüfen |
| B11 | Tiefenunschärfe | nein | | braucht eine Grafikkarte | kein |
| B12 | Clip verlängern | teils | `effekte.py`, `ki.py` | Standbild und Tempo ja, erfundene Bilder nur über den KI-Server | LTX-2 eigene Lizenz |

## Ton und Ausgabe

| ID | Funktion | Stand | Wo | Was fehlt | Lizenzrisiko |
|---|---|---|---|---|---|
| T01 | Musik unter Sprache absenken | ja | `rendern.py` | | kein |
| T02 | Sprache säubern | teils | `rendern.py` | mindert Rauschen, entfernt keinen Hall | kein |
| T03 | Lautheit | ja | `rendern.py`, `pruefen.py` | | kein |
| T04 | Musik auf Länge bringen | ja | `musik.py` | braucht zwei gleich klingende Stellen, sonst wird ausgeblendet | kein |
| T05 | Spuren trennen | nein | | auf dem Prozessor sehr langsam | kein |
| T06 | Untertitel | ja | `wissen.py` | auch Wort für Wort | kein |
| T07 | Titel und Namen | ja | `titel.py`, `gestaltung.py` | frei bewegte Grafik | kein |
| T08 | An andere Programme geben | teils | `timeline.py` | FCPXML für neues Final Cut. OTIO, XML und EDL gehen, Titel als Filme, Übergänge als weiche Blende mit Marke | kein |
| T09 | Endausgabe | ja | `rendern.py` | | kein |
| T10 | Stapelverarbeitung | teils | `sichten.py`, `mcp.py`, `bau.py` | Ansehen läuft für alle Projekte von selbst, Schneiden nicht. Fertiges bleibt aber nach einem Abbruch erhalten | kein |

## Rund um den Schnitt

| Funktion | Stand | Wo |
|---|---|---|
| Hermes und andere Agenten | ja | `mcp.py`, `skill/` |
| KI ohne eigene Grafikkarte: FreeLLMAPI, NVIDIA NIM, DeepSeek | ja, geprüft mit nachgebauten Gegenstellen | `router.py` |
| Gedächtnis, Tagebuch, Sicherung | ja | `gedaechtnis.py`, `tagebuch.py` |
| Selbst aktuell bleiben | ja | `aktuell.py` |
