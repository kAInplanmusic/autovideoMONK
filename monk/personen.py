"""Personen und Tiere wiedererkennen, die der Nutzer beim Namen nennt. Alles bleibt auf dem eigenen Rechner.

Gelernt wird aus Beispielbildern, je Name ein Ordner. Gespeichert werden nur Messwerte, keine Bilder. Gesichter findet YuNet, unterscheidet SFace.
Tiere haben kein Gesicht, das sich so messen lässt. Bei ihnen vergleicht das Bildmodell das ganze Tier, zwei ähnliche Hunde kann es verwechseln.
"""
import hashlib
import os
import re
import urllib.request
from pathlib import Path

import cv2
import numpy as np

from . import MonkFehler
from .ff import ffmpeg
from .projekt import BILD, VIDEO, fest

STAND = 1
MODELLE = {"finden": ("opencv/face_detection_yunet", "3cc26e7f1014a5ee5d74a42acee58bafc9d0a310", "face_detection_yunet_2023mar.onnx",
                      "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
           "kennen": ("opencv/face_recognition_sface", "3d7082438a6e4551e840c9b2bb60b71e8da4b524", "face_recognition_sface_2021dec.onnx",
                      "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79")}
GLEICH = .42            # ab hier ist es dieselbe Person. Die Entwickler nennen .363. An 51 Clips lag aber jedes hundertste fremde Paar bei .40
ABSTAND = .04           # so viel besser als jede andere gelernte Person
KLEINSTES = .035        # Gesichter unter diesem Anteil der Bildbreite sind zu klein zum Vergleichen
BREITE = 960
TIERE = ("Hund", "Katze", "Pferd", "Vogel", "Kaninchen", "Kuh", "Schaf", "Huhn", "Fisch", "Schildkröte", "Hamster", "Papagei")
TIER_DA = .07           # wie sehen.SCHWELLE: So sicher muss überhaupt ein solches Tier im Bild sein


def ordner():
    return Path(os.environ.get("MONK_PERSONEN", Path.home() / ".config" / "autovideomonk" / "personen"))


def _modell(was, laden=False, melde=print):
    repo, stand, datei, summe = MODELLE[was]
    ort = Path(os.environ.get("MONK_GESICHTER", Path.home() / ".cache" / "autovideomonk" / "gesichter"))
    if not (ort / datei).exists():
        if not laden:
            raise MonkFehler("Die Gesichtserkennung ist noch nicht installiert. Einmal mit Internet ausführen: monk personen laden")
        melde("Lade die Gesichtserkennung (einmalig, zusammen 39 MB) ...") if was == "kennen" else None
        ort.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(f"https://huggingface.co/{repo}/resolve/{stand}/{datei}", timeout=60) as r:
                daten = r.read(80_000_000)
        except (OSError, ValueError):
            raise MonkFehler("Die Gesichtserkennung konnte nicht geladen werden. Bitte Internetverbindung prüfen und erneut versuchen: monk personen laden")
        if hashlib.sha256(daten).hexdigest() != summe:
            raise MonkFehler("Die geladene Datei ist nicht die erwartete, ich benutze sie nicht. Bitte später noch einmal versuchen.")
        tmp = ort / f"tmp_{os.getpid()}_{datei}"
        tmp.write_bytes(daten)
        tmp.replace(ort / datei)
    return str(ort / datei)


def _leise():
    try:
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)        # sonst kommt je Bild eine Warnung ohne Bedeutung
    except AttributeError:
        pass


class Blick:
    """Gesichter in einem Bild: finden, gerade rücken, in 128 Zahlen fassen"""

    def __init__(self, laden=False, melde=print):
        _leise()
        self.finder = cv2.FaceDetectorYN.create(_modell("finden", laden, melde), "", (320, 320), .75, .3, 50)
        self.kenner = cv2.FaceRecognizerSF.create(_modell("kennen", laden, melde), "")

    def __call__(self, bgr):
        """[(Anteil der Bildbreite, Vektor)], größtes Gesicht zuerst"""
        h, b = bgr.shape[:2]
        self.finder.setInputSize((b, h))
        _, alle = self.finder.detect(bgr)
        aus = []
        for g in alle if alle is not None else []:
            if g[2] / b < KLEINSTES or g[2] < 32:
                continue
            v = self.kenner.feature(self.kenner.alignCrop(bgr, g)).ravel().astype(np.float32)
            aus.append((float(g[2] / b), v / max(1e-6, float(np.linalg.norm(v)))))
        return sorted(aus, key=lambda x: -x[0])


