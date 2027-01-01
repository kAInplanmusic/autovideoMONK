# Was sich geändert hat

Neues steht oben. Die Nummer zeigt `monk --version`.
- **LUFS-Normalisierung:** Optionaler Schritt im Rendern (MONK_LUFS=1). Standardziel -14 LUFS, per MONK_LUFS_ZIEL anpassbar. Video bleibt unangetastet.
- **Qualitätschecks:** Loudness (LUFS via ebur128) und längere Pausen (silencedetect) werden jetzt erkannt und als Hinweise ausgegeben.
- **Workflow:** Auto-Editor als optionale Vorstufe bei langen Quellvideos (>3 min) im normalen Rendern. Still, wenn nicht installiert.
- **Hoher Mehrwert:** Optionales Auto-Editor-Backend für Silence-Cuts, leichte lossless Vorverarbeitung und Hardware-Hinweise. Filter-Katalog war bereits stark ausgebaut.
- **Präferenz:** Achsen erweitert um Größe, Geschwindigkeit, Effekte, Techniken und Rhythmus. Fragen decken alle relevanten Punkte ab.
- **Präferenz:** Schlanke Vektoren aus Antworten. Die App fragt gezielt nach Lücken (Schnitt, Farbe, Emotion, Personen) und merkt sich die Richtung.
- **Personen:** Leichte Bibliothek-Seite in der App listet gelernte Profile (Namen). Neue Profile weiterhin über das Terminal.
- **Komfort:** Kurzer Projekt-Start-Assistent (Format, Art, Länge) und leichte Zufalls-Umfrage (speichert Antworten lokal).
- **Splash:** Reiner CSS-Loop auf dem Anmeldebildschirm (rotierender Neon-Ring + pulsierendes Play-Symbol).
- **Startbildschirm:** Dezenter Neon-Akzent (Pink/Cyan) auf dem Anmeldebildschirm, rein in CSS, ohne zusätzliche Dateien.
- **Design:** Farben an das neue Logo angepasst (Neon-Pink/Magenta als Akzent, dunkler Hintergrund).
- **Design:** Oberfläche im high-end Apple-Stil mit Türkis-Akzenten, weicheren Rundungen und System-Schrift.
- **Qualitätscheck und Gespräch:** Szenen pro Minute werden geprüft und als gesprächsartige Hinweise nach der Vorschau genannt. Adapter liefert die Dichte mit.
- **Wirkungslabor fest im Workflow:** Neuer Befehl `monk wirkung` analysiert den letzten Schnittplan direkt mit dem Wirkungslabor-Adapter.
- **Ein Framework, eine App:** CLI und Browser-App teilen dieselben Kernmodule. Wirkungslabor bleibt optionales Analyse-Werkzeug, kein zweites System.
- **Gesichtserkennung geschärft:** Gewichtete Aggregation der Embeddings (größere Gesichter zählen stärker), robustere Ausreißerbehandlung in `_hauptperson`. Fehlermeldungen und Hinweise professioneller formuliert.
- **Unsichtbare Verarbeitung präzisiert:** Subtile Korrekturen (z. B. Musik unter der Stimme) bleiben unter der Wahrnehmungsschwelle und werden im Bericht genannt. Mit „keine unsichtbaren Korrekturen“ oder „Korrekturen sichtbar machen“ abschaltbar.
- **Emotionserkennung geschärft:** „freudig“, „spannend“, „ruhig“, „gefühlvoll“ usw. werden jetzt als Stimmung erkannt und können den Look beeinflussen. Bisher nur traurig/düster.
- **Nahtlose Schleife:** „als Schleife“, „mit Loop“ oder „nahtlos wiederholbar“. Die letzte Szene endet dort, wo die erste beginnt. Kein Ausblenden am Ende. Im Nachschlagewerk jetzt „auf Wunsch“.
- **Pausen im Sprechertext:** Bei `monk drehbuch` können Absätze Lücken bekommen, in denen nur Musik und Bild laufen. Die Stimme wird versetzt, die Musik in der Lücke nicht abgesenkt. Für andere Videos bleibt die Absage.
- **Wirkungsziel:** „spannend“, „gefühlvoll“, „zum Lernen“, „für Social“ oder „Werbung“ setzt wenige vorhandene Mittel (Tempo, Untertitel …). Was der Mensch selbst sagt, geht vor. monk nennt es im Bericht.
- **Strengere Prüfung:** kritik.py nennt zusätzlich, wenn der Höhepunkt kürzer ist als die Szene davor, oder die erste Szene deutlich länger. Mit Änderungsvorschlag.
- **Richtwerte je Videoart:** Die erkannte Videoart (Reel, Trailer, Tutorial …) setzt einen Faktor auf die mittlere Einstellungslänge. Ohne Art bleibt alles wie bisher.
- **Rhythmus zum Höhepunkt:** Bei „mehr Wow“ werden die Schnitte in den 12 Sekunden davor bis auf das Doppelte beschleunigt, danach länger gehalten. Der Höhepunkt liegt am Anker der Musik.
- **Nachschlagewerk:** Split-Screen und Bild-in-Bild sind jetzt als „auf Wunsch“ geführt. Beispielsätze werden verstanden.

