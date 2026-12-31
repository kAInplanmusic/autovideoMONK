"""Änderungswünsche verstehen, Teilsatz für Teilsatz. Jede Regel ist eine kleine Funktion mit einem Beispiel.

Die Regeln werden von oben nach unten gefragt, die Reihenfolge ist also wichtig: Genaues steht vor Allgemeinem. Eine Regel liefert
None (geht mich nichts an), True (verstanden, steht in x.e), False (kann niemand sicher verstehen) oder (Grund, Vorschlag A, Vorschlag B).
Welche Regel gegriffen hat, zeigt MONK_DEBUG=1.
"""
import copy
import os
import re
import sys
from functools import cached_property

from . import auftrag, bibliothek as bib, effekte as ef, formate, kamera
from .verstehen import (LEER, NEUTRAL, NR, SCHRIFT_FEST, _ANDERS, _ANF, _AUF, _BLENDET, _END, _HOCH, _LOBWORT, _NEBENBEI, _RAUS, _RUNTER, _UNNOETIG, _WEG, _auch,
                        _aus_dem_bild, _fremd, _gegenteil, _jede_text, _motiv, _nummern, _szenenlaenge, _tempo, dauer, lesbar, logo, musik, nenne,
                        ordnungspunkte, pegel, schild, schlussblende, schriftwunsch, untertitel)

REGELN = []


_PENETRANT = (r"\b(?:zu\s+(?:sehr\s+)?)?(?:penetrant\w*|aufdringlich\w*|dominant\w*|nervig\w*|nervt|schrill\w*|scharf|schneidend\w*|harsch\w*|zu\s+(?:hart|präsent|hell|stark)"
              r"|im\s+vordergrund|in\s+den\s+hintergrund|zurückhaltender|dezenter)")
_SANFTER = r"\b(?:sanfter|weicher|wärmer|angenehmer|softer|weniger\s+(?:hart|scharf|schrill|präsent))\b"
_MUS = r"(?:hintergrund)?musik"
_MEHR_MUSIK = (rf"^\W*(?:bitte\s+|noch\s+|ich\s+(?:will|möchte|brauche?)\s+)*mehr\s+(?:von\s+(?:der|dem)\s+)?(?:{_MUS}|song|lied)(?:\s+(?:hören|bitte|rein|drin|einbinden|einbauen))*\W*$"
               rf"|\b{_MUS}\s+(?:(?:bitte|noch|soll\w*|muss|darf|kann|könnte|viel|etwas|deutlich)\s+)*(?:mehr\s+(?:einbinden|einbauen|einsetzen|nutzen|hören|raum|platz|gewicht|in\s+den\s+vordergrund)"
               rf"|(?:eine\s+)?(?:größere|wichtigere)\s+rolle|präsenter|dominanter|stärker\s+(?:einbinden|einbauen|einsetzen|hören)|mehr\s+zur\s+geltung)"
               rf"|\b(?:hör\w*|höre)\s+(?:\w+\s+)?(?:die\s+)?{_MUS}\s+(?:(?:ist|viel)\s+)?(?:zu\s+wenig|kaum|fast\s+nicht|nicht\s+genug)|\b{_MUS}\s+(?:hört|geht)\s+(?:\w+\s+)?(?:kaum|unter)")


def regel(f=None, nur=None):
    """nur="szene": der Teilsatz nennt eine Szenennummer, nur="video": er nennt keine"""
    if f is None:
        return lambda g: regel(g, nur)
    REGELN.append((f, nur))
    return f


class Satz:
    """Ein Teilsatz und was mehrere Regeln über ihn wissen wollen"""

    def __init__(self, s, e, lieder):
        self.s, self.e, self.lieder, self.k = s, e, lieder, s.lower().strip()
        self.frei = re.sub(rf"(?:\b(?:bei|in|für|an|von)\s+(?:der\s+)?)?{NR}", " ", s, flags=re.I)         # ohne die Szenennummern
        self.nrs = [] if re.search(r"\bjede[nrsm]?\s+szene\s+\d+\s*(?:s|sek\w*|min\w*)\b", self.k) else _nummern(s)         # "jede Szene 3 Sekunden"

    @cached_property
    def nein_szene(self):
        return re.search(r"\b(?:nicht|kein\w*|nie|ohne)\b", self.k)

    @cached_property
    def nein_video(self):
        return re.search(r"\b(?:nicht|kein\w*|ohne|weniger)\b|\bwieder\s+(?:weg|raus|normal)|\b(?:weg|raus)\b", self.k)

    @cached_property
    def ort(self):
        return re.search(r"\b(ab|bis|nach|vor|zwischen|von)\s+szene", self.k)

    @cached_property
    def stelle(self):
        """1 für den Anfang, -1 für das Ende, sonst None"""
        return 1 if re.search(_ANF, self.k) else -1 if re.search(_END, self.k) else None

    @property
    def wo(self):
        return {1: "anfang_tempo", -1: "ende_tempo", None: "tempo"}[self.stelle]


def verstehe(s, e, lieder):
    """Trägt Verstandenes in e ein und liefert True, sonst False oder (Grund, A, B)."""
    x = Satz(s, e, lieder)
    for f, nur in REGELN:
        if nur and (nur == "szene") != bool(x.nrs):
            continue
        r = f(x)
        if r is not None:
            if os.environ.get("MONK_DEBUG"):
                print(f"[{f.__name__}] {s!r} -> {r}", file=sys.stderr)
            return r
    return False


@regel
def im_zweifel_fragen(x):
    """„blur the face in scene 3“, „die letzten 3 Sekunden weg“, „move it to the end“: ähnelt einem bekannten Wunsch, meint aber etwas anderes"""
    s = re.sub(auftrag.WOERTLICH, " ", x.s)
    if re.search(r"^\W*(?:please\s+|bitte\s+)?(?:blur|crop|zoom|flip|mute|rotate|mirror|pixelate|censor)\b", s, re.I) and x.nrs:
        return "So einzeln kann ich das an einer Szene nicht.", f"{nenne(x.nrs)} austauschen", f"{nenne(x.nrs)} raus"
    if not x.nrs and re.search(r"\b(?:ersten?|letzten?|first|last)\s+(?:\d+|paar|zwei|drei|vier|fünf|zehn|few)\s+sek\w*|\bsek\w*\s+(?:off|from)\b", s, re.I):
        return "Ich schneide nur ganze Szenen weg.", "Szene 1 raus", "die letzte Szene raus"
    wovon = r"(?:titel|title|text|schrift|musik|music|ton|sound)"
    if re.search(rf"\b{wovon}\b[^,;]*\bszene\b|\bszene\b[^,;]*\b{wovon}\b", s, re.I) and re.search(r"\bzu\s+\w+|\btoo\s+\w+|\banderes\b|\belse\b", s, re.I):
        return False
    if re.search(r"\b(?:don't|isn't|aren't|wasn't|doesn't|won't|can't)\b|\bist nicht zu \w+", s, re.I) and not re.search(r"\btitel\b", s, re.I):
        return False
    es = r"(?:it|that|this|them|those|that one|this one|it in half|earlier|later|sooner|beat earlier)"
    if re.search(rf"^\W*(?:(?:keine|mehr|more|weniger|move|put|swap|drop|replace|change)\s+)?{es}\b(?:\s+(?:mehr|am Ende|am Anfang|earlier))*\W*$", s, re.I) or re.search(r"\bmove it\b", s, re.I):
        return "Welche Szene ist gemeint?", "Szene 3 ans Ende", "Szene 3 raus"


