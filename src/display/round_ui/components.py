"""Retained, allocation-conscious components for the round instrument UI."""

from . import theme
from .geometry import RoundLayout

_UNSET = object()


class TextComponent:
    def __init__(self, line, prefix=""):
        self.line = line
        self.prefix = prefix
        self.value = None

    def set(self, value):
        value = self.prefix + str(value)
        if value == self.value:
            return False
        self.value = value
        return self.line.set_text(value)

    def set_color(self, color):
        if color is not None and hasattr(self.line, "set_color"):
            return self.line.set_color(color)
        return False


class InstrumentRing:
    """Drive spatial selector regions and relative handwheel activity arcs."""

    def __init__(self, node):
        self.node = node
        self.signature = None

    def update(self, machine_state, activity, armed, axis_transition=0,
               increment_transition=0):
        signature = (str(machine_state).lower(), int(activity), bool(armed),
                     int(axis_transition), int(increment_transition))
        if signature == self.signature:
            return False
        self.signature = signature
        if hasattr(self.node, "update"):
            self.node.update(*signature)
        else:
            self.node.color = theme.MACHINE_COLORS.get(signature[0], theme.MUTED)
        return True


class AxisReadout:
    def __init__(self, axis_line, value_line, context_line, ambient=False):
        self.ambient = ambient
        self.axis = TextComponent(axis_line)
        self.value = TextComponent(value_line)
        self.context = TextComponent(context_line)

    def update(self, axis, value, coordinate_mode, units):
        changed = self.axis.set(("AXIS " + axis) if self.ambient and axis else (axis or "OFF"))
        shown = "---" if value is None else "{:+.3f}".format(value)
        changed = self.value.set(shown) or changed
        return self.context.set("{}  {}".format(
            str(coordinate_mode).upper(), units
        )) or changed


class IncrementBadge:
    def __init__(self, line):
        self.text = TextComponent(line)

    def update(self, selected):
        return self.text.set(selected)


class SelectorFeedback:
    """Label a physical selector in its spatially associated screen region."""

    def __init__(self, line, label):
        self.text = TextComponent(line)
        self.label = label

    def update(self, selected, transition=0):
        cue = ">" if transition > 0 else "<" if transition < 0 else ""
        return self.text.set("{} {}{}".format(self.label, cue, selected))


class MotionPrompt:
    """Describe the physical Jog Hold and signed relative MPG feedback."""

    def __init__(self, line):
        self.text = TextComponent(line)

    def update(self, hold, armed, activity, controller, link_state=None,
               colors=None):
        activity = int(activity)
        colors = colors or theme.select("industrial")
        if not controller:
            value = ("GRBL OFFLINE" if link_state == "PAIRED_NO_GRBL" else
                     "MOTION DISARMED")
            color = colors["warning"]
        elif not hold:
            value = "HOLD TO JOG"
            color = colors["warning"]
        elif not armed:
            value = "MOTION INHIBITED"
            color = colors["warning"]
        elif activity > 0:
            value = "CW  " + ">" * min(4, activity)
            color = colors["accent"]
        elif activity < 0:
            value = "<" * min(4, -activity) + "  CCW"
            color = colors["accent"]
        else:
            value = "JOG READY"
            color = colors["success"]
        changed = self.text.set(value)
        return self.text.set_color(color) or changed


class ConnectivityGlyphs:
    """Compact secondary status; healthy services recede behind machining data."""

    def __init__(self, line):
        self.text = TextComponent(line)

    def update(self, wifi, storage):
        return self.text.set("NET{}  SD{}  MENU".format(
            "+" if wifi else "-", "+" if storage else "-"
        ))


class RadialValueControl:
    """Retained arc bitmap; palette indices 0 transparent, 1 track, 2 active."""

    def __init__(self, bitmap, group, label_line, value_line, detail_line):
        self.bitmap = bitmap
        self.group = group
        self.label = TextComponent(label_line)
        self.value = TextComponent(value_line)
        self.detail = TextComponent(detail_line)
        self.points = RoundLayout.radial_value_points(0, segments=361)
        self.active_count = None
        self.group.hidden = True

    def update(self, label, value, minimum=0, maximum=100, unit="%", detail=""):
        if maximum <= minimum:
            raise ValueError("invalid radial value range")
        value = max(minimum, min(maximum, value))
        fraction = (value - minimum) / (maximum - minimum)
        count = 0 if fraction == 0 else int(fraction * (len(self.points) - 1)) + 1
        changed = self.group.hidden
        self.group.hidden = False
        if count != self.active_count:
            # Repaint track then active prefix: overlapping samples must not
            # erase the active endpoint when decreasing a value.
            for index, (x, y, _) in enumerate(self.points):
                color = 1
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        if dx * dx + dy * dy <= 4:
                            self.bitmap[x + dx, y + dy] = color
            for x, y, _ in self.points[:count]:
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        if dx * dx + dy * dy <= 4:
                            self.bitmap[x + dx, y + dy] = 2
            self.active_count = count
            changed = True
        changed = self.label.set(label) or changed
        changed = self.value.set("{}{}".format(value, unit)) or changed
        return self.detail.set(detail) or changed

    def hide(self):
        changed = not self.group.hidden
        self.group.hidden = True
        return changed


class MenuHighlight:
    def __init__(self, node):
        self.node = node
        self.row = None
        self.target_y = int(node.y)

    def set(self, row, visible=True, animate=True):
        row = int(row)
        target_y = 58 + row * 22
        was_hidden = self.node.hidden
        was_unset = self.row is None
        changed = row != self.row or was_hidden == bool(visible)
        self.row = row
        self.target_y = target_y
        self.node.hidden = not bool(visible)
        if not visible or was_hidden or was_unset or not animate:
            self.node.y = target_y
        return changed

    def animate(self):
        """Ease the focus rail toward its row with a short friction settle."""
        if self.node.hidden or self.node.y == self.target_y:
            return False
        distance = self.target_y - self.node.y
        if abs(distance) <= 1:
            self.node.y = self.target_y
            return True
        step = int(round(distance * 0.68))
        if step == 0:
            step = 1 if distance > 0 else -1
        self.node.y += step
        return True


class Overlay:
    def __init__(self, group, title_line, detail_line):
        self.group = group
        self.title = TextComponent(title_line)
        self.detail = TextComponent(detail_line)
        # DisplayIO groups default visible. Establish the safe no-overlay
        # invariant before the first frame and do not let the signature cache
        # mistake "not rendered yet" for the legitimate None state.
        self.group.hidden = True
        self.signature = _UNSET

    def update(self, overlay):
        signature = tuple(overlay) if overlay else None
        if signature == self.signature:
            return False
        self.signature = signature
        self.group.hidden = not bool(overlay)
        self.title.set(overlay[0] if overlay else "")
        self.detail.set(overlay[1] if overlay else "")
        return True
