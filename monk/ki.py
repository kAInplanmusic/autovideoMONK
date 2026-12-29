"""Befehle rund um KI und Sprache: monk ki, beschreibe, mitschreiben, sprich, erzeuge, zwischen"""
import os
import re
import sys
import urllib.parse

from . import MonkFehler, erlaubnis, router, wissen


def _projekt(ordner, bildmodell=False):
    from . import material
    from .projekt import Projekt
    p = Projekt(ordner)
    clips, _ = material.einlesen(p, None, lambda *a: None)
    return p, clips


def ki(a):
    if a.weg:
        router.speichere(**({"MONK_LLM_URL": "", "MONK_LLM_KEY": ""} if a.weg == "router" else {router.ANBIETER[a.weg]["schluessel"]: ""}))
        print("Schlüssel gelöscht. Diese Quelle fragt monk nicht mehr.")
        return 0
    if a.einrichten:
        return _einrichten(a) if a.anbieter == "router" else _einrichten_direkt(a.anbieter)
    direkt = [k for k, _ in router.quellen() if k != "router"]
    for k in direkt:
        x = router.ANBIETER[k]
        try:
            info = f"Text {router._auswahl(k, False)[0]}, Bilder {router._auswahl(k, True)[0]}"
        except router.RouterFehler as f:
            info = str(f)
        print(f"{x['name']}: {info} ({x['kosten']})")
    if direkt and not os.environ.get("MONK_LLM_URL"):
        if a.test:
            for name, ok, info in router.pruefe()[:2]:
                print(f"  {'ok    ' if ok else 'fehlt '} {name}: {info}")
        print("Sprechen, Bilder und Filme erzeugen geht nur über einen KI-Server wie FreeLLMAPI: monk ki --einrichten")
        return 0
    u = router.basis()
    ready = router.modelle()
    sehend = [m for m, s in ready if s]
    print(f"KI-Server: {u}\n  {len(ready)} Modelle bereit, davon {len(sehend)} mit Bildverständnis")
    if not a.test:
        print("Alles durchprobieren: monk ki --test")
        return 0
    gut = True
    for name, ok, info in router.pruefe():
        gut &= ok or name != "Text verstehen"
        print(f"  {'ok    ' if ok else 'fehlt '} {name}: {info}")
    print("  -      Videos erzeugen: wird nicht getestet, das kostet Minuten und Kontingent (monk erzeuge film)")
    print("Hinweis: \"auto\" nutzt auch Anbieter ohne Schlüssel, darunter Rechner von Freiwilligen (AI Horde). Für private Bilder schalte diese im Router ab\n"
          "oder leg mit MONK_LLM_MODEL ein festes Modell fest.")
    return 0 if gut else 1


def _ziel(u):
    """Rechner und Anschluss einer Adresse, zum Vergleichen"""
    try:
        t = urllib.parse.urlsplit(u)
        return t.scheme.lower(), t.hostname, t.port or {"http": 80, "https": 443}.get(t.scheme.lower())
    except ValueError:
        return u


def _tippe_schluessel(getpass):
    return getpass.getpass("Schlüssel (im Router unter Settings, beginnt mit freellmapi-, bleibt beim Tippen unsichtbar): ").strip()


def _einrichten(a):
    import getpass
    u = a.url or router.suche_server()
    if u:
        u = u.rstrip("/")
        u = u if u.endswith("/v1") else u + "/v1"
        print(f"Gefunden: {u}")
    elif not sys.stdin.isatty():
        raise MonkFehler("Kein FreeLLMAPI auf diesem Rechner gefunden. Adresse angeben: monk ki --einrichten --url http://RECHNER:3001/v1")
    else:
        u = input("Adresse des KI-Servers (z. B. http://localhost:3001/v1): ").strip().rstrip("/")
    if not re.match(r"https?://[^\s/]+", u):
        raise MonkFehler("Das ist keine Adresse. Beispiel: http://localhost:3001/v1")
    router.nur_sicher(u)            # bevor jemand seinen Schlüssel eintippt
    bisher, tippen = os.environ.get("MONK_LLM_URL", "").strip(), sys.stdin.isatty()
    k = router.schluessel() if not bisher or _ziel(bisher) == _ziel(u) else ""         # ein Schlüssel geht nur an den Server, für den er eingetragen wurde
    if k:
        print("Nehme den Schlüssel, der schon eingestellt ist.")
    elif router.schluessel():
        print("Das ist eine andere Adresse als bisher. Den alten Schlüssel schicke ich nicht dorthin.")
    versuche, aus_datei = 3 if tippen else 0, router.gespeichert("MONK_LLM_KEY")
    if not k and tippen:
        k, versuche = _tippe_schluessel(getpass), versuche - 1
    while True:
        try:
            n = len(router.modelle(u, k))           # erst prüfen, dann speichern
            break
        except router.RouterFehler as f:
            if f.status not in (401, 403):
                raise
            if not tippen:
                raise MonkFehler("Der KI-Server nimmt den Schlüssel nicht an. Bitte selbst im Terminal ausführen und den neuen Schlüssel eintippen: monk ki --einrichten")
            if not versuche:
                raise MonkFehler("Der KI-Server nimmt den Schlüssel nicht an. Es bleibt, wie es war. Schau im Router unter Settings nach.")
        print("Der KI-Server nimmt den Schlüssel nicht an.")
        k, versuche = _tippe_schluessel(getpass), versuche - 1
    fremd = os.environ.get("MONK_LLM_KEY") or k
    p = router.speichere(MONK_LLM_URL=u, MONK_LLM_KEY=k)
    print(f"Verbindung steht, {n} Modelle bereit. Gespeichert in {p}, nur für dich lesbar.\nJetzt durchprobieren: monk ki --test")
    if fremd not in (k, aus_datei):
        print("Achtung: In deinem Terminal ist noch ein anderer Schlüssel gesetzt (MONK_LLM_KEY), und der geht vor. Nimm ihn dort heraus.")
    return 0


