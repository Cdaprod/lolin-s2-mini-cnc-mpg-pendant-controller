"""Deterministic raw-contact transition and fail-closed motion tests."""
import unittest

from src.controller.actions import ActionDispatcher
from src.controller.grbl import GRBLController
from src.input.manager import InputManager, SyntheticInputAdapter
from src.input.selectors import SelectorModel, physical_axis_label
from src.safety.state_machine import SafetyError, SafetyStateMachine
from src.state import PendantState
from src.transport.mock import MockTransport


class SelectorSettlingTests(unittest.TestCase):
    def setUp(self):
        self.state = PendantState()
        self.adapter = SyntheticInputAdapter()
        self.manager = InputManager(self.state, self.adapter,
                                    selector_settle=0.05,
                                    selector_invalid_grace=0.20)
        self.adapter.set(axes=("X",), multipliers=("X1",), mpg_delta=0)
        self.manager.poll(0.0)
        self.assertFalse(self.state.selectors_valid)
        self.manager.poll(0.06)
        self.assertTrue(self.state.selectors_valid)

    def test_break_before_make_multiplier_gap_never_flickers_invalid(self):
        self.adapter.set(multipliers=(), mpg_delta=4)
        first = self.manager.poll(1.0)
        self.assertTrue(first.selector_raw_changed)
        self.assertFalse(self.state.selectors_valid)
        self.assertTrue(self.state.selector_transition_pending)
        self.assertEqual(self.state.selected_multiplier, "X1")
        self.assertEqual(first.events, [])
        self.assertEqual(self.manager.hardware_accumulator, 0)
        self.adapter.set(multipliers=("X10",), mpg_delta=4)
        self.manager.poll(1.02)
        self.assertEqual(self.state.selected_multiplier, "X1")
        self.assertFalse(self.state.selectors_valid)
        self.manager.poll(1.06)
        self.assertFalse(self.state.selectors_valid)
        self.manager.poll(1.08)
        self.assertTrue(self.state.selectors_valid)
        self.assertEqual(self.state.selected_multiplier, "X10")
        self.assertAlmostEqual(self.state.jog_increment, 0.01)
        self.assertFalse(self.state.selector_transition_pending)

    def test_persistent_multiplier_gap_exposes_invalid_after_grace(self):
        self.adapter.set(multipliers=())
        self.manager.poll(1.0)
        self.manager.poll(1.19)
        self.assertEqual(self.state.selected_multiplier, "X1")
        self.manager.poll(1.21)
        self.assertFalse(self.state.selectors_valid)
        self.assertEqual(self.state.selected_multiplier, "INVALID")
        self.assertEqual(self.state.jog_increment, 0)
        self.adapter.set(multipliers=("X100",))
        self.manager.poll(1.3)
        self.manager.poll(1.36)
        self.assertTrue(self.state.selectors_valid)
        self.assertEqual(self.state.selected_multiplier, "X100")

    def test_axis_off_is_confirmed_only_after_gap_grace(self):
        self.adapter.set(axes=())
        self.manager.poll(1.0)
        self.assertEqual(self.state.selected_axis, "X")
        self.assertFalse(self.state.selectors_valid)
        self.manager.poll(1.21)
        self.assertEqual(self.state.selected_physical_axis, "OFF")
        self.assertEqual(self.state.raw_axis_contacts, ())
        self.assertIsNone(self.state.selected_axis)
        self.assertTrue(self.state.selectors_valid)

    def test_bouncing_axis_restarts_settle_window(self):
        self.adapter.set(axes=("Y",))
        self.manager.poll(1.0)
        self.adapter.set(axes=("X",))
        self.manager.poll(1.01)
        self.adapter.set(axes=("Y",))
        self.manager.poll(1.02)
        self.manager.poll(1.06)
        self.assertEqual(self.state.selected_axis, "X")
        self.assertFalse(self.state.selectors_valid)
        self.manager.poll(1.08)
        self.assertEqual(self.state.selected_axis, "Y")
        self.assertTrue(self.state.selectors_valid)

    def test_independent_axis_and_multiplier_settling(self):
        self.adapter.set(multipliers=("X10",))
        self.manager.poll(1.0)
        self.adapter.set(axes=("Y",))
        self.manager.poll(1.03)
        self.manager.poll(1.06)
        self.assertFalse(self.state.selectors_valid)
        self.assertEqual(self.state.selected_multiplier, "X10")
        self.assertEqual(self.state.selected_axis, "X")
        self.manager.poll(1.09)
        self.assertTrue(self.state.selectors_valid)
        self.assertEqual(self.state.selected_axis, "Y")

    def test_all_six_detents_survive_timed_filter(self):
        # The fixture boots at X. Check each remaining one-hot detent and
        # require a separate stable sample before adopting its motion axis.
        self.assertEqual(self.state.raw_axis_contacts, ("X",))
        self.assertEqual(self.state.selected_axis, "X")
        for index, (contact, axis) in enumerate((
                ("Y", "Y"), ("Z", "Z"), ("4", "A"),
                ("5", "B"), ("6", "C"))):
            now = 1.0 + index
            previous_axis = self.state.selected_axis
            self.adapter.set(axes=(contact,), mpg_delta=4)
            changed = self.manager.poll(now)
            self.assertTrue(changed.selector_raw_changed)
            self.assertFalse(self.state.selectors_valid)
            self.assertEqual(self.state.selected_axis, previous_axis)
            self.assertEqual(self.state.raw_axis_contacts, (contact,))
            self.assertEqual(changed.events, [])
            self.assertEqual(self.manager.hardware_accumulator, 0)
            settled = self.manager.poll(now + 0.06)
            self.assertFalse(settled.selector_raw_changed)
            self.assertTrue(self.state.selectors_valid)
            self.assertEqual(self.state.selected_physical_axis, contact)
            self.assertEqual(self.state.selected_axis, axis)
            self.assertEqual(self.state.selector_function, "AXIS_" + axis)
            self.assertEqual(self.state.active_page, "OPERATIONAL")
            self.assertEqual(physical_axis_label(contact), axis)

    def test_page_mapped_c_remains_physical_c_not_off(self):
        state = PendantState()
        adapter = SyntheticInputAdapter()
        manager = InputManager(
            state, adapter, axis_map={
                "4": "FILES", "5": "CONFIG", "6": "PREVIEW"},
            selector_settle=0.05, selector_invalid_grace=0.20)
        adapter.set(axes=("X",), multipliers=("X1",), mpg_delta=0)
        manager.poll(0)
        manager.poll(0.06)
        adapter.set(axes=("6",), mpg_delta=4)
        first = manager.poll(1.0)
        self.assertTrue(first.selector_raw_changed)
        self.assertFalse(state.selectors_valid)
        self.assertEqual(state.selected_axis, "X")
        self.assertEqual(state.raw_axis_contacts, ("6",))
        self.assertEqual(first.events, [])
        manager.poll(1.06)
        self.assertTrue(state.selectors_valid)
        self.assertEqual(state.selected_physical_axis, "6")
        self.assertEqual(physical_axis_label(state.selected_physical_axis),
                         "C")
        self.assertEqual(state.selector_function, "PREVIEW")
        self.assertEqual(state.active_page, "PREVIEW")
        self.assertIsNone(state.selected_axis)

    def test_sixth_contact_pin_assignment_is_gpa5(self):
        from src.hardware_profiles import BOARD_PROFILES, XIAO_ESP32S3
        pins = BOARD_PROFILES[XIAO_ESP32S3]["axis_pins"]
        self.assertEqual(
            [pins[key] for key in ("4", "5", "6")],
            ["GPA3", "GPA4", "GPA5"])

    def test_multiple_contacts_persistently_invalid(self):
        self.adapter.set(axes=("X", "Y"))
        self.manager.poll(1.0)
        self.manager.poll(1.21)
        self.assertFalse(self.state.selectors_valid)
        self.assertEqual(self.state.selected_physical_axis, "OFF")
        self.assertIn("one-hot", self.state.selector_error)

    def test_unreadable_snapshot_fails_closed_without_grace(self):
        self.adapter.set(valid=False, valid_reason="mcp23017_read_failed")
        result = self.manager.poll(1.0)
        self.assertTrue(result.estop)
        self.assertFalse(self.state.input_valid)
        self.assertFalse(self.state.selectors_valid)
        self.assertIsNone(self.state.selected_axis)
        self.assertEqual(self.state.selected_multiplier, "INVALID")
        self.assertFalse(self.state.selector_transition_pending)

    def test_estop_observation_is_not_debounced(self):
        self.adapter.set(estop=True, multipliers=())
        result = self.manager.poll(1.0)
        self.assertTrue(result.estop)
        self.assertTrue(result.estop_changed)
        self.assertFalse(self.state.selectors_valid)

    def test_motion_gate_blocks_retained_visible_selection(self):
        state = self.state
        state.input_valid = True
        state.connection_state = "connected"
        state.machine_state = "idle"
        state.ui_handwheel_mode = "MOTION"
        state.deadman_enabled = True
        transport = MockTransport()
        controller = GRBLController(state, transport)
        actions = ActionDispatcher(state, controller, SafetyStateMachine(state))
        self.adapter.set(multipliers=())
        self.manager.poll(1.0)
        self.assertEqual(state.selected_axis, "X")
        self.assertEqual(state.selected_multiplier, "X1")
        with self.assertRaises(SafetyError):
            actions.jog(1)
        self.assertEqual(controller.queue, [])


    def test_recover_inconsistent_committed_selector(self):
        self.manager.selectors.axis_map["6"] = "PREVIEW"
        self.adapter.set(axes=("6",), mpg_delta=0)
        self.manager.poll(1.0)
        self.manager.poll(1.06)
        self.state.selector_function = "OFF"
        self.state.active_page = "OPERATIONAL"
        self.manager.poll(1.07)
        self.assertEqual(self.state.selector_function, "PREVIEW")
        self.assertEqual(self.state.active_page, "PREVIEW")
        self.assertIsNone(self.state.selected_axis)
