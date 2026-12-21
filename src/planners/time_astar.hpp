#pragma once

#include "../core/problem.hpp"
#include <cstdint>
#include <queue>
#ifdef SIPP_TRACE
#include <cstdio>
#endif
#include <tuple>
#include <unordered_set>

// A* on (configuration, absolute tick). Every time is a separate state.
// Like static SIPP-IP, use the exact distance in the obstacle-free motion graph.
class TimeAStar {
    struct Label {
        int row, col, heading, speed, tick, parent, action;
    };
    using Entry = std::tuple<int, int, int>;  // f, Manhattan distance, label id
    std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> open;
    std::vector<Label> labels;
    std::unordered_set<std::int64_t> seen;
    const PlanningProblem& env;
    const std::vector<int>& distance;
    Actions moves = actions();

    void push(const Label& v) {
        const int q = env.configuration(v.row, v.col, v.heading, v.speed);
        if (distance[q] > env.horizon - v.tick) return;
        // g equals tick minus start time, so two routes to this state tie.
        const auto id = std::int64_t(q) * (env.horizon + 1LL) + v.tick;
        if (!seen.insert(id).second) return;
        open.emplace(v.tick + distance[q], env.distance(v.row, v.col), labels.size());
        labels.push_back(v);
    }

    bool legal(const Label& v, const Primitive& m) const {
        if (m.duration > env.horizon - v.tick) return false;
        for (auto touch : m.touches) {
            const int r = v.row + touch.dr, c = v.col + touch.dc;
            if (!env.inside(r, c) ||
                env.safe_end(r, c, v.tick + touch.first) < v.tick + touch.last)
                return false;
        }
        return true;
    }

    std::vector<Step> path(int id) const {
        std::vector<Step> steps;
        while (labels[id].parent >= 0) {
            const auto& b = labels[id];
            const auto& a = labels[b.parent];
            const auto& m = moves[a.heading][a.speed][b.action];
            steps.push_back({m.name, a.row, a.col, a.heading, a.speed, a.tick, b.tick,
                             b.row, b.col, b.heading, b.speed});
            id = b.parent;
        }
        std::reverse(steps.begin(), steps.end());
        return steps;
    }

public:
    TimeAStar(const PlanningProblem& problem, const std::vector<int>& heuristic)
        : env(problem), distance(heuristic) {
        for (int o = 0; o < 4; ++o)
            moves[o][0].push_back({"wait", o, 0, 1, 0, 0, {{0, 0, 0, 1}}});
    }

    MovingResult solve() {
        MovingResult result;
        if (env.safe_end(env.sr, env.sc, env.start) < env.start) {
            result.status = "invalid_start";
            return result;
        }
        push({env.sr, env.sc, env.so, env.sv, env.start, -1, -1});
        while (!open.empty()) {
            const int id = std::get<2>(open.top());
            open.pop();
            const Label v = labels[id];
            if (v.row == env.gr && v.col == env.gc && v.speed == env.gv) {
                result.status = "solved";
                result.arrival = v.tick;
                result.steps = path(id);
                return result;
            }
            if (result.stats.expansions >= env.limit) {
                result.status = "expansion_limit";
                return result;
            }
            ++result.stats.expansions;
#ifdef SIPP_TRACE
            std::fprintf(stderr, "%d %d %d %d 0\n", v.row, v.col, v.tick, v.tick);
#endif
            const auto& options = moves[v.heading][v.speed];
            for (int i = 0; i < static_cast<int>(options.size()); ++i) {
                const auto& m = options[i];
                if (legal(v, m))
                    push({v.row + m.dr, v.col + m.dc, m.orientation, m.velocity,
                          v.tick + m.duration, id, i});
            }
        }
        result.status = "no_path";
        return result;
    }
};
