"""Das Gespräch mit schlampigen Antworten. Gerendert wird nicht, geprüft wird der Plan und was monk dazu sagt."""
import json
import re

import pytest
from test_gespraech import folge, ohne_bildschirm, spiele as _spiele  # noqa: F401
from hilfen import ff, klick, plan_von

from monk import MonkFehler, bau, cli, gedaechtnis as gd
from monk.projekt import Projekt


@pytest.fixture(autouse=True)
def nur_plan(monkeypatch):
    """Statt zu rendern: Plan prüfen, speichern, leere Videodatei hinlegen."""
    def fertig(p, clips, plan, vorschau, *a, **k):
        from monk.plan import pruefe
        assert not pruefe(plan, clips)
        p.plan_speichern(plan)
        p.pfad("fertig", f"x_v{plan['version']:03}{'_vorschau' if vorschau else ''}.mp4").write_bytes(b"x")
        for h in plan["hinweise"]:
            print(f"  Hinweis: {h}")
        return 0
    monkeypatch.setattr(bau, "fertig_rechnen", fertig)


def bilder_von(p):
    return [(s["quelle"], s["ab_s"]) for s in p["plaetze"]]


def spiele(ordner, antworten, **kw):
    """Wie in test_gespraech, aber Zeilenumbrüche im Gespräch sind egal"""
    return re.sub(r"\s+", " ", _spiele(ordner, [(m.replace(" ", r"\s+"), a) for m, a in antworten], **kw))


START = ("Was soll das Video", "Querformat, 20 Sekunden, am Anfang rot, am Ende blau, Titel Test, schnelle Schnitte")


def test_diktat_landet_nicht_im_video(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video", "ja also ich hätt gern so ein vidio für insta"),
        ("Wie lang", "fünfzehn"),
        ("als Erstes", "weiß net mach du mal"),
        ("aufhören", "brauch ich nicht"),
        ("dazwischen", "nix"),
        ("anfühlen", "9"), ("Eine 9 gibt es hier nicht", "ruhig"),
        ("Titel", "brauch ich nicht"),
        ("Passt das", "ja aber zwanzig sekunden"),
        ("20 Sekunden.*Jetzt richtig", "joa passt so"),
        ("Was soll anders", "ende"),
    ])
    a = plan_von(ordner)["auftrag"]
    assert a["szenen"] == [] and a["meiden"] == [] and a["titel"] is None and a["format"] == "9:16" and a["dauer_s"] == 20 and a["tempo"] == .65
    assert "Selbst entschieden:" in t and "alle Szenen" in t and "Alles gespeichert" in t


def test_rueckfrage_dreht_sich_nicht_im_kreis(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video", "Reel, 8 Sekunden, am Anfang Einhorn, am Ende Drache"),
        ("Einhorn.*nicht sicher", "ein Kobold"), ("Kobold.*nicht sicher", "ein Troll"),
        ("Troll.*finde ich nicht.*Drache.*nicht sicher", "brauch ich nicht"),
        ("als Erstes", "los"), ("Was soll anders", "ende"),
    ])
    assert plan_von(ordner)["auftrag"]["szenen"] == [] and "Alles gespeichert" in t


