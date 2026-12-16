"""Offline checks for the foreground Redis profile and its client."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from jogak import service
from jogak.__main__ import main
from jogak.device import Device


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.device = Device("101", "demo")

    def test_alias_uses_pinned_image_and_runs_server(self):
        fake = {"config": {}, "digest": service.IMAGE.split("@")[1], "layers": []}
        with patch("jogak.__main__.pull", return_value=fake) as pull, \
             patch("jogak.__main__.unpack"), patch("jogak.__main__.plan") as plan, \
             patch("jogak.__main__.Device.connect") as connect, \
             patch("jogak.service.serve") as serve, patch("sys.stderr", io.StringIO()):
            self.assertEqual(main(["--cache",str(self.cache),"run","redis"]), 0)
            pull.assert_called_once_with(service.IMAGE, self.cache)
            self.assertEqual(plan.call_args.args[1], [service.SERVER])
            self.assertIs(serve.call_args.args[0], connect.return_value)
            self.assertIsNone(serve.call_args.args[-1])

    def test_other_images_require_explicit_command(self):
        with patch("jogak.__main__.pull") as pull, patch("sys.stderr", io.StringIO()):
            self.assertEqual(main(["run","other"]), 1)
            pull.assert_not_called()

    def test_concurrent_run_does_not_remove_the_active_session(self):
        with service.session(self.cache) as path:
            path.write_text("original")
            with self.assertRaisesRegex(RuntimeError, "already running"):
                with service.session(self.cache):
                    self.fail("duplicate service")
            self.assertEqual(path.read_text(), "original")
        self.assertFalse(path.exists())

    def test_client_refuses_stale_endpoint(self):
        with service.session(self.cache) as path:
            pass
        path.write_text("{}")
        with self.assertRaises(RuntimeError), patch("subprocess.run", side_effect=AssertionError):
            service.client(self.cache, ["PING"])

    def test_client_uses_fresh_password_outside_argv(self):
        with service.session(self.cache) as path, patch("subprocess.run") as execute:
            path.write_text(json.dumps({"port":41123, "password":"unit-test-value"}))
            execute.return_value.returncode = 0
            self.assertEqual(service.client(self.cache, ["PING"]), 0)
            self.assertEqual(execute.call_args.args[0], ["redis-cli","-h","127.0.0.1","-p","41123","PING"])
            self.assertEqual(execute.call_args.kwargs["env"]["REDISCLI_AUTH"], "unit-test-value")
            with self.assertRaises(ValueError):
                service.client(self.cache, ["-h","bad"])

    def test_ctrl_c_removes_only_own_forward(self):
        lines = "phone tcp:18022 tcp:37313\nphone tcp:52111 tcp:46222"
        with patch("jogak.service._read", side_effect=["52111",lines,""]) as read:
            with self.assertRaises(KeyboardInterrupt):
                with service.forward(self.device,46222) as port:
                    self.assertEqual(port,52111)
                    raise KeyboardInterrupt
            self.assertEqual(read.call_args.args[0], self.device.adb+["forward","--remove","tcp:52111"])

    def test_reassigned_forward_is_left_intact(self):
        with patch("jogak.service._read", side_effect=["52111","phone tcp:52111 tcp:1234"]) as read:
            with service.forward(self.device,46222):
                pass
            self.assertEqual(read.call_count, 2)

    def test_require_successful_auth_and_ping(self):
        with patch("socket.create_connection") as create:
            conn = create.return_value.__enter__.return_value
            conn.makefile.return_value = io.BytesIO(b"+OK\r\n+PONG\r\n")
            service.ping(1234,"test")
            conn.makefile.return_value = io.BytesIO(b"-NOAUTH\r\n+PONG\r\n")
            with self.assertRaises(RuntimeError):
                service.ping(1234,"test")

    def test_supervisor_closes_stdin_on_interrupt(self):
        plan = MagicMock()
        plan.commands = {"redis-server": ["./loader","./bin/redis-server"]}
        base = "/data/local/tmp/jogak-" + "a"*24
        with patch("jogak.service.subprocess.Popen") as popen, \
             patch("select.select",return_value=([True],[],[])):
            child = popen.return_value.__enter__.return_value
            child.stdout.readline.return_value = b"READY 2233\n"
            with self.assertRaises(KeyboardInterrupt):
                with service.supervisor(self.device,base,plan,None,40001,"secret-input-only") as (proc,pid):
                    self.assertEqual(pid,2233)
                    self.assertNotIn("secret-input-only", str(popen.call_args.args))
                    raise KeyboardInterrupt
            child.stdin.close.assert_called_once()
            child.wait.assert_called_once_with(timeout=20)
