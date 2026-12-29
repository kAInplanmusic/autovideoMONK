"""Ein Ordner voller Lieblingsvideos: Jeder Unterordner ist eine Stilrichtung, eine Notiz daneben sagt, was daran gut ist.

    Vorbilder/
      Werkstatt/
        funken.mp4
        funken.txt          Tempo super, Farben nicht übernehmen
        [Einstieg] messe.mp4
        links.txt           je Zeile ein Link und eine Notiz dazu

Gemerkt werden nur Messwerte, nie das Video. Ein Link wird nicht geladen, von ihm bleibt die Notiz als Merksatz.
"""
import hashlib
import re
import tempfile
from pathlib import Path

from . import MonkFehler, gedaechtnis as gd
from .projekt import VIDEO, lies_text

NAME = "vorbilder"          # so heißt der Ordner, den „monk sichten“ von selbst mitliest
_NICHT = (r"(?:nicht\s+(?:über\w+|nehmen|mitnehmen|beachten|merken|wichtig)|ignorier\w*|egal|weglassen|auslassen|(?<!\w)ohne\s+(?:die|den|das)?|außer(?:\s+(?:den|dem|der|die))?"
          r"|zählt\s+nicht|zählen\s+nicht)")
_ZEIT = r"(\d{1,3}):(\d{2})"
_WORTE = {**gd.WORTE, "tempo": gd.WORTE["tempo"] + r"|schnitt(?!stelle)|takt|schlag|beat", "look": gd.WORTE["look"] + r"|licht"}


def _bereiche(t):
    return {d for d, w in _WORTE.items() if re.search(w, t, re.I)} - ({"tempo"} if re.search(gd.WORTE["einstieg"], t, re.I) and not re.search(r"tempo|rhythmus|takt|schlag", t, re.I) else set())


def ausschnitt(t):
    """(von, bis, Rest): „ab 0:20 bis 1:10“, „erste 30 Sekunden“. bis None heißt bis zum Schluss."""
    sek = lambda a, b: int(a) * 60 + int(b)
    if m := re.search(rf"(?:ab|von)?\s*{_ZEIT}\s*(?:bis|-|–)\s*(?:zu\s+)?{_ZEIT}", t, re.I):
        return sek(m[1], m[2]), sek(m[3], m[4]), t[:m.start()] + " " + t[m.end():]
    if m := re.search(rf"\bab\s+{_ZEIT}", t, re.I):
        return sek(m[1], m[2]), None, t[:m.start()] + " " + t[m.end():]
    if m := re.search(rf"\b(?:nur\s+)?bis\s+{_ZEIT}", t, re.I):
        return 0, sek(m[1], m[2]), t[:m.start()] + " " + t[m.end():]
    if m := re.search(r"\b(?:nur\s+)?(?:die\s+)?ersten?\s+(\d{1,3})\s*(?:s|sek\w*)\b", t, re.I):
        return 0, int(m[1]), t[:m.start()] + " " + t[m.end():]
    return 0, None, t


def fokus(notiz):
    """Was zählt und was nicht: {"weg": Bereiche, "gut": Bereiche, "art", "von", "bis", "text"}"""
    von, bis, t = ausschnitt(notiz or "")
    art = re.search(r"(?im)^\s*(?:art|stil)\s*:\s*(.+?)\s*$", t)
    t = t[:art.start()] + t[art.end():] if art else t
    weg, gut, rest = set(), set(), []
    for zeile in re.split(r"[\n.;!]|\baber\b", t):
        kopf = re.match(r"\s*([\wäöüß ]{2,30}):\s*(.+)", zeile)
        if kopf and (re.search(_NICHT, kopf[1], re.I) or re.fullmatch(r"\s*(?:gut|super|merken|übernehmen|toll|top)\s*", kopf[1], re.I)):
            (weg if re.search(_NICHT, kopf[1], re.I) else gut).update(_bereiche(kopf[2]))
            continue
        davor = set()
        for satz in zeile.split(","):
            hier = _bereiche(satz)
            if re.search(_NICHT, satz, re.I):           # „Farben sind mir zu blau, nicht übernehmen“ meint die Farben von eben
                weg |= hier or davor
            else:
                rest.append(satz.strip())
            davor = hier or davor
    behalten = [s for s in rest if s and not _bereiche(s) & weg]
    for satz in behalten:               # „Tempo und Übergänge super“ lobt beides
        noten, *_ = gd.deute(satz)
        if any(n > 3 for n in noten.values()):
            gut |= {d for d, n in noten.items() if n > 3} | {d for d in _bereiche(satz) if noten.get(d, 5) >= 3}
    return {"weg": weg - gut, "gut": gut, "art": art[1] if art else None, "von": von, "bis": bis, "text": ". ".join(behalten)}


