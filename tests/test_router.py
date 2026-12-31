"""KI-Server: Gegenstelle nachgebaut nach dem Quellcode von FreeLLMAPI (server/src/routes/proxy.ts, 24.12.2026)."""
import base64
import io
import json
import re
import stat
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest
from PIL import Image
from hilfen import ff, plan_von

from monk import MonkFehler, auftrag, cli, erlaubnis, router, wissen, zwischen
from monk.bau import deute_aenderung
from monk.projekt import Projekt


@pytest.fixture
def server(monkeypatch):
    class H(BaseHTTPRequestHandler):
        anfragen, voll, fehler = [], 0, {}

        def log_message(self, *a):
            pass

        def raus(self, d, typ="application/json", code=200, **kopf):
            b = d if isinstance(d, bytes) else json.dumps(d).encode()
            self.send_response(code)
            for k, v in {"Content-Type": typ, "Content-Length": str(len(b)), **kopf}.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path == "/api/ping":
                return self.raus({"status": "ok"})
            if self.path.startswith("/v1/models"):
                return self.raus({"object": "list", "data": [
                    {"id": "auto", "owned_by": "freellmapi", "available": True}, {"id": "blind", "owned_by": "freellmapi", "available": True, "execution_status": "ready", "supports_vision": False},
                    {"id": "seher", "owned_by": "freellmapi", "available": True, "execution_status": "ready", "supports_vision": True}, {"id": "aus", "available": False}]})
            self.raus({}, code=404)

        def do_POST(self):
            roh = self.rfile.read(int(self.headers["Content-Length"]))
            H.anfragen.append((self.path, dict(self.headers), roh))
            if self.headers.get("Authorization") != "Bearer geheim":
                return self.raus({"error": {"message": "Invalid API key", "type": "authentication_error"}}, code=401)
            if H.voll:
                H.voll -= 1
                return self.raus({"error": {"message": "rate limited", "type": "rate_limit_error"}}, code=429, Retry_After="0")
            for ende, (code, e) in H.fehler.items():
                if self.path.endswith(ende):
                    return self.raus({"error": e}, code=code)
            if self.path == "/v1/umleitung/chat/completions":
                return self.raus(b"", code=302, Location="http://example.com/")
            if self.path.endswith("/audio/transcriptions"):
                return self.raus({"task": "transcribe", "text": "x", "segments": [{"start": 0.5, "end": 3.5, "text": " Hier siehst du die neue Drehbank in der Werkstatt"}, {"start": "kaputt"}]})
            if self.path.endswith("/audio/speech"):
                b = io.BytesIO()
                with wave.open(b, "wb") as w:
                    w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
                    w.writeframes((np.sin(np.arange(48000) * 2 * np.pi * 700 / 24000) * 12000).astype("<i2").tobytes())
                return self.raus(b.getvalue(), "audio/wav", X_Provider="mock")
            if self.path.endswith("/images/generations"):
                b = io.BytesIO()
                Image.new("RGB", (512, 512), (220, 40, 30)).save(b, "PNG")
                return self.raus({"created": 1, "data": [{"b64_json": base64.b64encode(b.getvalue()).decode()}], "model": "m", "provider": "p"})
            d = json.loads(roh)
            n = sum(t["type"] == "image_url" for m in d["messages"] if isinstance(m["content"], list) for t in m["content"])
            self.raus({"choices": [{"message": {"content": "<think>hm {</think>```json\n" + json.dumps({"clips": [
                {"nr": i + 1, "beschreibung": f"Clip {i + 1} zeigt eine Fräse", "stichworte": ["Fräse", "Späne"] if i == 0 else ["Hof"]} for i in range(n)] + [{"nr": 99, "beschreibung": "erfunden"}]}) + "\n```"}}]}, X_Routed_Via="mock/seher")
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.server_port}/v1")
    monkeypatch.setenv("MONK_LLM_KEY", "geheim")
    H.url = f"http://127.0.0.1:{s.server_port}"
    yield H
    s.shutdown()


def test_faehigkeiten_und_modelle(server):
    assert router.modelle() == [("blind", False), ("seher", True)]
    assert all(ok for _, ok, _ in router.pruefe())
    assert server.anfragen[0][1]["X-Freellm-Task-Type"] == "chat"


