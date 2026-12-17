"""Issue #25: selector wiring, physical side gesture, recovery, and non-motion UI."""

import os
import tempfile
import unittest

from src.app import PendantApplication
from src.display.console import ConsoleDisplay
from src.display.round_ui.renderer import RoundRenderer
from src.display.ui import ROTATE_CW, SELECT, SIDE_HOLD, UIManager
from src.hardware_profiles import XIAO_ESP32S3, apply_hardware_profile
from src.input.circuitpython import CircuitPythonInputAdapter
from src.input.manager import InputManager, SyntheticInputAdapter
from src.input.selectors import SelectorModel
from src.network import MockWiFiService
from src.safety.state_machine import SafetyError, SafetyStateMachine
from src.state import PendantState
from src.transport.mock import MockTransport
from tests.test_round_ui import Display, scene_factory


class FakePin:
    def __init__(self, value=True):
        self.value = value


class Clock:
    def __init__(self):
        self.t = 1.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


class InputAcceptanceTests(unittest.TestCase):
    def test_revised_x10_mapping_releases_gpb3_from_back(self):
        config = apply_hardware_profile({"board_profile": XIAO_ESP32S3})
        self.assertEqual(config["multiplier_pins"],
                         {"X1": "GPA6", "X10": "GPB3", "X100": "GPB0"})
        self.assertEqual(config["button_pins"]["SELECT"], "GPB2")
        self.assertFalse(config["button_pins"]["BACK"])
        assignments = list(config["axis_pins"].values())
        assignments += list(config["multiplier_pins"].values())
        assignments += [value for value in config["button_pins"].values() if value]
        assignments += [config["estop_observe_pin"], config["deadman_pin"]]
        self.assertEqual(len(assignments), len(set(assignments)))

    def test_missing_or_bouncing_multiplier_fails_closed_then_recovers(self):
        state = PendantState()
        adapter = SyntheticInputAdapter()
        manager = InputManager(state, adapter)
        adapter.set(axes=("X",), multipliers=("X1",), deadman=True)
        manager.poll(1.0)
        adapter.set(multipliers=())
        result = manager.poll(1.1)
        self.assertTrue(result.multiplier_changed)
        self.assertEqual(state.selected_multiplier, "INVALID")
        self.assertEqual(state.jog_increment, 0)
        adapter.set(multipliers=("X1", "X10"))
        manager.poll(1.2)
        self.assertEqual(state.selected_multiplier, "INVALID")
        adapter.set(multipliers=("X10",))
        manager.poll(1.3)
        self.assertEqual(state.selected_multiplier, "X10")
        self.assertAlmostEqual(state.jog_increment, 0.01)
        state.connection_state = "connected"
        state.machine_state = "idle"
        state.ui_handwheel_mode = "MOTION"
        SafetyStateMachine(state).require_jog()

    def test_invalid_step_is_rejected_independent_of_ui(self):
        state = PendantState()
        state.connection_state = "connected"
        state.machine_state = "idle"
        state.deadman_enabled = True
        state.selected_axis = "X"
        state.input_valid = True
        state.ui_handwheel_mode = "MOTION"
        SelectorModel(state).invalidate_multiplier()
        with self.assertRaisesRegex(SafetyError, "step selector"):
            SafetyStateMachine(state).require_jog()

    def test_simultaneous_selector_change_and_wheel_never_jogs(self):
        state, adapter = PendantState(), SyntheticInputAdapter()
        manager = InputManager(state, adapter, axis_map={"4": "FILES"})
        adapter.set(axes=("X",), multipliers=("X10",), mpg_delta=0)
        manager.poll(1.0)
        adapter.set(axes=("4",), mpg_delta=4)
        changed = manager.poll(1.1)
        self.assertTrue(changed.selector_changed)
        self.assertEqual(changed.events, [])
        self.assertIsNone(state.selected_axis)
        self.assertEqual(state.active_page, "EXPLORER")
        adapter.set(mpg_delta=4)
        self.assertEqual(manager.poll(1.2).events, [ROTATE_CW])
        adapter.set(axes=("X",), mpg_delta=4)
        self.assertEqual(manager.poll(1.3).events, [])

    def test_off_resets_advanced_page_to_safe_neutral(self):
        state = PendantState()
        selectors = SelectorModel(state, {"4": "FILES", "5": "CONFIG",
                                          "6": "PREVIEW"})
        for detent, page in (("4", "EXPLORER"), ("5", "CONFIGURATION"),
                             ("6", "PREVIEW")):
            selectors.select_axis(detent)
            self.assertEqual(state.active_page, page)
            self.assertIsNone(state.selected_axis)
            selectors.select_axis("OFF")
            self.assertEqual(state.active_page, "OPERATIONAL")
            self.assertIsNone(state.selected_axis)

    def test_short_click_and_long_hold_are_exclusive(self):
        state, adapter = PendantState(), SyntheticInputAdapter()
        manager = InputManager(state, adapter, debounce=0.01, long_press=0.2)
        adapter.set(axes=("X",), multipliers=("X1",), buttons={})
        manager.poll(0.0)
        adapter.set(buttons={"SELECT": True})
        manager.poll(1.0)
        manager.poll(1.02)
        adapter.set(buttons={"SELECT": False})
        manager.poll(1.05)
        self.assertEqual(manager.poll(1.07).events, [SELECT])
        adapter.set(buttons={"SELECT": True})
        manager.poll(2.0)
        manager.poll(2.02)
        self.assertEqual(manager.poll(2.25).events, [SIDE_HOLD])
        self.assertEqual(manager.poll(2.35).events, [])
        adapter.set(buttons={"SELECT": False})
        manager.poll(2.4)
        self.assertEqual(manager.poll(2.42).events, [])

    def test_i2c_refresh_failure_is_not_a_cached_safe_contact(self):
        adapter = CircuitPythonInputAdapter(
            {"A": FakePin(), "B": FakePin()},
            {"X": FakePin(False)}, {"X10": FakePin(False)},
            {"SELECT": FakePin(False)}, estop_input=FakePin(True),
            deadman_input=FakePin(False), selector_refresh=lambda: False,
        )
        snapshot = adapter.read()
        self.assertFalse(snapshot.valid)
        state = PendantState()
        synthetic = SyntheticInputAdapter()
        manager = InputManager(state, synthetic)
        synthetic.set(axes=("X",), multipliers=("X10",), deadman=True)
        manager.poll(1.0)
        synthetic.set(valid=False)
        failed = manager.poll(2.0)
        self.assertTrue(failed.estop)
        self.assertTrue(failed.estop_changed)
        self.assertFalse(state.input_valid)
        self.assertIsNone(state.selected_axis)
        self.assertEqual(state.selected_multiplier, "INVALID")
        self.assertFalse(state.deadman_enabled)
        self.assertEqual(failed.events, [])
        synthetic.set(valid=True, axes=("X",), multipliers=("X10",))
        manager.poll(3.0)
        self.assertTrue(state.input_valid)

    def test_raw_snapshot_is_exposed_for_hardware_truth_table(self):
        state, adapter = PendantState(), SyntheticInputAdapter()
        manager = InputManager(state, adapter)
        adapter.set(axes=("6",), multipliers=("X100",), raw_gpio=0xF71F)
        manager.poll(0)
        self.assertEqual(state.raw_input_gpio, 0xF71F)


