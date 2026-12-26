"""Fehler aus der großen Durchsicht: erst nachgestellt, dann behoben."""
import json
import os
import time
import types

import pytest
from hilfen import ff

from monk import MonkFehler, bibliothek as bib, cli, eckdaten, ff as f, gedaechtnis as gd, material, plan as pl, router, urteil, wissen
from monk.projekt import Projekt, sperre


def clip(pfad, farbe, s=3):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    ff("-f", "lavfi", "-i", f"color={farbe}:s=320x180:r=25:d={s}", "-c:v", "libx264", "-preset", "ultrafast", pfad)


def zwillinge(o):
    """Zwei Karten, auf jeder ein C0001: Name, Größe und Zeit sind gleich, das Bild nicht."""
    a, b = o / "karte1" / "C0001.mp4", o / "karte2" / "C0001.mp4"
    clip(a, "red"), clip(b, "blue")
    n = max(a.stat().st_size, b.stat().st_size) + 100
    for x in (a, b):
        with open(x, "ab") as h:            # Zusatz am Ende stört das Abspielen nicht
            r = n - x.stat().st_size
            h.write(r.to_bytes(4, "big") + b"free" + bytes(r - 8))
        os.utime(x, (1.7e9, 1.7e9))
    assert a.stat().st_size == b.stat().st_size
    return a, b


farben = lambda clips: {c.name: "rot" if c.farbe.mean(0)[0] > c.farbe.mean(0)[2] else "blau" for c in clips}
RICHTIG = {"karte1/C0001.mp4": "rot", "karte2/C0001.mp4": "blau"}


# --- A4: Verwechslungen
def test_gleicher_name_gleiche_groesse_gleiche_zeit(tmp_path):
    zwillinge(tmp_path)
    for _ in range(2):
        assert farben(material.einlesen(Projekt(tmp_path), melde=lambda *x: None)[0]) == RICHTIG


def test_alter_speicher_gilt_nur_wenn_klar_ist_wozu(tmp_path):
    a, b = zwillinge(tmp_path)
    clip(tmp_path / "allein.mp4", "green")
    p = Projekt(tmp_path)
    material.einlesen(p, melde=lambda *x: None)
    sicht = p.eigen / "cache" / "sicht"
    neu = lambda q: next(sicht.glob(material._schluessel(q) + "_*"))
    neu(tmp_path / "allein.mp4").rename(sicht / f"{material._schluessel_frueher(tmp_path / 'allein.mp4')}_0.5.npz")
    neu(a).rename(sicht / f"{material._schluessel_frueher(a)}_0.5.npz")
    neu(b).unlink()
    gesagt = []
    clips, _ = material.einlesen(Projekt(tmp_path), melde=gesagt.append)
    assert {k: v for k, v in farben(clips).items() if k in RICHTIG} == RICHTIG
    assert len(gesagt) == 2 and not any("allein" in x for x in gesagt)


def test_beschreibung_aus_aelterer_version_bleibt(tmp_path):
    a, b = zwillinge(tmp_path)
    c = tmp_path / "c.mp4"
    clip(c, "green")
    p = Projekt(tmp_path)
    p.pfad("beschreibung.json").write_text(json.dumps({material._schluessel_frueher(q): {"text": q.parent.name, "stichworte": []} for q in (a, c)}))
    d = wissen._lies(p, "beschreibung.json")
    assert wissen.eintrag(p, d, c) and wissen.eintrag(p, d, a) is None and wissen.eintrag(p, d, b) is None


def test_foto_aus_aelterer_version_wird_nicht_neu_gerechnet(tmp_path):
    ff("-f", "lavfi", "-i", "testsrc2=s=400x300", "-frames:v", 1, tmp_path / "bild.jpg")
    p = Projekt(tmp_path)
    z = p.pfad("cache", "fotos", eckdaten.hashlib.sha1(eckdaten.frueher(tmp_path / "bild.jpg").encode()).hexdigest()[:20] + "_30.mp4")
    z.write_bytes(b"x")
    z.with_suffix(".json").write_text("{}")
    assert bib.foto_clip(p, tmp_path / "bild.jpg", 30)[0] == z


