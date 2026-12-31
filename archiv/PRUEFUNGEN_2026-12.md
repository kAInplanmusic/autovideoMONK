# Prüfberichte vom Dezember 2026

> **Archiv.** Hier wird nichts mehr abgehakt. Was davon stimmt und noch offen ist, steht in [TODO.md](../TODO.md), dort auch, was sich beim Nachprüfen am 28.12.2026 als falsch erwies. Der Text darunter ist unverändert.

Zusammengeführt am 27.12.2026 aus der bisherigen `TODO.md` (Audit vom 24.12.2026) und der `toto.md` (Audit vom 27.12.2026). Es gibt jetzt nur noch diese eine Datei.

## Wie diese Datei gelesen wird

1. **Teil 1 — aktiv:** Audit vom 27.12.2026, 22 offene Punkte, priorisiert (P0 Sicherheit → P1 Robustheit → P2 Tests → P3 DX/Doku). Hier wird gearbeitet und abgehakt.
2. **Teil 2 — Archiv (Anhang, vollständig übernommen):** Audit vom 24.12.2026, 59 von 60 Punkten erledigt, alle Fehler aus A und B jeweils mit Test. Nichts davon geht verloren — es ist die Begründungsgeschichte für die Regeln in `WEGPLAN.md`/`AGENTS.md`.

## Aus dem Archiv übernommen (noch offen)

- [ ] **C9. Alte Zweige löschen (aus dem Audit vom 24.12.2026).** Zehn Zweige auf GitHub sind vollständig in `main` enthalten: neun mal `autovideomonk-…` und `gespraech`. Aus der Cloud-Sitzung heraus lehnt GitHub das Löschen ab (Fehler 403) — geht nur von Hand: auf der Zweigseite des Repos oder mit `git push origin --delete NAME`. Details im Archiv (Teil 2, Punkt C9).

---

## TODO — Audit autovideoMONK (27. Dezember 2026)

Priorisierte, vollständige Liste der Verbesserungen aus dem Audit vom 27.12.2026.

