"""Bildfilter, Übergänge, Szeneneffekte und Stile. Jeder Eintrag hier ist ausführbar, siehe tests."""
from pathlib import Path
import re

from . import MonkFehler
from .ff import filter_da


def _k(v, a, b):
    """Stärke 0..1 auf den Bereich a..b abbilden"""
    return round(a + (b - a) * v, 4)


def _wert(k):
    """Kurvenpunkt aus 'dunkel/hell'-Paaren"""
    return "/".join(str(round(min(1, max(0, x)), 3)) for x in k)


def _film(r, g, b, satt=1.0):
    """Eigene Farbkurven je Kanal: Punkte bei 0, .25, .5, .75 und 1. Stärke v blendet von unverändert zur Kurve."""
    def kette(v):
        k = [" ".join(f"{x}/{round(min(1, max(0, x + v * (y - x))), 3)}" for x, y in zip((0, .25, .5, .75, 1), c)) for c in (r, g, b)]
        return "curves=r='{}':g='{}':b='{}',hue=s={}".format(*k, _k(v, 1, satt))
    return kette


def _grau(r, g, b):
    return "colorchannelmixer=" + ":".join(f"{z}r={r}:{z}g={g}:{z}b={b}" for z in "rgb")


# Name: (Suchwörter, Kette aus Stärke v). {i} wird durch eine laufende Nummer ersetzt, damit Marken eindeutig bleiben.
FILTER = {
    "kurven": (["rgb curves", "kurven", "s-kurve"], lambda v: f"curves=master='0/0 {_wert((0.25, 0.25 - 0.12 * v))} {_wert((0.75, 0.75 + 0.12 * v))} 1/1'"),
    "farbbalance": (["color balance", "farbbalance"], lambda v: f"colorbalance=rm={_k(v, 0, 0.2)}:bm={_k(v, 0, -0.16)}"),
    "saettigung": (["hue/saturation", "farbton/sättigung", "sättigung", "satte farben", "bunter"], lambda v: f"hue=s={_k(v, 1, 1.9)}"),
    "entsaettigt": (["entsättigt", "blasse farben"], lambda v: f"hue=s={_k(v, 1, 0.15)}"),
    "dynamik": (["vibrance", "dynamik der farben", "lebendige farben"], lambda v: f"vibrance=intensity={_k(v, 0, 0.9)}"),
    "belichtung": (["exposure", "gamma", "exposure/gamma", "belichtung", "heller"], lambda v: f"eq=gamma={_k(v, 1, 1.6)}"),
    "dunkler": (["dunkler"], lambda v: f"eq=gamma={_k(v, 1, 0.6)}"),
    "kontrast": (["brightness/contrast", "kontrast", "mehr kontrast"], lambda v: f"eq=contrast={_k(v, 1, 1.5)}"),
    "tonwerte": (["levels", "tonwerte", "tonwertkorrektur"], lambda v: "colorlevels=" + ":".join(f"{c}imin={_k(v, 0, 0.09)}:{c}imax={_k(v, 1, 0.88)}" for c in "rgb")),
    "schatten_lichter": (
        ["shadows/highlights", "schatten/lichter", "schatten aufhellen"],
        lambda v: f"curves=master='0/0 {_wert((0.2, 0.2 + 0.13 * v))} {_wert((0.8, 0.8 - 0.08 * v))} 1/1'",
    ),
    "schwarzweiss": (["black & white", "black and white", "schwarzweiß", "schwarz-weiß", "schwarz weiß", "s/w"], lambda v: "hue=s=0"),
    "sepia": (
        ["sepia", "sepia/tint", "tint"],
        lambda v: (
            "colorchannelmixer="
            + ":".join(
                f"{n}={_k(v, a, b)}"
                for n, a, b in (
                    ("rr", 1, 0.393),
                    ("rg", 0, 0.769),
                    ("rb", 0, 0.189),
                    ("gr", 0, 0.349),
                    ("gg", 1, 0.686),
                    ("gb", 0, 0.168),
                    ("br", 0, 0.272),
                    ("bg", 0, 0.534),
                    ("bb", 1, 0.131),
                )
            )
        ),
    ),
    "bleichbad": (["bleach bypass", "bleichbad", "bleach"], lambda v: f"hue=s={_k(v, 1, 0.35)},eq=contrast={_k(v, 1, 1.45)}"),
    "crossprocess": (
        ["cross-process", "cross process", "crossentwicklung"],
        lambda v: (
            f"curves=r='0/0 {_wert((0.3, 0.3 - 0.1 * v))} {_wert((0.7, 0.7 + 0.13 * v))} 1/1':g='0/0 {_wert((0.7, 0.7 + 0.08 * v))} 1/1':b='0/{round(0.16 * v, 3)} 1/{round(1 - 0.18 * v, 3)}'"
        ),
    ),
    "korn": (["film grain", "filmkorn", "korn", "körnung"], lambda v: f"noise=alls={round(_k(v, 2, 34))}:allf=t+u"),
    "vignette": (["vignette"], lambda v: f"vignette=angle={_k(v, 0.25, 1.15)}"),
    "gluehen": (
        ["soft glow", "glow", "glühen", "weiches licht"],
        lambda v: (
            f"format=gbrp,split=2[g{{i}}a][g{{i}}b];[g{{i}}b]gblur=sigma=18[g{{i}}c];[g{{i}}a][g{{i}}c]blend=all_mode=screen:all_opacity={_k(v, 0.1, 0.75)},format=yuv420p"
        ),
    ),
    "unschaerfe": (["gaussian blur", "unschärfe", "weichzeichner"], lambda v: f"gblur=sigma={_k(v, 0.5, 14)}"),
    "bewegungsunschaerfe": (["directional blur", "bewegungsunschärfe", "gerichtete unschärfe"], lambda v: f"dblur=angle=0:radius={_k(v, 2, 40)}"),
    "schaerfe": (["sharpen", "unsharp mask", "sharpen/unsharp mask", "schärfen", "nachschärfen", "schärfer"], lambda v: f"unsharp=5:5:{_k(v, 0.2, 1.8)}:5:5:0"),
    "entrauschen": (["noise reduction", "entrauschen", "rauschen entfernen"], lambda v: f"hqdn3d={_k(v, 1, 9)}:{_k(v, 1, 7)}:{_k(v, 2, 12)}:{_k(v, 2, 9)}"),
    "farbsaum": (
        ["chromatic aberration", "chromatische aberration", "farbsaum", "rgb-versatz"],
        lambda v: f"rgbashift=rh={-round(_k(v, 1, 11))}:bh={round(_k(v, 1, 11))}",
    ),
    "objektiv": (["lens distortion", "linsenverzerrung"], lambda v: f"lenscorrection=k1={_k(v, 0, -0.32)}:k2=0:i=bilinear"),
    "entflackern": (["deflicker", "entflackern", "flackern entfernen"], lambda v: f"deflicker=size={round(_k(v, 3, 15))}:mode=pm"),
    "dunst_weg": (
        ["dehaze", "dunst entfernen", "nebel entfernen"],
        lambda v: "colorlevels=" + ":".join(f"{c}imin={_k(v, 0, 0.14)}" for c in "rgb") + f",unsharp=13:13:{_k(v, 0.1, 0.8)}:5:5:0,vibrance=intensity={_k(v, 0, 0.35)}",
    ),
    "duoton": (
        ["duotone", "duotone/gradient map", "gradient map", "duoton", "verlaufsumsetzung"],
        lambda v: "hue=s=0,format=gbrp,curves=r='0/0.1 0.5/0.75 1/1':g='0/0.05 0.5/0.25 1/0.87':b='0/0.35 0.5/0.45 1/0.55',format=yuv420p",
    ),
    # Filmmaterial und Kameras, angenähert mit eigenen Kurven
    "film_portraet": (
        ["porträtkurve", "warmes negativ"],
        _film((0.045, 0.27, 0.545, 0.785, 0.97), (0.04, 0.26, 0.515, 0.76, 0.965), (0.05, 0.25, 0.475, 0.715, 0.93), 0.92),
    ),
    "film_dia": (["diakurve"], _film((0, 0.18, 0.515, 0.83, 1), (0, 0.18, 0.505, 0.82, 0.995), (0.01, 0.2, 0.515, 0.82, 0.99), 1.22)),
    "film_tag": (["tageslichtkurve"], _film((0.015, 0.225, 0.51, 0.775, 0.97), (0.03, 0.245, 0.505, 0.76, 0.965), (0.065, 0.275, 0.49, 0.725, 0.925), 0.93)),
    "film_kunstlicht": (["kunstlichtkurve"], _film((0, 0.2, 0.45, 0.73, 0.975), (0.025, 0.25, 0.5, 0.76, 0.975), (0.085, 0.325, 0.56, 0.8, 0.99), 0.95)),
    "film_sw": (["schwarzweißkurve"], _film(*[(0.035, 0.17, 0.5, 0.82, 0.97)] * 3)),
    "film_digicam": (["digicamkurve"], _film((0, 0.225, 0.535, 0.855, 1), (0, 0.23, 0.535, 0.85, 1), (0, 0.24, 0.55, 0.865, 1), 1.28)),
    "film_video": (["videokurve"], _film((0.07, 0.29, 0.535, 0.8, 1), (0.075, 0.3, 0.545, 0.805, 1), (0.085, 0.29, 0.52, 0.77, 0.97), 1.12)),
    "film_16": (["16er kurve"], _film((0.05, 0.265, 0.545, 0.79, 0.97), (0.055, 0.265, 0.515, 0.755, 0.945), (0.045, 0.215, 0.43, 0.66, 0.855), 0.9)),
    "film_sofort": (["sofortbildkurve"], _film((0.065, 0.265, 0.53, 0.785, 0.975), (0.125, 0.32, 0.545, 0.775, 0.95), (0.17, 0.345, 0.525, 0.72, 0.86), 0.8)),
    "lichthof": (
        ["halation", "lichthof"],
        lambda v: (
            f"format=gbrp,split=2[h{{i}}a][h{{i}}b];[h{{i}}b]curves=r='0/0 0.75/0 1/1':g='0/0 0.82/0 1/0.3':b='0/0 0.9/0 1/0.08',"
            f"gblur=sigma=14[h{{i}}c];[h{{i}}a][h{{i}}c]blend=all_mode=screen:all_opacity={_k(v, 0.2, 1)},format=yuv420p"
        ),
    ),
    "grobkorn": (
        ["grobes korn", "grobkorn"],
        lambda v: (
            f"split=2[k{{i}}a][k{{i}}b];[k{{i}}b]lutyuv=y=128:u=128:v=128,noise=c0s={round(_k(v, 6, 60))}:c0f=t+u,gblur=sigma=0.7:planes=1[k{{i}}c];"
            f"[k{{i}}a][k{{i}}c]blend=all_mode=grainmerge,format=yuv420p"
        ),
    ),
    "farbverlaufen": (
        ["farbbluten", "farben verlaufen"],
        lambda v: f"gblur=sigma={_k(v, 1, 8)}:planes=6,gblur=sigma={_k(v, 0.2, 1.6)}:planes=1,chromashift=cbh={round(_k(v, 1, 6))}:crh={round(_k(v, 1, 4))}",
    ),
    # Schwarz-Weiß wie mit einem Farbfilter vor dem Objektiv
    "sw_rot": (["rotfilter", "schwarzweiß mit rotfilter", "red filter"], lambda v: _grau(.85, .25, -.1) + f",eq=contrast={_k(v, 1, 1.35)}"),
    "sw_weich": (["soft black and white", "weiche graustufen"], lambda v: _grau(.35, .5, .15) + f",curves=master='0/{round(.09 * v, 3)} 0.5/{round(.5 + .05 * v, 3)} 1/{round(1 - .06 * v, 3)}'"),
    "sw_hart": (["hard black and white", "harte graustufen"], lambda v: _grau(.4, .45, .15) + f",curves=master='0/0 0.25/{round(.25 - .17 * v, 3)} 0.75/{round(.75 + .15 * v, 3)} 1/1'"),
    "nur_rot": (["nur rot bleibt", "alles grau nur rot", "nur rot farbig", "only red in color"], lambda v: f"colorhold=color=0xD02020:similarity={_k(v, .3, .2)}:blend=0.08"),
    "nur_blau": (["nur blau bleibt", "alles grau nur blau", "nur blau farbig"], lambda v: f"colorhold=color=0x2050D0:similarity={_k(v, .3, .2)}:blend=0.08"),
    "negativ": (["negativ-effekt", "farben umkehren", "farben umgekehrt", "invert colors"], lambda v: "negate"),
    "skizze": (["skizzeneffekt", "zeichnungseffekt", "comic-effekt", "pencil sketch effect"],
               lambda v: f"edgedetect=low={_k(v, .3, .04)}:high={_k(v, .7, .1)}:mode=colormix,format=yuv420p"),
    "spiegel": (["spiegeleffekt", "gespiegelte hälfte", "mirror effect"],
                lambda v: "split=2[s{i}a][s{i}b];[s{i}b]crop=iw/2:ih:0:0,hflip[s{i}c];[s{i}a][s{i}c]overlay=W-w:0,format=yuv420p"),
    "nacht": (["tag als nacht", "amerikanische nacht", "day for night"],
                 lambda v: f"eq=gamma={_k(v, 1, .55)}:saturation={_k(v, 1, .5)},colorbalance=rm={_k(v, 0, -.18)}:bm={_k(v, 0, .22)}:bh={_k(v, 0, .12)}"),
    "neon": (["neonfarben"],
                 lambda v: f"eq=contrast={_k(v, 1, 1.3)}:saturation={_k(v, 1, 1.6)},colorbalance=rs={_k(v, 0, .1)}:bs={_k(v, 0, .3)}:rh={_k(v, 0, .18)}:gh={_k(v, 0, -.12)}:bh={_k(v, 0, .18)}"),
    "dreifarben": (["technicolorfarben"], _film((0, .2, .55, .86, 1), (0, .21, .51, .8, 1), (0, .2, .47, .77, .97), 1.45)),
    # Bausteine für Stile
    "kino": (
        ["teal and orange", "teal & orange", "kinofarben"],
        lambda v: f"colorbalance=rs={_k(v, 0, -0.22)}:bs={_k(v, 0, 0.2)}:rh={_k(v, 0, 0.2)}:bh={_k(v, 0, -0.2)}",
    ),
    "warm": (["warm", "wärmer", "warme farben"], lambda v: f"colorbalance=rm={_k(v, 0, 0.17)}:gm={_k(v, 0, 0.03)}:bm={_k(v, 0, -0.2)}"),
    "kuehl": (["kühler", "kalte farben", "kühle farben"], lambda v: f"colorbalance=rm={_k(v, 0, -0.17)}:bm={_k(v, 0, 0.2)}"),
    "verblasst": (["verblasst", "faded"], lambda v: f"curves=master='0/{round(0.16 * v, 3)} 1/{round(1 - 0.1 * v, 3)}',hue=s={_k(v, 1, 0.7)}"),
}

