"""Läuft ohne Bildmodell und ohne Netz, mit künstlich erzeugtem Material."""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from monk import MonkFehler, auftrag, cli, material, musik, plan as pl, regel, rendern, timeline
from monk.projekt import Projekt

FARBEN = {"rot": "0xC02020", "gruen": "0x20A020", "blau": "0x2030C0", "gelb": "0xC0B020"}


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def klick(pfad, bpm=120, dauer=30):
    sr = 22050
    x = np.zeros(int(dauer * sr), np.float32)
    for k, t in enumerate(np.arange(.25, dauer - .1, 60 / bpm)):
        n = np.arange(int(.05 * sr)) / sr
        s = np.exp(-n * 60) * (np.sin(2 * np.pi * (70 if k % 4 == 0 else 900) * n)) * (1 if k % 4 == 0 else .5)
        x[int(t * sr):int(t * sr) + len(s)] += s.astype(np.float32)
    ff_in = pfad.with_suffix(".raw")
    x.tofile(ff_in)
    ff("-f", "f32le", "-ar", sr, "-ac", 1, "-i", ff_in, pfad)
    ff_in.unlink()


@pytest.fixture(autouse=True)
def sauber(monkeypatch, tmp_path):
    monkeypatch.setenv("MONK_OHNE_BILDMODELL", "1")
    monkeypatch.setenv("MONK_REGEL", str(tmp_path / "regel" / "regel.json"))
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "gibtsnicht.env"))
    monkeypatch.setenv("MONK_GEDAECHTNIS", str(tmp_path / "regel" / "gedaechtnis.json"))
    monkeypatch.delenv("MONK_LLM_URL", raising=False)


@pytest.fixture
def ordner(tmp_path):
    o = tmp_path / "Mein Dreh ä'ö"          # Leerzeichen, Umlaute, Apostroph
    (o / "Clips").mkdir(parents=True)
    for i, (n, f) in enumerate(FARBEN.items()):
        fps = [25, 30, "30000/1001", 60][i]
        ff("-f", "lavfi", "-i", f"color={f}:s=320x180:r={fps}:d=14,noise=alls=12:allf=t", "-c:v", "libx264", "-preset", "ultrafast", o / "Clips" / f"{n} {i}.mp4")
    klick(o / "lied.wav")
    return o


def bilder(video, b=16, h=9):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"scale={b}:{h}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.uint8).reshape(-1, h, b, 3)


def plan_von(o):
    return Projekt(o).plan_laden()


def farbe(rgb):
    ref = {n: np.array([int(f[k:k + 2], 16) for k in (2, 4, 6)]) for n, f in FARBEN.items()}
    return min(ref, key=lambda n: np.abs(ref[n] - rgb).sum())


def test_ganzer_ablauf_schneidet_bildgenau(ordner):
    assert cli.main(["mach", str(ordner), "15 Sekunden, am Anfang rot, am Ende blau"]) == 0
    p = plan_von(ordner)
    v = bilder(next((ordner / "autovideomonk" / "fertig").glob("*.mp4")))
    assert len(v) == p["bilder"]
    assert p["plaetze"][0]["quelle"].startswith("Clips/rot") and p["plaetze"][-1]["quelle"].startswith("Clips/blau")
    for s in p["plaetze"]:       # jedes einzelne Bild muss aus der geplanten Quelle stammen
        for n in range(s["von"], min(s["bis"], p["bilder"] - p["fps"])):
            assert farbe(v[n].mean((0, 1))) in s["quelle"], f"Bild {n} in Szene {s['nr']}"


def test_schlaege_treffen_klicks(tmp_path):
    for bpm in (90, 120, 140):
        klick(tmp_path / "k.wav", bpm)
        m = musik.analysiere(tmp_path / "k.wav")
        soll = np.arange(.25, 29, 60 / bpm)
        ab = [np.abs(np.array(m["schlaege"]) - t).min() for t in soll[2:-2]]
        assert max(ab) < .035, (bpm, max(ab))
        assert abs(m["bpm"] - bpm) / bpm < .03
        eins = np.array(m["schlaege"])[m["phase"]::4]
        assert np.median([np.abs(eins - t).min() for t in soll[4:-4:4]]) < .035, bpm


