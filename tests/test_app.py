"""Die Oberfläche im Browser, über echtes HTTP geprüft."""
import http.client
import json
import os
import re
import stat
import threading
import time
from urllib.parse import urlencode

import pytest
from test_monk import ff, klick, ordner, plan_von, sauber  # noqa: F401

from monk import app as ap, cli
from monk.gespraech import Direkt, Gespraech


class Browser:
    def __init__(self, port):
        self.port, self.keks, self.wirt = port, None, f"127.0.0.1:{port}"

    def __call__(self, art, weg, d=None, roh=None, **kopf):
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=90)
        k = {"Host": self.wirt, **({"Cookie": "monk=" + self.keks} if self.keks else {}), **({"Origin": f"http://{self.wirt}"} if art in ("POST", "PUT") else {})}
        if d is not None:
            roh, k["Content-Type"] = json.dumps(d).encode(), "application/json"
        k = {a: b for a, b in {**k, **{a.replace("_", "-"): b for a, b in kopf.items()}}.items() if b is not None}
        v.putrequest(art, weg, skip_host=True, skip_accept_encoding=True)
        for a, b in {**k, **({"Content-Length": len(roh)} if roh is not None else {})}.items():
            v.putheader(a, b)
        v.endheaders(roh)
        r = v.getresponse()
        inhalt = r.read() if "event-stream" not in (r.getheader("Content-Type") or "") else b""
        v.close()
        return r.status, dict(r.getheaders()), inhalt

    def json(self, *a, **k):
        s, _, b = self(*a, **k)
        return s, json.loads(b)

    def anmelden(self, code):
        s, k, b = self("POST", "/api/anmelden", {"code": code})
        if s == 200:
            self.keks = re.match(r"monk=([^;]+)", k["Set-Cookie"])[1]
        return s, k, json.loads(b)


@pytest.fixture
def haupt(tmp_path, monkeypatch):
    for k in ("MONK_APP_CODE", "MONK_APP_GEHEIM"):
        monkeypatch.setenv(k, "")           # merkt sich monkeypatch, damit der Test nichts zurücklässt
        monkeypatch.delenv(k)
    h = tmp_path / "projekte"
    h.mkdir()
    return h


@pytest.fixture
def web(haupt):
    a = ap.App(haupt, ap.Zugang(), ohne_modell=True)
    s = ap.server(a, "127.0.0.1", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    b = Browser(s.server_address[1])
    b.app = a
    yield b
    s.shutdown()
    a.ende()
    s.server_close()


@pytest.fixture
def drin(web):
    assert web.anmelden(web.app.zugang.code)[0] == 200
    return web


def test_ohne_anmeldung_geht_nichts(web):
    for weg in ("/api/projekte", "/api/projekt?p=x", "/medien?p=x&d=a.mp4", "/api/strom?p=x", "/gibtsnicht"):
        assert web("GET", weg)[0] == 401, weg
    assert web("POST", "/api/projekte", {"name": "x"})[0] == 401
    assert not list(web.app.ablage.haupt.iterdir())
    s, k, _ = web("GET", "/")
    assert s == 200 and "default-src 'none'" in k["Content-Security-Policy"] and "unsafe" not in k["Content-Security-Policy"]


def test_anmeldung_keks_und_bremse(web, monkeypatch):
    code = web.app.zugang.code
    s, k, _ = web.anmelden(f"{code[:4]} {code[4:8]}-{code[8:]}")
    assert s == 200 and "HttpOnly" in k["Set-Cookie"] and "SameSite=Strict" in k["Set-Cookie"]
    assert web("GET", "/api/projekte")[0] == 200
    gut, web.keks = web.keks, web.keks[:-1] + ("0" if web.keks[-1] != "0" else "1")
    assert web("GET", "/api/projekte")[0] == 401
    bis, zufall, zeichen = gut.split(".")
    web.keks = f"{int(bis) + 1}.{zufall}.{zeichen}"        # verlängern geht nicht
    assert web("GET", "/api/projekte")[0] == 401
    web.keks = None
    assert [web.anmelden("falsch")[0] for _ in range(6)] == [401] * 5 + [429]
    assert web.anmelden(code)[0] == 429                    # auch der richtige Code wartet
    uhr = time.monotonic
    monkeypatch.setattr(ap.time, "monotonic", lambda: uhr() + 6)
    assert web.anmelden(code)[0] == 200


def test_code_liegt_nur_fuer_mich_lesbar_und_laesst_den_rest_stehen(haupt, tmp_path, monkeypatch):
    e = tmp_path / "e.env"
    e.write_text("MONK_LLM_URL=http://x/v1\n# Notiz\n")
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(e))
    z = ap.Zugang()
    assert stat.S_IMODE(e.stat().st_mode) == 0o600 and e.read_text().startswith("MONK_LLM_URL=http://x/v1\n# Notiz\n")
    assert re.fullmatch(r"\d{12}", z.code) and not z.neu is False
    assert ap.Zugang().code == z.code
    keks = z.anmelden(z.code, "a")
    neu = ap.Zugang(neu=True)
    assert neu.code != z.code and not neu.gilt(keks) and e.read_text().count("MONK_APP_CODE") == 1


