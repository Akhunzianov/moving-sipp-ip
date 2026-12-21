"""Run one moving-start episode and save its trace."""
import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--method", choices=METHODS, default="combined")
    parser.add_argument("--radius", help="Distance in cells, or all")
    parser.add_argument("--output", type=Path, default=Path("build/demo"))
    args = parser.parse_args()
    world = json.loads(args.input.read_text())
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
    (args.output/"trace.json").write_text(json.dumps(trace, indent=2) + "\n")


if __name__ == "__main__":
    main()