def test_aendern_nach_der_vorschau(ordner):
    t = spiele(str(ordner), [START, ("dazwischen", "los"),
                             ("Was soll anders", "super, aber Szene 2 austauschen"),
                             ("Fassung 2: Szene 2 ausgetauscht, die anderen \\d+ sind gleich", "mach es kürzer"),
                             ("Fassung 3: 15 Sekunden statt 20 Sekunden", "ok aber hochkant"),
                             ("Fassung 4: hochkant. Alle \\d+ Szenen sind gleich", "titel weg"),
                             ("Fassung 5: Titel weg. Alle \\d+ Szenen sind gleich", "Titel Neubau"),
                             ("Fassung 6: Titel „Neubau“", "in 4k"),
                             ("fertige Video wird 4K", "stand"),
                             ("15 Sekunden, hochkant, 4K.*Titel: Neubau", "ende")])
    p = [Projekt(ordner).plan_laden(i) for i in range(1, 7)]
    assert bilder_von(p[0])[1] != bilder_von(p[1])[1] and bilder_von(p[0])[2:] == bilder_von(p[1])[2:]
    # nichts Neues dazugemischt. Steht eine Szene jetzt länger, beginnt sie am Ende des Clips höchstens einen Augenblick früher
    assert p[2]["bilder"] == 15 * p[2]["fps"] and all(any(q == r and 0 <= u - t < .3 for r, u in bilder_von(p[1])) for q, t in bilder_von(p[2]))
    assert bilder_von(p[2])[0] == bilder_von(p[1])[0] and bilder_von(p[2])[-1] == bilder_von(p[1])[-1] and bilder_von(p[1])[1] in bilder_von(p[2])
    assert p[3]["format"] == "9:16" and p[3]["groesse"] == [1080, 1920] and bilder_von(p[3]) == bilder_von(p[2]) == bilder_von(p[5])
    assert p[4]["auftrag"]["titel"] is None and p[5]["auftrag"]["titel"] == "Neubau" and p[5]["auftrag"]["aufloesung"] == 2160 and p[5]["gesperrt"]
    assert "Alles gespeichert" in t


def test_getauschte_szene_kommt_beim_neubau_nicht_zurueck(ordner):
    cli.main(["mach", str(ordner), "12 Sekunden", "--vorschau"])
    raus = bilder_von(plan_von(ordner))[2]
    cli.main(["aendere", str(ordner), "Szene 3 austauschen", "--vorschau"])
    for w in ("20 Sekunden lang", "hochkant", "alles schneller"):
        assert cli.main(["aendere", str(ordner), w, "--vorschau"]) == 0
        assert raus not in bilder_von(plan_von(ordner)), w


def test_laenger_behaelt_alles_und_fuellt_auf(ordner, capsys):
    cli.main(["mach", str(ordner), "10 Sekunden, am Ende blau", "--vorschau"])
    a = plan_von(ordner)
    assert cli.main(["aendere", str(ordner), "10 Sekunden länger", "--vorschau"]) == 0
    b = plan_von(ordner)
    assert b["bilder"] == 2 * a["bilder"] and {q for q, _ in bilder_von(a)} <= {q for q, _ in bilder_von(b)} and "blau" in b["plaetze"][-1]["quelle"]
    assert re.search(r"20 Sekunden statt 10 Sekunden, \d+ statt \d+ Szenen, davon \d+ wie vorher und \d+ neu", capsys.readouterr().out)


def test_andere_musik(ordner, capsys):
    klick(ordner / "zweites lied.wav", 90)
    cli.main(["mach", str(ordner), "12 Sekunden", "--musik", "lied.wav", "--vorschau"])
    a = plan_von(ordner)
    assert cli.main(["aendere", str(ordner), "andere Musik", "--vorschau"]) == 0
    b = plan_von(ordner)
    assert a["musik"]["datei"] != b["musik"]["datei"] and a["bilder"] == b["bilder"] and "Musik " in capsys.readouterr().out
    assert cli.main(["aendere", str(ordner), "nimm den Song Hells Bells", "--vorschau"]) == 2
    assert "Hells Bells" in capsys.readouterr().err and plan_von(ordner)["version"] == b["version"]


