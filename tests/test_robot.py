import json
import random
import unittest

from robot.__main__ import compact
from robot.episode import simulate, verify
from robot.native import METHODS, ROOT, encode, session
from robot.validation import oracle
from robot.world import visible, position, reservations


def crossing():
    return json.loads((ROOT / "examples/crossing.json").read_text())


class Sensing(unittest.TestCase):
    def test_radius_inclusive_and_exit(self):
        tracks = [[[3, 4, 0], [3, 5, 10]]]
        self.assertEqual(position(tracks[0], 5), (3, 4.5))
        self.assertEqual(visible(tracks, [0, 0], 0, 5), [0])
        self.assertEqual(visible(tracks, [0, 0], 5, 5), [])
        self.assertEqual(visible(tracks, [0, 0], 5, None), [0])

    def test_forecast_is_the_supplied_route(self):
        world = crossing()
        first = simulate(world, None)["events"][0]
        self.assertEqual(first["versions"], [0, 0])
        self.assertIn([2, 16, 70, 160], first["reservations"])
        self.assertNotIn([2, 16, 70, 120], first["reservations"])

    def test_hidden_future_change_cannot_affect_first_decisions(self):
        world = crossing()
        before = simulate(dict(world, revisions=[]), 9)
        after = simulate(world, 9)
        self.assertEqual((before["tick"], after["tick"]), (207, 180))
        self.assertEqual([encode(world, e) for e in before["events"]],
                         [encode(world, e) for e in after["events"][:3]])

    def test_full_visibility_is_not_perfect_foresight(self):
        # Same physical trip, but the second planner knows every revision at t=0.
        world = crossing()
        online = simulate(world, None, "static")
        known = crossing()
        for change in known.pop("revisions"):
            known["carts"][change["cart"]] = change["track"]
        offline = simulate(known, None, "static")

        for trip, departure, arrival in [(online, 66, 206), (offline, 26, 166)]:
            self.assertEqual(trip["outcome"], "arrived")
            motion = next(a for a in trip["executed"] if a["action"] != "wait")
            self.assertEqual(motion["start"], departure)
            self.assertEqual(trip["tick"], arrival)

    def test_turn_presentation_trace(self):
        world = json.loads((ROOT / "examples/turn.json").read_text())
        for method, counts in [("astar", [13, 27]), ("static", [13, 7]), ("combined", [0, 7])]:
            with self.subTest(method=method):
                trip = simulate(world, world["radius"], method)
                updates = trip["events"][1:]
                self.assertEqual([e["tick"] for e in updates], [40, 60])
                self.assertEqual([e["result"]["expansions"] for e in updates], counts)
                self.assertEqual([e["result"]["cost_ticks"] for e in updates], [140, 200])
                waiting = [s["start"] for s in trip["executed"] if s["action"] == "wait"]
                self.assertEqual(waiting, list(range(100, 120)))
                self.assertEqual((trip["outcome"], trip["tick"]), ("arrived", 200))

    def test_cache_on_turn(self):
        world = json.loads((ROOT / "examples/turn.json").read_text())
        cached = simulate(world, 10, "combined_cache")
        ordinary = simulate(world, 10, "combined")
        self.assertEqual(cached["executed"], ordinary["executed"])
        first, parallel, crossing_event = (e["result"] for e in cached["events"])
        self.assertEqual((first["hits"], first["misses"]), (0, 0))
        self.assertTrue(parallel["certified"])
        self.assertEqual((parallel["hits"], parallel["misses"]), (0, 0))
        self.assertEqual((crossing_event["hits"], crossing_event["misses"]), (2, 5))
        self.assertEqual(crossing_event["expansions"], 7)
        expected = json.loads((ROOT / "examples/turn.expected.json").read_text())
        self.assertEqual(compact(cached), expected)

    def test_revision_on_the_move(self):
        events = simulate(crossing(), 9)["events"]
        self.assertEqual([e["tick"] for e in events], [0, 40, 60, 100])
        self.assertEqual(events[2]["state"], [2, 8, 0, 1])
        self.assertEqual(events[3]["versions"], [0, 1])
        self.assertIn([2, 16, 70, 120], events[3]["reservations"])

    def test_hidden_revision_applied_on_entry(self):
        world = crossing()
        world["revisions"][0]["tick"] = 20
        events = simulate(world, 9)["events"]
        self.assertEqual(events[1]["visible"], [0])
        self.assertEqual(events[2]["versions"], [0, 1])

    def test_old_trajectory_removed_on_exit(self):
        w = dict(crossing(), carts=[[[0, 0, 0]]], revisions=[])
        trace = simulate(w, 3)
        self.assertEqual(trace["events"][0]["visible"], [0])
        self.assertEqual(trace["events"][1]["reservations"], [])

    def test_reject_revision_of_past(self):
        w = crossing()
        w["revisions"][0]["track"][1][2] = 60
        with self.assertRaises(ValueError):
            simulate(w, None)

    def test_unchanged_occupancy_skips_search(self):
        w = crossing()
        w["revisions"][0]["track"] = w["carts"][1]
        self.assertEqual(len(simulate(w, None)["events"]), 1)

    def test_revision_during_committed_motion(self):
        w = dict(crossing(), carts=[[[0, 3, 0], [0, 3, 10], [0, 3, 60]]],
                 revisions=[dict(tick=10, cart=0, track=[
                     [0, 3, 0], [0, 3, 10], [1, 3, 20], [2, 3, 30]])])
        trace = simulate(w, None)
        self.assertEqual((trace["outcome"], trace["tick"]), ("conflict", 0))
        self.assertEqual(len(trace["events"]), 1)

    def test_tight_bound_certificate(self):
        w = dict(crossing(), carts=[[[0, 0, 0]]], revisions=[])
        self.assertTrue(simulate(w, 3, "combined")["events"][1]["result"]["certified"])
        self.assertFalse(simulate(w, 3, "suffix")["events"][1]["result"]["certified"])

    def test_closed_endpoints(self):
        track = [[1, 0, 0], [1, 1, 12]]
        self.assertEqual(list(reservations(track, 18)),
                         [[1, 0, 0, 12], [1, 1, 0, 12], [1, 1, 12, 18]])

    def test_hidden_cart_cannot_change_first_query(self):
        w = crossing()
        a = simulate(w, 10)["events"][0]
        b = simulate(dict(w, carts=[], revisions=[]), 10)["events"][0]
        self.assertEqual(encode(w, a), encode(w, b))
        self.assertEqual(a["result"]["steps"], b["result"]["steps"])

    def test_hidden_conflict_stops_execution(self):
        w = dict(crossing(), carts=[[[2, 3, 0]]], revisions=[])
        trace = simulate(w, 1)
        self.assertEqual((trace["outcome"], trace["tick"]), ("conflict", 0))
        self.assertEqual(trace["executed"], [])
        self.assertEqual(trace["events"][0]["reservations"], [])

    def test_late_braking(self):
        self.assertEqual(simulate(crossing(), 6)["outcome"], "no_path")

    def test_full_visibility_updates_after_acceleration_boundary(self):
        events = simulate(crossing(), None)["events"]
        self.assertEqual([e["visible"] for e in events], [[0, 1], [0, 1]])
        self.assertEqual([e["tick"] for e in events], [0, 106])
        self.assertEqual([e["versions"] for e in events], [[0, 0], [0, 1]])

    def test_golden_output(self):
        expected = json.loads((ROOT / "examples/crossing.expected.json").read_text())
        self.assertEqual(compact(simulate(crossing(), 9, "combined")), expected)

    def test_wait_can_be_interrupted(self):
        w = dict(crossing(), carts=[[[2, 3, 0], [2, 3, 80], [1, 3, 90]]],
                 revisions=[dict(tick=10, cart=0, track=[
                     [2, 3, 0], [2, 3, 80], [1, 3, 85]])])
        trace = simulate(w, 10, "suffix")
        self.assertEqual(trace["events"][1]["tick"], 10)
        self.assertEqual(trace["events"][1]["state"], w["start"])
        self.assertEqual(trace["outcome"], "arrived")

    def test_invalid_track(self):
        with self.assertRaises(ValueError):
            simulate(dict(crossing(), carts=[[[0, 0, 0], [0, 3, 1]]]), 5)


