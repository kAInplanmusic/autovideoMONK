"""Etappe 4: Begleitdateien von DJI und Sony, Zeitzone am Aufnahmeort, schon verlangsamt gespeicherte Clips"""
import datetime as dt
import json
from types import SimpleNamespace

import pytest
from hilfen import ff, klick, plan_von

from monk import begleit, bibliothek as bib, cli, material, plan as pl
from monk.projekt import Projekt

SONY = """<?xml version="1.0" encoding="UTF-8"?>
<NonRealTimeMeta xmlns="urn:schemas-professionalDisc:nonRealTimeMeta:ver.2.00" lastUpdate="2026-07-01T13:00:00-04:00">
  <Duration value="250"/><CreationDate value="2026-07-01T13:00:00-04:00"/>
  <VideoFormat><VideoRecPort port="DIRECT"/><VideoFrame videoCodec="AVC_3840_2160_HP@L51" captureFps="100.00p" formatFps="25p"/></VideoFormat>
  <Device manufacturer="Sony" modelName="ILCE-7M4" serialNo="123"/>
  <AcquisitionRecord><Group name="ExifGPS"><Item name="LatitudeRef" value="N"/><Item name="Latitude" value="40:42:46.08"/>
  <Item name="LongitudeRef" value="W"/><Item name="Longitude" value="74:0:21.6"/></Group></AcquisitionRecord></NonRealTimeMeta>"""
DJI = """1
00:00:00,000 --> 00:00:00,033
<font size="28">FrameCnt: 1, DiffTime: 33ms
2026-08-03 18:22:10.123
[iso: 100] [shutter: 1/1000.0] [fnum: 2.8] [latitude: 37.9838] [longitude: 23.7275] [rel_alt: 10.0 abs_alt: 90.0] </font>
"""
DJI_ALT = "1\n00:00:00,000 --> 00:00:01,000\nHOME(9.18,48.77) 2026.08.03 18:22:10\nGPS(9.1829,48.7758,18) BAROMETER:20\nISO:100\n"


@pytest.fixture
def leer(tmp_path, monkeypatch):
    monkeypatch.setattr(bib, "_jetzt", lambda: dt.datetime(2026, 12, 24, 18))
    return tmp_path


def _aufnahme(f, tags=None):
    f.write_bytes(b"x")
    return bib.aufnahme(f, {**(tags or {}), **begleit.lies(f)})


def test_sony(leer):
    (leer / "C0001M01.XML").write_text(SONY)
    m = _aufnahme(leer / "C0001.MP4", {"creation_time": "2026-07-01T17:00:00Z"})
    assert m["zeit"] == dt.datetime(2026, 7, 1, 13) and m["zeit_sicher"] and m["kamera"] == "Sony ILCE-7M4"
    assert m["wo"] == pytest.approx((40.7128, -74.006), abs=1e-3)
    assert begleit.verlangsamt({"fps": 25, "tags": begleit.lies(leer / "C0001.MP4")}) == 4


def test_dji(leer):
    (leer / "dji_0001.srt").write_text(DJI)
    m = _aufnahme(leer / "DJI_0001.MP4", {"creation_time": "2026-08-03T18:22:12Z"})
    assert m["zeit"] == dt.datetime(2026, 8, 3, 18, 22, 10) and m["kamera"] == "DJI" and bib.ort(m["wo"])[1] == "GR"
    (leer / "DJI_0002.SRT").write_text(DJI_ALT)
    assert _aufnahme(leer / "DJI_0002.MP4")["wo"] == pytest.approx((48.7758, 9.1829))


def test_normale_untertitel_und_fremdes_xml_zaehlen_nicht(leer):
    (leer / "a.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nAm 2026-08-03 18:22:10 ging es los\n")
    (leer / "a.xml").write_text("<xmeml><CreationDate value=\"2020-01-01T00:00:00Z\"/></xmeml>")
    assert begleit.lies(leer / "a.mp4") == {} and begleit.lies(leer / "gibtsnicht" / "a.mp4") == {}


