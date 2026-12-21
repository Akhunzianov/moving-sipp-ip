"""One persistent C++ process per method and episode. No hidden observations."""
import json
import subprocess
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Keep archived pilots reproducible when adding a CLI method.
PILOT_METHODS = ("fresh", "suffix", "cache", "static", "combined")
DEFENSE_METHODS = ("astar", "static", "combined", "combined_cache")
METHODS = tuple(dict.fromkeys((*DEFENSE_METHODS, *PILOT_METHODS, "static_cache")))


def encode(world, event):
    grid = world["grid"]
    blocks = event["reservations"]
    values = [world["horizon"], *event["state"], event["tick"], *world["goal"],
              world.get("limit", 300000)]
    lines = [f"{len(grid)} {len(grid[0])}", " ".join(map(str, values)),
             *grid, str(len(blocks))]
    lines.extend(" ".join(map(str, block)) for block in blocks)
    return "\n".join(lines) + "\n"


@contextmanager
def session(method):
    with subprocess.Popen([ROOT / "build/plan", method], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as process:
        def solve(world, event):
            process.stdin.write(encode(world, event))
            process.stdin.flush()
            line = process.stdout.readline()
            if not line:
                raise RuntimeError(f"Planner exited early ({process.poll()})")
            return json.loads(line)

        yield solve
        process.stdin.close()
        if process.wait():
            raise RuntimeError("Planner failed")
