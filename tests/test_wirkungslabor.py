"""Wirkungslabor: Speicherung, Zuordnung, Auswertung, Bericht, Adapter."""
import json

import pytest

from wirkungslabor.adapters import MonkPlanAdapter
from wirkungslabor.cli import main as cli_main
from wirkungslabor.analysis import gruppen_auswertung, sitzungs_mittel
from wirkungslabor.experiment import zuordnung
from wirkungslabor.model import Experiment, Messung, Sitzung, Variante
from wirkungslabor.report import bericht_markdown
from wirkungslabor.storage import experiment_laden, experiment_speichern, sitzung_speichern


def _experiment():
    return Experiment(id="exp-001", titel="Schnittdichte", hypothese="Ruhiger Schnitt erhöht Verstehen.", design="between", seed=42,
                      varianten=[Variante(id="ruhig", name="Ruhig"), Variante(id="schnell", name="Schnell")])


def test_speicherung_atomar_und_roundtrip(tmp_path):
    experiment = _experiment()
    pfad = experiment_speichern(tmp_path, experiment)
    assert pfad.exists()
    assert experiment_laden(tmp_path, "exp-001").titel == "Schnittdichte"
    sitzung = Sitzung(id="S001", experiment_id="exp-001", variante_id="ruhig", messungen=[Messung(konstrukt="arousal", wert=3)])
    sitzung_speichern(tmp_path, sitzung)
    assert (tmp_path / "sitzungen" / "S001.json").exists()
    assert not list(tmp_path.rglob("*.tmp"))


def test_zuordnung_reproduzierbar():
    experiment = _experiment()
    a = zuordnung(experiment, "S001")
    b = zuordnung(experiment, "S001")
    assert a == b
    assert a["variante_id"] in ("ruhig", "schnell")
    assert a["seed"] == 42
    within = Experiment(id="exp-002", titel="Within", design="within", seed=7, varianten=[Variante(id="a", name="A"), Variante(id="b", name="B"), Variante(id="c", name="C")])
    reihenfolge = zuordnung(within, "S001")
    assert sorted(reihenfolge["reihenfolge"]) == ["a", "b", "c"]
    assert zuordnung(within, "S001") == reihenfolge


def test_auswertung_sitzung_zuerst():
    sitzungen = [
        Sitzung(id="S001", experiment_id="exp-001", variante_id="ruhig", messungen=[Messung(konstrukt="arousal", wert=2), Messung(konstrukt="arousal", wert=4)]),
        Sitzung(id="S002", experiment_id="exp-001", variante_id="ruhig", messungen=[Messung(konstrukt="arousal", wert=6)]),
        Sitzung(id="S003", experiment_id="exp-001", variante_id="schnell", messungen=[Messung(konstrukt="arousal", wert=9)]),
    ]
    assert sitzungs_mittel(sitzungen[0]) == {"arousal": 3.0}
    gruppen = gruppen_auswertung(sitzungen)
    assert gruppen["ruhig"]["arousal"] == {"n": 2, "mittel": 4.5, "min": 3.0, "max": 6.0, "streuung": pytest.approx(2.1213, abs=1e-4)}
    assert gruppen["schnell"]["arousal"]["n"] == 1


def test_bericht_ohne_gesamtnote():
    experiment = _experiment()
    sitzungen = [Sitzung(id="S001", experiment_id="exp-001", variante_id="ruhig", messungen=[Messung(konstrukt="valence", wert=4)])]
    markdown = bericht_markdown(experiment, sitzungen)
    assert "Deskriptiv, nicht kausal" in markdown
    assert "Keine Gesamtnote" in markdown
    assert "Gesamtnote:" not in markdown
    assert "Gefühlswert:" not in markdown
    assert "p-Wert" in markdown or "p-Werte" in markdown