@regel
def alles_ausser(x):
    """„alles außer Szene 3 schwarzweiß“ gilt sonst ausgerechnet für Szene 3. „... raus“ löst aenderung() auf."""
    if x.nrs and re.search(r"\b(?:außer|ausser|bis auf|ausgenommen|except)\s+(?:in\s+|bei\s+)?(?:der\s+)?szene\b", x.k) and not re.search(r"\bjede[nrsm]?\s+szene\b", x.k):
        return "Etwas für alle Szenen außer einer kann ich nur weglassen oder austauschen.", f"alles außer {nenne(x.nrs)} raus", "für alle Szenen"


@regel
def ist_eine_frage(x):
    """'Warum ist das so lang?' ist kein Änderungswunsch"""
    k = x.k
    if re.match(r"(?:warum|wieso|weshalb|wie (?:lang|viele?|hoch)|ist (?:das|es|der|die)|hat (?:das|es)|sind)\b", k):
        return False


@regel
def schrift_und_ausblenden(x):
    """Aussehen der Schrift, Ausblenden am Ende"""
    s, k, frei, nrs, e = x.s, x.k, x.frei, x.nrs, x.e
    if not nrs and schriftwunsch(s) and (w := schild(s)):
        e["schild"] = w
        return True
    if r := schriftwunsch(frei if nrs else s) or (schlussblende(s) if not nrs or nrs == [-1] and re.search(_BLENDET, k) else None):
        if isinstance(r, tuple):
            return r
        e["schon"].append(r)
        return True


@regel
def beruhigen_und_entrauschen(x):
    """'Szene 3 beruhigen', 'Wackler raus', 'Ton entrauschen'"""
    s, k, e, lieder = x.s, x.k, x.e, x.lieder
    if re.search(r"\b(?:schnitt\w*|tempo|musik)\b", k) and not re.search(r"wackel|wackl|stabilisier", k):
        return None
    if x.nrs:
        ohne = re.sub(r"^\W*(?:die|der|den|bei|in|ist|bitte)?\W*|\s+", " ", x.frei.lower()).strip(" .,!")
        an, rest = auftrag.ruhe_und_ton("stabil", ohne)
        if an is None and re.fullmatch(r"(?:ist |noch |etwas |bitte |viel |so |zu |sehr )*(?:wackelt|wackelig|ruhiger machen)(?: (?:zu )?(?:sehr|stark|viel|noch|etwas|so))*", ohne):
            an, rest = True, ""
        if an is None or re.search(r"\w{3,}", re.sub(rf"\b(?:{_NEBENBEI}|bild|ist|das|noch)\b", " ", rest, flags=re.I)):
            return None
        e["stabil"] += [(n, an) for n in x.nrs]
        return True
    if re.fullmatch(r"\W*(?:bitte\s+)?(?:(?:das|ohne|kein|weniger)\s+)?rauschen(?:\s+(?:bitte\s+)?(?:weg|raus|mindern|reduzieren))?\W*", k):
        return "Rauschen gibt es im Ton und im Bild.", "Ton entrauschen", "Bild entrauschen"
    if re.search(r"\b(?:stimmen?|sprache)\s+(?:bitte\s+)?(?:etwas\s+|viel\s+)?(?:klarer|deutlicher|verständlicher)\b", k):
        e["felder"].update(stimme_klar=True, originalton=True)
        return True
    if not x.nrs and re.search(r"\b(?:stimmen?|sprecher\w*|sprache|voice)\b", k) and (w := re.search(_PENETRANT + "|" + _SANFTER, k)) and not re.search(r"\bnicht\s+(?!(?:ganz\s+)?so\b)", k):
        e["felder"].update(stimme_sanft=True)
        db = pegel(s)[0]
        e["pegel"] = db or (("originalton_db", -4) if re.search(_PENETRANT, w[0]) else None)
        return True
    for feld in ("stabil", "ton_rein"):
        an, rest = auftrag.ruhe_und_ton(feld, s)
        if an is not None:
            e["felder"].update({feld: an} | ({"originalton": True} if an and feld == "ton_rein" else {}))
            return _auch(re.sub(r"^[\W]+|\W+$", "", rest), e, lieder) if re.search(r"\w", rest) else True


@regel(nur="video")
def ausgabe(x):
    """Qualität und Dateigröße"""
    s, e = x.s, x.e
    if (g := auftrag.ausgabe(s)[0]):
        e["felder"]["ausgabe"] = g
        return True


@regel(nur="video")
def zwei_formate(x):
    """'hochkant und quadratisch'"""
    s = x.s
    if (z := auftrag.zwei_formate(s)):
        return "Ein Video hat immer nur ein Format. Das andere geht danach als eigene Fassung.", *(f"Format {f}" for f in z[1][:2])


@regel
def seitenverhaeltnis_und_bildrate(x):
    """Vor der Länge, damit "30 Sekunden in 4:5" beides ändert"""
    s, nrs, e, lieder = x.s, x.nrs, x.e, x.lieder
    r = formate.bildrate(s)
    v = formate.verhaeltnis(r.rest)
    if nrs and (v.fmt or r.fps) and not re.search(r"[^\W\d_]{4,}", re.sub(NR, "", v.rest, flags=re.I)):
        return "Format und Bildrate gelten immer fürs ganze Video.", f"Format {v.fmt}" if v.fmt else f"mit {r.fps} fps", f"{nrs[0]} austauschen"
    if not nrs and not re.fullmatch(r"\W*(?:titel|abspann)\W*", v.rest, re.I):
        if v.fremd or r.fremd:
            return formate.rat(v, r, s)
        if v.fmt or r.fps:
            gilt = {x: y for x, y in (("format", v.fmt), ("fps", r.fps)) if y}
            rest = " ".join(re.sub(rf"^(?:\W|\b(?:{_NEBENBEI})\b)+|\W+$", "", v.rest, flags=re.I).split())
            if (
                len(rest) > 2
                and verstehe(rest, e, lieder) is not True
                and _fremd(
                    rest,
                    r"video|film|clip|ganze?s?|instagram|insta|facebook|wäre|besser|schöner|können|probier\w*|teste?n?|änder\w*|wechs\w*|umwandeln|umstellen|ausgeben"
                    r"|exportier\w*|version|fassung|variante|statt|größe|zu|von|auf",
                )
            ):
                satz = f"Format {v.fmt}" if v.fmt else f"mit {r.fps} fps"
                return f"{'Das Format' if v.fmt else 'Die Bildrate'} geht, aber „{lesbar(rest)}“ verstehe ich dabei nicht.", satz, "eine Szene austauschen"
            e["felder"].update(gilt)
            return True


