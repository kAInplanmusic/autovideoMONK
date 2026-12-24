"""Unabhängige Prüfung: Sätze, bei denen monk "erledigt" sagte und etwas anderes tat. Geprüft wird, was wirklich im Auftrag steht."""
import datetime as dt

import pytest

from monk import auftrag as at, verstehen as vs

LIEDER = ["sommer.mp3", "winter lied.mp3"]
SA, SO = ({"art": "zeit", "wert": f"wochentag:{x}"} for x in ("samstag", "sonntag"))
S, GD = ({"art": "ort", "wert": x} for x in ("Stuttgart", "Schwäbisch Gmünd"))
FOTO = {"art": "eigenschaft", "wert": "foto"}


def anders(a, leer):
    return {k: v for k, v in a.items() if v != leer.get(k) and k not in ("klar", "rat", "fest")}


@pytest.mark.parametrize("satz,soll", [
    # Ausschluss landete als Bildsuche oder im Gegenteil
    ("bitte alles nehmen ausser die vom Samstag", {"ohne": [SA]}),
    ("alles außer Sonntag, 20 Sekunden", {"ohne": [SO], "dauer_s": 20}),
    ("alles außer dem Obst, 30 Sekunden", {"meiden": ["Obst"], "dauer_s": 30}),
    ("aus Stuttgart nichts, sonst alles", {"ohne": [S]}),
    ("schmeiß alles vom Sonntag raus", {"ohne": [SO]}),
    ("zeig das Auto nicht", {"meiden": ["Auto"]}),
    ("ich möchte nicht dass das Obst vorkommt", {"meiden": ["Obst"]}),
    ("bitte nichts Verwackeltes", {"ohne": [{"art": "eigenschaft", "wert": "wild"}]}),
    ("am Ende nicht die Flasche sondern das Auto", {"szenen": [{"wo": "ende", "suche": "Auto"}]}),
    # die zweite Hälfte ging verloren
    ("nur die Videos aus Schwäbisch Gmünd und Stuttgart", {"nur": [GD, S]}),
    ("Musik lauter und Originalton leiser", {"musik_db": 6, "originalton_db": -6, "originalton": True}),
    ("mit Originalton und leiser Musik", {"musik_db": -6, "originalton": True}),
    ("Musik bitte ganz leise, man soll die Stimmen hören", {"musik_db": -10, "originalton": True}),
    ("die Musik soll nicht so laut sein", {"musik_db": -6}),
    ("Anfank mit dem Auto, dan die Flasche", {"szenen": [{"wo": "anfang", "suche": "Auto"}, {"wo": "mitte", "suche": "Flasche"}]}),
    ("in der Reihenfolge Auto, Flasche, Obst", {"szenen": [{"wo": "anfang", "suche": "Auto"}, {"wo": "mitte", "suche": "Flasche"}, {"wo": "mitte", "suche": "Obst"}]}),
    ("nicht schwarzweiß, aber warm", {"filter": [["warm", .5]]}),
    # falscher Text im Bild
    ("mit Titel aber ohne Musik", {"ohne_musik": True, "originalton": True}),
    ("als Titel soll da stehen Werkstatt am Samstag", {"titel": "Werkstatt am Samstag"}),
    ("Titel Omas 80. Geburtstag, 20 Sekunden", {"titel": "Omas 80. Geburtstag", "dauer_s": 20}),
    ("Titel Sommer 2026. Am Ende das Auto", {"titel": "Sommer 2026", "szenen": [{"wo": "ende", "suche": "Auto"}]}),
    ("Titel I love you, 20 Sekunden", {"titel": "I love you", "dauer_s": 20}),
    ("zum Schluss Danke fürs Zuschauen einblenden", {"abspann": "Danke fürs Zuschauen"}),
    ("am Ende soll stehen Danke fürs Zuschauen", {"abspann": "Danke fürs Zuschauen"}),
    ("alles zeigen, nur das Obst nicht", {"meiden": ["Obst"]}),
    ("bis auf die Flasche alles zeigen", {"meiden": ["Flasche"]}),
    ("alles aus Italien außer Rom", {"nur": [{"art": "ort", "wert": "Italien"}], "ohne": [{"art": "ort", "wert": "Rom"}]}),
    ("nur Clips mit Auto vom Samstag", {"nur": [SA], "szenen": [{"wo": "ueberall", "suche": "Auto"}]}),
    ("nur vom Samstag und das Auto am Anfang", {"nur": [SA], "szenen": [{"wo": "anfang", "suche": "Auto"}]}),
    ("zeig alles was wir gestern gemacht haben und mach Musik drunter", {"nur": [{"art": "zeit", "wert": (dt.date.today() - dt.timedelta(1)).isoformat()}]}),
    ("die Musik soll zum Schluss lauter werden", {"unklar": ["die Musik soll zum Schluss lauter werden"]}),
    ("kannst du das nicht hochkant machen", {"format": "9:16"}),
    ("nur ein Titel, keine Musik", {"ohne_musik": True, "originalton": True}),
    ("Video soll 20 sek gehen und in hochkant sein und das Auto soll zuerst kommen", {"dauer_s": 20, "format": "9:16", "szenen": [{"wo": "anfang", "suche": "Auto"}]}),
    ("20 Sekunden, direkt mit dem Auto starten", {"dauer_s": 20, "szenen": [{"wo": "anfang", "suche": "Auto"}]}),
    ("stumm, 20 Sekunden", {"dauer_s": 20, "unklar": ["stumm"]}),
    ("Hallo monk, aus allen Clips das Beste, eine Minute", {"dauer_s": 60}),
    ("ein Reel vom Samstag, 12 Sekunden", {"format": "9:16", "nur": [SA], "dauer_s": 12}),
    # Fotos
    ("ohne die Aufnahmen vom Sonntag, dafür die Fotos mit rein", {"ohne": [SO], "fotos": True}),
    ("die Fotos sollen auch rein", {"fotos": True}),
    ("Diashow aus meinen Bildern, 20 Sekunden", {"nur": [FOTO], "fotos": True, "dauer_s": 20}),
    # Beiwerk als Bildsuche
    ("nimm nur das Material vom Samstag und mach 15 Sekunden draus", {"nur": [SA], "dauer_s": 15}),
    ("mach was Schönes draus", {}),
    ("ohne Untertitel, 20 sek", {"dauer_s": 20}),
    ("maximal 20 Sekunden", {"dauer_s": 20}),
    ("nicht länger als 20 Sekunden", {"dauer_s": 20}),
    ("schneide mir alles vom Samstag zusammen", {"nur": [SA]}),
    ("nur abends Gefilmtes", {"nur": [{"art": "tageszeit", "wert": "abends"}]}),
    ("in der richtigen Reihenfolge wie es passiert ist, 30 Sekunden", {"chronologisch": True, "dauer_s": 30}),
    ("der Reihe nach wie es gefilmt wurde", {"chronologisch": True}),
    ("Musik im Hintergrund, 20 Sekunden", {"dauer_s": 20}),
    ("ein Reel und da soll das Auto drin sein aber keine Leute", {"format": "9:16", "szenen": [{"wo": "ueberall", "suche": "Auto"}], "meiden": ["Leute"]}),
    ("20 Sekunden, und am Ende möchte ich dass man die Flasche sieht", {"dauer_s": 20, "szenen": [{"wo": "ende", "suche": "Flasche"}]}),
])
def test_auftrag_sagt_was_gemeint_war(satz, soll):
    assert anders(at.regeln(satz, LIEDER), at.LEER) == soll


