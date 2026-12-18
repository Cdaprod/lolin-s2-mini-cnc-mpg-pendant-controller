"""Design geometry and host-verifiable safe regions for the round instrument."""

import math


class RoundLayout:
    """Physical-pixel regions for the 240px GC9A01 and its bezel."""

    SIZE = 240
    CENTER = (120, 120)
    AMBIENT_INNER_RADIUS = 0  # Full-face material; legacy bezel geometry is independent.
    AMBIENT_OUTER_RADIUS = 119
    OUTER_RING_RADIUS = 111
    SAFE_RADIUS = 104
    MODAL = (25, 73, 190, 94)

    # Use deployed BDF strikes; sizes describe actual glyphs, not box height.
    AMBIENT_TYPE = {
        "primary": (48, 1, 52),
        "heading": (14, 2, 20),
        "axis": (12, 1, 12),
        "selection": (12, 1, 12),
        "increment": (12, 1, 12),
        "secondary": (10, 1, 10),
    }

    @classmethod
    def radial_value_points(cls, value, minimum=0, maximum=100, segments=48):
        """Shared arc samples (x, y, active), clockwise from lower left."""
        if maximum <= minimum or segments < 2:
            raise ValueError("invalid radial value range")
        fraction = max(0.0, min(1.0, (value - minimum) / (maximum - minimum)))
        points = []
        for index in range(segments):
            t = index / (segments - 1)
            angle = math.radians(135 + 270 * t)
            points.append((int(round(120 + 76 * math.cos(angle))),
                           int(round(120 + 76 * math.sin(angle))),
                           fraction > 0 and t <= fraction))
        return tuple(points)

    @classmethod
    def ambient_home_rows(cls):
        """Shared centered text boxes: x, y, width, height, font role."""
        return {
            "state": (55, 48, 130, 10, "secondary"),
            "axis": (65, 65, 110, 12, "axis"),
            "dro": (24, 84, 192, 52, "primary"),
            "context": (75, 140, 90, 10, "secondary"),
            "increment": (75, 154, 90, 12, "increment"),
            "motion": (45, 174, 150, 12, "selection"),
        }

    @classmethod
    def content_rows(cls):
        """Critical HOME regions, ordered by glance hierarchy."""
        return {
            "state": (72, 29, 96, 12),
            "axis_feedback": (46, 48, 68, 10),
            "step_feedback": (126, 48, 68, 10),
            "axis": (84, 59, 72, 30),
            "dro": (33, 89, 174, 30),
            "context": (70, 121, 100, 10),
            "increment": (76, 137, 88, 20),
            "motion": (44, 168, 152, 12),
            "connectivity": (67, 194, 106, 10),
        }

    @classmethod
    def region_within_safe_circle(cls, region):
        """Check every rectangle corner against the readable circle."""
        x, y, width, height = region
        cx, cy = cls.CENTER
        return all((px - cx) ** 2 + (py - cy) ** 2 <= cls.SAFE_RADIUS ** 2
                   for px in (x, x + width) for py in (y, y + height))

    @classmethod
    def safe_width(cls, y, margin=0):
        """Return available chord width at a physical display row."""
        offset = min(cls.SAFE_RADIUS, abs(int(y) - cls.CENTER[1]))
        half = int(math.sqrt(cls.SAFE_RADIUS ** 2 - offset ** 2))
        return max(0, 2 * half - 2 * int(margin))


# Thin, monoline numeric glyphs in a 5 x 9 design grid. Shared by both renderers.
_NUMERIC = {
    "0": ((1,0,3,0),(3,0,4,1),(4,1,4,7),(4,7,3,8),(3,8,1,8),(1,8,0,7),(0,7,0,1),(0,1,1,0)),
    "1": ((0,2,2,0),(2,0,2,8)),
    "2": ((0,1,1,0),(1,0,3,0),(3,0,4,1),(4,1,4,3),(4,3,0,7),(0,7,0,8),(0,8,4,8)),
    "3": ((0,0,3,0),(3,0,4,1),(4,1,4,3),(4,3,2,4),(2,4,4,5),(4,5,4,7),(4,7,3,8),(3,8,0,8)),
    "4": ((0,0,0,4),(0,4,4,4),(4,0,4,8)),
    "5": ((4,0,0,0),(0,0,0,4),(0,4,3,4),(3,4,4,5),(4,5,4,7),(4,7,3,8),(3,8,0,8)),
    "6": ((4,0,1,0),(1,0,0,1),(0,1,0,7),(0,7,1,8),(1,8,3,8),(3,8,4,7),(4,7,4,5),(4,5,3,4),(3,4,0,4)),
    "7": ((0,0,4,0),(4,0,1,8)),
    "8": ((1,0,3,0),(3,0,4,1),(4,1,4,3),(4,3,3,4),(3,4,4,5),(4,5,4,7),(4,7,3,8),(3,8,1,8),(1,8,0,7),(0,7,0,5),(0,5,1,4),(1,4,0,3),(0,3,0,1),(0,1,1,0),(1,4,3,4)),
    "9": ((4,4,1,4),(1,4,0,3),(0,3,0,1),(0,1,1,0),(1,0,3,0),(3,0,4,1),(4,1,4,7),(4,7,3,8),(3,8,0,8)),
    "+": ((0,4,4,4),(2,2,2,6)),
    "-": ((0,4,4,4),),
    ".": ((2,8,2,8),),
}

def coordinate_strokes(text, width=192, height=52):
    """Fit every signed digit using shared integer-pixel stroke geometry."""
    text = str(text)
    if not text or any(ch not in _NUMERIC for ch in text):
        text = "---"
    scale = min((width - 2) // (6 * len(text) - 2), (height - 2) // 8)
    if scale < 1:
        return coordinate_strokes("---", width, height) if text != "---" else ()
    x = (width - ((6 * len(text) - 2) * scale + 1)) // 2
    y = (height - (8 * scale + 1)) // 2
    return tuple((x + (6*i+a)*scale, y+b*scale,
                  x + (6*i+c)*scale, y+d*scale)
                 for i,ch in enumerate(text) for a,b,c,d in _NUMERIC[ch])


def preview_project(x, y, z=0):
    """Isometric demonstration viewport, local to a 176 x 112 bitmap."""
    return (round(88 + (x-y)*0.866), round(66 + (x+y)*0.5-z))


def preview_segments():
    """Fixed demonstration grid and outline; never a loaded job."""
    lines = []
    for n in range(-40, 41, 20):
        lines.append(preview_project(n,-40) + preview_project(n,40) + (1,))
        lines.append(preview_project(-40,n) + preview_project(40,n) + (1,))
    corners = ((-25,-25),(25,-25),(25,25),(-25,25),(-25,-25))
    for a,b in zip(corners,corners[1:]):
        lines.append(preview_project(a[0], a[1]) + preview_project(b[0], b[1]) + (2,))
    return tuple(lines)


def preview_marker(position):
    return preview_project(max(-40, min(40, float(position))), 0, 12)
