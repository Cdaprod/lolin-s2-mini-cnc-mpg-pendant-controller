import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import deploy_lan as lan

class Fake:
    def __init__(self):
        self.files = {"code.py": b"old", "src/a.py": b"old"}
        self.writes = []
    def identity(self):
        return "FIXTURE-UID"
    def get(self, path):
        return self.files.get(path)
    def delete(self, path):
        self.files.pop(path, None)
    def put(self, path, data):
        self.writes.append(path)
        self.files[path] = data

class LanTests(unittest.TestCase):
    def test_guard_before_network(self):
        with patch.object(lan, "Client") as client:
            self.assertEqual(lan.main(["--host", "192.168.1.2", "--apply"]), 1)
            client.assert_not_called()

    def test_entrypoint_last_and_snapshot(self):
        client = Fake()
        desired = {"code.py": b"new", "src/a.py": b"new"}
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "backup"
            lan.execute(client, desired, dict(client.files), snapshot, "abc")
            self.assertEqual(client.writes[0], "code.py")
            self.assertEqual(client.writes[-1], "code.py")
            self.assertEqual((snapshot / "code.py").read_bytes(), b"old")
            self.assertEqual(client.files["code.py"], b"new")

    def test_failure_leaves_maintenance(self):
        client = Fake()
        original = client.put
        def fail(path, data):
            if path == "src/a.py":
                raise OSError("disconnect")
            original(path, data)
        client.put = fail
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(OSError):
                lan.execute(client, {"code.py": b"new", "src/a.py": b"new"},
                            dict(client.files), Path(directory) / "backup", "abc")
        self.assertEqual(client.files["code.py"], lan.MAINTENANCE)

    def test_stale_and_rollback(self):
        client = Fake()
        client.files["src/stale.py"] = b"stale"
        old = dict(client.files)
        old["src/new.py"] = None
        desired = {"code.py": b"new", "src/a.py": b"new", "src/new.py": b"added"}
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "backup"
            lan.execute(client, desired, old, snapshot, "abc")
            self.assertNotIn("src/stale.py", client.files)
            lan.rollback(client, snapshot)
            self.assertEqual(client.files["src/stale.py"], b"stale")
            self.assertNotIn("src/new.py", client.files)
            self.assertEqual(client.files["code.py"], b"old")

    def test_rollback_guard(self):
        with patch.object(lan, "Client") as client:
            self.assertEqual(lan.main(["--host", "192.168.1.2", "--rollback"]), 1)
            client.assert_not_called()


    def test_rollback_refuses_different_uid_before_writing(self):
        client = Fake()
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "backup"
            lan.execute(client, {"code.py": b"new", "src/a.py": b"new"},
                        dict(client.files), snapshot, "abc")
            client.writes.clear()
            client.identity = lambda: "OTHER-UID"
            with self.assertRaisesRegex(lan.deploy.DeployError, "different device"):
                lan.rollback(client, snapshot)
            self.assertEqual(client.writes, [])

    def test_round_display_dependency_preflight_uses_device_bitmap_font(self):
        client = Fake()
        client.files.update({"boot_out.txt": b"CircuitPython XIAO ESP32",
                             "settings.toml": b'MPG_BOARD_PROFILE="xiao_esp32s3"\nMPG_DISPLAY_PROFILE="seeed_round_240"\nMPG_DISPLAY_ENABLED="true"\n',
                             "lib/adafruit_gc9a01a.mpy": b"fixture",
                             "lib/adafruit_bitmap_font/bitmap_font.mpy": b"fixture"})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "code.py").write_bytes(b"new")
            (root / "patterns.py").write_bytes(b"new")
            desired, old = lan.plan(client, root)
            self.assertEqual(set(desired), {"code.py", "patterns.py"})
            del client.files["lib/adafruit_bitmap_font/bitmap_font.mpy"]
            with self.assertRaisesRegex(lan.deploy.DeployError, "adafruit_bitmap_font"):
                lan.plan(client, root)
            self.assertEqual(client.writes, [])