# Name: (Suchwörter, Dauer in s, xfade-Übergang, Rückfall für ältere FFmpeg-Versionen)
UEBERGANG = {
    "weich": (["cross dissolve", "weiche blende", "überblendung", "überblendungen", "kreuzblende"], .4, "fade", None),
    "schwarz": (["dip to black", "schwarzblende", "schwarzblenden", "über schwarz"], .6, "fadeblack", None),
    "weiss": (["dip to white", "weißblende", "weißblenden", "über weiß"], .6, "fadewhite", None),
    "farbe": (["dip to color", "farbblende"], .6, None, None),
    "wischen": (["wipe", "wischblende", "wischblenden"], .5, "wipeleft", None),
    "uhr": (["clock wipe", "uhrblende"], .6, "radial", None),
    "iris": (["iris wipe", "irisblende", "kreisblende"], .5, "circleopen", None),
    "tor": (["barn door wipe", "torblende"], .5, "vertopen", None),
    "schieben": (["push"], .4, "slideleft", None),
    "gleiten": (["slide"], .4, "coverleft", "slideleft"),
    "rollen": (["roll"], .45, "slideup", None),
    "klappen": (["flip"], .4, "squeezeh", None),
    "zoom": (["zoom transition", "zoom-übergang", "zoom-übergänge"], .45, "zoomin", "circleopen"),
    "reissschwenk": (["whip-pan transition", "whip-pan-cut", "whip-pan", "whip pan", "reißschwenk", "reißschwenks"], .28, "slideleft", None),
    "reisszoom": (["whip-zoom transition", "whip-zoom", "reißzoom"], .32, "zoomin", "circleopen"),
    "drehen": (["spin transition", "dreh-übergang", "dreh-übergänge"], .4, "fade", None),
    "stoerung": (["glitch transition", "glitch", "glitch-übergang", "glitch-übergänge", "bildstörung"], .3, "hlslice", None),
    "lichteinfall": (["light leak", "light leaks", "lichteinfall"], .7, "fade", None),
    "filmbrand": (["film burn", "filmbrand"], .7, "fadewhite", None),
    "blitz": (["flash transition", "blitz-übergang", "blitz-übergänge", "blitzübergänge"], .2, "fadewhite", None),
    "luma": (["luma wipe", "luma-blende"], .5, "custom", None),
    "verlauf": (["gradient wipe", "verlaufsblende"], .5, "smoothleft", None),
    "aufloesen": (["dissolve-übergang", "krümelblende", "körnige blende"], .5, "dissolve", None),
    "pixel": (["pixel-übergang", "pixelblende", "pixel transition"], .4, "pixelize", "fade"),
    "verwischen": (["unschärfe-übergang", "verwischte blende", "blur transition"], .4, "hblur", "fade"),
    "diagonal": (["diagonalblende", "schräge blende", "diagonal wipe"], .5, "diagtl", None),
    # selbst gerechnet, siehe EIGENE
    "jalousie": (["jalousieblende", "jalousie-übergang", "venetian blinds"], .5, "custom", None),
    "kacheln": (["kachelblende", "kachel-übergang", "schachbrettblende", "checkerboard wipe"], .5, "custom", None),
    "welle": (["wellenblende", "wellen-übergang", "wave transition"], .5, "custom", None),
    "herz": (["herzblende", "herz-übergang", "heart transition"], .6, "custom", None),
    "tinte": (["tintenblende", "tinten-übergang", "tintenklecks-übergang", "ink transition"], .7, "custom", None),
}