def test_volles_kontingent_wird_abgewartet(server):
    server.voll = 2
    assert router.frage_json([{"role": "user", "content": "x"}])["clips"]
    assert len(server.anfragen) == 3


@pytest.mark.parametrize("ende,code,e,text", [
    ("/chat/completions", 422, {"message": "no vision", "code": "no_vision_model"}, "Bilder versteht"),
    ("/chat/completions", 401, {"message": "x"}, "--einrichten"), ("/chat/completions", 429, {"message": "x", "code": "quota_exceeded"}, "Kontingent")])
def test_fehler_sagen_was_zu_tun_ist(server, ende, code, e, text):
    server.fehler[ende] = (code, e)
    try:
        with pytest.raises(MonkFehler, match=text):
            router.frage([{"role": "user", "content": "x"}], versuche=1)
    finally:
        server.fehler.clear()


def test_schluessel_folgt_keiner_umleitung(server, monkeypatch):
    monkeypatch.setenv("MONK_LLM_URL", server.url + "/v1/umleitung")
    with pytest.raises(MonkFehler, match="302"):
        router.frage([{"role": "user", "content": "x"}])


def test_startbild_nie_mit_auto(server, monkeypatch):
    monkeypatch.delenv("MONK_KI_FILM", raising=False)
    with pytest.raises(MonkFehler, match="ignorieren"):
        router.film("x", start_url="https://example.com/a.jpg")
    with pytest.raises(MonkFehler, match="öffentliche"):
        router.film("x", start_url="http://192.168.0.2/a.jpg")
    assert not server.anfragen


def test_einrichten(server, monkeypatch, tmp_path, capsys):
    p = tmp_path / "e.env"
    p.write_text("# meins\nMONK_AUSGABE=klein\nMONK_LLM_URL=http://alt\n")
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(p))
    assert cli.main(["ki", "--einrichten", "--url", server.url]) == 0
    t = p.read_text()
    assert "# meins" in t and "MONK_AUSGABE=klein" in t and "http://alt" not in t and f"MONK_LLM_URL={server.url}/v1" in t
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert "geheim" not in capsys.readouterr().out


@pytest.fixture
def einrichten(server, monkeypatch, tmp_path):
    """Einrichten wie im Terminal. tippt: was nacheinander als Schlüssel eingegeben wird. Gibt die Datei und alle Schlüssel zurück, die beim Server ankamen."""
    p, kamen = tmp_path / "e.env", []
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(p))
    monkeypatch.delenv("FREELLMAPI_API_KEY", raising=False)
    alt = server.do_GET

    def do_GET(self):
        kamen.append(self.headers.get("Authorization"))
        return alt(self) if self.headers.get("Authorization") == "Bearer geheim" else self.raus({"error": {"message": "Invalid API key"}}, code=401)
    monkeypatch.setattr(server, "do_GET", do_GET)

    def los(tippt=None, url=server.url, bekannt=None, schluessel="alt"):
        p.write_text(f"MONK_LLM_URL={bekannt or server.url + '/v1'}\nMONK_LLM_KEY={schluessel}\n")
        for k in ("MONK_LLM_URL", "MONK_LLM_KEY"):
            monkeypatch.delenv(k, raising=False)
        monkeypatch.setattr("sys.stdin.isatty", lambda: tippt is not None, raising=False)
        rest = iter(tippt or [])
        monkeypatch.setattr("getpass.getpass", lambda *a: next(rest))
        return cli.main(["ki", "--einrichten", "--url", url]), p.read_text(), kamen
    return los


def test_falscher_schluessel_laesst_sich_ersetzen(einrichten, capsys):
    code, datei, kamen = einrichten(["vertippt", "geheim"])
    assert code == 0 and "MONK_LLM_KEY=geheim" in datei and "=alt" not in datei
    assert kamen == ["Bearer alt", "Bearer vertippt", "Bearer geheim"]
    t = capsys.readouterr()
    assert "nimmt den Schlüssel nicht an" in t.out and not re.search(r"geheim|vertippt", t.out + t.err)