def test_originalton_bleibt_synchron(tmp_path):
    """Weißer Blitz und Piep liegen in der Quelle gleichzeitig. Im Ergebnis müssen sie das auch."""
    o = tmp_path / "ton"
    o.mkdir()
    for n in ("a", "b", "c"):
        ff("-f", "lavfi", "-i", "color=0x303030:s=320x180:r=30:d=20,drawbox=c=white:t=fill:enable='lt(mod(t,1),0.1)'", "-f", "lavfi", "-i",
           "aevalsrc='if(lt(mod(t,1),0.1),0.5*sin(2*PI*1000*t),0)':s=44100:d=20", "-c:v", "libx264", "-g", "250", "-c:a", "aac", o / f"{n}.mp4")
    assert cli.main(["mach", str(o), "12 Sekunden", "--nur-plan"]) == 0
    p = plan_von(o)
    for k, s in enumerate(p["plaetze"]):           # krumme Startzeiten, Blitz liegt mitten in der Szene
        s["ab_s"] = round(k % 17 + .713 + .0137 * (k % 5), 4)
    (o / "p.json").write_text(json.dumps(p))
    assert cli.main(["render", str(o), "--plan", str(o / "p.json")]) in (0, 3)
    f = next((o / "autovideomonk" / "fertig").glob("*.mp4"))
    fps = plan_von(o)["fps"]
    hell = bilder(f).mean((1, 2, 3)) > 140
    x = np.abs(musik.lade(f, 48000))
    laut = np.array([x[int(k * 48000 / fps):int((k + 1) * 48000 / fps)].max() for k in range(len(hell))]) > .05
    # Beginn jedes Blitzes gegen Beginn des nächsten Pieps
    bl, pi = [np.flatnonzero(z[1:] & ~z[:-1]) + 1 for z in (hell, laut)]
    bl = [b for b in bl if b < len(hell) - fps]
    assert len(bl) > 5
    assert max(min(abs(b - q) for q in pi) for b in bl) <= 1


def test_weiche_uebergaenge_behalten_bildzahl(ordner):
    assert cli.main(["mach", str(ordner), "12 Sekunden ruhig mit weichen Übergängen", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert any(s["uebergang"] == "weich" for s in p["plaetze"])
    v = bilder(next((ordner / "autovideomonk" / "fertig").glob("*.mp4")))
    assert len(v) == p["bilder"]
    s = next(s for s in p["plaetze"] if s["uebergang"] == "weich")
    vor = p["plaetze"][s["nr"] - 2]
    if vor["quelle"] != s["quelle"]:       # direkt am Schnitt noch das alte Bild, danach das neue
        assert farbe(v[s["von"]].mean((0, 1))) in vor["quelle"]
        assert farbe(v[s["von"] + 14].mean((0, 1))) in s["quelle"]


@pytest.mark.parametrize("fmt,b,h", [("9:16", 1080, 1920), ("1:1", 1080, 1080)])
def test_formate(ordner, fmt, b, h):
    ff("-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=8", ordner / "hoch.mp4")
    assert cli.main(["mach", str(ordner), "5 Sekunden", "--format", fmt]) == 0
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                        str(next((ordner / "autovideomonk" / "fertig").glob("*.mp4")))], capture_output=True, text=True).stdout
    assert r.strip().strip(",") == f"{b},{h}"


def test_hochkant_und_gedreht_in_querformat(tmp_path):
    ff("-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=9", tmp_path / "hoch.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=9", tmp_path / "x.mp4")
    try:
        ff("-display_rotation", 90, "-i", tmp_path / "x.mp4", "-c", "copy", tmp_path / "gedreht.mp4")
    except subprocess.CalledProcessError:       # FFmpeg vor Version 6
        ff("-i", tmp_path / "x.mp4", "-c", "copy", "-metadata:s:v", "rotate=90", tmp_path / "gedreht.mp4")
    (tmp_path / "x.mp4").unlink()
    assert cli.main(["mach", str(tmp_path), "6 Sekunden mit weichen Übergängen", "--format", "16:9", "--vorschau"]) in (0, 3)
    clips, _ = material.einlesen(Projekt(tmp_path))
    assert all(c.info["hoehe"] > c.info["breite"] for c in clips)


