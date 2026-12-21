"""Generate exact input streams in parallel, then time the planners serially."""
import argparse
import csv
import gzip
import json
import platform
import subprocess
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from robot.episode import simulate
from robot.native import ROOT, encode
from .full import SUITE

METHODS = ("static", "combined", "astar")


def prepare(path, cache):
    with gzip.open(path, "rt") as source:
        data = json.load(source)
    # Byte-for-byte equality, including map, start, time and every reservation.
    streams = {}
    aliases = {}
    for profile, changes in data["profiles"].items():
        world = dict(data["world"], revisions=changes)
        events = simulate(world, 10, "static")["events"]
        payload = "".join(encode(world, event) for event in events).encode()
        key = data["layout"] + "/" + profile
        if payload not in streams:
            streams[payload] = key
            target = cache / key
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        aliases[key] = streams[payload]
    return aliases


def generate(cache, jobs):
    cache.mkdir(parents=True, exist_ok=False)
    aliases = {}
    with ProcessPoolExecutor(jobs) as pool:
        tasks = [pool.submit(prepare, path, cache) for path in sorted(SUITE.glob("*.json.gz"))]
        for task in as_completed(tasks):
            aliases.update(task.result())
            print("prepared", len(aliases), flush=True)
    (cache / "aliases.json").write_text(json.dumps(aliases, sort_keys=True, indent=2) + "\n")


def read_counts(directory):
    cases = defaultdict(list)
    for path in sorted(directory.glob("*.csv")):
        with path.open() as file:
            for row in csv.DictReader(file):
                cases[row["case"]].append(row)
    if len(cases) != 450:
        raise ValueError("Incomplete reference counts")
    return cases


def measure(cache, counts, output):
    reference = read_counts(counts)
    aliases = json.loads((cache / "aliases.json").read_text())
    if set(reference) != set(aliases):
        raise ValueError("Missing or unexpected stream")
    output.mkdir(parents=True, exist_ok=False)
    (output / "aliases.json").write_text(json.dumps(aliases, indent=2) + "\n")
    meta = dict(radius=10, methods=METHODS, warmup=1, repeats=3,
                platform=platform.platform(), python=platform.python_version(),
                compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0])
    (output / "environment.json").write_text(json.dumps(meta, indent=2) + "\n")
    with (output / "times.csv").open("x") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["case", "trial", "method", "query", "us"])
        for index, key in enumerate(sorted(set(aliases.values()))):
            payload = (cache / key).read_bytes()
            for trial in range(4):
                offset = (index + trial) % len(METHODS)
                for method in METHODS[offset:] + METHODS[:offset]:
                    result = subprocess.run([ROOT / "build/plan", method], input=payload,
                                            stdout=subprocess.PIPE, check=True)
                    rows = zip(result.stdout.splitlines(), reference[key], strict=True)
                    for i, (line, ref) in enumerate(rows):
                        answer = json.loads(line)
                        status = ref["astar_status" if method == "astar" else "status"]
                        if (answer["status"] != status or
                                answer["expansions"] != int(ref[method]) or
                                (status == "solved" and answer["cost_ticks"] != int(ref["eta"]))):
                            raise ValueError((key, method, i))
                        if trial:
                            writer.writerow([key, trial, method, i, answer["us"]])
            file.flush()
            print(index + 1, key, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--counts", type=Path, default=Path("results/full"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        measure(args.cache, args.counts, args.out)
    else:
        generate(args.cache, args.jobs)
