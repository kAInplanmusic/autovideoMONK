# Whitepaper: Was Profi-Schnittprogramme können, wie es funktioniert und was monk davon selbst macht

Stand: 26. Dezember 2026

## 1. Das Wichtigste zuerst

- **monk schneidet und rendert selbst.** Ordner rein, Satz dazu, fertiges Video raus. Offline, kostenlos, ohne Grafikkarte. Premiere und Resolve braucht es dafür nicht.
- **Ein MCP ist nur eine Fernbedienung.** Die beiden Projekte für Premiere und Resolve drücken Knöpfe in einem Programm, das schon installiert sein muss. Ohne das Programm tun die meisten ihrer Funktionen nichts.
- **Wertvoll ist das Wissen darin.** Viele Funktionen beruhen auf Rechenwegen, die FFmpeg, OpenCV und Whisper genauso können. Die lassen sich in monk nachbauen.
- **Das meiste ist schon da.** Von den üblichen Aufgaben im Schnitt erledigt monk den größten Teil. Es fehlen vor allem elf Dinge, siehe Abschnitt 4.

Zeichen in den Tabellen: **ja** = eingebaut. **teils** = geht, aber mit weniger Möglichkeiten. **nein** = fehlt. Die genaue Liste steht in [STATUS.md](STATUS.md).

## 2. So arbeitet monk heute

| Schritt | Was passiert | Wie es funktioniert |
|---|---|---|
| 1. Verstehen | Aus deinem Satz wird ein Auftrag | Feste Sprachregeln auf Deutsch und Englisch, dazu ein Lexikon mit Fachwörtern. Ein Sprachmodell kann helfen, muss aber nicht |
| 2. Ansehen | Jeder Clip wird vermessen | Etwa jede Sekunde ein Blick: Schärfe, Helligkeit, Kontrast, Bewegung, Wackeln. Wo sich das Bild schlagartig ändert, ist ein Schnitt |
| 3. Erkennen | Was ist zu sehen? | Ein Bildmodell macht aus Bildern und Wörtern Zahlenreihen. Liegen zwei nah beieinander, passen sie zusammen. So findet „Hände bei der Arbeit“ die richtigen Stellen, ohne dass jemand Schlagwörter vergibt |
| 4. Zuhören | Takt und Verlauf der Musik | monk sucht regelmäßige Anschläge und misst, wo der Song ruhig, mittel oder laut ist. Laut heißt kurze Szenen, ruhig heißt lange |
| 5. Auswählen | Welche Stelle an welchen Platz? | Jede mögliche Stelle bekommt Punkte: passt zum Wunsch, scharf, ruhig, abwechslungsreich, noch nicht benutzt. Die beste gewinnt. „Warum Szene 5?“ zeigt die Gründe |
| 6. Rendern | Das Video entsteht | FFmpeg schneidet, passt Größe und Farbe an, legt Titel und Übergänge darauf und mischt den Ton |
| 7. Prüfen | Stimmt alles? | Bildzahl, Lautheit, Schwarzbilder, Standbilder, Schnitte auf dem Schlag |
| 8. Lernen | Deine Noten zählen | Gute und schlechte Noten verschieben die Auswahl beim nächsten Mal |

Das Rohmaterial wird dabei nie verändert.

## 3. Die Funktionen der Profi-Programme

Das Innere von Premiere und Resolve ist nicht öffentlich. Hier steht das übliche Verfahren hinter jeder Funktion, also das, was man nachbauen kann.

### Schnitt

| Funktion | Wie sie funktioniert | monk |
|---|---|---|
| Schneiden, kürzen, tauschen | Eine Liste merkt sich je Szene: Datei, Anfang, Länge. Das Original bleibt unberührt | ja |
| Lücken schließen sich selbst | Wird eine Szene kürzer, rücken alle dahinter nach | ja |
| Rollen und Schieben | Nur die Grenze zwischen zwei Szenen wandert, die Gesamtlänge bleibt | teils |
| Ton vor oder nach dem Bild | Der Ton wechselt etwas früher oder später als das Bild. Wirkt weicher, vor allem bei Gesprächen | ja, feste Länge |
| Übergänge | Zwei Szenen laufen kurz gleichzeitig und werden verrechnet | ja, 31 Stück, davon 6 Bild für Bild selbst gerechnet |
| Zeitlupe und Rampe | Bilder werden länger gezeigt. Sauber nur, wenn mit 50 Bildern oder mehr gefilmt wurde | ja, feste Formen |
| Mehrere Kameras | Der Klang aller Kameras wird übereinandergeschoben, bis er am besten passt | ja |
| Mehrere Bilder zugleich | Zwei Szenen nebeneinander oder klein über groß | nein |

### Bild

