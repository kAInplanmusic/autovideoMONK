"""Etappe 3 aus TODO.md: Varianten im Gespräch, gleiche Nummer für die volle Größe, Regelvorschlag im Gespräch"""
import json
import os
import subprocess
import time
from types import SimpleNamespace

import pytest
from hilfen import ff, plan_von
from test_gespraech import ohne_bildschirm, spiele  # noqa: F401

from monk import MonkFehler, app, cli, gedaechtnis as gd, kopien, material, rendern, sichten as si, varianten, wissen, wortlaut
from monk.ff import sonde
from monk.projekt import Projekt


# --- 3.4 Die volle Größe behält die Nummer der Vorschau ------------------------------------------------
def test_volle_groesse_behaelt_die_nummer(ordner, capsys):
    assert not cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"])
    p, plan = Projekt(ordner), plan_von(ordner)
    fertig = lambda n: sorted("_vorschau" in f.name for f in p.fertige(n))
    assert not cli.main(["render", str(ordner), "--ziel", "schnell"])
    assert len(p.plaene()) == 1 and fertig(1) == [False, True]
    assert plan_von(ordner)["plaetze"] == plan["plaetze"]
    f = app.projekt_stand("x", p)["fassungen"]
    assert len(f) == 1 and f[0]["vorschau"] and len(f[0]["fertig"]) == 1 and f[0]["von"] is None
    assert not cli.main(["render", str(ordner), "--ziel", "klein"])           # eine zweite Ausgabe derselben Fassung
    assert len(p.plaene()) == 1 and fertig(1) == [False, False, True]
    assert not cli.main(["render", str(ordner), "--ziel", "klein"])           # überschrieben wird nie
    assert len(p.plaene()) == 2 and fertig(1) == [False, False, True] and fertig(2) == [False]


def test_bearbeitete_timeline_wird_nie_ueberschrieben(ordner):
    assert not cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"])
    t = ordner / "autovideomonk" / "export" / "schnitt_v001.xml"
    t.write_text("von Hand", encoding="utf-8")
    os.utime(t, (time.time() + 60, time.time() + 60))
    assert not cli.main(["render", str(ordner), "--ziel", "schnell"])
    assert t.read_text(encoding="utf-8") == "von Hand" and len(Projekt(ordner).plaene()) == 2


def test_fehler_beim_rechnen_laesst_die_fassung_heil(ordner, monkeypatch):
    assert not cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"])
    f = ordner / "autovideomonk" / "plaene" / "plan_v001.json"
    vorher = f.read_bytes()

    def kaputt(*a, **k):
        raise MonkFehler("Platte voll")
    monkeypatch.setattr(rendern, "rendere", kaputt)
    assert cli.main(["render", str(ordner), "--aufloesung", "4k"]) == 2
    assert f.read_bytes() == vorher and len(Projekt(ordner).plaene()) == 1


# --- 3.3 Varianten im Gespräch und am Handy ------------------------------------------------------------
@pytest.mark.parametrize("satz, anzahl, rest", [
    ("Zeig mir drei Varianten", 3, ""), ("drei Varianten", 3, ""), ("mach mal 2 Varianten bitte", 2, ""), ("mehrere Varianten zur Auswahl", 3, ""), ("show me 4 variants", 4, ""),
    ("Reel, 8 Sekunden, zeig mir drei Varianten", 3, "Reel, 8 Sekunden"), ("zehn Varianten", 4, ""), ("ich möchte verschiedene Varianten sehen", 3, ""),
    ("Titel weg und zeig mir zwei Varianten", 2, "Titel weg")])
def test_varianten_verstehen(satz, anzahl, rest):
    assert varianten.gemeint(satz) == (anzahl, rest)


@pytest.mark.parametrize("satz", ["Variante 2", "die Variante mit Musik", "nimm die zweite Variante", "keine Varianten", "Reel, 8 Sekunden", "Titel „Drei Varianten“"])
def test_keine_varianten_gemeint(satz):
    assert varianten.gemeint(satz) is None


def test_varianten_im_gespraech(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "Reel, 6 Sekunden, am Anfang rot, am Ende blau, Titel \"Hallo\", zeig mir zwei Varianten"),
        ("dazwischen", "los"),
        ("Welche gefällt dir.*ruhig", "die ruhige"),
        ("Was soll anders", "Titel weg"),
        ("Was soll anders", "fertig"),
        ("voller Größe", "4"),
        ("Note", ""),
    ])
    p = Projekt(ordner)
    assert [p.plan_laden(n)["variante"]["nr"] for n in (1, 2, 3)] == [1, 2, 2] and p.plan_laden(2)["auftrag"]["titel"] == "Hallo"
    assert "Fassung 1" in t and "Fassung 2" in t and "Gemerkt: Von 2 Varianten ist es „ruhig“" in t.replace("\n", " ")
    assert len(p.plaene()) == 3 and [f for f in p.fertige(3) if "_vorschau" not in f.name]


