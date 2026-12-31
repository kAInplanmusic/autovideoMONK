"""Aufräumen: Platz schaffen, ohne je ein Original oder etwas Teures still zu verlieren."""
import json
import os
import sys
import time

import pytest
from hilfen import plan_von

from monk import MonkFehler, app as ap, cli
from monk.projekt import Projekt, sperre

H = "0123456789abcdef01234567"          # so heißen monks Dateien im Zwischenspeicher
PLAN = {"fps": 25, "bilder": 50, "format": "16:9", "groesse": [640, 360], "auftrag": {"szenen": []}, "musik": {},
        "plaetze": [{"nr": 1, "von": 0, "bis": 50, "quelle": "a.mp4", "ab_s": 0.0}]}


def lege(pfad, inhalt=b"x" * 1000, alt_s=0):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(inhalt)
    if alt_s:
        os.utime(pfad, (time.time() - alt_s,) * 2)
    return pfad


def fassung(o, nr, video=("_vorschau.mp4",), plan=None, **mehr):
    e, v = o / "autovideomonk", f"v{nr:03}"
    lege(e / "plaene" / f"plan_{v}.json", json.dumps({**PLAN, "version": nr, **mehr}).encode() if plan is None else plan)
    for x in video:
        lege(e / "fertig" / f"Dreh_{v}{x}")
    lege(e / "boegen" / f"schnitt_{v}.jpg"), lege(e / "berichte" / f"bericht_{v}.json")
    lege(e / "export" / f"schnitt_{v}.otio"), lege(e / "export" / f"schnitt_{v}.xml"), lege(e / "export" / f"schnitt_{v}.edl")


@pytest.fixture
def dreh(tmp_path):
    """Projekt mit allem, was monk ablegt, aber ohne echte Videos: das geht schnell."""
    o = tmp_path / "Dreh"
    for n in ("a.mp4", "Fotos/b.jpg", "lied.mp3", "KI_bild_01.png", "KI_Sprecher_01.mp3"):
        lege(o / n, b"Original " + n.encode())
    e = o / "autovideomonk"
    for n in (f"cache/szenen/{H}.mkv", "cache/bau/ton.wav", "cache/bau/liste.txt", f"cache/spiel/{H}.mp4", f"cache/spiel/{H}_1.50.jpg", f"cache/spiel/{H}/1.jpg",
              f"cache/sicht/{H[:20]}_1.0.npz", f"cache/sicht/{H[:20]}_gesicht.npz", f"cache/musik_{H[:16]}.json", "cache/laengen.json", f"cache/fotos/{H[:20]}_25.mp4", f"cache/fotos/{H[:20]}_25.json"):
        lege(e / n)
    for n in ("beschreibung.json", "gesprochen.json", "erzeugt.json", "gespraech.json", "material.json"):
        lege(e / n, b"{}")
    return o


def inhalt(o):
    return {str(f.relative_to(o)): f.read_bytes() for f in sorted(o.rglob("*")) if f.is_file() and not f.is_symlink() and f.name != ".sperre"}


def raeume(o, *a):
    return cli.main(["aufraeumen", str(o), *a])


def eigen(o, art):
    return sorted(f.name for f in (o / "autovideomonk" / art).glob("*"))


# --- Erst zeigen, dann löschen --------------------------------------------------------
def test_ohne_ja_wird_nur_gezeigt(dreh, capsys):
    vorher = inhalt(dreh)
    assert raeume(dreh) == 0
    t = capsys.readouterr().out
    assert inhalt(dreh) == vorher
    assert "Zusammen" in t and "--ja" in t and "Gelöscht ist noch nichts" in t


@pytest.mark.parametrize("antwort,weg", [("ja", True), ("J", True), ("", False), ("nein", False), ("vielleicht", False), (EOFError, False)])
def test_im_terminal_wird_gefragt(dreh, antwort, weg, monkeypatch, capsys):
    def frage(_):
        if antwort is EOFError:
            raise EOFError
        return antwort
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", frage)
    vorher = inhalt(dreh)
    assert raeume(dreh) == 0
    assert (inhalt(dreh) != vorher) == weg
    assert ("Nichts gelöscht" in capsys.readouterr().out) != weg


