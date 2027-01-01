"""Filter, Übergänge, Effekte, Stile, Ausgabeziele und Handwerkszeug. Alles wird wirklich gerendert."""
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest
from hilfen import bilder, ff, klick, plan_von

from monk import MonkFehler, auftrag, cli, effekte as ef, handwerk, katalog
from monk.ff import xfades


def test_katalog_ist_vollstaendig_und_ehrlich():
    k = {e["name"]: e for e in katalog.alle()}
    soll = (Path(__file__).parent / "begriffe.txt").read_text(encoding="utf-8").split("\n")[:-1]
    assert not [b for b in soll if b not in k]
    for e in k.values():      # jeder versprochene Name muss existieren
        for schalter, tab in (("regie", ef.REGIE), ("filter", ef.FILTER), ("uebergang", ef.UEBERGANG), ("stil", ef.STIL)):
            for n in re.findall(rf"--{schalter} (\w+)", e["text"]):
                assert n in tab, (e["name"], n)
        for n in re.findall(r"--effekt NR (\w+)", e["text"]):
            assert n in ef.SZENENEFFEKT, (e["name"], n)


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    f = tmp_path_factory.mktemp("probe") / "p.mp4"
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=2", "-pix_fmt", "yuv420p", f)
    return f


@pytest.mark.parametrize("name", ef.FILTER)
def test_jeder_filter_wirkt_und_behaelt_bildzahl(probe, tmp_path, name):
    if name == "entflackern":       # braucht flackerndes Material
        probe = tmp_path / "f.mkv"
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=2,eq=brightness='0.15*mod(n,2)':eval=frame", "-c:v", "ffv1", probe)
    werte = []
    for v in (.2, 1.0):
        z = tmp_path / f"{v}.mkv"
        ff("-i", probe, "-filter_complex", f"[0:v]{ef.filterkette([(name, v)])},format=yuv420p[a]", "-map", "[a]", "-c:v", "ffv1", z)
        a, b = bilder(probe, 160, 90), bilder(z, 160, 90)
        assert len(a) == len(b)
        if name in ("sw_hart", "skizze"):       # schon bei kleinster Stärke ein ganz anderes Bild: Die Stärke zeigt sich gegenüber Stärke 0
            if v == .2:
                ff("-i", probe, "-filter_complex", f"[0:v]{ef.filterkette([(name, 0)])},format=yuv420p[a]", "-map", "[a]", "-c:v", "ffv1", tmp_path / "0.mkv")
            a = bilder(tmp_path / "0.mkv", 160, 90)
        werte.append(np.abs(a.astype(int) - b.astype(int)).mean())
    assert werte[1] > .4, werte
    if name not in ("schwarzweiss", "duoton", "entflackern", "negativ", "spiegel"):
        assert werte[1] > werte[0], werte


def test_zwei_filter_mit_marken_gleichzeitig(probe, tmp_path):
    ff("-i", probe, "-filter_complex", f"[0:v]{ef.filterkette([('gluehen', .5), ('gluehen', .5), ('korn', .5)])}[a]", "-map", "[a]", tmp_path / "x.mp4")


@pytest.mark.parametrize("name", ef.UEBERGANG)
def test_jeder_uebergang_von_alt_nach_neu(tmp_path, name):
    b, h, fps, k = 320, 180, 25, 12
    for x in (xfades(), frozenset({"fade", "fadeblack", "fadewhite", "slideleft", "circleopen", "wipeleft", "custom"} | (xfades() - {"zoomin", "coverleft"}))):
        z = tmp_path / "u.mkv"
        ff("-f", "lavfi", "-i", f"color=0xC02020:s={b}x{h}:r={fps}:d=1,trim=end_frame={k},settb=1/{fps},format=yuv420p", "-f", "lavfi", "-i",
           f"color=0x2030C0:s={b}x{h}:r={fps}:d=1,trim=end_frame={k},settb=1/{fps},format=yuv420p", "-filter_complex",
           "[0:v]null[alt];[1:v]null[neu];" + ef.blende(name, k, fps, b, h, x), "-map", "[blende]", "-frames:v", k, "-c:v", "ffv1", z)
        v = bilder(z).astype(int)
        assert len(v) == k
        assert v[0][..., 0].mean() > v[0][..., 2].mean(), "beginnt nicht mit dem alten Bild"
        assert v[-1][..., 2].mean() > v[-1][..., 0].mean(), "endet nicht mit dem neuen Bild"