@pytest.mark.parametrize("wirt", ["boese.example", "127.0.0.1.boese.example", "192.168.1.5", "", "localhost@boese.example", "0.0.0.0"])
def test_fremder_host(drin, wirt):
    assert drin("GET", "/api/projekte", Host=wirt)[0] == 421
    assert drin("GET", "/", Host=wirt)[0] == 421


def test_eigene_namen_sind_erlaubt(haupt, web):
    a = ap.App(haupt, web.app.zugang, ["brain.tail1.ts.net", "100.99.1.2"])
    assert all(map(a.host_ok, ("brain.tail1.ts.net", "BRAIN.tail1.ts.net:443", "100.99.1.2:8420", "localhost:8420", "[::1]:8420")))
    assert not a.host_ok("brain.tail2.ts.net")
    offen = ap.App(haupt, web.app.zugang, offen=True)
    assert offen.host_ok("192.168.1.5:8420") and not offen.host_ok("boese.example")


@pytest.mark.parametrize("herkunft", ["http://boese.example", "null", None, "http://127.0.0.1:1"])
def test_fremde_seite_darf_nichts_ausloesen(drin, herkunft):
    assert drin("POST", "/api/projekte", {"name": "x"}, Origin=herkunft)[0] == 403
    assert drin("PUT", "/api/hoch?p=x&id=1&ab=0", roh=b"x", Origin=herkunft)[0] == 403
    assert not list(drin.app.ablage.haupt.iterdir())
    assert drin("GET", "/api/projekte", Sec_Fetch_Site="cross-site")[0] == 403


def test_projekte_anlegen_und_namen(drin):
    h = drin.app.ablage.haupt
    assert drin.json("POST", "/api/projekte", {"name": "../Bau: <b>1</b>"})[1]["name"] == "Bau- -b-1--b"
    assert drin("POST", "/api/projekte", {"name": "Bau- -b-1--b"})[0] == 409
    for x in ("", "..", " / ", "\u202e", "autovideomonk"):
        assert drin("POST", "/api/projekte", {"name": x})[0] == 400, x
    assert [x["name"] for x in drin.json("GET", "/api/projekte")[1]["projekte"]] == ["Bau- -b-1--b"] == [x.name for x in h.iterdir()]


def test_kein_weg_aus_dem_ordner(drin, tmp_path):
    h = drin.app.ablage.haupt
    (h / "A").mkdir(), (h / "B").mkdir(), (tmp_path / "draussen").mkdir()
    for f in (tmp_path / "draussen" / "geheim.mp4", h / "B" / "fremd.mp4", h / "oben.mp4"):
        f.write_bytes(b"geheim")
    (h / "A" / "gut.mp4").write_bytes(b"gut")
    (h / "A" / "notiz.txt").write_bytes(b"geheim")
    (h / "A" / ".versteckt.mp4").write_bytes(b"geheim")
    (h / "A" / "verweis.mp4").symlink_to(tmp_path / "draussen" / "geheim.mp4")
    (h / "A" / "ordner").symlink_to(tmp_path / "draussen")
    (h / "A" / "tarn.mp4").symlink_to(h / "A" / "notiz.txt")
    (h / "V").symlink_to(tmp_path / "draussen")
    eigen = h / "A" / "autovideomonk"
    (eigen / "cache").mkdir(parents=True), (eigen / "fertig").mkdir()
    (eigen / "cache" / "x.mp4").write_bytes(b"geheim"), (eigen / "fertig" / "tmp_x.mp4").write_bytes(b"geheim"), (eigen / "fertig" / "A_v001.mp4").write_bytes(b"gut")
    hol = lambda p, d, weg="/medien": drin("GET", weg + "?" + urlencode({"p": p, "d": d}))
    assert hol("A", "gut.mp4")[2] == b"gut" == hol("A", "autovideomonk/fertig/A_v001.mp4")[2]
    for d in ("../B/fremd.mp4", "../oben.mp4", str(tmp_path / "draussen" / "geheim.mp4"), "ordner/geheim.mp4", "verweis.mp4", "tarn.mp4", ".versteckt.mp4", "notiz.txt", "", ".", "x/../gut.mp4", "gut.mp4\0",
              "autovideomonk/cache/x.mp4", "autovideomonk/fertig/tmp_x.mp4", "autovideomonk/fertig/../cache/x.mp4", "A" * 5000 + ".mp4"):
        for weg in ("/medien", "/api/spiel", "/spiel", "/bild"):
            s, _, b = hol("A", d, weg)
            assert s == 404 and b"geheim" not in b and str(tmp_path).encode() not in b, (weg, d)
    for p in ("..", ".", "", "A/../B", "V", "../projekte/A", "/etc", "A\0"):
        assert hol(p, "gut.mp4")[0] == 404 and drin("GET", "/api/projekt?" + urlencode({"p": p}))[0] == 404, p
    assert "V" not in [x["name"] for x in drin.json("GET", "/api/projekte")[1]["projekte"]]


