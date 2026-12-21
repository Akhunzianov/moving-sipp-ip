"""Timed comparison on identical moving queries at radius 10."""
import argparse
import json
import platform
import subprocess
from pathlib import Path

from robot.episode import simulate
from .run import measure_events, worlds, write_rows

COMPETITORS = ("astar", "fresh", "static", "combined")


def run(directory):
    directory.mkdir(parents=True, exist_ok=False)
    info = dict(suite="comparison", radius=10, methods=COMPETITORS, repeats=3,
                platform=platform.platform(), python=platform.python_version(),
                compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0])
    (directory / "environment.json").write_text(json.dumps(info, indent=2) + "\n")
    with (directory / "episodes.csv").open("w") as episodes, (directory / "queries.csv").open("w") as queries:
        for i, (name, world) in enumerate(worlds()):
            trace = simulate(world, 10)
            events = trace["events"]
            rows = measure_events(world, events, name, i, 3, COMPETITORS)
            write_rows(queries, rows)
            write_rows(episodes, [dict(case=name, decisions=len(events),
                                       outcome=trace["outcome"], tick=trace["tick"])])
            cutoffs = sum(q["status"] == "expansion_limit" for q in rows if q["trial"] == 1)
            print(i + 1, name, len(events), "cutoffs", cutoffs, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args().out)