| Funktion | Wie sie funktioniert | monk |
|---|---|---|
| Looks und LUTs | Jede Farbe wird nach einer Tabelle durch eine andere ersetzt | ja, 43 fertige Looks. `monk looks ORDNER --lut NAME` schreibt eigene Tabellen |
| Szenen angleichen | Helligkeit und Farbstich jeder Szene werden gemessen und zueinandergeschoben | ja |
| An ein Vorbild angleichen | Dunkelste und hellste Stelle einer Szene werden auf die Werte eines Vorbilds gelegt | nein |
| Beruhigen | Erst wird die Kamerabewegung gemessen, dann das Bild gegenläufig verschoben und etwas vergrößert | ja |
| Ausschnitt fürs Hochformat | Das Wichtige im Bild wird gesucht, dort wird ausgeschnitten. Profis lassen den Ausschnitt mitwandern | teils, bleibt je Szene stehen |
| Greenscreen | Alles in einer Farbe wird durchsichtig, der grüne Rand wird entfärbt | nein |
| Menschen freistellen, Dinge entfernen | Große Bildmodelle rechnen Bild für Bild | nein, braucht eine Grafikkarte |

### Ton

| Funktion | Wie sie funktioniert | monk |
|---|---|---|
| Musik weicht der Sprache | Sobald jemand spricht, wird die Musik leiser und danach wieder lauter | ja |
| Gleiche Lautheit | Es zählt, wie laut es das Ohr empfindet, nicht der höchste Ausschlag. Ziel ist -14 LUFS wie bei YouTube | ja |
| Rauschen mindern | Das Grundrauschen wird gemessen und abgezogen | ja |
| Pausen kürzen | Lange Stille wird auf ein kurzes Atmen gekürzt | ja |
| Musik auf Länge bringen | Ein Stück aus der Mitte fällt weg, dort wo zwei Stellen gleich klingen | teils, nur Anfang wählen und ausblenden |
| Geräusche auf Schnitten | Kurze Klänge wie ein „Wusch“ genau auf dem Schnitt | nein |

### Text und Sprache

| Funktion | Wie sie funktioniert | monk |
|---|---|---|
| Mitschreiben | Whisper macht aus Ton Text mit Zeit je Wort, auf dem eigenen Rechner | ja |
| Schneiden im Text | Satz streichen, dann verschwindet die Stelle im Video | ja |
| Bilder zum Sprechertext | Zu jedem Satz wird das passendste Bild gesucht | ja, dazu eine Drehliste, was fehlt |
| Untertitel | Zeilen brechen am Satzende, nicht mittendrin, und stehen lang genug | ja |
| Wort für Wort aufleuchtend | Die Zeit je Wort steuert die Farbe | nein |
| Namenseinblendung | Name und Aufgabe unten im Bild, ein paar Sekunden | nein |

### Ordnung und Ausgabe

| Funktion | Wie sie funktioniert | monk |
|---|---|---|
| Suche nach Inhalt | Wie Schritt 3 in Abschnitt 2 | ja |
| Fassungen und zurück | Jede Fassung wird als eigener Plan gespeichert | ja |
| Prüfen vor der Ausgabe | Feste Messungen am fertigen Video | ja |
| Neues Material nebenbei ansehen | Läuft zu festen Zeiten und weicht aus, wenn du arbeitest | ja, `monk sichten` |
| Steuern durch Agenten | Werkzeuge, die ein Agent wie Hermes aufrufen kann | ja, `monk mcp` |

## 4. Was sich für monk lohnt

Alles hier geht offline und ohne Grafikkarte. **A bis K sind gebaut** (26.12.). Greenscreen ist bisher nur mit künstlichen Aufnahmen geprüft.

### Zuerst: macht jedes Video besser

**A. Kamerabewegung erkennen** · Aufwand mittel
- *Nutzen:* „nur ruhige Einstellungen“, „am Anfang ein Schwenk über die Landschaft“, „keine Zooms“.
- *Funktionsweise:* monk merkt sich in einem Bild markante Punkte und sucht sie einen Moment später wieder. Wandern alle nach links, schwenkt die Kamera nach rechts. Laufen sie auseinander, fährt sie heran. Bleiben sie stehen, steht die Kamera.
- *Grenze:* Schwenk und seitliche Fahrt sehen fast gleich aus. Füllt etwas Bewegtes das ganze Bild, kann sich monk irren.

**B. Schnitt gegenprüfen** · Aufwand mittel
- *Nutzen:* monk warnt, bevor du es merkst.
- *Funktionsweise:* Drei Messungen am fertigen Plan. **Eintönig:** viele Szenen hintereinander sind fast gleich lang. **Ungewollter Sprung:** dieselbe Einstellung folgt auf sich selbst, nur ein Stück später. **Wiederholung:** dieselbe Stelle oder ein fast gleiches Bild kommt noch einmal.
- *Grenze:* Schnitt auf den Takt ist mit Absicht gleichmäßig, das darf keine Warnung auslösen. Ob ein Schnitt berührt oder die Geschichte trägt, kann kein Programm messen. monk sagt das auch so und vergibt keine Gesamtnote.

