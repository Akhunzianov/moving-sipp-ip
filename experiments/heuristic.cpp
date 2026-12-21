// Alternate the previous and current implementations on the same static inputs.
// Compare *all* distances, even unreachable states and states off the path.
#include "../tests/static_reference.hpp"
#include "../src/planners/static_distance.hpp"
#include <iostream>
#include <stdexcept>

long long ns(Clock::time_point begin, Clock::time_point end) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(end - begin).count();
}

// Intermediate variant to distinguish implicit edges from the queue change.
std::vector<int> implicit_heap(const PlanningProblem& env) {
    static const static_graph::ReverseMoves moves;
    using Entry = std::pair<int, int>;
    std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> queue;
    std::vector<int> distance(env.configuration_count(), 1'000'000'000);
    for (int h = 0; h < 4; ++h) {
        const int goal = env.configuration(env.gr, env.gc, h, env.gv);
        distance[goal] = 0;
        queue.emplace(0, goal);
    }
    while (!queue.empty()) {
        auto [cost, id] = queue.top();
        queue.pop();
        if (distance[id] != cost) continue;
        moves.relax(env, id, cost, distance, [&](int prev, int) {
            queue.emplace(distance[prev], prev);
        });
    }
    return distance;
}

int main() {
    PlanningProblem world;
    int index = 0;
    while (std::cin >> world.h >> world.w >> world.gr >> world.gc >> world.gv) {
        world.grid.resize(world.h);
        for (auto& row : world.grid) {
            if (!(std::cin >> row) || int(row.size()) != world.w) return 2;
        }
        for (int trial = 0; trial <= 12; ++trial) {
            Clock::time_point built;
            std::vector<int> distances[3];
            long long elapsed[3], graph = 0;
            for (int i = 0; i < 3; ++i) {
                // Six permutations, each used twice following a warmup.
                const int step = trial % 2 ? 1 : 2;
                const int mode = (trial + step * i) % 3;
                auto start = Clock::now();
                if (mode == 0) distances[mode] = reference_distances(world, &built);
                if (mode == 1) distances[mode] = implicit_heap(world);
                if (mode == 2) distances[mode] = static_distances(world);
                elapsed[mode] = ns(start, Clock::now());
                if (mode == 0) graph = ns(start, built);
            }
            if (distances[0] != distances[1] || distances[0] != distances[2]) {
                throw std::runtime_error("Distance mismatch");
            }
            if (trial) {
                std::cout << index << ',' << trial << ',' << world.configuration_count() << ','
                          << graph << ',' << elapsed[0] << ',' << elapsed[1] << ',' << elapsed[2] << '\n';
            }
        }
        ++index;
    }
    return std::cin.eof() && index ? 0 : 2;
}