- **Basis:** Commit `05c672e4af012ed9dbe8ce6bfb4596a83b56ce5e` (`main`)
- **Methode:** Statische Prüfung des gesamten Baums (Code, Installer, Workflows, Tests, Doku) + fünf Recherche-Stränge zu Supply-Chain-Sicherheit, CI/Teststrategie, Web-Sessions, MCP-Sicherheit und FFmpeg-Subprozesse (siehe [Recherche](#recherche-5-stränge)).
- **Grenzen:** Die Testsuite wurde in dieser Umgebung **nicht ausgeführt** (Sandbox ohne NumPy/FFmpeg). Alle Angaben zu Laufzeiten stehen in `AGENTS.md` / `TODO.md`.
- **Abgrenzung:** Diese zusammengeführte Datei hat zwei Teile: **Teil 1** (unten, aktiv) ist das Audit vom 27.12.2026 mit 22 offenen, priorisierten Punkten. **Teil 2 im Anhang** übernimmt das Audit vom 24.12.2026 aus der früheren `TODO.md` vollständig (59/60 erledigt, jeder Fehler mit Test). Der einzige offene Punkt von dort (C9: alte GitHub-Zweige löschen, nur von Hand möglich) ist oben in „Aus dem Archiv übernommen“ noch einmal als Checkbox aufgenommen.
- **Aufwand:** klein (< 1 Stunde) · mittel (ca. ½ Tag) · groß (mehrere Tage). Wie in `TODO.md` üblich gilt: **Jeder Fehler bekommt zuerst einen Test, der ihn zeigt** (Regel aus `WEGPLAN.md`).

### Kennzahlen des Audits

| Größe | Wert |
|---|---|
| Python-Module in `monk/` | 58 |
| Codezeilen in `monk/*.py` | ca. 23.620 |
| Größte Module | `gespraech.py` (1.584), `app.py` (1.378), `verstehen.py` (1.372), `bau.py` (1.196), `auftrag.py` (1.148) |
| Testdateien / Testfunktionen | 51 / 778 |
| Test-Codezeilen | ca. 10.828 |
| Volle Testlaufzeit | ca. 30 Min. lokal (`AGENTS.md`), CI-Lauf ca. 110 Min. Guthaben (`tests.yml`) |
| Typ-Annotationen (Rückgabewerte) | 0 von ca. 1.000 Funktionen |
| Lazy Imports innerhalb von Funktionen | 288 Stellen |
| `except Exception`-Stellen | 18 |
| `print()`-Stellen in `monk/` | 214 |
| Git-Historie | 1 squashed Commit, keine Tags |

### Priorisierung im Überblick

| Prio | Nr. | Punkt | Datei(en) | Aufwand |
|---|---|---|---|---|
| **P0** | 1 | Selbst-Aktualisierung führt `origin/main` ungeprüft aus (Supply Chain) | `monk/aktuell.py`, `install.sh`, `pyproject.toml` | mittel–groß |
| **P0** | 2 | Browser-Session: 90 Tage, Logout widerruft nicht, `Secure` bedingt, XFF-Vertrauen | `monk/app.py` | klein–mittel |
| **P0** | 3 | API-Schlüssel dürfen per Klartext-HTTP an ferne Server gehen | `monk/router.py` | klein |
| **P0** | 4 | MCP: Zustimmung wird vom LLM selbst behauptet; Hints untertreiben Risiko | `monk/mcp.py` | mittel |
| **P0** | 5 | Modell-Downloads ohne Datei-Hashes (SigLIP2, Whisper) | `monk/sehen.py`, `monk/sprache.py` | klein |
| **P1** | 6 | Zwei rohe `Popen`-Stellen umgehen den Hänge-Wächter; weitere Subprozesse ohne Timeout | `monk/bibliothek.py`, `monk/wissen.py`, `monk/drehbuch.py`, `monk/tagebuch.py`, `monk/ff.py` | klein–mittel |
| **P1** | 7 | Ganze Streams werden in den RAM gepuffert — mehrstündiges Material kann OOM auslösen | `monk/sprache.py`, `monk/musik.py`, `monk/kamera.py`, `monk/ff.py` | mittel–groß |
| **P1** | 8 | Atomares Schreiben: Verzeichnis wird nicht fsync-t; fixer `.tmp`-Name kollidiert | `monk/projekt.py` | klein |
| **P1** | 9 | Parser ohne GrößenLimits: DOCX-Zip / XML (Dekompressionsbombe) | `monk/drehbuch.py`, `monk/timeline.py` | klein |
| **P1** | 10 | Beschädigte Schnittpläne verschwinden stumm aus der Web-Oberfläche; keine Typprüfung in Produktion | `monk/app.py`, `monk/projekt.py`, `monk/schema.py` | klein–mittel |
| **P1** | 11 | Breites `except Exception` ohne Logging — stille Degradierung ist unsichtbar | `monk/app.py`, `monk/bibliothek.py`, u. a. | klein–mittel |
| **P1** | 12 | Upload-Platzhalter kann als leere Datei mit Endnamen zurückbleiben | `monk/app.py` | klein |
| **P2** | 13 | Tests nur mit synthetischem Material; echte Aufnahmen fehlen (im `WEGPLAN` selbst offen) | `tests/hilfen.py`, `WEGPLAN.md` | groß |
| **P2** | 14 | Keine Coverage-Messung, keine Test-Marker, kein Fast-Lane | `pyproject.toml`, `tests/conftest.py` | mittel |
| **P2** | 15 | Keine Fuzz-/Robustheitstests für untrusted Parser | `monk/projekt.py`, `monk/drehbuch.py`, `monk/timeline.py`, `monk/wissen.py` | mittel |
| **P2** | 16 | Keine Nebenläufigkeits-/Lasttests für den Server; Upload-Platzprüfung hat TOCTOU | `monk/app.py` | mittel |
| **P3** | 17 | Keine eigene Lizenz (nur Fremdliste `LICENSES.md`); PyPI-Metadaten fast leer | Repo-Root, `pyproject.toml` | klein |
| **P3** | 18 | CI läuft nie automatisch; Shard-Liste hartcodiert; keine Caches; Actions nur `@v4/@v5` | `.github/workflows/tests.yml`, `bildmodell.yml` | mittel |
| **P3** | 19 | Kein `SECURITY.md`/`CONTRIBUTING.md`; fünf überlappende Status-Dokumente | Repo-Root, `README.md`, `STATUS.md`, `WEGPLAN.md`, `WHITEPAPER.md`, `TODO.md` | klein–mittel |
| **P3** | 20 | Null Typ-Annotationen; God-Module; 288 Lazy Imports; Ruff nur `E9/E501/F/B006/B007` | `monk/*.py`, insb. `bau.py`, `app.py`, `gespraech.py` | groß |
| **P3** | 21 | Nur ein squashed Commit, keine Tags — keine Release-Historie | Git | klein (ab jetzt) |
| **P3** | 22 | Keine englische Doku/Oberfläche | `README.md`, `monk/app.html`, `monk/cli.py` | mittel–groß |

---

## P0 — Sicherheit: zuerst erledigen

### [ ] 1. Selbst-Aktualisierung führt `origin/main` ungeprüft aus

- **Stellen:** `monk/aktuell.py` (`neues()`, `_aktualisiere()`, `automatisch()` mit Timer 04:23, `_richte_ein()`), `install.sh` (`pip install --upgrade pip`, `lade -e .[sprache]`), `pyproject.toml` (nur Versions-Ranges, kein Lockfile, keine Hashes)
- **Befund:** Der Updater holt `main`, fast-forwardet (`git merge --ff-only`) und startet `install.sh`, das ungepinnt `pip` selbst und danach das Projekt samt Abhängigkeiten mit nur groben Versions-Ranges (`numpy>=1.26,<3` usw.) installiert. Die vorhandenen Schutzmechanismen sind gut (Dirty-Tree-Check, Busy-Check, Probevideo, Rollback per `reset --keep`), aber es fehlt jede **Herkunftsprüfung**: keine Signaturprüfung für Commits/Tags, keine Hash-Pinnung der Wheels, keine `pip-audit`-Prüfung.
- **Warum wichtig:** Wird das GitHub-Konto/Repo oder **ein einziges** PyPI-Paket kompromittiert, führen alle Installationen mit Auto-Update um 04:23 Uhr automatisch fremden Code als der eigene Nutzer aus — inklusive `setuptools`-Build-Hooks von `pip install -e`. Das ist der größte Schadensradius im Projekt (Remote Code Execution auf allen Installationen per Design).
- **Vorschlag:**
  1. Nur signierte Tags/Commits akzeptieren (z. B. `git verify-commit` / `git tag -v` mit hinterlegtem Publikations-Schlüssel des Projekts) — oder mindestens: Update nur auf Tags, nie auf losen `main`-Stand.
  2. Abhängigkeiten per Lockfile mit Hashes pinnen (PEP 751 `pylock.toml` bzw. `requirements` mit `--hash=sha256:…` und `--require-hashes --only-binary :all:` im Installer; Quelle: Recherche 1).
  3. Dependabot/Renovate + `pip-audit` (PyPA) in CI, damit veraltete/verwundbare Pakete sichtbar werden statt unbemerkt mitzulaufen.
  4. Auto-Update-Standard prüfen: „nur benachrichtigen“ statt „installieren“ wäre die konservativere Voreinstellung.
- **Test/Akzeptanz:** Ein manipulierter Stand (falsche Signatur oder Hash-Mismatch in einer Fixture) wird vom Updater abgelehnt und gemeldet; Normalfall (signierter Tag + passende Hashes) läuft durch. Test darf kein echtes Netzwerk brauchen (lokale Git-Fixture + lokale Wheel-Fixture).
- **Aufwand:** mittel–groß (Lockfile-Erzeugung klein; Signatur-Workflow + Installer-Umbau mittel; ggf. Stdout-/Meldungen anpassen).

### [ ] 2. Browser-Session: 90 Tage gültig, Logout widerruft nicht, `Secure` nur bedingt, XFF wird vertraut

- **Stellen:** `monk/app.py` — `ANGEMELDET = 90 * 86400`, `Zugang.gilt()` (zustandsloses HMAC-Token), `p_abmelden()` (~L1063: löscht nur das Cookie im Browser), `_keks()` (L1047: `Secure` nur bei exakt `X-Forwarded-Proto: https`), `_wer()` (L1050–1058: `X-Forwarded-For` wird bei Loopback-Clients ungeprüft als Identität fürs Rate-Limiting übernommen), `Zugang.anmelden()` (Rate-Limit pro IP, exponentielles Backoff)
- **Befund:** Das Design ist überdurchschnittlich gut (HMAC-Signatur, `HttpOnly`, `SameSite=Strict`, Host-/Origin-Prüfung, CSP-Hashes). Vier Restpunkte:
  1. Gelöschte/Abgemeldete Tokens bleiben bis zu 90 Tage gültig — Logout ist nur kosmetisch. Widerruf geht nur über Secret-Rotation (loggt gleichzeitig alle Geräte aus).
  2. Ohne `X-Forwarded-Proto: https` (z. B. Modus `--offen` im LAN per HTTP) fährt die Session 90 Tage im Klartext.
  3. Der 12-stellige Zugangscode (~40 Bit Entropie) wird nur pro IP gedrosselt; wer die IP-Identität wechseln kann, umgeht die Bremse.
  4. `_wer()` vertraut `X-Forwarded-For` immer, wenn der direkte Client Loopback ist. Das stimmt hinter `tailscale serve`, aber hinter jedem anderen lokalen Proxy/Dienst kann ein Angreifer sich per Header eine neue Rate-Limit-Identität „kaufen“ — und zugleich Audit-/Fehlerlog-Einträge fälschen (Recherche 3).
- **Warum wichtig:** Die Handyseite kann Projekte löschen, hochladen und Gespräche fahren. Ein einmal gestohlenes (z. B. über LAN-Sniffing oder Backup-Mitschnitt) Token ist ohne serverseitigen Widerruf 90 Tage ein Generalschlüssel; das XFF-Verhalten untergräbt genau die Brute-Force-Bremse, die den 40-Bit-Code erst sicher macht.
- **Vorschlag:**
  1. Serverseitige Widerrufsliste oder Token-Version (z. B. `MONK_APP_GEHEIM`-Rotation per Befehl `monk app --code neu`, die nur Sitzungen invalidiert, nicht Zugangsdaten ersetzt); Logout trägt das Token ein.
  2. Kürzere absolute Laufzeit + Idle-Timeout (z. B. 30 Tage absolut / 7 Tage idle) — Handy-Nutzung bleibt bequem, Fenster schrumpft.
  3. `Secure` immer setzen, wenn der Listener nicht ausschließlich Loopback ist bzw. wenn `tailscale`-Modus aktiv ist; optional Cookie-Name mit `__Host-`-Präfix.
  4. Weitergeleitete Header nur von konfiguriertem Proxy vertrauen (z. B. Umgebungsvariable nur für `tailscale serve`); Rate-Limit zusätzlich global (nicht nur pro IP) deckeln.
- **Test/Akzeptanz:** Nach Logout ist das alte Token ungültig (HTTP 401 im Test mit `tests/hilfen.Browser`); Token ohne `Secure`-Kontext über Nicht-Loopback-Listener wird nicht akzeptiert bzw. Cookie enthält `Secure`; gespooftes `X-Forwarded-For` von Nicht-Proxy ändert die Rate-Limit-Identität nicht.
- **Aufwand:** klein–mittel (Widerruf/Version mittel, Rest klein).

### [ ] 3. API-Schlüssel dürfen per Klartext-HTTP an ferne Server gehen

- **Stelle:** `monk/router.py` — `basis()` (~L59: prüft nur Scheme `http`/`https`), `_ruf()` (setzt `Authorization: Bearer …`)
- **Befund:** `MONK_LLM_URL=http://irgendein-server:1234/v1` wird akzeptiert — Schlüssel **und** Inhalte (Text, Dateinamen, Stichworte, Szenenliste, Noten, Standbilder bei `--zweiter-blick`, siehe README-Tabelle „Was den Rechner verlässt“) gehen unverschlüsselt aufs Netz. Die Gegenrichtung ist vorbildlich (`_KeineUmleitung`: Schlüssel folgt keinen Redirects), aber der HTTP-Fall ist offen. `film()` verlangt für Startbilder bereits zu Recht `https` — dieselbe Logik fehlt für die Basis-URL.
- **Warum wichtig:** Ein falsch konfigurierter oder von einem Angreifer/Skill eingetragener HTTP-Endpunkt leakt den FreeLLMAPI-/NVIDIA-/DeepSeek-Schlüssel plus Nutzungsdaten im Klartext (LAN/WLAN-Mitschnitt genügt).
- **Vorschlag:** `http://` nur für Loopback (`localhost`, `127.0.0.0/8`, `::1`) erlauben; für alles andere `https` verlangen — oder ein explizites Opt-in (`MONK_LLM_HTTP_OK=1`) mit deutlicher Warnung beim Einrichten (`monk ki --einrichten`) und beim ersten Aufruf.
- **Test/Akzeptanz:** `basis()` lehnt `http://example.com/v1` ab, erlaubt `http://localhost:3001/v1` und jedes `https://…`; bestehende `test_router.py`-Fälle bleiben grün.
- **Aufwand:** klein.

### [ ] 4. MCP: Zustimmung wird vom LLM selbst behauptet; Tool-Hints untertreiben das Risiko

- **Stellen:** `monk/mcp.py` — `WERKZEUGE["beschreibe"]` + `rufe()` (Gate ist nur das Boolean `mensch_hat_zugestimmt`, das der aufrufende Agent selbst setzt), `WERKZEUGE["personen"]` (Lernen aus Beispielbildern ohne jedes Gate), `_liste()` (setzt pauschal `"destructiveHint": False` für **alle** Tools)
- **Befund:** Der MCP-Server vertraut darauf, dass ein (ggf. per Prompt-Injection aus Video-Metadaten, Dateinamen oder Dokumenten beeinflusstes) Sprachmodell zuerst den Menschen fragt und dann ehrlich `true` übergibt. Genau davor warnt die OWASP-MCP-Checkliste: Bestätigungsfelder des Modells sind „speed bumps, not proof of consent“; wirksame Zustimmung muss **außerhalb der Reichweite des Modells** liegen (Recherche 4). Dazu kommt: Alle Tools — auch schreibende wie `mach`, `aendere`, `personen lernen`, `bewerte`, `merke` — behaupten `destructiveHint: false`; Clients, die Hints für Freigabe-Dialoge nutzen (Spec-Defaults: ohne Hint = destruktiv/nicht-readonly), werden systematisch zu wenig nachfragen (Recherche 4).
- **Warum wichtig:** `beschreibe` schickt Standbilder ins Netz, `personen lernen` speichert biometrische Templates, `erinnere`/` stand ` geben Projekt- und Gedächtnisdaten an den Agenten zurück. Ein kompromittierter oder manipulativ gefütterter Agent kann diese Grenzen allein durch Setzen eines Booleans überschreiten — die im Produkt versprochene Nutzerkontrolle („Bilder verlassen den Rechner nur auf ausdrücklichen Wunsch“) wird dann nur noch vom Angreifer selbst behauptet.
- **Vorschlag:**
  1. Hints ehrlich pro Tool setzen: `readOnlyHint: true` nur für reine Lese-Tools (`projekte`, `stand`, `warum`, `geschmack`, `doktor`, `erinnere`, `suche`, `zeig`); `destructiveHint: true`, wo Fassungen/Dateien entstehen oder überschrieben werden (Default der Spec ist destruktiv — ehrlich ist sicherer als bequem).
  2. Egress-/biometrische Tools (`beschreibe`, `personen lernen`, ggf. `mitschreiben --server`-Pfade) über einen Pending-Ablauf freigeben: Auftrag anlegen → Mensch bestätigt in App/CLI (eigener Kanal, nicht über MCP) → erst dann ausführen. Mindestens: serverseitig protokollieren + im CLI-Output sichtbar machen, dass Bilddaten den Rechner verlassen haben.
  3. Tool-Outputs minimieren bleibt (6000 Zeichen in `stand()` ist gut) — zusätzlich Pfade/Namen, die der Agent nicht braucht, serverseitig streichen (wie `ohne_pfade` in der App).
- **Test/Akzeptanz:** `tools/list` weist für schreibende Tools `readOnlyHint=false` aus; `beschreibe` ohne out-of-band Freigabe läuft nicht, auch wenn der Agent `mensch_hat_zugestimmt: true` schickt; bestehende `test_mcp.py`-Fälle angepasst/grün.
- **Aufwand:** mittel (Hints klein; Pending-Ablauf mittel).

### [ ] 5. Modell-Downloads ohne Datei-Hashes (SigLIP2, Whisper)

- **Stellen:** `monk/sehen.py` — `hole()` (lädt per `hf_hub_download` mit gepinnter Revision `STAND`, prüft danach nur Existenz), genutzt auch von `monk/sprache.py` (`Ohr` → `hole` für Whisper). Positiv-Gegenbeispiel: `monk/personen.py` (`_modell()` prüft SHA-256 gegen `MODELLE[…][3]` und lehnt sonst ab).
- **Befund:** Die Revision ist als voller SHA gepinnt (gut, reproduzierbar), aber die geladenen Dateien (750 MB ONNX bzw. 486 MB Whisper) werden nie gegen erwartete Hashes geprüft. Eine kompromittierte/abweichende Datei wird direkt an native Parser (ONNX Runtime, CTranslate2) gefüttert.
- **Warum wichtig:** Lokaler Vertrauensanker ist die Platte — wer hier schreiben kann, ist schon verloren; aber ein kompromittiertes HF-Repo/CI-Artefakt oder ein korrupter Download wird so **nicht** erkannt, während `personen.py` genau das für die kleineren Modelle bereits richtig macht. Inkonsistenz ist der Befund.
- **Vorschlag:** Hash-Manifest `{datei: sha256}` in `sehen.py` pflegen (beim Hochladen der Revision einmalig aus `hf_hub_download`-Metadaten übernehmen), in `hole()` nach dem Download verifizieren, bei Mismatch Datei löschen + Fehlermeldung. `personen.py`-Muster wiederverwenden.
- **Test/Akzeptanz:** Fixture mit falschem Hash (lokaler Dummy-Server oder injizierte Download-Funktion) wird abgelehnt; korrekte Fixture läuft. Kein echtes Netz in der Prüfung nötig.
- **Aufwand:** klein.

---

## P1 — Korrektheit, Robustheit, Datenverlust

### [ ] 6. Zwei rohe `Popen`-Stellen umgehen den Hänge-Wächter; weitere Subprozesse ohne Timeout

- **Stellen:** `monk/bibliothek.py` (~L1036: Foto-Bewegungs-FFmpeg per `subprocess.Popen`, danach `p.communicate()` ohne Zeitlimit und ohne `_Aufsicht`), `monk/wissen.py` (~L330: `zwischen.clip` — wirft die Frame-Schleife etwas anderes als `BrokenPipeError`, wird stdin nie geschlossen und FFmpeg blockiert für immer auf der vollen Pipe), `monk/drehbuch.py:62` (`pdftotext` per `subprocess.run` ohne `timeout=`), `monk/tagebuch.py:213` (`restic` ohne Timeout, erbt stdio), ergänzend `monk/ff.py` `lauf()`/`ffmpeg_mit_stand()` (killen nur den direkten Kindprozess — heute unkritisch, da FFmpeg ein Blattprozess ist, aber das Muster ist fragil), `monk/sehen.py` `hole()`-Laderprozess (killt nur das direkte Kind).
- **Befund:** Der Audit vom 24.12. (B8) hat allen **FFmpeg**-Aufrufen ein Zeitlimit gegeben — diese Stellen benutzen `ff.py` gar nicht oder gar kein Limit. Zusätzlich fehlt überall `start_new_session=True` + Prozessgruppen-Kill: `subprocess.run(timeout=…)` tötet nur den Direktprozess; Wrapper mit Kindern (Recherche 5: yt-dlp/Node-Beispiel) hinterlassen verwaiste Enkel, die CPU/RAM halten und am selben Output schreiben.
- **Warum wichtig:** Eine hängende Datei, ein klemmendes Netzlaufwerk oder ein kaputter `pdftotext`/`restic` hält monk heute an genau diesen Stellen **für immer** auf — ohne Fehlermeldung, nur mit Prozessabbruch von Hand zu lösen; bei `wissen.zwischen` bleibt zusätzlich ein blockierter FFmpeg-Prozess zurück.
- **Vorschlag:**
  1. `lauf()` in `monk/ff.py` zu einem allgemeinen `starte/beende`-Helfer verallgemeinern (Prozessgruppe, TERM→KILL-Eskalation, drain nach Kill) und alle fünf Stellen darauf umstellen.
  2. Mindestens: `bibliothek.py`/`wissen.py` über `ff.ffmpeg*` führen; `drehbuch.py`/`tagebuch.py` mit explizitem `timeout=` + `start_new_session` + Gruppenkill versehen.
  3. Immer (Recherche 5): Output erst auf Temp-Datei schreiben, nach Erfolg prüfen (exit code **und** Existenz/Probe), dann atomar benennen; partielle Dateien im Fehlerfall löschen (in `bibliothek._foto` teilweise schon so — vereinheitlichen).
- **Test/Akzeptanz:** Test mit hängendem Fake-Prozess (z. B. `sleep` über einen Wrapper) endet mit der Hänge-Meldung statt für immer zu warten; kein Kindprozess überlebt; `wissen.zwischen` mit werfendem Generator hinterlässt keinen FFmpeg-Prozess.
- **Aufwand:** klein–mittel.

### [ ] 7. Ganze Streams werden in den RAM gepuffert — mehrstündiges Material kann OOM auslösen

- **Stellen:** `monk/sprache.py:69` (`ton()` dekodiert den **gesamten** Clip als float32), `monk/musik.py:23–26` (gesamter Song), `monk/kamera.py:62` (Grauframes über die ganze Dauer), `monk/personen.py` (`_filmbilder` sammelt alle Frames), aufrufend `monk/ff.py:55` (`lauf()`→`communicate()` hält die komplette stdout schon im Speicher); Positiv: `monk/rendern.py` deckelt auf 300 s, `monk/wissen.py` arbeitet stückweise (`STUECK_S`).
- **Befund:** 16 kHz float32 mono = ~230 MB/Stunde, **plus** Bytes-Kopie in `communicate()`, **plus** Whisper-interner Kopie. Ein 3-Stunden-Mitschnitt sprengt auf schwachen Rechnern (dem erklärten Zielgerät „ohne Grafikkarte, normaler Rechner“) RAM oder wird vom OOM-Killer erschlagen — mitten im Lauf, ohne verwertbare Meldung. `WEGPLAN.md` führt „Speicher bei mehrstündigen Clips“ selbst als offen.
- **Warum wichtig:** Das ist kein theoretischer Fall: Interviews, Konzerte, Projekttage sind reguläre Anwendungsfälle; Absturz durch OOM-Kill kann zusätzlich Zwischenergebnisse halb geschriebener Cache-Dateien hinterlassen (teilweise durch andere Fixes abgemildert, aber nicht überall).
- **Vorschlag:**
  1. `sprache.ton()`/Whisper in Zeitblöcken (z. B. 5–10 Min., überlappend mit Naht-Handling) transkribieren — `wissen.py` hat dafür schon die stückweise Struktur, wiederverwenden.
  2. `musik.lade()`/`kamera.py` auf Streaming-Auswertung umstellen (numpy `frombuffer` in Häppchen über `Popen.stdout` statt Gesamt-Bytes) oder Dauer hart deckeln und dem Nutzer vor dem Start sagen, was passiert („langer Clip: ich rechne in Stücken“).
  3. Generell: vor jedem `roh=True`-Aufruf Dauer × Rate als Byte-Schätzung gegen `Restzeit`/Speicherbudget prüfen und ggf. stückeln.
- **Test/Akzeptanz:** 30–60-Minuten-Fixture (synthetisch, klein in der Auflösung, lang im Ton) läuft durch, ohne dass der Spitzen-Speicher linear mit der Dauer wächst (Messung im Test grob über `resource.getrusage` oder Prozess-RSS-Stichprobe; mindestens: kein Gesamt-Buffer im Codepfad mehr).
- **Aufwand:** mittel–groß (Chunking in `sprache.py`/`musik.py` mittel; Streaming-Refactor an mehreren Stellen groß).

### [ ] 8. Atomares Schreiben: Verzeichnis wird nicht fsync-t; fixer `.tmp`-Name kollidiert

- **Stellen:** `monk/projekt.py` (`schreibe_json()`, `fest()` am Dateiende); Vergleichsmuster bereits im Code: `monk/gedaechtnis.py` `_schreibe()` (PID im Temp-Namen), `monk/router.py` `speichere()` (PID + `0o600` + fsync)
- **Befund:** `fest()` fsync-t die Temp-**Datei**, aber nach dem `replace()` (Rename) wird das **Verzeichnis** nie fsync-t. Auf Ext4/Netzlaufwerken kann genau der Rename bei Stromausfall/Abziehen verloren gehen — dann steht der **alte** (oder kein) Stand da, obwohl `fest()` „wirklich auf die Platte schreiben“ verspricht. Zusätzlich heißt die Temp-Datei immer `<ziel>.tmp`: Zwei Prozesse, die dieselbe globale Datei außerhalb der Projekt-Sperre schreiben, überschreiben sich gegenseitig im Temp (eine der beiden schreibt in den gerade umbenannten Rest des anderen).
- **Warum wichtig:** Das Versprechen „ein Abbruch hinterlässt nie eine halbe Datei“ gilt heute für Prozessabstürze, nicht für Stromausfall/Plattenabziehen — und exFAT-Sticks (explizit unterstütztes Szenario, siehe `install.sh`) sind genau der Ort, an dem das passiert. Die Kollision ist bei globalen Dateien (Gedächtnis läuft über `_schreibe()` korrekt, aber andere `schreibe_json`-Aufrufer wie `geloescht.json`, Eckdaten-Cache, `material.json` nicht) ein latenteter Datenverlust.
- **Vorschlag:** Einen Helfer in `projekt.py` bauen (`<name>.{pid}.{random}.tmp` → write → fsync Datei → `os.replace` → fsync Verzeichnis) und **alle** Aufrufer darauf umstellen (`gedaechtnis.py`, `router.py` können ihre Variante behalten oder mitbenutzen). Verzeichnis-fsync auf exFAT/fehlerhafte FS degrade gracefully (`contextlib.suppress(OSError)`, wie an anderen Stellen schon üblich).
- **Test/Akzeptanz:** Zwei parallele Schreiber desselben Ziels (Test mit zwei Threads/Prozessen) erzeugen nie eine zerrissene JSON-Datei; auf FS ohne Verzeichnis-fsync kein Fehler (nur Warnung/Stillstand wie bisher).
- **Aufwand:** klein.

### [ ] 9. Parser ohne GrößenLimits: DOCX-Zip / XML (Dekompressionsbombe)

- **Stellen:** `monk/drehbuch.py:46–51` (`zipfile.ZipFile(pfad).read("word/document.xml")` ohne Cap, danach `ET.fromstring`), `monk/timeline.py` (XML-Import aus Nutzerdateien), indirekt `monk/wissen.py` (SRT/VTT-Parsing)
- **Befund:** Ein 50-MB-`.docx` kann ein mehrgigabyte-großes `document.xml` enthalten (klassische Zip-Bombe) — `z.read()` lädt es komplett in den RAM, bevor ElementTree überhaupt startet. XXE ist hier **kein** Thema (ElementTree löst keine externen Entities auf) — reines Ressourcen-Erschöpfen ist es. Dasselbe gilt für aufgeblähte Timeline-XML-Dateien.
- **Warum wichtig:** Drehbuch-Dateien kommen von außen in den Projektordner (inkl. Handy-Upload! Die App akzeptiert `.docx`/`.pdf` explizit). Ein bösartiges oder defektes Dokument darf monk nicht in den OOM-Killer treiben.
- **Vorschlag:** Vor dem Parsen komprimierte **und** entpackte Größe deckeln (z. B. Entry ≤ 20 MB, Gesamt ≤ 50 MB, Entry-Anzahl ≤ 1.000), Einträge per `ZipInfo.file_size` vorprüfen; bei Überschreitung dieselbe freundliche Fehlermeldung wie bei unlesbaren Dateien („Speichere den Text als .txt …“). Gleiches Cap für Timeline-Importe.
- **Test/Akzeptanz:** Test-Fixture mit aufgeblähtem `document.xml` (komprimiert klein) wird mit `MonkFehler` abgelehnt, ohne dass der Speicher nennenswert steigt; normale DOCX-Fixtures bleiben grün.
- **Aufwand:** klein.

### [ ] 10. Beschädigte Schnittpläne verschwinden stumm aus der Web-Oberfläche; keine Typprüfung in Produktion

- **Stellen:** `monk/app.py` `projekt_stand()` (`except (MonkFehler, KeyError, TypeError, ZeroDivisionError, OSError): continue`), `monk/projekt.py` `lies_json()` (prüft nur `isinstance(dict)`), `monk/schema.py` `abweichung()` (nur Fremdschlüssel — und nur in Tests via `tests/hilfen.py: plan_von` genutzt)
- **Befund:** Ist ein `plan_v*.json` beschädigt (abgeschnitten, von Hand editiert, Bitrot, Typfehler wie `"fps": "25"`), fehlt die ganze Fassung in der App-Übersicht — ohne Hinweis, ohne Protokoll. In der CLI fliegt derselbe Plan tief im Render-Code als nacktes `KeyError`/`TypeError` heraus statt als verständliche „Plan ist beschädigt“-Meldung. `schema.py` beschreibt alle Felder als TypedDicts, wird in Produktion aber nie zur Validierung benutzt.
- **Warum wichtig:** Stille Daten-Unsichtbarkeit ist UX-seitig schlimmer als ein Fehler: Nutzer glauben, die Fassung sei weg, und bauen sie neu (oder halten monk für kaputt). Die eigene Produktregel („Nicht still raten“, „kurze, einfache Meldungen“) wird hier gebrochen.
- **Vorschlag:**
  1. `lies_json()`/`plan_laden()` um Pflichtschlüssel + Typ-Grobprüfung erweitern (mit `schema.py`-Annotations als Quelle); bei Verstoß `MonkFehler` mit Dateiname.
  2. `projekt_stand()` sammelt beschädigte Versionen und gibt sie als `{"kaputt": [n, …]}` an die App zurück; Oberfläche zeigt einen Hinweis („Fassung 3 ist beschädigt …“). CLI bleibt bei der harten Meldung.
- **Test/Akzeptanz:** Fixture-Plan mit fehlendem/`falschem` Feld → App-Antwort enthält die kaputte Versionsnummer, CLI meldet verständlich statt Traceback; gesunde Pläne unverändert grün.
- **Aufwand:** klein–mittel.

### [ ] 11. Breites `except Exception` ohne Logging — stille Degradierung ist unsichtbar

- **Stellen:** 18× `except Exception` in `monk/*.py`, u. a. `monk/app.py` `Sucher._modell()` („beschädigte Ablage: ohne Modell kostet sie am wenigsten“ → Suche läuft danach nur noch über Dateinamen), `monk/bibliothek.py:966`, `monk/app.py:377`, `monk/material.py:257`, `monk/personen.py:201/243`; dazu 214× `print()` und in der App unterdrücktes `log_message` (`pass`)
- **Befund:** Die breiten Except-Blöcke sind meist als Fallback-Absicherung gedacht (Modell defekt → ohne Modell weiter), aber **niemand erfährt davon**: kein Log-Eintrag, kein Hinweis an den Nutzer, kein Zähler. Korrigierte Ursache (z. B. eine ständig korrumpierte NPZ-Datei) bleibt für immer unsichtbar; die Suche liefert still schlechtere Treffer.
- **Warum wichtig:** Stille Degradierung ist der schwer erkennbare Fehlerkanal: „monk findet nichts mehr“ wird als schlechtes Produkt statt als defekter Cache gemeldet. Für Support/Ferndiagnose fehlt jede Spur (nur der CLI-`fehler.log` für **unbehandelte** Fehler existiert).
- **Vorschlag:** Schlankes Logging einführen: `logging` auf stderr (App/MCP-Modus) bzw. in eine rotierte Datei im Einstellungsordner (CLI), Level `warning` an den 18 Stellen mit Einzeiler („ohne Bildmodell weiter: <Datei>“), Nutzer-Hinweis nur wo die Degradierung das Ergebnis sichtbar ändert (dort, wo heute stumm weitergegangen wird, mindestens im `doktor`/Status sichtbar machen).
- **Test/Akzeptanz:** Korrupte Modell-Fixture erzeugt eine Warning-Zeile im Log und eine sichtbare Markierung im Such-Status; kein Verhalten sonst geändert.
- **Aufwand:** klein–mittel.

### [ ] 12. Upload-Platzhalter kann als leere Datei mit Endnamen zurückbleiben

- **Stelle:** `monk/app.py` `Hochladen._ablegen()` (`os.open(z, O_CREAT|O_EXCL)` sichert den Namen, danach erst `t.replace(z)`)
- **Befund:** Crash/Abziehen zwischen Namen-Sicherung und `replace()` hinterlässt eine **0-Byte-Datei mit dem finalen Mediennamen** im Projekt. `Projekt.videos()` nimmt sie ab dann als Clip wahr (Sonde schlägt fehl → „unlesbar“-Rauschen in Listen), und der Name ist für spätere Uploads blockiert (nächster Upload bekommt „ 2“ daneben).
- **Warum wichtig:** Die App ist der Handy-Einstieg — Verbindungsabbruch genau in diesem Fenster ist der Normalfall, nicht die Ausnahme; die Aufräumlogik in `projekt.sperre()` kennt das Muster (`tmp_*`-Reste werden gesweep-t), aber der Platzhalter heißt wie das Ergebnis.
- **Vorschlag:** Statt Name-vorab per leerer Datei sichern: auf `tmp_<id>.mp4` im selben Verzeichnis schreiben/ersetzen, dann per Hardlink-Semantik (`os.link` schlägt bei vorhandenem Ziel fehl) atomar veröffentlichen, danach Temp löschen (`unlink` des Temp-Namens). Alternativ: leere Dateien mit Finalnamen in der Sperren-Aufräumung sweepten (aber: legitime 0-Byte-Dateien des Nutzers nie anfassen — daher Link-Variante vorziehen).
- **Test/Akzeptanz:** Simulierter Abbruch zwischen den Schritten hinterlässt keine sichtbare Finaldatei; parallele Uploads gleichen Namens bleiben konfliktfrei (bestehende Upload-Tests grün).
- **Aufwand:** klein.

---

## P2 — Tests

### [ ] 13. Tests nur mit synthetischem Material; echte Aufnahmen fehlen

- **Stellen:** `tests/hilfen.py` (Fixtures sind lavfi-Farben/Rauschen/`testsrc2`), `tests/conftest.py` (`ordner`-Fixture), offene Punkte in `WEGPLAN.md` Etappe 4b/5
- **Befund:** `WEGPLAN.md` sagt es selbst: Sprechvideo und Mehrfachkameras „mit echten Aufnahmen“ ungetestet, Personen/Greenscreen nur künstlich, VAAPI-Grafikchip ungetestet, LTX-Film ungetestet, NVIDIA/DeepSeek nie mit echtem Schlüssel probiert. Lavfi-Material kann VFR-Timing von iPhone-HEVC, HDR-Metadaten, DJI/Sony-Sidecars, echte Sprache mit Pausen/Überschneidung und Rolling Shutter strukturell nicht abbilden — genau die Fälle, in denen Medien-Code in echt bricht.
- **Warum wichtig:** Die synthetischen Tests geben ein grünes Gefühl für Codepfade, die in echt nie mit echtem Material gelaufen sind. Der letzte Commit („Sprechvideo und mehrere Kameras …“) führt genau solche Pfade ein.
- **Vorschlag:** Kleines, lizenzsauberes „Golden Corpus“ (wenige Sekunden je Fall, ins Repo oder als CI-Artefakt mit Herkunftsnachweis): iPhone-HEVC-HDR-VFR, Screen-Recording, echte Zwei-Personen-Sprache, DJI-Clip mit Sidecar, ein langes Audiomaterial (≈20 Min. für Nr. 7). Als **Nightly**-Job (nicht pro Push, wegen Größe/Laufzeit), reale Schlüssel-Tests (NVIDIA/DeepSeek) als manueller/secret-geschützter Job mit Mini-Budget.
- **Test/Akzeptanz:** Korpus liegt mit Herkunfts-/Lizenzvermerk bei; Nightly-Job läuft vorhanden und meldet Ergebnisse; `WEGPLAN`-Häkchen zu „echte Aufnahmen“ werden erst nach Lauf gesetzt.
- **Aufwand:** groß (Beschaffung/Lizenzklärung ist der langsame Teil, Einbau mittel).

### [ ] 14. Keine Coverage-Messung, keine Test-Marker, kein Fast-Lane

- **Stellen:** `pyproject.toml` (`[tool.pytest.ini_options]` ohne `addopts`/Marker), `tests/conftest.py`, `.github/workflows/tests.yml` (siehe auch Nr. 18)
- **Befund:** Es gibt keine Coverage-Konfiguration und keine Marker (`fast`/`slow`/`integration`). Niemand weiß, welcher Teil der 23.600 LOC ungetestet ist; `monk/app.html` (ca. 890 Zeilen JS) hat gar keine automatisierte Prüfung (`tests/hilfen.Browser` liest SSE-Antworten nicht einmal aus). Jeder Lauf kostet ~30 Min. lokal bzw. ~110 Min. CI-Guthaben — ohne Lane-Trennung ist „mal eben die Logik-Tests laufen lassen“ nicht vorgesehen (Recherche 2: Marker + Lane-Trennung ist Standard-Praxis).
- **Warum wichtig:** Ohne Coverage sind Lücken wie Nr. 13/15/16 unsichtbar; ohne Fast-Lane wird die Hemmschwelle fürs Testen vor jedem Commit groß — und ohne PR-Gate (Nr. 18) bleibt die volle Suite ein Handlauf, den man im Alltag auslässt.
- **Vorschlag:**
  1. `pytest.mark.fast/slow/integration` in `pyproject.toml` registrieren; reine Logik-Tests (verstehen, englisch, lexikon, schema, formate) als `fast` markieren — Ziel: < 60 s ohne FFmpeg-Renderstrecke.
  2. `pytest-cov` in den Test-Extras, Coverage als **Bericht** (kein hartes `fail_under` am Anfang; erst Baseline messen, dann Schwelle setzen — Recherche 2 warnt vor Partial-Coverage-Fehlalarmen pro Shard).
  3. `app.html`-JS minimal prüfen: entweder Node-basierter Smoke-Test der gebündelten Logik oder mittelfristig Playwright — mindestens aber ein Test, der die Inline-Skript-Extraktion (`_seite()`) und CSP-Hash-Generierung gegen reale Browser-Semantik absichert.
- **Test/Akzeptanz:** `pytest -m fast` läuft in < 60 s geräteunabhängig (ohne Video-Render); Coverage-Bericht wird in CI als Artefakt/Zusammenfassung publiziert; Marker-Typpos schlagen fehl (Registrierung).
- **Aufwand:** mittel.

### [ ] 15. Keine Fuzz-/Robustheitstests für untrusted Parser

- **Stellen:** `monk/projekt.py` `lies_json`, `monk/drehbuch.py` `lies` (docx/pdf/txt), `monk/timeline.py` (XML/EDL/OTIO-Import), `monk/wissen.py` (SRT/VTT), `monk/eckdaten.py`/`monk/material.py` (Cache-NPZ)
- **Befund:** Für die **Sprach**-Seite existiert vorbildlich ein Korpus (`tests/saetze.json` + Blindprobe, `saetze_messen.py`). Für die **binären/strukturierten** Parser gibt es dagegen keine systematischen Negativtests: abgeschnittenes JSON, falsche Typen, riesige/verschachtelte XMLs, korrumpierte NPZ-Caches, SRT mit Zeitstempel-Überlauf („0:00:60.00“ war B4) — jeder dieser Fälle ist potenziell ein Traceback statt einer `MonkFehler`.
- **Warum wichtig:** Diese Parser füttern sich aus Nutzerdateien (inkl. Handy-Uploads) und aus eigenen Cache-Dateien, die bei Crash/Abziehen halb geschrieben sein können. Der gemeinsame Vertrag muss lauten: **kontrollierte Fehlermeldung, nie Traceback, nie Hängen**.
- **Vorschlag:** Pro Parser eine kleine Sollbruch-Testfamilie (je ~10–20 Fälle: leer, abgeschnitten, falscher Typ, übergroß, falsche Codierung) — deterministisch erzeugt (kein echtes Fuzzing nötig; optional `hypothesis` für JSON-nahe Strukturen, wenn es ins Test-Extra passt).
- **Test/Akzeptanz:** Alle Fälle enden in `MonkFehler` (oder definiertem Fallback mit Logging nach Nr. 11); kein Test hängt > Timebudget.
- **Aufwand:** mittel.

### [ ] 16. Keine Nebenläufigkeits-/Lasttests für den Server; Upload-Platzprüfung hat TOCTOU

- **Stellen:** `monk/app.py` — `Bedienung`/`Server(ThreadingHTTPServer)` (Thread-Anzahl unbegrenzt), `g_strom()` (Semaphore 24 für SSE), `Hochladen._platz()` (Platzprüfung) + `stueck()` (Schreiben) als getrennte Schritte, `App.starte()` (max. 2 Gespräche)
- **Befund:** Zwei parallele Uploads in **verschiedene** Projekte können die Freiplatz-Prüfung beide bestehen (die Prüfung sieht den jeweils anderen noch nicht) und die 2-GB-Reserve gemeinsam unterschreiten. Für normale Requests gibt es kein Thread-Limit (nur SSE ist begrenzt); ein buggiger Client/Handy-Browser mit Dauer-SSE-Reconnects kann Threads bis zum Ressourcenende spannen. Getestet ist davon nichts.
- **Warum wichtig:** Die App läuft auf dem Heimserver des Nutzers neben dem eigentlichen Betrieb; ein voller Datenträger durch Upload-Rennen gefährdet auch Originale und andere Dienste auf derselben Platte (explizites Schutzziel von `RESERVE`).
- **Vorschlag:** Platzreservierung als serverseitige Buchführung (byte-genaue Reservierung bei `beginne`, Freigabe bei `verwirf`/Abschluss, globale Summe gegen `disk_usage` gedeckelt) statt Punktprüfung; `ThreadingHTTPServer` durch Threadpool mit Limit ersetzen; ein Lasttest (10 parallele Stück-Uploads zweier Projekte, Reserve wird nie unterschritten) + SSE-Reconnect-Test.
- **Test/Akzeptanz:** Paralleler Test mit knappem (simuliertem) Freiplatz: kein Upload schreibt über die Reserve hinaus; Server überlebt definierte Request-Last ohne Thread-Explosion.
- **Aufwand:** mittel.

---

## P3 — Developer Experience, Doku, Wartbarkeit

### [ ] 17. Keine eigene Lizenz; PyPI-Metadaten fast leer

- **Stellen:** Repo-Root (nur `LICENSES.md` = Fremdkomponenten-Liste, **keine** `LICENSE`-Datei), `pyproject.toml` (kein `license`, keine `authors`/`urls`/`keywords`/`classifiers`)
- **Befund:** `LICENSES.md` regelt fremde Bausteine, vergibt aber keine Rechte am eigenen Code ([LICENSES.md](../LICENSES.md) sagt selbst „keine Rechtsberatung“). Ohne `LICENSE` gilt für die ca. 23.600 eigenen Zeilen urheberrechtlich „alle Rechte vorbehalten“ — Weiterverbreitung, Paketierung (Debian/PyPI-Review), kommerzielle Nutzung durch Dritte und auch harmlose Beiträge sind rechtlich ungeklärt.
- **Warum wichtig:** Das ist der mit Abstand billigste Punkt mit der größten Außenwirkung: 5 Minuten Arbeit (Lizenz wählen — die Abhängigkeiten aus `LICENSES.md` sind MIT/Apache/BSD-freundlich —, `LICENSE`-Datei ablegen, `license`-Eintrag in `pyproject.toml`).
- **Test/Akzeptanz:** `LICENSE` existiert und ist mit `pyproject.toml` konsistent; `pip`-Build zeigt die Lizenz im Metadata.
- **Aufwand:** klein.

### [ ] 18. CI läuft nie automatisch; Shard-Liste hartcodiert; keine Caches; Actions nur `@v4/@v5`

- **Stellen:** `.github/workflows/tests.yml` (`on: workflow_dispatch` — nur von Hand, Kommentar begründet mit ~110 Min. Guthaben), `teil:`-Matrix mit hartcodierten Dateinamen + `--ignore=`-Sammelliste, kein Pip-/Venv-Cache (anders als `bildmodell.yml`, das das Modell cached), `actions/checkout@v4`, `actions/setup-python@v5`
- **Befund:** Auf PRs/Forks läuft **gar kein** automatisches Gate; wer die Workflow-Datei nicht pflegt, sortiert neue Testdateien still in den Sammel-Shard; jeder Shard installiert die volle Umgebung neu; Actions sind nur per Major-Version gepinnt (Supply-Chain-Anmerkung wie Nr. 1 im Kleinen).
- **Vorschlag (Recherche 2):**
  1. **Fast-Lane bei Push/PR:** Ruff + `pytest -m fast` (Nr. 14) — Ziel < 2–3 Min., kostengünstig.
  2. Volle Matrix (`testen.sh`-Äquivalent, 22.04 + 24.04) als Nightly bzw. pre-merge von Hand — wie heute, aber ohne die Bequemlichkeits-Zwänge.
  3. Sharding nach Verzeichnis/Marker statt Dateinamen (`--ignore`-Liste ersatzlos streichen); Pip/Venv-Cache mit Key auf Lockfile (Nr. 1) — spart pro Shard die Installationszeit.
  4. Actions per vollen SHA pinnen (Dependabot hält sie aktuell).
- **Test/Akzeptanz:** PR ohne Label löst Fast-Lane aus; neue Testdatei wird ohne Workflow-Edit im richtigen Shard ausgeführt (glob-basiert); Nightly-Ergebnis sichtbar/verlinkbar aus `WEGPLAN.md`.
- **Aufwand:** mittel.

### [ ] 19. Kein `SECURITY.md`/`CONTRIBUTING.md`; fünf überlappende Status-Dokumente

- **Stellen:** Repo-Root (`README.md` 389 Zeilen, `WHITEPAPER.md`, `STATUS.md`, `TODO.md`, `WEGPLAN.md`, `CHANGELOG.md`), kein `SECURITY.md`, kein `CONTRIBUTING.md`, keine Issue-/PR-Templates unter `.github/`
- **Befund:** Eine App mit Netzwerk-Exposition (Handyseite), API-Schlüsseln und Selbst-Updater braucht einen verantwortlichen Meldeweg — den gibt es nicht. Beitragsregeln stehen verstreut in `AGENTS.md` (gut, aber agenten-framed) und `WEGPLAN.md`. Die fünf Status-Dokumente stimmen heute überein (teils durch Tests wie `test_quellen.py` bewacht), werden aber über die Zeit divergieren.
- **Vorschlag:**
  1. `SECURITY.md`: Meldeweg (E-Mail/privater Kanal — ohne öffentliche Secrets im Issue), unterstützte Versionen, „Originale nie anfassen“-Sicherheitsmodell kurz referenzieren.
  2. `CONTRIBUTING.md` (kurz): `./testen.sh [Stand] [Testdatei]`, `ruff check .` muss grün sein, Test-zuerst-Regel, `CHANGELOG.md`-Eintrag, Version nur in `monk/__init__.py`, deutsches Glossar der Modulnamen (Brücke zu Nr. 20/22).
  3. Doku konsolidieren: `TODO.md` (Audit-Historie) nach Erledigung als Archiv markieren/auslagern; lebende Wahrheit = `WEGPLAN.md` (Reihenfolge) + `STATUS.md` (Funktionsstand); `README.md` bleibt Einstieg, verlinkt statt dupliziert.
- **Test/Akzeptanz:** `SECURITY.md`/`CONTRIBUTING.md` vorhanden und von `README.md` verlinkt; ein neuer Beitragender kann ohne `AGENTS.md` zu seinem ersten grünen Testlauf kommen (Check an einer Person außerhalb des Projekts, wenn möglich).
- **Aufwand:** klein–mittel.

### [ ] 20. Null Typ-Annotationen; God-Module; 288 Lazy Imports; Ruff nur Syntax-Ebene

- **Stellen:** Gesamtes Paket `monk/*.py` (0 annotierte Rückgabetypen); `monk/bau.py` (1.196 Zeilen, 64 Lazy Imports, importiert sogar `cli.parser` — Layering-Umkehrung), `monk/app.py` (103 Funktionen), `monk/gespraech.py` (1.584), `monk/verstehen.py` (1.372), `monk/auftrag.py` ↔ `monk/klauseln.py` (gegenseitige Abhängigkeit über Lazy Imports entschärft); `pyproject.toml` `[tool.ruff.lint] select = ["E9","E501","F","B006","B007"]`
- **Befund:** Die `TypedDict`s in `monk/schema.py` modellieren die Kerndaten bereits — werden aber nur als Doku + Fremdschlüssel-Test benutzt, nicht als Typgrenze. Die 288 Funktions-lokalen Imports sind das Symptom zirkulärer Abhängigkeiten: Sie machen jede Umbenennung/Dead-Code-Suche teuer und verstecken die eigentliche Modulgraph-Struktur. Ruff prüft nur Syntax + Pyflakes — keine Bugbear-/Simplify-Regeln, die z. B. mutable Defaults, verschachtelte Schleifen-Konstanten oder zu breite Exceptions fänden.
- **Warum wichtig:** Bei 23.600 Zeilen ohne einen einzigen Typ ist jede größere Änderung (Nr. 6/7-Umbauten!) ein Blindflug durch Aufrufe; Lazy Imports verhindern, dass Werkzeuge (mypy, Refactoring) überhaupt als Frühwarnsystem arbeiten könnten.
- **Vorschlag (schrittweise, kein Big Bang):**
  1. Annotieren an den **Grenzen** beginnen: `projekt.py`, `router.py`, `schema.py`-Konsumenten, `ff.py` — mit `mypy --strict-optional` (oder pyright) als nicht-blockierender Report, dann Datei für Datei scharf schalten.
  2. Ruff-Familien ergänzen: `B` (Bugbear), `SIM`, `RET503` u. ä. — wo es rauscht, gezielt per-file-ignorieren mit Begründung statt global auslassen.
  3. `bau.py`/`app.py` entlang der durch Lazy Imports markierten Nähte schneiden (z. B. `bau` → Planungs-Kern + `aendere`-Anwendungsfälle; `cli.parser`-Aufruf durch übergebenen Parser/Kontext ersetzen).
  4. Deutsche Bezeichner bleiben (Produktidentität) — durch Glossar in `CONTRIBUTING.md` (Nr. 19) erschließen statt umbenennen.
- **Test/Akzeptanz:** `mypy` läuft über die annotierten Grenze-Module ohne Fehler in der gewählten Strenge; Ruff-Regelsatz erweitert und grün; keine Verhaltensänderung (volle Suite grün) bei den Refactorings.
- **Aufwand:** groß (schrittweise über mehrere Etappen verteilt — Reihenfolge unten).

### [ ] 21. Nur ein squashed Commit, keine Tags

- **Stelle:** Git-Historie (`05c672e` = einziger Commit, `__version__ = "0.4.0"` ohne zugehöriges Tag)
- **Befund:** `git blame`/Bisect/„mit welchem Stand wurde dieser Fehler gemeldet?“ sind unmöglich; Versionen sind nicht reproduzierbar referenzierbar (hängt mit Nr. 1 zusammen: signierbare Tags wären die Vertrauensanker des Updaters).
- **Vorschlag:** Ab sofort jede ausgelieferte Version taggen (`v0.4.0` rückwirkend als Anker auf `05c672e` setzen, wenn inhaltlich zutreffend) und im `CHANGELOG.md` verlinken; Commit-Konvention (vorhandene Themen-Commits sind fein) im `CONTRIBUTING.md` festhalten.
- **Test/Akzeptanz:** `git tag -l` zeigt die Releases; Updater-/Doktor-Ausgaben können auf Tags verweisen.
- **Aufwand:** klein (ab jetzt); Historie selbst ist unwiederbringlich — als bewusste Entscheidung dokumentieren.

### [ ] 22. Keine englische Doku/Oberfläche

- **Stellen:** `README.md`, `CHANGELOG.md`, `monk/app.html` (`lang="de"`), CLI-Hilfetexte (Programme durchgehend deutsch, Bezeichner deutsch)
- **Befund:** Das ist eine legitime Produktentscheidung (die Stimme des Programms ist deutsch; `englisch.py` übersetzt sogar Nutzer-Englisch in die deutschen Regeln) — aber FreeLLMAPI/NVIDIA/DeepSeek sind globale Dienste, und `github.com/kAInplanmusic/autovideoMONK` ist öffentlich. Internationale Nutzer und Beitragende haben keinen Einstieg außer maschineller Übersetzung.
- **Vorschlag:** Pragmatische Stufen: (1) Englische Kurzfassung in der `README` (Was ist es, Install, Kernbefehle, „documented in German“ ehrlich sagen), (2) `CONTRIBUTING.md` zweisprachig oder englisch mit deutschem Glossar, (3) `app.html`/`cli.py`-Internationalisierung nur, wenn reale Nachfrage gemessen wird. Kein Big-Bang-Übersetzen aller Hilfetexte.
- **Test/Akzeptanz:** Englische Leser können aus der README heraus Installation + erstes Video ohne Übersetzungshilfe nachvollziehen (Stichprobe an nicht-deutscher Person).
- **Aufwand:** mittel (Stufe 1–2) bis groß (Stufe 3).

---

## Recherche (5 Stränge)

### R1 — Python-Supply-Chain & selbstaktualisierende Installation

- PEP 751 standardisiert gehashte Lockfiles (`pylock.toml`); Hash-Pinning beweist „die installierten Bytes sind die geprüften Bytes“ — es beweist nicht, dass sie gutartig waren, aber es schließt die Lücke zwischen Audit und Installation ([PEP 751](https://peps.python.org/pep-0751/)).
- Die pip-Doku sagt offen: pip prüft standardmäßig **nichts** gegen Manipulation; empfohlen werden `--require-hashes` und `--only-binary :all:` ([pip – Secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/)).
- `pip-audit` (PyPA) prüft Umgebungen gegen die PyPA Advisory Database und kann SBOMs emittieren — als CI-Job billig, als alleiniger Schutz unzureichend.
- **Übertragung:** Lockfile+Hashes in `install.sh`, signierte Tags im Updater, `pip-audit`+Dependabot in CI (Nr. 1, 5, 18).

### R2 — Schnelle Test-Suiten: Lanes, Marker, Sharding, Coverage

- Wachstumskontrolle durch **Verhaltens-Sharding**: `fast` bei jedem Push, `slow` seltener, `integration` nightly — statt einer Monolith-Suite, die niemand oft startet ([BuildPulse – How to Speed Up pytest](https://buildpulse.io/blog/how-to-speed-up-pytest)).
- `pytest-xdist --dist worksteal` (in `testen.sh`/`tests.yml` bereits genutzt) plus dauerbasiertes Splitting statt Dateinamen-Listen; Venv/Pip-Cache muss an den Lockfile-Key gebunden sein.
- Fallen: Partial-Coverage pro Shard schlägt `fail_under` fehl, auch wenn alles grün ist — erst Baseline messen, Schwelle später setzen.
- **Übertragung:** Nr. 14, 18 — Marker + Fast-Lane machen den Rest erst finanzierbar.

### R3 — Session- & Web-Härtung (Heimserver / Tailscale)

- OWASP: Rate-Limiting auf Auth-Endpunkten; `HttpOnly; Secure; SameSite=Strict`; Sitzungen serverseitig beim Logout invalidieren; `X-Forwarded-For` nur von explizit vertrauten Proxies akzeptieren — „do not trust client-controlled X-Forwarded-For“ ([OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/cheatsheets/Nodejs_Security_Cheat_Sheet.html), [OWASP Session Management](https://deepwiki.com/OWASP/CheatSheetSeries/3.2-session-management-and-cookies)).
- Hinter TLS-terminierenden Proxies muss das Original-Schema verlässlich ankommen (`X-Forwarded-Proto` vom Proxy **erzwungen**, nicht vom Client akzeptiert) — sonst entscheidet ein Header über `Secure`.
- **Übertragung:** Nr. 2 — monk erfüllt die meisten Punkte bereits; Widerruf, Schema-Vertrauen und absolute Laufzeit sind die Lücken.

### R4 — MCP-/Agenten-Sicherheit

- OWASP-MCP-Checkliste: Tool-Beschreibungen/-Schemas sind selbst Injektionsflächen; Annotationen (`readOnlyHint`, `destructiveHint`, `openWorldHint`) sind **Hints, keine Durchsetzung** — Clients **müssen** sie von nicht vertrauten Servern als unvertraut behandeln, und ehrliche Defaults (destruktiv/nicht-readonly) sind die sichere Seite ([OWASP MCP Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html), [MCP Tool Annotations](https://mcp.tc/blog/mcp-tool-annotations)).
- „Real consent“ liegt **außerhalb** der Modell-Reichweite: Ein vom Modell gesetztes `confirm: true` ist gegenüber Prompt-Injection wertlos; Freigaben gehören in einen eigenen Kanal (Pending → vom Menschen bestätigt → ausführen).
- **Übertragung:** Nr. 4 — Hints ehrlich setzen (Client-Prompts funktionieren dann), Egress/Biometrie über Out-of-Band-Freigabe statt Boolean.

### R5 — FFmpeg-Subprozesse: Timeouts, Prozessgruppen, Streaming

- `subprocess.run(timeout=…)` killt auf POSIX nur das direkte Kind; Wrapper erzeugen verwaiste Enkel, die CPU/RAM halten und auf denselben Output schreiben. Muster dagegen: `start_new_session=True`, dann `os.killpg` (TERM → kurz warten → KILL), danach `communicate()` zum Ernten — plus Rohre konsequent drainen oder auf Dateien umleiten ([DEV – subprocess timeout leaks](https://dev.to/pfwudev/why-subprocessruntimeout30-leaks-orphan-processes-in-python-and-the-process-group-fix-3jap), [Transloadit – FFmpeg with Python](https://transloadit.com/guides/ffmpeg-with-python/)).
- Exit-Code 0 beweist nichts — Output erst auf Temp schreiben, mit Probe validieren, dann atomar veröffentlichen; Fortschritt über FFmpeg-`-progress` (in `ff.ffmpeg_mit_stand` schon richtig gelöst).
- Speicher kommt als Kapazitätsfrage: kein Gesamt-Buffering langer Streams (Nr. 7 ist die monk-eigene Ausprägung).
- **Übertragung:** Nr. 6, 7, 12 — den guten Kern in `ff.py` zum einzigen Weg machen.

---

## Was gut ist und so bleiben soll

- **Originale werden nie angefasst**, jede Kopie wird geprüft; Löschen ist an `gehoert_monk`/Upload-Fingerprints gebunden (symlink-sicher).
- **Handyseite:** CSP per Hash, Host-Allowlist, Origin-Prüfung, SameSite/HttpOnly-Cookies, Upload-Stückelung mit Fortsetzung und Freiplatz-Reserve, Rate-Limiting mit exponentiellem Backoff — über dem üblichen Stand von Hobby-Servern.
- **Router:** Schlüssel folgt keinen Redirects; Herkunftsbindung des gespeicherten Schlüssels an seinen Server (Fix A3).
- **Modelle:** `personen.py` mit SHA-Pinnung als Vorbild; Revisionen der übrigen Modelle sind als voller SHA gepinnt.
- **FFmpeg-Wächter** (`ff._Aufsicht`/`lauf`): Hängeerkennung über CPU+IO-Fortschritt statt starrer Timeouts — originell und wirksam, nur nicht überall eingesetzt (Nr. 6).
- **Sprachkorpus** (`saetze.json` + Blindprobe + Messskript) und der ehrliche Umgang von `STATUS.md`/`WEGPLAN.md`/`TODO.md` mit offenen Punkten — die meisten der hier gelisteten Findings sind formal als „offen“ bereits im `WEGPLAN` vermerkt; diese TODO macht sie nur priorisiert und umsetzbar.

---

## Empfohlene Reihenfolge

### Sprint 1 — Quick Wins mit großer Wirkung (ca. 1 Tag gesamt)

1. **Nr. 17** Lizenz + PyPI-Metadaten (5 Min., Außenwirkung maximal).
2. **Nr. 3** HTTP nur für Loopback im Router (klein, sofort sicherer).
3. **Nr. 9** Größen-Caps für DOCX/Timeline-Parser (klein).
4. **Nr. 8** Ein einziger Schreib-Helfer (PID-Temp + Verzeichnis-fsync) für alle JSON-Schreiber (klein).
5. **Nr. 2 (Teile)** Widerruf/Version + `Secure` nicht mehr vom Client-Header abhängen (klein–mittel).
6. **Nr. 21** Tags ab jetzt vergeben.

### Sprint 2 — Robustheit der Ausführung (ca. 2–4 Tage)

7. **Nr. 6** Alle Subprozesse durch den verallgemeinerten `lauf()`-Helfer mit Prozessgruppe führen (Bibliothek/Wissen/Drehbuch/Tagebuch/Sehen).
8. **Nr. 7** Chunking für `sprache.py`/`musik.py`; Dauer-Budget vor `roh=True`-Aufrufen.
9. **Nr. 12** Upload-Veröffentlichung per Hardlink statt leerer Platzhalter.
10. **Nr. 10 + Nr. 11** Korrupte Pläne sichtbar machen; schlankes Logging an den Fallback-Stellen.

### Sprint 3 — Test- & CI-Infrastruktur (ca. 3–5 Tage, dann laufend)

11. **Nr. 14 + Nr. 18** Marker/Lanes, Coverage-Baseline, Fast-Lane bei PR, volle Matrix als Nightly, Caches + SHA-gepinnte Actions, Sharding ohne Dateinamen-Listen.
12. **Nr. 15 + Nr. 16** Negativtests für Parser; Nebenläufigkeitstests für Uploads/SSE.
13. **Nr. 13** Golden Corpus mit echten Aufnahmen (Beschaffung ist der lange Teil — früh parallel starten).

### Sprint 4 — Vertrauens- & Wartbarkeitsetappe (ca. 1 Woche+, schrittweise)

14. **Nr. 1 + Nr. 5** Signierte Releases/Tags, gehashte Lockfiles im Installer, Hash-Manifest für Modelle, Dependabot + `pip-audit`.
15. **Nr. 4** MCP-Hints ehrlich + Out-of-Band-Freigabe für Egress/Biometrie.
16. **Nr. 19 + Nr. 22** `SECURITY.md`/`CONTRIBUTING.md`, Doku-Konsolidierung, englische Einstiegs-Stufe.
17. **Nr. 20** Typgrenzen an den Modulrändern annotieren, Ruff erweitern, `bau.py`/`app.py` entlang der Lazy-Import-Nähte schneiden — jeweils als eigene, testgedeckte Etappe nach `WEGPLAN`-Regel 2 („Fehler zuerst als Test“).

---

### Checkliste (kompakt, zum Abarbeiten)

#### P0 — Sicherheit

- [ ] **1** Selbst-Aktualisierung: signierte Tags + gehashte Lockfiles + `pip-audit`/Dependabot — `monk/aktuell.py`, `install.sh`, `pyproject.toml`
- [ ] **2** Session-Widerruf, kürzere Laufzeiten, `Secure` unabhängig von Client-Headern, XFF nur von vertrautem Proxy — `monk/app.py`
- [ ] **3** `http://` nur Loopback für `MONK_LLM_URL` — `monk/router.py`
- [ ] **4** MCP-Hints ehrlich + Zustimmung außerhalb der Modell-Reichweite für Egress/Biometrie — `monk/mcp.py`
- [ ] **5** SHA-256-Manifest für SigLIP2-/Whisper-Dateien — `monk/sehen.py`, `monk/sprache.py`

#### P1 — Korrektheit/Robustheit

- [ ] **6** Alle Subprozesse über Watchdog + Prozessgruppe (keine Roh-`Popen`/Timeout-losen Aufrufe) — `monk/bibliothek.py`, `monk/wissen.py`, `monk/drehbuch.py`, `monk/tagebuch.py`, `monk/ff.py`
- [ ] **7** Kein Gesamt-Buffering langer Streams (Chunking für Sprache/Musik/Kamera) — `monk/sprache.py`, `monk/musik.py`, `monk/kamera.py`
- [ ] **8** Einheitlicher atomarer Schreib-Helfer inkl. Verzeichnis-fsync + PID-Temp — `monk/projekt.py`
- [ ] **9** Größen-Caps für DOCX/Timeline-XML-Parser — `monk/drehbuch.py`, `monk/timeline.py`
- [ ] **10** Beschädigte Pläne sichtbar statt stumm; Typ-Grobprüfung in `plan_laden` — `monk/app.py`, `monk/projekt.py`, `monk/schema.py`
- [ ] **11** Logging an Fallback-`except`-Stellen; Degradierung sichtbar — `monk/app.py`, `monk/bibliothek.py`, u. a.
- [ ] **12** Upload-Platzhalter durch Hardlink-Veröffentlichung ersetzen — `monk/app.py`

#### P2 — Tests

- [ ] **13** Golden Corpus mit echten Aufnahmen (Nightly) — `tests/hilfen.py`, `WEGPLAN.md`
- [ ] **14** Marker (`fast/slow/integration`) + Coverage-Baseline + `app.html`-Smoke-Test — `pyproject.toml`, `tests/`
- [ ] **15** Negativ-/Robustheitstests für alle Parser — `monk/projekt.py`, `monk/drehbuch.py`, `monk/timeline.py`, `monk/wissen.py`
- [ ] **16** Nebenläufigkeits-/Lasttests (Upload-Reserve, SSE, Thread-Limit) — `monk/app.py`

#### P3 — DX / Doku / Wartbarkeit

- [ ] **17** Eigene `LICENSE` + vollständige PyPI-Metadaten — Repo-Root, `pyproject.toml`
- [ ] **18** CI-Fast-Lane, Marker-Sharding statt Dateinamen, Caches, Actions per SHA pinnen — `.github/workflows/`
- [ ] **19** `SECURITY.md` + `CONTRIBUTING.md`; Status-Doku konsolidieren — Repo-Root
- [ ] **20** Typannotationen an Modulgrenzen, Ruff erweitern, God-Module schneiden — `monk/*.py`
- [ ] **21** Release-Tags vergeben (ab `v0.4.0`) — Git
- [ ] **22** Englische Einstiegs-Doku (README-Kurzfassung, CONTRIBUTING) — `README.md`

---

*Zusammengeführt am 27.12.2026 aus `TODO.md` (Audit 24.12.2026, Archiv im Anhang) und `toto.md` (Audit 27.12.2026, Teil 1). Jeder Punkt wird nach der Regel aus `WEGPLAN.md` erst mit einem fehlschlagenden Test begonnen und mit `./testen.sh` auf beiden Ubuntu-Ständen verifiziert, bevor er abgehakt wird.*

---

## Teil 2 — Archiv: Audit vom 24. Dezember 2026 (vollständig übernommen)

## To-do aus der Prüfung vom 24. Dezember 2026

Geprüft: Idee, alte Reste, Umsetzung, Aufbau, Fehler, Lücken und Ausbau. Stand des Programms: `c7e572e`. Alle 936 Tests liefen dabei durch (Python 3.13, FFmpeg 6.1). Die Fehler unten deckte also noch kein Test ab.

**Stand jetzt:** 59 von 60 Punkten sind erledigt, alle Fehler aus A und B jeweils mit Test. Offen ist nur, die zehn alten Zweige zu löschen (C9). Zwei Fehler kamen beim Abarbeiten dazu und sind ebenfalls behoben:

- Liefen beim allerersten Start zwei Projekte zugleich, stürzte monk ab, danach bei jedem Lauf. Aufgefallen auf GitHub, lokal dreimal von drei nachgestellt.
- Der Hinweis auf Dateinamen in alter Kodierung kam nicht mehr. Aufgefallen im vollen Testlauf.

**Kurz gesagt:** Die Idee trägt und der Kern läuft. Am dringendsten war Etappe A, sie ist erledigt. Das Sprachverstehen ist in kleine, benannte Schritte zerlegt.

**So liest du die Liste**

- *Nachgestellt*: Ich habe es ausgeführt und gesehen. *Gelesen*: steht so im Code, nicht ausgeführt.
- Aufwand: klein (unter einer Stunde), mittel (ein halber Tag), groß (mehrere Tage). Das ist geschätzt.
- Jeder Fehler bekommt zuerst einen Test, der ihn zeigt (Regel aus `WEGPLAN.md`).
- Was schon im `WEGPLAN.md` offen war, steht ganz unten nur als Verweis.

### A. Zuerst: Arbeit geht verloren oder es passiert still das Falsche

- [x] **A1. Nach einem Fehlschlag hängt das Projekt fest.** *Nachgestellt.* `monk aendere P --lut fehlt.cube` meldet richtig, dass die Datei fehlt, hat die Fassung aber schon gespeichert. Danach scheitert auch „Szene 1 raus“ mit derselben Meldung, weil jede Änderung auf der letzten Fassung aufbaut. Ebenso legt `MONK_AUSGABE=quatsch monk render P` bei jedem Versuch eine leere Fassung an. Stelle: `monk/cli.py:181`. Vorschlag: Ziel, LUT und Musik vor dem Speichern prüfen. Scheitert das Rendern trotzdem, die neue Fassung wieder wegnehmen oder als „nicht fertig“ kennzeichnen und beim Weiterarbeiten überspringen. Aufwand klein bis mittel. **Erledigt:** Eine Fassung wird erst gespeichert, wenn ihr Video fertig ist.
- [x] **A2. Ein falscher KI-Schlüssel lässt sich nicht ersetzen.** *Nachgestellt.* monk sagt „Neu eintragen: monk ki --einrichten“. Dieser Befehl nimmt aber immer den alten Schlüssel und scheitert wieder. Stelle: `monk/ki.py:50`. Vorschlag: Beim Einrichten den alten Schlüssel nur als Vorschlag anbieten und nach einer Ablehnung neu fragen. Aufwand klein. **Erledigt:** Nach einer Ablehnung fragt monk neu, bis zu dreimal.
- [x] **A3. Der alte Schlüssel geht an eine fremde Adresse.** *Nachgestellt.* `monk ki --einrichten --url http://anderer-server` schickt den gespeicherten Schlüssel ungefragt dorthin. Stelle: `monk/ki.py:50`. Vorschlag: Bei neuer Adresse immer neu fragen. Aufwand klein, zusammen mit A2. **Erledigt:** Ein gespeicherter Schlüssel geht nur noch an seinen eigenen Server.
- [x] **A4. Zwei verschiedene Videos werden verwechselt.** *Nachgestellt.* Gleicher Name, gleiche Größe und gleiche Zeit in zwei Unterordnern: Beim zweiten Lauf hielt monk den roten Clip für den blauen. Selten, aber möglich bei mehreren Karten mit `C0001`. Betrifft auch Beschreibungen, Mitschriften und Fotos. Stellen: `monk/material.py:47`, `monk/bibliothek.py:698`. Vorschlag: Ein kleines Stück vom Anfang und Ende der Datei mitrechnen, wie es die Handyseite beim Hochladen schon tut. Aufwand mittel, weil alte Zwischenspeicher gültig bleiben sollen. **Erledigt:** Ein Stück vom Anfang und Ende der Datei zählt jetzt mit. Alte Zwischenspeicher gelten weiter, außer zwei Dateien passen darauf.
- [x] **A5. Alter Übergang nach getauschtem Clip.** *Nachgestellt.* Wird ein Clip durch einen gleich großen ersetzt, bemerkt das zwar seine eigene Szene, nicht aber der Übergang danach. Stelle: `monk/rendern.py:103`, dort fehlt die Änderungszeit. Aufwand klein. **Erledigt:** Die Änderungszeit zählt jetzt mit.

#### Sätze, die monk still falsch versteht

Alle *nachgestellt*. Das verletzt die eigene Regel „Nicht still raten“. Am besten zuerst als Tests in `tests/begriffe.txt` oder `tests/test_verstehen.py`.

- [x] **A6. „jede zweite Szene raus“** entfernt nur Szene 2, „jede dritte Szene austauschen“ tauscht nur Szene 3. **Erledigt:** Gilt jetzt bis zum Ende des Videos, auch mit „außer 4“.
- [x] **A7. „das Auto in Szene 4 weg“** und „den Mann in Szene 2 raus“ werfen die ganze Szene raus. monk sollte sagen, dass es nichts aus einem Bild entfernen kann, und Austauschen anbieten. **Erledigt:** monk sagt, dass es aus einem Bild nichts entfernen kann, und bietet zwei Wege an.
- [x] **A8. „am Ende ausblenden“, „am Ende schwarz“, „am Ende abrupt“, „am Ende Musik ausblenden“** suchen ein Bildmotiv mit diesem Namen. Dabei blendet monk am Schluss ohnehin aus. **Erledigt:** Ausblenden erkennt monk als etwas, das es immer tut. Ein hartes Ende lehnt es ehrlich ab.
- [x] **A9. „Untertitel kleiner“, „Untertitel gelb“** schalten Untertitel samt Originalton ein. „Text am Anfang kleiner“ sucht ein Bild namens „kleiner“. **Erledigt:** monk sagt, dass sich die Schrift nicht einstellen lässt, und schaltet nichts um.
- [x] **A10. „4:5 für Instagram“** wird ohne Hinweis zu 9:16, „im Format 4:5“ und „21:9“ verschwinden ganz. Mindestens melden, besser gleich können (siehe D4). **Erledigt:** 4:5, 21:9 und 4:3 gehen. Andere Formate lehnt monk ab und nimmt das nächstliegende.
- [x] **A11. „2 Minuten 30 im Kino-Look“** ergibt 2:00 statt 2:30. „2 Minuten 30, hochkant“ stimmt dagegen. **Erledigt:** „2 Minuten 30“ gilt jetzt überall als 2:30.
- [x] **A12. „mit Titel Sommer 2026 und Abspann Danke“** ergibt den Titel „Sommer 2026 und“. **Erledigt:** Der Titel hört vor „und Abspann“ auf.
- [x] **A13. „Musik von Queen, 1 Minute“** sucht am Satzanfang ein Bild von „Queen“. Mit „mit“ davor klappt es. **Erledigt:** „Musik von Queen“ sucht jetzt einen Song.
- [x] **A14. „am Anfang bitte nicht so dunkel“** macht das ganze Video heller, nicht nur den Anfang. **Erledigt:** Nach der Vorschau wird nur die erste Szene heller. Im allerersten Auftrag gibt es noch keine Szenen, dort meidet monk dunkle Stellen.
- [x] **A15. „letzte Weihnachten“** bei der Suche meint jedes Jahr, und „letzte“ wird als Bildinhalt gesucht. „31. Februar“ sucht im ganzen Februar. **Erledigt:** „letzte Weihnachten“ meint die letzten, und einen 31. Februar meldet monk als falsches Datum.
- [x] **A16. Lob wird als Tadel gelernt.** „Tempo perfekt zu dem Lied“ zählt als schlechte Note fürs Tempo, weil „zu “ als Kritik gilt. Stelle: `monk/gedaechtnis.py:32`. Vorschlag: „zu“ nur vor einem Eigenschaftswort wie „schnell“ oder „lang“ werten. **Erledigt:** Lob mit „zu“ zählt nicht mehr als Kritik.
- [x] **A17. „quadratisch und hochkant“** wird ohne Hinweis zu hochkant. *Nachgestellt.* Bei zwei verschiedenen Formaten sollte monk nachfragen. **Erledigt:** monk meldet, dass zwei Formate genannt sind.
- [x] **A18. „Titel Neubau größer“** macht „Neubau größer“ zum Titel. „Szene 2 raus“ im allerersten Auftrag sucht ein Bild namens „raus“, „am Ende der Text Danke“ ein Bild namens „Text“. *Nachgestellt.* **Erledigt:** Alle drei Sätze werden jetzt richtig behandelt.

### B. Kleinere Fehler

- [x] **B1.** Bei falschem Schlüssel fragt das Gespräch dreimal nach statt einmal. *Nachgestellt.* `monk/gespraech.py:1228` vergleicht `code` (ein Wort) statt `status` (die Zahl). **Erledigt.**
- [x] **B2.** Während monk rechnet, sind auch reine Lesebefehle wie `monk suche` und `monk zeig` gesperrt. *Nachgestellt.* Stelle: `monk/projekt.py:31`. Lesen sollte immer gehen. **Erledigt:** Lesende Befehle gehen immer.
- [x] **B3.** Unerwartete Fehler erscheinen als langer englischer Programmtext. *Gelesen.* `monk/cli.py:1159` fängt nur bekannte Fehler ab. Ein kurzer Satz und eine Protokolldatei wären besser, `MONK_DEBUG=1` zeigt dann alles. **Erledigt:** Ein kurzer Satz, Genaueres steht in `fehler.log`. `MONK_DEBUG=1` zeigt alles.
- [x] **B4.** Eine Untertitelzeit kann „0:00:60.00“ heißen statt „0:01:00.00“. *Nachgestellt* an der Rechenformel, `monk/wissen.py:156`. **Erledigt.**
- [x] **B5.** Die Handyseite wählt die Tonspur einfacher aus als der Schnitt und kann bei iPhone-Raumklang die falsche nehmen. *Gelesen.* `monk/app.py:199` gegen `monk/ff.py:102`. **Erledigt:** Beide wählen die Tonspur jetzt gleich.
- [x] **B6.** Beim Speichern von Gedächtnis und Einstellungen fehlt die Absicherung gegen Stromausfall, die Schnittpläne schon haben. *Gelesen.* `monk/gedaechtnis.py:69`, `monk/router.py:257`, `monk/app.py:670`. **Erledigt.**
- [x] **B7.** `monk suche P ""` liefert irgendeinen Treffer statt zu fragen, was gesucht wird. *Nachgestellt.* **Erledigt:** monk fragt, was gesucht wird.
- [x] **B8.** Aufrufe von FFmpeg haben kein Zeitlimit. Eine hängende Datei oder ein Netzlaufwerk hält monk für immer an. *Gelesen*, rund 20 Stellen. **Erledigt:** Alle Aufrufe haben ein Zeitlimit.
- [x] **B9.** Hinter `tailscale serve` kommen alle Anmeldungen von derselben Adresse. Vertippt sich ein Gerät zu oft, sind alle ausgesperrt. *Gelesen*, `monk/app.py`. **Erledigt.**
- [x] **B10.** Beim Laden des Bildmodells erscheinen englische Warnungen des Anbieters. *Nachgestellt.* **Erledigt.**
- [x] **B11.** `monk blick` verweist für `MONK_LLM_URL` auf die README, dort steht der Name nicht. *Nachgestellt*, `monk/urteil.py:22`. Besser auf `monk ki --einrichten` verweisen. **Erledigt.**
- [x] **B12. Viele Clips machen jeden Befehl langsam.** *Nachgestellt* mit 500 kurzen Clips, alles schon gesichtet: Eine Suche dauert 30 Sekunden, davon 27 nur dafür, jede Datei erneut mit `ffprobe` zu vermessen. Stelle: `monk/ff.py:140`. Die Eckdaten gehören zum Zwischenspeicher (steht auch im Wegplan, ist hier aber der größte Hebel). Sonst lief es mit 500 Clips gut: höchstens 385 MB Arbeitsspeicher. Der Rechner war beim Messen durch Tests ausgelastet, allein wird es schneller sein. Aufwand klein. **Erledigt:** Die Eckdaten liegen im Zwischenspeicher. Mit 500 kleinen Clips nachgemessen: 2,3 statt 30 Sekunden je Suche, wenn alles schon gesichtet ist.
- [x] **B13. Ein Dateiname im Wunsch trifft die falsche Datei.** Ohne Bildmodell nahm „am Anfang quer1“ ohne Hinweis `quer2.mp4`. Beim Umbau der Formate aufgefallen, noch nicht untersucht. **Erledigt:** Ein genauer Dateiname trifft jetzt genau diese Datei.
- [x] **B14. Ein Test scheitert manchmal.** `test_app.py::test_handlung_verdraengt_offene_frage` meldete in einem Lauf „h264 kann dieses FFmpeg nicht lesen“, in vier weiteren lief er durch. Eine mögliche Ursache ist abgesichert (eine leere Antwort von FFmpeg wird nicht mehr gemerkt), bewiesen ist sie nicht. **Behoben:** Brach FFmpeg mitten in der Liste seiner Formate ab, merkte sich monk die halbe Liste. Jetzt zählt nur eine vollständige Antwort, und es wird einmal nachgefragt. Der Test stellt genau das nach. Dass es damals daran lag, ist sehr wahrscheinlich, aber nicht beweisbar.

### C. Aufbau und alte Reste

- [x] **C1. Vier Dateien sind zu groß.** `gespraech.py` (1351 Zeilen), `app.py` (1244), `cli.py` (1176), `verstehen.py` (1045). Am schwersten wiegen drei Funktionen: `verstehen._klausel` mit rund 290 Zeilen und 95 Verzweigungen, `cli.aendere` mit 68 und `auftrag.regeln` mit 44. Vorschlag für `_klausel`: eine Liste kleiner Regeln, jede mit Namen, Muster und eigenem Test. Dann sieht man, welche Regel gegriffen hat. Aufwand groß, aber der größte Gewinn für alle Punkte A6 bis A15. **Erledigt:** Das Sprachverstehen für Änderungen besteht jetzt aus über 40 kleinen Regeln in `klauseln.py`, `MONK_DEBUG=1` zeigt, welche gegriffen hat. Verglichen mit vorher an 6746 Sätzen: anders sind nur die gewollten zu Musik und Ton am Anfang oder Ende. Aus `cli.py` und `app.py` sind `bau.py` und `ablage.py` herausgelöst. `auftrag.regeln` ruft jetzt elf benannte Schritte der Reihe nach auf, an 1650 Sätzen verglichen: kein Unterschied. `gespraech.py` bleibt eine große Datei, darin ist aber keine Funktion länger als 60 Zeilen.
- [x] **C2. Fachlogik aus `cli.py` herausholen.** Das Gespräch holt sich interne Teile aus `cli` (`gespraech.py:857`), und die Handyseite tauscht dort eine Funktion im laufenden Betrieb aus (`app.py:640`). Besser: ein Modul mit „neu bauen“, „ändern“ und „fertig rechnen“, das alle drei Oberflächen benutzen. Aufwand mittel. **Erledigt:** Neu ist `monk/bau.py`. Befehle, Gespräch und Handyseite rufen genau dieselben Funktionen auf. `aendere` besteht jetzt aus zwölf benannten Schritten.
- [x] **C3. Schnittplan und Auftrag festschreiben.** Beides sind lose Wörterbücher, die Felder stehen nirgends beschrieben. Vorschlag: `dataclass` oder `TypedDict` und eine kurze Beschreibung. Aufwand mittel. **Erledigt:** `monk/schema.py` beschreibt jedes Feld. Die Tests prüfen jeden gelesenen Plan dagegen.
- [x] **C4. Doppeltes zusammenlegen:** Pfad der Einstellungen (mindestens 4 Stellen), Einstellungen schreiben (2), Tonspur wählen (2), HDR umrechnen (2), Fehlertexte bei voller Platte (3), Fingerabdruck einer Datei (2), Frage „Hat diese Szene Originalton?“ (7). **Erledigt:** Jede dieser Fragen wird nur noch an einer Stelle beantwortet.
- [x] **C5. Zwei Lernsysteme nebeneinander.** `regel.py` lernt aus korrigierten Timelines, `gedaechtnis.py` aus Noten. Beide verändern das Tempo. Zusammenführen oder klar festlegen, wer gewinnt. **Entschieden:** Beim Tempo zählt erst der Auftrag, dann die korrigierten Timelines, dann die Noten. „Schneller“ als Wunsch zählt nur noch im Gedächtnis, nicht mehr doppelt.
- [x] **C6. Unbenutztes entfernen:** `auftrag._sekunden`, `gestaltung.form_von`, `gestaltung.ACHTUNG`, der doppelte Import in `material.py:18`. **Erledigt.**
- [x] **C7. Übergangshilfen für alte Zwischenspeicher** (`material._schluessel_alt`, alter Name in `musik.py:37`) mit Ablaufdatum versehen, dann löschen. **Erledigt:** Alle drei sind gekennzeichnet und fallen mit Version 0.5.0 weg.
- [x] **C8. `labor/regula.py` entscheiden.** Es ist der erste Versuch für Sprechpausen und hat keinen Test. Entweder als Grundlage für „Sprache lokal erkennen“ einbauen oder entfernen. **Entschieden:** Entfernt. In der Git-Geschichte ist es weiter zu finden.
- [ ] **C9. Alte Zweige löschen.** Zehn Zweige auf GitHub sind vollständig in `main` enthalten: neun mal `autovideomonk-...` und `gespraech`. **Entschieden:** Sie sollen weg. Alle zehn haben keinen Commit, der in `main` fehlt. Aus der Cloud-Sitzung heraus lehnt GitHub das Löschen ab (Fehler 403), das geht nur von Hand: auf der Zweigseite des Repos oder mit `git push origin --delete NAME`.
- [x] **C10. Sehr lange Zeilen umbrechen.** Über 150 Zeilen sind länger als 200 Zeichen, die längste hat 767. Das macht Vergleiche zwischen Fassungen unlesbar. **Erledigt:** Keine Zeile ist mehr länger als 200 Zeichen, `ruff` achtet darauf. Reiner Umbruch, der Syntaxbaum ist gleich geblieben.

### D. Was fehlt und was man ausbauen kann

- [x] **D1. Aufräumen.** Der Zwischenspeicher wächst ohne Grenze. In meinem kleinen Versuch lagen für Videos von 10 bis 20 Sekunden schon über 400 MB. Vorschlag: `monk aufraeumen ORDNER` und eine Obergrenze. Fassungen und fertige Videos sollten sich auch löschen lassen. Aufwand mittel. **Erledigt:** `monk aufraeumen ORDNER`, alte Fassungen mit `--behalte 3` oder `--fassung 2 4`. Eine feste Obergrenze gibt es bewusst nicht, auf der Handyseite fehlt das Löschen noch (D2).
- [x] **D2. Handyseite: löschen, umbenennen, abbrechen.** Projekte, Dateien und Fassungen lassen sich dort nicht entfernen, laufende Uploads nicht anhalten. Hochgeladene Fotos werden nur gezählt, nicht gezeigt. Aufwand mittel. **Erledigt:** Alles da. Gelöscht wird dort nur, was vom Handy kam und unverändert ist.
- [x] **D3. Handyseite: Format und Ziel wählen.** Beim Rendern gibt es nur Qualität und 4K. Der Knopf heißt „Videos und Musik hochladen“, obwohl Fotos auch gehen. **Erledigt:** Das Format ist unter „Rendern“ wählbar, der Knopf nennt jetzt auch Fotos.
- [x] **D4. Weitere Formate:** 4:5 für den Instagram-Feed, 21:9, feste Bildrate wie 60 Bilder je Sekunde. **Erledigt:** 4:5, 21:9, 4:3 und 24, 25, 30, 50 oder 60 Bilder je Sekunde, im Satz und als `--format` und `--fps`.
- [x] **D5. Logo und eigene Schrift** einblenden, Größe und Platz der Titel ändern. **Erledigt:** „mit Logo unten links“, „Titel größer“, „Titel unten“, `--schrift DATEI`.
- [x] **D6. Lautstärke und Farbe nur für eine Stelle** ändern („am Ende leiser“, „am Anfang heller“). **Erledigt**, auch schon im ersten Auftrag. „Am Ende schwarzweiß“ färbt dort nicht mehr still das ganze Video.
- [x] **D7. `monk doktor` erweitern:** freier Platz, Grafikchip, KI-Server wirklich erreichbar, Version von FFmpeg. **Erledigt.**
- [x] **D8. Speicherbedarf bei langer Musik.** Der Ton wird ganz in den Arbeitsspeicher geladen. *Gelesen*, `monk/rendern.py:151`. **Erledigt:** monk lädt nur noch den Ausschnitt, den das Video braucht. Bei mehreren gemischten Songs lädt es weiter ganze Lieder.
- [x] **D9. Mac und Windows.** Sperren, Prozesse und Installation setzen Linux voraus. Entweder so lassen und deutlich sagen oder Docker anbieten. **Entschieden:** Es bleibt bei Linux. README, `install.sh` und das Programm sagen das klar.

### E. Tests, Doku, Drumherum

- [x] **E1. Das Bildmodell wird nie automatisch geprüft.** Alle Tests schalten es ab. Von Hand geht es: Auto, Baum und Pizza wurden gefunden, der fehlende Hund als „unsicher“ gemeldet. Vorschlag: einmal pro Woche ein Lauf mit Modell und einer Handvoll Bilder. Aufwand klein. **Erledigt:** `tests/test_bildmodell.py` mit fünf echten Fotos, auf GitHub einmal in der Woche. Der Lauf startet erst von selbst, wenn er in `main` ist. Dabei fiel auf, dass `mach --nur-plan` alle Hinweise verschluckte, das ist behoben.
- [x] **E2. Eine Testreihe für Alltagssätze.** Aus A6 bis A16 eine Tabelle „Satz, erwartetes Ergebnis“ machen und laufend ergänzen. Aufwand klein. **Erledigt:** `tests/test_alltagssaetze.py`.
- [x] **E3. Automatische Codeprüfung** (`ruff`) in die GitHub-Prüfung aufnehmen. Dort fehlen auch Läufe mit Python 3.13 und für Zweige, die mit `claude/` beginnen. **Erledigt:** Codeprüfung und Python 3.13 laufen mit. Zweige mit `claude/` prüft GitHub, sobald es einen Pull Request gibt.
- [x] **E4. Gemeinsame Testhilfen** in eine `conftest.py`. Heute holen sich elf Testdateien ihre Bausteine aus `test_monk.py`. **Erledigt:** `tests/hilfen.py` und `tests/conftest.py`.
- [x] **E5. Tests schneller machen.** Mit drei Läufen gleichzeitig (`pytest-xdist`, `pytest -n 3`) brauchten alle Tests 24 Minuten statt der genannten Stunde, obwohl nebenher noch anderes rechnete. Allein `test_ausgabe_nach_wunsch` dauert fast fünf Minuten und ließe sich aufteilen. **Erledigt:** Auf GitHub laufen zwei Tests zugleich, der langsamste braucht noch 69 Sekunden statt fast fünf Minuten.
- [x] **E6. Feste Versionen der Zusatzpakete.** Es gibt nur Mindestversionen. Ein neues Paket kann eine frische Installation brechen, ohne dass sich hier etwas ändert. **Erledigt:** Jedes Paket hat jetzt auch eine Obergrenze.
- [x] **E7. Lizenz festlegen.** Es gibt keine. Solange das Repo privat ist, eilt es nicht, vor einer Veröffentlichung ist es Pflicht. Die README setzt mit `git clone` schon jetzt voraus, dass jemand Zugriff hat. **Entschieden:** Das Projekt bleibt privat, deshalb vorerst keine Lizenz. Vor einer Veröffentlichung nachholen.
- [x] **E8. Versionsnummer und Änderungsliste.** Es steht seit Beginn 0.1.0 da. **Erledigt:** 0.2.0 und `CHANGELOG.md`.
- [x] **E9. Doku nachziehen.** In `AGENTS.md` fehlen neun Dateien (`gestaltung`, `handwerk`, `katalog`, `laenge`, `projekt`, `regel`, `timeline`, `titel`, `urteil`). Nicht beschrieben sind `--ohne-nummern`, `--ohne-erfahrung`, `--ohne-bildmodell`, `--plan` und die meisten `MONK_...`-Einstellungen. **Erledigt.**

### Schon im Wegplan offen

Nicht doppelt aufgeführt, gilt weiter: siehe `WEGPLAN.md`. Nach dieser Prüfung würde ich dort vorziehen:

1. ~~„Kein Obst mehr“ nach der Vorschau, „Ohne Stuttgart“ und „keine Gesichter mehr“.~~ **Erledigt.** Ist das Motiv in keiner Szene sicher zu sehen, sagt monk das und fragt nach der Nummer.
2. ~~Unverstandene Sätze sammeln, denn das füttert E2 von selbst.~~ **Erledigt:** `monk saetze`, die Liste bleibt auf dem Rechner.
3. Export mit Titeln und den übrigen Übergängen. Zeitlupe, Originalton und weiche Blenden kommen im Schnittprogramm schon an.

### Was gut ist und so bleiben soll

- Originale werden nie angefasst, jede Kopie wird geprüft.
- Beschädigte Videos, leere Ordner und kaputte Pläne führten in meinen Versuchen zu klaren, deutschen Meldungen.
- Die Handyseite ist gut abgesichert und lief im Versuch ohne Fehlermeldungen.
- Bild und Ton hängen nur an Bildnummern. In meinen Versuchen gab es keinen Versatz.
- Der `WEGPLAN.md` ist ehrlich und aktuell.

### Wie es weitergeht

Alles, was ohne dich geht, ist abgehakt. Neue Funktionen stehen in `WEGPLAN.md`, als Nächstes kommt die Prüfung mit echten Aufnahmen.