@regel(nur="video")
def auswahl_des_materials(x):
    """Was überhaupt vorkommen darf: 'nur vom Samstag', 'ohne Fotos'"""
    s, k, e = x.s, x.k, x.e
    if x := bib.falsches_datum(s):
        return f"Den {x} gibt es nicht.", *NEUTRAL
    if re.search(r"\bwieder\b.*\bwie\s+(?:\w+\s+)?(?:anfang|vorher|davor|zuerst|zuvor|vorhin)\b|\bwie\s+(?:am\s+anfang|vorher|vorhin|zuvor)\b.*\bwar", k):
        return "Für eine frühere Fassung sag „zurück“, sobald ich frage, was anders werden soll.", *NEUTRAL
    if re.search(
        r"\bauswahl\s+(?:weg|aufheben|raus|zurücksetzen)|\bwieder\s+(?:alles|alle|das ganze|das gesamte)(?:\s+(?:material|clips|videos|aufnahmen|tage"
        r"|szenen))?(?:\s+(?:nehmen|benutzen|verwenden|erlauben))?$|\balles\s+material\b|\balle\s+clips\s+(?:nehmen|benutzen|verwenden|erlauben)",
        k,
    ):
        e["felder"].update(nur=[], ohne=[], kamera_nur=[], kamera_ohne=[])
        return True
    if re.fullmatch(r"(?:die\s+)?kamera\s+(?:darf|kann)\s+sich\s+wieder\s+bewegen|wieder\s+(?:jede|alle|mit)\s+(?:kamerabewegung(?:en)?|einstellungen)", k):
        e["felder"].update(kamera_nur=[], kamera_ohne=[])
        return True
    nur, ohne, rest = kamera.wunsch(s)
    if (nur or ohne) and not re.sub(rf"\b(?:{_NEBENBEI}|mehr|nehmen|verwenden|zeigen)\b|[\s,.!]", "", rest, flags=re.I):
        e["felder"].update({x: y for x, y in (("kamera_nur", nur), ("kamera_ohne", ohne)) if y})
        return True
    if (m := re.search(r"\bnicht\s+(?:mehr\s+)?(?:bloß\s+)?nur\s+(.+)", s, re.I)) and (f := bib.deute(m[1], streng=True))[0] and not f[1]:
        e["felder"]["nur"] = []
        return True
    if re.fullmatch(r"(?:(?:bitte|auch|noch|mit|die|den|meine[nm]?|nimm|bau|wieder)\s+)*(?:fotos|bilder vom handy)(?:\s+(?:auch|mit|dazu|rein|ein|einbauen|nehmen|verwenden|bitte))*", k):
        e["felder"]["fotos"] = True
        return True
    art, rest = bib.fotowunsch(s)
    if art is not None and not _fremd(rest, r"dafür|wieder|nehmen"):
        e["felder"].update({"fotos": bool(art)}, **({"nur": [{"art": "eigenschaft", "wert": "foto"}]} if art == "nur" else {}))
        return True
    nur, ohne, rest = bib.wuensche(re.sub(r"\b(nur|keine?[nrsm]?)\s+(?:noch\s+)?", r"\1 ", re.sub(r"\s+(?:mehr|bitte|nehmen|benutzen|verwenden)\s*$", "", s, flags=re.I), flags=re.I))
    if (nur or ohne) and not re.sub(rf"\b(?:{_NEBENBEI})\b|[\s,.]", "", rest, flags=re.I):
        e["felder"].update({x: y for x, y in (("nur", nur), ("ohne", ohne)) if y})
        if any(x == {"art": "eigenschaft", "wert": "foto"} for x in nur):
            e["felder"]["fotos"] = True
        return True


@regel(nur="szene")
def jede_szene(x):
    """'jede zweite und dritte Szene', 'jede letzte Szene'"""
    k, nrs = x.k, x.nrs
    if re.search(r"\bjede[nrsm]? szene", k):
        if len(nrs) > 1 and min(nrs) > 1:           # "jede zweite und dritte Szene"
            return "Das ist mir zu viel auf einmal.", *(f"{_jede_text(n, n)} {'raus' if re.search(_RAUS, k) else 'austauschen'}" for n in nrs[:2])
        return None, f"{nenne(nrs)} austauschen", f"{nenne(nrs)} raus"          # "jede letzte Szene"


@regel(nur="szene")
def plaetze_tauschen(x):
    """'Szene 2 und 5 tauschen'"""
    k, nrs, e = x.k, x.nrs, x.e
    if re.search(r"\btausch|\bvertausch", k) and len(nrs) == 2 and not re.search(r"austausch|ersetz|\baus$|gegen etwas|durch", k):
        e["platz"].append(tuple(nrs))
        return True


@regel(nur="szene")
def statt_szene(x):
    """'statt Szene 3 die Drehbank'"""
    s, nrs, e = x.s, x.nrs, x.e
    if m := re.search(rf"\b(?:statt|anstelle(?:\s+von)?|anstatt)\s+(?:der\s+)?{NR}\s*(.*)", s, re.I) or re.search(rf"{NR}\s*(?:bitte\s+|lieber\s+)?(?:durch|gegen)\s+(.*)", s, re.I) \
            or re.search(rf"\b(?:tausch\w*|ersetz\w*)\s+{NR}\s+(?:durch|gegen|mit)\s+(.*)", s, re.I):
        motiv = _motiv(m[2])
        if motiv is None and m[2].strip():
            e["weg"] += nrs
            return True
        if motiv:
            e["tausche"] += [(n, motiv) for n in nrs]
            return True
        return False


@regel(nur="szene")
def laenge_der_szene(x):
    """'Szene 3 zwei Sekunden länger'"""
    k, frei, nrs, e, ort = x.k, x.frei, x.nrs, x.e, x.ort
    if not ort and not ef.im_text(ef.SZENENEFFEKT, frei)[0] and (l := _szenenlaenge(k)) is not None:
        if l is False:
            return False
        e["laengen"] += [(n, *l) for n in nrs]
        return True


@regel(nur="szene")
def szene_behalten(x):
    """'Szene 3 so lassen', 'Szene 3 nicht anfassen'"""
    k, nrs, e, nein = x.k, x.nrs, x.e, x.nein_szene
    fest = r"(?:raus\w*|weg\w*|entfern\w*|lösch\w*|austausch\w*|tausch\w*|ersetz\w*|änder\w*|anfass\w*|anrühr\w*|anders|schlecht\w*|doof|verkehrt|übel|langweilig)"
    if (
        re.search(rf"\bnicht\s+(?:mehr\s+|wieder\s+|so\s+|an)?{fest}\b", k)
        or re.search(r"\bbleib\w*\b|\bbehalt\w*\b|\blass\w*\s+(?:so|drin|sie|die|wie)\b|\b(?:drin|so)\s*lass\w*", k)
        and not nein
        and not re.search(r"\braus|\bweg\b", k)
    ):
        e["behalten"] += nrs
        return True


@regel(nur="szene")
def uebergang_zur_szene(x):
    """'zwischen Szene 2 und 3 weich'"""
    k, frei, nrs, e, nein, ort = x.k, x.frei, x.nrs, x.e, x.nein_szene, x.ort
    ue, _ = ef.im_text(ef.UEBERGANG, frei)
    hart = re.search(r"hart\w* (?:schnitt|übergang)|(?:keine?n?|ohne) (?:übergang|blende|überblend)|\b(?:übergang|überblendung|blende)\b.*\b(?:weg|raus)\b", k)
    if ue or hart:
        ziel = [nrs[-1]] if ort and ort[1] == "zwischen" else [n + 1 for n in nrs] if ort and ort[1] == "nach" else nrs
        if nein and not hart or len(ziel) > 1:
            return False
        e["uebergang"] = (ziel[0], "schnitt" if hart else ue[0])
        return True


@regel(nur="szene")
def szene_ausblenden(x):
    """Geht nur am Ende des Videos"""
    k, nrs = x.k, x.nrs
    if re.search(rf"{_BLENDET}|{_AUF}", k):
        return "Einzelne Szenen kann ich nicht ausblenden. Nur ganz am Ende wird das Bild immer schwarz.", f"{nenne(nrs)} raus", f"{nenne(nrs)} austauschen"


