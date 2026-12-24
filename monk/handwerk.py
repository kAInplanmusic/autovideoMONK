"""Werkzeuge rund um den Schnitt: sicher kopieren, archivieren, Messbilder, Shotlist."""
import csv
import hashlib
import os
import shutil
from pathlib import Path

from . import MonkFehler
from .ff import ffmpeg, sonde


def summe(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def kopiere_geprueft(paare, ziel, melde=print):
    """Kopiert [(quelle, relativer Pfad)], liest jede Kopie zurück und vergleicht SHA-256. Überschreibt nie abweichende Dateien."""
    ziel = Path(ziel).expanduser().resolve()
    ziel.mkdir(parents=True, exist_ok=True)
    bedarf = sum(q.stat().st_size for q, r in paare if not (ziel / r).exists())
    frei = shutil.disk_usage(ziel).free
    if bedarf > frei:
        raise MonkFehler(f"Zu wenig Platz: {bedarf / 1e9:.1f} GB nötig, {frei / 1e9:.1f} GB frei.")
    zeilen = []
    for nr, (q, rel) in enumerate(paare, 1):
        z, s = ziel / rel, summe(q)
        if z.exists():
            if summe(z) != s:
                raise MonkFehler(f"Am Ziel liegt schon eine andere Datei gleichen Namens: {z}. Nichts überschrieben.")
        else:
            z.parent.mkdir(parents=True, exist_ok=True)
            tmp = z.with_name(z.name + ".teil")
            shutil.copy2(q, tmp)
            with open(tmp, "rb+") as f:
                os.fsync(f.fileno())
            if summe(tmp) != s:
                tmp.unlink()
                raise MonkFehler(f"Kopie fehlerhaft, bitte Datenträger prüfen: {q}")
            tmp.replace(z)
        zeilen.append(f"{s}  {rel}")
        melde(f"[{nr}/{len(paare)}] geprüft: {rel}")
    liste = ziel / "pruefsummen.sha256"
    alt = liste.read_text(encoding="utf-8").splitlines() if liste.exists() else []
    neu = {z.split("  ", 1)[1]: z for z in alt + zeilen if "  " in z}
    liste.write_text("\n".join(neu.values()) + "\n", encoding="utf-8")
    return len(zeilen), liste


def sichere(quelle, ziel, melde=print):
    quelle = Path(quelle).expanduser().resolve()
    if not quelle.is_dir():
        raise MonkFehler(f"Ordner nicht gefunden: {quelle}")
    if Path(ziel).expanduser().resolve().is_relative_to(quelle):
        raise MonkFehler("Das Ziel darf nicht im Quellordner liegen.")
    paare = [(p, str(p.relative_to(quelle))) for p in sorted(quelle.rglob("*")) if p.is_file() and not p.is_symlink()]
    if not paare:
        raise MonkFehler("Der Quellordner ist leer.")
    return kopiere_geprueft(paare, ziel, melde)


def archiviere(projekt, plan, ziel, melde=print):
    """Nur, was der Schnitt braucht: benutzte Quellen, Musik, Pläne, fertige Videos, Timelines. Ohne Zwischenspeicher."""
    namen = {s["quelle"] for s in plan["plaetze"]} | {x for x in (plan["musik"].get("datei"), *(plan["auftrag"].get(k) for k in ("lut", "logo", "schrift"))) if x}
    if Path(ziel).expanduser().resolve().is_relative_to(projekt.wurzel):
        raise MonkFehler("Das Archiv darf nicht im Projektordner liegen.")
    paare = [(projekt.wurzel / n, n) for n in sorted(namen)]
    fehlt = [r for q, r in paare if not q.exists()]
    if fehlt:
        raise MonkFehler("Quellen fehlen: " + ", ".join(fehlt))
    paare += [(p, projekt.rel(p)) for p in sorted(projekt.eigen.rglob("*")) if p.is_file() and projekt.cache not in p.parents]
    return kopiere_geprueft(paare, ziel, melde)


def messbild(video, zeit, ziel):
    """Ein Standbild mit RGB-Parade, Vektorskop (Hauttonlinie), Histogramm, Falschfarben und Zebra."""
    d = (sonde(video) or {}).get("dauer", 0)
    if not 0 <= zeit < max(d, .01):
        raise MonkFehler(f"Zeitpunkt liegt außerhalb des Videos (0 bis {d:.1f} s).")
    g = "scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv444p"
    ffmpeg(
        "-v",
        "error",
        "-ss",
        zeit,
        "-i",
        video,
        "-frames:v",
        1,
        "-filter_complex",
        f"[0:v]split=3[q1][q2][q3];[q1]{g},split=3[a][e][f];[q2]scale=640:360,setsar=1,split=2[b][d];[q3]scale=640:360,setsar=1,format=yuv444p[c];"
        "[b]format=gbrp,waveform=mode=column:display=parade:components=7:intensity=0.2:graticule=green,scale=640:360,format=yuv444p[w];"
        "[c]vectorscope=mode=color3:graticule=color:flags=name,scale=360:360,pad=640:360:140:0,"
        "geq=lum='if(lt(abs((X-320)*0.839-(Y-180)*0.545),1)*lt(Y,180)*lt(hypot(X-320,Y-180),165),200,lum(X,Y))':cb='cb(X,Y)':cr='cr(X,Y)',format=yuv444p[v];"
        "[d]format=gbrp,histogram=display_mode=overlay:levels_mode=logarithmic,scale=640:360,format=yuv444p[h];"
        "[e]format=gray,format=yuv444p,pseudocolor=preset=turbo,format=yuv444p[x];"
        "[f]geq=lum='if(gt(lum(X,Y),235)*lt(mod(X+Y,12),6),16,lum(X,Y))':cb='cb(X,Y)':cr='cr(X,Y)'[z];"
        "[a][w][v]hstack=3[o];[h][x][z]hstack=3[u];[o][u]vstack",
        "-update",
        1,
        ziel,
    )
    return ziel


def shotlist(projekt, clips, auftrag, augen, ziel):
    """Vergleicht Wünsche mit dem Material: Was ist da, was muss noch gedreht werden?"""
    from .plan import Auswahl
    from .sehen import SCHWELLE
    aw, zeilen = Auswahl(clips, augen), []
    for nr, s in enumerate(auftrag["szenen"], 1):
        g = aw.sicherheit(s["suche"])
        t = aw.suche(s["suche"], 1)
        status = "vorhanden" if g >= SCHWELLE + .015 else "unsicher" if g >= SCHWELLE - .015 else "fehlt"
        zeilen.append({"nr": nr, "abschnitt": s["wo"], "bild": s["suche"], "status": status,
                       "beste_stelle": f"{t[0]['datei']} ab {t[0]['ab_s']} s" if t and status != "fehlt" else "",
                       "drehen": "" if status == "vorhanden" else "Totale, Halbnahe und Detail, je 8 Sekunden ruhig halten"})
    with open(ziel, "w", newline="", encoding="utf-8-sig") as f:      # utf-8-sig: Umlaute auch in Excel richtig
        w = csv.DictWriter(f, ["nr", "abschnitt", "bild", "status", "beste_stelle", "drehen"], delimiter=";")
        w.writeheader()
        w.writerows(zeilen)
    return zeilen
