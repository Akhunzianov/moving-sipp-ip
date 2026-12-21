"""Generate one reference trajectory, then replay identical decision queries."""
import argparse
import csv
import json
import gzip
import subprocess
from pathlib import Path

from robot.episode import simulate, verify
from robot.native import PILOT_METHODS, ROOT, encode

RADII = (4, 10, 20, None)


def worlds():
    with gzip.open(Path(__file__).with_name("worlds.jsonl.gz"), "rt") as source:
        for line in source:
            data = json.loads(line)
            yield data["case"], data["world"]


def replay(world, events, payload, method):
    run = subprocess.run([ROOT/'build/plan', method], input=payload,
                         capture_output=True, check=True)
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    for event, row in zip(events, rows, strict=True):
        verify(world, event, row)
        # A resource limit is inconclusive, never an agreement or a faster solution.
        if row["status"] == "expansion_limit" and method == "astar":
            continue
        ref = event["result"]
        if (row["status"], row["cost_ticks"]) != (ref["status"], ref["cost_ticks"]):
            raise ValueError(f"{method} mismatch at {event['tick']}")
    return rows


def measure_events(world, events, case_id, index, repeats, methods=PILOT_METHODS):
    static = {k: world[k] for k in ("grid", "horizon", "goal", "limit")}
    payload = "".join(encode(static, e) for e in events).encode()
    records = []
    for trial in range(repeats + 1):
        offset = (index + trial) % len(methods)
        for method in methods[offset:] + methods[:offset]:
            rows = replay(static, events, payload, method)
            if trial == 0:
                continue
            for i, row in enumerate(rows):
                row.pop("steps")
                records.append(dict(case=case_id, trial=trial, method=method,
                                    query=i, tick=events[i]["tick"], **row))
    return records


def write_rows(file, rows):
    writer = csv.DictWriter(file, fieldnames=rows[0].keys())
    if file.tell() == 0:
        writer.writeheader()
    writer.writerows(rows)
    file.flush()


def run(out, quick):
    """Measure visibility effects on fresh. Timing is a separate paired experiment."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x") as f:
        for case, world in worlds():
            for radius in RADII:
                trace = simulate(world, radius)
                events = trace["events"]
                row = dict(case=case, radius=radius if radius is not None else "all",
                           outcome=trace["outcome"], tick=trace["tick"],
                           decisions=len(events), initial_eta=events[0]["result"]["cost_ticks"])
                write_rows(f, [row])
                print(case, radius, row["outcome"], len(events), flush=True)
            if quick:
                break


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    run(args.out, args.quick)