@regel(nur="szene")
def etwas_aus_dem_bild(x):
    """'in Szene 3 das Auto raus'"""
    s, k, frei, nrs, e = x.s, x.k, x.frei, x.nrs, x.e
    if re.search(_RAUS, k) and not re.search(_ANDERS, k) or re.search(_UNNOETIG, k) or re.search(r"\b(?:ohne|kein\w*)\b", k):
        if r := _aus_dem_bild(s, frei, nrs, e):
            return r


_DAZU = (r"einfüg\w*|einzufügen|einbau\w*|einsetz\w*|(?:füge?|bau\w*|setze?|pack\w*|schieb\w*|nimm)\b.*\b(?:ein|dazu|rein|hinzu|dazwischen)|hinzufüg\w*|dazwischen|zusätzlich\w*|extra|dazu|insert|add"
         r"|noch\s+(?:mal\s+|ein\w*\s+(?:weiter\w*\s+)?|was\s+|etwas\s+)?")
_DAZU_WEG = (r"\b(?:einfügen|einzufügen|einbauen|einsetzen|hinzufügen|hinzu|dazwischen|zusätzlich\w*|extra|dazu|insert|add|füge?|baue?|setze?|packe?|schiebe?|nimm|noch|mal|ein|rein|bitte|"
             r"weitere\w*|eine?[nr]?|was|etwas|szene|einstellung|aufnahme|clip|bild|shot|kommt|kommen|soll|sollte|zeig\w*|ich|möchte|will|hätte|gern\w*|und|jetzt|dann|da|a|an|the|of)\b")


@regel
def szene_einfuegen(x):
    """'nach Szene 3 noch eine Szene mit der Drehbank', 'zwischen Szene 3 und 4 zwei Sekunden Funken einfügen', 'am Ende noch eine Szene mit dem Schild'"""
    if x.nein_szene or not re.search(rf"\b(?:{_DAZU})", x.k):
        return None
    if x.nrs:
        m = re.search(rf"\b(vor|nach|hinter|zwischen|before|after|between)\s+(?:der\s+|die\s+)?{NR}", x.s, re.I)
        zwei = m and m[1].lower() in ("zwischen", "between")
        if not m or len(x.nrs) != (2 if zwei else 1) or zwei and abs(x.nrs[0] - x.nrs[1]) != 1:
            return None
        ort, rest = ("nach", min(x.nrs)) if zwei else ("vor" if m[1].lower() in ("vor", "before") else "nach", x.nrs[0]), x.s[:m.start()] + " " + x.s[m.end():]
    elif x.stelle and re.search(r"\bnoch\s+eine?\b|zusätzlich|einfüg|\bfüge?\b.*\bein\b|\binsert\b", x.k):
        ort, rest = ("anfang" if x.stelle == 1 else "ende", None), re.sub(rf"\b(?:ganz\s+)?(?:am|zum|at(?:\s+the)?|gleich\s+am)\s+(?={_ANF}|{_END}|end\b)|{_ANF}|{_END}|\bend\b", " ", x.s, flags=re.I)
    elif m := re.fullmatch(r"\W*(?:bitte\s+)?noch\s+(?:mal\s+)?eine?n?\s+(?:weitere\w*\s+)?(?:szene|aufnahme|einstellung|clip)\s+(?:mit|von)\s+(.+?)\W*", x.s, re.I):
        return "Wohin damit?", f"am Ende noch eine Szene mit {m[1]}", f"mehr {_motiv(m[1]) or m[1]}"
    else:
        return None
    sek = None
    if m := re.search(r"\b(\d+(?:[.,]\d+)?|eine|zwei|drei|vier|fünf|two|three|four|five)\s*(?:s|sek|sekunden?|seconds?)\b(?:\s+lang)?", rest, re.I):
        wort = {"eine": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "two": 2, "three": 3, "four": 4, "five": 5}
        sek, rest = float(wort.get(m[1].lower()) or m[1].replace(",", ".")), rest[:m.start()] + " " + rest[m.end():]
    was = re.sub(r"^\W*(?:mit|von|vom|with|der|die|das|den|dem|einem|einer)\b\W*", "", " ".join(re.sub(_DAZU_WEG, " ", rest, flags=re.I).split()), flags=re.I)
    was = re.sub(r"^\W*(?:der|die|das|den|dem|einem|einer)\b\W*|\W+$", "", was, flags=re.I)
    if was:
        kein = rf"\b(?:{_KEIN_MOTIV}|{_NUR_GEFUEHL}|schneller|langsamer|ruhiger|heller|dunkler|wärmer|kälter|länger|kürzer|lauter|leiser)\b|\d"
        bunt = re.fullmatch(r"(?:etwas\s+)?(?:hell|dunkel)?(?:weiß|schwarz|rot|gelb|blau|grün|orange|rosa|lila|grau|braun)(?:es)?", was, re.I)         # „noch eine Szene mit gelb“
        if not bunt and re.search(kein, was, re.I) or len(was.split()) > 6 or not (was := _motiv(was)):
            return None
    x.e["einfuegen"].append((*ort, was or None, sek))
    return True


@regel(nur="szene")
def szene_verschieben(x):
    """'Szene 3 an den Anfang', 'Szene 3 vor Szene 1'"""
    k, nrs, e, nein = x.k, x.nrs, x.e, x.nein_szene
    if (
        len(nrs) == 1
        and (
            m := re.search(
                r"\b(?:(an den anfang|ganz nach vorne?|als erste[sr]?|am anfang|zuerst)|(ans ende|an den schluss|an das ende|ganz nach hinten|als letzte[sr]?|am (?:ende"
                r"|schluss)|zum schluss|zuletzt))\b",
                k,
            )
        )
        and not nein
        and not re.search(r"schneid|abgeschnitten|kürz|ruckel|wackel|\b(?:anfang|ende|schluss) (?:von|der|in) (?:der )?szene", k)
    ):
        e["schieben"].append((nrs[0], "anfang" if m[1] else "ende", None))
        return True
    if (
        len(nrs) == 2
        and (
            m := re.search(
                rf"{NR}\s+(?:(?:bitte|lieber|soll|sollte|muss|kommt|gehört|noch|direkt|gleich)\s+)*(vor|nach|hinter)\s+(?:die\s+)?{NR}\s*(?:schieb\w*|verschieb\w*|setzen"
                rf"|stellen|packen|kommen|legen|ziehen|zeigen|haben)?\W*$",
                k,
            )
        )
        and not nein
    ):
        e["schieben"].append((nrs[0], "vor" if m[2] == "vor" else "nach", nrs[1]))
        return True


@regel(nur="szene")
def ort_ohne_wunsch(x):
    """'ab Szene 3': bis hierher hat nichts gepasst"""
    ort = x.ort
    if ort:
        return False


@regel(nur="szene")
def szene_ueberfluessig(x):
    """'Szene 3 brauche ich nicht'"""
    k, nrs, e = x.k, x.nrs, x.e
    if re.search(_UNNOETIG, k) and not re.search(_ANDERS, k):
        e["raus"] += nrs
        return True


@regel(nur="szene")
def szene_gefaellt_nicht(x):
    """'Szene 3 mag ich nicht'"""
    k, nrs, e = x.k, x.nrs, x.e
    if re.search(r"(?:gefällt|passt|mag|gut|schön|stimmt|will|brauch\w*|muss|möchte)\b[^,]*\bnicht\b|\bnicht\s+(?:so\s+)?(?:gut|schön|toll|passend|mein ding|sein|gebraucht|nötig)", k):
        e["weg"] += nrs
        return True