def test_nichts_da(tmp_path, capsys):
    lege(tmp_path / "Leer" / "a.mp4")
    assert raeume(tmp_path / "Leer", "--ja") == 0
    assert "nichts aufzuräumen" in capsys.readouterr().out


# --- Was geht und was bleibt ----------------------------------------------------------
def test_vorgabe_loescht_nur_schnell_ersetzbares(dreh, capsys):
    fassung(dreh, 1)
    vorher = inhalt(dreh)
    assert raeume(dreh, "--ja") == 0
    weg = set(vorher) - set(inhalt(dreh))
    assert weg == {f"autovideomonk/cache/{x}" for x in (f"szenen/{H}.mkv", "bau/ton.wav", "bau/liste.txt", f"spiel/{H}.mp4", f"spiel/{H}_1.50.jpg", f"spiel/{H}/1.jpg")}
    assert not (dreh / "autovideomonk" / "cache" / "spiel" / H).exists()
    assert "--alles" in capsys.readouterr().out


def test_alles_laesst_beschreibungen_mitschriften_und_fassungen_stehen(dreh, capsys):
    fassung(dreh, 1)
    vorher = inhalt(dreh)
    assert raeume(dreh, "--alles", "--ja") == 0
    nachher = inhalt(dreh)
    assert not [f for f in (dreh / "autovideomonk" / "cache").rglob("*") if f.is_file()]
    assert set(vorher) - set(nachher) == {k for k in vorher if k.startswith("autovideomonk/cache/")}
    assert "Beschreibungen und Mitschriften" in capsys.readouterr().out


def test_foto_mit_beschreibung_bleibt(dreh):
    """Die Beschreibung hängt an der Änderungszeit des Foto-Clips. Neu gerechnet würde sie nicht mehr gefunden und müsste neu bezahlt werden."""
    from monk.material import _schluessel
    e = dreh / "autovideomonk"
    f = lege(e / "cache" / "fotos" / f"{'f' * 20}_25.mp4")
    lege(f.with_suffix(".json"), b"{}")
    lege(e / "beschreibung.json", json.dumps({_schluessel(f): {"text": "Ein Hund"}}).encode())
    assert raeume(dreh, "--alles", "--ja") == 0
    assert eigen(dreh, "cache/fotos") == [f"{'f' * 20}_25.json", f"{'f' * 20}_25.mp4"]
    lege(e / "beschreibung.json", b"{kaputt")            # dann lieber nichts wegwerfen
    assert raeume(dreh, "--alles", "--ja") == 0
    assert len(eigen(dreh, "cache/fotos")) == 2


def test_reste_nur_wenn_sie_wirklich_alt_sind(dreh):
    """Die Handyseite rechnet und empfängt ohne Sperre: Was gerade entsteht, bleibt."""
    e, tag = dreh / "autovideomonk", 86400
    neu = [e / "cache" / "spiel" / f"tmp_{H}.mp4", e / "hochladen" / f"{H}.teil", e / "hochladen" / f"{H}.json"]
    alt = [e / "cache" / "spiel" / "tmp_ab.jpg", e / "hochladen" / f"{'a' * 24}.teil", e / "hochladen" / f"{'a' * 24}.json", e / "musik" / f"folge_{H[:12]}.f32", e / "plaene" / "plan_v009.json.tmp"]
    for f in neu:
        lege(f)
    for f in alt:
        lege(f, alt_s=20 * tag)
    lege(e / "hochladen" / f"{H}.json", alt_s=20 * tag)          # gehört zu einem laufenden Upload
    assert raeume(dreh, "--ja") == 0
    assert all(f.exists() for f in neu) and not any(f.exists() for f in alt)


