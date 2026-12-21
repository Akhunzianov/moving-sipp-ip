"""Regression cases for reuse across complete searches and skipped searches."""
import csv
import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.cache_study import HEADER, report
from robot.native import session


def corridor(length=9):
    return dict(grid=['.' * length], horizon=200, goal=[0, length-1, 0])


def event(tick=0, blocks=()):
    return dict(state=[0, 0, 0, 0], tick=tick, reservations=blocks)


class CacheTests(unittest.TestCase):
    def test_skip_then_replan_and_swap(self):
        # The second query preserves the suffix. Its forecast must not be used
        # as the reference for projections built on the first query.
        w = corridor()
        seq = [event(0, [[0, 1, 0, 59]]),
               event(10, [[0, 1, 0, 59], [0, 6, 160, 170]]),
               event(20, [[0, 1, 0, 79], [0, 6, 160, 170]]),
               event(30, [[0, 1, 0, 89], [0, 6, 160, 170]])]
        with session('combined') as fresh, session('combined_cache') as cached:
            answers = []
            for query in seq:
                baseline = fresh(w, query)
                answer = cached(w, query)
                for key in ('status', 'cost_ticks', 'steps', 'certified', 'expansions'):
                    self.assertEqual(answer[key], baseline[key])
                answers.append(answer)
        self.assertTrue(answers[1]['certified'])
        self.assertFalse(answers[2]['certified'])
        self.assertGreater(answers[3]['hits'], 0)

    def test_map_resize_limit_and_reset(self):
        # Hold the clock constant so each query really does a search.
        worlds = [corridor(30), corridor(9), dict(corridor(), limit=1),
                  corridor(), dict(corridor(), grid=['....#....']),
                  corridor(), dict(corridor(), horizon=70), corridor(30)]
        with session('combined') as fresh, session('combined_cache') as cached:
            for w in worlds:
                baseline = fresh(w, event())
                answer = cached(w, event())
                for key in ('status', 'steps', 'cost_ticks', 'expansions'):
                    self.assertEqual(answer[key], baseline[key])
                if w['grid'] != ['.........'] or w['horizon'] != 200:
                    self.assertEqual(answer['hits'], 0)

    def test_shorter_and_larger_windows(self):
        w = corridor()
        with session('combined_cache') as solve:
            first = solve(w, event(0, [[0, 1, 0, 59], [0, 0, 121, 200]]))
            second = solve(w, event(0, [[0, 1, 0, 79], [0, 0, 121, 200]]))
            third = solve(w, event(0, [[0, 1, 0, 59], [0, 0, 121, 200]]))
        self.assertEqual(first['cost_ticks'], third['cost_ticks'])
        self.assertEqual(second['cost_ticks'], 160)
        # Y is reusable on narrowing; after swapping buffers the reverse
        # direction cannot use that narrower interval.
        self.assertEqual(second['hits'], third['hits']+1)


class CacheReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        (self.path/'environment.json').write_text('{"versions":["after"],"repeats":2}')
        refs = [dict(combined=n, certified=int(n==0)) for n in (3, 0, 1)]
        mock = patch('experiments.cache_study.inputs', return_value={'map/sample':refs})
        mock.start()
        self.addCleanup(mock.stop)
        self.data = []
        for trial in (1, 2):
            for flag in (0, 1):
                for i, us in enumerate([20, 2, 8 - 3*flag]):
                    hit = int(i == 2 and flag)
                    self.data.append(['map/sample', 'after', trial, flag, i, us*1000,
                                      hit, 0, int(refs[i]['combined'])*2 - hit*2])

    def summary(self):
        with gzip.open(self.path/'times.csv.gz','wt') as file:
            csv.writer(file).writerows([HEADER, *self.data])
        return report(self.path)

    def test_separate_initial_and_replanned(self):
        result = self.summary()
        self.assertEqual(result['after']['updates']['saved_pct'], 30)
        self.assertEqual(result['after']['all']['saved_pct'], 10)
        self.assertEqual(result['after']['search_updates']['saved_pct'], 37.5)
        self.assertEqual(result['hits'], 1)
        self.assertEqual(result['projections'], dict(off=8, on=6))

    def test_bad_cache_count(self):
        self.data[-1][6] = 0
        with self.assertRaisesRegex(ValueError, 'probe'):
            self.summary()

    def test_duplicate(self):
        self.data.append(self.data[-1])
        with self.assertRaisesRegex(ValueError, 'Bad sample'):
            self.summary()

    def test_missing_trial(self):
        self.data.pop()
        with self.assertRaisesRegex(ValueError, 'Missing'):
            self.summary()