def test_kaputte_und_leere_dateien_stoppen_nichts(ordner, capsys):
    (ordner / "kaputt.mp4").write_bytes(b"kein video" * 50)
    (ordner / "leer.mov").write_bytes(b"")
    assert cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"]) == 0
    assert "kaputt.mp4" in capsys.readouterr().out


def test_wenig_material_und_zu_kurze_musik(tmp_path, capsys):
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=3", tmp_path / "kurz.mp4")
    klick(tmp_path / "m.wav", dauer=12)
    assert cli.main(["mach", str(tmp_path), "60 Sekunden", "--vorschau"]) in (0, 3)
    aus = capsys.readouterr().out
    assert "gekürzt" in aus and "wiederholen" in aus
    assert plan_von(tmp_path)["bilder"] == 300


def test_klare_fehler(tmp_path, capsys):
    assert cli.main(["mach", str(tmp_path / "gibtsnicht"), "x"]) == 2
    assert cli.main(["mach", str(tmp_path), "10 Sekunden"]) == 2
    assert "Keine Videos" in capsys.readouterr().err
    assert cli.main(["render", str(tmp_path)]) == 2


def test_szene_entfernen_kuerzt_das_video(ordner, capsys):
    cli.main(["mach", str(ordner), "12 Sekunden", "--vorschau"])
    a = plan_von(ordner)
    assert cli.main(["aendere", str(ordner), "Szene 2 raus", "--vorschau"]) == 0
    b = plan_von(ordner)
    assert [s["quelle"] for s in b["plaetze"]] == [s["quelle"] for i, s in enumerate(a["plaetze"]) if i != 1] and b["bilder"] < a["bilder"]
    assert "Szene 2 entfernt. Das Video ist jetzt" in capsys.readouterr().out
    assert cli.main(["aendere", str(ordner), "hochkant", "--vorschau"]) == 0
    assert [(s["von"], s["bis"]) for s in plan_von(ordner)["plaetze"]] == [(s["von"], s["bis"]) for s in b["plaetze"]]


def test_aendern(ordner, capsys):
    cli.main(["mach", str(ordner), "12 Sekunden", "--vorschau"])
    a = plan_von(ordner)
    assert cli.main(["aendere", str(ordner), "Szene 2 austauschen, statt Szene 1 gelb", "--vorschau"]) == 0
    b = plan_von(ordner)
    assert b["version"] == 2 and len(b["plaetze"]) == len(a["plaetze"])
    assert "gelb" in b["plaetze"][0]["quelle"]
    gleich = lambda k: (a["plaetze"][k]["quelle"], a["plaetze"][k]["ab_s"]) == (b["plaetze"][k]["quelle"], b["plaetze"][k]["ab_s"])
    assert not gleich(1) and all(gleich(k) for k in range(2, len(a["plaetze"])))
    assert cli.main(["aendere", str(ordner), "alles ruhiger", "--vorschau"]) == 0
    assert len(plan_von(ordner)["plaetze"]) < len(a["plaetze"])
    assert cli.main(["aendere", str(ordner), "Szene 99 raus"]) == 2
    assert cli.main(["aendere", str(ordner), "mach es knuspriger"]) == 2
    assert "nicht verstanden" in capsys.readouterr().out


def test_geaenderter_plan_wird_geprueft(ordner):
    cli.main(["mach", str(ordner), "8 Sekunden", "--nur-plan"])
    p, pr = plan_von(ordner), Projekt(ordner)
    p["plaetze"][1]["von"] += 3
    f = ordner / "von_hand.json"
    f.write_text(json.dumps(p))
    assert cli.main(["render", str(ordner), "--plan", str(f)]) == 2


def test_timeline_austausch(ordner):
    cli.main(["mach", str(ordner), "12 Sekunden", "--vorschau"])
    p = plan_von(ordner)
    soll = [(s["von"], s["bis"] - s["von"]) for s in p["plaetze"]]
    for f in (ordner / "autovideomonk" / "export").iterdir():
        assert timeline.laengen(f, p["fps"]) == soll, f.suffix