# --- B12: Eckdaten
def frisch(monkeypatch):
    """Wie ein neuer Programmstart"""
    monkeypatch.setattr(f, "_gemessen", {})
    monkeypatch.setattr(eckdaten, "_abdruecke", {})


def test_eckdaten_bleiben_ueber_den_programmstart(ordner, monkeypatch):
    erst = material.einlesen(Projekt(ordner), melde=lambda *x: None)[0]
    frisch(monkeypatch)
    monkeypatch.setattr(f, "_vermesse", lambda p: pytest.fail(f"neu gemessen: {p}"))
    dann = material.einlesen(Projekt(ordner), melde=lambda *x: None)[0]
    assert [c.info for c in erst] == [c.info for c in dann]


def test_eckdaten_gelten_nur_fuer_dieselbe_datei(ordner, monkeypatch):
    p = Projekt(ordner)
    material.einlesen(p, melde=lambda *x: None)
    v = p.videos()
    alt = v[0].stat()
    clip(v[0], "white", 5)
    os.utime(v[0], ns=(alt.st_atime_ns, alt.st_mtime_ns))
    frisch(monkeypatch)
    assert round({c.pfad: c for c in material.einlesen(p, melde=lambda *x: None)[0]}[v[0]].info["dauer"]) == 5
    frisch(monkeypatch)
    f.fassung.cache_clear()
    monkeypatch.setattr(f, "fassung", lambda: "ffmpeg version 99")
    gemessen, echt = [], f._vermesse
    monkeypatch.setattr(f, "_vermesse", lambda q: gemessen.append(q) or echt(q))
    material.einlesen(p, melde=lambda *x: None)
    assert set(gemessen) == set(v)              # ein neues FFmpeg kann vielleicht mehr


@pytest.mark.parametrize("inhalt", ["", "[]", '{"stand": 1}', '{"stand": [1, "x"], "dateien": {"a": 3}}'])
def test_kaputte_eckdaten_stoeren_nicht(ordner, inhalt):
    p = Projekt(ordner)
    p.pfad("cache", "eckdaten.json").write_text(inhalt)
    assert len(material.einlesen(p, melde=lambda *x: None)[0]) == 4


# --- B2: Lesen geht immer
def test_suche_und_zeig_gehen_neben_einem_anderen_lauf(ordner, capsys):
    with sperre(ordner):
        assert cli.main(["suche", str(ordner), "rot"]) == 2
        assert "noch nichts fertig gesichtet" in capsys.readouterr().err
    assert cli.main(["zeig", str(ordner)]) == 0
    capsys.readouterr()
    vorher = {x: x.stat().st_mtime_ns for x in (ordner / "autovideomonk").rglob("*") if x.name != ".sperre"}
    with sperre(ordner):
        for b in (["suche", str(ordner), "rot"], ["zeig", str(ordner)]):
            assert cli.main(b) == 0
            aus = capsys.readouterr()
            assert "rot" in aus.out and "arbeitet in diesem Ordner gerade" in aus.err
    assert vorher == {x: x.stat().st_mtime_ns for x in (ordner / "autovideomonk").rglob("*") if x.name != ".sperre"}


# --- B3: unerwartete Fehler
def test_unerwarteter_fehler_ist_ein_satz_und_steht_im_protokoll(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "cfg" / "e.env"))
    monkeypatch.setattr(cli, "doktor", lambda a: {}["fehlt"])
    assert cli.main(["doktor"]) == 2
    text = capsys.readouterr().err
    p = tmp_path / "cfg" / "fehler.log"
    assert "Traceback" not in text and str(p) in text and text.count("\n") == 1
    assert "KeyError" in p.read_text() and p.stat().st_mode & 0o077 == 0
    monkeypatch.setenv("MONK_DEBUG", "1")
    with pytest.raises(KeyError):
        cli.main(["doktor"])


# --- B1
def test_falscher_schluessel_beendet_die_versuche_sofort(monkeypatch):
    from monk import auftrag, gespraech
    n = []

    def nein(*a, **k):
        n.append(1)
        raise router.RouterFehler("Schlüssel falsch", 401, "invalid_api_key")
    monkeypatch.setattr(auftrag, "chat", nein)
    g = types.SimpleNamespace(pannen=0, frei=True, pause=0, sage=lambda *a: None)
    assert gespraech.Gespraech._frage_modell(g, []) is None and len(n) == 1 and not g.frei


