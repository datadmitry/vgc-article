"""Generate matching icons for the KOMPAS command and VGC window."""

from math import cos, sin, tau, hypot
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from PIL import Image, ImageDraw, ImageFont


def polygon(pen, points):
    first, *rest = points
    pen.moveTo(first)
    for point in rest:
        pen.lineTo(point)
    pen.closePath()


pen = T2CharStringPen(1000, None)
nodes = [(210, 170), (500, 690), (790, 170), (500, 340)]
for left, right in [(0, 1), (1, 2), (0, 3), (2, 3)]:
    x1, y1 = nodes[left]
    x2, y2 = nodes[right]
    length = hypot(x2 - x1, y2 - y1)
    dx, dy = 36 * (y2 - y1) / length, 36 * (x1 - x2) / length
    polygon(pen, [(x1 + dx, y1 + dy), (x2 + dx, y2 + dy), (x2 - dx, y2 - dy), (x1 - dx, y1 - dy)])
for x, y in nodes:
    polygon(pen, [(x + 101 * cos(tau * i / 12), y + 101 * sin(tau * i / 12)) for i in range(12)])

builder = FontBuilder(1000, isTTF=False)
builder.setupGlyphOrder([".notdef", "graph"])
builder.setupCharacterMap({0xE001: "graph"})
builder.setupHorizontalMetrics({".notdef": (1000, 0), "graph": (1000, 109)})
builder.setupHorizontalHeader(ascent=800, descent=-200)
builder.setupNameTable({"familyName": "VGC Graph", "styleName": "Regular",
                        "uniqueFontIdentifier": "VGC Graph 1", "fullName": "VGC Graph",
                        "psName": "VGCGraph", "version": "Version 1.0"})
builder.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
builder.setupPost()
builder.setupCFF("VGCGraph", {"FullName": "VGC Graph", "FamilyName": "VGC Graph"},
                 {".notdef": T2CharStringPen(1000, None).getCharString(),
                  "graph": pen.getCharString()}, {})
builder.font.recalcTimestamp = False
builder.font["head"].created = builder.font["head"].modified = 3860000000
font_path = Path(__file__).with_name("Vgc-Base.otf")
builder.save(font_path)

for size in (16, 32):
    canvas = size * 4
    font = ImageFont.truetype(str(font_path), canvas)
    glyph = "\ue001"
    left, top, right, bottom = font.getbbox(glyph)
    # Crop the actual ink so the font's advance and baseline don't offset the icon.
    mask = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(mask).text((-left, -top), glyph, font=font, fill=255)
    mask = mask.crop(mask.getbbox())
    image = Image.new("RGBA", (canvas, canvas))
    image.paste("#236da5", ((canvas - mask.width) // 2, (canvas - mask.height) // 2), mask)
    image.resize((size, size), Image.Resampling.LANCZOS).save(font_path.with_name(f"Vgc-{size}.png"))
