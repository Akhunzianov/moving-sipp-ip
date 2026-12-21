#pragma once

#include "model.hpp"
#include <istream>

struct StartState {
    int row = 0;
    int col = 0;
    int orientation = 0;
    int velocity = 0;
    int time = 0;

    bool operator==(const StartState& other) const {
        return row == other.row && col == other.col &&
               orientation == other.orientation &&
               velocity == other.velocity && time == other.time;
    }
};

struct PlanningProblem {
    int h = 0;
    int w = 0;
    int horizon = 0;

    // Start: row, column, orientation, velocity code and absolute tick.
    int sr = 0;
    int sc = 0;
    int so = 0;
    int sv = 0;
    int start = 0;

    // Goal: any orientation is allowed.
    int gr = 0;
    int gc = 0;
    int gv = 0;
    long long limit = 0;

    std::vector<std::string> grid;
    std::vector<Intervals> blocked;

    StartState start_state() const;
    bool same_start(const PlanningProblem& other) const;
    bool same_static_setup(const PlanningProblem& other) const;
    bool same_setup(const PlanningProblem& other) const;

    bool inside(int row, int col) const;
    int cell(int row, int col) const;
    // Four headings and two speed codes per free cell. All planners and
    // both caches share this numbering. Absolute time is stored separately.
    static constexpr int configs_per_cell = 4 * 2;

    int configuration_count() const { return h * w * configs_per_cell; }

    int configuration(int row, int col, int heading, int speed) const {
        return cell(row, col) * configs_per_cell + 2 * heading + speed;
    }

    int key(const Node& node) const;
    int distance(int row, int col) const;
    bool goal(const Node& node) const;
    int safe_end(int row, int col, int time) const;
};

bool read_problem(std::istream& stream, PlanningProblem& input, int height, int width);