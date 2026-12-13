"""Builds Loot Radar Display (Regular + Bold), the dashboard's own headline font, as .woff files
from the letter drawings in glyphs.py. Only needed after changing a letter:

    python -m pip install fonttools
    python build/font/build_font.py app/web/fonts
"""
import sys
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

sys.path.insert(0, str(Path(__file__).parent))
from glyphs import build  # noqa: E402

NAMES = {".": "period", ",": "comma", ":": "colon", "·": "periodcentered", "-": "hyphen", "+": "plus", "!": "exclam",
         "?": "question", "'": "quotesingle", "/": "slash", "(": "parenleft", ")": "parenright", "&": "ampersand",
         "%": "percent", "#": "numbersign", " ": "space"}
DIGITS = "zero one two three four five six seven eight nine".split()
VERSION = "1.000"


def gname(c):
    if c.isdigit():
        return DIGITS[int(c)]
    return NAMES.get(c, c)


def make(W, style, weight, out):
    G = build(W)
    order = [".notdef"] + [gname(c) for c in G]
    cmap = {}
    for c in G:
        cmap[ord(c)] = gname(c)
        if c.isalpha():
            cmap[ord(c.lower())] = gname(c)       # all caps: lowercase shows the capitals
    cmap[0x2013] = cmap[0x2014] = "hyphen"        # en/em dash fall back to the hyphen
    cmap[0x2019] = "quotesingle"
    cmap[0xA0] = "space"

    glyphs, metrics = {}, {}
    pen = TTGlyphPen(None)
    pen.moveTo((60, 0)); pen.lineTo((60, 700)); pen.lineTo((440, 700)); pen.lineTo((440, 0)); pen.closePath()
    pen.moveTo((120, 60)); pen.lineTo((380, 60)); pen.lineTo((380, 640)); pen.lineTo((120, 640)); pen.closePath()
    glyphs[".notdef"], metrics[".notdef"] = pen.glyph(), (500, 60)
    for c, (adv, polys) in G.items():
        pen = TTGlyphPen(None)
        xmin = None
        for poly in polys:
            pts = [(round(x), round(y)) for x, y in poly]
            pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
            if len(pts) > 1 and pts[0] == pts[-1]:
                pts.pop()
            if len(pts) < 3:
                continue
            pen.moveTo(pts[0])
            for p in pts[1:]:
                pen.lineTo(p)
            pen.closePath()
            xmin = min([xmin] + [p[0] for p in pts]) if xmin is not None else min(p[0] for p in pts)
        glyphs[gname(c)] = pen.glyph()
        metrics[gname(c)] = (round(adv), xmin or 0)

    fam = "Loot Radar Display"
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=900, descent=-240)
    fb.setupNameTable({"familyName": fam, "styleName": style, "uniqueFontIdentifier": f"{fam} {style} {VERSION}",
                       "fullName": f"{fam} {style}", "psName": f"LootRadarDisplay-{style}", "version": f"Version {VERSION}",
                       "copyright": "Copyright (c) 2026 solitary_samurai. Made for Loot Radar.",
                       "designer": "Loot Radar"})
    fb.setupOS2(usWeightClass=weight, sTypoAscender=800, sTypoDescender=-200, sTypoLineGap=0,
                usWinAscent=920, usWinDescent=260, sxHeight=700, sCapHeight=700, achVendID="LRAD",
                fsSelection=0x20 if style == "Bold" else 0x40)
    fb.setupPost()
    fb.font["head"].macStyle = 1 if style == "Bold" else 0
    fb.font.flavor = "woff"
    path = Path(out) / f"lootradar-display-{style.lower()}.woff"
    fb.save(str(path))
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for W, style, weight in ((72, "Regular", 400), (100, "Bold", 700)):
        p = make(W, style, weight, out)
        print(p.name, p.stat().st_size, "bytes")