def test_regel_braucht_eindeutige_belege_und_ein_ja():
    r = regel.lade()
    for f in (1.5, 1.6, 1.4, 1.5):
        regel.beleg(r, "x", "laut", f)
    assert not regel.vorschlaege(r)                       # zu wenige
    regel.beleg(r, "x", "laut", 1.55)
    assert regel.vorschlaege(r)[0]["stufe"] == "laut" and r["tempo"]["laut"] == 1.0
    regel.annehmen(r)
    assert r["tempo"]["laut"] == 1.5 and not regel.vorschlaege(r)
    zufall, treffer = np.random.default_rng(1), 0
    for _ in range(300):                                  # Cutter ohne Geschmack darf fast nie eine Regel auslösen
        q = json.loads(json.dumps(regel.LEER))
        for x in np.exp(zufall.normal(0, .35, 20)):
            regel.beleg(q, "x", "ruhig", x)
        treffer += bool(regel.vorschlaege(q))
    assert treffer <= 6, treffer


@pytest.mark.parametrize("text,soll", [
    ("Mach mir ein 60 Sekunden Video, am Anfang die Werkstatt, dann Hände bei der Arbeit, am Ende die fertige Maschine",
     dict(dauer_s=60, szenen=[("anfang", "Werkstatt"), ("mitte", "Hände bei der Arbeit"), ("ende", "fertige Maschine")])),
    ("1:30 hochkant für TikTok, schnelle Schnitte, ohne Gesichter", dict(dauer_s=90, format="9:16", tempo=1.4, meiden=["Gesichter"], szenen=[])),
    ("Anderthalb Minuten ruhig mit weichen Übergängen und Titel \"Sommer 2026\"", dict(dauer_s=90, tempo=.65, uebergang="weich", titel="Sommer 2026", szenen=[])),
    ("Zeig viel Meer und Strand, zum Schluss Sonnenuntergang", dict(dauer_s=None, szenen=[("ueberall", "Meer und Strand"), ("ende", "Sonnenuntergang")])),
    ("2 Minuten in 16:9 mit Originalton", dict(dauer_s=120, format="16:9", originalton=True, szenen=[])),
    ("60 sek video zeig wie ich eine tattoo maschine baue, erst die einzelteile dann das löten und am schluss läuft die maschine",
     dict(dauer_s=60, szenen=[("ueberall", "tattoo maschine baue"), ("anfang", "einzelteile"), ("mitte", "löten"), ("ende", "läuft die maschine")])),
    ("Fang mit dem Sonnenaufgang an und hör mit dem Lagerfeuer auf, ohne verwackelte Aufnahmen",
     dict(szenen=[("anfang", "Sonnenaufgang"), ("ende", "Lagerfeuer")], meiden=[])),
    ("Ein ruhiger Einstieg mit der leeren Werkstatt, dann wird es schneller", dict(tempo_anfang=.6, tempo=1.0, szenen=[("anfang", "leeren Werkstatt")])),
    ("Musik: Song2, Dauer 1 Minute, nicht so hektisch", dict(musik="Song2", dauer_s=60, tempo=.8, meiden=[], szenen=[])),
    ("ein halbe Minute Video ohne Originalton", dict(dauer_s=30, originalton=False, meiden=[], szenen=[])),
])
def test_auftrag_verstehen(text, soll):
    a = auftrag.regeln(text)
    a["szenen"] = [(s["wo"], s["suche"]) for s in a["szenen"]]
    assert {k: a[k] for k in soll} == soll


def _llm(antwort, status=200):
    class H(BaseHTTPRequestHandler):
        anfragen = []

        def do_POST(self):
            H.anfragen.append((self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": {"content": antwort}}]}).encode())

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, H


def test_sprachmodell(monkeypatch):
    s, H = _llm('<think>hm {x}</think>```json\n{"dauer_s": 45, "format": "3:2", "szenen": [{"wo": "vorne", "suche": "Funken"}, 7], "tempo": 99, "originalton": "ja"}\n```')
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.server_port}/v1")
    monkeypatch.setenv("MONK_LLM_KEY", "test")
    a, wer = auftrag.verstehe("x", {"a.mp4": ["Werkstatt"]}, ["lied.mp3"])
    assert wer == "Sprachmodell" and a["dauer_s"] == 45 and a["format"] is None and a["tempo"] == 2.5 and a["originalton"] is False
    assert a["szenen"] == [{"wo": "ueberall", "suche": "Funken"}]
    assert H.anfragen[0][0] == "/v1/chat/completions" and H.anfragen[0][1] == "Bearer test"


@pytest.mark.parametrize("antwort,status", [("Klar, gerne!", 200), ('{"dauer_s": ', 200), ("[]", 200), ("{}", 500)])
def test_sprachmodell_faellt_aus(monkeypatch, antwort, status):
    s, _ = _llm(antwort, status)
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.server_port}/v1/chat/completions")
    a, wer = auftrag.verstehe("20 Sekunden", melde=lambda *_: None)
    assert wer == "eingebaute Regeln" and a["dauer_s"] == 20


