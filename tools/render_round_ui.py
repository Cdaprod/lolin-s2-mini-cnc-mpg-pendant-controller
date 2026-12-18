"""240px UI design snapshots, sourced from the production screen registry.

Preview approximations for design review, not pixel-identical DisplayIO captures.
The dots here depict the transient 1.6s state immediately after navigation.
"""
from pathlib import Path
import argparse
import math
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw, ImageFont
from src.display.round_ui import bezel_palette, theme
from src.display.round_ui.geometry import RoundLayout, preview_segments, preview_marker
from src.display.round_ui.effects import (TOUCH_BITMAP_CENTER,
                                          TOUCH_BITMAP_SIZE,
                                          TOUCH_HOLD_PROGRESS,
                                          TOUCH_HOLD_PULSE_AMPLITUDE,
                                          TOUCH_HOLD_PULSE_PERIOD_S,
                                          TOUCH_PALETTE_SIZE, touch_level,
                                          touch_zone)
from src.display.round_ui.rotor import (
    BEZEL_ARC_TILE_SIZE, BEZEL_SEGMENT_COUNT,
    BEZEL_SEGMENT_OFFSET_RAD, BEZEL_TRACK_RADIUS,
    bezel_segment_levels)
from src.display.round_ui.coordinate_font import (
    STRIKES, load_strike, fit_coordinate, coordinate_pixels)
from src.display.ui import build_screens
from src.display.navigation import menu_window_start

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, default=Path("reports/round-ui"),
                    help="snapshot directory (default: reports/round-ui)")
parser.add_argument("--bezel", default="cyan_reactor",
                    help="generated bezel name to composite into previews")
ARGS = parser.parse_args()
OUT = ARGS.output
OUT.mkdir(parents=True, exist_ok=True)
ASSET_ROOT = Path(__file__).resolve().parents[1] / "assets" / "round_hud"
BEZEL_PATH = ASSET_ROOT / "runtime" / (ARGS.bezel + ".4bpp")
if ARGS.bezel not in bezel_palette.PALETTES or not BEZEL_PATH.is_file():
    raise SystemExit("generated runtime bezel not found: {}".format(BEZEL_PATH))


def load_runtime_bezel(name, palette_name=None):
    """Decode the exact LSB-first 4bpp asset and palette used by firmware."""
    path = ASSET_ROOT / "runtime" / (name + ".4bpp")
    if name not in bezel_palette.PALETTES or not path.is_file():
        raise SystemExit("generated runtime bezel not found: {}".format(path))
    data = path.read_bytes()
    if len(data) != 240 * 240 // 2:
        raise SystemExit("invalid runtime bezel size: {}".format(path))
    indices = bytearray(240 * 240)
    for offset, value in enumerate(data):
        indices[offset * 2] = value & 0x0F
        indices[offset * 2 + 1] = value >> 4
    colors = bezel_palette.PALETTES[palette_name or name]
    # Approximate the panel's RGB565 color conversion in the preview. Keep
    # index zero transparent, matching Palette.make_transparent(0).
    rgba_palette = []
    for color in colors:
        red = (color >> 16) & 0xFF
        green = (color >> 8) & 0xFF
        blue = color & 0xFF
        red = (red >> 3) * 255 // 31
        green = (green >> 2) * 255 // 63
        blue = (blue >> 3) * 255 // 31
        rgba_palette.extend((red, green, blue, 0 if color == colors[0] else 255))
    image = Image.new("RGBA", (240, 240))
    image.putdata([tuple(rgba_palette[index * 4:index * 4 + 4])
                   for index in indices])
    return image


bezel_asset = load_runtime_bezel(ARGS.bezel)
ROTOR_ASSET = ASSET_ROOT / "runtime" / "rotor_segment_phases.4bpp"
rotor_asset = ROTOR_ASSET.read_bytes() if ROTOR_ASSET.is_file() else b""
screens = build_screens()
names = ["HOME", "MAIN_MENU", "MACHINE", "JOBS", "JOB_BROWSER",
         "ACTIVE_JOB", "EXPLORER", "CONFIGURATION", "CONTROLLER",
         "NETWORK", "SETTINGS", "SYSTEM", "SYSTEM_INFO", "PREVIEW"]
