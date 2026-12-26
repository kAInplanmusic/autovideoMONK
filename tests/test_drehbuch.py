"""Ein Text als Regieanweisung: Text zerlegen, Zeiten finden, Bilder zuordnen, Drehliste, Bauen und Ändern."""
import csv
import json
import shutil
import zipfile

import numpy as np
import pytest
from hilfen import _llm, bilder, ff, laute, plan_von, ton_von, video_mit_ton

from monk import MonkFehler, cli, drehbuch as db, mcp, sprache, warum, wissen
from monk.projekt import Projekt

TEXT = """Titel: Vier Farben
Regie: ruhig

[rot]
Am Morgen fängt alles an. Danach wird es hell.

Bild: gruen
Später gehen wir hinaus und bleiben eine Weile dort.

(Bild: blau, Zeitlupe)
Am Abend ist es still.
"""


def _dreh(o, text=TEXT, name="film.txt"):
    (o / name).write_text(text, encoding="utf-8")
    return o


def _abschnitte(text):
    return [[(e["text"], e["regie"]) for e in a] for a in db.zerlege(text)["abschnitte"]]


# --- Text zerlegen ---------------------------------------------------------------------------------
def test_text_wird_zerlegt():
    b = db.zerlege(TEXT)
    assert b["titel"] == "Vier Farben" and b["regie"] == ["ruhig"]
    assert [[(e["text"], e["regie"]) for e in a] for a in b["abschnitte"]] == [
        [("Am Morgen fängt alles an.", ["rot"]), ("Danach wird es hell.", [])], [("Später gehen wir hinaus und bleiben eine Weile dort.", ["gruen"])], [("Am Abend ist es still.", ["blau, Zeitlupe"])]]


def test_zeilenumbrueche_und_seiten_zerreissen_keinen_satz():
    assert _abschnitte("Hinter dem alten Hafen\nliegt ein Garten,\n\nden kaum einer kennt.\n■\nEin neuer Teil.") == [[("Hinter dem alten Hafen liegt ein Garten, den kaum einer kennt.", [])], [("Ein neuer Teil.", [])]]
    assert _abschnitte("Das kostet z. B. Geld bei Dr. Weber. Fertig.")[0][0][0] == "Das kostet z. B. Geld bei Dr. Weber."
    assert [t for t, _ in _abschnitte("Der Wald\nDer See\nDer Berg")[0]] == ["Der Wald", "Der See", "Der Berg"]


@pytest.mark.parametrize("text", ["# Eins\nHallo Welt.\n## Zwei\nNoch was.", "Szene 1: Anfang\nHallo Welt.\nSzene 2\nNoch was.", "Sprecher: Hallo Welt.\n***\nOff: Noch was."])
def test_ueberschriften_und_rollen_werden_nicht_gesprochen(text):
    assert _abschnitte(text) == [[("Hallo Welt.", [])], [("Noch was.", [])]]


def test_ein_satz_der_mit_teil_beginnt_ist_keine_ueberschrift():
    assert _abschnitte("Das Boot ist\nTeil unserer Sammlung.") == [[("Das Boot ist Teil unserer Sammlung.", [])]]


def test_anweisung_mitten_im_satz_und_ohne_text():
    assert _abschnitte("Erst das [Nadel] dann jenes. Ende. [Werkstatt, 5 Sekunden]") == [[("Erst das", []), ("dann jenes.", ["Nadel"]), ("Ende.", []), ("", ["Werkstatt, 5 Sekunden"])]]


def test_endloser_satz_bekommt_mehrere_bilder():
    e = _abschnitte("Und dann gingen wir weiter, " * 30 + "bis zum Meer.")[0]
    assert len(e) > 4 and max(len(t.split()) for t, _ in e) <= 32 and e[-1][0].endswith("Meer.")
    assert len(_abschnitte("A B " * 20000)[0]) > 1000
    with pytest.raises(MonkFehler, match="zu lang"):
        db.zerlege("Hallo Welt. " * 20000)


def test_leerer_text_sagt_es():
    with pytest.raises(MonkFehler, match="kein Text"):
        db.zerlege("\n\n***\n")