class NavigationSafetyTests(unittest.TestCase):
    def setUp(self):
        self.state = PendantState()
        self.state.connection_state = "connected"
        self.state.machine_state = "idle"
        self.state.selected_axis = "X"
        self.state.deadman_enabled = True
        self.state.input_valid = True
        self.ui = UIManager(self.state)
        self.ui.complete_boot()

    def test_estop_menu_remains_navigable_but_home_wheel_is_inhibited(self):
        self.state.set_estop(True)
        self.ui.refresh_context()
        self.assertIsNone(self.ui.handle(ROTATE_CW))
        self.assertIsNone(self.ui.handle(SELECT))
        self.assertEqual(self.ui.current_screen, "MAIN_MENU")
        self.assertIsNone(self.ui.handle(ROTATE_CW))
        self.assertEqual(self.ui.focus["MAIN_MENU"], 1)
        self.assertIsNone(self.ui.handle(SIDE_HOLD))
        self.assertEqual(self.ui.current_screen, "HOME")
        self.assertTrue(self.state.estop_latched)

    def test_long_side_hold_recovery_requires_deadman_release(self):
        for _ in range(3):
            self.state.set_estop(True)
            self.state.set_estop(False)
            command = self.ui.handle(SIDE_HOLD)
            self.assertEqual((command.name, command.value),
                             ("ACTION", "ESTOP_RECOVER"))
            self.state.clear_estop_latch()
            self.assertTrue(self.state.jog_rearm_required)
            self.state.machine_state = "idle"
            self.ui.refresh_context()
            self.assertFalse(self.ui.view_model()["jog_armed"])
            with self.assertRaisesRegex(SafetyError, "rearm"):
                self._require_jog()
            self.state.deadman_enabled = False
            self.state.jog_rearm_required = False
            self.state.deadman_enabled = True

    def _require_jog(self):
        self.ui.refresh_context()
        SafetyStateMachine(self.state).require_jog()

    def test_side_hold_exits_nested_menus_without_firing_an_action(self):
        self.ui.enter("MAIN_MENU")
        self.ui.enter("NETWORK")
        self.ui.enter("NETWORK_INFO")
        self.assertIsNone(self.ui.handle(SIDE_HOLD))
        self.assertEqual(self.ui.stack, ["HOME"])

    def test_compact_emergency_banner_retains_visible_menu(self):
        display = Display()
        renderer = RoundRenderer(display, scene_factory)
        renderer.bind_ui(self.ui)
        self.state.set_estop(True)
        self.ui.handle(SELECT)
        renderer.render(self.state)
        self.assertTrue(renderer.overlay.group.hidden)
        self.assertEqual(renderer.menu[0].value, "Machine")
        self.assertEqual(renderer.menu_title.value, "E-STOP")
        self.assertEqual(renderer.menu_footer.value, "MOTION INHIBITED")
        self.state.set_estop(False)
        self.ui.refresh_context()
        renderer.render(self.state)
        self.assertEqual(renderer.menu_footer.value, "HOLD TO RECOVER")
        self.ui.home()
        renderer.render(self.state)
        self.assertFalse(renderer.overlay.group.hidden)