@pytest.mark.parametrize("satz,soll", [
    ("bitte hochkant nur vom Samstag und zwanzig Sekunden", {"felder": {"format": "9:16", "nur": [SA]}, "laenge": ("auf", 20)}),
    ("nur Samstag und Sonntag", {"felder": {"nur": [SA, SO]}}),
    ("nur aus Stuttgart und Schwäbisch Gmünd, hochkant", {"felder": {"nur": [S, GD], "format": "9:16"}}),
    ("nur vom 19. Dezember", {"felder": {"nur": [{"art": "zeit", "wert": "tag:12-19"}]}}),
    ("nicht nur vom Samstag", {"felder": {"nur": []}}),
    ("nicht mehr nur vom Samstag", {"felder": {"nur": []}}),
    ("alles außer Samstag", {"felder": {"ohne": [SA]}}),
    ("die Aufnahmen vom Sonntag raus", {"felder": {"ohne": [SO]}}),
    ("mach das nur mit den Videos vom Samstag", {"felder": {"nur": [SA]}}),
    ("wieder alle Clips", {"felder": {"nur": [], "ohne": []}}),
    ("nur Fotos", {"felder": {"nur": [FOTO], "fotos": True}}),
    ("die Fotos wieder raus", {"felder": {"fotos": False}}),
    ("bitte die Fotos noch dazu", {"felder": {"fotos": True}}),
    ("Musik ein bisschen leiser und den Originalton lauter", {"pegel": ("musik_db", -3, "originalton_db", 6)}),
    ("Musik nicht so laut", {"pegel": ("musik_db", -6)}),
    ("kann man die Musik nicht etwas leiser machen", {"pegel": ("musik_db", -3)}),
    ("Musik leiser hochkant", {"pegel": ("musik_db", -6), "felder": {"format": "9:16"}}),
    ("hochkant Musik leiser Titel weg", {"pegel": ("musik_db", -6), "felder": {"format": "9:16"}, "titel": ""}),
    ("nur vom Samstag Titel Hallo", {"felder": {"nur": [SA]}, "titel": "Hallo"}),
    ("mach es hochkant und nimm nur die Clips aus Stuttgart", {"felder": {"nur": [S], "format": "9:16"}}),
    ("kann man das nicht hochkant machen", {"felder": {"format": "9:16"}}),
    ("kann man das nicht quer machen", {"felder": {"format": "16:9"}}),
    ("kannst du das nicht etwas schneller machen", {"tempo": 1.2}),
    ("ohne Musik und nur mit Fotos", {"felder": {"ohne_musik": True, "fotos": True, "nur": [FOTO]}}),
    ("nur die vom Samstag, nicht die Fotos", {"felder": {"nur": [SA], "fotos": False}}),
    ("jetzt noch der Titel Hallo Welt dazu", {"titel": "Hallo Welt"}),
    ("auf 12 Sekunden kürzen", {"laenge": ("auf", 12)}),
    ("mach es 5 Sekunden kürzer", {"laenge": ("um", -5)}),
    ("am Ende Danke einblenden", {"abspann": "Danke"}),
    ("Titel Omas 80. Geburtstag", {"titel": "Omas 80. Geburtstag"}),
    ("Titel Dan und Lisa", {"titel": "Dan und Lisa"}),
    ("Titel: Nur vom Samstag", {"titel": "Nur vom Samstag"}),
])
def test_aenderung_sagt_was_gemeint_war(satz, soll):
    assert anders(vs.aenderung(satz, LIEDER), vs.LEER) == soll


