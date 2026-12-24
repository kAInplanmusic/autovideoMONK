"""Lernt das Gedächtnis wirklich? Geprüft mit simulierten Nutzern, deren Geschmack es nicht kennt."""
import numpy as np
import pytest
from test_monk import ff, klick, ordner, plan_von, sauber  # noqa: F401

from monk import cli, gedaechtnis as gd

REEL = {"format": "hochkant", "laenge": "kurz", "art": "reel"}
YT = {"format": "quer", "laenge": "lang", "art": "youtube"}


NENNT = {"tempo": "Tempo", "einstieg": "der Anfang", "uebergang": "Übergänge", "look": "Farben"}


def lebenslauf(geschmack, n, rng, lernt=True, rauschen=.7, k=REEL):
    g, noten = gd.lade(), []
    for i in range(n):
        wahl, _, v = gd.empfehle(g, k) if lernt else (dict(gd.STANDARD), [], None)
        echt = np.mean([geschmack[d][wahl[d]] for d in wahl])
        noten.append(echt)
        note = int(np.clip(round(echt + rng.normal(0, rauschen)), 1, 5))
        # Eine bloße Note schreibt nichts gut: der Nutzer nennt dazu, was ihm auffällt.
        gefuehl = {d: geschmack[d][wahl[d]] + rng.normal(0, rauschen) for d in wahl}
        grund = ", ".join(f"{NENNT[d]} {'super' if x >= 3.5 else 'nervt'}" for d, x in gefuehl.items() if x >= 3.5 or x <= 2.5)
        gd.bewerte(g, f"p{i}", {"version": 1, "erfahrung": {"kontext": k, "wahl": wahl, "versuch": v}}, note, grund)
        gd.gelaufen(g, v)
    return g, noten


def test_wird_mit_bewertungen_besser():
    rng, vorn, hinten, starr = np.random.default_rng(7), [], [], []
    for _ in range(40):
        geschmack = {d: dict(zip(o, rng.uniform(1, 5, len(o)))) for d, o in gd.OPTIONEN.items()}
        _, n = lebenslauf(geschmack, 60, rng)
        vorn.append(np.mean(n[:5]))
        hinten.append(np.mean(n[-15:]))
        starr.append(np.mean(lebenslauf(geschmack, 60, rng, lernt=False)[1]))
    print(f"Note erste 5: {np.mean(vorn):.2f}, letzte 15: {np.mean(hinten):.2f}, ohne Lernen: {np.mean(starr):.2f}")
    assert np.mean(hinten) > np.mean(starr) + .5
    assert np.mean([h > s - .1 for h, s in zip(hinten, starr)]) >= .9


def test_hoechstens_ein_versuch_und_keiner_ohne_erfahrung():
    g = gd.lade()
    assert gd.empfehle(g, REEL) == (gd.STANDARD, [], None)
    for i in range(6):
        wahl, _, v = gd.empfehle(g, REEL)
        ohne = gd.empfehle(g, REEL, sicher=True)[0]
        assert sum(wahl[d] != ohne[d] for d in wahl) <= 1
        gd.bewerte(g, i, {"version": 1, "erfahrung": {"kontext": REEL, "wahl": wahl, "versuch": v}}, 3)
    assert gd.empfehle(g, REEL, sicher=True)[2] is None


def test_videoarten_werden_getrennt_gelernt():
    g = gd.lade()
    for i in range(5):
        for k, tempo in ((REEL, "schnell"), (YT, "ruhig")):
            gd.bewerte(g, f"{k['art']}{i}", {"version": 1, "erfahrung": {"kontext": k, "wahl": {**gd.STANDARD, "tempo": tempo}}}, 5, "Tempo super")
    assert gd.empfehle(g, REEL, sicher=True)[0]["tempo"] == "schnell"
    assert gd.empfehle(g, YT, sicher=True)[0]["tempo"] == "ruhig"


@pytest.mark.parametrize("text,soll", [
    ("Tempo super, Übergänge nerven", dict(tempo=5, uebergang=1)),
    ("Farben toll aber zu hektisch", dict(look=5, tempo=1)),
    ("der Anfang zieht sich", dict(einstieg=1)),
    ("alles gut", {}),
])
def test_begruendung_verstehen(text, soll):
    assert gd.deute(text)[0] == soll      # nicht Genanntes bleibt unbewertet


def test_zu_schnell_fuehrt_zur_ruhigeren_stufe():
    g = gd.lade()
    for i in range(2):
        gd.bewerte(g, i, {"version": 1, "erfahrung": {"kontext": REEL, "wahl": dict(gd.STANDARD)}}, 3, "viel zu schnell geschnitten")
    assert gd.empfehle(g, REEL, sicher=True)[0]["tempo"] == "ruhig"


def test_neue_bewertung_ersetzt_die_alte():
    g, plan = gd.lade(), {"version": 1, "erfahrung": {"kontext": REEL, "wahl": dict(gd.STANDARD)}}
    gd.bewerte(g, "x", plan, 1, "zu schnell")
    gd.bewerte(g, "x", plan, 5, "Tempo super")
    assert len(g["belege"]) == 1 and g["belege"][0]["noten"] == {"tempo": 5} and g["belege"][0]["gesamt"] == 5


