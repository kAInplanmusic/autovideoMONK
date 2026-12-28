"""4K, mehrere Songs, ohne Musik, Zeitlupe, schwankende Bildrate, Zwischenspeicher, Restzeit, Vorschau mit Nummern."""
import json
import os
import shutil
import subprocess

import numpy as np
import pytest
from hilfen import bilder, ff, klick, plan_von

from monk import MonkFehler, bau as bauen, cli, effekte as ef, material, musik, plan as pl, rendern
from monk.ff import Restzeit, sonde
from monk.projekt import Projekt, lies_text, nummer


def video(o, muster="*.mp4"):
    return max((o / "autovideomonk" / "fertig").glob(muster), key=lambda f: f.stat().st_mtime)


def groesse(f):
    i = sonde(f)
    return i["breite"], i["hoehe"]


def bau(o, plaetze, fps=25, **auftrag):
    """Baut aus einem echten Plan einen mit genau diesen Szenen."""
    assert cli.main(["mach", str(o), "4 Sekunden", "--nur-plan", "--ohne-musik"]) == 0
    p = plan_von(o)
    basis, von, neu = p["plaetze"][0], 0, []
    for nr, (n, x) in enumerate(plaetze, 1):
        neu.append(dict(basis, nr=nr, von=von, bis=von + n, **{"uebergang": "schnitt", "effekt": None, "originalton": False, **x}))
        von += n
    p.update(plaetze=neu, bilder=von, fps=fps)
    p["auftrag"].update(auftrag)
    (o / "p.json").write_text(json.dumps(p))
    return p


# --- 4K ----------------------------------------------------------------------
@pytest.mark.parametrize("fmt,soll", [("16:9", (3840, 2160)), ("9:16", (2160, 3840)), ("1:1", (2160, 2160))])
def test_4k_masse(fmt, soll):
    assert tuple(pl.masse(fmt, 2160)) == soll and pl.masse(fmt, None) == pl.masse(fmt, 1080) == list(pl.MASSE[fmt])


def test_4k_ganzer_weg_und_hinweis(tmp_path, capsys):
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=8", tmp_path / "klein.mp4")
    assert cli.main(["mach", str(tmp_path), "2 Sekunden", "--aufloesung", "4k", "--format", "16:9"]) in (0, 3)
    assert groesse(video(tmp_path)) == (3840, 2160)
    p = plan_von(tmp_path)
    assert len(bilder(video(tmp_path))) == p["bilder"] and any("genug Bildpunkte für 4K" in h for h in p["hinweise"])
    assert cli.main(["render", str(tmp_path), "--vorschau"]) in (0, 3)
    assert groesse(video(tmp_path, "*vorschau*")) == (640, 360)
    assert cli.main(["render", str(tmp_path), "--aufloesung", "1080"]) in (0, 3)
    assert groesse(video(tmp_path)) == (1920, 1080) and not any("4K" in h for h in plan_von(tmp_path)["hinweise"])


def test_feld_aufloesung_wirkt_auch_nachtraeglich():
    p = dict(format="9:16", groesse=[1080, 1920], auftrag=dict(aufloesung=2160), plaetze=[], hinweise=[])
    pl.setze_aufloesung(p, [])
    assert p["groesse"] == [2160, 3840]
    p.update(groesse=[320, 180])
    pl.setze_aufloesung(p, [])
    assert p["groesse"] == [320, 180]


@pytest.mark.parametrize("q,ziel,soll", [((3840, 2160), (3840, 2160), 1), ((1920, 1080), (3840, 2160), 2), ((3840, 2160), (2160, 3840), 3840 / 2160),
                                         ((2160, 3840), (3840, 2160), 2160 / 3840), ((3840, 2160), (2160, 2160), 1)])
def test_genug_bildpunkte_mit_zuschnitt(q, ziel, soll):
    assert pl.vergroesserung(dict(breite=q[0], hoehe=q[1], pixel=q), *ziel) == pytest.approx(soll)


