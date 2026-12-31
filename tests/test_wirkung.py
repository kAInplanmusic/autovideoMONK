"""Rückmeldungen, wie Menschen sie wirklich geben: „es fehlt der Wow-Moment“, „mehr Effekte“, „Stimme zu penetrant“, „traurig und düster“"""
import json

import numpy as np
import pytest
from hilfen import ff, plan_von, ton_von

from monk import MonkFehler, auftrag, cli, effekte as ef, klang, plan as pl, rendern, verstehen as vs, wirkung
from monk.bau import deute_aenderung
from test_regisseur import THEMEN, clip


def _clip(nr, sek):
    return clip(nr, THEMEN[nr % 4], .5, sek)


def aend(text, anzahl=12):
    e = deute_aenderung(text, (), anzahl)
    return {k: v for k, v in e.items() if v != vs.LEER.get(k) and k not in ("klar", "rat")}


def auf(text):
    a = auftrag.regeln(text)
    return {k: v for k, v in a.items() if v != auftrag.LEER[k]}


# --- Verstehen --------------------------------------------------------------------
@pytest.mark.parametrize("text,soll", [
    ("mehr Effekte", ["effekte"]),
    ("ich brauche mehr Effekte", ["effekte"]),
    ("mehr coole Effekte", ["effekte"]),
    ("more effects", ["effekte"]),
    ("mehr individuelle Schnitte", ["schnitte"]),
    ("abwechslungsreicher schneiden", ["schnitte"]),
    ("kreativere Übergänge", ["schnitte"]),
    ("mehr Übergänge", ["schnitte"]),
    ("mehr Abwechslung", ["schnitte"]),
    ("mehr Wow", ["wow"]),
    ("es fehlt der Wow-Moment", ["wow"]),
    ("mir fehlt der wow moment", ["wow"]),
    ("es braucht einen Höhepunkt", ["wow"]),
    ("mehr Wow-Effekt", ["wow"]),
    ("needs a wow moment", ["wow"]),
    ("Wow-Moment am Ende", ["wow_ende"]),
    ("spektakulärer", ["wow"]),
    ("mehr Wow, mehr Effekte und mehr individuelle Schnitte", ["effekte", "schnitte", "wow"]),
])
def test_wuensche_an_die_wirkung(text, soll):
    a, b = aend(text), auf("30 Sekunden, " + text)
    assert sorted(a["felder"]["wirkung"]) == soll and "offen" not in a and "mehr_davon" not in a, a
    assert sorted(b["wirkung"]) == soll and "szenen" not in b, b


@pytest.mark.parametrize("text", ["weniger Effekte", "zu viele Effekte", "die Effekte wieder raus"])
def test_wirkung_wieder_weg(text):
    assert aend(text)["felder"] == {"wirkung": ["weg"]}


@pytest.mark.parametrize("text", ["mit Soundeffekten auf den Schnitten", "mehr Funken", "am Ende der Effektpedal-Koffer", "mit Höhepunkt in der Mitte", "ohne Effekte", "keine Übergänge"])
def test_anderes_bleibt_wie_es_war(text):
    assert "wirkung" not in aend(text).get("felder", {}) and "wirkung" not in auf(text)


def test_wow_moment_mit_bild_ist_der_hoehepunkt():
    for text in ("der Wow-Moment ist das fertige Teil", "Wow-Moment: das fertige Teil"):
        assert aend(text)["szene_wo"] == [("hoehepunkt", "fertige Teil")], text
        assert [(s["wo"], s["suche"]) for s in auf(text)["szenen"]] == [("hoehepunkt", "fertige Teil")], text


@pytest.mark.parametrize("text,db,sanft", [
    ("meine Stimme ist zu penetrant", -4, True),
    ("die Stimme ist mir zu aufdringlich", -4, True),
    ("Stimme weniger dominant", -4, True),
    ("Stimme sanfter", None, True),
    ("die Stimme weicher", None, True),
    ("Stimme wärmer", None, True),
    ("Stimme leiser und sanfter", -6, True),
    ("Stimme leiser", -6, None),
])
def test_stimme(text, db, sanft):
    a = aend(text)
    assert "offen" not in a and a.get("pegel") == (("originalton_db", db) if db else None), a
    assert a.get("felder", {}).get("stimme_sanft") == sanft and "filter" not in a, a


