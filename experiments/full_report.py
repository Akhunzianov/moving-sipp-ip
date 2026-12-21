"""Recompute the paired comparison and check coverage of all input variants."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from .full import SUITE
from .timing import METHODS, read_counts


def work(cases):
    rows = [r for seq in cases.values() for r in seq]
    expanded = {m: sum(int(r[m]) for r in rows) for m in METHODS}
    return dict(sequences=len(cases), queries=len(rows), updates=len(rows)-len(cases),
                reused=sum(int(r["certified"]) for r in rows), expansions=expanded,
                saved_pct=round(100*(1-expanded["combined"]/expanded["static"]), 2))


def check_cases(cases, aliases):
    layouts = {p.name.split(".")[0].replace("__", "/") for p in SUITE.glob("*.json.gz")}
    profiles = {key.split("/")[-1] for key in cases}
    expected = {base + "/" + profile for base in layouts for profile in profiles}
    if len(layouts) != 50 or len(profiles) != 9 or set(cases) != expected or set(aliases) != expected:
        raise ValueError("Incomplete layout or profile coverage")
    for key, seq in cases.items():
        ref = cases[aliases[key]]
        if aliases[aliases[key]] != aliases[key]:
            raise ValueError("Expected direct mapping to representative")
        for i, (q, same) in enumerate(zip(seq, ref, strict=True)):
            if (int(q["query"]) != i or q["radius"] != "10" or q["status"] != q["astar_status"]
                    or q["status"] == "expansion_limit" or
                    (q["certified"] == "1" and (not i or int(q["combined"]))) or
                    any(q[k] != same[k] for k in q if k not in ("case", "end", "outcome"))):
                raise ValueError((key, i))


def read_times(path, unique):
    measurements = defaultdict(dict)
    with path.open() as file:
        for q in csv.DictReader(file):
            key = q["case"], int(q["query"]), q["method"]
            trial, us = int(q["trial"]), float(q["us"])
            if trial in measurements[key] or us < 0 or not isfinite(us):
                raise ValueError("Repeated or invalid measurement")
            measurements[key][trial] = us
    for case, seq in unique.items():
        for i in range(len(seq)):
            for method in METHODS:
                if set(measurements[case, i, method]) != {1, 2, 3}:
                    raise ValueError((case, i, method))
    if len(measurements) != len(METHODS)*sum(map(len, unique.values())):
        raise ValueError("Unexpected rows")
    return measurements


def timing(cases, measurements):
    totals = Counter()
    updates = defaultdict(list)
    wins = 0
    for case, seq in cases.items():
        elapsed = {}
        for m in METHODS:
            runs = [measurements[case, i, m] for i in range(len(seq))]
            elapsed[m] = median(sum(q[j] for q in runs) for j in (1, 2, 3))
            totals[m] += elapsed[m]
            updates[m].extend(median(q.values()) for q in runs[1:])
        wins += elapsed["combined"] < elapsed["static"]
    return dict(**work(cases), total_s={m: round(totals[m]/1e6, 6) for m in METHODS},
                p95_ms={m: round(sorted(v)[ceil(.95*len(v))-1]/1000, 5) for m, v in updates.items()},
                time_saved_pct=round(100*(1-totals["combined"]/totals["static"]), 2),
                faster=wins)


def visibility(path, cases):
    counts = defaultdict(Counter)
    seen = set()
    with path.open() as file:
        for r in csv.DictReader(file):
            case, radius = r["case"], r["radius"]
            if (case, radius) in seen or radius not in ("4", "10", "20", "all"):
                raise ValueError("Repeated or unexpected episode")
            seen.add((case, radius))
            ref = cases[case]
            if radius == "10" and (len(ref) != int(r["decisions"]) or
                                   (ref[0]["outcome"], ref[0]["end"]) != (r["outcome"], r["tick"])):
                raise ValueError(case)
            counts[radius][r["outcome"]] += 1
            counts[radius]["queries"] += int(r["decisions"])
    if len(seen) != 4*len(cases):
        raise ValueError("Incomplete visibility sweep")
    return counts


def summarize(directory):
    cases = read_counts(directory / "full")
    aliases = json.loads((directory / "timing/aliases.json").read_text())
    check_cases(cases, aliases)
    unique = {key: cases[key] for key in sorted(set(aliases.values()))}
    measurements = read_times(directory / "timing/times.csv", unique)
    maps = sorted({key.split("/")[0] for key in cases})
    by_map = {m: timing({k: seq for k, seq in unique.items() if k.startswith(m + "/")},
                        measurements) for m in maps}
    return dict(all_cases=work(cases), distinct=timing(unique, measurements), by_map=by_map,
                radii=visibility(directory / "radii.csv", cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    print(json.dumps(summarize(parser.parse_args().directory), indent=2))
