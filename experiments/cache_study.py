"""Audit per-query measurements and aggregate paired timings by sequence."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from math import ceil
from pathlib import Path
from statistics import median

from .four_way import inputs

HEADER = ['case', 'version', 'trial', 'cache', 'query', 'ns', 'hits', 'misses', 'projections']
PHASES = ('all', 'first', 'updates', 'search_updates', 'certified')


def pack(source, output):
    """Bundle complete checkpoints without requiring Git or historical binaries to read them."""
    output.mkdir(exist_ok=True, parents=True)
    (output/'environment.json').write_bytes((source/'environment.json').read_bytes())
    with gzip.open(output/'times.csv.gz', 'xt', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(HEADER)
        for case in inputs():
            path = source/(case.replace('/', '__')+'.csv.gz')
            with gzip.open(path, 'rt') as raw:
                for row in csv.reader(raw):
                    writer.writerow([case, *row])


def read(directory, reference, versions, trials):
    # Keyed by (case, version, enabled, query); all times are nanoseconds.
    times = defaultdict(dict)
    counts = {}
    with gzip.open(directory/'times.csv.gz', 'rt') as file:
        reader = csv.reader(file)
        if next(reader) != HEADER:
            raise ValueError('Unexpected columns')
        for case, version, *values in reader:
            trial, enabled, query, ns, hits, misses, projections = map(int, values)
            key = case, version, enabled, query
            if (case not in reference or version not in versions or enabled not in (0, 1)
                    or trial not in trials or trial in times[key]
                    or not 0 <= query < len(reference[case]) or min(ns, hits, misses, projections) < 0):
                raise ValueError(f'Bad sample {key}, trial {trial}')
            row = reference[case][query]
            probes = int(row['combined']) if enabled and query else 0
            if hits + misses != probes:
                raise ValueError(f'Bad probe count {key}')
            # Both versions must use exactly the same transitions.
            expected = counts.setdefault((case, enabled, query), (hits, misses, projections))
            if expected != (hits, misses, projections):
                raise ValueError(f'Changed cache behavior {key}')
            times[key][trial] = ns
    required = 2 * len(versions) * sum(map(len, reference.values()))
    if len(times) != required or any(len(row) != len(trials) for row in times.values()):
        raise ValueError('Missing measurements')
    return times, counts


def report(directory):
    meta = json.loads((directory/'environment.json').read_text())
    versions = meta['versions']
    if versions not in (['after'], ['after', 'before']) or meta['repeats'] < 2 or meta['repeats'] % 2:
        raise ValueError('Expected paired modes and an even number of trials')
    trials = range(1, meta['repeats'] + 1)
    reference = inputs()
    times, counts = read(directory, reference, versions, trials)
    totals = {}
    delays = defaultdict(list)
    for case, rows in reference.items():
        groups = {'all': range(len(rows)), 'first': [0], 'updates': range(1, len(rows)),
                  'search_updates': [i for i in range(1, len(rows)) if not int(rows[i]['certified'])],
                  'certified': [i for i in range(1, len(rows)) if int(rows[i]['certified'])]}
        for v in versions:
            for enabled in (0, 1):
                seq = [times[case, v, enabled, i] for i in groups['all']]
                delays[v, enabled].extend(median(sample.values()) for sample in seq[1:])
                for phase, indices in groups.items():
                    totals[case, v, enabled, phase] = [
                        sum(seq[i][trial] for i in indices) for trial in trials]

    def comparison(cases, v, phase):
        paired = [[median(totals[c, v, flag, phase]) for flag in (0, 1)] for c in cases]
        off, on = map(sum, zip(*paired))
        return dict(off_s=round(off/1e9, 6), on_s=round(on/1e9, 6),
                    saved_pct=round(100*(1-on/off), 3) if off else None,
                    faster=sum(a > b for a, b in paired), slower=sum(a < b for a, b in paired))

    def group(cases, v):
        return {phase: comparison(cases, v, phase) for phase in PHASES}

    def per_trial(v, phase):
        # Same metric as the headline but no median reduction across repeats.
        samples = []
        for i in range(len(trials)):
            off, on = [sum(totals[c, v, flag, phase][i] for c in reference) for flag in (0, 1)]
            samples.append(round(100*(1-on/off), 3) if off else None)
        return samples

    maps = sorted({c.split('/')[0] for c in reference})
    result = {}
    for version in versions:
        result[version] = group(reference, version)
        result[version]['p95_update_ms'] = {
            label: round(sorted(delays[version, flag])[ceil(.95*len(delays[version, flag]))-1]/1e6, 6)
            for flag, label in enumerate(('off', 'on'))}
        result[version]['by_map'] = {
            m: group([c for c in reference if c.startswith(m+'/')], version) for m in maps}
        result[version]['trial_savings_pct'] = {
            p: per_trial(version, p) for p in ('all', 'updates', 'search_updates')}

    calls = sum(map(len, reference.values()))
    reused = sum(int(r['certified']) for seq in reference.values() for r in seq)
    projections = {}
    for flag, label in enumerate(('off', 'on')):
        projections[label] = sum(p for (_, enabled, _), (_, _, p) in counts.items()
                                 if enabled == flag)
    return dict(sequences=len(reference), queries=calls, updates=calls-len(reference),
                search_updates=calls-len(reference)-reused, certified=reused,
                hits=sum(h for h, _, _ in counts.values()),
                misses=sum(m for _, m, _ in counts.values()),
                projections=projections, **result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--pack', type=Path)
    args = parser.parse_args()
    if args.pack:
        pack(args.pack, args.directory)
    print(json.dumps(report(args.directory), indent=2))
