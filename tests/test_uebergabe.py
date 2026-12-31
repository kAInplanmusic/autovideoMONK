"""Übergabe an Premiere, Resolve und andere: Zeiten, Tempo, Blenden, Ton, Titel, Zettel und Paket."""
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import numpy as np
import opentimelineio as otio
import pytest
from hilfen import ff

from monk import timeline
from monk import ff as fff
from monk.projekt import Projekt

TC = "14:23:10:00"


def test_timecode_hin_und_zurueck():
    for tc, r in (("00:00:00:00", 25), (TC, 25), ("01:02:03;04", 29.97), ("00:01:00;02", 29.97), ("00:10:00;00", 29.97), ("23:59:59;29", 29.97), ("10:00:00;00", 59.94), ("01:00:59:23", 23.976)):
        assert timeline.als_tc(timeline.bildnummer(tc, r), r, ";" in tc) == tc
    assert timeline.bildnummer("00:01:00;02", 29.97) == timeline.bildnummer("00:00:59;29", 29.97) + 1         # zwei Nummern fallen aus
    assert timeline.bildnummer(TC, 25) == (14 * 3600 + 23 * 60 + 10) * 25
    assert timeline.bildnummer("kaputt", 25) == 0 == timeline.bildnummer(None, 25)


@pytest.mark.parametrize("gemessen,soll", [(29.97003, 29.97), (30.01, 30), (59.9, 59.94), (24.99, 25), (119.5, 119.88), (15.2, 15), (23.98, 23.976)])
def test_uebliche_bildrate(gemessen, soll):
    assert timeline.rate(gemessen) == soll


@pytest.fixture
def dreh(tmp_path):
    """Zwei Kameras mit Timecode, eine mit Ton, und ein Plan von Hand"""
    o = tmp_path / "Dreh ä & ö"
    o.mkdir()
    ton = ["-f", "lavfi", "-i", "sine=440:d=12:r=48000", "-ac", 2, "-c:a", "aac"]
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=12", *ton, "-c:v", "libx264", "-preset", "ultrafast", "-timecode", TC, o / "kamera.mov")
    ff("-f", "lavfi", "-i", "testsrc=s=320x240:r=30000/1001:d=12", "-c:v", "libx264", "-preset", "ultrafast", "-timecode", "01:02:03;04", o / "gopro.mp4")
    ff("-f", "lavfi", "-i", "sine=200:d=20", o / "lied.wav")
    s = {"stufe": "ruhig", "grund": "gesucht: <Hände> & mehr", "uebergang": "schnitt", "suche": None, "effekt": None, "originalton": False}
    plan = {"schema": "autovideomonk/1", "version": 1, "fps": 25, "format": "16:9", "groesse": [1920, 1080], "bilder": 200, "hinweise": [],
            "musik": {"datei": "lied.wav", "ab_s": 2.0}, "stille": None, "auftrag": {"titel": None, "abspann": None, "filter": []},
            "plaetze": [{**s, "nr": 1, "von": 0, "bis": 50, "quelle": "kamera.mov", "ab_s": 4.0, "originalton": True},
                        {**s, "nr": 2, "von": 50, "bis": 100, "quelle": "gopro.mp4", "ab_s": 3.0},
                        {**s, "nr": 3, "von": 100, "bis": 150, "quelle": "kamera.mov", "ab_s": 1.0, "originalton": True},
                        {**s, "nr": 4, "von": 150, "bis": 200, "quelle": "gopro.mp4", "ab_s": 7.0}]}
    p = Projekt(o)
    clips = [SimpleNamespace(name=n, pfad=o / n, info=fff.sonde(o / n)) for n in ("kamera.mov", "gopro.mp4")]
    return p, plan, clips


def _otio(p, name="schnitt_v001"):
    return otio.adapters.read_from_file(str(p.eigen / "export" / f"{name}.otio"))


def _xml(p, name="schnitt_v001"):
    return ET.parse(p.eigen / "export" / f"{name}.xml").getroot()


def _bild(tl):
    return [c for c in tl.tracks[0] if isinstance(c, otio.schema.Clip)]


