"""Der Regisseur: Themen erkennen, Ablauf planen, Höhepunkt setzen. Eingebaut, mit KI und über einen Chat."""
import json
from pathlib import Path

import numpy as np
import pytest
from hilfen import _llm, plan_von

from monk import MonkFehler, auftrag, cli, fassung, mcp, musik, plan as pl, regisseur as rg, schema, verstehen as vs, warum
from monk.material import Clip

THEMEN = ("Kuh", "Huhn", "Zug", "Blumen")


class Augen:
    """Bildmodell aus Pappe: vier Themen, dazu nah, weit und fröhlich"""
    ACHSEN = (*(t.lower() for t in THEMEN), "close-up", "wide", "laugh")

    def texte(self, texte):
        return np.array([[float(a in t.lower()) for a in self.ACHSEN] + [.05] for t in texte], np.float32)


def clip(nr, thema, nah, sek=8, worte=(), rausch=.15):
    n, z = sek * 2, np.random.default_rng(nr)
    v = np.zeros((n, 8), np.float32)
    v[:, THEMEN.index(thema)], v[:, 4], v[:, 5] = 1, .35 * nah, .35 * (1 - nah)
    v += z.normal(0, .02, v.shape) + z.normal(0, rausch, 8)
    w = lambda a, b: z.uniform(a, b, n)
    return Clip(Path(f"/x/geheim/V_{nr:03}.mp4"), f"V_{nr:03}.mp4", {"dauer": float(sek), "fps": 25, "breite": 1920, "hoehe": 1080, "ton": False}, [(0.0, float(sek))], np.arange(n) * .5 + .25,
                w(300, 500), w(90, 130), w(2, 8), w(0, .5), w(40, 60), np.full((n, 3), 110.), v / np.linalg.norm(v, axis=1, keepdims=True), worte=list(worte))


