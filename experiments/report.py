"""Recompute the aggregate statistics and reject incomplete or unpaired trials."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
from statistics import median

from robot.native import PILOT_METHODS
from .run import RADII
from .revisions import cases


def load(directory):
    meta = json.loads((directory / "environment.json").read_text())
    with (directory / "episodes.csv").open() as f:
        episodes = list(csv.DictReader(f))
    counts = {e["case"]: int(e["decisions"]) for e in episodes}
    if counts != {d["case"]: len(d["events"]) for d in cases()} or len(episodes) != 60:
        raise ValueError("Incomplete revision suite")
    rows = defaultdict(list)
    answers = {}
    with (directory / "queries.csv").open() as f:
        for q in csv.DictReader(f):
            key = q["case"], int(q["query"])
            answer = q["tick"], q["status"], q["cost_ticks"]
            if answers.setdefault(key, answer) != answer:
                raise ValueError(f"Different answers for {key}")
            rows[q["case"], q["method"], int(q["trial"])].append(q)
    trials = range(1, meta["repeats"]+1)
    for case, n in counts.items():
        for method in PILOT_METHODS:
            for t in trials:
                if [int(q["query"]) for q in rows[case, method, t]] != list(range(n)):
                    raise ValueError(f"Incomplete trial {case}, {method}, {t}")
    return episodes, rows, trials


def metrics(cases, rows, trials, method):
    elapsed, updates, first = [], [], []
    for case in cases:
        runs = [rows[case, method, t] for t in trials]
        elapsed.append(median(sum(float(q["us"]) for q in run) for run in runs))
        for queries in list(zip(*runs))[1:]:
            updates.append(median(float(q["us"]) for q in queries))
        first.extend(runs[0])
    hits = sum(int(q["hits"]) for q in first)
    probes = hits + sum(int(q["misses"]) for q in first)
    return dict(total_s=round(sum(elapsed)/1e6, 5), queries=len(first),
                updates=len(updates), certificates=sum(q["certified"] == "True" for q in first),
                p95_ms=round(sorted(updates)[ceil(.95*len(updates))-1]/1000, 4) if updates else None,
                expansions=sum(int(q["expansions"]) for q in first),
                hits=hits, probes=probes)


def summarize(directory):
    episodes, rows, trials = load(directory)
    groups = defaultdict(list)
    for e in episodes:
        for group in ("revisions", e["profile"], e["map"]):
            groups[group].append(e["case"])
    return {g: {m: metrics(items, rows, trials, m) for m in PILOT_METHODS}
            for g, items in groups.items()}


def visibility(directory):
    expected = {data["case"] for data in cases()}
    with (directory / "visibility.csv").open() as f:
        rows = list(csv.DictReader(f))
    pairs = {(e["case"], e["radius"]): e for e in rows}
    keys = {(name, str(r or "all")) for name in expected for r in RADII}
    if set(pairs) != keys or len(rows) != len(keys):
        raise ValueError("Incomplete visibility experiment")
    result = {}
    for radius in RADII:
        label = str(radius or "all")
        group = [e for e in rows if e["radius"] == label]
        result[label] = dict(outcomes=Counter(e["outcome"] for e in group),
                             decisions=sum(int(e["decisions"]) for e in group))
    with (directory / "comparison/episodes.csv").open() as f:
        comparison = list(csv.DictReader(f))
    if {e["case"] for e in comparison} != expected or len(comparison) != len(expected):
        raise ValueError("Incomplete R=10 comparison")
    for e in comparison:
        baseline = pairs[e["case"], "10"]
        if any(e[k] != baseline[k] for k in ("outcome", "tick", "decisions")):
            raise ValueError(f"Different R=10 trace for {e['case']}")
    return dict(visibility=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--visibility", action="store_true")
    args = parser.parse_args()
    report = visibility if args.visibility else summarize
    print(json.dumps(report(args.directory), indent=2))