# Name: (Suchwörter, Quellbedarf als Vielfaches der Szenenlänge)
SZENENEFFEKT = {
    "zeitlupe": (["zeitlupe", "slow motion", "slowmotion", "slow-mo", "slowmo"], .5),       # höchstens, siehe bedarf()
    "zeitraffer": (["zeitraffer", "timelapse", "time-lapse"], 4.0),
    "rampe": (["speed ramp", "speed ramps", "speedramp", "tempo-rampe", "tempo-rampen", "time remap"], 1.15),
    "rueckwaerts": (["reverse clip", "rückwärts"], 1.0),
    "standbild": (["freeze frame", "standbild", "eingefroren"], .12),
    "haltebild": (["frame hold", "bild anhalten", "haltebild"], .6),
    "blitz": (["flash frame", "blitzbild"], 1.0),
}

# Name: (Suchwörter, eindeutig?, Einstellungen). Nicht eindeutige Wörter zählen nur mit "Stil"/"Look" oder per Schalter.
STIL = {
    "cinematic": (["cinematic", "kino", "filmisch", "film"], False, dict(filter=[("kino", .45), ("kontrast", .3)], balken=2.39, tempo=.75)),
    "doku": (["documentary", "doku", "dokumentarisch", "dokumentation", "reportage"], False, dict(tempo=.7, originalton=True, farbangleich=True)),
    "firma": (["corporate", "firmenvideo", "business", "imagefilm"], False, dict(filter=[("belichtung", .12), ("dynamik", .2)], tempo=.8, uebergang="weich", farbangleich=True)),
    "werbung": (["commercial", "werbung", "werbe"], False, dict(filter=[("dynamik", .45), ("schaerfe", .25), ("kontrast", .25)], tempo=1.25)),
    "musikvideo": (["music video", "musikvideo"], False, dict(filter=[("kontrast", .35), ("dynamik", .3)], tempo=1.25)),
    "vlog": (["vlog"], True, dict(filter=[("dynamik", .3), ("belichtung", .1)], tempo=1.1, originalton=True)),
    "reise": (["travel", "reise", "urlaub"], False, dict(filter=[("dynamik", .5), ("warm", .3)], tempo=1.1, uebergang="reissschwenk", farbangleich=True)),
    "lifestyle": (["lifestyle"], True, dict(filter=[("warm", .3), ("gluehen", .15)], tempo=.85, uebergang="weich")),
    "mode": (["fashion", "mode"], False, dict(filter=[("bleichbad", .3), ("kontrast", .2)], tempo=1.3, uebergang="blitz")),
    "produkt": (["product", "produkt", "produktvideo"], False, dict(filter=[("schaerfe", .35), ("kontrast", .2)], tempo=.65, uebergang="weich", farbangleich=True)),
    "event": (["event", "veranstaltung"], False, dict(filter=[("dynamik", .4), ("kontrast", .2)], tempo=1.2)),
    "hochzeit": (["wedding", "hochzeit"], False, dict(filter=[("warm", .35), ("gluehen", .3)], tempo=.55, uebergang="weich", farbangleich=True)),
    "sport": (["sports", "sport"], False, dict(filter=[("kontrast", .4), ("schaerfe", .3)], tempo=1.45, effekt="rampe")),
    "action": (["action"], False, dict(filter=[("kino", .5), ("kontrast", .5)], balken=2.39, tempo=1.6)),
    "horror": (["horror"], True, dict(filter=[("entsaettigt", .55), ("kuehl", .4), ("dunkler", .35), ("vignette", .75), ("korn", .4)], tempo=.65, uebergang="schwarz")),
    "traurig": (["traurige stimmung", "melancholische stimmung"], False,
                dict(filter=[("entsaettigt", .45), ("kuehl", .3), ("vignette", .25)], tempo=.6, uebergang="weich")),
    "duester": (["düstere stimmung", "bedrückende stimmung"], False,
                dict(filter=[("entsaettigt", .5), ("kuehl", .4), ("dunkler", .1), ("vignette", .4)], tempo=.65, uebergang="schwarz")),
    "noir": (["film noir", "noir"], True, dict(filter=[("schwarzweiss", 1), ("kontrast", .8), ("vignette", .6), ("korn", .35)], tempo=.6, uebergang="schwarz")),
    "vintage": (["retro/vintage", "vintage", "retro"], True, dict(filter=[("sepia", .3), ("verblasst", .6), ("korn", .35), ("vignette", .4)], tempo=.8, uebergang="weich")),
    "vhs": (["vhs"], True, dict(filter=[("unschaerfe", .05), ("farbsaum", .45), ("entsaettigt", .2), ("korn", .5)], uebergang="stoerung")),
    "super8": (["super 8", "super-8", "super8"], True, dict(filter=[("warm", .6), ("verblasst", .5), ("korn", .75), ("vignette", .75)], tempo=.9, uebergang="filmbrand")),
    "foundfootage": (["found footage"], True, dict(filter=[("entsaettigt", .3), ("korn", .55), ("farbsaum", .15)], tempo=.6, originalton=True, chronologisch=True, wackeln_ok=True)),
    "mockumentary": (["mockumentary"], True, dict(tempo=.85, originalton=True, wackeln_ok=True)),
    "experimentell": (["experimental", "experimentell", "experimentalfilm"], False, dict(filter=[("farbsaum", .5), ("crossprocess", .7)], tempo=1.6, uebergang="stoerung")),
    "minimal": (["minimalist", "minimalistisch", "minimal"], False, dict(filter=[("entsaettigt", .25)], tempo=.45)),
    "handkamera": (["handheld/verité", "handheld", "handkamera", "cinéma vérité", "verité"], True, dict(tempo=.7, originalton=True, wackeln_ok=True)),
    # Filmmaterial und Kameracharakter: Annäherungen, keine Nachbildung eines bestimmten Produkts
    "portraetfilm": (["porträtfilm", "portraetfilm", "warmer negativfilm"], False, dict(filter=[("film_portraet", 1), ("lichthof", .15)])),
    "diafilm": (["diafilm", "dia-film"], False, dict(filter=[("film_dia", 1), ("schaerfe", .15), ("vignette", .15)])),
    "kinofilm_tag": (["kinofilm tageslicht", "tageslicht-kinofilm"], False, dict(filter=[("film_tag", 1), ("lichthof", .2), ("grobkorn", .18)])),
    "kinofilm_kunstlicht": (["kinofilm kunstlicht", "kunstlicht-kinofilm"], False, dict(filter=[("film_kunstlicht", 1), ("lichthof", .55), ("grobkorn", .22)])),
    "koernig_sw": (["körniger schwarzweißfilm", "körniges schwarzweiß", "körniger film"], True, dict(filter=[("schwarzweiss", 1), ("film_sw", 1), ("grobkorn", .65), ("vignette", .35)])),
    "digicam": (["digicam", "alte digitalkamera", "digitalkamera von 2005"], False, dict(filter=[("film_digicam", 1), ("schaerfe", .8), ("farbsaum", .08)])),
    "camcorder": (["camcorder", "90er camcorder"], False, dict(filter=[("film_video", 1), ("farbverlaufen", .55), ("schaerfe", .3), ("korn", .22)])),
    "film16mm": (["16 mm", "16mm", "16-mm-film", "schmalfilm"], False, dict(filter=[("film_16", 1), ("unschaerfe", .03), ("lichthof", .3), ("grobkorn", .45), ("vignette", .5)])),
    "sofortbild": (["sofortbild"], False, dict(filter=[("film_sofort", 1), ("lichthof", .2), ("vignette", .25)])),
    "hartes_sw": (["harter schwarzweiß", "kontrastreiches schwarzweiß", "hartes schwarzweiß"], True, dict(filter=[("sw_hart", 1), ("korn", .15)])),
    "weiches_sw": (["weicher schwarzweiß", "sanftes schwarzweiß", "weiches schwarzweiß"], True, dict(filter=[("sw_weich", 1), ("gluehen", .12)])),
    "rotfilter_sw": (["rotfilter-schwarzweiß", "dramatischer schwarzweiß"], False, dict(filter=[("sw_rot", 1), ("vignette", .2)])),
    "nur_rot": (["nur-rot"], False, dict(filter=[("nur_rot", .6)])),
    "goldene_stunde": (["goldene-stunde", "goldene stunde", "golden hour", "abendsonne"], False, dict(filter=[("warm", .7), ("gluehen", .22), ("schatten_lichter", .3)])),
    "nacht": (["nacht", "mondlicht"], False, dict(filter=[("nacht", .8), ("vignette", .3)])),
    "neon": (["neon", "cyberpunk"], False, dict(filter=[("neon", .7), ("gluehen", .2)])),
    "pastell": (["pastell"], False, dict(filter=[("verblasst", .55), ("belichtung", .2), ("dynamik", .2)])),
    "technicolor": (["technicolor", "dreifarbenfilm"], False, dict(filter=[("dreifarben", 1), ("lichthof", .12)])),
    "onetake": (["one-take", "one take", "onetake", "ohne schnitt", "eine einstellung"], True, dict(ein_take=True)),
}

