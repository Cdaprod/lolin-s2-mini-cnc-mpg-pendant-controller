"""Cohesive pendant information architecture and contextual event router."""

from .text_entry import TextEntry
from .navigation import menu_window_start
from src.input.selectors import physical_axis_label

MOTION = "MOTION"
NAVIGATION = "NAVIGATION"
VALUE_EDIT = "VALUE_EDIT"
TEXT_ENTRY = "TEXT_ENTRY"
DISABLED = "DISABLED"

ROTATE_CW = "ROTATE_CW"
ROTATE_CCW = "ROTATE_CCW"
SELECT = "SELECT"
BACK = "BACK"
FN = "FN"
CANCEL = "CANCEL"
LONG_SELECT = "LONG_SELECT"
LONG_FN = "LONG_FN"
SIDE_HOLD = "SIDE_HOLD"
HOME = "HOME"

_DETAILS_UNSET = object()


def _contact_summary(contacts):
    """Human-readable raw MCP selector diagnostics without implying validity."""
    if contacts is None:
        return "unavailable"
    return ", ".join(contacts) if contacts else "(none)"


class TouchEvent:
    """Normalized touch input consumed only by UIManager."""

    def __init__(self, kind, x, y):
        self.kind = kind
        self.x = int(x)
        self.y = int(y)


class UICommand:
    """Semantic output consumed by the application, never by a screen."""

    def __init__(self, name, value=None):
        self.name = name
        self.value = value

    def __repr__(self):
        safe = "<redacted>" if self.name == "NETWORK_CONNECT" else repr(self.value)
        return "UICommand({}, {})".format(self.name, safe)


class MenuItem:
    def __init__(self, label, target=None, command=None, value=None,
                 enabled=True, reason=""):
        self.label = label
        self.target = target
        self.command = command
        self.value = value
        self.enabled = bool(enabled)
        self.reason = reason


class Screen:
    def __init__(self, screen_id, title, parent, wheel_mode=NAVIGATION,
                 items=None, dynamic=None):
        self.id = screen_id
        self.title = title
        self.parent = parent
        self.wheel_mode = wheel_mode
        self.items = items or []
        self.dynamic = dynamic


def _disabled(label, reason):
    return MenuItem(label, enabled=False, reason=reason)


