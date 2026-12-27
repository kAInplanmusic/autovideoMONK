"""Sätze, wie sie am Handy diktiert werden. Die Tabellen aus der Architektur- und Design-Prüfung stehen hier vollständig."""
import pytest

from monk import auftrag, effekte as ef, verstehen as vs
from monk.bau import deute_aenderung
from monk.gespraech import Gespraech


def kern(text):
    a = auftrag.regeln(text)
    return {**{k: v for k, v in a.items() if v != auftrag.LEER[k]}, "szenen": [(s["wo"], s["suche"]) for s in a["szenen"]]}


def aend(text):
    return {k: v for k, v in deute_aenderung(text).items() if v != vs.LEER.get(k) and k not in ("klar", "rat")}


# --- H4: Aufträge ------------------------------------------------------------------
@pytest.mark.parametrize("text,soll", [
    ("Die fertige Maschine am Ende, die leere Werkstatt am Anfang", dict(szenen=[("ende", "fertige Maschine"), ("anfang", "leere Werkstatt")])),
    ("ohne Überblendungen", dict(szenen=[], fest=["uebergang"])),
    ("keine weichen Übergänge", dict(szenen=[], fest=["uebergang"])),
    ("nicht chronologisch", dict(szenen=[])),
    ("kein Reel, lieber Querformat", dict(format="16:9", szenen=[])),
    ("nicht hochkant", dict(format="16:9", szenen=[])),
    ("Jede Szene 3 Sekunden, 1 Minute lang", dict(dauer_s=60, tempo=.67, szenen=[])),
    ("1 Sekunde je Bild", dict(tempo=2.0, szenen=[])),
    ("zwischen 30 Sekunden und 1 Minute", dict(dauer_s=45, szenen=[])),
    ("Die ersten 5 Sekunden die Werkstatt, insgesamt 60 Sekunden", dict(dauer_s=60, szenen=[("anfang", "Werkstatt")], unklar=["Die ersten 5 Sekunden"])),
    ("fünfzehn Sekunden", dict(dauer_s=15, szenen=[])),
    ("zweieinhalb Minuten", dict(dauer_s=150, szenen=[])),
    ("fünfundvierzig Sekunden", dict(dauer_s=45, szenen=[])),
    ("Titel Neubau", dict(titel="Neubau", szenen=[])),
    ("Titel 'Neubau'", dict(titel="Neubau", szenen=[])),
    ("ohne Musik", dict(ohne_musik=True, originalton=True, szenen=[], fest=["musik"])),
    ("mit dem Song Hells Bells", dict(musik="Hells Bells", szenen=[], fest=["musik"])),
    ("Motorrad in den Kurven", dict(szenen=[("ueberall", "Motorrad in den Kurven")])),
    ("Rollen auf dem Fließband", dict(szenen=[("ueberall", "Rollen auf dem Fließband")])),
    ("ein dunkler Wald", dict(szenen=[("ueberall", "dunkler Wald")])),
    # Design-Prüfung: Diktat und Füllwörter
    ("ja also ich hätte gern so ein vidio für instagram, so ne halbe minute, am anfang die schrauben, dann leute wo laufen, am ende auto",
     dict(dauer_s=30, format="9:16", szenen=[("anfang", "schrauben"), ("mitte", "leute wo laufen"), ("ende", "auto")])),
    ("brauch was", dict(szenen=[])),
    ("dreisig sekunden", dict(dauer_s=30, szenen=[])),
    ("also pass", dict(szenen=[])),
    ("weiß nicht mach du mal", dict(szenen=[])),
    ("1 min 30", dict(dauer_s=90, szenen=[])),
    # Etappe 2: Felder für Auflösung und Musik
    ("in 4K", dict(aufloesung=2160, szenen=[])),
    ("Full HD reicht", dict(aufloesung=1080, szenen=[])),
    ("nicht in 4k", dict(aufloesung=1080, szenen=[])),
    ("alle Songs", dict(musik="alle", szenen=[], fest=["musik"])),
    ("erst Song A, dann Song B", dict(musik="Song A + Song B", szenen=[], fest=["musik"])),
    ("erst das Lied Thunderstruck, dann das Lied Hells Bells, 3 Minuten", dict(musik="Thunderstruck + Hells Bells", dauer_s=180, szenen=[], fest=["musik"])),
])
def test_fehlertabelle_auftrag(text, soll):
    assert kern(text) == soll