numeric_strikes = {}
for size in STRIKES:
    try:
        numeric_strikes[size] = load_strike(
            Path(__file__).resolve().parents[1] / "fonts" /
            ("DejaVuSans-ExtraLight-%d.bdf" % size))
    except (OSError, ValueError, MemoryError):
        numeric_strikes[size] = None

runtime_fonts = Path(__file__).resolve().parents[1] / "fonts-source"
regular_candidates = (
    runtime_fonts / "DejaVuSans.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
)
bold_candidates = (
    runtime_fonts / "DejaVuSans-Bold.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
)
regular_source = next(path for path in regular_candidates if path.is_file())
bold_source = next(path for path in bold_candidates if path.is_file())
# Use the same family and pixel sizes as the device BDF strikes. The TTF
# source is optional and only used for host previews.
font = ImageFont.truetype(str(regular_source), 12)
small = ImageFont.truetype(str(regular_source), 10)
large = ImageFont.truetype(str(bold_source), 24)
title_font = ImageFont.truetype(str(bold_source), 14)


def rgb(color):
    """Convert firmware RGB888 integers to Pillow's explicit RGB tuple."""
    if isinstance(color, int):
        return ((color >> 16) & 0xFF, (color >> 8) & 0xFF, color & 0xFF)
    return color


