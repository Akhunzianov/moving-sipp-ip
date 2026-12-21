"""Trajectory versions supplied by the scenario. Times are absolute, endpoints closed."""
from bisect import bisect_right
from itertools import pairwise
from math import dist
from operator import itemgetter

time_of = itemgetter(2)


def check(world):
    grid = world["grid"]
    if not grid or not grid[0] or any(len(row) != len(grid[0]) or set(row) - {".", "#"}
                                      for row in grid):
        raise ValueError("Expected a rectangular . / # grid")

    def free(r, c):
        return 0 <= r < len(grid) and 0 <= c < len(grid[0]) and grid[r][c] == "."

    def check_track(track):
        if not track or track[0][2] < 0 or any(not free(x, y) or not isinstance(t, int)
                                              for x, y, t in track):
            raise ValueError("Expected timed waypoints on free cells")
        for (x, y, t), (u, v, end) in pairwise(track):
            if end <= t or max(abs(x-u), abs(y-v)) > 1:
                raise ValueError("Expected adjacent cells and increasing times")

    r, c, heading, velocity = world["start"]
    gr, gc, gv = world["goal"]
    if not (free(r, c) and free(gr, gc) and heading in range(4)
            and velocity in (0, 1) and gv in (0, 1)):
        raise ValueError("Invalid robot or goal")
    tracks = list(world["carts"])
    for track in tracks:
        check_track(track)
    prev = 0
    for update in world.get("revisions", []):
        t, i, new = update["tick"], update["cart"], update["track"]
        if not (isinstance(t, int) and prev <= t <= world["horizon"] and 0 <= i < len(tracks)):
            raise ValueError("Unordered revision or unknown cart")
        check_track(new)
        old = tracks[i]
        # Preserve every executed waypoint and any edge already in progress.
        count = bisect_right(old, t, key=time_of)
        if count and old[count-1][2] < t and count < len(old):
            count += 1
        if (new[:count] != old[:count] or
                bisect_right(old, t, key=time_of) != bisect_right(new, t, key=time_of) or
                (old[-1][2] < t and old != new)):
            raise ValueError("A revision cannot rewrite executed motion")
        tracks[i] = new
        prev = t


def reservations(track, horizon):
    """A moving obstacle occupies both endpoints of each traversed edge."""
    for (r, c, start), (nr, nc, end) in pairwise(track):
        if start > horizon:
            break
        yield [r, c, start, min(horizon, end)]
        if (r, c) != (nr, nc):
            yield [nr, nc, start, min(horizon, end)]
    r, c, start = track[-1]
    if start <= horizon:
        yield [r, c, start, horizon]


def position(track, tick):
    """Interpolate the current centre for the visibility test only."""
    j = bisect_right(track, tick, key=time_of)
    if not j:
        return None
    r, c, start = track[j-1]
    if j == len(track):
        return r, c
    nr, nc, end = track[j]
    fraction = (tick - start) / (end - start)
    return r + (nr-r)*fraction, c + (nc-c)*fraction


def visible(tracks, state, tick, radius):
    if radius is None:
        return list(range(len(tracks)))
    return [i for i, track in enumerate(tracks)
            if (p := position(track, tick)) is not None and dist(state[:2], p) <= radius]


def occupancy(world, tracks, ids):
    """Union of the selected trajectory versions, including optional source-map extras."""
    cells = {}
    gap = world.get("merge_ticks", 1)  # Original dataset uses 10 ticks per source slot.
    for i in ids:
        blocks = list(reservations(tracks[i], world["horizon"]))
        if "extras" in world:
            blocks.extend(world["extras"][i])
        for r, c, a, b in blocks:
            cells.setdefault((r, c), []).append((a, b))
    result = []
    for (r, c), intervals in sorted(cells.items()):
        for a, b in sorted(intervals):
            if result and result[-1][:2] == [r, c] and a <= result[-1][3] + gap:
                result[-1][3] = max(result[-1][3], b)
            else:
                result.append([r, c, a, b])
    return result
