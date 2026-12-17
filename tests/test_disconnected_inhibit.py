import unittest
from types import SimpleNamespace
from src.gcode.streamer import GCodeStreamer
from src.controller.grbl import GRBLController
from src.transport.mock import MockTransport


class DisconnectedInhibitTests(unittest.TestCase):
    def test_disconnected_inhibit_clears_stream_and_closes_job(self):
        state = SimpleNamespace(sd_job_state="streaming", error=None)
        transport = MockTransport(connected=False)
        controller = GRBLController(state, transport)
        streamer = GCodeStreamer(state, controller)
        closed = []
        streamer.job = SimpleNamespace(close=lambda: closed.append(True))
        streamer.awaiting = True
        controller.queue_command("G0 X1", "stream")
        streamer.inhibit()
        streamer.inhibit()
        self.assertEqual(closed, [True])
        self.assertEqual(controller.queue, [])
        self.assertIsNone(streamer.job)
        self.assertFalse(streamer.awaiting)
        self.assertEqual(state.sd_job_state, "inhibited")
        self.assertIn("feed hold not delivered", state.error)
        self.assertEqual(transport.writes, [])

    def test_connected_inhibit_sends_hold(self):
        state = SimpleNamespace(sd_job_state="streaming", error=None)
        transport = MockTransport()
        controller = GRBLController(state, transport)
        streamer = GCodeStreamer(state, controller)
        streamer.inhibit()
        self.assertEqual(transport.writes, [b"!"])
        self.assertEqual(state.sd_job_state, "inhibited")