def test_word_und_pdf(tmp_path):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    with zipfile.ZipFile(tmp_path / "a.docx", "w") as z:
        z.writestr("word/document.xml", f'<w:document {w}><w:body><w:p><w:r><w:t>Hallo </w:t></w:r><w:r><w:t>Welt.</w:t></w:r></w:p><w:p/><w:p><w:r><w:t>Größe.</w:t></w:r></w:p></w:body></w:document>')
    assert _abschnitte(db.lies(tmp_path / "a.docx")) == [[("Hallo Welt.", [])], [("Größe.", [])]]
    (tmp_path / "b.docx").write_text("kein Word")
    with pytest.raises(MonkFehler, match="als .txt"):
        db.lies(tmp_path / "b.docx")
    (tmp_path / "c.pdf").write_text("kein PDF")
    with pytest.raises(MonkFehler, match="als .txt"):
        db.lies(tmp_path / "c.pdf")


# --- Zeiten ---------------------------------------------------------------------------------------
def _einheiten(*texte):
    return [[{"text": t, "regie": []} for t in texte]]


def test_zeiten_geschaetzt_und_gestreckt():
    a = _einheiten("Ein kurzer Satz.", "Ein deutlich längerer Satz mit viel mehr Wörtern darin.")
    lang = db.zeiten_geschaetzt(a)
    x, y = a[0]
    assert x["von"] == db.VORLAUF and x["bis"] < y["von"] < y["bis"] < lang and y["bis"] - y["von"] > x["bis"] - x["von"]
    assert db.zeiten_geschaetzt(a, 20) == 20 and a[0][1]["bis"] < 20


def test_zeiten_aus_der_aufnahme_auch_mit_versprechern():
    a = _einheiten("Hallo liebe Leute.", "Heute geht es um Holz.", "", "Danke fürs Zuschauen.")
    w = [[1, 1.4, "Hallo"], [1.5, 2, "liebe"], [2, 2.5, "Leute."], [4, 4.3, "Ähm"], [5, 5.4, "Heute"], [5.4, 5.7, "steht"], [5.7, 6, "es"], [6, 6.3, "um"], [6.3, 7, "Holz."], [12, 12.4, "Danke"], [12.5, 13, "fürs"], [13, 13.6, "Zuschauen"]]
    assert db.zeiten_gehoert(a, w, 14) > .85
    assert [(round(e["von"] - db.VORLAUF, 1), round(e["bis"] - db.VORLAUF, 1)) for e in a[0]] == [(1, 2.5), (5, 7), (7, 12), (12, 13.6)]
    assert db.zeiten_gehoert(_einheiten("Etwas ganz anderes steht hier."), w, 14) < .4


def test_zeiten_ohne_mitschrift_ueberspringen_die_stille():
    a = _einheiten("Zehn Buch.", "Zehn Buch.")
    db.zeiten_verteilt(a, [False] * 100 + [True] * 200 + [False] * 500 + [True] * 200, 10)
    assert [round(e["von"] - db.VORLAUF) for e in a[0]] == [1, 8] and round(a[0][0]["bis"] - db.VORLAUF) == 3


# --- Bilder ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz,erwartet", [
    ("Wer morgen anfängt, dem hilft die Zukunft.", ["Zukunft"]), ("Ich glaube, das reicht.", []), ("Eins ist klar: Wenn einer fragt, dann sagst du ja.", []), ("Ohne Erwartungen.", []),
    ("Er war immer der Schnellste hier.", []), ("Mein Mentor Tom Weber hat mir das gezeigt.", ["Mentor"]), ("Zum Beispiel Bello.", ["Bello"]),
    ("Am Himmel stehen Drachen.", ["Drachen", "Himmel"]), ("In der Stadt kennt jeder den Leuchtturm.", ["Leuchtturm", "Stadt"]),
])
def test_was_ein_satz_zeigen_kann(satz, erwartet):
    assert db.kandidaten(satz) == erwartet


def test_in_einem_tattootext_ist_die_maschine_eine_taetowiermaschine():
    from monk import lexikon
    assert lexikon.handelt_von("Das Tattoo ist fertig. Er putzt seine Maschine.") == ("tattoo",) and lexikon.handelt_von("Eine Maschine.") == ()
    assert db.kandidaten("Eine Maschine.", ("tattoo",)) == ["Tätowiermaschine"] and db.kandidaten("Eine Maschine.") != ["Tätowiermaschine"]


def test_eigene_namen_gehen_vor():
    from monk import lexikon
    lexikon.merke("Bello", "brauner Hund")
    assert db.kandidaten("Am Strand läuft Bello mit mir.")[0] == "Bello"


def test_anweisung_mit_effekt_und_fremdem():
    a = db.anweisung("Nadel, Zeitlupe")
    assert a["bilder"] == [{"suche": "Nadel", "effekt": "zeitlupe"}] and not a["offen"]
    assert [b["suche"] for b in db.anweisung("Die Nadel, ganz nah")["bilder"]] == ["Nadel in Nahaufnahme"]
    assert db.anweisung("hochkant")["offen"] == ["hochkant"] and db.anweisung("schwarzweiß")["filter"]


