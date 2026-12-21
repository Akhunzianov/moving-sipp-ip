"""Small checks of paired timing aggregation and benchmark data validation."""
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.heuristic import COLUMNS, summarize


class HeuristicStudy(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.csv = Path(folder.name) / 'data.csv'
        self.rows = []
        self.worlds = {'A': (['..'], [0, 1, 0]), 'B': (['..'], [0, 1, 0])}
        for i in range(1, 13):
            self.rows.extend([['A', i, 16, 5, 10, 6, 2], ['B', i, 16, 5, 20, 7, 3]])

    def report(self):
        with self.csv.open('w') as stream:
            csv.writer(stream).writerows([COLUMNS] + self.rows)
        with patch('experiments.heuristic.inputs', return_value=['A/1', 'B/1', 'B/2']):
            return summarize(self.csv, self.worlds)

    def test_weight_by_starts(self):
        result = self.report()
        self.assertEqual(result['states'], 32)
        self.assertEqual(result['weighted_speedup'], 50/8)

    def test_missing_map_trial(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            self.report()

    def test_duplicate_trial(self):
        self.rows.append(self.rows[0])
        with self.assertRaisesRegex(ValueError, 'Invalid trial'):
            self.report()
