# FFmpeg & FreeLLMAPI Schnellreferenz

## Bilder aus Video extrahieren

### Alle 5 Sek. ein Bild, 16 Bilder pro Blatt (4x4)
```bash
ffmpeg -i video.mp4 -vf "fps=1/5,scale=640:-1,tile=4x4" blatt_%02d.jpg
```
- `fps=1/5`: 1 Bild alle 5 Sekunden
- `scale=640:-1`: Breite 640, Höhe automatisch
- `tile=4x4`: 16 Bilder zu einem Blatt

## Ton von Video für Sprachtranskription

### Mono-MP3 für `/v1/audio/transcriptions`
```bash
ffmpeg -i video.mp4 -vn -ac 1 -ar 16000 ton.mp3
```
- `-vn`: Video weglassen
- `-ac 1`: Mono
- `-ar 16000`: 16 kHz Sample-Rate (pflicht für FreeLLMAPI Transkription)

## FreeLLMAPI Debug

```bash
npx freellmapi doctor                      # Status check
npx freellmapi launch --model auto:coding  # Claude Code mit Model-Kette "coding"
npx freellmapi launch --context-window max # Maximale Kontextfenster
docker compose logs -f freellmapi          # Live-Fehler anzeigen
docker compose pull && docker compose up -d # Update
```

---

Tipp: `npx freellmapi setup-hermes` richtet Hermes automatisch ein – dann liest `monk` den API-Key aus `FREELLMAPI_API_KEY`.