# --- B4
def test_untertitelzeiten_haben_nie_60_sekunden():
    z = [(59.9996, 119.999, "a"), (3599.9999, 3600.5, "b"), (1.2345, 1.9999, "c")]
    s = wissen.srt(z)
    assert "00:01:00,000 --> 00:01:59,999" in s and "01:00:00,000 --> 01:00:00,500" in s and "00:00:01,23" in s and "00:00:02,000" in s
    a = wissen.ass(z, 1920, 1080)
    assert "0:01:00.00,0:02:00.00" in a and "1:00:00.00,1:00:00.50" in a and ":60" not in a


# --- B5
def test_handyseite_nimmt_die_tonspur_die_ffmpeg_lesen_kann(tmp_path, monkeypatch):
    from monk import app as ap
    ff("-f", "lavfi", "-i", "color=red:s=320x180:r=25:d=2", "-f", "lavfi", "-i", "anullsrc=d=2", "-f", "lavfi", "-i", "sine=d=2", "-map", 0, "-map", 1, "-map", 2, "-c:v", "libx264", "-c:a", "aac", tmp_path / "a.mp4")
    echt = f.lesbar
    nr = []

    def ohne_erste(s):
        if s.get("codec_type") == "audio":
            nr.append(1)
            return len(nr) > 1
        return echt(s)
    monkeypatch.setattr(f, "lesbar", ohne_erste)
    z = tmp_path / "aus" / "x.mp4"
    r = types.SimpleNamespace(stand={})
    ap.Rechner.rechne(r, z, tmp_path / "a.mp4")
    laut = f.ffmpeg("-i", z, "-af", "volumedetect", "-vn", "-f", "null", "-")
    assert float(laut.split("max_volume:")[1].split()[0]) > -30


# --- B6, C4
def test_einstellungen_gehen_ganz_auf_die_platte_und_folgen_einer_verknuepfung(tmp_path, monkeypatch):
    echt = tmp_path / "woanders" / "e.env"
    echt.parent.mkdir()
    echt.write_text("MONK_AUSGABE=klein\n")
    (tmp_path / "e.env").symlink_to(echt)
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e.env"))
    fest, fsync = [], os.fsync
    monkeypatch.setattr(os, "fsync", lambda n: fest.append(n) or fsync(n))
    router.speichere(MONK_APP_CODE="1")
    assert (tmp_path / "e.env").is_symlink() and "MONK_AUSGABE=klein" in echt.read_text() and "MONK_APP_CODE=1" in echt.read_text() and len(fest) == 1
    gd.speichere(gd.lade())
    assert len(fest) >= 3


# --- B7, A15
def test_leere_suche_und_falsches_datum(ordner, capsys):
    for text, soll in ((["  "], "Was soll ich suchen"), (["Hund", "am", "31.2."], "31.2. gibt es nicht")):
        assert cli.main(["suche", str(ordner), *text]) == 2
        assert soll in capsys.readouterr().err


# --- B8: nichts hängt ewig
@pytest.fixture
def haengt(tmp_path, monkeypatch):
    """Ein FFmpeg, das weder rechnet noch liest"""
    b = tmp_path / "bin"
    b.mkdir()
    for n in ("ffmpeg", "ffprobe"):
        (b / n).write_text("#!/bin/sh\nexec sleep 600\n")
        (b / n).chmod(0o755)
    monkeypatch.setenv("PATH", f"{b}:{os.environ['PATH']}")
    monkeypatch.setattr(f, "GEDULD", .5)
    return b


def test_haengende_datei_haelt_monk_nicht_an(tmp_path, haengt):
    (tmp_path / "a.mp4").write_bytes(b"x" * 500)
    t = time.monotonic()
    assert f.sonde(tmp_path / "a.mp4") is None and "antwortet nicht" in bib.grund(tmp_path / "a.mp4", None)
    for x in (f.ffmpeg, lambda *a: f.ffmpeg_mit_stand(lambda n: None, *a)):
        with pytest.raises(MonkFehler, match="antwortet nicht"):
            x("-i", "a.mp4")
    assert time.monotonic() - t < 15