# Handschriften: übersetzt nur, was im Schnitt steckt. Der dritte Wert sagt, was beim Dreh passieren müsste.
REGIE = {
    "kubrick": (
        "Stanley Kubrick",
        dict(tempo=0.5, filter=[("kontrast", 0.25)], tempo_anfang=0.7),
        "Kamera exakt mittig, Fluchtpunkt in die Bildmitte, langsam geradeaus fahren. Musik zuerst wählen.",
    ),
    "kurosawa": (
        "Akira Kurosawa",
        dict(tempo=0.95, schnittart="bewegung", filter=[("kontrast", 0.3)]),
        "Immer etwas in Bewegung halten: Wind, Regen, Rauch, Menschen. Von mehreren Seiten drehen.",
    ),
    "hitchcock": (
        "Alfred Hitchcock",
        dict(tempo=0.75, tempo_anfang=0.6, tempo_ende=1.5, stille=True),
        "Dem Zuschauer die Gefahr zeigen, bevor die Person sie sieht. Gesicht, Blick, Reaktion einzeln drehen.",
    ),
    "welles": (
        "Orson Welles",
        dict(tempo=0.65, filter=[("schwarzweiss", 1), ("kontrast", 0.55)]),
        "Kleine Blende, Vorder- und Hintergrund scharf, tiefe Kamera nach oben.",
    ),
    "fellini": (
        "Federico Fellini",
        dict(tempo=0.8, uebergang="weich", schnittart="match", filter=[("gluehen", 0.3)]),
        "Erinnerung und Gegenwart gleich drehen, überzeichnete Figuren, offene Enden.",
    ),
    "tarkowski": (
        "Andrei Tarkowski",
        dict(tempo=0.3, originalton=True, filter=[("entsaettigt", 0.3)]),
        "Einstellungen von 30 Sekunden und mehr. Wasser, Wind, Feuer. Raumton lange aufnehmen.",
    ),
    "scorsese": (
        "Martin Scorsese",
        dict(tempo=1.35, filter=[("kontrast", 0.35), ("dynamik", 0.2)], effekte=[{"wo": "mitte", "name": "standbild"}]),
        "Kamera auf die Person zufahren, Musik aus ihrer Zeit, Erzählstimme.",
    ),
    "spielberg": (
        "Steven Spielberg",
        dict(tempo=0.95, tempo_ende=1.3, filter=[("warm", 0.25)], schnittart="bewegung"),
        "Erst das staunende Gesicht, dann das, was es sieht.",
    ),
    "coppola": (
        "Francis Ford Coppola",
        dict(tempo=0.55, uebergang="weich", filter=[("warm", 0.4), ("dunkler", 0.15)]),
        "Gegenlicht, Rauch, tiefe Schatten. Ton ineinander laufen lassen.",
    ),
    "lynch": (
        "David Lynch",
        dict(tempo=0.5, uebergang="schwarz", stille=True, filter=[("dunkler", 0.3), ("vignette", 0.5), ("saettigung", 0.2)]),
        "Tiefes Brummen als Raumton aufnehmen. Alltägliches zu lange zeigen.",
    ),
    "miyazaki": (
        "Hayao Miyazaki",
        dict(tempo=0.7, filter=[("dynamik", 0.55), ("belichtung", 0.12)]),
        "Kleine Bewegungen sammeln: Gras, Wolken, Wasser, Haare. Pausen ohne Handlung lassen.",
    ),
    "herzog": ("Werner Herzog", dict(tempo=0.5, originalton=True, wackeln_ok=True), "Menschen ausreden lassen und danach weiterdrehen. Eigene Stimme als Kommentar."),
    "varda": (
        "Agnès Varda",
        dict(tempo=0.8, originalton=True, wackeln_ok=True, schnittart="match"),
        "Dinge aufheben, die andere übersehen. Hände und Gegenstände nah zeigen, selbst mit ins Bild.",
    ),
    "bong": (
        "Bong Joon-ho",
        dict(tempo=0.9, tempo_ende=1.5, schnittart="smash", stille=True),
        "Oben und unten im Raum bedeuten etwas. Mitten im Witz die Stimmung kippen lassen.",
    ),
    "fincher": (
        "David Fincher",
        dict(tempo=0.95, farbangleich=True, filter=[("entsaettigt", 0.3), ("kuehl", 0.2), ("dunkler", 0.2), ("kontrast", 0.25)]),
        "Stativ, Kamera bewegt sich nur mit der Person. Viele Wiederholungen.",
    ),
    "ozu": ("Yasujirō Ozu", dict(tempo=0.4), "Kamera auf Sitzhöhe, nie bewegen. Zwischen Szenen leere Räume und Gegenstände zeigen."),
    "bergman": (
        "Ingmar Bergman",
        dict(tempo=0.45, filter=[("schwarzweiss", 1), ("kontrast", 0.5)]),
        "Gesichter bildfüllend, Licht von einer Seite, Schweigen aushalten.",
    ),
    "wong": (
        "Wong Kar-wai",
        dict(tempo=0.6, uebergang="weich", filter=[("warm", 0.4), ("saettigung", 0.4)], effekte=[{"wo": "ueberall", "name": "zeitlupe"}]),
        "Durch Türen und Scheiben filmen, dasselbe Musikstück und denselben Weg wiederholen.",
    ),
    "villeneuve": (
        "Denis Villeneuve",
        dict(tempo=0.45, stille=True, filter=[("entsaettigt", 0.35), ("dunst_weg", 0.1)], balken=2.39),
        "Kleine Menschen in riesigen Räumen, Nebel, sehr tiefe Töne.",
    ),
    "godard": (
        "Jean-Luc Godard",
        dict(tempo=1.2, schnittart="jump", wackeln_ok=True),
        "Lange Einstellung drehen und später Stücke herausschneiden. In die Kamera sprechen lassen.",
    ),
}