def test_teilstuecke(drin):
    o = drin.app.ablage.haupt / "A"
    o.mkdir()
    (o / "a.mp4").write_bytes(bytes(range(100)))
    hol = lambda r, art="GET": drin(art, "/medien?p=A&d=a.mp4", Range=r)
    s, k, b = hol("bytes=10-19")
    assert (s, k["Content-Range"], b) == (206, "bytes 10-19/100", bytes(range(10, 20)))
    assert hol("bytes=90-")[2] == hol("bytes=-10")[2] == hol("bytes=90-500")[2] == bytes(range(90, 100))
    s, k, _ = hol("bytes=100-")
    assert s == 416 and k["Content-Range"] == "bytes */100"
    s, k, b = hol(None)
    assert s == 200 and len(b) == 100 and k["Accept-Ranges"] == "bytes" and "Content-Disposition" not in k
    assert hol("bytes=0-1", "HEAD")[2] == b""
    assert drin("GET", "/medien?p=A&d=a.mp4&laden=1")[1]["Content-Disposition"].startswith("attachment")


def test_hochladen_mit_abbruch_und_fortsetzen(drin, monkeypatch):
    monkeypatch.setattr(ap, "TEIL", 1000)
    o = drin.app.ablage.haupt / "A"
    o.mkdir()
    inhalt = os.urandom(2500)
    neu = lambda **k: drin.json("POST", "/api/hoch", {"p": "A", "name": "../x/IMG:1.MOV", "groesse": 2500, "kennung": "abc", "zeit": 1.6e12, **k})
    s, d = neu()
    assert s == 200 and (d["ab"], d["name"]) == (0, "IMG_1.MOV")
    weg = lambda ab, id=d["id"]: f"/api/hoch?p=A&id={id}&ab={ab}"
    assert drin.json("PUT", weg(0), roh=inhalt[:1000])[1] == {"ab": 1000, "fertig": False}
    # Verbindung reißt mitten im Stück: Das Angekommene zählt
    v = http.client.HTTPConnection("127.0.0.1", drin.port)
    v.putrequest("PUT", weg(1000), skip_host=True)
    for a, b in {"Host": drin.wirt, "Origin": f"http://{drin.wirt}", "Cookie": f"monk={drin.keks}", "Content-Length": 1000}.items():
        v.putheader(a, b)
    v.endheaders(inhalt[1000:1300])
    time.sleep(.3)
    v.close()
    time.sleep(.5)
    assert neu()[1]["ab"] == 1300
    s, a = drin.json("PUT", weg(1000), roh=inhalt[1000:2000])
    assert s == 409 and a["ab"] == 1300
    assert not (o / "IMG_1.MOV").exists() and not drin.json("GET", "/api/projekt?p=A")[1]["videos"]
    assert drin("PUT", weg(1300), roh=inhalt[1300:] + b"zu viel")[0] == 413
    a = drin.json("PUT", weg(1300), roh=inhalt[1300:])[1]
    assert a["fertig"] and not a["lesbar"] and (o / "IMG_1.MOV").read_bytes() == inhalt and (o / "IMG_1.MOV").stat().st_mtime == 1.6e9
    # dieselbe Datei noch einmal, dann eine andere mit gleichem Namen
    d = neu()[1]
    for ab in (0, 1000, 2000):
        a = drin.json("PUT", weg(ab, d["id"]), roh=inhalt[ab:ab + 1000])[1]
    assert a["doppelt"] and len(list(o.glob("*.MOV"))) == 1
    d = neu(groesse=3, kennung="def")[1]
    assert drin.json("PUT", weg(0, d["id"]), roh=b"neu")[1]["name"] == "IMG_1 2.MOV" and (o / "IMG_1.MOV").read_bytes() == inhalt
    assert not list((o / "autovideomonk" / "hochladen").iterdir())


