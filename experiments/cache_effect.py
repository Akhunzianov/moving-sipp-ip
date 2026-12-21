"""Isolate the projection cache on the R=10 streams, holding the heuristic fixed."""
import argparse
import csv
import json
from math import isfinite
import platform
import subprocess
from collections import defaultdict
from pathlib import Path
from statistics import median

from robot.native import ROOT
from .timing import read_counts

PAIR = ("combined", "combined_cache")


def run(streams, directory):
    refs = read_counts(ROOT / "results/full")
    aliases = json.loads((streams / "aliases.json").read_text())
    if aliases != json.loads((ROOT / "results/timing/aliases.json").read_text()):
        raise ValueError("Unexpected streams")
    directory.mkdir(parents=True, exist_ok=True)
    info = dict(platform=platform.platform(), radius=10, warmup=1, repeats=3,
                compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0])
    meta = directory / "environment.json"
    if meta.exists() and json.loads(meta.read_text()) != info:
        raise ValueError("Incompatible environment")
    meta.write_text(json.dumps(info, indent=2) + "\n")
    log = directory / "runs.csv"
    completed = set()
    if log.exists():
        with log.open() as old:
            completed = {row["case"] for row in csv.DictReader(old)}
    with log.open("a") as file:
        writer = csv.writer(file, lineterminator="\n")
        if file.tell() == 0:
            writer.writerow(["case", "method", "trial", "queries", "us", "hits", "misses"])
        for idx, key in enumerate(sorted(set(aliases.values()))):
            if key in completed:
                continue
            payload = (streams / key).read_bytes()
            baseline = None
            for trial in range(4):
                for method in (PAIR if (idx + trial) % 2 == 0 else PAIR[::-1]):
                    output = subprocess.check_output([ROOT / "build/plan", method], input=payload)
                    answers = [json.loads(line) for line in output.splitlines()]
                    paths = [a["steps"] for a in answers]
                    if baseline is None:
                        baseline = paths
                    if baseline != paths:
                        raise ValueError(f"Different paths on {key}")
                    for i, (a, ref) in enumerate(zip(answers, refs[key], strict=True)):
                        if (a["status"] != ref["status"] or a["expansions"] != int(ref["combined"])
                                or a["certified"] != bool(int(ref["certified"]))
                                or (a["status"] == "solved" and a["cost_ticks"] != int(ref["eta"]))):
                            raise ValueError((key, i, method))
                    if trial:
                        writer.writerow([key, method, trial, len(answers),
                                         *(sum(a[field] for a in answers)
                                           for field in ("us", "hits", "misses"))])
            file.flush()
            if idx % 10 == 0:
                print(idx + 1, key, flush=True)


def report(directory):
    aliases = json.loads((ROOT / "results/timing/aliases.json").read_text())
    cases = sorted(set(aliases.values()))
    refs = read_counts(ROOT / "results/full")
    runs = defaultdict(dict)
    counts = {}
    with (directory / "runs.csv").open() as file:
        for row in csv.DictReader(file):
            key = row["case"], row["method"]
            trial = int(row["trial"])
            sample = tuple(int(row[x]) for x in ("queries", "hits", "misses"))
            if counts.setdefault(key, sample) != sample or trial in runs[key]:
                raise ValueError(key)
            us = float(row["us"])
            if not isfinite(us) or us < 0 or min(sample) < 0:
                raise ValueError(f"Bad measurement {key}")
            if sample[0] != len(refs[key[0]]) or (key[1] == PAIR[0] and any(sample[1:])):
                raise ValueError(f"Wrong count {key}")
            runs[key][trial] = us
    if len(runs) != 2 * len(cases) or any(set(r) != {1, 2, 3} for r in runs.values()):
        raise ValueError("Missing or repeated runs")
    times = {}
    for method in PAIR:
        times[method] = round(sum(median(runs[c, method].values()) for c in cases)/1e6, 6)
    queries, hits, misses = (sum(x) for x in zip(*(counts[c, PAIR[1]] for c in cases)))
    return dict(sequences=len(cases), queries=queries, seconds=times, hits=hits,
                probes=hits+misses, hit_pct=round(100*hits/(hits+misses), 2),
                change_pct=round(100*(times[PAIR[1]]/times[PAIR[0]]-1), 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--streams", type=Path)
    args = parser.parse_args()
    if args.streams:
        run(args.streams, args.directory)
    print(json.dumps(report(args.directory), indent=2))