@regel(nur="szene")
def effekt_der_szene(x):
    """'Szene 3 in Zeitlupe'"""
    k, frei, nrs, e, nein = x.k, x.frei, x.nrs, x.e, x.nein_szene
    eff, rest = ef.im_text(ef.SZENENEFFEKT, frei)
    if eff:
        e["effekt"] += [(n, None if nein or re.search(r"\b(?:weg|raus|aus)\b", rest.lower()) else eff[0]) for n in nrs]
        return True
    if re.search(r"\b(?:normal\w*|ohne effekt)\b", k) and not re.search(_WEG, k):
        e["effekt"] += [(n, None) for n in nrs]
        return True


_BEKLAGT = (r"\b(?:sieht|wirkt|ist|sind|looks?|seems?|feels?)\b(?!.*\b(?:soll|bitte|should|kein\w*|nicht)\b)"
            r".*\b(?:ausgewaschen|verwaschen|ausgeblichen|washed[- ]out|unscharf|blurry|grainy|körnig|verrauscht)\b")


def _zu_viel(s):
    """„zu viel Korn“, „das ist zu moody“: davon weniger, nicht noch mehr"""
    m = re.search(r"\b(?:zu|too)\s+(?:(?:viele?r?|much|many|starke?[rsn]?|sehr)\s+)?(?=[a-zäöü])(.+)$", s, re.I)
    return ef.im_text(ef.FILTER, "viel " + m[1])[0] if m and not re.search(r"\b(?:nicht|wenig|little|few)\b", s, re.I) else []


@regel(nur="szene")
def farbe_der_szene(x):
    """'Szene 3 zu dunkel', 'Szene 3 in schwarzweiß', danach raus und weg"""
    k, frei, nrs, e, nein = x.k, x.frei, x.nrs, x.e, x.nein_szene
    if g := _gegenteil(k):
        e["filter"] += [(n, g, .4) for n in nrs]
        return True
    if z := _zu_viel(frei):
        e["filter_weg"] += [(n, "-" + f) for n in nrs for f in z]
        return True
    if re.search(_BEKLAGT, k) and ef.im_text(ef.FILTER, frei)[0]:
        return False
    if (f := ef.im_text(ef.FILTER, frei)[0]) and (nein or re.search(r"\b(?:weg|raus|wieder|weniger)\b", k)) or re.search(r"wieder (?:in )?farb|\bin farbe\b", k):
        e["filter_weg"] += [(n, x) for n in nrs for x in f or ["schwarzweiss"]]
        return True
    if nein:
        return False
    if re.search(_WEG, k):
        e["raus" if re.search(_RAUS, k) and not re.search(_ANDERS, k) else "weg"] += nrs
        return True
    if f:
        e["filter"] += [(n, x, .5) for n in nrs for x in f]
        return True


@regel(nur="szene")
def stil_und_tempo_der_szene(x):
    """Gibt es nur fürs ganze Video"""
    k, frei, nrs = x.k, x.frei, x.nrs
    a = auftrag.regeln(frei)
    if a["stil"] in ("traurig", "duester"):         # eine Stimmung besteht hier nur aus Farben
        x.e["filter"] += [(n, *f) for n in nrs for f in ef.STIL[a["stil"]][2]["filter"]]
        return True
    if a["stil"]:
        return "Einen Stil gebe ich nur dem ganzen Video.", f"im Stil {a['stil']}", f"{nenne(nrs)} austauschen"
    if re.search(
        r"schneller|langsamer|ruhiger|flotter|länger|kürzer|zu (?:schnell|langsam|lang|kurz|ruhig|hektisch)|dunkel|\bhell\b|nach vorn|nach hinten|\ban den\b|\bans\b|verschieb|leiser|lauter",
        k,
    ):
        return False


@regel(nur="szene")
def lob_und_beschreibung(x):
    """'Szene 3 ist super', 'in Szene 4 ist ein Auto'"""
    k, frei, nrs, e = x.k, x.frei, x.nrs, x.e
    if re.search(_LOBWORT, k) and not _motiv(re.sub(_LOBWORT, " ", frei, flags=re.I)):
        e["behalten"] += nrs
        return True
    if re.search(r"\bzu \w+\s*$", k):
        return False
    if re.search(r"szene [\d+~]+ (?:ist|sind|war|steht|stehen|sieht man|gibt es)\b", k) and not re.search(r"lieber|soll", k):
        return False            # "in Szene 4 ist ein Auto" beschreibt nur


@regel(nur="szene")
def neues_motiv(x):
    """'Szene 3 lieber die Drehbank'. Danach ist für Sätze mit Szenennummer Schluss."""
    k, frei, nrs, e = x.k, x.frei, x.nrs, x.e
    motiv = _motiv(re.sub(r"^\W*(?:bitte|soll\w*|zeig\w*|lieber|kommt|kommen|nimm|will|möchte|ich)\b", " ", frei.replace(":", " "), flags=re.I))
    if motiv and re.search(r"\b(?:soll\w*|lieber|stattdessen|zeig\w*|nimm|nehm\w*|rein|möchte|will|besser|kommt|bei|hätte|in szene)\b|szene [\d+~]+\s*:", k):
        e["tausche"] += [(n, motiv) for n in nrs]
        return True
    return False


@regel
def reihenfolge(x):
    """'der Reihe nach'"""
    k, nrs, e = x.k, x.nrs, x.e
    if re.search(r"\bchronologisch\w*|\bder reihe nach\b|\bnach (?:der )?(?:aufnahme)?zeit (?:ordnen|sortieren|sortiert|geordnet)\b", k) and not nrs:
        if re.search(r"\bnicht\b", k):
            return False
        e["felder"]["chronologisch"] = True
        return True


@regel
def laenge_soll_bleiben(x):
    """'Szene 3 raus, aber die Länge soll gleich bleiben'"""
    k, e = x.k, x.e
    if e["raus"] and re.search(r"\b(?:länge|dauer|video|gleich lang|genauso lang|so lang)\b", k) and re.search(r"\b(?:gleich|genauso|bleib\w*|behalt\w*|nicht kürzer)\b", k):
        e["weg"], e["raus"] = e["weg"] + e["raus"], []
        return True


@regel
def alle_szenen_laenger(x):
    """Gemeint ist der Rhythmus, nicht die Länge des Videos"""
    k, e = x.k, x.e
    if (m := re.search(r"\b(?:alle|jede|die)\s+(?:einzelne[n]?\s+)?(?:szenen?|bilder|einstellungen?|clips?)\b.*\b(länger|kürzer)\b", k)) and not re.search(r"\bnicht\b|\d", k):
        e["tempo"] = _tempo(k, m[1] == "kürzer")        # gemeint ist der Rhythmus, nicht die Länge des Videos
        return True


@regel
def dafuer(x):
    """'Szene 3 raus, dafür die Drehbank'"""
    s, k, e = x.s, x.k, x.e
    if re.match(r"(?:dafür|stattdessen)\b", k) and (e["weg"] or e["raus"]) and (motiv := _motiv(re.sub(r"^\w+", "", s.strip()))):
        e["tausche"].append(((e["raus"] or e["weg"]).pop(), motiv))
        return True