@pytest.mark.parametrize("ort, zeit", [("+37.9838+023.7275/", 21), ("+28.4636-016.2518/", 19), ("+40.4168-003.7038/", 20), ("+48.7758+009.1829/", 20)])
def test_zeitzone_am_ort(leer, ort, zeit):
    if begleit.zone((48.8, 9.2), "DE") is None:
        pytest.skip("auf diesem Rechner fehlen die Zeitzonen")
    m = _aufnahme(leer / "x.mp4", {"creation_time": "2026-07-01T18:00:00Z", "location": ort})
    assert m["zeit"] == dt.datetime(2026, 7, 1, zeit) and m["unix"] == dt.datetime(2026, 7, 1, 18, tzinfo=dt.timezone.utc).timestamp()


def test_mehrere_zeitzonen_im_land_raet_monk_nicht():
    assert begleit.zone((40.7, -74.0), "US") is None and begleit.zone((0, 0), "XX") is None


@pytest.mark.parametrize("tags, fps, mal", [({"com.android.capture.fps": "240.000000"}, 30, 8), ({"com.android.capture.fps": "30.0"}, 29.97, None), ({"com.android.capture.fps": "240"}, 240, None),
                                            ({"com.android.capture.fps": "1.0"}, 30, None), ({"com.android.capture.fps": "quatsch"}, 30, None), ({}, 30, None)])
def test_schon_verlangsamt(tags, fps, mal):
    assert begleit.verlangsamt({"fps": fps, "tags": tags}) == mal


def test_verlangsamter_clip_wird_nicht_noch_langsamer(tmp_path, capsys):
    o = tmp_path / "Dreh"
    o.mkdir()
    for n in ("a", "b"):
        ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=20", "-f", "lavfi", "-i", "sine=200:d=20", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
           *(["-movflags", "use_metadata_tags", "-metadata", "com.android.capture.fps=240.0"] if n == "a" else []), o / f"{n}.mp4")
    klick(o / "lied.wav", dauer=20)
    clips, _ = material.einlesen(Projekt(o), None, lambda *a: None)
    a, b = clips
    assert begleit.verlangsamt(a.info) == 8 and not a.info["ton"] and b.info["ton"] and "zeitlupe" in bib.eigenschaften(a) and "zeitlupe" not in bib.eigenschaften(b)
    assert not cli.main(["mach", str(o), "6 Sekunden, alles in Zeitlupe, mit Originalton", "--vorschau", "--ohne-bildmodell"])
    p = plan_von(o)
    von_a = [s for s in p["plaetze"] if s["quelle"] == "a.mp4"]
    assert von_a and not any(s["effekt"] or s["originalton"] for s in von_a), json.dumps(p["plaetze"])[:900]
    enden = sorted((s["ab_s"], s["ab_s"] + (s["bis"] - s["von"]) / p["fps"]) for s in von_a)
    assert all(b <= c for (_, b), (c, _) in zip(enden, enden[1:])) and enden[-1][1] <= 20
    assert any("schon verlangsamt gespeichert, 8-fach" in h for h in p["hinweise"])


def _clip(name, fps_gefilmt, dauer):
    return SimpleNamespace(name=name, info={"fps": 30, "dauer": dauer, "tags": {"com.android.capture.fps": str(fps_gefilmt)}}, szenen=[(0.0, dauer)])


def test_zeitlupe_nur_dort_weg_wo_sie_schon_drin_ist_und_der_platz_reicht():
    clips = [_clip("schon.mp4", 240, 10.0), _clip("normal.mp4", 30, 10.0), _clip("kurz.mp4", 240, 1.5)]
    plan = {"fps": 30, "plaetze": [{"nr": i + 1, "von": 60 * i, "bis": 60 * i + 60, "quelle": q, "ab_s": ab, "effekt": "zeitlupe"}
                                   for i, (q, ab) in enumerate([("schon.mp4", 9.0), ("normal.mp4", 0.0), ("kurz.mp4", 0.2), ("schon.mp4", 6.5)])]}
    pl._schon_langsam(plan, clips)
    a, b, c, d = plan["plaetze"]
    assert b["effekt"] == c["effekt"] == "zeitlupe" and (b["ab_s"], c["ab_s"]) == (0.0, 0.2)       # c: Der Clip ist zu kurz für normales Tempo
    assert a["effekt"] is None and a["ab_s"] == 7.88             # etwas nach vorn, damit sie noch in den Clip passt
    assert d["effekt"] == "zeitlupe" and d["ab_s"] == 6.5         # in normalem Tempo liefe sie in Szene 1 hinein