def test_otio_zaehlt_ab_dem_timecode_der_kamera(dreh):
    timeline.exportiere(*dreh)
    tl = _otio(dreh[0])
    a, b = _bild(tl)[:2]
    assert a.source_range.start_time.to_timecode() == "14:23:14:00" and a.source_range.start_time.rate == 25
    assert a.media_reference.available_range.start_time.to_timecode() == TC
    assert a.media_reference.available_range.contains(a.source_range) and a.media_reference.target_url == str(dreh[0].wurzel / "kamera.mov")
    assert b.source_range.start_time.value == timeline.bildnummer("01:02:03;04", 29.97) + 90 and b.media_reference.available_range.contains(b.source_range)
    assert [c.name for c in _bild(tl)] == ["kamera.mov", "gopro.mp4"] * 2


def test_edl_zaehlt_ab_dem_timecode_der_kamera(dreh):
    timeline.exportiere(*dreh)
    z = [x for x in (dreh[0].eigen / "export" / "schnitt_v001.edl").read_text().splitlines() if x[:3].isdigit()]
    assert z[0].split()[4:] == ["14:23:14:00", "14:23:16:00", "00:00:00:00", "00:00:02:00"]
    assert z[1].split()[4].startswith("01:02:06:")


def test_xml_zaehlt_ab_dateianfang_und_nennt_den_timecode(dreh):
    timeline.exportiere(*dreh)
    x = _xml(dreh[0])
    clips = x.findall("./sequence/media/video/track/clipitem")
    assert [(c.findtext("start"), c.findtext("end"), c.findtext("in"), c.findtext("out")) for c in clips][:2] == [("0", "50", "100", "150"), ("50", "100", "75", "125")]
    datei = clips[0].find("file")
    assert datei.findtext("timecode/string") == TC and datei.findtext("pathurl").startswith("file:///") and "%26" in datei.findtext("pathurl") or "&" in datei.findtext("pathurl")
    assert clips[1].findtext("file/rate/ntsc") == "TRUE" and clips[1].findtext("file/timecode/displayformat") == "DF"
    assert clips[2].find("file").get("id") == datei.get("id") and len(clips[2].find("file")) == 0
    assert clips[0].findtext("comments/mastercomment1") == "gesucht: <Hände> & mehr"


def test_bild_fuellt_den_rahmen(dreh):
    p, plan, clips = dreh
    plan["groesse"], plan["format"] = [1080, 1920], "9:16"
    plan["plaetze"][1]["ausschnitt"] = 0.0          # linker Rand soll zu sehen sein, das Bild rückt also nach rechts
    timeline.exportiere(p, plan, clips)
    werte = []
    for c in _xml(p).findall("./sequence/media/video/track/clipitem")[:2]:
        e = {q.findtext("parameterid"): q for q in c.findall("filter/effect/parameter")}
        werte.append((float(e["scale"].findtext("value")), float(e["center"].findtext("value/horiz")), float(e["center"].findtext("value/vert"))))
    assert werte[0] == (pytest.approx(533.3333), 0, 0)
    assert werte[1] == (800, pytest.approx((320 * 8 - 1080) / 2 / 320, abs=1e-4), 0)


def test_zeitlupe_und_blende_kommen_mit(dreh):
    p, plan, clips = dreh
    plan["plaetze"][0]["effekt"] = "zeitlupe"
    plan["plaetze"][2]["uebergang"] = "weich"
    timeline.exportiere(p, plan, clips)
    tl = _otio(p)
    assert _bild(tl)[0].effects[0].time_scalar == .5
    k = [c for c in tl.tracks[0] if isinstance(c, otio.schema.Transition)]
    assert len(k) == 1 and k[0].in_offset.value == 0 and k[0].out_offset.value == 10
    x = _xml(p).findall("./sequence/media/video/track/*")
    assert [e.tag for e in x] == ["clipitem", "clipitem", "transitionitem", "clipitem", "clipitem"]
    lupe = {q.findtext("parameterid"): q.findtext("value") for f in x[0].findall("filter/effect") if f.findtext("effectid") == "timeremap" for q in f.findall("parameter")}
    assert lupe["speed"] == "50" and x[0].findtext("in") == "200" and x[0].findtext("out") == "250"
    assert (x[1].findtext("end"), x[3].findtext("start"), x[2].findtext("start"), x[2].findtext("end")) == ("-1", "-1", "100", "110")
    assert int(x[1].findtext("out")) - int(x[1].findtext("in")) == 60          # läuft unter der Blende weiter
    edl = (p.eigen / "export" / "schnitt_v001.edl").read_text()
    assert "M2   AX       012.5                14:23:14:00" in edl
    z = next(x for x in edl.splitlines() if x.startswith("001")).split()
    assert z[4:6] == ["14:23:14:00", "14:23:16:00"]          # so liest es Resolve: Quelle so lang wie auf der Timeline, das Tempo steht in M2
    for endung in ("otio", "xml", "edl"):
        assert timeline.laengen(p.eigen / "export" / f"schnitt_v001.{endung}", 25) == [(0, 50), (50, 50), (100, 50), (150, 50)], endung


