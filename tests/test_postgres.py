"""Offline tests for the pinned Android PostgreSQL profile."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from jogak import postgres
from jogak.elf import Plan


class PostgresTests(unittest.TestCase):
    def test_pinned_service_package(self):
        self.assertRegex(postgres.IMAGE, r"^postgres@sha256:[0-9a-f]{64}$")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "root"
            stops = root / "usr/local/share/postgresql/tsearch_data"
            stops.mkdir(parents=True)
            (stops / "english.stop").touch()
            with patch.object(postgres, "elf_plan", return_value=Plan({}, {})) as binaries, \
                    patch.object(postgres, "_build_adapter", return_value=Path("adapter.so")), \
                    patch.object(postgres, "inside", side_effect=lambda root, name: Path(name)):
                payload = postgres.plan(root)
            binaries.assert_called_once_with(root, ["/usr/local/bin/initdb", "/usr/local/bin/postgres"])
            self.assertEqual(payload.files["lib/android.so"], Path("adapter.so"))
            self.assertIn("share/postgresql/postgres.bki", payload.files)
            self.assertIn("share/postgresql/tsearch_data/english.stop", payload.files)
            self.assertIn("lib/postgresql/plpgsql.so", payload.files)

    def test_missing_compiler_gives_actionable_error(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(postgres.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "clang and ld.lld"):
                postgres._build_adapter(Path(tmp))

    def test_private_fresh_cluster_and_syntax(self):
        shell = postgres.script(Plan({}, {"postgres": [], "initdb": []}))
        subprocess.run(["sh", "-n", "-c", shell], check=True)
        self.assertIn("--auth=scram-sha-256", shell)
        self.assertIn('PGDATA="$PWD/data"', shell)
        self.assertIn('-h 127.0.0.1 -p "$1" -k ""', shell)
        self.assertIn("dynamic_shared_memory_type=mmap", shell)
        self.assertIn('kill -INT "$pid"', shell)
        self.assertIn("trap cleanup EXIT", shell)
        with self.assertRaises(ValueError):
            postgres.script(Plan({}, {}))

    @patch.object(postgres.shutil, "which", return_value="/bin/psql")
    @patch.object(postgres.subprocess, "run")
    def test_explicit_authenticated_local_client(self, run, which):
        run.return_value.returncode = 0
        with patch.dict(os.environ, {"PGHOSTADDR": "198.51.100.1", "PGSERVICE": "unrelated",
                                     "PGOPTIONS": "-c statement_timeout=1", "PSQLRC": "unrelated"}):
            self.assertEqual(postgres.client(49012, "session-key", ["SELECT 1"]), 0)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("-h") + 1], "127.0.0.1")
        self.assertEqual(cmd[cmd.index("-p") + 1], "49012")
        self.assertEqual(cmd[-2:], ["-c", "SELECT 1"])
        self.assertNotIn("session-key", cmd)
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["PGPASSWORD"], "session-key")
        self.assertFalse({"PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PSQLRC"} & env.keys())

    def test_reject_connection_flags_and_meta_commands(self):
        for args in (["-h", "outside"], ["  -h other"], [r"\connect other"], ["SELECT", "1"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                postgres.client(48012, "test", args)

    @patch.object(postgres.shutil, "which", return_value="/bin/psql")
    @patch.object(postgres.subprocess, "run")
    def test_probe_requires_query_result_and_zero_exit(self, run, which):
        for code, data in [(1, b"1\n"), (0, b""), (0, b"2\n")]:
            run.return_value = subprocess.CompletedProcess([], code, data)
            with self.assertRaises(RuntimeError):
                postgres.probe(49012, "test")
        run.return_value = subprocess.CompletedProcess([], 0, b"1\n")
        self.assertIsNone(postgres.probe(49012, "test"))
        self.assertTrue(run.call_args.kwargs["capture_output"])
