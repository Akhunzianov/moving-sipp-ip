"""Audit matched runs and separate startup from later decisions."""
import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from .radius_inputs import RADII
from .radius_replay import HEADER

METHODS = ('static', 'static_cache', 'combined', 'combined_cache', 'astar')
TRIALS = (1, 2, 3, 4, 5)
PAIRS = {
    'vs_astar': ('astar', 'combined_cache'),
    'cache_only': ('static', 'static_cache'),
    'check_only': ('static', 'combined'),
    'both': ('static', 'combined_cache'),
    'cache_after_check': ('combined', 'combined_cache'),
}


def read(directory):
    cases = {radius: {} for radius in RADII}
    with (directory / 'manifest.csv').open() as file:
        for row in csv.DictReader(file):
            rows = cases[row['radius']]
            name = row['case']
            if name in rows or int(row['queries']) < 1:
                raise ValueError(f'Bad scenario {name}')
            rows[name] = row
    if any(len(rows) != 450 or rows.keys() != cases['10'].keys() for rows in cases.values()):
        raise ValueError('Expected the same 450 scenarios at each radius')
    expected = {}
    for radius, rows in cases.items():
        for row in rows.values():
            stream = row['stream']
            if (stream not in rows or rows[stream]['stream'] != stream
                    or rows[stream]['queries'] != row['queries']):
                raise ValueError(f'Invalid duplicate mapping {stream}')
            expected[radius, stream] = int(row['queries'])
    with gzip.open(directory / 'times.csv.gz', 'rt') as file:
        reader = csv.reader(file)
        if next(reader) != HEADER:
            raise ValueError('Unexpected columns')
        measurements = audit(reader, expected)
    return cases, measurements


def audit(rows, expected):
    runs = {key: {m: {} for m in METHODS} for key in expected}
    counts = {}
    for radius, stream, method, *values in rows:
        key = radius, stream
        (trial, queries, first, updates, certified, hits, misses,
         expanded, projections, limits) = map(int, values)
        if (key not in expected or method not in METHODS or trial not in TRIALS
                or trial in runs[key][method] or first <= 0 or queries != expected[key]
                or min(updates, certified, hits, misses, expanded, projections) < 0
                or (queries == 1) != (updates == 0) or certified >= queries
                or limits < 0 or limits > queries or (limits and method != "astar")):
            raise ValueError(f'Invalid measurement {key}, {method}, {trial}')
        if ((method in ('static', 'static_cache', 'astar') and certified)
                or ((not method.endswith('_cache') or queries == 1) and hits + misses)
                or hits + misses > expanded):
            raise ValueError(f'Invalid reuse {key}, {method}')
        counters = (certified, hits, misses, expanded, projections, limits)
        if counts.setdefault((key, method), counters) != counters:
            raise ValueError(f'Inconsistent counters {key}, {method}')
        runs[key][method][trial] = (first, updates)
    for key, times in runs.items():
        for method in METHODS:
            if len(times[method]) != len(TRIALS):
                raise ValueError(f'Incomplete trials {key}, {method}')
        for base in ('static', 'combined'):
            plain = counts[key, base]
            cached = counts[key, base + '_cache']
            if plain[0] != cached[0] or plain[3] != cached[3] or cached[4] > plain[4]:
                raise ValueError(f'Cache changed search {key}, {base}')
    return runs, counts


def savings(base, other):
    return round(100 * (1 - other / base), 3) if base else None


def group(radius, rows, measurements):
    runs, counts = measurements
    keys = [(radius, r['stream']) for r in rows]
    n = len(keys)
    queries = sum(int(r['queries']) for r in rows)
    certified = sum(counts[k, 'combined'][0] for k in keys)
    result = dict(sequences=n, queries=queries, update_count=queries-n, skipped=certified,
                  astar_limits=sum(counts[k, 'astar'][5] for k in keys),
                  outcomes=dict(sorted(Counter(r['outcome'] for r in rows).items())))
    for phase in ('all', 'updates'):
        totals, trials = {}, {}
        for method in METHODS:
            # One median per sequence, including the first solve only in 'all'.
            samples = [[sum(runs[k][method][i]) if phase == 'all' else runs[k][method][i][1]
                        for i in TRIALS] for k in keys]
            totals[method] = sum(map(median, samples))
            trials[method] = list(map(sum, zip(*samples)))
        result[phase] = {
            'seconds': {m: round(v / 1e9, 6) for m, v in totals.items()},
            'saved_pct': {label: savings(totals[a], totals[b]) for label, (a, b) in PAIRS.items()},
            'trials_pct': {label: [savings(x, y) for x, y in zip(trials[a], trials[b])]
                           for label, (a, b) in PAIRS.items()},
        }
    # An expansion cap would give A* an unfair advantage in the time ratio.
    if result['astar_limits']:
        for phase in ('all', 'updates'):
            result[phase]['saved_pct']['vs_astar'] = None
            result[phase]['trials_pct']['vs_astar'] = None
    for method in ('static_cache', 'combined_cache'):
        _, hits, misses, expanded, projected, _ = map(sum, zip(*(counts[k, method] for k in keys)))
        plain = sum(counts[k, method.removesuffix('_cache')][4] for k in keys)
        result[method] = dict(hits=hits, probes=hits+misses, expansions=expanded,
                              projections=projected, projections_without_cache=plain)
    return result


def summarize(directory):
    cases, data = read(directory)
    # R=4 has only one arrival. Use the same successful scenarios from R=10
    # onward as an additional check of the effect of early termination.
    common = set.intersection(*({c for c, row in cases[r].items() if row['outcome'] == 'arrived'}
                                for r in RADII if r != '4'))
    result = {}
    for r, rows in cases.items():
        unique = [row for c, row in rows.items() if row['stream'] == c]
        result[r] = dict(unique=group(r, unique, data), all_scenarios=group(r, list(rows.values()), data))
        _, counters = data
        complete = [row for row in rows.values() if counters[(r, row['stream']), 'astar'][5] == 0]
        if complete:
            result[r]['astar_complete'] = group(r, complete, data)
        by_map = defaultdict(list)
        for row in rows.values():
            by_map[row['case'].split('/')[0]].append(row)
        result[r]['by_map'] = {name: group(r, subset, data) for name, subset in by_map.items()}
        if r != '4' and common:
            result[r]['common_arrivals'] = group(r, [rows[c] for c in sorted(common)], data)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.directory), indent=2))
