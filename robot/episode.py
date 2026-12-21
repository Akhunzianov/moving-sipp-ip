"""Replan from the current robot state when the visible occupancy changes."""
from collections import deque

from .native import session
from .validation import World, validate, primitives
from .world import check, occupancy, visible


def verify(world, event, result):
    query = dict(world, start=event["state"], start_tick=event["tick"])
    validate(query, event, result)


def simulate(world, radius, method="fresh"):
    """Apply new forecasts between maneuvers and validate against the executed tracks.

    The default preserves the original pilot workload. Use "static" for
    the reference traces and "combined" for the recommended CLI variant.
    """
    check(world)
    if radius is not None and radius < 0:
        raise ValueError("Negative radius")
    tracks = list(world["carts"])
    updates = deque(world.get("revisions", []))

    # Prefix-preserving edits make the final versions the actual executed tracks.
    # This table is only for judging actions, never for planning.
    final = tracks.copy()
    for change in updates:
        final[change["cart"]] = change["track"]
    truth = World(world, {"reservations": occupancy(world, final, range(len(final)))})
    static = {k: world[k] for k in ("grid", "goal", "horizon", "limit") if k in world}
    events, executed = [], []
    state, tick = world["start"], 0
    plan = deque()
    previous_ids = None
    versions = [0] * len(tracks)

    def finish(outcome):
        return dict(outcome=outcome, tick=tick, events=events, executed=executed,
                    radius=radius, method=method)

    with session(method) as solve:
        while True:
            if events and not plan:
                return finish("arrived")

            # A revision inside a committed motion is processed at its end.
            changed = set()
            while updates and updates[0]["tick"] <= tick:
                change = updates.popleft()
                i = change["cart"]
                tracks[i] = change["track"]
                versions[i] += 1
                changed.add(i)

            ids = visible(tracks, state, tick, radius)
            if ids != previous_ids or changed.intersection(ids):
                previous_ids = ids
                blocks = occupancy(world, tracks, ids)
                if not events or blocks != events[-1]["reservations"]:
                    event = dict(state=state, tick=tick, visible=ids,
                                 versions=[versions[i] for i in ids], reservations=blocks)
                    result = solve(static, event)
                    verify(static, event, result)
                    events.append(dict(event, result=result))
                    if result["status"] != "solved":
                        return finish(result["status"])
                    plan = deque(result["steps"])

            if not truth.free(*state[:2], tick, tick):
                return finish("conflict")
            if not plan:
                return finish("arrived")
            step = plan.popleft()
            if step["action"] == "wait":
                if step["end"] > tick + 1:
                    plan.appendleft(dict(step, start=tick + 1))
                step = dict(step, end=tick + 1)
                legal = truth.free(*state[:2], tick, tick + 1)
            else:
                primitive = next(p for p in primitives(*state[2:]) if p[0] == step["action"])
                legal = truth.legal(*state[:2], tick, primitive)
            if not legal:
                # The simulator records failure; no omniscient recovery is allowed.
                return dict(finish("conflict"), failed_step=step)
            executed.append(step)
            state, tick = step["to"], step["end"]
