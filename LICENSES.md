# Fremde Bausteine und ihre Lizenzen

Stand: 26. Dezember 2026, aus den Angaben der Pakete. Das ist keine Rechtsberatung.

monk liefert keinen fremden Programmcode mit. Die Installation holt die Pakete von PyPI und die Modelle von Hugging Face.

## Programme

| Baustein | Wofür | Lizenz |
|---|---|---|
| FFmpeg (aus deinem Linux) | Schneiden, Filtern, Kodieren | GPL in der Fassung von Ubuntu und Debian |
| vid.stab (steckt in FFmpeg) | Wackeln beruhigen | GPL |
| NumPy | Rechnen | BSD-3 |
| PySceneDetect | Szenen finden | BSD-3 |
| OpenCV | Bildmessung | Apache 2.0 |
| PyAV | Bilder lesen | BSD-3 |
| pillow-heif | HEIC-Fotos | BSD-3, die Bibliothek libheif darin LGPL |
| librosa | Takt | ISC |
| ONNX Runtime | Bildmodell rechnen | MIT |
| SentencePiece, huggingface_hub | Bildmodell laden und füttern | Apache 2.0 |
| Pillow | Bilder zeichnen | MIT-CMU |
| OpenTimelineIO und Zusätze | Austausch mit Schnittprogrammen | Apache 2.0 |
| faster-whisper, CTranslate2 (freiwillig) | Mitschreiben | MIT |
| restic (freiwillig) | Verschlüsselt sichern | BSD-2 |

## Modelle und Daten

| Baustein | Wofür | Lizenz |
|---|---|---|
| SigLIP 2 (Google) | Bildinhalt verstehen | Apache 2.0 |
| YuNet (Gesichter finden, freiwillig) | Personen beim Namen | MIT |
| SFace (Gesichter unterscheiden, freiwillig) | Personen beim Namen | Apache 2.0 |
| Whisper large-v3-turbo (OpenAI, umgerechnet von deepdml) und Whisper small (umgerechnet von Systran), freiwillig | Gesprochenes verstehen | MIT |
| Ortsliste von GeoNames, liegt bei | Ortsnamen | CC BY 4.0, Nennung in `monk/ORTE_QUELLE.txt` |

## Dienste im Netz (freiwillig)

| Dienst | Bedingung |
|---|---|
| FreeLLMAPI | es gelten die Regeln der eingestellten Anbieter |
| NVIDIA NIM | kostenloser Zugang zum Ausprobieren, nicht für den Dauerbetrieb |
| DeepSeek | kostet Geld |

Wer etwas Neues einbaut: Code und Modell haben oft verschiedene Lizenzen. Beide hier eintragen.
Musik, Schriften, LUTs, Stimmen und Gesichter in deinen Videos brauchen eigene Erlaubnis.
