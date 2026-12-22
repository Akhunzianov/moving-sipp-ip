"""Run one moving-start episode and save its trace."""
import argparse
import gzip
import json
from pathlib import Path

from .episode import simulate
from .native import METHODS


def compact(trace):
    # The reference output is deterministic across runs and does not include timing.
    for event in trace["events"]:
        for key in ("us", "preprocessing_us"):
            del event["result"][key]
    return trace


def load_world(path, profile=None, list_profiles=False):
    """Read a standalone world or combine a suite layout with one set of revisions."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        data = json.load(source)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")

    if "profiles" not in data:
        if profile is not None or list_profiles:
            raise ValueError("--profile and --list-profiles require a suite file")
        return data

    profiles = data["profiles"]
    if not isinstance(profiles, dict) or not profiles or not isinstance(data.get("world"), dict):
        raise ValueError("Expected a suite file with a world and named profiles")
    if list_profiles:
        print(*sorted(profiles), sep="\n")
        return None
    if profile not in profiles:
        reason = "Specify --profile" if profile is None else f"Unknown profile {profile!r}"
        raise ValueError(f"{reason}. Available profiles: {', '.join(sorted(profiles))}")
    return dict(data["world"], revisions=profiles[profile])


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
