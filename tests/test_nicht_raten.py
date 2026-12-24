"""Sätze, bei denen monk still das Falsche tat (A5 bis A9 im TODO). Dazu Gegenproben, die sich nicht ändern dürfen."""
import json
import os

import pytest
from hilfen import plan_von
from test_zuhoeren import START, bilder_von, nur_plan, ohne_bildschirm, spiele  # noqa: F401

from monk import auftrag, cli, verstehen as vs


def aend(text, anzahl=None):
    return {k: v for k, v in vs.aenderung(text, (), anzahl).items() if v != vs.LEER.get(k) and k not in ("klar", "rat")}


def rat(text, anzahl=None):
    """Es wird nichts geändert, sondern genau einmal gefragt. Beide Vorschläge versteht monk selbst."""
    e = vs.aenderung(text, (), anzahl)
    assert len(e["offen"]) == 1 and not vs.verstanden(e), (text, aend(text, anzahl))
    grund, a, b = e["rat"][e["offen"][0]]
    assert a != b
    for x in (a, b):
        n = vs.aenderung(x, (), anzahl)
        assert x == "ein anderer Titel" or vs.verstanden(n) and not n["offen"], x
    return grund or "", a, b


def kern(text):
    a = auftrag.regeln(text)
    return {**{k: v for k, v in a.items() if v != auftrag.LEER[k]}, "szenen": [(s["wo"], s["suche"]) for s in a["szenen"]]}


# --- A5: Übergang nach getauschtem Clip ------------------------------------------------------
def test_uebergang_merkt_den_getauschten_vorgaenger(ordner):
    from monk import material, rendern
    from monk.projekt import Projekt
    cli.main(["mach", str(ordner), "12 Sekunden, am Anfang rot, am Ende blau, weiche Übergänge", "--vorschau"])
    p, plan = Projekt(ordner), plan_von(ordner)
    clips = {c.name: c for c in material.einlesen(p, None, lambda *_: None)[0]}
    i = next(i for i, s in enumerate(plan["plaetze"]) if i and s["uebergang"] == "weich" and plan["plaetze"][i - 1]["quelle"] != s["quelle"])
    name = lambda: rendern._szene(p, clips, plan, i, 320, 180, True, nur_name=True).name
    vor = clips[plan["plaetze"][i - 1]["quelle"]].pfad
    alt, zeit = name(), vor.stat().st_mtime_ns // 2_000_000_000 * 2_000_000_000
    os.utime(vor, ns=(zeit, zeit + 900_000_000))
    assert name() == alt                        # USB-Sticks runden auf zwei Sekunden
    inhalt = vor.read_bytes()
    vor.write_bytes(inhalt[:-1] + bytes([inhalt[-1] ^ 1]))
    os.utime(vor, ns=(zeit, zeit + 60_000_000_000))
    assert vor.stat().st_size == len(inhalt) and name() != alt


