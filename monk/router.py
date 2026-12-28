"""Anschluss an einen OpenAI-kompatiblen KI-Server, eingestellt auf FreeLLMAPI (github.com/tashfeenahmed/freellmapi).
Für Text und Bildverständnis dazu direkt NVIDIA NIM und DeepSeek, siehe ANBIETER. Fällt eine Quelle aus, fragt monk die nächste.

Geprüft gegen dessen Quellcode vom 24.12.2026. Was er kann und wofür monk es nutzt:
  /chat/completions       Aufträge verstehen, Gespräch, Bilder beschreiben (Modelle mit Bildverständnis)
  /audio/transcriptions   Sprache zu Text (höchstens 25 MB je Datei)
  /audio/speech           Text zu Sprache
  /images/generations     Bilder erzeugen und verändern
  /videos/generations     kurze Clips erzeugen. Ein Startbild reicht nur der Anbieter Pollinations weiter (kostenpflichtig,
                          Bild muss öffentlich im Netz liegen), ein Endbild kennt der Router nicht. Dafür gibt es monk/zwischen.py.
Alles hier läuft nur, wenn der Nutzer es ausdrücklich startet: Bilder und Ton verlassen dabei den Rechner.
"""
import base64
import http.client
import ipaddress
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import MonkFehler
from .projekt import einstellungsdatei

# Kostenloses zuerst, was Geld kostet zuletzt. Bei NVIDIA wechseln die Modelle, deshalb eine Reihe von Vorlieben: Es zählt, was dort gerade angeboten wird.
ANBIETER = {
    "nvidia": {"name": "NVIDIA NIM", "url": "https://integrate.api.nvidia.com/v1", "schluessel": "MONK_NVIDIA_KEY", "modell": "MONK_NVIDIA_MODELL", "woher": "build.nvidia.com, beginnt mit nvapi-",
               "text": (r"qwen/qwen\d.*-35b", r"nemotron.*super(?!.*vl)", r"z-ai/glm", r"qwen/", r"gemma-3"), "bild": (r"nemotron.*vl", r"gemma-3-(?:12|27)b", r"vision|[-/]vl"),
               "kosten": "kostenlos zum Ausprobieren, rund 40 Anfragen je Minute"},
    "deepseek": {"name": "DeepSeek", "url": "https://api.deepseek.com", "schluessel": "MONK_DEEPSEEK_KEY", "modell": "MONK_DEEPSEEK_MODELL", "woher": "platform.deepseek.com, beginnt mit sk-",
                 "text": (r"deepseek-flash",), "bild": (r"deepseek-flash",), "kosten": "kostet Geld, für einen Auftrag deutlich unter einem Cent"},
}
AUSWEICHEN = {401, 402, 403, 404, 408, 410, 429, 500, 502, 503, 504, 529}

MAX_WARTEN = 30         # länger wird nicht auf ein freies Kontingent gewartet
MAX_TON = 24_000_000    # Router nimmt höchstens 25 MB je Tondatei
KANDIDATEN = ("http://localhost:3001/v1", "http://127.0.0.1:3001/v1", "http://host.docker.internal:3001/v1")


class RouterFehler(MonkFehler):
    def __init__(self, text, status=None, code=None):
        super().__init__(text)
        self.status, self.code = status, code


class _KeineUmleitung(urllib.request.HTTPRedirectHandler):
    """Der Schlüssel darf keiner Umleitung zu einem anderen Rechner folgen."""
    def redirect_request(self, *a):
        return None


_netz = urllib.request.build_opener(_KeineUmleitung)
_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def basis():
    u = (os.environ.get("MONK_LLM_URL") or "").strip().rstrip("/")
    if not u:
        raise RouterFehler("Kein KI-Server eingerichtet. Einrichten mit: monk ki --einrichten", code="nicht_eingerichtet")
    if urllib.parse.urlparse(u).scheme not in ("http", "https"):
        raise RouterFehler(f"MONK_LLM_URL muss mit http:// oder https:// beginnen, nicht \"{u[:40]}\"")
    return re.sub(r"/chat/completions$", "", u)


