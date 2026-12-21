"""Verify every four-way measurement and compute the figures used in the defense."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from .four_way import METHODS, TRIALS, inputs


def pack(directory, target):
    """Combine the per-sequence checkpoints into a portable compressed CSV."""
    with gzip.open(target, "xt", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["case", "method", "trial", "query", "us", "hits", "misses", "preprocessing_us"])
        for case in inputs():
            path = directory / (case.replace("/", "__") + ".csv")
            with path.open() as file:
                reader = csv.reader(file)
                next(reader)
                for row in reader:
                    writer.writerow([case, *row])


def read(path, expected):
    runs = defaultdict(dict)
    counts = {}
    preparation = defaultdict(dict)
    with gzip.open(path, "rt") as file:
        for row in csv.DictReader(file):
            case, method = row["case"], row["method"]
            index, trial = int(row["query"]), int(row["trial"])
            key = case, method, index
            us = float(row["us"])
            hits, misses = int(row["hits"]), int(row["misses"])
            if (case not in expected or method not in METHODS or trial not in TRIALS
                    or not 0 <= index < len(expected[case]) or trial in runs[key]
                    or us < 0 or not isfinite(us) or min(hits, misses) < 0):
                raise ValueError(f"Bad measurement {key}, trial {trial}")
            if counts.setdefault(key, (hits, misses)) != (hits, misses):
                raise ValueError(f"Inconsistent cache trace {key}")
            probes = int(expected[case][index]["combined"]) if index and method == "combined_cache" else 0
            if hits + misses != probes:
                raise ValueError(f"Unexpected cache count {key}")
            # The earlier four-way archive has no separate preparation column.
            if "preprocessing_us" in row:
                setup = float(row["preprocessing_us"])
                if not 0 <= setup <= us or (index > 0 and setup != 0):
                    raise ValueError(f"Bad preprocessing time {key}")
                if index == 0:
                    preparation[case, method][trial] = setup
            runs[key][trial] = us
    if len(runs) != len(METHODS)*sum(map(len, expected.values())) or any(
            len(seq) != len(TRIALS) for seq in runs.values()):
        raise ValueError("Missing sequence, method or trial")
    return runs, counts, preparation


def summarize(path):
    expected = inputs()
    runs, counts, preparation = read(path, expected)
    # Sum all invocations in each sequence before taking its median.
    seconds = {}
    p95 = {}
    update_seconds = {}
    search_seconds = {}
    for method in METHODS:
        updates = []
        for case, rows in expected.items():
            samples = [runs[case, method, i] for i in range(len(rows))]
            seconds[case, method] = median(sum(s[t] for s in samples) for t in TRIALS) / 1e6
            repeated = samples[1:]
            searched = [s for s, row in zip(repeated, rows[1:]) if not int(row["certified"])]
            for group, target in ((repeated, update_seconds), (searched, search_seconds)):
                target[case, method] = median(sum(s[t] for s in group) for t in TRIALS) / 1e6
            updates.extend(median(s.values()) for s in repeated)
        p95[method] = round(sorted(updates)[ceil(.95*len(updates))-1] / 1000, 5)

    def totals(cases, values=seconds):
        return {m: round(sum(values[c, m] for c in cases), 6) for m in METHODS}

    maps = sorted({case.split("/")[0] for case in expected})
    total = totals(expected)
    cases = {name: [c for c in expected if c.startswith(name + "/")] for name in maps}
    by_map = {name: totals(cases[name]) for name in maps}
    updates_by_map = {name: totals(cases[name], update_seconds) for name in maps}
    hits, misses = map(sum, zip(*counts.values()))
    queries = sum(map(len, expected.values()))
    first = {m: round(sum(median(runs[c, m, 0].values()) for c in expected) / 1e6, 6)
             for m in METHODS}
    setup = {m: round(sum(median(preparation[c, m].values()) for c in expected) / 1e6, 6)
             for m in METHODS} if preparation else None
    return dict(sequences=len(expected), queries=queries, updates=queries-len(expected),
                reused=sum(int(r["certified"]) for seq in expected.values() for r in seq),
                seconds=total, first_seconds=first, preprocessing_seconds=setup,
                update_seconds=totals(expected, update_seconds),
                search_seconds=totals(expected, search_seconds), p95_ms=p95,
                by_map=by_map, updates_by_map=updates_by_map, hits=hits, probes=hits+misses,
                wins=sum(seconds[c, "combined"] < seconds[c, "static"] for c in expected),
                cache_slower=sum(seconds[c, "combined_cache"] > seconds[c, "combined"] for c in expected),
                saved_pct=round(100*(1-total["combined"]/total["static"]), 2),
                cache_cost_pct=round(100*(total["combined_cache"]/total["combined"]-1), 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--pack", type=Path, help="directory produced by experiments.four_way")
    args = parser.parse_args()
    if args.pack:
        pack(args.pack, args.archive)
    print(json.dumps(summarize(args.archive), indent=2))
