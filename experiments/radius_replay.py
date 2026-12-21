"""Run each distinct input once. Rotate both visibility and method order."""
import argparse
import csv
import gzip
import json
import os
import platform
import shutil
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path

from robot.native import ROOT
from .radius_inputs import RADII

HEADER = ['radius', 'stream', 'method', 'trial', 'queries', 'first_ns', 'updates_ns',
          'certified', 'hits', 'misses', 'expansions', 'projections', 'limits']


def ordered_streams(manifest):
    # Interleave radii within each layout. Every query in one stream has
    # to be replayed in chronological order by the same planner.
    layouts = defaultdict(lambda: defaultdict(set))
    with manifest.open() as file:
        for row in csv.DictReader(file):
            stream = row['stream']
            layouts[stream.rsplit('/', 1)[0]][row['radius']].add(stream)
    for i, layout in enumerate(sorted(layouts)):
        order = RADII[i % len(RADII):] + RADII[:i % len(RADII)]
        streams = [sorted(layouts[layout][r]) for r in order]
        for group in zip_longest(*streams):
            for r, stream in zip(order, group):
                if stream:
                    yield r, stream


def worker(cpu, items, inputs, records, total):
    for index, radius, stream in items:
        path = records / (radius + '__' + stream.replace('/', '__') + '.csv')
        if path.exists():
            continue
        with (inputs / radius / stream).open('rb') as query:
            command = ['taskset', '-c', str(cpu), ROOT / 'build/radius_replay', str(index)]
            result = subprocess.check_output(command, stdin=query)
        rows = list(csv.reader(result.decode().splitlines()))
        if len(rows) != 25:
            raise ValueError(f'Incomplete replay {radius}, {stream}')
        tmp = path.with_suffix('.tmp')
        with tmp.open('w') as file:
            csv.writer(file, lineterminator='\n').writerows([radius, stream, *row] for row in rows)
        tmp.replace(path)
        print(index+1, '/', total, radius, stream, flush=True)


def run(inputs, output, cpus):
    if len(cpus) != len(set(cpus)) or not set(cpus) <= os.sched_getaffinity(0):
        raise ValueError('Specify unique available CPU IDs')
    output.mkdir(parents=True, exist_ok=True)
    records = output / 'runs'
    records.mkdir(exist_ok=True)
    metadata = dict(cpu=cpus, platform=platform.platform(),
                    compiler=subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                    warmup=1, repeats=5, radii=RADII)
    meta = output / 'environment.json'
    environment = json.dumps(metadata, indent=2) + '\n'
    if meta.exists() and meta.read_text() != environment:
        raise ValueError('Environment changed, use a fresh directory')
    meta.write_text(environment)
    manifest = inputs / 'manifest.csv'
    target = output / 'manifest.csv'
    if target.exists() and manifest.read_bytes() != target.read_bytes():
        raise ValueError('Inputs changed, use a fresh directory')
    shutil.copyfile(manifest, target)
    streams = list(ordered_streams(manifest))
    # Keep every version of one layout on the same core. The five
    # algorithms within a stream always run in the same process, serially.
    layouts = {}
    batches = [[] for _ in cpus]
    for index, (radius, stream) in enumerate(streams):
        layout = stream.rsplit('/', 1)[0]
        slot = layouts.setdefault(layout, len(layouts) % len(cpus))
        batches[slot].append((index, radius, stream))
    with ThreadPoolExecutor(len(cpus)) as pool:
        jobs = [pool.submit(worker, cpu, batch, inputs, records, len(streams))
                for cpu, batch in zip(cpus, batches)]
        for job in jobs:
            job.result()
    with gzip.open(output / 'times.csv.gz', 'wt') as file:
        file.write(','.join(HEADER) + '\n')
        for path in sorted(records.glob('*.csv')):
            file.write(path.read_text())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('inputs', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cpus', nargs='+', type=int, default=[min(os.sched_getaffinity(0))])
    args = parser.parse_args()
    run(args.inputs, args.output, args.cpus)
