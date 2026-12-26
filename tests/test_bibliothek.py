"""Material kennen: Aufnahmezeit, Ort, Farben, gleiche Aufnahmen, Suche, Einschränkungen, Formate, Fotos, Grafikchip."""
import datetime as dt
import json
import os
import stat
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from hilfen import bilder, ff, klick, plan_von

from monk import auftrag, bibliothek as bib, cli, ff as mff, material, musik, plan as pl, rendern
from monk.ff import sonde
from monk.projekt import Projekt

HEUTE = dt.date(2026, 12, 24)       # ein Donnerstag


def clip(pfad, farbe="red", tags=(), s=3, groesse="320x180", mehr=(), fps=25):
    ff("-f", "lavfi", "-i", f"color={farbe}:s={groesse}:r={fps}:d={s},noise=alls=10:allf=t", *mehr, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
       "-movflags", "use_metadata_tags", *(x for t in tags for x in ("-metadata", t)), pfad)
    return pfad


def einlesen(o, **kw):
    return material.einlesen(Projekt(o), None, lambda *a: None, **kw)


@pytest.fixture
def reise(tmp_path):
    """Dateinamen und Aufnahmezeit laufen absichtlich gegeneinander"""
    o = tmp_path / "Reise"
    o.mkdir()
    clip(o / "a_letzter.mov", "0xC02020", ["com.apple.quicktime.creationdate=2026-12-19T21:10:00+0100", "com.apple.quicktime.location.ISO6709=+48.7758+009.1829+312.0/",
                                            "com.apple.quicktime.make=Apple", "com.apple.quicktime.model=iPhone 16 Pro"], s=6)
    clip(o / "b_erster.mp4", "0x2030C0", ["creation_time=2025-08-03T08:00:00Z", "location=+48.7990+009.7980/"], s=6)
    clip(o / "c_mitte.mp4", "0x20A020", ["creation_time=2026-12-12T12:00:00Z"], s=6, groesse="180x320")
    klick(o / "lied.wav", dauer=20)
    return o


# --- Zeit, Ort, Kamera ---------------------------------------------------------------
def test_zeit_ort_und_kamera_aus_den_metadaten(reise):
    a, b, c = (x.merkmale for x in einlesen(reise)[0])
    assert a["zeit"] == dt.datetime(2026, 12, 19, 21, 10) and a["zeit_sicher"] and a["tageszeit"] == "abends"
    assert bib.ort(a["wo"]) == ("Stuttgart", "DE") and a["kamera"] == "Apple iPhone 16 Pro"
    assert bib.ort(b["wo"]) == ("Schwäbisch Gmünd", "DE") and b["unix"] == dt.datetime(2025, 8, 3, 8, tzinfo=dt.timezone.utc).timestamp()
    assert c["wo"] is None and c["ausrichtung"] == "hochkant"


@pytest.mark.parametrize("name,tags,zeit,quelle,sicher", [
    ("VID_20261224_153000.mp4", {}, "2026-12-24 15:30:00", "Dateiname", True),
    ("VID_20261220_153000.mp4", {"creation_time": "2026-12-20T14:30:12.000000Z"}, "2026-12-20 15:30:00", "Metadaten", True),
    ("IMG-20261220-WA0003.mp4", {}, "2026-12-20 12:00:00", "Dateiname", False),
    ("IMG_1.mov", {"creation_time": "1904-01-01T00:00:00Z"}, "2026-12-01 10:00:00", "Dateidatum", False),
    ("GX010001.MP4", {"creation_time": "2026-12-20T14:30:12Z", "handler_name": "GoPro AVC"}, "2026-12-20 14:30:12", "Metadaten", True),
    ("x.mov", {"creation_time": "2026-07-01T20:00:00Z", "com.apple.quicktime.creationdate": "2026-07-01T13:00:00-0700"}, "2026-07-01 13:00:00", "Metadaten", True)])
def test_woher_die_zeit_kommt(tmp_path, monkeypatch, name, tags, zeit, quelle, sicher):
    monkeypatch.setattr(bib, "_jetzt", lambda: dt.datetime(2026, 12, 24, 18))
    f = tmp_path / name
    f.write_bytes(b"x")
    os.utime(f, (dt.datetime(2026, 12, 1, 10).timestamp(),) * 2)
    m = bib.aufnahme(f, tags)
    assert (str(m["zeit"]), m["zeit_quelle"], m["zeit_sicher"]) == (zeit, quelle, sicher)


def test_koordinaten_und_orte():
    assert bib._koordinate("-3345.60-07030.00/") == (-33.76, -70.5) and bib._koordinate("+00.0000+000.0000/") is None and bib._koordinate("quatsch") is None
    assert bib.liegt_in((48.728, 9.112), "stuttgart") and not bib.liegt_in((48.80, 9.80), "Stuttgart")
    assert bib.liegt_in((48.137, 11.575), "München") and bib.liegt_in((48.137, 11.575), "Deutschland") and bib.liegt_in((50.11, 8.68), "Frankfurt")
    assert bib.ort((30.0, -40.0))[0].startswith("bei ")
    assert (Path(bib.__file__).parent / "orte.tsv.xz").stat().st_size < 3e6 and "CC BY 4.0" in (Path(bib.__file__).parent / "ORTE_QUELLE.txt").read_text()


