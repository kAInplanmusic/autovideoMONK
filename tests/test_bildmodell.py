"""Das echte Bildmodell mit echten Fotos. Läuft nur mit MONK_MIT_BILDMODELL=1, denn es lädt 750 MB. Auf GitHub nur von Hand gestartet.

Die Fotos bringt das Paket scikit-image mit, sie sind frei verwendbar.
"""
import json
import os
import re

import numpy as np
import pytest
from hilfen import ff, klick, plan_von
from PIL import Image

from monk import cli
from monk.sehen import Augen

pytestmark = pytest.mark.skipif(not os.environ.get("MONK_MIT_BILDMODELL"), reason="nur mit MONK_MIT_BILDMODELL=1")
FOTOS = {"chelsea": "eine Katze", "coffee": "eine Tasse Kaffee", "astronaut": "eine Frau", "rocket": "eine Rakete beim Start", "retina": "ein Auge"}


@pytest.fixture
def augen(monkeypatch):
    monkeypatch.delenv("MONK_OHNE_BILDMODELL")
    Augen.laden()
    return Augen()


def foto(name):
    data = pytest.importorskip("skimage.data")
    return Image.fromarray(getattr(data, name)()).convert("RGB")


def test_deutsche_worte_finden_das_richtige_foto(augen):
    namen = list(FOTOS)
    b = augen.bilder(np.stack([np.asarray(foto(n).resize((224, 224))) for n in namen]))
    naehe = augen.texte(list(FOTOS.values())) @ b.T
    assert [namen[i] for i in naehe.argmax(1)] == namen, naehe.round(3).tolist()


def test_ganzer_weg_findet_katze_und_meldet_den_elefanten(augen, tmp_path, capsys):
    o = tmp_path / "Dreh"
    o.mkdir()
    for n in ("chelsea", "coffee", "rocket"):
        foto(n).resize((640, 360)).save(tmp_path / f"{n}.png")
        ff("-loop", 1, "-i", tmp_path / f"{n}.png", "-t", 5, "-r", 25, "-vf", "crop=600:338:x='20+n/10':y=10,scale=640:360", "-pix_fmt", "yuv420p", o / f"{'abc'[('chelsea', 'coffee', 'rocket').index(n)]}.mp4")
    klick(o / "lied.wav", 20)
    assert cli.main(["mach", str(o), "8 Sekunden, am Anfang die Katze, am Ende der Kaffee", "--nur-plan"]) == 0
    p = plan_von(o)
    assert [p["plaetze"][i]["quelle"] for i in (0, -1)] == ["a.mp4", "b.mp4"], json.dumps(p["plaetze"])[:800]
    vorher = p["plaetze"]
    assert cli.main(["aendere", str(o), "keine Katze mehr", "--vorschau"]) in (0, 3)
    p = plan_von(o)
    assert not any(s["quelle"] == "a.mp4" for s in p["plaetze"]) and any(s["quelle"] == "a.mp4" for s in vorher)
    assert all(a["ab_s"] == b["ab_s"] for a, b in zip(vorher, p["plaetze"]) if a["quelle"] != "a.mp4")
    capsys.readouterr()
    cli.main(["mach", str(o), "8 Sekunden, am Anfang ein Elefant im Zoo", "--nur-plan"])
    t = capsys.readouterr()
    assert re.search("Hinweis:.*Elefant.*nicht sicher", t.out)