def test_hochladen_lehnt_ab(drin, monkeypatch):
    (drin.app.ablage.haupt / "A").mkdir()
    neu = lambda **k: drin("POST", "/api/hoch", {"p": "A", "name": "a.mp4", "groesse": 10, "kennung": "1", **k})[0]
    assert [neu(name=x) for x in ("a.sh", "a.html", ".mp4", "mp4", "a.mp4/", 5)] == [415] * 6
    assert neu(name="IMG_1.HEIC") == neu(name="foto.jpg") == 200
    assert neu(groesse=0) == neu(groesse=-5) == neu(groesse="9") == neu(groesse=True) == neu(kennung="../x") == 400
    assert neu(groesse=ap.GROESSTE + 1) == 413 and neu(p="..") == 404
    assert drin("PUT", "/api/hoch?p=A&id=../../x&ab=0", roh=b"x")[0] == 404
    monkeypatch.setattr(ap, "RESERVE", 1 << 60)
    assert neu() == 507
    assert drin("POST", "/api/projekte", {"name": "x" * 70000})[0] == 413


def test_jedes_material_wird_abspielbar(drin):
    o = drin.app.ablage.haupt / "A"
    o.mkdir()
    ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=60:d=1", "-f", "lavfi", "-i", "sine=d=1", "-c:v", "mpeg4", "-c:a", "pcm_s16le", o / "a.avi")
    ff("-f", "lavfi", "-i", "sine=d=1", o / "b.ogg")
    (o / "c.mp4").write_bytes(b"kaputt")

    def fertig(n):
        for _ in range(200):
            d = drin.json("GET", f"/api/spiel?p=A&d={n}")[1]
            if d["stand"] in ("fertig", "fehler"):
                return d
            time.sleep(.1)
    from monk.ff import sonde
    url = fertig("a.avi")["url"]
    s, k, b = drin("GET", url, Range="bytes=0-99")
    assert s == 206 and k["Content-Type"] == "video/mp4" and len(b) == 100
    i = sonde(ap.Rechner.ziel(ap.Projekt(o), o / "a.avi"))
    assert (i["breite"], i["hoehe"], i["fps"], i["ton"]) == (1280, 720, 30, True)
    assert drin("GET", fertig("b.ogg")["url"])[1]["Content-Type"] == "audio/mp4"
    d = fertig("c.mp4")
    assert d["stand"] == "fehler" and str(o) not in d["text"]
    s, k, b = drin("GET", "/bild?p=A&d=a.avi")
    assert s == 200 and k["Content-Type"] == "image/jpeg" and b[:2] == b"\xff\xd8"


