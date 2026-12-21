#include "../moving/suffix_planner.hpp"
#include "output.hpp"
#include <iostream>

int main(int argc, char** argv) {
    const std::string method = argc == 2 ? argv[1] : "";
    if (method != "astar" && method != "fresh" && method != "suffix" && method != "cache" &&
        method != "static" && method != "static_cache" &&
        method != "combined" && method != "combined_cache") {
        std::cerr << "usage: plan astar|fresh|suffix|cache|static|static_cache|combined|combined_cache\n";
        return 2;
    }
    std::ios::sync_with_stdio(false);
    MovingStartPlanner planner(method);
    int h, w;
    while (std::cin >> h >> w) {
        PlanningProblem input;
        if (!read_problem(std::cin, input, h, w)) return 2;
        const auto begin = Clock::now();
        const auto result = planner.solve(std::move(input));
        const auto elapsed = microseconds(begin, Clock::now());
        std::cout << "{\"status\":\"" << result.status << "\",\"cost_ticks\":";
        if (result.arrival < 0) std::cout << "null";
        else std::cout << result.arrival;
        std::cout << ",\"us\":" << elapsed
                  << ",\"preprocessing_us\":" << result.preprocessing_us
                  << ",\"certified\":" << (result.certified ? "true" : "false")
                  << ",\"expansions\":" << result.stats.expansions
                  << ",\"hits\":" << result.cache_hits
                  << ",\"misses\":" << result.cache_misses
                  << ",\"steps\":[";
        print_steps(std::cout, result.steps);
        std::cout << "]}\n" << std::flush;
    }
    return std::cin.eof() ? 0 : 2;
}