## Noch ohne Nummer

- **Wirkungslabor (optional):** `monk-wirkung` hält Experimente, Varianten, pseudonyme Sitzungen und Messungen fest und rechnet deskriptiv aus — erst je Sitzung, dann nach Variante, ohne Gesamtnote. Dazu ein kleines Webframework nur mit Standardbibliothek (`wirkungslabor/rahmen.py`) und lokale Frontend-App (`monk-wirkung app`): Dashboard, Experimente, Sitzungen, Video, Markdown-Bericht, Protokollvorlage. `monk` bleibt unverändert; das Web lädt nur für `app`
- **Faustregeln zu Schnitt und Wirkung** im Nachschlagewerk: `monk katalog Faustregeln`. Erfahrungswissen, nicht bewiesen, Zahlen als ungeprüft gekennzeichnet
- **Wirkungspsychologie** im Nachschlagewerk: `monk katalog Psychologie`, verbreitete Irrtümer unter `monk katalog Unsinn`
- **Mehr Wow, mehr Effekte, individuellere Schnitte:** Genau so sagen. „Mehr Effekte“ setzt Zeitlupe, Tempowechsel, Standbild und Blitz an passende Szenen. „Mehr individuelle Schnitte“ wechselt die Übergänge ab. „Es fehlt der Wow-Moment“ gibt dem Video einen Höhepunkt: kurz Stille, dann ein tiefer Schlag. Noch einmal gesagt heißt noch mehr, „weniger Effekte“ nimmt es zurück
- **Traurig und düster** sind jetzt Stimmungen: blasse, kühle Farben, ruhiger Schnitt. Bisher suchte monk danach in den Bildern
- **„Meine Stimme ist zu penetrant“** macht sie leiser und weicher, „Stimme sanfter“ nur weicher. Bei einer eigenen Sprachaufnahme (`sprecher.mp3`) hatte „Stimme leiser“ bisher keine Wirkung
- **„Musik mehr einbinden“** macht die Musik lauter. Lob wie „Schnitt super“ ändert nichts mehr
- **Blitz am Bildanfang:** Mit diesem Effekt fehlte manchmal das Ende des Videos. Das ist behoben
- **Vorher und nachher als Bild:** Nach jeder Änderung liegt `boegen/vergleich_vNNN.jpg` da und zeigt nebeneinander, welche Szenen jetzt anders aussehen
- **Sprechvideo, an echten Aufnahmen geprüft:** monk schnitt manchmal ein Wort an oder heraus, etwa „um“ in „Ich bitte um Verständnis“, die zweite Hälfte von „aufgrund“ oder ein „Naja“ nach einer Pause. Das ist behoben
- **Ähms in der ganzen Aufnahme:** Bisher fand monk sie nur in den ersten 30 Sekunden zuverlässig. Schon mitgeschriebene Aufnahmen frischt `monk mitschreiben ORDNER --neu` auf
- **Genauere Spracherkennung:** Neue Installationen laden ein größeres Modell, das weniger als halb so viele Wörter falsch versteht. Wer schon eines hat, holt es mit `monk mitschreiben ORDNER --genau`
- **Dateinamen mit Endung:** „Am Anfang drehbank.mp4“ geht jetzt. Bisher zerlegte der Punkt den Satz
- **Greenscreen:** Das Video für den Hintergrund taucht nicht mehr zusätzlich als eigene Szene auf
- Passt zu einer Gruppe von Bildern kein Name sicher, heißt sie im Ablauf „Verschiedenes“ statt falsch
- **Ein Regisseur plant das Video als Ganzes:** Er erkennt Themen im Material, hält Zusammengehöriges beieinander, wechselt zwischen weit und nah, beginnt mit einem Überblick und endet ruhig. Zwei fast gleiche Bilder kommen nicht hintereinander. Geht ohne KI, mit KI-Server oder DeepSeek, und auch über jeden beliebigen Chat: `monk ablauf ORDNER "Auftrag"`
- **Höhepunkt:** „Der Höhepunkt ist das fertige Teil“. Er kommt dort, wo die Musik loslegt, und wird vorher nicht verraten. Ist er mit vielen Bildern je Sekunde gefilmt, läuft er in Zeitlupe
- **Refrain statt lauter Stelle:** monk erkennt, welche Teile eines Lieds wiederkommen, und legt den Höhepunkt eher dorthin als auf einen einzelnen Krach
- **Bewegung auf dem Schlag:** Gibt es in einer Szene einen klaren Moment, etwa einen Hammerschlag, liegt er jetzt auf einem Schlag der Musik
- **Weniger Wackler am Schnitt:** Der Ruck beim Ein- und Ausschalten der Kamera wird gemieden. Zeitraffer flimmert nicht mehr
- **Ordner mit Vorbildern:** `monk vorbild ~/Vorbilder`. Jeder Unterordner ist eine Stilrichtung, eine Notiz daneben sagt, was zählt: „Tempo super, Farben nicht übernehmen“. Danach: „30 Sekunden im Stil Werkstatt“

