"""Run one moving-start episode and save its trace."""
import argparse
import json
from pathlib import Path

from .episode import simulate
from .native import METHODS
from .scenarios import read_input, select_world


def compact(trace):
    # The reference output is deterministic across runs and does not include timing.
    for event in trace["events"]:
        for key in ("us", "preprocessing_us"):
            del event["result"][key]
    return trace


def load_world(path, profile=None, list_profiles=False):
    data = read_input(path)
    if list_profiles:
        if "profiles" not in data:
            raise ValueError("--list-profiles requires a suite file")
        print(*sorted(data["profiles"]), sep="\n")
        return None
    return select_world(data, profile)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Scenario JSON or suite layout (.json.gz)")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--profile", help="Run this trajectory revision profile from a suite file")
    selection.add_argument("--list-profiles", action="store_true", help="List profiles and exit")
    parser.add_argument("--method", choices=METHODS, default="combined")
    parser.add_argument("--radius", help="Distance in cells, or all")
    parser.add_argument("--output", type=Path, default=Path("build/demo"))
    args = parser.parse_args()
    try:
        world = load_world(args.input, args.profile, args.list_profiles)
    except (OSError, EOFError, ValueError) as error:
        parser.error(str(error))
    if world is None:
        return
    radius = world.get("radius") if args.radius is None else (
        None if args.radius == "all" else int(args.radius))
    trace = compact(simulate(world, radius, args.method))
    for event in trace["events"]:
        result = event["result"]
        strategy = "certificate" if result["certified"] else "search"
        print(f"t={event['tick']:3}  {strategy:12}  ETA={result['cost_ticks']}  "
              f"expansions={result['expansions']}")
    print(trace["outcome"], trace["tick"])
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "trace.json").open("w", encoding="utf-8") as output:
        json.dump(trace, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