@regel
def alles_neu(x):
    """'alles nochmal neu'"""
    k, e = x.k, x.e
    if re.search(
        r"\b(?:alles|komplett|ganz|nochmal|noch mal)\s+(?:\w+\s+)?neu\b(?!\w)|\b(?:ganz|lauter)\s+andere\s+(?:bilder|szenen|stellen)|\bneu\s+(?:würfeln|mischen|auswählen)",
        k,
    ) and not re.search(r"\bnicht\b|musik|titel", k):
        e["neu"] = True
        return True


@regel(nur="video")
def logo_einblenden(x):
    """'mit Logo unten links', 'ohne Logo'"""
    an, ecke, rest = logo(x.s)
    if an is None:
        return None
    x.e["felder"].update({"logo": "?" if an else None}, **{"logo_ecke": ecke} if ecke else {})
    return _auch(rest, x.e, x.lieder)


@regel
def schrift_an_stelle(x):
    """'am Ende soll Danke stehen'"""
    s, e = x.s, x.e
    x, y, _ = auftrag.text_an_stelle(ordnungspunkte(s))
    x, y = (x, y) if x or y else auftrag.schrift_an_stelle(ordnungspunkte(s))[:2]
    if x or y:
        e["titel"], e["abspann"] = (z and z.replace("\u2024", ".") for z in (x or e["titel"], y or e["abspann"]))
        return True


@regel
def titel_und_abspann(x):
    """'Titel Neubau', 'ohne Abspann'"""
    s, k, e, lieder = x.s, x.k, x.e, x.lieder
    if re.search(r"\b(?:titel|überschrift|schriftzug|schrift|abspann)\b", k) and not re.search(r"untertitel", k):
        feld = "abspann" if "abspann" in k else "titel"
        ohne = re.sub(auftrag.WOERTLICH, " ", k)            # Titel „Alles raus“ ist ein Titel, kein Wunsch
        if re.search(rf"\b(?:ohne|keine?n?)\s+(?:den\s+)?{feld}|\b{feld}\b.*\b(?:weg\w*|raus\w*|entfern\w*|lösch\w*|aus|nicht)\b|\b(?:weg|raus)\b.*\b{feld}\b|schrift (?:weg|raus)", ohne):
            if re.search(r"\bheißen\b", k) or re.search(r"\bnicht\s+(?:weg|raus|entfern|lösch)", k) or re.search(r"\bnicht\s+(?:so|zu|gut|schön|lesbar)", k):
                return False
            e[feld] = ""
            return _auch(re.sub(rf"\b(?:(?:ohne|keine?n?|den|der|und|bitte)\s+)*(?:{feld}|schrift)\b(?:\s+(?:weg|raus|aus)\w*)?", " ", s, flags=re.I), e, lieder)
        x, rest = auftrag.beschriftung(ordnungspunkte(s), feld)
        if x and x not in re.findall(r"[\"„“”»«]([^\"“”„«»]+)", s) and (name := auftrag.ohne_groesse(x)):
            name = name.replace("\u2024", ".")
            if w := schild(x[len(name):]):
                e[feld], e["schild"] = name, w
                return True
            return f"{SCHRIFT_FEST} Oder soll „{lesbar(x)}“ so dastehen?", f"{feld.capitalize()} „{name}“", f"{feld.capitalize()} „{lesbar(x)}“"
        if x:
            e[feld] = x.replace("\u2024", ".")
            return _auch(rest.replace("\u2024", "."), e, lieder)
        return False


@regel
def nenn_es(x):
    """'nenn es Neubau'"""
    s, e = x.s, x.e
    if m := re.search(r"\b(?:nenn\w*\s+(?:es|das|das video)|(?:es|das video|der film)\s+soll)\s+(.+?)(?:\s+heißen)?$", s.strip(), re.I):
        if re.search(r"^\s*nenn|heißen\s*$", s.strip(), re.I):
            e["titel"] = m[1].strip(" \"'„“”")
            return True


@regel
def untertitel_wunsch(x):
    """'mit Untertiteln'"""
    s, k, e, lieder = x.s, x.k, x.e, x.lieder
    if re.search(r"\buntertiteln?\b", k):
        an, rest = untertitel(s)
        if an is None and not re.search(r"\bnicht\b", k):         # "Untertitel hochkant": der Rest muss selbst ein Wunsch sein
            an = verstehe(re.sub(r"^[\W]+|\W+$", "", rest), copy.deepcopy(LEER), lieder) is True or None
        if an is None:
            return False
        e["felder"].update({"untertitel": True, "originalton": True} if an else {"untertitel": False})
        return _auch(rest, e, lieder)


@regel
def lautstaerke(x):
    """'Musik leiser', 'Musik am Ende leiser'"""
    s, k, e, lieder = x.s, x.k, x.e, x.lieder
    db, rest = pegel(s)
    if db:
        e["pegel"] = db
        return _auch(rest, e, lieder)
    if m := re.search(r"\b(?:leiser|lauter)\b|(?:zu|so) (?:laut|leise)\b", k):
        was = "originalton_db" if re.search(r"\b(?:originalton|o-ton|sprache|stimmen?|ton der|geräusche)\b", k) else "musik_db" if re.search(r"\bmusik|\blied|\bsong", k) else None
        if was is None or re.search(r"\bnicht\b", k):
            return False
        e["pegel"] = (was, (1 if m[0] in ("lauter", "zu leise", "so leise") else -1) * (3 if re.search(r"bisschen|etwas|leicht", k) else 10 if re.search(r"viel|deutlich|ganz", k) else 6))
        return True
    if re.search(r"\blautstärke\b", k):
        return False


@regel(nur="video")
def mehr_musik(x):
    """'Musik mehr einbinden', 'die Musik soll eine größere Rolle spielen', 'man hört die Musik kaum'"""
    if re.search(rf"\bmusikpausen?\b|\b(?:zwischendurch|zwischendrin|ab\s+und\s+zu)\b.*\b(?:nur|allein\w*|pur)\b.*\b{_MUS}|\b{_MUS}\b.*\ballein\w*\s+(?:wirken|spielen|laufen|stehen)", x.k):
        return "Pausen, in denen nur die Musik spielt, kann ich nicht einbauen. Lauter machen geht.", "Musik lauter", "Musik am Ende lauter"
    if re.search(_MEHR_MUSIK, x.k) and not re.search(r"\bnicht\s+mehr\b|\b(?:keine?|ohne)\s+musik", x.k):
        x.e["pegel"] = "musik_db", 6
        return True


@regel
def musik_und_originalton(x):
    """'andere Musik', 'mit Originalton'"""
    s, k, e, lieder = x.s, x.k, x.e, x.lieder
    if re.search(r"\b(?:ohne|kein\w*)\s+(?:den\s+)?(?:originalton|o-ton|ton der videos)|\b(?:originalton|o-ton)\s+(?:weg|raus|aus)\b", k):
        e["felder"]["originalton"] = False
        return True
    name, ohne, rest = musik(s, lieder)
    if name:
        e["felder"].update(musik=name, ohne_musik=False)
        return True
    if ohne is not None:
        e["felder"]["ohne_musik"] = ohne
        return True
    if re.search(r"\boriginalton\b|\bo-ton\b|\bmit (?:dem )?ton\b|\bton (?:der|von den|aus den) (?:videos|clips|aufnahmen)\b", k):
        if re.search(r"\bnicht\b", k):
            return False
        e["felder"]["originalton"] = True
        return True