- **Kapitel für längere Videos:** „Kapitel: Anfahrt, Werkstatt, Fest, 3 Minuten“ oder „Kapitel 1: Werkstatt, 40 Sekunden, ruhig, Kapitel 2: Fest“. Jedes Kapitel zeigt seine eigenen Bilder, beginnt auf dem Takt und blendet seinen Namen ein (abschalten mit „ohne Kapiteltitel“). Länge, Tempo und Farbe gehen je Kapitel
- **Kapitel ändern:** „Kapitel 2 heißt Montage“, „Kapitel 2 raus“, „Kapitel 2 länger“, „Kapitel 3 vor Kapitel 1“, „neues Kapitel Abschied“
- **Kapitelmarken** stehen in der Videodatei und in der Timeline. Neben dem fertigen Video liegt eine Textdatei mit den Zeiten für die Beschreibung bei YouTube
- **Drehbuch:** Überschriften im Text werden Kapitel, auch aus Word
- Mit Kapiteln endet das Video nicht mehr am Ende des ersten Songs: Es kommen weitere Songs dran, oder der Song läuft noch einmal
- **Sprechvideo mit einem Satz:** „Mach ein Sprechvideo daraus, hochkant, mit Untertiteln“ oder „Pausen und Ähms raus“ geht jetzt überall: am Handy, im Gespräch und mit `monk mach`
- **Einzelne Sätze ändern:** „Satz 3 raus“, „Satz 4 wieder rein“, „nur Satz 1 bis 5“. Look, Titel und Musik bleiben. Auf der Handyseite steht unter „Schnitt“ jeder Satz mit Haken
- **Mehrere Kameras mit einem Satz:** „Mit zwei Kameras gefilmt, Titel Live“. Auf der Handyseite tippst du je Szene an, welche Kamera zu sehen ist
- **monk lernt aus deiner Wahl:** Nach `monk varianten` zählt die Fassung, die du in voller Qualität rechnen lässt, auch wenn du sie vorher noch änderst. Wählst du bei Videos derselben Art zweimal gleich, macht monk es danach von selbst so. Falsch gemerkt: `monk gedaechtnis --loesche NR`
- Auch der **Spannungsbogen** wird gelernt, aus Noten („Spannung super“), Änderungen und Varianten. „Ohne Spannungsbogen“ gilt immer
- Gleicht eine Variante deinem Geschmack, kommt dafür eine andere dazu
- Agenten können eine bestimmte Fassung ändern, nicht nur die neueste
- Die Handyseite zeigt unter einer Szene nur noch Knöpfe, die in diesem Video auch gehen
- Ein Titel wie „Alles raus“ in Anführungszeichen löscht den Titel nicht mehr
- `bash install.sh` repariert eine halb eingerichtete Python-Umgebung selbst. Bisher brach es ab mit „Cannot uninstall autovideomonk None“
- **Alle wichtigen Befehle** stehen jetzt ganz oben in der README
- **Abmelden am Handy wirkt jetzt richtig:** Die alte Anmeldung gilt danach nicht mehr. Neu ist „Alle Geräte abmelden“. Wer 30 Tage nicht da war, gibt den Code neu ein, wer regelmäßig kommt, bleibt angemeldet
- `monk app --neuer-code` wirkt sofort, auch wenn die Oberfläche gerade läuft. Bisher erst nach ihrem nächsten Start
- **KI-Server nur noch verschlüsselt ins Internet:** Adressen mit `http://` gehen nur für den eigenen Rechner, das Heimnetz und Tailscale. Liegt deiner im Internet, trag die Adresse mit `https://` ein
- **Beschädigte Fassung:** monk sagt, welche es ist, und die anderen gehen weiter. Am Handy lässt sie sich dort gleich löschen
- Schreiben zwei Läufe zugleich in dieselbe Datei, geht nichts mehr verloren. Eine beschädigte Projektliste wird aufgehoben und nicht mehr überschrieben
- Ein abgebrochener Zwischenclip bleibt nicht mehr als kaputtes Video zwischen deinen Aufnahmen liegen
- Ein hängendes PDF hält monk nicht mehr auf, eine aufgeblähte oder kaputte Word-Datei wird abgelehnt
- Bricht ein Upload im letzten Augenblick ab, bleibt keine leere Datei zurück
- **Bilder und Ton verlassen den Rechner nur mit deiner Erlaubnis:** Ein Agent wie Hermes kann nicht mehr einfach behaupten, du hättest Ja gesagt. Du erlaubst es je Projekt selbst, am Handy unter „Material“ oder mit `monk erlaube ORDNER`. Tippst du den Befehl selbst ins Terminal, gilt das wie bisher. Was hinausging, zeigt `monk erinnere Hinausgegangen`
- **`monk aktualisieren` holt nur noch geprüfte Stände.** Liegt etwas Neueres auf GitHub, dessen Prüfung noch läuft, sagt monk das und wartet
- **Die Installation nimmt genau die geprüften Pakete,** jede Datei mit Prüfsumme. Ein fehlerhaftes neues Paket trifft dich nicht mehr
- Bildmodell und Spracherkennung werden beim Laden geprüft. Passt etwas nicht, benutzt monk es nicht
- **Varianten am Handy und im Gespräch:** „Zeig mir drei Varianten“ oder der Knopf „Drei Varianten zum Aussuchen“. monk zeigt alle, du tippst eine an, und es geht mit ihr weiter
- **Die volle Größe behält die Nummer der Vorschau.** Aus Fassung 3 wird Fassung 3 in voller Größe, nicht Fassung 4
- Kritisierst du zweimal dasselbe, fragt monk im Gespräch, ob daraus eine Regel werden soll. Bisher ging das nur im Terminal
- **Untertitel verbessern, bevor das Video in voller Größe gerechnet wird:** am Handy im Schnitt, im Satz „im Untertitel Fräse statt Fräße“ oder mit `monk untertitel ORDNER`. Das gilt weiter, wenn du danach anders schneiden lässt
- **Morgens liegt eine Vorschau bereit,** wenn du es einschaltest: `monk sichten HAUPTORDNER --automatisch an --vorschau`. Nur in Projekten, in denen es noch keine Fassung gibt
- **Vorschau bei 4K viel schneller:** Beim Ansehen von selbst (`monk sichten`) macht monk kleine Kopien. Eine Szene rechnet damit rund zehnmal so schnell, Bild für Bild gleich. Das fertige Video nimmt immer das Original
- **Lange Aufnahmen brauchen viel weniger Arbeitsspeicher,** beim Erkennen von Kamerabewegung, beim Mitschreiben und bei langer Musik
- Sind die Messwerte einer gelernten Person beschädigt, sagt monk, wen es neu lernen muss
- **Schon verlangsamte Handyclips:** Hat ein Android-Handy oder eine Sony-Kamera die Zeitlupe schon in die Datei gerechnet, erkennt monk das. Der Clip wird nicht noch einmal verlangsamt, und sein gedehnter Ton bleibt weg
- **DJI und Sony:** monk liest Uhrzeit, Ort und Kamera aus den Begleitdateien (`.SRT` und `M01.XML`), wenn sie neben dem Video liegen
- **Uhrzeit am Aufnahmeort:** Kennt monk den Ort, rechnet es mit der Zeit dort statt mit der Zeit deines Rechners. In Ländern mit mehreren Zeitzonen, wie den USA, geht das noch nicht
- **„Keine Gesichter mehr“** findet die Szenen jetzt selbst, auch bei kleinen Gesichtern. Einmal nötig: `monk personen laden`. monk sagt danach, ob es noch eins gefunden hat. Ganz kleine oder abgewandte kann es übersehen
- Was du ausdrücklich nicht sehen willst („kein Obst“, „keine Zooms“), kommt nur noch, wenn sonst nichts mehr frei ist
- **Schnitte genauer auf dem Taktanfang:** monk achtet jetzt auch darauf, wo die Harmonie wechselt. Bei Techno liegen die Schnitte nicht mehr zwischen den Schlägen
- **Walzer und andere Lieder im Dreivierteltakt** erkennt monk, wenn sie sich klar so anhören, und schneidet nach ganzen Takten. Im Zweifel gelten vier Schläge
- **Übergänge zwischen Szenen:** Bei sonst gleich guten Stellen meidet monk den Sprung von ganz dunkel nach ganz hell. Nach der Vorschau sagt es, wo die Kamera erst in die eine und dann in die andere Richtung schwenkt und wo dasselbe Motiv plötzlich andere Farben hat, und was du dagegen sagen kannst
- **Szene einfügen:** „Nach Szene 3 noch eine Szene mit der Drehbank“, „zwischen Szene 2 und 3 Funken einfügen, 2 Sekunden lang“ oder „am Ende noch eine Szene mit dem Schild“. Die anderen Szenen bleiben, das Video wird länger
- **Titel, Namen und Abspann kommen in Premiere, Resolve und Kdenlive mit,** als durchsichtige Filme auf einer eigenen Spur. Das gilt für das fertige Video, bei der Vorschau stehen dort Marken
- **Jeder Übergang steht in der Timeline an seiner Stelle,** als weiche Blende. Eine Marke sagt, welcher dort hingehört
- Das Bildmodell lässt sich wieder an der Stelle weiterladen, an der es hängen blieb
- **Über 90 neue Fachwörter** aus Werkstatt, Musikvideo und Tattoo-Motiven, auf Deutsch und Englisch: von Oberfräse, Schwalbenschwanz und Frequenzweiche bis Soundcheck, Discokugel und Totenkopf
- **Mehr Sätze verstanden:** „das Brot kommt am Ende aus dem Ofen“, „am Anfang die alte Küche, am Ende die neue“, „die Nadel nicht in Nahaufnahme“, „erst der Start“, „auf keinen Fall Blut zeigen“, „der Sänger am Anfang ganz nah“, „Messerbau: Schmiedefeuer, Schleifen, fertiges Messer“. Ein Grund wie „sie kippt sonst um“ wird nicht mehr als Bild gesucht
- **Nicht mehr still geraten:** „der Rest egal“, „die Funken müssen rein“ und „alles was mit dem Motorrad zu tun hat“ sucht nur noch, was zu sehen sein soll. Bei „wie das letzte, aber kürzer“, „Outro mit Adresse“, „Musik setzt später ein“ oder „dreckiger Look“ sagt monk, dass das so nicht geht, und bei manchen auch, was stattdessen geht. Bisher suchte es Bilder dazu
- **Zwei Hälften:** „erste Hälfte Aufbau, zweite Hälfte Party“ teilt das Video in zwei gleich lange Teile
- „Mit einem Knall anfangen“ nimmt das stärkste Bild zuerst. „Hochzeitsvideo“ sucht die Hochzeit. „Kapitel sind nicht nötig“ legt kein Kapitel mit diesem Namen mehr an
- **Kurze README, dazu ein [Handbuch](HANDBUCH.md):** Neu sind, was dein Rechner braucht, was „Vorschau“ und „Fassung“ heißen, wie monk Tiere erkennt und wer deine Anfragen bekommt, wenn du einen KI-Server anschließt
- **`bash install.sh --weg`** entfernt monk wieder. Videos, Fassungen und Gelerntes bleiben
- `--fassung 2` geht jetzt überall, wo eine Fassung gemeint ist, und `--look vhs` für den Look. `--version` und `--stil` gehen weiter
- **Deep Code** findet den Skill von selbst, `monk mcp --einrichten` zeigt den Eintrag dafür
- Im Tagebuch steht vom KI-Server nur noch der Name des Rechners, nie Zugangsdaten aus seiner Adresse
- `monk aufraeumen --alles` räumt auch weg, wo monk Gesichter gefunden hat
- Ein halb geschriebener Titelfilm für Schnittprogramme wird nicht mehr benutzt