@pytest.mark.parametrize("text", ["Musik mehr einbinden", "mehr Musik", "die Musik soll eine größere Rolle spielen", "Musik präsenter", "man hört die Musik kaum", "mehr von der Musik hören"])
def test_mehr_musik(text):
    a = aend(text)
    assert a.get("pegel") == ("musik_db", 6) and "offen" not in a, a


@pytest.mark.parametrize("text", ["Qualität und Schnitt super", "das Video ist gut geschnitten", "quali super", "der Schnitt ist gut", "Musik ist toll", "grundsätzlich super Ergebnis", "super ergebniss"])
def test_lob_ist_kein_wunsch(text):
    assert aend(text) == {}


@pytest.mark.parametrize("text", ["der Schnitt ist nicht gut", "Musik", "Qualität", "der Schnitt"])
def test_kein_lob(text):
    assert aend(text).get("offen")


def test_echte_rueckmeldung():
    a = aend("meine Stimme ist zu penetrant, das Video ist gut geschnitten aber langweilig, es fehlt der Wow-Moment. Quali Schnitt super, Musik mehr einbinden")
    assert "offen" not in a, a
    assert a["felder"] == {"stimme_sanft": True, "wirkung": ["wow"]} and a["tempo"] and set(a["pegel"]) == {"originalton_db", -4, "musik_db", 6}


# --- Stimmung ---------------------------------------------------------------------
@pytest.mark.parametrize("text,stil", [
    ("ein trauriges Video", "traurig"),
    ("60 Sekunden, traurig", "traurig"),
    ("melancholisch, 30 Sekunden", "traurig"),
    ("düsteres Video", "duester"),
    ("30 Sekunden, düster und traurig", "duester"),
    ("ein trauriges, düsteres Video", "duester"),
    ("düstere Stimmung", "duester"),
    ("a sad gloomy video", "duester"),
    ("sad dark video, 60 seconds", "duester"),
])
def test_stimmung_ist_ein_stil(text, stil):
    a = auf(text)
    assert a["stil"] == stil and "szenen" not in a and a["tempo"] < .8, a


@pytest.mark.parametrize("text,suche", [("am Ende das traurige Gesicht", "traurige Gesicht"), ("düstere Wolken am Anfang", "düstere Wolken"), ("trauriger Hund, 20 Sekunden", "trauriger Hund")])
def test_stimmung_im_bild_bleibt_ein_bild(text, suche):
    a = auf(text)
    assert [s["suche"] for s in a["szenen"]] == [suche] and "stil" not in a


def test_auftrag_mit_stimmung_thema_und_zweck():
    a = auf("trauriges düsteres 60 Sekunden Video aus dem Material, über die einsamen mühsamen Nächte in der Werkstatt um meinen Traum zu leben")
    assert a["dauer_s"] == 60 and a["stil"] == "duester"
    assert [s["suche"] for s in a["szenen"]] == ["einsamen mühsamen Nächte in der Werkstatt"], a
    assert [s["suche"] for s in auf("die Drehbank, um zu zeigen wie wir arbeiten")["szenen"]][0] == "Drehbank"


def test_stimmung_als_aenderung():
    assert aend("düsterer") == {"stil": "duester"} and aend("mach es trauriger") == {"stil": "traurig"}
    assert aend("traurig und düster") == aend("düster und traurig") == {"stil": "duester"}
    assert (3, "dunkler", .1) in aend("Szene 3 düsterer")["filter"] and "stil" not in aend("Szene 3 düsterer")


