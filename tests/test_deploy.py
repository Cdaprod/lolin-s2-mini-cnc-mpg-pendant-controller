import contextlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools import deploy


TEMPLATE = '''# schema
MPG_HARDWARE_PROFILE=""
MPG_BOARD_PROFILE=""
MPG_DISPLAY_PROFILE=""
MPG_DISPLAY_ENABLED="false"
MPG_PIN_A="GPIO39"
MPG_PIN_B="GPIO40"
MPG_TOUCH_ENABLED=true
CIRCUITPY_WIFI_SSID=""
CIRCUITPY_WIFI_PASSWORD=""
MPG_HOSTNAME="cdaprod-cnc-pendant"
MPG_NEW_SETTING="default"
'''


class ReconciliationTests(unittest.TestCase):
    def test_runtime_entrypoint_is_written_after_its_dependencies(self):
        files = {"code.py", "src/diagnostics.py", "src/app.py"}
        ordered = deploy.runtime_write_order(files)
        self.assertEqual(ordered[-1], "code.py")
        self.assertLess(ordered.index("src/diagnostics.py"),
                        ordered.index("code.py"))

    def fixture(self, local="", device=""):
        temporary = tempfile.TemporaryDirectory()
        root = Path(temporary.name)
        (root / "template.toml").write_text(TEMPLATE, encoding="utf-8")
        if local:
            (root / "local.toml").write_text(local, encoding="utf-8")
        if device:
            (root / "device.toml").write_text(device, encoding="utf-8")
        self.addCleanup(temporary.cleanup)
        return root

    def reconcile(self, root, apply=False, secrets=False):
        return deploy.reconcile(root / "template.toml", root / "local.toml",
                                root / "device.toml", apply, secrets)

    def test_optional_web_workflow_credentials_require_opt_in(self):
        root = self.fixture()
        (root / "local.toml").write_text(
            'CIRCUITPY_WEB_API_PASSWORD="test-only"\nCIRCUITPY_WEB_API_PORT=80\n')
        values, _, _ = self.reconcile(root)
        self.assertNotIn("CIRCUITPY_WEB_API_PASSWORD", values)
        self.assertNotIn("CIRCUITPY_WEB_API_PORT", values)
        values, _, _ = self.reconcile(root, True, True)
        self.assertEqual(values["CIRCUITPY_WEB_API_PASSWORD"], '"test-only"')
        self.assertEqual(values["CIRCUITPY_WEB_API_PORT"], "80")

    def test_blank_device_receives_complete_schema(self):
        root = self.fixture()
        values, order, actions = self.reconcile(root)
        self.assertEqual(set(values), set(deploy.parse_settings(
            root / "template.toml")[0]))
        self.assertTrue(all(action == "add-default" for action, _ in actions))
        rendered = deploy.render_settings(root / "template.toml", values, order)
        self.assertEqual(rendered.count("MPG_NEW_SETTING="), 1)

    def test_tracked_schema_covers_direct_configuration_keys(self):
        source = (deploy.ROOT / "src/config.py").read_text(encoding="utf-8")
        consumed = set(re.findall(
            r'_get(?:_int|_float|_bool)?\(\s*"([A-Z0-9_]+)"', source))
        # Prefix-based maps are represented by their expanded settings.
        consumed = {key for key in consumed if not key.endswith("_")}
        schema = deploy.parse_settings(
            deploy.ROOT / "settings.toml.example", required=True)[0]
        self.assertEqual(consumed - set(schema), set())

    def test_device_values_and_wifi_credentials_survive(self):
        root = self.fixture(
            local='MPG_HOSTNAME="local"\nCIRCUITPY_WIFI_PASSWORD="new"\n',
            device='MPG_HOSTNAME="device"\nCIRCUITPY_WIFI_SSID="Shop"\n'
                   'CIRCUITPY_WIFI_PASSWORD="secret"\n')
        values, _, _ = self.reconcile(root)
        self.assertEqual(values["MPG_HOSTNAME"], '"device"')
        self.assertEqual(values["CIRCUITPY_WIFI_SSID"], '"Shop"')
        self.assertEqual(values["CIRCUITPY_WIFI_PASSWORD"], '"secret"')
        self.assertEqual(values["MPG_NEW_SETTING"], '"default"')

    def test_local_populates_missing_and_explicit_sync_updates_non_secret(self):
        root = self.fixture(local='MPG_HOSTNAME="local"\n',
                            device='MPG_HOSTNAME="device"\n')
        values, _, _ = self.reconcile(root)
        self.assertEqual(values["MPG_HOSTNAME"], '"device"')
        values, _, _ = self.reconcile(root, apply=True)
        self.assertEqual(values["MPG_HOSTNAME"], '"local"')
        root = self.fixture(local='MPG_BOARD_PROFILE="xiao_esp32s3"\n')
        values, _, _ = self.reconcile(root)
        self.assertEqual(values["MPG_BOARD_PROFILE"], '"xiao_esp32s3"')


    def test_xiao_old_defaults_migrate_without_losing_wifi(self):
        root = self.fixture(
            device='MPG_BOARD_PROFILE="xiao_esp32s3"\n'
                   'MPG_PIN_A="GPIO42"\nMPG_PIN_B="GPIO41"\n'
                   'MPG_TOUCH_ENABLED=false\n'
                   'CIRCUITPY_WIFI_PASSWORD="secret"\n')
        (root / "template.toml").write_text(
            (deploy.ROOT / "settings.toml.example").read_text(encoding="utf-8"),
            encoding="utf-8")
        values, _, actions = self.reconcile(root)
        assert values["MPG_PIN_A"] == '"GPIO39"'
        assert values["MPG_PIN_B"] == '"GPIO40"'
        assert values["MPG_TOUCH_ENABLED"] == "true"
        assert values["CIRCUITPY_WIFI_PASSWORD"] == '"secret"'
        assert ("migrate-default", "MPG_PIN_A") in actions

    def test_old_device_mirror_true_is_safely_reset_without_losing_wifi(self):
        root = self.fixture(
            device='MPG_BOARD_PROFILE="xiao_esp32s3"\n'
                   'MPG_MIRROR_ENABLED="true"\n'
                   'CIRCUITPY_WIFI_SSID="Lab"\n'
                   'CIRCUITPY_WIFI_PASSWORD="private"\n')
        (root / "template.toml").write_text(
            (deploy.ROOT / "settings.toml.example").read_text(encoding="utf-8"),
            encoding="utf-8")
        values, _, actions = self.reconcile(root)
        self.assertEqual(values["MPG_MIRROR_ENABLED"], '"false"')
        self.assertIn(("sync-default", "MPG_MIRROR_ENABLED"), actions)
        self.assertEqual(values["CIRCUITPY_WIFI_SSID"], '"Lab"')
        self.assertEqual(values["CIRCUITPY_WIFI_PASSWORD"], '"private"')
        (root / "local.toml").write_text(
            'MPG_MIRROR_ENABLED="true"\n', encoding="utf-8")
        explicit, _, _ = self.reconcile(root, apply=True)
        self.assertEqual(explicit["MPG_MIRROR_ENABLED"], '"true"')

    def test_chsc6x_does_not_require_cst8xx_dependency(self):
        settings = {"MPG_DISPLAY_PROFILE": '""',
                    "MPG_TOUCH_ENABLED": "true",
                    "MPG_TOUCH_DRIVER": '"chsc6x"'}
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(
                deploy.dependency_problems(settings, root=Path(directory)), [])

    def test_sd_remains_disabled_until_explicitly_enabled(self):
        root = self.fixture(
            local='',
            device='MPG_BOARD_PROFILE="xiao_esp32s3"\n'
                   'MPG_SD_ENABLED="true"\n'
                   'CIRCUITPY_WIFI_PASSWORD="private"\n')
        (root / "template.toml").write_text(
            (deploy.ROOT / "settings.toml.example").read_text(encoding="utf-8"),
            encoding="utf-8")
        values, _, actions = self.reconcile(root)
        self.assertEqual(values["MPG_SD_ENABLED"], '"false"')
        self.assertIn(("sync-default", "MPG_SD_ENABLED"), actions)
        self.assertEqual(values["CIRCUITPY_WIFI_PASSWORD"], '"private"')
        (root / "local.toml").write_text('MPG_SD_ENABLED="true"\n',
                                         encoding="utf-8")
        values, _, _ = self.reconcile(root, apply=True)
        self.assertEqual(values["MPG_SD_ENABLED"], '"true"')

    def test_custom_device_encoder_pins_are_not_overwritten(self):
        root = self.fixture(
            device='MPG_BOARD_PROFILE="xiao_esp32s3"\n'
                   'MPG_PIN_A="GPIO12"\nMPG_PIN_B="GPIO13"\n')
        values, _, _ = self.reconcile(root)
        assert values["MPG_PIN_A"] == '"GPIO12"'
        assert values["MPG_PIN_B"] == '"GPIO13"'

    def test_secret_sync_requires_separate_authorization(self):
        root = self.fixture(local='CIRCUITPY_WIFI_PASSWORD="new"\n',
                            device='CIRCUITPY_WIFI_PASSWORD="old"\n')
        values, _, _ = self.reconcile(root, apply=True)
        self.assertEqual(values["CIRCUITPY_WIFI_PASSWORD"], '"old"')
        values, _, _ = self.reconcile(root, apply=True, secrets=True)
        self.assertEqual(values["CIRCUITPY_WIFI_PASSWORD"], '"new"')

    def test_duplicate_and_malformed_settings_fail(self):
        root = self.fixture(device='MPG_HOSTNAME="one"\nMPG_HOSTNAME="two"\n')
        with self.assertRaises(deploy.DeployError):
            self.reconcile(root)
        root = self.fixture(device='this is not TOML\n')
        before = (root / "device.toml").read_bytes()
        with self.assertRaises(deploy.DeployError):
            self.reconcile(root)
        self.assertEqual((root / "device.toml").read_bytes(), before)

    def test_supported_profiles_are_independent_and_legacy_is_not_default(self):
        for board, display in (("xiao_esp32s3", "seeed_round_240"),
                               ("xiao_esp32s3", ""),
                               ("lolin_s2_mini_v1", "")):
            root = self.fixture(local=(
                'MPG_BOARD_PROFILE="{}"\nMPG_DISPLAY_PROFILE="{}"\n'.format(
                    board, display)))
            values, _, _ = self.reconcile(root)
            self.assertEqual(deploy.literal_value(values["MPG_BOARD_PROFILE"]),
                             board)
            self.assertEqual(deploy.literal_value(values["MPG_DISPLAY_PROFILE"]),
                             display)
        defaults = deploy.parse_settings(root / "template.toml")[0]
        self.assertEqual(defaults["MPG_HARDWARE_PROFILE"], '""')

    def test_round_display_dependency_inventory_is_enforced(self):
        settings = {"MPG_DISPLAY_PROFILE": '"seeed_round_240"',
                    "MPG_DISPLAY_ENABLED": '"true"'}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertTrue(deploy.dependency_problems(settings, root=root))
            (root / "lib").mkdir()
            (root / "lib/adafruit_gc9a01a.mpy").write_bytes(b"driver")
            self.assertIn("adafruit_bitmap_font",
                          deploy.dependency_problems(settings, root=root)[0])
            (root / "lib/adafruit_bitmap_font").mkdir()
            (root / "lib/adafruit_bitmap_font/bitmap_font.mpy").write_bytes(
                b"font loader")
            self.assertEqual(deploy.dependency_problems(settings, root=root), [])

    def test_enabled_touch_requires_cst8xx_dependency(self):
        settings = {"MPG_DISPLAY_PROFILE": '""',
                    "MPG_TOUCH_ENABLED": "true",
                    "MPG_TOUCH_DRIVER": '"cst8xx"'}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertIn("adafruit_cst8xx",
                          deploy.dependency_problems(settings, root=root)[0])
            (root / "lib").mkdir()
            (root / "lib/adafruit_cst8xx.mpy").write_bytes(b"driver")
            self.assertEqual(deploy.dependency_problems(settings, root=root), [])

    def test_boot_workaround_is_not_managed_runtime(self):
        self.assertNotIn("boot.py", deploy.runtime_files())
        self.assertFalse(deploy.managed_path("boot.py"))
        self.assertTrue(deploy.historical_managed_path("boot.py"))

    def test_deployment_skips_byte_identical_runtime_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root, target = Path(directory) / "source", Path(directory) / "target"
            (root / "src").mkdir(parents=True)
            (target / "src").mkdir(parents=True)
            (root / "src/app.py").write_bytes(b"same")
            (target / "src/app.py").write_bytes(b"same")
            (root / "src/changed.py").write_bytes(b"new")
            (target / "src/changed.py").write_bytes(b"old")
            self.assertEqual(deploy.changed_runtime_files(
                ["src/app.py", "src/changed.py"], target, root),
                ["src/changed.py"])