## 0.4.0 (27. Dezember 2026)

- **Neues Rohmaterial von selbst ansehen:** `monk sichten HAUPTORDNER --automatisch an` sieht jeden Tag von 0 bis 2, 10 bis 12 und 16 bis 18 Uhr in allen Projektordnern nach und sieht neue Videos fertig an. Geschnitten wird nichts. Andere Zeiten mit `--zeiten`, was geschah mit `--stand`. Wer in einem Projekt arbeiten will, geht immer vor
- **Personen und Tiere beim Namen:** `monk personen lerne ORDNER` lernt aus Beispielbildern, je Name ein Ordner. Danach geht „am Anfang Erika“ oder „ohne Bello“. Gemerkt werden nur Messwerte auf deinem Rechner
- **Zwei Bilder zugleich:** „Szene 3 und 5 nebeneinander“, „Szene 4 geteilt mit der Drehbank“, „Szene 2 Bild im Bild mit Szene 6“, „Szene 6 als Mosaik“, „am Ende links die leere Wand, rechts die fertige“
- **Greenscreen:** „ersetze den grünen Hintergrund durch das Meer“, durch `strand.jpg` oder durch Schwarz
- **Name im Bild:** „Szene 3 Name: Erika Beispiel, Tätowiererin“
- **Untertitel Wort für Wort:** Das gerade gesprochene Wort leuchtet auf
- **Farben nach Vorbild:** „Farben wie vorbild.jpg“ oder „Farben wie in Szene 4“
- **Geräusche auf den Schnitten:** „mit Geräuschen auf den Schnitten“, „Klick auf jedem Schnitt“. monk erzeugt sie selbst, eigene kommen in den Unterordner „Geräusche“
- **Der Song endet richtig:** „Musik passend kürzen“ springt unhörbar zwischen gleich klingenden Stellen. Gibt es keine, wird ausgeblendet, und monk sagt es
- **Der Ausschnitt läuft mit,** wenn jemand im Hochformat aus dem Bild gehen würde. Bei hektischer Bewegung bleibt er stehen
- **Kamerabewegung:** „am Anfang ein Schwenk“, „nur feste Einstellungen“, „keine Zooms“
- monk warnt, wenn ein Schnitt eintönig ist, ungewollt springt oder sich wiederholt
- `monk rede ORDNER --wort Farbe` reiht alle Stellen aneinander, an denen das Wort fällt
- **Varianten zur Auswahl:** `monk varianten ORDNER "Auftrag"` baut drei Vorschauen, zählt doppelte Stellen und Bildsprünge und lässt dich wählen. Was du ausdrücklich gesagt hast, bleibt in allen gleich
- **Spannungsbogen:** „mit Spannungsbogen“, „Höhepunkt in der Mitte“, „Tempo in Wellen“, „ruhig ausklingen lassen“
- **Material verbessern:** misst jede Szene, mindert Rauschen, wo es rauscht, und schärft nach, wo das Bild vergrößert wird
- **Neun neue Looks:** drei weitere Schwarzweiß, Nur-Rot, Goldene Stunde, Nacht, Neon, Pastell, Technicolor. Dazu Spiegel, Skizze und Negativ als Effekt
- **Neun neue Übergänge,** fünf davon rechnet monk selbst: Tinte, Herz, Welle, Kacheln, Jalousie
- **Eigene Farbtabellen:** `monk looks ORDNER --lut super8` oder `--lut vorbild.jpg` macht eine `.cube`-Datei
- **Für die Webseite:** „für die Webseite“ oder `--ziel web` gibt WebM mit Titelbild. Untertitel liegen auch als `.vtt` daneben
- Die Luma-Blende hatte bunte Störstreifen. Behoben
- **Aktualisieren auf exFAT und NTFS:** Dort hielt git jede Datei für geändert, und `monk aktualisieren` brach ab. `install.sh` und monk erkennen das jetzt selbst. Echte eigene Änderungen bleiben geschützt

