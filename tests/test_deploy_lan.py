import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import deploy_lan as lan

class Fake:
    def __init__(self):
        self.files = {"code.py": b"old", "src/a.py": b"old"}
        self.writes = []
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