# --- A6: jede zweite Szene ---------------------------------------------------------------------
@pytest.mark.parametrize("text,soll", [
    ("jede zweite Szene raus", dict(raus=[2, 4, 6])),
    ("jede dritte Szene austauschen", dict(weg=[3, 6])),
    ("jede zweite raus", dict(raus=[2, 4, 6])),
    ("jede 2. Szene raus", dict(raus=[2, 4, 6])),
    ("jede 2te Szene raus", dict(raus=[2, 4, 6])),
    ("nimm jeden zweiten Clip raus", dict(raus=[2, 4, 6])),
    ("jedes dritte Bild austauschen", dict(weg=[3, 6])),
    ("tausche jede dritte Szene aus", dict(weg=[3, 6])),
    ("in jeder dritten Szene Zeitlupe", dict(effekt=[(3, "zeitlupe"), (6, "zeitlupe")])),
    ("jede dritte Szene schwarzweiß", dict(filter=[(3, "schwarzweiss", .5), (6, "schwarzweiss", .5)])),
    ("jede dritte Szene 1 Sekunde lang", dict(laengen=[(3, "auf", 1.0), (6, "auf", 1.0)])),
    ("statt jeder dritten Szene die Drehbank", dict(tausche=[(3, "Drehbank"), (6, "Drehbank")])),
    ("alle geraden Szenen raus", dict(raus=[2, 4, 6])),
    ("alle ungeraden Szenen raus", dict(raus=[1, 3, 5, 7])),
    ("jede fünfte Szene raus", dict(raus=[5])),
    ("jede zweite Szene raus und hochkant", dict(raus=[2, 4, 6], felder={"format": "9:16"})),
    ("jede zweite Szene raus, aber die Länge soll gleich bleiben", dict(weg=[2, 4, 6])),
    ("jede zweite Szene raus, aber Szene 4 behalten", dict(raus=[2, 6], behalten=[4])),
    ("jede zweite Szene raus, die letzte Szene behalten", dict(raus=[2, 4, 6], behalten=[-1])),
    ("jede zweite Szene raus außer Szene 4", dict(raus=[2, 6])),
    ("jede zweite Szene raus, aber Szene 4 nicht", dict(raus=[2, 6])),
    ("Szene 2 bis 6 raus außer 4", dict(raus=[2, 3, 5, 6])),
    # Gegenproben
    ("die zweite Szene raus", dict(raus=[2])),
    ("die zweite und die dritte Szene raus", dict(raus=[2, 3])),
    ("Szene 2, 4 und 6 raus", dict(raus=[2, 4, 6])),
    ("jede Szene 3 Sekunden lang", {"offen": ["jede Szene 3 Sekunden lang"]}),
])
def test_jede_zweite_szene_geht_bis_zum_ende(text, soll):
    if "offen" in soll:
        assert "raus" not in aend(text, 7)
    else:
        assert aend(text, 7) == soll


def test_jede_zweite_reicht_bis_zur_letzten_szene():
    assert aend("jede zweite Szene raus", 8) == dict(raus=[2, 4, 6, 8])
    assert aend("jede zweite Szene raus, die letzte Szene behalten", 8) == dict(raus=[2, 4, 6], behalten=[-1])


@pytest.mark.parametrize("text", ["jede zweite Szene raus", "jede dritte Szene austauschen", "in jeder zweiten Szene Zeitlupe"])
def test_ohne_video_werden_keine_nummern_erfunden(text):
    e = aend(text)
    assert list(e) == ["jede"] and vs.aenderung(text)["klar"] == [text]
    assert vs.aenderung(vs.aenderung(text)["klar"][0], (), 6)["offen"] == []        # der Satz geht so an den Befehl weiter


@pytest.mark.parametrize("text", ["nur jede zweite Szene behalten", "jede zweite Szene bleibt", "jede zweite und dritte Szene raus", "jede zweite Szene ab Szene 3 raus", "ab Szene 3 jede zweite raus", "jede zweite Szene ans Ende",
                                  "nach jeder zweiten Szene eine Schwarzblende", "jede zweite Szene mit Szene 1 tauschen", "jede letzte Szene raus", "Szene 3: jede zweite Szene raus", "das Auto in jeder zweiten Szene weg"])
@pytest.mark.parametrize("anzahl", [None, 4, 5, 9])
def test_halb_verstandenes_jede_wird_gefragt(text, anzahl):
    rat(text, anzahl)


def test_nur_jede_zweite_behalten_bietet_die_anderen_an():
    _, a, _ = rat("nur jede zweite Szene behalten", 7)
    assert aend(a, 7) == dict(raus=[1, 3, 5, 7])


def test_zu_wenige_szenen_werden_gesagt():
    grund, *_ = rat("jede fünfte Szene raus", 4)
    assert "nur 4 Szenen" in grund


def test_jede_zweite_szene_im_ganzen_weg(ordner, capsys):
    cli.main(["mach", str(ordner), "20 Sekunden, schnelle Schnitte", "--vorschau"])
    a = plan_von(ordner)
    assert len(a["plaetze"]) >= 5
    capsys.readouterr()
    assert cli.main(["aendere", str(ordner), "jede zweite Szene raus", "--vorschau"]) == 0
    b = plan_von(ordner)
    # durchs Nachrücken darf der Anfang einer Stelle wandern, die Reihenfolge der Clips aber nicht
    assert [q for q, _ in bilder_von(b)] == [q for q, _ in bilder_von(a)[::2]]
    assert "Szene 2, 4" in capsys.readouterr().out
    assert cli.main(["aendere", str(ordner), "jede fünfzigste Szene raus", "--vorschau"]) == 2
    assert f"nur {len(b['plaetze'])} Szenen" in capsys.readouterr().out and plan_von(ordner)["version"] == b["version"]


