"""Datenmodelle: Experimente, Varianten, pseudonyme Sitzungen und Messungen.

Konstrukte sind operationalisiert und zeitabhängig. „Spannung“ ist ein Muster
über die Zeit, kein einzelner Score. Es gibt keine Gesamtnote und keinen
einzelnen Gefühlswert. Jede Messung nennt Konstrukt, Wert, Quelle und
optional Zeit in Sekunden.
"""
import math
import re
from dataclasses import dataclass, field

KONSTRUKTE = (
    "orientation",
    "anticipation",
    "attention",
    "arousal",
    "valence",
    "dominance",
    "comprehension",
    "engagement",
    "credibility",
    "retention",
)

KONSTRUKT_BESCHREIBUNG = {
    "orientation": "Orientierung: Wo schaue ich zuerst hin, wie schnell finde ich mich zurecht?",
    "anticipation": "Antizipation: Erwartung, was als Nächstes kommt.",
    "attention": "Aufmerksamkeit: Wie lange und wie konzentriert schaue ich?",
    "arousal": "Erregung: Aktivierung, nicht direkt Freude oder Traurigkeit.",
    "valence": "Valenz: Angenehm oder unangenehm.",
    "dominance": "Dominanz: Gefühl von Kontrolle oder Ausgeliefertsein.",
    "comprehension": "Verstehen: Habe ich die Szene oder den Zusammenhang verstanden?",
    "engagement": "Bindung: Anteilnahme, Narrative Transportation.",
    "credibility": "Glaubwürdigkeit: Wirkt das Gezeigte glaubwürdig?",
    "retention": "Erinnerung: Was bleibt später abrufbar?",
}

QUELLEN = (
    "selbstauskunft",
    "artefakt",
    "verhalten",
    "wahrnehmung",
    "physiologie",
    "beobachtung",
)

QUELLEN_BESCHREIBUNG = {
    "selbstauskunft": "Selbstauskunft: SAM, Skalen, freie Antwort.",
    "artefakt": "Artefakt: Schnittdichte, Shot-Längen, Bild, Ton, Informationsdichte.",
    "verhalten": "Verhalten: Viewtime, Completion, Drop-off, Rewatch, Sharing, Retrieval.",
    "wahrnehmung": "Wahrnehmung: Eye-Tracking, Blickführung (Adapter in Alpha noch nicht).",
    "physiologie": "Physiologie: EDA, HRV/Puls (Adapter in Alpha noch nicht). Misst Erregung/Regulation.",
    "beobachtung": "Beobachtung: Protokollierte Beobachtung, Inter-Rater.",
}

DESIGNS = ("between", "within")

_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def pruefe_id(wert, was="ID"):
    if not isinstance(wert, str) or not _ID.match(wert):
        raise ValueError(f"{was} muss 1 bis 64 Zeichen aus Buchstaben, Ziffern, - und _ bestehen: {wert!r}")
    return wert


def pruefe_konstrukt(wert):
    if wert not in KONSTRUKTE:
        raise ValueError(f"Unbekanntes Konstrukt: {wert!r}. Erlaubt: {', '.join(KONSTRUKTE)}")
    return wert


def pruefe_quelle(wert):
    if wert not in QUELLEN:
        raise ValueError(f"Unbekannte Quelle: {wert!r}. Erlaubt: {', '.join(QUELLEN)}")
    return wert


def pruefe_wert(wert):
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        raise ValueError(f"Messwert muss eine Zahl sein: {wert!r}")
    if not math.isfinite(float(wert)):
        raise ValueError(f"Messwert muss endlich sein: {wert!r}")
    return float(wert)


def pruefe_seed(wert):
    if isinstance(wert, bool) or not isinstance(wert, int):
        raise ValueError(f"Seed muss eine ganze Zahl sein: {wert!r}")
    return wert


def pruefe_design(wert):
    if wert not in DESIGNS:
        raise ValueError(f"Design muss 'between' oder 'within' sein: {wert!r}")
    return wert


@dataclass
class Messung:
    konstrukt: str
    wert: float
    quelle: str = "selbstauskunft"
    zeit_s: float | None = None
    notiz: str = ""

    def __post_init__(self):
        pruefe_konstrukt(self.konstrukt)
        pruefe_quelle(self.quelle)
        self.wert = pruefe_wert(self.wert)
        if self.zeit_s is not None:
            if isinstance(self.zeit_s, bool) or not isinstance(self.zeit_s, (int, float)) or not math.isfinite(float(self.zeit_s)) or float(self.zeit_s) < 0:
                raise ValueError(f"zeit_s muss eine nicht-negative Zahl sein: {self.zeit_s!r}")
            self.zeit_s = float(self.zeit_s)
        if not isinstance(self.notiz, str):
            raise ValueError("notiz muss Text sein")

    def to_dict(self):
        return {"konstrukt": self.konstrukt, "wert": self.wert, "quelle": self.quelle, "zeit_s": self.zeit_s, "notiz": self.notiz}

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict):
            raise ValueError(f"Messung hat das falsche Format: {d!r}")
        return cls(konstrukt=d.get("konstrukt"), wert=d.get("wert"), quelle=d.get("quelle", "selbstauskunft"), zeit_s=d.get("zeit_s"), notiz=d.get("notiz", ""))