def test_uebersicht_nennt_orte_aber_keine_koordinaten(reise):
    clips, _ = einlesen(reise)
    text = material.speichere_uebersicht(Projekt(reise), clips, {c.name: [] for c in clips}).read_text()
    d = json.loads(text)
    assert d[0]["ort"] == "Stuttgart" and d[0]["land"] == "Deutschland" and "rot" in d[0]["farben"] and "Stuttgart" in d[0]["stichworte"]
    assert {"datei", "dauer_s", "szenen", "ton", "format", "zu_sehen"} <= set(d[0]) and isinstance(d[0]["szenen"], int)
    assert "48.77" not in text and "9.18" not in text


def test_chronologisch_folgt_der_aufnahmezeit(reise):
    assert cli.main(["mach", str(reise), "12 Sekunden chronologisch", "--nur-plan"]) == 0
    folge = [s["quelle"][0] for s in plan_von(reise)["plaetze"]]
    assert set(folge) == set("abc") and folge == sorted(folge, key="bca".index)


def test_dateidatum_allein_aendert_die_reihenfolge_nicht(tmp_path):
    for i, n in enumerate(("a", "b", "c")):
        clip(tmp_path / f"{n}.mp4", tags=["creation_time=2026-10-0%dT10:00:00Z" % (9 - i)] if n == "b" else ())
        os.utime(tmp_path / f"{n}.mp4", (1.7e9 - i * 1e6,) * 2)
    assert bib.reihenfolge(einlesen(tmp_path)[0]) == [0, 1, 2]


# --- Farben ----------------------------------------------------------------------------
@pytest.mark.parametrize("rgb,wort", [((200, 30, 30), "rot"), ((240, 140, 20), "orange"), ((235, 215, 40), "gelb"), ((40, 150, 50), "grün"), ((40, 80, 200), "blau"), ((130, 50, 180), "lila"),
                                      ((110, 70, 35), "braun"), ((10, 10, 12), "schwarz"), ((245, 245, 245), "weiß"), ((128, 128, 130), "grau")])
def test_farbworte(rgb, wort):
    b = np.full((1, 224, 224, 3), rgb, np.uint8)
    assert bib.farbworte(bib.farbanteile(b)[0])[0] == wort


def test_bunt_warm_kuehl():
    b = np.zeros((1, 224, 224, 3), np.uint8)
    for i, f in enumerate([(220, 30, 30), (240, 220, 40), (30, 170, 50), (40, 70, 210)]):
        b[0, :, i * 56:(i + 1) * 56] = f
    assert "bunt" in bib.farbworte(bib.farbanteile(b)[0])
    assert "kühl" in bib.farbworte(bib.farbanteile(np.full((1, 224, 224, 3), (40, 80, 200), np.uint8))[0])


# --- Sprache ------------------------------------------------------------------------------
Z, T, O, F, E = (lambda art: lambda *w: [{"art": art, "wert": x} for x in w])("zeit"), *((lambda art: lambda *w: [{"art": art, "wert": x} for x in w])(a) for a in ("tageszeit", "ort", "farbe", "eigenschaft"))


@pytest.mark.parametrize("text,filter,rest", [
    ("vom Samstag", Z("wochentag:samstag"), ""), ("letzten Samstag", Z("2026-12-19"), ""), ("gestern", Z("2026-12-23"), ""), ("im August", Z("monat:8"), ""), ("August 2025", Z("2025-08-01..2025-08-31"), ""),
    ("2025", Z("2025-01-01..2025-12-31"), ""), ("abends", T("abends"), ""), ("gestern Abend", Z("2026-12-23") + T("abends"), ""), ("vom 3. bis 5. August", Z("2026-08-03..2026-08-05"), ""),
    ("12.8.2025", Z("2025-08-12"), ""), ("letzte Woche", Z("2026-12-14..2026-12-20"), ""), ("letztes Wochenende", Z("2026-12-19..2026-12-20"), ""), ("an Weihnachten", Z("tag:12-24..12-26"), ""),
    ("aus Stuttgart", O("Stuttgart"), ""), ("rote Autos vom Samstag", Z("wochentag:samstag") + F("rot"), "Autos"), ("Zeitlupe hochkant mit Ton", E("zeitlupe", "hochkant", "mit ton"), ""),
    ("Hund im Garten", [], "Hund im Garten"), ("Sonnenuntergang am Meer", [], "Sonnenuntergang am Meer"), ("Essen", [], "Essen")])
def test_deute(text, filter, rest):
    assert bib.deute(text, HEUTE) == (filter, rest)