def test_gespraech_ueber_http(drin, ordner):
    ordner.rename(drin.app.ablage.haupt / "Farben")
    o, f = drin.app.ablage.haupt / "Farben", drin.app.faden("Farben")

    def bis(was, zeit=120):
        ende = time.time() + zeit
        while time.time() < ende:
            with f.neues:
                if was():
                    return
            time.sleep(.05)
        pytest.fail(f"Wartet vergeblich: {f.verlauf[-5:]}")
    frage = lambda: f.wartet and f.verlauf[-1][1]
    tu = lambda **d: drin.json("POST", "/api/tu", {"p": "Farben", **d})
    assert tu(was="note", note=5, text="", fassung=1)[0] == 409             # noch keine Fassung
    assert drin("POST", "/api/start", {"p": "Farben"})[0] == 200
    bis(frage)
    assert drin("POST", "/api/sag", {"p": "Farben", "text": "10 Sekunden, hochkant, am Anfang rot"})[0] == 200
    assert drin("POST", "/api/sag", {"p": "Farben", "text": "zu früh"})[0] == 409
    bis(frage)
    d = frage()
    assert ["rot", "1"] not in d["knoepfe"] and d["leer"] == "Egal, entscheide du" and d["phase"] == "klaeren"
    drin("POST", "/api/sag", {"p": "Farben", "text": "los"})
    bis(frage)
    if frage()["leer"] == "Vorschau bauen":
        drin("POST", "/api/sag", {"p": "Farben", "text": "", "anzeige": "Vorschau bauen"})
    bis(lambda: f.wartet == "verbessern")
    text = json.dumps(f.verlauf, ensure_ascii=False)
    assert str(o) not in text and "Enter" not in text and [x["nr"] for _, x in f.verlauf if x["typ"] == "fassung"] == [1]
    # ansehen
    s = drin.json("GET", "/api/projekt?p=Farben")[1]
    assert drin("GET", s["fassungen"][0]["vorschau"])[1]["Content-Type"] == "video/mp4"
    v1 = drin.json("GET", "/api/fassung?p=Farben&v=1")[1]
    assert v1["szenen"][0]["quelle"].startswith("rot") and drin("GET", "/bild?p=Farben&v=1&nr=2")[2][:2] == b"\xff\xd8" and drin("GET", "/bild?p=Farben&v=1&nr=999")[0] == 404
    # Szene antippen: austauschen, behalten, freigeben
    assert tu(was="aendern", text="Szene 2 austauschen", fassung=1)[0] == 200
    bis(lambda: f.wartet == "verbessern")
    v2 = drin.json("GET", "/api/fassung?p=Farben&v=2")[1]
    assert [x["nr"] for x in v2["szenen"] if x["neu"]] == [2] and v2["vorher"] == 1
    for was, soll in (({"was": "aendern", "text": "Szene 3 behalten"}, True), ({"was": "freigeben", "nr": 3}, False)):
        assert tu(**was, fassung=2)[0] == 200
        bis(lambda: f.wartet == "verbessern")
        assert drin.json("GET", "/api/fassung?p=Farben&v=2")[1]["szenen"][2]["fest"] is soll
    # Neu geladene Seite bekommt den ganzen Verlauf, eine unterbrochene nur das Fehlende
    assert _strom(drin, 2)[0] == {"typ": "anfang"} and _strom(drin, 1, f"{f.lauf}-{f.nr - 1}")[0]["typ"] == "frage"
    # Beenden, dann startet eine Handlung das Gespräch von selbst wieder, auch von einer älteren Fassung aus
    f.beende()
    bis(lambda: not f.laeuft())
    assert tu(was="aendern", text="Szene 1 zu dunkel", fassung=1)[0] == 200
    bis(lambda: f.wartet == "verbessern")
    p = plan_von(o)
    assert p["version"] == 3 and p["plaetze"][0]["filter"] == [["belichtung", .4]] and [x["quelle"].split("/")[-1] for x in p["plaetze"]] == [x["quelle"] for x in v1["szenen"]]
    # volle Größe, Note
    assert tu(was="rendern", ziel="../x", fassung=3)[0] == 400 and tu(was="note", note=6, text="", fassung=3)[0] == 400 and tu(was="aendern", text="x", fassung=77)[0] == 409
    assert tu(was="rendern", ziel="klein", vierk=False, fassung=3)[0] == 200
    bis(lambda: f.wartet == "verbessern")
    s = drin.json("GET", "/api/projekt?p=Farben")[1]["fassungen"][-1]
    assert s["von"] == 3 and s["fertig"][0]["ziel"] == "Klein" and "_v003_vorschau" in s["vorschau"]
    assert tu(was="note", note=4, text="Tempo super", fassung=s["nr"])[0] == 200
    bis(lambda: f.wartet == "verbessern")
    assert "Gemerkt" in json.dumps(f.verlauf[-6:])
    # Abbrechen beendet den Prozess mitten in der Arbeit und gibt den Ordner frei
    tu(was="rendern", ziel="standard", fassung=3)
    time.sleep(.5)
    assert drin("POST", "/api/abbrechen", {"p": "Farben"})[0] == 200
    bis(lambda: not f.laeuft(), 10)
    with ap.Projekt(o).pfad(".sperre").open("w"), __import__("monk.projekt").projekt.sperre(o):
        pass


def _strom(web, n, id=None):
    v = http.client.HTTPConnection("127.0.0.1", web.port, timeout=20)
    v.request("GET", "/api/strom?p=Farben", headers={"Cookie": f"monk={web.keks}", **({"Last-Event-ID": id} if id else {})})
    r, aus = v.getresponse(), []
    while len(aus) < n:
        z = r.readline().decode()
        if z.startswith("data: "):
            aus.append(json.loads(z[6:]))
    v.close()
    return aus