**C. Wort-Zusammenschnitt** · Aufwand klein
- *Nutzen:* „jede Stelle, an der jemand Farbe sagt“.
- *Funktionsweise:* Die Zeit je Wort ist durch das Mitschreiben schon da. monk sucht das Wort, nimmt etwas Luft davor und danach und reiht die Stellen aneinander.
- *Grenze:* Nur so genau wie die Mitschrift.

### Danach: neue Möglichkeiten

**D. Ausschnitt wandert mit** · Aufwand mittel
- *Nutzen:* Querformat wird zu gutem Hochformat, die Person bleibt im Bild.
- *Funktionsweise:* Die Lage des Motivs wird mehrmals je Szene gemessen, dazwischen gleitet der Ausschnitt weich.
- *Grenze:* Bei hektischer Bewegung lieber stehen lassen.

**E. Musik passend kürzen** · Aufwand mittel
- *Nutzen:* Das Lied endet richtig, statt nur leiser zu werden.
- *Funktionsweise:* Alle Takte werden verglichen. Wo zwei gleich klingen, kann man von einem zum anderen springen und das Stück dazwischen weglassen.
- *Grenze:* Bei Gesang kann mitten im Satz geschnitten werden. Dann lieber ausblenden.

**F. Wort-für-Wort-Untertitel** · Aufwand klein
- *Nutzen:* Der übliche Stil bei Reels und TikTok.
- *Funktionsweise:* Das Untertitelformat ASS, das monk schon benutzt, kann Wörter nach Zeit einfärben.

**G. Namenseinblendung** · Aufwand klein
- *Nutzen:* Für deine Dokumentation: Name und Aufgabe unten im Bild.
- *Funktionsweise:* Wie der Titel, nur kleiner, unten und zu einer bestimmten Szene.

**H. Greenscreen** · Aufwand mittel
- *Funktionsweise:* FFmpeg macht eine Farbe durchsichtig und nimmt den grünen Schimmer von den Rändern. Dahinter kommt ein Bild oder ein Clip.
- *Grenze:* Der Stoff muss glatt und gleichmäßig beleuchtet sein.

**I. Zwei Bilder zugleich** · Aufwand mittel
- *Nutzen:* Vorher und nachher nebeneinander, etwa Vorlage und fertiges Tattoo.
- *Funktionsweise:* Eine Szene bekommt zwei Quellen, FFmpeg legt sie zusammen.

**J. Farbe an ein Vorbild angleichen** · Aufwand klein
- *Nutzen:* „soll aussehen wie dieses Bild“.
- *Funktionsweise:* Dunkelste, hellste und mittlere Farbe des Vorbilds messen und die Szenen dorthin schieben.
- *Grenze:* Trifft die Grundstimmung, nicht den ganzen Look.

**K. Geräusche auf Schnitten** · Aufwand mittel
- *Funktionsweise:* Eine eigene Tonspur mit kurzen Klängen, genau auf den Schnitten.
- *Grenze:* Die Klänge müssen frei nutzbar sein oder von dir kommen.

## 5. Was wir weglassen

| Was | Warum |
|---|---|
| Premiere und Resolve fernsteuern | Braucht das installierte Programm. Premiere kostet ein Abo, Resolve gibt es kostenlos und als Bezahlversion. monk rendert selbst |
| Freistellen, Objekte entfernen, Tiefenunschärfe | Ohne Grafikkarte zu langsam |
| Beste Aufnahme automatisch wählen | Messbar ist nur, wie flüssig jemand spricht. Die beste Aufnahme ist oft nicht die glatteste. Das entscheidest du |
| Schnitt mit einer Note bewerten | Gefühl und Geschichte zählen am meisten und sind nicht messbar |
| Dienste in der Cloud | Dein Material bleibt auf deinem Rechner |
| Gesichter erzeugen oder austauschen | Bewusst nicht. Wiedererkennen geht seit dem 26.12. mit `monk personen`, nur auf deinem Rechner |

Eine kleine Ausnahme: monk legt neben jedes Video eine Schnittdatei für andere Programme. Das bleibt, falls du ein Video einmal von Hand weiterbearbeiten willst, zum Beispiel im kostenlosen Kdenlive.

## 6. Was die Quellen gebracht haben

