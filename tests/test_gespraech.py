"""Das Gespräch, mit vorgegebenen Antworten durchgespielt."""
import json
import re

import pytest
from test_monk import _llm, ff, klick, ordner, plan_von, sauber  # noqa: F401

from monk import cli, gedaechtnis as gd
from monk.cli import deute_aenderung
from monk.gespraech import Gespraech, ordner_aus


@pytest.fixture(autouse=True)
def ohne_bildschirm(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)


def spiele(ordner, antworten, **kw):
    """Antworten sind Paare (Muster in der letzten Frage, Antwort). So fällt auf, wenn eine Frage fehlt oder doppelt kommt."""
    text, seit, rest = [], [], list(antworten)

    def ein(prompt):
        offen = "\n".join(seit) + prompt
        assert rest, "Unerwartete Frage:\n" + offen
        muster, antwort = rest.pop(0)
        assert re.search(muster, offen, re.I | re.S), f"Erwartet: {muster}\nBekommen:\n{offen}"
        seit.clear()
        text.append("du> " + antwort)
        return antwort

    def aus(t=""):
        text.append(t), seit.append(t)
    Gespraech(ordner, ein=ein, aus=aus, **kw).starte()
    assert not rest, f"Nicht gebrauchte Antworten: {rest}"
    return "\n".join(text)


def test_gefuehrt_von_der_idee_bis_zur_note(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "ein kleines Video über Farben"),
        ("Wo wird es gezeigt", "1"),
        ("Wie lang", "12 Sekunden"),
        ("als Erstes", "rot"),
        ("aufhören", "blau"),
        ("dazwischen", "gelb, gruen"),
        ("anfühlen", "2"),
        ("Titel", "Mein Titel"),
        ("Passt das", ""),
        ("Was soll anders", "Szene 1 austauschen"),
        ("Was soll anders", "irgendwie anders halt"),
        ("nicht verstanden.*Meinst du", "alles ruhiger"),
        ("Was soll anders", "fertig"),
        ("voller Größe", ""),
        ("Note", "4, Tempo super"),
    ])
    p = plan_von(ordner)
    a = p["auftrag"]
    assert a["format"] == "9:16" and a["dauer_s"] == 12 and a["titel"] == "Mein Titel"
    assert [(s["wo"], s["suche"]) for s in a["szenen"]] == [("anfang", "rot"), ("ende", "blau"), ("mitte", "gelb"), ("mitte", "gruen")]
    assert a["filter"] and 0.8 < a["tempo"] < 1.0           # 1,4 und dann ruhiger
    assert list((ordner / "autovideomonk" / "fertig").glob(f"*_v{p['version']:03}.mp4"))
    g = gd.lade()
    n = [b for b in g["belege"] if b["quelle"] == "note"]
    assert len(n) == 1 and n[0]["noten"]["tempo"] == 5 and n[0]["kontext"]["format"] == "hochkant"
    assert "Bis zum nächsten Video" in t


def test_fragt_nur_was_offen_ist_und_los_kuerzt_ab(ordner):
    spiele(str(ordner), [
        ("Was soll das Video werden", "Reel, 8 Sekunden, am Anfang rot, am Ende blau, schnelle Schnitte, Titel \"Hallo\""),
        ("dazwischen", "los"),                                # Format, Länge, Anfang, Ende wurden nicht gefragt
        ("Was soll anders", "ende"),
    ])
    assert plan_von(ordner)["auftrag"]["titel"] == "Hallo"


def test_zurueck_hilfe_nachschlagen_und_ersetzen(ordner):
    t = spiele(str(ordner), [
        ("Was soll das Video werden", "hilfe"),
        ("", "was ist ein Match Cut?"),
        ("", "Querformat, am Ende blau"),
        ("Wie lang", "keine Ahnung was du meinst"),
        ("Wie lang", "10"),
        ("als Erstes", "rot"),
        ("dazwischen", "zurück"),
        ("als Erstes", "gelb"),
        ("dazwischen", "egal"),
        ("anfühlen", "egal"),
        ("Titel", ""),
        ("Passt das", "am Ende lieber gruen"),
        ("Jetzt richtig", "ja"),
        ("Was soll anders", "ende"),
    ])
    assert "ähnliches Bild" in t
    assert [(s["wo"], s["suche"]) for s in plan_von(ordner)["auftrag"]["szenen"]] == [("anfang", "gelb"), ("ende", "gruen")]


