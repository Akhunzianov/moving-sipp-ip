"""One-time conversion of the team's final-moving benchmark. Data already included."""
import argparse
import csv
import gzip
import json
from pathlib import Path


def convert(folder):
    base = json.loads((folder.parent / "base.json").read_text())
    obstacles = sorted(base["forecasts"][0]["obstacles"], key=lambda o: o["id"])
    assert [o["id"] for o in obstacles] == list(range(len(obstacles)))
    world = {k: base[k] for k in ("grid", "start", "goal", "horizon")}
    world.update(limit=1000000, radius=None, merge_ticks=10,
                 carts=[o["nodes"] for o in obstacles],
                 extras=[o["extra_reservations"] for o in obstacles], revisions=[])
    with gzip.open(folder / "trajectory-changes.json.gz", "rt") as source:
        for batch in json.load(source):
            for change in batch["changes"]:
                i = change["obstacle"]
                assert change["before"] == obstacles[i]
                obstacles[i] = change["after"]
                assert world["extras"][i] == obstacles[i]["extra_reservations"]
                world["revisions"].append(dict(tick=batch["revision_tick"], cart=i,
                                               track=obstacles[i]["nodes"]))
    return world


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with open("results/revisions/episodes.csv") as cases, gzip.open(args.output, "xt") as out:
        for case in csv.DictReader(cases):
            key = case["case"]
            data = dict(case=key, world=convert(args.suite / key))
            print(json.dumps(data, separators=(",", ":")), file=out)