def nur_sicher(adresse):
    """Ohne Verschlüsselung (http) nur zum eigenen Rechner, ins Heimnetz und zu Tailscale, das selbst verschlüsselt. Sonst läse unterwegs jeder Schlüssel und Bilder mit."""
    try:
        u = urllib.parse.urlsplit(adresse)
        if u.scheme.lower() != "http" or not u.hostname:
            return
        orte = {x[4][0].split("%")[0] for x in socket.getaddrinfo(u.hostname, u.port or 80, type=socket.SOCK_STREAM)}
    except (OSError, ValueError) as f:
        raise RouterFehler(f"KI-Server nicht erreichbar ({adresse}): {f}", code="netz")
    # Zu Hause hat ein Rechner oft auch eine öffentliche IPv6-Adresse, deshalb genügt eine private
    if not any(a.is_private or a.is_loopback or a.is_link_local or a.version == 4 and a in _TAILSCALE for a in map(ipaddress.ip_address, orte)):
        raise RouterFehler(f"{u.hostname} liegt im Internet, und http:// ist nicht verschlüsselt. Dorthin schicke ich weder Schlüssel noch Bilder. Nimm die Adresse mit https://", code="unsicher")


def quellen():
    """Alle eingerichteten Sprachmodelle in der Reihenfolge, in der monk sie fragt: [(Kürzel, Name)]"""
    return ([("router", "KI-Server")] if (os.environ.get("MONK_LLM_URL") or "").strip() else []) + [(k, a["name"]) for k, a in ANBIETER.items() if os.environ.get(a["schluessel"])]


def da():
    """Ist irgendein Sprachmodell eingerichtet?"""
    return bool(quellen())


def schluessel():
    return os.environ.get("MONK_LLM_KEY") or os.environ.get("FREELLMAPI_API_KEY") or ""       # so nennt ihn der Router selbst


def _erklaert(status, code, text):
    """Fehler des Routers in einen Satz, mit dem man etwas anfangen kann"""
    if status == 401 or status == 403:
        return "Der KI-Server nimmt den Schlüssel nicht an. Neu eintragen: monk ki --einrichten"
    if status == 402:
        return "Das Guthaben ist aufgebraucht."
    if code == "no_vision_model":
        return "Im Router ist kein Modell aktiv, das Bilder versteht. Dort unter Models eins mit dem Zeichen Vision einschalten."
    if code == "no_transcription_models":
        return "Im Router ist kein Modell für Sprache zu Text eingerichtet. Dort unter Models, Audio eins einschalten."
    if status == 413:
        return "Die Datei ist dem KI-Server zu groß."
    if status == 429 or code in ("quota_exceeded", "rate_limit_exceeded"):
        return "Das kostenlose Kontingent ist gerade aufgebraucht. Später noch einmal versuchen."
    if status == 503 or "no usable keys" in text:
        return "Für diese Aufgabe hat der Router gerade keinen Anbieter mit gültigem Schlüssel."
    if status == 504:
        return "Der Anbieter war zu langsam, der Router hat nach fünf Minuten abgebrochen."
    return f"KI-Server meldet Fehler {status}" + (f": {text[:160]}" if text else "")


def _ruf(pfad, daten=None, typ="application/json", zeit=90, versuche=3, kopf=None, url=None, key=None):
    """Eine Anfrage. (Bytes, Antwortkopf). Bei vollem Kontingent wird kurz gewartet und neu gefragt."""
    ziel = (url or basis()) + pfad
    k = {"Accept": "*/*", **({"Content-Type": typ} if daten is not None else {}), **(kopf or {})}
    if key if key is not None else schluessel():
        k["Authorization"] = "Bearer " + (key if key is not None else schluessel())
    nur_sicher(ziel)
    for n in range(1, versuche + 1):
        warten = None
        try:
            with _netz.open(urllib.request.Request(ziel, daten, k), timeout=zeit) as r:
                return r.read(), r.headers
        except urllib.error.HTTPError as f:
            roh = f.read(20000).decode("utf-8", "replace")
            try:
                e = json.loads(roh).get("error")
                e = e if isinstance(e, dict) else {"message": str(e)}
            except (ValueError, AttributeError):
                e = {}
            fehler = RouterFehler(_erklaert(f.code, e.get("code"), str(e.get("message") or "")), f.code, e.get("code"))
            if f.code in (429, 502, 503) and e.get("code") not in ("no_transcription_models", "quota_exceeded"):
                try:
                    warten = float(f.headers.get("Retry-After") or 2 * n)
                except ValueError:
                    warten = 2 * n
        except (OSError, http.client.HTTPException) as f:         # auch: abgebrochene Antwort, falsche Portnummer, Leerzeichen in der Adresse
            grund = getattr(f, "reason", f)
            fehler = RouterFehler(f"KI-Server nicht erreichbar ({basis() if url is None else url}): {grund}", code="netz")
        if warten is None or warten > MAX_WARTEN or n == versuche:
            raise fehler
        time.sleep(warten)


