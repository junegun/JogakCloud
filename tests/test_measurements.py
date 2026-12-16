"""Check the published table without running a workload."""
from pathlib import Path
import unittest

from benchmarks import compare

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

    def test_incomplete_runs_are_rejected(self):
        data = compare.read("phone-vm.json")
        data["launches"][0]["runs"]["SET"].pop()
        with self.assertRaisesRegex(ValueError, "three"):
            compare.summarize(data, "docker")
