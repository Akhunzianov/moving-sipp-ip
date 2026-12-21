#pragma once
#include "../core/problem.hpp"
#include <numeric>
#include <stdexcept>

namespace static_graph {
// A reverse move starts at the arrival cell. All offsets are relative to it.
struct Incoming {
    int dr, dc, heading, speed, duration;
    int buckets_ahead = 0;
    std::vector<std::pair<int, int>> contacts;
};

// Eight lists of maneuver templates suffice for every map and goal.
struct ReverseMoves {
    static constexpr int stride = PlanningProblem::configs_per_cell;
    std::array<std::vector<Incoming>, stride> incoming;
    int tick = 0, bucket_count = 0;

    ReverseMoves() {
        const auto motions = actions();
        int longest = 0;
        for (int h = 0; h < 4; ++h) {
            for (int v = 0; v < 2; ++v) {
                for (const auto& m : motions[h][v]) {
                    if (m.duration <= 0) throw std::logic_error("Expected positive durations");
                    tick = std::gcd(tick, m.duration);
                    longest = std::max(longest, m.duration);
                    Incoming edge{-m.dr, -m.dc, h, v, m.duration, 0, {}};
                    for (const auto& t : m.touches) {
                        // This invariant lets us check just the two endpoints for bounds.
                        if (t.dr < std::min(0, m.dr) || t.dr > std::max(0, m.dr) ||
                            t.dc < std::min(0, m.dc) || t.dc > std::max(0, m.dc)) {
                            throw std::logic_error("Contact outside maneuver bounds");
                        }
                        edge.contacts.emplace_back(t.dr - m.dr, t.dc - m.dc);
                    }
                    incoming[2 * m.orientation + m.velocity].push_back(std::move(edge));
                }
            }
        }
        bucket_count = longest / tick + 1;
        for (auto& list : incoming) {
            for (auto& edge : list) edge.buckets_ahead = edge.duration / tick;
        }
    }

    template<class Enqueue>
    void relax(const PlanningProblem& env, int id, int cost,
               std::vector<int>& distance, Enqueue enqueue) const {
        const int cell = id / stride;
        const int row = cell / env.w, col = cell % env.w;
        for (const auto& edge : incoming[id % stride]) {
            const int r = row + edge.dr, c = col + edge.dc;
            if (r < 0 || r >= env.h || c < 0 || c >= env.w) continue;
            const int prev = (r * env.w + c) * stride + edge.heading * 2 + edge.speed;
            const int next = cost + edge.duration;
            if (distance[prev] <= next) continue;
            bool clear = true;
            for (const auto& [dr, dc] : edge.contacts) {
                if (env.grid[row + dr][col + dc] == '#') {
                    clear = false;
                    break;
                }
            }
            if (!clear) continue;
            distance[prev] = next;
            enqueue(prev, edge.buckets_ahead);
        }
    }
};
}  // namespace static_graph

// Reverse Dijkstra with Dial's queue. In units of five ticks the edge
// weights are 1, 4 and 8. Nine cyclic buckets cover every pending priority.
inline std::vector<int> static_distances(const PlanningProblem& env) {
    static const static_graph::ReverseMoves moves;
    const int count = moves.bucket_count;
    std::vector<std::vector<int>> buckets(count);
    std::vector<int> distance(env.configuration_count(), 1'000'000'000);
    for (int heading = 0; heading < 4; ++heading) {
        const int goal = env.configuration(env.gr, env.gc, heading, env.gv);
        distance[goal] = 0;
        buckets[0].push_back(goal);
    }
    int pending = 4;
    int slot = 0;
    for (int cost = 0; pending; cost += moves.tick) {
        auto& current = buckets[slot];
        for (int id : current) {
            --pending;
            if (distance[id] != cost) continue;  // already improved
            moves.relax(env, id, cost, distance, [&](int prev, int ahead) {
                int dest = slot + ahead;
                if (dest >= count) dest -= count;
                buckets[dest].push_back(prev);
                ++pending;
            });
        }
        current.clear();
        if (++slot == count) slot = 0;
    }
    return distance;
}