@regel
def laenge(x):
    """'auf 30 Sekunden'"""
    s, k, e, lieder = x.s, x.k, x.e, x.lieder
    d = dauer(s)
    if d.unklar:
        return False
    if d.je_szene:
        e["tempo"] = ("je", d.je_szene)
        return True
    if d.relativ or d.wert:
        if re.search(rf"{_ANF}|{_END}", k):
            return False
        e["laenge"] = ("um", d.relativ) if d.relativ else ("auf", d.wert)
        laenge = e["laenge"]
        _auch(d.text, e, lieder)
        e["laenge"] = laenge            # "auf 12 Sekunden kürzen": die Zahl gilt
        return True


@regel
def halb_so_lang(x):
    """'halb so lang'"""
    k, e = x.k, x.e
    if m := re.search(r"\b(halb|doppelt|dreimal)\s+so\s+(lang|kurz)", k):
        e["laenge"] = ("mal", {"halb": .5, "doppelt": 2.0 if m[2] == "lang" else .5, "dreimal": 3.0}[m[1]])
        return True


@regel
def kuerzer_oder_laenger(x):
    """'etwas kürzer'"""
    s, k, e = x.s, x.k, x.e
    kurz, lang = re.search(r"\b(?:kürzer|kürzen|kürze?|verkürz\w*|knapper|zu lang|kurzer|nicht so lang)\b", k), re.search(r"\b(?:länger|verlänger\w*|zu kurz|nicht so kurz)\b", k)
    if (kurz or lang) and not re.search(rf"{_ANF}|{_END}|szenen|schnitte|einstellungen|\bnicht (?:kürzer|länger|kürzen)", k):
        if _fremd(s, r"kürz\w*|läng\w*|verlänger\w*|verkürz\w*|knapper|lang|kurz\w*|zu"):
            return False            # "die Autos sollen länger zu sehen sein" meint nicht das ganze Video
        w = 1 if re.search(r"\b(?:bisschen|etwas|leicht|tick)\b", k) else 3 if re.search(r"\b(?:viel|deutlich|wesentlich)\b", k) else 2
        e["laenge"] = ("mal", {1: .87, 2: .75, 3: .5}[w] if kurz else {1: 1.15, 2: 1.35, 3: 2.0}[w])
        return True
    if kurz or lang:
        return False


@regel
def format_und_groesse(x):
    """'hochkant', 'in 4K'"""
    s, e, lieder = x.s, x.e, x.lieder
    f, h, rest = auftrag.format_und_groesse(s)
    if f:
        e["felder"]["format"] = f
    if h:
        e["felder"]["aufloesung"] = h
    if f or h:
        return _auch(rest, e, lieder)


@regel
def farbe(x):
    """'nicht so dunkel', 'ohne Korn', 'am Anfang heller'"""
    s, k, e, nein, stelle = x.s, x.k, x.e, x.nein_video, x.stelle
    if g := _gegenteil(k):
        e["filter"].append((stelle, g, .2 if "nicht zu" in k else .3 if re.search(r"bisschen|etwas|leicht", k) else .4))
        return True
    if z := _zu_viel(s):
        e["filter_weg"] += [(None, "-" + f) for f in z]
        return True
    if re.search(_BEKLAGT, k) and ef.im_text(ef.FILTER, s)[0]:
        return False
    if re.search(
        r"^\W*(?:bitte\s+)?(?:(?:den|der|das|dieser|diesen|alle)\s+)?(?:farb)?(?:looks?|stil)\s+(?:(?:kann|soll|bitte|wieder)\s+)*(?:weg|raus|aus|entfernen)\b"
        r"|\b(?:ohne|kein\w*)\s+(?:farb)?(?:look|stil)\b"
        r"|\b(?:alle\s+)?(?:filter|effekte|farbfilter)\s+(?:weg|raus|aus)\b|\b(?:ohne|keine)\s+(?:filter|effekte|farbfilter)\b|farben? (?:wieder )?(?:normal|natürlich)|\bnatürliche farben",
        k,
    ):
        e["filter_weg"].append((None, "alle"))
        return True
    if re.search(r"\bwieder (?:in |mit )?farbe?(?:ig)?\b|\bnicht (?:mehr )?schwarzweiß|\bfarbig\b", k):
        e["filter_weg"].append((None, "schwarzweiss"))
        return True
    if re.search(r"\b(?:keine?|ohne|nicht so)\s+(?:viele\s+)?hart(?:e|en|er)? (?:schnitt|übergäng)", k):
        e["uebergang"] = (None, "weich")
        return True
    if re.search(r"hart(?:e|en|er)? (?:schnitt|übergäng)|(?:keine|ohne) (?:weiche[nr]? )?(?:übergäng|blend|überblend)|(?:übergänge|überblendungen|blenden) (?:weg|raus|aus)\b", k):
        e["uebergang"] = (None, "schnitt")
        return True
    if nein:
        t2 = re.sub(r"\b(?:nicht|kein\w*|ohne|weniger|wieder|weg|raus|mehr|so|das|den|die|bitte)\b", " ", s, flags=re.I)
        allein = [n for n, (worte, *_) in ef.FILTER.items() if t2.strip(" .,!?").lower() in (n, *worte)]        # "ohne Korn": hier ist nicht das Getreide gemeint
        for x in ef.im_text(ef.FILTER, s)[0] or allein[:1]:
            e["filter_weg"].append((None, x if "weniger" not in k else "-" + x))
        if stil := auftrag.regeln(t2)["stil"]:
            e["filter_weg"].append((None, "stil:" + stil))
        if e["filter_weg"]:
            return True
    if stelle and not nein:         # "am Anfang heller"
        f, rest = ef.im_text(ef.FILTER, re.sub(rf"(?:\b(?:am|zu|zum|im|der|den|das|die)\s+)*(?:{_ANF}|{_END})", " ", s, flags=re.I))
        if f and not _motiv(rest):
            e["filter"] += [(stelle, x, .3 if re.search(r"bisschen|etwas|leicht", k) else .5) for x in f]
            return True


@regel
def tempo(x):
    """'am Ende ruhiger'. Was hier noch ein Nein enthält, wird nicht geraten."""
    s, k, e, wo = x.s, x.k, x.e, x.wo
    if re.search(r"\bnicht\s+(?:noch\s+|mehr\s+)?(?:schneller|langsamer|ruhiger|flotter|dynamischer)", k):
        return False
    runter = re.search(_RUNTER, k)
    if runter or re.search(_HOCH, k):
        if _fremd(
            s,
            r"schnell\w*|langsam\w*|ruhig\w*|flott\w*|dynamisch\w*|zackig\w*|knackig\w*|gemütlich\w*|entspannt\w*|sanft\w*|hektisch\w*|hektik|wild\w*|lahm\w*|träge"
            r"|langweilig\w*|zieht|sich|tempo|power|action|schwung|geschnitten|"
            r"schnitt\w*|szenen|einstellung\w*|zu|insgesamt|läng\w*|kürz\w*|anfang\w*|einstieg|intro|beginn|start|ende|schluss|finale|outro|musik|rhythmus|teil|drittel|hälfte|wirkt",
        ):
            return False            # "die Autos sollen schneller fahren"
        e[wo] = _tempo(k, not runter)
        return True


