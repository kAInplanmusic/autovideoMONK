"""Die Befehle in der README müssen wirklich gehen: Wer sie abtippt, darf keinen Fehler bekommen."""
import re
import shlex
from pathlib import Path

import pytest

from monk import cli

README = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
BEFEHLE = [z.strip() for block in re.findall(r"```bash\n(.*?)```", README, re.S) for z in block.splitlines() if re.match(r"\s*monk\s+\w", z)]


def test_die_liste_steht_ganz_oben():
    assert re.search(r"^## (.+)", README, re.M)[1] == "Alle wichtigen Befehle" and len(BEFEHLE) > 40


@pytest.mark.parametrize("zeile", sorted(set(BEFEHLE)))
def test_befehl_gibt_es(zeile):
    w = shlex.split(zeile, comments=True)[1:]
    try:
        assert cli.lies_befehl(w).befehl == w[0]
    except SystemExit:
        pytest.fail(f"geht nicht: {zeile}")