# Selbst gerechnete Übergänge: Wert je Bildpunkt von 0 bis 1. Wo er klein ist, kommt das neue Bild zuerst. u und v laufen von 0 bis 1 übers Bild
EIGENE = {
    "jalousie": "mod(Y/H*8,1)",
    "kacheln": "mod(sin(floor(X/W*8)*12.9+floor(Y/H*5)*78.2)*437.5+1000,1)",
    "welle": "X/W*0.8+0.1+0.1*sin(Y/H*18)",
    "herz": "clip(pow(pow((X/W-0.5)*1.6*W/max(W,H),2)+pow((Y/H-0.46)*1.7*H/max(W,H)+0.5*sqrt(abs(X/W-0.5)*W/max(W,H)),2),0.5)*1.15,0,1)",
    "tinte": "clip(1.25*hypot((X-W*0.5)/W,(Y-H*0.5)/H)+0.09*sin(X/W*21+3*sin(Y/H*13))+0.07*sin(Y/H*27+4*sin(X/W*9)),0,1)",
}

SCHNITTART = {   # wirkt auf die Szenenwahl
    "match": ["match cut", "match cuts", "matchcut"],
    "smash": ["smash cut", "smash cuts"],
    "bewegung": ["cut on action", "schnitt in der bewegung"],
    "parallel": ["cross-cutting", "parallelmontage", "crosscutting"],
    "jump": ["jump cut", "jump cuts", "jumpcut", "jumpcuts"],
}
TONSCHNITT = {"J": ["j-cut", "j-cuts", "j cut"], "L": ["l-cut", "l-cuts", "l cut"], "JL": ["split edit", "sound-bridge", "sound bridge", "tonbrücke", "j/l-cut"]}