## 0.3.0 (26. Dezember 2026)

- **Dein Text führt Regie:** `monk drehbuch ORDNER` liest einen Sprechertext oder ein Drehbuch (.txt, .md, .docx, .pdf) und sucht zu jedem Satz das passende Bild. Liegt `sprecher.mp3` dabei, sitzen die Schnitte auf der Stimme. `[Nadel in Nahaufnahme]` im Text sagt, was zu sehen sein soll. Im Gespräch: „Nimm filmtext.txt als Drehbuch“
- **Drehliste:** `monk drehbuch ORDNER --liste` zeigt, welche Aufnahmen der Text braucht und welche fehlen, auch bevor es Videos gibt
- Eine Aufnahme mit „sprecher“ im Namen nimmt monk nicht mehr als Musik
- `monk mach ORDNER --vorschau "Wunsch"` geht jetzt auch mit älterem Python. Vorher musste der Wunsch vor `--vorschau` stehen
- „Ton entrauschen“ verschiebt den Ton auch mit älterem FFmpeg (Ubuntu 22.04, Linux Mint 21) nicht mehr
- **Englisch und gemischt:** „make it shorter, lose scene 3 and music down a bit“ versteht monk jetzt wie den deutschen Satz, auch „mach das Intro snappier“ und lockeres Deutsch
- monk versteht auch „Szene 3 behalten, in Szene 5 was anderes“, „alles außer Szene 2 und 4 raus“, „das Blut bitte weglassen“, Tippfehler wie „sezne 3 rauss“ und ganze Nachrichten mit Anrede und Gruß
- Ist ein Wunsch nicht eindeutig („lösche 3 Szenen“, „der Titel ist zu klein, mach was anderes“), fragt monk nach, statt etwas zu löschen
- Lange Nummernlisten lassen monk nicht mehr hängen
- „Hund in Nahaufnahme“ sucht den Hund und kein Gesicht. Im Tattoovideo sind „frischer Kaffee“ und „mager“ keine Tattoowörter mehr
- **Lexikon:** monk kennt über 350 Fachwörter und Gefühle auf Deutsch und Englisch, vom Tätowieren (Stencil, Whip Shading, Cover-up) über Kamera und Film (Dutch Angle, Froschperspektive) bis zu „Zukunft“ und „Verbindung“. Damit findet das Bildmodell deutlich mehr. `monk lexikon stencil` zeigt, wonach es sucht
- **Eigene Wörter:** `monk lexikon "Bello" "brauner Hund mit weißer Pfote"` oder `monk merke "Bello ist mein brauner Hund"`. Danach geht „am Anfang Bello“. Das bleibt auf deinem Rechner
- Das Nachschlagewerk hat rund 200 neue Einträge, darunter acht Kapitel übers Tätowieren im Film. Es findet Begriffe auch unter ihrem englischen Namen
- Rund 1000 weitere Wörter für Looks, Übergänge und Schnittarten. „16 mm Film Look“ ist jetzt 16 mm und nicht Kino
- „Insta Story, Kaffee zuerst“ verschluckt keinen Buchstaben mehr, „harte Schnitte“ sucht kein Bild namens „harte“, EDL-Schnittlisten werden mit der richtigen Bildrate gelesen
- **Sprechvideos:** `monk rede ORDNER` schreibt auf deinem Rechner mit und schneidet lange Pausen, Ähms und doppelte Anläufe heraus. `--text` zeigt vorher die nummerierten Sätze, `--nur`, `--raus`, `--rein` und `--skript` wählen aus, `--untertitel`, `--naeher` und `--musik` machen es fertig
- **Mehrere Kameras:** `monk kameras ORDNER` legt Kameras oder Playback-Takes über den Ton auf dieselbe Zeit und schneidet um. „Szene 3 austauschen“ zeigt dort die andere Kamera
- **Mitschreiben ohne Internet:** `bash install.sh --sprache` holt Whisper. `monk mitschreiben` hört dann auf deinem Rechner zu. Nur mit `--server` geht der Ton noch hinaus
- „Wackler raus“, „Szene 3 beruhigen“ und „Ton entrauschen“, im ersten Auftrag und danach
- **Tagebuch:** monk merkt sich jede Fassung mit Schnittplan, jeden Wunsch, jede Note. `monk erinnere "Drehbank Dezember"` findet sie, `--zurueckholen NR` holt den alten Schnitt zurück
- **Sicherung:** jeden Tag von selbst, die letzten 14 bleiben. `monk gedaechtnis --sichern STICK`, zurück mit `--holen DATEI`, verschlüsselt mit `restic:ABLAGE`
- **Aktualisieren:** `monk aktualisieren` holt den neuen Stand, probiert ihn mit einem kleinen Video aus und geht bei einem Fehler zurück. `--automatisch an` macht das jeden Tag
- **Direkter Anschluss für Hermes** und andere Agenten: `monk mcp --einrichten` zeigt, wie. Lange Arbeiten laufen als Auftrag weiter, kein Agent bricht mehr aus Ungeduld ab
- **NVIDIA und DeepSeek direkt:** `monk ki --einrichten --anbieter nvidia`. Fällt eine Quelle aus, fragt monk die nächste, Kostenloses zuerst
- Schnittliste als EDL für jedes Schnittprogramm, zusätzlich zu OTIO und XML
- „Drachen am Himmel“ zeigt Drachen, nicht leeren Himmel. Gibt es zu wenig gute Stellen, kommt der Wunsch kürzer vor, und monk sagt es
- „Mehr Marschkapelle“, „am Ende mehr Marschkapelle“: Es kommen wirklich mehr Szenen davon, und monk nennt die Zahl
- „Keine Drachen mehr“ nimmt auch die Szenen weg, die für die Drachen ausgesucht waren
- Hochkant und quadratisch schneiden eingeblendete Schrift nicht mehr an. Passt sie nicht hinein, ist das ganze Bild mit weichem Rand zu sehen
- „Warum Szene 5?“ im Gespräch, `monk warum ORDNER 5` oder ein Tipp auf „Warum diese Szene?“ auf der Handyseite: monk nennt die Gründe seiner Wahl und was knapp dahinter lag
- „Zeig mir die Looks“, `monk looks ORDNER` oder „Look aussuchen“ auf der Handyseite: alle Farbstimmungen an einem Bild aus deinem Material. Auf dem Handy genügt Antippen
- „Look weg“ und „ohne Look“ nimmt den Look wieder heraus
- monk sagt immer, woran es gerade arbeitet. Lange Filme zeigen Prozent und Restzeit, vor viel Material sagt es, was kommt
- Das Bildmodell lädt mit Anzeige, macht nach einem Abbruch an derselben Stelle weiter und bleibt nicht mehr hängen: Steht das Laden zwei Minuten still, geht es ohne weiter
- Bei mehr als einer Stunde Material schaut monk in größeren Abständen hin. Zwei Stunden Film brauchen damit halb so viele Blicke. `MONK_GRUENDLICH=1` schaut genauer
- Ein einzelner langer Film nutzt alle Rechenkerne. Nach einem Abbruch im Bildmodell muss er nicht noch einmal gelesen werden
- Die Installation zeigt, dass sie arbeitet, und nennt bei einem Fehler den Grund
- monk stürzt nicht mehr ab, wenn ein Agent wie Hermes Pakete eines anderen Python mitgibt (`PYTHONPATH`)
- Verlinkte Ordner im Projekt werden mitgelesen
- Arbeitet schon ein anderer Lauf im Ordner, nennt monk seine Nummer, wie lange er läuft und wie man ihn beendet
- Texttafeln und Werbebilder zwischen den Clips nimmt monk nur noch auf Wunsch
- Szenen mit weichem Rand gehen auch bei sehr kleinem Bild

