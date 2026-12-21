CXX ?= g++
CXXFLAGS ?= -std=c++17 -O3 -Wall -Wextra -Wpedantic
.PHONY: all demo test benchmark gifs report
all: build/plan

build/plan: src/apps/main.cpp src/core/problem.cpp $(wildcard src/*/*.hpp) Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) src/core/problem.cpp src/apps/main.cpp -o $@

demo: all
	python3 -m robot examples/crossing.json --output build/demo

test: all build/test_cache build/test_static
	build/test_static
	build/test_cache
	python3 -m unittest discover -s tests -v

benchmark: all
	python3 -m experiments.revisions --out build/reproduction/revisions
	python3 -m experiments.run --out build/reproduction/visibility.csv
	python3 -m experiments.comparison --out build/reproduction/comparison
	python3 -m experiments.compare_report build/reproduction/comparison
	python3 -m experiments.report build/reproduction/revisions
	python3 -m experiments.report --visibility build/reproduction

gifs: all
	python3 -m notebooks.export

report:
	python3 -m experiments.radius_report results/radius_study | diff -u results/radius_study.json -
	python3 -m experiments.cache_study results/cache_current | diff -u results/cache_current.json -
	python3 -m experiments.heuristic results/heuristic/times.csv | diff -u results/heuristic/summary.json -
	python3 -m experiments.four_report results/heuristic/before.csv.gz | diff -u results/heuristic/before.json -
	python3 -m experiments.cache_study results/cache_study | diff -u results/cache_study.json -
	python3 -m experiments.four_report results/four_way/times.csv.gz | diff -u results/four_way.json -
	python3 -m experiments.cache_effect results/cache_effect | diff -u results/cache_effect.json -
	python3 -m experiments.compare_report results/comparison | diff -u results/comparison.json -
	python3 -m experiments.report results/revisions | diff -u results/revisions.json -
	python3 -m experiments.report --visibility results | diff -u results/visibility.json -
	python3 -m experiments.full_report results | diff -u results/full.json -

JOBS ?= 4
OUT ?= build/extended
.PHONY: extended
extended: all
	python3 -m experiments.full --out $(OUT)/full --jobs $(JOBS)
	python3 -m experiments.timing $(OUT)/streams --jobs $(JOBS)
	python3 -m experiments.timing $(OUT)/streams --counts $(OUT)/full --out $(OUT)/timing
	python3 -m experiments.radii --out $(OUT)/radii.csv --counts $(OUT)/full --jobs $(JOBS)
	python3 -m experiments.full_report $(OUT) > $(OUT)/full.json

# Separate visualization build. Regular runs have no tracing overhead.
build/trace: src/apps/main.cpp src/core/problem.cpp $(wildcard src/*/*.hpp) Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) -DSIPP_TRACE src/core/problem.cpp src/apps/main.cpp -o $@

.PHONY: comparison-gif
comparison-gif: all build/trace
	python3 -m notebooks.comparison

# Compare four planners on the same recorded queries at R=10.
defense-benchmark: BENCH ?= build/defense
four-way-benchmark: BENCH ?= build/four-way
.PHONY: four-way-benchmark defense-benchmark
four-way-benchmark defense-benchmark: all
	python3 -m experiments.timing $(BENCH)/streams --jobs $(JOBS)
	python3 -m experiments.four_way $(BENCH)/streams $(BENCH)/runs
	python3 -m experiments.four_report $(BENCH)/times.csv.gz --pack $(BENCH)/runs > $(BENCH)/summary.json

# Compare node intervals and projection counts with and without caching.
.PHONY: cache-demo
cache-demo: build/cache_demo
	build/cache_demo < docs/cache_example.txt

build/cache_demo: docs/cache_demo.cpp src/core/problem.cpp $(wildcard src/*/*.hpp) Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) docs/cache_demo.cpp src/core/problem.cpp -o $@

# Use a new STUDY directory for each run. OLD_SRC optionally adds the prior revision.
STUDY ?= build/cache-study-new
STREAMS ?= $(STUDY)/streams
.PHONY: cache-study
cache-study: all
	test -f $(STREAMS)/aliases.json || python3 -m experiments.timing $(STREAMS) --jobs $(JOBS)
	python3 -m experiments.cache_replay $(STREAMS) $(STUDY)/runs $(if $(OLD_SRC),--old $(OLD_SRC))
	python3 -m experiments.cache_study $(STUDY)/data --pack $(STUDY)/runs > $(STUDY)/summary.json

build/test_cache: tests/projection_cache.cpp src/core/problem.cpp $(wildcard src/*/*.hpp) Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) tests/projection_cache.cpp src/core/problem.cpp -o $@

build/test_static: tests/static_distance.cpp tests/static_reference.hpp src/core/problem.cpp $(wildcard src/*/*.hpp) Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) tests/static_distance.cpp src/core/problem.cpp -o $@

build/heuristic_bench: experiments/heuristic.cpp tests/static_reference.hpp src/core/problem.cpp $(wildcard src/*/*.hpp) Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) experiments/heuristic.cpp src/core/problem.cpp -o $@

HEURISTIC_CSV ?= build/heuristic-times.csv
.PHONY: heuristic-study
heuristic-study: build/heuristic_bench
	python3 -m experiments.heuristic $(HEURISTIC_CSV) --run

# Linux taskset. Without CPUS the replay uses one available CPU.
RADIUS_OUT ?= build/radius-study
.PHONY: radius-study
radius-study: all build/radius_replay
	python3 -m experiments.radius_inputs $(RADIUS_OUT)/streams --jobs $(JOBS)
	python3 -m experiments.radius_replay $(RADIUS_OUT)/streams $(RADIUS_OUT)/timing $(if $(CPUS),--cpus $(CPUS))
	python3 -m experiments.radius_report $(RADIUS_OUT)/timing > $(RADIUS_OUT)/summary.json

build/radius_replay: experiments/radius_replay.cpp src/core/problem.cpp $(wildcard src/*/*.hpp) Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) experiments/radius_replay.cpp src/core/problem.cpp -o $@