def test_alle_effekte_und_uebergaenge_im_echten_schnitt(ordner):
    assert cli.main(["mach", str(ordner), "26 Sekunden", "--tempo", "0.8", "--nur-plan"]) == 0
    p = plan_von(ordner)
    art, eff = list(ef.UEBERGANG), list(ef.SZENENEFFEKT)
    for i, s in enumerate(p["plaetze"]):
        s["effekt"] = (eff + [None])[i % (len(eff) + 1)]
        s["uebergang"] = art[(i * 5) % len(art)] if i else "schnitt"
    (ordner / "p.json").write_text(json.dumps(p))
    assert cli.main(["render", str(ordner), "--plan", str(ordner / "p.json"), "--vorschau"]) in (0, 3)
    v = bilder(next((ordner / "autovideomonk" / "fertig").glob("*.mp4")))
    assert len(v) == p["bilder"]


def _zeitquelle(o):
    """Helligkeit wächst mit der Zeit: daran lässt sich ablesen, welche Quellzeit im Ergebnis steht."""
    ff("-f", "lavfi", "-i", "nullsrc=s=320x180:r=50:d=20,geq=lum='16+T*10':cb=128:cr=128", "-c:v", "libx264", "-crf", 8, "-pix_fmt", "yuv420p", o / "zeit.mp4")


