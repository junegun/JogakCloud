"""Offline readiness checks. Never invoke an actual ADB executable."""
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
import json
import subprocess
import unittest
from unittest.mock import call, patch

from jogak import doctor


class DoctorTests(unittest.TestCase):
    usb = "secret-serial device usb:0 model:secret-model transport_id:42\n"
    wifi = "192.0.2.1:5555 device product:ignored transport_id:6\n"

    def stub(self, target, **kwargs):
        p = patch("jogak.doctor." + target, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def setUp(self):
        self.stub("sys.platform", new="darwin")
        self.stub("sys.version_info", new=(3, 10, 1))
        self.which = self.stub("shutil.which", return_value="/secret/path")
        self.adb = self.stub("_read")

    def invoke(self, device=False, as_json=False, lang="en"):
        with redirect_stdout(StringIO()) as out:
            code = doctor.main(Namespace(device=device, json=as_json, lang=lang))
        self.assertNotIn("secret", out.getvalue())
        self.assertNotIn("192.0.2.", out.getvalue())
        return code, out.getvalue()

    def test_host_checks_only_executable_presence_and_redis_client_is_optional(self):
        self.which.side_effect = {"adb": "/secret/path", "redis-cli": None}.get
        result = doctor.report()
        self.assertEqual(result, dict(
            schema_version=1, scope="host", ready=True, status="host_ready", platform="macos",
            python="3.10.1", adb=True, redis_cli=False, authorized_usb=None, arm64=None,
            next_step="Connect one ARM64 phone by USB and run jogak doctor --device."))
        code, output = self.invoke(lang="ko")
        self.assertEqual(code, 0)
        self.assertIn("선택 사항", output)
        self.assertIn("jogak doctor --device --lang ko", output)
        self.adb.assert_not_called()

    def test_missing_host_requirements_block_device_requests(self):
        with patch("sys.platform", "win32"):
            self.assertEqual(doctor.report(check_device=True)["status"], "unsupported_os")
        with patch("sys.version_info", (3, 9, 9)):
            self.assertEqual(doctor.report(check_device=True)["status"], "python_too_old")
        self.which.return_value = None
        code, output = self.invoke(device=True, as_json=True)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output)["status"], "adb_missing")
        self.adb.assert_not_called()

    def test_device_json_redacts_usb_and_wireless_identifiers(self):
        self.adb.side_effect = [self.wifi + self.usb, "armeabi-v7a,arm64-v8a"]
        code, output = self.invoke(device=True, as_json=True, lang="ko")
        self.assertEqual(code, 0)
        result = json.loads(output)
        self.assertEqual(result["scope"], "device")
        self.assertEqual(result["status"], "device_ready")
        self.assertIn("jogak run redis", result["next_step"])
        self.assertEqual(result["authorized_usb"], 1)
        self.assertTrue(result["arm64"])
        self.assertEqual(self.adb.call_args_list, [
            call(["adb", "devices", "-l"]),
            call(["adb", "-t", "42", "shell", "-T", "getprop", "ro.product.cpu.abilist"])])

    def test_no_probe_without_a_unique_pinned_transport(self):
        for text, expected, count in [
                (self.wifi, "no_usb", 0),
                ("secret unauthorized usb:0", "unauthorized", 0),
                ("secret offline usb:0", "offline", 0),
                (self.usb + self.usb, "multiple_usb", 2),
                (self.usb.replace("42", "bad"), "transport_unavailable", 1)]:
            with self.subTest(status=expected):
                self.adb.reset_mock()
                self.adb.return_value = "List of devices attached\n" + text
                result = doctor.report(check_device=True)
                self.assertFalse(result["ready"])
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["authorized_usb"], count)
                self.assertIsNone(result["arm64"])
                self.adb.assert_called_once_with(["adb", "devices", "-l"])

    def test_abi_is_required_and_must_match_exactly(self):
        for abi, status, arm64 in [("", "abi_unavailable", None),
                                   ("arm64-v8ax,armeabi", "arm64_required", False)]:
            with self.subTest(status=status):
                self.adb.side_effect = [self.usb, abi]
                code, output = self.invoke(device=True, as_json=True)
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(output)["status"], status)
                self.assertIs(json.loads(output)["arm64"], arm64)

    def test_errors_do_not_expose_debug_output(self):
        for exc, expected in [
                (RuntimeError("secret from adb"), "adb_error"),
                (FileNotFoundError("/secret/path"), "adb_error"),
                (subprocess.TimeoutExpired("secret", 1), "adb_timeout")]:
            with self.subTest(error=type(exc)):
                self.adb.side_effect = exc
                code, output = self.invoke(device=True, as_json=True)
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(output)["status"], expected)
                self.assertEqual(self.invoke(device=True, lang="ko")[0], 1)
