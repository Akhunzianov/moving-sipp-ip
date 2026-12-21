"""Instrument a disposable source copy. Never time the instrumented binary for speedups."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

from .four_way import inputs


def instrument(source, out):
    src = out / 'src'
    shutil.copytree(source, src)
    stages = []

    def edit(file, before, after):
        path = src / file
        text = path.read_text()
        if text.count(before) != 1:
            raise ValueError(f'Cannot instrument {file}: {before}')
        path.write_text(text.replace(before, after))

    def timed(file, block, name):
        stages.append(name)
        edit(file, block, '{ Timer timer(' + str(len(stages)-1) + '); ' + block + ' }')

    planner = 'moving/suffix_planner.hpp'
    cache = 'planners/projection_cache.hpp'
    fresh = 'planners/fresh.hpp'
    old = 'previous = input;' in (src / cache).read_text()
    if old:
        timed(cache, 'previous = input;', 'copy_forecast')
        timed(cache, 'expansions.clear();\n        expansions.resize(input.configuration_count());', 'allocate_index')
        timed(planner, 'previous_cache = std::move(current_cache);', 'replace_cache')
    else:
        timed(planner, 'current_cache.reset();', 'reset_buffers')
        timed(planner, 'current_cache.build_index();', 'build_index')
    init = 'resize' if old else 'reset'
    timed(planner, f'planner.closed.{init}(planner.env.configuration_count());', 'initialize_closed')
    key = '' if old else 'env.key(node), '
    timed(fresh, f'collectedProjections->record({key}node, nodes, firstChild);', 'record')
    timed(fresh, 'project(node, nodeId, actionIndex);', 'project')
    stages.append('restore_total')
    # This includes the nested comparison of occupied cells.
    check = 'if (expansions.empty()) {' if old else 'if (head.empty()) {'
    edit(cache, check, f'Timer restore_timer({len(stages)-1}); ' + check)
    stages.append('compare_cells')
    edit(cache, 'for (const Primitive& motion : motions[source.o][source.v]) {',
         'Timer cells_timer(' + str(len(stages)-1) + '); for (const Primitive& motion : motions[source.o][source.v]) {')
    header = out / 'profile.hpp'
    header.write_text('''#include <chrono>
#include <cstdio>
using Watch = std::chrono::steady_clock;
struct Totals {
    long long ns[16]{};
    ~Totals() { for (auto v : ns) std::fprintf(stderr, "%lld ", v); }
};
inline Totals totals;
struct Timer {
    int index;
    Watch::time_point start = Watch::now();
    explicit Timer(int i) : index(i) {}
    ~Timer() { totals.ns[index] += std::chrono::duration_cast<std::chrono::nanoseconds>(
        Watch::now() - start).count(); }
};
''')
    subprocess.run(['g++', '-std=c++17', '-O3', '-include', header, src/'core/problem.cpp',
                    src/'apps/main.cpp', '-o', out/'profile'], check=True)
    return stages


def profile(source, streams, out):
    names = instrument(source, out)
    stages = dict.fromkeys(names, 0)
    total_us = 0
    count = 0
    for case, rows in inputs(streams).items():
        with (streams / case).open('rb') as file:
            run = subprocess.run([out/'profile', 'combined_cache'], stdin=file, capture_output=True, check=True)
        for key, n in zip(names, run.stderr.split()):
            stages[key] += int(n)
        for line, row in zip(run.stdout.splitlines(), rows, strict=True):
            result = json.loads(line)
            if result['expansions'] != int(row['combined']):
                raise ValueError(case)
            count += 1
            total_us += result['us']
    stages['restore_total'] -= stages['compare_cells']
    stages['restore_other'] = stages.pop('restore_total')
    print(json.dumps(dict(queries=count, instrumented_s=round(total_us/1e6,6),
                          seconds={k:round(v/1e9,6) for k,v in stages.items()}), indent=2))


if __name__ == '__main__':
    profile(*map(Path, sys.argv[1:]))