# --- H3 und Design-Prüfung G8 bis G10: Änderungen ------------------------------------------
@pytest.mark.parametrize("text,soll", [
    ("Szene 3 soll weg", dict(raus=[3])),
    ("Szene 3 soll raus", dict(raus=[3])),
    ("Szene 3 soll länger sein", dict(laengen=[(3, "mal", 1.5)])),
    ("Szene 4 soll in Zeitlupe laufen", dict(effekt=[(4, "zeitlupe")])),
    ("Szenen 3 bis 5 raus", dict(raus=[3, 4, 5])),
    ("3-6 raus", dict(raus=[3, 4, 5, 6])),
    ("Szene 3 bitte nicht raus nehmen", dict(behalten=[3])),
    ("Szene 2 schneller", "offen"),
    ("Szene 4 ist zu schnell", "offen"),
    ("Szene 5 langsamer", "offen"),
    ("nicht schneller", "offen"),
    ("das Schwarzweiß wieder weg", dict(filter_weg=[(None, "schwarzweiss")])),
    ("weniger Korn", dict(filter_weg=[(None, "-korn")])),
    ("Tausch Szene 3 und 4", dict(platz=[(3, 4)])),
    ("die szene vier kann raus", dict(raus=[4])),
    ("titel weg", dict(titel="")),
    ("Titel Neubau", dict(titel="Neubau")),
    ("die schrift ist zu klein", {"schild": {"mal": 1.3}}),
    ("musik leiser", {"pegel": ("musik_db", -6)}),
    ("andere Musik", dict(felder={"musik": "?andere", "ohne_musik": False})),
    ("mach es kürzer", dict(laenge=("mal", .75))),
    ("mach es 45 Sekunden lang", dict(laenge=("auf", 45))),
    ("hochkant", dict(felder={"format": "9:16"})),
    ("nicht so dunkel", dict(filter=[(None, "belichtung", .4)])),
    ("Abspann Danke fürs Zuschauen", dict(abspann="Danke fürs Zuschauen")),
    ("mach des ende bisl ruhiger", dict(ende_tempo=.8)),
])
def test_fehlertabelle_aenderung(text, soll):
    e = aend(text)
    assert list(e) == ["offen"] if soll == "offen" else e == soll


# --- Eigene Alltagssätze ---------------------------------------------------------------------
@pytest.mark.parametrize("text,soll", [
    ("am anfang die schrauben dann leute wo laufen am ende das auto so ne halbe minute", dict(dauer_s=30, szenen=[("anfang", "schrauben"), ("mitte", "leute wo laufen"), ("ende", "auto")])),
    ("Werkstatt am Anfang und Maschine am Ende", dict(szenen=[("anfang", "Werkstatt"), ("ende", "Maschine")])),
    ("am Anfang die Werkstatt und die Maschine am Ende", dict(szenen=[("anfang", "Werkstatt"), ("ende", "Maschine")])),
    ("Fang an mit der Werkstatt, dann die Hände, 10 Sekunden", dict(dauer_s=10, szenen=[("anfang", "Werkstatt"), ("mitte", "Hände")])),
    ("erst die Hände, dann das Werkzeug, dann Funken, am Ende die Maschine", dict(szenen=[("anfang", "Hände"), ("mitte", "Werkzeug"), ("mitte", "Funken"), ("ende", "Maschine")])),
    ("15min doku über den Bau der Tattoomaschine in 4K", dict(dauer_s=900, aufloesung=2160, szenen=[("ueberall", "Bau der Tattoomaschine")])),
    ("eine Minute dreißig, quer, ruhig, am Anfang der Eingang", dict(dauer_s=90, format="16:9", tempo=.65, szenen=[("anfang", "Eingang")])),
    ("fünf und vierzig sekunden", dict(dauer_s=45, szenen=[])),
    ("bitte so 'ne Minute, Hauptsache Funken", dict(dauer_s=60, szenen=[("ueberall", "Funken")])),
    ("60 Sekunden, nein lieber 45 Sekunden", dict(dauer_s=45, szenen=[])),
    ("30 oder 60 Sekunden", dict(szenen=[], unklar=["30 oder 60 Sekunden"])),
    ("20 sek tiktok von der drehbank bissle flotter", dict(dauer_s=20, format="9:16", tempo=1.4, szenen=[("ueberall", "drehbank")])),
    ("die Hände dürfen nicht fehlen", dict(szenen=[("ueberall", "Hände")])),
    ("bitte nicht vergessen: die Funken", dict(szenen=[("ueberall", "Funken")])),
    ("Gesichter sollen nicht zu sehen sein", dict(meiden=["Gesichter"], szenen=[])),
    ("keine Gesichter und keine Autos", dict(meiden=["Gesichter", "Autos"], szenen=[])),
    ("ich will kein vhs aber warme farben", dict(filter=[["warm", .5]], szenen=[])),
    ("wie im Kino, 20 sek", dict(dauer_s=20, **{k: v for k, v in kern("im Kino-Look").items()})),
    ("Titel Neubau am Anfang die Werkstatt", dict(titel="Neubau", szenen=[("anfang", "Werkstatt")])),
    ("der Titel soll Sommer 2026 heißen, 20 Sekunden", dict(titel="Sommer 2026", dauer_s=20, szenen=[])),
    ("keine Musik, nur o-ton, 1 minute", dict(dauer_s=60, ohne_musik=True, originalton=True, szenen=[], fest=["musik", "originalton"])),
    ("aus 4K Material ein Reel", dict(format="9:16", szenen=[])),
    ("Reel in HDR", dict(format="9:16", szenen=[], unklar=["HDR"])),
])
def test_alltag_auftrag(text, soll):
    assert kern(text) == soll


