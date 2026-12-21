// Replay two consecutive searches with the same heuristic.
// The two runs of the second query must generate identical successors.
#include "../src/planners/fresh.hpp"
#include "../src/planners/static_distance.hpp"

#include <iostream>
#include <stdexcept>
#include <tuple>

namespace {
PlanningProblem read_query() {
    int rows, cols;
    PlanningProblem query;
    if (!(std::cin >> rows >> cols) || !read_problem(std::cin, query, rows, cols)) {
        throw std::runtime_error("Expected the two queries in docs/cache_example.txt");
    }
    return query;
}

auto fields(const Node& n) {
    return std::tie(n.r, n.c, n.o, n.v, n.lo, n.hi, n.action,
                    n.parent, n.dep_lo, n.dep_hi);
}

std::vector<Node> run(const char* label, const PlanningProblem& query,
                      const std::vector<int>& bounds,
                      const ProjectionCache* previous, ProjectionCache* output,
                      const PlanningProblem* previous_forecast = nullptr) {
    FreshPlanner planner;
    planner.env = query;
    planner.closed.reset(query.configuration_count());
    planner.lower_bounds = &bounds;
    planner.previousForecast = previous_forecast;
    planner.previousProjections = previous;
    if (output) {
        output->reset();
        planner.collectedProjections = output;
    }
    const auto [status, goal] = planner.search();
    if (output) output->build_index();
    if (status != "solved") throw std::runtime_error(status);

    std::cout << label << " | expansions=" << planner.stats.expansions
              << " projections=" << planner.stats.projections
              << " hits=" << planner.cacheHits
              << " goal_tick=" << planner.nodes[goal].lo << '\n';
    for (const Node& child : planner.nodes) {
        if (child.parent < 0) continue;
        const Node& parent = planner.nodes[child.parent];
        if (parent.r != 0 || parent.c != 4) continue;  // Cell Y.
        const auto& motion = planner.primitives[parent.o][parent.v][child.action];
        std::cout << "  Y [" << parent.lo << ',' << parent.hi << "] "
                  << motion.name << " start [" << child.dep_lo << ','
                  << child.dep_hi << "]\n";
    }
    return std::move(planner.nodes);
}
}  // namespace

int main() {
    const auto first = read_query();
    const auto second = read_query();
    if (!first.same_static_setup(second)) return 1;
    const auto bounds = static_distances(first);
    ProjectionCache saved, updated;
    run("First search", first, bounds, nullptr, &saved);
    const auto fresh = run("New search without cache", second, bounds, nullptr, nullptr);
    const auto cached = run("New search with cache", second, bounds, &saved, &updated, &first);
    if (fresh.size() != cached.size()) return 1;
    for (std::size_t i = 0; i < fresh.size(); ++i) {
        if (fields(fresh[i]) != fields(cached[i])) return 1;
    }
    std::cout << "All generated nodes match. Times in ticks (0.1 s).\n";
}
