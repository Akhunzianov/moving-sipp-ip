"""Paired replay of moving starts with schedule revisions, independent of sensing."""
import argparse
import gzip
import json
import platform
import subprocess
from pathlib import Path

from .run import measure_events, write_rows


def cases():
    with gzip.open(Path(__file__).with_name("revisions.jsonl.gz"), "rt") as source:
        for line in source:
            yield json.loads(line)


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    (out/"environment.json").write_text(json.dumps(
        dict(suite="revisions", repeats=3, platform=platform.platform(),
             python=platform.python_version(),
             compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0]), indent=2) + "\n")
    with (out/"episodes.csv").open("w") as episodes, (out/"queries.csv").open("w") as queries:
        for i, data in enumerate(cases()):
            case, events = data["case"], data["events"]
            name, seed, density, profile = case.split("/")
            rows = measure_events(data["world"], events, case, i, 3)
            write_rows(queries, rows)
            write_rows(episodes, [dict(case=case, map=name, seed=seed, density=density,
                                       profile=profile, decisions=len(events))])
            print(case, len(events), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args().out)