@pytest.mark.parametrize("text", [
    "Kinder spielen im Garten", "ruhiges Wasser und Berge", "schnelles Auto auf der Autobahn", "Metall glüht im Feuer", "Glühen vom Metall", "Korn auf dem Feld", "Kontrast zwischen alter und neuer Maschine",
    "Motorrad fährt rückwärts aus der Garage", "drei Hunde und zwei Katzen", "Musikprobe im Keller", "Text auf dem Schild lesen", "Titelgewinn der Mannschaft", "Fernseher in der Ecke", "Musiker spielt Gitarre",
    "Schwelle und Kanten am Haus", "Anhang vom Traktor", "Sekundenzeiger der Uhr", "Weichen im Gleis", "Blitz und Donner", "Zoom auf die Nadel", "Reise nach Rom", "Vintage Motorrad", "heller Raum mit Fenstern",
    "Hochzeit am Strand", "blaue Farbe tropft", "quadratische Platte aus Stahl", "eingefrorener See im Winter", "Quelle im Wald", "Umtausch an der Kasse", "Kittel an der Wand",
])
def test_normale_saetze_bleiben_bildwuensche(text):
    """Kein Wort davon darf einen Filter, ein Format, eine Länge oder sonst etwas einschalten."""
    assert kern(text) == {"szenen": [("ueberall", text)]}


