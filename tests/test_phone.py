"""Offline tests for the Android dashboard command. No browser or adb required."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import unittest
from unittest.mock import call, patch

from jogak.__main__ import main
from jogak.device import Device


class PhoneTests(unittest.TestCase):
    path = "/" + "a8" * 32 + "/"
    reply = "Result: Bundle[{url=http://127.0.0.1:17861" + path + "}]"

    def stub(self, target, **kwargs):
        p = patch(target, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def setUp(self):
        self.device = Device("42", "demo")
        self.connect = self.stub("jogak.phone.Device.connect", return_value=self.device)
        self.shell = self.stub("jogak.phone.Device.shell", return_value=self.reply)
        self.adb = self.stub("jogak.service._read", side_effect=[
            "53123", "phone tcp:18022 tcp:37313\nphone tcp:53123 tcp:17861", ""])
        self.state = self.stub("jogak.phone._read", return_value="device")
        self.http = self.stub("jogak.phone.HTTPConnection")
        self.response = self.http.return_value.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"standalone":true,"services":[]}'
        self.open = self.stub("jogak.phone.webbrowser.open", return_value=True)
        self.sleep = self.stub("jogak.phone.time.sleep", side_effect=KeyboardInterrupt)
        self.stub("jogak.__main__.pull", side_effect=AssertionError("No image pull"))

    def run_cli(self, *args):
        self.out, self.err = StringIO(), StringIO()
        with redirect_stdout(self.out), redirect_stderr(self.err):
            code = main(["--model", "demo", "phone", *args])
        self.assertNotIn(self.path, self.err.getvalue())
        self.assertNotIn("Bundle", self.out.getvalue() + self.err.getvalue())
        return code

    def test_open_only_verified_panel_and_release_own_port_on_ctrl_c(self):
        self.assertEqual(self.run_cli(), 130)
        self.connect.assert_called_once_with("demo")
        self.shell.assert_called_once_with(
            "content call --uri content://dev.jogak.cloud.panel --method panel", timeout=6)
        self.http.assert_called_once_with("127.0.0.1", 53123, timeout=5)
        self.http.return_value.request.assert_called_once_with(
            "GET", self.path + "status", headers={"X-JogakCloud": "1"})
        self.http.return_value.close.assert_called_once()
        url = f"http://127.0.0.1:53123{self.path}#usb"
        self.open.assert_called_once_with(url)
        self.assertIn(url, self.out.getvalue())
        self.assertEqual(self.adb.call_args_list, [
            call(self.device.adb + ["forward", "tcp:0", "tcp:17861"]),
            call(self.device.adb + ["forward", "--list"]),
            call(self.device.adb + ["forward", "--remove", "tcp:53123"])])

    def test_fallback_port_and_no_open_with_disconnect(self):
        self.shell.return_value = self.reply.replace("17861", "41027")
        self.adb.side_effect = ["53123", "phone tcp:53123 tcp:41027", ""]
        self.sleep.side_effect = None
        self.state.return_value = "offline"
        self.assertEqual(self.run_cli("--no-open"), 1)
        self.state.assert_called_once_with(self.device.adb + ["get-state"], timeout=5)
        self.open.assert_not_called()
        self.assertIn(f"127.0.0.1:53123{self.path}", self.out.getvalue())
        self.assertIn("disconnected", self.err.getvalue())
        self.assertIn("tcp:41027", self.adb.call_args_list[0].args[0])
        self.assertIn("--remove", self.adb.call_args.args[0])

    def test_reject_missing_untrusted_or_malformed_panel(self):
        for body in ("Result: Bundle[{}]", self.reply.replace("127.0.0.1", "example.com"),
                     self.reply.replace("17861", "1023"), self.reply.replace("17861", "65536"),
                     self.reply.replace(self.path, "/not-a-token/"), self.reply + "?extra"):
            with self.subTest(body=body):
                self.shell.return_value = body
                self.assertEqual(self.run_cli(), 1)
                self.assertEqual(self.out.getvalue(), "")
        self.shell.side_effect = RuntimeError(self.reply)
        self.assertEqual(self.run_cli(), 1)
        self.adb.assert_not_called()
        self.http.assert_not_called()
        self.open.assert_not_called()

    def test_wrong_dashboard_rejected_before_printing_or_opening(self):
        self.response.read.return_value = b'{"standalone":false}'
        self.assertEqual(self.run_cli(), 1)
        self.open.assert_not_called()
        self.assertEqual(self.out.getvalue(), "")
        self.assertIn("--remove", self.adb.call_args.args[0])

    def test_browser_failure_does_not_dump_browser_command(self):
        self.open.side_effect = OSError("raw " + self.path)
        self.assertEqual(self.run_cli(), 130)
        self.assertIn("Open the address", self.out.getvalue())
        self.assertNotIn("raw", self.out.getvalue() + self.err.getvalue())
