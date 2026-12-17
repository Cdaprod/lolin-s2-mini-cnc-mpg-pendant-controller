import unittest
from unittest.mock import patch
from tools import deploy_auto as auto


class AutoTests(unittest.TestCase):
    def test_ambiguous_refused(self):
        with self.assertRaises(auto.deploy.DeployError):
            auto.select([("usb", "/Volumes/CIRCUITPY", None), ("lan", "device.local", 80)])

    def test_lan_dry_run(self):
        with patch.object(auto, "discover", return_value=[("lan", "device.local", 80)]), patch.object(auto.deploy_lan, "main", return_value=0) as run:
            self.assertEqual(auto.main(["--dry-run"]), 0)
            run.assert_called_once_with(["--host", "device.local", "--port", "80"])

    def test_default_is_read_only(self):
        with patch.object(auto, "discover", return_value=[("lan", "device.local", 80)]), patch.object(auto.deploy_lan, "main", return_value=0) as run:
            self.assertEqual(auto.main([]), 0)
            run.assert_called_once_with(["--host", "device.local", "--port", "80"])

    def test_usb_verify(self):
        with patch.object(auto, "discover", return_value=[("usb", "/Volumes/CIRCUITPY", None)]), patch.object(auto.deploy, "main", return_value=0) as run, patch.dict(auto.os.environ):
            self.assertEqual(auto.main(["--verify"]), 0)
            run.assert_called_once_with(["--verify"])

    def test_lan_apply(self):
        with patch.object(auto, "discover", return_value=[("lan", "device.local", 80)]), patch.object(auto.deploy_lan, "main", return_value=0) as run:
            self.assertEqual(auto.main(["--apply", "--snapshot", "backup"]), 0)
            self.assertEqual(run.call_args.args[0][-4:], ["--apply", "--machine-isolated", "--snapshot", "backup"])


    def test_bonjour_resolves_ipv4_even_when_hostname_lookup_fails(self):
        outputs = {
            "-B": "20:57:35 Add 2 14 local. _circuitpython._tcp. Seeed Xiao ESP32-S3 Sense",
            "-L": "Seeed._circuitpython._tcp.local. can be reached at pendant.local.:80 (interface 14)",
            "-G": "20:58:35 Add 40000002 14 pendant.local. 192.168.0.93 120",
        }
        def run(command, **kwargs):
            return auto.subprocess.CompletedProcess(command, 0, outputs[command[1]], "")
        with patch.object(auto.shutil, "which", side_effect=lambda name: name == "dns-sd"), patch.object(auto.subprocess, "run", side_effect=run):
            self.assertEqual(auto.mdns_hosts(), [("192.168.0.93", 80)])

    def test_authenticated_lan_aliases_deduplicate_by_uid(self):
        from types import SimpleNamespace
        args = SimpleNamespace(lan=True, usb=False, host=None, port=80)
        with patch.dict(auto.os.environ, {"MPG_API_PASSWORD": "fixture"}), patch.object(auto, "mdns_hosts", return_value=[("pendant.local", 80), ("192.168.0.93", 80)]), patch.object(auto.deploy_lan, "Client") as client:
            client.return_value.identity.return_value = "ABC"
            client.return_value.get.return_value = b"CircuitPython XIAO ESP32"
            self.assertEqual(auto.discover(args), [("lan", "pendant.local", 80)])

    def test_explicit_usb_runtime_only(self):
        with patch.object(auto, "discover", return_value=[("usb", "/Volumes/CIRCUITPY", None)]), patch.object(auto.deploy, "main", return_value=0) as run, patch.dict(auto.os.environ):
            self.assertEqual(auto.main(["--usb", "--apply", "--runtime-only"]), 0)
            self.assertEqual([call.args[0] for call in run.call_args_list],
                             [["--dry-run", "--runtime-only"], ["--runtime-only"]])
