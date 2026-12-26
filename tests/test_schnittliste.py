"""EDL: die Schnittliste, die jedes Schnittprogramm liest."""
import opentimelineio as otio
from hilfen import plan_von

from monk import cli


def test_edl_passt_zum_plan(ordner):
    cli.main(["mach", str(ordner), "8 Sekunden", "--vorschau"])
    p = plan_von(ordner)
    f = next((ordner / "autovideomonk" / "export").glob("*.edl"))
    t = otio.adapters.read_from_file(str(f), rate=p["fps"])
    clips = [c for c in t.tracks[0] if isinstance(c, otio.schema.Clip)]
    assert [c.name for c in clips] == [s["quelle"].rsplit("/", 1)[-1] for s in p["plaetze"]]          # Schnittprogramme suchen nach dem Dateinamen ohne Ordner
    assert [round(c.source_range.duration.value) for c in clips] == [s["bis"] - s["von"] for s in p["plaetze"]]
    assert [round(c.source_range.start_time.value) for c in clips] == [round(s["ab_s"] * p["fps"]) for s in p["plaetze"]]
