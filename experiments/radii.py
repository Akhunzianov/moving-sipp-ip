"""Success and failure of the same controller at different visibility radii."""
import argparse
import csv
import gzip
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from robot.episode import simulate
from .full import SUITE
from .timing import read_counts


def evaluate(path, radius):
    with gzip.open(path, "rt") as source:
        data = json.load(source)
    rows = []
    for profile, changes in data["profiles"].items():
        world = dict(data["world"], revisions=changes)
        trace = simulate(world, radius, "static")
        rows.append([data["layout"] + "/" + profile, radius or "all",
                     trace["outcome"], trace["tick"], len(trace["events"])])
        del trace
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--counts", type=Path, default=Path("results/full"))
    args = parser.parse_args()
    # R=10 is the controller trajectory already generated in the paired run.
    by_case = read_counts(args.counts)
    rows = [[key, 10, seq[0]["outcome"], seq[0]["end"], len(seq)] for key, seq in by_case.items()]
    with ProcessPoolExecutor(args.jobs) as pool:
        tasks = [pool.submit(evaluate, path, radius) for path in sorted(SUITE.glob("*.json.gz"))
                 for radius in (20, None, 4)]
        for task in as_completed(tasks):
            rows.extend(task.result())
            print(len(rows), flush=True)
    with args.out.open("x") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["case", "radius", "outcome", "tick", "decisions"])
        writer.writerows(sorted(rows, key=lambda row: (row[0], row[1] == "all", row[1])))
