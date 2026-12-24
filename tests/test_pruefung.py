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
