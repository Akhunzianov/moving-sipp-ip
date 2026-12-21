#include "../src/planners/projection_cache.hpp"
#include <cassert>

// Cover a bucket collision, two disjoint intervals for one configuration,
// clipping departure times, and a cached expansion with no successors.
int main() {
    PlanningProblem old;
    old.h = 1;
    old.w = 12;
    old.grid = {std::string(old.w, '.')};
    old.blocked.resize(old.w);
    auto current = old;
    const auto motions = actions();
    ProjectionCache cache;
    Node source{0, 0, 0, 1, 10, 20, -1, -1, 0, 0};
    Node later = source;
    later.lo = 30;
    later.hi = 40;
    Node other = source;
    other.c = 7;  // 3 records give 7 buckets, and the two keys differ by 56.
    cache.record(old.key(source), source, {{0, 1, 0, 1, 15, 25, 0, 1, 10, 20}}, 0);
    cache.record(old.key(later), later, {{0, 4, 0, 0, 70, 99, 0, 0, 30, 40}}, 0);
    cache.record(old.key(other), other, {}, 0);
    cache.build_index();

    std::vector<Node> output;
    auto restore = [&](Node q) {
        output.clear();
        return cache.restore(old, current, motions, q, 42,
                             [&](Node child) { output.push_back(child); });
    };
    assert(restore(other) && output.empty());
    source.lo = 12;
    source.hi = 15;
    assert(restore(source) && output.size() == 1);
    assert(output[0].c == 1 && output[0].parent == 42);
    assert(output[0].dep_lo == 12 && output[0].dep_hi == 15);
    assert(output[0].lo == 17 && output[0].hi == 20);
    later.hi = 32;
    assert(restore(later) && output.size() == 1);
    assert(output[0].lo == 70 && output[0].hi == 99);
    current.blocked[4] = {{75, 76}};
    assert(!restore(later) && output.empty());
    current.blocked[4].clear();
    source.hi = 32;
    assert(!restore(source));
    cache.reset();
    assert(!restore(other));
}