def test_musikmischung_nur_ohne_fassung(dreh):
    m = dreh / "autovideomonk" / "musik"
    for x in ("a" * 12, "b" * 12):
        lege(m / f"folge_{x}.flac"), lege(m / f"folge_{x}.json", b"{}")
    fassung(dreh, 1, musik={"datei": f"autovideomonk/musik/folge_{'a' * 12}.flac"}), fassung(dreh, 2, musik={"datei": f"autovideomonk/musik/folge_{'b' * 12}.flac"})
    assert raeume(dreh, "--alles", "--ja") == 0 and len(eigen(dreh, "musik")) == 4
    fassung(dreh, 3, plan=b"{kaputt")            # wer weiß, was darin stand
    assert raeume(dreh, "--fassung", "1", "--ja") == 0 and len(eigen(dreh, "musik")) == 4
    assert raeume(dreh, "--fassung", "3", "--ja") == 0
    assert eigen(dreh, "musik") == [f"folge_{'b' * 12}.flac", f"folge_{'b' * 12}.json"]


# --- Fassungen ------------------------------------------------------------------------
def test_einzelne_fassungen(dreh, capsys):
    for n in range(1, 5):
        fassung(dreh, n, video=("_vorschau.mp4", ".mp4", ".srt", "_prores.mov", "_archiv.mkv"))
    lege(dreh / "autovideomonk" / "boegen" / "messbild_v002_1.5s.png")
    lege(dreh / "autovideomonk" / "fertig" / "Dreh_v002_v003.mp4")              # gehört zu 3
    vorher = inhalt(dreh)
    assert raeume(dreh, "--fassung", "2", "4", "--ja") == 0
    weg = set(vorher) - set(inhalt(dreh))
    assert len(weg) == 2 * 11 + 1 and all("_v002" in x or "_v004" in x for x in weg) and "autovideomonk/fertig/Dreh_v002_v003.mp4" not in weg
    t = capsys.readouterr().out
    assert "Fassung 2" in t and "Dreh_v002.mp4" in t and "voller Größe" in t
    assert [x.name for x in Projekt(dreh).plaene()] == ["plan_v001.json", "plan_v003.json"]
    assert raeume(dreh, "--fassung", "1", "2", "--ja") == 2             # 2 gibt es nicht mehr: dann auch 1 nicht anfassen
    assert "Fassung 2 gibt es nicht" in capsys.readouterr().err and len(Projekt(dreh).plaene()) == 2


def test_nur_die_letzten_behalten(dreh, capsys):
    for n in range(1, 6):
        fassung(dreh, n)
    assert raeume(dreh, "--behalte", "2", "--ja") == 0
    assert eigen(dreh, "plaene") == ["plan_v004.json", "plan_v005.json"]
    assert (dreh / "autovideomonk" / "cache" / "szenen" / f"{H}.mkv").exists()              # nur Fassungen waren gemeint
    assert raeume(dreh, "--behalte", "2", "--ja") == 0 and "nichts aufzuräumen" in capsys.readouterr().out
    assert raeume(dreh, "--behalte", "0", "--ja") == 2 and "mindestens 1" in capsys.readouterr().err
    assert len(eigen(dreh, "plaene")) == 2


def test_behalten_zaehlt_nur_brauchbare(dreh):
    """Was kaputt ist oder nie ein Video bekam, zählt nicht mit. Sonst bliebe nur Unbrauchbares übrig."""
    fassung(dreh, 1), fassung(dreh, 2), fassung(dreh, 3, plan=b"{kaputt"), fassung(dreh, 4, video=())
    assert raeume(dreh, "--behalte", "1", "--ja") == 0
    assert eigen(dreh, "plaene") == ["plan_v002.json", "plan_v003.json", "plan_v004.json"]


def test_letzte_brauchbare_nur_ausdruecklich(dreh, capsys):
    fassung(dreh, 1), fassung(dreh, 2, plan=b"{kaputt")
    vorher = inhalt(dreh)
    assert raeume(dreh, "--fassung", "1", "--ja") == 2
    assert inhalt(dreh) == vorher and "--auch-letzte" in capsys.readouterr().err
    assert raeume(dreh, "--fassung", "1", "2", "--auch-letzte", "--ja") == 0
    assert not eigen(dreh, "plaene") and not eigen(dreh, "fertig")