def _einrichten_direkt(k):
    """NVIDIA oder DeepSeek ohne eigenen KI-Server. Gespeichert wird erst, wenn eine winzige Anfrage geklappt hat."""
    import getpass
    x = router.ANBIETER[k]
    if not sys.stdin.isatty():
        raise MonkFehler(f"Bitte selbst im Terminal ausführen, damit der Schlüssel in keinem Gespräch landet: monk ki --einrichten --anbieter {k}")
    print(f"{x['name']}: {x['kosten']}. Aufträge gehen als Text dorthin. Bilder nur bei beschreibe, blick und --zweiter-blick.")
    key = getpass.getpass(f"Schlüssel (von {x['woher']}, bleibt beim Tippen unsichtbar): ").strip()
    if not key or re.search(r"\s", key):
        raise MonkFehler("Das ist kein Schlüssel. Es bleibt, wie es war.")
    alt = os.environ.get(x["schluessel"])
    os.environ[x["schluessel"]] = key
    router._angebot.pop(k, None)
    try:
        _, _, wer = router._frage_quelle(k, [{"role": "user", "content": "Antworte nur mit dem Wort: bereit"}], False, 60, None, 2)
    except router.RouterFehler as f:
        os.environ.pop(x["schluessel"]) if alt is None else os.environ.update({x["schluessel"]: alt})
        raise MonkFehler(f"{x['name']} nimmt den Schlüssel nicht an, es bleibt, wie es war." if f.status in (401, 403) else f"{x['name']}: {f} Es bleibt, wie es war.")
    p = router.speichere(**{x["schluessel"]: key})
    print(f"Verbindung steht, geantwortet hat {wer}. Gespeichert in {p}, nur für dich lesbar.")
    print("Reihenfolge: " + ", dann ".join(n for _, n in router.quellen()) + ". Fällt eine aus, fragt monk die nächste.")
    return 0


def beschreibe(a):
    erlaubnis.brauche(a.ordner, "Standbilder")
    p, clips = _projekt(a.ordner)
    n = wissen.beschreibe(p, clips, lambda t: print(t, flush=True), a.neu)
    wissen.lade(p, clips)
    d = wissen._lies(p, "beschreibung.json")
    for c in clips:
        if x := wissen.eintrag(p, d, c.pfad):
            print(f"{c.name}: {x['text']}")
    print(f"{n} Clips neu beschrieben. Suche und Schnitt nutzen das ab jetzt, ohne Netz.")
    return 0


def mitschreiben(a):
    if a.server:
        erlaubnis.brauche(a.ordner, "Tonaufnahmen")
    p, clips = _projekt(a.ordner)
    from . import sprache
    if not a.server and not sprache.da():
        raise MonkFehler(sprache.FEHLT + (".\nOder der KI-Server hört mit, dann verlässt der Ton diesen Rechner: monk mitschreiben ORDNER --server" if router.da() else ""))
    if a.genau and not a.server:
        os.environ["MONK_SPRACHMODELL"] = "genau"         # danach liegt es da und gilt von selbst
    n = wissen.schreibe_mit(p, clips, lambda t: print(t, flush=True), a.sprache, a.neu or a.genau, a.server)
    wissen.lade(p, clips)
    for c in clips:
        for z in c.gesprochen:
            print(f"{c.name} {int(z['von'] // 60)}:{z['von'] % 60:04.1f}  {z['text']}")
    print(f"In {n} Clips wird gesprochen. Untertitel: \"mit Untertiteln\". Suchen: monk suche ORDNER \"Wort\"")
    return 0


def sprich(a):
    from .projekt import Projekt
    p = Projekt(a.ordner)
    ton, wer = router.sprich(" ".join(a.text), a.stimme)
    z = wissen.lege_ab(p, ton, "Sprecher", ".wav" if ton[:4] == b"RIFF" else ".mp3", " ".join(a.text), wer)
    print(f"{z}\nIn den Schnitt nehmen: monk aendere {a.ordner} --sprecher {z.name}")
    return 0


