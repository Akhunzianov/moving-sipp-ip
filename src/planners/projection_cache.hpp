#pragma once

#include "../core/problem.hpp"
#include <algorithm>
#include <cstddef>
#include <vector>

// Immutable while the next search is reading it. The planner already retains
// the previous forecast for plan verification, so we borrow that forecast
// only during restore(), rather than copying the grid for every search.
class ProjectionCache {
    struct Child {
        int action, dep_lo, dep_hi, wait_end;
    };

    // CLOSED admits disjoint time intervals for the same configuration.
    // Link those entries by index; the child range is contiguous.
    struct Expansion {
        int key, lo, hi;
        std::size_t next, first, end;
    };

    static constexpr std::size_t none = static_cast<std::size_t>(-1);
    std::vector<std::size_t> head;
    std::vector<Expansion> expansions;
    std::vector<Child> children;

    static bool same_footprint(const PlanningProblem& previous,
                               const PlanningProblem& current,
                               const Node& source, const Actions& motions) {
        for (const Primitive& motion : motions[source.o][source.v]) {
            // Every primitive includes its destination among its contacts.
            for (const Touch& touch : motion.touches) {
                const int row = source.r + touch.dr;
                const int col = source.c + touch.dc;
                if (!current.inside(row, col)) continue;
                const int cell = current.cell(row, col);
                if (previous.blocked[cell] != current.blocked[cell]) return false;
            }
        }
        return true;
    }

public:
    void reset() {
        head.clear();
        expansions.clear();
        children.clear();
    }

    // Only the visited configurations need an index. An odd bucket count
    // avoids grouping headings or columns of power-of-two grids together.
    // Collisions are safe: restore checks the full key and interval.
    void build_index() {
        head.assign(2 * expansions.size() + 1, none);
        for (std::size_t i = 0; i < expansions.size(); ++i) {
            auto& entry = expansions[i];
            auto& bucket = head[entry.key % head.size()];
            entry.next = bucket;
            bucket = i;
        }
    }

    void record(int key, const Node& source, const std::vector<Node>& nodes,
                std::size_t first_child) {
        const auto first = children.size();
        for (std::size_t i = first_child; i < nodes.size(); ++i) {
            const auto& child = nodes[i];
            children.push_back({child.action, child.dep_lo, child.dep_hi, child.hi});
        }
        expansions.push_back({key, source.lo, source.hi, none, first, children.size()});
    }

    // The caller has already checked that grid, goal and horizon match.
    // Emit directly into the new search; no temporary list per cache hit.
    template<class Emit>
    bool restore(const PlanningProblem& previous, const PlanningProblem& current,
                 const Actions& motions, const Node& source, int parent_id,
                 Emit emit) const {
        if (head.empty()) {
            return false;
        }
        const int key = current.key(source);
        auto index = head[key % head.size()];
        while (index != none) {
            const auto& entry = expansions[index];
            if (entry.key == key && entry.lo <= source.lo && source.hi <= entry.hi) break;
            index = entry.next;
        }
        if (index == none || !same_footprint(previous, current, source, motions)) return false;

        const auto& match = expansions[index];
        for (auto i = match.first; i < match.end; ++i) {
            const Child& child = children[i];
            const int from = std::max(source.lo, child.dep_lo);
            const int to = std::min(source.hi, child.dep_hi);
            if (from > to) continue;

            const Primitive& motion = motions[source.o][source.v][child.action];
            // Only a stopped robot can extend the interval by waiting.
            const int latest = motion.velocity == 0 ? child.wait_end : to + motion.duration;
            emit(Node{source.r + motion.dr, source.c + motion.dc,
                      motion.orientation, motion.velocity, from + motion.duration,
                      latest, parent_id, child.action, from, to});
        }
        return true;
    }
};
