// Baseline from 3021f9c. The optional timestamp separates graph construction.
#pragma once
#include "../src/core/problem.hpp"
#include <queue>
#include <functional>

// Exact time-to-go in a relaxed world with walls and dynamics of the robot,
// but no carts. Reverse edges are built once per map and goal.
inline std::vector<int> reference_distances(const PlanningProblem& env, Clock::time_point* built = nullptr) {
    using Edge = std::pair<int, int>;
    const int size = env.configuration_count();
    std::vector<std::vector<Edge>> incoming(size);
    const auto motions = actions();
    for (int id = 0; id < size; ++id) {
        const int row = id / PlanningProblem::configs_per_cell / env.w;
        const int col = id / PlanningProblem::configs_per_cell % env.w;
        for (const auto& m : motions[id / 2 % 4][id % 2]) {
            bool legal = true;
            for (const auto& t : m.touches) {
                int r = row + t.dr, c = col + t.dc;
                if (!env.inside(r, c) || env.grid[r][c] == '#') {
                    legal = false;
                    break;
                }
            }
            if (legal) {
                const int dest = env.configuration(row + m.dr, col + m.dc,
                                                   m.orientation, m.velocity);
                incoming[dest].emplace_back(id, m.duration);
            }
        }
    }

    if (built) *built = Clock::now();
    std::vector<int> distance(size, 1'000'000'000);
    std::priority_queue<Edge, std::vector<Edge>, std::greater<Edge>> queue;
    for (int heading = 0; heading < 4; ++heading) {
        int goal = env.configuration(env.gr, env.gc, heading, env.gv);
        distance[goal] = 0;
        queue.emplace(0, goal);
    }
    while (!queue.empty()) {
        auto [cost, v] = queue.top();
        queue.pop();
        if (cost != distance[v]) continue;
        for (auto [u, duration] : incoming[v]) {
            if (cost + duration < distance[u]) {
                distance[u] = cost + duration;
                queue.emplace(distance[u], u);
            }
        }
    }
    return distance;
}