def _stelle(clips, t):
    """Clip@Sekunde oder Clip@ende"""
    name, _, z = t.rpartition("@") if "@" in t else (t, "", "0")
    c = next((c for c in clips if c.name.lower() == name.lower()), None) or next((c for c in clips if name.lower() in c.name.lower()), None)
    if c is None or not name:
        raise MonkFehler(f"Clip \"{name}\" gibt es hier nicht. Vorhanden: {', '.join(c.name for c in clips[:12])}")
    try:
        return c, c.info["dauer"] - .1 if z.lower() == "ende" else float(z.replace(",", "."))
    except ValueError:
        raise MonkFehler(f"Schreib die Stelle so: {c.name}@3.5 oder {c.name}@ende")


def erzeuge(a):
    from .ff import ffmpeg
    from .projekt import Projekt
    text = " ".join(a.text)
    if a.was == "film":
        p = Projekt(a.ordner)
        print("Das dauert mehrere Minuten ...", flush=True)
        b, wer = router.film(text, a.sekunden, a.hochkant, a.startbild)
        z = wissen.lege_ab(p, b, "Film", ".mp4", text, wer)
    else:
        if a.vorlage:
            erlaubnis.brauche(a.ordner, "Standbilder")
        p, clips = _projekt(a.ordner) if a.vorlage else (Projekt(a.ordner), [])
        vorlagen = []
        for v in a.vorlage or []:
            c, t = _stelle(clips, v)
            vorlagen.append(ffmpeg("-v", "error", "-ss", t, "-i", c.pfad, "-map", "0:v:0", "-frames:v", 1, "-vf", "scale=512:512:force_original_aspect_ratio=decrease:force_divisible_by=2",
                                   "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", 3, "-", roh=True))
        if vorlagen:
            erlaubnis.geht_hinaus(p.wurzel, "Standbilder aus " + ", ".join(a.vorlage))
        b, wer = router.bild(text, vorlagen)
        bild = wissen.lege_ab(p, b, "Bild", wissen.endung_von(b), text, wer)
        z = wissen.als_clip(p, bild, a.sekunden or 4, a.hochkant)
    print(f"{z}\nerzeugt von {wer}. Liegt im Ordner und kann wie jeder Clip verwendet werden. Wer das Video veröffentlicht, sollte KI-Bilder kennzeichnen.")
    return 0


def zwischen(a):
    p, clips = _projekt(a.ordner)
    z, nah = wissen.zwischen(p, _stelle(clips, a.von), _stelle(clips, a.nach), a.sekunden)
    print(f"{z}\nÄhnlichkeit der beiden Bilder: {nah:.0%}")
    return 0


def melde_an(neu, ohne):
    x = neu("ki", ki, "KI-Server (z. B. FreeLLMAPI) prüfen oder einrichten")
    x.add_argument("--einrichten", action="store_true")
    x.add_argument("--anbieter", choices=("router", *router.ANBIETER), default="router",
                   help="router: eigener KI-Server wie FreeLLMAPI (Vorgabe). nvidia, deepseek: direkt, nur Text und Bildverständnis")
    x.add_argument("--weg", choices=("router", *router.ANBIETER), help="Quelle vergessen und Schlüssel löschen")
    x.add_argument("--url", help="Adresse, endet auf /v1")
    x.add_argument("--test", action="store_true", help="jede Fähigkeit mit einer winzigen Anfrage ausprobieren")
    x = neu("beschreibe", beschreibe, "Clips vom Bildmodell beschreiben lassen, für bessere Suche (Standbilder verlassen den Rechner)")
    x.add_argument("ordner")
    x.add_argument("--neu", action="store_true")
    x = neu("mitschreiben", mitschreiben, "Gesprochenes in Text umwandeln, für Suche und Untertitel (auf diesem Rechner)")
    x.add_argument("ordner")
    x.add_argument("--server", action="store_true", help="der KI-Server hört mit statt dieser Rechner (Ton verlässt den Rechner)")
    x.add_argument("--sprache", default="de")
    x.add_argument("--neu", action="store_true")
    x.add_argument("--genau", action="store_true", help="alles noch einmal mit dem genauen Modell. Es wird einmal geladen (1,6 GB) und gilt danach immer")
    x = neu("sprich", sprich, "Text von einer Stimme sprechen lassen")
    x.add_argument("ordner")
    x.add_argument("text", nargs="+")
    x.add_argument("--stimme")
    x = neu("erzeuge", erzeuge, "Bild oder kurzen Film von einer KI erzeugen lassen")
    x.add_argument("ordner")
    x.add_argument("was", choices=("bild", "film"))
    x.add_argument("text", nargs="+")
    x.add_argument("--vorlage", action="append", metavar="CLIP@SEKUNDE", help="nur bild: dieses Bild verändern (verlässt den Rechner)")
    x.add_argument("--startbild", metavar="HTTPS-ADRESSE", help="nur film, nur Pollinations (kostenpflichtig)")
    x.add_argument("--sekunden", type=int)
    x.add_argument("--hochkant", action="store_true")
    x = neu("zwischen", zwischen, "Bilder zwischen Start- und Endbild berechnen, ohne KI-Dienst")
    x.add_argument("ordner")
    x.add_argument("von", metavar="CLIP@SEKUNDE")
    x.add_argument("nach", metavar="CLIP@SEKUNDE")
    x.add_argument("--sekunden", type=float, default=1.5)
