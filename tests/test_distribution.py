"""Protect the public source boundary and the standalone CLI package."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from tools import check_source

ROOT = Path(__file__).resolve().parents[1]


class SourceTests(unittest.TestCase):
    def test_only_public_paths(self):
        for name in ("android/.local/device.jks", "android/.local/sign.pass",
                     "android/build/JogakCloud.apk", ".env", ".config/jogak/keys/phone.json",
                     "android/build/keys.py", "jogak/data.db", "docs/private.png",
                     "benchmarks/sessions.json", "../private", "tests/device.jogak"):
            self.assertIsNone(check_source.ALLOWED.fullmatch(name), name)
        for name in ("docs/dashboard-en.png", "android/ssh/LICENSE.sftp", "jogak/dashboard.html"):
            self.assertIsNotNone(check_source.ALLOWED.fullmatch(name))

    def test_reject_secrets(self):
        for fixture in ("-----BEGIN " + "OPENSSH PRIVATE KEY-----", "ghp_" + "t" * 30,
                        "http://localhost:8080/" + "1" * 64 + "/"):
            self.assertIsNotNone(check_source.SENSITIVE.search(fixture))

    def test_cli_archive_carries_no_unrelated_files(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            (dest / "tools").mkdir()
            builder = dest / "tools" / "build_zipapp.py"
            shutil.copyfile(ROOT / "tools" / builder.name, builder)
            package = dest / "jogak"
            package.mkdir()
            for name in ("__init__.py", "__main__.py", "dashboard.html", ".env", "private.jogak"):
                (package / name).write_text("fixture")
            output = dest / "standalone"
            subprocess.run([sys.executable, str(builder), str(output)], check=True)
            with zipfile.ZipFile(output) as bundle:
                self.assertEqual({i.filename for i in bundle.infolist() if not i.is_dir()},
                                 {"__main__.py", "jogak/__init__.py", "jogak/__main__.py",
                                  "jogak/dashboard.html"})