def test_ganzer_kreislauf(ordner, capsys):
    assert cli.main(["mach", str(ordner), "Reel, 8 Sekunden", "--vorschau"]) == 0
    e = plan_von(ordner)["erfahrung"]
    assert e["kontext"] == REEL and e["wahl"] == gd.STANDARD
    assert cli.main(["bewerte", str(ordner), "2", "Tempo zu langsam, Farben gut"]) == 0
    assert cli.main(["bewerte", str(ordner), "9"]) == 2
    assert cli.main(["merke", "Motiv in den ersten zwei Sekunden zeigen", "--art", "reel"]) == 0
    g = gd.lade()
    for i in range(3):
        gd.bewerte(g, i, {"version": 1, "erfahrung": {"kontext": REEL, "wahl": {**gd.STANDARD, "tempo": "zügig"}}}, 5, "Tempo perfekt")
    gd.speichere(g)
    capsys.readouterr()
    assert cli.main(["mach", str(ordner), "Reel, 8 Sekunden", "--vorschau", "--sicher"]) == 0
    aus = capsys.readouterr().out
    assert "bewährt" in aus and "Motiv in den ersten zwei Sekunden" in aus
    p = plan_von(ordner)
    assert p["auftrag"]["tempo"] == 1.3 and p["erfahrung"]["wahl"]["tempo"] == "zügig"
    # Ausdrücklicher Wunsch schlägt immer die Erfahrung
    assert cli.main(["mach", str(ordner), "Reel, 8 Sekunden, sehr ruhig", "--nur-plan"]) == 0
    assert plan_von(ordner)["auftrag"]["tempo"] == .65
    # Korrektur zählt mit
    n = len(gd.lade()["belege"])
    assert cli.main(["aendere", str(ordner), "--uebergang", "weich", "--vorschau"]) == 0
    assert len(gd.lade()["belege"]) == n + 2
    cli.main(["gedaechtnis"])
    t = capsys.readouterr().out
    assert "reel, hochkant, kurz" in t and "| Schnitttempo | zügig |" in t


@pytest.mark.parametrize("tempo,soll", [("0.7", ("ruhig",)), ("1.6", ("zügig", "schnell"))])
def test_vorbild_erkennt_tempo_an_bekanntem_video(tmp_path, tempo, soll):
    """Eigenes Video mit bekanntem Tempo rendern und wieder vermessen."""
    for i, f in enumerate(("0xC02020", "0x20A020", "0x2030C0", "0xC0B020", "0x20B0B0", "0xB020B0", "0xD0D0D0", "0x404040")):
        ff("-f", "lavfi", "-i", f"color={f}:s=320x180:r=25:d=20,noise=alls=12:allf=t", tmp_path / f"{i}.mp4")
    klick(tmp_path / "m.wav", 120, 40)
    assert cli.main(["mach", str(tmp_path), "30 Sekunden", "--tempo", tempo, "--vorschau"]) in (0, 3)
    p = plan_von(tmp_path)
    v = gd.vermesse(next((tmp_path / "autovideomonk" / "fertig").glob("*.mp4")))
    wechsel = sum(a["quelle"] != b["quelle"] for a, b in zip(p["plaetze"], p["plaetze"][1:]))
    assert abs(v["schnitte"] - wechsel) <= max(1, .12 * wechsel)
    assert v["wahl"]["tempo"] in soll and v["auf_dem_schlag"] > .9


def test_normaltempo_stimmt_mit_dem_schnittraster_ueberein():
    from monk.plan import raster
    n = []
    for bpm in (80, 100, 120, 140, 170):
        takte = np.arange(0, 120, 240 / bpm)
        m = dict(dauer=120.0, bpm=bpm, takt_sicher=True, schlaege=np.arange(0, 120, 60 / bpm).tolist(), phase=0,
                 takt_ab=takte.tolist(), energie=np.where(takte % 60 < 15, .1, np.where(takte % 60 < 40, .5, .9)).tolist())
        for name, tempo in gd.OPTIONEN["tempo"].items():
            rate = (len(raster(m, 0, 120, 25, tempo)) - 1) / 120
            n.append(abs(list(gd.OPTIONEN["tempo"]).index(gd.stufe("tempo", rate / gd.SCHNITTE_JE_S)) - list(gd.OPTIONEN["tempo"]).index(name)))
    assert max(n) <= 1 and np.mean([x == 0 for x in n]) >= .6, n


def test_neubau_macht_aus_nichts_einen_wunsch(ordner):
    """Nach „Querformat“ wird neu gebaut. Tempo und Übergang hat dabei niemand gewünscht, die Note darf sie nicht loben."""
    cli.main(["mach", str(ordner), "Reel, 6 Sekunden", "--vorschau", "--ohne-bildmodell"])
    cli.main(["aendere", str(ordner), "Querformat bitte", "--vorschau", "--ohne-bildmodell"])
    cli.main(["bewerte", str(ordner), "4", "weil das Tempo passt"])
    note = [b for b in gd.lade()["belege"] if b["quelle"] == "note"][-1]
    assert set(note["noten"]) == {"tempo"}, note