# --- Lernen ----------------------------------------------------------------------------
def _lies_bild(f):
    from PIL import Image, ImageOps
    if f.suffix.lower() in (".heic", ".heif"):
        import pillow_heif
        pillow_heif.register_heif_opener()
    with Image.open(f) as x:
        x = ImageOps.exif_transpose(x).convert("RGB")
        x.thumbnail((1280, 1280))
        return np.asarray(x)[..., ::-1].copy()


def _filmbilder(f, je_s, hoechstens, breite=BREITE, ab=0):
    roh = ffmpeg("-v", "error", *(["-ss", f"{ab:.3f}"] if ab else []), "-i", f, "-map", "0:v:0", "-an", "-vf", f"fps={je_s:.5f}:round=near,scale='min({breite},iw)':-2,format=bgr24",
                 "-frames:v", hoechstens, "-c:v", "bmp", "-f", "image2pipe", "-", roh=True)
    aus, i = [], 0
    while i + 6 <= len(roh) and roh[i:i + 2] == b"BM":
        n = int.from_bytes(roh[i + 2:i + 6], "little")
        aus.append(cv2.imdecode(np.frombuffer(roh, np.uint8, n, i), cv2.IMREAD_COLOR))
        i += n
    return aus


def _ausschnitte(bgr):
    """Ganzes Bild und fünf nähere Ausschnitte, quadratisch für das Bildmodell. Ein Tier füllt selten das ganze Bild."""
    h, b = bgr.shape[:2]
    s = int(min(h, b) * .72)
    ecken = [(0, 0, b, h)] + [(x, y, s, s) for x, y in ((0, 0), (b - s, 0), (0, h - s), (b - s, h - s), ((b - s) // 2, (h - s) // 2))]
    return np.stack([cv2.resize(bgr[y:y + z, x:x + w], (224, 224), interpolation=cv2.INTER_AREA)[..., ::-1] for x, y, w, z in ecken])


def bilder_von(ort):
    for f in sorted(ort.rglob("*")):
        if f.name.startswith(".") or not f.is_file():
            continue
        try:
            if f.suffix.lower() in BILD:
                yield f.name, _lies_bild(f)
            elif f.suffix.lower() in VIDEO:
                for x in _filmbilder(f, .5, 30):
                    yield f.name, x
        except (OSError, ValueError, MonkFehler):
            yield f.name, None


def _hauptperson(gefunden):
    """Auf den Bildern sind oft noch andere. Gemeint ist, wer auf den meisten Bildern vorkommt.
    Größere Gesichter zählen etwas stärker, Ausreißer werden verworfen."""
    alle = [(i, a, v) for i, g in enumerate(gefunden) for a, v in g[:6]]
    if not alle:
        return None, 0
    v = np.stack([x for _, _, x in alle])
    bild = np.array([i for i, _, _ in alle])
    gewicht = np.array([min(1.0, a / 0.12) for _, a, _ in alle], np.float32)
    nah = v @ v.T >= GLEICH
    zahl = [len(set(bild[z])) for z in nah]
    k = int(np.argmax(zahl))
    # Gewichteter Kern
    kern = (v[nah[k]] * gewicht[nah[k]][:, None]).sum(0)
    kern /= max(1e-6, float(np.linalg.norm(kern)))
    aus = []
    for i in range(len(gefunden)):
        da = v[bild == i]
        if len(da) and (w := da @ kern).max() >= GLEICH:
            aus.append(da[int(w.argmax())])
    if not aus:
        return None, 0
    return np.stack(aus), len(aus)


def lerne(name, ort, augen, melde=print, blick=None):
    """Lernt einen Namen aus einem Ordner. Liefert einen Satz über das Ergebnis."""
    bilder = [(n, x) for n, x in bilder_von(ort)]
    gut = [x for _, x in bilder if x is not None]
    if not gut:
        raise MonkFehler(f"Für „{name}“ wurden keine lesbaren Bilder in {ort} gefunden.")
    blick = blick or Blick(True, melde)
    gesichter, zahl = _hauptperson([blick(x) for x in gut])
    art = "person" if zahl >= max(1, .4 * len(gut)) else "tier"
    if art == "tier":
        if augen is None:
            raise MonkFehler(f"Auf den Bildern von {name} sehe ich kaum Gesichter. Für ein Tier brauche ich das Bildmodell, einmal laden mit: monk doktor --laden")
        teile = [augen.bilder(_ausschnitte(x)) for x in gut]
        nah = np.stack([(t @ augen.texte([f"ein Foto von einem {a}" for a in TIERE]).T).max(0) for t in teile])
        sorte = int(nah.mean(0).argmax())
        if nah.mean(0)[sorte] < TIER_DA * .7:
            raise MonkFehler(f"Auf den Bildern von {name} erkenne ich weder ein Gesicht noch ein Tier.")
        text = augen.texte([f"ein Foto von einem {TIERE[sorte]}"])[0]
        werte = np.stack([t[int((t @ text).argmax())] for t in teile])
        unter = werte @ werte.T - 9 * np.eye(len(werte))
        streng = float(np.clip(np.percentile(unter.max(1), 25) - .04, .78, .93)) if len(werte) > 2 else .88
        daten = {"werte": werte, "sorte": TIERE[sorte], "streng": streng}
    else:
        daten = {"werte": gesichter, "sorte": "", "streng": GLEICH}
    ziel = ordner()
    ziel.mkdir(parents=True, exist_ok=True)
    ziel.chmod(0o700)
    tmp = ziel / f".{os.getpid()}.npz"
    np.savez(tmp, name=name, art=art, stand=STAND, **daten)
    fest(tmp)
    tmp.chmod(0o600)
    tmp.replace(ziel / f"{_datei(name)}.npz")
    _bekannt.clear()
    n = len(daten["werte"])
    wenig = " Für eine zuverlässigere Erkennung empfehlen sich 8 bis 15 verschiedene Aufnahmen." if n < 6 else ""
    return (f"{name}: Gesicht auf {n} von {len(gut)} Bildern gelernt." if art == "person" else f"{name}: als {daten['sorte']} aus {n} Bildern gelernt.") + wenig


def _datei(name):
    return re.sub(r"[^\w-]+", "_", name.strip().lower()) or "ohne"


_bekannt = {}


def bekannte():
    """{Name: Gelerntes}, nach jeder Änderung im Ordner neu gelesen"""
    o = ordner()
    dateien = sorted(o.glob("[!.]*.npz")) if o.is_dir() else []
    stand = tuple((str(f), f.stat().st_mtime_ns) for f in dateien)
    if _bekannt.get("stand") != stand:
        alle, kaputt = {}, []
        for f in dateien:
            name = f.stem.replace("_", " ").title()          # so gut es der Dateiname hergibt
            try:
                with np.load(f, allow_pickle=False) as z:
                    name = str(z["name"])
                    if int(z["stand"]) == STAND:
                        alle[name] = {"art": str(z["art"]), "werte": z["werte"], "sorte": str(z["sorte"]), "streng": float(z["streng"])}
                        continue
            except Exception:           # beschädigt
                pass
            kaputt.append(name)         # auch Messwerte einer älteren Fassung von monk passen nicht mehr
        _bekannt.clear()
        _bekannt.update(stand=stand, alle=alle, kaputt=kaputt)
    return _bekannt["alle"]


def neu_zu_lernen():
    """Namen, deren Messwerte beschädigt oder veraltet sind"""
    bekannte()
    return _bekannt["kaputt"]


def _neu_lernen(name):
    return f"{name} muss ich neu lernen, die gemerkten Messwerte sind beschädigt oder veraltet: monk personen lerne ORDNER. Oder ganz vergessen: monk personen vergiss \"{name}\""


def vergiss(name):
    treffer = next((n for n in [*bekannte(), *neu_zu_lernen()] if n.lower() == name.lower()), None)
    if treffer is None:
        raise MonkFehler(f"{name} kenne ich nicht." + (f" Gelernt sind: {', '.join(bekannte())}." if bekannte() else ""))
    (ordner() / f"{_datei(treffer)}.npz").unlink(missing_ok=True)
    _bekannt.clear()
    return treffer


# --- Wiederfinden ----------------------------------------------------------------------
def deute(text):
    """„Erika am Fenster“ -> (["Erika"], "am Fenster"). Nur gelernte Namen, ganze Wörter."""
    da = []
    if not text:
        return da, text
    for n in neu_zu_lernen():           # sonst suchte das Bildmodell nach dem Namen und fände irgendwen
        if n not in bekannte() and re.search(rf"(?<!\w){re.escape(n)}s?(?!\w)", text, re.I):
            raise MonkFehler(_neu_lernen(n))
    for n in sorted(bekannte(), key=len, reverse=True):
        m = re.search(rf"(?<!\w)(?:(?:mit|von|with|of)\s+)?{re.escape(n)}s?(?!\w)", text, re.I)
        if m:
            da.append(n)
            text = text[:m.start()] + " " + text[m.end():]
    if da:
        text = re.sub(r"^\W*(?:(?:und|and|mit|with|oder)\b\W*)*|(?:\W*\b(?:und|and|mit|with|oder))*\W*$", "", " ".join(text.split()), flags=re.I)
    return da, text


def _gesichter(clip, blick=None):
    """Alle Gesichter im Clip: (Zeit je Gesicht, Vektoren). Einmal gemessen, dann gemerkt, unabhängig davon, wen man später sucht."""
    if getattr(clip, "gesichter", None) is not None:
        return clip.gesichter
    ablage = clip.ablage.with_name(re.sub(r"_[\d.]+\.npz$", "_wer.npz", clip.ablage.name)) if clip.ablage else None
    try:
        with np.load(ablage) as z:
            if int(z["stand"]) == STAND:
                clip.gesichter = z["t"], z["v"]
                return clip.gesichter
    except Exception:           # noch nicht da, alt oder beschädigt: messen
        pass
    blick = blick() if blick else Blick()
    zeit, vek = [], []
    dauer = clip.info["dauer"]
    je_s = 1.0 if dauer < 600 else 600 / dauer
    for i, x in enumerate(_filmbilder(clip.pfad, je_s, max(1, round(dauer * je_s) + 1))):
        for _, v in blick(x)[:8]:
            zeit.append((i + .5) / je_s if i else 0.0)
            vek.append(v)
    t, v = np.array(zeit, np.float32), np.stack(vek) if vek else np.zeros((0, 128), np.float32)
    if ablage:
        tmp = ablage.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, t=t, v=v, stand=STAND, je_s=je_s)
        tmp.replace(ablage)
    clip.gesichter = t, v
    return clip.gesichter


# --- „Keine Gesichter mehr“ --------------------------------------------------------------
FEHLT = "Gesichter finde ich nur sicher, wenn die Gesichtserkennung da ist. Einmal mit Internet: monk personen laden"


def meint_gesichter(text):
    """„Gesichter“, „ein Gesicht“, „faces“: irgendein Gesicht. „Gesicht aus Stein“ sucht das Bildmodell."""
    return bool(re.fullmatch(r"\W*(?:(?:die|das|irgendwelche|irgendein|ein|alle|fremden?|erkennbaren?|any|the)\s+)*(?:gesicht(?:er|ern|s)?|faces?)\W*", text or "", re.I))


class Finder:
    """Sagt nur, ob ein Gesicht im Bild ist, auch ein kleines. Vergleicht niemanden."""

    def __init__(self):
        _leise()
        self.netz = cv2.FaceDetectorYN.create(_modell("finden"), "", (320, 320), .7, .3, 50)

    def __call__(self, bgr):
        h, b = bgr.shape[:2]
        self.netz.setInputSize((b, h))
        return self.netz.detect(bgr)[1] is not None


def _mit_gesicht(clip, finder):
    """(Sekunden mit Gesicht, Bilder je Sekunde). Einmal gemessen, dann gemerkt."""
    if getattr(clip, "mit_gesicht", None) is not None:
        return clip.mit_gesicht
    ablage = clip.ablage.with_name(re.sub(r"_[\d.]+\.npz$", "_gesicht.npz", clip.ablage.name)) if getattr(clip, "ablage", None) else None
    try:
        with np.load(ablage) as z:
            if int(z["stand"]) == STAND:
                clip.mit_gesicht = z["t"], float(z["je_s"])
                return clip.mit_gesicht
    except Exception:           # noch nicht da, alt oder beschädigt: messen
        pass
    dauer = clip.info["dauer"]
    je_s, zeit = min(2.0, max(.2, 1200 / dauer)), []
    for ab in np.arange(0, dauer, 60 / je_s):           # stückweise, sonst wird bei langen Clips der Speicher knapp
        for i, x in enumerate(_filmbilder(clip.pfad, je_s, 60, ab=float(ab))):
            if finder(x):
                zeit.append(ab + i / je_s)
    t = np.array(zeit, np.float32)
    if ablage:
        tmp = ablage.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, t=t, stand=STAND, je_s=je_s)
        tmp.replace(ablage)
    clip.mit_gesicht = t, je_s
    return clip.mit_gesicht


def gesichter_da(clips):
    """Messpunkte aller Clips hintereinander, an denen ein Gesicht zu sehen ist. None: Die Gesichtserkennung ist nicht geladen."""
    try:
        finder = Finder()
    except MonkFehler:
        return None
    aus = []
    for c in clips:
        da = np.zeros(len(c.t), bool)
        t, je_s = _mit_gesicht(c, finder)
        for z in t:
            da |= np.abs(c.t - z) <= max(.8, 1.05 / je_s)
        aus.append(da)
    return np.concatenate(aus)


def _wie(v, werte):
    """Ähnlichkeit zu einer gelernten Person: Mittel der drei besten Beispiele, damit eines allein nicht entscheidet"""
    s = np.sort(v @ werte.T, axis=1)[:, ::-1]
    return s[:, :min(3, s.shape[1])].mean(1)


def _person(clip, name, blick):
    t, v = _gesichter(clip, blick)
    alle = {n: p for n, p in bekannte().items() if p["art"] == "person"}
    da = np.zeros(len(clip.t), bool)
    if not len(v):
        return da
    s = _wie(v, alle[name]["werte"])
    andere = np.max([_wie(v, p["werte"]) for n, p in alle.items() if n != name], 0) if len(alle) > 1 else np.full(len(v), -1.)
    for z in t[(s >= alle[name]["streng"]) & (s >= andere + ABSTAND)]:
        da |= np.abs(clip.t - z) <= 1.05            # gemessen wird jede Sekunde
    return da


def _tier(clip, name, augen):
    """Erst schaut das Bildmodell, wo überhaupt so ein Tier ist, dann vergleicht es dort näher mit den Beispielen"""
    p = bekannte()[name]
    da = np.zeros(len(clip.t), bool)
    if augen is None or clip.vek is None:
        return da
    sorte = augen.texte([f"ein Foto von einem {p['sorte']}"])[0]
    orte = np.flatnonzero(clip.vek @ sorte >= TIER_DA)
    andere = [q["werte"] for n, q in bekannte().items() if n != name and q["art"] == "tier"]
    for i in orte[:: max(1, len(orte) // 24)]:
        roh = ffmpeg("-v", "error", "-ss", f"{clip.t[i]:.3f}", "-i", clip.pfad, "-map", "0:v:0", "-an", "-vf", f"scale='min({BREITE},iw)':-2",
                     "-frames:v", 1, "-c:v", "bmp", "-f", "image2pipe", "-", roh=True)
        if not roh:
            continue
        v = augen.bilder(_ausschnitte(cv2.imdecode(np.frombuffer(roh, np.uint8), cv2.IMREAD_COLOR)))
        v = v[v @ sorte >= TIER_DA]
        if len(v) and (s := _wie(v, p["werte"]).max()) >= p["streng"] and all(s > _wie(v, a).max() for a in andere):
            nah = max(1, len(orte) // 24)
            da[orte[(np.abs(np.arange(len(orte)) - np.flatnonzero(orte == i)[0]) < nah)]] = True
    return da


def wo(clips, namen, augen=None, blick=None):
    """Messpunkte aller Clips, an denen alle genannten zu sehen sind"""
    alle, b = [], [blick] if blick else []

    def hole():         # erst laden, wenn wirklich etwas zu messen ist
        if not b:
            b.append(Blick())
        return b[0]
    for c in clips:
        da = np.ones(len(c.t), bool)
        for n in namen:
            merk = c.__dict__.setdefault("wer", {})
            stand = (n, _bekannt.get("stand"))
            if stand not in merk:
                if bekannte()[n]["art"] == "person":
                    merk[stand] = _person(c, n, hole)
                else:
                    merk[stand] = _tier(c, n, augen)
            da &= merk[stand]
        alle.append(da)
    return np.concatenate(alle)


# --- Befehl ------------------------------------------------------------------------------
def _augen(melde):
    from .sehen import Augen
    return Augen() if Augen.vorhanden() and not os.environ.get("MONK_OHNE_BILDMODELL") else None


def befehl(a):
    if a.was == "laden":
        Blick(True)
        print("Die Gesichtserkennung ist da.")
    elif a.was == "lerne":
        if not a.wert:
            raise MonkFehler("Welcher Ordner? Darin je Name ein Ordner mit Beispielbildern: monk personen lerne ORDNER")
        ort = Path(a.wert).expanduser()
        if not ort.is_dir():
            raise MonkFehler(f"Den Ordner {ort} gibt es nicht.")
        unter = [(a.name, ort)] if a.name else [(o.name, o) for o in sorted(ort.iterdir()) if o.is_dir() and not o.name.startswith(".")]
        if not unter:
            raise MonkFehler(f"In {ort} liegen keine Unterordner. Leg je Name einen an, oder sag, wer es ist: monk personen lerne ORDNER --name NAME")
        blick, augen, fehler = Blick(True), _augen(print), []
        for name, o in unter:
            try:
                print(lerne(name, o, augen, print, blick))
            except MonkFehler as f:
                fehler.append(str(f))
        for f in fehler:
            print(f"  Hinweis: {f}")
        if len(fehler) == len(unter):
            return 1
        print("Gemerkt sind nur Messwerte auf diesem Rechner, keine Bilder. Jetzt geht zum Beispiel: \"am Anfang " + unter[0][0] + "\"")
    elif a.was == "vergiss":
        print(f"{vergiss(a.wert or '')} ist vergessen.")
    elif a.was == "zeige":
        return _zeige(a.wert)
    else:
        for n, p in bekannte().items():
            print(f"{n}: {p['sorte'] or 'Person'}, aus {len(p['werte'])} Beispielen")
        for n in neu_zu_lernen():
            print(_neu_lernen(n))
        if not bekannte() and not neu_zu_lernen():
            print("Ich kenne noch niemanden. Leg je Name einen Ordner mit 8 bis 15 Bildern an, dann: monk personen lerne ORDNER")
    return 0


def _zeige(ort):
    from . import material
    from .projekt import Projekt
    if not ort:
        raise MonkFehler("In welchem Projekt soll ich nachsehen? monk personen zeige ORDNER")
    if not bekannte():
        raise MonkFehler("Ich kenne noch niemanden. Zuerst: monk personen lerne ORDNER")
    augen = _augen(print)
    clips, _ = material.einlesen(Projekt(ort), augen, print)
    for n in bekannte():
        da, i, zeilen = wo(clips, [n], augen), 0, []
        for c in clips:
            k, i = da[i:i + len(c.t)], i + len(c.t)
            if k.any():
                zeilen.append(f"  {c.name} ab {c.t[k][0]:.0f} s")
        print(f"{n}: " + (f"in {len(zeilen)} Aufnahmen" if zeilen else "nirgends sicher erkannt"))
        print("\n".join(zeilen[:20]) + ("\n" if zeilen else ""), end="")
    return 0


def melde_an(neu):
    x = neu("personen", befehl, "Personen und Tiere beim Namen lernen und in den Aufnahmen finden")
    x.add_argument("was", nargs="?", choices=["lerne", "zeige", "vergiss", "laden"], help="lerne ORDNER (je Name ein Unterordner), zeige PROJEKT, vergiss NAME, laden. Ohne: wen ich kenne")
    x.add_argument("wert", nargs="?")
    x.add_argument("--name", help="Der ganze Ordner zeigt diese eine Person oder dieses Tier")