class Planning(unittest.TestCase):
    def test_all_methods_on_moving_query(self):
        for method in METHODS:
            trace = simulate(crossing(), 9, method)
            self.assertEqual(trace["tick"], 180)
            self.assertEqual([e["result"]["cost_ticks"] for e in trace["events"]],
                             [140, 140, 207, 180])

    def test_cutoff_is_inconclusive(self):
        self.assertEqual(simulate(dict(crossing(), limit=0), 10)["outcome"],
                         "expansion_limit")

    def test_opening_requires_new_search(self):
        with session("suffix") as solve:
            first = solve(crossing(), dict(state=[2, 0, 0, 0], tick=0,
                                           reservations=[[2, 6, 0, 70]]))
            second = solve(crossing(), dict(state=[2, 0, 0, 0], tick=1, reservations=[]))
            self.assertLess(second["cost_ticks"], first["cost_ticks"])
            self.assertFalse(second["certified"])

    def test_independent_time_expansion(self):
        # Changing start times, headings, velocities and non-monotone forecasts.
        rng = random.Random(3701)
        world = dict(grid=["." * 13], goal=[0, 12, 0], horizon=160)
        cases = []
        for tick in range(60):
            state = [0, rng.randrange(5), rng.choice([0, 0, 0, 2]), rng.randrange(2)]
            blocks = [[0, rng.randrange(13), t, t + rng.randrange(20)]
                      for t in rng.sample(range(130), rng.randrange(5))]
            event = dict(state=state, tick=tick, reservations=blocks)
            expected = oracle(dict(world, start=state, start_tick=tick), event)
            cases.append((event, expected))
        for method in METHODS:
            with session(method) as solve:
                for event, expected in cases:
                    row = solve(world, event)
                    verify(world, event, row)
                    self.assertEqual((row["status"], row["cost_ticks"]), expected)

    def test_two_dimensional_turns_and_dead_ends(self):
        # A turn and two acceleration/braking pairs are necessary in open space.
        rng = random.Random(211)
        cases = []
        for i in range(12):
            grid = ["." * 9 for _ in range(9)]
            if i % 3 == 0:
                grid[4] = "........#"
            w = dict(grid=grid, goal=[8, 8, 0], horizon=210)
            blocks = [[0, 5, 15, rng.randrange(26, 80)], [3, 8, 95, 116]]
            e = dict(state=[0, 0, 0, 0], tick=i, reservations=blocks)
            expected = oracle(dict(w, start=e["state"], start_tick=i), e)
            cases.append((w, e, expected))
        for method in METHODS:
            with session(method) as solve:
                for w, e, expected in cases:
                    row = solve(w, e)
                    verify(w, e, row)
                    self.assertEqual((row["status"], row["cost_ticks"]), expected)
