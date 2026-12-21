"""Paired work counts. Each scenario starts with three independent, empty planners."""
import argparse
import csv
import gzip
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from robot.episode import simulate
from robot.native import encode
from .run import replay

SUITE = Path(__file__).with_name("suite")


def compare(world, case, radius):
    trace = simulate(world, radius, "static")
    events = trace["events"]
    payload = "".join(encode(world, event) for event in events).encode()
    baseline = [event["result"] for event in events]
    reuse = replay(world, events, payload, "combined")
    astar = replay(world, events, payload, "astar")
    for index, (event, ref, ours, other) in enumerate(zip(events, baseline, reuse, astar, strict=True)):
        yield dict(case=case, radius=radius, outcome=trace["outcome"], end=trace["tick"],
                   query=index, tick=event["tick"], status=ref["status"], eta=ref["cost_ticks"],
                   static=ref["expansions"], combined=ours["expansions"],
                   certified=int(ours["certified"]), astar=other["expansions"],
                   astar_status=other["status"])


def run_layout(path, radius, output):
    with gzip.open(path, "rt") as source:
        data = json.load(source)
    rows = []
    for profile, changes in data["profiles"].items():
        world = dict(data["world"], revisions=changes)
        rows.extend(compare(world, data["layout"] + "/" + profile, radius))
    dest = output / (path.name.split(".")[0] + ".csv")
    with dest.open("x") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path.name, len(rows)


def run(output, radius, jobs):
    output.mkdir(parents=True, exist_ok=False)
    paths = sorted(SUITE.glob("*.json.gz"))
    if len(paths) != 50:
        raise ValueError("Expected 50 layouts")
    with ProcessPoolExecutor(jobs) as pool:
        tasks = [pool.submit(run_layout, path, radius, output) for path in paths]
        for task in as_completed(tasks):
            print(*task.result(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--radius", type=int, default=10)
    args = parser.parse_args()
    run(args.out, args.radius, args.jobs)