def test_ton_kommt_mit_links_und_rechts(dreh):
    p, plan, clips = dreh
    timeline.exportiere(p, plan, clips)
    tl = _otio(p)
    spuren = {t.metadata["monk"]["name"]: t for t in tl.tracks if t.kind == "Audio"}
    assert set(spuren) == {"Originalton", "Musik"}
    ton = [c for c in spuren["Originalton"] if isinstance(c, otio.schema.Clip)]
    assert [c.range_in_parent().start_time.rescaled_to(25).value for c in ton] == [0, 100]
    x = _xml(p).findall("./sequence/media/audio/track")
    assert [t.findtext("clipitem/sourcetrack/trackindex") for t in x] == ["1", "2", "1"]          # Kamera stereo, Lied mono
    ids = {c.get("id") for c in x[0].findall("clipitem")[:1] + x[1].findall("clipitem")[:1]}
    assert {k.text for k in x[0].find("clipitem").findall("link/linkclipref")} == ids and len(ids) == 2


def test_ton_laeuft_ueber_den_schnitt(dreh):
    p, plan, clips = dreh
    plan["auftrag"]["tonschnitt"] = "J"
    timeline.exportiere(p, plan, clips)
    tl = _otio(p)
    t = next(t for t in tl.tracks if t.kind == "Audio")
    c = [c for c in t if isinstance(c, otio.schema.Clip)][1]
    assert c.range_in_parent().start_time.rescaled_to(25).value in (87, 88) and c.source_range.start_time.to_timecode() in ("14:23:10:12", "14:23:10:13")


def test_marke_wo_handarbeit_noetig_ist(dreh):
    p, plan, clips = dreh
    s = plan["plaetze"]
    s[0]["effekt"], s[1]["uebergang"], s[2]["filter"] = "rampe", "wischen", [["sepia", 1]]
    timeline.exportiere(p, plan, clips)
    assert [(m.findtext("in"), m.findtext("comment")) for m in _xml(p).findall("./sequence/marker")] == [("0", "Tempo-Rampe"), ("50", "Übergang davor: Wischblende, hier vorläufig eine weiche Blende"), ("100", "Look: sepia")]
    tl = _otio(p)
    assert [bool(c.markers) for c in _bild(tl)] == [True, True, True, False]


def test_fehlende_datei_bricht_nichts_ab(dreh):
    dreh[2][0].pfad.unlink()
    assert len(timeline.exportiere(*dreh)) == 3


def test_jeder_uebergang_steht_an_seiner_stelle(dreh):
    p, plan, clips = dreh
    plan["plaetze"][1]["uebergang"], plan["plaetze"][3]["uebergang"] = "schwarz", "uhr"
    timeline.exportiere(p, plan, clips)
    tl = _otio(p)
    k = [c for c in tl.tracks[0] if isinstance(c, otio.schema.Transition)]
    assert [x.out_offset.value for x in k] == [15, 15]
    x = _xml(p).findall("./sequence/media/video/track/transitionitem")
    assert [(t.findtext("start"), t.findtext("end"), t.findtext("effect/startratio"), t.findtext("effect/endratio")) for t in x] == [("50", "65", "0", "1"), ("150", "165", "0", "1")]
    assert [m.findtext("comment") for m in _xml(p).findall("./sequence/marker")] == [f"Übergang davor: {n}, hier vorläufig eine weiche Blende" for n in ("Schwarzblende", "Uhrblende")]
    for endung in ("otio", "xml"):
        assert timeline.laengen(p.eigen / "export" / f"schnitt_v001.{endung}", 25) == [(0, 50), (50, 50), (100, 50), (150, 50)], endung