@pytest.mark.parametrize("satz", ["alles wieder wie am Anfang", "die Musik bitte nicht leiser", "die Musik soll am Ende leiser werden"])
def test_im_zweifel_fragen(satz):
    e = vs.aenderung(satz, LIEDER)
    assert e["offen"] and not vs.verstanden(e)


# --- Mehrere Änderungen hintereinander: Geprüft wird der Plan, gerendert wird nicht -----------------
@pytest.fixture
def reise(tmp_path, monkeypatch):
    """Zwei Clips vom Samstag, zwei vom Sonntag, ein Foto, ein kurzer und ein langer Song"""
    from PIL import Image
    from test_bibliothek import clip
    from test_monk import klick

    from monk import MonkFehler, cli
    from monk.plan import pruefe

    def fertig(p, clips, plan, vorschau, *a, **k):
        if f := pruefe(plan, clips):
            raise MonkFehler(str(f))
        p.plan_speichern(plan)
        return 0
    monkeypatch.setattr(cli, "_fertig", fertig)
    monkeypatch.setenv("MONK_EINSTELLUNGEN", str(tmp_path / "cfg" / "e.env"))
    o = tmp_path / "Reise"
    o.mkdir()
    for n, farbe, zeit in (("auto", "red", "2026-12-19T10:00:00Z"), ("flasche", "blue", "2026-12-19T12:00:00Z"), ("obst", "green", "2026-12-20T10:00:00Z"), ("hund", "yellow", "2026-12-20T12:00:00Z")):
        clip(o / f"{n}.mp4", farbe, [f"creation_time={zeit}"], s=9)
    Image.effect_noise((640, 360), 60).convert("RGB").save(o / "bild.jpg")
    klick(o / "a_kurz.wav", dauer=14)
    klick(o / "b_lang.wav", dauer=40)
    return o


def folge(o, *saetze):
    from monk import cli
    from monk.projekt import Projekt
    aus = []
    for i, s in enumerate(saetze):
        a = cli.parser().parse_args(["aendere" if i else "mach", str(o), s, "--vorschau", "--ohne-bildmodell"] + ([] if i else ["--musik", "a_kurz"]))
        assert a.f(a) == 0, s
        aus.append(Projekt(o).plan_laden())
    return aus


def quellen(plan):
    return {s["quelle"].split(".")[0] for s in plan["plaetze"]}


