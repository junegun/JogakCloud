"""Offline smoke tests for the installer, isolated CLI and optional MCP interface."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import patch

from jogak import __version__, mcp_server

ROOT = Path(__file__).resolve().parents[1]


def executable(path, shell):
    path.write_text("#!/bin/sh\n" + shell + "\n", encoding="utf-8")
    path.chmod(0o700)


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name)
        self.project = self.home / "checkout with spaces"
        self.project.mkdir()
        self.setup = self.project / "setup.sh"
        shutil.copyfile(ROOT / "setup.sh", self.setup)
        self.venv = self.project / ".venv"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        # Hide any installed ADB, Python or pip from the installer.
        for name in ("dirname", "uname"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.calls = self.home / "calls"
        self.env = {"HOME": str(self.home), "PATH": str(self.bin), "LANG": "C",
                    "PIP_NO_INDEX": "1", "PYTHONUTF8": "1"}

    def command(self, *args, cwd=None, code=0):
        p = subprocess.run(args, cwd=cwd or self.home, env=self.env, timeout=15,
                           stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p

    def cli(self, *args, code=0):
        # Exclude site-packages even when the developer installed the MCP extra.
        return self.command(sys.executable, "-B", "-S", "-m", "jogak", *args, cwd=ROOT, code=code)

    def test_installer_help_and_bad_options_exit_before_setup(self):
        self.assertIn("--mcp", self.command("/bin/sh", self.setup, "--help").stdout)
        for args in [("--unknown",), ("--lang",), ("--lang", "fr")]:
            with self.subTest(args=args):
                self.assertIn("Usage", self.command("/bin/sh", self.setup, *args, code=2).stderr)
        self.assertFalse(self.venv.exists())

    def test_missing_python_and_broken_environment(self):
        p = self.command("/bin/sh", self.setup, "--lang", "ko", code=1)
        self.assertIn("Python 3.10 이상", p.stderr)
        self.assertIn("docs/Quickstart.md", p.stderr)
        self.assertFalse(self.venv.exists())
        self.venv.mkdir()
        self.assertIn(".venv", self.command("/bin/sh", self.setup, code=1).stderr)

    def test_installer_refuses_to_follow_venv_symlink(self):
        self.venv.symlink_to(self.home)
        (self.home / "pyvenv.cfg").touch()
        executable(self.bin / "python", 'echo unexpected >> "$HOME/calls"')
        self.assertIn("symlink", self.command("/bin/sh", self.setup, code=1).stderr)
        self.assertFalse(self.calls.exists())
        self.assertTrue(self.venv.is_symlink())

    def test_existing_venv_installs_selected_extra_and_checks_only_the_host(self):
        tools = self.venv / "bin"
        tools.mkdir(parents=True)
        (self.venv / "pyvenv.cfg").touch()
        executable(tools / "python", 'echo "python $*" >> "$HOME/calls"')
        executable(tools / "jogak", 'echo "jogak $*" >> "$HOME/calls"\n[ "$1" != doctor ]')
        for flags, project in [((), "."), (("--mcp",), ".[mcp]")]:
            with self.subTest(project=project):
                self.calls.write_text("")
                p = self.command("/bin/sh", self.setup, *flags)
                # A missing ADB should leave the CLI installed.
                self.assertIn("CLI installed", p.stdout)
                self.assertEqual("jogak mcp --print-config" in p.stdout, bool(flags))
                calls = self.calls.read_text().splitlines()
                installs = [line for line in calls if " -m pip " in line]
                self.assertEqual(len(installs), 1)
                self.assertIn("--require-virtualenv", installs[0])
                self.assertEqual(installs[0].split()[-1], project)
                self.assertEqual([s for s in calls if s.startswith("jogak ")],
                                 ["jogak --version", "jogak doctor --lang en"])

    def test_doctor_device_is_opt_in_and_identifiers_stay_private(self):
        no_adb = self.cli("doctor", "--json", code=1)
        self.assertEqual(json.loads(no_adb.stdout)["status"], "adb_missing")
        executable(self.bin / "adb", '''
echo "$*" >> "$HOME/calls"
case "$*" in
    "devices -l") echo "sensitive-id device usb:1 model:sensitive-model transport_id:8" ;;
    "-t 8 shell -T getprop ro.product.cpu.abilist") echo arm64-v8a ;;
    *) exit 1 ;;
esac''')
        self.assertEqual(json.loads(self.cli("doctor", "--json").stdout)["status"], "host_ready")
        self.assertFalse(self.calls.exists())
        result = self.cli("doctor", "--device", "--json")
        self.assertNotIn("sensitive", result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "device_ready")
        self.assertEqual(self.calls.read_text().splitlines(), [
            "devices -l", "-t 8 shell -T getprop ro.product.cpu.abilist"])

    def test_config_and_core_cli_work_without_the_mcp_sdk(self):
        self.assertIn(__version__, self.cli("--version").stdout)
        for extra in [[], ["--device"]]:
            config = json.loads(self.cli("mcp", "--print-config", *extra).stdout)
            server = config["mcpServers"]["jogakcloud"]
            self.assertTrue(Path(server["command"]).samefile(sys.executable))
            self.assertEqual(server["args"], ["-I", "-m", "jogak", "mcp", *extra])
        missing = self.cli("mcp", code=1)
        self.assertEqual(missing.stdout, "")
        self.assertIn("sh setup.sh --mcp", missing.stderr)
        self.assertNotIn("Traceback", missing.stderr)


class McpTests(unittest.TestCase):
    def test_generated_config_keeps_the_venv_interpreter_symlink(self):
        with TemporaryDirectory() as folder:
            interpreter = Path(folder) / "jogak python"
            interpreter.symlink_to(sys.executable)
            with patch.object(sys, "executable", str(interpreter)):
                self.assertEqual(mcp_server.client_config(), {"mcpServers": {"jogakcloud": {
                    "command": str(interpreter), "args": ["-I", "-m", "jogak", "mcp"]}}})

    def test_bilingual_guides_distinguish_data_lifetimes(self):
        for language, anchor in (("ko", "#한국어"), ("en", "#english")):
            for goal, path in (("usb", "Quickstart.md"), ("phone", "Phone-Setup.md")):
                with self.subTest(goal=goal, language=language):
                    result = mcp_server.guide(goal, language)
                    self.assertEqual(result["version"], __version__)
                    self.assertEqual(result["language"], language)
                    self.assertEqual(result["goal"], goal)
                    self.assertIs(result["data_survives_stop"], goal == "phone")
                    self.assertTrue(result["guide_url"].endswith("/docs/" + path + anchor))
                    self.assertIn(anchor[1:], (ROOT / "docs" / path).read_text(encoding="utf-8").lower())
                    self.assertIn("PONG" if goal == "usb" else "/health", " ".join(result["steps"]))

    def test_default_mcp_tools_do_not_consult_a_device(self):
        class Server:
            def __init__(self, *args, **kwargs):
                self.tools, self.resources = {}, {}

            def tool(self, *, annotations, name=None):
                def register(fn):
                    self.tools[name or fn.__name__] = (fn, annotations)
                    return fn
                return register

            def resource(self, uri, **kwargs):
                def register(fn):
                    self.resources[uri] = fn
                    return fn
                return register

        modules = {k: ModuleType(k) for k in ("mcp", "mcp.server", "mcp.types")}
        modules["mcp.server"].MCPServer = Server
        modules["mcp.types"].ToolAnnotations = dict
        with patch.dict(sys.modules, modules), patch("jogak.mcp_server.studio.paired") as paired, \
                patch("jogak.mcp_server.doctor.report") as report:
            local = mcp_server.make_server()
            self.assertEqual(set(local.tools), {"jogak_guide", "jogak_doctor"})
            local.tools["jogak_doctor"][0]()
            report.assert_called_once_with()
            for lang in ("en", "ko"):
                guides = json.loads(local.resources["jogak://setup/" + lang]())
                self.assertEqual(guides, [mcp_server.guide(goal, lang) for goal in ("usb", "phone")])
            usb = mcp_server.make_server(device=True)
            self.assertEqual(set(usb.tools) - set(local.tools), {"jogak_device", "jogak_status"})
            for _, hints in usb.tools.values():
                self.assertTrue(hints["readOnlyHint"])
                self.assertFalse(hints["destructiveHint"])
            usb.tools["jogak_device"][0]()
            report.assert_called_with(check_device=True)
            paired.assert_not_called()

    @patch("jogak.mcp_server.studio.paired")
    def test_status_exposes_only_service_names_and_states(self, paired):
        states = {"nginx": "running", "mysql": "starting", "postgres": "idle", "redis": "error"}
        owner = paired.return_value.__enter__.return_value
        owner.call.return_value = {
            "standalone": True, "phone": "private", "settings": {"password": "private"},
            "services": [{"name": key, "state": state, "password": "private", "port": 12345}
                         for key, state in states.items()]}
        self.assertEqual(mcp_server._app_status(), {"status": "available", "services": states})
        paired.assert_called_once_with(None)
        owner.call.assert_called_once_with()
        paired.return_value.__exit__.assert_called_once()

    @patch("jogak.mcp_server.studio.paired")
    def test_status_fails_closed_on_bad_responses_and_connection_errors(self, paired):
        owner = paired.return_value.__enter__.return_value
        rows = [{"name": name, "state": "running"} for name in mcp_server.SERVICES]
        for value in [None, {"standalone": True, "services": ["private"]},
                      {"standalone": True, "services": rows + [rows[0]]},
                      {"standalone": True, "services": rows[:-1]+[{"name": "private", "state": "running"}]},
                      {"standalone": True, "services": [{"name": "redis", "state": "private"}]},
                      RuntimeError("private"), OSError("private"), subprocess.TimeoutExpired("private", 1)]:
            owner.call.side_effect = [value]
            result = mcp_server._app_status()
            self.assertEqual(result["status"], "unavailable")
            self.assertEqual(result["services"], {})
            self.assertNotIn("private", json.dumps(result))