def test_raster_ohne_aufsummierte_fehler():
    m = dict(dauer=600.0, bpm=127.3, takt_sicher=True, schlaege=(np.arange(0, 600, 60 / 127.3)).tolist(), phase=0,
             takt_ab=np.arange(0, 600, 240 / 127.3).tolist(), energie=[.9] * 400)
    s = pl.raster(m, 0, 590, 25)
    assert s[0][0] == 0 and s[-1][1] == 590 * 25 and all(a[1] == b[0] for a, b in zip(s, s[1:]))
    ab = [np.abs(np.array(m["schlaege"]) - a / 25).min() for a, *_ in s]
    assert max(ab) <= .0201


def test_kein_zweites_mal_sichten(ordner, monkeypatch):
    p = Projekt(ordner)
    material.einlesen(p)
    monkeypatch.setattr(material, "_sichte", lambda *a: pytest.fail("Cache nicht genutzt"))
    material.einlesen(p)


def test_ausschnitt_folgt_dem_geschehen(tmp_path):
    for n, x in (("links", "20+10*sin(6*t)"), ("rechts", "260+10*sin(6*t)")):
        ff("-f", "lavfi", "-i", "color=0x404040:s=320x180:r=25:d=4", "-f", "lavfi", "-i", "color=white:s=30x60:r=25:d=4",
           "-filter_complex", f"[0][1]overlay=x='{x}':y=60:shortest=1", tmp_path / f"{n}.mp4")
    ff("-f", "lavfi", "-i", "color=0x404040:s=320x180:r=25:d=4", tmp_path / "still.mp4")
    clips, _ = material.einlesen(Projekt(tmp_path))
    lage = {c.name: material.ausschnitt(c, 0, 3, 9 / 16) for c in clips}
    assert lage["links.mp4"] < .2 and lage["rechts.mp4"] > .8 and lage["still.mp4"] == .5
    assert all(material.ausschnitt(c, 0, 3, 16 / 9) == .5 for c in clips)


def test_mindestens_ein_schnitt_bei_kurzem_video(ordner):
    assert cli.main(["mach", str(ordner), "3 Sekunden", "--vorschau"]) == 0
    assert plan_von(ordner)["bilder"] in (75, 90)


def test_zweiter_blick_ersetzt_nur_beanstandete_szenen(ordner, monkeypatch, capsys):
    assert cli.main(["mach", str(ordner), "12 Sekunden", "--vorschau"]) == 0
    a = plan_von(ordner)
    s, H = _llm('{"gesamt": "Ordentlich.", "schlecht": [{"nr": 2, "warum": "leer", "stattdessen": "gelb"}, {"nr": 999}, {"nr": "3"}, "x"]}')
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.server_port}/v1")
    assert cli.main(["blick", str(ordner), "--vorschau"]) == 0
    b = plan_von(ordner)
    kern = lambda p: [(x["quelle"], x["ab_s"]) for x in p["plaetze"]]
    anders = [i + 1 for i, (x, y) in enumerate(zip(kern(a), kern(b))) if x != y]
    assert anders == [2] and "gelb" in b["plaetze"][1]["quelle"] and b["version"] == 2
    inhalt = H.anfragen[0][2]["messages"][1]["content"]
    assert inhalt[1]["image_url"]["url"].startswith("data:image/jpeg;base64,/9j/")


