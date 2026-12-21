"""Record moving-start SIPP-IP queries once per scenario and visibility setting."""
import argparse
import csv
import gzip
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from robot.episode import simulate
from robot.native import ROOT, encode
from .full import SUITE

RADII = ('4', '10', '20', '40', 'all')
HEADER = ['radius', 'case', 'stream', 'outcome', 'tick', 'queries']


def record(source, radius, directory):
    folder = directory / radius
    manifest = folder / (source.name + '.csv')
    if manifest.exists():
        return
    with gzip.open(source, 'rt') as file:
        data = json.load(file)
    folder.mkdir(parents=True, exist_ok=True)
    by_input = {}
    rows = []
    for name, revisions in data['profiles'].items():
        case = data['layout'] + '/' + name
        world = dict(data['world'], revisions=revisions)
        trace = simulate(world, None if radius == 'all' else int(radius), 'static')
        payload = ''.join(encode(world, event) for event in trace['events']).encode()
        # Deduplicate only exact matches within a layout. Keep the mapping to
        # all scenarios so we can report both matched and unique workloads.
        if payload not in by_input:
            by_input[payload] = case
            target = folder / case
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        rows.append([radius, case, by_input[payload], trace['outcome'], trace['tick'],
                     len(trace['events'])])
        del trace
    tmp = manifest.with_suffix('.tmp')
    with tmp.open('w') as file:
        csv.writer(file, lineterminator='\n').writerows(rows)
    tmp.replace(manifest)


def generate(directory, jobs):
    sources = sorted(SUITE.glob('*.json.gz'))
    with ProcessPoolExecutor(jobs) as pool:
        tasks = [pool.submit(record, src, radius, directory)
                 for radius in ('20', '40', 'all', '4', '10') for src in sources]
        for n, task in enumerate(as_completed(tasks), 1):
            task.result()
            print(f'{n}/{len(tasks)}', flush=True)
    with (ROOT / 'results/radii.csv').open() as file:
        prior = {(r['radius'], r['case']): [r['outcome'], r['tick'], r['decisions']]
                 for r in csv.DictReader(file)}
    with (directory / 'manifest.csv').open('w') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(HEADER)
        for radius in RADII:
            for src in sources:
                with (directory / radius / (src.name + '.csv')).open() as part:
                    for row in csv.reader(part):
                        if radius != '40' and prior[radius, row[1]] != row[3:]:
                            raise ValueError(f'Original trajectory changed: {row[:2]}')
                        writer.writerow(row)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    generate(args.directory, args.jobs)
