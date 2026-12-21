"""Pack the original final-moving inputs once per layout, sharing the initial tracks."""
import argparse
import gzip
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .import_suite import convert


def pack(group):
    root, output, layout, profiles = group
    variants = {}
    for profile in sorted(profiles):
        world = convert(root / layout / profile)
        variants[profile] = world.pop("revisions")
    record = dict(layout=layout, world=world, profiles=variants)
    path = output / (layout.replace("/", "__") + ".json.gz")
    with path.open("xb") as file:
        with gzip.GzipFile(fileobj=file, mode="wb", compresslevel=3, mtime=0) as out:
            out.write(json.dumps(record, separators=(",", ":")).encode())
    return layout


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    groups = {}
    for case in json.loads((args.suite / "suite.json").read_text())["cases"]:
        layout, profile = case["directory"].rsplit("/", 1)
        groups.setdefault(layout, []).append(profile)
    assert len(groups) == 50 and all(len(set(v)) == len(v) == 9 for v in groups.values())
    tasks = [(args.suite, args.output, key, groups[key]) for key in sorted(groups)]
    with ProcessPoolExecutor(args.jobs) as pool:
        for layout in pool.map(pack, tasks):
            print(layout, flush=True)
