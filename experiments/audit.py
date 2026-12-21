"""Check the unrestricted simulation against the original moving-start queries."""
from .revisions import cases
from .run import worlds
from robot.episode import simulate


def audit():
    count = 0
    for (name, world), reference in zip(worlds(), cases(), strict=True):
        assert name == reference["case"]
        trace = simulate(world, None)
        for actual, expected in zip(trace["events"], reference["events"], strict=True):
            for key in ("tick", "state", "reservations"):
                if actual[key] != expected[key]:
                    raise ValueError(f"{name}, tick {actual['tick']}: {key} mismatch")
            for key in ("status", "cost_ticks"):
                if actual["result"][key] != expected["result"][key]:
                    raise ValueError(f"{name}: {key} mismatch")
            count += 1
        print(name, trace["outcome"], count, flush=True)
    print(f"Matched {count} original requests")


if __name__ == "__main__":
    audit()
