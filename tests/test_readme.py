"""Die Befehle in der README müssen wirklich gehen: Wer sie abtippt, darf keinen Fehler bekommen."""
import re
import shlex
from pathlib import Path

import pytest

from monk import cli

WURZEL = Path(__file__).parent.parent
README, HANDBUCH = ((WURZEL / n).read_text(encoding="utf-8") for n in ("README.md", "HANDBUCH.md"))
BEFEHLE = [z.strip() for block in re.findall(r"```bash\n(.*?)```", README + HANDBUCH, re.S) for z in block.splitlines() if re.match(r"\s*monk\s+\w", z)]


def test_die_liste_steht_ganz_oben():
    assert re.search(r"^## (.+)", README, re.M)[1] == "Alle wichtigen Befehle" and len(BEFEHLE) > 40


@pytest.mark.parametrize("zeile", sorted(set(BEFEHLE)))
def test_befehl_gibt_es(zeile):
    w = shlex.split(zeile, comments=True)[1:]
    try:
        assert cli.lies_befehl(w).befehl == w[0]
    except SystemExit:
        pytest.fail(f"geht nicht: {zeile}")


def test_die_readme_bleibt_kurz_und_verweist_richtig():
    """Einzelheiten gehören ins Handbuch. Jeder Verweis muss ein Ziel haben."""
    assert len(README.split()) < 1700
    anker = lambda t: {re.sub(r"[^\w\- ]", "", x.lower()).replace(" ", "-") for x in re.findall(r"^#+ (.+)", t, re.M)}
    for text in (README, HANDBUCH):
        for ziel in re.findall(r"\]\((?!https?:)([^)]+)\)", text):
            datei, _, stelle = ziel.partition("#")
            assert not datei or (WURZEL / datei).exists(), ziel
            if stelle:
                assert stelle in anker((WURZEL / datei).read_text(encoding="utf-8") if datei else text), ziel


def test_ein_wort_fuer_eine_sache():
    """Fassung heißt überall Fassung, Look überall Look. Die alten Schalter gehen weiter."""
    for befehl in (["render", "o"], ["aendere", "o", "x"], ["warum", "o"], ["looks", "o"], ["untertitel", "o"], ["bewerte", "o", "4"], ["archiv", "o", "z"], ["blick", "o"], ["messbild", "o"], ["lerne", "o", "t"]):
        assert cli.lies_befehl([*befehl, "--fassung", "2"]).version == cli.lies_befehl([*befehl, "--version", "2"]).version == 2
    assert cli.lies_befehl(["mach", "o", "x", "--look", "vhs"]).stil == cli.lies_befehl(["mach", "o", "x", "--stil", "vhs"]).stil == "vhs"
    assert "--stil" not in README + HANDBUCH and not re.search(r"monk \w+ [^`\n]*--version", README + HANDBUCH)
