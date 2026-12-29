"""Titel, Kontaktbogen, Film-Looks, ehrliches Lernen, gleichzeitige Läufe."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from hilfen import bilder, ff, plan_von

from monk import cli, effekte as ef, gedaechtnis as gd, gestaltung as g, titel

GROESSEN = {"quer": (1920, 1080), "hochkant": (1080, 1920), "quadrat": (1080, 1080)}
LANG = "Tätowiermaschinenrahmenbefestigungsschraube"


def plan_mit(b, h, text, stil=None, abspann=None, dauer=30):
    return {"bilder": dauer * 25, "fps": 25, "groesse": [b, h], "auftrag": {"titel": text, "abspann": abspann, "stil": stil}}


@pytest.mark.parametrize("fmt", GROESSEN)
@pytest.mark.parametrize("text", [LANG, "Neubau", "Ein sehr langer Titel über ein Wochenende in der Werkstatt mit Ölgeruch, Funkenflug und viel zu viel Kaffee"])
def test_titel_wird_nie_abgeschnitten(fmt, text):
    b, h = GROESSEN[fmt]
    zeilen, *_ = titel.setze(text, "klar", "titel", b, h)
    assert 1 <= len(zeilen) <= 3
    kern = lambda s: s.replace(" ", "").replace("\u00a0", "").replace("-", "")
    assert kern("".join(zeilen)) == kern(text)          # kein Buchstabe fehlt
    (_, bild, x, y, *_), = titel.schilder(plan_mit(b, h, text), b, h)
    kasten = bild.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
    links, rechts, oben, unten = x + kasten[0], x + kasten[2], y + kasten[1], y + kasten[3]
    if fmt == "hochkant":
        assert links >= 115 and rechts <= 905 and oben >= 262 and unten <= 1248
        assert (oben + unten) / 2 < 270 + 978 / 3        # oberes Drittel
    else:
        assert links >= .045 * b and rechts <= .955 * b and oben >= .045 * h and (oben + unten) / 2 < h * .42


def test_titelgroesse_folgt_der_laenge_und_der_form():
    gr = lambda t, form="klar", rolle="titel": titel.setze(t, form, rolle, 1080, 1920)[1]
    assert gr("Neubau") == 140 and gr("Sommerfest am See") == 108 and gr("x " * 25) == 86
    assert gr("Neubau", "laut") > gr("Neubau") > gr("Neubau", "kino") and gr("Neubau", rolle="abspann") < 140
    assert titel.setze("Neubau", "kino", "titel", 1080, 1920)[0] == ["NEUBAU"]
    assert [g.FORM_JE_STIL.get(s, "klar") for s in ("doku", "noir", "sport", "vhs")] == ["klar", "kino", "laut", "alt"]


def test_standzeit_nach_textlaenge():
    assert titel.standzeit("Neubau") == 2.0 and titel.standzeit("x" * 45) == pytest.approx(4.0) and titel.standzeit("x" * 200) == 6.0
    (a, b) = titel.schilder(plan_mit(1920, 1080, "x " * 40, abspann="x " * 40, dauer=6), 1920, 1080)
    assert a[5] <= b[4] + 1e-6                          # kurzes Video: nie beide gleichzeitig


@pytest.mark.parametrize("text", [LANG, "Danke fürs Zuschauen"])
def test_titel_sieht_in_1080_und_2160_gleich_aus(text):
    a, b = (titel.schilder(plan_mit(1080 * k, 1920 * k, text), 1080 * k, 1920 * k)[0] for k in (1, 2))
    assert abs(a[1].width * 2 - b[1].width) <= .01 * b[1].width and abs(a[2] * 2 - b[2]) <= 12 and abs(a[3] * 2 - b[3]) <= 6
    klein = np.asarray(b[1].resize(a[1].size), float)
    assert np.abs(klein - np.asarray(a[1], float)).mean() < 9


def test_zeichen_ohne_schrift_werden_kein_kaestchen():
    _, t = titel.waehle_schrift("Feuer \U0001F525\ufe0f los")
    assert t in ("Feuer los", "Feuer \U0001F525 los")


@pytest.mark.parametrize("stil", [None, "vhs"])
def test_titel_im_fertigen_video(ordner, stil):
    extra = ["--stil", stil] if stil else []
    v = []
    for t in ("", "NEUBAU"):
        assert cli.main(["mach", str(ordner), "6 Sekunden, am Anfang blau", "--titel", t, "--vorschau", "--sicher", "--ohne-erfahrung", *extra]) in (0, 3)
        v.append(bilder(max((ordner / "autovideomonk" / "fertig").glob("*.mp4"), key=lambda f: f.stat().st_mtime), 160, 90).astype(int))
    anders = lambda i: (np.abs(v[1][i] - v[0][i])[:40].max(axis=2) > 60).sum()
    assert anders(25) > 80 and anders(110) < 40          # oben steht der Titel, später nicht mehr


@pytest.mark.parametrize("masse,zelle,breit", [("180x320", (180, 320), 5), ("320x180", (320, 180), 3)])
def test_kontaktbogen_passt_zum_format(tmp_path, masse, zelle, breit):
    for i in range(3):
        ff("-f", "lavfi", "-i", f"color=0xC02020:s={masse}:r=25:d=14,noise=alls=12:allf=t", tmp_path / f"{i}.mp4")
    assert cli.main(["mach", str(tmp_path), "12 Sekunden", "--vorschau"]) in (0, 3)
    for name in ("schnitt_v001.jpg", cli.main(["zeig", str(tmp_path)]) or "material_01.jpg"):
        x = np.asarray(Image.open(tmp_path / "autovideomonk" / "boegen" / name).convert("RGB"), int)
        assert x.shape[1] == breit * (zelle[0] + 10) + 10
        kachel = x[20:zelle[1], 20:zelle[0]]               # die erste Kachel ist ganz vom Bild gefüllt
        assert (kachel[..., 0] - kachel[..., 1]).min() > 80


def test_noir_meldet_eigene_schwarzblende_nicht(ordner):
    assert cli.main(["mach", str(ordner), "12 Sekunden", "--stil", "noir", "--vorschau"]) == 0
    assert any(s["uebergang"] == "schwarz" for s in plan_von(ordner)["plaetze"])


def test_echte_schwarzbilder_werden_weiter_gemeldet(tmp_path):
    ff("-f", "lavfi", "-i", "color=black:s=320x180:r=25:d=12", tmp_path / "a.mp4")
    assert cli.main(["mach", str(tmp_path), "6 Sekunden", "--stil", "noir", "--vorschau"]) == 3


FILM = ("portraetfilm", "diafilm", "kinofilm_tag", "kinofilm_kunstlicht", "koernig_sw", "digicam", "camcorder", "film16mm", "sofortbild")


def test_filmlooks_unterscheidbar_und_haut_bleibt_haut(tmp_path):
    import colorsys
    haut = [(233, 190, 160), (198, 134, 96), (120, 80, 60)]
    bild = np.zeros((180, 320, 3), np.uint8)
    bild[:90] = np.linspace(0, 255, 320, dtype=np.uint8)[None, :, None]
    for i, f in enumerate(haut + [(40, 90, 200), (40, 150, 60), (200, 40, 40)]):
        bild[90:, i * 53:(i + 1) * 53] = f
    Image.fromarray(bild).save(tmp_path / "ref.png")
    aus = {}
    for n in FILM:
        ff("-i", tmp_path / "ref.png", "-filter_complex", f"[0:v]format=yuv420p,{ef.filterkette(ef.STIL[n][2]['filter'])}[a]", "-map", "[a]", "-frames:v", 1, tmp_path / f"{n}.png")
        aus[n] = np.asarray(Image.open(tmp_path / f"{n}.png").convert("RGB"), float)
    for i, a in enumerate(FILM):
        for b in FILM[i + 1:]:
            assert np.abs(aus[a] - aus[b]).mean() > 4, (a, b)
        if a == "koernig_sw":
            continue
        for k in range(2):      # helle und mittlere Haut, Mitte der Fläche, ohne Vignette
            feld = aus[a][120:150, k * 53 + 15:k * 53 + 40].mean((0, 1))
            h = colorsys.rgb_to_hsv(*feld / 255)[0] * 360
            assert h < 45 or h > 350, (a, k, h)


def test_filmlooks_aus_text_und_im_katalog():
    from monk import auftrag, katalog
    for text, stil in (("im Diafilm-Look, 20 Sekunden", "diafilm"), ("Kinofilm Kunstlicht Look", "kinofilm_kunstlicht"), ("Camcorder-Look, die Werkstatt", "camcorder"),
                       ("körniger Schwarzweißfilm", "koernig_sw"), ("16 mm Look", "film16mm"), ("Stil Porträtfilm", "portraetfilm")):
        assert auftrag.regeln(text)["stil"] == stil, text
    assert auftrag.regeln("der alte Camcorder liegt auf dem Tisch")["stil"] is None
    k = katalog.suche("Filmmaterial")
    assert {s for s in FILM} <= {e["text"].split("--look ")[1].split(":")[0] for e in k if "--look" in e["text"]}
    assert all("Annäherung" in e["text"] for e in k if "--look" in e["text"])


# --- Ehrlicher lernen --------------------------------------------------------
REEL = {"format": "hochkant", "laenge": "kurz", "art": "reel"}


def bew(g, wurzel, note, grund="", wahl=None, **extra):
    return gd.bewerte(g, wurzel, {"version": 1, "erfahrung": {"kontext": REEL, "wahl": wahl or dict(gd.STANDARD), **extra}}, note, grund)


def test_gesamtnote_lobt_keinen_einzelnen_bereich():
    g = gd.lade()
    assert bew(g, "a", 5) == {}
    assert g["belege"][0]["gesamt"] == 5 and g["belege"][0]["noten"] == {}
    assert gd.empfehle(g, REEL, sicher=True)[1] == []
    gd.speichere(g)
    assert "Gesamtnote 5" in gd.als_text(gd.lade())


def test_genannte_und_gewuenschte_bereiche_zaehlen():
    g = gd.lade()
    assert bew(g, "a", 4, "Tempo super") == {"tempo": 5.0}
    assert bew(g, "b", 2, gewuenscht=["uebergang"]) == {"uebergang": 2.0}
    assert gd.deute("Tempo super, Übergänge nerven")[0] == {"tempo": 5.0, "uebergang": 1.0}


def test_bewaehrt_erst_ab_drei_belegen():
    g, zuegig = gd.lade(), {**gd.STANDARD, "tempo": "zügig"}
    for i, soll in enumerate(("erster Eindruck (1 Beleg)", "erster Eindruck (2 Belege)", "bewährt (3 Belege)")):
        bew(g, i, 5, "Tempo perfekt", zuegig)
        wahl, text, _ = gd.empfehle(g, REEL, sicher=True)
        assert wahl["tempo"] == "zügig" and soll in text[0], text


def test_versuch_nur_etwa_bei_jedem_dritten_video():
    g = gd.lade()
    for i in range(3):
        bew(g, i, 3)
    versuche = []
    for _ in range(9):
        v = gd.empfehle(g, REEL)[2]
        gd.gelaufen(g, v)
        versuche.append(bool(v))
    assert versuche == [True, False, False] * 3


def test_eintraege_sichtbar_und_einzeln_loeschbar(capsys):
    g = gd.lade()
    bew(g, "a", 3, "viel zu schnell geschnitten", {**gd.STANDARD, "tempo": "schnell"})
    bew(g, "b", 5, "Farben toll")
    gd.speichere(g)
    assert cli.main(["gedaechtnis"]) == 0
    t = capsys.readouterr().out
    assert "Eintrag 1:" in t and "| Belege |" in t
    assert cli.main(["gedaechtnis", "--loesche", "1"]) == 0
    assert [b["grund"] for b in gd.lade()["belege"]] == ["Farben toll"]       # samt abgeleitetem Hinweis
    assert cli.main(["gedaechtnis", "--loesche", "99"]) == 2


def test_zweimal_dieselbe_kritik_wird_vorschlag_und_nur_mit_ja_regel(capsys):
    g = gd.lade()
    bew(g, "a", 3, "zu schnell", {**gd.STANDARD, "tempo": "zügig"})
    assert gd.vorschlaege(g) == []
    bew(g, "b", 3, "zu hektisch", {**gd.STANDARD, "tempo": "zügig"})
    (v,) = gd.vorschlaege(g)
    assert (v["dim"], v["option"]) == ("tempo", "normal") and not g["regeln"]
    gd.speichere(g)
    assert cli.main(["gedaechtnis", "--annehmen", str(v["nr"])]) == 0
    g = gd.lade()
    wahl, text, _ = gd.empfehle(g, REEL, sicher=True)
    assert wahl["tempo"] == "normal" and "Deine Regel" in " ".join(text) and gd.vorschlaege(g) == []
    assert cli.main(["gedaechtnis", "--vergiss-regel", str(g["regeln"][0]["nr"])]) == 0 and not gd.lade()["regeln"]


def test_alte_gedaechtnisdatei_wird_gelesen(tmp_path):
    gd.pfad().parent.mkdir(parents=True, exist_ok=True)
    gd.pfad().write_text(json.dumps({"schema": "autovideomonk-gedaechtnis/1", "notizen": [], "belege": [
        {"id": "x", "quelle": "note", "tag": "2026-12-01", "kontext": REEL, "wahl": gd.STANDARD, "noten": dict.fromkeys(gd.OPTIONEN, 5.0), "gewicht": dict.fromkeys(gd.OPTIONEN, .8), "grund": ""}]}))
    g = gd.lade()
    assert g["belege"][0]["nr"] == 1 and g["regeln"] == [] and "Eintrag 1:" in gd.als_text(g)


def test_gleichzeitige_laeufe_verlieren_nichts():
    p = [subprocess.Popen([sys.executable, "-m", "monk.cli", "merke", f"Satz {i}"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for i in range(20)]
    assert [x.wait() for x in p] == [0] * 20
    assert len(gd.lade()["notizen"]) == 20


def test_doktor_nennt_schrift_und_schuetzt_einstellungen(tmp_path, monkeypatch, capsys):
    f = tmp_path / "e.env"
    f.write_text("MONK_LLM_KEY=geheim\n")
    f.chmod(0o644)
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(f))
    cli.main(["doktor"])
    t = capsys.readouterr().out
    assert f.stat().st_mode & 0o777 == 0o600 and "Schrift für Titel" in t and re.search(r"\.(otf|ttf|ttc)|Notbehelf", t) and "geheim" not in t
    monkeypatch.delenv("MONK_LLM_KEY", raising=False)


@pytest.mark.parametrize("name", ["gluehen", "lichthof", "grobkorn", "farbverlaufen", "unschaerfe", "farbsaum", "korn"])
def test_look_sieht_in_jeder_groesse_gleich_aus(tmp_path, name):
    """Vorschau, Full HD und 4K auf dieselbe Größe gebracht: Der Look darf nicht mit der Auflösung verschwinden."""
    import subprocess
    import numpy as np
    from monk import effekte as ef

    def bild(h, skala):
        roh = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:d=0.1:r=25", "-vf",
                              f"scale={h * 16 // 9 // 2 * 2}:{h},format=yuv420p" + ("," + ef.filterkette([(name, .8)], skala=skala) if skala else "") + ",scale=320:180:flags=area,format=rgb24",
                              "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(roh, np.uint8).astype(float)
    ohne = bild(1080, None)
    wirkung = {h: np.abs(bild(h, h / 1080) - ohne).mean() for h in (360, 1080, 2160)}
    assert .5 < wirkung[2160] / wirkung[1080] < 1.7 and .5 < wirkung[360] / wirkung[1080] < 2.2, wirkung


# --- C5: Wer gewinnt beim Tempo? Korrigierte Timelines vor Noten ----------------------------------------
def _hand(faktor):
    from monk import regel
    r = regel.lade()
    r["tempo"] = dict.fromkeys(r["tempo"], faktor)
    regel.speichere(r)


def _noten_fuer_schnell(ordner):
    """Noten sagen: schnell ist bewährt"""
    cli.main(["mach", str(ordner), "8 Sekunden", "--nur-plan", "--ohne-bildmodell"])
    k, g = plan_von(ordner)["erfahrung"]["kontext"], gd.lade()
    for i in range(4):
        gd.bewerte(g, f"v{i}", {"version": 1, "erfahrung": {"kontext": k, "wahl": {**gd.STANDARD, "tempo": "schnell"}}}, 5, "Tempo super")
    gd.speichere(g)


def test_timeline_schlaegt_noten_beim_tempo(ordner, capsys):
    _noten_fuer_schnell(ordner)
    bau = lambda *t: (cli.main(["mach", str(ordner), *(t or ["8 Sekunden"]), "--nur-plan", "--sicher", "--ohne-bildmodell"]), plan_von(ordner), capsys.readouterr().out)
    _, p, _ = bau()
    assert p["auftrag"]["tempo"] == gd.OPTIONEN["tempo"]["schnell"] and p["erfahrung"]["wahl"]["tempo"] == "schnell"
    _hand(1.5)
    _, p, t = bau()
    assert p["auftrag"]["tempo"] == 1.0 and "korrigierten Timelines" in t and "monk regel --vergiss" in t
    assert p["erfahrung"]["wahl"]["tempo"] is None                    # eine Note lernt daraus nichts Falsches übers Tempo
    assert "tempo" not in p["erfahrung"]["gewuenscht"]
    # was im Auftrag steht, geht trotzdem vor
    _, p, t = bau("8 Sekunden, schnelle Schnitte")
    assert p["auftrag"]["tempo"] == 1.4 and "korrigierten Timelines" not in t
    # ohne Handschrift gelten wieder die Noten
    assert cli.main(["regel", "--vergiss"]) == 0
    assert bau()[1]["auftrag"]["tempo"] == gd.OPTIONEN["tempo"]["schnell"]


def test_note_mit_handschrift_geht(ordner, capsys):
    _hand(1.5)
    assert cli.main(["mach", str(ordner), "4 Sekunden", "--vorschau", "--ohne-bildmodell"]) in (0, 3)
    assert cli.main(["bewerte", str(ordner), "2", "zu schnell, Farben toll"]) == 0
    assert cli.main(["gedaechtnis"]) == 0
    # auch nach Änderungen, mit und ohne Neubau
    for t in ("wärmer", "schneller", "hochkant"):
        assert cli.main(["aendere", str(ordner), t, "--vorschau", "--ohne-bildmodell"]) in (0, 3)
        assert plan_von(ordner)["erfahrung"]["wahl"]["tempo"] is None, t
    assert plan_von(ordner)["auftrag"]["tempo"] > 1
    b = gd.lade()["belege"]
    assert b and all(x["wahl"].get("tempo") is None for x in b if x["quelle"] == "note")


def test_wunsch_schneller_zaehlt_nicht_als_timeline(ordner):
    from monk import regel
    cli.main(["mach", str(ordner), "8 Sekunden", "--nur-plan", "--ohne-bildmodell"])
    cli.main(["aendere", str(ordner), "schneller", "--vorschau", "--ohne-bildmodell"])
    assert regel.lade()["belege"] == [] and any(b["quelle"] != "note" for b in gd.lade()["belege"])
    r = regel.lade()                                        # Belege aus älteren Versionen zählen nicht mehr mit
    for _ in range(6):
        regel.beleg(r, "tempowunsch", "laut", .6)
    assert regel.vorschlaege(r) == []


def test_unter_windows_kommt_ein_klarer_satz_statt_absturz():
    r = subprocess.run([sys.executable, "-c", "import sys; sys.platform = 'win32'; import monk.cli"], capture_output=True, text=True, cwd=Path(__file__).parents[1])
    assert r.returncode == 1 and "nur unter Linux" in r.stderr and "Traceback" not in r.stderr


def test_installieren_nur_unter_linux(tmp_path):
    (tmp_path / "uname").write_text("#!/bin/sh\necho Darwin\n")
    (tmp_path / "uname").chmod(0o755)
    r = subprocess.run(["bash", str(Path(__file__).parents[1] / "install.sh")], capture_output=True, text=True, env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}, timeout=60)
    assert r.returncode == 1 and "nur unter Linux" in r.stderr
