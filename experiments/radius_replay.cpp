// One recorded trip per process, one fresh planner per method and trial.
// Only solve() is timed. Input, copying the query, and auditing are excluded.
#include "../src/moving/suffix_planner.hpp"
#include <iostream>
#include <stdexcept>

namespace {
constexpr const char* methods[] = {"static", "static_cache", "combined", "combined_cache", "astar"};

auto fields(const Step& s) {
    return std::tie(s.r, s.c, s.o, s.v, s.begin, s.end, s.nr, s.nc, s.no, s.nv, s.action);
}

void check_pair(const MovingResult& a, const MovingResult& b) {
    // Switching the cache must preserve the exact path within each pair.
    if (a.certified != b.certified || a.stats.expansions != b.stats.expansions ||
        a.steps.size() != b.steps.size()) {
        throw std::runtime_error("Cache changed search behavior");
    }
    for (std::size_t i = 0; i < a.steps.size(); ++i) {
        if (fields(a.steps[i]) != fields(b.steps[i])) {
            throw std::runtime_error("Cache changed a maneuver");
        }
    }
}

using Queries = std::vector<PlanningProblem>;
using Answers = std::vector<MovingResult>;

void replay(int mode, int trial, const Queries& inputs, std::array<Answers, 3>& ref) {
    MovingStartPlanner planner(methods[mode]);
    auto& pair = ref[mode / 2];
    long long first = 0, updates = 0, certified = 0, hits = 0, misses = 0;
    long long expanded = 0, projections = 0, limits = 0;
    for (std::size_t i = 0; i < inputs.size(); ++i) {
        auto query = inputs[i];
        auto start = Clock::now();
        auto result = planner.solve(std::move(query));
        auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
                            Clock::now() - start).count();
        if (i == 0) first = elapsed;
        else updates += elapsed;

        const auto probes = (mode % 2 && i) ? result.stats.expansions : 0;
        if (result.cache_hits + result.cache_misses != probes ||
            (result.certified && (i == 0 || (mode != 2 && mode != 3))) ||
            (i && result.preprocessing_us != 0)) {
            throw std::runtime_error("Unexpected plan reuse, cache access or heuristic reset");
        }
        certified += result.certified;
        hits += result.cache_hits;
        misses += result.cache_misses;
        expanded += result.stats.expansions;
        projections += result.stats.projections;

        // A certified suffix can differ from another equally fast solution.
        if (mode == 4 && result.status == "expansion_limit") {
            ++limits;
        } else if (i < ref[0].size() && (result.status != ref[0][i].status ||
                                  result.arrival != ref[0][i].arrival)) {
            throw std::runtime_error("Status or arrival differs from SIPP-IP");
        }
        if (i == pair.size()) pair.push_back(std::move(result));
        else check_pair(pair[i], result);
    }
    if (trial) {
        std::cout << methods[mode] << ',' << trial << ',' << inputs.size() << ','
                  << first << ',' << updates << ',' << certified << ',' << hits << ','
                  << misses << ',' << expanded << ',' << projections << ',' << limits << '\n';
    }
}
}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    Queries inputs;
    int rows, cols;
    while (std::cin >> rows >> cols) {
        inputs.emplace_back();
        if (!read_problem(std::cin, inputs.back(), rows, cols)) return 2;
    }
    if (!std::cin.eof() || inputs.empty()) return 2;
    std::array<Answers, 3> reference;
    for (int mode = 0; mode < 5; ++mode) replay(mode, 0, inputs, reference);
    // Each method occupies every position once. Alternate the order and
    // reverse it between streams to vary which planner precedes each one.
    const int index = std::stoi(argv[1]);
    for (int trial = 1; trial <= 5; ++trial) {
        for (int step : {0, 1, 4, 2, 3}) {
            const int direction = index % 2 ? -1 : 1;
            replay((5 + index + trial + direction * step) % 5, trial, inputs, reference);
        }
    }
}