@pytest.mark.parametrize("effekt,mitte,ende", [(None, 1.0, 1.96), ("zeitlupe", .5, .98), ("zeitraffer", 4.0, 7.84), ("rueckwaerts", 1.0, .04), ("standbild", 0, 0), ("haltebild", 1.0, 1.2), ("rampe", 1.8, 2.28)])
def test_effekt_zeigt_die_richtige_quellzeit(tmp_path, effekt, mitte, ende):
    _zeitquelle(tmp_path)
    assert cli.main(["mach", str(tmp_path), "4 Sekunden", "--nur-plan"]) == 0
    p = plan_von(tmp_path)
    basis = dict(p["plaetze"][0], uebergang="schnitt", originalton=False)
    n = 2 * p["fps"]
    p["plaetze"] = [dict(basis, nr=1, von=0, bis=n, ab_s=2.0, effekt=effekt), dict(basis, nr=2, von=n, bis=2 * n, ab_s=2.0, effekt=None)]
    p["bilder"] = 2 * n
    (tmp_path / "p.json").write_text(json.dumps(p))
    assert cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json")]) in (0, 3)
    v = bilder(next((tmp_path / "autovideomonk" / "fertig").glob("*.mp4"))).mean((1, 2, 3))
    skala = (v[n + 30] - v[n]) / (30 / p["fps"])        # Helligkeit je Sekunde aus der normalen zweiten Szene
    quellzeit = lambda i: (v[i] - v[n]) / skala
    tol = .15 + .06 * max(mitte, ende)        # Helligkeitsstufen begrenzen die Ablesegenauigkeit
    assert abs(quellzeit(n // 2) - mitte) < tol, quellzeit(n // 2)
    assert abs(quellzeit(n - 1) - ende) < tol, quellzeit(n - 1)


@pytest.mark.parametrize("stil", ef.STIL)
def test_jeder_stil(ordner, stil):
    assert cli.main(["mach", str(ordner), "5 Sekunden", "--stil", stil, "--vorschau"]) in (0, 3)
    assert plan_von(ordner)["auftrag"]["stil"] == stil


@pytest.mark.parametrize("ziel,codec", [("youtube", "h264"), ("social", "h264"), ("klein", "h264"), ("h265", "hevc"), ("av1", "av1"), ("prores", "prores"), ("archiv", "ffv1")])
def test_ausgabeziele(ordner, ziel, codec):
    from monk.ff import kodierer
    from monk.rendern import ZIELE
    if not kodierer(ZIELE[ziel][3]):
        assert cli.main(["mach", str(ordner), "3 Sekunden", "--nur-plan"]) == 0
        assert cli.main(["render", str(ordner), "--ziel", ziel]) == 2       # klare Meldung statt Absturz
        pytest.skip(f"FFmpeg ohne {ZIELE[ziel][3]}")
    cli.main(["mach", str(ordner), "3 Sekunden", "--nur-plan"])
    p = plan_von(ordner)
    p["groesse"] = [320, 180]
    (ordner / "p.json").write_text(json.dumps(p))
    assert cli.main(["render", str(ordner), "--plan", str(ordner / "p.json"), "--ziel", ziel]) == 0
    f = next((ordner / "autovideomonk" / "fertig").glob(f"*_{ziel}.*"))
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout
    assert codec in r


def test_lut_und_balken(ordner):
    (ordner / "look.cube").write_text("LUT_3D_SIZE 2\n" + "\n".join(f"{1 - r} {1 - g} {1 - b}" for b in (0, 1) for g in (0, 1) for r in (0, 1)) + "\n")
    assert cli.main(["mach", str(ordner), "4 Sekunden, am Anfang rot", "--vorschau", "--lut", "look.cube", "--stil", "cinematic", "--filter", "aus"]) in (0, 3)
    v = bilder(next((ordner / "autovideomonk" / "fertig").glob("*.mp4")), 32, 18)[20].astype(int)
    assert v[0].mean() < 12 and v[-1].mean() < 12                  # Balken schwarz
    assert v[9, :, 0].mean() < v[9, :, 1].mean()                   # Rot ist umgekehrt
    assert cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--lut", "fehlt.cube"]) == 2


def test_aendern_von_look_und_effekt_laesst_schnitt_stehen(ordner):
    cli.main(["mach", str(ordner), "12 Sekunden", "--vorschau"])
    kern = lambda p: [(s["quelle"], s["ab_s"], s["von"], s["bis"]) for s in p["plaetze"]]
    a = plan_von(ordner)
    assert cli.main(["aendere", str(ordner), "mach es im VHS-Look, Szene 2 in Zeitlupe", "--vorschau"]) in (0, 3)
    b = plan_von(ordner)
    assert kern(a) == kern(b) and b["auftrag"]["stil"] == "vhs" and b["plaetze"][1]["effekt"] == "zeitlupe"
    assert cli.main(["aendere", str(ordner), "--effekt", "2", "aus", "--filter", "aus", "--filter", "sepia:0.8", "--uebergang", "3", "Light Leak", "--vorschau"]) in (0, 3)
    c = plan_von(ordner)
    assert kern(a) == kern(c) and c["auftrag"]["filter"] == [["sepia", .8]] and c["plaetze"][2]["uebergang"] == "lichteinfall" and not c["plaetze"][1]["effekt"]
    assert cli.main(["aendere", str(ordner), "--filter", "quatsch"]) == 2
    assert cli.main(["aendere", str(ordner), "--effekt", "99", "blitz"]) == 2
    assert plan_von(ordner)["version"] == c["version"]


@pytest.mark.parametrize("text,soll", [
    ("60 Sekunden im VHS-Look, am Anfang die Werkstatt, am Ende die Maschine in Zeitlupe",
     dict(stil="vhs", szenen=[{"wo": "anfang", "suche": "Werkstatt"}, {"wo": "ende", "suche": "Maschine", "effekt": "zeitlupe"}])),
    ("Film Noir, 30 Sekunden, viele Funken", dict(stil="noir", dauer_s=30, szenen=[{"wo": "ueberall", "suche": "Funken"}])),
    ("Hochzeit am Strand, 20 Sekunden", dict(stil=None, szenen=[{"wo": "ueberall", "suche": "Hochzeit am Strand"}])),
    ("im Stil Hochzeit, 20 Sekunden", dict(stil="hochzeit", szenen=[])),
    ("schwarzweiß mit Filmkorn und Glitch-Übergängen", dict(stil=None, uebergang="stoerung", szenen=[])),
    ("Produkt auf dem Tisch, danach Sport im Park", dict(stil=None)),
    ("Interview mit klarer Sprache und L-Cut", dict(stimme_klar=True, originalton=True, tonschnitt="L")),
])
def test_gestaltung_aus_text(text, soll):
    a = auftrag.regeln(text)
    assert {k: a[k] for k in soll} == soll


def test_tonueberlappung(tmp_path):
    """L-Cut: der Ton der ersten Szene klingt nach dem Bildschnitt weiter. Ohne L-Cut nicht."""
    from monk.musik import lade
    for n, hz in (("a", 440), ("b", 3000)):
        ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=12", "-f", "lavfi", "-i", f"sine={hz}:d=12", "-c:v", "libx264", "-preset", "ultrafast", tmp_path / f"{n}.mp4")
    anteil = {}
    for art in (None, "L", "J"):
        cli.main(["mach", str(tmp_path), "6 Sekunden", "--nur-plan"])
        p = plan_von(tmp_path)
        s = dict(p["plaetze"][0], uebergang="schnitt", originalton=True, effekt=None, ab_s=3.0)
        n = 3 * p["fps"]
        p.update(bilder=2 * n, plaetze=[dict(s, nr=1, von=0, bis=n, quelle="a.mp4"), dict(s, nr=2, von=n, bis=2 * n, quelle="b.mp4")])
        p["auftrag"]["tonschnitt"] = art
        (tmp_path / "p.json").write_text(json.dumps(p))
        cli.main(["render", str(tmp_path), "--plan", str(tmp_path / "p.json"), "--vorschau"])
        x = lade(max((tmp_path / "autovideomonk" / "fertig").glob("*.mp4"), key=lambda f: f.stat().st_mtime), 48000)

        def kraft(t, hz):
            w = x[int(t * 48000):int((t + .15) * 48000)]
            return abs(np.fft.rfft(w * np.hanning(len(w))))[round(hz * .15)]
        anteil[art] = (kraft(3.1, 440) / kraft(2.0, 440), kraft(2.75, 3000) / kraft(4.0, 3000))
    assert anteil[None][0] < .02 and anteil[None][1] < .02
    assert anteil["L"][0] > .3 and anteil["J"][1] > .3


def test_farbangleich_macht_szenen_aehnlicher(tmp_path):
    for n, f in (("dunkel", "0x303848"), ("mittel", "0x707070"), ("hell", "0xA89880")):
        ff("-f", "lavfi", "-i", f"color={f}:s=320x180:r=25:d=9,noise=alls=10:allf=t", tmp_path / f"{n}.mp4")
    streuung = []
    for x in ([], ["--angleichen"]):
        cli.main(["mach", str(tmp_path), "6 Sekunden", "--vorschau", *x])
        p = plan_von(tmp_path)
        assert len({s["quelle"] for s in p["plaetze"]}) > 1
        v = bilder(max((tmp_path / "autovideomonk" / "fertig").glob("*.mp4"), key=lambda f: f.stat().st_mtime))
        streuung.append(np.std([v[(s["von"] + s["bis"]) // 2].mean() for s in p["plaetze"][:-1]]))
    assert streuung[1] < .75 * streuung[0], streuung


def test_messbild_und_shotlist(ordner):
    cli.main(["mach", str(ordner), "5 Sekunden", "--vorschau"])
    assert cli.main(["messbild", str(ordner), "--szene", "1"]) == 0
    assert next((ordner / "autovideomonk" / "boegen").glob("messbild*.png")).stat().st_size > 20000
    assert cli.main(["messbild", str(ordner), "--zeit", "99"]) == 2
    assert cli.main(["shotlist", str(ordner), "am Anfang rot, am Ende ein Elefant"]) == 0
    z = (ordner / "autovideomonk" / "shotlist.csv").read_text(encoding="utf-8-sig").splitlines()
    assert "vorhanden" in z[1] and "fehlt" in z[2]


def test_sichern_prueft_und_ueberschreibt_nie(ordner, tmp_path, monkeypatch):
    ziel = tmp_path / "platte"
    assert cli.main(["sichern", str(ordner), str(ziel)]) == 0
    assert subprocess.run(["sha256sum", "-c", "--quiet", "pruefsummen.sha256"], cwd=ziel).returncode == 0
    assert cli.main(["sichern", str(ordner), str(ziel)]) == 0          # zweiter Lauf ist harmlos
    (ziel / "lied.wav").write_bytes(b"andere Datei")
    assert cli.main(["sichern", str(ordner), str(ziel)]) == 2
    assert (ziel / "lied.wav").read_bytes() == b"andere Datei"
    assert cli.main(["sichern", str(ordner), str(ordner / "drin")]) == 2
    def kaputt(a, b):
        Path(b).write_bytes(b"x")
    monkeypatch.setattr(handwerk.shutil, "copy2", kaputt)
    with pytest.raises(MonkFehler, match="fehlerhaft"):
        handwerk.sichere(ordner, tmp_path / "neu")
    assert not list((tmp_path / "neu").rglob("*.mp4"))


def test_archiv_laesst_sich_anderswo_rendern(ordner, tmp_path):
    cli.main(["mach", str(ordner), "5 Sekunden", "--vorschau"])
    assert cli.main(["archiv", str(ordner), str(tmp_path / "archiv")]) == 0
    assert not (tmp_path / "archiv" / "autovideomonk" / "cache").exists()
    assert cli.main(["render", str(tmp_path / "archiv"), "--vorschau"]) == 0


def test_stille_vor_dem_hoehepunkt(tmp_path):
    from monk.musik import lade
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=40", tmp_path / "a.mp4")
    klick(tmp_path / "k.wav", 120, 40)
    ff("-i", tmp_path / "k.wav", "-f", "lavfi", "-i", "sine=220:d=40", "-filter_complex", "[1]volume='if(lt(t,16.25),0.02,0.6)':eval=frame[s];[0][s]amix=normalize=0", tmp_path / "song.wav")
    (tmp_path / "k.wav").unlink()
    assert cli.main(["mach", str(tmp_path), "30 Sekunden mit Stille vor dem Höhepunkt", "--musik-ab", "0", "--vorschau"]) in (0, 3)
    p = plan_von(tmp_path)
    a, b = (x / p["fps"] for x in p["stille"])
    assert abs(b - 16.25) < 2.1
    x = lade(next((tmp_path / "autovideomonk" / "fertig").glob("*.mp4")), 48000)
    laut = lambda u, v: np.abs(x[int(u * 48000):int(v * 48000)]).max()
    assert laut(a + .06, b - .06) < .02 < laut(b, b + 1)


def test_hook_nimmt_bewegtes_bild_zuerst(tmp_path):
    ff("-f", "lavfi", "-i", "color=0x505860:s=180x320:r=25:d=15,noise=alls=6:allf=t", tmp_path / "still.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=180x320:r=25:d=15", tmp_path / "bewegt.mp4")
    klick(tmp_path / "m.wav")
    assert cli.main(["mach", str(tmp_path), "10 Sekunden", "--nur-plan"]) == 0
    assert plan_von(tmp_path)["plaetze"][0]["quelle"] == "bewegt.mp4"


@pytest.mark.parametrize("name", ef.REGIE)
def test_jede_handschrift_ergibt_einen_gueltigen_plan(ordner, name):
    assert cli.main(["mach", str(ordner), "20 Sekunden", "--regie", name, "--nur-plan"]) == 0
    p = plan_von(ordner)
    from monk.material import einlesen
    from monk.plan import pruefe
    from monk.projekt import Projekt
    assert p["auftrag"]["regie"] == name and not pruefe(p, einlesen(Projekt(ordner))[0])


def test_handschrift_aus_text_und_wunsch_geht_vor():
    a = auftrag.regeln("40 Sekunden wie Tarkowski, am Ende die Werkstatt")
    assert a["regie"] == "tarkowski" and a["tempo"] == .3 and a["szenen"] == [{"wo": "ende", "suche": "Werkstatt"}]
    assert auftrag.regeln("schnelle Schnitte, im Stil von Wong Kar-wai, Straße")["tempo"] == 1.4
    assert auftrag.regeln("Lynch steht im Garten")["regie"] is None


def test_split_und_bild_im_bild_sind_auf_wunsch():
    from monk import katalog
    for name in ("Split-Screen, Desktop Montage", "Picture in Picture"):
        e = katalog.suche(name)[0]
        assert e["art"] == "auf Wunsch", e
        assert "Beispiel" in e["text"]