class _Da:
    """Stellvertreter für das Material: Diese Bilder liegen vor"""

    def __init__(self, *da):
        self.da = da

    def stand(self, t):
        return "vorhanden" if t in self.da else "fehlt"


def _laeufe(text, *da, gebiete=()):
    b = db.zerlege(text)["abschnitte"]
    for a in b:
        for e in a:
            if e["regie"]:
                e["anweisung"] = db.anweisung(e["regie"][0])
    db.zeiten_geschaetzt(b)
    return db.besetze(b, _Da(*da), gebiete)


def test_ein_bild_gilt_weiter_bis_etwas_neues_kommt():
    l = _laeufe("Zum Beispiel Bello. Er war schon immer da. Er mag jeden. Dann kommt der Leuchtturm.", "Bello", "Leuchtturm")
    assert [[b["suche"] for b in x["bilder"]] for x in l] == [["Bello"], ["Leuchtturm"]]


def test_fehlendes_steht_da_und_bekommt_kein_falsches_bild():
    l = _laeufe("Zum Beispiel Bello. Dann kommt der Leuchtturm.", "Leuchtturm")
    assert l[0]["bilder"] == [] and l[0]["stand"] == {"Bello": "fehlt"} and l[1]["bilder"][0]["suche"] == "Leuchtturm"


def test_eine_anweisung_schlaegt_die_worte_im_text():
    l = _laeufe("[Hafen]\nZum Beispiel Bello. Dann der Leuchtturm.\n\nUnd der Leuchtturm.", "Bello", "Leuchtturm", "Hafen")
    assert [[b["suche"] for b in x["bilder"]] for x in l] == [["Hafen"], ["Leuchtturm"]]


def test_szenen_sind_lueckenlos_und_nie_zu_kurz():
    l = _laeufe("Ja. Nein. Zum Beispiel Bello. Ja. Dann kommt der Leuchtturm, und der bleibt eine ganze Weile lang stehen, weil er nun einmal nicht laufen kann.", "Bello", "Leuchtturm")
    slots, dazu = db.szenen(l, 30.0, 25)
    assert slots[0][0] == 0 and slots[-1][1] == 750 and all(a[1] == b[0] for a, b in zip(slots, slots[1:])) and len(slots) == len(dazu)
    assert min(b - a for a, b in slots) >= round(db.KURZ * 25) - 1 and {"Bello", "Leuchtturm"} <= {d["suche"] for d in dazu}