def test_weiterarbeiten_und_vorige_fassung(ordner):
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    a = plan_von(ordner)
    spiele(str(ordner), [
        ("schon Fassung 1.*weiterarbeiten", "ja"),
        ("Was soll anders", "Szene 2 austauschen"),
        ("Was soll anders", "zurück"),
        ("Fassung 1.*Was soll anders", "Szene 1 austauschen"),
        ("Was soll anders", "ende"),
    ])
    b = plan_von(ordner)
    assert b["version"] == 3 and b["plaetze"][1]["ab_s"] == a["plaetze"][1]["ab_s"]       # Fassung 3 baut auf 1 auf, nicht auf 2


def test_feste_regel_nur_mit_zustimmung(ordner):
    cli.main(["mach", str(ordner), "6 Sekunden", "--vorschau"])
    spiele(str(ordner), [("weiterarbeiten", "ja"), ("Was soll anders", "fertig"), ("voller Größe", ""), ("Note", "3 ich will immer zuerst ein Gesicht"), ("festen Regel", "ja")])
    assert "immer zuerst ein Gesicht" in gd.lade()["notizen"][0]["text"]


def test_ordner_wird_erfragt(ordner, tmp_path):
    (tmp_path / "leer").mkdir()
    spiele(str(tmp_path / "leer"), [("In welchem Ordner", str(tmp_path / "gibts nicht")), ("In welchem Ordner", f"'{ordner}'"), ("Was soll das Video", "ende")])
    assert ordner_aus(ordner.as_uri()) == ordner and ordner_aus(str(ordner).replace(" ", "\\ ").replace("'", "\\'")) == ordner


