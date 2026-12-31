# Für Agenten

**Du sollst ein Video machen?** Lies `skill/autovideomonk/SKILL.md` und arbeite mit dem Befehl `monk`. `bash install.sh` installiert ihn und verlinkt den Skill für Hermes, Claude Code und alle Agenten, die `~/.agents/skills` lesen.

**Du sollst am Programm arbeiten?**

- Python-Paket `monk`, ohne Grafikkarte lauffähig, muss mit FFmpeg 4.4 und 6.1 gehen. Python ab 3.10.
- Tests: `pip install -e ".[test]"`, dann zwischendurch `pytest -n 3 --schnell`: gut 2000 Tests in etwa einer Minute, alles, was FFmpeg braucht, wird übersprungen. Alles zusammen (`pytest -n 3`) dauert etwa eine halbe Stunde, gezielt also `pytest tests/test_verstehen.py`. Die Handyseite im echten Browser: `pip install -e ".[browser]" && playwright install chromium && pytest tests/test_browser.py`. Wie viele Sätze monk versteht: `python tests/saetze_messen.py v`. Neue Sätze kommen in `tests/saetze.json`. Dieselbe Zählung für die frühere Blindprobe: `python tests/saetze_messen.py tests/saetze_blind.json`. Neue Fachwörter: `monk/lexikon.txt`, eine Zeile je Bild, Mehrdeutiges in Klammern, dann `pytest tests/test_lexikon.py`. Bausteine für Tests stehen in `tests/hilfen.py` und `tests/conftest.py`. `ruff check .` muss sauber sein. Auf `main` kommt nur, was mit `./testen.sh` auf beiden Ubuntu-Ständen grün ist.
- `./testen.sh` prüft alles auf dem eigenen Rechner, in Docker mit Ubuntu 22.04 und 24.04. Nur ein Stand oder nur bestimmte Tests: `./testen.sh 22.04 test_monk.py`. GitHub prüft nicht von selbst, nur von Hand unter „Actions“, denn ein Lauf kostet rund 110 Minuten Guthaben.
- Nach einem grünen Lauf auf `main` bekommt der Stand eine Marke (`geprueft-...`), `testen.sh` nennt den Befehl. `monk aktualisieren` holt nur Stände mit Marke.
- Neue oder andere Pakete: `pyproject.toml` ändern, dann `./pakete.sh`. Es schreibt `pakete.txt` und `pakete-sprache.txt`, daraus installiert `install.sh`.
- `MONK_DEBUG=1` zeigt bei Fehlern alles und bei Sätzen, welche Regel gegriffen hat.
- Die `README.md` bleibt kurz: was, womit, erstes Video, wichtigste Befehle. Einzelheiten kommen ins `HANDBUCH.md`. `tests/test_readme.py` prüft Länge, Befehle und Verweise.
- Eine Sache, ein Wort: Fassung, Vorschau, Variante, Look.
- Neues kommt in `CHANGELOG.md`, die Versionsnummer steht nur in `monk/__init__.py`.
- Was als Nächstes dran ist: `TODO.md`, von oben nach unten, die einzige Liste mit offenen Punkten. Was fertig ist und die Regeln: `WEGPLAN.md`. Alte Prüfberichte: `archiv/`. Was es an Schnittfunktionen gibt und was fehlt: `STATUS.md`. Wie die Funktionen arbeiten und was als Nächstes lohnt: `WHITEPAPER.md`. Neue Bausteine mit Lizenz: `LICENSES.md`.

