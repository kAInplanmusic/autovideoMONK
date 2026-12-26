"""Austausch mit Schnittprogrammen (OTIO für Resolve/Kdenlive, FCP7-XML für Premiere/Resolve, EDL für alles andere)."""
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
    return ziele + [x, _edl(ziele[0].with_suffix(".edl"), plan)]


def _edl(ziel, plan):
    """EDL (CMX 3600), die Schnittliste, die wirklich jedes Programm liest. Nur Bild und harte Schnitte, mehr kennt das Format nicht."""
    fps = plan["fps"]
    tc = lambda n: ":".join(f"{x:02}" for x in (n // fps // 3600, n // fps // 60 % 60, n // fps % 60, n % fps))
    # Bei 50 und 60 Bildern reicht die Zählung im Format trotzdem: zwei Stellen, 00 bis 59
    z = [f"TITLE: autovideoMONK v{plan['version']}", "FCM: NON-DROP FRAME", ""]
    for i, s in enumerate(plan["plaetze"], 1):
        ab, n = round(s["ab_s"] * fps), s["bis"] - s["von"]
        name = s["quelle"].replace("\n", " ")
        z += [f"{i:03}  AX       V     C        {tc(ab)} {tc(ab + n)} {tc(s['von'])} {tc(s['bis'])}", f"* FROM CLIP NAME: {name}", ""]
    ziel.write_text("\n".join(z), encoding="utf-8")
    return ziel


def laengen(pfad, fps):
    """Szenenlängen der ersten Videospur in Bildern, als (start, laenge)."""
    try:
        tl = otio.adapters.read_from_file(str(pfad), **({"rate": fps} if str(pfad).lower().endswith(".edl") else {}))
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