## 0.2.0 (24. Dezember 2026)

**Neu**

- `monk aufraeumen` schafft Platz und löscht alte Fassungen
- Formate 4:5, 21:9 und 4:3, dazu 24, 25, 30, 50 und 60 Bilder je Sekunde
- „Musik am Ende leiser“, „am Anfang ohne Musik“
- „Kein Obst mehr“, „ohne Stuttgart“: monk findet die Szenen selbst und tauscht nur sie
- Logo einblenden („mit Logo unten links“), eigene Schrift (`--schrift`), Titel größer, kleiner, oben, in die Mitte, unten
- „Am Anfang heller“ und „am Ende schwarzweiß“ gelten schon im ersten Auftrag, und nur für diese Szene
- `monk saetze` zeigt, was monk nicht verstanden hat. Die Liste bleibt auf dem Rechner
- Handyseite: Dateien, Fassungen und Projekte löschen, umbenennen, Uploads abbrechen, Fotos ansehen, Format wählen
- Beim Tempo gehen korrigierte Timelines (`monk regel --ja`) vor Noten, der Auftrag geht vor beidem
- Unter Mac und Windows sagt monk klar, dass es nur für Linux gemacht ist
- `monk doktor` prüft FFmpeg, Grafikchip, freien Platz und den KI-Server

**Behoben**

- Absturz, wenn beim allerersten Start zwei Projekte zugleich liefen. Danach stürzte auch jeder weitere Lauf ab
- Viele Alltagssätze werden richtig verstanden. Was nicht geht, sagt monk, statt still etwas anderes zu tun
- Gleiche Dateinamen in zwei Ordnern werden nicht mehr verwechselt
- Lesende Befehle wie `monk zeig` gehen auch, während monk rechnet
- Ein hängendes Netzlaufwerk blockiert monk nicht mehr
- `mach --nur-plan` zeigt jetzt alle Hinweise
- Dateinamen in alter Kodierung meldet monk wieder, statt sie still auszulassen
- Lange Musik braucht deutlich weniger Arbeitsspeicher

## 0.1.0 (23. Dezember 2026)

Erste Fassung: Ordner, Musik und ein Satz ergeben ein fertiges Video. Gespräch, Handyseite, Suche, Looks, Gedächtnis.