@pytest.mark.parametrize("text,soll", [
    ("super, aber Szene 2 raus", dict(raus=[2])),
    ("ok aber hochkant", dict(felder={"format": "9:16"})),
    ("alles super nur szene 4 raus", dict(raus=[4])),
    ("Szene 2, 3 und 5 raus", dict(raus=[2, 3, 5])),
    ("die vierte Szene raus", dict(raus=[4])),
    ("letztes bild austauschen", dict(weg=[-1])),
    ("die letzten zwei Szenen austauschen", dict(weg=[-2, -1])),
    ("Szene zwei und vier weg", dict(raus=[2, 4])),
    ("mach 3 raus", dict(raus=[3])),
    ("szene 3 und titel weg", dict(weg=[3], titel="")),
    ("statt Szene 3 die Drehbank und die Hände", dict(tausche=[(3, "Drehbank und die Hände")])),
    ("Szene 3 raus und dafür die Drehbank", dict(tausche=[(3, "Drehbank")])),
    ("Szene 3 durch die Drehbank ersetzen", dict(tausche=[(3, "Drehbank")])),
    ("bei szene 3 lieber die hände", dict(tausche=[(3, "hände")])),
    ("statt Szene 3 was anderes", dict(weg=[3])),
    ("Szene 3 gefällt mir net", dict(weg=[3])),
    ("Szene 3 gefällt mir", dict(behalten=[3])),
    ("schneller aber szene 3 behalten", dict(tempo=1.4, behalten=[3])),
    ("Szene 2 raus und alles ruhiger", dict(raus=[2], tempo=.65)),
    ("am Ende lieber die Flaschen", dict(szene_wo=[("ende", "Flaschen")])),
    ("10 Sekunden kürzer", dict(laenge=("um", -10))),
    ("kann man das 15 sekunden machen", dict(laenge=("auf", 15))),
    ("doppelt so lang", dict(laenge=("mal", 2.0))),
    ("quadratisch und 30 sekunden", dict(laenge=("auf", 30), felder={"format": "1:1"})),
    ("mach das ganze in 4k und hochkant", dict(felder={"format": "9:16", "aufloesung": 2160})),
    ("die Musik weg und Originalton rein", dict(felder={"ohne_musik": True, "originalton": True})),
    ("nimm das lied Thunder", dict(felder={"musik": "Thunder", "ohne_musik": False})),
    ("Titel \"Neu, besser\"", dict(titel="Neu, besser")),
    ("brauch keinen titel", dict(titel="")),
    ("Szene 2 ohne Zeitlupe", dict(effekt=[(2, None)])),
    ("Szene 3 bis 5 schwarzweiß", dict(filter=[(n, "schwarzweiss", .5) for n in (3, 4, 5)])),
    ("zwischen Szene 3 und 4 ein Reißschwenk", dict(uebergang=(4, "reissschwenk"))),
    ("vertausch die erste und die letzte szene", dict(platz=[(1, -1)])),
    ("Anfang ruhiger und Ende schneller", dict(anfang_tempo=.65, ende_tempo=1.4)),
    ("ohne filter", dict(filter_weg=[(None, "alle")])),
    ("alles nochmal neu", dict(neu=True)),
    # ohne Satzzeichen diktiert
    ("szene 2 raus szene 5 in zeitlupe", dict(raus=[2], effekt=[(5, "zeitlupe")])),
    ("titel weg szene 2 raus", dict(raus=[2], titel="")),
    ("szene 2 raus hochkant", dict(raus=[2], felder={"format": "9:16"})),
    ("szene 4 raus dafür die drehbank", dict(tausche=[(4, "drehbank")])),
    ("stadt szene 3 die hände", dict(tausche=[(3, "hände")])),
    ("zeig am anfang die hände statt der flaschen", dict(szene_wo=[("anfang", "hände")])),
    ("am ende soll danke stehen", dict(abspann="danke")),
    ("am ende soll die maschine stehen", dict(szene_wo=[("ende", "maschine stehen")])),
])
def test_alltag_aenderung(text, soll):
    assert aend(text) == soll


@pytest.mark.parametrize("text", ["ist das hochkant?", "warum ist szene 3 so dunkel?", "ab Szene 5 alles raus", "anfang kürzer", "45", "mehr Zeit", "viel lauter bitte", "die Übergänge nerven", "Titel gelb", "Szene 3 im VHS-Look",
                                  "alles in Zeitlupe", "im Stil von Kubrick", "in HDR", "mach es knuspriger", "irgendwie anders halt", "das ist zu leise", "Szene drei",
                                  "die autos sollen länger zu sehen sein", "die autos sollen schneller fahren", "szene 5 kommt zu früh", "der titel soll nicht neubau heißen", "weniger gelbe autos"])
def test_unklares_wird_nachgefragt_mit_zwei_brauchbaren_vorschlaegen(text):
    e = deute_aenderung(text)
    assert len(e["offen"]) == 1 and not vs.verstanden(e)
    _, a, b = e["rat"][e["offen"][0]]
    assert a != b
    for x in (a, b):
        assert x in ("eine Szene austauschen", "ein anderer Titel") or vs.verstanden(deute_aenderung(x)) and not deute_aenderung(x)["offen"], x


