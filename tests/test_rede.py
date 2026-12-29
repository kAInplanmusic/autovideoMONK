"""Sprechvideo: Mitschreiben auf dem eigenen Rechner, Pausen, Füllwörter und doppelte Anläufe heraus."""
import json
from types import SimpleNamespace

import numpy as np
import pytest
from hilfen import laute, plan_von, ton_von, video_mit_ton

from monk import MonkFehler, cli, rede, sprache, wissen

TEXT = [
    (.6, "Hallo und willkommen in meiner Werkstatt."), (4.5, "Heute zeige ich, ähm, wie das geht."), (9.5, "Zuerst braucht ihr."),
    (12.5, "Zuerst braucht ihr gutes Werkzeug und Geduld."), (17.5, "Danke fürs Zuschauen."),
]


def mitschrift(text=TEXT):
    aus = []
    for ab, satz in text:
        w, t = [], ab
        for x in satz.split():
            d = .12 + .035 * len(x)
            w.append([round(t, 2), round(t + d, 2), x])
            t += d + (.4 if "ähm" in x else .06)
        aus.append({"von": w[0][0], "bis": w[-1][1], "text": satz, "worte": w})
    return aus


@pytest.fixture
def werkstatt(tmp_path, monkeypatch):
    m = mitschrift()
    o = tmp_path / "Rede"
    o.mkdir()
    video_mit_ton(o / "reden.mp4", laute([w for s in m for w in s["worte"]], 21))
    gehoert = []

    class Ohr:
        def __init__(self, melde=print):
            pass

        def hoere(self, x, sprache="de", fort=None):
            gehoert.append(len(x))
            return m + [{"von": 20.0, "bis": 20.6, "text": "Untertitel im Nichts", "worte": [[20.0, 20.3, "Untertitel"], [20.3, 20.6, "Nichts"]]}]     # erfunden, dort ist es still
    monkeypatch.setattr(sprache, "Ohr", Ohr)
    return o, m, gehoert


def test_rede_schneidet_pausen_fueller_und_anlaeufe(werkstatt, capsys):
    o, m, gehoert = werkstatt
    assert cli.main(["rede", str(o), "--text"]) == 0
    aus = capsys.readouterr().out
    assert "doppelt, besser in Satz 4" in aus and "[ähm,]" in aus and "Nichts" not in aus
    assert not (o / "autovideomonk" / "plaene").exists() or not list((o / "autovideomonk" / "plaene").glob("*.json"))
    assert cli.main(["rede", str(o), "--vorschau", "--untertitel"]) == 0
    p = plan_von(o)
    assert len(gehoert) == 1                    # einmal gehört, dann gemerkt
    assert p["auftrag"]["bauart"] == "rede" and all(s["originalton"] for s in p["plaetze"])
    text = " ".join(s["grund"] for s in p["plaetze"])
    assert "ähm" not in text and text.count("Zuerst braucht ihr") == 1 and "Geduld" in text
    behalten = [w for i, s in enumerate(m) if i != 2 for w in s["worte"] if "ähm" not in w[2]]
    for a, b, w in behalten:                    # jedes Wort steht vollständig in genau einem Stück
        assert sum(s["ab_s"] <= a + .01 and b - .01 <= s["ab_s"] + (s["bis"] - s["von"]) / p["fps"] for s in p["plaetze"]) == 1, w
    fueller = next(w for w in m[1]["worte"] if "ähm" in w[2])
    assert not any(s["ab_s"] < (fueller[0] + fueller[1]) / 2 < s["ab_s"] + (s["bis"] - s["von"]) / p["fps"] for s in p["plaetze"])
    assert sum(b - a for a, b, _ in behalten) < p["bilder"] / p["fps"] < 14
    fertig = next((o / "autovideomonk" / "fertig").glob("*.mp4"))
    assert abs(len(ton_von(fertig)) / 16000 - p["bilder"] / p["fps"]) < .1


def test_auswahl_von_hand_und_skript(werkstatt):
    o, _, _ = werkstatt
    cli.main(["rede", str(o), "--nur", "1,5", "--vorschau"])
    assert "Hallo" in (t := " ".join(s["grund"] for s in plan_von(o)["plaetze"])) and "Danke" in t and "Heute" not in t
    (o / "skript.txt").write_text("Danke fürs Zuschauen.\n\nZuerst braucht ihr gutes Werkzeug und Geduld.\nDas hat niemand gesagt, wirklich nicht.\n")
    cli.main(["rede", str(o), "--skript", "skript.txt", "--vorschau"])
    p = plan_von(o)
    t = " ".join(s["grund"] for s in p["plaetze"])
    assert t.index("Danke") < t.index("Geduld") and "Hallo" not in t
    assert any("Das hat niemand gesagt" in h for h in p["hinweise"])
    assert cli.main(["rede", str(o), "--nur", "99", "--vorschau"]) == 2