class ApplicationAcceptanceTests(unittest.TestCase):
    def test_multiplier_invalidation_cancels_pending_jog(self):
        with tempfile.TemporaryDirectory() as root:
            for folder in ("jobs", "macros"):
                os.mkdir(os.path.join(root, folder))
            adapter = SyntheticInputAdapter()
            clock = Clock()
            transport = MockTransport()
            app = PendantApplication.from_config(
                {"controller_mode": "mock",
                 "jobs_path": os.path.join(root, "jobs"),
                 "macros_path": os.path.join(root, "macros"),
                 "status_interval": 100},
                transport=transport, display=ConsoleDisplay(lambda value: None),
                input_adapter=adapter, network_service=MockWiFiService(),
                clock=clock,
            )
            adapter.set(axes=("X",), multipliers=("X1",), deadman=True)
            app.poll()
            app.state.connection_state = "connected"
            app.state.machine_state = "idle"
            app.controller.queue_jog("X", 0.01, 500)
            app.state.jog_active = True
            clock.advance(0.1)
            adapter.set(multipliers=(), mpg_delta=4)
            app.poll()
            self.assertEqual(app.state.selected_multiplier, "INVALID")
            self.assertFalse(app.state.jog_active)
            self.assertFalse(any(kind == "jog"
                                 for _, kind in app.controller.queue))
            self.assertFalse(app.ui.view_model()["jog_armed"])


if __name__ == "__main__":
    unittest.main()
