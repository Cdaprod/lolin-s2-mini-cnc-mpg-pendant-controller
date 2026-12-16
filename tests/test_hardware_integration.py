import os
import tempfile
import unittest

from src.app import PendantApplication
from src.hardware import scan_i2c
from src.display.console import ConsoleDisplay
from src.display.indicator import DigitalIndicatorOutput
from src.display.ui import ROTATE_CW
from src.input.buttons import DebouncedButton
from src.input.manager import InputManager, SyntheticInputAdapter
from src.network import MockWiFiService
from src.state import PendantState
from src.storage.circuitpython_sd import mount_from_config
from src.storage.sdcard import SDStorage
from src.transport.mock import MockTransport


class MutableClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class FakeI2C:
    def __init__(self, addresses):
        self.addresses = addresses
        self.locked = False

    def try_lock(self):
        self.locked = True
        return True

    def scan(self):
        return self.addresses

    def unlock(self):
        self.locked = False


class FailingI2C(FakeI2C):
    def scan(self):
        raise OSError("bus fault")


class DiagnosticScanTests(unittest.TestCase):
    def test_scan_is_read_only_and_reports_addresses(self):
        bus = FakeI2C((0x3C, 0x20))
        self.assertEqual(scan_i2c(bus), ((0x20, 0x3C), None))
        self.assertFalse(bus.locked)

    def test_i2c_failure_does_not_pollute_storage_diagnostics(self):
        with tempfile.TemporaryDirectory() as root:
            jobs = os.path.join(root, "jobs")
            macros = os.path.join(root, "macros")
            os.mkdir(jobs)
            os.mkdir(macros)
            app = PendantApplication.from_config(
                {"controller_mode": "disabled", "jobs_path": jobs,
                 "macros_path": macros, "mcp23017_address": 0x20},
                display=ConsoleDisplay(lambda value: None),
                network_service=MockWiFiService(),
                shared_i2c=FailingI2C(()),
            )
            self.assertEqual(app.state.storage_state, "available")
            self.assertIsNone(app.state.storage_error)
            self.assertEqual(app.state.subsystems["storage"], "OK")
            self.assertEqual(app.state.subsystems["sd"], "NOT PRESENT")
            self.assertEqual(app.state.subsystems["i2c"], "ERROR")
            self.assertIn("OSError", app.state.i2c_error)


class PhysicalInputTests(unittest.TestCase):
    def test_selectors_wheel_and_invalid_transition(self):
        state = PendantState()
        adapter = SyntheticInputAdapter()
        manager = InputManager(state, adapter, counts_per_detent=4)
        adapter.set(axes=("4",), multipliers=("X100",))
        manager.poll(0)
        self.assertIsNone(state.selected_axis)
        self.assertEqual(state.selector_function, "FILES")
        self.assertEqual(state.active_page, "EXPLORER")
        self.assertAlmostEqual(state.jog_increment, 0.1)
        events = []
        for now, pins in enumerate(((0, 0), (0, 1), (1, 1), (1, 0), (0, 0))):
            adapter.set(mpg_a=pins[0], mpg_b=pins[1])
            events.extend(manager.poll(now + 1).events)
        self.assertEqual(events, [ROTATE_CW])
        adapter.set(mpg_a=1, mpg_b=1)
        self.assertEqual(manager.poll(10).events, [])
        self.assertGreater(manager.decoder.invalid_transitions, 0)

    def test_all_axes_off_and_multipliers(self):
        state = PendantState()
        adapter = SyntheticInputAdapter()
        manager = InputManager(state, adapter)
        expected = (("X", "X", "OPERATIONAL"),
                    ("Y", "Y", "OPERATIONAL"),
                    ("Z", "Z", "OPERATIONAL"),
                    ("4", None, "EXPLORER"),
                    ("5", None, "CONFIGURATION"),
                    ("6", None, "PREVIEW"))
        for physical, logical, page in expected:
            adapter.set(axes=(physical,), multipliers=("X1",))
            manager.poll(1)
            self.assertEqual(state.selected_axis, logical)
            self.assertEqual(state.active_page, page)
        for label, increment in (("X1", 0.001), ("X10", 0.01),
                                 ("X100", 0.1)):
            adapter.set(axes=("X",), multipliers=(label,))
            manager.poll(2)
            self.assertAlmostEqual(state.jog_increment, increment)
        adapter.set(axes=())
        manager.poll(3)
        self.assertIsNone(state.selected_axis)

    def test_background_encoder_delta_is_bounded_and_semantic(self):
        state = PendantState()
        adapter = SyntheticInputAdapter()
        manager = InputManager(state, adapter, counts_per_detent=4)
        # Initial selector/step stabilization discards concurrent wheel noise.
        adapter.set(axes=("X",), multipliers=("X1",), mpg_delta=0)
        manager.poll(-1)
        adapter.set(mpg_delta=8)
        self.assertEqual(manager.poll(0).events, [ROTATE_CW, ROTATE_CW])
        adapter.set(mpg_delta=-4)
        self.assertEqual(manager.poll(1).events, ["ROTATE_CCW"])

    def test_button_debounce_short_and_long(self):
        button = DebouncedButton(debounce=0.03, long_press=0.5)
        self.assertEqual(button.update(True, 0), [])
        self.assertIn("press", button.update(True, 0.04))
        self.assertIn("long", button.update(True, 0.55))
        button.update(False, 0.56)
        released = button.update(False, 0.60)
        self.assertIn("release", released)
        self.assertNotIn("short", released)
        button.update(True, 1.0)
        button.update(True, 1.04)
        button.update(False, 1.1)
        released = button.update(False, 1.14)
        self.assertIn("short", released)