@pytest.mark.parametrize("text,nur,ohne,mehr", [
    ("nur Clips vom Samstag, 30 Sekunden", Z("wochentag:samstag"), [], dict(dauer_s=30)), ("alles aus Stuttgart", O("Stuttgart"), [], {}), ("nur rote", F("rot"), [], {}),
    ("keine nächtlichen", [], T("nachts"), dict(meiden=[])), ("nur ruhige Clips", E("ruhig"), [], dict(tempo=1.0)), ("mach ein Video aus Stuttgart, hochkant", O("Stuttgart"), [], dict(format="9:16")),
    ("nur Aufnahmen aus 2025 und am Ende die Werkstatt", Z("2025-01-01..2025-12-31"), [], dict(szenen=[{"wo": "ende", "suche": "Werkstatt"}])), ("alles von 2025 ohne die nächtlichen", Z("2025-01-01..2025-12-31"), T("nachts"), {}),
    # bleibt, was es war
    ("nur 30 Sekunden", [], [], dict(dauer_s=30)), ("alle Clips hochkant", [], [], dict(format="9:16")), ("keine Zeitlupe", [], [], {}), ("nur rote Autos", [], [], dict(szenen=[{"wo": "ueberall", "suche": "rote Autos"}])),
    ("keine Autos", [], [], dict(meiden=["Autos"])), ("Video aus dem Garten", [], [], {}), ("Titel \"Sommer 2025\"", [], [], dict(titel="Sommer 2025")), ("nur schwarzweiß", [], [], {}), ("alles aus Holz", [], [], {})])
def test_einschraenkung_im_auftrag(text, nur, ohne, mehr):
    a = auftrag.regeln(text)
    assert a["nur"] == nur and a["ohne"] == ohne
    for k, v in mehr.items():
        assert a[k] == v


def test_unsinn_vom_sprachmodell_faellt_weg():
    a = auftrag.pruefe({"nur": [{"art": "zeit", "wert": "wochentag:samstag"}, {"art": "zeit", "wert": "irgendwann"}, {"art": "farbe", "wert": "mauve"}, 7], "ohne": "x"})
    assert a["nur"] == Z("wochentag:samstag") and a["ohne"] == []


# --- Auswahl ----------------------------------------------------------------------------------
@pytest.mark.parametrize("wunsch,erlaubt", [("nur Clips vom Samstag", "ac"), ("alles aus Stuttgart", "a"), ("nur blaue", "b"), ("ohne die Clips aus 2025", "ac"), ("keine roten", "bc")])
def test_auswahl_haelt_sich_daran(reise, wunsch, erlaubt):
    assert cli.main(["mach", str(reise), f"8 Sekunden, {wunsch}", "--nur-plan"]) == 0
    p = plan_von(reise)
    assert {s["quelle"][0] for s in p["plaetze"]} <= set(erlaubt)
    assert any("Eingeschränkt auf" in h for h in p["hinweise"])
    clips, _ = einlesen(reise)
    m = musik.analysiere(reise / "lied.wav")
    pl.tausche(p, [1], clips, m, None)
    assert p["plaetze"][0]["quelle"][0] in erlaubt


def test_zu_wenig_material_wird_gesagt(reise, capsys):
    assert cli.main(["mach", str(reise), "15 Sekunden, alles aus Stuttgart", "--nur-plan"]) == 0
    h = " ".join(plan_von(reise)["hinweise"])
    assert "Zu wenig Material" in h and "1 von 3 Clips verraten nicht, wo" in h
    assert cli.main(["mach", str(reise), "15 Sekunden, alles aus Berlin", "--nur-plan"]) == 2
    f = capsys.readouterr().err
    assert "Kein Material passt" in f and "Stuttgart" in f


def test_ohne_ort_nach_der_vorschau(reise, capsys):
    """"ohne Stuttgart": Der Ort steckt nicht im Dateinamen, nur in den Aufnahmedaten"""
    assert cli.main(["mach", str(reise), "10 Sekunden", "--vorschau"]) in (0, 3)
    assert any(s["quelle"][0] == "a" for s in plan_von(reise)["plaetze"])
    assert cli.main(["aendere", str(reise), "ohne Stuttgart", "--vorschau"]) in (0, 3)
    p = plan_von(reise)
    assert not any(s["quelle"][0] == "a" for s in p["plaetze"]) and p["auftrag"]["ohne"] == [{"art": "ort", "wert": "Stuttgart"}]
    assert "nicht aus Stuttgart" in capsys.readouterr().out


# --- Gleiche Aufnahmen ---------------------------------------------------------------------------
def _clip(name, bild, scharf, unix, n=12, vek=None):
    k = np.repeat(np.asarray(bild, np.uint8)[None], n, 0)
    c = material.Clip(Path(__file__), name, {"dauer": float(n), "fps": 25, "ton": False, "breite": 1920, "hoehe": 1080}, [[0.0, float(n)]], np.arange(n, dtype=float), np.full(n, float(scharf)),
                      np.full(n, 100.0), np.ones(n), np.zeros(n), np.full(n, 50.0), np.full((n, 3), 100.0), vek)
    c.merkmale = {**bib.merkmale(c, k), "unix": unix}
    return c


@pytest.fixture
def takes():
    r = np.random.default_rng(1)
    motiv = [cv2.resize(r.integers(0, 255, (6, 6, 3), np.uint8), (224, 224)) for _ in range(3)]
    return [_clip("a1", motiv[0], 50, 0), _clip("a2", np.clip(motiv[0].astype(int) + 4, 0, 255), 200, 60), _clip("b", motiv[1], 100, 120), _clip("c", motiv[2], 100, 180)]


