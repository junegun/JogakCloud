"""Exercise the archive protocol without a phone, network, browser, or real password."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from http.client import BadStatusLine
from io import BytesIO, StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jogak import archive
from jogak.__main__ import main


class ArchiveTests(unittest.TestCase):
    password = "🔐테스트비밀번호1234"
    payload = b"JOGAKB01" + b"x" * (archive._BLOCK + 37)
    ticket = "8b" * 32
    path = "/" + "ac" * 32 + "/"

    def stub(self, target, **kwargs):
        stub = patch(target, **kwargs)
        self.addCleanup(stub.stop)
        return stub.start()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "db.jogak"
        self.connect = self.stub("jogak.archive.Device.connect")
        self.shell = self.connect.return_value.shell
        self.shell.return_value = "Result: Bundle[{ticket=" + self.ticket + "}]"
        self.stub("jogak.archive.panel_address", return_value=(17861, self.path))
        self.forward = self.stub("jogak.archive.forward", return_value=nullcontext(49990))
        self.http = self.stub("jogak.archive.HTTPConnection")
        self.conn = self.http.return_value
        self.response = self.conn.getresponse.return_value
        self.getpass = self.stub("jogak.archive.getpass.getpass", return_value=self.password)
        self.confirm = self.stub("builtins.input", return_value="RESTORE")
        self.reply(self.payload)

    def reply(self, data, status=200):
        self.headers = {"Content-Type": "application/octet-stream", "Content-Length": str(len(data))}
        self.response.getheader.side_effect = self.headers.get
        self.response.status = status
        self.response.read.side_effect = BytesIO(data).read

    def run_cli(self, task):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            result = main(["--model", "demo", task, str(self.file)])
        for secret in (self.password, self.ticket, self.path, "Bundle"):
            self.assertNotIn(secret, out.getvalue())
        return result

    def check_request(self, route, uploaded):
        method, path, prefix, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", self.path + "archive/" + route))
        secret = self.password.encode()
        self.assertEqual(prefix, len(secret).to_bytes(4, "big") + secret)
        self.assertEqual(headers, {"Origin": "http://127.0.0.1:49990", "X-JogakCloud": "1",
                                   "Content-Type": "application/octet-stream", "X-Jogak-Archive": self.ticket,
                                   "Content-Length": str(len(prefix) + len(uploaded))})
        self.assertEqual(b"".join(c.args[0] for c in self.conn.send.call_args_list), uploaded)
        self.http.assert_called_once_with("127.0.0.1", 49990, timeout=300)
        self.shell.assert_called_once_with(
            "content call --uri content://dev.jogak.cloud.panel --method archive", timeout=6)
        self.forward.assert_called_once_with(self.connect.return_value, 17861)
        self.conn.close.assert_called_once()

    def test_backup_private_complete_file_and_password_confirmation(self):
        self.assertEqual(self.run_cli("backup"), 0)
        self.connect.assert_called_once_with("demo")
        self.assertEqual(self.getpass.call_count, 2)
        self.check_request("save", b"")
        self.assertEqual(self.file.read_bytes(), self.payload)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])

    def test_programmatic_verification_uploads_ciphertext_only(self):
        self.file.write_bytes(self.payload)
        self.reply(b"{}")
        archive.transfer("verify", self.file, self.password)
        self.check_request("verify", self.payload)
        self.getpass.assert_not_called()
        self.confirm.assert_not_called()
        self.assertEqual(self.file.read_bytes(), self.payload)

    def test_restore_requires_explicit_confirmation(self):
        self.file.write_bytes(self.payload)
        self.reply(b"{}")
        self.confirm.return_value = "restore"
        self.assertEqual(self.run_cli("restore"), 1)
        self.getpass.assert_not_called()
        self.connect.assert_not_called()
        self.confirm.return_value = "RESTORE"
        self.assertEqual(self.run_cli("restore"), 0)
        self.check_request("restore", self.payload)

    def test_no_overwrite_even_if_the_file_appears_during_download(self):
        self.file.write_bytes(b"existing")
        self.assertEqual(self.run_cli("backup"), 1)
        self.getpass.assert_not_called()
        self.connect.assert_not_called()
        self.assertEqual(self.file.read_bytes(), b"existing")
        self.file = self.file.with_name("new.jogak")

        def race():
            self.file.write_bytes(b"another writer")
            return self.response

        self.conn.getresponse.side_effect = race
        self.assertEqual(self.run_cli("backup"), 1)
        self.assertEqual(self.file.read_bytes(), b"another writer")
        self.assertEqual(len(list(self.file.parent.iterdir())), 2)

    def test_bad_passwords_and_invalid_input_rejected_before_contact(self):
        for value in ("🔐" * 11, "a" * 4097, "한" * 1400):
            with self.assertRaises(ValueError):
                archive.transfer("backup", self.file, value)
        self.getpass.side_effect = [self.password, "mismatch"]
        self.assertEqual(self.run_cli("backup"), 1)
        self.file.write_bytes(b"not encrypted" * 10)
        with self.assertRaises(ValueError):
            archive.transfer("restore", self.file, self.password)
        self.connect.assert_not_called()

    def test_invalid_ticket_or_server_failure_reveals_no_secrets(self):
        self.shell.return_value += "extra"
        self.assertEqual(self.run_cli("backup"), 1)
        self.http.assert_not_called()
        self.shell.return_value = "Result: Bundle[{ticket=" + self.ticket + "}]"
        self.conn.getresponse.side_effect = BadStatusLine(self.password + self.ticket)
        self.assertEqual(self.run_cli("backup"), 1)
        self.assertEqual(list(self.file.parent.iterdir()), [])

    def test_partial_corrupt_and_rejected_backups_are_not_published(self):
        for payload, status in ((self.payload[:-1], 200), (b"bad magic" + self.payload, 200),
                                (b"{}", 409), (b"{}", 302)):
            with self.subTest(status=status):
                self.reply(payload, status)
                self.headers["Content-Length"] = str(len(self.payload))
                self.assertEqual(self.run_cli("backup"), 1)
                self.assertEqual(list(self.file.parent.iterdir()), [])

    def test_unconfirmed_verification_is_failure(self):
        self.file.write_bytes(self.payload)
        for payload, status in ((b"ok", 200), (b"{}", 409)):
            self.reply(payload, status)
            self.assertEqual(self.run_cli("verify"), 1)
        self.assertEqual(self.file.read_bytes(), self.payload)