def test_geloeschte_nummern_kommen_nie_wieder(dreh):
    for n in (1, 2, 3):
        fassung(dreh, n)
    raeume(dreh, "--fassung", "2", "3", "--ja")
    p = Projekt(dreh)
    assert p.naechste_nummer() == 4 and p.plan_speichern(dict(PLAN)).name == "plan_v004.json"
    assert raeume(dreh, "--fassung", "1", "4", "--auch-letzte", "--ja") == 0
    assert not p.plaene() and p.naechste_nummer() == 5
    lege(p.eigen / "geloescht.json", b"[kaputt")          # darf nichts aufhalten
    assert p.naechste_nummer() == 1


def test_abbruch_mittendrin_laesst_den_plan_stehen(dreh, monkeypatch, capsys):
    """Der Plan geht zuletzt, und erst nach der gemerkten Nummer. So lässt sich alles wiederholen."""
    from monk import aufraeumen as au
    fassung(dreh, 1), fassung(dreh, 2)
    echt = au._weg

    def klemmt(p, f):
        if f.suffix == ".otio":
            raise PermissionError(13, "nein")
        return echt(p, f)
    monkeypatch.setattr(au, "_weg", klemmt)
    assert raeume(dreh, "--fassung", "2", "--ja") == 2
    assert "ließ sich nicht löschen" in capsys.readouterr().err and eigen(dreh, "plaene") == ["plan_v001.json", "plan_v002.json"]
    monkeypatch.setattr(au, "_weg", echt)
    assert raeume(dreh, "--fassung", "2", "--ja") == 0 and eigen(dreh, "plaene") == ["plan_v001.json"]


# --- Originale ------------------------------------------------------------------------
def test_verknuepfungen_fuehren_nie_zu_originalen(dreh, tmp_path, capsys):
    e, fremd = dreh / "autovideomonk", tmp_path / "Urlaub"
    for n in (f"{H}.mkv", f"{H}.mp4", "tmp_urlaub.mp4", "Dreh_v002.mp4", "liste.txt"):
        lege(fremd / n, b"Original")
    import shutil
    shutil.rmtree(e / "cache" / "szenen")
    (e / "cache" / "szenen").symlink_to(fremd)                      # ganzer Ordner anderswo
    (e / "fertig").symlink_to(fremd)
    (e / "cache" / "spiel" / ("b" * 24)).symlink_to(fremd)
    (e / "cache" / "spiel" / f"{'c' * 24}.mp4").symlink_to(dreh / "a.mp4")            # einzelne Datei
    (e / ".sperre").symlink_to(dreh / "lied.mp3")
    fassung(dreh, 1, video=()), fassung(dreh, 2, video=()), fassung(dreh, 3, video=())
    vorher, original = inhalt(fremd), (dreh / "a.mp4").read_bytes()
    assert raeume(dreh, "--alles", "--fassung", "2", "--auch-letzte", "--ja") == 0
    assert inhalt(fremd) == vorher and (dreh / "a.mp4").read_bytes() == original and (dreh / "lied.mp3").read_bytes() == b"Original lied.mp3"
    assert (e / "cache" / "szenen").is_symlink() and "Verknüpfung" in capsys.readouterr().out


def test_eigener_ordner_als_verknuepfung(dreh, tmp_path, capsys):
    (dreh / "autovideomonk").rename(tmp_path / "woanders")
    lege(tmp_path / "woanders" / "fertig" / "tmp_urlaub.mp4")
    (dreh / "autovideomonk").symlink_to(tmp_path / "woanders")
    vorher = inhalt(tmp_path / "woanders")
    assert raeume(dreh, "--alles", "--ja") == 2
    assert inhalt(tmp_path / "woanders") == vorher and "Verknüpfung" in capsys.readouterr().err