def test_ohne_musik_und_zurueck_laesst_keinen_originalton_liegen(ordner, capsys):
    from monk import fassung
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=14", "-f", "lavfi", "-i", "sine=440:d=14", "-c:v", "libx264", "-preset", "ultrafast", ordner / "ton.mp4")
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    cli.main(["aendere", str(ordner), "ohne Musik", "--vorschau"])
    a = plan_von(ordner)["auftrag"]
    assert a["ohne_musik"] and a["originalton"]
    cli.main(["aendere", str(ordner), "Musik lied", "--vorschau"]), cli.main(["aendere", str(ordner), "mit dem Song lied", "--vorschau"])
    a = plan_von(ordner)["auftrag"]
    assert not a["ohne_musik"] and not a["originalton"]
    # behauptet wird nur, was in den Szenen steckt
    p = plan_von(ordner)
    q = json.loads(json.dumps(p))
    q["auftrag"]["originalton"] = True
    for s in p["plaetze"] + q["plaetze"]:
        s["originalton"] = False
    assert "Originalton" not in fassung.satz(p, q)


def test_eine_unklare_bitte_wird_genau_einmal_nachgefragt(ordner):
    t = spiele(str(ordner), [START, ("dazwischen", "los"),
                             ("Was soll anders", "mach es knuspriger, Szene 2 austauschen"),
                             ("Das habe ich nicht verstanden: „mach es knuspriger“. Meinst du „.*“ oder „.*“", "wie ein keks"),
                             ("Fassung 2: Szene 2 ausgetauscht", "mach es leiser"),
                             ("Was soll lauter oder leiser werden.*Meinst du „Musik leiser“ oder „Originalton leiser“", ""),
                             ("bleibt, wie es ist.*Was soll anders", "szene 2 schneller"),
                             ("gilt fürs ganze Video.*Meinst du", "zwei"),
                             ("Fassung 3: insgesamt schneller", "nicht schneller"), ("nicht verstanden", "egal"),
                             ("Was soll anders", "ende")])
    assert "Auch „wie ein keks“ verstehe ich nicht" in t


def test_nichts_zu_tun_baut_keine_neue_fassung(ordner, capsys):
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    for w, sagt in (("Titel weg", "schon so"), ("weniger Korn", "gar nicht eingeschaltet"), ("Szene 1 bitte nicht raus nehmen", "Szene 1 bleibt so"), ("8 Sekunden lang", "schon so")):
        capsys.readouterr()
        assert cli.main(["aendere", str(ordner), w, "--vorschau"]) == 0
        assert sagt in capsys.readouterr().out and plan_von(ordner)["version"] == 1, w
    assert plan_von(ordner)["plaetze"][0]["fest"]


def test_farben_staerker_schwaecher_weg(ordner):
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    filter_ = lambda w: (cli.main(["aendere", str(ordner), w, "--vorschau"]), dict(plan_von(ordner)["auftrag"]["filter"]))[1]
    assert filter_("schwarzweiß") == {"schwarzweiss": .5}
    assert filter_("mehr Korn") == {"schwarzweiss": .5, "korn": .5}
    assert filter_("weniger Korn") == {"schwarzweiss": .5, "korn": .25}
    assert filter_("das Schwarzweiß wieder weg") == {"korn": .25}
    assert filter_("ohne Filter") == {}


def test_szenen_tauschen_die_plaetze(ordner, capsys):
    cli.main(["mach", str(ordner), "12 Sekunden", "--vorschau"])
    a = bilder_von(plan_von(ordner))
    assert cli.main(["aendere", str(ordner), "tausch Szene 2 und 3", "--vorschau"]) == 0
    b = bilder_von(plan_von(ordner))
    assert [q for q, _ in b[1:3]] == [a[2][0], a[1][0]] and b[3:] == a[3:] and "Szene 2 und 3 getauscht" in capsys.readouterr().out


def test_abbruch_mitten_in_den_fragen_verliert_nichts(ordner):
    t = spiele(str(ordner), [("Was soll das Video", "Reel, am Anfang rot"), ("Wie lang", "dreisig sekunden"), ("aufhören", "ende")])
    assert "Alles gespeichert" in t
    d = json.loads((ordner / "autovideomonk" / "gespraech.json").read_text())
    assert d["auftrag"]["dauer_s"] == 30 and d["phase"] == "klaeren"
    spiele(str(ordner), [("mitten in den Fragen.*30 Sekunden, hochkant.*Anfang: rot.*Da weitermachen", "ja"), ("aufhören", "blau"), ("dazwischen", "los"), ("Was soll anders", "ende")])
    a = plan_von(ordner)["auftrag"]
    assert a["dauer_s"] == 30 and [s["suche"] for s in a["szenen"]] == ["rot", "blau"]


