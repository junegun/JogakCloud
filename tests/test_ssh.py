"""Offline SSH pairing, host pinning and cleanup. No network, phone or real keys."""
import argparse
import base64
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from jogak import ssh


def public_key(byte):
    return base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + byte * 32).decode()


class SshTests(unittest.TestCase):
    host = public_key(b"H")
    owner = public_key(b"\xfa")
    reply = "Result: Bundle[{ssh=38120." + host + "}]"

    def stub(self, name, **options):
        stub = patch("jogak.ssh." + name, **options)
        self.addCleanup(stub.stop)
        return stub.start()

    def setUp(self):
        self.connect = self.stub("Device.connect")
        self.device = self.connect.return_value
        self.device.shell.return_value = self.reply
        self.forward = self.stub("forward", return_value=nullcontext(52120))
        self.run = self.stub("subprocess.run", side_effect=self.subprocess)
        self.client = self.folder = self.pinned = None

    def subprocess(self, argv, cwd, **options):
        if argv[0] == "ssh-keygen":
            self.folder = cwd
            self.assertEqual(cwd.stat().st_mode & 0o077, 0)
            self.assertIn("ed25519", argv)
            (cwd / "owner.pub").write_text("ssh-ed25519 " + self.owner + " JogakCloud\n")
            (cwd / "owner").write_text("fake identity")
            return SimpleNamespace(returncode=0)
        self.assertEqual(argv[0], "ssh")
        self.assertEqual(cwd, self.folder)
        self.client = argv
        self.pinned = (cwd / "pinned").read_text()
        return SimpleNamespace(returncode=7)

    def invoke(self, *argv):
        parser = argparse.ArgumentParser()
        parser.add_argument("--model", default="demo")
        ssh.register(parser.add_subparsers())
        return ssh.main(parser.parse_args(["ssh", *argv]))

    def test_pairing_host_pin_and_command(self):
        command = "echo hello; uname -m"
        self.assertEqual(self.invoke("--distro", "ubuntu", command), 7)
        self.connect.assert_called_once_with("demo")
        self.forward.assert_called_once_with(self.device, 38120)
        first, last = [call.args[0] for call in self.device.shell.call_args_list]
        key = base64.urlsafe_b64encode(base64.b64decode(self.owner)).decode()
        self.assertEqual(first, ssh._CALL + "ubuntu." + key)
        self.assertEqual(last, ssh._CALL + "close." + key)
        self.assertEqual(self.pinned, "[127.0.0.1]:52120 ssh-ed25519 " + self.host + "\n")
        self.assertEqual(self.client[-2:], ["jogak@127.0.0.1", command])
        self.assertIn("-T", self.client)
        for option in ("StrictHostKeyChecking=yes", "IdentityAgent=none", "UserKnownHostsFile=pinned",
                       "ClearAllForwardings=yes", "IdentitiesOnly=yes", "PreferredAuthentications=publickey"):
            self.assertIn(option, self.client)
        self.assertFalse(self.folder.exists())

    def test_shell_pty(self):
        self.assertEqual(self.invoke("--tty"), 7)
        self.assertEqual(self.client[-1], "jogak@127.0.0.1")
        self.assertIn("-tt", self.client)
        self.assertIn("--arg android.", self.device.shell.call_args_list[0].args[0])

    def test_invalid_reply_does_not_connect(self):
        for bad in (self.reply.replace("38120", "80"), self.reply.replace("38120", "65536"),
                    self.reply.replace(self.host, "a" * 68), self.reply + "\nextra", self.reply.replace(".", ";")):
            self.device.shell.return_value = bad
            with self.assertRaises((RuntimeError, ValueError)):
                self.invoke()
            self.forward.assert_not_called()
            self.assertFalse(self.folder.exists())

    def test_busy_and_missing_distro(self):
        for status, message in (("busy", "already"), ("missing", "Install")):
            self.device.shell.return_value = "Result: Bundle[{ssh=" + status + "}]"
            with self.assertRaisesRegex(RuntimeError, message):
                self.invoke("--distro", "debian")
            self.forward.assert_not_called()
            self.assertFalse(self.folder.exists())

    def test_forward_failure_closes_only_this_identity(self):
        self.forward.side_effect = RuntimeError("simulated USB failure")
        with self.assertRaisesRegex(RuntimeError, "simulated USB"):
            self.invoke()
        self.assertIn("--arg close.", self.device.shell.call_args.args[0])
        self.assertFalse(self.folder.exists())

    def test_identity_failure_never_pairs(self):
        self.run.side_effect = lambda *a, **kw: SimpleNamespace(returncode=1)
        with self.assertRaisesRegex(RuntimeError, "identity"):
            self.invoke()
        self.device.shell.assert_not_called()
        self.forward.assert_not_called()

    def test_private_provider_errors_never_leak(self):
        self.device.shell.side_effect = RuntimeError("fake secret")
        with self.assertRaises(RuntimeError) as caught:
            self.invoke()
        self.assertNotIn("secret", str(caught.exception))
        self.forward.assert_not_called()
