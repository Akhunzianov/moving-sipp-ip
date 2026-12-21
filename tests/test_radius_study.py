"""Checks for the independent cache switch and matched visibility experiment."""
import json
import unittest

from experiments.radius_report import METHODS, TRIALS, audit, group
from robot.episode import simulate
from robot.native import ROOT


class IndependentCacheTests(unittest.TestCase):
    def test_search_even_when_suffix_can_be_certified(self):
        world = json.loads((ROOT / "examples/turn.json").read_text())
        cached = simulate(world, 10, 'static_cache')['events']
        plain = simulate(world, 10, 'static')['events']
        self.assertEqual(len(cached), 3)
        self.assertEqual(len(plain), len(cached))
        self.assertGreater(cached[1]['result']['hits'], 0)
        for i, (left, right) in enumerate(zip(plain, cached)):
            a, b = left['result'], right['result']
            self.assertFalse(b['certified'])
            for key in ('status', 'cost_ticks', 'steps', 'expansions'):
                self.assertEqual(a[key], b[key])
            self.assertEqual(b['hits'] + b['misses'], b['expansions'] if i else 0)


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.expected = {('10', 's'): 2}
        self.rows = []
        for method in METHODS:
            for trial in TRIALS:
                cached = method.endswith('_cache')
                first = 60 if cached else 50
                updates = 30 if cached else 50
                if trial == 4:
                    updates *= 10
                self.rows.append(['10', 's', method, trial, 2, first, updates, 0,
                                  int(cached), 0, 3, 5 - int(cached), 0])

    def test_trip_median_and_update_savings(self):
        data = audit(self.rows, self.expected)
        case = dict(stream='s', queries=2, outcome='arrived')
        result = group('10', [case, case], data)
        self.assertEqual(result['all']['saved_pct']['cache_only'], 10)
        self.assertEqual(result['updates']['saved_pct']['cache_only'], 40)
        self.assertEqual(result['static_cache']['hits'], 2)
        self.assertEqual(result['queries'], 4)
        self.assertEqual(result["update_count"], 2)

    def test_missing_and_duplicate(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1]):
            with self.assertRaises(ValueError):
                audit(rows, self.expected)

    def test_no_certification_in_cache_only(self):
        self.rows[5][7] = 1
        with self.assertRaisesRegex(ValueError, 'Invalid reuse'):
            audit(self.rows, self.expected)

    def test_different_expansions(self):
        for row in self.rows[5:10]:
            row[10] += 1
        with self.assertRaisesRegex(ValueError, 'changed search'):
            audit(self.rows, self.expected)

    def test_limit_censors_astar_ratio(self):
        for row in self.rows:
            if row[2] == 'astar':
                row[-1] = 1
        data = audit(self.rows, self.expected)
        case = dict(stream='s', queries=2, outcome='arrived')
        result = group('10', [case], data)
        self.assertEqual(result['astar_limits'], 1)
        self.assertIsNone(result['all']['saved_pct']['vs_astar'])