def build_screens():
    """Build the documented IA; unavailable backends are visibly disabled."""
    screens = {}
    # Keep startup labels within the round renderer's 150px title column and
    # the bundled ASCII BDF alphabet.
    screens["BOOT"] = Screen("BOOT", "CONNECTING", None, DISABLED)
    screens["HOME"] = Screen("HOME", "OPERATIONAL", None, MOTION)
    screens["EXPLORER"] = Screen(
        "EXPLORER", "FILE EXPLORER", None, NAVIGATION, dynamic="jobs"
    )
    screens["CONFIGURATION"] = Screen(
        "CONFIGURATION", "CONFIGURATION", None, NAVIGATION, items=[
            MenuItem("Network", "NETWORK"),
            MenuItem("Controller", "CONTROLLER"),
            MenuItem("Pendant Settings", "SETTINGS"),
            MenuItem("Ambient Illumination", "AMBIENT_ILLUMINATION"),
            MenuItem("Hardware / System", "SYSTEM"),
        ]
    )
    screens["AMBIENT_ILLUMINATION"] = Screen(
        "AMBIENT_ILLUMINATION", "ILLUMINATION", "CONFIGURATION", VALUE_EDIT
    )
    screens["PREVIEW"] = Screen(
        "PREVIEW", "TEST & DEMO", None, VALUE_EDIT
    )
    screens["MAIN_MENU"] = Screen("MAIN_MENU", "MAIN MENU", "HOME", items=[
        MenuItem("Machine", "MACHINE"), MenuItem("Jobs", "JOBS"),
        MenuItem("Macros", "MACROS"), MenuItem("Controller", "CONTROLLER"),
        MenuItem("Network", "NETWORK"), MenuItem("Settings", "SETTINGS"),
        MenuItem("System / About", "SYSTEM"),
    ])
    machine = (
        ("Home", "HOME"), ("Zero Selected Axis", "ZERO_AXIS"),
        ("Zero XYZ", "ZERO_XYZ"), ("Probe Z", "PROBE_Z"),
        ("Safe Z", "SAFE_Z"), ("Park", "PARK"),
        ("Unlock", "UNLOCK"), ("Recover E-stop", "ESTOP_RECOVER"),
        ("Reset", "SOFT_RESET"),
    )
    screens["MACHINE"] = Screen("MACHINE", "MACHINE", "MAIN_MENU", items=[
        MenuItem(label, command="CONFIRM_ACTION", value=action)
        for label, action in machine
    ])
    screens["JOBS"] = Screen("JOBS", "JOBS", "MAIN_MENU", items=[
        MenuItem("Browse", "JOB_BROWSER"),
        _disabled("Recent", "job history is not implemented"),
        MenuItem("Active Job", "ACTIVE_JOB"),
    ])
    screens["JOB_BROWSER"] = Screen(
        "JOB_BROWSER", "SELECT FILE", "JOBS", dynamic="jobs"
    )
    screens["JOB_DETAILS"] = Screen("JOB_DETAILS", "JOB DETAILS", "JOB_BROWSER")
    screens["ACTIVE_JOB"] = Screen("ACTIVE_JOB", "ACTIVE JOB", "JOBS", items=[
        MenuItem("Hold", command="JOB_HOLD"),
        MenuItem("Resume", command="JOB_RESUME"),
        MenuItem("Cancel", command="CONFIRM_JOB_CANCEL"),
    ])
    screens["MACROS"] = Screen("MACROS", "MACROS", "MAIN_MENU", items=[
        MenuItem("Browse", "MACRO_BROWSER"),
        _disabled("Manage", "macro editing requires a future editor"),
    ])
    screens["MACRO_BROWSER"] = Screen(
        "MACRO_BROWSER", "SELECT MACRO", "MACROS", dynamic="macros"
    )
    screens["MACRO_DETAILS"] = Screen(
        "MACRO_DETAILS", "MACRO DETAILS", "MACRO_BROWSER"
    )
    controller = (
        "Status", "Identity", "Transport", "GRBL Info", "Pin State",
        "Diagnostics",
    )
    screens["CONTROLLER"] = Screen(
        "CONTROLLER", "CONTROLLER", "MAIN_MENU",
        items=[MenuItem(label, "CONTROLLER_INFO") for label in controller]
    )
    screens["CONTROLLER_INFO"] = Screen(
        "CONTROLLER_INFO", "CONTROLLER INFO", "CONTROLLER"
    )
    screens["NETWORK"] = Screen("NETWORK", "NETWORK", "MAIN_MENU", items=[
        MenuItem("Wi-Fi On / Off", command="NETWORK_TOGGLE"),
        MenuItem("Scan Networks", command="NETWORK_SCAN"),
        _disabled("Saved Networks", "saved-network browser is not implemented"),
        MenuItem("Manual SSID", command="NETWORK_MANUAL_SSID"),
        MenuItem("Start Setup AP", command="NETWORK_SETUP_AP"),
        MenuItem("Disconnect", command="NETWORK_DISCONNECT"),
        _disabled("Forget Network", "saved-network deletion is not implemented"),
        MenuItem("Network Info", "NETWORK_INFO"),
    ])
    screens["WIFI_SCAN"] = Screen(
        "WIFI_SCAN", "SELECT NETWORK", "NETWORK", dynamic="ssids"
    )
    screens["TEXT_ENTRY"] = Screen(
        "TEXT_ENTRY", "TEXT ENTRY", "NETWORK", TEXT_ENTRY
    )
    screens["NETWORK_INFO"] = Screen(
        "NETWORK_INFO", "NETWORK INFO", "NETWORK"
    )
    settings = ("Jog", "Units", "Display", "Controls", "MPG", "Safety",
                "Storage", "UI")
    screens["SETTINGS"] = Screen("SETTINGS", "SETTINGS", "MAIN_MENU", items=[
        MenuItem(label, "SETTINGS_INFO", value=label) for label in settings
    ])
    screens["SETTINGS_INFO"] = Screen(
        "SETTINGS_INFO", "SETTING DETAILS", "SETTINGS"
    )
    system = ("Firmware", "Hardware", "Storage", "Input Diagnostics", "Logs",
              "Version", "Restart")
    screens["SYSTEM"] = Screen("SYSTEM", "SYSTEM / ABOUT", "MAIN_MENU", items=[
        MenuItem(label, "INPUT_INFO" if label == "Input Diagnostics"
                 else "SYSTEM_INFO") if label != "Restart" else
        MenuItem(label, command="CONFIRM_RESTART") for label in system
    ])
    screens["SYSTEM_INFO"] = Screen("SYSTEM_INFO", "SYSTEM INFO", "SYSTEM")
    screens["INPUT_INFO"] = Screen(
        "INPUT_INFO", "INPUT STATUS", "SYSTEM", NAVIGATION
    )
    return screens


