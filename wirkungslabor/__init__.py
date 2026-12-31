"""Wirkungslabor: optionales Modul für Filmwirkung als Konstrukte, nicht als eine Zahl.

Kein Teil des Schnittsystems. monk bleibt unverändert. Dieses Paket misst nichts
von selbst und vergibt keine Gesamtnote. Es hält Experimente, Varianten,
pseudonyme Sitzungen und Messungen fest und rechnet deskriptiv aus: erst Mittel
innerhalb jeder Sitzung, dann Gruppierung nach Variante. Wiederholte Messpunkte
zählen nicht als unabhängige Probanden.

Alle Aussagen sind deskriptiv, solange sie nicht ausdrücklich als validiert oder
kausal gekennzeichnet sind. In der Alpha gibt es keine inferenzstatistischen
Modelle, keine Eye-Tracking- oder Physiologie-Adapter und keine Normdaten.

Das Mini-Webframework (rahmen.py) ist optional und lädt nur für
``monk-wirkung app``; Modelle, Ablage und Auswertung brauchen kein Web.
"""
__version__ = "0.1.0"

from .model import KONSTRUKTE, QUELLEN, DESIGNS

__all__ = ["KONSTRUKTE", "QUELLEN", "DESIGNS", "__version__"]
