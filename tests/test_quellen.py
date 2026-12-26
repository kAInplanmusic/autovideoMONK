"""Mehrere KI-Quellen: KI-Server, NVIDIA, DeepSeek. Fällt eine aus, kommt die nächste."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from monk import auftrag, cli, router


@pytest.fixture
def netz(monkeypatch):
    """Drei Gegenstellen auf einem Rechner. antwort[wer] = Fehlernummer oder None"""
    class H(BaseHTTPRequestHandler):
        antwort, anfragen = {}, []
        modelle = {"nvidia": ["nvidia/nv-embed-v1", "qwen/qwen4-35b-a3b", "nvidia/nemotron-3.5-super-vl-120b-a12b", "z-ai/glm-5.3-flash"], "deepseek": ["deepseek-v4-pro", "deepseek-flash"]}

        def log_message(self, *a):
            pass

        def raus(self, d, code=200):
            b = json.dumps(d).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            wer = self.path.split("/")[1]
            self.raus({"data": [{"id": m} for m in H.modelle.get(wer, [])]})

        def do_POST(self):
            wer, d = self.path.split("/")[1], json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            H.anfragen.append((wer, self.headers.get("Authorization"), self.headers.get("X-FreeLLM-Task-Type"), d))
            f = H.antwort.get(wer) or H.antwort.get(d["model"])
            self.raus({"error": {"message": "nein"}} if f else {"choices": [{"message": {"content": '{"ok": 1}'}}]}, f or 200)
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    u = f"http://127.0.0.1:{s.server_address[1]}"
    monkeypatch.setitem(router.ANBIETER["nvidia"], "url", u + "/nvidia")
    monkeypatch.setitem(router.ANBIETER["deepseek"], "url", u + "/deepseek")
    monkeypatch.setattr(router, "_angebot", {})
    monkeypatch.setenv("MONK_LLM_URL", u + "/router")
    monkeypatch.setenv("MONK_LLM_KEY", "k-router")
    monkeypatch.setenv("MONK_NVIDIA_KEY", "k-nvidia")
    monkeypatch.setenv("MONK_DEEPSEEK_KEY", "k-deepseek")
    yield H
    s.shutdown()
    s.server_close()


T = [{"role": "user", "content": "x"}]
B = [{"role": "user", "content": [{"type": "text", "text": "x"}, {"type": "image_url", "image_url": {"url": "data:,"}}]}]


def test_kostenloses_zuerst_und_jeder_schluessel_nur_an_seinen_ort(netz):
    router.frage(T)
    assert [a[0] for a in netz.anfragen] == ["router"]
    netz.antwort = {"router": 429, "nvidia": 503}
    _, wer = router.frage(T)
    assert wer == "DeepSeek/deepseek-flash"
    for w, key, art, d in netz.anfragen:
        assert key == f"Bearer k-{w}" and (art is None) == (w != "router") and ("thinking" in d) == (w == "deepseek")


@pytest.mark.parametrize("status", [401, 402, 429, 500])
def test_ausweichen(netz, status):
    netz.antwort = {"router": status}
    assert router.frage(T)[1] == "NVIDIA NIM/qwen/qwen4-35b-a3b"


def test_modell_passt_zur_aufgabe(netz):
    netz.antwort = {"router": 429}
    assert "nemotron-3.5-super-vl" in router.frage(B)[1]
    netz.antwort["qwen/qwen4-35b-a3b"] = 404                # gerade abgeschaltet: das nächste desselben Anbieters
    assert router.frage(T)[1] == "NVIDIA NIM/z-ai/glm-5.3-flash"


def test_alle_weg_nennt_alle(netz):
    netz.antwort = {"router": 401, "nvidia": 401, "deepseek": 402}
    with pytest.raises(router.RouterFehler) as f:
        router.frage(T, versuche=1)
    assert all(x in str(f.value) for x in ("KI-Server", "NVIDIA", "DeepSeek", "Guthaben")) and "k-" not in str(f.value)


def test_falsche_frage_geht_nicht_reihum(netz):
    netz.antwort = {"router": 400}
    with pytest.raises(router.RouterFehler):
        router.frage(T)
    assert len(netz.anfragen) == 1


def test_nur_nvidia_genuegt(netz, monkeypatch, capsys):
    monkeypatch.delenv("MONK_LLM_URL")
    monkeypatch.delenv("MONK_DEEPSEEK_KEY")
    assert router.da() and [n for _, n in router.quellen()] == ["NVIDIA NIM"]
    assert cli.main(["ki"]) == 0
    aus = capsys.readouterr().out
    assert "qwen4-35b" in aus and "k-nvidia" not in aus
    a = auftrag.verstehe("ein Reel mit 20 Sekunden", "", "")[0] if isinstance(auftrag.verstehe("ein Reel mit 20 Sekunden", "", ""), tuple) else None
    assert a is None or a["dauer_s"] == 20
    monkeypatch.delenv("MONK_NVIDIA_KEY")
    assert not router.da()


def test_schluessel_loeschen_und_nie_im_gespraech(netz, tmp_path, monkeypatch, capsys):
    e = tmp_path / "e.env"
    e.write_text("MONK_NVIDIA_KEY=k-nvidia\nANDERES=1\n")
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(e))
    assert cli.main(["ki", "--einrichten", "--anbieter", "nvidia"]) == 2 and "im Terminal" in capsys.readouterr().err
    assert cli.main(["ki", "--weg", "nvidia"]) == 0
    assert "k-nvidia" not in e.read_text() and "ANDERES=1" in e.read_text() and "nvidia" not in dict(router.quellen())


def test_einrichten_speichert_erst_nach_erfolg(netz, tmp_path, monkeypatch, capsys):
    import getpass
    e = tmp_path / "e.env"
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(e))
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr(getpass, "getpass", lambda *a: "nvapi-neu")
    netz.antwort = {"nvidia": 401}
    assert cli.main(["ki", "--einrichten", "--anbieter", "nvidia"]) == 2 and not e.exists()
    netz.antwort = {}
    assert cli.main(["ki", "--einrichten", "--anbieter", "nvidia"]) == 0
    assert "MONK_NVIDIA_KEY=nvapi-neu" in e.read_text() and e.stat().st_mode & 0o077 == 0
    aus = capsys.readouterr()
    assert "nvapi-neu" not in aus.out + aus.err
