#!/usr/bin/env python3
"""Generate numeric BDF strikes from genuine DejaVu Sans ExtraLight.

DejaVu license: fonts/DejaVu-LICENSE. Host dependency: Pillow.
"""
import argparse
from pathlib import Path
from PIL import ImageFont

SIZES = (24, 32, 40, 48)
GLYPHS = "0123456789+-. "
ROOT = Path(__file__).resolve().parents[1]

def strike(source, size):
    font = ImageFont.truetype(str(source), size)
    if "ExtraLight" not in font.getname()[1].replace(" ", ""):
        raise ValueError("Expected genuine ExtraLight face: " + str(font.getname()))
    ascent, descent = font.getmetrics()
    lines = ["STARTFONT 2.1", "COMMENT DejaVu Sans ExtraLight; see DejaVu-LICENSE",
             "FONT -dejavu-sans-extralight-r-normal--%d-0-75-75-p-0-iso10646-1" % size,
             "SIZE %d 75 75" % size,
             "FONTBOUNDINGBOX %d %d 0 %d" % (size, ascent + descent, -descent),
             "STARTPROPERTIES 2", "FONT_ASCENT %d" % ascent,
             "FONT_DESCENT %d" % descent, "ENDPROPERTIES",
             "CHARS %d" % len(GLYPHS)]
    for char in GLYPHS:
        left, top, right, bottom = font.getbbox(char, anchor="ls")
        width, height = right-left, bottom-top
        mask = font.getmask(char, mode="L")
        assert mask.size == (width, height)
        advance = round(font.getlength(char))
        assert advance > 0
        lines.extend(["STARTCHAR U%04X" % ord(char), "ENCODING %d" % ord(char),
                      "SWIDTH %d 0" % round(advance * 1000 / size),
                      "DWIDTH %d 0" % advance,
                      "BBX %d %d %d %d" % (width,height,left,-bottom), "BITMAP"])
        rowbytes = (width+7)//8
        ink = 0
        for y in range(height):
            row = 0
            for x in range(width):
                if mask[y*width+x] >= 96:
                    row |= 1 << (rowbytes*8-1-x)
                    ink += 1
            lines.append(format(row, "0%dX" % (rowbytes*2)))
        assert char == " " or ink > 0, (size, char)
        lines.append("ENDCHAR")
    return "\n".join(lines + ["ENDFONT", ""])

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-ExtraLight.ttf"))
    parser.add_argument("--output", type=Path, default=ROOT / "fonts")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        (args.output / ("DejaVuSans-ExtraLight-%d.bdf" % size)).write_text(strike(args.source, size), encoding="ascii")

if __name__ == "__main__":
    main()