@dataclass
class Variante:
    id: str
    name: str
    beschreibung: str = ""
    plan_pfad: str | None = None
    bericht_pfad: str | None = None
    artefakt: dict = field(default_factory=dict)

    def __post_init__(self):
        pruefe_id(self.id, "Varianten-ID")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Varianten-Name fehlt")
        if not isinstance(self.beschreibung, str):
            raise ValueError("Beschreibung muss Text sein")
        if not isinstance(self.artefakt, dict):
            raise ValueError("Artefaktmerkmale müssen ein Wörterbuch sein")

    def to_dict(self):
        return {"id": self.id, "name": self.name, "beschreibung": self.beschreibung, "plan_pfad": self.plan_pfad, "bericht_pfad": self.bericht_pfad, "artefakt": self.artefakt}

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict):
            raise ValueError(f"Variante hat das falsche Format: {d!r}")
        return cls(id=d.get("id"), name=d.get("name"), beschreibung=d.get("beschreibung", ""), plan_pfad=d.get("plan_pfad"), bericht_pfad=d.get("bericht_pfad"), artefakt=d.get("artefakt") or {})


@dataclass
class Experiment:
    id: str
    titel: str
    hypothese: str = ""
    design: str = "between"
    seed: int = 42
    varianten: list = field(default_factory=list)
    erstellt: str = ""
    protokoll: dict = field(default_factory=dict)

    def __post_init__(self):
        pruefe_id(self.id, "Experiment-ID")
        if not isinstance(self.titel, str) or not self.titel.strip():
            raise ValueError("Titel fehlt")
        if not isinstance(self.hypothese, str):
            raise ValueError("Hypothese muss Text sein")
        pruefe_design(self.design)
        pruefe_seed(self.seed)
        if not isinstance(self.varianten, list):
            raise ValueError("Varianten müssen eine Liste sein")
        if not isinstance(self.protokoll, dict):
            raise ValueError("Protokoll muss ein Wörterbuch sein")
        gesehen = set()
        for v in self.varianten:
            if not isinstance(v, Variante):
                raise ValueError("Varianten müssen Variante-Objekte sein")
            if v.id in gesehen:
                raise ValueError(f"Variante doppelt: {v.id}")
            gesehen.add(v.id)

    def variante(self, variante_id):
        for v in self.varianten:
            if v.id == variante_id:
                return v
        raise ValueError(f"Variante gibt es nicht: {variante_id}")

    def to_dict(self):
        return {"id": self.id, "titel": self.titel, "hypothese": self.hypothese, "design": self.design, "seed": self.seed, "erstellt": self.erstellt,
                "varianten": [v.to_dict() for v in self.varianten], "protokoll": self.protokoll}

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict):
            raise ValueError(f"Experiment hat das falsche Format: {d!r}")
        return cls(id=d.get("id"), titel=d.get("titel"), hypothese=d.get("hypothese", ""), design=d.get("design", "between"), seed=d.get("seed", 42),
                   varianten=[Variante.from_dict(x) for x in (d.get("varianten") or [])], erstellt=d.get("erstellt", ""), protokoll=d.get("protokoll") or {})


@dataclass
class Sitzung:
    id: str
    experiment_id: str
    variante_id: str | None = None
    messungen: list = field(default_factory=list)
    zeit: str = ""
    zuordnung: dict = field(default_factory=dict)
    notiz: str = ""

    def __post_init__(self):
        pruefe_id(self.id, "Sitzungs-ID")
        pruefe_id(self.experiment_id, "Experiment-ID")
        if self.variante_id is not None:
            pruefe_id(self.variante_id, "Varianten-ID")
        if not isinstance(self.messungen, list):
            raise ValueError("Messungen müssen eine Liste sein")
        for m in self.messungen:
            if not isinstance(m, Messung):
                raise ValueError("Messungen müssen Messung-Objekte sein")
        if not isinstance(self.zuordnung, dict):
            raise ValueError("Zuordnung muss ein Wörterbuch sein")
        if not isinstance(self.notiz, str):
            raise ValueError("Notiz muss Text sein")

    def to_dict(self):
        return {"id": self.id, "experiment_id": self.experiment_id, "variante_id": self.variante_id, "zeit": self.zeit, "notiz": self.notiz,
                "zuordnung": self.zuordnung, "messungen": [m.to_dict() for m in self.messungen]}

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict):
            raise ValueError(f"Sitzung hat das falsche Format: {d!r}")
        return cls(id=d.get("id"), experiment_id=d.get("experiment_id"), variante_id=d.get("variante_id"), zeit=d.get("zeit", ""), notiz=d.get("notiz", ""),
                   zuordnung=d.get("zuordnung") or {}, messungen=[Messung.from_dict(x) for x in (d.get("messungen") or [])])
