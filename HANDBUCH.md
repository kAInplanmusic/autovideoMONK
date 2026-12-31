# Handbuch

Alles, was monk kann, im Einzelnen. Neu hier? Fang mit der [README](README.md) an.

- [Vier Wörter, die immer wieder vorkommen](#vier-wörter-die-immer-wieder-vorkommen)
- [Einrichten, genauer](#einrichten-genauer)
- [Im Gespräch](#im-gespräch)
- [Benutzen](#benutzen)
- [Der Regisseur](#der-regisseur)
- [Dein Text führt Regie](#dein-text-führt-regie)
- [Jemand spricht: Pausen, Ähms und Versprecher heraus](#jemand-spricht-pausen-ähms-und-versprecher-heraus)
- [Mehrere Kameras](#mehrere-kameras)
- [Vom Handy aus](#vom-handy-aus)
- [Material finden](#material-finden)
- [Mehr aus einer Szene machen](#mehr-aus-einer-szene-machen)
- [Personen und Tiere beim Namen](#personen-und-tiere-beim-namen)
- [Look, Übergänge, Effekte](#look-übergänge-effekte)
- [Es lernt dich kennen](#es-lernt-dich-kennen)
- [Es vergisst nichts](#es-vergisst-nichts)
- [Es sieht neues Rohmaterial von selbst an](#es-sieht-neues-rohmaterial-von-selbst-an)
- [Es hält sich selbst aktuell](#es-hält-sich-selbst-aktuell)
- [Material sichern und prüfen](#material-sichern-und-prüfen)
- [Mit einem Agenten](#mit-einem-agenten)
- [KI-Server anschließen (freiwillig)](#ki-server-anschließen-freiwillig)
- [Wie es arbeitet](#wie-es-arbeitet)
- [Grenzen](#grenzen)

## Vier Wörter, die immer wieder vorkommen

| Wort | Heißt |
|---|---|
| **Fassung** | ein Stand deines Videos. Jede Änderung ergibt eine neue, die alten bleiben. Schalter: `--fassung 2` |
| **Vorschau** | die ganze Fassung mit denselben Schnitten und demselben Ton, nur klein: 640 Bildpunkte an der langen Seite, mit Szenennummer und Zeit. Zum schnellen Ansehen |
| **Variante** | eine von mehreren Fassungen, die monk dir zum Aussuchen nebeneinander baut |
| **Look** | die fertige Farbstimmung eines Videos. Schalter: `--look vhs` |

## Einrichten, genauer

Der übliche Weg steht in der [README](README.md#alle-wichtigen-befehle). `monk doktor` prüft die Einrichtung, den freien Platz und ob der KI-Server antwortet.

**Auf eine externe Platte:** genauso, nur vorher in den Ordner auf der Platte wechseln. Das Bildmodell landet dann auch dort. Auf exFAT kommt nur die Python-Umgebung in den Benutzerordner. Platte umgezogen? `bash install.sh` noch einmal, die Sichtung bleibt erhalten.

**Wieder entfernen:** `bash install.sh --weg` im Ordner autovideoMONK. Das nimmt den Befehl, das Startsymbol, die Verknüpfungen für Agenten, alles, was von selbst startet, und die Modelle weg. Deine Videos und Fassungen bleiben, ebenso das Gelernte mit Tagebuch und Schlüsseln in `~/.config/autovideomonk`. Soll auch das weg, lösch diesen Ordner. Hast du monk in Hermes oder einem anderen Agenten angemeldet, melde es dort ab.

## Im Gespräch

`monk` oder `monk start ORDNER`, oder autovideoMONK im Startmenü. Den Ordner kannst du ins Fenster ziehen.

- Es fragt nur, was noch offen ist. Enter nimmt den Vorschlag, `egal` überlässt es monk, `los` beendet die Fragen.
- Rede normal, auch diktiert: „dreißig Sekunden“, „eins“, „brauch ich nicht“, „ok, aber hochkant“.
- **Nach der Vorschau** einfach sagen: `45 Sekunden lang`, `hochkant`, `in 4:5`, `andere Musik`, `ohne Musik`, `Titel Neubau`, `Titel größer`, `Titel unten`, `Titel weg`, `mit Logo unten rechts`, `in 4K`, `im Camcorder-Look`, `tausche Szene 3 und 5`, `Szene 5 an den Anfang`, `chronologisch`, `kein Obst mehr`, `ohne Stuttgart`, `am Ende mehr Marschkapelle`. `Warum Szene 5?` erklärt, was für die Stelle sprach, `zeig mir die Looks` zeigt alle Looks an deinem Bild. Bei „kein Obst mehr“ findet monk die Szenen selbst und tauscht nur sie. „Szene 4 raus“ kürzt das Video, „Szene 4 austauschen“ nimmt ein anderes Bild in gleicher Länge. `Szene 4 länger`, `Szene 4 zwei Sekunden lang` rastet auf den Takt ein, der Rest rückt nach.
- Danach sagt monk in einem Satz, was neu ist und was gleich blieb. Szenennummer und Zeit stehen oben links in der Vorschau.
- `zurück` stellt die vorige Frage neu, bei der Vorschau holt es die vorige Fassung zurück.
- `was ist ein Match Cut` schlägt nach, `stand` zeigt, was bisher feststeht, `ende` hört auf. Antworten werden laufend gesichert.
- Findet es eine Szene nicht oder versteht es dich nicht, fragt es nach, statt zu raten.
- Am Ende fragt es nach deiner Note. Daraus lernt es.

Ohne Sprachmodell sind es feste Fragen mit Vorschlägen aus deinem Material. Mit FreeLLMAPI (siehe unten) wird ein freies Gespräch daraus. Fällt der Server aus, geht es mit den festen Fragen weiter. `--gefuehrt` erzwingt sie.

## Benutzen

1. Einen Ordner anlegen, Videos und einen Song hineinlegen. Unterordner sind erlaubt.
2. `monk mach ORDNER "dein Wunsch"`. Alternativ den Wunsch in `auftrag.txt` in den Ordner schreiben.
3. Das Video liegt in `ORDNER/autovideomonk/fertig/`. Deine Originale werden nie verändert.

| Du willst | Befehl |
|---|---|
| Schnell probieren | `monk mach ORDNER "..." --vorschau` |
| Szene einfügen | `monk aendere ORDNER "nach Szene 3 noch eine Szene mit der Drehbank"` |
| Szene entfernen oder ersetzen | `monk aendere ORDNER "Szene 7 raus, statt Szene 3 die Drehbank"` |
| Erklären lassen, warum eine Szene drin ist | `monk warum ORDNER 5` |
| Alle Looks am eigenen Bild sehen | `monk looks ORDNER` |
| Aus einem Look oder Bild eine Farbtabelle machen | `monk looks ORDNER --lut super8`, `--lut vorbild.jpg` |
| Drei Varianten sehen und wählen | `monk varianten ORDNER "30 Sekunden, am Ende das fertige Teil"` |
| Kapitel für längere Videos | „Kapitel: Anfahrt, Werkstatt, Fest, 3 Minuten“, danach „Kapitel 2 heißt Montage“, „Kapitel 2 länger“, „Kapitel 3 vor Kapitel 1“. Die Zeiten für YouTube liegen als Textdatei neben dem fertigen Video |
| Tempo über das Video verteilen | „mit Spannungsbogen“, „Höhepunkt in der Mitte“, „Tempo in Wellen“, „ruhig ausklingen lassen“ |
| Verrauschte oder kleine Aufnahmen | „Material verbessern“ |
| Video für die eigene Seite | „für die Webseite“ oder `monk render ORDNER --ziel web` |
| Szene länger oder kürzer | `monk aendere ORDNER "Szene 4 länger, Szene 6 eine Sekunde kürzer"` |
| Genau diese Stelle einsetzen | `monk aendere ORDNER --setze 3 clip.mp4@12.5` |
| Tempo ändern | `monk aendere ORDNER "Anfang ruhiger"` |
| Letzten Stand in voller Größe | `monk render ORDNER` |
| Sehen, was im Material steckt | `monk zeig ORDNER` |
| Eine Stelle finden | `monk suche ORDNER "Funken beim Schweißen"` |
| Platz schaffen | `monk aufraeumen ORDNER` |
| Alte Fassungen löschen | `monk aufraeumen ORDNER --behalte 3` oder `--fassung 2 4` |

Die Szenennummern stehen auf dem Kontaktbogen in `autovideomonk/boegen/`. Nach jeder Änderung liegt dort auch `vergleich_vNNN.jpg`: vorher und nachher nebeneinander, nur die Szenen, die jetzt anders aussehen.

`monk aufraeumen` zeigt erst, was wegkann, und löscht nach deinem Ja. Deine Originale, Erzeugtes (`KI_...`), Beschreibungen und Mitschriften bleiben immer. Mit `--alles` geht auch weg, was monk sich über dein Material gemerkt hat. Dann sieht es alles neu an, das dauert.

**Logo und Schrift:** Leg `logo.png` in den Projektordner und sag `mit Logo` oder `Logo unten links`. Eine eigene Schriftdatei nimmst du mit `--schrift meine.ttf`.

**Was der Wunsch versteht:** Länge ("60 Sekunden", "1:30"), Format ("hochkant", "Reel", "16:9", "4:5", "21:9"), Bilder je Sekunde ("mit 60 fps"), Reihenfolge ("am Anfang", "dann", "am Ende"), Ausschlüsse ("keine Gesichter"), Tempo ("ruhig", "schnelle Schnitte"), Übergänge ("weiche Übergänge"), Ton ("mit Originalton"), "chronologisch", Titel und Abspann in Anführungszeichen. Deutsch, Englisch und gemischt ("start with the stencil, 30 seconds, hochkant"). Alles geht auch als fester Schalter: `monk mach --help`.

**Fachwörter und eigene Namen:** monk kennt über 1200 Begriffe auf Deutsch und Englisch: Tätowieren, Werkstatt, Musik, Filmen, Gefühle und Alltag. Aus „Zukunft“ wird die Straße zum Horizont, aus „Matrize“ das Stencil. Namen bringst du ihm selbst bei, sie bleiben auf deinem Rechner:

```bash
monk lexikon stencil                                   # wonach monk dann sucht
monk lexikon "Bello" "brauner Hund mit weißer Pfote"   # danach geht: "am Anfang Bello"
monk lexikon --weg Bello                               # wieder vergessen
```

## Der Regisseur

Bevor monk schneidet, plant es das Video als Ganzes: Welche Themen gibt es, was gehört zusammen, womit fängt es an, worauf läuft es zu? Der Ablauf steht danach in der Ausgabe, etwa `Ablauf: Hof (2), Kühe (4), Ernte (5)`.

- **Themen:** Ähnliche Bilder kommen zusammen, statt durcheinander. Zeigt alles dasselbe, erfindet monk keine Themen.
- **Bildgröße:** weit, halbnah und nah im Wechsel. Am Anfang ein Überblick, am Ende etwas Ruhiges, nie zwei fast gleiche Bilder hintereinander. Halbnah und nah verwechselt das Bildmodell manchmal.
- **Höhepunkt:** Sag „der Höhepunkt ist das fertige Teil“. Er kommt dort, wo die Musik loslegt, am liebsten im Refrain, und vorher möglichst nicht. Ist er mit mindestens etwa dreimal so vielen Bildern gefilmt, wie das Video hat, läuft er in Zeitlupe. Zurück: „Szene 7 ohne Zeitlupe“.
- **Auf den Schlag:** Hat eine Szene einen klaren Moment, legt monk ihn auf einen Schlag der Musik. Bei ruhigen Bildern ohne solchen Moment bleibt alles, wie es ist.
- **Personen:** Kennt monk jemanden ([Personen und Tiere](#personen-und-tiere-beim-namen)), achtet es darauf, dass er vorkommt.

Was du verlangst, geht immer vor. Kapitel und Reihenfolgen wie „nach Aufnahmezeit“ bleiben, wie du sie willst.

Wer plant, hängt davon ab, was da ist:

| Weg | So geht es | Was den Rechner verlässt |
|---|---|---|
| Eingebaut | von selbst, ohne KI | nichts |
| KI-Server, DeepSeek oder ein eigenes Modell | von selbst, sobald eingerichtet: `monk ki --einrichten --anbieter deepseek`. Abschalten: `--regisseur eingebaut` | Text: dein Auftrag und je Szene ein paar Stichworte. Keine Bilder, kein Ton, keine Orte, keine Namen, außer du schreibst sie in den Auftrag |
| Über einen Agenten oder irgendeinen Chat | siehe unten | nur, was du selbst dort einfügst |

```bash
monk ablauf ORDNER "60 Sekunden, der Höhepunkt ist das fertige Teil"        # schreibt die Frage nach autovideomonk/ablauf/frage.txt
monk mach ORDNER "60 Sekunden, der Höhepunkt ist das fertige Teil" --ablauf antwort.txt --vorschau
```

Den Text aus `frage.txt` gibst du in den Chat, die Antwort speicherst du als `antwort.txt`. Unbrauchbare Antworten erkennt monk und plant dann selbst.

Ein Sprachmodell auf dem eigenen Prozessor geht auch, braucht aber Geduld: rund vier Minuten mit einem Modell mittlerer Größe (8 Milliarden Werte, vier Kerne). Kleinere antworten oft unbrauchbar.

## Dein Text führt Regie

Leg einen Text in den Ordner: Sprechertext, Drehbuch oder Regieanweisungen, als `.txt`, `.md`, `.docx` oder `.pdf`.

```bash
monk drehbuch ORDNER --liste                # zeigt zu jedem Satz das Bild: da, unsicher oder fehlt. Geht auch ganz ohne Videos
monk drehbuch ORDNER --vorschau             # baut das Video: zu jedem Satz das passende Bild
```

- Im Gespräch reicht: `Nimm filmtext.txt als Drehbuch, hochkant`.
- **Deine Stimme:** Leg die Aufnahme als `sprecher.mp3` dazu. Dann sitzt jeder Schnitt auf dem gesprochenen Satz (braucht `bash install.sh --sprache`, sonst nur ungefähr). Ohne Aufnahme schätzt monk die Länge und schreibt den Text ins Bild.
- **Was zu sehen sein soll,** schreibst du in eckigen Klammern dazu: `[Nadel in Nahaufnahme, Zeitlupe]`. Es gilt ab dort bis zur nächsten Klammer oder zum nächsten Absatz. `Regie: ruhig, warmer Look` ganz oben gilt fürs ganze Video.
- **Namen** kennt monk nicht. Sag einmal, wie sie aussehen: `monk lexikon "Bello" "brauner Hund mit weißer Pfote"`.
- Was fehlt, steht als Drehliste in `autovideomonk/drehliste.csv`. Dort wählt monk frei und sagt es.
- Danach geht „Szene 3 austauschen“ wie immer. Die Länge gibt der Text vor.

Bei Gefühlen und Gedanken sucht monk ein Sinnbild, bei „Zukunft“ etwa einen Sonnenaufgang. Mit `--ki` fragt es ein Sprachmodell nach Bildideen, dann verlässt der Text den Rechner.

## Jemand spricht: Pausen, Ähms und Versprecher heraus

```bash
bash install.sh --sprache                   # einmal, lädt Whisper (rund 1,6 GB beim ersten Zuhören)
monk rede ORDNER --text                     # zeigt jeden Satz mit Nummer und was wegfiele
monk rede ORDNER --vorschau --untertitel    # schneidet lange Pausen, Ähms und doppelte Anläufe heraus
monk mach ORDNER "Sprechvideo, hochkant, mit Untertiteln" --vorschau   # dasselbe als Satz
monk aendere ORDNER "Satz 3 raus, Satz 5 wieder rein" --vorschau       # Look, Titel und Musik bleiben
```

**Es verhört sich oft?** `monk mitschreiben ORDNER --genau` holt das größere Modell (1,6 GB, braucht gut 2 GB Arbeitsspeicher) und schreibt alles neu mit. Es gilt danach für jedes Projekt. Neue Installationen haben es schon.

Von mehreren Anläufen bleibt der letzte vollständige. Sätze wählst du mit `--raus 3,5-7`, `--nur 1,4-6`, `--rein 3`. Mit `--skript text.txt` sucht monk zu jeder Zeile den besten Anlauf und nennt, was nie gesagt wurde. `--naeher` geht bei jedem zweiten Stück etwas näher heran, das verdeckt die Sprünge. `--musik NAME` legt leise Musik darunter. Der Ton bleibt auf deinem Rechner.

## Mehrere Kameras

```bash
monk kameras ORDNER --vorschau              # findet über den Ton, was zusammengehört
monk kameras ORDNER --ton song.wav          # Playback: alle Takes auf den Song legen
monk mach ORDNER "zwei Kameras, hochkant, Titel Live" --vorschau       # dasselbe als Satz
monk aendere ORDNER "Szene 3 austauschen"   # an dieser Stelle die andere Kamera
```

Bei Musik wechselt monk auf den Takt, bei Gesprächen in Sprechpausen, mit `--sprecher` zur Kamera beim lautesten Mikrofon. Was vom Ton her nicht dazugehört, bleibt draußen und wird genannt. Kameras ohne Ton gehen nicht.

**Verwackelt oder verrauscht?** Sag `Wackler raus`, `Szene 3 beruhigen` oder `Ton entrauschen`. Beruhigen schneidet einen schmalen Rand ab.

## Vom Handy aus

```bash
monk app --ordner ~/Videos --tailscale      # Adresse und Zugangscode stehen im Terminal
```

Im Browser legst du Projekte an, lädst Videos, Fotos und Musik hoch, durchsuchst und siehst dein Material an, redest mit monk, vergleichst Fassungen, renderst und lädst herunter. Im Schnitt tippst du auf eine Szene: raus, länger, kürzer, Zeitlupe, anderes Bild. „Look aussuchen“ zeigt sie in allen Looks. „Anderes Bild suchen“ zeigt Fundstellen, „Hier einsetzen“ übernimmt eine davon.

**Tailscale** verbindet deine eigenen Geräte verschlüsselt miteinander. Es ist ein fremder Dienst: Du brauchst dort ein Konto und die App auf Rechner und Handy. Der Anbieter weiß, welche Geräte du verbindest, deine Videos kann er nicht lesen. Ohne Tailscale geht monk trotzdem, nur eben nicht vom Handy.

- Sprechvideo: Tippe bei der ersten Frage auf „Sprechvideo: Pausen und Ähms raus“ (dafür einmal `bash install.sh --sprache`). Unter „Schnitt“ steht dann jeder Satz mit Haken. Haken weg, „Neu schneiden“, fertig.
- Mehrere Kameras: Tippe auf „Mehrere Kameras zusammenschneiden“. Unter „Schnitt“ wählst du je Szene die Kamera.
- Unter „Material“ löschst du Dateien, die vom Handy kamen, benennst das Projekt um oder löschst es ganz. Was du am Rechner in den Ordner gelegt hast, rührt die Seite nie an. Im „Schnitt“ löschst du einzelne Fassungen.
- Ohne `--tailscale` ist die Seite nur auf dem Rechner selbst erreichbar. Mit https: `tailscale serve --bg 8420`.
- Code zeigen: `monk app --code`. Beim Einschalten von selbst starten: `monk app --dienst`.
- Handy verloren oder verliehen? „Alle Geräte abmelden“ auf der Seite mit den Projekten. Einen neuen Code gibt es mit `monk app --neuer-code`, das wirkt sofort.
- Jeder Unterordner des Hauptordners ist ein Projekt. Die Seite sieht nur diesen Ordner.

## Material finden

```bash
monk suche ORDNER "Auto aus Schwäbisch Gmünd"
monk suche ORDNER "verwackelt vom Sonntag"
monk bibliothek "rote Autos"                # in allen Projekten
```

monk liest Aufnahmezeit, Ort und Kamera aus den Dateien und misst Farben, Licht und Bewegung. Das geht auch im Auftrag: „nur vom Samstag“, „nur aus Stuttgart“, „am Ende die Frau vom Sonntag“, „mit Fotos“. Ist eine Zeit nur geschätzt, steht „unsicher“ dabei. Dieselbe Einstellung mehrmals gefilmt? monk nimmt die schärfste und zeigt nie zwei davon nebeneinander.

Ortsnamen kommen aus einer mitgelieferten Liste (GeoNames, CC BY 4.0). Koordinaten verlassen den Rechner nicht.

**Formate:** alles, was FFmpeg lesen kann, zum Beispiel H.264, HEVC, AV1, VP9, ProRes, DNxHD, MJPEG, MPEG-2, WMV in MOV, MP4, MKV, MXF, AVI. Fotos: JPG, PNG, HEIC und weitere. Nicht lesbar sind Kamera-Rohdaten, für die FFmpeg nichts hat (z. B. Blackmagic RAW). monk sagt dann, was los ist.

## Mehr aus einer Szene machen

Alles geht mit `monk aendere` oder im Gespräch. Was keine Szenennummer braucht, geht auch schon im ersten Satz. Die Nummern stehen in der Vorschau.

| Du willst | Sag zum Beispiel |
|---|---|
| Name im Bild | „Szene 3 Name: Erika Beispiel, Tätowiererin“, zurück mit „Namen weg“ |
| Vorher und nachher | „Szene 3 und 5 nebeneinander“, „am Ende links die leere Wand, rechts die fertige“ |
| Kleines Bild in der Ecke | „Szene 2 Bild im Bild mit Szene 6“ |
| Viele Bilder zugleich | „Szene 6 als Mosaik“, „mit 9 Bildern“ |
| Greenscreen ersetzen | „ersetze den grünen Hintergrund durch das Meer“, oder `strand.jpg`, oder „schwarz“ |
| Farben wie auf einem Foto | „Farben wie vorbild.jpg“, „Farben wie in Szene 4“ |
| Geräusche auf den Schnitten | „mit Geräuschen auf den Schnitten“, „Klick auf jedem Schnitt“. Eigene Klänge: Unterordner „Geräusche“ |
| Untertitel für Reels | „Untertitel Wort für Wort“ |
| Ein Untertitel ist falsch | „Im Untertitel Fräse statt Fräße“ oder „Untertitel 3: So ist es richtig“. Am Handy: im Schnitt unter „Untertitel verbessern“ |
| Lied mit echtem Schluss | „Musik passend kürzen“ |
| Ruhige Bilder | „nur feste Einstellungen“, „keine Zooms“, „am Anfang ein Schwenk“ |

Im Hochformat läuft der Ausschnitt von selbst mit, wenn jemand sonst aus dem Bild gehen würde.

## Personen und Tiere beim Namen

Leg je Name einen Ordner mit 8 bis 15 verschiedenen Bildern an, dann alle in einem Zug:

```
Beispiele/
  Erika/   1.jpg 2.jpg ...
  Bello/   1.jpg 2.jpg ...
```

```bash
monk personen lerne Beispiele      # lernt alle
monk personen zeige ORDNER         # wer ist in welchem Video
monk personen vergiss Erika
```

Danach geht „am Anfang Erika“, „am Ende Erika und Waldemar“ oder „ohne Bello“. Von hinten, sehr klein oder verdeckt wird niemand erkannt.

- **Menschen** erkennt monk am Gesicht. **Tiere** haben kein Gesicht, das sich so messen lässt. Bei ihnen vergleicht das Bildmodell das ganze Tier, deshalb kann monk zwei ähnliche Hunde verwechseln.
- **Frag die Leute vorher.** Messwerte von Gesichtern sind besonders geschützte Daten. monk merkt sich nur diese Messwerte, keine Bilder, und sie bleiben auf deinem Rechner. `monk personen vergiss Erika` löscht sie. Filmst du für Kunden, lass dir das Ja schriftlich geben.

**Keine Gesichter:** Sag „ohne Gesichter“ oder nach der Vorschau „keine Gesichter mehr“. Dafür einmal `monk personen laden`. monk tauscht die Szenen und sagt, ob es noch eins gefunden hat. Ganz kleine oder abgewandte kann es übersehen, sieh das Video also vor dem Veröffentlichen an.

## Look, Übergänge, Effekte

Ein **Look** ist die fertige Farbstimmung eines Videos, oft mit passendem Tempo und passenden Übergängen. Eine **Handschrift** (`--regie`) ändert vor allem, wie geschnitten wird, angelehnt an bekannte Regisseure.

Alles geht im Satz ("im VHS-Look", "mit Light Leaks", "die Maschine in Zeitlupe") oder als Schalter:

```bash
monk mach ORDNER "..." --look cinematic --uebergang reissschwenk
monk aendere ORDNER --effekt 5 zeitlupe --filter korn:0.3 --uebergang 8 lichteinfall
monk mach ORDNER "..." --regie tarkowski        # Schnitt-Handschrift
monk render ORDNER --ziel youtube               # social, klein, web, h265, av1, prores, archiv
monk katalog                                    # alle Begriffe, z. B. "monk katalog Übergang" oder "monk katalog Zukunft"
```

**Zu brav?** Sag es einfach, im Auftrag oder nach der Vorschau:

| Satz | Was passiert |
|---|---|
| „mehr Effekte“ | Zeitlupe, Tempowechsel, Standbild oder Blitz an Szenen, zu denen es passt |
| „mehr individuelle Schnitte“ | verschiedene Übergänge statt immer gleicher Schnitte, bei ruhigen Videos weiche |
| „es fehlt der Wow-Moment“ | ein Höhepunkt mit kurzer Stille davor, tiefem Schlag und Zeitlupe oder Blitz. Besser noch: „der Höhepunkt ist das fertige Teil“ |
| „weniger Effekte“ | nimmt alles davon zurück |

Noch einmal gesagt heißt noch mehr, höchstens dreimal. Echte Zeitlupe braucht Aufnahmen mit mindestens doppelt so vielen Bildern je Sekunde wie das fertige Video. Was du selbst festgelegt hast, bleibt. Im Sprechvideo und bei mehreren Kameras geht es nicht, weil dort der Ton durchläuft.

**Stimmung:** „traurig“ und „düster“ machen das Bild blass und kühl und den Schnitt ruhig.

**Film und Kamera:** `--look portraetfilm`, `diafilm`, `kinofilm_tag`, `kinofilm_kunstlicht`, `koernig_sw`, `digicam`, `camcorder`, `film16mm`, `sofortbild`. Das sind Annäherungen aus eigenen Farbkurven, keine Nachbauten bestimmter Marken.

**iPhone-Videos** gehen direkt: MOV mit HEVC oder ProRes, HDR, hochkant, schwankende Bildrate. HDR wird in normale Farben umgerechnet.

- *Slo-Mo:* Bring das Original auf den Rechner (USB, AirDrop oder „Unbearbeitetes Original exportieren“). Per Messenger verschickte Fassungen sind schon fertig verlangsamt und haben nur noch 30 Bilder je Sekunde.
- *Zeitraffer:* Ist ein normales Video ohne Ton. Eigene Clips macht monk mit „Szene 3 als Zeitraffer“ viermal so schnell.
- *Fotos (auch HEIC):* mit „mit Fotos“ im Auftrag. Sie bekommen eine langsame Bewegung.

**Korn** steckt nur in Looks, die davon leben (16 mm, Super 8, VHS, körniges Schwarzweiß, Kinofilm). `ohne Korn` nimmt es überall heraus. Es macht Dateien groß, weil jedes Bild ein neues Zufallsmuster hat, das sich nicht zusammenfassen lässt.

**Was zählt beim fertigen Video?** Vorgabe ist beste Qualität. Am Ende des Gesprächs fragt monk, was dir diesmal wichtig ist, oder du sagst es vorher: „beste Qualität“, „ausgewogen“, „kleine Datei“, „zum Verschicken“, „muss schnell gehen“.

| Wahl | Schalter | 15 s Full HD | mit starkem Korn |
|---|---|---|---|
| Beste Qualität | `--ziel qualitaet` | 33 MB | 403 MB |
| Ausgewogen | `--ziel ausgewogen` | 16 MB | 39 MB |
| Kleine Datei | `--ziel klein` | 5 MB | 6 MB |
| Schnell fertig | `--ziel schnell` | 12 MB | 49 MB |

Deine eigene Vorgabe setzt du mit `MONK_AUSGABE=ausgewogen` in `~/.config/autovideomonk/einstellungen.env`. Weitere Ziele: `youtube`, `social`, `web`, `h265`, `av1`, `prores`, `archiv`.

**4K:** `--aufloesung 4k`, auch nach der Vorschau mit `monk render ORDNER --aufloesung 4k`. Lohnt nur mit 4K-Material. Gemessen ohne Grafikkarte auf zwei Kernen: 10 Sekunden 4K in 89 Sekunden. Ein Grafikchip beschleunigt nur die Vorschau, wenn er den Probelauf besteht.

**Lautheit:** Jedes Video wird so laut wie auf den großen Plattformen üblich (−14 LUFS), auch bei `prores` und `archiv`. Willst du den Ton woanders mischen, nimm die Timeline aus `autovideomonk/export/`.

**Musik:** `--musik "A + B"` oder `--musik alle` für mehrere Songs, `--ohne-musik` für reinen Originalton.

**Lautstärke:** „Musik leiser“, „Originalton lauter“, im Auftrag oder nach der Vorschau. Auch nur an einer Stelle: „Musik am Ende leiser“, „am Anfang ohne Musik“. Anfang und Ende sind je ein Fünftel des Videos, höchstens 10 Sekunden. „Meine Stimme ist zu penetrant“ macht sie leiser und weicher, „Stimme sanfter“ nur weicher. Pausen, in denen nur die Musik spielt, kann monk nicht einbauen.

**Zeitlupe:** Clips ab 95 Bildern je Sekunde ergeben echte, weiche Zeitlupe. `monk zeig` nennt sie. Clips, die das Handy schon verlangsamt gespeichert hat, laufen so, wie sie sind, ohne ihren gedehnten Ton. Bei Android und Sony steht das in der Datei, beim iPhone nicht.

Der Katalog sagt zu jedem Begriff ehrlich: automatisch, auf Wunsch, Wissen für den Dreh, Zukunft, nicht umsetzbar oder Unsinn.

## Es lernt dich kennen

```bash
monk bewerte ORDNER 4 "Tempo super, Übergänge nerven"
monk vorbild ~/lieblingsvideo.mp4 "schneller Einstieg, tolle Farben" --art reel
monk merke "Motiv in den ersten zwei Sekunden zeigen" --art reel
monk gedaechtnis        # was sich bei welcher Videoart bewährt hat
```

- Für jede Videoart (Zweck, Format, Länge) führt monk eine Liste: Welches Tempo, welcher Einstieg, Übergang, Look und Spannungsbogen kam wie gut an?
- Beim nächsten Video nimmt es das Bewährte und probiert **höchstens eine** Sache neu. Es sagt vorher, welche. `--sicher` schaltet Versuche ab.
- Was du ausdrücklich verlangst, geht immer vor. Auch Änderungen mit `monk aendere` zählen als Hinweis.
- Nach `monk varianten` lernt es aus deiner Wahl: Es zählt die Fassung, die du mit `monk render ORDNER --fassung NR` oder am Handy in voller Qualität rechnen lässt. Nach zweimal gleich macht monk es bei Videos derselben Art von selbst so.
- **Ein Ordner voller Vorbilder:** siehe unten.
- Vorbilder sind Dateien auf deinem Rechner, die du nutzen darfst. Gespeichert werden nur Messwerte, nie das Video. Einen Downloader gibt es bewusst nicht.
- Eine Note zählt nur für das, was du nennst, änderst oder ausdrücklich wünschst.
- **Ab wann gilt etwas?** Jede Note und jede Wahl ist ein Beleg. monk übernimmt etwas, sobald genug dafür spricht, das kann schon nach ein oder zwei klaren Belegen sein. Es sagt dann „erster Eindruck“ dazu. „Bewährt“ sagt es erst ab drei. Aus wenigen Videos lernt es also auch Zufälle. Stört dich etwas, sag es: Was du verlangst, geht vor.
- `monk gedaechtnis` zeigt alles mit Nummer, `--loesche NR` entfernt einen Eintrag. Lesbar auch in `~/.config/autovideomonk/gedaechtnis.md`.

### Ein Ordner voller Vorbilder

```
Vorbilder/
  Werkstatt/
    funken.mp4
    funken.txt              Tempo super, Farben nicht übernehmen
    [Einstieg] messe.mp4    zählt vor allem für den Einstieg
    links.txt               je Zeile ein Link und was daran gut ist
```

```bash
monk vorbild ~/Vorbilder                        # liest alles Neue, was es schon kennt, überspringt es
monk mach ORDNER "30 Sekunden im Stil Werkstatt" --vorschau
```

- **Der Unterordner ist die Stilrichtung.** Danach geht „im Stil Werkstatt“ in jedem Auftrag und im Gespräch.
- **Die Notiz** sagt, was zählt und was nicht. „ab 0:20 bis 1:10“ oder „erste 30 Sekunden“ nimmt nur diesen Teil. Ohne Notiz zählt ein Video nur wenig.
- **Gelernt werden** Tempo, Einstieg, Übergänge, Look, Spannungsbogen und wie oft auf dem Schlag geschnitten wird. Bildinhalt, Schrift und Kamerafahrten nicht.
- **Links** öffnet monk nicht. Von ihnen bleibt deine Notiz als Merksatz.
- Nach dem Schnitt sagt monk, wie nah es dran ist: „Deine Vorbilder schneiden im Mittel alle 1,4 s, dieses Video alle 2,1 s.“
- Heißt der Ordner `Vorbilder` und liegt in deinem Hauptordner, liest `monk sichten HAUPTORDNER` ihn mit.

Zusätzlich lernt `monk lerne ORDNER korrigiert.otio` aus einer Fassung, die du in DaVinci Resolve oder Kdenlive korrigiert hast (`autovideomonk/export/`). Titel und Namen liegen dort nach dem fertigen Video als durchsichtige Filme auf eigenen Spuren, Übergänge als weiche Blende mit einer Marke, welcher gemeint ist. `monk regel` zeigt den Vorschlag, `monk regel --ja` übernimmt ihn.

**Wer gewinnt beim Tempo?** Zuerst das, was du im Auftrag sagst. Dann deine korrigierten Timelines, denn dort hast du selbst geschnitten. Erst danach die Noten. `monk regel --vergiss` schaltet die Timelines wieder ab.

## Es vergisst nichts

```bash
monk erinnere                               # das Neueste
monk erinnere "Drehbank Dezember"           # alle Videos, Wünsche und Noten dazu, aus allen Projekten
monk erinnere --zurueckholen 12             # den alten Schnitt wieder als neueste Fassung
monk gedaechtnis --sichern /media/stick     # alles Gelernte mitnehmen
monk gedaechtnis --holen DATEI.zip          # und zurück
```

- Im Tagebuch steht jede Fassung mit ihrem Schnittplan, jeder Wunsch, jede Note und jeder Merksatz. Alles liegt nur auf deinem Rechner, in `~/.config/autovideomonk/tagebuch.sqlite`.
- An jedem Tag, an dem etwas dazukommt, legt monk eine Sicherung daneben und behält die letzten 14. Geht die Platte kaputt, sind auch sie weg. Sichere deshalb ab und zu auf einen Stick oder verschlüsselt mit [restic](https://restic.net): `monk gedaechtnis --sichern restic:/media/platte/ablage`.
- Deine Videos stecken nicht darin, nur Text und Schnittpläne. Die Videos sicherst du mit `monk archiv`. Schlüssel kommen nie in die Sicherung.

## Es sieht neues Rohmaterial von selbst an

```bash
monk sichten HAUPTORDNER --automatisch an   # jeden Tag von 0 bis 2, 10 bis 12 und 16 bis 18 Uhr
monk sichten HAUPTORDNER --automatisch an --vorschau --wunsch "30 Sekunden, hochkant"   # dazu eine erste Vorschau, wo es noch keine Fassung gibt
monk sichten --stand                        # was wurde angesehen, was ging nicht
monk sichten HAUPTORDNER                    # einmal sofort
```

Im Hauptordner ist jeder Ordner ein Projekt. monk sieht nach, ob Videos dazugekommen sind, und sieht sie fertig an: Szenen, Schärfe, Bewegung, was zu sehen ist. Öffnest du das Projekt später, geht es gleich los. Geschnitten wird nur, wenn du es mit `--vorschau` einschaltest, und deine Dateien bleiben, wie sie sind.

- Die drei Zeiten sind nur eine Vorgabe. Nimm die, zu denen dein Rechner an ist und du ihn nicht brauchst. Andere Zeiten: `--zeiten "22-6"`. Ausschalten: `--automatisch aus`.
- Arbeitest du selbst in einem Projekt, lässt monk es in Ruhe. Fängst du an, während es dort etwas ansieht, hört es sofort auf und macht später weiter.
- Was gerade kopiert wird, kommt erst danach dran. Kaputte Dateien nennt es einmal und versucht es nicht dauernd neu.
- Der Rechner muss an sein und du angemeldet. Am Ende der Zeit darf ein angefangenes Video noch bis zu einer halben Stunde fertig werden.

## Es hält sich selbst aktuell

```bash
monk aktualisieren                          # neuen Stand holen, einrichten, ausprobieren
monk aktualisieren --automatisch an         # ab jetzt jeden Tag von selbst
```

monk baut mit dem neuen Stand erst ein winziges Probevideo. Klappt das nicht, geht es zurück zum alten und sagt warum. Eigene Änderungen am Programm überschreibt es nie, und mitten in einer Arbeit wechselt es nicht. Wann es zuletzt geklappt hat, zeigt `monk doktor`. FFmpeg und Linux aktualisiert weiterhin dein System. Versprechen lässt sich nur das: Ein neuer Stand, der hier nicht läuft, bleibt nicht liegen.

## Material sichern und prüfen

| Du willst | Befehl |
|---|---|
| Speicherkarte geprüft kopieren | `monk sichern /media/karte ~/drehtag1` |
| Projekt archivieren | `monk archiv ORDNER /media/platte/projekt` |
| Wissen, welche Bilder noch fehlen | `monk shotlist ORDNER "am Anfang ..., am Ende ..."` |
| Farben messen | `monk messbild ORDNER --szene 5` |

## Mit einem Agenten

`install.sh` verlinkt den Skill für Hermes (`~/.hermes`), Claude Code (`~/.claude`) und alle, die `~/.agents/skills` lesen, zum Beispiel Codex, Cursor, Deep Code, Gemini CLI und OpenCode. Danach reicht im Terminal-Chat: „Mach aus ~/meinvideo ein Reel mit den besten Funkenszenen.“

**Noch besser mit direktem Anschluss (MCP):** Der Agent bekommt monk als Werkzeugkasten und tippt keine Befehle mehr. Lange Arbeiten laufen weiter, auch wenn er zwischendurch neu startet.

```bash
hermes mcp add monk --command ~/.local/bin/monk --args mcp      # danach in Hermes: /reload mcp
monk mcp --einrichten                                           # dasselbe für Claude Code, Deep Code und andere
```

## KI-Server anschließen (freiwillig)

Ein KI-Server beantwortet, was die eingebauten Regeln nicht können: freies Gespräch, Bilder beurteilen, Stimmen und Bilder erzeugen. monk braucht ihn nicht.

**FreeLLMAPI** ist ein kleines, freies Programm, das du selbst startest, auf diesem oder einem anderen Rechner ([Projektseite](https://github.com/tashfeenahmed/freellmapi)). Es rechnet nichts selbst. Du trägst dort deine Schlüssel für kostenlose KI-Anbieter ein, und es reicht jede Anfrage an einen davon weiter.

```bash
monk ki --einrichten      # findet FreeLLMAPI auf diesem Rechner und fragt nach dem Schlüssel
monk ki --test            # probiert jede Fähigkeit einmal aus
monk ki --einrichten --anbieter nvidia      # NVIDIA NIM direkt, Schlüssel kostenlos auf build.nvidia.com
monk ki --einrichten --anbieter deepseek    # DeepSeek direkt, kostet wenig Geld
```

Du kannst mehrere einrichten. monk fragt zuerst den KI-Server, dann NVIDIA, dann DeepSeek, und nimmt bei leerem Kontingent oder Ausfall die nächste Quelle. NVIDIA erlaubt den kostenlosen Zugang zum Ausprobieren, nicht für den Dauerbetrieb. NVIDIA und DeepSeek können Text und Bildverständnis. Stimme, Bild und Film gehen nur über den KI-Server.

| Dann geht auch | Befehl | Was den Rechner verlässt |
|---|---|---|
| Freies Gespräch, freie Aufträge | `monk`, `monk mach` | Text, Dateinamen, Stichworte, Szenenliste, Noten, Merksätze |
| Ablauf planen | `monk mach` | Auftrag und Stichworte je Szene, siehe [Der Regisseur](#der-regisseur) |
| Bildmodell beurteilt den Schnitt | `monk blick`, `--zweiter-blick` | Standbilder |
| Clips genau beschreiben | `monk beschreibe` | Standbilder |
| Mitschreiben auf dem Server statt hier | `monk mitschreiben --server` | Ton |
| Sätze nach Wunsch aussuchen | `monk rede ORDNER --auswahl "das Wichtigste in 60 Sekunden"` | Text des Gesagten |
| Sprecherstimme | `monk sprich ORDNER "Text"` | Text |
| Bild oder kurzen Film erzeugen | `monk erzeuge ORDNER bild "..."` | Text, mit `--vorlage` ein Standbild |

### Achtung: Wer die Anfragen bekommt

Ohne feste Vorgabe wählt FreeLLMAPI den Anbieter selbst (`auto`). Darunter sind auch Anbieter ohne Schlüssel, zum Beispiel AI Horde. **Dort rechnen Privatleute auf ihren eigenen Rechnern.** Was du schickst, kann also bei Fremden landen: dein Text, bei `monk blick` und `monk beschreibe` auch Standbilder.

Bei Bildern von Kunden, Kindern oder aus deiner Wohnung:

- Schalte diese Anbieter in FreeLLMAPI ab.
- Oder leg ein Modell fest, in `~/.config/autovideomonk/einstellungen.env`: `MONK_LLM_MODEL=NAME`.
- Oder lass diese Befehle weg. Der Schnitt geht auch ohne.

### Gut zu wissen

- Bilder und Ton gehen nur bei diesen Befehlen hinaus, nie von selbst. Tippst du sie selbst ein, legt monk los. Ein Agent wie Hermes braucht vorher deine Erlaubnis, je Projekt: `monk erlaube ORDNER` im Terminal oder am Handy unter „Material“. Zurücknehmen: `monk erlaube ORDNER --weg`. Was hinausging: `monk erinnere Hinausgegangen`. Ein Agent mit eigenem Terminal könnte das mit Absicht umgehen, es schützt vor Versehen.
- **Bilder zwischen zwei Bildern:** `monk zwischen ORDNER clipA@ende clipB@0` rechnet lokal und kostenlos. Ein Filmmodell mit Start- und Endbild bietet FreeLLMAPI derzeit nicht.
- Jeder andere OpenAI-kompatible Server geht auch, zum Beispiel Ollama. Fällt er aus, arbeitet monk mit eingebauten Regeln weiter.
- Welche Modelle man wofür einschaltet: [skill/autovideomonk/references/ki-server.md](skill/autovideomonk/references/ki-server.md)

## Wie es arbeitet

| Schritt | Womit |
|---|---|
| Szenen, Schärfe, Wackeln, Bewegung | PyAV, OpenCV, PySceneDetect |
| Bildinhalt, deutsche Suche | SigLIP 2 (Google) als ONNX |
| Orte | Koordinaten aus der Datei, Ortsliste von GeoNames, liegt bei |
| Gesprochenes | Whisper turbo mit faster-whisper, auf dem Prozessor. Bei weniger als 6 GB Arbeitsspeicher das kleinere Whisper small |
| Schläge, Takteins, Dynamik | librosa |
| Mehrere Kameras | Vergleich der Tonspuren, eigene Rechnung mit NumPy |
| Gesichter (nur wenn du Personen anlernst oder „keine Gesichter“ willst) | YuNet und SFace mit OpenCV |
| Tiere beim Namen | SigLIP 2, Vergleich des ganzen Tiers |
| Themen und Ablauf | Gruppen ähnlicher Bilder mit SigLIP 2, eigene Suche nach der besten Reihenfolge |
| Szenenwahl | Bewertung aus Inhalt, Schärfe, Bewegung passend zur Musik, Abwechslung |
| Ausschnitt, der im Hochformat mitläuft | eigene Bewegungsmessung mit OpenCV |
| Wackeln beruhigen | vid.stab in FFmpeg |
| Rauschen aus dem Ton nehmen | `afftdn` in FFmpeg |
| Greenscreen | `chromakey` in FFmpeg |
| HDR in normale Farben umrechnen | `zscale` und `tonemap` in FFmpeg |
| Bilder zwischen zwei Bildern | Bewegungsberechnung mit OpenCV |
| Looks, Korn, Übergänge | Filter in FFmpeg, eigene Farbkurven |
| Rendern | FFmpeg, jede Szene mit exakter Bildzahl, Ton getrennt gemischt |
| Übergabe an Schnittprogramme | OpenTimelineIO |
| Prüfung | Bildzahl, Tonlänge, Lautheit (−14 LUFS), Schwarzbilder, Schnitt auf Schlag |

Bild und Ton werden nur über Bildnummern verbunden. Dadurch summiert sich kein Versatz auf, egal wie viele Schnitte.

## Grenzen

- Der Regisseur ordnet nach Themen, Bildgröße und Musik. Was die Bilder erzählen, versteht er nicht. Geschichte, Humor und Anschlüsse beurteilt weiterhin ein Mensch.
- Dreivierteltakt erkennt monk nur, wenn das Lied sich klar so anhört, sonst gelten vier Schläge je Takt. Manchmal hört es das Tempo doppelt oder halb so schnell, die Schnitte bleiben aber auf einem Schlag.
- Handschriften und Stile sind Annäherungen im Schnitt. Licht, Kamera und Schauspiel entstehen beim Dreh.
- Das Gedächtnis braucht pro Videoart einige Bewertungen, bevor es besser wird als die Grundeinstellung.
- Songteile wie „Refrain“ kennt es nicht beim Namen. Es merkt, was laut ist und was wiederkommt.
- Reden schneidet es nach Pausen, Füllwörtern und doppelten Anläufen. Nach Sinn wählt nur ein Sprachmodell aus (`monk rede --auswahl`), und das kann danebenliegen.
- Nach einem Text sucht es zu jedem Satz das Bild eines Wortes. Ironie, Andeutungen und Bezüge über mehrere Sätze versteht es nicht, dafür sind die eckigen Klammern da.
- Whisper verhört sich bei Dialekt, Namen und lautem Hintergrund. Sieh dir vor dem Schneiden `monk rede ORDNER --text` an.
- Der erste Durchlauf dauert. Auf zwei Rechenkernen gemessen: eine Minute 4K rund 50 s, eine Minute Full HD rund 22 s, davon jeweils etwa 20 s für das Bildmodell. Danach kommt alles aus dem Zwischenspeicher. monk zeigt Prozent und Restzeit. Kommt minutenlang gar nichts mehr, brich mit Strg+C ab und starte neu, Fertiges bleibt gemerkt.
- Ab einer Stunde Material schaut monk in größeren Abständen hin (zwei Stunden: alle vier Sekunden), damit es nicht ewig dauert. `MONK_GRUENDLICH=1` schaut genauer und braucht viel länger.
- Schnell geht es, weil monk erst grob schaut: Es springt von Vollbild zu Vollbild (Kameras speichern meist eines je Sekunde) und entpackt nur dort alles, wo sich über die Hälfte des Bildes ändert. Bei Dateien mit seltenen Vollbildern nimmt es den gründlichen, langsameren Weg. `MONK_GRUENDLICH=1` erzwingt ihn.
- Greenscreen braucht einen glatten, gleichmäßig beleuchteten Stoff. Jemanden ohne grünen Hintergrund freistellen kann monk nicht.
- Musikrechte klärst du selbst, bevor du etwas veröffentlichst.
