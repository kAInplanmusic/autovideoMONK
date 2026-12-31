"""monk als Werkzeugkasten für Agenten (MCP über Standardeingabe), etwa für Hermes: hermes mcp add monk --command monk --args mcp

Jedes Werkzeug ruft denselben Befehl auf, den auch ein Mensch eintippt. Lange Arbeiten laufen als Auftrag weiter, auch wenn der Agent neu startet,
und lassen sich mit „stand“ abfragen. So läuft kein Agent mehr in eine Zeitgrenze und hält monk für abgestürzt.
Bilder und Ton gibt monk hier nie heraus, nur Text und Dateinamen.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import MonkFehler, __version__, erlaubnis
from .projekt import einstellungsdatei

FASSUNGEN = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
WARTE = 25              # so lange wartet ein Aufruf auf das Ergebnis, danach kommt die Auftragsnummer
ZEICHEN = 6000          # so viel Text geht höchstens an den Agenten
ERKLAERUNG = """monk schneidet Videos aus einem Ordner. Üblicher Weg: zeig, dann mach (Musikvideo, Reise, Reel) oder rede (jemand spricht) oder kameras (mehrere Kameras) \
oder drehbuch (nach einem Text), dann aendere mit den Worten des Menschen, am Schluss fertig. \
Gib Wünsche wörtlich weiter und erfinde nichts dazu. Kommt eine Auftragsnummer zurück, frag mit stand nach, \
starte dieselbe Arbeit nicht noch einmal. Vor einem neuen Video lohnt erinnere: Es zeigt, was der Mensch früher gemacht und gemocht hat."""

_O = {"type": "string", "description": "Projektordner mit den Videos"}
_V = {"type": "boolean", "description": "true (Vorgabe): schnelle kleine Vorschau. false: volle Qualität"}
_T = lambda t: {"type": "string", "description": t}
_AN = lambda t: {"type": "boolean", "description": t}
_vor = lambda a: [] if a.get("vorschau") is False else ["--vorschau"]


def _schalter(a, **namen):
    """Felder in Schalter: True -> --name, Text und Zahl -> --name=wert. Mit Gleichheitszeichen kann ein Wert nie selbst ein Schalter sein."""
    aus = []
    for feld, schalter in namen.items():
        w = a.get(feld)
        aus += [schalter] if w is True else [f"{schalter}={w}"] if w not in (None, False, "") else []
    return aus


# Name: (Beschreibung, Felder, Pflichtfelder, Befehl daraus)
WERKZEUGE = {
    "zeig": ("Was liegt im Ordner? Clips, Längen, was zu sehen ist, Musik", {"ordner": _O}, ["ordner"], lambda a: ["zeig", "--", a["ordner"]]),
    "suche": ("Stelle im Material suchen, nach Inhalt, Zeit, Ort, Farbe oder Gesagtem", {"ordner": _O, "text": _T("z. B. rote Autos vom Samstag")}, ["ordner", "text"],
              lambda a: ["suche", "--", a["ordner"], a["text"]]),
    "mach": ("Video aus einem Satz bauen, geschnitten auf den Takt der Musik", {"ordner": _O, "auftrag": _T("der Wunsch in den Worten des Menschen"),
              "ablauf": _T("dein Plan als JSON, wie ablauf es verlangt. Leer: monk plant selbst"), "vorschau": _V}, ["ordner", "auftrag"],
             lambda a: ["mach", *_schalter(a, ablauf="--ablauf"), *_vor(a), "--", a["ordner"], a["auftrag"]]),
    "ablauf": ("Du führst Regie: Liste aller Einstellungen mit Nummern, Themen und Bildgröße. Antworte mit dem verlangten JSON im Feld ablauf von mach, bei gleichem Auftrag. "
               "Lohnt sich, wenn das Video eine Geschichte erzählen soll", {"ordner": _O, "auftrag": _T("derselbe Wunsch wie danach bei mach")}, ["ordner", "auftrag"],
               lambda a: ["ablauf", "--", a["ordner"], a["auftrag"]]),
    "rede": ("Sprechvideo schneiden: Pausen, Ähms und doppelte Anläufe weg. Mit nur_text zuerst die nummerierten Sätze ansehen",
             {"ordner": _O, "nur_text": _AN("nur zeigen, was gesagt wurde"), "raus": _T("Satznummern weglassen, z. B. 3,5-7"), "nur": _T("nur diese Satznummern"),
              "rein": _T("diese Sätze doch behalten"),
              "wort": _T("nur die Stellen, an denen dieses Wort fällt"), "skript": _T("Textdatei im Projektordner"),
              "untertitel": _AN("mit Untertiteln"), "naeher": _AN("jedes zweite Stück näher heran"),
              "musik": _T("Song leise darunter"),
              "ton_rein": _AN("Rauschen mindern"), "format": _T("16:9, 9:16, 1:1, 4:5"), "vorschau": _V}, ["ordner"],
             lambda a: ["rede", *_schalter(a, nur_text="--text", raus="--raus", nur="--nur", rein="--rein", wort="--wort", skript="--skript", untertitel="--untertitel",
                                          naeher="--naeher", musik="--musik",
                                          ton_rein="--ton-rein", format="--format"), *_vor(a), "--", a["ordner"]]),
    "drehbuch": ("Video nach einem Text schneiden: Sprechertext, Drehbuch oder Regieanweisung als Datei im Ordner. "
                 "Mit nur_liste zuerst zeigen, welche Aufnahmen da sind und was fehlt, das geht auch ohne Material",
                 {"ordner": _O, "text": _T("Textdatei im Projektordner, ohne Angabe die einzige"), "stimme": _T("Sprachaufnahme im Projektordner"),
                  "wunsch": _T("fürs ganze Video, z. B. hochkant, warmer Look"),
                  "nur_liste": _AN("nur die Drehliste, kein Video"), "musik": _T("Song leise darunter"), "untertitel": _AN("Text ins Bild schreiben"),
                  "format": _T("16:9, 9:16, 1:1, 4:5"), "vorschau": _V}, ["ordner"],
                 lambda a: ["drehbuch", *_schalter(a, text="--text", stimme="--stimme", nur_liste="--liste", musik="--musik", untertitel="--untertitel", format="--format"),
                            *_vor(a), "--", a["ordner"], *([a["wunsch"]] if a.get("wunsch") else [])]),
    "kameras": ("Mehrere Kameras oder Playback-Takes über den Ton gleichsetzen und umschneiden",
                {"ordner": _O, "ton": _T("Datei, deren Ton zählt"), "laenge": {"type": "number", "description": "Sekunden je Kamera"}, "sprecher": _AN("immer die Kamera beim lautesten Mikrofon"),
                 "format": _T("16:9, 9:16, 1:1, 4:5"), "vorschau": _V}, ["ordner"],
                lambda a: ["kameras", *_schalter(a, ton="--ton", laenge="--laenge", sprecher="--sprecher", format="--format"), *_vor(a), "--", a["ordner"]]),
    "aendere": ("Letzte Fassung ändern, oder mit version eine bestimmte, zum Beispiel die gewählte Variante. In normaler Sprache", {
        "ordner": _O, "wunsch": _T("z. B. Szene 3 austauschen, Musik leiser, Wackler raus. Im Sprechvideo auch: Satz 3 raus, Satz 4 wieder rein"),
        "version": {"type": "integer", "description": "Nummer der Fassung, sonst die neueste"}, "vorschau": _V}, ["ordner", "wunsch"],
                lambda a: ["aendere", *_schalter(a, version="--version"), *_vor(a), "--", a["ordner"], a["wunsch"]]),
    "fertig": ("Letzte Fassung in voller Qualität rechnen", {
        "ordner": _O, "version": {"type": "integer", "description": "sonst die neueste. Nach varianten immer die Nummer, die der Mensch gewählt hat: Daraus lernt monk"}}, ["ordner"],
               lambda a: ["render", *_schalter(a, version="--version"), "--", a["ordner"]]),
    "warum": ("Warum hat monk diese Szenen gewählt?", {"ordner": _O, "szene": {"type": "integer"}}, ["ordner"], lambda a: ["warum", "--", a["ordner"], *([str(a["szene"])] if a.get("szene") else [])]),
    "untertitel": ("Alle Untertitel mit Nummer. Verbessern mit aendere: im Untertitel Fräse statt Fräße, oder Untertitel 3: So ist es richtig", {"ordner": _O}, ["ordner"],
                   lambda a: ["untertitel", "--", a["ordner"]]),
    "looks": ("Alle Farbstimmungen an einem Bild des Projekts, als Bilddatei", {"ordner": _O}, ["ordner"], lambda a: ["looks", "--", a["ordner"]]),
    "varianten": ("Mehrere Vorschauen zum selben Auftrag bauen und nachmessen, wenn der Mensch unentschlossen ist. "
                  "Danach alle zeigen, ihn wählen lassen, nie selbst wählen, und die Nummer an fertig oder aendere geben",
                  {"ordner": _O, "auftrag": _T("wie bei mach"), "anzahl": {"type": "integer", "minimum": 2, "maximum": 4}}, ["ordner", "auftrag"],
                  lambda a: ["varianten", *_schalter(a, anzahl="--anzahl"), "--", a["ordner"], a["auftrag"]]),
    "personen": ("Personen und Tiere beim Namen: zeigt, wer bekannt ist, oder lernt aus einem Ordner mit einem Unterordner je Name. Nur, wenn der Mensch es will",
                 {"beispiele": _T("Ordner mit Beispielbildern zum Lernen"), "projekt": _T("Projektordner: wer ist in welchem Video")}, [],
                 lambda a: ["personen", *(["lerne", "--", a["beispiele"]] if a.get("beispiele") else ["zeige", "--", a["projekt"]] if a.get("projekt") else [])]),
    "mitschreiben": ("Gesprochenes in Text umwandeln, auf diesem Rechner", {"ordner": _O}, ["ordner"], lambda a: ["mitschreiben", "--", a["ordner"]]),
    "beschreibe": ("Clips von einem Bildmodell im Netz beschreiben lassen, für bessere Suche. Dabei verlassen Standbilder den Rechner. "
                   "Geht nur, wenn der Mensch es für dieses Projekt selbst erlaubt hat", {"ordner": _O}, ["ordner"], lambda a: ["beschreibe", "--", a["ordner"]]),
    "bewerte": ("Note des Menschen fürs letzte Video, damit das nächste besser wird. Nie selbst Noten erfinden",
                {"ordner": _O, "note": {"type": "integer", "minimum": 1, "maximum": 5}, "grund": _T("was gut oder schlecht war")}, ["ordner", "note"],
                lambda a: ["bewerte", "--", a["ordner"], str(a["note"]), *([a["grund"]] if a.get("grund") else [])]),
    "erinnere": ("Im Tagebuch suchen: frühere Videos, Wünsche, Noten und Merksätze aus allen Projekten", {"text": _T("z. B. Drehbank schwarzweiß, gestern, Dezember. Leer: das Neueste")}, [],
                 lambda a: ["erinnere", "--lang", "--", *([a["text"]] if a.get("text") else [])]),
    "merke": ("Einen Merksatz des Menschen dauerhaft behalten", {"text": _T("z. B. Bei Reels immer hochkant")}, ["text"], lambda a: ["merke", "--", a["text"]]),
    "lexikon": ("Fachwort nachsehen, deutsch oder englisch, oder einen Namen beibringen: Dann sucht monk bei „Bello“ nach dem braunen Hund",
                {"wort": _T("z. B. Stencil, Dutch Angle, Bello"), "bild": _T("nur zum Beibringen: was man sieht, z. B. brauner Hund")}, ["wort"],
                lambda a: ["lexikon", "--", a["wort"], *([a["bild"]] if a.get("bild") else [])]),
    "geschmack": ("Was sich bei welcher Videoart bewährt hat", {}, [], lambda a: ["gedaechtnis"]),
    "doktor": ("Installation prüfen, wenn etwas nicht geht", {}, [], lambda a: ["doktor"]),
}
EIGENE = {
    "projekte": ("Bekannte Projekte und Ordner nennen", {}, []),
    "stand": ("Wie weit ist ein Auftrag? Wartet bis zu 25 Sekunden auf das Ergebnis. Ohne Nummer: der letzte", {"nummer": {"type": "integer"}}, []),
    "abbrechen": ("Einen laufenden Auftrag beenden", {"nummer": {"type": "integer"}}, ["nummer"]),
}


# --- Aufträge --------------------------------------------------------------------
def _ablage():
    o = einstellungsdatei().parent / "auftraege"
    o.mkdir(mode=0o700, parents=True, exist_ok=True)
    return o


def _nummern():
    return sorted(int(f.stem) for f in _ablage().glob("*.json") if f.stem.isdigit())


def starte(befehl):
    o = _ablage()
    for f in o.iterdir():
        if time.time() - f.stat().st_mtime > 14 * 86400 and re.fullmatch(r"\d+\.(?:json|txt|ende)", f.name):
            f.unlink(missing_ok=True)
    nr = max(_nummern(), default=0) + 1
    while True:             # zwei Agenten zugleich bekommen nie dieselbe Nummer
        try:
            f = os.open(o / f"{nr}.json", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            nr += 1
    # Eine Hülle schreibt mit und hält den Ausgang fest. So überlebt der Auftrag diesen Server.
    p = subprocess.Popen(["sh", "-c", 'b="$1"; shift; umask 077; "$@" >"$b.txt" 2>&1; echo $? >"$b.ende"', "monk", str(o / str(nr)), sys.executable, "-m", "monk.cli", *befehl],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    with os.fdopen(f, "w", encoding="utf-8") as d:
        json.dump({"befehl": befehl[0], "gruppe": p.pid, "seit": time.time()}, d)
    return nr, p


def _laeuft(gruppe, nr):
    """Gehört die Prozessgruppe noch zu diesem Auftrag? Nach einem Neustart des Rechners kann die Nummer etwas anderem gehören."""
    try:
        zeile = Path(f"/proc/{gruppe}/cmdline").read_bytes()
        if not zeile:           # gerade erst gestartet: Der Name steht noch nicht da. Bei einem beendeten Prozess (Z) kommt er nicht mehr.
            return Path(f"/proc/{gruppe}/stat").read_text().rsplit(")", 1)[1].split()[0] not in "ZX"
        return str(_ablage() / str(nr)).encode() in zeile.split(b"\0")
    except OSError:
        return False


def stand(nr=None, warten=WARTE, prozess=None):
    alle = _nummern()
    if nr is None and not alle:
        raise MonkFehler("Es gibt noch keinen Auftrag.")
    nr = alle[-1] if nr is None else nr
    b = _ablage() / str(nr)
    try:
        d = json.loads(b.with_name(f"{nr}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise MonkFehler(f"Auftrag {nr} gibt es nicht.")
    text = lambda: b.with_name(f"{nr}.txt").read_text(encoding="utf-8", errors="replace").strip() if b.with_name(f"{nr}.txt").exists() else ""
    ende, bis = b.with_name(f"{nr}.ende"), time.monotonic() + warten
    while not ende.exists() and _laeuft(d["gruppe"], nr) and time.monotonic() < bis:
        time.sleep(.2)
    if prozess is not None:
        prozess.poll()
    lebt = _laeuft(d["gruppe"], nr)         # zuerst fragen: Wird er genau jetzt fertig, steht danach das Ende da
    if ende.exists():
        code = ende.read_text().strip()
        t = text()
        return (t if len(t) <= ZEICHEN else t[:ZEICHEN // 3] + "\n[...]\n" + t[-ZEICHEN * 2 // 3:]) or "Erledigt.", code not in ("0", "3")
    if not lebt:
        return f"Auftrag {nr} ({d['befehl']}) wurde beendet, bevor er fertig war.\n{text()[-1500:]}", True
    letzte = "\n".join(text().splitlines()[-4:])
    return f"Auftrag {nr} ({d['befehl']}) läuft seit {time.time() - d['seit']:.0f} s und braucht noch. Frag gleich wieder mit stand, Nummer {nr}. Nicht neu starten.\n{letzte}", False


def _brich_ab(nr):
    f = _ablage() / f"{nr}.json"
    if not f.exists():
        raise MonkFehler(f"Auftrag {nr} gibt es nicht.")
    g = json.loads(f.read_text(encoding="utf-8"))["gruppe"]
    if not _laeuft(g, nr):
        return f"Auftrag {nr} läuft nicht mehr."
    os.killpg(g, signal.SIGTERM)
    return f"Auftrag {nr} beendet. Was schon gesichtet und gerechnet ist, bleibt für den nächsten Lauf."


# --- Werkzeuge -------------------------------------------------------------------
def _ordner(o):
    """Ganzer Pfad, oder ein Name im Hauptordner MONK_PROJEKTE"""
    haupt = os.environ.get("MONK_PROJEKTE")
    p = Path(o).expanduser()
    p = p if p.is_absolute() else Path(haupt or ".").expanduser() / p
    if not p.is_dir():
        raise MonkFehler(f"Den Ordner {p} gibt es nicht. Bekannte Projekte nennt das Werkzeug projekte.")
    return str(p.resolve())


def _projekte():
    from . import bibliothek
    haupt = os.environ.get("MONK_PROJEKTE")
    da = {str(x) for x in bibliothek.projekte() if x.is_dir()}
    if haupt and Path(haupt).expanduser().is_dir():
        da |= {str(x.resolve()) for x in Path(haupt).expanduser().iterdir() if x.is_dir() and not x.name.startswith(".")}
    return "\n".join(sorted(da)) or "Ich kenne noch kein Projekt. Nenn mir den ganzen Pfad des Ordners."


def _pruefe(name, felder, pflicht, a):
    arten = {"string": str, "boolean": bool, "integer": int, "number": (int, float)}
    if fremd := [k for k in a if k not in felder]:
        raise MonkFehler(f"{name} kennt {', '.join(fremd)} nicht. Es gibt: {', '.join(felder) or 'keine Angaben'}.")
    for k in pflicht:
        if a.get(k) in (None, ""):
            raise MonkFehler(f"Es fehlt: {k} ({felder[k].get('description', '')}).")
    for k, w in a.items():
        if w is not None and (not isinstance(w, arten[felder[k]["type"]]) or isinstance(w, bool) and felder[k]["type"] != "boolean" or isinstance(w, str) and "\0" in w):
            raise MonkFehler(f"{k} hat die falsche Art, erwartet: {felder[k]['type']}.")


def rufe(name, a, warten=WARTE):
    """(Text, ist ein Fehler)"""
    if name in EIGENE:
        _pruefe(name, *EIGENE[name][1:], a)
        return (_projekte(), False) if name == "projekte" else stand(a.get("nummer"), warten) if name == "stand" else (_brich_ab(a["nummer"]), False)
    if name not in WERKZEUGE:
        raise MonkFehler(f"Das Werkzeug {name} gibt es nicht. Vorhanden: {', '.join([*WERKZEUGE, *EIGENE])}")
    _, felder, pflicht, befehl = WERKZEUGE[name]
    _pruefe(name, felder, pflicht, a)
    if "ordner" in felder:
        a = {**a, "ordner": _ordner(a["ordner"])}
    if name == "beschreibe":
        erlaubnis.brauche(a["ordner"], "Standbilder", mensch=False)
    nr, p = starte(befehl(a))
    return stand(nr, warten, p)


def _liste():
    aus = []
    for name, (text, felder, pflicht, *_) in {**WERKZEUGE, **EIGENE}.items():
        lesen = name in ("projekte", "stand", "erinnere", "geschmack", "doktor", "warum")
        aus.append({"name": name, "description": text, "inputSchema": {"type": "object", "properties": felder, "required": pflicht, "additionalProperties": False},
                    "annotations": {"readOnlyHint": lesen, "destructiveHint": False, "openWorldHint": name == "beschreibe"}})
    return aus


def antworte(n):
    """Eine Nachricht des Agenten -> Antwort, oder None bei Mitteilungen"""
    if not isinstance(n, dict) or not isinstance(n.get("method"), str):
        antwort_des_agenten = isinstance(n, dict) and "method" not in n
        return None if antwort_des_agenten else {"jsonrpc": "2.0", "id": n.get("id") if isinstance(n, dict) else None, "error": {"code": -32600, "message": "keine gültige Anfrage"}}
    if "id" not in n:
        return None
    m, p = n["method"], n.get("params") if isinstance(n.get("params"), dict) else {}
    gut = lambda x: {"jsonrpc": "2.0", "id": n["id"], "result": x}
    if m == "initialize":
        v = p.get("protocolVersion")
        return gut({"protocolVersion": v if v in FASSUNGEN else FASSUNGEN[0], "capabilities": {"tools": {}},
                    "serverInfo": {"name": "autovideomonk", "version": __version__}, "instructions": ERKLAERUNG})
    if m == "ping":
        return gut({})
    if m == "tools/list":
        return gut({"tools": _liste()})
    if m == "tools/call":
        try:
            text, schlecht = rufe(p.get("name"), p.get("arguments") or {})
        except (MonkFehler, OSError) as f:
            text, schlecht = str(f), True
        return gut({"content": [{"type": "text", "text": text}], "isError": schlecht})
    return {"jsonrpc": "2.0", "id": n["id"], "error": {"code": -32601, "message": f"{m} gibt es hier nicht"}}


def mcp(a):
    if a.einrichten:
        return _einrichten()
    raus, sys.stdout = sys.stdout, sys.stderr         # auf dem Draht dürfen nur Antworten stehen
    for z in sys.stdin:
        if not z.strip():
            continue
        try:
            n = json.loads(z)
        except ValueError:
            antwort = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "unlesbar"}}
        else:
            antwort = antworte(n)
        if antwort is not None:
            raus.write(json.dumps(antwort, ensure_ascii=False) + "\n")
            raus.flush()
    return 0


def _einrichten():
    monk = shutil.which("monk") or str(Path(sys.prefix) / "bin" / "monk")
    print(f"""In Hermes, einmal im Terminal:
  hermes mcp add monk --command {monk} --args mcp
Danach in Hermes: /reload mcp

In Claude Code:
  claude mcp add monk -- {monk} mcp

Deep Code und andere Agenten nehmen diesen Eintrag. Bei Deep Code kommt er in ~/.deepcode/settings.json, was dort schon steht, bleibt. Danach zeigt /mcp, ob es klappt:
  {json.dumps({'mcpServers': {'monk': {'command': monk, 'args': ['mcp']}}}, ensure_ascii=False)}

Liegen deine Projekte alle in einem Ordner, trag ihn in {einstellungsdatei()} ein, dann genügt der Name:
  MONK_PROJEKTE=/pfad/zu/den/projekten""")
    return 0


def melde_an(neu):
    x = neu("mcp", mcp, "Werkzeugkasten für Agenten wie Hermes (MCP). Startet der Agent selbst")
    x.add_argument("--einrichten", action="store_true", help="zeigen, wie man monk beim Agenten anmeldet")
