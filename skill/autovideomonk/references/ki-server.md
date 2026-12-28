# KI-Server (FreeLLMAPI) mit monk

monk braucht keinen KI-Server. Ist einer da, kann es mehr. Geprüft gegen den Quellcode von github.com/tashfeenahmed/freellmapi, Stand 24. Dezember 2026.

## Einrichten

```bash
monk ki --einrichten                                  # findet den Router auf diesem Rechner, fragt nach dem Schlüssel
monk ki --einrichten --url http://RECHNER:3001/v1     # Router auf einem anderen Rechner
monk ki --test                                        # probiert jede Fähigkeit mit einer winzigen Anfrage
```

Den Schlüssel gibt der Mensch selbst ein. Nie im Chat danach fragen, nie auf die Befehlszeile schreiben. Steht `FREELLMAPI_API_KEY` schon in der Umgebung (so richtet `npx freellmapi setup-hermes` Hermes ein), nimmt monk ihn.

## NVIDIA und DeepSeek direkt

```bash
monk ki --einrichten --anbieter nvidia       # Schlüssel von build.nvidia.com
monk ki --einrichten --anbieter deepseek     # Schlüssel von platform.deepseek.com
monk ki --weg nvidia                         # Quelle vergessen, Schlüssel löschen
```

- Reihenfolge: KI-Server, NVIDIA, DeepSeek. Bei leerem Kontingent (429), falschem Schlüssel, fehlendem Guthaben oder Ausfall fragt monk die nächste Quelle.
- NVIDIA NIM: kostenlos fürs Entwicklerprogramm, laut Forum rund 40 Anfragen je Minute, zum Ausprobieren gedacht. Das Modell sucht monk aus dem aus, was dort gerade angeboten wird.
- DeepSeek: kein Gratiskontingent. Ein Auftrag kostet deutlich unter einem Cent. Sparsamer ist es, den DeepSeek-Schlüssel im Router einzutragen und dort die Reihenfolge festzulegen.
- Beide können hier Text und Bildverständnis. Ton, Stimme, Bild und Film gibt es nur über den KI-Server.
- Stand der Angaben: 26. Dezember 2026. Geprüft mit nachgebauten Gegenstellen, nicht mit echten Schlüsseln.

## Was geht, und was der Router dafür braucht

| Aufgabe | Befehl | Im Router einschalten |
|---|---|---|
| Aufträge frei verstehen, Gespräch | `monk start`, `monk mach` | irgendein Textmodell |
| Clips beschreiben, Schnitt beurteilen | `monk beschreibe`, `monk blick` | Models: eins mit Zeichen Vision |
| Sprache zu Text auf dem Server (sonst rechnet dieser Rechner) | `monk mitschreiben --server`, dann „mit Untertiteln“ | Models, Audio: Transkription (z. B. Groq, Cloudflare, Mistral) |
| Sprecherstimme | `monk sprich ORDNER "Text"` | Models, Audio: Sprachausgabe |
| Bild erzeugen | `monk erzeuge ORDNER bild "..."` | Models, Image |
| Bild verändern | `... --vorlage clip@3.5` | nur Cloudflare FLUX.2 (bis 4 Bilder, je 512 × 512) oder AI Horde |
| kurzer Film | `monk erzeuge ORDNER film "..."` | Models, Video. Dauert Minuten, nach 5 Minuten bricht der Router ab |

Festes Modell je Aufgabe: `MONK_LLM_MODEL`, `MONK_KI_HOEREN`, `MONK_KI_STIMME_MODELL`, `MONK_KI_BILD`, `MONK_KI_FILM` in `~/.config/autovideomonk/einstellungen.env`. Sonst wählt der Router (`auto`).

## Startbild und Endbild

- Der Router kennt nur **ein** Bild (Start), kein Endbild. Weitergereicht wird es nur an Pollinations. Dessen Videomodelle kosten Geld, und das Bild muss öffentlich im Netz stehen. Andere Anbieter ignorieren es still, deshalb verweigert monk `--startbild` mit `auto`.
- `monk zwischen ORDNER clipA@ende clipB@0 --sekunden 1.5` rechnet die Bilder zwischen zwei Standbildern **auf dem eigenen Rechner**, kostenlos. Gut bei ähnlichen Einstellungen. Es erfindet keine Handlung: Was nur in einem der Bilder vorkommt, wird ein- oder ausgeblendet.

## Was den Rechner verlässt

- Text, Dateinamen, Stichworte: bei jedem Auftrag, wenn ein Server eingerichtet ist.
- Standbilder: nur bei `beschreibe`, `blick`, `--zweiter-blick`, `erzeuge ... --vorlage`. Text des Gesagten: nur bei `rede --auswahl`. Ton: nur bei `mitschreiben --server`. Der Mensch muss es für das Projekt selbst erlaubt haben (`monk erlaube ORDNER`). Trotzdem vorher fragen, vor allem wenn Personen zu sehen oder zu hören sind.
- `auto` nutzt auch Anbieter ohne Schlüssel. Bei AI Horde rechnen Freiwillige und können Eingaben sehen. Für Privates im Router abschalten oder ein festes Modell wählen.

## Fehler

- „kein Modell aktiv, das Bilder versteht“, „kein Modell für Sprache zu Text“: im Router einschalten, siehe Tabelle.
- „Kontingent aufgebraucht“: später weiter. Fertige Beschreibungen und Mitschriften bleiben erhalten, ein neuer Aufruf macht nur den Rest.
