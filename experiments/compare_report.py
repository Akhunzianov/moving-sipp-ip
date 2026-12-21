"""Recompute paired results, checking answers and trial coverage."""
import argparse
import csv
import json
from collections import defaultdict
from math import ceil
from pathlib import Path
from statistics import median

from .comparison import COMPETITORS
from .run import worlds


def summarize(directory):
    meta = json.loads((directory / "environment.json").read_text())
    with (directory / "episodes.csv").open() as f:
        episodes = list(csv.DictReader(f))
    names = {name for name, _ in worlds()}
    if {e["case"] for e in episodes} != names or len(episodes) != len(names):
        raise ValueError("Incomplete scenario set")
    trials = range(1, meta["repeats"] + 1)
    groups = defaultdict(list)
    with (directory / "queries.csv").open() as f:
        for q in csv.DictReader(f):
            key = q["case"], int(q["query"]), q["method"]
            groups[key].append(q)

    totals = {m: defaultdict(float) for m in COMPETITORS}
    updates = defaultdict(list)
    cutoffs = defaultdict(int)
    matched = 0
    faster = 0
    for e in episodes:
        elapsed = {m: [0.0] * len(trials) for m in COMPETITORS}
        for i in range(int(e["decisions"])):
            reference = None
            for m in COMPETITORS:
                rows = groups.pop((e["case"], i, m))
                if [int(q["trial"]) for q in rows] != list(trials):
                    raise ValueError("Missing or repeated trial")
                answers = {(q["tick"], q["status"], q["cost_ticks"]) for q in rows}
                if len(answers) != 1:
                    raise ValueError("Nondeterministic answer")
                answer = answers.pop()
                if answer[1] == "expansion_limit":
                    cutoffs[m] += 1
                elif reference is None:
                    reference = answer
                elif answer != reference:
                    raise ValueError(f"Different answers for {e['case']}, query {i}")
                times = [float(q["us"]) for q in rows]
                for j, us in enumerate(times):
                    elapsed[m][j] += us
                if i:
                    updates[m].append(median(times))
                totals[m]["expansions"] += int(rows[0]["expansions"])
                totals[m]["certificates"] += int(rows[0]["certified"] == "True")
            matched += 1
        faster += median(elapsed["combined"]) < median(elapsed["static"])
        for m in COMPETITORS:
            totals[m]["total_us"] += median(elapsed[m])
    if groups or cutoffs:
        raise ValueError(f"Unpaired measurements or inconclusive answers: {dict(cutoffs)}")
    result = dict(episodes=len(episodes), requests=matched, updates=matched-len(episodes),
                  faster_than_static=faster)
    for m in COMPETITORS:
        result[m] = dict(total_s=round(totals[m]["total_us"]/1e6, 6),
                         expansions=int(totals[m]["expansions"]),
                         certificates=int(totals[m]["certificates"]),
                         p95_ms=round(sorted(updates[m])[ceil(.95*len(updates[m]))-1]/1000, 5))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    print(json.dumps(summarize(parser.parse_args().directory), indent=2))