def vermesse(video, f, melde=print):
    """Wie gedaechtnis.vermesse, auf Wunsch nur ein Ausschnitt"""
    if not f["von"] and f["bis"] is None:
        return gd.vermesse(video, melde)
    from .ff import ffmpeg
    with tempfile.TemporaryDirectory() as t:
        teil = Path(t) / "teil.mp4"
        ffmpeg("-ss", f["von"], *(["-t", f["bis"] - f["von"]] if f["bis"] is not None else []), "-i", video, "-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=-2:360", "-c:v", "libx264",
               "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", teil)
        return gd.vermesse(teil, melde)


def _notiz(video):
    """Text daneben und in Klammern im Namen: „[Tempo] messe.mp4“, „messe (nur Einstieg).mp4“"""
    klammern = re.findall(r"[\[(]([^\])]+)[\])]", video.stem)
    daneben = next((lies_text(f) for e in (".txt", ".md") if (f := video.with_suffix(e)).is_file()), "")
    return "\n".join([*(f"gut: {k}" if _bereiche(k) and not re.search(_NICHT, k, re.I) else k for k in klammern), daneben]).strip()


def _links(datei):
    for z in lies_text(datei).splitlines():
        if m := re.search(r"https?://\S+", z):
            yield m[0], re.sub(r"^[\s#\-–|:\"„]+|[\s\"“]+$", "", z[m.end():]) or z[:m.start()].strip(" -:#")


def _stile(wurzel):
    """[(Name der Stilrichtung oder None, Ordner)]"""
    return [(None, wurzel)] + [(o.name.replace("_", " ").strip(), o) for o in sorted(wurzel.iterdir()) if o.is_dir() and not o.name.startswith((".", "autovideomonk"))]


def lerne(wurzel, melde=print):
    """Liest alles Neue. Liefert (Videos gelernt, Links gemerkt, was nicht ging)."""
    wurzel = Path(wurzel).expanduser()
    gelernt, gemerkt, fehler = 0, 0, []
    for stil, ordner in _stile(wurzel):
        for v in sorted(f for f in ordner.iterdir() if f.is_file() and f.suffix.lower() in VIDEO and not f.name.startswith(".")):
            notiz = _notiz(v)
            f = fokus(notiz)
            art = f["art"] or stil
            marke = hashlib.sha1(f"{v.name}|{v.stat().st_size}|{notiz}|{art}".encode()).hexdigest()[:12]
            if any(b.get("marke") == marke for b in gd.lade()["belege"]):
                continue
            melde(f"{v.name}: sehe ich mir an ...")
            try:
                m = vermesse(v, f, melde)
            except MonkFehler as x:
                fehler.append(f"{v.name}: {x}")
                continue
            with gd.offen() as g:
                gd.vorbild(g, v, f["text"], art, melde=melde, v=m, fokus=f, marke=marke)
            gelernt += 1
        for d in (x for x in ordner.iterdir() if x.is_file() and x.name.lower() == "links.txt"):
            for link, notiz in _links(d):
                if not notiz:
                    fehler.append(f"{link}: Schreib dazu, was daran gut ist. Den Link selbst öffne ich nicht.")
                    continue
                satz = f"{notiz} (Vorbild: {link})"[:400]
                with gd.offen() as g:
                    if not any(n["text"] == satz for n in g["notizen"]):
                        gd.merke(g, satz, stil)
                        gemerkt += 1
    return gelernt, gemerkt, fehler


