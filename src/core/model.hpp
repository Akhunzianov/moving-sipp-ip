#pragma once

#include <algorithm>
#include <array>
#include <chrono>
#include <utility>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;
using Interval = std::pair<int, int>;
using Intervals = std::vector<Interval>;

struct Touch {
    int dr, dc;
    int first, last;
};

struct Primitive {
    std::string name;
    int orientation, velocity;
    int duration;
    int dr, dc;
    std::vector<Touch> touches;
};

using Actions = std::array<std::array<std::vector<Primitive>, 2>, 4>;

inline Actions actions() {
    Actions result;

    const int rowStep[4] = {0, -1, 0, 1};
    const int colStep[4] = {1, 0, -1, 0};

    const Interval accelerateTimes[5] = {
        {0, 20}, {0, 29}, {20, 35}, {28, 40}, {34, 40}
    };
    const Interval brakeTimes[5] = {
        {0, 6}, {0, 12}, {5, 20}, {11, 40}, {20, 40}
    };

    for (int orientation = 0; orientation < 4; ++orientation) {
        const int dr = rowStep[orientation];
        const int dc = colStep[orientation];

        result[orientation][0].push_back({
            "left", (orientation + 1) % 4, 0, 20, 0, 0,
            {{0, 0, 0, 20}}
        });
        result[orientation][0].push_back({
            "right", (orientation + 3) % 4, 0, 20, 0, 0,
            {{0, 0, 0, 20}}
        });

        Primitive accelerate{"accelerate", orientation, 1, 40, 4 * dr, 4 * dc, {}};
        for (int cell = 0; cell < 5; ++cell) {
            accelerate.touches.push_back({
                cell * dr, cell * dc,
                accelerateTimes[cell].first, accelerateTimes[cell].second
            });
        }
        result[orientation][0].push_back(accelerate);

        Primitive brake{"brake", orientation, 0, 40, 4 * dr, 4 * dc, {}};
        for (int cell = 0; cell < 5; ++cell) {
            brake.touches.push_back({
                cell * dr, cell * dc,
                brakeTimes[cell].first, brakeTimes[cell].second
            });
        }
        result[orientation][1].push_back(brake);

        result[orientation][1].push_back({
            "cruise", orientation, 1, 5, dr, dc,
            {{0, 0, 0, 5}, {dr, dc, 0, 5}}
        });
    }

    return result;
}

inline Intervals normalize(Intervals intervals) {
    std::sort(intervals.begin(), intervals.end());
    Intervals result;

    for (auto [start, end] : intervals) {
        if (start > end) {
            continue;
        }

        if (result.empty() || start > result.back().second + 1) {
            result.push_back({start, end});
        } else {
            result.back().second = std::max(result.back().second, end);
        }
    }

    return result;
}

inline Intervals subtract(const Intervals& intervals, const Intervals& blocked) {
    Intervals result;

    for (auto [start, end] : intervals) {
        for (auto [blocked_start, blocked_end] : blocked) {
            if (blocked_end < start) {
                continue;
            }
            if (blocked_start > end) {
                break;
            }

            if (blocked_start > start) {
                result.push_back({start, blocked_start - 1});
            }
            start = std::max(start, blocked_end + 1);
            if (start > end) {
                break;
            }
        }

        if (start <= end) {
            result.push_back({start, end});
        }
    }

    return result;
}

// One search label. [lo, hi] contains attainable absolute ticks for the
// same row, column, orientation and velocity. dep_lo/dep_hi refer to the
// departure from the parent, before adding the maneuver's travel time.
struct Node {
    int r, c, o, v;
    int lo, hi;
    int parent, action;
    int dep_lo, dep_hi;
};

// Reconstructed action from (r,c,o,v) at begin to (nr,nc,no,nv) at end.
struct Step {
    std::string action;
    int r, c, o, v;
    int begin, end;
    int nr, nc, no, nv;
};

struct Stats {
    long long expansions = 0;
    long long generated = 0;
    long long projections = 0;
    long long pops = 0;
    long long peak_open = 0;
};

struct MovingResult {
    std::string status;
    int arrival = -1;
    std::vector<Step> steps;
    Stats stats;
    long long cache_hits = 0;
    long long cache_misses = 0;
    bool certified = false;
    double preprocessing_us = 0;
};