# --- Der ganze Weg --------------------------------------------------------------------------------
def test_text_wird_zum_video_und_laesst_sich_aendern(ordner, capsys):
    _dreh(ordner)
    (ordner / "lied.wav").unlink()
    assert cli.main(["drehbuch", str(ordner), "--vorschau"]) == 0
    aus, p = capsys.readouterr().out, plan_von(ordner)
    au = p["auftrag"]
    assert au["bauart"] == "drehbuch" and au["titel"] == "Vier Farben" and au["untertitel"] and au["sprecher"] is None
    folge = [s["quelle"].split("/")[-1].split(" ")[0] for s in p["plaetze"]]
    assert list(dict.fromkeys(folge)) == ["rot", "gruen", "blau"], folge
    assert all(s["effekt"] == "zeitlupe" for s in p["plaetze"] if s["suche"] == "blau") and "geschätzt" in aus
    srt = " ".join(t.replace("\n", " ") for *_, t in wissen.untertitel(p, []))
    assert srt.startswith("Am Morgen fängt alles an.") and srt.endswith("still.") and "Bild:" not in srt and "rot" not in srt
    assert "Im Text heißt es hier: „Am Morgen" in " ".join(warum.saetze(p, 1))
    v = bilder(next((ordner / "autovideomonk" / "fertig").glob("*_v001*.mp4")))
    r, g, b = v[len(v) // 8].reshape(-1, 3).mean(0)
    assert r > 1.5 * max(g, b)
    # Austauschen geht, Umbauen nicht
    assert cli.main(["aendere", str(ordner), "statt Szene 1 gelb", "--vorschau"]) == 0
    q = plan_von(ordner)
    assert "gelb" in q["plaetze"][0]["quelle"] and [s["bis"] for s in q["plaetze"]] == [s["bis"] for s in p["plaetze"]]
    capsys.readouterr()
    assert cli.main(["aendere", str(ordner), "30 Sekunden lang", "--vorschau"]) != 0
    assert "Text vor" in capsys.readouterr().err
    assert len(Projekt(ordner).plaene()) == 2


def test_nach_der_aufnahme_geschnitten(ordner, monkeypatch, capsys):
    """Die Schnitte sitzen auf den gesprochenen Sätzen, die Stimme liegt im Video, die Musik läuft durch, auch wenn sie kürzer ist"""
    w, t = [], 1.0
    for satz, pause in (("Am Morgen fängt alles an.", 1), ("Danach wird es hell.", 6), ("Später gehen wir hinaus und bleiben eine Weile dort.", 5), ("Am Abend ist es still.", 0)):
        for x in satz.split():
            w.append([round(t, 2), round(t + .3, 2), x])
            t += .35
        t += pause
    ton = laute(w, 24)
    video_mit_ton(ordner / "x.mp4", ton)
    ff("-i", ordner / "x.mp4", "-vn", ordner / "Sprecher.wav")
    (ordner / "x.mp4").unlink()
    ff("-i", ordner / "lied.wav", "-t", 12, ordner / "kurz.wav")
    (ordner / "lied.wav").unlink()

    class Ohr:
        def __init__(self, melde=print):
            pass

        def hoere(self, x, sprache="de", fort=None):
            return [{"von": 0, "bis": 24, "text": "", "worte": w}]
    monkeypatch.setattr(sprache, "Ohr", Ohr)
    monkeypatch.setattr(sprache, "da", lambda: True)
    _dreh(ordner)
    assert cli.main(["drehbuch", str(ordner), "hochkant", "--vorschau"]) == 0
    p = plan_von(ordner)
    au, fps = p["auftrag"], p["fps"]
    assert au["sprecher"] == "Sprecher.wav" and p["format"] == "9:16" and not au["untertitel"] and abs(p["bilder"] / fps - 25.5) < .1
    assert p["musik"]["datei"] and "Sprecher" not in json.dumps(p["musik"])
    beginn = {q: next(s["von"] / fps for s in p["plaetze"] if q in s["quelle"]) for q in ("gruen", "blau")}
    satz = {"gruen": next(x[0] for x in w if x[2] == "Später"), "blau": [x[0] for x in w if x[2] == "Am"][1]}
    assert all(abs(beginn[q] - satz[q] - db.VORLAUF) < .1 for q in satz), (beginn, satz)
    video = next((ordner / "autovideomonk" / "fertig").glob("*.mp4"))
    laut = lambda x, a, b: float(np.sqrt(np.mean(x[int(a * 16000):int(b * 16000)] ** 2)))
    x = ton_von(video)
    assert laut(x, 1.6, 3) > 2 * laut(x, 7, 9)          # die Stimme ist vorn, dazwischen nur leise Musik
    capsys.readouterr()


def test_warum_nennt_nur_den_eigenen_satz():
    p = {"fps": 25, "auftrag": {"drehbuch": [[1, 3.02, "Erster."], [3.02, 5, "Zweiter."]]}}
    assert db.an_der_stelle(p, {"von": 0, "bis": 76}) == "Erster." and db.an_der_stelle(p, {"von": 76, "bis": 130}) == "Zweiter."


def test_drehliste_ohne_material(tmp_path, capsys):
    o = _dreh(tmp_path, "Zum Beispiel Bello. Dann kommt der Leuchtturm.")
    assert cli.main(["drehbuch", str(o), "--liste"]) == 0
    aus = capsys.readouterr().out
    assert "Bello" in aus and "zu drehen" in aus and "monk lexikon" in aus
    z = list(csv.DictReader(open(o / "autovideomonk" / "drehliste.csv", encoding="utf-8-sig"), delimiter=";"))
    assert [x["bild"] for x in z] == ["Bello", "Leuchtturm"]
    assert cli.main(["drehbuch", str(o)]) != 0
    assert "--liste" in capsys.readouterr().err


@pytest.mark.parametrize("dauer", ["-5", "0", "0.5", "90000"])
def test_unsinnige_laenge(tmp_path, capsys, dauer):
    assert cli.main(["drehbuch", str(_dreh(tmp_path)), "--liste", f"--dauer={dauer}"]) != 0
    assert "mindestens 2 Sekunden" in capsys.readouterr().err


def test_welcher_text(tmp_path, capsys):
    p = Projekt(tmp_path)
    with pytest.raises(MonkFehler, match="Leg ihn"):
        db.finde_text(p)
    for n in ("a.txt", "b.md", "auftrag.txt"):
        (tmp_path / n).write_text("Hallo.")
    with pytest.raises(MonkFehler, match="a.txt, b.md"):
        db.finde_text(p)
    assert db.finde_text(p, "b.md").name == "b.md"
    for boese in ("../b.md", "/etc/passwd", "c.txt"):
        with pytest.raises(MonkFehler, match="finde ich"):
            db.finde_text(p, boese)


def test_die_aufnahme_ist_keine_musik(tmp_path):
    for n in ("sprecher.mp3", "KI_Sprecher_01.wav", "Voice-Over 2.m4a", "Lautsprecher Song.mp3", "Stimme der Nacht.mp3", "ich.wav"):
        (tmp_path / n).write_bytes(b"x")
    p = Projekt(tmp_path)
    assert [f.name for f in p.musik()] == ["ich.wav", "Lautsprecher Song.mp3", "Stimme der Nacht.mp3"]
    p.stimme = "ich.wav"
    assert "ich.wav" not in [f.name for f in p.musik()]
    with pytest.raises(MonkFehler, match="mehrere"):
        db.finde_stimme(p)


@pytest.mark.parametrize("satz,rest", [
    ("Nimm film.txt als Drehbuch", ""), ("mach ein Video nach dem Drehbuch film.txt, hochkant", "hochkant"), ("Schneide nach dem Drehbuch", ""), ("film.txt", ""), ("use film.txt as script", ""),
    ("60 Sekunden, am Anfang die Werkstatt", None), ("Titel „Mein Text“, der See", None), ("mach den Text größer", None),
])
def test_ein_satz_meint_den_text(tmp_path, satz, rest):
    _dreh(tmp_path)
    assert db.gemeint(Projekt(tmp_path), satz) == (None if rest is None else ("film.txt", rest))


def test_genannter_text_fehlt(tmp_path, capsys):
    _dreh(tmp_path)
    assert db.gemeint(Projekt(tmp_path), "Nimm fehlt.txt als Drehbuch") == ("fehlt.txt", "")
    assert cli.main(["drehbuch", str(tmp_path), "--text", "fehlt.txt"]) != 0 and "fehlt.txt finde ich" in capsys.readouterr().err


def test_mach_versteht_es_auch(ordner):
    _dreh(ordner)
    assert cli.main(["mach", str(ordner), "Nimm film.txt als Drehbuch, ohne Musik", "--vorschau"]) == 0
    p = plan_von(ordner)
    assert p["auftrag"]["bauart"] == "drehbuch" and p["musik"]["datei"] is None


def test_im_gespraech(ordner):
    from monk.gespraech import Ende, Gespraech
    _dreh(ordner)
    ein, aus = iter(["Nimm film.txt als Drehbuch", "statt Szene 1 gelb"]), []

    def hoere(_):
        try:
            return next(ein)
        except StopIteration:
            raise Ende
    Gespraech(str(ordner), ohne_modell=True, gefuehrt=True, ein=hoere, aus=aus.append, oeffne=lambda _: True).starte()
    text = "\n".join(aus).replace("\n", " ")
    assert "Im Ordner liegt ein Text: film.txt" in text and "Ich lese deinen Text" in text
    p = plan_von(ordner)
    assert p["version"] == 2 and p["auftrag"]["bauart"] == "drehbuch" and "gelb" in p["plaetze"][0]["quelle"]


def test_ideen_vom_sprachmodell_nur_auf_wunsch(tmp_path, monkeypatch, capsys):
    s, H = _llm('{"bilder": {"1": "leere Straße", "99": "gibt es nicht"}}')
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.server_address[1]}/v1")
    o = _dreh(tmp_path, "Alles war still. Dann ging es los.")
    assert cli.main(["drehbuch", str(o), "--liste"]) == 0 and not H.anfragen
    assert cli.main(["drehbuch", str(o), "--liste", "--ki"]) == 0 and len(H.anfragen) == 1
    assert "leere Straße" in capsys.readouterr().out
    s.shutdown()


def test_werkzeug_fuer_agenten():
    b = mcp.WERKZEUGE["drehbuch"][3]({"ordner": "o", "text": "film.txt", "nur_liste": True, "wunsch": "hochkant"})
    a = cli.parser().parse_args(b)
    assert a.text == "film.txt" and a.liste and a.wunsch == ["hochkant"] and a.vorschau


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="pdftotext fehlt")
def test_echtes_pdf(tmp_path):
    from PIL import Image
    Image.new("RGB", (50, 50)).save(tmp_path / "foto.pdf")
    with pytest.raises(MonkFehler, match="Foto"):
        db.lies(tmp_path / "foto.pdf")
