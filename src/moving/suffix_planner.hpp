#pragma once

#include "../planners/fresh.hpp"
#include "../planners/static_distance.hpp"
#include <algorithm>
#include <chrono>
#include <cstddef>
#include <tuple>

#include "../planners/time_astar.hpp"

class MovingStartPlanner {
public:
    explicit MovingStartPlanner(const std::string& method)
        : reuse(method == "suffix" || method == "cache" ||
                method == "combined" || method == "combined_cache"),
          cache(method == "cache" || method == "static_cache" || method == "combined_cache"),
          informed(method == "static" || method == "static_cache" || method == "combined" ||
                   method == "combined_cache" || method == "astar"),
          explicit_time(method == "astar") {}

    MovingResult solve(PlanningProblem&& input) {
        MovingResult result;
        if (reuse && arrival >= 0 && certified_suffix(input, result.steps)) {
            result.status = "solved";
            result.arrival = arrival;
            result.certified = true;
            return result;
        }

        result.steps.clear();

        FreshPlanner planner;
        planner.env = std::move(input);

        const bool compatible = initialized && previous.same_static_setup(planner.env);
        if (informed) {
            if (!compatible) {
                const auto started = Clock::now();
                lower_bounds = static_distances(planner.env);
                result.preprocessing_us = elapsed(started, Clock::now());
            }
            planner.lower_bounds = &lower_bounds;
        }

        if (explicit_time) {
            const double setup = result.preprocessing_us;
            result = TimeAStar(planner.env, lower_bounds).solve();
            result.preprocessing_us = setup;
            previous = std::move(planner.env);
            initialized = true;
            return result;
        }

        planner.closed = std::move(closed);
        planner.closed.reset(planner.env.configuration_count());
        if (cache) {
            current_cache.reset();
            if (compatible) {
                planner.previousForecast = &previous;
                planner.previousProjections = &previous_cache;
            }
            planner.collectedProjections = &current_cache;
        }
        const auto answer = planner.search();
        result.status = answer.first;
        result.stats = planner.stats;
        result.cache_hits = planner.cacheHits;
        result.cache_misses = planner.cacheMisses;
        if (answer.second >= 0) {
            result.arrival = planner.nodes[answer.second].lo;
            result.steps = planner.reconstruct(answer.second);
        }
        closed = std::move(planner.closed);
        if (cache) {
            current_cache.build_index();
            std::swap(previous_cache, current_cache);
        }
        if (reuse || informed) {
            previous = std::move(planner.env);
            initialized = true;
        }
        if (reuse) {
            saved_steps = result.steps;
            arrival = result.arrival;
        }
        return result;
    }

private:
    PlanningProblem previous;
    std::vector<Step> saved_steps;
    Actions motions = actions();
    ClosedSet closed;
    // Read one generation and write the other. A certified step skips both,
    // keeping the projections paired with the forecast that produced them.
    ProjectionCache previous_cache, current_cache;
    const bool reuse, cache, informed, explicit_time;
    bool initialized = false;
    std::vector<int> lower_bounds;
    int arrival = -1;

    static double elapsed(Clock::time_point begin, Clock::time_point end) {
        return std::chrono::duration<double, std::micro>(end - begin).count();
    }

    static bool free(const PlanningProblem& input, int row, int col, int first, int last) {
        if (!input.inside(row, col) || input.grid[row][col] == '#') {
            return false;
        }
        for (const auto& [begin, end] : input.blocked[input.cell(row, col)]) {
            if (begin > last) {
                break;
            }
            if (end >= first) {
                return false;
            }
        }
        return true;
    }

    // A newly free cell-time could make an earlier detour possible.
    // Replacing a forecast may remove a block even with full visibility.
    bool opens_earlier_route(const PlanningProblem& next) const {
        for (std::size_t cell = 0; cell < previous.blocked.size(); ++cell) {
            if (previous.grid[cell / previous.w][cell % previous.w] == '#') {
                continue;
            }

            const Intervals& old = previous.blocked[cell];
            const Intervals& current = next.blocked[cell];
            std::size_t index = 0;

            for (const auto& [begin, end] : old) {
                if (begin >= arrival) {
                    break;
                }
                const int first = std::max(begin, next.start);
                const int last = std::min(end, arrival - 1);
                if (first > last) {
                    continue;
                }
                while (index < current.size() && current[index].second < first) {
                    ++index;
                }
                if (index == current.size() || current[index].first > first ||
                    current[index].second < last) {
                    return true;
                }
            }
        }
        return false;
    }

    bool certified_suffix(const PlanningProblem& next, std::vector<Step>& suffix) const {
        if (next.start <= previous.start || next.start > arrival ||
            !previous.same_static_setup(next) ||
            !free(next, next.sr, next.sc, next.start, next.start)) {
            return false;
        }

        if (next.start == arrival) {
            const int row = saved_steps.empty() ? previous.sr : saved_steps.back().nr;
            const int col = saved_steps.empty() ? previous.sc : saved_steps.back().nc;
            const int orientation = saved_steps.empty() ? previous.so : saved_steps.back().no;
            const int velocity = saved_steps.empty() ? previous.sv : saved_steps.back().nv;
            return std::tie(row, col, orientation, velocity) ==
                   std::tie(next.sr, next.sc, next.so, next.sv);
        }

        // The relaxed graph already proves optimality when its lower
        // bound meets the old arrival. Still check every remaining motion.
        const int key = next.configuration(next.sr, next.sc, next.so, next.sv);
        const bool tight = informed && next.start + lower_bounds[key] == arrival;
        if (!tight && opens_earlier_route(next)) {
            return false;
        }

        for (Step step : saved_steps) {
            if (step.end <= next.start) {
                continue;
            }
            if (suffix.empty()) {
                if (std::tie(step.r, step.c, step.o, step.v) !=
                    std::tie(next.sr, next.sc, next.so, next.sv) ||
                    (step.begin != next.start && step.action != "wait")) {
                    return false;
                }
                step.begin = next.start;
            }

            if (step.action == "wait") {
                if (!free(next, step.r, step.c, step.begin, step.end)) {
                    return false;
                }
            } else {
                const auto& available = motions[step.o][step.v];
                const auto motion = std::find_if(available.begin(), available.end(),
                    [&](const Primitive& item) { return item.name == step.action; });
                if (motion == available.end()) {
                    return false;
                }
                for (const Touch& touch : motion->touches) {
                    if (!free(next, step.r + touch.dr, step.c + touch.dc,
                              step.begin + touch.first, step.begin + touch.last)) {
                        return false;
                    }
                }
            }
            suffix.push_back(step);
        }
        return !suffix.empty();
    }
};