def test_ende_ohne_antwort_behauptet_nichts(ordner):
    t = spiele(str(ordner), [("Was soll das Video", "ende")])
    assert "gespeichert" not in t.lower() and not (ordner / "autovideomonk" / "gespraech.json").exists()


def test_nicht_gespeichert_wird_gesagt(ordner, monkeypatch):
    from monk import projekt

    def voll(pfad, daten):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(projekt, "schreibe_json", voll)
    t = spiele(str(ordner), [("Was soll das Video", "Reel, 10 Sekunden"), ("als Erstes", "ende")])
    assert "nicht gespeichert" in t and "Datenträger ist voll" in t and "Alles gespeichert" not in t


@pytest.mark.parametrize("inhalt", ["{halb", "[]", '{"schema": "x"}', '{"schema": "autovideomonk-gespraech/1", "phase": "klaeren", "auftrag": {"szenen": 5, "dauer_s": 20, "filter": null}, "schritt": "a"}'])
def test_kaputter_gespraechsstand_stoert_nicht(ordner, inhalt):
    (ordner / "autovideomonk").mkdir()
    (ordner / "autovideomonk" / "gespraech.json").write_text(inhalt)
    spiele(str(ordner), ([("Da weitermachen", "nein")] if "dauer_s" in inhalt else []) + [("Was soll das Video", "ende")])


def test_fehler_beim_bauen_beendet_das_gespraech_nicht(ordner, monkeypatch):
    echt, mal = cli.mach, []

    def mach(a):
        mal.append(1)
        if len(mal) == 1:
            raise MonkFehler("Die Musik ist kaputt.")
        return echt(a)
    monkeypatch.setattr(cli, "mach", mach)
    t = spiele(str(ordner), [START, ("dazwischen", "los"), ("Musik ist kaputt.*Passt das", "ja, aber 10 Sekunden"), ("10 Sekunden.*Jetzt richtig", ""), ("Was soll anders", "ende")])
    assert plan_von(ordner)["auftrag"]["dauer_s"] == 10 and "Antworten sind noch da" in t


def test_titel_die_wie_antworten_klingen(ordner):
    fragen = [("Was soll das Video", "Reel, 8 Sekunden, am Anfang rot, am Ende blau, schnelle Schnitte"), ("dazwischen", "egal")]
    for antworten, soll in (([("Titel", "Nicht ohne meine Maschine")], "Nicht ohne meine Maschine"), ([("Titel", "ja"), ("Wie lautet", "Neubau")], "Neubau"), ([("Titel", "'No Limits'")], "No Limits"),
                            ([("Titel", "der soll Sommerfest heißen")], "Sommerfest"), ([("Titel", "mach du mir da einen rein"), ("wirklich so im Bild", "nein")], None)):
        t = spiele(str(ordner), fragen + antworten + [("Passt das", "ende"), ]) if soll != "Nicht ohne meine Maschine" else spiele(str(ordner), fragen + antworten + [("Titel: Nicht ohne|wirklich so", "ja"), ("Passt das|Was soll anders", "ende")])
        d = json.loads((ordner / "autovideomonk" / "gespraech.json").read_text())
        assert d["auftrag"]["titel"] == soll, t
        (ordner / "autovideomonk" / "gespraech.json").unlink()