def test_langsam_ist_kein_haenger(tmp_path, monkeypatch):
    monkeypatch.setattr(f, "GEDULD", 1)
    r = f.lauf(["sh", "-c", "i=0; while [ $i -lt 600000 ]; do i=$((i+1)); done; echo fertig"], text=True)
    assert r.stdout == "fertig\n"


# --- B9
def test_bremse_trifft_nur_das_geraet_das_sich_vertippt(web):
    zugang = web.app.zugang
    rein = lambda code, von: web("POST", "/api/anmelden", {"code": code}, X_Forwarded_For=von)[0]
    assert [rein("falsch", "100.64.0.7") for _ in range(6)] == [401] * 5 + [429]
    assert rein("falsch", "9.9.9.9, 100.64.0.7") == 429         # nur der letzte Eintrag kommt sicher von tailscale
    assert rein(zugang.code, "100.64.0.8") == 200 and rein(zugang.code, None) == 200


# --- B11
def test_zweiter_blick_nennt_den_weg(monkeypatch):
    monkeypatch.delenv("MONK_LLM_URL", raising=False)
    with pytest.raises(MonkFehler, match="monk ki --einrichten"):
        urteil.frage({}, "x.jpg")


# --- B13
def test_dateiname_mit_nummer_trifft_genau_diese_datei():
    namen = ["Clips/quer2", "quer1", "quer12", "GoPro 3", "GoPro 4", "DSC_0815", "drehbank_01", "C0001"]
    ja = lambda t: [n for n, x in zip(namen, pl.Auswahl._genau(t, namen)) if x]
    assert ja("quer1") == ["quer1"] and ja("die Datei quer2.mp4") == ["Clips/quer2"]
    assert ja("GoPro 3") == ["GoPro 3"] and ja("c0001") == ["C0001"] and ja("DSC_0815") == ["DSC_0815"]
    assert ja("Drehbank") == [] and ja("quer") == [] and ja("2 Hunde") == []


def test_fehlende_nummer_wird_gesagt(tmp_path):
    for n, x in (("quer1", "red"), ("quer2", "blue")):
        clip(tmp_path / f"{n}.mp4", x)
    clips, _ = material.einlesen(Projekt(tmp_path), melde=lambda *x: None)
    aw = pl.Auswahl(clips, None)
    assert aw.sicherheit("quer1") == 1 and aw.sicherheit("quer") == 1 and aw.sicherheit("quer9") == 0


def test_doktor_sagt_was_wirklich_geht(monkeypatch, capsys):
    from monk import cli, ff, router
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:9/v1")
    cli.main(["doktor"])
    t = capsys.readouterr().out
    assert "Version von FFmpeg" in t and "Grafikchip" in t and "Freier Platz" in t and "antwortet nicht" in t
    monkeypatch.setattr(router, "modelle", lambda *a, **k: [("x", False)] * 3)
    monkeypatch.setattr(ff, "fassung", lambda: "ffmpeg version 4.2.7-0ubuntu0.1 Copyright")
    assert cli.main(["doktor"]) == 1
    t = capsys.readouterr().out
    assert "3 Modelle bereit" in t and "mindestens 4.4" in t


def test_nur_plan_verschluckt_keine_hinweise(ordner, capsys):
    from monk import cli
    assert cli.main(["mach", str(ordner), "8 Sekunden, am Anfang ein Einhorn", "--nur-plan"]) == 0
    assert "Hinweis:" in (t := capsys.readouterr().out) and "Einhorn" in t.split("Hinweis:", 1)[1]


def test_clip_mit_nummer_wird_gefunden():
    """"clip 77": Das Wort Clip zählt sonst nicht als Bildinhalt, übrig blieb nur die Zahl"""
    from monk.plan import Auswahl
    g = lambda t: [n for n, ja in zip(namen, Auswahl._genau(t, namen)) if ja]
    namen = ["clip_7", "clip_77", "sub/clip 177", "Video77", "Auto 77", "77"]
    assert g("77") == ["clip_77", "Video77"] and g("clip_7") == ["clip_7"] and g("5") == []