def test_jede_zweite_szene_im_gespraech(ordner):
    t = spiele(str(ordner), [START, ("dazwischen", "los"),
                             ("Was soll anders", "super, aber jede dritte Szene austauschen"),
                             ("Fassung 2: Szene 3, 6.* ausgetauscht", "jede fünfzigste Szene raus"),
                             ("hat nur \\d+ Szenen.*Meinst du", ""),
                             ("Was soll anders", "ende")])
    assert "Alles gespeichert" in t
    a, b = (bilder_von(p) for p in (_fassung(ordner, 1), _fassung(ordner, 2)))
    anders = [i for i, (x, y) in enumerate(zip(a, b), 1) if x != y]
    assert len(a) == len(b) and anders == list(range(3, len(a) + 1, 3))


def test_szenen_vor_der_ersten_vorschau_verschwinden_nicht_still(ordner):
    spiele(str(ordner), [("Was soll das Video", "Reel, 8 Sekunden, am Anfang rot, am Ende blau, Titel Test, schnelle Schnitte"), ("dazwischen", "egal"),
                         ("Passt das", "jede zweite Szene raus"), ("erst.*Vorschau.*Jetzt richtig", "ende")])


def _fassung(o, n):
    from monk.projekt import Projekt
    return Projekt(o).plan_laden(n)


# --- A7: aus einem Bild lässt sich nichts entfernen ----------------------------------------------
@pytest.mark.parametrize("text", [
    "das Auto in Szene 4 weg", "den Mann in Szene 4 raus", "Szene 4: das Auto weg", "Szene 4: Auto weg", "Szene 4 das Auto raus", "das Auto Szene 4 weg", "entferne den Mann aus Szene 4", "aus Szene 4 den Mann rausschneiden",
    "in Szene 4 den Mann im Hintergrund wegretuschieren", "das Auto in der vierten Szene weg", "das Auto in Szene 4 brauch ich nicht", "das Auto in Szene 4 will ich nicht sehen", "der Mann in Szene 4 muss verschwinden",
    "Szene 4 ohne das Auto", "in Szene 4 kein Auto", "am Anfang von Szene 4 das Auto weg", "kannst du das Auto aus Szene 4 rausnehmen", "in Szene 4 ist ein Auto, das muss weg", "das Logo in Szene 4 löschen", "das Bild an der Wand in Szene 4 weg"])
def test_dinge_im_bild_werfen_nicht_die_szene_raus(text):
    grund, a, b = rat(text, 9)
    assert "Aus einem Bild kann ich nichts entfernen" in grund and (a, b) == ("Szene 4 austauschen", "Szene 4 raus")


def test_dinge_in_mehreren_und_der_letzten_szene():
    assert rat("die Autos aus Szene 3 und 4 raus")[1:] == ("Szene 3 und 4 austauschen", "Szene 3 und 4 raus")
    assert rat("das Auto in der letzten Szene weg")[1:] == ("die letzte Szene austauschen", "die letzte Szene raus")
    assert aend("in Szene 4 das Auto raus und Szene 5 raus")["raus"] == [5]


@pytest.mark.parametrize("text,wort,vorschlag", [
    ("den Ton in Szene 4 weg", "Ton", "ohne Originalton"), ("die Musik in Szene 4 raus", "Ton", "ohne Musik"), ("Szene 4 ohne Musik", "Ton", "ohne Musik"), ("den Titel in Szene 4 weg", "Schrift", "Titel weg"),
    ("den Anfang von Szene 4 raus", "Stück", "Szene 4 kürzer"), ("Szene 4 die ersten 2 Sekunden weg", "Stück", "Szene 4 kürzer"), ("die Nummer in Szene 4 weg", "nur in der Vorschau", "Szene 4 austauschen"),
    ("den Filter in Szene 4 raus", "Filter", "ohne Filter"), ("Szene 4 ausblenden", "ausblenden", "Szene 4 raus"), ("Szene 4 am Ende ausblenden", "ausblenden", "Szene 4 raus")])
def test_teile_einer_szene_werfen_sie_nicht_raus(text, wort, vorschlag):
    grund, a, _ = rat(text, 9)
    assert wort in grund and a == vorschlag