def test_varianten_nach_der_vorschau_und_keine_wahl(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "Reel, 6 Sekunden, am Anfang rot, am Ende blau"),
        ("dazwischen", "los"),
        ("Was soll anders", "zeig mir zwei Varianten"),
        ("Welche gefällt dir", ""),
        ("Was soll anders", "ende"),
    ])
    assert len(Projekt(ordner).plaene()) == 3 and "Fassung 2" in t


def test_varianten_sind_ein_knopf(ordner, monkeypatch):
    from monk.gespraech import Ende, Gespraech
    fragen, gezeigt, rest = [], [], ["Reel, 6 Sekunden, am Anfang rot, am Ende blau, schnell, ohne Titel", "", "", "drei Varianten", "1"]

    def ein(_):
        fragen.append(json.loads(json.dumps(g.angebot)))
        while rest:
            if any(k[1] == "drei Varianten" for k in g.angebot["knoepfe"]) and "drei Varianten" in rest:
                del rest[:rest.index("drei Varianten")]
            return rest.pop(0)
        raise Ende
    g = Gespraech(str(ordner), True, True, ein=ein, aus=lambda t="": None, oeffne=lambda v: gezeigt.append(g.version), knoepfe=True)
    g.starte()
    assert any(["Drei Varianten zum Aussuchen", "drei Varianten"] in f["knoepfe"] for f in fragen)
    assert gezeigt[:3] == [1, 2, 3] and any(len(f["knoepfe"]) == 3 and "ruhig" in str(f["knoepfe"]) for f in fragen)


# --- 3.7 Regelvorschlag im Gespräch ---------------------------------------------------------------------
@pytest.mark.parametrize("antwort", ["ja", "nein"])
def test_zweimal_dieselbe_kritik_fragt_nach_einer_regel(ordner, antwort):
    assert not cli.main(["mach", str(ordner), "Reel, 6 Sekunden", "--vorschau", "--ohne-bildmodell"])
    e = plan_von(ordner)["erfahrung"]
    with gd.offen() as g:           # dieselbe Kritik bei einem früheren Video derselben Art
        gd.bewerte(g, "frueher", {"version": 1, "erfahrung": e}, 2, "zu schnell")
    t = spiele(str(ordner), [("weiterarbeiten", "ja"), ("Was soll anders", "fertig"), ("voller Größe", "4"), ("Note", "2, zu schnell"), ("Künftig immer", antwort)])
    assert "monk gedaechtnis" not in t
    assert len(gd.lade()["regeln"]) == (antwort == "ja")


# --- 3.6 Untertitel verbessern --------------------------------------------------------------------------
@pytest.mark.parametrize("satz, texte, rest", [
    ("im Untertitel monk statt Mong", [["Mong", "monk"]], ""),
    ("Titel weg, im Untertitel statt Mong monk", [["Mong", "monk"]], "Titel weg"),
    ("in den Untertiteln „guten Tag“ durch „gute Tat“ ersetzen, Musik leiser", [["guten Tag", "gute Tat"]], "Musik leiser"),
    ("im Untertitel heißt es monk, nicht Mong", [["Mong", "monk"]], ""),
    ("im Untertitel nicht Mong, sondern monk", [["Mong", "monk"]], ""),
    ("ersetze Mong durch monk in den Untertiteln", [["Mong", "monk"]], ""),
    ("Untertitel 3: Heute zeige ich, wie das geht.", [["3", "Heute zeige ich, wie das geht."]], ""),
    ("hochkant, Untertitel 12 soll heißen: Warum nicht?", [["12", "Warum nicht?"]], "hochkant"),
])
def test_untertitel_wunsch(satz, texte, rest):
    assert wortlaut.trenne(satz) == (texte, rest)


@pytest.mark.parametrize("satz", ["mit Untertiteln", "Untertitel weg", "Untertitel Wort für Wort", "statt Szene 3 die Drehbank", "Untertitel hochkant", "Szene 3 austauschen", "Titel statt Untertitel", "30 Sekunden mit Untertiteln"])
def test_kein_untertitel_wunsch(satz):
    assert wortlaut.trenne(satz) == ([], satz)