class UIManager:
    """Bounded navigation, overlays, focus, text entry, and wheel ownership."""

    MAX_STACK = 8
    MAX_DYNAMIC_ITEMS = 64

    def __init__(self, state):
        self.state = state
        self.screens = build_screens()
        self.stack = ["BOOT"]
        self.focus = {}
        self.dynamic_items = {"jobs": [], "macros": [], "ssids": []}
        self.selected_job = None
        self.selected_macro = None
        self.selected_ssid = None
        self.manual_ssid = None
        self.text_entry = None
        self.text_purpose = None
        self.detail_title = None
        self.settings_category = "UI"
        self.ambient_available = False
        self.ambient_illumination = 20
        self.ambient_draft = None
        self.network_info = {}
        self.confirmation = None
        self.warning = None
        self.toast = None
        self.dirty = True
        self.page_swipe_direction = 0
        self._sync_context()

    @property
    def current_screen(self):
        return self.stack[-1]

    @property
    def screen(self):
        return self.screens[self.current_screen]

    @property
    def handwheel_mode(self):
        # Safety warnings disable *motion*, not non-motion menu navigation.
        # Controller and SafetyStateMachine still reject unauthorized commands.
        overlay = self.active_overlay()
        if self.current_screen == "HOME":
            if (overlay and overlay[0] in
                    ("E-STOP", "ALARM", "CONTROLLER OFFLINE", "STREAM_ERROR")):
                return DISABLED
            if self.state.connection_state not in ("connected", "connecting"):
                return DISABLED
        if self.confirmation:
            return NAVIGATION
        return self.screen.wheel_mode

    def complete_boot(self):
        self.stack = ["HOME"]
        self._changed()

    def _changed(self):
        self.dirty = True
        self._sync_context()

    def consume_page_swipe_direction(self):
        """Consume one swipe direction for presentation-only page motion."""
        direction, self.page_swipe_direction = self.page_swipe_direction, 0
        return direction

    def _sync_context(self):
        self.state.ui_screen = self.current_screen
        self.state.ui_handwheel_mode = self.handwheel_mode

    def refresh_context(self):
        """Refresh overlay-derived ownership after shared state changes."""
        self._sync_context()

    def enter(self, screen_id):
        if screen_id not in self.screens:
            raise ValueError("unknown screen: " + screen_id)
        # Revoke motion before the destination becomes interactive.
        self.state.ui_handwheel_mode = DISABLED
        if len(self.stack) >= self.MAX_STACK:
            raise RuntimeError("navigation stack limit reached")
        self.stack.append(screen_id)
        self._changed()

    def home(self):
        self.ambient_draft = None
        self.confirmation = None
        self.text_entry = None
        self.stack = [self._selector_screen()]
        self._changed()

    def _selector_screen(self):
        return {
            "EXPLORER": "EXPLORER",
            "CONFIGURATION": "CONFIGURATION",
            "PREVIEW": "PREVIEW",
        }.get(self.state.active_page, "HOME")

    def apply_selector_context(self):
        """Make the physical selector authoritative for top-level context."""
        target = self._selector_screen()
        self.ambient_draft = None
        self.confirmation = None
        self.text_entry = None
        self.text_purpose = None
        self.stack = [target]
        self._changed()

    def back(self):
        self.ambient_draft = None
        if self.confirmation:
            self.confirmation = None
        elif self.current_screen == "TEXT_ENTRY":
            self.text_entry = None
            self.text_purpose = None
            self.stack.pop()
        elif len(self.stack) > 1:
            self.stack.pop()
        self._changed()

    def set_dynamic_items(self, name, values):
        if name not in self.dynamic_items:
            raise ValueError("unknown dynamic list: " + name)
        values = list(values)[:self.MAX_DYNAMIC_ITEMS]
        if self.dynamic_items[name] == values:
            return
        self.dynamic_items[name] = values
        self.focus[name] = min(self.focus.get(name, 0),
                               max(0, len(values) - 1))
        self._changed()

    def items(self, details=_DETAILS_UNSET):
        if details is _DETAILS_UNSET:
            details = self.details()
        if details:
            return [MenuItem("{}: {}".format(key, value))
                    for key, value in details]
        if self.screen.dynamic:
            if self.screen.dynamic == "ssids":
                values = self.dynamic_items["ssids"]
                if values:
                    return [MenuItem("{}  {} dBm".format(value[0], value[1]),
                                     value=value[0]) for value in values]
                return [_disabled("NO NETWORKS FOUND",
                                  "Wi-Fi scan returned no networks")]
            values = self.dynamic_items[self.screen.dynamic]
            if values:
                return [MenuItem(str(value), value=value) for value in values]
            if self.screen.dynamic in ("jobs", "macros"):
                sd_status = self.state.subsystems.get("sd", "unknown")
                if sd_status == "DISABLED":
                    label, reason = "SD DISABLED", "SD storage is disabled"
                elif self.state.storage_state == "missing":
                    label, reason = "SD CARD MISSING", "SD card is not mounted"
                elif self.state.storage_state == "mount_error":
                    label, reason = "SD MOUNT ERROR", (
                        self.state.storage_error or "SD mount failed")
                elif self.state.storage_state == "available":
                    label, reason = (
                        ("NO FILES FOUND", "No supported jobs on SD")
                        if self.screen.dynamic == "jobs" else
                        ("NO MACROS FOUND", "No macros on SD"))
                else:
                    label, reason = "STORAGE UNAVAILABLE", (
                        self.state.storage_error or
                        "SD storage is not available")
                return [_disabled(label, reason)]
            return []
        if self.current_screen == "CONFIGURATION" and not self.ambient_available:
            return [item for item in self.screen.items if item.target != "AMBIENT_ILLUMINATION"]
        return self.screen.items

    def details(self):
        """Return sanitized rows for the current read-only information view."""
        if self.current_screen == "SETTINGS_INFO":
            configured = getattr(self.state, "ui_settings", {})
            rows = tuple(configured.get(self.settings_category, ()))
            return rows + (("Edit settings", "use settings.toml"),)
        if self.current_screen == "CONTROLLER_INFO":
            return (
                ("Identity", self.state.controller_identity or "unknown"),
                ("Connection", self.state.connection_state),
                ("Machine", self.state.machine_state),
                ("Transport", self.state.transport),
                ("Pins", "".join(sorted(self.state.pin_state)) or "none"),
                ("Last error", self.state.controller_error or "none"),
            )
        if self.current_screen == "SYSTEM_INFO":
            return (
                ("CircuitPython", self.state.runtime_version),
                ("Board", self.state.board_profile),
                ("Display", self.state.display_profile),
                ("Free heap", self.state.free_heap or "unknown"),
                ("Main loop", "{} / {}s".format(
                    self.state.loop_count, self.state.last_loop_duration)),
                ("Storage", self.state.subsystems.get("storage", "unknown")),
                ("SD", self.state.subsystems.get("sd", "unknown")),
                ("I2C", self.state.subsystems.get("i2c", "unknown")),
                ("I2C devices", ", ".join(
                    "0x{:02X}".format(address)
                    for address in self.state.i2c_addresses) or "none"),
                ("MCP23017", "0x{:02X}".format(self.state.mcp23017_address)
                 if self.state.mcp23017_detected else "not detected"),
                ("MCP GPIO", "0x{:04X}".format(self.state.raw_input_gpio)
                 if self.state.raw_input_gpio is not None else "unavailable"),
                ("Input sample", "VALID" if self.state.input_valid is True else
                 "FAILED" if self.state.input_valid is False else "UNKNOWN"),
                ("Axis detent", physical_axis_label(
                    self.state.selected_physical_axis)),
                ("Axis contact", _contact_summary(self.state.raw_axis_contacts)),
                ("Step contact", self.state.selected_multiplier),
                ("Jog rearm", "RELEASE HOLD" if self.state.jog_rearm_required
                 else "READY"),
                ("Wi-Fi", self.state.wifi_state),
                ("SSID", self.state.wifi_ssid or "none"),
                ("IP", self.state.wifi_ip or "none"),
                ("RSSI", self.state.wifi_rssi or "unknown"),
                ("Hostname", self.state.hostname or "unknown"),
                ("Controller", self.state.connection_state),
                ("Selector", self.state.selector_backend),
                ("Touch", self.state.subsystems.get("touch", "unknown")),
                ("Mirror", "{} requests / {} errors".format(
                    self.state.mirror_clients, self.state.mirror_errors)),
                ("I2C error", self.state.i2c_error or "none"),
                ("Last error", self.state.network_error or
                 self.state.controller_error or self.state.input_error or
                 self.state.display_error or self.state.storage_error or "none"),
            )
        if self.current_screen == "INPUT_INFO":
            input_valid = self.state.input_valid
            if input_valid is None:
                health = "unknown"
                axis = selector = increment = wheel = "unknown"
                deadman = stop = "unknown"
                select = "unknown"
            elif not input_valid:
                health = "invalid"
                axis = selector = increment = wheel = "unavailable"
                deadman = stop = "unavailable"
                select = "unavailable"
            else:
                health = "valid"
                if (self.state.selectors_valid or
                        self.state.selector_transition_pending):
                    axis = self.state.selected_axis or (
                        "PAGE" if self.state.selector_function in
                        ("FILES", "CONFIG", "PREVIEW") else "OFF")
                    selector = physical_axis_label(
                        self.state.selected_physical_axis)
                    increment = self.state.selected_multiplier
                else:
                    axis = selector = increment = "invalid"
                wheel = ("CW" if self.state.mpg_activity > 0 else
                         "CCW" if self.state.mpg_activity < 0 else "idle")
                deadman = (
                    ("active" if self.state.deadman_enabled else "inactive")
                    if self.state.deadman_input_configured else "unconfigured")
                stop = self._estop_status()
                select_state = self.state.button_states.get("SELECT")
                select = ("pressed" if select_state else "released"
                          if select_state is not None else
                          "unknown" if "SELECT" in self.state.button_states
                          else "unconfigured")
            return (
                ("Backend", self.state.selector_backend or "disabled"),
                ("Input sample", health),
                ("Axis", axis),
                ("Selector", selector),
                ("Raw axis contacts", _contact_summary(
                    self.state.raw_axis_contacts)),
                ("Raw step contacts", _contact_summary(
                    self.state.raw_multiplier_contacts)),
                ("Configured function", self.state.selector_function),
                ("Increment", increment),
                ("Wheel", wheel),
                ("SELECT button", select),
                ("Hold-to-run", deadman),
                ("Remote stop", stop),
                ("MCP23017", "0x{:02X}".format(self.state.mcp23017_address)
                 if self.state.mcp23017_detected else "not detected"),
                ("Input error", self.state.input_error or "none"),
                ("Selector error", self.state.selector_error or "none"),
            )
        if self.current_screen == "NETWORK_INFO":
            return (
                ("Wi-Fi", self.state.wifi_state.replace("_", " ")),
                ("SSID", self.state.wifi_ssid or "none"),
                ("IP", self.state.wifi_ip or "none"),
                ("RSSI", self.state.wifi_rssi or "unknown"),
                ("Hostname", self.state.hostname or "unknown"),
                ("Reason", self.state.network_error or "none"),
            )
        if self.current_screen == "PREVIEW":
            return (
                ("Mode", "SAFE SIMULATION"),
                ("Wheel steps", self.state.preview_wheel_steps),
                ("Increment", "{:.4f}".format(self.state.jog_increment)),
                ("Simulated X", "{:+.4f}".format(
                    self.state.preview_position["X"])),
                ("Multiplier", self.state.selected_multiplier),
                ("Remote stop", self._estop_status()),
            )
        return ()

    def selected_item(self):
        items = self.items()
        if not items:
            return None
        index = self.focus.get(self.current_screen, 0) % len(items)
        return items[index]

    def rotate(self, delta):
        if self.current_screen == "AMBIENT_ILLUMINATION":
            if not self.active_overlay() and self.ambient_draft is not None:
                self.ambient_draft = max(0, min(100, self.ambient_draft + int(delta)))
                self._changed()
            return None
        mode = self.handwheel_mode
        if mode == MOTION:
            return UICommand("JOG", 1 if delta > 0 else -1)
        if mode == TEXT_ENTRY and self.text_entry:
            self.text_entry.rotate(1 if delta > 0 else -1)
            self._changed()
            return None
        if self.current_screen == "PREVIEW":
            direction = 1 if delta > 0 else -1
            self.state.preview_wheel_steps += direction
            self.state.preview_position["X"] += (
                direction * self.state.jog_increment
            )
            self._changed()
            return None
        if mode in (NAVIGATION, VALUE_EDIT):
            if self.confirmation:
                self.confirmation["accept"] = not self.confirmation["accept"]
            else:
                items = self.items()
                if items:
                    key = self.current_screen
                    self.focus[key] = (self.focus.get(key, 0) + delta) % len(items)
            self._changed()
        return None

    def _start_text(self, title, purpose, masked=False, initial=""):
        self.text_entry = TextEntry(title, masked=masked, initial=initial)
        self.text_purpose = purpose
        self.enter("TEXT_ENTRY")

    def _confirm(self, title, command, value=None):
        self.confirmation = {
            "title": title, "command": command, "value": value,
            "accept": False,
        }
        self._changed()

    def _select_item(self):
        item = self.selected_item()
        if item is None or not item.enabled:
            if item is not None:
                self.toast = item.reason or "Unavailable"
                self._changed()
            return None
        if self.current_screen in ("JOB_BROWSER", "EXPLORER"):
            self.selected_job = item.value
            self.enter("JOB_DETAILS")
            return None
        if self.current_screen == "MACRO_BROWSER":
            self.selected_macro = item.value
            self.enter("MACRO_DETAILS")
            return None
        if self.current_screen == "WIFI_SCAN":
            self.selected_ssid = item.value
            self._start_text(item.label, "WIFI_PASSWORD", masked=True)
            return None
        if item.target:
            if item.target == "AMBIENT_ILLUMINATION":
                if not self.ambient_available:
                    return None
                self.ambient_draft = self.ambient_illumination
            if item.target == "SETTINGS_INFO":
                self.settings_category = str(item.value or "UI")
                self.detail_title = self.settings_category.upper() + " SETTINGS"
            elif item.target in ("CONTROLLER_INFO", "SYSTEM_INFO", "NETWORK_INFO"):
                self.detail_title = item.label
            self.enter(item.target)
            return None
        if item.command == "CONFIRM_ACTION":
            self._confirm(item.label + "?", "ACTION", item.value)
            return None
        if item.command == "CONFIRM_JOB_CANCEL":
            self._confirm("Cancel active job?", "JOB_CANCEL")
            return None
        if item.command == "CONFIRM_RESTART":
            self._confirm("Restart pendant?", "RESTART")
            return None
        if item.command == "NETWORK_SCAN":
            return UICommand("NETWORK_SCAN")
        if item.command == "NETWORK_MANUAL_SSID":
            self._start_text("SSID", "WIFI_SSID")
            return None
        return UICommand(item.command, item.value) if item.command else None

    def _select(self):
        if self.current_screen == "AMBIENT_ILLUMINATION":
            if not self.active_overlay() and self.ambient_draft is not None:
                self.ambient_illumination = self.ambient_draft
                self.back()
            return None
        if self.confirmation:
            modal = self.confirmation
            self.confirmation = None
            self._changed()
            if modal["accept"]:
                return UICommand(modal["command"], modal["value"])
            return UICommand("CONFIRM_REJECTED")
        if self.current_screen == "HOME":
            self.enter("MAIN_MENU")
            return None
        if self.current_screen == "JOB_DETAILS":
            self._confirm("Start {}?".format(self.selected_job),
                          "JOB_START", self.selected_job)
            return None
        if self.current_screen == "MACRO_DETAILS":
            self._confirm("Run {}?".format(self.selected_macro),
                          "MACRO_RUN", self.selected_macro)
            return None
        if self.current_screen == "TEXT_ENTRY":
            self.text_entry.accept()
            self._changed()
            return None
        return self._select_item()

    def _submit_text(self):
        value = self.text_entry.value
        purpose = self.text_purpose
        if purpose == "WIFI_SSID":
            self.manual_ssid = value
            self.text_entry = TextEntry(value, masked=True)
            self.text_purpose = "WIFI_PASSWORD"
            self._changed()
            return None
        if purpose == "WIFI_PASSWORD":
            ssid = self.selected_ssid or self.manual_ssid
            password = value
            self.text_entry.clear()
            self.text_entry = None
            self.text_purpose = None
            self.stack.pop()
            self._changed()
            return UICommand("NETWORK_CONNECT", (ssid, password))
        return None

    def handle(self, event):
        if isinstance(event, TouchEvent):
            if self.active_overlay() is not None:
                return None
            # A physical tap/release selects the row under the finger. Action
            # rows that can start/resume machine motion remain gated behind the
            # existing physical confirmation path; navigation and safe UI
            # commands retain normal menu behavior.
            if event.kind in ("tap", "release_select") and (
                    self.current_screen != "HOME" and 58 <= event.y < 190):
                target = self._touch_row_index(event.y)
                items = self.items()
                if target is not None and target < len(items):
                    item = items[target]
                    self.focus[self.current_screen] = target
                    self._changed()
                    if not item.enabled:
                        self.toast = item.reason or "Unavailable"
                        return None
                    safe_commands = (
                        "CONFIRM_ACTION", "CONFIRM_JOB_CANCEL",
                        "CONFIRM_RESTART", "NETWORK_TOGGLE", "NETWORK_SCAN",
                        "NETWORK_MANUAL_SSID", "NETWORK_SETUP_AP",
                        "NETWORK_DISCONNECT", "JOB_HOLD",
                    )
                    if item.command is None or item.command in safe_commands:
                        return self._select_item()
                    return None
            event = self._touch_event(event)
            if event is None:
                return None
        if event == HOME:
            self.home()
            return None
        if event == SIDE_HOLD:
            # The physical side button always exits nested navigation. Its
            # explicit recovery gesture never arms or starts machine motion.
            self.home()
            if self.state.estop_latched and not self.state.estop_observed:
                return UICommand("ACTION", "ESTOP_RECOVER")
            return None
        if (event == LONG_SELECT and self.state.estop_latched and
                not self.state.estop_observed):
            return UICommand("ACTION", "ESTOP_RECOVER")
        if event == ROTATE_CW:
            return self.rotate(1)
        if event == ROTATE_CCW:
            return self.rotate(-1)
        if (self.handwheel_mode == DISABLED and event not in (BACK, CANCEL) and
                not (event == SELECT and self.current_screen == "HOME")):
            return None
        if event == SELECT:
            return self._select()
        if event == LONG_SELECT and self.current_screen == "TEXT_ENTRY":
            return self._submit_text()
        if event == FN and self.current_screen == "TEXT_ENTRY":
            self.text_entry.next_group()
            self._changed()
            return None
        if event == CANCEL and self.current_screen == "HOME":
            return UICommand("ACTION", "JOG_CANCEL")
        if event == BACK and self.current_screen == "TEXT_ENTRY":
            self.text_entry.backspace()
            self._changed()
            return None
        if event in (BACK, CANCEL):
            self.back()
        return None

    def _touch_event(self, event):
        """Map gestures onto menu navigation, never direct CNC actions."""
        if event.kind in ("swipe_up", "swipe_down"):
            # Vertical gestures are navigation-only even when the physical
            # selector currently grants the handwheel motion authority.
            if self.current_screen == "HOME" or self.confirmation:
                return None
            items = self.items()
            if items:
                key = self.current_screen
                target = self._touch_row_index(event.y)
                if target is None:
                    delta = 1 if event.kind == "swipe_down" else -1
                    target = (self.focus.get(key, 0) + delta) % len(items)
                self.focus[key] = target
                self._changed()
            return None
        if event.kind in ("swipe_left", "swipe_right"):
            if len(self.stack) == 1 and self.current_screen in (
                    "HOME", "EXPLORER", "CONFIGURATION", "PREVIEW"):
                pages = ("OPERATIONAL", "EXPLORER", "CONFIGURATION", "PREVIEW")
                index = pages.index(self.state.active_page) if (
                    self.state.active_page in pages) else 0
                delta = 1 if event.kind == "swipe_left" else -1
                self.state.active_page = pages[(index + delta) % len(pages)]
                self.page_swipe_direction = delta
                self.apply_selector_context()
                return None
            return BACK if event.kind == "swipe_right" else HOME
        if event.kind in ("drag", "release_select"):
            if self.current_screen == "HOME":
                return SELECT if event.kind == "release_select" else None
            if self.confirmation:
                return None
            target = self._touch_row_index(event.y)
            if target is None:
                return None
            self.focus[self.current_screen] = target
            self._changed()
            return SELECT if event.kind == "release_select" else None
        if event.kind == "long_press":
            # Touch must not acknowledge an E-stop recovery.
            if self.state.estop_latched:
                return None
            return LONG_SELECT
        if event.kind != "tap":
            return None
        if self.current_screen == "HOME":
            return SELECT
        if event.y >= 190:
            return BACK if event.x < 120 else HOME
        if event.y < 45:
            return BACK
        target = self._touch_row_index(event.y)
        if target is None:
            return None
        self.focus[self.current_screen] = target
        self._changed()
        return SELECT

    def _touch_row_index(self, y):
        """Visible row -> item index, accounting for scrolled menus."""
        row = (int(y) - 58) // 22
        if not 0 <= row < 6:
            return None
        items = self.items()
        if not items:
            return None
        selected = min(self.focus.get(self.current_screen, 0), len(items) - 1)
        target = menu_window_start(selected, len(items), 6) + row
        return target if target < len(items) else None

    def preview_touch(self, x, y):
        """Move only the menu highlight on contact; never select or dispatch."""
        if (self.active_overlay() is not None or self.current_screen == "HOME" or
                not 58 <= int(y) < 190):
            return False
        target = self._touch_row_index(y)
        if target is None or self.focus.get(self.current_screen, 0) == target:
            return False
        self.focus[self.current_screen] = target
        self._changed()
        return True

    def active_overlay(self):
        if self.state.estop_observed:
            return ("E-STOP", "MOTION INHIBITED", 100)
        if self.state.estop_latched:
            return ("E-STOP", "RECOVERY REQUIRED", 100)
        if self.state.alarm is not None:
            return ("ALARM", "Controller alarm: " + str(self.state.alarm), 90)
        if self.state.sd_job_state in ("error", "alarm"):
            return ("STREAM_ERROR", self.state.error or "Streaming error", 70)
        if self.confirmation:
            return ("CONFIRMATION", self.confirmation["title"], 60)
        if self.warning:
            return ("WARNING", self.warning, 50)
        if self.toast:
            return ("TOAST", self.toast, 40)
        return None

    def _estop_status(self):
        """Report CLEAR only after a configured physical input reads valid."""
        if getattr(self.state, "input_valid", None) is False and getattr(
                self.state, "estop_input_configured", False):
            return "UNAVAILABLE"
        if self.state.estop_observed:
            return "ACTIVE"
        if self.state.estop_latched:
            return "RECOVERY_REQUIRED"
        if (not getattr(self.state, "estop_input_configured", False) or
                getattr(self.state, "input_valid", None) is not True):
            return "UNKNOWN"
        return "CLEAR"

    def view_model(self):
        """Return backend-independent primitives without exposing passwords."""
        detail_screen = self.current_screen in (
            "CONTROLLER_INFO", "SYSTEM_INFO", "INPUT_INFO", "NETWORK_INFO",
            "PREVIEW", "SETTINGS_INFO",
        )
        details = self.details() if detail_screen else None
        items = self.items(details) if detail_screen else self.items()
        selected = self.focus.get(self.current_screen, 0)
        motion_available = bool(
            self.current_screen == "HOME" and
            self.state.connection_state == "connected" and
            self.state.machine_state in ("idle", "jog") and
            self.state.selected_axis is not None and
            getattr(self.state, "selectors_valid", True) and
            getattr(self.state, "input_valid", True) is True and
            self.state.deadman_enabled and not self.state.estop_latched and
            not self.state.estop_observed and
            self.state.selected_multiplier in ("X1", "X10", "X100") and
            self.state.jog_increment > 0 and self.state.input_valid and
            not self.state.jog_rearm_required and
            self.state.alarm is None)
        model = {
            "screen": self.current_screen, "title": self.screen.title,
            "wheel_mode": self.handwheel_mode, "selected": selected,
            "items": [(item.label, item.enabled, item.reason) for item in items],
            "overlay": self.active_overlay(), "dirty": self.dirty,
            # Physical detent is an operator indication, never a motion grant.
            # A contact mapped to PREVIEW remains C, not a fictitious OFF.
            "axis_selector": physical_axis_label(
                self.state.selected_physical_axis),
            "motion_axis": self.state.selected_axis,
            "raw_axis_contacts": self.state.raw_axis_contacts,
            "raw_multiplier_contacts": self.state.raw_multiplier_contacts,
            "resolution_selector": self.state.selected_multiplier,
            "selector_transition_pending": getattr(
                self.state, "selector_transition_pending", False),
            "selectors_valid": getattr(self.state, "selectors_valid", True),
            "input_valid": getattr(self.state, "input_valid", None),
            "input_error": getattr(self.state, "input_error", None),
            "selector_error": getattr(self.state, "selector_error", None),
            "jog_hold": bool(self.state.deadman_enabled),
            "jog_armed": motion_available,
            "mpg_activity": self.state.mpg_activity,
            "axis_transition_direction": self.state.axis_transition_direction,
            "resolution_transition_direction":
                self.state.resolution_transition_direction,
            "estop_state": self._estop_status(),
            "motion_available": motion_available,
            "active_page": self.state.active_page,
            # Physical top-level selector order, never a UI permission grant.
            # Leftmost dot is Operational; rightmost dot is Preview.
            "page_index": {"EXPLORER": 1, "CONFIGURATION": 2,
                           "PREVIEW": 3}.get(self.state.active_page, 0),
            "page_count": 4,
            "link_state": self.state.link_state,
            "wireless_status": ({"GRBL_FRESH": "ESP-NOW LINKED",
                                 "PAIRED_NO_GRBL": "ESP-NOW LINKED",
                                 "PAIRING": "ESP-NOW PAIRING",
                                 "LINK_LOST": "ESP-NOW LOST"}.get(self.state.link_state, "ESP-NOW WAITING")
                                if self.state.transport == "c3-espnow" else None),
            "grbl_status": ("GRBL ONLINE" if self.state.connection_state == "connected"
                            else "GRBL OFFLINE"),
            "selector_function": self.state.selector_function,
            "physical_selector": self.state.selected_physical_axis,
            "physical_selector_label": physical_axis_label(
                self.state.selected_physical_axis),
        }
        model["ambient_illumination"] = self.ambient_illumination
        if self.current_screen == "AMBIENT_ILLUMINATION" and self.ambient_draft is not None:
            model["radial_value"] = {"label": "ILLUMINATION", "value": self.ambient_draft,
                                     "detail": "PRESS TO APPLY"}
        if self.current_screen == "CONTROLLER_INFO":
            model["title"] = self.detail_title or model["title"]
            model["details"] = details
        elif self.current_screen in ("SYSTEM_INFO", "INPUT_INFO"):
            model["title"] = self.detail_title or model["title"]
            model["details"] = details
        elif self.current_screen == "SETTINGS_INFO":
            model["title"] = self.detail_title or model["title"]
            model["details"] = details
        elif self.current_screen == "NETWORK_INFO":
            model["details"] = details
        elif self.current_screen == "PREVIEW":
            model["details"] = details
            model["preview_simulated_x"] = self.state.preview_position["X"]
        if self.current_screen == "TEXT_ENTRY" and self.text_entry:
            model["text"] = self.text_entry.display_value()
            model["character"] = self.text_entry.selected_character
            model["group"] = self.text_entry.group_name
            model["masked"] = self.text_entry.masked
        if self.current_screen == "JOB_DETAILS":
            model["filename"] = self.selected_job
        if self.current_screen in ("JOBS", "JOB_BROWSER", "EXPLORER"):
            model["storage_state"] = self.state.storage_state
            model["storage_error"] = self.state.storage_error
        if self.current_screen == "MACRO_DETAILS":
            model["macro"] = self.selected_macro
        if self.current_screen == "ACTIVE_JOB":
            model["filename"] = self.state.current_filename
            model["progress"] = self.state.streaming_progress
            model["stream_state"] = self.state.sd_job_state
            model["controller_state"] = self.state.machine_state
            model["feed"] = self.state.feed_rate
            model["spindle"] = self.state.spindle_speed
        self.dirty = False
        return model
