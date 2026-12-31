"""Anschluss für Agenten (MCP): dieselben Befehle, nur über Nachrichten."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from hilfen import plan_von

from monk import MonkFehler, cli, mcp

WURZEL = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def eigen(monkeypatch, tmp_path):
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e" / "einstellungen.env"))
    monkeypatch.setenv("PYTHONPATH", str(WURZEL))


def rufe(name, **a):
    n = mcp.antworte({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}})["result"]
    return n["content"][0]["text"], n["isError"]


def warte(name, **a):
    t, f = rufe(name, **a)
    for _ in range(12):
        if "braucht noch" not in t:
            break
        t, f = rufe("stand")
    return t, f


def test_ganzer_weg_ueber_die_leitung(ordner):
    """Ein echter Prozess wie bei Hermes. Auf der Leitung darf nichts stehen außer Antworten."""
    p = subprocess.Popen([sys.executable, "-m", "monk.cli", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd=ordner.parent)
    nr = 0

    def frag(m, **x):
        nonlocal nr
        nr += 1
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": nr, "method": m, "params": x}) + "\n")
        p.stdin.flush()
        a = json.loads(p.stdout.readline())
        assert a["id"] == nr
        return a["result"]
    d = frag("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "hermes", "version": "1"})
    assert d["protocolVersion"] == "2025-06-18" and d["capabilities"] == {"tools": {}}
    p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    assert frag("ping") == {}
    w = {x["name"]: x for x in frag("tools/list")["tools"]}
    assert {"mach", "aendere", "rede", "kameras", "erinnere", "stand", "fertig"} <= set(w)
    a = frag("tools/call", name="mach", arguments={"ordner": str(ordner), "auftrag": "6 Sekunden"})
    while "braucht noch" in a["content"][0]["text"]:
        a = frag("tools/call", name="stand", arguments={})
    assert not a["isError"] and ".mp4" in a["content"][0]["text"] and plan_von(ordner)["version"] == 1
    p.stdin.close()
    assert p.wait(10) == 0


def test_kein_wert_wird_zum_schalter(ordner, monkeypatch):
    for name, (_, felder, _, befehl) in mcp.WERKZEUGE.items():
        a = {k: "--neu" for k, f in felder.items() if f["type"] == "string"} | {k: 3 for k, f in felder.items() if f["type"] in ("integer", "number")}
        b = befehl(a)
        assert "--neu" not in (b[:b.index("--")] if "--" in b else b), name
    t, f = warte("aendere", ordner=str(ordner), wunsch="--ohne-bildmodell")
    assert f


def test_alle_werkzeuge_passen_zu_echten_befehlen():
    """Jeder erzeugte Befehl muss sich so auch eintippen lassen"""
    for name, (_, felder, pflicht, befehl) in mcp.WERKZEUGE.items():
        voll = {k: "1" if f["type"] == "string" else 3 if f["type"] in ("integer", "number") else True for k, f in felder.items()}
        voll |= {"format": "9:16"} if "format" in felder else {}
        for a in (voll, {k: voll[k] for k in pflicht}):
            r = subprocess.run([sys.executable, "-c", "import sys; from monk import cli; cli.parser().parse_args(sys.argv[1:])", *befehl(a)], capture_output=True, text=True)
            assert r.returncode == 0, (name, befehl(a), r.stderr)


def test_eingaben_werden_geprueft(tmp_path):
    assert rufe("beschreibe", ordner=str(tmp_path), mensch_hat_zugestimmt=False)[1]
    assert rufe("beschreibe", ordner=str(tmp_path), mensch_hat_zugestimmt="ja")[1]
    assert "Es fehlt: auftrag" in rufe("mach", ordner=str(tmp_path))[0]
    assert "kennt quatsch nicht" in rufe("zeig", ordner=str(tmp_path), quatsch=1)[0]
    assert "gibt es nicht" in rufe("zeig", ordner=str(tmp_path / "weg"))[0]
    assert rufe("löschealles")[1] and rufe("stand")[1] and rufe("abbrechen", nummer=7)[1]
    assert mcp.antworte({"jsonrpc": "2.0", "id": 1, "method": "quatsch"})["error"]["code"] == -32601
    assert mcp.antworte([1])["error"]["code"] == -32600 and mcp.antworte({"method": "notifications/x"}) is None


def test_lange_arbeit_laeuft_weiter_und_laesst_sich_abbrechen(monkeypatch):
    monkeypatch.setattr(mcp.sys, "executable", str(mcp._ablage().parent / "langsam"))
    Path(mcp.sys.executable).write_text("#!/bin/sh\necho Rendere 1 von 9\nsleep 60\n")
    Path(mcp.sys.executable).chmod(0o755)
    nr, p = mcp.starte(["mach"])
    t, f = mcp.stand(nr, .8)
    assert "läuft seit" in t and "Rendere 1 von 9" in t and not f
    assert os.getpgid(p.pid) == p.pid                  # eigene Gruppe: Endet der Agent, geht die Arbeit weiter
    assert "beendet" in mcp._brich_ab(nr)
    p.wait(5)
    t, f = mcp.stand(nr, 2)
    assert f and "bevor er fertig war" in t


def test_gerade_gestartet_gilt_als_laufend(monkeypatch):
    """Direkt nach dem Start ist der Name des Prozesses noch leer. Unter Last hieß es dann „beendet, bevor er fertig war“."""
    echt = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda p: b"" if p.name == "cmdline" else echt(p))
    assert mcp._laeuft(os.getpid(), 1)
    tot = subprocess.Popen(["true"])
    os.waitid(os.P_PID, tot.pid, os.WEXITED | os.WNOWAIT)
    assert not mcp._laeuft(tot.pid, 1)
    tot.wait()


def test_viel_text_wird_gekuerzt_und_altes_geloescht(monkeypatch):
    o = mcp._ablage()
    (o / "1.json").write_text('{"befehl": "zeig", "gruppe": 1, "seit": 0}')
    (o / "1.txt").write_text("Anfang" + "x" * 50000 + "Ende")
    (o / "1.ende").write_text("0\n")
    t, f = mcp.stand(1, 0)
    assert not f and len(t) < mcp.ZEICHEN + 50 and t.startswith("Anfang") and t.endswith("Ende")
    alt = time.time() - 30 * 86400
    for x in o.iterdir():
        os.utime(x, (alt, alt))
    nr, p = mcp.starte(["--version"])
    mcp.stand(nr, 20, p)
    assert not (o / "1.txt").exists() or nr == 1


def test_projekte_nur_mit_namen(tmp_path, monkeypatch):
    (tmp_path / "alle" / "Urlaub").mkdir(parents=True)
    monkeypatch.setenv("MONK_PROJEKTE", str(tmp_path / "alle"))
    assert mcp._ordner("Urlaub") == str(tmp_path / "alle" / "Urlaub") and "Urlaub" in rufe("projekte")[0]
    with pytest.raises(MonkFehler):
        mcp._ordner("Berge")


def test_einrichten_nennt_den_hermes_befehl(capsys):
    assert cli.main(["mcp", "--einrichten"]) == 0
    aus = capsys.readouterr().out
    assert "hermes mcp add monk --command" in aus and "~/.deepcode/settings.json" in aus and '"mcpServers"' in aus