@pytest.mark.parametrize("text,soll", [
    *((t, dict(raus=[4])) for t in ("Szene 4 raus", "die Szene 4 weg", "nimm Szene 4 raus", "Szene 4 mit dem Auto raus", "den Clip in Szene 4 raus", "Szene 4: raus", "Szene 4 schmeiß raus", "Szene 4 kannst du getrost rauswerfen", "die blöde Szene 4 raus",
                                    "Szene 4 wo das Auto kommt raus", "Szene 4 mit dem Mann im Hintergrund weg", "den Clip mit dem Auto in Szene 4 raus", "in Szene 4 raus", "das Bild in Szene 4 weg", "die Aufnahme in Szene 4 löschen",
                                    "Szene 4 die kann weg", "Szene 4 brauch ich nicht", "Szene 4 kann komplett raus", "lösch bitte die Szene 4", "Szene 4 die mit dem Auto raus", "die vierte Szene mit dem Auto raus")),
    ("das Auto in Szene 4 austauschen", dict(weg=[4])), ("der Mann in Szene 4 stört", dict(weg=[4])), ("Szene 4 gefällt mir nicht", dict(weg=[4])),
    ("die Zeitlupe in Szene 4 raus", dict(effekt=[(4, None)])), ("den Effekt in Szene 4 weg", dict(effekt=[(4, None)])), ("das Schwarzweiß in Szene 4 weg", dict(filter_weg=[(4, "schwarzweiss")])),
    ("den Übergang in Szene 4 weg", dict(uebergang=(4, "schnitt"))), ("Szene 4 ohne Zeitlupe", dict(effekt=[(4, None)])),
    ("in Szene 4 die Hände", dict(tausche=[(4, "Hände")])), ("Szene 4: die Hände", dict(tausche=[(4, "Hände")])), ("ersetz das Auto in Szene 4 durch ein Motorrad", dict(tausche=[(4, "Motorrad")])),
    ("das Auto in Szene 4 soll nicht raus", dict(behalten=[4])), ("Szene 4 ans Ende", dict(schieben=[(4, "ende", None)])),
])
def test_ganze_szenen_gehen_weiter_raus(text, soll):
    assert aend(text) == soll


# --- A8: am Ende ausblenden ------------------------------------------------------------------------
BLENDET = ["am Ende ausblenden", "am Ende schwarz", "am Ende Musik ausblenden", "ausblenden", "Musik ausblenden", "Musik am Ende ausblenden", "die Musik soll am Ende ausklingen", "zum Schluss das Bild schwarz werden lassen",
           "am Ende wird es schwarz", "schwarzes Ende", "Ende schwarz", "am Ende eine Schwarzblende", "mit Schwarzblende am Ende", "am Ende ins Schwarze ausblenden", "am Ende Fade out", "Fade-out", "Ton am Ende ausblenden", "am Ende alles schwarz",
           "am Ende der schwarze Bildschirm", "am Ende sanft ausblenden", "am Ende leise ausklingen lassen", "am Ende schwarz einblenden", "Bild und Ton am Ende ausblenden", "am Schluss bitte ausblenden"]


@pytest.mark.parametrize("text", BLENDET)
def test_ausblenden_macht_monk_immer(text):
    e = aend(text)
    assert set(e) == {"schon"} and "immer" in e["schon"][0], e
    a = kern("30 Sekunden, " + text)
    assert a.pop("schon") == e["schon"][:1] and a == dict(dauer_s=30, szenen=[])


@pytest.mark.parametrize("text", ["am Ende abrupt", "hartes Ende", "abruptes Ende", "am Ende nicht ausblenden", "ohne Ausblenden", "ohne Ausblendung am Ende", "am Ende harter Schnitt", "am Ende plötzlich Schluss", "am Ende weiß ausblenden",
                                  "am Ende länger ausblenden", "am Ende langsam ausblenden", "am Anfang einblenden", "am Anfang aufblenden",
                                  "aus Schwarz einblenden", "am Anfang schwarz"])
def test_was_am_ende_nicht_geht_wird_gesagt(text):
    assert rat(text)[0]
    a = kern("30 Sekunden, " + text)
    assert a.pop("unklar") and a == dict(dauer_s=30, szenen=[])