def test_jedes_feld_ist_beschrieben():
    from monk import auftrag, schema
    assert set(auftrag.LEER) == schema.Auftrag.__required_keys__
    assert schema.abweichung({"auftrag": {"quatsch": 1}, "plaetze": [{"nr": 1, "neu": 2}], "x": 3}) == ["Auftrag: quatsch", "Plan: x", "Szene: neu"]


def test_unverstandene_saetze_werden_gesammelt(ordner, capsys, monkeypatch, tmp_path):
    from monk import auftrag, cli
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e" / "einstellungen.env"))
    assert cli.main(["saetze"]) == 0 and "alles verstanden" in capsys.readouterr().out
    cli.main(["mach", str(ordner), "8 Sekunden, Szene 2 raus", "--nur-plan"])
    for _ in range(2):
        assert cli.main(["aendere", str(ordner), "mach es knuspriger", "--vorschau"]) == 2
    assert auftrag.unverstanden() == ["Szene 2 raus", "mach es knuspriger"]
    f = tmp_path / "e" / "unverstanden.txt"
    assert f.stat().st_mode & 0o077 == 0 and not list(f.parent.glob(f"{f.name}.*"))         # keine Zwischendatei bleibt liegen
    capsys.readouterr()
    assert cli.main(["saetze", "--loeschen"]) == 0 and "2 Sätze" in capsys.readouterr().out and not f.exists()


@pytest.mark.parametrize("frage", [lambda f: "h264" in f.entpacker(), lambda f: f.kodierer("libx264"), lambda f: f.filter_da("scale"), lambda f: "fade" in f.xfades(), lambda f: f.option_da("scale", "w")])
def test_abgebrochene_auskunft_wird_nicht_gemerkt(frage, tmp_path, monkeypatch):
    """B14: Bricht FFmpeg unter Last mitten in der Liste ab, hieß es danach "h264 kann dieses FFmpeg nicht lesen", bis monk neu startete."""
    from monk import ff
    alle = (ff.entpacker, ff.kodierer, ff.filter_da, ff.xfades, ff.option_da)
    [x.cache_clear() for x in alle]
    try:
        with monkeypatch.context() as m:
            (tmp_path / "ffmpeg").write_text("#!/bin/sh\necho ' DEV.LS av1 AV1'\nkill -9 $$\n")
            (tmp_path / "ffmpeg").chmod(0o755)
            m.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
            with pytest.raises(MonkFehler, match="noch einmal"):
                frage(ff)
        assert frage(ff)
    finally:
        [x.cache_clear() for x in alle]


@pytest.mark.parametrize("argv,feld,text", [
    (["mach", "o", "--vorschau", "hochkant", "ruhig"], "auftrag", ["hochkant", "ruhig"]), (["mach", "o", "--vorschau", "--", "Nimm a.txt"], "auftrag", ["Nimm a.txt"]),
    (["mach", "o", "20 Sekunden", "--vorschau", "hochkant"], "auftrag", ["20 Sekunden", "hochkant"]), (["mach", "--vorschau", "--", "o", "kurz"], "auftrag", ["kurz"]),
    (["drehbuch", "o", "--text", "a.txt", "hochkant"], "wunsch", ["hochkant"]), (["aendere", "o", "--version", "2", "Szene 3 raus"], "wunsch", ["Szene 3 raus"]),
])
def test_freier_text_darf_ueberall_stehen(argv, feld, text):
    """Python 3.10 bis 3.12 nahm den Wunsch hinter --vorschau nicht an"""
    a = cli.lies_befehl(argv)
    assert a.ordner == "o" and getattr(a, feld) == text


def test_vertippte_option_faellt_auf(capsys):
    for argv in (["mach", "o", "--vorschua"], ["mach", "o", "--vorschau", "hochkant", "--quer"], ["render", "o", "--vorschau", "hochkant"], ["gibtsnicht"]):
        with pytest.raises(SystemExit):
            cli.lies_befehl(argv)
    capsys.readouterr()
