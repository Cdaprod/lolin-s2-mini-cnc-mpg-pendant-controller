import unittest
from unittest.mock import patch
from tools import deploy_auto as auto


class AutoTests(unittest.TestCase):
    def test_ambiguous_refused(self):
        with self.assertRaises(auto.deploy.DeployError):
            auto.select([("usb", "/Volumes/CIRCUITPY", None), ("lan", "device.local", 80)])

    def test_lan_dry_run(self):
        with patch.object(auto, "discover", return_value=[("lan", "device.local", 80)]), patch.object(auto.deploy_lan, "main", return_value=0) as run, patch.object(auto, "confirm") as confirm:
            self.assertEqual(auto.main(["--dry-run"]), 0)
            run.assert_called_once_with(["--host", "device.local", "--port", "80"])
            confirm.assert_not_called()

    def test_apply_requires_confirmation(self):
        with patch.object(auto, "discover", return_value=[("lan", "device.local", 80)]), patch.object(auto.deploy_lan, "main", return_value=0) as run, patch.object(auto, "confirm", side_effect=auto.deploy.DeployError("cancelled")):
            self.assertEqual(auto.main(["--apply"]), 1)
            self.assertEqual(run.call_count, 1)

    def test_usb_verify(self):
        with patch.object(auto, "discover", return_value=[("usb", "/Volumes/CIRCUITPY", None)]), patch.object(auto.deploy, "main", return_value=0) as run, patch.dict(auto.os.environ):
            self.assertEqual(auto.main(["--verify"]), 0)
            run.assert_called_once_with(["--verify"])

    def test_lan_apply(self):
        with patch.object(auto, "discover", return_value=[("lan", "device.local", 80)]), patch.object(auto.deploy_lan, "main", return_value=0) as run, patch.object(auto, "confirm") as confirm:
            self.assertEqual(auto.main(["--apply", "--snapshot", "backup"]), 0)
            confirm.assert_called_once()
            self.assertEqual(run.call_args.args[0][-4:], ["--apply", "--machine-isolated", "--snapshot", "backup"])