def test_aendern_eines_sprechvideos(werkstatt, capsys):
    o, _, _ = werkstatt
    cli.main(["rede", str(o), "--vorschau"])
    n = len(plan_von(o)["plaetze"])
    assert cli.main(["aendere", str(o), "Szene 1 raus, schwarzweiß", "--vorschau"]) == 0
    p = plan_von(o)
    assert len(p["plaetze"]) == n - 1 and p["auftrag"]["bauart"] == "rede"
    capsys.readouterr()
    assert cli.main(["aendere", str(o), "schneller", "--vorschau"]) == 2            # nach Worten geschnitten, das Tempo steht fest
    assert plan_von(o)["version"] == p["version"]


def test_wiederholte_woerter_und_kurze_saetze():
    w = lambda t: [[i, i + .5, x] for i, x in enumerate(t.split())]
    assert rede._wiederholt(w("wir haben, wir haben das gebaut")) == {0, 1}
    assert not rede._wiederholt(w("das ist sehr sehr gut"))
    s = [{"quelle": "a", "worte": w(t), "text": t, "nr": i} for i, t in enumerate(["Ja genau.", "Ja sicher.", "Das ist die Bohrmaschine.", "Das ist die Fräse."], 1)]
    assert not [x for x in rede.doppelte(s) if "raus" in x]


def test_nummern():
    assert rede.nummern(["3,5-7"], 9) == {3, 5, 6, 7}
    with pytest.raises(MonkFehler):
        rede.nummern(["12"], 9)


def test_untertitel_mit_echten_wortzeiten():
    c = SimpleNamespace(name="a", gesprochen=mitschrift())
    plan = {"fps": 25, "groesse": [1080, 1920], "plaetze": [{"von": 0, "bis": 100, "quelle": "a", "ab_s": .4, "originalton": True}]}
    z = wissen.untertitel(plan, [c])
    assert z[0][2].startswith("Hallo") and abs(z[0][0] - .2) < .1 and all(a < b <= 4.0 for a, b, _ in z)


def test_ohne_sprachpaket_klare_auskunft(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sprache, "da", lambda: False)
    video_mit_ton(tmp_path / "a.mp4", laute([[.5, 1, "Hallo"]], 3))
    assert cli.main(["rede", str(tmp_path)]) == 2
    assert "install.sh --sprache" in capsys.readouterr().err


def test_erfundenes_faellt_weg():
    t = lambda text, still=.1, sicher=-.3: SimpleNamespace(text=text, no_speech_prob=still, avg_logprob=sicher)
    assert sprache._erfunden(t("Untertitel der Amara.org-Community")) and sprache._erfunden(t("Vielen Dank.", .9, -1.2))
    assert not sprache._erfunden(t("Vielen Dank fürs Zuschauen"))


def test_sprachmodell_sieht_nur_text(werkstatt, monkeypatch):
    o, _, _ = werkstatt
    gesehen = []
    monkeypatch.setattr("monk.router.frage_json", lambda n, *a, **k: gesehen.append(n) or {"saetze": [1, 5], "nummern": [1, 5]})
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:1/v1")
    cli.main(["rede", str(o), "--auswahl", "nur Begrüßung und Abschied", "--vorschau"])
    assert gesehen and "image_url" not in json.dumps(gesehen) and str(o) not in json.dumps(gesehen)
    t = " ".join(s["grund"] for s in plan_von(o)["plaetze"])
    assert "Hallo" in t and "Danke" in t and "Heute" not in t


def test_ton_beginnt_mit_dem_bild(tmp_path):
    from monk.material import einlesen
    from monk.projekt import Projekt
    x = laute([[1.0, 1.5, "Test"], [2.2, 2.8, "Zwei"]], 4)
    video_mit_ton(tmp_path / "a.mp4", x)
    c = einlesen(Projekt(tmp_path), None, lambda *a: 0)[0][0]
    y = sprache.ton(c)
    laut = np.flatnonzero(np.abs(y) > .02) / 16000
    assert abs(laut[0] - 1.0) < .03


@pytest.mark.parametrize("text, wort, rest", [
    ("jede Stelle, an der jemand Farbe sagt", "Farbe", ""),
    ("Zeig alle Stellen, an denen ich „eigentlich“ sage, hochkant", "eigentlich", "hochkant"),
    ("alle Stellen wo das Wort Nadel fällt", "Nadel", ""),
    ("every time someone says black ink", "black ink", ""),
    ("Zusammenschnitt vom Wort Farbe, mit Untertiteln", "Farbe", "mit Untertiteln"),
])
def test_wortwunsch(text, wort, rest):
    assert rede.wortwunsch(text) == (wort, rest)