def folge(monkeypatch, antworten):
    """Sprachmodell mit vorgegebenen Antworten; merkt sich, was es zu sehen bekam."""
    from monk import auftrag
    gesehen = []

    def chat(nachrichten, zeit=90):
        gesehen.append(nachrichten)
        x = antworten.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    monkeypatch.setenv("MONK_LLM_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(auftrag, "chat", chat)
    return gesehen


def test_freies_gespraech_mit_sprachmodell(ordner, monkeypatch):
    gesehen = folge(monkeypatch, [
        {"sagen": "Schön! Wie lang soll es sein?", "setze": {"format": "9:16", "art": "farben-reel"}},
        {"aktion": "suche", "text": "rot"},
        {"sagen": "Rot am Anfang, gut. Soll ich loslegen?", "setze": {"dauer_s": 8, "szenen": [{"wo": "anfang", "suche": "rot"}], "tempo": 99, "quatsch": 1}},
        {"sagen": "Ich baue.", "aktion": "vorschau"},
        {"sagen": "Mache ich.", "aktion": "aendern", "text": "Szene 1 austauschen"},
        {"sagen": "Ich bewerte mit 5!", "aktion": "note", "text": "5"},        # Modell darf keine Note erfinden
        {"sagen": "Rechne in voller Größe. Welche Note?", "aktion": "fertig"},
        {"sagen": "Danke!", "aktion": "note", "text": "4"},
    ])
    t = spiele(str(ordner), [
        ("Erzähl mir", "ein Reel über Farben"), ("Wie lang", "8 Sekunden, mit Rot anfangen"), ("loslegen", "ja"),
        ("Was meinst du", "die erste Szene gefällt mir nicht"), ("", "ganz nett"), ("Zahl von 1 bis 5", "gut, fertig machen"), ("Welche Note", "4 Farben super"),
    ])
    p = plan_von(ordner)
    assert p["auftrag"]["tempo"] == 2.5 and p["auftrag"]["dauer_s"] == 8 and p["erfahrung"]["kontext"]["art"] == "farben-reel"
    n = [b for b in gd.lade()["belege"] if b["quelle"] == "note"]
    assert len(n) == 1 and n[0]["noten"]["look"] == 5
    assert "[Ergebnis] Suche" in json.dumps(gesehen[2], ensure_ascii=False)
    assert "Bis zum nächsten Video" in t


def test_sprachmodell_faellt_mitten_im_gespraech_aus(ordner, monkeypatch):
    folge(monkeypatch, [{"sagen": "Wie lang?", "setze": {"format": "16:9"}}, OSError("weg")])
    spiele(str(ordner), [
        ("Erzähl mir", "ein Video, am Ende blau"), ("Wie lang", "9 Sekunden"),
        ("antwortet gerade nicht.*Was soll das Video", "egal"), ("als Erstes", "los"), ("Was soll anders", "ende"),
    ])
    a = plan_von(ordner)["auftrag"]
    assert a["dauer_s"] == 9 and a["format"] == "16:9"


@pytest.mark.parametrize("text,feld,wert", [("zu hektisch", "tempo", .65), ("das ist mir zu langsam", "tempo", 1.4), ("Anfang zu schnell", "anfang_tempo", .65),
                                            ("harte Schnitte", "uebergang", (None, "schnitt")), ("schwarzweiß", "filter", [(None, "schwarzweiss", .5)])])
def test_alltagssprache_bei_aenderungen(text, feld, wert):
    assert deute_aenderung(text)[feld] == wert


def test_jeder_vorschlag_der_nachfrage_wird_verstanden():
    for t in ["wärmer", "kühle Farben", "mehr Kontrast", "schwarzweiß", "im Kino-Look", "bunter", "harte Schnitte", "weiche Blende", "Reißschwenk", "Schwarzblende", "Light Leak", "ruhiger", "schneller"]:
        e = deute_aenderung(t)
        assert not e["offen"] and any(v for k, v in e.items() if k != "offen"), t


def test_kleines_ist_keine_laenge():
    from monk import auftrag
    a = auftrag.regeln("ein kleines Video über Farben")       # "kl-eine-s" wurde als eine Sekunde gelesen
    assert a["dauer_s"] is None and not a["szenen"]
    assert auftrag.regeln("in eineinhalb Minuten")["dauer_s"] == 90 and auftrag.regeln("90s Video")["dauer_s"] == 90


def test_aufhoeren_mitten_im_sichten_haengt_nicht(ordner, monkeypatch):
    import subprocess
    import time
    from monk import material
    from monk.ff import ffmpeg

    def lange(pfad, info, schritt):
        ffmpeg("-v", "error", "-re", "-f", "lavfi", "-i", "color=d=60", "-f", "null", "-")
    monkeypatch.setattr(material, "_sichte", lange)
    ab = time.time()
    spiele(str(ordner), [("Was soll das Video", "ende")])
    assert time.time() - ab < 8
    assert subprocess.run(["pgrep", "-f", "color=d=60"], capture_output=True).returncode == 1


def test_auch_der_ersatz_wird_geprueft(ordner):
    spiele(str(ordner), [
        ("Was soll das Video", "Reel, 8 Sekunden, am Anfang Einhorn, am Ende Drache"),
        ("Einhorn.*nicht sicher", "ein Kobold"), ("Kobold.*nicht sicher", "rot"),
        ("Drache.*nicht sicher", "Trotzdem versuchen"), ("dazwischen", "los"), ("Was soll anders", "ende"),
    ])
    assert [s["suche"] for s in plan_von(ordner)["auftrag"]["szenen"]] == ["rot", "Drache"]


def test_als_echtes_programm_ohne_ersetzte_ausgabe(ordner):
    """Alle anderen Tests ersetzen Ein- und Ausgabe. Dieser startet monk so, wie ein Mensch es tut, bis nach der Note."""
    import subprocess
    import sys
    for f in ordner.rglob("*.wav"):
        f.unlink()                                          # ohne Musik gibt es sicher eine Hinweiszeile
    antworten = "Reel, 6 Sekunden, am Anfang rot\nlos\nSzene 1 austauschen\nfertig\n\n4 Tempo super\n"
    r = subprocess.run([sys.executable, "-m", "monk.cli", "start", str(ordner), "--ohne-bildmodell"], input=antworten, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stderr[-1500:]
    assert "Dein Video:" in r.stdout and "Bis zum nächsten Video" in r.stdout
    assert [b for b in gd.lade()["belege"] if b["quelle"] == "note"]
