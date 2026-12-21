#pragma once

#include "../core/model.hpp"
#include <ostream>

inline double microseconds(Clock::time_point begin, Clock::time_point end) {
    return std::chrono::duration<double, std::micro>(end - begin).count();
}

inline void print_step(std::ostream& out, const Step& step) {
    out << "{\"action\":\"" << step.action
        << "\",\"from\":["
        << step.r << ',' << step.c << ',' << step.o << ',' << step.v
        << "],\"to\":["
        << step.nr << ',' << step.nc << ',' << step.no << ',' << step.nv
        << "],\"start\":" << step.begin
        << ",\"end\":" << step.end << '}';
}

inline void print_steps(std::ostream& out, const std::vector<Step>& steps) {
    for (std::size_t i = 0; i < steps.size(); ++i) {
        if (i != 0) {
            out << ',';
        }
        print_step(out, steps[i]);
    }
}
