// Build twice with -I pointing at the old or the new src/ directory.
// One process per recorded episode. Input decoding and the deep copy needed
// to replay a query are outside the solve timer, just as in apps/main.cpp.
#include "apps/output.hpp"
#include "moving/suffix_planner.hpp"
#include <iostream>
#include <sstream>
#include <stdexcept>

using Queries = std::vector<PlanningProblem>;

std::string outcome(const MovingResult& r) {
    std::ostringstream s;
    s << r.status << ' ' << r.arrival << ' ' << r.certified << ' ' << r.stats.expansions << ' ';
    print_steps(s, r.steps);
    return s.str();
}

void run(const Queries& inputs, std::vector<std::string>& reference, int trial, int cache) {
    MovingStartPlanner planner(cache ? "combined_cache" : "combined");
    for (std::size_t i = 0; i < inputs.size(); ++i) {
        auto query = inputs[i];
        const auto start = Clock::now();
        const auto answer = planner.solve(std::move(query));
        const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                            Clock::now() - start).count();

        const std::string path = outcome(answer);
        if (reference[i].empty()) reference[i] = path;
        if (reference[i] != path) throw std::runtime_error("Result or path mismatch");
        if (trial > 0) {
            std::cout << trial << ',' << cache << ',' << i << ',' << ns << ','
                      << answer.cache_hits << ',' << answer.cache_misses << ','
                      << answer.stats.projections << '\n';
        }
    }
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    Queries inputs;
    int rows, cols;
    while (std::cin >> rows >> cols) {
        inputs.emplace_back();
        if (!read_problem(std::cin, inputs.back(), rows, cols)) return 2;
    }
    if (!std::cin.eof() || inputs.empty()) return 2;
    std::vector<std::string> reference(inputs.size());
    const int offset = std::stoi(argv[1]);
    const int repeats = std::stoi(argv[2]);
    for (int trial = 0; trial <= repeats; ++trial) {
        const int first = (offset + trial) % 2;
        run(inputs, reference, trial, first);
        run(inputs, reference, trial, 1-first);
    }
    for (const auto& path : reference) std::cout << "# " << path << '\n';
}