def test_titel_und_namen_kommen_mit(dreh):
    """Als kleine durchsichtige Filme auf eigenen Spuren: So sehen sie überall aus wie im fertigen Video"""
    p, plan, clips = dreh
    plan["auftrag"].update(titel="Unser Tag", abspann="Danke")
    plan["plaetze"][0]["name"] = ["Muster", "Werkstatt"]            # steht gleichzeitig mit dem Titel da
    timeline.exportiere(p, plan, clips)
    tl = _otio(p)
    spuren = [t for t in tl.tracks if t.kind == "Video"]
    schrift = [c for t in spuren[1:] for c in t if isinstance(c, otio.schema.Clip)]
    assert len(spuren) == 3 and sorted(c.name for c in schrift) == ["Danke", "Muster, Werkstatt", "Unser Tag"]
    danke = next(c for c in schrift if c.name == "Danke")
    ende = danke.range_in_parent().end_time_exclusive().rescaled_to(25).value
    assert 190 <= ende <= 200 and danke.media_reference.available_range.duration >= danke.source_range.duration
    x = _xml(p).findall("./sequence/media/video/track")
    assert len(x) == 3 and {c.findtext("name") for t in x[1:] for c in t.findall("clipitem")} == {"Danke", "Muster, Werkstatt", "Unser Tag"}
    assert not _xml(p).findall("./sequence/marker")
    datei = danke.media_reference.target_url
    roh = fff.ffmpeg("-ss", 1, "-i", datei, "-frames:v", 1, "-vf", "scale=192:108", "-f", "rawvideo", "-pix_fmt", "rgba", "-", roh=True)
    b = np.frombuffer(roh, np.uint8).reshape(108, 192, 4)
    assert b[:5, :, 3].max() == 0 and b[40:70, 60:130, 3].max() > 200 and b[40:70, 60:130, 0].max() > 180           # außen durchsichtig, in der Mitte helle Schrift
    alt = {f.name: f.stat().st_mtime_ns for f in (p.eigen / "export" / "titel").iterdir()}
    plan["version"] = 2
    timeline.exportiere(p, plan, clips)
    assert alt == {f.name: f.stat().st_mtime_ns for f in (p.eigen / "export" / "titel").iterdir()} and len(alt) == 3           # nicht noch einmal gerechnet
    from monk import aufraeumen
    assert aufraeumen._titelfilme(p, set()) == [] and len(aufraeumen._titelfilme(p, set((p.eigen / "export").glob("schnitt_v*")))) == 3
    for endung in ("otio", "xml"):          # „monk lerne“ zählt weiter nur die Szenen
        assert len(timeline.laengen(p.eigen / "export" / f"schnitt_v002.{endung}", 25)) == 4


def test_vorschau_rechnet_keine_titel_sondern_setzt_marken(dreh):
    p, plan, clips = dreh
    plan["auftrag"].update(titel="Unser Tag", abspann="Danke")
    plan["plaetze"][1]["name"] = ["Muster", ""]
    timeline.exportiere(p, plan, clips, titel=False)
    assert not (p.eigen / "export" / "titel").exists() and len(_xml(p).findall("./sequence/media/video/track")) == 1
    assert [(m.findtext("in"), m.findtext("comment")) for m in _xml(p).findall("./sequence/marker")] == [("0", "Titel: Unser Tag"), ("50", "Name im Bild: Muster"), ("150", "Abspann: Danke")]


def test_halb_geschriebener_titelfilm_wird_nie_benutzt(dreh, monkeypatch):
    """Bricht das Ablegen ab, etwa weil die Platte voll ist, darf der halbe Film nicht beim nächsten Mal als fertig gelten"""
    from pathlib import Path

    from monk import aufraeumen
    p, plan, clips = dreh
    plan["auftrag"].update(titel="Unser Tag")
    echt = timeline.shutil.move

    def halb(von, nach):
        Path(nach).write_bytes(Path(von).read_bytes()[:500])
        raise OSError("voll")
    monkeypatch.setattr(timeline.shutil, "move", halb)
    with pytest.raises(OSError):
        timeline.exportiere(p, plan, clips)
    monkeypatch.setattr(timeline.shutil, "move", echt)
    timeline.exportiere(p, plan, clips)
    liegt = list((p.eigen / "export" / "titel").iterdir())
    reste = aufraeumen._titelfilme(p, set())
    gut = [f for f in liegt if f not in reste]
    assert len(gut) == 1 and gut[0].stat().st_size > 500 and all(f.name.startswith("tmp_") for f in reste)