def drehtag(je=5):
    """Durcheinander gefilmt: Die Themen wechseln von Clip zu Clip"""
    return [clip(i, THEMEN[i % 4], (i // 4 % 3) / 2) for i in range(4 * je)]


def lied(dauer=60, hoch=None):
    """Musik mit Takt. Ab `hoch` ist sie laut, davor leise."""
    takte = np.arange(0, dauer, 2.0)
    return {"dauer": dauer, "bpm": 120.0, "takt_sicher": True, "schlaege": np.arange(0, dauer, .5).tolist(), "phase": 0, "takt_ab": takte.tolist(),
            "energie": [.5 if hoch is None else .95 if t >= hoch else .25 for t in takte]}


def baue(text="30 Sekunden", clips=None, m=None, augen=None, **k):
    au = auftrag.regeln(text)
    p = pl.baue(clips or drehtag(), m or lied(), au, augen or Augen(), melde=k.pop("melde", lambda *_: None), **k)
    assert not schema.abweichung(p), schema.abweichung(p)
    return p


def thema(s):
    return THEMEN[int(s["quelle"][2:5]) % 4]


def bloecke(folge):
    return [x for i, x in enumerate(folge) if not i or folge[i - 1] != x]


# --- Eingebaut ----------------------------------------------------------------------------------
def test_themen_stehen_zusammen_statt_durcheinander():
    p = baue()
    assert p["ablauf"]["wer"] == "eingebaut"
    b = bloecke([thema(s) for s in p["plaetze"]])
    assert len(b) == len(set(b)) >= 3, b                 # jedes Thema genau einmal am Stück
    assert all(s["teil"] for s in p["plaetze"])
    assert {(s["teil"], thema(s)) for s in p["plaetze"]} == {(t, t) for t in b}           # und es heißt auch so
    assert rg.satz(p).startswith("Ablauf: ") and b[0] in rg.satz(p)


def test_es_beginnt_weit_und_wechselt_die_bildgroesse():
    p = baue()
    nah = [int(s["quelle"][2:5]) // 4 % 3 for s in p["plaetze"]]
    assert p["plaetze"][0]["rolle"] == "ueberblick" and nah[0] < 2
    assert not any(a == b == c for a, b, c in zip(nah, nah[1:], nah[2:])), nah
    assert p["plaetze"][-1]["rolle"] == "ausklang"


def test_nichts_kommt_doppelt_und_keine_zwei_gleichen_clips_nebeneinander():
    p = baue()
    q = [(s["quelle"], s["ab_s"]) for s in p["plaetze"]]
    assert len(set(q)) == len(q) and all(a[0] != b[0] for a, b in zip(q, q[1:]))


def test_ohne_bildmodell_bleibt_alles_wie_es_war():
    p = pl.baue(drehtag(), lied(), auftrag.regeln("30 Sekunden"), None, melde=lambda *_: None)
    assert "ablauf" not in p and not rg.satz(p) and not any(s.get("teil") for s in p["plaetze"])


def test_aus_heisst_aus():
    assert "ablauf" not in baue(ablauf={"art": "aus"})


def test_feste_reihenfolge_geht_vor():
    assert "ablauf" not in baue("30 Sekunden, chronologisch")
    with pytest.raises(MonkFehler, match="Reihenfolge schon fest"):
        baue("30 Sekunden, chronologisch", ablauf={"vorlage": {"antwort": {}, "karte": {}}})


def test_ein_wunsch_geht_dem_ablauf_vor():
    p = baue("30 Sekunden, am Anfang der Zug, am Ende Blumen")
    assert thema(p["plaetze"][0]) == "Zug" and thema(p["plaetze"][-1]) == "Blumen"
    mitte = [s for s in p["plaetze"] if not s.get("suche")]
    assert mitte and "Blumen" not in {thema(s) for s in mitte}          # was am Ende kommen soll, wird vorher nicht verraten


def test_gleichfoermiges_material_bekommt_keine_erfundenen_themen():
    p = baue(clips=[clip(i, "Kuh", i % 3 / 2, rausch=.05) for i in range(16)])
    assert not any(s.get("teil") for s in p["plaetze"]) and not rg.satz(p)


# --- Höhepunkt ----------------------------------------------------------------------------------
def test_musik_die_loslegt_hat_einen_hoehepunkt():
    assert musik.hoehepunkt(lied(60, 20), 0, 30) == 20
    assert musik.hoehepunkt(lied(60, 30), 10, 30) == 20              # gezählt ab dem Einstieg ins Lied
    assert musik.hoehepunkt(lied(60), 0, 30) is None                 # bleibt gleich laut
    assert musik.hoehepunkt(lied(60, 2), 0, 30) is None              # so früh wäre das Beste zu schnell vorbei
    assert musik.hoehepunkt(musik.ohne_musik(60), 0, 30) is None


def test_hoehepunkt_mit_atempause_davor():
    p = baue(m=lied(60, 20))
    r = {s.get("rolle"): s for s in p["plaetze"] if s.get("rolle")}
    assert abs(r["hoehepunkt"]["von"] / p["fps"] + p["musik"]["ab_s"] - 20) < .05 and r["atempause"]["nr"] == r["hoehepunkt"]["nr"] - 1


@pytest.mark.parametrize("text,motiv", [
    ("Der Höhepunkt ist die fertige Maschine", "fertige Maschine"), ("30 Sekunden, Höhepunkt: der Kuss", "Kuss"), ("alles soll auf die fertige Maschine zulaufen", "fertige Maschine"),
    ("Höhepunkt soll das Feuerwerk sein, 20 Sekunden", "Feuerwerk"), ("am Höhepunkt der Sprung ins Wasser", "Sprung ins Wasser"), ("60 Sekunden, climax: the kiss", "the kiss"),
])
def test_hoehepunkt_als_wunsch_verstehen(text, motiv):
    a = auftrag.regeln(text)
    assert [(s["wo"], s["suche"]) for s in a["szenen"]] == [("hoehepunkt", motiv)] and not a["unklar"]


@pytest.mark.parametrize("text", ["Höhepunkt in der Mitte", "mit Stille vor dem Höhepunkt", "ein Video über den Höhepunkt der Saison"])
def test_hoehepunkt_ohne_motiv_ist_keiner(text):
    assert not any(s["wo"] == "hoehepunkt" for s in auftrag.regeln(text)["szenen"])


@pytest.mark.parametrize("m", [lied(60, 20), lied(60)])
def test_gewuenschter_hoehepunkt_steht_richtig_und_wird_nicht_verraten(m):
    p = baue("30 Sekunden, der Höhepunkt ist der Zug", m=m)
    i = next(i for i, s in enumerate(p["plaetze"]) if s.get("suche"))
    assert .4 * 30 < p["plaetze"][i]["von"] / p["fps"] < 28 and p["plaetze"][i]["suche"] == thema(p["plaetze"][i]) == "Zug"
    assert "Zug" not in [thema(s) for s in p["plaetze"][:i]]
    assert not fassung.offen_geblieben(p)


def test_hoehepunkt_nachtraeglich_aendern():
    e = vs.aenderung("Höhepunkt soll der Kuss sein", (), 9)
    assert e["szene_wo"] == [("hoehepunkt", "Kuss")]
    p = baue(m=lied(60, 20))
    assert p["plaetze"][rg.gipfel(p) - 1]["rolle"] == "hoehepunkt"
    assert 1 < rg.gipfel(baue(ablauf={"art": "aus"})) < len(p["plaetze"])


# --- Mit KI ---------------------------------------------------------------------------------------
def antwort(*teile):
    return json.dumps({"idee": "Vom Stall in die Stadt.", "teile": [{"name": n, "bilder": b} for n, b in teile]}, ensure_ascii=False)


def anfrage(clips=None, text="30 Sekunden", **k):
    """Was „monk ablauf“ zeigen würde: (Text, Karte)"""
    da = []

    def zeigen(*x):
        da.append(x)
        raise rg.Gezeigt
    with pytest.raises(rg.Gezeigt):
        baue(text, clips, ablauf={"zeigen": zeigen, "text": text}, **k)
    return da[0]


def nummern(karte, quelle):
    return [b for b, (q, _) in karte.items() if q == quelle]


def karte_fuer(clips, folge):
    _, k = anfrage(clips)
    return k, [nummern(k, f"V_{i:03}.mp4")[0] for i in folge]


FOLGE = [0, 8, 4, 1, 9, 5, 2, 10, 6, 14, 3, 11, 7, 15]


def test_die_wahl_eines_menschen_oder_agenten_gilt():
    clips = drehtag()
    k, b = karte_fuer(clips, FOLGE)
    n = len(baue(clips=clips)["plaetze"])
    b = (b * 2)[:n] if n <= len(b) else b
    p = baue(clips=clips, ablauf={"vorlage": {"antwort": json.loads(antwort(("Stall", b[:6]), ("Stadt", b[6:]))), "karte": k}})
    soll = [k[x][0] for x in b]
    ist = [s["quelle"] for s in p["plaetze"]]
    if n == len(b):
        assert ist == soll
    assert [q for q in ist if q in soll] == soll and p["ablauf"] == {"wer": "Vorlage", "idee": "Vom Stall in die Stadt."}
    assert bloecke([s["teil"] for s in p["plaetze"]]) == ["Stall", "Stadt"]
    assert rg.satz(p).startswith("Idee: Vom Stall in die Stadt.\nAblauf: Stall (")


def test_die_ki_plant_und_bekommt_nur_text(monkeypatch):
    clips = drehtag()
    clips[0].info["ort"] = {"lat": 51.3, "lon": 12.4}
    clips[1].gesprochen = [{"von": 0.0, "bis": 3.0, "text": "Das bleibt aber unter uns"}]
    k, b = karte_fuer(clips, FOLGE)
    server, h = _llm("Gern! " + antwort(("Stall", b[:6]), ("Stadt", b[6:])))
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{server.server_port}/v1")
    p = baue(clips=clips, ablauf={"art": "ki", "text": "30 Sekunden"})
    server.shutdown()
    assert p["ablauf"]["idee"] == "Vom Stall in die Stadt." and p["ablauf"]["wer"] not in ("", "eingebaut")
    assert p["plaetze"][0]["teil"] == "Stall" and p["plaetze"][-1]["teil"] == "Stadt"
    hin = json.dumps(h.anfragen, ensure_ascii=False)
    assert len(h.anfragen) == 1 and "Kuh" in hin and "30 Sekunden" in hin
    for geheim in ("image_url", "51.3", "12.4", "unter uns", "geheim"):
        assert geheim not in hin


@pytest.mark.parametrize("text,status", [("Das kann ich leider nicht.", 200), (antwort(("Teil", ["B900", "B901", "B902"])), 200), ("kaputt", 500), ('{"teile": 5}', 200)])
def test_ohne_brauchbare_antwort_plant_monk_selbst(monkeypatch, text, status):
    server, _ = _llm(text, status)
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setattr("time.sleep", lambda *_: None)
    gesagt = []
    p = baue(ablauf={"art": "ki", "text": "30 Sekunden"}, melde=gesagt.append)
    server.shutdown()
    assert p["ablauf"]["wer"] == "eingebaut" and any("plane den Ablauf selbst" in x for x in gesagt)


def test_eine_vergessene_klammer_schadet_nicht():
    """So hat ein kleines Modell auf dem eigenen Rechner wirklich geantwortet"""
    d = rg.aus_text('```json\n{"idee": "Ein Tag", "teile": [{"name": "Hof", "bilder": ["B1", "B2"]}, {"name": "Tiere", "bilder": ["B3", "B4"}], {"name": "Ende", "bilder": ["B5"]}]}\n```')
    assert d["idee"] == "Ein Tag" and [t["name"] for t in d["teile"]] == ["Hof", "Tiere", "Ende"] and d["teile"][1]["bilder"] == ["B3", "B4"]
    assert rg.aus_text("nichts") is None and rg.aus_text("{kaputt}") is None


def test_unsinn_in_der_antwort_faellt_weg():
    ids = {f"B{i}": i for i in range(1, 9)}
    idee, teile = rg.lies_antwort({"idee": None, "teile": [{"name": "A", "bilder": ["b1", 2, "B2", "B99"]}, "quatsch", {"bilder": ["B3"]}, {"name": "leer", "bilder": []}]}, ids, 6)
    assert idee == "" and teile == [("A", [1, 2]), ("Teil 2", [3])]
    assert rg.lies_antwort({"teile": [{"name": "A", "bilder": ["B1"]}]}, ids, 6) is None           # eins von sechs ist kein Ablauf


@pytest.mark.parametrize("zahlen,n", [((3, 3), 6), ((10, 2), 6), ((1, 1), 9), ((1, 1, 1, 1), 3)])
def test_zu_viele_oder_zu_wenige_bilder_passen_sich_an(zahlen, n):
    z, teile = 0, []
    for i, k in enumerate(zahlen):
        teile.append((f"T{i}", list(range(z, z + k))))
        z += k
    fest, stuecke = rg._verteile(teile, n)
    assert stuecke[0][1] == 0 and stuecke[-1][2] == n and all(a[2] == b[1] for a, b in zip(stuecke, stuecke[1:]))
    assert set(fest) <= set(range(n)) and len(set(fest.values())) == len(fest)
    for t, a, b in stuecke:
        assert {fest[i] for i in range(a, b) if i in fest} <= set(dict(teile)[t])


def test_ohne_bildmodell_reichen_beschreibungen():
    clips = [clip(i, "Kuh", 0, worte=[(0, 8, w)]) for i, w in enumerate(["ein alter Traktor", "Milchkannen im Stall", "ein Hund schläft", "Gewitter über dem Feld", "Kinder am Bach", "die Scheune brennt"])]
    da = []

    def zeigen(*x):
        da.append(x)
        raise rg.Gezeigt
    with pytest.raises(rg.Gezeigt):
        pl.baue(clips, lied(), auftrag.regeln("16 Sekunden"), None, melde=lambda *_: None, ablauf={"zeigen": zeigen, "text": ""})
    assert "Milchkannen im Stall" in da[0][0]


def test_viel_material_bleibt_kurz_genug():
    text, karte = anfrage([clip(i, THEMEN[i % 4], i % 3 / 2) for i in range(160)])
    assert len(text) + len(rg.ANWEISUNG) < mcp.ZEICHEN - 300
    assert len(karte) >= 40 and len({int(q[2:5]) % 4 for q, _ in karte.values()}) == 4


# --- Personen ---------------------------------------------------------------------------------------
def test_gelernte_personen_gehen_ohne_namen_hinaus(monkeypatch):
    from monk import personen
    monkeypatch.setattr(personen, "bekannte", lambda: {"Testname": {"art": "person"}, "Bello": {"art": "tier"}})
    monkeypatch.setattr(personen, "wo", lambda clips, namen, augen=None, blick=None: np.concatenate([np.full(len(c.t), c.name == ("V_001.mp4" if namen == ["Bello"] else "V_002.mp4")) for c in clips]))
    monkeypatch.setattr(personen, "neu_zu_lernen", lambda: [])
    text, _ = anfrage()
    assert "Person 1" in text and "Tier 2" in text and "Testname" not in text and "Bello" not in text


# --- Erklären -----------------------------------------------------------------------------------------
def test_warum_nennt_teil_und_aufgabe():
    p = baue(m=lied(60, 20))
    nr = rg.gipfel(p)
    t = warum.erklaere(p, nr)
    assert p["plaetze"][nr - 1]["teil"] in t and rg.ROLLE["hoehepunkt"] in t
    assert p["plaetze"][nr - 1]["teil"] in warum.kurz(p, nr)


# --- Befehle ------------------------------------------------------------------------------------------
def test_umweg_ueber_einen_chat(ordner, capsys):
    """Ohne Schlüssel: Liste holen, irgendwo einfügen, Antwort zurückgeben"""
    o = str(ordner)
    assert cli.main(["ablauf", o, "16 Sekunden"]) == 0
    t, liste = capsys.readouterr().out, json.loads((ordner / "autovideomonk/ablauf/liste.json").read_text())
    assert "Antworte NUR mit JSON" in t and "B1 |" in t and not list((ordner / "autovideomonk/plaene").glob("plan_v*.json"))
    wahl = list(liste)[::-1]
    f = ordner / "antwort.txt"
    f.write_text("Hier mein Vorschlag:\n" + antwort(("Bunt", wahl)), encoding="utf-8")
    assert cli.main(["mach", o, "16 Sekunden", "--nur-plan", "--ablauf", str(f)]) == 0
    p, t = plan_von(ordner), capsys.readouterr().out
    assert p["ablauf"]["wer"] == "Vorlage" and p["plaetze"][0]["quelle"] == liste[wahl[0]][0] and "Idee: Vom Stall" in t
    assert cli.main(["mach", o, "16 Sekunden", "--nur-plan", "--ablauf", antwort(("Bunt", wahl))]) == 0          # so schickt es ein Agent
    assert plan_von(ordner)["plaetze"][0]["quelle"] == liste[wahl[0]][0]
    assert cli.main(["mach", o, "16 Sekunden", "--nur-plan", "--ablauf", "gibtsnicht.txt"]) != 0
    assert cli.main(["mach", o, "16 Sekunden", "--nur-plan", "--ablauf", "{}"]) != 0
    assert "Fass" not in capsys.readouterr().err


def test_antwort_ohne_liste_sagt_was_fehlt(ordner, capsys):
    assert cli.main(["mach", str(ordner), "16 Sekunden", "--nur-plan", "--ablauf", antwort(("A", ["B1"]))]) != 0
    assert "monk ablauf" in "".join(capsys.readouterr())


# --- Namen der Themen --------------------------------------------------------------------------------
def test_unpassender_name_wird_nicht_vergeben(monkeypatch):
    """Im zweiten Haufen zeigt jedes Bild etwas anderes. Im Mittel liegt „Museum“ vorn, aber kein Bild zeigt eines."""
    from monk.sehen import ETIKETTEN
    w = np.zeros((10, len(ETIKETTEN)))
    w[:5, ETIKETTEN.index("Kuh")] = .2
    for i in range(5, 10):
        w[i, ETIKETTEN.index("Museum")] = .1
        w[i, [ETIKETTEN.index(x) for x in ("Auto", "Boot", "Küche", "Wald", "Feuer", "Zug", "Haus")][i - 5:i - 2]] = .12
    monkeypatch.setattr(rg, "_worte", lambda es, augen: w)
    assert rg.namen(None, np.array([0] * 5 + [1] * 5), None) == {0: "Kuh", 1: "Verschiedenes"}