@pytest.mark.parametrize("text", ["alle Stellen mit der Nadel", "30 Sekunden, am Anfang die Werkstatt", "alle Songs", "jede Szene zwei Sekunden", "alle Clips vom Samstag", "Zusammenschnitt vom Sommer"])
def test_kein_wortwunsch(text):
    assert rede.wortwunsch(text) is None


def test_zusammenschnitt_nach_wort(werkstatt, capsys):
    o, m, _ = werkstatt
    assert cli.main(["mach", str(o), "--vorschau", "jede Stelle, an der jemand braucht sagt"]) == 0
    p = plan_von(o)
    woerter = [w for s in m for w in s["worte"] if w[2] == "braucht"]
    assert len(p["plaetze"]) == len(woerter) == 2 and p["auftrag"]["wort"] == "braucht"
    for s, (a, b, _) in zip(p["plaetze"], woerter):
        ende = s["ab_s"] + (s["bis"] - s["von"]) / p["fps"]
        assert a - .25 < s["ab_s"] <= a + .02 and b - .02 <= ende < b + .25
    assert "2 Mal" in capsys.readouterr().out
    assert cli.main(["rede", str(o), "--wort", "Gedult"]) == 2
    assert "geduld" in capsys.readouterr().err
    assert len(rede.fundstellen([{"worte": [[0, 1, "Die"], [1, 2, "Farben,"], [2, 3, "Hautfarbe"]]}], "Farbe")) == 1


def test_zu_frueh_angesetztes_wort_bleibt_ganz():
    """Whisper dehnt Wörter in die Pause davor. Die Mitte liegt dann in der Stille, und vom Wort blieb nur ein Rest."""
    import numpy as np

    from monk import rede
    sr, r = rede.sp.SR, np.random.default_rng(1)
    x = r.normal(size=5 * sr) * .0005
    for a, b in ((.3, 1.0), (2.05, 2.5), (2.55, 3.0), (3.05, 4.0)):           # könnte – (Pause) – Naja – nur dieses – Reden
        x[int(a * sr):int(b * sr)] += r.normal(size=int(b * sr) - int(a * sr)) * .1
    worte = [[.3, 1.0, "könnte"], [1.55, 2.46, "Naja,"], [2.6, 3.0, "ähm"], [3.05, 4.0, "Reden"]]
    s = {"nr": 1, "quelle": "a.mp4", "worte": worte, "text": ""}
    teile = rede.stuecke([s], {"a.mp4": rede.Ton(x.astype(np.float32))})
    naja = next(t for t in teile if "Naja," in t[3])
    assert naja[1] < 2.05 and naja[2] > 2.45, teile


def _ton(dauer, *laut):
    import numpy as np

    from monk import rede
    sr, r = rede.sp.SR, np.random.default_rng(1)
    x = r.normal(size=int(dauer * sr)) * .0005
    for a, b, pegel in laut:
        x[int(a * sr):int(b * sr)] += r.normal(size=int(b * sr) - int(a * sr)) * pegel
    return rede.Ton(x.astype(np.float32))


def test_schnitt_nicht_mitten_im_wort():
    """„auf|grund“: Vor dem g ist es kurz still. Das ist keine Pause, geschnitten wird an der Wortgrenze."""
    from monk import rede
    ton = _ton(4, (.3, 1.36, .1), (1.44, 1.6, .1), (1.6, 1.9, .06), (1.9, 3.5, .1))
    worte = [[.3, 1.0, "ablehne"], [1.0, 1.6, "aufgrund,"], [1.62, 1.9, "äh,"], [1.95, 3.5, "Vermutungen"]]
    teile = rede.stuecke([{"nr": 1, "quelle": "a", "worte": worte, "text": ""}], {"a": ton})
    assert "aufgrund," in teile[0][3] and 1.5 < teile[0][2] < 1.75, teile
    assert ton.luecke(1.0, 1.8)[0] < 1.45                                # ohne Wortgrenze gilt weiter die längste Stille


def test_wort_ohne_laenge_bleibt():
    """Kurze Wörter bekommen von Whisper manchmal die Länge null. Gesagt sind sie trotzdem."""
    from types import SimpleNamespace as N

    from monk import rede
    ton = _ton(5, (.3, 1.0, .1), (1.1, 1.4, .1), (1.5, 2.4, .1))
    clip = lambda *w: N(name="a", gesprochen=[{"worte": [list(x) for x in w]}])
    assert rede.saetze(clip((.3, 1.0, "wegen"), (1.4, 1.4, "von"), (1.5, 2.4, "Regen")), ton)[0]["worte"][1] == [1.1, 1.4, "von"]
    assert rede.saetze(clip((.3, 1.0, "wegen"), (4.4, 4.4, "von")), ton)[0]["text"] == "wegen"            # dort ist es still