| Quelle | Was sie ist | Was wir nehmen |
|---|---|---|
| [davinci-resolve-mcp](https://github.com/samuelgursky/davinci-resolve-mcp) (MIT) | Fernsteuerung für Resolve, dazu viele eigene Rechenwege | Ideen für B und J, dazu die klare Grenze, was messbar ist |
| [Adobe_Premiere_Pro_MCP](https://github.com/hetpatel-11/Adobe_Premiere_Pro_MCP) (MIT) | Fernsteuerung für Premiere, 284 Werkzeuge | Überblick, was Profis brauchen, siehe Abschnitt 3 |
| Videogrep (aus der Linkliste) | Zusammenschnitt nach Wörtern | Idee für C |
| [Filmlexikon der Uni Kiel](https://filmlexikon.uni-kiel.de) | Nachschlagewerk | Was ein Jump Cut ist, für B. Die Texte sind geschützt und werden nicht übernommen |
| [Frame.io Blog](https://blog.frame.io/) | Artikel aus der Praxis | Prüfliste für die Schnittdatei |
| [moviepy](https://github.com/Zulko/moviepy), [moviemaker-cpp](https://github.com/apc-llc/moviemaker-cpp) | Bausteine zum Schneiden und Schreiben von Videos | Nichts, FFmpeg macht das in monk schon direkt |
| [orcah-studio](https://github.com/IliasHad/orcah-studio) | Suche in eigenen Videos | Nichts Neues, die Suche hat monk |
| [Director](https://github.com/video-db/Director) | Video-Agenten auf einem Clouddienst | Nichts, braucht die Cloud |
| [LLM2CLIP](https://github.com/microsoft/LLM2CLIP) | Besseres Bildverständnis mit großem Sprachmodell | Nichts, zu schwer ohne Grafikkarte |
| [Video-classification](https://github.com/zhongzhh8/Video-classification-with-knowledge-distillation) | Altes Trainingsprojekt | Nichts |
| [agent-storyboard](https://github.com/Yuuhann1999/agent-storyboard), [cinematic-skill](https://github.com/Moh4696/cinematic-skill), [cinematic-video-prompt-skill](https://github.com/Rylaispirit/cinematic-video-prompt-skill), [vibe-knowledge-video](https://github.com/xiazhuo123456789/vibe-knowledge-video) | Gezeichnete oder erzeugte Videos | Nichts, monk arbeitet mit echtem Material |
| [WebAV-KnowledgeGraph](https://github.com/hughfenghen/WebAV-KnowledgeGraph), [human-video-knowledge](https://github.com/adunext/human-video-knowledge), [Ai-video-production](https://github.com/nonggde/Ai-video-production) | Sammlungen von Texten und Links | Nichts Umsetzbares |
| [jonnyelwyn.co.uk](https://jonnyelwyn.co.uk/), [filmschnitt.de](https://filmschnitt.de/) | Blog und Verband | Keine Regeln gefunden, die sich messen lassen |
| Reddit: editors, cinematography, Filmmakers | Foren | Nicht ausgewertet, Reddit lässt automatisches Lesen nicht zu |

### Die lange Linkliste (62 Adressen)

43 ließen sich lesen, 19 nicht. Die meisten sind Anleitungen zu FFmpeg.

| Quelle | Was wir nehmen |
|---|---|
| FFmpeg-Anleitungen: Mosaik (yossarian), Bilder nebeneinander (diablohorn) | Bestätigt den Weg für I |
| Schneiden ohne Neurechnen (bernd.dev) | Idee für später: schnelles Kürzen |
| Video fürs Web (stuartk), Untertitel als WebVTT (bernat) | Gebaut: Ausgabe „web“ und `.vtt` |
| Stille herausschneiden (vivekhaldar) | Hat monk schon mit `monk rede` |
| Zusammenfassen über die Mitschrift | Hat monk schon mit `monk rede --auswahl` |
| YouTube-Empfehlungen, VHS-Archiv, Film entwickeln | Hintergrund und Stimmung, nichts zum Einbauen |
| Künstliche Gesichter | Bewusst nicht |
| Übrige | Kein Bezug zum Schneiden oder nichts Neues |

Nicht gelesen, weil gesperrt, gelöscht oder nur nach Anmeldung: X/Twitter, YouTube, Notion, Amazon, zwei GitHub-Seiten und mehrere abgeschaltete Blogs. Sperren hat monk nicht umgangen.

Übernommen werden Ideen, kein fremder Quelltext.

## 7. Wie es weitergeht

A bis K und das Wiedererkennen von Personen und Tieren sind fertig. Die zweite Wunschliste (Etappe 4c) auch: Varianten, Spannungsbogen, Material verbessern, neue Looks und Übergänge, Ausgabe fürs Web.

Als Nächstes kommt die Prüfung mit echten Aufnahmen: Personen, Greenscreen, Sprechvideo, mehrere Kameras und ein echter Filmtext. Danach Kapitel und Aufbau für längere Videos. Alles Offene steht in [WEGPLAN.md](WEGPLAN.md).

Für alles gilt: zuerst ein Test, dann der Bau. Nichts verlässt den Rechner. Was monk nicht sicher weiß, sagt es.