def test_boese_plaene_und_fremde_dateien(dreh):
    e = dreh / "autovideomonk"
    boese = {"version": "../../a", "musik": {"datei": "../../a.mp4"}, "plaetze": [{"quelle": "../a.mp4"}], "auftrag": {"lut": "/etc/passwd"}}
    fassung(dreh, 1), fassung(dreh, 2, plan=json.dumps(boese).encode()), fassung(dreh, 3, plan=b"[]"), fassung(dreh, 4, musik="quatsch", plaetze=7)
    eigenes = [lege(e / n, b"von Hand") for n in ("cache/szenen/Urlaub.mp4", "cache/bau/KI_film_01.mp4", f"cache/spiel/KI_{H}.mp4", "fertig/KI_film_v002.mp4", "fertig/Notiz_v002.txt", "export/korrigiert.otio", "sonstiges.mp4")]
    original = {k: v for k, v in inhalt(dreh).items() if not k.startswith("autovideomonk/")}
    assert raeume(dreh, "--alles", "--fassung", "2", "3", "4", "--ja") == 0
    assert {k: v for k, v in inhalt(dreh).items() if not k.startswith("autovideomonk/")} == original
    assert all(f.exists() for f in eigenes) and eigen(dreh, "plaene") == ["plan_v001.json"]


def test_weg_loescht_nichts_ausserhalb(dreh):
    from monk import aufraeumen as au
    p = Projekt(dreh)
    for f in (dreh / "a.mp4", p.eigen / ".." / "a.mp4", p.eigen / "cache" / ".." / ".." / "a.mp4", p.eigen):
        with pytest.raises(MonkFehler):
            au._weg(p, f)
    assert (dreh / "a.mp4").exists() and p.eigen.is_dir()


def test_gesperrter_ordner_bleibt_unberuehrt(dreh, capsys):
    vorher = inhalt(dreh)
    with sperre(dreh):
        assert raeume(dreh, "--ja") == 2
    assert inhalt(dreh) == vorher and "gerade schon" in capsys.readouterr().err


# --- Danach geht alles weiter ---------------------------------------------------------
def test_mit_echten_videos_geht_es_danach_weiter(ordner, monkeypatch):
    from monk import material, musik
    o = str(ordner)
    assert cli.main(["mach", o, "6 Sekunden", "--vorschau"]) == 0
    assert cli.main(["aendere", o, "Titel Neubau", "--vorschau"]) == 0
    assert cli.main(["aendere", o, "Titel Altbau", "--vorschau"]) == 0
    original = {f: f.read_bytes() for f in ordner.rglob("*") if f.is_file() and "autovideomonk" not in f.parts}
    assert raeume(ordner, "--ja") == 0 and raeume(ordner, "--fassung", "2", "--ja") == 0
    assert {f: f.read_bytes() for f in original} == original
    p = Projekt(ordner)
    # Handyseite: Liste, Vergleich mit der vorigen Fassung, gelöschte Fassung
    assert [f["nr"] for f in ap.projekt_stand("x", p)["fassungen"]] == [1, 3]
    assert ap.fassung_stand("x", p, 3)["vorher"] == 1
    with pytest.raises(MonkFehler, match="Vorhanden: 1, 3"):
        p.plan_laden(2)
    # Gespräch: "zurück" springt über die Lücke
    from monk.gespraech import Ende, Gespraech
    worte, gesagt = iter(["ja", "zurück", "zurück"]), []

    def ein(_):
        try:
            return next(worte)
        except StopIteration:
            raise Ende
    Gespraech(o, True, ein=ein, aus=lambda t="": gesagt.append(t), oeffne=lambda v: None, knoepfe=True).starte()
    t = "\n".join(gesagt)
    assert "mit Fassung 1 weiter" in t and "keine frühere Fassung" in t
    # Neu rechnen geht ohne neues Sichten und ohne neue Musikanalyse
    for m, n in ((material, "_sichte"), (musik, "lade")):
        monkeypatch.setattr(m, n, lambda *a, **k: pytest.fail("Teures wurde neu gerechnet"))
    raeume(ordner, "--fassung", "3", "--ja")
    assert cli.main(["render", o, "--vorschau"]) in (0, 3)
    assert plan_von(ordner)["version"] == 4