WORTE = [[1.0, 1.3, "Der"], [1.3, 1.6, "Mong"], [1.6, 2.0, "schneidet,"], [2.0, 2.4, "ähm"], [2.4, 2.9, "Videos."], [4.0, 4.5, "Mongs"], [4.5, 5.0, "Mong!"]]


def _film(ab=0.0, sek=6, worte=True, **au):
    z = {"von": 1.0, "bis": 5.0, "text": " ".join(w[2] for w in WORTE)} | ({"worte": WORTE} if worte else {})
    return ({"fps": 25, "bilder": sek * 25, "groesse": [1080, 1920], "auftrag": {"untertitel": True, **au}, "plaetze": [{"von": 0, "bis": sek * 25, "quelle": "a", "ab_s": ab, "originalton": True}]},
            [SimpleNamespace(name="a", gesprochen=[z])])


def _text(plan, clips):
    return [z[2].replace("\n", " ") for z in wissen.untertitel(plan, clips)]


@pytest.mark.parametrize("worte", [True, False])
def test_untertitel_berichtigen(worte):
    plan, clips = _film(worte=worte)
    vorher = _text(plan, clips)
    assert wortlaut.verbessere(plan, wissen.untertitel(plan, clips), [["mong", "alte monk"], ["Frosch", "x"]]) == ["„Frosch“ steht in keinem Untertitel."]
    t = " ".join(_text(plan, clips))
    assert "Der alte monk schneidet," in t and "Mongs" in t and t.endswith("alte monk!") and WORTE[1][2] == "Mong"
    zeilen = wissen.untertitel(plan, clips)
    neu = zeilen[0][2].replace("\n", " ").replace("Der", "Unser lieber").replace("schneidet,", "schneidet gern")
    wortlaut.verbessere(plan, zeilen, [["1", neu]])
    t = " ".join(_text(plan, clips))
    assert t.startswith("Unser lieber alte monk schneidet gern") and t.endswith("alte monk!")
    json.dumps(plan)
    plan["plaetze"][0]["ab_s"] = 1.25           # anderer Schnitt: Es bleibt berichtigt
    assert "lieber alte monk schneidet gern" in " ".join(_text(plan, clips)) or "alte monk schneidet gern" in " ".join(_text(plan, clips))
    assert vorher != _text(plan, clips)


def test_untertitel_weg_dazu_und_im_drehbuch():
    plan, clips = _film()
    n = len(wissen.untertitel(plan, clips))
    wortlaut.verbessere(plan, wissen.untertitel(plan, clips), [[str(n), ""]])
    assert len(wissen.untertitel(plan, clips)) == n - 1
    wortlaut.verbessere(plan, wissen.untertitel(plan, clips), [["1", "Ja: " + _text(plan, clips)[0] + " Immer."]])
    t = _text(plan, clips)[0]
    assert t.startswith("Ja: Der Mong") and "Immer." in " ".join(_text(plan, clips))
    plan, _ = _film(drehbuch=[[0, 3, "Vier Farben sind genug."], [3, 6, "Mehr braucht keiner."]])
    wortlaut.verbessere(plan, wissen.untertitel(plan, []), [["1", "Fünf Farben sind genug."], ["keiner", "niemand"]])
    assert " ".join(_text(plan, [])) == "Fünf Farben sind genug. Mehr braucht niemand."


def test_untertitel_ohne_untertitel_und_falsche_nummer():
    plan, clips = _film(untertitel=False)
    with pytest.raises(MonkFehler, match="noch keine Untertitel"):
        wortlaut.verbessere(plan, [], [["1", "x"]])
    plan, clips = _film()
    with pytest.raises(MonkFehler, match="Untertitel 99 gibt es nicht"):
        wortlaut.verbessere(plan, wissen.untertitel(plan, clips), [["99", "x"]])


def _alles(p, nr):
    return " ".join(z[2] for z in wortlaut.karten(p, p.plan_laden(nr)))