# --- Antworten -----------------------------------------------------------------------------------
@pytest.mark.parametrize("text,klasse", [
    ("joa", "ja"), ("jawohl", "ja"), ("jau", "ja"), ("na klar", "ja"), ("machen wir", "ja"), ("mhm", "ja"), ("joa passt so danke", "ja"), ("basst scho", "ja"),
    ("nee danke", "nein"), ("brauch ich nicht", "nein"), ("brauch i net", "nein"), ("nix", "nein"), ("noi", "nein"),
    ("ist mir egal", "egal"), ("mach du", "egal"), ("such du aus", "egal"), ("irgendwas", "egal"), ("weiss net", "egal"), ("weiß net mach du mal", "egal"),
    ("geh zurück", "zurück"), ("zurück bitte", "zurück"), ("hilf mir", "hilfe"), ("los geht's", "los"), ("mach einfach", "los"), ("passt so", "fertig"), ("in voller Größe bitte", "fertig"),
])
def test_ganze_antworten(text, klasse):
    assert vs.ist(text, klasse)


@pytest.mark.parametrize("text", ["super, aber Szene 2 raus", "ok aber hochkant", "mach am Ende lieber grün", "gut, nur ohne Originalton", "ja aber kürzer", "Fang an mit der Werkstatt, dann die Hände, 10 Sekunden", "nicht schneller",
                                  "noch nicht fertig", "passt nicht", "Nicht ohne meine Maschine", "No Limits", "Super 8 Look", "ne halbe Minute", "los geht's mit der Werkstatt", ""])
def test_halbe_zustimmung_ist_keine(text):
    assert not any(vs.ist(text, k) for k in vs.SATZ)


@pytest.mark.parametrize("text,rest", [("super, aber Szene 2 raus", "Szene 2 raus"), ("ok aber hochkant", "hochkant"), ("ja kürzer", "kürzer"), ("gut, nur ohne Originalton", "ohne Originalton"), ("Super 8 Look", "Super 8 Look"),
                                       ("mach am Ende lieber grün", "mach am Ende lieber grün"), ("nicht schneller", "nicht schneller"), ("ne halbe Minute", "ne halbe Minute")])
def test_einleitung_wird_vom_wunsch_getrennt(text, rest):
    assert vs.einleitung(text)[1] == rest


MENUE = ["Ruhig und edel", "Kraftvoll und schnell", "Wie im Kino", "Warm und persönlich", "Rau wie eine alte Kassette"]


@pytest.mark.parametrize("text,nr", [("eins", 1), ("die erste", 1), ("nummer 1", 1), ("1 bitte", 1), ("ruhig", 1), ("zwei", 2), ("2.", 2), ("ich nehm die zwei", 2), ("das dritte", 3), ("kino", 3), ("die letzte", 5), ("kasette", 5)])
def test_auswahl_versteht_worte(text, nr):
    assert vs.wahl(text, MENUE) == (MENUE[nr - 1], None)


def test_auswahl_raet_nicht():
    assert vs.wahl("7", MENUE) == (None, 7) and vs.wahl("0", MENUE) == (None, 0)
    for t in ("nicht so schnell", "und", "wie", "etwas ganz anderes"):
        assert vs.wahl(t, MENUE) == (None, None)
    assert vs.wahl("Raum", ["leerer Raum"], teilwort=False) == (None, None)
    assert vs.mehrere("1 und 3", MENUE) == [MENUE[0], MENUE[2]] and vs.mehrere("Hände und Füße", MENUE) is None