def bericht(g, art=None):
    """Was die Vorbilder je Stilrichtung gemeinsam haben, in einem Satz"""
    aus, arten = [], {}
    for b in g["belege"]:
        if b["quelle"] == "vorbild" and b.get("mass") and art in (None, b["kontext"]["art"]):
            arten.setdefault(b["kontext"]["art"], []).append(b)
    for a, x in sorted(arten.items()):
        lang = sorted(b["mass"]["laenge_im_mittel"] for b in x if "tempo" in b["noten"])
        takt = [b["mass"]["auf_dem_schlag"] for b in x if b["mass"].get("auf_dem_schlag") is not None and "tempo" in b["noten"]]
        teile = [f"{len(x)} {'Vorbild' if len(x) == 1 else 'Vorbilder'}"]
        if lang:
            teile.append(f"im Mittel {lang[len(lang) // 2]:.1f} s je Einstellung".replace(".", ","))
        if takt:
            teile.append(f"{sum(takt) / len(takt):.0%} der Schnitte auf dem Schlag")
        for d in gd.OPTIONEN:
            w = [b["wahl"][d] for b in x if d in b["noten"] and b["wahl"].get(d)]
            if w and d != "tempo" and (haupt := max(set(w), key=w.count)) != gd.STANDARD[d] and w.count(haupt) > len(w) / 2:
                teile.append(f"{gd.NAME[d]} {haupt}")
        aus.append(f"{a}: {', '.join(teile)}" + (". Verlässlich wird es ab drei" if len(x) < 3 else ""))
    return aus


def stil_im_text(text, g=None):
    """„30 Sekunden im Stil Werkstatt“ -> („werkstatt“, „30 Sekunden“). Nur Stilrichtungen, zu denen es Vorbilder oder Noten gibt."""
    arten = {b["kontext"]["art"] for b in (g or gd.lade())["belege"]} - {"allgemein"}
    for a in sorted(arten, key=len, reverse=True):
        wort = r"[\s_-]+".join(re.escape(x) for x in re.split(r"[\s_-]+", a))
        if m := re.search(rf"\s*,?\s*\b(?:im|in\s+dem|in\s+meinem|mit\s+dem)\s+stil\s+(?:von\s+|meiner\s+)?[\"„]?{wort}[\"“]?(?:[\s-]*(?:vorbilder|videos))?(?!\w)|\bstil\s*:\s*{wort}(?!\w)"
                         rf"|\s*,?\s*\bwie\s+(?:in\s+)?mein\w*\s+{wort}[\s-]*vorbilder\b", text, re.I):
            return a, (text[:m.start()] + " " + text[m.end():]).strip(" ,")
    return None, text


def vergleich(g, plan):
    """„Deine Vorbilder schneiden alle 1,4 s, dieses Video alle 2,1 s.“ Leer, wenn es nichts zu vergleichen gibt."""
    art = ((plan.get("erfahrung") or {}).get("kontext") or {}).get("art")
    lang = sorted(b["mass"]["laenge_im_mittel"] for b in g["belege"] if b["quelle"] == "vorbild" and b.get("mass") and b["kontext"]["art"] == art and "tempo" in b["noten"])
    if not lang or art == "allgemein" or not plan["plaetze"]:
        return ""
    hier = plan["bilder"] / plan["fps"] / len(plan["plaetze"])
    return f"Deine Vorbilder „{art}“ schneiden im Mittel alle {lang[len(lang) // 2]:.1f} s, dieses Video alle {hier:.1f} s.".replace(".", ",").removesuffix(",") + "."