def test_zweiter_blick_ausgefallen_laesst_video_stehen(ordner, monkeypatch, capsys):
    s, _ = _llm("Tolles Video!")
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.server_port}/v1")
    assert cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau", "--zweiter-blick"]) == 0
    assert "bleibt unverändert" in capsys.readouterr().out and plan_von(ordner)["version"] == 1


def test_ohne_wunsch_verlaesst_kein_bild_den_rechner(ordner, monkeypatch):
    s, H = _llm('{"dauer_s": 6}')
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.server_port}/v1")
    assert cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"]) == 0
    assert len(H.anfragen) == 1 and "image" not in json.dumps(H.anfragen[0][2])


def test_einstellungsdatei(tmp_path, monkeypatch):
    f = tmp_path / "e.env"
    f.write_text("# Kommentar\nMONK_LLM_URL = \"http://localhost:3001/v1\"\nMONK_LLM_KEY=\nPATH=/boese\n")
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(f))
    import os
    pfad = os.environ["PATH"]
    auftrag.lade_einstellungen()
    assert os.environ.pop("MONK_LLM_URL") == "http://localhost:3001/v1" and "MONK_LLM_KEY" not in os.environ and os.environ["PATH"] == pfad


def test_tempo_wirkt_bei_jeder_musik():
    for bpm in (80, 100, 120, 128, 140, 174):
        for e in (.1, .5, .9):
            m = dict(dauer=60.0, bpm=bpm, takt_sicher=True, schlaege=np.arange(0, 60, 60 / bpm).tolist(), phase=0,
                     takt_ab=np.arange(0, 60, 240 / bpm).tolist(), energie=[e] * 60)
            n = [len(pl.raster(m, 0, 60, 25, t)) for t in (.7, 1.0, 1.3, 1.6)]
            assert n[0] < n[1] < n[3] and n[1] <= n[2] <= n[3], (bpm, e, n)


def test_zweiter_lauf_im_selben_ordner_wird_abgewiesen(ordner, capsys):
    from monk.projekt import sperre
    with sperre(ordner):
        assert cli.main(["aendere", str(ordner), "kürzer"]) == 2
    assert "gerade schon" in capsys.readouterr().err


@pytest.mark.parametrize("inhalt", ["{kaputt", "[]", "{}", '{"fps": 25, "bilder": 50, "plaetze": [{"von": "a"}]}', '{"fps": 0, "bilder": 50, "plaetze": [{}]}'])
def test_kaputter_plan_gibt_klare_meldung(ordner, inhalt, capsys):
    (ordner / "p.json").write_text(inhalt)
    assert cli.main(["render", str(ordner), "--plan", str(ordner / "p.json")]) == 2
    assert "Fehler:" in capsys.readouterr().err


def test_kaputtes_gedaechtnis_wird_gemeldet_nicht_ueberschrieben(ordner, tmp_path, capsys):
    f = tmp_path / "regel" / "gedaechtnis.json"
    f.parent.mkdir(exist_ok=True)
    f.write_text("{halb")
    assert cli.main(["merke", "etwas"]) == 2
    assert f.read_text() == "{halb" and "beschädigt" in capsys.readouterr().err


def test_abgebrochener_lauf_hinterlaesst_nichts(ordner):
    cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau"])
    rest = ordner / "autovideomonk" / "fertig" / "tmp_rest.mp4"
    rest.write_bytes(b"x")
    cli.main(["zeig", str(ordner)])
    assert not rest.exists()


def test_begrenzer_verzoegert_den_ton_in_keiner_ffmpeg_version(tmp_path, monkeypatch):
    klick(tmp_path / "k.wav", 120, 6)
    a = musik.lade(tmp_path / "k.wav", 48000)
    for neu in {rendern.option_da("alimiter", "latency"), False}:
        monkeypatch.setattr(rendern, "option_da", lambda *_: neu)
        ff("-i", tmp_path / "k.wav", "-af", f"aresample=192000,volume=6dB,{rendern._begrenzer(len(a) / 48000)},aresample=48000", tmp_path / "b.wav")
        b = musik.lade(tmp_path / "b.wav", 48000)
        assert abs(len(a) - len(b)) <= 2
        k = np.correlate(b[11000:37000], a[11500:36500], "valid")
        assert abs(int(k.argmax()) - 500) <= 5