class ApplicationInputPipelineTests(unittest.TestCase):
    def make_app(self, root):
        jobs = os.path.join(root, "jobs")
        macros = os.path.join(root, "macros")
        os.mkdir(jobs)
        os.mkdir(macros)
        clock = MutableClock()
        adapter = SyntheticInputAdapter()
        transport = MockTransport()
        app = PendantApplication.from_config(
            {"controller_mode": "mock", "jobs_path": jobs,
             "macros_path": macros, "status_interval": 100,
             "base_increment": 0.001, "jog_feed": 500,
             "mpg_counts_per_detent": 4, "button_debounce": 0.01,
             "button_long_press": 0.2},
            transport=transport, display=ConsoleDisplay(lambda value: None),
            network_service=MockWiFiService([("Lab", -20)]),
            input_adapter=adapter, clock=clock,
        )
        app.state.connection_state = "connected"
        app.state.machine_state = "idle"
        app.state.deadman_enabled = True
        adapter.set(axes=("X",), multipliers=("X10",), deadman=True)
        app.poll()
        return app, adapter, clock

    def rotate_cw(self, app, adapter, clock):
        for a, b in ((0, 0), (0, 1), (1, 1), (1, 0), (0, 0)):
            adapter.set(mpg_a=a, mpg_b=b)
            clock.advance(0.01)
            app.poll()

    def tap(self, app, adapter, clock, name):
        adapter.set(buttons={name: True})
        app.poll()
        clock.advance(0.02)
        app.poll()
        adapter.set(buttons={name: False})
        app.poll()
        clock.advance(0.02)
        app.poll()

    def test_input_manager_is_polled_and_wheel_is_contextual(self):
        with tempfile.TemporaryDirectory() as root:
            app, adapter, clock = self.make_app(root)
            self.rotate_cw(app, adapter, clock)
            self.assertTrue(any(b"$J=" in data for data in app.transport.writes))
            jog_count = sum(b"$J=" in data for data in app.transport.writes)
            self.tap(app, adapter, clock, "SELECT")
            self.assertEqual(app.ui.current_screen, "MAIN_MENU")
            self.rotate_cw(app, adapter, clock)
            self.assertEqual(app.ui.focus["MAIN_MENU"], 1)
            self.assertEqual(sum(b"$J=" in d for d in app.transport.writes),
                             jog_count)
            self.assertGreater(app.state.loop_count, 0)

    def test_physical_selectors_and_relative_activity_reach_view_model(self):
        with tempfile.TemporaryDirectory() as root:
            app, adapter, clock = self.make_app(root)
            adapter.set(axes=("Y",), multipliers=("X100",), deadman=True,
                        mpg_delta=4)
            app.poll()
            model = app.ui.view_model()
            self.assertEqual(model["axis_selector"], "Y")
            self.assertEqual(model["resolution_selector"], "X100")
            self.assertTrue(model["jog_armed"])
            self.assertEqual(model["mpg_activity"], 4)
            self.assertEqual(model["axis_transition_direction"], 1)
            self.assertEqual(model["resolution_transition_direction"], 1)
            adapter.set(axes=("X",), multipliers=("X1",), deadman=True,
                        mpg_delta=-4)
            app.poll()
            reverse = app.ui.view_model()
            self.assertEqual(reverse["axis_transition_direction"], -1)
            self.assertEqual(reverse["resolution_transition_direction"], -1)
            self.assertEqual(reverse["mpg_activity"], -4)
            clock.advance(0.21)
            adapter.set(mpg_delta=0)
            app.poll()
            self.assertEqual(app.ui.view_model()["mpg_activity"], 0)
            self.assertFalse(hasattr(app.state, "mpg_position"))

    def test_off_and_released_jog_hold_immediately_inhibit_motion(self):
        with tempfile.TemporaryDirectory() as root:
            app, adapter, clock = self.make_app(root)
            writes = len(app.transport.writes)
            adapter.set(axes=(), multipliers=("X10",), deadman=False,
                        mpg_delta=4)
            app.poll()
            model = app.ui.view_model()
            self.assertEqual(model["axis_selector"], "OFF")
            self.assertFalse(model["jog_armed"])
            self.assertFalse(model["motion_available"])
            self.assertEqual(len(app.transport.writes), writes)

    def test_page_selectors_revoke_motion_before_contextual_wheel(self):
        with tempfile.TemporaryDirectory() as root:
            app, adapter, _ = self.make_app(root)
            app.controller.queue_jog("X", 0.01, 500)
            app.state.jog_active = True
            before = sum(b"$J=" in data for data in app.transport.writes)
            adapter.set(axes=("4",), multipliers=("X10",), deadman=True,
                        mpg_delta=4)
            app.poll()
            self.assertEqual(app.ui.current_screen, "EXPLORER")
            self.assertEqual(app.state.active_page, "EXPLORER")
            self.assertIsNone(app.state.selected_axis)
            self.assertFalse(app.state.jog_active)
            self.assertFalse(any(kind == "jog" for _, kind in app.controller.queue))
            self.assertEqual(
                sum(b"$J=" in data for data in app.transport.writes), before)

    def test_files_config_and_preview_wheels_are_non_motion(self):
        with tempfile.TemporaryDirectory() as root:
            app, adapter, _ = self.make_app(root)
            for name in ("a.nc", "b.nc"):
                with open(os.path.join(root, "jobs", name), "w") as output:
                    output.write("G0 X0\n")
            baseline = sum(b"$J=" in data for data in app.transport.writes)

            adapter.set(axes=("4",), multipliers=("X1",), deadman=True,
                        mpg_delta=4)
            app.poll()
            self.assertEqual(app.ui.current_screen, "EXPLORER")
            # Fresh wheel rotation after detent settle (same-poll delta dropped).
            adapter.set(mpg_delta=4)
            app.poll()
            self.assertEqual(app.ui.selected_item().value, "b.nc")

            adapter.set(axes=("5",), multipliers=("X1",), deadman=True,
                        mpg_delta=4)
            app.poll()
            self.assertEqual(app.ui.current_screen, "CONFIGURATION")
            adapter.set(mpg_delta=4)
            app.poll()
            self.assertEqual(app.ui.focus["CONFIGURATION"], 1)

            adapter.set(axes=("6",), multipliers=("X100",), deadman=True,
                        mpg_delta=-4)
            app.poll()
            self.assertEqual(app.ui.current_screen, "PREVIEW")
            adapter.set(mpg_delta=-4)
            app.poll()
            self.assertEqual(app.state.preview_wheel_steps, -1)
            self.assertAlmostEqual(app.state.preview_position["X"], -0.1)
            adapter.set(mpg_delta=0, estop=True)
            app.poll()
            details = dict(app.ui.view_model()["details"])
            self.assertEqual(details["Multiplier"], "X100")
            self.assertEqual(details["Remote stop"], "ACTIVE")
            self.assertEqual(
                sum(b"$J=" in data for data in app.transport.writes), baseline)

    def test_returning_to_xyz_restores_motion_only_after_safe_transition(self):
        with tempfile.TemporaryDirectory() as root:
            app, adapter, _ = self.make_app(root)
            adapter.set(axes=("4",), multipliers=("X1",), deadman=True,
                        mpg_delta=4)
            app.poll()
            self.assertEqual(app.ui.current_screen, "EXPLORER")
            adapter.set(axes=("Y",), multipliers=("X1",), deadman=True,
                        mpg_delta=0)
            app.poll()
            self.assertEqual(app.ui.current_screen, "HOME")
            self.assertEqual(app.state.selected_axis, "Y")
            self.assertTrue(app.ui.view_model()["motion_available"])

    def test_estop_view_model_requires_explicit_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            app, _, _ = self.make_app(root)
            app.observe_estop(True)
            self.assertEqual(app.ui.view_model()["estop_state"], "ACTIVE")
            app.observe_estop(False)
            self.assertEqual(app.ui.view_model()["estop_state"],
                             "RECOVERY_REQUIRED")
            app.recover_estop()
            self.assertEqual(app.ui.view_model()["estop_state"], "CLEAR")

    def test_estop_preempts_jog_stream_and_requires_long_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            app, adapter, clock = self.make_app(root)
            job_path = os.path.join(root, "jobs", "job.nc")
            with open(job_path, "w") as output:
                output.write("G0 X1\n")
            app.streamer.start(app.storage.select_job("job.nc"), clock())
            adapter.set(estop=True)
            clock.advance(0.01)
            app.poll()
            self.assertTrue(app.state.estop_latched)
            self.assertEqual(app.state.sd_job_state, "inhibited")
            self.assertEqual(app.ui.active_overlay()[0], "E-STOP")
            self.assertIn(b"\x85", app.transport.writes)
            adapter.set(estop=False)
            clock.advance(0.01)
            app.poll()
            self.assertTrue(app.state.estop_latched)
            adapter.set(buttons={"SELECT": True})
            clock.advance(0.02)
            app.poll()
            clock.advance(0.25)
            app.poll()
            clock.advance(0.25)
            app.poll()
            self.assertFalse(app.state.estop_latched)


class StorageHardwareTests(unittest.TestCase):
    def test_missing_and_empty_storage_are_safe(self):
        with tempfile.TemporaryDirectory() as root:
            missing = SDStorage(os.path.join(root, "missing"))
            self.assertEqual(missing.status, "missing")
            self.assertEqual(missing.list_jobs(), [])
            empty = os.path.join(root, "empty")
            os.mkdir(empty)
            present = SDStorage(empty)
            self.assertEqual(present.status, "available")
            self.assertEqual(present.list_jobs(), [])

    def test_unconfigured_and_incomplete_mount_do_not_import_hardware(self):
        self.assertEqual(mount_from_config({})[1], "unconfigured")
        result = mount_from_config({"sd_enabled": True})
        self.assertEqual(result[1], "mount_error")


class Output:
    value = False


class IndicatorHardwareTests(unittest.TestCase):
    def test_verified_output_adapter_tracks_logical_states(self):
        output = Output()
        indicator = DigitalIndicatorOutput(output)
        self.assertTrue(indicator.update("READY"))
        self.assertTrue(output.value)
        self.assertFalse(indicator.update("READY"))
        self.assertTrue(indicator.update("DISCONNECTED"))
        self.assertFalse(output.value)