def test_takes_werden_erkannt(takes):
    gruppe, beste, nah = bib.verwandte(takes)
    assert set(gruppe) == {(0, 0), (1, 0)} and list(beste.values()) == [(1, 0)] and nah == {0: [1], 1: [0]}
    u = bib.uebersicht(takes, {})
    assert u[0]["gleiche_aufnahme"] == ["a2"] and not u[0]["bester_take"] and u[1]["bester_take"] and "bester_take" not in u[2]


def test_schaerfster_take_und_nie_nebeneinander(takes):
    aw = pl.Auswahl(takes)
    assert aw.waehle(2, energie=.5)[0] == 1
    p, _ = aw.bewerte(2, neben=[(1, 3.0)])
    assert p[aw.ci == 0].max() < p[aw.ci == 2].max() - 3
    assert not pl.Auswahl(takes, takes=True).zweite.any() and auftrag.regeln("20 Sekunden, Takes nebeneinander")["takes"]


# --- Suche --------------------------------------------------------------------------------------------
def test_suche_gemischt(reise, capsys):
    def treffer(t):
        assert cli.main(["suche", str(reise), *t.split()]) == 0
        aus = capsys.readouterr().out
        return {z[0] for z in aus.splitlines() if " ab " in z}, aus
    n, aus = treffer("aus Stuttgart")
    assert n == {"a"} and "[0:0" in aus and "Sa 19.12.2026 21:10, Stuttgart, rot" in aus
    assert treffer("abends")[0] == {"a"} and treffer("blau 2025")[0] == {"b"} and treffer("hochkant")[0] == {"c"} and treffer("vom Samstag nicht rot")[0] == {"c"}
    assert treffer("Stuttgart")[0] == {"a"} and "Nichts gefunden" in treffer("im Mai")[1]


def test_ueber_alle_projekte(reise, tmp_path, capsys):
    zwei = tmp_path / "Zwei"
    zwei.mkdir()
    clip(zwei / "x.mp4", "0xC02020", ["creation_time=2024-05-01T10:00:00Z"])
    for o in (reise, zwei):
        assert cli.main(["zeig", str(o)]) == 0
    assert json.loads((tmp_path / "projekte.json").read_text()) == [str(reise), str(zwei)]
    capsys.readouterr()
    assert cli.main(["bibliothek"]) == 0
    aus = capsys.readouterr().out
    assert "3 Clips" in aus and "Stuttgart" in aus and "2024-05-01" in aus
    assert cli.main(["bibliothek", "--alle", "rote"]) == 0
    aus = capsys.readouterr().out
    assert f"{reise}: a_letzter.mov ab" in aus and f"{zwei}: x.mp4 ab" in aus and "b_erster" not in aus
    assert cli.main(["suche", str(reise), "--alle", "im", "Mai"]) == 0 and "x.mp4" in capsys.readouterr().out
    assert cli.main(["bibliothek", "--vergiss", str(zwei)]) == 0 and bib.projekte() == [reise] and (zwei / "x.mp4").exists()


# --- Formate --------------------------------------------------------------------------------------------
# Jedes Bild trägt seine Nummer als acht Kästchen
NUMMER = ",".join(f"drawbox=x={k}*iw/8:y=0:w=iw/8:h=ih:c=white:t=fill:enable='mod(floor(n/{2 ** k}),2)'" for k in range(8))
FORMATE = {
    "h264.mp4": ["-c:v", "libx264", "-c:a", "aac"], "hevc.mov": ["-c:v", "libx265", "-x265-params", "log-level=error", "-tag:v", "hvc1", "-c:a", "aac"], "av1.mkv": ["-c:v", "libsvtav1", "-preset", "10", "-c:a", "libopus"],
    "vp9.webm": ["-c:v", "libvpx-vp9", "-cpu-used", "8", "-deadline", "realtime", "-c:a", "libopus"], "vp8.webm": ["-c:v", "libvpx", "-cpu-used", "8", "-deadline", "realtime", "-c:a", "libvorbis"],
    "xvid.avi": ["-c:v", "mpeg4", "-bf", "0", "-c:a", "libmp3lame"], "alt.wmv": ["-c:v", "wmv2", "-b:v", "3M", "-c:a", "wmav2"], "alt.flv": ["-c:v", "flv1", "-b:v", "3M", "-c:a", "libmp3lame", "-ar", "44100"],
    "h264.flv": ["-c:v", "libx264", "-c:a", "aac"], "mpeg2.mpg": ["-c:v", "mpeg2video", "-b:v", "6M", "-c:a", "mp2"], "dvd.vob": ["-c:v", "mpeg2video", "-b:v", "6M", "-c:a", "ac3", "-f", "vob"],
    "avchd.mts": ["-c:v", "libx264", "-c:a", "ac3", "-f", "mpegts", "-mpegts_m2ts_mode", "1"], "tv.ts": ["-c:v", "libx264", "-c:a", "aac"], "broadcast.mxf": ["-c:v", "mpeg2video", "-b:v", "8M", "-c:a", "pcm_s16le", "-ar", "48000"],
    "band.dv": ["-c:v", "dvvideo", "-pix_fmt", "yuv420p", "-s", "720x576", "-ar", "48000", "-ac", "2"], "alt.3gp": ["-c:v", "h263", "-s", "352x288", "-b:v", "2M", "-c:a", "aac"], "prores.mov": ["-c:v", "prores_ks", "-c:a", "pcm_s16le"],
    "mjpeg.avi": ["-c:v", "mjpeg", "-q:v", "3", "-pix_fmt", "yuvj420p", "-c:a", "pcm_s16le"], "archiv.mkv": ["-c:v", "ffv1", "-c:a", "flac"], "theora.ogv": ["-c:v", "libtheora", "-q:v", "8", "-c:a", "libvorbis"],
    "cineform.mov": ["-c:v", "cfhd", "-pix_fmt", "yuv422p10le", "-c:a", "pcm_s16le"], "falsche_endung.mp4": ["-c:v", "libx264", "-c:a", "aac", "-f", "matroska"], "ohne_endung": ["-c:v", "libx264", "-c:a", "aac", "-f", "mp4"]}


