"""Deterministic raw-contact transition and fail-closed motion tests."""
import unittest

from src.controller.actions import ActionDispatcher
from src.controller.grbl import GRBLController
from src.input.manager import InputManager, SyntheticInputAdapter
from src.input.selectors import SelectorModel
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
