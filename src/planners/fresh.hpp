#pragma once

#include "../core/problem.hpp"
#include "projection_cache.hpp"
#include <queue>
#ifdef SIPP_TRACE
#include <cstdio>
#endif
#include <stdexcept>
#include <tuple>

// Shared by every SIPP-IP variant. Keep capacity across searches but never
// carry CLOSED time coverage into a new query.
class ClosedSet {
    std::vector<Intervals> entries;
    std::vector<int> touched;

public:
    void reset(int count) {
        for (int key : touched) entries[key].clear();
        touched.clear();
        entries.resize(count);
    }

    const Intervals& operator[](int key) const { return entries[key]; }

    void add(int key, Interval interval) {
        auto& times = entries[key];
        if (times.empty()) touched.push_back(key);
        times.push_back(interval);
        if (times.size() > 1) times = normalize(std::move(times));
    }
};

struct FreshPlanner {
    PlanningProblem env;

    std::vector<Node> nodes;
    ClosedSet closed;
    Stats stats;
    const std::vector<int>* lower_bounds = nullptr;

    const PlanningProblem* previousForecast = nullptr;
    const ProjectionCache* previousProjections = nullptr;
    ProjectionCache* collectedProjections = nullptr;
    long long cacheHits = 0;
    long long cacheMisses = 0;

    Actions primitives = actions();

    struct OpenEntry {
        int priority;
        int remainingDistance;
        int negativeUpper;
        int nodeId;
    };

    struct LowerPriority {
        bool operator()(const OpenEntry& left, const OpenEntry& right) const {
            return std::tie(left.priority, left.remainingDistance,
                            left.negativeUpper, left.nodeId) >
                   std::tie(right.priority, right.remainingDistance,
                            right.negativeUpper, right.nodeId);
        }
    };

    std::priority_queue<OpenEntry, std::vector<OpenEntry>, LowerPriority> open;

    void push(const Node& node) {
        if (node.lo > node.hi) {
            return;
        }

        const int nodeId = static_cast<int>(nodes.size());
        nodes.push_back(node);

        const int remainingDistance = env.distance(node.r, node.c);
        const int priority = node.lo + (lower_bounds ? (*lower_bounds)[env.key(node)]
                                                    : 5 * remainingDistance);
        open.push({priority, remainingDistance, -node.hi, nodeId});

        ++stats.generated;
        stats.peak_open = std::max(
            stats.peak_open, static_cast<long long>(open.size()));
    }

    void project(const Node& node, int parentId, int actionIndex) {
        ++stats.projections;
        const Primitive& motion = primitives[node.o][node.v][actionIndex];

        const int latestDeparture =
            std::min(node.hi, env.horizon - motion.duration);
        if (node.lo > latestDeparture) {
            return;
        }

        Intervals departures{{node.lo, latestDeparture}};

        for (const Touch& touch : motion.touches) {
            const int row = node.r + touch.dr;
            const int col = node.c + touch.dc;

            if (!env.inside(row, col) || env.grid[row][col] == '#') {
                return;
            }

            // [departure + first, departure + last] must miss [A, B].
            Intervals forbiddenDepartures;
            for (const auto& [occupiedFrom, occupiedTo] :
                 env.blocked[env.cell(row, col)]) {
                forbiddenDepartures.push_back({
                    occupiedFrom - touch.last,
                    occupiedTo - touch.first
                });
            }

            departures = subtract(departures, normalize(forbiddenDepartures));
            if (departures.empty()) {
                return;
            }
        }

        const int nextRow = node.r + motion.dr;
        const int nextCol = node.c + motion.dc;

        for (const auto& [departureFrom, departureTo] : departures) {
            const int arrivalFrom = departureFrom + motion.duration;
            int arrivalTo = departureTo + motion.duration;

            if (motion.velocity == 0) {
                arrivalTo = env.safe_end(nextRow, nextCol, arrivalTo);
            }

            push({nextRow, nextCol, motion.orientation, motion.velocity,
                  arrivalFrom, arrivalTo, parentId, actionIndex,
                  departureFrom, departureTo});
        }
    }