@pytest.mark.parametrize("name", FORMATE)
def test_format_wird_gelesen_und_bildgenau_geschnitten(tmp_path, name):
    f = tmp_path / name
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s=320x240:r=25:d=8,{NUMMER}", "-f", "lavfi", "-i", "sine=d=8", "-pix_fmt", "yuv420p", *FORMATE[name], str(f)], capture_output=True, text=True)
    if r.returncode and "Unknown encoder" in r.stderr:
        pytest.skip("dieses FFmpeg kann das nicht erzeugen")
    assert not r.returncode, r.stderr
    p = Projekt(tmp_path)
    (c,), probleme = material.einlesen(p, None, lambda *a: None)
    assert not probleme and c.info["ton"] and abs(c.info["dauer"] - 8) < .15
    s = dict(nr=1, von=0, bis=10, quelle=c.name, ab_s=3.0, uebergang="schnitt", effekt=None, ausschnitt=.5, originalton=True)
    z = rendern._szene(p, {c.name: c}, dict(fps=25, plaetze=[s]), 0, 320, 240, False)
    nummern = [int(sum(2 ** k for k in range(8) if b[:, k * 4 + 1:k * 4 + 3].mean() > 128)) for b in bilder(z, 32, 24)]
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=best_effort_timestamp_time", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout
    zeiten = np.sort([float(z.strip(",")) for z in r.split() if z.strip(",") != "N/A"]) - c.info["start"]
    soll = [int(np.argmin(np.abs(zeiten - 3 - k / 25))) for k in range(10)]        # was in der Datei zu dieser Zeit steht, der Ton darf früher beginnen
    assert nummern == soll and soll == list(range(soll[0], soll[0] + 10)) and 73 <= soll[0] <= 75
    assert rendern.ton(p, {c.name: c}, dict(fps=25, bilder=10, plaetze=[s], musik={}, auftrag={}), p.pfad("cache", "bau", "t.wav"))


