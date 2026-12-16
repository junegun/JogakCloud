"""Paired owner flows with stubbed ADB/SSH and a temporary home. No real devices or keys."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from jogak import keys, ssh
from jogak.__main__ import parser


def key(fill):
    data = b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + fill * 32
    return base64.urlsafe_b64encode(data).decode()


OWNER, HOST, OTHER = key(b"\xfa"), key(b"\xff"), key(b"\xfb")
URL = "http://127.0.0.1:17861/" + "f"*64 + "/"


def reply(owner=OWNER, host=HOST, panel="17861", port="18222", ip="192.168.1.65"):
    return "Result: Bundle[{key=ok." + ".".join((owner, host, panel, port, ip)) + "}]"


class TestKeys(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.folder = self.home / ".config/jogak/keys"
        self.private = self.folder / "id_ed25519"
        self.saved = self.folder / "phone.json"
        self.stub("Path.home", return_value=self.home)
        self.connect = self.stub("Device.connect")
        self.adb = self.connect.return_value.shell
        self.adb.return_value = reply()
        self.caller = self.stub("subprocess.run", side_effect=self.run_stub)
        self.output = io.StringIO()
        self.generations = 0
        self.client = None
        self.pinned = None

    def stub(self, name, **kwargs):
        p = patch("jogak.keys." + name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def invoke(self, *argv):
        args = parser().parse_args(argv)
        with redirect_stdout(self.output):
            return ssh.main(args)

    def run_stub(self, argv, **options):
        if argv[0] == "ssh-keygen":
            public = b"ssh-ed25519 " + base64.b64encode(keys._blob(OWNER)) + b" JogakCloud\n"
            if "-y" in argv:
                return SimpleNamespace(returncode=0, stdout=public)
            self.generations += 1
            folder = options["cwd"]
            self.assertEqual(folder.stat().st_mode & 0o077, 0)
            (folder / "owner.pub").write_bytes(public)
            (folder / "owner").write_text("fake-private-value")
            return SimpleNamespace(returncode=0)
        self.assertIn(argv[0], ["ssh", "sftp"])
        self.client = argv
        self.pin_path = Path(next(x.split("=", 1)[1] for x in argv if x.startswith("UserKnownHostsFile=")))
        self.pinned = self.pin_path.read_text()
        return SimpleNamespace(returncode=3)

    def pair(self):
        self.assertEqual(self.invoke("key", "pair"), 0)
        self.adb.assert_called_with(keys._CALL + "pair." + OWNER, timeout=15)

    def test_public_pair_and_reuse(self):
        self.pair()
        self.assertEqual(self.folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.private.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.saved.stat().st_mode & 0o777, 0o600)
        self.assertTrue(self.private.with_suffix(".pub").is_file())
        self.assertNotIn("fake-private-value", self.saved.read_text() + self.output.getvalue())
        self.assertIn(keys._fingerprint(HOST), self.output.getvalue())
        self.pair()
        self.assertEqual(self.generations, 1)

    def test_external_identity_never_overwritten(self):
        identity = self.home / "existing"
        identity.write_text("test-key")
        identity.chmod(0o600)
        self.assertEqual(self.invoke("key", "pair", "--identity", str(identity)), 0)
        self.assertEqual(keys._load()[0], identity)
        self.assertEqual(self.generations, 0)
        self.assertFalse(self.private.exists())
        self.assertEqual(identity.read_text(), "test-key")

    def test_refuse_insecure_identity(self):
        self.pair()
        self.adb.reset_mock()
        self.private.chmod(0o644)
        with self.assertRaises(ValueError):
            self.invoke("key", "pair")
        with self.assertRaises(RuntimeError):
            self.invoke("ssh", "--key")
        self.private.unlink()
        self.private.symlink_to(self.saved)
        with self.assertRaises(ValueError):
            self.invoke("key", "pair")
        self.adb.assert_not_called()
        self.assertIsNone(self.client)

    def test_ssh_uses_saved_pin_no_adb(self):
        self.pair()
        self.connect.reset_mock()
        self.assertEqual(self.invoke("ssh", "--key", "uname -m"), 3)
        self.connect.assert_not_called()
        self.assertEqual(self.client[-2:], ["jogak@192.168.1.65", "uname -m"])
        self.assertIn(str(self.private), self.client)
        for opt in ("IdentitiesOnly=yes", "IdentityAgent=none", "PasswordAuthentication=no",
                    "ClearAllForwardings=yes", "StrictHostKeyChecking=yes", "UpdateHostKeys=no"):
            self.assertIn(opt, self.client)
        self.assertNotIn("fake-private-value", str(self.client))
        self.assertFalse(self.pin_path.exists())
        self.assertEqual(self.pinned, "[192.168.1.65]:18222 ssh-ed25519 " +
                         base64.b64encode(keys._blob(HOST)).decode("ascii") + "\n")

    def test_sftp_uses_pinned_override(self):
        self.pair()
        self.connect.reset_mock()
        self.assertEqual(self.invoke("sftp", "--host", "172.16.0.8", "-b", "-"), 3)
        self.connect.assert_not_called()
        self.assertEqual(self.client[0], "sftp")
        self.assertIn("-P", self.client)
        self.assertIn("-b", self.client)
        self.assertEqual(self.client[-1], "jogak@172.16.0.8")
        self.assertTrue(self.pinned.startswith("[172.16.0.8]:18222 ssh-ed25519 "))

    def test_files_forward_only_local_panel(self):
        self.pair()
        self.connect.reset_mock()
        self.stub("_local_port", return_value=51918)
        viewer = self.stub("_viewer", return_value=0)
        self.assertEqual(self.invoke("files", "--no-open"), 0)
        self.connect.assert_not_called()
        argv, panel, local, no_open = viewer.call_args.args
        self.assertEqual((panel, local, no_open), (17861, 51918, True))
        self.assertEqual(argv[-1], "jogak:files")
        self.assertIn("127.0.0.1:51918:127.0.0.1:17861", argv)
        self.assertIn("ExitOnForwardFailure=yes", argv)
        self.assertNotIn(URL, str(argv))

    def test_off_on_and_revoke_keep_identity(self):
        self.pair()
        self.adb.return_value = reply(ip="none", port="0")
        self.assertEqual(self.invoke("key", "off"), 0)
        self.assertEqual(keys._load()[1].ip, "192.168.1.65")
        self.adb.return_value = reply(ip="10.3.2.1")
        self.assertEqual(self.invoke("key", "on"), 0)
        self.assertEqual(keys._load()[1].ip, "10.3.2.1")
        self.adb.return_value = reply("none", "none", ip="none", port="0")
        self.assertEqual(self.invoke("key", "revoke"), 0)
        self.assertTrue(self.private.exists())
        self.assertTrue(self.saved.exists())

    def test_status_refuses_automatic_repin(self):
        self.pair()
        old = self.saved.read_bytes()
        self.adb.return_value = reply(host=OTHER, ip="10.1.2.3")
        self.assertEqual(self.invoke("key", "status"), 0)
        self.assertEqual(self.saved.read_bytes(), old)
        self.adb.return_value = reply(owner=OTHER)
        with self.assertRaises(RuntimeError):
            self.invoke("key", "pair")
        self.assertEqual(self.saved.read_bytes(), old)

    def test_reject_bad_pin_address_and_usb_replies(self):
        for bad in (reply(host="A"*68), reply(port="65536"), reply(port="22"), reply(panel="12"),
                    reply(host="none"), reply(owner="none"), reply(port="0"), reply(ip="none"),
                    reply(panel="18222"), reply(ip="127.0.0.1"), reply(ip="10.20.30.300"),
                    reply()+"garbage", reply()+"\n"+reply()):
            with self.subTest(bad=bad), self.assertRaises((ValueError, RuntimeError)):
                keys._decode(bad)
        self.pair()
        self.connect.reset_mock()
        for host in ("-o", "10.0.0.1 -p 22", "localhost", "127.0.0.1", "1.1.1.1",
                     "172.32.0.1", "169.254.1.1", "::1", "10.20.30.300", "10.0.0.1\n#"):
            with self.assertRaises(ValueError):
                self.invoke("ssh", "--key", "--host="+host)
        with self.assertRaises(ValueError):
            self.invoke("ssh", "--host", "10.0.0.1")
        self.connect.assert_not_called()
        self.assertIsNone(self.client)

    def test_wifi_distro(self):
        self.pair()
        self.connect.reset_mock()
        self.assertEqual(self.invoke("ssh", "--key", "--distro", "ubuntu", "pwd"), 3)
        self.connect.assert_not_called()
        self.assertEqual(self.client[-2:], ["jogak-ubuntu@192.168.1.65", "pwd"])

    def test_invalid_known_host_entry(self):
        self.pair()
        old = json.loads(self.saved.read_text())
        old["host"] += "\n@cert-authority"
        self.saved.write_text(json.dumps(old))
        with self.assertRaises(RuntimeError):
            self.invoke("sftp")

    def test_provider_errors_are_sanitized(self):
        for code in ("invalid", "unavailable", "conflict", "wifi", "missing", "busy", "bogus-secret"):
            self.adb.return_value = "Result: Bundle[{key=" + code + "}]"
            with self.assertRaises(RuntimeError) as failure:
                self.invoke("key", "pair")
            self.assertNotIn("bogus-secret", str(failure.exception))
            self.assertFalse(self.saved.exists())
        self.adb.side_effect = RuntimeError("USB error with secret")
        with self.assertRaises(RuntimeError) as failure:
            self.invoke("key", "pair")
        self.assertNotIn("secret", str(failure.exception))

    def test_viewer_link_must_be_local_and_match_port(self):
        def reader(text):
            rd, wr = os.pipe()
            with os.fdopen(rd, "rb") as source:
                os.write(wr, text.encode("ascii"))
                os.close(wr)
                return keys._read_viewer(SimpleNamespace(stdout=source, poll=lambda: None), 17861)
        self.assertEqual(reader(URL+"\n"), "/" + "f"*64 + "/")
        for bad in ("", URL, URL.replace("127.0.0.1","192.168.1.65")+"\n", URL+"\nnext",
                    URL.replace("17861", "10000")+"\n", URL.upper()+"\n"):
            with self.assertRaises(RuntimeError):
                reader(bad)

    def test_interrupted_viewer_terminates_ssh(self):
        proc = Mock()
        proc.poll.return_value = None
        proc.wait.side_effect = [KeyboardInterrupt(), 1]
        self.stub("subprocess.Popen").return_value.__enter__.return_value = proc
        self.stub("_read_viewer", return_value="/"+64*"f"+"/")
        check = self.stub("check_panel")
        browser = self.stub("webbrowser.open", return_value=True)
        with redirect_stdout(self.output), self.assertRaises(KeyboardInterrupt):
            keys._viewer(["ssh", "jogak:files"], 17861, 55100, False)
        browser.assert_called_once_with(URL.replace("17861", "55100")+"#files")
        check.assert_called_once_with(55100, "/"+64*"f"+"/")
        proc.terminate.assert_called_once()
        self.assertNotIn("f"*64, self.output.getvalue())