def finde(tabelle, name, was):
    """Name oder Suchwort -> Schlüssel. Fehler mit Vorschlägen statt stillem Übergehen."""
    n = name.strip().lower()
    for k, v in tabelle.items():
        if n == k or n in (v if isinstance(v, list) else v[0]):
            return k
    raise MonkFehler(f"{was} \"{name}\" kenne ich nicht. Vorhanden: {', '.join(tabelle)}")


# Alltagswörter: als Filter oder Übergang nur gemeint, wenn der Teilsatz sonst nichts sagt oder "Filter", "Look", "Übergang" dabeisteht
EINWORT = {
    "warm",
    "kontrast",
    "belichtung",
    "heller",
    "dunkler",
    "korn",
    "körnung",
    "glow",
    "unschärfe",
    "sättigung",
    "bunter",
    "wärmer",
    "kühler",
    "schärfer",
    "schärfen",
    "verblasst",
    "eingefroren",
    "bleach",
    "faded",
    "warme farben",
    "kalte farben",
    "kühle farben",
    "satte farben",
    "blasse farben",
}
DINGWORT = {"kurven", "gamma", "exposure", "levels", "tint", "glühen", "push", "slide", "roll", "flip", "wipe", "s-kurve"}       # nur mit ausdrücklichem Zusatz
STIL_VAGE = {"vintage", "retro", "horror", "lifestyle"}
STIL_STRENG = set()       # „Festival“, „Hochglanz“: ohne „Look“ oder „Stil“ daneben ist das ein Bildwunsch
REGIE_AUCH = {}           # andere Schreibweisen: „tarkovsky“ -> tarkowski
EINWORT |= {"brighter", "brighten", "darker", "darken", "moody", "contrast", "contrasty", "kontraste", "punchy", "sharper", "sharpness", "saturation", "saturated", "kälter"}
EINWORT |= {"grain", "grainy", "vibrancy"}
DAZU = {"glitch"}         # später dazugekommene Wörter: „Eiswürfel einfrieren“ und „Uhrenblende reparieren“ sind Bilder, kein Effekt



def _mehr_woerter():
    """Weitere Suchwörter aus woerter.txt, deutsch und englisch: TABELLE | Schlüssel | Wort, Wort. Mit ? vor der Tabelle gilt das Wort nur neben „Look“ oder „Stil“."""
    tabellen = {"FILTER": FILTER, "UEBERGANG": UEBERGANG, "SZENENEFFEKT": SZENENEFFEKT, "STIL": STIL, "SCHNITTART": SCHNITTART, "TONSCHNITT": TONSCHNITT}
    for z in (Path(__file__).parent / "woerter.txt").read_text(encoding="utf-8").splitlines():
        if not z.strip() or z.startswith("#"):
            continue
        tab, k, worte = (x.strip() for x in z.split("|"))
        worte = [w.strip().lower() for w in worte.split(",") if w.strip()]
        if tab == "REGIE":
            REGIE_AUCH.update(dict.fromkeys(worte, k))
            continue
        v = tabellen[tab.lstrip("?")][k]
        liste = v if isinstance(v, list) else v[0]
        liste[:0] = [w for w in worte if w not in liste]        # vorn, denn das letzte Wort der Liste ist der Name, den monk anzeigt
        if tab == "?STIL":
            STIL_STRENG.update(worte)
        elif tab == "?FILTER":
            EINWORT.update(worte)
        elif tab in ("FILTER", "UEBERGANG", "SZENENEFFEKT", "SCHNITTART", "TONSCHNITT"):
            DAZU.update(worte)


_mehr_woerter()
_ZUSATZ = r"filter|look|effekt|effekte|übergang|übergänge|übergängen|transition|optik|blende|farbfilter|stil"
_BEIWERK = set(
    """mach mache macht machen mir bitte es das die der den dem alles ganze ganzen video bild bilder farben farbe insgesamt überall mehr etwas bisschen viel
viele leicht leichter leichte leichtes leichtem stark starker starken hoher hohem hohen ein eine einen wenig mit und in im soll sollen sein werden
wird noch gern gerne lieber eher aber auch dazu ich will möchte hätte sehr richtig ist zu szene szenen ruhig am besten mal halt weicher weniger nicht
kein keine wieder weg raus so ohne""".split()
)


