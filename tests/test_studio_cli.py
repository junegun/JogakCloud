import argparse
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock
from jogak.__main__ import parser
from jogak.studio import execute


class StudioCLI(unittest.TestCase):
    def setUp(self):
        self.owner = Mock()
        self.output = io.StringIO()
        self.studio = {"installing": "", "installError": "", "distros": [],
                       "apps": [{"name":"node","version":"24","installed":True}]}

    def run_cmd(self,*cmd):
        with redirect_stdout(self.output):
            return execute(self.owner,parser().parse_args(list(cmd)))

    def test_install_waits_for_ready(self):
        self.owner.call.side_effect = [{}, {"studio":self.studio}]
        self.assertEqual(self.run_cmd("install","node"),0)
        self.assertIn("Installed node 24",self.output.getvalue())

    def test_bad_install(self):
        self.owner.call.side_effect = [{}, {"studio":self.studio}]
        with self.assertRaises(RuntimeError):
            self.run_cmd("install","debian")

    def test_probe_does_not_report_success_from_process_exit(self):
        self.studio["windows"] = {"probe":"passed","uefi":False}
        self.owner.call.side_effect = [{}, {"studio":self.studio}]
        self.assertEqual(self.run_cmd("probe"),1)

    def test_compose(self):
        with tempfile.TemporaryDirectory() as temp:
            f=Path(temp)/"compose.yaml"
            f.write_text("services:\n  web:\n    image: nginx\n")
            self.owner.call.side_effect = [{"services":["nginx"]},
                {"services":[{"name":"nginx","state":"running"}],"studio":self.studio}]
            self.assertEqual(self.run_cmd("compose","-f",str(f),"up","-d"),0)
            self.assertIn("Running: nginx",self.output.getvalue())
            f.write_text("#"*8193)
            with self.assertRaises(ValueError):self.run_cmd("compose","-f",str(f),"up")