def draw_rotor_segments(image, colors, angle):
    """Draw fixed concentric arc tiles with the firmware's moving light wave."""
    atlas_width = BEZEL_ARC_TILE_SIZE * 4
    atlas_height = BEZEL_ARC_TILE_SIZE * 4 * BEZEL_SEGMENT_COUNT
    if len(rotor_asset) != atlas_width * atlas_height // 2:
        return
    pixels = image.load()
    levels = bezel_segment_levels(
        angle, BEZEL_SEGMENT_COUNT,
        phase_offset=BEZEL_SEGMENT_OFFSET_RAD)
    for segment, level in enumerate(levels):
        theta = (BEZEL_SEGMENT_OFFSET_RAD +
                 segment * (2.0 * math.pi / len(levels)))
        center_x = 120 + BEZEL_TRACK_RADIUS * math.cos(theta)
        center_y = 120 + BEZEL_TRACK_RADIUS * math.sin(theta)
        base_x, base_y = math.floor(center_x), math.floor(center_y)
        phase_x = int((center_x - base_x) * 4)
        phase_y = int((center_y - base_y) * 4)
        tangent = (theta + math.pi / 2.0) % (2.0 * math.pi)
        orientation = int(round(
            tangent * BEZEL_SEGMENT_COUNT / (2.0 * math.pi))) % BEZEL_SEGMENT_COUNT
        tile_x, tile_y = phase_x, orientation * 4 + phase_y
        brightness = level / 15.0
        half_tile = BEZEL_ARC_TILE_SIZE // 2
        for y in range(BEZEL_ARC_TILE_SIZE):
            for x in range(BEZEL_ARC_TILE_SIZE):
                atlas_x = tile_x * BEZEL_ARC_TILE_SIZE + x
                atlas_y = tile_y * BEZEL_ARC_TILE_SIZE + y
                byte = rotor_asset[atlas_y * (atlas_width // 2) + atlas_x // 2]
                value = (byte & 0x0F) if atlas_x % 2 == 0 else byte >> 4
                if value:
                    color = theme.shade_color(
                        colors["accent"], int(value * brightness * 100 // 15))
                    px = int(base_x) + x - half_tile
                    py = int(base_y) + y - half_tile
                    if 0 <= px < 240 and 0 <= py < 240:
                        pixels[px, py] = rgb(color)


for skin in ("industrial", "ice", "amber", "spectrum", "ambient"):
    # Retain per-theme previews for color regression; also publish a page-
    # accurate composite showing the palette chosen by physical selector.
    c = theme.select(skin)
    page_bezel = (Image.open(ASSET_ROOT / "development" / "ambient_graphite.png").convert("RGBA")
                  if skin == "ambient" else load_runtime_bezel(
                      ARGS.bezel, theme.PAGE_BEZEL_PALETTES[skin]))
    for name in names:
        screen = screens[name]
        base = Image.new("RGBA", (240, 240), rgb(c["background"]) + (255,))
        im = Image.alpha_composite(base, page_bezel).convert("RGB")
        d = ImageDraw.Draw(im)
        # Four physical top-level page positions; no pager at idle in firmware.
        page = {"EXPLORER": 1, "CONFIGURATION": 2, "PREVIEW": 3}.get(name, 0)
        if skin != "ambient":
            draw_rotor_segments(im, c, 0.0)
        d = ImageDraw.Draw(im)
        for i in range(4):
            x = 67 + (106 * i) // 3
            y = 120 - int(math.sqrt(108 * 108 - (x - 120) ** 2))
            fill = ((theme.AMBIENT_MATERIAL["accent"] if i == page else
                     theme.AMBIENT_MATERIAL["graphite"]) if skin == "ambient" else
                    (0xFFFFFF if i == page else 0x667176))
            d.ellipse((x-3, y-3, x+3, y+3), fill=rgb(fill))
        if name == "HOME" and skin == "ambient":
            labels = {"state": ("", "success"), "axis": ("AXIS X", "accent"),
                      "dro": ("+124.520", "text"), "context": ("", "muted"),
                      "increment": ("X10", "warning"), "motion": ("", "accent")}
            for key, (x, y, w, h, role) in RoundLayout.ambient_home_rows().items():
                size, scale, _ = RoundLayout.AMBIENT_TYPE[role]
                face = ImageFont.truetype(str(bold_source if scale > 1 else regular_source), size)
                label, color = labels[key]
                if key == "dro":
                    result = fit_coordinate(label, numeric_strikes, w, h) if len(label) <= 32 else None
                    for px, py in coordinate_pixels(result, w, h):
                        d.point((x+px, y+py), fill=rgb(c[color]))
                    continue
                d.text((x + w // 2, y + h // 2), label, anchor="mm",
                       font=face, fill=rgb(c[color]))
        elif name == "PREVIEW" and skin == "ambient":
            d.text((120,49), "SAFE SIMULATION", anchor="mm", font=font, fill=rgb(c["text"]))
            for a,b,e,f,color in preview_segments():
                d.line((a+32,b+62,e+32,f+62), fill=rgb(c["separator" if color == 1 else "accent"]))
            x,y = preview_marker(0)
            d.rectangle((x+30,y+60,x+34,y+64), fill=rgb(c["text"]))
            d.text((120,187), "DEMO X +0.000", anchor="mm", font=font, fill=rgb(c["muted"]))
        elif name == "HOME":
            d.text((120, 43), "READY", anchor="mm", font=large, fill=rgb(c["success"]))
            d.text((120, 72), "X", anchor="mm", font=large, fill=rgb(c["accent"]))
            d.text((120, 111), "+124.520", anchor="mm", font=large, fill=rgb(c["text"]))
            d.text((120, 143), "WPOS  mm", anchor="mm", font=font, fill=rgb(c["muted"]))
            d.text((120, 168), "X10", anchor="mm", font=large, fill=rgb(c["warning"]))
            d.text((120, 194), "HOLD TO JOG", anchor="mm", font=small, fill=rgb(c["text"]))
        else:
            title = screen.title
            while title and d.textbbox((0, 0), title, font=title_font)[2] > 166:
                title = title[:-1]
            d.text((120, 43), title, anchor="mm", font=title_font, fill=rgb(c["text"]))
            if skin != "ambient":
                d.line((44, 55, 196, 55), fill=rgb(c.get("separator", c["muted"])), width=1)
            items = screen.items
            if not items:
                if screen.dynamic == "jobs":
                    items = ["demo.nc", "calibration.nc", "examples/"]
                elif name == "SYSTEM_INFO":
                    items = ["Board: XIAO S3", "Display: 240x240", "Touch: CST8XX", "I2C: enabled", "SD: available"]
                elif name == "PREVIEW":
                    items = ["Mode: SAFE SIM", "Wheel steps: 0", "Increment: 0.001", "Simulated X: 0.0"]
                else:
                    items = ["No items available"]
            focus = min(2, len(items)-1)
            start = menu_window_start(focus, len(items), 6)
            ambient_explorer = skin == "ambient" and name in ("EXPLORER", "JOBS", "JOB_BROWSER")
            if ambient_explorer:
                start = focus - 2
                visible = [items[i] if 0 <= i < len(items) else "" for i in range(start, start + 5)]
            else:
                visible = items[start:start+6]
            for row, item in enumerate(visible):
                label = item.label if hasattr(item, "label") else item
                enabled = getattr(item, "enabled", True)
                y = 62 + row * 22
                if skin == "ambient" and row == focus - start:
                    d.rounded_rectangle((30,58+row*22,209,75+row*22), radius=6, fill=rgb(c["highlight"]))
                elif row == focus - start:
                    d.rounded_rectangle((30, y-4, 210, y+17), radius=5,
                                        fill=rgb(c["panel"]), outline=rgb(c.get("focus_border", c["muted"])), width=1)
                    d.rounded_rectangle((30, y-4, 34, y+17), radius=2, fill=rgb(c["accent"]))
                elif row and skin != "ambient":
                    d.line((37, y-7, 203, y-7), fill=rgb(c.get("separator", c["muted"])), width=1)
                available = 156
                label = str(label)
                while label and d.textbbox((0, 0), label, font=font)[2] > available:
                    label = label[:-2]
                    if not label.endswith("…"):
                        label += "…"
                if ambient_explorer:
                    d.text((108, 67 + row * 22), label, anchor="mm", font=font,
                           fill=rgb(c["text"] if enabled and row == 2 else c["muted"]))
                else:
                    d.text((43, y), label, font=font,
                           fill=rgb(c["text"] if enabled else c["muted"]))
            d.text((120, 211), "BACK  ·  HOME", anchor="mm", font=small, fill=rgb(c["muted"]))
        im.save(OUT / f"{skin}-{name.lower()}.png")

# Match the user's photographed, disarmed HOME state as a separate visual
# target. Connection state and motion admission are shown as distinct signals.
c = theme.select("industrial")
base = Image.new("RGBA", (240, 240), rgb(c["background"]) + (255,))
im = Image.alpha_composite(base, bezel_asset).convert("RGB")
d = ImageDraw.Draw(im)
draw_rotor_segments(im, c, 0.0)
d = ImageDraw.Draw(im)
for i in range(4):
    x = 67 + (106 * i) // 3
    y = 120 - int(math.sqrt(108 * 108 - (x - 120) ** 2))
    d.ellipse((x-3, y-3, x+3, y+3),
              fill=rgb(0xFFFFFF if i == 0 else 0x667176))
d.text((120, 38), "DISCONNECTED", anchor="mm", font=font,
       fill=rgb(c["muted"]))
d.text((79, 55), "AXIS OFF", anchor="mm", font=small,
       fill=rgb(c["accent"]))
d.text((161, 55), "STEP X1", anchor="mm", font=small,
       fill=rgb(c["warning"]))
d.text((120, 78), "OFF", anchor="mm", font=large,
       fill=rgb(c["accent"]))
d.text((120, 112), "---", anchor="mm", font=large,
       fill=rgb(c["text"]))
d.text((120, 137), "WPOS  mm", anchor="mm", font=font,
       fill=rgb(c["muted"]))
d.text((120, 157), "X1", anchor="mm", font=large,
       fill=rgb(c["warning"]))
d.text((120, 187), "MOTION DISARMED", anchor="mm", font=small,
       fill=rgb(c["warning"]))
d.text((120, 211), "NET-  SD-  MENU", anchor="mm", font=small,
       fill=rgb(c["muted"]))
im.save(OUT / "home-disconnected.png")

# Dedicated preview of each physical page in its assigned theme.
assigned = (("HOME", "industrial"), ("EXPLORER", "amber"),
            ("CONFIGURATION", "ice"), ("PREVIEW", "spectrum"))
page_sheet = Image.new("RGB", (1120, 310), "#15191D")
page_draw = ImageDraw.Draw(page_sheet)
heading = ImageFont.truetype(str(regular_source), 18)
for i, (screen, palette) in enumerate(assigned):
    x = 20 + i * 280
    preview_path = (OUT / "home-disconnected.png" if screen == "HOME" else
                    OUT / f"{palette}-{screen.lower()}.png")
    preview = Image.open(preview_path)
    page_sheet.paste(preview, (x, 12))
    page_draw.text((x, 260), f"{screen} · {palette.upper()}",
                   font=heading, fill="#E5E7EB")
page_sheet.save(OUT / "physical-pages-legacy.png")
# Material milestone: retain existing page content while replacing its skin.
# This is a host design fixture, not evidence of embedded runtime activation.
ambient_sheet = Image.new("RGB", (1120, 310), "#15191D")
ambient_draw = ImageDraw.Draw(ambient_sheet)
for i, (screen, _) in enumerate(assigned):
    x = 20 + i * 280
    with Image.open(OUT / f"ambient-{screen.lower()}.png") as page_image:
        ambient_sheet.paste(page_image, (x, 12))
    ambient_draw.text((x, 260), f"{screen} · AMBIENT", font=heading, fill="#E5E7EB")
ambient_sheet.save(OUT / "physical-pages-themed.png")
# Guard against a stale or independently recomposed physical-page contact sheet.
for i, (screen, _) in enumerate(assigned):
    x = 20 + i * 280
    with Image.open(OUT / f"ambient-{screen.lower()}.png") as page_image:
        assert ambient_sheet.crop((x,12,x+240,252)).tobytes() == page_image.convert("RGB").tobytes(), screen

# Explicit design fixture: settings are currently read-only on the pendant.
radial = Image.open(ASSET_ROOT / "development" / "ambient_graphite.png").convert("RGBA")
face = Image.new("RGBA", radial.size, rgb(theme.AMBIENT_MATERIAL["outer"]))
face.alpha_composite(radial)
draw = ImageDraw.Draw(face)
points = RoundLayout.radial_value_points(75, segments=361)
for active_pass in (False, True):
    for x, y, active in points:
        if active_pass and not active:
            continue
        color = theme.AMBIENT_MATERIAL["accent" if active_pass else "graphite"]
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                if dx * dx + dy * dy <= 4:
                    draw.point((x+dx, y+dy), fill=rgb(color))
draw.text((120, 80), "BRIGHTNESS", anchor="mm", font=font, fill="#A0ADB7")
draw.text((120, 120), "75%", anchor="mm", font=large, fill="#F4F7F8")
draw.text((120, 160), "DESIGN PREVIEW", anchor="mm", font=small, fill="#A0ADB7")
face.convert("RGB").save(OUT / "ambient-config-radial.png")

Image.open(ASSET_ROOT / "development" / "ambient_graphite.png").save(
    OUT / "ambient-materials.png")
# Readable contact sheets accompany every CI artifact for visual regression review.
for skin in ("industrial", "ice", "amber", "spectrum"):
    sheet = Image.new("RGB", (1120, 1160), "#15191D")
    draw = ImageDraw.Draw(sheet)
    heading = ImageFont.truetype(str(regular_source), 18)
    for index, name in enumerate(names):
        x = index % 4 * 280 + 20
        y = index // 4 * 290 + 16
        panel = Image.open(OUT / f"{skin}-{name.lower()}.png")
        sheet.paste(panel, (x, y))
        draw.text((x, y + 245), name.replace("_", " "),
                  font=heading, fill="#E5E7EB")
    sheet.save(OUT / f"{skin}-contact-sheet.png")
print(f"Generated {len(names)*5} previews + 5 contact sheets in {OUT}")

# The user-provided photo showed the browser's no-files page. Keep both
# storage outcomes visible in snapshots so that blank-row regressions are
# immediately apparent.
for storage, primary, secondary in (
        ("disabled", "SD CARD DISABLED", "ENABLE IN SETTINGS"),
        ("available", "NO FILES FOUND", "SD CARD READY")):
    c = theme.select("amber")
    base = Image.new("RGBA", (240, 240), rgb(c["background"]) + (255,))
    im = Image.alpha_composite(base, bezel_asset).convert("RGB")
    d = ImageDraw.Draw(im)
    draw_rotor_segments(im, c, 0.0)
    d = ImageDraw.Draw(im)
    d.text((120, 43), "FILE EXPLORER", anchor="mm", font=title_font,
           fill=rgb(c["text"]))
    d.line((44, 55, 196, 55), fill=rgb(c["separator"]), width=1)
    d.text((120, 129), primary, anchor="mm", font=font, fill=rgb(c["text"]))
    d.text((120, 151), secondary, anchor="mm", font=small, fill=rgb(c["muted"]))
    d.text((120, 211), "-  BACK  |  HOME", anchor="mm", font=small,
           fill=rgb(c["muted"]))
    im.save(OUT / f"explorer-empty-{storage}.png")


def state_canvas(palette_name="industrial", bezel_name=None, rotor_angle=0.0,
                 alarm=False):
    colors = theme.select(palette_name)
    selected = bezel_name or ARGS.bezel
    bezel_colors = ("red_alarm" if alarm else
                    theme.PAGE_BEZEL_PALETTES.get(palette_name, selected))
    art = load_runtime_bezel(selected, bezel_colors)
    base = Image.new("RGBA", (240, 240), rgb(colors["background"])+(255,))
    image = Image.alpha_composite(base, art).convert("RGB")
    draw = ImageDraw.Draw(image)
    if not alarm:
        draw_rotor_segments(image, colors, rotor_angle)
    draw = ImageDraw.Draw(image)
    return image, draw, colors


def preview_home(filename, status, axis, step, position, safety, *,
                 palette_name="industrial", bezel_name=None):
    image, draw, colors = state_canvas(palette_name, bezel_name)
    draw.text((120, 38), status, anchor="mm", font=font,
              fill=rgb(colors["success"] if status == "CONNECTED" else colors["muted"]))
    draw.text((79, 55), "AXIS " + axis, anchor="mm", font=small,
              fill=rgb(colors["accent"]))
    draw.text((161, 55), "STEP " + step, anchor="mm", font=small,
              fill=rgb(colors["warning"]))
    draw.text((120, 82), position, anchor="mm", font=large,
              fill=rgb(colors["accent"]))
    draw.text((120, 118), "WPOS  mm", anchor="mm", font=font,
              fill=rgb(colors["muted"]))
    draw.text((120, 151), step, anchor="mm", font=large,
              fill=rgb(colors["warning"]))
    draw.text((120, 187), safety, anchor="mm", font=small,
              fill=rgb(colors["text"] if status == "CONNECTED" else colors["warning"]))
    draw.text((120, 211), "NET+  SD-  MENU", anchor="mm", font=small,
              fill=rgb(colors["muted"]))
    image.save(OUT / filename)


# These compositions reuse the photographed home layout and the actual
# retained status text placement; effects are previews, not device captures.
preview_home("home-connected.png", "CONNECTED", "X", "X10",
             "+124.520", "HOLD TO JOG")
preview_home("axis-selection.png", "CONNECTED", "Y", "X1",
             "+002.750", "AXIS SELECTED")
preview_home("encoder-motion.png", "CONNECTED", "X", "X10",
             "+124.520", "MPG INPUT +1")
encoder_preview = Image.open(OUT / "encoder-motion.png").convert("RGBA")
encoder_draw = ImageDraw.Draw(encoder_preview)
encoder_color = rgb(theme.select("industrial")["accent"])
# Match runtime: a bead and short arc of two progressively dimmer afterimages.
for degrees, radius, alpha in ((-71.5, 2, 26), (-69.5, 2, 80),
                               (-67.5, 4, 225)):
    radians = math.radians(degrees)
    cx = 120 + round(101 * math.cos(radians))
    cy = 120 + round(101 * math.sin(radians))
    encoder_draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius),
                         fill=encoder_color+(alpha,))
encoder_draw.ellipse((158, 26, 161, 29), fill=(220, 252, 255, 240))
encoder_preview.convert("RGB").save(OUT / "encoder-motion.png")

def touch_palette(progress, accent):
    """Match every edge/core index in the retained firmware touch palette."""
    return tuple(touch_level(index, progress)
                 for index in range(1, TOUCH_PALETTE_SIZE))


def draw_touch_sprite(image, center, progress, accent, fade=100):
    """Draw the exact shared bitmap zones and current firmware color phase."""
    colors = [rgb(theme.shade_color(accent, strength * fade // 100))
              for strength in touch_palette(progress, accent)]
    draw = ImageDraw.Draw(image)
    cx, cy = center
    for y in range(TOUCH_BITMAP_SIZE):
        for x in range(TOUCH_BITMAP_SIZE):
            zone = touch_zone(x, y)
            if not zone:
                continue
            color = colors[zone - 1]
            if color != (0, 0, 0):
                draw.point((cx + x - TOUCH_BITMAP_CENTER,
                            cy + y - TOUCH_BITMAP_CENTER), fill=color)


touch_base = Image.open(OUT / "ice-configuration.png").convert("RGB")
touch_accent = theme.select("ice")["accent"]
for filename, progress in (("touch-contact.png", 0.0),
                           ("touch-wave.png", 0.22),
                           ("touch-hold.png", TOUCH_HOLD_PROGRESS)):
    touch_preview = touch_base.copy()
    draw_touch_sprite(touch_preview, (79, 94), progress, touch_accent)
    touch_preview.save(OUT / filename)

# A deterministic contact → breathing hold → same-position release fade.
touch_frames = []
for frame in range(8):
    phase = 2.0 * math.pi * frame / 8
    progress = (TOUCH_HOLD_PROGRESS + TOUCH_HOLD_PULSE_AMPLITUDE *
                math.sin(phase))
    image = touch_base.copy()
    draw_touch_sprite(image, (79, 94), progress, touch_accent)
    touch_frames.append(image.convert("P", palette=Image.Palette.ADAPTIVE))
for fade in (80, 55, 30, 8, 0):
    image = touch_base.copy()
    draw_touch_sprite(image, (79, 94), progress,
                      touch_accent, fade)
    touch_frames.append(image.convert("P", palette=Image.Palette.ADAPTIVE))
touch_frames.append(touch_base.convert("P", palette=Image.Palette.ADAPTIVE))
touch_frames[0].save(
    OUT / "touch-contact-sequence.gif", save_all=True,
    append_images=touch_frames[1:], duration=([112] * 8) + ([16] * 6),
    loop=0, disposal=2)

# Show the retained contact glow tracking a held finger along a slow curved
# path. Each frame uses the production hold palette and the exact sprite size;
# only its center moves, matching RoundRenderer.touch_move().
follow_frames = []
follow_path = (
    (75, 78), (82, 83), (91, 89), (101, 95), (112, 99), (124, 101),
    (136, 100), (147, 96), (157, 90), (166, 83), (173, 77),
)
for frame, center in enumerate(follow_path):
    phase = 2.0 * math.pi * frame / 30 / TOUCH_HOLD_PULSE_PERIOD_S
    progress = (TOUCH_HOLD_PROGRESS + TOUCH_HOLD_PULSE_AMPLITUDE *
                math.sin(phase))
    image = touch_base.copy()
    draw_touch_sprite(image, center, progress, touch_accent)
    follow_frames.append(image.convert("P", palette=Image.Palette.ADAPTIVE))
follow_frames[0].save(
    OUT / "touch-held-follow.gif", save_all=True,
    append_images=follow_frames[1:], duration=42, loop=0, disposal=2)

alarm_image, alarm_draw, alarm_colors = state_canvas(
    "industrial", alarm=True)
alarm_draw.rounded_rectangle((34, 76, 206, 164), radius=12,
                             fill=(20, 5, 12), outline=(255, 73, 85), width=1)
alarm_draw.text((120, 101), "ALARM", anchor="mm", font=large,
                fill=(255, 69, 82))
alarm_draw.text((120, 132), "MOTION INHIBITED", anchor="mm", font=small,
                fill=(245, 239, 242))
alarm_image.save(OUT / "alarm-critical.png")

print("Generated interactive-state previews (connected, axis, touch, encoder, alarm)")

# Angle sweep shows the light wave moving around fixed, tangent arc geometry.
for degrees in (0, 90, 180, 270):
    image, draw, colors = state_canvas(
        rotor_angle=math.radians(degrees))
    draw.text((120, 211), "BEZEL {:03d} DEG".format(degrees), anchor="mm",
              font=small, fill=rgb(colors["muted"]))
    image.save(OUT / "bezel-angle-{:03d}.png".format(degrees))

# Explicit encoder-activity design fixture, separate from the idle Home image.
from src.display.round_ui.rotor import ambient_arc_strength
import math
with Image.open(OUT / "ambient-home.png") as source:
    activity = source.convert("RGB")
for ay in range(240):
    for ax in range(240):
        dx, dy = ax - 120, ay - 120
        if 110 * 110 <= dx * dx + dy * dy <= 114 * 114:
            index = int((math.atan2(dy, dx) % (2 * math.pi)) * 180 / (2 * math.pi))
            strength = ambient_arc_strength(0, index)
            if strength:
                activity.putpixel((ax, ay), rgb(theme.shade_color(theme.select("ambient")["accent"], int(100 * strength))))
activity.save(OUT / "ambient-home-encoder.png")