def test_untertitel_im_ganzen_weg(ordner, capsys):
    for v in list(ordner.rglob("*.mp4")):
        v.unlink()
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=8", "-f", "lavfi", "-i", "sine=300:d=8", "-c:v", "libx264", "-g", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", ordner / "rede.mp4")
    assert not cli.main(["mach", str(ordner), "4 Sekunden, Originalton, mit Untertiteln", "--vorschau", "--ohne-bildmodell"])
    p, plan = Projekt(ordner), plan_von(ordner)
    d = {material._schluessel(f): {"datei": p.rel(f), "stellen": [{"von": 0.0, "bis": 60.0, "text": " ".join(["Mong schneidet Videos"] * 30)}]} for f in p.videos()}
    (p.eigen / "gesprochen.json").write_text(json.dumps(d))
    capsys.readouterr()
    assert not cli.main(["untertitel", str(ordner)]) and "Mong" in capsys.readouterr().out
    assert not cli.main(["aendere", str(ordner), "im Untertitel monk statt Mong", "--vorschau", "--ohne-bildmodell"])
    assert "Untertitel berichtigt" in capsys.readouterr().out
    assert plan_von(ordner)["plaetze"] == plan["plaetze"] and "Mong" not in _alles(p, 2)
    u = app.fassung_stand("x", p, 2)["untertitel"]
    assert u and u[0]["nr"] == 1 and "monk" in " ".join(x["text"] for x in u)
    tat, satz = app.handlung({"was": "untertitel", "fassung": 2, "texte": [{"nr": 1, "text": " Neu hier "}]})
    assert tat["texte"] == [["1", "Neu hier"]] and "Neu hier" in satz
    assert not cli.main(["aendere", str(ordner), "9:16", "--untertitel", "1", "Neu hier", "--vorschau", "--ohne-bildmodell"])       # neu gebaut, die Berichtigungen bleiben
    au = plan_von(ordner)["auftrag"]
    assert len(au["wortlaut"]) >= 2 and "Mong" not in _alles(p, 3)
    assert not cli.main(["render", str(ordner), "--ziel", "schnell"])
    assert "Mong" not in (t := next((p.eigen / "fertig").glob("*_v003*.srt")).read_text()) and "monk" in t


@pytest.mark.parametrize("texte", [None, [], ["x"], [{"nr": 1}], [{"nr": "a", "text": "x"}], [{"nr": 1, "text": "x" * 301}]])
def test_untertitel_von_der_seite_werden_geprueft(texte):
    with pytest.raises(app.Nein):
        app.handlung({"was": "untertitel", "fassung": 1, "texte": texte})


# --- 3.2 Kleine Kopien für die Vorschau bei 4K -----------------------------------------------------------
def _zahlen(ziel, breite=2560, hoehe=1440, fps=25, dauer=4, mehr=()):
    """Jedes Bild hat eine eigene Helligkeit, daran lässt es sich erkennen"""
    ff("-f", "lavfi", "-i", f"color=black:s={breite}x{hoehe}:r={fps}:d={dauer},format=yuv420p,geq=lum='16+mod(37*N\\,200)':cb=128:cr=128", *mehr, "-c:v", "libx264", "-preset", "ultrafast", "-g", 50, ziel)