| Datei | Zuständig für |
|---|---|
| `cli.py`, `gespraech.py`, `app.py` + `app.html` | Befehle, Gespräch, Oberfläche im Browser |
| `bau.py` | Bauen, ändern, fertig rechnen. Alle drei Oberflächen rufen genau das auf |
| `ablage.py` | Projekte und Dateien der Oberfläche: finden, benennen, löschen |
| `auftrag.py`, `verstehen.py`, `klauseln.py` | Sprache verstehen. In `klauseln.py` steht je Änderungswunsch eine kleine Regel |
| `englisch.py` | Englisch, Gemischtes und lockeres Deutsch in die Form bringen, die die deutschen Regeln kennen. Läuft vor `regeln()` und `aenderung()` |
| `lexikon.py`, `lexikon.txt`, `woerter.txt` | Fachwörter, Gefühle und eigene Namen in Suchtexte fürs Bildmodell übersetzen; weitere Wörter für Looks und Übergänge |
| `fassung.py`, `laenge.py` | Was sich von Fassung zu Fassung ändert, einzelne Szenen verschieben, kürzen, ersetzen |
| `material.py`, `sehen.py`, `bibliothek.py`, `wissen.py` | Sichten, Bildinhalt, Zeit, Ort, Farbe, Beschreibungen |
| `begleit.py` | Begleitdateien von DJI und Sony, Zeitzone am Aufnahmeort, schon verlangsamte Clips |
| `schema.py` | Alle Felder von Auftrag und Schnittplan mit Erklärung. Neue Felder gehören hier hinein |
| `projekt.py`, `eckdaten.py` | Ordner, Sperre, sicheres Schreiben, Fingerabdruck der Dateien |
| `regisseur.py` | Themen, nah und weit, Ablauf, Höhepunkt. Eingebaut, mit Sprachmodell oder über `monk ablauf`. Macht nur Vorschläge für `plan.py` |
| `wirkung.py` | „Mehr Wow, mehr Effekte, mehr individuelle Schnitte“: verstehen und auf passende Szenen legen, wieder wegnehmen |
| `moment.py` | Klare Bewegungen auf den Schlag legen |
| `vorbilder.py` | Ordner mit Lieblingsvideos: Notizen, Stilrichtungen, Vergleich |
| `musik.py`, `plan.py`, `effekte.py`, `formate.py` | Takt, Szenenwahl, Looks, Bildformat und Bildrate |
| `looks.py` | Alle Looks an einem Bild zeigen, welche es gibt und wie man sie sagt |
| `varianten.py` | Mehrere Vorschauen zum selben Auftrag, nachmessen, wählen lassen, die Wahl ans Gedächtnis geben |
| `wortlaut.py` | Untertitel berichtigen: verstehen, was falsch ist, und es so merken, dass es auch nach einem neuen Schnitt stimmt |
| `warum.py` | „Warum Szene 5?“: Fragen erkennen, Gründe aus dem Schnittplan in Worte fassen |
| `gestaltung.py`, `titel.py` | Feste Werte für alles Sichtbare, Titel und Abspann |
| `rendern.py`, `ff.py`, `pruefen.py` | Rendern, FFmpeg, Endprüfung |
| `timeline.py`, `handwerk.py`, `katalog.py` | Austausch mit Schnittprogrammen, sichern und archivieren, Nachschlagewerk |
| `router.py` (alle KI-Quellen), `ki.py`, `urteil.py`, `zwischen.py` | KI-Server, Erzeugen, zweiter Blick, Zwischenbilder |
| `beiwerk.py`, `zusammen.py` | Namen, zweite Bilder, Greenscreen, Vorbild, Geräusche: verstehen und eintragen. `zusammen.py` rechnet Szenen aus mehreren Quellen vorab |
| `farbe.py`, `klang.py` | Farben nach einem Vorbild, Rauschen messen und mindern, Farbtabellen, Geräusche auf den Schnitten |
| `kapitel.py` | Kapitel: verstehen, Zeit aufteilen, ändern, Marken für Datei und YouTube. Die Nummer des Kapitels steht an jeder Szene |
| `kamera.py`, `kritik.py` | Schwenk, Zoom und feste Kamera erkennen, den fertigen Schnitt gegenprüfen |
| `personen.py` | Personen und Tiere lernen und wiederfinden, „keine Gesichter mehr“. Echte Namen und Gesichter gehören nie ins Repo, auch nicht in Tests |
| `sprache.py`, `rede.py` | Mitschreiben mit Whisper auf dem Rechner, Sprechvideo nach Sätzen schneiden |
| `drehbuch.py` | Text als Regie: zerlegen, Zeiten aus Aufnahme oder Schätzung, Bild je Satz, Drehliste |
| `kameras.py` | Mehrere Kameras über den Ton gleichsetzen und umschneiden |
| `gedaechtnis.py`, `regel.py` | Noten und Merksätze, Handschrift aus korrigierten Timelines |
| `tagebuch.py` | Alles Gemachte wiederfinden, zurückholen, sichern. Neues dort mit `halte_fest` eintragen |
| `aktuell.py` | Sich selbst aktualisieren, ausprobieren, zurückgehen. `stelle_uhr` lässt Befehle zu festen Zeiten laufen |
| `sichten.py` | Zu festen Zeiten neues Rohmaterial in allen Projekten ansehen, weicht dem Menschen aus (`projekt.sperre`) |
| `kopien.py` | Kleine Kopien von 4K-Aufnahmen, nur für die Vorschau. Das fertige Video nimmt immer das Original |
| `mcp.py` | Werkzeugkasten für Agenten. Ein neuer Befehl für Agenten gehört in `WERKZEUGE` |
| `erlaubnis.py` | Dürfen Bilder und Ton eines Projekts hinaus? Alles, was sie verschickt, ruft vorher `brauche` und `geht_hinaus` auf |
| `aufraeumen.py` | Zwischenspeicher und alte Fassungen löschen |

**Regeln**

- Originale nie ändern. Eigenes nur in `ORDNER/autovideomonk/`, Erzeugtes heißt `KI_...`.
- Ohne KI-Server muss alles Wesentliche weiter gehen. Bilder und Ton verlassen den Rechner nur auf ausdrücklichen Wunsch, Koordinaten nie.
- Nicht still raten: Was monk nicht versteht oder nicht findet, sagt es.
- Jeder Fehler bekommt zuerst einen Test. Texte für Menschen: kurzes, einfaches Deutsch ohne Fachwörter.
