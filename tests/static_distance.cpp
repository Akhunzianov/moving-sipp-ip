#include "static_reference.hpp"
#include "../src/planners/static_distance.hpp"
#include <cassert>
#include <random>

// Compare whole distance fields. Include target headings reachable only after
// a turn, disconnected rooms, walls on intermediate cells, and a nonzero target speed.
void check(PlanningProblem env) {
    for (int speed : {0, 1}) {
        env.gv = speed;
        assert(static_distances(env) == reference_distances(env));
    }
}

int main() {
    std::mt19937 rng(171);
    for (int i = 0; i < 160; ++i) {
        PlanningProblem env;
        env.h = 1 + rng() % 18;
        env.w = 1 + rng() % 23;
        env.gr = rng() % env.h;
        env.gc = rng() % env.w;
        env.grid.assign(env.h, std::string(env.w, '.'));
        for (auto& row : env.grid) {
            for (auto& cell : row) {
                if (rng() % 100 < unsigned(i % 55)) cell = '#';
            }
        }
        env.grid[env.gr][env.gc] = '.';
        check(env);
    }
    for (int length : {1, 4, 5, 8, 9, 10, 1024}) {
        PlanningProblem env;
        env.h = 1;
        env.w = length;
        env.gc = length - 1;
        env.grid = {std::string(length, '.')};
        check(env);
        if (length > 8) {
            env.grid[0][3] = '#';
            check(env);
        }
    }
}