def _teilsatz(text, m):
    """Der Teilsatz um einen Treffer, ohne den Treffer selbst"""
    grenze = r"[,.;!?\n]|\b(?:und|dann|aber|oder|außerdem)\b"
    ab = max([x.end() for x in re.finditer(grenze, text[:m.start()], re.I)], default=0)
    bis = re.search(grenze, text[m.end():], re.I)
    return text[ab:m.start()] + " " + text[m.end():m.end() + bis.start() if bis else len(text)]


def allein(text, m):
    """Steht im Teilsatz außer diesem Wort nur Beiwerk?"""
    w = re.findall(r"[^\W\d_]+", _teilsatz(text, m).lower())
    return all(x in _BEIWERK or x in EINWORT for x in w)


def nur_filterwort(text):
    return text.lower().strip() in EINWORT


_DAZU_BEIWERK = set("""am an auf bei beim von vom anfang ende mitte schluss start beginn zwischen bis ganz nur jede jeder jedes jedem dieses diese dieser als wie bitte look style effekt effekte
clips clip a an the with in at on to of for from my me it this that some use add put please make have get do we i want like would between scenes scene shots shot
end beginning middle all every and very more less bit little only just
sieht wirkt aussieht aussehen looks too kein keine no without not mir uns etwas anders rein dazu drin einbauen""".split())


def _nur_als_effekt(text, m):
    """Steht das Wort für sich („Rotblende am Ende“) oder am Schluss hinter „mit“ („Nadel mit Lichtlecks“)?"""
    if all(w in _BEIWERK or w in _DAZU_BEIWERK for w in re.findall(r"[^\W\d_]+", _teilsatz(text, m).lower())):
        return True
    return bool(re.search(r"\b(?:mit|with|als|as|in|im|per|durch|using)\s+(?:(?:a|an|the|einer?|einem|vielen?|ein paar|some|leichte[mnr]?|starke[mnr]?|slight|heavy)\s+)*$", text[:m.start()], re.I)
                and re.match(r"\s*(?:$|[,.;!?]|\b(?:und|and|am|at|in|on|dann|then|zwischen|between|bitte|please)\b)", text[m.end():], re.I))


def _gemeint(wort, text, m):
    if re.search(rf"\b(?:{_ZUSATZ})\b", m[0] + " " + " ".join(re.findall(r"\w+$", text[:m.start()].rstrip()) + re.findall(r"^[\s-]*\w+", text[m.end():])), re.I):
        return True
    if wort in DINGWORT:
        return False
    if wort in DAZU:
        return _nur_als_effekt(text, m)
    if wort in EINWORT or wort == "rückwärts":
        if wort == "rückwärts":
            return not re.search(
                r"\b(?:fähr\w*|fahr\w*|geh\w*|lauf\w*|läuf\w*|park\w*|einpark\w*|roll\w*)\s*$|^\s*(?:fahr\w*|einpark\w*|geh\w*|lauf\w*|roll\w*)",
                text[: m.start()].split(",")[-1] if re.search(r"\w\s*$", text[: m.start()]) else text[m.end() :],
                re.I,
            )
        if wort == "korn" and not re.search(r"\b(?:mehr|etwas|bisschen|viel|leicht\w*|mit|weniger)\b", _teilsatz(text, m), re.I):
            return False
        return allein(text, m)
    return True


def im_text(tabelle, text, nur=None):
    """Sucht Begriffe im Freitext. Liefert (Treffer, Text ohne die Begriffe); längste Begriffe zuerst."""
    treffer = []
    worte = sorted(((w, k) for k, v in tabelle.items() if nur is None or nur(k) for w in (v if isinstance(v, list) else v[0])), key=lambda x: -len(x[0]))
    klein = text.lower()
    for w, k in worte:
        if w not in klein:          # spart hunderte Muster je Satz
            continue
        muster = r"(?<![\w-])" + re.escape(w) + rf"(?:n|en|s)?(?:-(?:{_ZUSATZ})\b|(?![\w-]))"
        ab = 0
        while m := re.compile(muster, re.I).search(text, ab):
            if _gemeint(w, text, m):
                text, ab = text[:m.start()] + " " + text[m.end():], m.start()
                if k not in treffer:
                    treffer.append(k)
            else:
                ab = m.end()
    return treffer, text


def _skaliert(kette, k):
    """Die Ketten sind für 1080 Punkte kurze Seite gemacht. Weichzeichner, Versatz und Korn wachsen mit, damit Vorschau, Full HD und 4K gleich aussehen."""
    if abs(k - 1) < .05:
        return kette
    kette = re.sub(r"(gblur=sigma=|dblur=angle=0:radius=)([\d.]+)", lambda m: f"{m[1]}{max(.05, float(m[2]) * k):.3f}", kette)
    kette = re.sub(r"\b(rh|bh|cbh|crh)=(-?\d+)\b", lambda m: f"{m[1]}={round(int(m[2]) * k)}" if "shift=" in kette else m[0], kette)
    return re.sub(r"\b(alls|c0s)=(\d+)", lambda m: f"{m[1]}={min(100, max(1, round(int(m[2]) * k ** .7)))}", kette)


def filterkette(liste, ordner=None, skala=1.0):
    """[(name, stärke)] -> ffmpeg-Kette"""
    aus = []
    for i, (n, v) in enumerate(liste):
        if n == "lut":
            aus.append("lut3d=file=look.cube:interp=tetrahedral")
            continue
        kette = FILTER[n][1](float(min(1, max(0, v)))).replace("{i}", str(i))
        for teil in re.split(r"[,;]", re.sub(r"\[[^\]]*\]", "", re.sub(r"'[^']*'", "", kette))):
            if not filter_da(teil.split("=")[0]):
                raise MonkFehler(f"Filter \"{n}\" braucht ein neueres FFmpeg ({teil.split('=')[0]} fehlt).")
        aus.append(_skaliert(kette, skala))
    return ",".join(aus)