def test_musikfrage_versteht_nummer_alle_und_ohne(ordner):
    klick(ordner / "zweites.wav", 90)
    for antwort, soll in (("das zweite", ("zweites.wav", False)), ("alle", ("alle", False)), ("brauch ich nicht", (None, True)), ("erst zwei dann eins", ("zweites.wav + lied.wav", False)), ("egal", ("lied.wav", False))):
        spiele(str(ordner), [("Was soll das Video", "Reel, 8 Sekunden"), ("Welcher Song", antwort), ("als Erstes", "ende")])
        d = json.loads((ordner / "autovideomonk" / "gespraech.json").read_text())["auftrag"]
        assert (d["musik"], d["ohne_musik"]) == soll, antwort
        (ordner / "autovideomonk" / "gespraech.json").unlink()


def test_offene_wuensche_stehen_nach_der_vorschau_da(ordner):
    t = spiele(str(ordner), [("Was soll das Video", "Reel, 8 Sekunden, am Anfang Einhorn, am Ende blau, in HDR"), ("Einhorn.*nicht sicher", "Trotzdem versuchen"), ("dazwischen", "los"), ("Was soll anders", "ende")])
    assert "Offen geblieben:" in t and "„Einhorn“ ist nicht sicher im Material" in t and "„HDR“ kann ich so nicht umsetzen" in t


# --- Sprachmodell ---------------------------------------------------------------------
def test_aussetzer_und_klartext_beenden_das_freie_gespraech_nicht(ordner, monkeypatch):
    from monk.gespraech import Gespraech
    echt = Gespraech.__init__
    monkeypatch.setattr(Gespraech, "__init__", lambda s, *a, **k: (echt(s, *a, **k), setattr(s, "pause", 0))[0])
    gesehen = folge(monkeypatch, [OSError("429"), ValueError("Klartext"), {"sagen": "Wie lang?"}, {"sagen": "Ich baue.", "aktion": "vorschau", "setze": {"uebergang": ["weich"], "meiden": True, "szenen": 5}},
                                  {"sagen": "Mache ich 10 Sekunden draus.", "setze": {"dauer_s": 10}, "aktion": "vorschau"},
                                  {"sagen": "Schön.", "aktion": "note", "text": "3"}])
    t = spiele(str(ordner), [("Erzähl mir", "ein Reel über Farben, 8 Sekunden"), ("Wie lang", "acht sekunden"), ("Was meinst du", "mach zehn draus"), ("Fassung 2: 10 Sekunden statt 8 Sekunden", "Szene 3 ist gut, das Tempo ist super"),
                             ("Zahl von 1 bis 5", "ende")])
    assert "NUR mit dem JSON" in json.dumps(gesehen[2]) and plan_von(ordner)["bilder"] == 10 * plan_von(ordner)["fps"]
    assert not [b for b in gd.lade()["belege"] if b["quelle"] == "note"] and "antwortet gerade nicht" not in t


@pytest.mark.parametrize("d", [{"uebergang": ["weich"]}, {"meiden": True}, {"szenen": 5}, {"szenen": "Funken"}, {"filter": [[["x"], 1]]}, {"filter": {"a": 1}}, {"effekte": [{"name": ["x"]}]}, {"stil": ["vhs"]}, {"tempo": float("nan")},
                               {"dauer_s": float("inf")}, {"aufloesung": [4]}, {"titel": 5}, {"musik": {"a": 1}}, {"format": ["16:9"]}])
def test_falsche_typen_vom_sprachmodell(d):
    from monk import auftrag
    auftrag.pruefe(d)


def test_sprachmodell_verschluckt_nichts_eindeutiges(monkeypatch):
    from monk import auftrag
    folge(monkeypatch, [{}, {"meiden": "Gesichter, Autos", "dauer_s": 45}])
    a, wer = auftrag.verstehe("60 Sekunden, am Ende die Maschine", melde=lambda *_: None)
    assert wer == "Sprachmodell" and a["dauer_s"] == 60 and a["szenen"] == [{"wo": "ende", "suche": "Maschine"}]
    b, _ = auftrag.verstehe("60 Sekunden", melde=lambda *_: None)
    assert b["meiden"] == ["Gesichter", "Autos"] and b["dauer_s"] == 45
