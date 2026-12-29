# autovideoMONK

Ordner mit Videos, Fotos und Musik + ein Satz = ein geschnittenes Video, bis 4K. Läuft auf deinem Rechner, kostenlos, ohne API-Schlüssel und ohne Grafikkarte.

monk erkennt, was auf den Aufnahmen zu sehen ist, sucht passende Stellen aus, schneidet auf den Takt der Musik und mischt den Ton. Das ergibt einen guten Rohschnitt. Danach sagst du, was anders sein soll, bis es passt.

**Du liest das zum ersten Mal?** Fang bei [Dein erstes Video](#dein-erstes-video) an. Alles Weitere steht im [Handbuch](HANDBUCH.md).

## Alle wichtigen Befehle

`ORDNER` ist der Ordner mit deinen Videos, zum Beispiel `~/Videos/Werkstatt`. Deine Originale ändert monk nie.

**Einmal einrichten** (Linux Mint, Ubuntu, Debian)

```bash
sudo apt install ffmpeg python3-venv git
git clone https://github.com/kAInplanmusic/autovideoMONK.git
cd autovideoMONK
bash install.sh                 # einrichten, repariert auch eine kaputte Einrichtung
bash install.sh --sprache       # dazu: Gesprochenes verstehen, für Sprechvideos
monk doktor                     # prüft, ob alles da ist
```

**Video machen**

```bash
monk                                                        # am einfachsten: monk fragt, du antwortest
monk mach ORDNER "30 Sekunden, hochkant" --vorschau         # alles in einem Satz, erst als Vorschau
monk varianten ORDNER "30 Sekunden, hochkant"               # drei Vorschauen zur Auswahl
monk untertitel ORDNER                                      # alle Untertitel mit Nummer, zum Verbessern
monk aendere ORDNER "Szene 3 raus, Titel Neubau" --vorschau # ändern, so oft du willst
monk render ORDNER                                          # die letzte Fassung in voller Größe
monk render ORDNER --fassung 2                              # eine bestimmte Fassung
```

**Besondere Videos**

```bash
monk rede ORDNER --vorschau --untertitel        # Sprechvideo: Pausen, Ähms und Versprecher raus
monk kameras ORDNER --vorschau                  # mehrere Kameras, über den Ton zusammengesetzt
monk drehbuch ORDNER --vorschau                 # Video nach deinem Text
```

**Ansehen und finden**

```bash
monk zeig ORDNER                                # was ist im Material?
monk suche ORDNER "Hände bei der Arbeit"        # eine Stelle finden
monk looks ORDNER                               # alle Looks an deinem Bild
monk warum ORDNER 5                             # warum gerade diese Szene?
monk erinnere "Werkstatt"                       # was habe ich früher gemacht?
```

**Damit es besser wird**

```bash
monk bewerte ORDNER 4 "Tempo super"             # Note 1 bis 5, daraus lernt monk
monk personen lerne BEISPIELE                   # Personen und Tiere, je Name ein Ordner mit Bildern
```

**Im Browser, auch vom Handy**

```bash
monk app --ordner ~/Videos                      # nur an diesem Rechner
monk app --ordner ~/Videos --tailscale          # auch vom Handy
monk app --code                                 # Zugangscode zeigen
monk app --neuer-code                           # neuer Code, alle Geräte müssen sich neu anmelden
```

**Pflegen**

```bash
monk aktualisieren                              # neuesten geprüften Stand holen
monk aufraeumen ORDNER                          # Platz schaffen, fragt vorher
monk archiv ORDNER /media/platte/projekt        # Projekt samt Videos wegsichern
monk gedaechtnis --sichern /media/stick         # alles Gelernte mitnehmen
monk sichten ~/Videos --automatisch an          # neues Material jeden Tag von selbst ansehen
bash install.sh --weg                           # monk entfernen, Videos und Gelerntes bleiben
```

Das sind die wichtigsten. Alle zeigt `monk --help`, mehr zu einem davon `monk mach --help`. Beenden mit Strg+C, Fertiges bleibt gemerkt.

## Was dein Rechner braucht

| | |
|---|---|
| System | Linux Mint, Ubuntu oder Debian. Mac und Windows gehen nicht, vom Handy aus bedienst du monk im Browser |
| Programme | FFmpeg ab 4.4, Python ab 3.10. Auf Mint 21 und Ubuntu 22.04 oder neuer passt beides |
| Arbeitsspeicher | 8 GB sind gut. Gemessen braucht monk selbst bis zu 2,6 GB beim Ansehen, 0,9 GB für ein Video in Full HD und 2,2 GB für 4K |
| Prozessor | jeder mit zwei Kernen oder mehr. Mehr Kerne, weniger warten. Eine Grafikkarte ist nicht nötig |
| Platz | rund 1 GB für die Programme und 750 MB für das Bildmodell. Für Gesprochenes noch einmal rund 500 MB. Dazu Platz für deine Videos |
| Internet | zum Einrichten und beim ersten Video. Danach geht alles ohne |

## Dein erstes Video

1. **Einrichten,** siehe [oben](#alle-wichtigen-befehle). Am Ende sagt monk, ob alles da ist.
2. **Ordner anlegen** und Videos und ein Lied hineinlegen. Unterordner sind erlaubt.
3. **`monk` eintippen,** oder autovideoMONK im Startmenü öffnen. Den Ordner kannst du ins Fenster ziehen. monk schaut sich das Material an und fragt:

```
Ordner Werkstatt: 34 Videos, 1 Musikdatei. Ich schaue sie mir schon mal an.

Was soll das Video werden? Ein Satz reicht.
du> ein Reel über den Bau, am Ende die fertige Maschine

Wie lang soll es sein?
(Enter = 30 Sekunden) du>
```

4. **Vorschau ansehen.** Sie zeigt das ganze Video mit denselben Schnitten und demselben Ton, nur klein (640 Bildpunkte an der langen Seite). Oben links stehen Szenennummer und Zeit.
5. **Sagen, was anders sein soll:** „Szene 4 raus“, „Szene 2 länger“, „andere Musik“, „im VHS-Look“. So oft du willst. Jede Änderung ist eine neue **Fassung**, `zurück` holt die vorige.
6. **In voller Größe rechnen.** Das fertige Video liegt in `ORDNER/autovideomonk/fertig/`.

Beim ersten Mal dauert es, weil monk jede Aufnahme einmal ansieht: rund 22 Sekunden je Minute Full HD, rund 50 Sekunden je Minute 4K, gemessen auf zwei Kernen. Danach ist alles gemerkt.

## Was es kann

| | Im Handbuch |
|---|---|
| Im Gespräch schneiden und ändern | [Im Gespräch](HANDBUCH.md#im-gespräch) |
| Themen erkennen, Ablauf und Höhepunkt planen | [Der Regisseur](HANDBUCH.md#der-regisseur) |
| Ein Video nach deinem Text oder Drehbuch | [Dein Text führt Regie](HANDBUCH.md#dein-text-führt-regie) |
| Sprechvideos von Pausen, Ähms und Versprechern befreien | [Jemand spricht](HANDBUCH.md#jemand-spricht-pausen-ähms-und-versprecher-heraus) |
| Mehrere Kameras zusammenschneiden | [Mehrere Kameras](HANDBUCH.md#mehrere-kameras) |
| Alles vom Handy aus | [Vom Handy aus](HANDBUCH.md#vom-handy-aus) |
| Stellen finden nach Inhalt, Ort, Zeit und Farbe | [Material finden](HANDBUCH.md#material-finden) |
| Looks, Übergänge, Zeitlupe, Titel, 4K | [Look, Übergänge, Effekte](HANDBUCH.md#look-übergänge-effekte) |
| Personen und Tiere beim Namen finden | [Personen und Tiere](HANDBUCH.md#personen-und-tiere-beim-namen) |
| Aus deinen Noten und Lieblingsvideos lernen | [Es lernt dich kennen](HANDBUCH.md#es-lernt-dich-kennen) |
| Mit Hermes, Claude Code, Deep Code und anderen | [Mit einem Agenten](HANDBUCH.md#mit-einem-agenten) |

## Was deinen Rechner verlässt

Ohne KI-Server: **nichts.** Nur beim Einrichten und Aktualisieren lädt monk Programme und Modelle herunter.

Einen KI-Server kannst du freiwillig anschließen. Dann gehen Texte hinaus, Bilder und Ton nur bei einzelnen Befehlen und bei Agenten nur mit deiner Erlaubnis. Welcher Befehl was verschickt und an wen, steht hier: [KI-Server](HANDBUCH.md#ki-server-anschließen-freiwillig).

## Grenzen

- monk plant einen Ablauf nach Themen, Bildgröße und Musik. Ob die Geschichte stimmt, Humor und Anschlüsse beurteilt ein Mensch.
- Es verhört sich bei Dialekt, Namen und lautem Hintergrund, und manchmal hört es das Tempo eines Lieds doppelt oder halb so schnell.
- Jemanden ohne grünen Hintergrund freistellen kann es nicht.
- Wie oft der erste Schnitt schon passt, ist noch nicht an vielen echten Videos gemessen.
- Musikrechte klärst du selbst, bevor du etwas veröffentlichst.

Alle Grenzen: [Handbuch](HANDBUCH.md#grenzen).

## Mehr

| | |
|---|---|
| Alles im Einzelnen | [HANDBUCH.md](HANDBUCH.md) |
| Was sich geändert hat | [CHANGELOG.md](CHANGELOG.md). Deine Nummer zeigt `monk --version` |
| Wie monk arbeitet, verglichen mit Profi-Programmen | [WHITEPAPER.md](WHITEPAPER.md) |
| Was es kann und was nicht, als Liste | [STATUS.md](STATUS.md) |
| Was noch kommt | [TODO.md](TODO.md) |
| Messwerte | [tests/messung.md](tests/messung.md) |
| Lizenzen fremder Bausteine | [LICENSES.md](LICENSES.md). monk selbst hat noch keine eigene Lizenz |
| Am Programm mitarbeiten | [AGENTS.md](AGENTS.md) |

**Etwas klappt nicht?** `monk doktor` prüft die Einrichtung. `monk saetze` zeigt, welche Sätze monk nicht verstanden hat.
