"""Small, editable 240px round UI palettes. No machine logic belongs here.

Add a palette to THEMES and set MPG_UI_THEME in settings.toml to activate it.
The original symbols remain for compatibility with existing renderers.
"""

# Owner-approved material calibration; percentages are design-space values,
# not physical backlight PWM. Falloff is the intermediate radial stop.
AMBIENT_MATERIAL = {
    "illumination_percent": 20,
    "falloff_percent": 20,
    "bevel_px": 3,
    "outer": 0x080A0B,
    "recess": 0x14181C,
    "graphite": 0x343A40,
    "directional_highlight": 0x676D73,
    "illumination": 0x285B75,
    "accent": 0xB1DAED,
}

THEMES = {
    "ambient": {
        "background": AMBIENT_MATERIAL["outer"],
        "panel": AMBIENT_MATERIAL["recess"],
        "text": 0xF4F7F8, "muted": 0xA0ADB7,
        "accent": AMBIENT_MATERIAL["accent"], "success": 0x21E69A,
        "warning": 0xF2C230, "danger": 0xFF4057,
        "highlight": AMBIENT_MATERIAL["illumination"],
        "separator": AMBIENT_MATERIAL["graphite"],
        "focus_border": AMBIENT_MATERIAL["accent"],
    },
    "industrial": {
        "background": 0x030708, "panel": 0x101719, "text": 0xF4F7F8,
        "muted": 0x738084, "accent": 0x00D9EC, "success": 0x21E69A,
        "warning": 0xF2C230, "danger": 0xFF4057, "highlight": 0x15333A, "separator": 0x2A373C, "focus_border": 0x86989E,
    },
    "ice": {
        "background": 0x01080F, "panel": 0x0A1926, "text": 0xF2FCFF,
        "muted": 0x7496A9, "accent": 0x43E8FF, "success": 0x62F5C0,
        "warning": 0xFFCA5C, "danger": 0xFF5368, "highlight": 0x143548, "separator": 0x2B4754, "focus_border": 0x8AA9B6,
    },
    "amber": {
        "background": 0x090704, "panel": 0x19140A, "text": 0xFFF7DC,
        "muted": 0xA29174, "accent": 0xFFB62B, "success": 0xBFE970,
        "warning": 0xF5CE4B, "danger": 0xFF5163, "highlight": 0x403017, "separator": 0x493B28, "focus_border": 0xB2A48B,
    },
    "spectrum": {
        "background": 0x03050B, "panel": 0x101526, "text": 0xF6F8FF,
        "muted": 0x8C93AD, "accent": 0x00D8FF, "success": 0x65FBA9,
        "warning": 0xF6CC45, "danger": 0xFF4D72, "highlight": 0x29234A, "separator": 0x343448, "focus_border": 0x9498B3,
    },
}

# The physical page selector is authoritative. The four page colors are
# navigational identity only; warnings and alarms keep safety semantics.
PAGE_THEMES = {
    "HOME": "industrial",
    "OPERATIONAL": "industrial",
    "EXPLORER": "amber",
    "CONFIGURATION": "ice",
    "PREVIEW": "spectrum",
}

# Color variants for the retained bezel bitmap. The selected MPG_UI_BEZEL
# continues to choose its geometry; these palettes give the bezel the same
# visual identity as the active page. Critical alarms always use red_alarm.
PAGE_BEZEL_PALETTES = {
    "industrial": "cyan_reactor",
    "amber": "amber_precision",
    "ice": "ice_optical",
    "spectrum": "spectral",
}


def for_page(page, preferred_theme=None):
    """Resolve a physical top-level page to its visual palette."""
    if str(preferred_theme or "").lower() == "ambient":
        return THEMES["ambient"]
    return select(PAGE_THEMES.get(str(page or "HOME").upper(), "industrial"))


def shade_color(color, numerator, denominator=100):
    """Scale an RGB888 color for a compact antialiased HUD sprite."""
    red = ((color >> 16) & 0xFF) * numerator // denominator
    green = ((color >> 8) & 0xFF) * numerator // denominator
    blue = (color & 0xFF) * numerator // denominator
    return (red << 16) | (green << 8) | blue


def select(name):
    """Return immutable-by-convention palette mapping, falling back safely."""
    return THEMES.get(str(name or "industrial").lower(), THEMES["industrial"])


BACKGROUND = THEMES["industrial"]["background"]
PANEL = THEMES["industrial"]["panel"]
TEXT = THEMES["industrial"]["text"]
MUTED = THEMES["industrial"]["muted"]
CYAN = THEMES["industrial"]["accent"]
GREEN = THEMES["industrial"]["success"]
YELLOW = THEMES["industrial"]["warning"]
RED = THEMES["industrial"]["danger"]

MACHINE_COLORS = {
    "idle": GREEN, "run": CYAN, "jog": CYAN, "hold": YELLOW,
    "alarm": RED, "estop": RED, "disconnected": MUTED,
}


def ambient_palette_at(base, intensity):
    """Adjust the optical face, preserving the directional bevel (10–14)."""
    intensity = max(0, min(100, intensity))
    if intensity == 20:
        return tuple(base)
    result = list(base)
    fraction = (intensity - 20) / 80 if intensity > 20 else (20 - intensity) / 20
    target = AMBIENT_MATERIAL["illumination" if intensity > 20 else "outer"]
    for index in tuple(range(1, 10)) + (15,):
        weight = fraction * (1 if index == 15 else (index - 1) / 8)
        result[index] = sum(int(((base[index] >> shift) & 255) * (1 - weight)
                                + ((target >> shift) & 255) * weight) << shift
                            for shift in (16, 8, 0))
    return tuple(result)


AMBIENT_ALARM_PALETTE = (0, 0x080203, 0x0C0304, 0x100405, 0x140506,
                         0x180607, 0x1C0708, 0x200809, 0x24090A, 0x280A0B,
                         0x700D16, 0x90121C, 0xB01825, 0xD02030, 0xFF4057, 0x300B0D)