    void project_all(const Node& node, int nodeId) {
        const std::size_t firstChild = nodes.size();
        if (previousProjections && previousForecast &&
            previousProjections->restore(*previousForecast, env, primitives, node, nodeId,
                                         [this](const Node& child) { push(child); })) {
            ++cacheHits;
        } else {
            if (previousProjections) {
                ++cacheMisses;
            }
            const auto& available = primitives[node.o][node.v];
            for (int actionIndex = 0;
                 actionIndex < static_cast<int>(available.size());
                 ++actionIndex) {
                project(node, nodeId, actionIndex);
            }
        }

        if (collectedProjections) {
            collectedProjections->record(env.key(node), node, nodes, firstChild);
        }
    }

    std::pair<std::string, int> search() {
        const int initialSafeEnd = env.safe_end(env.sr, env.sc, env.start);
        if (env.grid[env.sr][env.sc] == '#' || initialSafeEnd < env.start) {
            return {"invalid_start", -1};
        }

        const int initialUpper = (env.sv == 0) ? initialSafeEnd : env.start;
        push({env.sr, env.sc, env.so, env.sv, env.start, initialUpper, -1, -1, 0, 0});

        // CLOSED stores time coverage per configuration. Only expand new ticks.
        while (!open.empty()) {
            const OpenEntry entry = open.top();
            open.pop();
            ++stats.pops;

            const int nodeId = entry.nodeId;
            const Node node = nodes[nodeId];
            const int stateKey = env.key(node);

            const Intervals uncovered =
                subtract({{node.lo, node.hi}}, closed[stateKey]);

            if (uncovered.empty()) {
                continue;
            }

            if (uncovered.size() != 1 ||
                uncovered.front() != Interval{node.lo, node.hi}) {
                for (const auto& [from, to] : uncovered) {
                    Node part = node;
                    part.lo = from;
                    part.hi = to;
                    push(part);
                }
                continue;
            }

            if (node.r == env.gr && node.c == env.gc && node.v == env.gv) {
                return {"solved", nodeId};
            }

            if (stats.expansions >= env.limit) {
                return {"expansion_limit", -1};
            }

            ++stats.expansions;
#ifdef SIPP_TRACE
            const auto priorHits = cacheHits;
#endif
            closed.add(stateKey, {node.lo, node.hi});

            project_all(node, nodeId);
#ifdef SIPP_TRACE
            std::fprintf(stderr, "%d %d %d %d %d\n", node.r, node.c, node.lo, node.hi,
                         static_cast<int>(cacheHits > priorHits));
#endif
        }

        return {"no_path", -1};
    }

    std::vector<Step> reconstruct(int goalId) const {
        std::vector<Step> reverseSteps;
        int nodeId = goalId;
        int arrivalTick = nodes[goalId].lo;

        while (nodes[nodeId].parent != -1) {
            const Node& node = nodes[nodeId];
            const Node& parent = nodes[node.parent];
            const Primitive& motion =
                primitives[parent.o][parent.v][node.action];

            const int departureTick =
                std::min(node.dep_hi, arrivalTick - motion.duration);
            const int actionArrival = departureTick + motion.duration;

            if (departureTick < node.dep_lo ||
                departureTick < parent.lo || departureTick > parent.hi) {
                throw std::runtime_error("broken projection provenance");
            }

            if (actionArrival < arrivalTick) {
                reverseSteps.push_back({
                    "wait", node.r, node.c, node.o, node.v,
                    actionArrival, arrivalTick,
                    node.r, node.c, node.o, node.v
                });
            }

            reverseSteps.push_back({
                motion.name, parent.r, parent.c, parent.o, parent.v,
                departureTick, actionArrival,
                node.r, node.c, node.o, node.v
            });

            arrivalTick = departureTick;
            nodeId = node.parent;
        }

        if (arrivalTick > env.start) {
            reverseSteps.push_back({
                "wait", env.sr, env.sc, env.so, env.sv,
                env.start, arrivalTick, env.sr, env.sc, env.so, env.sv
            });
        }

        std::reverse(reverseSteps.begin(), reverseSteps.end());
        return reverseSteps;
    }
};
