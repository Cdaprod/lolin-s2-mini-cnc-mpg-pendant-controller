"""Shared numeric BDF layout for host and embedded renderers."""

STRIKES = (48, 40, 32, 24)


def load_strike(path):
    """Read only the small numeric BDF subset; rows are MSB-first."""
    glyphs = {}
    with open(path, "r") as stream:
        encoding = None
        rows = None
        for line in stream:
            line = line.strip()
            if line.startswith("STARTCHAR "):
                encoding = None
                rows = None
            elif line.startswith("ENCODING "):
                encoding = int(line.split()[1])
            elif line.startswith("DWIDTH "):
                advance = int(line.split()[1])
            elif line.startswith("BBX "):
                width, height, dx, dy = map(int, line.split()[1:])
            elif line == "BITMAP":
                rows = []
            elif line == "ENDCHAR":
                if rows is None or len(rows) != height:
                    raise ValueError("Invalid BDF glyph")
                glyphs[chr(encoding)] = (advance, width, height, dx, dy, tuple(rows))
                rows = None
            elif rows is not None:
                rows.append(int(line, 16))
    return glyphs


def fit_coordinate(text, strikes, width, height, padding=2):
    """Return largest fitting strike and centered baseline placements.

    Never truncate or round text. Return None when no strike fits.
    strikes maps pixel size to glyph dictionaries from load_strike().
    """
    if not text:
        return None
    for size in STRIKES:
        glyphs = strikes.get(size)
        if not glyphs or any(char not in glyphs for char in text):
            continue
        pen = 0
        left = right = top = bottom = 0
        placements = []
        for char in text:
            glyph = glyphs[char]
            advance, w, h, dx, dy, _ = glyph
            x, y = pen + dx, -dy-h
            placements.append((x, y, glyph))
            left = min(left, x)
            right = max(right, x+w)
            top = min(top, y)
            bottom = max(bottom, y+h)
            pen += advance
        right = max(right, pen)
        if right-left > width-2*padding or bottom-top > height-2*padding:
            continue
        ox = (width-(right-left))//2-left
        oy = (height-(bottom-top))//2-top
        return size, tuple((x+ox,y+oy,g) for x,y,g in placements)
    return None


def glyph_pixels(placement):
    """Yield exact foreground pixels for either rendering backend."""
    x, y, glyph = placement
    _, width, height, _, _, rows = glyph
    bits = ((width+7)//8)*8
    for row in range(height):
        for col in range(width):
            if rows[row] & (1 << (bits-1-col)):
                yield x+col, y+row


def coordinate_pixels(result, width, height):
    """Shared foreground mask, including explicit unavailable marker."""
    if result is not None:
        for placement in result[1]:
            for point in glyph_pixels(placement):
                yield point
    else:
        for offset in (-12, 0, 12):
            for x in range(width//2+offset-4, width//2+offset+4):
                for y in range(height//2-1, height//2+1):
                    if 0 <= x < width and 0 <= y < height:
                        yield x, y