def _json(b):
    try:
        return json.loads(b)
    except ValueError:
        raise RouterFehler("Der KI-Server hat etwas Unlesbares geantwortet. Stimmt die Adresse? Sie endet auf /v1.")


_angebot = {}          # Anbieter -> Modelle, je Programmlauf einmal gefragt


def _auswahl(kuerzel, bild):
    """Die besten Modelle eines Anbieters für diese Aufgabe, höchstens drei"""
    a = ANBIETER[kuerzel]
    if fest := os.environ.get(a["modell"]):
        return [fest]
    if kuerzel not in _angebot:
        d = _json(_ruf("/models", zeit=20, versuche=1, url=a["url"], key=os.environ[a["schluessel"]])[0])
        _angebot[kuerzel] = [m["id"] for m in d.get("data") or [] if isinstance(m, dict) and isinstance(m.get("id"), str)] if isinstance(d, dict) else []
    aus = []
    for muster in a["bild" if bild else "text"]:
        aus += [m for m in _angebot[kuerzel] if re.search(muster, m) and m not in aus and not re.search(r"embed|rerank|guard|reward|parse", m)][:1]
    if not aus:
        raise RouterFehler(f"{a['name']} bietet gerade kein passendes Modell an.", 404)
    return aus[:3]


def _frage_quelle(kuerzel, nachrichten, bild, zeit, modell, versuche):
    if kuerzel == "router":
        d = {"model": modell or os.environ.get("MONK_LLM_MODEL", "auto"), "temperature": 0, "messages": nachrichten}
        return (*_ruf("/chat/completions", json.dumps(d).encode(), zeit=zeit, versuche=versuche, kopf={"X-FreeLLM-Task-Type": "chat"}), "")
    a, letzter = ANBIETER[kuerzel], None
    for m in _auswahl(kuerzel, bild):
        d = {"model": m, "temperature": 0, "messages": nachrichten, **({"thinking": {"type": "disabled"}} if kuerzel == "deepseek" else {"max_tokens": 4096})}
        try:
            return (*_ruf("/chat/completions", json.dumps(d).encode(), zeit=zeit, versuche=versuche, url=a["url"], key=os.environ[a["schluessel"]]), f"{a['name']}/{m}")
        except RouterFehler as f:
            if f.status not in (400, 404, 410, 500, 503):        # dieses Modell will nicht, vielleicht das nächste
                raise
            letzter = f
    raise letzter


def _frage_alle(nachrichten, zeit, modell, versuche):
    """Fragt die Quellen der Reihe nach, bis eine antwortet. Ein ausdrücklich genanntes Modell gibt es nur im eigenen KI-Server."""
    q = [k for k, _ in quellen()]
    if modell:
        q = ["router"]
    if not q:
        basis()             # sagt, wie man es einrichtet
    bild, fehler = any(isinstance(n.get("content"), list) and any(t.get("type") == "image_url" for t in n["content"]) for n in nachrichten), []
    for i, k in enumerate(q):
        letzte = i == len(q) - 1
        try:
            return _frage_quelle(k, nachrichten, bild, zeit, modell, versuche if letzte else 1)
        except RouterFehler as f:
            fehler.append(f)
            if letzte or f.status not in AUSWEICHEN and f.code != "netz":
                break
    if len(fehler) == 1:
        raise fehler[0]
    raise RouterFehler("Keine Quelle hat geantwortet. " + " ".join(f"{ANBIETER[k]['name'] if k in ANBIETER else 'KI-Server'}: {f}" for k, f in zip(q, fehler)), fehler[-1].status, fehler[-1].code)