def test_schluessel_aus_dem_terminal_geht_vor_und_wird_genannt(einrichten, monkeypatch, capsys):
    einrichten(["geheim"])
    assert "Achtung" not in capsys.readouterr().out
    monkeypatch.setattr(auftrag, "lade_einstellungen", lambda: (monkeypatch.setenv("MONK_LLM_URL", ""), monkeypatch.setenv("MONK_LLM_KEY", "aus-dem-terminal")))
    assert einrichten(["geheim"])[0] == 0
    t = capsys.readouterr().out
    assert "Achtung" in t and "aus-dem-terminal" not in t


def test_leere_einstellung_liest_nicht_die_naechste_zeile(monkeypatch, tmp_path):
    (tmp_path / "e.env").write_text("MONK_LLM_KEY=\nMONK_LLM_URL=http://x\n")
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "e.env"))
    assert router.gespeichert("MONK_LLM_KEY") == "" and router.gespeichert("MONK_LLM_URL") == "http://x"


def test_gueltiger_schluessel_wird_nicht_neu_gefragt(einrichten):
    code, _, kamen = einrichten([], schluessel="geheim")
    assert code == 0 and kamen == ["Bearer geheim"]


def test_nach_drei_falschen_schluesseln_ist_schluss_und_nichts_geaendert(einrichten, capsys):
    code, datei, kamen = einrichten(["a", "b", "c", "d"])
    assert code == 2 and "MONK_LLM_KEY=alt" in datei and len(kamen) == 4
    assert "nimmt den Schlüssel nicht an" in capsys.readouterr().err


def test_ohne_terminal_wird_gesagt_was_zu_tun_ist(einrichten, capsys):
    code, datei, _ = einrichten()
    assert code == 2 and "MONK_LLM_KEY=alt" in datei and "im Terminal" in capsys.readouterr().err


def test_schluessel_geht_nie_an_eine_andere_adresse(einrichten, capsys):
    code, datei, kamen = einrichten(["geheim"], bekannt="http://anderer-rechner:3001/v1", schluessel="nur-fuer-den-anderen")
    assert code == 0 and kamen == ["Bearer geheim"] and "nur-fuer-den-anderen" not in datei
    kamen.clear()
    code, datei, kamen = einrichten(bekannt="http://anderer-rechner:3001/v1", schluessel="nur-fuer-den-anderen")
    assert code == 2 and kamen == [None] and "nur-fuer-den-anderen" in datei         # gescheitert: alles bleibt, wie es war


def test_neue_adresse_ohne_schluessel_nimmt_den_alten_nicht_mit(einrichten, server, monkeypatch):
    monkeypatch.setattr(server, "do_GET", lambda self: self.raus({"data": [{"id": "offen"}]}))
    code, datei, _ = einrichten([""], bekannt="http://anderer-rechner:3001/v1", schluessel="nur-fuer-den-anderen")
    assert code == 0 and "nur-fuer-den-anderen" not in datei and router.schluessel() == ""


def test_beschreiben_macht_suche_schlauer(server, ordner, capsys):
    erlaubnis.setze(ordner, True)
    assert cli.main(["beschreibe", str(ordner)]) == 0
    n = len(server.anfragen)
    assert "Fräse" in capsys.readouterr().out
    cli.main(["beschreibe", str(ordner)])
    assert len(server.anfragen) == n        # schon beschrieben: keine neue Anfrage
    cli.main(["suche", str(ordner), "Fräse", "--ohne-bildmodell"])
    d = json.loads((ordner / "autovideomonk" / "beschreibung.json").read_text())
    erster = next(x["datei"] for x in d.values() if "Fräse" in x["stichworte"])
    assert erster in capsys.readouterr().out.splitlines()[0]
    assert not any("erfunden" in x["text"] for x in d.values())


def test_mitschreiben_und_untertitel(server, ordner):
    erlaubnis.setze(ordner, True)
    for v in list(ordner.rglob("*.mp4")):
        v.unlink()
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=8", "-f", "lavfi", "-i", "sine=300:d=8", "-c:v", "libx264", "-g", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", ordner / "rede.mp4")
    cli.main(["mitschreiben", str(ordner), "--server"])
    assert b'filename="ton.mp3"' in server.anfragen[0][2]
    cli.main(["mach", str(ordner), "6 Sekunden, ein Take, mit Untertiteln", "--vorschau", "--ohne-bildmodell"])
    cli.main(["render", str(ordner), "--ziel", "schnell"])
    p = plan_von(ordner)
    assert p["auftrag"]["untertitel"] and p["auftrag"]["originalton"]
    s = max((ordner / "autovideomonk" / "fertig").glob("*.srt")).read_text()
    assert "Drehbank" in s and re.search(r"00:00:0\d,\d{3} --> ", s)


