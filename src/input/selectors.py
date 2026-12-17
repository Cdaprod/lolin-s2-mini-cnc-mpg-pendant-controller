"""Axis and multiplier selector models using manufacturer signal names."""

DEFAULT_AXIS_MAP = {
    "X": "AXIS_X", "Y": "AXIS_Y", "Z": "AXIS_Z",
    # Physical A/B/C detents default to axes; menus are opt-in via
    # MPG_AXIS_MAP_4/5/6 = FILES/CONFIG/PREVIEW in settings.toml.
    "4": "AXIS_A", "5": "AXIS_B", "6": "AXIS_C",
}
MOTION_AXES = ("X", "Y", "Z", "A", "B", "C")
PAGE_FOR_FUNCTION = {
    "FILES": "EXPLORER", "CONFIG": "CONFIGURATION", "PREVIEW": "PREVIEW",
}
MULTIPLIERS = {"X1": 1, "X10": 10, "X100": 100}

# The MCP23017 contact identifiers are not logical motion axes or UI pages.
PHYSICAL_AXIS_LABELS = {"4": "A", "5": "B", "6": "C"}


def physical_axis_label(contact):
    """Present the actual physical detent independently of its function."""
    key = str(contact or "OFF").upper()
    return PHYSICAL_AXIS_LABELS.get(key, key)


class SelectorError(ValueError):
    pass


class SelectorModel:
    def __init__(self, state, axis_map=None):
        self.state = state
        self.axis_map = dict(DEFAULT_AXIS_MAP)
        if axis_map:
            self.axis_map.update(axis_map)

    def select_axis(self, physical_axis):
        name = str(physical_axis).upper()
        if name == "OFF":
            self.state.selected_physical_axis = "OFF"
            self.state.selected_axis = None
            self.state.selector_function = "OFF"
            self.state.active_page = "OPERATIONAL"
            return "OFF"
        if name not in self.axis_map:
            raise SelectorError("invalid physical axis: " + name)
        self.state.selected_physical_axis = name
        function = str(self.axis_map[name]).upper()
        # Raw axis names remain accepted for existing/future six-axis profiles.
        if function in MOTION_AXES:
            function = "AXIS_" + function
        if function.startswith("AXIS_") and function[5:] in MOTION_AXES:
            self.state.selected_axis = function[5:]
            self.state.active_page = "OPERATIONAL"
        elif function in PAGE_FOR_FUNCTION:
            self.state.selected_axis = None
            self.state.active_page = PAGE_FOR_FUNCTION[function]
        else:
            raise SelectorError("invalid selector function: " + function)
        self.state.selector_function = function
        return function

    def select_multiplier(self, label):
        name = str(label).upper()
        if name not in MULTIPLIERS:
            raise SelectorError("invalid multiplier: " + name)
        self.state.selected_multiplier = name
        self.state.jog_increment = (
            self.state.base_increment * MULTIPLIERS[name]
        )
        return self.state.jog_increment

    def invalidate_multiplier(self):
        """A missing or multi-contact step must never retain the last increment."""
        self.state.selected_multiplier = "INVALID"
        self.state.jog_increment = 0.0

    def update_contacts(self, active_axes, active_multipliers):
        """Decode one-hot contacts; ambiguous states fail to OFF/error."""
        axes = list(active_axes)
        multipliers = list(active_multipliers)
        if len(axes) != 1:
            self.select_axis("OFF")
            raise SelectorError("axis selector is not one-hot")
        if len(multipliers) != 1:
            self.invalidate_multiplier()
            raise SelectorError("multiplier selector is not one-hot")
        self.select_axis(axes[0])
        self.select_multiplier(multipliers[0])

class SettledContact:
    """Independent nonblocking break-before-make selector filter.

    Revocation happens on the first changed sample. Confirmation only occurs
    after the input has remained stable; empty axis contacts require grace.
    """

    def __init__(self, settle=0.05, invalid_grace=0.2):
        self.settle = max(0.0, float(settle))
        self.invalid_grace = max(self.settle, float(invalid_grace))
        self.reset()

    def reset(self):
        self.raw = None
        self.since = None
        self.value = None
        self.ready = False
        self.pending = False

    def update(self, contacts, now, allowed, empty_value=None):
        raw = tuple(contacts)
        changed = raw != self.raw
        if changed:
            self.raw = raw
            self.since = now
            self.ready = False
        if len(raw) == 1 and raw[0] in allowed:
            candidate = raw[0]
            period = self.settle
        elif len(raw) == 0 and empty_value is not None:
            candidate = empty_value
            period = self.invalid_grace
        else:
            candidate = "INVALID"
            period = self.invalid_grace
        elapsed = max(0.0, now - self.since) if self.since is not None else 0.0
        settled = elapsed >= period
        self.pending = not settled
        if settled:
            self.value = candidate
        self.ready = settled and candidate != "INVALID"
        return changed, settled, self.value