def test_adapter_liest_plan_nur(tmp_path):
    plan = {"version": 1, "fps": 25, "bilder": 100, "format": "16:9", "groesse": [1920, 1080], "musik": {"datei": "lied.mp3"}, "auftrag": {"tempo": 0.7},
            "plaetze": [{"nr": 1, "von": 0, "bis": 50, "quelle": "a.mp4", "ab_s": 0, "uebergang": "schnitt", "effekt": None},
                        {"nr": 2, "von": 50, "bis": 100, "quelle": "b.mp4", "ab_s": 1, "uebergang": "weich", "effekt": "zeitlupe"}]}
    pfad = tmp_path / "plan_v001.json"
    pfad.write_text(json.dumps(plan), encoding="utf-8")
    vorher = pfad.read_text(encoding="utf-8")
    variante = MonkPlanAdapter.variante_aus_plan("ruhig", "Ruhig", pfad)
    assert pfad.read_text(encoding="utf-8") == vorher
    assert variante.artefakt["szenen"] == 2
    assert variante.artefakt["dauer_s"] == 4.0
    assert variante.artefakt["schnittdichte"] == 0.5
    assert variante.artefakt["uebergaenge"] == {"schnitt": 1, "weich": 1}


def test_cli_root_vor_und_nach_befehl(tmp_path):
    lab = tmp_path / "lab"
    assert cli_main(["--root", str(lab), "init"]) == 0
    assert (lab / "experimente").is_dir()
    assert cli_main(["experiment", "new", "--root", str(lab), "--titel", "T", "--seed", "1"]) == 0
    assert (lab / "experimente" / "exp-001.json").is_file()
    assert cli_main(["--root", str(lab), "status"]) == 0


from wirkungslabor.app import baue_app
from wirkungslabor.rahmen import CodeZugang, Nein, Rahmen, Request, bereich, seite_und_regel


def _req(method="GET", path="/", body=b"", headers=None, query=None):
    h = {"host": "127.0.0.1:8430"}
    if headers:
        h.update(headers)
    return Request(method=method, path=path, query=query or {}, headers={k.lower(): v for k, v in h.items()}, body=body, client="127.0.0.1")


def test_rahmen_router_und_fehler():
    app = Rahmen()

    @app.get("/api/experimente/{id}")
    def detail(req):
        return {"id": req.params["id"]}

    r = app.handle(_req(path="/api/experimente/exp-001"))
    assert r.status == 200 and r.koerper() == b'{"id": "exp-001"}'
    assert app.handle(_req(path="/gibt-es-nicht")).status == 404
    assert app.handle(_req(method="POST", path="/api/experimente/exp-001", body=b"{}",
                            headers={"content-type": "application/json"})).status == 405
    fremd = _req(path="/api/experimente/exp-001", headers={"host": "boese.example"})
    assert app.handle(fremd).status == 400


def test_rahmen_bereich_und_csp():
    assert bereich(None, 100) is None
    assert bereich("bytes=10-19", 100) == (10, 19)
    assert bereich("bytes=-5", 100) == (95, 99)
    with pytest.raises(Nein):
        bereich("bytes=200-201", 100)
    html, regel = seite_und_regel("<style>x{}</style><script>1</script>")
    assert html.startswith(b"<style>")
    assert "sha256-" in regel and "form-action 'self'" in regel


def test_rahmen_codezugang():
    zugang = CodeZugang("123456")
    token = zugang.anmelden("123 456", "127.0.0.1")
    assert zugang.gilt(token)
    assert not zugang.gilt(token + "x")
    with pytest.raises(Nein):
        zugang.anmelden("000000", "127.0.0.1")


def test_app_ohne_netz(tmp_path):
    app = baue_app(tmp_path / "lab")
    r = app.handle(_req(method="POST", path="/api/experimente", body=json.dumps({"titel": "T"}).encode(),
                         headers={"content-type": "application/json"}))
    assert r.status == 201
    assert app.handle(_req(path="/api/experimente/exp-001")).status == 200
    start = app.handle(_req(path="/"))
    assert start.status == 200 and b"Wirkungslabor" in start.koerper()
    assert "content-security-policy" in {k.lower() for k in start.headers}