def test_wuensche_ueberleben_weitere_aenderungen(reise):
    p = folge(reise, "8 Sekunden, am Anfang das Auto, Titel Reise, wärmer", "hochkant", "nur vom Samstag", "Musik leiser", "12 Sekunden", "wieder quer", "wieder alles")
    assert [x["format"] for x in p] == ["16:9"] + ["9:16"] * 4 + ["16:9"] * 2
    assert all(quellen(x) <= {"auto", "flasche"} for x in p[2:6])
    for x in p:
        a = x["auftrag"]
        assert a["titel"] == "Reise" and a["filter"] == [["warm", .5]] and x["plaetze"][0]["quelle"] == "auto.mp4"
    assert p[-1]["bilder"] / p[-1]["fps"] == 12 and p[-1]["auftrag"]["musik_db"] == -6 and p[-1]["auftrag"]["nur"] == []


def test_neuer_auswahlwunsch_hebt_den_alten_gegenteiligen_auf(reise):
    p = folge(reise, "8 Sekunden, nur vom Samstag", "nur vom Sonntag", "ohne die vom Sonntag", "nur vom Sonntag", "nicht nur vom Sonntag")
    assert [quellen(x) <= {"auto", "flasche"} for x in p[:4]] == [True, False, True, False]
    assert quellen(p[3]) <= {"obst", "hund"} and p[4]["auftrag"]["nur"] == [] == p[4]["auftrag"]["ohne"]


def test_nur_fotos_und_wieder_ohne(reise):
    p = folge(reise, "8 Sekunden", "nur Fotos", "ohne Fotos")
    assert quellen(p[1]) == {"bild"} and "bild" not in quellen(p[2]) and p[2]["auftrag"]["nur"] == []


def test_laengenwunsch_bleibt_wenn_nur_der_song_zu_kurz_war(reise):
    p = folge(reise, "20 Sekunden", "hochkant", "andere Musik")
    assert [round(x["bilder"] / x["fps"]) for x in p] == [14, 14, 20]


def test_kuerzen_behaelt_nicht_nur_die_wunschbilder(reise):
    """Lang und wieder kurz: Wiederholte Wunschbilder verdrängten alles andere"""
    p = folge(reise, "10 Sekunden, am Anfang das Auto, am Ende der Hund", "alle Songs", "36 Sekunden", "10 Sekunden lang")
    assert {"flasche", "obst"} & quellen(p[-1])


# --- Gespräch, Oberfläche und KI-Server ------------------------------------------------------------
def gespraech(o):
    from monk.gespraech import Gespraech
    from monk.projekt import Projekt
    zeilen = []
    g = Gespraech(str(o), True, gefuehrt=True, aus=lambda t="": zeilen.append(t))
    g.p = Projekt(o)
    return g, zeilen


def test_leiser_vor_der_vorschau_geht_nicht_verloren(reise):
    """Bei "Passt das?" sagte monk "Jetzt richtig?", ohne sich die Lautstärke zu merken"""
    g, _ = gespraech(reise)
    assert g._andere_antwort("Musik leiser") and g.au["musik_db"] == -6
    assert g._andere_antwort("nur vom Samstag") and g._andere_antwort("ohne die vom Samstag") and (g.au["nur"], g.au["ohne"]) == ([], [SA])


def test_zusammenfassung_nennt_ton_fotos_und_untertitel(reise):
    g, _ = gespraech(reise)
    g._uebernimm("20 Sekunden, Musik leiser, mit Untertiteln, auch die Fotos")
    t = g.zusammenfassung()
    assert "Musik leiser" in t and "Untertitel" in t and "Fotos" in t


def test_sprachmodell_darf_lautstaerke_und_untertitel_nach_der_vorschau_setzen(reise, monkeypatch):
    g, _ = gespraech(reise)
    gebaut = []
    monkeypatch.setattr(g, "_aendere", lambda text, felder=None: gebaut.append(felder))
    assert g._setze_und_baue({"setze": {"musik_db": -6, "untertitel": True}}, "")
    assert gebaut[0]["musik_db"] == -6 and gebaut[0]["untertitel"] is True


def test_gespraech_in_der_oberflaeche_haengt_nicht_nach_absturz(tmp_path):
    """Stirbt der Prozess genau zwischen Frage und vorgemerkter Handlung, war das Projekt bis zum Neustart gesperrt"""
    import io

    from monk.app import Faden

    class Tot:
        stdout, stdin = io.BytesIO(b'{"typ": "frage", "phase": "verbessern", "knoepfe": [], "leer": null}\n'), io.BytesIO()

        def wait(self):
            return 1
    f = Faden("x", tmp_path, tmp_path, True)
    f.prozess = Tot()
    f.prozess.stdin.close()
    f.vorhaben = {"tu": "aendern", "text": "hochkant"}
    f._lies(f.prozess)
    assert not f.laeuft() and f.verlauf[-1][1]["typ"] == "ende"


