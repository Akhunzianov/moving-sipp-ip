"""Run from the repository root with python3 -m notebooks.export."""
import json
from pathlib import Path

from experiments.run import worlds
from robot.episode import simulate
from .playback import animate

WAREHOUSE = "warehouse-10-20-10-2-2/seed-1013/p-0_02/few-cluster-repeated"


def export(directory):
    crossing = json.loads(Path("examples/crossing.json").read_text())
    warehouse = next(w for name, w in worlds() if name == WAREHOUSE)
    for world, radius, filename, title, stride in [
        (crossing, 9, "crossing", "Перекрёсток", 2),
        (warehouse, 10, "warehouse", "Склад", 14)
    ]:
        trace = simulate(world, radius, "combined")
        animate(world, trace, directory / (filename + ".gif"), title, stride, stride == 2)


if __name__ == "__main__":
    export(Path("examples"))