@pytest.mark.parametrize("text", ["am Ende 3 Sekunden ausblenden", "am Ende 2 Sekunden schwarz", "am Ende die Katze ausblenden", "Titel ausblenden", "Abspann ausblenden"])
def test_ausblenden_mit_zusatz_wird_gefragt(text):
    rat(text)


@pytest.mark.parametrize("text,szenen", [
    ("am Ende schwarze Autos", [("ende", "schwarze Autos")]), ("am Ende die schwarze Katze", [("ende", "schwarze Katze")]), ("am Ende schwarzes Auto", [("ende", "schwarzes Auto")]), ("am Ende ein schwarzer Hund", [("ende", "schwarzer Hund")]),
    ("am Ende Schwarz Rot Gold", [("ende", "Schwarz Rot Gold")]), ("am Anfang die schwarze Katze", [("anfang", "schwarze Katze")]), ("am Ende die Maschine", [("ende", "Maschine")]), ("am Ende dunkler Wald", [("ende", "dunkler Wald")])])
def test_schwarze_dinge_bleiben_bildwuensche(text, szenen):
    assert kern(text) == dict(szenen=szenen)
    assert aend(text) == dict(szene_wo=szenen)


@pytest.mark.parametrize("text,soll", [
    ("Schwarzblende", dict(uebergang=(None, "schwarz"))), ("mit Schwarzblenden", dict(uebergang=(None, "schwarz"))), ("zwischen Szene 3 und 4 eine Schwarzblende", dict(uebergang=(4, "schwarz"))), ("ohne Musik", dict(felder={"ohne_musik": True})),
    ("harte Schnitte", dict(uebergang=(None, "schnitt"))), ("am Ende soll Danke stehen", dict(abspann="Danke")), ("am Ende Danke einblenden", dict(abspann="Danke")), ("am Anfang Neubau einblenden", dict(titel="Neubau")), ("das Ende ruhiger", dict(ende_tempo=.65)),
    ("schwarzweiß", dict(filter=[(None, "schwarzweiss", .5)])), ("Musik leiser", dict(pegel=("musik_db", -6))), ("die letzte Szene raus", dict(raus=[-1]))])
def test_blenden_und_ton_gehen_wie_bisher(text, soll):
    assert aend(text) == soll


def test_ausblenden_zusammen_mit_anderem():
    s = vs.SCHLUSS
    assert aend("am Ende die Flaschen und ausblenden") == dict(szene_wo=[("ende", "Flaschen")], schon=[s])
    assert aend("hochkant am Ende ausblenden") == dict(felder={"format": "9:16"}, schon=[s])
    assert aend("am Ende ausblenden, Szene 2 raus") == dict(raus=[2], schon=[s])
    assert aend("die letzte Szene ausblenden") == dict(schon=[s])
    assert kern("am Anfang rot am Ende ausblenden 30 Sekunden") == dict(dauer_s=30, szenen=[("anfang", "rot")], schon=[s])
    assert kern("Reel, 30 Sekunden, am Ende die Katze, dann ausblenden") == dict(dauer_s=30, format="9:16", szenen=[("ende", "Katze")], schon=[s])
    assert kern("am Ende die Katze und dann schön ausblenden") == dict(szenen=[("ende", "Katze")], schon=[s])
    assert kern("Titel Neubau am Ende ausblenden, 20 Sekunden") == dict(titel="Neubau", dauer_s=20, szenen=[], schon=[s])


def test_ausblenden_im_ganzen_weg(ordner, capsys):
    assert cli.main(["mach", str(ordner), "8 Sekunden, am Anfang rot, am Ende ausblenden", "--vorschau"]) == 0
    p, gesagt = plan_von(ordner), capsys.readouterr()
    assert vs.SCHLUSS in gesagt.out + gesagt.err
    assert [s["suche"] for s in p["auftrag"]["szenen"]] == ["rot"] and not p["auftrag"].get("schon") and not p["auftrag"]["unklar"]
    capsys.readouterr()
    assert cli.main(["aendere", str(ordner), "am Ende ausblenden", "--vorschau"]) == 0
    assert vs.SCHLUSS in capsys.readouterr().out and plan_von(ordner)["version"] == 1
    assert cli.main(["aendere", str(ordner), "am Ende abrupt", "--vorschau"]) == 2
    assert "hartes Ende" in capsys.readouterr().out and plan_von(ordner)["version"] == 1