# --- Umsetzen ---------------------------------------------------------------------
def _plan(n=18, fps=25, lang=50, quelle_fps=25, **au):
    """n Szenen zu je 2 Sekunden, jede aus einem eigenen Clip"""
    clips = [_clip(i, sek=12) for i in range(n)]
    for c in clips:
        c.info["fps"] = quelle_fps
    p = {"fps": fps, "bilder": n * lang, "groesse": [1920, 1080], "format": "16:9", "musik": {"ab_s": 0, "bpm": 120}, "auftrag": {**json.loads(json.dumps(auftrag.LEER)), **au}, "hinweise": [],
         "plaetze": [{"nr": i + 1, "von": i * lang, "bis": (i + 1) * lang, "quelle": c.name, "ab_s": 3.0, "stufe": ["ruhig", "mittel", "laut"][i // 3 % 3], "suche": None, "effekt": None,
                      "originalton": False, "uebergang": "schnitt"} for i, c in enumerate(clips)]}
    return p, clips


@pytest.fixture(autouse=True)
def ohne_dateien(monkeypatch, request):
    if "ordner" not in request.fixturenames:
        monkeypatch.setattr(pl, "_zuschnitt", lambda *a, **k: None)


def test_mehr_effekte_verteilt_und_gemischt():
    p, clips = _plan(wirkung=["effekte"])
    texte = wirkung.setze(p, clips)
    nrs = [s["nr"] for s in p["plaetze"] if s["effekt"]]
    assert 2 <= len(nrs) <= 5 and all(b - a > 1 for a, b in zip(nrs, nrs[1:])) and len({s["effekt"] for s in p["plaetze"] if s["effekt"]}) > 1
    assert not pl.pruefe(p, clips) and not texte
    davor = json.dumps(p["plaetze"])
    wirkung.setze(p, clips)
    assert json.dumps(p["plaetze"]) == davor                   # noch einmal rechnen häuft nichts an
    p["auftrag"]["wirkung"] += ["effekte"]
    wirkung.setze(p, clips)
    assert sum(bool(s["effekt"]) for s in p["plaetze"]) > len(nrs)


def test_wer_schnell_filmt_bekommt_zeitlupe():
    p, clips = _plan(quelle_fps=100, wirkung=["effekte"])
    wirkung.setze(p, clips)
    assert "zeitlupe" in {s["effekt"] for s in p["plaetze"]}
    p, clips = _plan(quelle_fps=25, wirkung=["effekte"])
    wirkung.setze(p, clips)
    assert "zeitlupe" not in {s["effekt"] for s in p["plaetze"]}         # aus 25 Bildern würde sie ruckeln


def test_festgehaltenes_und_gesprochenes_bleibt():
    p, clips = _plan(wirkung=["effekte", "schnitte"])
    for s in p["plaetze"][::2]:
        s["fest"] = True
    for s in p["plaetze"][1::2]:
        s["originalton"] = True
    wirkung.setze(p, clips)
    assert all(s["effekt"] is None and s["uebergang"] == "schnitt" for s in p["plaetze"][::2])
    assert all(s["effekt"] in (None, "blitz") for s in p["plaetze"][1::2])         # Zeitlupe nähme dem Bild den Ton


def test_nur_was_die_aufnahme_hergibt():
    p, clips = _plan(wirkung=["effekte"])
    for s in p["plaetze"]:
        s["ab_s"] = 9.85                                                          # nur noch gut zwei Sekunden übrig
    wirkung.setze(p, clips)
    assert not {s["effekt"] for s in p["plaetze"]} & {"rampe"} and not pl.pruefe(p, clips) and not p["hinweise"]


def test_individuelle_schnitte():
    p, clips = _plan(wirkung=["schnitte"])
    wirkung.setze(p, clips)
    arten = [s["uebergang"] for s in p["plaetze"] if s["uebergang"] != "schnitt"]
    assert 2 <= len(arten) <= 6 and len(set(arten)) > 1 and p["plaetze"][0]["uebergang"] == "schnitt" and set(arten) <= set(ef.UEBERGANG)
    ruhig, clips = _plan(wirkung=["schnitte"], tempo=.6, stil="duester")
    wirkung.setze(ruhig, clips)
    assert not {s["uebergang"] for s in ruhig["plaetze"]} & {"reissschwenk", "reisszoom", "blitz"}


def test_wow_moment():
    p, clips = _plan(quelle_fps=100, wirkung=["wow"])
    texte = wirkung.setze(p, clips)
    s = next(s for s in p["plaetze"] if s.get("rolle") == "hoehepunkt")
    assert .5 < s["nr"] / 18 < 1 and s["effekt"] == "zeitlupe" and p["stille"][1] == s["von"] and p["auftrag"]["geraeusche"] == ["tief", "hoehepunkt"]
    assert klang.stellen(p, "hoehepunkt") == [s["von"]] and f"Szene {s['nr']}" in texte[0] and "der Höhepunkt ist" in texte[0]
    p, clips = _plan(wirkung=["wow"], geraeusche=["wusch", "manche"])
    wirkung.setze(p, clips)
    assert p["auftrag"]["geraeusche"] == ["wusch", "manche"]
    p, clips = _plan(wirkung=["wow_ende"])
    wirkung.setze(p, clips)
    assert p["plaetze"][-1]["rolle"] == "hoehepunkt" and p["stille"][1] == p["plaetze"][-1]["von"]


def test_um_den_hoehepunkt_bleibt_es_ruhig():
    p, clips = _plan(wirkung=["effekte", "schnitte", "wow"] * 3)
    wirkung.setze(p, clips)
    s = next(s["nr"] for s in p["plaetze"] if s.get("rolle") == "hoehepunkt")
    assert all(p["plaetze"][n - 1]["uebergang"] == "schnitt" for n in (s - 1, s, s + 1)) and not p["plaetze"][s - 2]["effekt"] and not p["plaetze"][-1]["effekt"]


def test_alles_wieder_weg():
    p, clips = _plan(quelle_fps=100, wirkung=["effekte", "schnitte", "wow"])
    p["plaetze"][4]["effekt"] = "standbild"                    # von Hand
    wirkung.setze(p, clips)
    assert wirkung.nimm_weg(p, clips)
    assert [s["nr"] for s in p["plaetze"] if s["effekt"]] == [5] and all(s["uebergang"] == "schnitt" for s in p["plaetze"])
    assert not p["stille"] and not p["auftrag"]["geraeusche"] and p["auftrag"]["wirkung"] == []
    assert not wirkung.nimm_weg(p, clips)


def test_kurzes_video_geht_auch():
    for n in (1, 2, 3):
        p, clips = _plan(n=n, wirkung=["effekte", "schnitte", "wow"])
        wirkung.setze(p, clips)
        assert not pl.pruefe(p, clips)


# --- Im Ganzen --------------------------------------------------------------------
def test_von_anfang_bis_ende(ordner, capsys):
    assert cli.main(["mach", str(ordner), "12 Sekunden, mehr Effekte", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert p["auftrag"]["wirkung"] == ["effekte"] and any(s["effekt"] for s in p["plaetze"])
    assert cli.main(["aendere", str(ordner), "es fehlt der Wow-Moment", "--vorschau"]) == 0
    p, aus = plan_von(ordner), capsys.readouterr().out
    assert p["auftrag"]["wirkung"] == ["effekte", "wow"] and p["stille"] and "Höhepunkt" in aus and "nicht verstanden" not in aus
    assert cli.main(["aendere", str(ordner), "hochkant", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert p["format"] == "9:16" and p["stille"] and any(s.get("rolle") == "hoehepunkt" for s in p["plaetze"])
    assert cli.main(["aendere", str(ordner), "weniger Effekte", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert not any(s["effekt"] for s in p["plaetze"]) and not p["stille"] and p["auftrag"]["wirkung"] == []


def test_stimme_in_der_sprecherdatei_laesst_sich_stellen(ordner, tmp_path):
    """„Stimme leiser“ blieb bei Videos mit eigener Sprachaufnahme ohne Wirkung"""
    from monk import material
    from monk.projekt import Projekt
    # tiefer Ton für die Musik, dazu eine „Stimme“ aus einem tiefen und einem scharfen hohen Teil
    ff("-f", "lavfi", "-i", "sine=f=110:d=12", ordner / "lied.wav")
    ff("-f", "lavfi", "-i", "aevalsrc=.2*sin(2*PI*400*t)+.2*sin(2*PI*3200*t):d=8:s=48000", ordner / "Sprecher.wav")
    p = Projekt(ordner)
    p.stimme = "Sprecher.wav"
    clips, _ = material.einlesen(p, None, lambda *a: None)
    idx = {c.name: c for c in clips}
    plan = {"fps": 25, "bilder": 250, "musik": {"datei": "lied.wav", "ab_s": 0}, "plaetze": [], "auftrag": {**auftrag.LEER, "sprecher": "Sprecher.wav"}}

    def anteile(**au):
        plan["auftrag"] = {**auftrag.LEER, "sprecher": "Sprecher.wav", **au}
        x = ton_von(rendern.ton(p, idx, plan, tmp_path / "t.wav"))[2 * 16000:6 * 16000]
        f = np.abs(np.fft.rfft(x))
        return [float(np.sqrt((f[(hz := round(len(x) * h / 16000)) - 20:hz + 20] ** 2).sum())) for h in (110, 400, 3200)]
    m0, tief0, hoch0 = anteile()
    m1, tief1, _ = anteile(originalton_db=-6)
    assert .4 < (tief1 / m1) / (tief0 / m0) < .6
    _, tief2, hoch2 = anteile(stimme_sanft=True)
    assert hoch2 / tief2 < .75 * hoch0 / tief0
    m3, tief3, _ = anteile(teilpegel={"originalton_db@anfang": -10})
    assert tief3 / m3 <= tief0 / m0 + 1e-6


def test_sprechvideo_lehnt_effekte_ab(ordner, monkeypatch):
    from monk.projekt import Projekt, schreibe_json
    assert cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"]) == 0
    p = Projekt(ordner)
    plan = p.plan_laden()
    plan["auftrag"]["bauart"] = "rede"
    schreibe_json(p.eigen / "plaene" / "plan_v001.json", plan)
    with pytest.raises(MonkFehler, match="Zeitlupe"):
        from monk.bau import aendere
        aendere(cli.parser().parse_args(["aendere", str(ordner), "mehr Effekte", "--vorschau"]))


def test_langweiliges_drehbuch_bekommt_wirkung(ordner, capsys):
    """Beim Drehbuch gibt der Text das Tempo vor. „Langweilig“ wurde abgelehnt, obwohl monk etwas tun kann."""
    (ordner / "text.txt").write_text("Zuerst ist alles rot. Dann wird es blau und alles beginnt.\n\nAm Ende ist alles grün. So hört die Geschichte auf.", encoding="utf-8")
    assert cli.main(["drehbuch", str(ordner), "--vorschau"]) == 0
    assert cli.main(["aendere", str(ordner), "das Video ist langweilig", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert sorted(p["auftrag"]["wirkung"]) == ["effekte", "schnitte", "wow"] and p["stille"]


def test_blitz_verschluckt_keine_bilder(ordner):
    """Die Szene mit Blitz lag in einem anderen Farbformat, beim Zusammenbauen fehlte sie dann samt allem danach"""
    import subprocess
    assert cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"]) == 0
    assert cli.main(["aendere", str(ordner), "die letzte Szene mit Blitzbild, Szene 2 mit Blitzbild", "--vorschau"]) == 0
    assert [s["effekt"] for s in plan_von(ordner)["plaetze"]].count("blitz") == 2
    arten = {subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip()
             for f in (ordner / "autovideomonk" / "cache" / "szenen").glob("*.mkv")}
    assert arten == {"yuv420p"}


@pytest.mark.parametrize("satz", ["lass die Musik zwischendurch allein wirken", "zwischendurch nur Musik", "mach Musikpausen zwischen den Absätzen",
                                  "lass die Musik am Ende allein wirken"])
def test_musikpausen_werden_erklaert_statt_als_bild_gesucht(satz):
    e = vs.aenderung(satz, (), 12)
    assert e["offen"] == [satz] and not e["szene_wo"] and "nur die Musik" in e["rat"][satz][0]
    for vorschlag in e["rat"][satz][1:]:
        assert not vs.aenderung(vorschlag, (), 12)["offen"]


def test_hoehepunkt_wird_nicht_zweimal_gemeldet_und_kann_ans_ende():
    p, clips = _plan(wirkung=["wow"])
    assert len(wirkung.setze(p, clips)) == 1
    p["auftrag"]["wirkung"] = ["wow", "effekte"]
    p["stille"] = None              # neues Tempo: ein frischer Plan hat noch keine Stille
    assert wirkung.setze(p, clips) == []
    s = next(s for s in p["plaetze"] if s.get("rolle") == "hoehepunkt")
    assert p["stille"][1] == s["von"]
    p["auftrag"]["wirkung"].append("wow_ende")
    assert "Höhepunkt" in wirkung.setze(p, clips)[0]
    assert [x["nr"] for x in p["plaetze"] if x.get("rolle") == "hoehepunkt"] == [len(p["plaetze"])] and p["stille"][1] == p["plaetze"][-1]["von"]
    assert "gipfel" not in s.get("wirkung", [])


def test_nach_neuem_tempo_ist_die_stille_noch_da(ordner):
    assert cli.main(["mach", str(ordner), "10 Sekunden, mehr Wow", "--nur-plan"]) == 0
    assert cli.main(["aendere", str(ordner), "alles schneller", "--vorschau"]) == 0
    p = plan_von(ordner)
    s = [s for s in p["plaetze"] if s.get("rolle") == "hoehepunkt"]
    assert len(s) == 1 and p["stille"] and p["stille"][1] == s[0]["von"]