# --- Musik ---------------------------------------------------------------------
def test_der_richtige_song(tmp_path):
    for n in ("A Song.mp3", "Mix Vol.1.mp3", "Mix Vol.2.mp3", "Song.mp3", "AC_DC-Hells_Bells.ogg", "Eins + Zwei.mp3"):
        (tmp_path / n).write_bytes(b"x")
    p = Projekt(tmp_path)
    w = lambda t: ([f.name for f in bauen.musik_wahl(p, t)[0]], bauen.musik_wahl(p, t)[1])
    assert w("Mix Vol.2") == (["Mix Vol.2.mp3"], []) and w("Song") == (["Song.mp3"], []) and w("song.MP3") == (["Song.mp3"], [])
    assert w("hells bells") == (["AC_DC-Hells_Bells.ogg"], [])
    assert w("Eins + Zwei") == (["Eins + Zwei.mp3"], [])
    assert w("Mix Vol.2 + Song + Mix Vol.1") == (["Mix Vol.2.mp3", "Song.mp3", "Mix Vol.1.mp3"], [])
    n, h = w("Mix")
    assert n == ["Mix Vol.1.mp3"] and "passt auf 2" in h[0]
    n, h = w("Gibtsnicht")
    assert len(n) == 1 and "nicht gefunden" in h[0]
    n, h = w("Song + Gibtsnicht")
    assert n == ["Song.mp3"] and "Gibtsnicht" in h[0]
    assert len(w("alle")[0]) == 6


def test_songfolge_bleibt_auf_dem_schlag(tmp_path):
    klick(tmp_path / "a.wav", 120, 30)
    klick(tmp_path / "b.wav", 90, 40)
    klick(tmp_path / "c.wav", 140, 20)
    dateien = [tmp_path / f"{x}.wav" for x in "abc"]
    daten = [musik.analysiere(f, rand=True) for f in dateien]
    st = [(dateien[k], a, b) for k, a, b in musik.plane_folge(daten, 60)]
    assert len(st) == 3 and sum(b - a for _, a, b in st) == pytest.approx(60, abs=.01)
    m = musik.verbinde(st, tmp_path / "x" / "f.flac")
    x = musik.lade(tmp_path / "x" / "f.flac")
    assert abs(len(x) / musik.SR - m["dauer"]) < .01 and len(m["uebergaenge"]) == 2
    assert all(a < b for a, b in zip(m["schlaege"], m["schlaege"][1:])) and all(a < b for a, b in zip(m["takt_ab"], m["takt_ab"][1:]))
    # Jeder berechnete Schlag muss auch zu hören sein
    huelle = np.array([np.abs(x[i:i + 110]).max() for i in range(0, len(x) - 110, 110)])
    an = np.flatnonzero((huelle[1:] > .1) & (huelle[:-1] < .05)) * 110 / musik.SR
    ab = [np.abs(an - t).min() for t in m["schlaege"] if 1 < t < m["dauer"] - 1]
    assert np.percentile(ab, 95) < .04, sorted(ab)[-5:]
    eins = m["schlaege"][m["phase"]::4]
    for t in m["uebergaenge"]:      # neuer Song beginnt auf der Eins und dort wird geschnitten
        assert min(abs(t - e) for e in eins) < .002
        assert round(t * 25) in [s[0] for s in pl.raster(m, 0, m["dauer"], 25)]


def test_folge_verteilt_die_zeit(tmp_path):
    m = lambda d: dict(dauer=d, hoerbar=[0, d], bpm=120, schlaege=np.arange(0, d, .5).tolist(), phase=0, takt_ab=np.arange(0, d, 2).tolist(), energie=[.5] * int(d / 2 + 1))
    laenge = lambda f: [round(b - a) for _, a, b in f]
    nah = lambda a, b: len(a) == len(b) and all(abs(x - y) <= 2 for x, y in zip(a, b))       # gewechselt wird nur auf der Eins
    assert nah(laenge(musik.plane_folge([m(200), m(20), m(200)], 120)), [50, 20, 50])
    assert nah(laenge(musik.plane_folge([m(200), m(240), m(200)], 900, alle=True)), [200, 240, 200])
    f = musik.plane_folge([m(200), m(240), m(200)], 300, alle=True)
    assert [k for k, *_ in f] == [0, 1] and sum(laenge(f)) == 300
    assert min(laenge(musik.plane_folge([m(57), m(200)], 60, alle=True))) >= 6
    assert len(musik.plane_folge([m(100)] * 9, 20)) == 2