def test_ausblenden_im_gespraech(ordner):
    schon = vs.SCHLUSS
    t = spiele(str(ordner), [("Was soll das Video", "Querformat, 10 Sekunden, am Anfang rot, Titel Test, schnelle Schnitte"),
                             ("aufhören", "ausblenden"), (f"{schon}.*dazwischen", "egal"),
                             ("Passt das", "am Ende schwarz"), (f"{schon}.*Jetzt richtig", ""),
                             ("Was soll anders", "Musik am Ende ausblenden"), (f"{schon}.*Was soll anders", "am Ende abrupt"),
                             ("hartes Ende.*Meinst du", ""), ("Was soll anders", "ende")])
    p = plan_von(ordner)
    assert p["version"] == 1 and [s["suche"] for s in p["auftrag"]["szenen"]] == ["rot"], t


def test_bild_und_ton_blenden_am_schluss_wirklich_aus(ordner):
    """Was monk über das Ende sagt, muss stimmen."""
    import subprocess

    import numpy as np

    from monk import material, rendern
    from monk.projekt import Projekt
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    p, plan = Projekt(ordner), plan_von(ordner)
    v = rendern.rendere(p, material.einlesen(p, None, lambda *_: None)[0], plan, True, lambda *_: None)
    roh = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), *a, "-"], capture_output=True, check=True).stdout
    b = np.frombuffer(roh("-vf", "scale=16:16", "-pix_fmt", "gray", "-f", "rawvideo"), np.uint8).reshape(-1, 256).mean(1)
    assert b[-1] < 25 < b[-int(1.2 * plan["fps"])] and b[-1] < b[-int(.4 * plan["fps"])]
    t = np.abs(np.frombuffer(roh("-ac", "1", "-ar", "8000", "-f", "f32le"), np.float32))
    assert t[-400:].max() < .05 * t[8000:-16000].max()


# --- A9: Farbe und Dauer der Schrift lassen sich nicht einstellen ------------------------------------------------------------
UNTERTITEL = ["Untertitel kleiner", "Untertitel gelb", "Untertitel größer", "Untertitel sind zu klein", "gelbe Untertitel", "Untertitel weiter oben", "Untertitel in Rot", "Untertitel fett", "Untertitel höher", "Untertitel lesbarer",
              "Untertitel andere Farbe", "Untertitel nicht so groß", "kleinere Untertitel", "die Untertitel bitte etwas größer machen", "Untertitel nach unten"]
SCHRIFT = ["Titel gelb", "Titel in Gelb", "Titel blau", "gelbe Schrift", "Schriftfarbe gelb", "andere Schriftart", "Abspann gelb", "am Ende Text in Rot", "Titel länger"]
SCHRIFT_GEHT = ["Text am Anfang kleiner", "Text am Anfang größer", "der Text am Anfang ist zu klein", "Titel größer", "Titel nach unten", "Titel in die Mitte", "Schrift größer", "größere Schrift",
                "Schriftgröße kleiner", "der Titel soll größer sein", "Abspann größer", "am Ende den Text größer", "die Schrift am Ende kleiner", "Überschrift kleiner"]


@pytest.mark.parametrize("text", UNTERTITEL + SCHRIFT)
def test_schrift_laesst_sich_nicht_einstellen(text):
    grund, *_ = rat(text)
    assert "kann ich nicht einstellen" in grund and ("Untertitel" in grund) == ("ntertitel" in text)
    a = kern("30 Sekunden, " + text)
    assert a.pop("unklar") and a == dict(dauer_s=30, szenen=[])


@pytest.mark.parametrize("text", SCHRIFT_GEHT)
def test_groesse_und_platz_der_schrift(text):
    e = vs.aenderung(text, (), 9)
    a = kern("30 Sekunden, " + text)
    assert e["schild"] and not e["offen"] and a.pop("dauer_s") == 30 and not a.pop("szenen")
    assert a and a == {k: v for k, v in auftrag.stelle_schild(dict(auftrag.LEER), e["schild"]).items() if v != auftrag.LEER[k]}


def test_schrift_in_einer_szene_ist_kein_bildwunsch():
    for t in ("in Szene 4 Text kleiner", "den Text in Szene 4 größer"):
        assert "kann ich nicht einstellen" in rat(t)[0]


