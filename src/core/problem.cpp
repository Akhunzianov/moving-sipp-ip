#include "problem.hpp"
#include <cstdlib>
#include <tuple>

StartState PlanningProblem::start_state() const {
    return {sr, sc, so, sv, start};
}

bool PlanningProblem::same_start(const PlanningProblem& other) const {
    return start_state() == other.start_state();
}

bool PlanningProblem::same_static_setup(const PlanningProblem& other) const {
    return std::tie(h, w, horizon, gr, gc, gv, grid) ==
           std::tie(other.h, other.w, other.horizon,
                    other.gr, other.gc, other.gv, other.grid);
}

bool PlanningProblem::same_setup(const PlanningProblem& other) const {
    return same_static_setup(other) && same_start(other);
}

bool PlanningProblem::inside(int row, int col) const {
    return row >= 0 && row < h && col >= 0 && col < w;
}

int PlanningProblem::cell(int row, int col) const {
    return row * w + col;
}

int PlanningProblem::key(const Node& node) const {
    return configuration(node.r, node.c, node.o, node.v);
}

int PlanningProblem::distance(int row, int col) const {
    return std::abs(row - gr) + std::abs(col - gc);
}

bool PlanningProblem::goal(const Node& node) const {
    return node.r == gr && node.c == gc && node.v == gv;
}

int PlanningProblem::safe_end(int row, int col, int time) const {
    if (grid[row][col] == '#') {
        return -1;
    }
    for (const auto& [begin, end] : blocked[cell(row, col)]) {
        if (begin <= time && time <= end) {
            return -1;
        }
        if (begin > time) {
            return begin - 1;
        }
    }
    return horizon;
}

bool read_problem(std::istream& stream, PlanningProblem& input, int height, int width) {
    input = PlanningProblem{};
    input.h = height;
    input.w = width;

    if (!(stream >> input.horizon
                 >> input.sr >> input.sc >> input.so >> input.sv
                 >> input.start
                 >> input.gr >> input.gc >> input.gv >> input.limit)) {
        return false;
    }

    const StartState initial = input.start_state();
    const bool valid_dimensions = height >= 1 && width >= 1 &&
                                  height <= 1024 && width <= 1024;
    const bool valid_time = input.horizon >= 0 &&
                            input.horizon <= 10'000'000 &&
                            initial.time >= 0 && initial.time <= input.horizon;
    const bool valid_start = initial.row >= 0 && initial.row < height &&
                             initial.col >= 0 && initial.col < width &&
                             initial.orientation >= 0 && initial.orientation < 4 &&
                             initial.velocity >= 0 && initial.velocity < 2;
    const bool valid_goal = input.gr >= 0 && input.gr < height &&
                            input.gc >= 0 && input.gc < width &&
                            input.gv >= 0 && input.gv < 2;

    if (!valid_dimensions || !valid_time || !valid_start || !valid_goal ||
        input.limit < 0) {
        return false;
    }

    input.grid.resize(height);
    for (std::string& row : input.grid) {
        if (!(stream >> row) || static_cast<int>(row.size()) != width ||
            row.find_first_not_of(".#") != std::string::npos) {
            return false;
        }
    }

    input.blocked.resize(height * width);
    int count = 0;
    if (!(stream >> count) || count < 0) {
        return false;
    }

    for (int i = 0; i < count; ++i) {
        int row = 0;
        int col = 0;
        int begin = 0;
        int end = 0;
        if (!(stream >> row >> col >> begin >> end) ||
            row < 0 || row >= height || col < 0 || col >= width ||
            begin < 0 || begin > end || end > input.horizon) {
            return false;
        }
        input.blocked[input.cell(row, col)].push_back({begin, end});
    }

    for (Intervals& intervals : input.blocked) {
        intervals = normalize(std::move(intervals));
    }
    return true;
}