def test_mehrere_songs_im_video(ordner, capsys):
    os.rename(ordner / "lied.wav", ordner / "eins.wav")
    klick(ordner / "zwei.wav", 100, 30)
    assert cli.main(["mach", str(ordner), "40 Sekunden", "--vorschau"]) == 0
    aus = capsys.readouterr().out
    assert "alle Songs" in aus and "gekürzt" in aus and plan_von(ordner)["bilder"] == 30 * plan_von(ordner)["fps"]
    assert cli.main(["mach", str(ordner), "40 Sekunden", "--musik", "alle", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert p["bilder"] == 40 * p["fps"] == len(bilder(video(ordner))) and len(p["musik"]["folge"]) == 2
    wechsel = p["musik"]["folge"][0]["bis_s"] - p["musik"]["folge"][0]["ab_s"]
    assert round(wechsel * p["fps"]) in [s["von"] for s in p["plaetze"]]
    # Archiv ohne Zwischenspeicher und ohne die einzelnen Songs muss sich gleich rendern lassen
    ziel = ordner.parent / "archiv"
    assert cli.main(["archiv", str(ordner), str(ziel)]) == 0
    assert not (ziel / "zwei.wav").exists() and cli.main(["render", str(ziel), "--vorschau"]) == 0
    shutil.rmtree(ordner / "autovideomonk" / "musik")       # gelöscht: aus den Songs neu gebaut
    assert cli.main(["render", str(ordner), "--vorschau"]) == 0
    assert (ordner / p["musik"]["datei"]).exists()


def test_ohne_musik(ordner, capsys):
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=14", "-f", "lavfi", "-i", "sine=440:d=14", ordner / "ton.mp4")
    assert cli.main(["mach", str(ordner), "6 Sekunden", "--ohne-musik", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert p["musik"]["datei"] is None and p["auftrag"]["ohne_musik"] and p["auftrag"]["originalton"]
    aus = capsys.readouterr().out
    assert "Ohne Musik" in aus and "Keine Musik im Ordner" not in aus


def test_halber_musikspeicher_wird_neu_gerechnet(ordner):
    p = Projekt(ordner)
    a = musik.analysiere(ordner / "lied.wav", p.cache)
    f = next(p.cache.glob("musik_*.json"))
    for kaputt in (f.read_text()[:200], "", "[]", "{}"):
        f.write_text(kaputt)
        assert musik.analysiere(ordner / "lied.wav", p.cache) == a


# --- Zeitlupe -------------------------------------------------------------------
def test_zeitlupe_nutzt_jedes_gefilmte_bild(tmp_path):
    ff("-f", "lavfi", "-i", "nullsrc=s=320x180:r=120:d=6,geq=lum='16+T*36':cb=128:cr=128", "-c:v", "libx264", "-crf", 6, "-pix_fmt", "yuv420p", tmp_path / "schnell.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=120:d=6", tmp_path / "test.mp4")
    bau(tmp_path, [(50, dict(quelle="test.mp4", ab_s=1.0, effekt="zeitlupe")), (50, dict(quelle="schnell.mp4", ab_s=1.0, effekt="zeitlupe")), (50, dict(quelle="schnell.mp4", ab_s=1.0))])
    assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json"), "--aufloesung", "1080"]) in (0, 3)
    v = bilder(video(tmp_path), 160, 90).astype(int)
    assert len(v) == 150
    sprung = np.abs(np.diff(v[:50], axis=0)).mean((1, 2, 3))
    assert sprung.min() > .02 * np.median(sprung) and sprung.min() > 0, "doppeltes Bild"
    h = v.mean((1, 2, 3))
    skala = (h[120] - h[100]) / (20 / 25)
    assert (h[95] - h[50]) / skala == pytest.approx(45 / 120, abs=.06)      # 4,8-fach verlangsamt
    assert ef.zeitlupe(120, 25) == 4.8 and ef.bedarf("zeitlupe", 120, 25) == pytest.approx(1 / 4.8)
    assert ef.zeitlupe(30, 25) == 2 and ef.zeitlupe(480, 25) == 8


def test_zeitlupe_wird_erkannt_und_nur_angeboten(tmp_path, capsys):
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=120:d=8", tmp_path / "schnell.mp4")
    assert cli.main(["zeig", str(tmp_path)]) == 0
    assert "120 Bilder/s (als Zeitlupe gefilmt)" in capsys.readouterr().out
    assert cli.main(["mach", str(tmp_path), "4 Sekunden", "--nur-plan"]) == 0
    p = plan_von(tmp_path)
    assert not any(s["effekt"] for s in p["plaetze"]) and any("in Zeitlupe" in h for h in p["hinweise"])
    clips, _ = material.einlesen(Projekt(tmp_path))
    s = dict(p["plaetze"][0], ab_s=7.0, von=0, bis=100, effekt="zeitlupe")
    q = dict(p, plaetze=[s], bilder=100, fps=25, hinweise=[])
    assert not pl.pruefe(q, clips) and not q["hinweise"]        # 4 s Szene braucht nur 0,83 s Quelle
    s["effekt"] = None
    assert not pl.pruefe(q, clips) and "3.0 s zu kurz" in q["hinweise"][0]


# --- Bild und Ton zusammen ---------------------------------------------------------
def _schwankend(ziel, zeiten, blitze, dauer, ton_ab=0):
    """Video, dessen Bilder genau zu den genannten Zeiten kommen. Weiß während der Blitze, dazu Piep."""
    v, a = ziel.with_name("v.mkv"), ziel.with_name("a.wav")
    aus = "+".join(f"between(t,{b},{b + .3 - 1e-4})" for b in blitze)
    ausdruck = "+".join(f"eq(n,{round(z * 1000)})" for z in zeiten)
    ff("-f", "lavfi", "-i", f"color=0x202020:s=320x180:r=1000:d={dauer},drawbox=c=white:t=fill:enable='{aus}',select='{ausdruck}'", "-vsync", "passthrough",
       "-c:v", "libx264", "-g", 250, "-bf", 0, "-pix_fmt", "yuv420p", v)
    ff("-f", "lavfi", "-i", f"aevalsrc='if({aus},0.5*sin(2*PI*1000*t),0)':s=48000:d={dauer}", *(["-ss", ton_ab] if ton_ab else []), a)
    ff("-i", v, *(["-itsoffset", ton_ab] if ton_ab else []), "-i", a, "-map", 0, "-map", 1, "-c:v", "copy", "-c:a", "aac", ziel)
    v.unlink(), a.unlink()


def _versatz(o, fps):
    f = video(o)
    hell = bilder(f).mean((1, 2, 3)) > 130
    x = np.abs(musik.lade(f, 48000))
    laut = np.array([x[int(k * 48000 / fps):int((k + 1) * 48000 / fps)].max() for k in range(len(hell))]) > .05
    bl, pi = [np.flatnonzero(z[1:] & ~z[:-1]) + 1 for z in (hell, laut)]
    bl = [b for b in bl if b < len(hell) - fps]
    assert len(bl) and len(pi)
    return max(min(abs(int(b) - int(q)) for q in pi) for b in bl)


def test_bildschirmaufnahme_mit_luecken_bleibt_synchron(tmp_path):
    """Ein Bild alle zwei Sekunden, dazu Bilder genau bei Beginn und Ende der Blitze. Vorher lief das Bild bis 1 s voraus."""
    blitze = [2.5, 6.5, 10.5]
    zeiten = sorted({0, 2, 4, 6, 8, 10, 12, 14} | {x for b in blitze for x in (b, b + .3)})
    _schwankend(tmp_path / "schirm.mp4", zeiten, blitze, 15)
    bau(tmp_path, [(75, dict(ab_s=a, originalton=True)) for a in (.7, 4.9, 8.63)])
    assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json")]) in (0, 3)
    assert _versatz(tmp_path, 25) <= 1


def test_handytypische_schwankung_bleibt_synchron(tmp_path):
    zufall = np.random.default_rng(3)
    zeiten = np.round(np.cumsum(np.where(zufall.random(420) < .12, .1, .033)), 3)
    zeiten = zeiten[zeiten < 14.5]
    _schwankend(tmp_path / "handy.mp4", zeiten, [1.2, 3.4, 5.7, 8.1, 10.9, 13.0], 15)
    bau(tmp_path, [(50, dict(ab_s=a, originalton=True)) for a in (.517, 2.93, 4.61, 7.207, 10.01, 12.3)])
    assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json")]) in (0, 3)
    assert _versatz(tmp_path, 25) <= 3      # so groß ist die Lücke zwischen zwei gefilmten Bildern


def test_ton_der_spaeter_beginnt_rueckt_nicht_vor(tmp_path):
    _schwankend(tmp_path / "spaet.mkv", np.arange(0, 9.9, .04).round(3), [1.2, 3.4], 10, ton_ab=.6)
    bau(tmp_path, [(125, dict(ab_s=0.0, originalton=True))])
    assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json")]) in (0, 3)
    assert _versatz(tmp_path, 25) <= 1


@pytest.mark.parametrize("endung,args", [("mts", ["-c:v", "libx264", "-g", 50]), ("mpg", ["-c:v", "mpeg2video", "-q:v", 4])])
def test_camcorderdateien_bleiben_synchron(tmp_path, endung, args):
    ff("-f", "lavfi", "-i", "color=0x303030:s=320x180:r=25:d=12,drawbox=c=white:t=fill:enable='lt(mod(t,1),0.2)'", "-f", "lavfi", "-i",
       "aevalsrc='if(lt(mod(t,1),0.2),0.5*sin(2*PI*1000*t),0)':s=48000:d=12", *args, "-c:a", "ac3", tmp_path / f"cam.{endung}")
    bau(tmp_path, [(50, dict(ab_s=a, originalton=True)) for a in (.7, 3.613, 7.42)])
    assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json")]) in (0, 3)
    assert _versatz(tmp_path, 25) <= 1


def test_gestauchte_camcorderbilder_werden_nicht_verzerrt(tmp_path):
    ff("-f", "lavfi", "-i", "color=black:s=1440x1080:r=25:d=6,drawbox=x=620:y=400:w=200:h=267:c=white:t=fill,setsar=4/3", "-c:v", "libx264", tmp_path / "cam.mp4")
    i = sonde(tmp_path / "cam.mp4")
    assert (i["breite"], i["hoehe"], i["pixel"]) == (1920, 1080, (1440, 1080))
    bau(tmp_path, [(25, dict(ab_s=1.0))])
    for fmt, g in (("16:9", [640, 360]), ("9:16", [360, 640])):
        p = json.loads((tmp_path / "p.json").read_text())
        p.update(format=fmt, groesse=g)
        (tmp_path / "q.json").write_text(json.dumps(p))
        assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "q.json"), "--ohne-nummern"]) in (0, 3)
        w = bilder(video(tmp_path), *g)[5].mean(2) > 128
        assert w.any(0).sum() / w.any(1).sum() == pytest.approx(1, abs=.04), fmt       # Quadrat bleibt Quadrat


def test_bildrate_des_projekts():
    assert [pl.dreissiger(f) for f in (24, 25, 50, 100, 12)] == [False] * 5
    assert [pl.dreissiger(f) for f in (27.8, 29.97, 30, 59.94, 120, 240, 57.5)] == [True] * 7


# --- Zwischenspeicher und Dateien --------------------------------------------------
def test_umzug_und_neue_clips_sichten_nichts_neu(ordner, tmp_path, monkeypatch):
    p = Projekt(ordner)
    material.einlesen(p)
    neu = tmp_path / "andere Platte"
    shutil.copytree(ordner, neu)        # behält die Änderungszeiten
    monkeypatch.setattr(material, "_sichte", lambda *a: pytest.fail("neu gesichtet"))
    material.einlesen(Projekt(neu))
    echt = material.sonde               # Clips über 30 Minuten Gesamtlänge: andere Schrittweite, gleiche Sichtung
    monkeypatch.setattr(material, "sonde", lambda q: {**echt(q), "dauer": 900.0})
    clips, _ = material.einlesen(Projekt(neu))
    assert np.diff(clips[0].t).max() < 1.6


def test_alter_zwischenspeicher_wird_uebernommen(ordner, monkeypatch):
    p = Projekt(ordner)
    material.einlesen(p)
    musik.analysiere(ordner / "lied.wav", p.cache)
    for q in p.videos():
        f, x = material._ablage(p, q, 1.0)
        f.rename(f.with_name(f"{material._schluessel_alt(q)}_{x}.npz"))
    monkeypatch.setattr(material, "_sichte", lambda *a: pytest.fail("neu gesichtet"))
    material.einlesen(p)


def test_leere_szenendatei_wird_neu_gerechnet(ordner):
    assert cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau"]) == 0
    next((ordner / "autovideomonk" / "cache" / "szenen").glob("*.mkv")).write_bytes(b"")
    assert cli.main(["render", str(ordner), "--vorschau"]) == 0


def test_fassung_ueber_1000_und_nummer_im_ordnernamen(tmp_path):
    o = tmp_path / "dreh_v001"
    (o / "autovideomonk" / "plaene").mkdir(parents=True)
    (o / "autovideomonk" / "fertig").mkdir()
    p = Projekt(o)
    for v in (2, 999):
        (o / "autovideomonk" / "plaene" / f"plan_v{v:03}.json").write_text('{"version": %d}' % v)
    plan = {"fps": 25, "bilder": 25, "format": "9:16", "auftrag": {}, "musik": {}, "plaetze": [{"nr": 1, "von": 0, "bis": 25, "quelle": "a.mp4", "ab_s": 0}]}
    assert [nummer(p.plan_speichern(dict(plan))) for _ in range(3)] == [1000, 1001, 1002]
    assert p.plan_laden()["version"] == 1002 and p.plan_laden(1000)["version"] == 1000
    for n in ("dreh_v001_v001.mp4", "dreh_v001_v002_vorschau.mp4", "dreh_v001_v1002.mp4"):
        (o / "autovideomonk" / "fertig" / n).write_bytes(b"")
    assert [f.name for f in p.fertige(1)] == ["dreh_v001_v001.mp4"] and cli._video(p, {"version": 2}).name == "dreh_v001_v002_vorschau.mp4"


def test_alte_kodierung(ordner, capsys):
    q = next((ordner / "Clips").glob("*.mp4"))
    shutil.copy(q, os.fsencode(ordner) + b"/M\xfcll.mp4")
    (ordner / "auftrag.txt").write_bytes("4 Sekunden, Titel \"Grüße\"".encode("cp1252"))
    assert cli.main(["mach", str(ordner), "--nur-plan"]) == 0
    p = plan_von(ordner)
    assert p["auftrag"]["titel"] == "Grüße" and any("Müll.mp4" in h and "umbenennen" in h for h in p["hinweise"])
    f = ordner / "x.txt"
    for k in ("utf-8", "utf-8-sig", "utf-16"):
        f.write_bytes("Übergänge".encode(k))
        assert lies_text(f) == "Übergänge"


# --- Restzeit und Vorschau ----------------------------------------------------------
def test_restzeit_ist_ehrlich_und_sparsam():
    zeit, zeilen = [0.0], []
    r = Restzeit(1000, zeilen.append, lambda: zeit[0])
    r.stand(5, "x")
    assert not zeilen and r.text() == ""            # am Anfang weiß es noch nichts
    for i in range(1, 1000):
        zeit[0] = i * .5
        r.stand(i, f"Bild {i}")
    assert 3 < len(zeilen) < 25
    assert zeilen[0] == "  Bild 10, noch etwa 8 min" and not r.fertig >= r.gesamt
    r.stand(1000, "x")
    assert r.text() == ""


def test_vorschau_zeigt_nummer_und_zeit(ordner):
    assert cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"]) == 0
    a = bilder(video(ordner), 640, 360).astype(int)
    assert cli.main(["render", str(ordner), "--vorschau", "--ohne-nummern"]) == 0
    b = bilder(video(ordner), 640, 360).astype(int)
    d = np.abs(a - b).mean(3)
    assert d[:-24, :36, :200].max((1, 2)).min() > 60 and d[5:, 60:].mean() < 3
    p = plan_von(ordner)
    s = p["plaetze"][1]["von"]          # die Nummer wechselt genau mit dem Bild
    if s % p["fps"]:
        w = lambda i: a[i, :36, :26].mean(2) - b[i, :36, :26].mean(2)
        assert np.abs(w(s) - w(s - 1)).max() > 60 and np.abs(w(s - 1) - w(s - 2)).max() < 60


def test_ohne_vorschau_keine_nummern(ordner, monkeypatch):
    monkeypatch.setattr(rendern, "_nummern", lambda *a: pytest.fail("Nummern im fertigen Video"))
    assert cli.main(["mach", str(ordner), "3 Sekunden", "--nur-plan"]) == 0
    p = plan_von(ordner)
    p["groesse"] = [320, 180]
    (ordner / "p.json").write_text(json.dumps(p))
    assert cli.main(["render", str(ordner), "--plan", str(ordner / "p.json")]) == 0


def test_install_erneuert_den_modellpfad_nach_umzug(tmp_path):
    from pathlib import Path
    skript = (Path(__file__).parent.parent / "install.sh").read_text(encoding="utf-8")
    teil = "set -euo pipefail\n" + skript[skript.index("einst="):skript.index('if [ "$(stat')]
    e = tmp_path / ".config" / "autovideomonk" / "einstellungen.env"
    lauf = lambda: subprocess.run(["bash", "-c", teil], env={**os.environ, "HOME": str(tmp_path)}, check=True)
    lauf()                                  # ohne Einstellungsdatei kein Abbruch
    e.parent.mkdir(parents=True)
    for pfad, bleibt in ((tmp_path / "weg" / "modell", False), (tmp_path, True), ("/fremd/eigenes", True)):
        e.write_text(f"MONK_LLM_MODEL=auto\nMONK_MODELL={pfad}\n")
        lauf()
        assert ("MONK_MODELL" in e.read_text()) is bleibt and "MONK_LLM_MODEL=auto" in e.read_text()


def test_zeitlupe_aus_zu_wenigen_bildern_mischt_zwischenbilder(tmp_path):
    ff("-f", "lavfi", "-i", "nullsrc=s=320x180:r=30:d=6,geq=lum='16+T*36':cb=128:cr=128", "-c:v", "libx264", "-crf", 6, "-pix_fmt", "yuv420p", tmp_path / "a.mp4")
    bau(tmp_path, [(100, dict(ab_s=2.0, effekt="zeitlupe")), (50, dict(ab_s=2.0))])
    assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json")]) in (0, 3)
    h = bilder(video(tmp_path)).mean((1, 2, 3))
    skala = (h[125] - h[100]) / 1.0
    assert len(h) == 150 and (h[95] - h[100]) / skala == pytest.approx(1.9, abs=.12) and abs(h[0] - h[100]) / skala < .08


def test_ausgabe_nach_wunsch(ordner, monkeypatch):
    """Vorgabe ist beste Qualität. Wer eine kleine Datei will, bekommt sie, auch bei viel Korn."""
    cli.main(["mach", str(ordner), "3 Sekunden, 16:9", "--stil", "camcorder", "--filter", "korn:1", "--ohne-bildmodell"])
    def rechne(*a):
        cli.main(["render", str(ordner), *a])
        v = max((ordner / "autovideomonk" / "fertig").glob("*.mp4"), key=lambda f: f.stat().st_mtime)
        return v.stat().st_size * 8 / 3 / 1e6
    beste = rechne()
    monkeypatch.setenv("MONK_AUSGABE", "klein")         # persönliche Vorgabe
    klein, mittel = rechne(), rechne("--ziel", "ausgewogen")        # der Schalter geht vor
    print(klein, mittel, beste)
    assert klein < 8 < mittel < 27 < beste


def test_ausgabe_vergisst_sich_nicht_nach_der_vorschau(ordner, capsys):
    cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau", "--ohne-bildmodell"])
    cli.main(["aendere", str(ordner), "kleine Datei bitte", "--vorschau", "--ohne-bildmodell"])
    assert "Kleine Datei" in capsys.readouterr().out
    assert Projekt(ordner).plan_laden()["version"] == 1        # dafür wird keine neue Vorschau gerechnet
    cli.main(["render", str(ordner)])
    assert list((ordner / "autovideomonk" / "fertig").glob("*_klein.mp4"))


@pytest.mark.parametrize("trc", ["arib-std-b67", "smpte2084"])
def test_hdr_vom_handy_behaelt_weiss_und_mitten(trc):
    """Graukeil nach BT.2408, normales Weiß bei 203 nits. Früher kam Weiß nur bei 76 % an, HDR-Clips wirkten flau."""
    if not rendern.filter_da("zscale"):
        pytest.skip("FFmpeg ohne zscale")
    soll = np.linspace(0, 1, 11)
    nits = 203 * soll ** 2.4
    if trc == "smpte2084":
        y = (nits / 1e4) ** .1593017578125
        signal = ((.8359375 + 18.8515625 * y) / (1 + 18.6875 * y)) ** 78.84375
    else:
        e = (nits / 1000) ** (1 / 1.2)
        signal = np.where(e <= 1 / 12, np.sqrt(3 * e), .17883277 * np.log(np.maximum(12 * e - .28466892, 1e-9)) + .55991073)
    zeile = np.repeat(np.round(64 + 876 * signal), 16).astype("<u2")
    roh = np.tile(zeile, (176, 1)).tobytes() + np.full(2 * 88 * 88, 512, "<u2").tobytes()
    info = dict(hdr=True, breite=176, hoehe=176, fps=25)
    kette = rendern._bildfilter(info, 176, 176, 25, {}, 1, "x")
    aus = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p10le", "-s", "176x176", "-r", "25", "-i", "-", "-vf",
                          f"setparams=color_primaries=bt2020:color_trc={trc}:colorspace=bt2020nc:range=tv," + kette, "-frames:v", "1", "-f", "rawvideo", "-"], input=roh, capture_output=True, check=True).stdout
    ist = (np.frombuffer(aus, np.uint8)[:176 * 176].reshape(176, 176)[88, 8::16] - 16.) / 219
    assert np.abs(ist - soll)[:9].max() < .02 and ist[-1] > .92, ist.round(2)


