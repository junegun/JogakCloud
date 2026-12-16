"""Check the published table without running a workload."""
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree

from benchmarks import charts, compare

ROOT = Path(__file__).resolve().parents[1]


class MeasurementTests(unittest.TestCase):
    def test_public_table_tracks_raw_measurements(self):
        rows = compare.compare()
        self.assertEqual(len(rows), 8)
        for stats in rows.values():
            for operation in compare.OPERATIONS:
                sample = stats[operation]
                self.assertEqual(sample["count"], 6)
                self.assertLessEqual(sample["low"], sample["rps"])
                self.assertLessEqual(sample["rps"], sample["high"])
        report = (ROOT / "benchmarks" / "RESULTS.md").read_text(encoding="utf-8")
        self.assertIn("\n".join(compare.table()), report)
        self.assertIn("\n".join(compare.power_table()), report)

    def test_readme_charts_follow_measurements(self):
        expected = dict(charts.charts())
        self.assertEqual(len(expected), 24)
        for language, name in (("en", "README.md"), ("ko", "README.ko.md")):
            page = (ROOT / name).read_text(encoding="utf-8")
            links = re.findall(r'(?:src|srcset)="docs/(redis-[^"]+\.svg)"', page)
            self.assertEqual(len(links), 12)
            self.assertEqual(set(links), {f for f in expected if f"-{language}" in f})
            for filename in links:
                with self.subTest(chart=filename):
                    svg = (ROOT / "docs" / filename).read_text(encoding="utf-8")
                    self.assertEqual(svg, expected[filename])
                    self.assertEqual(ElementTree.fromstring(svg).get("lang"), language)

    def test_incomplete_runs_are_rejected(self):
        data = compare.read("phone-vm.json")
        data["launches"][0]["runs"]["SET"].pop()
        with self.assertRaisesRegex(ValueError, "three"):
            compare.summarize(data, "docker")