def test_kaputtes_wird_verstaendlich_erklaert(tmp_path):
    gut = clip(tmp_path / "gut.mp4", s=4)
    roh = gut.read_bytes()
    (tmp_path / "leer.mp4").write_bytes(b"")
    (tmp_path / "text.mov").write_text("kein Video " * 50)
    (tmp_path / "abgerissen.mp4").write_bytes(roh[:len(roh) // 2])
    (tmp_path / "kino.braw").write_bytes(b"\0" * 500)
    (tmp_path / "kino.r3d").write_bytes(b"\0" * 500)
    (tmp_path / "GX010007.lrv").write_bytes(roh)
    for kennung in ("apv1", "aprn", "encv", "vvc1"):
        (tmp_path / f"{kennung}.mov").write_bytes(roh.replace(b"avc1", kennung.encode()))
    (tmp_path / "programm.ts").write_text("export const x = 1;\n" * 40)
    clips, probleme = einlesen(tmp_path)
    assert [c.name for c in clips] == ["gut.mp4"]
    t = "\n".join(probleme)
    for datei, wort in {"leer.mp4": "leer", "text.mov": "kein Video", "abgerissen.mp4": "abgeschnitten", "kino.braw": "Blackmagic RAW", "kino.r3d": "RED RAW", "GX010007.lrv": "kleine Vorschau", "apv1.mov": "APV",
                        "aprn.mov": "ProRes RAW", "encv.mov": "verschlüsselt", "vvc1.mov": "H.266"}.items():
        assert any(p.startswith(datei) and wort in p for p in probleme), (datei, t)
    assert "programm.ts" not in t


def test_dolby_vision_profil_5(tmp_path):
    f = clip(tmp_path / "a.mp4")
    assert "Dolby Vision Profil 5" in bib.grund(f, {**sonde(f), "dolby": 5}) and bib.grund(f, {**sonde(f), "dolby": 8}) is None


@pytest.mark.parametrize("name", ["halb.mp4", "halb.mkv"])
def test_halb_kopiertes_wird_so_weit_genutzt_wie_es_reicht(tmp_path, name):
    f = tmp_path / "ganz" / name
    f.parent.mkdir()
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=10", "-c:v", "libx264", "-g", 25, "-movflags", "+faststart", f)
    o = tmp_path / "o"
    o.mkdir()
    roh = f.read_bytes()
    (o / name).write_bytes(roh[:len(roh) * 6 // 10])
    (c,), probleme = einlesen(o)
    assert 4 < c.info["dauer"] < 7.5 and "abgeschnitten" in probleme[0]
    assert einlesen(o)[0][0].info["dauer"] == c.info["dauer"]


@pytest.mark.parametrize("behaelter,args", [("mts", ["-c:v", "libx264", "-flags", "+ildct+ilme", "-x264opts", "tff=1", "-f", "mpegts"]), ("mpg", ["-c:v", "mpeg2video", "-b:v", "8M", "-flags", "+ildct+ilme", "-top", "1"])])
def test_halbbilder_werden_entflochten(tmp_path, behaelter, args):
    """Ein Balken wandert schnell. Verflochten zeigt jede zweite Zeile eine andere Zeit: Kämme."""
    f = tmp_path / f"cam.{behaelter}"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=320x240:r=50:d=4,format=yuv420p[a];color=white:s=40x240:r=50:d=4[b];[a][b]overlay=x='mod(n*12,320)':y=0,tinterlace=interleave_top,setfield=tff",
                        *args, str(f)], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(r.stderr[-200:])
    p = Projekt(tmp_path)
    (c,), _ = material.einlesen(p, None, lambda *a: None)
    assert c.info["halbbilder"]

    def kamm(info):
        c.info = info
        s = dict(von=0, bis=8, quelle=c.name, ab_s=1.0, uebergang="schnitt", effekt=None)
        b = bilder(rendern._szene(p, {c.name: c}, dict(fps=25, plaetze=[s]), 0, 320, 240, False), 320, 240)[..., 1].astype(int)
        assert len(b) == 8
        return np.abs(b[:, 1:-1] * 2 - b[:, :-2] - b[:, 2:]).mean()
    ohne = kamm({**c.info, "halbbilder": False})
    assert ohne > 5 and kamm({**c.info, "halbbilder": True}) < ohne / 4


def test_iphone_raumklang_als_erste_tonspur(tmp_path):
    f = tmp_path / "iphone16.mov"
    ff("-f", "lavfi", "-i", "color=red:s=320x180:r=25:d=4", "-f", "lavfi", "-i", "sine=300:d=4", "-f", "lavfi", "-i", "sine=1000:d=4", "-map", 0, "-map", 1, "-map", 2, "-c:v", "libx264", "-c:a", "aac", f)
    roh = f.read_bytes()
    i = roh.index(b"mp4a", roh.rindex(b"stsd", 0, roh.index(b"mp4a")))
    f.write_bytes(roh[:i] + b"apac" + roh[i + 4:])        # erste Spur unlesbar wie beim iPhone 16
    s = sonde(f)
    assert s["ton"] and s["tonspur"] == 1 and mff.tonspur(f) == 1
    (c,), _ = einlesen(tmp_path)
    p = Projekt(tmp_path)
    w = rendern.ton(p, {c.name: c}, dict(fps=25, bilder=75, plaetze=[dict(von=0, bis=75, quelle=c.name, ab_s=.5, originalton=True)], musik={}, auftrag={}), p.pfad("cache", "bau", "t.wav"))
    for x, sr in ((musik.lade(w), 22050), (musik.lade(f), 22050)):
        assert abs(np.abs(np.fft.rfft(x[:sr])).argmax() - 1000) < 5


# --- Fotos ---------------------------------------------------------------------------------------------
def _foto(pfad, farbe=(200, 40, 40), groesse=(1200, 800), exif=True):
    from PIL import Image
    b = Image.fromarray(np.random.default_rng(3).integers(0, 40, (groesse[1], groesse[0], 3), np.uint8) + np.array(farbe, np.uint8))
    x = Image.Exif()
    if exif:
        x[271], x[272] = "Canon", "EOS R6"
        x.get_ifd(0x8769)[36867] = "2026:12:19 15:00:00"
        x.get_ifd(0x8825).update({1: "N", 2: (48.0, 46.0, 33.0), 3: "E", 4: (9.0, 10.0, 58.0)})
    b.save(pfad, exif=x)


def test_fotos_nur_auf_wunsch_oder_ohne_videos(tmp_path, capsys):
    o = tmp_path / "o"
    o.mkdir()
    _foto(o / "bild.jpg")
    _foto(o / "bild2.png", (30, 60, 180), exif=False)
    (o / "kaputt.webp").write_bytes(b"RIFF1234WEBPkaputt")
    clips, probleme = einlesen(o)
    assert [c.name for c in clips] == ["bild2.png", "bild.jpg"] and "kaputt.webp" in probleme[0]
    m = clips[1].merkmale
    assert m["foto"] and m["zeit"] == dt.datetime(2026, 12, 19, 15) and bib.ort(m["wo"])[0] == "Stuttgart" and m["kamera"] == "Canon EOS R6" and clips[0].info["dauer"] == 8
    b = bilder(clips[0].pfad, 60, 40).astype(int)
    assert 0 < np.abs(np.diff(b, axis=0)).mean() < 3        # bewegt sich, aber sanft
    for n in "ab":
        clip(o / f"{n}.mp4", "0x20A020", s=9)
    assert not any(c.info.get("foto") for c in einlesen(o)[0])
    assert cli.main(["mach", str(o), "6 Sekunden", "--nur-plan"]) == 0 and "auch die Fotos" in " ".join(plan_von(o)["hinweise"])
    assert cli.main(["mach", str(o), "8 Sekunden, auch die Fotos", "--vorschau"]) == 0
    p = plan_von(o)
    assert any(s["quelle"].startswith("bild") for s in p["plaetze"]) and p["auftrag"]["fotos"] and p["fps"] == 25
    assert cli.main(["render", str(o), "--vorschau"]) == 0
    assert cli.main(["mach", str(o), "6 Sekunden", "--nur-plan"]) == 0        # danach wieder ohne
    assert not any(s["quelle"].startswith("bild") for s in plan_von(o)["plaetze"])


# --- Grafikchip (Attrappe, hier gibt es keinen) -----------------------------------------------------------
@pytest.fixture
def attrappe(tmp_path, monkeypatch):
    """Ein ffmpeg, das h264_vaapi annimmt und heimlich x264 rechnet. MONK_TEST_CHIP=kaputt lässt den Chip bei langen Videos scheitern."""
    echt = subprocess.run(["which", "ffmpeg"], capture_output=True, text=True).stdout.strip()
    o, log = tmp_path / "bin", tmp_path / "log.txt"
    o.mkdir()
    (o / "ffmpeg").write_text(f"""#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
if "h264_qsv" in a:
    sys.exit(1)
if "h264_vaapi" in a:
    open({str(log)!r}, "a").write(("probe" if "lavfi" in a else "bau") + "\\n")
    if os.environ.get("MONK_TEST_CHIP") == "kaputt" and "lavfi" not in a:
        sys.exit(1)
    i = a.index("-vaapi_device"); del a[i:i + 2]
    i = a.index("-qp"); a[i] = "-crf"
    a = [x.replace("h264_vaapi", "libx264").replace(",hwupload", "") for x in a]
os.execv({echt!r}, ["ffmpeg"] + a)
""")
    (o / "ffmpeg").chmod((o / "ffmpeg").stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{o}:{os.environ['PATH']}")
    monkeypatch.setenv("MONK_HARDWARE_MERK", str(tmp_path / "hardware.json"))
    monkeypatch.setattr(mff, "_geraete", lambda: ["/dev/dri/renderD128"])
    return log


def test_ohne_geraet_kein_probelauf(monkeypatch):
    monkeypatch.setattr(mff, "_geraete", lambda: [])
    monkeypatch.setattr(mff, "_probelauf", lambda *a: pytest.fail("Probelauf ohne Gerät"))
    assert mff.hardware() is None


def test_probelauf_zaehlt_wirklich():
    assert mff._probelauf([], "", ["-c:v", "libx264"]) and not mff._probelauf([], ",format=nv12,hwupload", ["-c:v", "h264_vaapi", "-qp", 23])


def test_chip_wird_geprueft_und_gemerkt(attrappe, monkeypatch):
    h = mff.hardware()
    assert h["art"] == "vaapi" and mff.hardware() == h and attrappe.read_text() == "probe\n"
    monkeypatch.setenv("MONK_HARDWARE", "aus")
    assert mff.hardware() is None


@pytest.mark.parametrize("zustand", ["gut", "kaputt"])
def test_chip_nur_fuer_vorschau_und_fehler_bleiben_still(attrappe, tmp_path, monkeypatch, capsys, zustand):
    monkeypatch.setenv("MONK_TEST_CHIP", zustand)
    o = tmp_path / "o"
    o.mkdir()
    clip(o / "a.mp4", s=6)
    assert cli.main(["mach", str(o), "4 Sekunden", "--vorschau"]) == 0
    assert attrappe.read_text().count("bau") == 1 and "FEHLER" not in capsys.readouterr().out
    v = max((o / "autovideomonk" / "fertig").glob("*.mp4"))
    assert len(bilder(v)) == plan_von(o)["bilder"]
    assert cli.main(["render", str(o)]) == 0 and attrappe.read_text().count("bau") == 1       # beste Qualität bleibt x264


def test_gespraech_nimmt_die_einschraenkung_mit(reise):
    from monk.gespraech import Gespraech
    g = Gespraech.__new__(Gespraech)
    g.au, g.wunsch, g._lieder = json.loads(json.dumps(auftrag.LEER)), [], lambda: []
    assert g._uebernimm("nur Clips vom Samstag, 30 Sekunden") and g._uebernimm("alles aus Stuttgart")
    assert g.au["nur"] == Z("wochentag:samstag") + O("Stuttgart") and "Auswahl: nur vom Samstag, aus Stuttgart" in g.zusammenfassung()


def test_wann_und_wo_je_szene(tmp_path):
    """"am Ende die Frau aus Gmünd": Der Ort gilt nur für diese Szene und gehört nicht in den Bildvergleich"""
    from types import SimpleNamespace as N
    import numpy as np
    from monk import plan as pl
    a = pl.Auswahl.__new__(pl.Auswahl)
    a.clips = [N(name="eins.mp4", worte=[], merkmale={"wo": (48.8, 9.8), "szenen": [{}]}), N(name="zwei.mp4", worte=[], merkmale={"wo": None, "szenen": [{}]})]
    a.ci, a.sz, a.t, a.augen, a._merk = np.array([0, 0, 1, 1]), np.zeros(4, int), np.arange(4.), None, {}
    assert a._wann_wo("das Auto aus Schwäbisch Gmünd")[0] == "Auto"
    assert list(a.passt("Auto aus Schwäbisch Gmünd") > 1) == [True, True, False, False]
    assert a._wann_wo("das Auto aus Hamburg")[1] is None        # nicht im Material: nichts erzwingen


def test_musik_leiser_im_auftrag():
    from monk import auftrag, rendern
    a = auftrag.regeln("20 Sekunden, am Anfang das Auto, Musik leiser")
    assert a["musik_db"] == -6 and [s["suche"] for s in a["szenen"]] == ["Auto"]
    assert auftrag.regeln("mit etwas leiserer Musik, Funken")["musik_db"] == -3
    a = auftrag.regeln("Originalton lauter, die Frau")
    assert a["originalton"] and a["originalton_db"] == 6
    assert auftrag.regeln("leise fallender Schnee")["musik_db"] == 0
    plan = {"auftrag": {"musik_db": -6}, "plaetze": [{}]}
    assert rendern.ziel_lautheit(plan) == -20
    plan["plaetze"] = [{"originalton": True}]
    assert rendern.ziel_lautheit(plan) == -14


def test_auswahl_nach_der_vorschau_aendern():
    from monk import verstehen as vs
    f = lambda t: vs.aenderung(t)["felder"]
    assert f("nur Clips vom Sonntag") == {"nur": [{"art": "zeit", "wert": "wochentag:sonntag"}]}
    assert f("keine verwackelten Clips mehr") == {"ohne": [{"art": "eigenschaft", "wert": "wild"}]}
    assert f("wieder alles Material") == {"nur": [], "ohne": [], "kamera_nur": [], "kamera_ohne": []}
    assert f("auch die Fotos") == {"fotos": True} and f("Fotos raus") == {"fotos": False}
    assert "ohne" not in f("ohne Musik") and "nur" not in f("nur hochkant")


def test_neue_auswahl_wirft_nur_unpassendes_raus():
    """Früher setzte der Neubau alle alten Szenen wieder ein, "nur vom Sonntag" blieb wirkungslos."""
    import datetime as dt
    import numpy as np
    from monk import material
    from monk.auftrag import LEER

    def clip(name, tag):
        c = material.Clip.__new__(material.Clip)
        t = np.arange(0, 20, .5)
        s = [{"farben": [], "licht": "hell", "bewegung": "ruhig", "anteile": [0] * 10}]
        c.__dict__.update(name=name, pfad=None, szenen=[(0., 20.)], worte=[], gesprochen=[], info={"dauer": 20., "ton": False, "fps": 25, "breite": 1920, "hoehe": 1080},
                          merkmale={"zeit": dt.datetime(2026, 8, tag, 12), "zeit_sicher": True, "zeit_quelle": "Kamera", "unix": tag * 86400, "genau": "sekunde", "wo": None, "tageszeit": "mittags", "szenen": s},
                          t=t, vek=None, **{k: np.ones(len(t)) for k in ("schaerfe", "wackeln", "bewegung", "hell", "kontrast", "farbe")})
        return c
    clips = [clip("samstag.mp4", 15), clip("sonntag.mp4", 16)]
    platz = lambda nr, q, ab: {"nr": nr, "von": (nr - 1) * 50, "bis": nr * 50, "quelle": q, "ab_s": ab, "uebergang": "schnitt", "suche": None}
    nur = [{"art": "zeit", "wert": "wochentag:sonntag"}]
    war = {**LEER}
    alt = {"auftrag": war, "fps": 25, "plaetze": [platz(1, "samstag.mp4", 1.), platz(2, "sonntag.mp4", 3.)]}
    neu = {"auftrag": {**LEER, "nur": nur, "takes": True}, "fps": 25, "groesse": [1920, 1080], "musik": {"ab_s": 0}, "plaetze": [platz(1, "sonntag.mp4", 9.), platz(2, "sonntag.mp4", 14.)]}
    import monk.fassung as fa, monk.plan as pl
    alt_z, pl._zuschnitt = pl._zuschnitt, lambda *a: None
    try:
        fa.uebernimm(alt, neu, clips, None, war=war)
    finally:
        pl._zuschnitt = alt_z
    assert [(s["quelle"], s["ab_s"]) for s in neu["plaetze"]] == [("sonntag.mp4", 9.), ("sonntag.mp4", 3.)]
