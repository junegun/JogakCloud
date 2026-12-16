"""Offline tests for the dedicated Oracle MySQL service."""
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from jogak import mysql
from jogak.elf import Plan


class MySQLTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.password = "c2" * 32

    def test_path_selection_never_emits_device_or_escape(self):
        for malicious in (
            "dev/null", "usr/lib64/mysql/private/libabsl_../../foo.so",
            "usr/share/mysql-8.4/charsets/../../../etc/passwd", "usr/sbin/mysqld/..",
        ):
            self.assertIsNone(mysql._target(malicious))
        self.assertEqual(mysql._target("usr/sbin/mysqld"), "bin/mysqld")
        self.assertEqual(mysql._target("usr/share/mysql-8.4/charsets/Index.xml"), "share/charsets/Index.xml")

    def test_digest_checked_before_extraction(self):
        fake = self.base / mysql._LAYERS[0]
        fake.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "digest"):
            mysql.unpack([fake], self.base / "stage")

    def test_accept_regular_files_only(self):
        for index, kind in enumerate((tarfile.REGTYPE, tarfile.SYMTYPE)):
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode="w:gz") as output:
                dev = tarfile.TarInfo("dev/console")
                dev.type = tarfile.CHRTYPE
                output.addfile(dev)
                member = tarfile.TarInfo("usr/sbin/mysqld")
                member.type = kind
                if kind == tarfile.REGTYPE:
                    member.size = 3
                    output.addfile(member, io.BytesIO(b"ELF"))
                else:
                    member.linkname = "/etc/passwd"
                    output.addfile(member)
            layer = self.base / hashlib.sha256(archive.getvalue()).hexdigest()
            layer.write_bytes(archive.getvalue())
            root = self.base / str(index)
            with patch.object(mysql, "_LAYERS", (layer.name,)):
                if kind == tarfile.SYMTYPE:
                    with self.assertRaises(ValueError):
                        mysql.unpack([layer], root)
                else:
                    mysql.unpack([layer], root)
                    self.assertEqual((root / "bin/mysqld").read_bytes(), b"ELF")
                self.assertFalse((root / "dev").exists())

    def test_sql_only_and_no_endpoint_overrides(self):
        with patch("subprocess.run") as run:
            for args in (["--host=other"], ["-u", "root"], ["SELECT 1", "--force"]):
                with self.assertRaises(ValueError):
                    mysql.client(40015, self.password, args)
            with self.assertRaises(ValueError):
                mysql.client(40015, "\n[client]\nhost=other", [])
            run.assert_not_called()

    def test_probe_requires_exact_response_and_private_credentials(self):
        used = []

        def run(command, **kwargs):
            self.assertNotIn(self.password, str(command))
            self.assertNotIn("MYSQL_PWD", kwargs["env"])
            self.assertIn("--no-login-paths", command)
            self.assertIn("--ssl-mode=REQUIRED", command)
            self.assertIn("--host=127.0.0.1", command)
            self.assertIn("--port=40015", command)
            self.assertIn("--execute=SELECT 1", command)
            config = Path(command[1].split("=", 1)[1])
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)
            self.assertIn(self.password, config.read_text())
            used.append(config)
            return subprocess.CompletedProcess(command, 0, b"1\n" if len(used) == 1 else b"10\n")

        with patch.dict("os.environ", MYSQL_PWD="another"), patch("subprocess.run", side_effect=run):
            mysql.probe(40015, self.password)
            with self.assertRaises(RuntimeError):
                mysql.probe(40015, self.password)
        self.assertFalse(any(config.exists() for config in used))

    @unittest.skipUnless(shutil.which("bash"), "bash needed to emulate read -t")
    def test_script_initializes_then_stops_on_eof(self):
        # A local shell stand-in checks argument forwarding and the supervisor.
        (self.base / "standin").write_text(r"""
set -eu
test "$1" = --no-defaults
case " $* " in *" --port=40015 "*) ;; *) exit 1 ;; esac
case " $* " in *" --socket= "*) ;; *) exit 1 ;; esac
case " $* " in *" --bind-address=127.0.0.1 "*) ;; *) exit 1 ;; esac
case " $* " in *" --initialize "*) touch data/ok; exit 0 ;; esac
test -f data/ok
grep -q 'REQUIRE SSL;' init.sql
trap 'touch stopped; exit 0' TERM
echo 'ready for connections'
while true; do sleep 0.1; done
""")
        script = mysql.script(Plan({}, {"mysqld": ["sh", "standin"]}))
        result = subprocess.run(["bash", "-c", script, "mysql", "40015"], input=self.password + "\ntick\n",
                                cwd=self.base, capture_output=True, timeout=6, text=True, check=True)
        self.assertRegex(result.stdout, r"^READY [0-9]+\n$")
        self.assertNotIn(self.password, result.stderr)
        self.assertTrue((self.base / "stopped").exists())
        self.assertFalse((self.base / "init.sql").exists())