def _hell(datei):
    import numpy as np
    roh = subprocess.run(["ffmpeg", "-v", "error", "-i", str(datei), "-vf", "scale=8:8:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(roh, np.uint8).reshape(-1, 64).mean(1).round()


@pytest.mark.parametrize("versatz", [0, 1.4])
def test_kleine_kopie_zeigt_dieselben_bilder(tmp_path, versatz):
    o = tmp_path / "Dreh"
    o.mkdir()
    _zahlen(o / "a.mov" if not versatz else o / "a.mkv", mehr=["-output_ts_offset", versatz] if versatz else [])
    p = Projekt(o)
    f = p.videos()[0]
    c = SimpleNamespace(name=f.name, pfad=f, info=sonde(f))
    assert kopien.offen(p) == [f] and kopien.fuer(p, c) is c
    platz = {"von": 0, "bis": 30, "nr": 1, "quelle": c.name, "ab_s": 1.52, "uebergang": "schnitt"}
    plan = {"fps": 25, "bilder": 60, "groesse": [1920, 1080], "auftrag": {}, "plaetze": [platz, {**platz, "von": 30, "bis": 60, "nr": 2, "ab_s": .4, "uebergang": "blende"}]}
    vorher = []
    for i in (0, 1):
        z = rendern._szene(p, {c.name: c}, plan, i, 640, 360, True)
        vorher.append(_hell(z))
        z.unlink()
    k = kopien.mache(p, f)
    assert not kopien.offen(p) and sonde(k)["hoehe"] == 720 and not list(k.parent.glob("tmp_*")) and not list(k.parent.glob("*.versuch"))
    assert kopien.fuer(p, c).pfad == k and c.pfad == f
    gelesen = []
    echt = rendern._rechne_szene
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rendern, "_rechne_szene", lambda ein, *a: (gelesen.append(ein), echt(ein, *a)))
        for i in (0, 1):
            z = rendern._szene(p, {c.name: c}, plan, i, 640, 360, True)
            neu = _hell(z)
            assert len(neu) == len(vorher[i]) == 30 and abs(neu - vorher[i]).max() < 12, (neu, vorher[i])
            z.unlink()
        assert all(k in x and f not in x for x in gelesen)
        gelesen.clear()
        rendern._szene(p, {c.name: c}, plan, 0, 1920, 1080, False)          # das fertige Video nimmt immer das Original
        assert f in gelesen[0] and k not in gelesen[0]
        k.write_bytes(b"kaputt" * 100)
        rendern._szene(p, {c.name: c}, plan, 0, 640, 360, True).unlink()


def test_kleine_kopie_nur_wo_es_lohnt_und_nicht_ewig(tmp_path, monkeypatch):
    o = tmp_path / "Dreh"
    o.mkdir()
    _zahlen(o / "klein.mp4", 1920, 1080, dauer=1)
    _zahlen(o / "gross.mp4", dauer=1)
    p = Projekt(o)
    assert [f.name for f in kopien.offen(p)] == ["gross.mp4"]

    def kaputt(*a, **k):
        raise MonkFehler("geht nicht")
    monkeypatch.setattr(kopien, "ffmpeg", kaputt)
    for _ in range(kopien.VERSUCHE):
        with pytest.raises(MonkFehler):
            kopien.mache(p, o / "gross.mp4")
    assert not kopien.offen(p)


# --- 3.5 Morgens liegt eine Vorschau bereit --------------------------------------------------------------
def test_erste_vorschau_beim_ansehen(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(si, "FRISCH", -1)
    h = tmp_path / "Projekte"
    for name in ("Neu", "Alt"):
        (h / name).mkdir(parents=True)
        for f in ("red", "blue"):
            ff("-f", "lavfi", "-i", f"testsrc2=s=320x180:r=25:d=5,drawbox=c={f}:t=fill:w=160", "-c:v", "libx264", "-preset", "ultrafast", h / name / f"{f}.mp4")
    _zahlen(h / "Neu" / "gross.mp4", dauer=2)
    assert not cli.main(["mach", str(h / "Alt"), "3 Sekunden", "--vorschau", "--ohne-bildmodell"])
    capfd.readouterr()
    assert not cli.main(["sichten", str(h), "--vorschau", "--wunsch", "3 Sekunden, hochkant", "--ohne-bildmodell"])
    aus = capfd.readouterr().out
    neu = Projekt(h / "Neu")
    assert "Neu: 3 von 3 fertig angesehen. Eine erste Vorschau liegt bereit. 1 kleine Kopie" in aus, aus
    assert neu.plan_laden()["format"] == "9:16" and [f.name.endswith("_vorschau.mp4") for f in neu.fertige(1)] == [True]
    assert len(Projekt(h / "Alt").plaene()) == 1 and not kopien.offen(neu)
    assert not cli.main(["sichten", str(h), "--vorschau", "--ohne-bildmodell"]) and "Nichts Neues" in capfd.readouterr().out


def test_ohne_wunsch_wird_nichts_geschnitten_und_scheitern_wartet(tmp_path, monkeypatch, capfd):
    p = Projekt(tmp_path)
    (tmp_path / "a.mp4").write_bytes(b"x")
    assert si.braucht_vorschau(p)

    def kaputt(a):
        raise MonkFehler("Zu wenig Material.")
    monkeypatch.setattr(cli, "lies_befehl", lambda argv: SimpleNamespace(f=kaputt))
    si._baue_vorschau(p, "", True)
    assert "Zu wenig Material" in capfd.readouterr().out and not si.braucht_vorschau(p)
    os.utime(si._vorschau_zettel(p), (time.time() - 90000,) * 2)
    assert si.braucht_vorschau(p)


def test_vorschau_von_selbst_nur_auf_wunsch(tmp_path, monkeypatch, capsys):
    rufe = []
    monkeypatch.setattr(si.aktuell, "stelle_uhr", lambda name, an, was, befehl, *a: rufe.append(befehl))
    monkeypatch.setattr(si, "einstellungsdatei", lambda: tmp_path / "c" / "e.json")
    (tmp_path / "P").mkdir()
    assert not cli.main(["sichten", str(tmp_path / "P"), "--automatisch", "an"])
    assert "--vorschau" not in rufe[-1] and "Vorschau" not in capsys.readouterr().out
    assert not cli.main(["sichten", str(tmp_path / "P"), "--automatisch", "an", "--vorschau", "--wunsch", "hochkant"])
    assert rufe[-1][-3:] == ["--vorschau", "--wunsch", "hochkant"] and "erste Vorschau" in capsys.readouterr().out
    cli.main(["sichten", "--stand"])
    assert "erste Vorschau: „hochkant“" in capsys.readouterr().out