def test_untertitel_mit_farbe_im_auftrag_gehen_an_und_die_farbe_wird_gemeldet():
    a = kern("30 Sekunden mit gelben Untertiteln, am Ende die Katze")
    assert a.pop("unklar") and a == dict(dauer_s=30, untertitel=True, originalton=True, fest=["originalton"], szenen=[("ende", "Katze")])
    assert "kann ich nicht einstellen" in rat("mit gelben Untertiteln")[0]


@pytest.mark.parametrize("text", ["mit englischen Untertiteln", "Untertitel auf Englisch"])
def test_untertitel_werden_nicht_uebersetzt(text):
    assert "übersetzen" in rat(text)[0]


@pytest.mark.parametrize("text", ["Untertitel schöner", "Untertitel stören", "Untertitel sind falsch", "Untertitel nicht weg"])
def test_unklares_schaltet_keine_untertitel_ein(text):
    rat(text)


@pytest.mark.parametrize("text,an", [("Untertitel an", True), ("mit Untertiteln", True), ("Untertitel", True), ("Untertitel einblenden", True), ("Untertitel bitte", True), ("mach Untertitel rein", True), ("Untertitel dazu", True), ("ich hätte gern Untertitel", True),
                                     ("Untertitel weg", False), ("Untertitel aus", False), ("ohne Untertitel", False), ("keine Untertitel", False), ("Untertitel ausblenden", False), ("Untertitel brauch ich nicht", False), ("Untertitel nicht mehr", False), ("Untertitel ausschalten", False)])
def test_untertitel_an_und_weg(text, an):
    assert aend(text) == dict(felder={"untertitel": True, "originalton": True} if an else {"untertitel": False})
    a = kern("20 Sekunden, " + text)
    assert a == dict(dauer_s=20, szenen=[], **(dict(untertitel=True, originalton=True, fest=["originalton"]) if an else {}))


@pytest.mark.parametrize("text,soll", [
    ("Titel Neubau", dict(titel="Neubau")), ("Titel Blaue Stunde", dict(titel="Blaue Stunde")), ("Titel Gelb ist die Sonne", dict(titel="Gelb ist die Sonne")), ("Titel \"Gelb\"", dict(titel="Gelb")), ("Titel weg", dict(titel="")),
    ("Abspann Danke", dict(abspann="Danke")), ("am Anfang ein gelbes Auto", dict(szene_wo=[("anfang", "gelbes Auto")])), ("am Anfang der Text auf dem Schild", dict(szene_wo=[("anfang", "Text auf dem Schild")])),
    ("hochkant mit Untertiteln", dict(felder={"format": "9:16", "untertitel": True, "originalton": True}))])
def test_titel_und_bilder_bleiben(text, soll):
    assert aend(text) == soll


@pytest.mark.parametrize("text", ["gelbe Schrift an der Wand", "Text auf dem Schild", "großer Text auf einem Plakat", "roter Schriftzug am Haus", "Schrift an der Wand"])
def test_schrift_im_bild_bleibt_ein_bildwunsch(text):
    assert kern(text) == dict(szenen=[("ueberall", text)])


def test_untertitel_farbe_schaltet_im_ganzen_weg_nichts_ein(ordner, capsys):
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    vorher = json.dumps(plan_von(ordner))
    capsys.readouterr()
    assert cli.main(["aendere", str(ordner), "Untertitel gelb", "--vorschau"]) == 2
    assert "kann ich nicht einstellen" in capsys.readouterr().out and json.dumps(plan_von(ordner)) == vorher


# --- Nachgeprüft: was beim Durchspielen noch aufgefallen ist ---------------------------------
@pytest.mark.parametrize("text,soll", [
    ("Szene 2 bis 6 raus außer 4 und 5", dict(raus=[2, 3, 6])), ("Szene 2 bis 8 raus außer 4, 5 und 7", dict(raus=[2, 3, 6, 8])),
    ("Szene 2 bis 6 raus außer 4, 5 Sekunden kürzer", dict(raus=[2, 3, 5, 6], laenge=("um", -5.0))), ("Szene 2, 4, 6 usw. raus", dict(raus=[2, 4, 6, 8])),
    ("Szene 2, 4, 6 und so weiter austauschen", dict(weg=[2, 4, 6, 8])), ("jede zweite Szene raus aber die Länge soll gleich bleiben", dict(weg=[2, 4, 6, 8])),
    ("jede Szene 3 Sekunden", dict(tempo=("je", 3.0))),
])
def test_ausnahmen_und_so_weiter(text, soll):
    assert aend(text, anzahl=8) == soll


