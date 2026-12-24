# Für Agenten

**Du sollst ein Video machen?** Lies `skill/autovideomonk/SKILL.md` und arbeite mit dem Befehl `monk`. `bash install.sh` installiert ihn und verlinkt den Skill für Hermes, Claude Code und alle Agenten, die `~/.agents/skills` lesen.

**Du sollst am Programm arbeiten?**

- Python-Paket `monk`, ohne Grafikkarte lauffähig, muss mit FFmpeg 4.4 und 6.1 gehen. Python ab 3.10.
- Tests: `pip install -e ".[test]" && pytest`. Dauert auf zwei Kernen etwa eine Stunde, gezielt also `pytest tests/test_verstehen.py`. GitHub prüft alles auf zwei Ubuntu-Ständen. Auf `main` kommt nur, was dort grün ist.
- Reihenfolge und offene Punkte: `WEGPLAN.md`.

| Datei | Zuständig für |
|---|---|
| `cli.py`, `gespraech.py`, `app.py` + `app.html` | Befehle, Gespräch, Oberfläche im Browser |
| `auftrag.py`, `verstehen.py`, `fassung.py` | Sprache verstehen, Änderungen, Zusammenfassung |
| `material.py`, `sehen.py`, `bibliothek.py`, `wissen.py` | Sichten, Bildinhalt, Zeit, Ort, Farbe, Beschreibungen |
| `musik.py`, `plan.py`, `effekte.py`, `formate.py` | Takt, Szenenwahl, Looks, Bildformat und Bildrate |
| `rendern.py`, `ff.py`, `pruefen.py` | Rendern, FFmpeg, Endprüfung |
| `router.py`, `ki.py`, `zwischen.py` | KI-Server, Erzeugen, Zwischenbilder |
| `gedaechtnis.py` | Noten und Merksätze |
| `aufraeumen.py` | Zwischenspeicher und alte Fassungen löschen |

**Regeln**

- Originale nie ändern. Eigenes nur in `ORDNER/autovideomonk/`, Erzeugtes heißt `KI_...`.
- Ohne KI-Server muss alles Wesentliche weiter gehen. Bilder und Ton verlassen den Rechner nur auf ausdrücklichen Wunsch, Koordinaten nie.
- Nicht still raten: Was monk nicht versteht oder nicht findet, sagt es.
- Jeder Fehler bekommt zuerst einen Test. Texte für Menschen: kurzes, einfaches Deutsch ohne Fachwörter.