def test_untertitel_nur_was_zu_hoeren_ist():
    class C:
        name, gesprochen = "a", [{"von": 2.0, "bis": 6.0, "text": "eins zwei drei vier fünf sechs sieben acht"}]
    plan = {"fps": 25, "groesse": [1080, 1920], "plaetze": [{"von": 50, "bis": 100, "quelle": "a", "ab_s": 4.0, "originalton": True}, {"von": 100, "bis": 150, "quelle": "a", "ab_s": 2.0, "originalton": False}]}
    z = wissen.untertitel(plan, [C])
    assert len(z) == 1 and z[0][:2] == (2.0, 4.0) and z[0][2].split() == ["fünf", "sechs", "sieben", "acht"]


def test_sprecher_und_pegel(server, ordner):
    cli.main(["sprich", str(ordner), "Willkommen in der Werkstatt"])
    f = next(ordner.glob("KI_Sprecher_*"))
    assert f not in Projekt(ordner).musik()
    cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau", "--ohne-bildmodell"])
    cli.main(["aendere", str(ordner), "--sprecher", f.name, "--vorschau", "--ohne-bildmodell"])
    assert plan_von(ordner)["auftrag"]["sprecher"] == f.name
    with pytest.raises(MonkFehler):
        cli.main(["aendere", str(ordner), "--sprecher", "../../etc/passwd", "--vorschau"]) and (_ for _ in ()).throw(MonkFehler("ok"))


@pytest.mark.parametrize("satz,feld", [("Musik leiser", ("musik_db", -6)), ("die Musik ein bisschen lauter", ("musik_db", 3)), ("Musik ist viel zu laut", ("musik_db", -10)), ("Originalton lauter", ("originalton_db", 6)), ("leiser", None)])
def test_lautstaerke_in_worten(satz, feld):
    assert deute_aenderung(satz)["pegel"] == feld


def test_erzeugtes_bild_wird_ein_clip(server, ordner):
    erlaubnis.setze(ordner, True)
    cli.main(["erzeuge", str(ordner), "bild", "rote", "Fläche", "--sekunden", "2"])
    assert next(ordner.glob("KI_Bild_*.mp4")) and "rote Fläche" in (ordner / "autovideomonk" / "erzeugt.json").read_text()
    clip = Projekt(ordner).videos()[0].name
    cli.main(["erzeuge", str(ordner), "bild", "mach es blau", "--vorlage", f"{clip}@0"])
    assert json.loads(server.anfragen[-1][2])["image"][0].startswith("data:image/jpeg;base64,")


def test_zwischen_wandert_statt_zu_blenden():
    a = np.full((180, 320, 3), 40, np.uint8)
    r = np.random.default_rng(1).integers(60, 255, (60, 60, 3), np.uint8)
    b = a.copy()
    a[60:120, 60:120], b[60:120, 100:160] = r, r
    f = list(zwischen.bilder(a, b, 5))
    assert np.array_equal(f[0], a) and np.array_equal(f[-1], b)
    m = f[2].astype(int).sum(2)
    x = np.arange(320)
    mitte = ((m - m.min()).sum(0) * x).sum() / (m - m.min()).sum()
    assert 105 < mitte < 115        # Kasten steht auf halbem Weg (90 -> 130)
    blende = (a.astype(int) + b) // 2
    assert np.abs(f[2][65:115, 85:135].astype(int) - r[5:55, 5:55]).mean() < .7 * np.abs(blende[65:115, 85:135] - r[5:55, 5:55]).mean()


def test_ohne_server_bleibt_alles_wie_es_war(monkeypatch):
    monkeypatch.delenv("MONK_LLM_URL", raising=False)
    with pytest.raises(MonkFehler, match="einrichten"):
        router.frage([])
    assert auftrag.verstehe("30 Sekunden")[1] == "eingebaute Regeln"