def frage(nachrichten, zeit=90, modell=None, versuche=3):
    """Textantwort eines Sprachmodells. (Text, Name des Modells, das geantwortet hat)"""
    b, k, wer = _frage_alle(nachrichten, zeit, modell, versuche)
    try:
        t = _json(b)["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RouterFehler("Der KI-Server hat keine Antwort geliefert.")
    if isinstance(t, list):         # manche Anbieter liefern Teile
        t = "".join(x.get("text", "") for x in t if isinstance(x, dict))
    return re.sub(r"<think>.*?</think>", "", t if isinstance(t, str) else "", flags=re.S).strip(), k.get("X-Routed-Via") or wer


def frage_json(nachrichten, zeit=90, modell=None, versuche=3):
    t, _ = frage(nachrichten, zeit, modell, versuche)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        raise ValueError("Antwort ohne JSON")
    return json.loads(m[0])


def bildteil(pfad_oder_bytes, typ="image/jpeg"):
    b = pfad_oder_bytes if isinstance(pfad_oder_bytes, bytes) else open(pfad_oder_bytes, "rb").read()
    return {"type": "image_url", "image_url": {"url": f"data:{typ};base64,{base64.b64encode(b).decode()}"}}


def hoere(ton, name="ton.mp3", sprache="de", zeit=300):
    """Sprache zu Text: [{von, bis, text}]. Ohne Zeitangaben vom Anbieter ein einziges Stück."""
    if len(ton) > MAX_TON:
        raise RouterFehler("Das Tonstück ist zu groß für den KI-Server.")
    g = uuid.uuid4().hex
    teile = [f'--{g}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
             for k, v in (("model", os.environ.get("MONK_KI_HOEREN", "auto")), ("response_format", "verbose_json"), ("language", sprache))]
    teile += [f'--{g}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: audio/mpeg\r\n\r\n'.encode(), ton, f"\r\n--{g}--\r\n".encode()]
    d = _json(_ruf("/audio/transcriptions", b"".join(teile), f"multipart/form-data; boundary={g}", zeit)[0])
    aus = []
    for s in d.get("segments") if isinstance(d.get("segments"), list) else []:
        try:
            a, b, t = float(s["start"]), float(s["end"]), str(s["text"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if t and b > a >= 0:
            aus.append({"von": round(a, 2), "bis": round(b, 2), "text": t})
    t = str(d.get("text") or "").strip()
    return aus or ([{"von": 0.0, "bis": None, "text": t}] if t else [])


def sprich(text, stimme=None, zeit=120):
    b, k = _ruf("/audio/speech", json.dumps({"model": os.environ.get("MONK_KI_STIMME_MODELL", "auto"), "input": text, "response_format": "mp3",
                                              **({"voice": stimme} if stimme else {})}).encode(), zeit=zeit)
    if len(b) < 200:
        raise RouterFehler("Der KI-Server hat keinen Ton geliefert.")
    return b, k.get("X-Provider", "")


def bild(prompt, vorlagen=(), groesse=None, zeit=240):
    """Bild erzeugen oder, mit Vorlagen (Bytes, höchstens 4), verändern"""
    d = {"model": os.environ.get("MONK_KI_BILD", "auto"), "prompt": prompt, "response_format": "b64_json", **({"size": groesse} if groesse else {})}
    if vorlagen:
        d["image"] = ["data:image/jpeg;base64," + base64.b64encode(v).decode() for v in vorlagen[:4]]
    a = _json(_ruf("/images/generations", json.dumps(d).encode(), zeit=zeit)[0])
    try:
        return base64.b64decode(a["data"][0]["b64_json"]), f"{a.get('provider', '')}/{a.get('model', '')}"
    except (KeyError, IndexError, TypeError, ValueError):
        raise RouterFehler("Der KI-Server hat kein Bild geliefert.")


def film(prompt, dauer=None, hochkant=False, start_url=None, zeit=330):
    """Kurzer Clip aus Text. Nur ein Versuch: jeder kostet Minuten und Kontingent."""
    modell = os.environ.get("MONK_KI_FILM", "auto")
    if start_url:
        if urllib.parse.urlparse(start_url).scheme != "https":
            raise RouterFehler("Das Startbild muss eine öffentliche https-Adresse haben. Von deinem Rechner lädt der Anbieter es nicht.")
        if modell == "auto":
            raise RouterFehler("Mit Startbild geht nur ein festes Pollinations-Modell (MONK_KI_FILM setzen). Bei \"auto\" würden andere Anbieter das Bild still ignorieren.")
    d = {"model": modell, "prompt": prompt, "aspect_ratio": "9:16" if hochkant else "16:9",
         **({"duration": int(dauer)} if dauer else {}), **({"image": start_url} if start_url else {})}
    b, k = _ruf("/videos/generations", json.dumps(d).encode(), zeit=zeit, versuche=1)
    if len(b) < 1000:
        raise RouterFehler("Der KI-Server hat kein Video geliefert.")
    return b, f"{k.get('X-Provider', '')}/{k.get('X-Model', '')}"


def modelle(url=None, key=None):
    """Modelle, die jetzt antworten können: [(id, versteht Bilder)]. Ältere Server ohne diese Angaben: alle."""
    d = _json(_ruf("/models?execution_status=ready", zeit=15, versuche=1, url=url, key=key)[0]).get("data")
    aus = []
    for m in d if isinstance(d, list) else []:
        if isinstance(m, dict) and m.get("id") and m.get("available") is not False and (m.get("execution_status") or m.get("owned_by") != "freellmapi"):
            a = m.get("architecture") if isinstance(m.get("architecture"), dict) else {}
            aus.append((m["id"], bool(m.get("supports_vision") or "image" in (a.get("input_modalities") or []))))
    return aus


def suche_server():
    """Läuft hier schon ein FreeLLMAPI? Fragt nur den eigenen Rechner."""
    for u in KANDIDATEN:
        try:
            with _netz.open(u[:-3] + "/api/ping", timeout=2) as r:
                if json.loads(r.read(2000)).get("status") == "ok":
                    return u
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            continue
    return None


def pruefe():
    """Probiert jede Fähigkeit mit einer winzigen Anfrage aus: [(Name, geht, Auskunft)]. Nichts davon enthält Material des Nutzers."""
    import io
    import wave
    from PIL import Image, ImageDraw

    def versuch(name, f):
        try:
            return name, True, f()
        except (RouterFehler, ValueError) as x:
            return name, False, str(x)

    def text():
        t, wer = frage([{"role": "user", "content": "Antworte nur mit dem Wort: bereit"}], zeit=60, versuche=1)
        return wer or t[:40]

    def sehen():
        b = io.BytesIO()
        i = Image.new("RGB", (200, 120), "white")
        ImageDraw.Draw(i).ellipse((60, 20, 140, 100), fill="red")
        i.save(b, "JPEG")
        t, wer = frage([{"role": "user", "content": [{"type": "text", "text": "Welche Farbe hat der Kreis? Ein Wort."}, bildteil(b.getvalue())]}], zeit=90, versuche=1)
        return wer or t[:40]

    def ohr():
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(bytes(32000))
        hoere(b.getvalue(), "stille.wav", zeit=60)
        return "antwortet"
    return [versuch("Text verstehen", text), versuch("Bilder verstehen", sehen), versuch("Sprache zu Text", ohr),
            versuch("Text zu Sprache", lambda: sprich("Bereit.", zeit=60)[1] or "antwortet"),
            versuch("Bilder erzeugen", lambda: bild("ein roter Kreis auf weißem Grund", groesse="1024x1024")[1])]


def gespeichert(name):
    """Wert aus der Einstellungsdatei, auch wenn im Terminal etwas anderes gesetzt ist"""
    p = einstellungsdatei()
    m = re.search(rf"^[ \t]*{name}[ \t]*=[ \t]*(.*?)[ \t\r]*$", p.read_text(encoding="utf-8"), re.M) if p.exists() else None
    return m[1].strip("\"'") if m else ""


def speichere(**werte):
    """Trägt Einstellungen ein, andere Zeilen bleiben stehen. Die Datei ist nur für den Nutzer lesbar."""
    p = einstellungsdatei()
    p = p.resolve() if p.exists() else p           # eine Verknüpfung bleibt eine
    p.parent.mkdir(parents=True, exist_ok=True)
    for k, v in werte.items():
        if re.search(r"[\r\n\0]", v):
            raise MonkFehler(f"{k}: ungültige Zeichen")
    alt = [z for z in (p.read_text(encoding="utf-8").splitlines() if p.exists() else []) if not re.match(rf"\s*({'|'.join(werte)})\s*=", z)]
    neu = p.with_name(f"{p.name}.{os.getpid()}")
    with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write("\n".join(alt + [f"{k}={v}" for k, v in werte.items()]) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(neu, p)
    os.environ.update(werte)
    return p
