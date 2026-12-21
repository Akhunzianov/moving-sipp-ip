import tempfile
import unittest
from pathlib import Path

from experiments.full_report import read_times, timing
from experiments.timing import METHODS


class FullReportTests(unittest.TestCase):
    def test_episode_median_and_update_percentile(self):
        cases = {"example": [
            dict(static=6, combined=6, astar=11, certified=0),
            dict(static=6, combined=0, astar=11, certified=1),
        ]}
        measurements = {}
        for method in METHODS:
            measurements["example", 0, method] = {1: 1, 2: 5, 3: 6}
            measurements["example", 1, method] = {1: 9, 2: 5, 3: 6}
        measurements["example", 1, "combined"] = {1: 1, 2: 1, 3: 1}
        result = timing(cases, measurements)
        self.assertEqual(result["total_s"]["static"], 10e-6)
        self.assertEqual(result["time_saved_pct"], 40)
        self.assertEqual(result["p95_ms"]["static"], .006)
        self.assertEqual(result["reused"], 1)
        self.assertEqual(result["saved_pct"], 50)

    def test_incomplete_trial_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "times.csv"
            path.write_text("case,trial,method,query,us\nexample,1,static,0,1.2\n")
            with self.assertRaises(ValueError):
                read_times(path, {"example": [{}]})

    def test_repeated_trial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "times.csv"
            path.write_text("case,trial,method,query,us\n" + "example,1,static,0,1.2\n"*2)
            with self.assertRaisesRegex(ValueError, "Repeated"):
                read_times(path, {"example": [{}]})