def test_gespraech_meldet_vorschlaege_strukturiert(ordner):
    fragen, text = [], []

    def ein(_):
        fragen.append(json.loads(json.dumps(g.angebot)))
        return {0: "etwas mit Farben", 1: "1", 2: "ende"}[len(fragen) - 1]
    g = Gespraech(str(ordner), ein=ein, aus=text.append, knoepfe=True)
    g.starte()
    assert fragen[0]["knoepfe"] == [] and fragen[0]["leer"] == "Egal, entscheide du"
    assert fragen[1]["knoepfe"][0] == ["Hochkant fürs Handy (Reel, TikTok, Shorts)", "1"] and fragen[1]["leer"] == "passend zum Material"
    assert fragen[2]["leer"] == "30 Sekunden"
    assert not any("  1  " in x or "monk start" in x for x in text)


def test_handlung_verdraengt_offene_frage(ordner):
    """Wer auf eine Szene tippt, während monk nachfragt, will die Szene geändert haben."""
    assert cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"]) == 0
    schritte = ["irgendwie anders halt", Direkt("aendern", text="Szene 1 austauschen"), "ende"]

    def ein(_):
        x = schritte.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    Gespraech(str(ordner), ein=ein, aus=lambda t="": None, knoepfe=True, weiter=True).starte()
    assert not schritte and plan_von(ordner)["version"] == 2


def test_dienst_schreibt_nur_die_datei(haupt, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "c"))
    (haupt / "Meine 100% Videos").mkdir()
    assert cli.main(["app", "--dienst", "--tailscale", "--ordner", str(haupt / "Meine 100% Videos")]) == 0
    t, aus = (tmp_path / "c" / "systemd" / "user" / "monk-app.service").read_text(), capsys.readouterr().out
    assert 'Meine 100%% Videos"' in t and '"--tailscale"' in t and os.environ["MONK_APP_CODE"] not in t
    assert "systemctl --user enable --now monk-app" in aus and "tailscale serve" in aus


def test_nur_dieser_rechner_ist_die_vorgabe(haupt, monkeypatch, capsys):
    gebunden = []

    def merke(app, adresse, port):
        gebunden.append(adresse)
        raise OSError(98, "belegt")
    monkeypatch.setattr(ap, "server", merke)
    assert cli.main(["app", "--ordner", str(haupt)]) == 2 and gebunden == ["127.0.0.1"] and "--port 8421" in capsys.readouterr().err
    monkeypatch.setattr(ap, "_tailscale", lambda *a: None)
    assert cli.main(["app", "--ordner", str(haupt), "--tailscale"]) == 2 and "Tailscale" in capsys.readouterr().err
    monkeypatch.setattr(ap, "_tailscale", lambda *a: "100.99.1.2\n" if a[0] == "ip" else '{"Self": {"DNSName": "brain.x.ts.net."}}')
    monkeypatch.setattr(ap, "server", lambda app, adresse, port: gebunden.append((adresse, sorted(app.namen))) or merke(app, adresse, port) if adresse != "127.0.0.1" else None)
    cli.main(["app", "--ordner", str(haupt), "--tailscale"])
    assert gebunden[1][0] == "100.99.1.2" and "brain.x.ts.net" in gebunden[1][1]
    assert cli.main(["app", "--ordner", str(haupt), "--offen"]) == 2 and "Achtung" in capsys.readouterr().err


def test_pfade_bleiben_im_rechner():
    assert ap.ohne_pfade("fehlt: /srv/p/Mein Dreh/autovideomonk/plaene/plan_v001.json, siehe /etc/x/y.txt und 1/5 oder https://a.de/b/c", "/srv/p/Mein Dreh") == "fehlt: autovideomonk/plaene/plan_v001.json, siehe y.txt und 1/5 oder https://a.de/b/c"


def test_dienst_laesst_sich_beenden(haupt, tmp_path):
    """Im Hintergrund gestartete Programme ignorieren Strg+C. systemd beendet mit SIGTERM, das muss trotzdem gehen."""
    import signal
    import socket
    import subprocess
    import sys
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, "-m", "monk.cli", "app", "--ordner", str(haupt), "--port", str(port)], stdout=subprocess.PIPE, text=True,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
    try:
        for z in p.stdout:
            if "Beenden mit" in z:
                break
        time.sleep(.5)
        p.terminate()
        assert p.wait(10) == 0
    finally:
        p.kill()