def test_zahlwoerter_bis_99():
    einer = ["", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun"]
    for i, z in enumerate(["zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"], 2):
        for k, e in enumerate(einer):
            wort = f"{e}und{z}" if e else z
            assert vs.zahl(wort) == 10 * i + k and vs.dauer(f"{wort} Sekunden").wert == 10 * i + k
            assert vs.ordnungszahl(wort + "ste") == 10 * i + k
    assert [vs.zahl(w) for w in "zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn".split()] == list(range(10, 20))
    assert [vs.zahl(w) for w in ("dreisig", "fünfzen", "zwo", "anderthalb", "fuenfzehn", "hundertzwanzig")] == [30, 15, 2, 1.5, 15, 120]
    assert [vs.zahl(w) for w in ("Maschine", "Drehbank", "Achtung", "eineinander", "Vieh")] == [None] * 5


@pytest.mark.parametrize("text,soll", [("eine Minute", (60, False)), ("45", (45, False)), ("so zwanzig", (20, False)), ("2", (2, True)), ("keine Ahnung was du meinst", (None, False)), ("anderthalb Minuten", (90, False))])
def test_laengenantwort(text, soll):
    assert vs.laenge_aus_antwort(text) == soll


@pytest.mark.parametrize("text,soll", [("4, Tempo super", (4, "Tempo super")), ("ne vier, war gut", (4, "war gut")), ("Note 2 weil zu hektisch", (2, "weil zu hektisch")), ("5/5", (5, "")), ("Szene 3 ist gut geworden", None), ("3 Szenen waren blöd", None), ("7", None)])
def test_note_nur_wenn_sie_gemeint_ist(text, soll):
    assert vs.note(text) == (soll or (None, text))


def test_glaetten_laesst_echte_woerter_in_ruhe():
    for w in ("Musiker", "Titelbild", "Schwelle", "Anhang", "Quelle", "Mittel", "Hochland", "Minutenzeiger", "Sekundär", "Abspannseil", "Ende des Weges", "Schelle", "Zehn", "Szenerie"):
        assert vs.glatt(w) == w
    assert vs.glatt("mach des vidio hochkannt bissle schneler") == "mach das video hochkant bisschen schneller"


def test_songnamen_aus_dem_ordner_werden_erkannt():
    da = ["01 Hells Bells.mp3", "Thunder.ogg", "lied.wav"]
    assert auftrag.regeln("ein Reel mit dem Song hells bells, viele Funken", ["Hells Bells.mp3", "Thunder.ogg"])["musik"] == "Hells Bells.mp3"
    assert vs.lied("hells bells", da) == [da[0]] and vs.lied("lied", da) == [da[2]] and vs.lied("Mix Vol.2", ["Mix Vol.1.mp3", "Mix Vol.2.mp3"]) == ["Mix Vol.2.mp3"]
    assert auftrag.regeln("Thunder über dem Feld", da)["musik"] is None


def test_alle_filterwoerter_gehen_mit_zusatz():
    for tab in (ef.FILTER, ef.UEBERGANG):
        for k, v in tab.items():
            for w in v[0]:
                zusatz = "Filter" if tab is ef.FILTER else "Übergang"
                assert k in ef.im_text(tab, f"mit {zusatz} {w}")[0], w


def test_zurueck_nimmt_den_standard_wieder_auf():
    """M7: 'ohne Originalton' und 'keine Überblendungen' müssen auch etwas zurücksetzen können."""
    g = Gespraech.__new__(Gespraech)
    g.au, g.wunsch, g.art, g._lieder, g.sage = auftrag.regeln("mit Originalton und weichen Übergängen, Titel Test"), [], None, lambda: [], lambda *a: None
    assert g.au["originalton"] and g.au["uebergang"] == "weich" and g.au["titel"] == "Test"
    g._uebernimm("ohne Originalton, keine Überblendungen, ohne Titel")
    assert not g.au["originalton"] and g.au["uebergang"] == "schnitt" and g.au["titel"] is None
    g.au["stil"] = "vhs"
    g._setze({"stil": None, "tempo": 1, "uebergang": "schnitt"})
    assert g.au["stil"] is None and g.au["tempo"] == 1


@pytest.mark.parametrize("satz,ziel", [
    ("60 Sekunden, beste Qualität", "standard"), ("in höchster Qualität bitte", "standard"), ("Qualität ist mir wichtig", "standard"), ("Dateigröße ist egal", "standard"),
    ("kleine Datei", "klein"), ("Reel zum Verschicken", "klein"), ("fürs WhatsApp", "klein"), ("für WhatsApp", "klein"), ("die Datei soll kleiner sein", "klein"),
    ("ausgewogen", "ausgewogen"), ("muss schnell gehen", "schnell"), ("schnell fertig", "schnell"),
    ("schnelle Schnitte", None), ("kleine Schrauben am Anfang", None), ("eine kleine Werkstatt", None), ("schneller", None), ("nicht zu schnell", None)])
def test_was_beim_rechnen_zaehlt(satz, ziel):
    a = auftrag.regeln(satz)
    assert a["ausgabe"] == ziel
    if ziel:
        assert not a["szenen"] and a["tempo"] == 1, a


def test_titel_darf_raus_und_weg_enthalten():
    for t in ("Alles raus", "Weg damit", "Nicht ohne uns"):
        assert vs.aenderung(f"Titel „{t}“")["titel"] == t
    assert vs.aenderung("Titel „Neubau“ raus")["titel"] == "" and vs.aenderung("Titel weg")["titel"] == ""