@pytest.mark.parametrize("text", ["am Ende nicht so abrupt", "das Ende soll nicht so hart sein", "am Ende kein abruptes Ende", "am Ende die Musik langsam leiser", "am Ende langsam dunkler"])
def test_weiches_ende_ist_schon_so(text):
    assert aend(text) == dict(schon=[vs.SCHLUSS])
    a = kern(text)
    assert a.get("schon") == [vs.SCHLUSS] and not a["szenen"] and not a.get("meiden"), a


@pytest.mark.parametrize("text", ["Untertitel stören", "Untertitel sind falsch", "Untertitel schöner"])
def test_untertitel_weder_an_noch_aus(text):
    assert set(aend(text)) == {"offen"}
    a = kern(text)
    assert a["unklar"] == [text] and not a["szenen"] and not a.get("untertitel"), a


def test_untertitel_nicht_noetig_im_auftrag():
    assert kern("Untertitel nicht nötig") == dict(szenen=[])


@pytest.mark.parametrize("text", ["die Hälfte der Szenen raus", "die Szene mit dem Auto raus", "raus damit"])
def test_kein_falscher_grund_bei_ganzen_szenen(text):
    e = vs.aenderung(text)
    assert e["offen"] and not e["rat"][e["offen"][0]][0], e


@pytest.mark.parametrize("text", ["Szene 1%0 raus", "Szene 2%2 raus"])
def test_getippte_prozentzeichen_sind_kein_muster(text):
    assert not vs.aenderung(text, (), 8)["jede"] and vs.aenderung(text, (), 8)["raus"] in ([], [int(text[6])])


# --- D6: Farbe nur an einer Stelle, schon im ersten Auftrag ---------------------------------------------
@pytest.mark.parametrize("text,stellen,szenen", [
    ("am Anfang heller", [["anfang", "belichtung", .5]], []), ("am Ende etwas dunkler", [["ende", "dunkler", .3]], []),
    ("am Ende schwarzweiß", [["ende", "schwarzweiss", .5]], []), ("am Anfang mit Korn", [["anfang", "korn", .5]], []),
    ("am Anfang heller und am Ende dunkler", [["anfang", "belichtung", .5], ["ende", "dunkler", .5]], []),
    ("am Anfang die Werkstatt in schwarzweiß", [["anfang", "schwarzweiss", .5]], [("anfang", "Werkstatt")]),
    ("am Anfang der dunkle Wald", [], [("anfang", "dunkle Wald")]),
])
def test_farbe_an_einer_stelle_im_ersten_auftrag(text, stellen, szenen):
    a = kern("30 Sekunden, " + text)
    assert a.pop("stellen", []) == stellen and a == dict(dauer_s=30, szenen=szenen)


def test_farbe_an_einer_stelle_faerbt_nur_diese_szene(ordner):
    assert cli.main(["mach", str(ordner), "8 Sekunden, am Anfang heller, am Ende schwarzweiß", "--nur-plan"]) == 0
    p = plan_von(ordner)
    assert [s.get("filter") for s in p["plaetze"]] == [[["belichtung", .5]], *[None] * (len(p["plaetze"]) - 2), [["schwarzweiss", .5]]]
    assert p["auftrag"]["filter"] == [] == p["auftrag"]["stellen"]
    # überlebt den Neubau, und "am Ende die blaue Fläche in schwarzweiß" gilt auch als Änderung nur dort
    cli.main(["aendere", str(ordner), "hochkant", "--vorschau"])
    assert plan_von(ordner)["plaetze"][0]["filter"] == [["belichtung", .5]]
    assert aend("am Ende die blaue Tür in schwarzweiß", 9) == dict(szene_wo=[("ende", "blaue Tür")], filter=[(-1, "schwarzweiss", .5)])


def test_sprachmodell_faerbt_nicht_das_ganze_video():
    a = auftrag.ergaenze({**auftrag.LEER, "filter": [["schwarzweiss", .5], ["korn", .3]]}, "30 Sekunden mit Korn, am Ende schwarzweiß")
    assert a["filter"] == [["korn", .3]] and a["stellen"] == [["ende", "schwarzweiss", .5]]