def test_ki_server_antwortet_unsinn(monkeypatch):
    """Falsche Portnummer: Es meldet sich etwas, das kein Webserver ist"""
    import socket
    import threading

    from monk import MonkFehler, router
    s = socket.create_server(("127.0.0.1", 0))

    def antworte():
        v, _ = s.accept()
        v.recv(4096)
        v.sendall(b"SSH-2.0-OpenSSH_9.6\r\n")
        v.close()
    threading.Thread(target=antworte, daemon=True).start()
    monkeypatch.setenv("MONK_LLM_URL", f"http://127.0.0.1:{s.getsockname()[1]}/v1")
    with pytest.raises(MonkFehler):
        router.modelle()
    with pytest.raises(MonkFehler):
        router.modelle("http://local host:1/v1", "")
    s.close()


def test_beschreiben_uebersteht_unbrauchbare_antwort(reise, monkeypatch):
    from monk import MonkFehler, wissen
    from monk.projekt import Projekt
    from test_bibliothek import einlesen
    clips, p = einlesen(reise)[0], Projekt(reise)
    monkeypatch.setattr(wissen, "JE_ANFRAGE", 2)
    antworten = [ValueError("Antwort ohne JSON"), {"clips": [{"nr": 1, "beschreibung": "ein Hund"}]}]

    def frage(*a, **k):
        x = antworten.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    monkeypatch.setattr(wissen.router, "frage_json", frage)
    assert wissen.beschreibe(p, clips, lambda *a: None) == 1
    antworten[:] = [ValueError("x"), ValueError("x")]
    with pytest.raises(MonkFehler):
        wissen.beschreibe(p, clips, lambda *a: None, neu=True)


def test_zwischenclip_auf_voller_platte_meldet_sich(reise, monkeypatch):
    """Bricht FFmpeg ab, endete monk still mit Erfolg und ließ eine kaputte Datei liegen"""
    import subprocess

    from monk import MonkFehler, wissen
    from monk.projekt import Projekt
    from test_bibliothek import einlesen
    clips, echt = einlesen(reise)[0], subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda b, **k: echt(["false"], **k) if "rawvideo" in b and "-i" in b and b[b.index("-i") + 1] == "-" else echt(b, **k))
    with pytest.raises(MonkFehler):
        wissen.zwischen(Projekt(reise), (clips[0], 1), (clips[1], 1), 1, lambda *a: None)
    assert not list(reise.glob("Zwischen*"))


def test_suche_ueberall_ueberspringt_gesperrte_projekte(reise, monkeypatch, capsys):
    from monk import cli, material
    from test_bibliothek import einlesen
    einlesen(reise)

    def zu(*a, **k):
        raise PermissionError(13, "Keine Schreibrechte")
    monkeypatch.setattr(material, "einlesen", zu)
    assert cli.main(["bibliothek", "auto", "--ohne-bildmodell"]) == 0 and "Nirgends" in capsys.readouterr().out


def test_viele_clips_werden_nicht_jedes_mal_neu_vermessen(reise, monkeypatch):
    """ffprobe braucht 50 ms je Datei, bei 500 Clips sind das 25 Sekunden für jede kleine Änderung"""
    import subprocess

    from monk import ff
    from test_bibliothek import einlesen
    einlesen(reise)
    monkeypatch.setattr(ff.subprocess, "run", lambda *a, **k: pytest.fail("noch einmal gemessen"))
    a = ff.sonde(reise / "auto.mp4")
    a["dauer"] = 1
    assert ff.sonde(reise / "auto.mp4")["dauer"] > 5 and subprocess


def test_wunsch_ausserhalb_der_auswahl_wird_nachgefragt(reise):
    """"nur vom Samstag, am Ende Obst", das Obst ist aber vom Sonntag: monk meldete "Alle deine Wünsche sind drin" """
    from monk.gespraech import Sichtung
    g, _ = gespraech(reise)
    g.s = Sichtung(g.p, True)
    g.s.warte(lambda *a: None)
    assert g._im_material("Obst")
    g.au["nur"] = [SA]
    assert not g._im_material("Obst") and g._im_material("Auto")


def test_andere_wuensche_als_antwort_auf_die_bildfrage(reise):
    g, _ = gespraech(reise)
    assert g._motiv("Musik leiser und Titel weg") is None and g.au["musik_db"] == -6 and g.au["szenen"] == []


def test_wieder_wie_am_anfang_loescht_kein_bild(reise):
    g, _ = gespraech(reise)
    g._uebernimm("20 Sekunden, am Anfang das Auto")
    vorher = dict(g.au)
    assert not g._andere_antwort("alles wieder wie am Anfang") and g.au == vorher
