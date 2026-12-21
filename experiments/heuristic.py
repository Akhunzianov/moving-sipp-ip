"""Measure identical map/goal pairs and verify the saved paired timings."""
import argparse
import csv
import gzip
import json
import subprocess
from collections import Counter
from pathlib import Path
from statistics import median

from .four_way import inputs
from robot.native import ROOT

COLUMNS = ['map', 'trial', 'states', 'build_ns', 'explicit_heap_ns', 'implicit_heap_ns', 'dial_ns']


def maps():
    """Each recorded map uses one grid and goal, independent of the forecast."""
    worlds = {}
    for path in sorted((ROOT/'experiments/suite').glob('*.json.gz')):
        with gzip.open(path, 'rt') as file:
            item = json.load(file)
        name = item['layout'].split('/')[0]
        grid, goal = item['world']['grid'], item['world']['goal']
        if worlds.setdefault(name, (grid, goal)) != (grid, goal):
            raise ValueError(f'Changed map or goal for {name}')
    return worlds


def measure(output, worlds):
    lines = []
    for grid, goal in worlds.values():
        lines.append(' '.join(map(str, [len(grid), len(grid[0]), *goal])))
        lines.extend(grid)
    result = subprocess.check_output([ROOT/'build/heuristic_bench'],
                                     input='\n'.join(lines)+'\n', text=True)
    names = list(worlds)
    with output.open('x') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(COLUMNS)
        for index, *values in csv.reader(result.splitlines()):
            writer.writerow([names[int(index)], *values])


def summarize(path, worlds):
    counts = Counter(case.split('/')[0] for case in inputs())
    if set(worlds) != set(counts):
        raise ValueError('Missing map')
    timings = {}
    with path.open() as file:
        reader = csv.reader(file)
        if next(reader) != COLUMNS:
            raise ValueError('Bad header')
        for name, *values in reader:
            trial, size, build, old, heap, dial = map(int, values)
            grid, _ = worlds[name]
            if ((name, trial) in timings or trial not in range(1, 13)
                    or size != 8 * len(grid) * len(grid[0])
                    or min(build, heap, dial) <= 0 or build > old):
                raise ValueError(f'Invalid trial {trial} on {name}')
            timings[name, trial] = build, old, heap, dial
    if len(timings) != 12 * len(worlds):
        raise ValueError('Incomplete measurements')

    by_map = {}
    weighted = [0.0] * 4
    states = 0
    for name in sorted(worlds):
        grid, _ = worlds[name]
        states += len(grid) * len(grid[0]) * 8
        runs = [timings[name, t] for t in range(1, 13)]
        times = [median(column) for column in zip(*runs)]
        for i, value in enumerate(times):
            weighted[i] += value * counts[name]
        by_map[name] = dict(sequences=counts[name], build_ms=round(times[0]/1e6, 6),
                            explicit_heap_ms=round(times[1]/1e6, 6),
                            implicit_heap_ms=round(times[2]/1e6, 6),
                            dial_ms=round(times[3]/1e6, 6), speedup=round(times[1]/times[3], 3))
    # Weight by how many cold starts of each map occur in the four-way replay.
    return dict(states=states, repeats=12, by_map=by_map,
                weighted_speedup=round(weighted[1]/weighted[3], 3),
                weighted_graph_pct=round(100*weighted[0]/weighted[1], 2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('csv', type=Path)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    worlds = maps()
    if args.run:
        measure(args.csv, worlds)
    print(json.dumps(summarize(args.csv, worlds), indent=2))
