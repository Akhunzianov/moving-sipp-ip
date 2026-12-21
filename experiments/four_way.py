"""Measure four planners on the same recorded inputs, with one warmup per planner."""
import argparse
import csv
import json
import platform
from pathlib import Path
import subprocess

from robot.native import DEFENSE_METHODS as METHODS, ROOT
from .timing import read_counts

TRIALS = (1, 2, 3)


def inputs(streams=None):
    aliases = json.loads((ROOT / "results/timing/aliases.json").read_text())
    if streams is not None:
        generated = json.loads((streams / "aliases.json").read_text())
        if generated != aliases:
            raise ValueError("Regenerated sequence grouping differs from the reference")
    reference = read_counts(ROOT / "results/full")
    return {key: reference[key] for key in sorted(set(aliases.values()))}


def measure(method, payload, expected):
    lines = subprocess.check_output([ROOT / "build/plan", method], input=payload).splitlines()
    answers = [json.loads(line) for line in lines]
    reference = "combined" if method == "combined_cache" else method
    for i, (answer, row) in enumerate(zip(answers, expected, strict=True)):
        if (answer["status"] != row["status"]
                or answer["expansions"] != int(row[reference])
                or (answer["status"] == "solved" and answer["cost_ticks"] != int(row["eta"]))
                or (reference == "combined" and answer["certified"] != bool(int(row["certified"])))):
            raise ValueError((row["case"], method, i))
    return answers


def run(streams, directory):
    sequences = inputs(streams)
    directory.mkdir(parents=True, exist_ok=True)
    metadata = dict(radius=10, methods=list(METHODS), warmup=1, repeats=len(TRIALS),
                    platform=platform.platform(), python=platform.python_version(),
                    compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0])
    meta = directory / "environment.json"
    if meta.exists() and json.loads(meta.read_text()) != metadata:
        raise ValueError("Use a new directory for a different environment")
    meta.write_text(json.dumps(metadata, indent=2) + "\n")
    for index, (key, expected) in enumerate(sequences.items()):
        path = directory / (key.replace("/", "__") + ".csv")
        if path.exists():
            continue
        payload = (streams / key).read_bytes()
        rows = []
        for trial in (0, *TRIALS):
            offset = (index + trial) % len(METHODS)
            paths = None
            for method in METHODS[offset:] + METHODS[:offset]:
                answers = measure(method, payload, expected)
                if method in ("combined", "combined_cache"):
                    solution = [a["steps"] for a in answers]
                    if paths is not None and paths != solution:
                        raise ValueError(f"Cache changed the path on {key}")
                    paths = solution
                if trial:
                    for i, a in enumerate(answers):
                        rows.append((method, trial, i, a["us"], a["hits"], a["misses"], a["preprocessing_us"]))
        # An interrupted experiment can resume at the next complete sequence.
        tmp = path.with_suffix(".tmp")
        with tmp.open("w") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(["method", "trial", "query", "us", "hits", "misses", "preprocessing_us"])
            writer.writerows(rows)
        tmp.replace(path)
        print(index+1, key, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("streams", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    run(args.streams, args.directory)