# Was kein Bildinhalt ist, sondern Handwerk oder Redensart
_KEIN_MOTIV = (
    r"szene\w*|clips?|videos?|film\w*|bild\w*|aufnahme\w*|einstellung\w*|stelle\w*|schnitt\w*|übergäng\w*|übergang\w*|effekt\w*|filter\w*|farbe\w*|look|stil|musik\w*|lied\w*|song\w*|ton|töne|"
    r"stimme\w*|sprecher\w*|titel\w*|text\w*|schrift\w*|abspann|untertitel\w*|nummern?|logo|format\w*|rand|ränder\w*|balken|qualität|zoom\w*|\w*wackel\w*|ruckel\w*|korn|rauschen|"
    r"zeitlupe\w*|zeitraffer\w*|blende\w*|pausen?|stille|tempo|hektik|länge|sekunden?|minuten?|anfang|ende|schluss|mitte|hälfte|teil\w*|drittel|rest|schnickschnack|"
    r"ahnung|lust|problem\w*|stress|sorge\w*|zeit|änderung\w*|frage\w*|idee\w*|damit|alles|vorschau|fassung\w*|wiederholung\w*|doppelt\w*"
)
# "mehr Schwung" ist auch kein Motiv
_NUR_GEFUEHL = (
    r"schwung|dynamik|power|action|energie|stimmung|gefühl\w*|drama\w*|spannung|ruhe|abwechslung|bewegung|kontrast\w*|licht|helligkeit|schärfe|sättigung|wärme|tiefe|bass|"
    r"lautstärke|platz|abstand|luft|details?|leben|pep|pfiff|wumms|drive|tempo|farb\w*|(?:hell|dunkel)?(?:weiß|schwarz|rot|gelb|blau|grün|orange|rosa|lila|grau|braun)|"
    r"als|so|davon|material|motive?|inhalt\w*|originalton\w*|geräusch\w*|qualität|auflösung|pixel"
)


@regel
def motiv_nicht_mehr(x):
    """'kein Obst mehr', 'ohne Stuttgart', 'das Obst raus'. Ein Nein, das niemand sicher versteht, wird nicht geraten."""
    s = x.s.strip()
    if not x.nein_video:
        return None
    ohne_ort = re.sub(rf"\b(?:am|zum|ganz\s+am|gleich\s+am|im)\s+(?={_ANF}|{_END})|{_ANF}|{_END}", " ", s, flags=re.I).strip() if x.stelle else s
    vorn = r"(?:(?:bitte|jetzt|aber|und|ich|wir|will|wollen|möchte|möchten|lieber|da|dann)\s+)*"
    hinten = r"(?:\s+(?:bitte|mehr|ganz|komplett|alle|zeigen|zu\s+sehen|sehen|haben|drin|dabei|im\s+(?:video|film)|vorkommen|nehmen|verwenden))*"
    m = (re.fullmatch(rf"\W*{vorn}(kein\w*|ohne|weniger)\s+(.+?){hinten}\W*", ohne_ort, re.I)
         or re.fullmatch(rf"\W*{vorn}(?:(?:nimm|lass|tu|mach|lösch\w*|entfern\w*)\s+(?:bitte\s+)?)?(die|das|den|alle)\s+(.+?){hinten}\s+(?:raus|weg|rausnehmen|weglassen)\W*", ohne_ort, re.I))
    if (
        not m
        or not (motiv := _motiv(m[2]))
        or len(motiv.split()) > 4
        or re.fullmatch(r"das|es|so|zu|sie|ihn|dies\w*", motiv, re.I)
        or re.search(rf"\b(?:{_KEIN_MOTIV})\b|\d", m[2], re.I)
        or re.search(r"\bnicht\b|\bmit\b|\bso\b|\bzu\b", m[2], re.I)
    ):
        return False
    if m[1].lower() == "weniger":
        return "Wie viel weniger, kann ich nicht wissen. Ganz ohne geht.", f"kein {motiv} mehr", "eine Szene austauschen"
    if x.stelle:
        return "Weglassen kann ich etwas nur im ganzen Video.", f"kein {motiv} mehr", ("erste" if x.stelle == 1 else "letzte") + " Szene austauschen"
    x.e["nicht_mehr"].append(motiv)
    return True


@regel(nur="video")
def mehr_davon(x):
    """'mehr Marschkapelle', 'am Ende mehr von der Katze'"""
    ohne_ort = re.sub(rf"\b(?:am|zum|ganz\s+am|gleich\s+am|im)\s+(?={_ANF}|{_END})|{_ANF}|{_END}", " ", x.s, flags=re.I).strip() if x.stelle else x.s.strip()
    m = re.fullmatch(
        r"\W*(?:(?:bitte|jetzt|und|ich|wir|will|wollen|möchte|möchten|hätte|gerne?|da|dann|zeige?|lieber|noch|viel|etwas|deutlich|ein|bisschen)\s+)*mehr\s+"
        r"(?:(?:szenen|clips|bilder|aufnahmen|stellen)\s+(?=(?:mit|von|vom)\s))?(?:(?:von|vom|mit)\s+)?(?:(?:der|den|dem|das|die|einem|einer)\s+)?(.+?)"
        r"(?:\s+(?:bitte|zeigen|zu\s+sehen|sehen|haben|rein|dabei|im\s+(?:video|film)|nehmen|verwenden))*\W*", ohne_ort, re.I)
    if not m or x.nein_video or not (motiv := _motiv(m[1])) or len(motiv.split()) > 5 or re.search(rf"\b(?:{_KEIN_MOTIV}|{_NUR_GEFUEHL})\b|\d", m[1], re.I):
        return None
    x.e["mehr_davon"].append(({1: "anfang", -1: "ende", None: None}[x.stelle], motiv))
    return True


@regel
def stil_und_motiv(x):
    """'im Kino-Look', 'am Ende lieber die Flaschen'"""
    s, e, wo = x.s, x.e, x.wo
    eff, rest = ef.im_text(ef.SZENENEFFEKT, s)
    if eff:
        if wo == "tempo":
            return False
        if not _motiv(re.sub(rf"{_ANF}|{_END}", " ", rest, flags=re.I)):
            e["effekt"].append((1 if wo == "anfang_tempo" else -1, eff[0]))
            return True
    a = auftrag.regeln(s)
    if a["stil"] or a["regie"] or a["filter"] or a["uebergang"] != "schnitt" or a["farbangleich"]:
        if a["regie"] and not a["stil"]:
            return "Eine Regie-Handschrift ändert den ganzen Schnitt, das geht nur in einem neuen Video.", "alles ruhiger", "im Kino-Look"
        e["stil"] = a["stil"] or e["stil"]
        e["filter"] += [] if a["stil"] else [(None, *x) for x in a["filter"]]
        e["angleichen"] = a["farbangleich"] or e.get("angleichen", False)
        if a["uebergang"] != "schnitt" and not a["stil"]:
            e["uebergang"] = (None, a["uebergang"])
        return True
    # --- "am Ende lieber die Flaschen"
    fest = [x for x in a["szenen"] if x["wo"] in ("anfang", "ende", "hoehepunkt")]
    if fest and a["schon"]:
        return "Ausblenden mache ich am Ende immer. Aus einem Bild kann ich nichts ausblenden.", f"am Ende {fest[-1]['suche']}", "Ende ruhiger"
    if fest and not a["unklar"]:
        for x in fest:
            e["szene_wo"].append((x["wo"], x["suche"]))
            if x.get("effekt") and x["wo"] != "hoehepunkt":
                e["effekt"].append((1 if x["wo"] == "anfang" else -1, x["effekt"]))
        e["filter"] += [(1 if wo == "anfang" else -1, n, v) for wo, n, v in a["stellen"]]       # "am Ende die Maschine in schwarzweiß"
        return True
