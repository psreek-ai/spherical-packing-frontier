CXX ?= g++
CXXFLAGS ?= -O3 -march=native -fopenmp -std=c++17

.PHONY: all run verify demo clean

all: tammes_solver

tammes_solver: tammes_solver.cpp
	$(CXX) $(CXXFLAGS) $< -o $@

run: tammes_solver
	./tammes_solver

verify:
	python3 verify_tammes.py tammes_results.json

demo:
	python3 scripts/render_frontier.py
	python3 scripts/build_demo.py

clean:
	rm -f tammes_solver
