"""Austausch mit Schnittprogrammen (OTIO für Resolve/Kdenlive, FCP7-XML für Premiere/Resolve)."""
import opentimelineio as otio

from . import MonkFehler

RT, TR = otio.opentime.RationalTime, otio.opentime.TimeRange


def exportiere(projekt, plan, clips):
    fps, dauer = plan["fps"], {c.name: c.info["dauer"] for c in clips}
    tl = otio.schema.Timeline(f"autovideoMONK v{plan['version']}")
    tl.metadata["monk"] = {"version": plan["version"]}

    def ref(rel, d):
        return otio.schema.ExternalReference((projekt.wurzel / rel).as_uri(), TR(RT(0, fps), RT(round(d * fps), fps)))
    v = otio.schema.Track(name="V1", kind="Video")
    for s in plan["plaetze"]:
        v.append(otio.schema.Clip(f"{s['nr']:03} {s['quelle']}", ref(s["quelle"], dauer[s["quelle"]]),
                                  TR(RT(round(s["ab_s"] * fps), fps), RT(s["bis"] - s["von"], fps)),
                                  metadata={"monk": {"grund": s["grund"], "stufe": s["stufe"]}}))
    tl.tracks.append(v)
    if plan["musik"].get("datei"):
        a = otio.schema.Track(name="Musik", kind="Audio")
        ab = round(plan["musik"]["ab_s"] * fps)
        a.append(otio.schema.Clip("Musik", ref(plan["musik"]["datei"], ab / fps + plan["bilder"] / fps + 1),
                                  TR(RT(ab, fps), RT(plan["bilder"], fps))))
        tl.tracks.append(a)
    ziele = [projekt.pfad("export", f"schnitt_v{plan['version']:03}.otio")]
    otio.adapters.write_to_file(tl, str(ziele[0]))
    x = ziele[0].with_suffix(".xml")
    otio.adapters.write_to_file(tl, str(x), adapter_name="fcp_xml")
    return ziele + [x]


def laengen(pfad, fps):
    """Szenenlängen der ersten Videospur in Bildern, als (start, laenge)."""
    try:
        tl = otio.adapters.read_from_file(str(pfad))
    except Exception as f:
        raise MonkFehler(f"Timeline nicht lesbar: {pfad} ({type(f).__name__})")
    spur = next((t for t in tl.tracks if t.kind == "Video" and len(t)), None)
    if spur is None:
        raise MonkFehler("Die Timeline enthält keine Videospur mit Clips.")
    aus, pos = [], 0
    for c in spur:
        if isinstance(c, otio.schema.Transition):
            continue
        n = round(c.duration().rescaled_to(fps).value)
        if isinstance(c, otio.schema.Clip):
            aus.append((pos, n))
        pos += n
    return aus
