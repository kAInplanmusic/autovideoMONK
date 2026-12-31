"""Etappe 2 aus TODO.md: lange Aufnahmen, deine Zustimmung, geprüfte Stände, feste Pakete, geprüfte Modelle"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tracemalloc
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from hilfen import ff, laute, video_mit_ton

from monk import MonkFehler, aktuell, app as ap, cli, erlaubnis, ff as f_, kamera, mcp, musik, router, sehen, sprache, tagebuch
from monk.ff import sonde

WURZEL = Path(__file__).resolve().parents[1]


def _clip(f):
    return SimpleNamespace(pfad=f, name=f.name, info=sonde(f))


def _spitze(tat):
    tracemalloc.start()
    try:
        r = tat()
        return r, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


# --- 2.1 Lange Aufnahmen --------------------------------------------------------------------------
def test_kamerabewegung_haelt_nie_den_ganzen_film(tmp_path):
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=8:d=150", "-c:v", "libx264", "-preset", "ultrafast", tmp_path / "a.mp4")
    c = _clip(tmp_path / "a.mp4")
    w, spitze = _spitze(lambda: kamera.miss(c))
    assert len(w) == pytest.approx(150 * kamera.JE_S, abs=2)
    assert spitze < 12e6, f"{spitze / 1e6:.0f} MB"           # am Stück wären es 35


def test_ton_liegt_nur_einmal_im_speicher(tmp_path):
    ff("-f", "lavfi", "-i", "anoisesrc=d=300:r=22050:a=.2", tmp_path / "a.wav")
    x, spitze = _spitze(lambda: musik.lade(tmp_path / "a.wav"))
    assert len(x) == 300 * 22050 and spitze < 1.35 * x.nbytes, f"{spitze / x.nbytes:.2f}-fach"
    roh = np.frombuffer(f_.ffmpeg("-i", tmp_path / "a.wav", "-ac", 1, "-ar", 22050, "-f", "f32le", "-", roh=True), np.float32)
    assert np.array_equal(x, roh)


def test_stuecke_melden_fehler_und_lassen_nichts_laufen(tmp_path, monkeypatch):
    with pytest.raises(MonkFehler, match="ffmpeg-Fehler"):
        list(f_.ffmpeg_stuecke(100, "-i", tmp_path / "gibtsnicht.mp4", "-f", "rawvideo", "-"))
    alle, echt = [], subprocess.Popen
    monkeypatch.setattr(f_.subprocess, "Popen", lambda *a, **k: alle.append(echt(*a, **k)) or alle[-1])
    for _ in f_.ffmpeg_stuecke(1000, "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25", "-f", "rawvideo", "-"):
        break
    import gc
    gc.collect()
    assert alle[0].poll() is not None


def test_langes_wird_in_stuecken_mitgeschrieben(tmp_path, monkeypatch):
    """Geschnitten wird in einer Pause, jedes Wort kommt genau einmal und zur richtigen Zeit"""
    worte = [[a, a + .6, f"w{i}"] for i, a in enumerate(np.arange(.5, 39, 1.3))]
    video_mit_ton(tmp_path / "a.mp4", laute(worte, 40))
    c, laengen = _clip(tmp_path / "a.mp4"), []

    class Ohr:
        def hoere(self, x, sprache="de", fort=lambda s: None):
            laengen.append(len(x) / sprache_.SR)
            laut = np.abs(x) > .02
            aus = []
            for i in np.flatnonzero(laut):
                if not aus or i / sprache_.SR - aus[-1][1] > .3:
                    aus.append([i / sprache_.SR, i / sprache_.SR])
                aus[-1][1] = i / sprache_.SR
            return [{"von": a, "bis": b, "text": "x", "worte": [[a, b, "x"]]} for a, b in aus]
    sprache_ = sprache
    monkeypatch.setattr(sprache, "STUECK_S", 12, raising=False)
    monkeypatch.setattr(sprache, "SUCHE_S", 3, raising=False)
    d = sprache.schreibe_mit(c, Ohr(), melde=lambda *a: None)
    assert len(laengen) > 2 and max(laengen) <= 12 * 1.25 + .1
    assert len(d) == len(worte)
    assert np.allclose([z["worte"][0][0] for z in d], [w[0] for w in worte], atol=.06) and all(z["von"] == z["worte"][0][0] for z in d)


# --- 2.2 Zustimmung ---------------------------------------------------------------------------------
@pytest.fixture
def eigen(monkeypatch, tmp_path):
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e" / "einstellungen.env"))
    o = tmp_path / "Dreh"
    o.mkdir()
    return o


def test_agent_kann_sich_die_erlaubnis_nicht_selbst_geben(eigen, monkeypatch, capsys):
    ruf = lambda: mcp.antworte({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "beschreibe", "arguments": {"ordner": str(eigen)}}})["result"]
    gestartet = []
    monkeypatch.setattr(mcp, "starte", lambda b: gestartet.append(b) or (1, None))
    monkeypatch.setattr(mcp, "stand", lambda *a: ("gut", False))
    a = ruf()
    assert a["isError"] and "monk erlaube" in a["content"][0]["text"] and not gestartet
    assert "mensch_hat_zugestimmt" not in json.dumps(mcp._liste()) and not [n for n in mcp.WERKZEUGE if "erlaub" in n]
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert cli.main(["erlaube", str(eigen)]) == 2 and not erlaubnis.erlaubt(eigen)          # ohne Mensch vor dem Bildschirm
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda *a: "nein")
    assert cli.main(["erlaube", str(eigen)]) == 0 and not erlaubnis.erlaubt(eigen)
    monkeypatch.setattr("builtins.input", lambda *a: "ja")
    assert cli.main(["erlaube", str(eigen)]) == 0 and erlaubnis.erlaubt(eigen)
    assert not ruf()["isError"] and gestartet == [["beschreibe", "--", str(eigen)]]
    capsys.readouterr()
    assert cli.main(["erlaube"]) == 0 and str(eigen) in capsys.readouterr().out
    assert cli.main(["erlaube", str(eigen), "--weg"]) == 0 and not erlaubnis.erlaubt(eigen) and ruf()["isError"]


def test_zugangsdaten_stehen_nicht_im_tagebuch(eigen, monkeypatch):
    monkeypatch.setattr(router, "quellen", lambda: [("router", "KI-Server")])
    for u, soll in (("https://ich:geheim@ki.example:8443/v1?key=geheim", "ki.example:8443"), ("http://localhost:3001/v1", "localhost:3001"), ("https://ki.example/geheim/v1", "ki.example"),
                    ("http://ki.example:geheim/v1", "KI-Server")):
        monkeypatch.setenv("MONK_LLM_URL", u)
        gemerkt = []
        monkeypatch.setattr(tagebuch, "halte_fest", lambda *a: gemerkt.append(a))
        erlaubnis.geht_hinaus(eigen, "Standbilder aus 2 Clips")
        assert soll in gemerkt[0][3] and "geheim" not in str(gemerkt), u


def test_kaputte_erlaubnis_heisst_nein(eigen):
    erlaubnis.setze(eigen, True)
    assert erlaubnis.erlaubt(eigen) and not erlaubnis.erlaubt(eigen.parent)
    erlaubnis._datei().write_text("{halb")
    assert not erlaubnis.erlaubt(eigen)
    erlaubnis.setze(eigen, True)
    assert erlaubnis.erlaubt(eigen)


def test_erlauben_am_handy(drin, tmp_path, monkeypatch):
    drin.json("POST", "/api/projekte", {"name": "A"})
    o = drin.app.ablage.haupt / "A"
    s = lambda: drin.json("GET", "/api/projekt?p=A")[1]["netz"]
    assert s() == {"da": False, "erlaubt": False}
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:1/v1")
    assert drin("POST", "/api/erlaube", {"p": "A", "an": True})[0] == 200 and s() == {"da": True, "erlaubt": True} and erlaubnis.erlaubt(o)
    assert drin("POST", "/api/erlaube", {"p": "A", "an": "ja"})[0] == 400
    assert drin("POST", "/api/erlaube", {"p": "A", "an": False})[0] == 200 and not erlaubnis.erlaubt(o)
    drin("POST", "/api/erlaube", {"p": "A", "an": True})
    assert drin("POST", "/api/umbenennen", {"p": "A", "name": "B"})[0] == 200
    assert erlaubnis.erlaubt(o.with_name("B")) and not erlaubnis.erlaubt(o)
    assert drin("POST", "/api/loeschen", {"p": "B", "projekt": True})[0] == 200 and not erlaubnis.erlaubt(o.with_name("B"))        # ein neues B fängt ohne an


@pytest.mark.parametrize("befehl", [["beschreibe", "{}"], ["mitschreiben", "{}", "--server"], ["blick", "{}"], ["mach", "{}", "4 Sekunden", "--zweiter-blick"],
                                    ["erzeuge", "{}", "bild", "Haus", "--vorlage", "a.mp4@0"]])
def test_ohne_mensch_und_ohne_erlaubnis_geht_nichts_hinaus(ordner, monkeypatch, capsys, befehl):
    """Hermes tippt den Befehl in ein Terminal ohne Menschen davor"""
    if befehl[0] == "blick":
        assert cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"]) == 0
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    monkeypatch.setattr(router, "_ruf", lambda *a, **k: pytest.fail("Etwas ging hinaus"))
    assert cli.main([x.format(ordner) for x in befehl]) == 2 and "monk erlaube" in capsys.readouterr().err


def test_was_hinausging_steht_im_tagebuch(eigen, monkeypatch):
    from monk import wissen
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setattr(wissen, "_streifen", lambda c, nr: __import__("PIL.Image").Image.new("RGB", (20, 20)))
    monkeypatch.setattr(router, "frage_json", lambda *a, **k: {"clips": [{"nr": 1, "beschreibung": "Haus", "stichworte": []}]})
    ff("-f", "lavfi", "-i", "color=red:s=64x64:r=5:d=1", eigen / "a.mp4")
    from monk.projekt import Projekt
    wissen.beschreibe(Projekt(eigen), [_clip(eigen / "a.mp4")], lambda *a: None)
    t = [e for e in tagebuch.suche("Standbilder")[0] if e["art"] == "ausgang"]
    assert len(t) == 1 and "1 Clip" in t[0]["text"] and "127.0.0.1" in t[0]["text"]


# --- 2.3 Nur geprüfte Stände -------------------------------------------------------------------------
from test_aktuell import quelle  # noqa: E402, F401


def test_nimmt_nur_den_geprueften_stand(quelle, capsys):  # noqa: F811
    neu, alt, hier, t = quelle
    marke = lambda n, s: subprocess.run(["git", "-C", str(t / "github"), "tag", n, s], check=True)
    gut = neu("Geprüft")
    marke("geprueft-2026-12-28-1", gut)
    neu("Noch ungeprüft")
    assert cli.main(["aktualisieren"]) == 0 and hier() == gut
    aus = capsys.readouterr().out
    assert "Geprüft" in aus and "Noch ungeprüft" not in aus
    assert cli.main(["aktualisieren"]) == 0 and hier() == gut
    aus = capsys.readouterr().out
    assert "neuesten geprüften Stand" in aus and "1 Neuerung" in aus and "noch nicht" in aus
    spaeter = neu("Später")
    marke("geprueft-2026-12-29-1", spaeter)
    assert cli.main(["aktualisieren"]) == 0 and hier() == spaeter


def test_marke_ausserhalb_von_main_zaehlt_nicht(quelle):  # noqa: F811
    neu, alt, hier, t = quelle
    g = lambda *a: subprocess.run(["git", "-C", str(t / "github"), *a], check=True, capture_output=True)
    g("tag", "geprueft-2026-12-28-1", alt)
    g("checkout", "-qb", "fremd")
    neu("Fremd")
    g("tag", "geprueft-2026-12-30-1")
    g("checkout", "-q", "main")
    assert cli.main(["aktualisieren"]) == 0 and hier() == alt


def test_zurueck_geht_es_nie_von_selbst(quelle):  # noqa: F811
    neu, alt, hier, t = quelle
    subprocess.run(["git", "-C", str(t / "github"), "tag", "geprueft-2026-12-28-1", alt], check=True)
    weiter = neu("Neues")
    subprocess.run(["git", "-C", str(t / "hier"), "pull", "-q", "origin", "main"], check=True)
    assert cli.main(["aktualisieren"]) == 0 and hier() == weiter


# --- 2.4 Feste Pakete ----------------------------------------------------------------------------------
def _liste(name):
    t = (WURZEL / name).read_text(encoding="utf-8")
    return re.findall(r"^([\w.-]+)==(\S+)(?: ; (.+?))? \\$", t, re.M), t


@pytest.mark.parametrize("name", ["pakete.txt", "pakete-sprache.txt"])
def test_paketliste_nennt_alles_mit_pruefsumme(name):
    eintraege, t = _liste(name)
    assert len(eintraege) > 50 and t.count("--hash=sha256:") > len(eintraege)
    for block in re.split(r"\n(?=[\w.-]+==)", t[t.index("\n", t.rindex("# ", 0, t.index("=="))) + 1:]):
        if "==" in block:
            assert "--hash=sha256:" in block, block[:80]
    norm = lambda n: re.sub(r"[-_.]+", "-", n).lower()
    da = {norm(n) for n, *_ in eintraege}
    soll = re.findall(r'^\s+"([\w.-]+)[><=]', (WURZEL / "pyproject.toml").read_text(encoding="utf-8").split("dependencies = [")[1].split("]")[0], re.M)
    assert soll and {norm(x) for x in soll} <= da and {"pip", "setuptools"} <= da


def test_beide_paketlisten_passen_zusammen():
    kurz, lang = set(_liste("pakete.txt")[0]), set(_liste("pakete-sprache.txt")[0])
    assert kurz <= lang and any(n == "faster-whisper" for n, *_ in lang - kurz)


def test_installieren_nimmt_die_feste_liste():
    s = (WURZEL / "install.sh").read_text(encoding="utf-8")
    assert "--require-hashes" in s and "--no-deps" in s and "--no-build-isolation" in s


# --- 2.5 Modelle --------------------------------------------------------------------------------------
@pytest.fixture
def netz(tmp_path, monkeypatch):
    """Hugging Face im Kleinen: Der Lader kopiert aus diesem Ordner"""
    o = tmp_path / "netz"
    o.mkdir()
    monkeypatch.setattr(sehen, "LADER", f"import sys,shutil,os\nfor f in sys.argv[4:]:\n    z=os.path.join(sys.argv[3],f)\n    os.makedirs(os.path.dirname(z),exist_ok=True)\n    shutil.copy(os.path.join({str(o)!r},f),z)\n")
    return o


def test_falsches_modell_wird_nie_benutzt(netz, tmp_path):
    (netz / "gut.bin").write_bytes(b"gut")
    (netz / "schlecht.bin").write_bytes(b"untergeschoben")
    summe = lambda b: hashlib.sha256(b).hexdigest()
    ort = tmp_path / "modell"
    lade = lambda **d: sehen.hole("a/b", "x", d, ort, 100, "Modell", lambda *a: None)
    dateien = {"gut.bin": summe(b"gut"), "schlecht.bin": summe(b"echt")}
    with pytest.raises(MonkFehler, match="nicht die erwartete"):
        lade(**dateien)
    assert not (ort / "schlecht.bin").exists() and not [f for f in ort.rglob("schlecht.bin")]
    (netz / "schlecht.bin").write_bytes(b"echt")
    (netz / "gut.bin").unlink()                      # was schon geprüft da ist, wird nicht noch einmal geladen
    if not (ort / "gut.bin").exists():
        (netz / "gut.bin").write_bytes(b"gut")
    lade(**dateien)
    assert (ort / "schlecht.bin").read_bytes() == b"echt" and sorted(f.name for f in ort.iterdir()) == ["gut.bin", "schlecht.bin"]


def test_jedes_modell_hat_eine_pruefsumme():
    alle = [*sehen.SUMMEN.values(), *(s for m in sprache.MODELLE.values() for s in m["dateien"].values())]
    assert set(sehen.DATEIEN.values()) == set(sehen.SUMMEN) and len(alle) == 12 and all(re.fullmatch(r"[0-9a-f]{64}", s) for s in alle)
    assert all(re.fullmatch(r"[0-9a-f]{40}", m["stand"]) for m in sprache.MODELLE.values())


def test_welches_sprachmodell(tmp_path, monkeypatch):
    """Ohne Angabe das genaue. Wer das kleine schon hat oder wenig Speicher, bekommt das kleine. Ausdrückliches geht vor."""
    monkeypatch.setenv("MONK_MODELL", str(tmp_path / "bild"))
    monkeypatch.delenv("MONK_SPRACHMODELL", raising=False)
    monkeypatch.setattr(sprache, "_speicher", lambda: 16e9)

    def lege(art):
        o = tmp_path / sprache.MODELLE[art]["ordner"]
        o.mkdir()
        [(o / f).write_bytes(b"x") for f in sprache.MODELLE[art]["dateien"]]
    assert sprache.welches() == ("genau", tmp_path / "whisper-turbo")
    monkeypatch.setattr(sprache, "_speicher", lambda: 4e9)
    assert sprache.welches()[0] == "klein"
    monkeypatch.setattr(sprache, "_speicher", lambda: 16e9)
    lege("klein")
    assert sprache.welches()[0] == "klein"
    monkeypatch.setenv("MONK_SPRACHMODELL", "genau")
    assert sprache.welches()[0] == "genau"
    monkeypatch.delenv("MONK_SPRACHMODELL")
    lege("genau")
    assert sprache.welches()[0] == "genau"
    monkeypatch.setenv("MONK_SPRACHMODELL", str(tmp_path / "eigenes"))
    assert sprache.welches() == (None, tmp_path / "eigenes")


def test_der_hinweis_auf_aehms_gilt_fuer_die_ganze_aufnahme(tmp_path, monkeypatch):
    """Als initial_prompt vergisst Whisper ihn nach 30 Sekunden, dann fehlen fast alle „Ähm“."""
    import sys
    from types import SimpleNamespace as N
    gehoert = {}

    class Modell:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, x, **k):
            gehoert.update(k)
            return [N(start=0, end=1, text=" Ähm, ja.", words=[N(start=0, end=.4, word=" Ähm,"), N(start=.5, end=.9, word=" ja.")], no_speech_prob=0, avg_logprob=0)], None
    (tmp_path / "model.bin").write_bytes(b"x")
    monkeypatch.setitem(sys.modules, "faster_whisper", N(WhisperModel=Modell))
    monkeypatch.setattr(sprache, "da", lambda: True)
    monkeypatch.setenv("MONK_SPRACHMODELL", str(tmp_path))
    r = sprache.Ohr().hoere(np.zeros(16000, np.float32))
    assert [w[2] for w in r[0]["worte"]] == ["Ähm,", "ja."] and "ähm" in gehoert["hotwords"].lower() and not gehoert.get("initial_prompt")


_ = ap, aktuell


# --- Entfernen ----------------------------------------------------------------------------------------
def test_entfernen_laesst_gelerntes_und_fremdes_liegen(tmp_path):
    """bash install.sh --weg nimmt nur weg, was die Installation angelegt hat. Videos, Gelerntes und fremde Dateien bleiben."""
    heim, prog = tmp_path / "heim", tmp_path / "autovideoMONK"
    (prog / ".venv" / "bin").mkdir(parents=True)
    (prog / ".venv" / "bin" / "monk").write_text("")
    (prog / "skill" / "autovideomonk").mkdir(parents=True)
    shutil.copy(WURZEL / "install.sh", prog)
    for o in (".local/bin", ".agents/skills", ".claude/skills/autovideomonk", ".hermes/skills", ".cache/autovideomonk/siglip2", ".config/autovideomonk", ".config/systemd/user", ".local/share/applications",
              "Videos/autovideomonk"):
        (heim / o).mkdir(parents=True)
    (heim / ".local/bin/monk").symlink_to(prog / ".venv/bin/monk")
    (heim / ".agents/skills/autovideomonk").symlink_to(prog / "skill/autovideomonk")
    (heim / ".hermes/skills/autovideomonk").symlink_to(tmp_path / "anderswo")
    (heim / ".claude/skills/autovideomonk/SKILL.md").write_text("eigener")
    (heim / ".config/autovideomonk/gedaechtnis.json").write_text("{}")
    (heim / "Videos/autovideomonk/a.mp4").write_text("x")
    for n in ("monk-app.service", "monk-sichten.timer", "monk-sichten.service", "fremd.service"):
        (heim / ".config/systemd/user" / n).write_text("")
    (heim / ".local/share/applications/autovideomonk.desktop").write_text("")
    umgebung = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "MONK_", "DBUS_"))} | {"HOME": str(heim), "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "systemctl").write_text(f"#!/bin/sh\necho \"$@\" >> '{tmp_path}/dienste'\n")         # nie die echten Dienste dieses Rechners anfassen
    (tmp_path / "bin" / "systemctl").chmod(0o755)
    r = subprocess.run(["bash", str(prog / "install.sh"), "--weg"], env=umgebung, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    weg = [prog / ".venv", *(heim / x for x in (".local/bin/monk", ".agents/skills/autovideomonk", ".cache/autovideomonk", ".local/share/applications/autovideomonk.desktop",
                                               ".config/systemd/user/monk-app.service", ".config/systemd/user/monk-sichten.timer"))]
    assert not [x for x in weg if x.exists() or x.is_symlink()]
    bleibt = [prog / "skill/autovideomonk", *(heim / x for x in (".claude/skills/autovideomonk/SKILL.md", ".config/autovideomonk/gedaechtnis.json", "Videos/autovideomonk/a.mp4", ".config/systemd/user/fremd.service"))]
    assert all(x.exists() for x in bleibt) and (heim / ".hermes/skills/autovideomonk").is_symlink()
    assert ".config/autovideomonk" in r.stdout
    dienste = (tmp_path / "dienste").read_text()
    assert "disable --now monk-app.service" in dienste and "fremd" not in dienste
    assert subprocess.run(["bash", str(prog / "install.sh"), "--weg"], env=umgebung, capture_output=True, timeout=60).returncode == 0         # noch einmal schadet nicht


def test_um_ist_auf_deutsch_ein_wort(tmp_path, monkeypatch):
    """„Ich bitte um Verständnis“ verlor sein „um“, weil es auf Englisch ein Füllwort ist"""
    import sys
    from types import SimpleNamespace as N

    from monk.wissen import fuellwort
    assert not fuellwort("um") and not fuellwort("um,") and all(map(fuellwort, ("Uhm,", "umm", "ähm", "Hm.", "äh,")))

    class Modell:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, x, language=None, **k):
            return [N(start=0, end=1, text=" Um, yes", words=[N(start=0, end=.4, word=" Um,"), N(start=.5, end=.9, word=" yes")], no_speech_prob=0, avg_logprob=0)], N(language=language or "en")
    (tmp_path / "model.bin").write_bytes(b"x")
    monkeypatch.setitem(sys.modules, "faster_whisper", N(WhisperModel=Modell))
    monkeypatch.setattr(sprache, "da", lambda: True)
    monkeypatch.setenv("MONK_SPRACHMODELL", str(tmp_path))
    erstes = lambda s: sprache.Ohr().hoere(np.zeros(16000, np.float32), s)[0]["worte"][0][2]
    assert (erstes("de"), erstes("en"), erstes("auto")) == ("Um,", "Uhm,", "Uhm,")
