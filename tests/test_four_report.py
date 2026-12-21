"""Small synthetic replays check the same summary code as the defense."""
import csv
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.four_way import inputs as replay_inputs
from experiments.four_report import METHODS, TRIALS, summarize


class FourWayTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name) / "times.csv.gz"
        inputs = {"map/seed/layout/change": [
            {"combined": 3, "certified": 0},
            {"combined": 2, "certified": 0},
            {"combined": 0, "certified": 1},
        ]}
        source = patch("experiments.four_report.inputs", return_value=inputs)
        source.start()
        self.addCleanup(source.stop)
        self.rows = []
        # The median of sequence sums differs from the sum of query medians.
        for method in METHODS:
            for trial in TRIALS:
                for i, times in enumerate([(10, 4, 2), (1, 4, 10), (2, 2, 2)]):
                    hits = int(i == 1 and method == "combined_cache")
                    self.rows.append([next(iter(inputs)), method, trial, i, times[trial-1], hits, hits, int(i == 0)])

    def report(self):
        with gzip.open(self.archive, "wt") as stream:
            writer = csv.writer(stream)
            writer.writerow(["case", "method", "trial", "query", "us", "hits", "misses", "preprocessing_us"])
            writer.writerows(self.rows)
        return summarize(self.archive)

    def test_matched_totals(self):
        result = self.report()
        self.assertEqual(result["seconds"]["static"], .000013)
        self.assertEqual(result["update_seconds"]["combined"], .000006)
        self.assertEqual(result["search_seconds"]["combined_cache"], .000004)
        self.assertEqual(result["p95_ms"]["combined"], .004)
        self.assertEqual((result["hits"], result["probes"], result["reused"]), (1, 2, 1))

        self.assertEqual(result["first_seconds"]["static"], .000004)
        self.assertEqual(result["preprocessing_seconds"]["astar"], .000001)

    def test_unexpected_preprocessing(self):
        self.rows[1][-1] = 1
        with self.assertRaisesRegex(ValueError, "preprocessing"):
            self.report()

    def test_changed_sequence_grouping(self):
        streams = self.archive.parent
        (streams / "aliases.json").write_text('{"case": "different"}')
        with self.assertRaisesRegex(ValueError, "sequence grouping"):
            replay_inputs(streams)

    def test_missing_trial(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.report()

    def test_unexpected_cache_access(self):
        self.rows[0][-2] = 1
        with self.assertRaisesRegex(ValueError, "cache count"):
            self.report()