class DeploymentCLITests(unittest.TestCase):
    def run_cli(self, target, *arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"CIRCUITPY": str(target)}), \
                patch.object(deploy, "mounted_filesystems",
                             return_value={os.path.realpath(str(target))}), \
                patch.object(deploy, "diskutil_confirms_mount",
                             return_value=True), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = deploy.main(list(arguments))
        return SimpleNamespace(returncode=code, stdout=stdout.getvalue(),
                               stderr=stderr.getvalue())

    @staticmethod
    def mark_circuitpython(target):
        (Path(target) / "boot_out.txt").write_text(
            "Adafruit CircuitPython 10.3.1\nSeeed XIAO ESP32S3\n",
            encoding="utf-8")
        # The Seeed profile now enables touch by default, so a deployment
        # fixture must include the CST8xx dependency on its simulated drive.
        lib = Path(target) / "lib"
        lib.mkdir(exist_ok=True)
        (lib / "adafruit_cst8xx.mpy").write_bytes(b"test-driver")
        (lib / "adafruit_gc9a01a.mpy").write_bytes(b"test-display-driver")

    def test_missing_circuitpy_fails_safely(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing"
            result = self.run_cli(missing, "--dry-run")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("drive not found", result.stderr)

    def test_dry_run_makes_no_changes_and_redacts_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            settings = target / "settings.toml"
            settings.write_text('CIRCUITPY_WIFI_PASSWORD="TopSecret"\n',
                                encoding="utf-8")
            before = settings.read_bytes()
            result = self.run_cli(target, "--dry-run")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(settings.read_bytes(), before)
            self.assertNotIn("TopSecret", result.stdout)
            self.assertIn("<redacted>", result.stdout)
            self.assertFalse((target / deploy.MANIFEST_NAME).exists())

    def test_deploy_is_idempotent_writes_backup_manifest_and_verifies(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            (target / "settings.toml").write_text(
                'CIRCUITPY_WIFI_SSID="Shop"\n'
                'CIRCUITPY_WIFI_PASSWORD="secret"\n'
                'MPG_BOARD_PROFILE="xiao_esp32s3"\n'
                'MPG_DISPLAY_PROFILE=""\n', encoding="utf-8")
            first = self.run_cli(target)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertTrue((target / "settings.toml.bak").is_file())
            manifest = json.loads((target / deploy.MANIFEST_NAME).read_text())
            self.assertIn(os.path.join("src", "network.py"),
                          manifest["managed_files"])
            deployed = (target / "settings.toml").read_text()
            self.assertEqual(deployed.count("MPG_BOARD_PROFILE="), 1)
            self.assertIn('CIRCUITPY_WIFI_PASSWORD="secret"', deployed)
            second = self.run_cli(target)
            self.assertEqual(second.returncode, 0, second.stderr)
            verified = self.run_cli(target, "--verify")
            self.assertEqual(verified.returncode, 0, verified.stderr)

    def test_runtime_only_deploy_preserves_settings_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            settings = target / "settings.toml"
            settings.write_bytes(
                b'# user-owned settings\nMPG_INPUTS_ENABLED="false"\n'
                b'MPG_CONTROLLER_MODE="disabled"\nMPG_SD_ENABLED="false"\n'
                b'CIRCUITPY_WIFI_PASSWORD="private-value"\n')
            before = settings.read_bytes()
            result = self.run_cli(target, "--runtime-only")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(settings.read_bytes(), before)
            self.assertFalse((target / "settings.toml.bak").exists())
            self.assertNotIn("private-value", result.stdout)
            self.assertIn("preserve     settings.toml", result.stdout)
            verified = self.run_cli(target, "--verify")
            self.assertEqual(verified.returncode, 0, verified.stderr)

    def test_runtime_only_requires_existing_settings_and_rejects_overrides(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            missing = self.run_cli(target, "--runtime-only")
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("settings file not found", missing.stderr)
            (target / "settings.toml").write_text(
                'MPG_INPUTS_ENABLED="false"\n', encoding="utf-8")
            before = (target / "settings.toml").read_bytes()
            override = self.run_cli(target, "--runtime-only",
                                    "--apply-local-settings")
            self.assertNotEqual(override.returncode, 0)
            self.assertIn("cannot be combined", override.stderr)
            self.assertEqual((target / "settings.toml").read_bytes(), before)

    def test_read_only_preflight_refuses_before_any_write(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            settings = target / "settings.toml"
            settings.write_text('MPG_BOARD_PROFILE="xiao_esp32s3"\n',
                                encoding="utf-8")
            def snapshot():
                return {path.relative_to(target).as_posix():
                        None if path.is_dir() else path.read_bytes()
                        for path in target.rglob("*")}
            before = snapshot()
            with patch.object(deploy, "target_is_writable", return_value=False):
                result = self.run_cli(target)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("mounted read-only", result.stderr)
            self.assertEqual(
                snapshot(), before)
            self.assertFalse(any(target.rglob("*.tmp")))

    def test_verify_detects_feature_configuration_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            result = self.run_cli(target)
            self.assertEqual(result.returncode, 0, result.stderr)
            settings = target / "settings.toml"
            content = settings.read_text(encoding="utf-8")
            self.assertIn('MPG_SD_ENABLED="false"', content)
            settings.write_text(content.replace(
                'MPG_SD_ENABLED="false"',
                'MPG_SD_ENABLED="true"', 1), encoding="utf-8")
            verified = self.run_cli(target, "--verify")
            self.assertNotEqual(verified.returncode, 0)
            self.assertIn("configuration mismatch: MPG_SD_ENABLED",
                          verified.stderr)

    def test_previous_boot_manifest_is_safely_reconciled(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            (target / "settings.toml").write_text(
                'MPG_BOARD_PROFILE="xiao_esp32s3"\n'
                'MPG_DISPLAY_PROFILE=""\n', encoding="utf-8")
            (target / "boot.py").write_text("import storage\n", encoding="utf-8")
            (target / deploy.MANIFEST_NAME).write_text(json.dumps({
                "format": 1,
                "managed_files": ["boot.py", "code.py", "patterns.py"],
            }), encoding="utf-8")

            dry_run = self.run_cli(target, "--dry-run")
            self.assertEqual(dry_run.returncode, 0, dry_run.stderr)
            self.assertIn("runtime:  remove-managed boot.py", dry_run.stdout)
            self.assertTrue((target / "boot.py").exists())

            old_verify = self.run_cli(target, "--verify")
            self.assertNotEqual(old_verify.returncode, 0)
            self.assertNotIn("unsafe managed path", old_verify.stderr)

            applied = self.run_cli(target)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertFalse((target / "boot.py").exists())
            manifest = json.loads(
                (target / deploy.MANIFEST_NAME).read_text(encoding="utf-8"))
            self.assertNotIn("boot.py", manifest["managed_files"])
            verified = self.run_cli(target, "--verify")
            self.assertEqual(verified.returncode, 0, verified.stderr)

    def test_verify_detects_missing_runtime_file_and_dependency(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            self.mark_circuitpython(target)
            (target / "lib" / "adafruit_gc9a01a.mpy").unlink()
            (target / "settings.toml").write_text(
                'MPG_HARDWARE_PROFILE=""\nMPG_BOARD_PROFILE="xiao_esp32s3"\n'
                'MPG_DISPLAY_PROFILE="seeed_round_240"\n'
                'MPG_DISPLAY_ENABLED="true"\n', encoding="utf-8")
            (target / deploy.MANIFEST_NAME).write_text(json.dumps({
                "managed_files": ["code.py"]
            }), encoding="utf-8")
            result = self.run_cli(target, "--verify")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing runtime file", result.stderr)
            self.assertIn("missing dependency", result.stderr)

    def test_manifest_cannot_remove_paths_outside_managed_runtime(self):
        unsafe_values = ("../settings.toml", "/etc/passwd", 7, None,
                         "other-root.py", "src/../settings.toml")
        for unsafe in unsafe_values:
            with self.subTest(unsafe=unsafe), tempfile.TemporaryDirectory() as directory:
                target = Path(directory)
                self.mark_circuitpython(target)
                (target / deploy.MANIFEST_NAME).write_text(json.dumps({
                    "managed_files": [unsafe]
                }), encoding="utf-8")
                result = self.run_cli(target, "--verify")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("unsafe managed path", result.stderr)


class TargetValidationTests(unittest.TestCase):
    def volume(self, boot=True):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        target = Path(temporary.name)
        if boot:
            (target / "boot_out.txt").write_text(
                "Adafruit CircuitPython 10.3.1\n", encoding="utf-8")
        return target

    def test_genuine_mount_requires_circuitpython_identity(self):
        target = self.volume()
        self.assertEqual(deploy.validate_target(target, "Linux", {target}), target)
        with self.assertRaisesRegex(deploy.DeployError, "boot_out.txt missing"):
            missing_boot = self.volume(boot=False)
            deploy.validate_target(missing_boot, "Linux", {missing_boot})

    def test_ordinary_and_stale_directories_are_refused(self):
        target = self.volume()
        with self.assertRaisesRegex(deploy.DeployError, "ordinary or stale"):
            deploy.validate_target(target, "Linux", set())
        missing = target / "missing"
        with self.assertRaisesRegex(deploy.DeployError, "drive not found"):
            deploy.validate_target(missing, "Linux", set())

    def test_diskutil_timeout_is_bounded_and_not_confirmation(self):
        with patch.object(deploy, "_run_inspection", return_value=None):
            self.assertIsNone(deploy.diskutil_confirms_mount("/Volumes/CIRCUITPY"))

    def test_macos_stuck_state_prints_recovery_but_normal_does_not(self):
        with patch.object(deploy, "diskarbitrationd_state", return_value="Us"):
            message = deploy.mount_diagnostic("Darwin")
            self.assertIn(deploy.MACOS_RECOVERY_COMMAND, message)
        with patch.object(deploy, "diskarbitrationd_state", return_value="Ss"):
            self.assertIsNone(deploy.mount_diagnostic("Darwin"))
        with patch.object(deploy, "diskarbitrationd_state") as state:
            self.assertIsNone(deploy.mount_diagnostic("Linux"))
            state.assert_not_called()


if __name__ == "__main__":
    unittest.main()