def blende(name, k, fps, b, h, xfades):
    """Übergang aus [alt] und [neu] (je k Bilder) nach [blende]."""
    _, _, x, rueck = UEBERGANG[name]
    d = k / fps
    if x and x != "custom" and x not in xfades:
        x = rueck or "fade"
    xf = lambda n: f"xfade=transition={n}:duration={d:.5f}:offset=0"
    if name == "farbe":
        return (f"[alt]fade=t=out:st=0:d={d / 2:.5f}:color=0xC0392B[a];[neu]fade=t=in:st={d / 2:.5f}:d={d / 2:.5f}:color=0xC0392B[n];"
                f"[a][n]overlay=enable='gte(t,{d / 2:.5f})'[blende]")
    if name in ("reissschwenk", "reisszoom"):
        w = f"dblur=angle=0:radius={b // 22}" if name == "reissschwenk" else f"gblur=sigma={b // 90}"
        return f"[alt][neu]{xf(x)},{w}[blende]"
    if name == "drehen":
        dreh = lambda ein, aus, win: (f"[{ein}]split=2[{ein}1][{ein}2];[{ein}1]scale={b // 8 * 2}:{h // 8 * 2},boxblur=8:2,scale={b}:{h}[{ein}h];"
                                      f"[{ein}2]format=yuva420p,rotate='{win}':c=none[{ein}v];[{ein}h][{ein}v]overlay=shortest=1,format=yuv420p[{aus}]")
        return dreh("alt", "a", f"1.3*(t/{d:.5f})*(t/{d:.5f})") + ";" + dreh("neu", "n", f"-1.3*(1-t/{d:.5f})*(1-t/{d:.5f})") + f";[a][n]{xf(x)},gblur=sigma={b // 300}[blende]"
    if name == "stoerung":
        return f"[alt][neu]{xf(x)},rgbashift=rh=-{b // 60}:bh={b // 60}:gv={h // 200},noise=alls=45:allf=t[blende]"
    if name in ("lichteinfall", "filmbrand"):
        c0, c1 = ("0xFF9A3C", "0x401000") if name == "lichteinfall" else ("0xFFD060", "0xC02000")
        return (f"[alt][neu]{xf(x)},format=gbrp[bas];gradients=s=64x36:c0={c0}:c1={c1}:x0=6:y0=30:x1=58:y1=4:n=2:r={fps}:d={d + 1:.3f}:speed=0.02,trim=end_frame={k},"
                f"scale={b}:{h}:flags=bicubic,setsar=1,format=gbrp,fade=t=in:st=0:d={d * .45:.5f},fade=t=out:st={d * .5:.5f}:d={d * .5:.5f}[licht];"
                f"[bas][licht]blend=all_mode=screen:shortest=1,format=yuv420p[blende]")
    if name in EIGENE:
        weich = 9 if name == "tinte" else 30
        e = f"A+(B-A)*clip(((1-P)*1.2-0.1-({EIGENE[name]}))*{weich}+0.5,0,1)"       # ohne st/ld: Die teilen sich alle Rechenkerne
        return f"[alt]format=yuv444p[a];[neu]format=yuv444p[n];[a][n]xfade=transition=custom:duration={d:.5f}:offset=0:expr='{e}',format=yuv420p[blende]"
    if name == "luma":
        e = "A+(B-A)*clip((a0(X,Y)/255-P*1.3+0.15)*6+0.5,0,1)"
        return f"[alt]format=yuv444p[a];[neu]format=yuv444p[n];[a][n]xfade=transition=custom:duration={d:.5f}:offset=0:expr='{e}',format=yuv420p[blende]"
    return f"[alt][neu]{xf(x)}[blende]"


def zeitlupe(quell_fps, fps):
    """Wie stark verlangsamt wird: so weit, dass jedes gefilmte Bild genau einmal kommt. Mindestens 2, höchstens 8."""
    return min(8.0, max(2.0, round(quell_fps / fps, 4)))


def bedarf(effekt, quell_fps, fps):
    """Verbrauchte Quellzeit als Vielfaches der Szenenlänge"""
    if effekt == "zeitlupe":
        return 1 / zeitlupe(quell_fps, fps)
    return SZENENEFFEKT[effekt][1] if effekt else 1.0


def zeitfilter(effekt, d, fps, quell_fps):
    """(vor fps-Filter, nach Skalierung) für einen Szeneneffekt. Zeit 0 ist der Szenenbeginn, davor können Bilder liegen."""
    if effekt == "zeitlupe":        # zu wenige Bilder: Zwischenbilder mischen statt ruckeln
        misch = quell_fps < fps * 1.96
        return ("trim=start=-0.3," if misch else "") + f"setpts={zeitlupe(quell_fps, fps)}*PTS" + (f",minterpolate=fps={fps}:mi_mode=blend" if misch else ""), ""
    if effekt == "zeitraffer":
        n = min(16, round(4 * quell_fps / fps))          # die übersprungenen Bilder mitteln: Einfach weglassen flimmert
        return (f"tmix=frames={n}," if n > 1 else "") + "setpts=PTS/4", ""
    if effekt == "rampe":
        t1 = .9 * d
        return f"setpts='if(lt(T,{t1:.5f}),T/1.8,{t1 / 1.8:.5f}+(T-{t1:.5f})/0.5)/TB'", ""
    if effekt == "rueckwaerts":
        return "", f",trim=end_frame={round(d * fps)},reverse,setpts=PTS-STARTPTS"
    if effekt == "standbild":
        return "", ",trim=end_frame=1"
    if effekt == "haltebild":
        return f"trim=end={.6 * d:.5f}", ""
    if effekt == "blitz":
        return "", ",fade=t=in:st=0:d=0.16:color=white"
    return "", ""


def wende_regie_an(a, name):
    """Handschrift setzt nur Felder, die noch auf Standard stehen."""
    from .auftrag import LEER
    a["regie"] = name
    for k, v in REGIE[name][1].items():
        if a.get(k, LEER.get(k)) == LEER.get(k):
            a[k] = [list(x) for x in v] if k == "filter" else v
    return a


def stilname(n):
    return {"duester": "düster"}.get(n, n)


def wende_stil_an(a, name):
    """Stil füllt nur, was der Nutzer nicht selbst festgelegt hat."""
    s = STIL[name][2]
    a["stil"] = name
    a["filter"] = [list(x) for x in s.get("filter", [])] + [f for f in a["filter"] if f[0] not in {x[0] for x in s.get("filter", [])}]
    if a["tempo"] == 1.0:
        a["tempo"] = s.get("tempo", 1.0)
    if a["uebergang"] == "schnitt":
        a["uebergang"] = s.get("uebergang", "schnitt")
    for k in ("originalton", "chronologisch", "farbangleich", "wackeln_ok", "ein_take"):
        a[k] = a.get(k) or s.get(k, False)
    a["balken"] = a.get("balken") or s.get("balken")
    if s.get("effekt") and not a["effekte"]:
        a["effekte"] = [{"wo": "ueberall", "name": s["effekt"]}]
    return a