def test_iphone_zeitlupe_wird_auf_wunsch_langsam(ordner):
    for v in ordner.rglob("*.mp4"):
        v.unlink()
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=240:d=3", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", ordner / "IMG_0002.MOV")
    cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell", "--ohne-nummern"])
    cli.main(["aendere", str(ordner), "Szene 1 in Zeitlupe", "--vorschau", "--ohne-bildmodell"])
    s = plan_von(ordner)["plaetze"][0]
    assert s["effekt"] == "zeitlupe"


@pytest.mark.parametrize("stil", ["cinematic", "portraetfilm", "digicam", "sofortbild"])
def test_korn_nur_wo_man_es_sieht(stil):
    """Kaum sichtbares Korn machte den Kino-Look fünfmal so groß."""
    assert not {f[0] for f in ef.STIL[stil][2]["filter"]} & {"korn", "grobkorn"}


def test_ohne_korn_gilt_auch_fuer_grobes(ordner):
    cli.main(["mach", str(ordner), "4 Sekunden", "--stil", "film16mm", "--vorschau", "--ohne-bildmodell"])
    cli.main(["aendere", str(ordner), "ohne Korn", "--vorschau", "--ohne-bildmodell"])
    f = {x[0] for x in plan_von(ordner)["auftrag"]["filter"]}
    assert f and not f & {"korn", "grobkorn"}, f


def test_stummes_ffmpeg_wird_nicht_als_kann_nichts_gemerkt(monkeypatch):
    """Antwortet FFmpeg einmal nicht, darf monk nicht für den Rest des Laufs jedes Video ablehnen."""
    from types import SimpleNamespace

    from monk import ff as f
    echt, stumm = f.lauf, [True]
    monkeypatch.setattr(f, "lauf", lambda *a, **k: SimpleNamespace(stdout="", stderr="", returncode=-9) if stumm else echt(*a, **k))
    f.entpacker.cache_clear()
    with pytest.raises(MonkFehler, match="FFmpeg antwortet nicht"):
        f.entpacker()
    stumm.clear()
    assert "h264" in f.entpacker()
