# Native model reference fixtures

WP34/37/38, IDC-15. Fixed trusted source fixtures execute in temporary
directories using local provisioned tools (not a security sandbox). C++17
peer implements the same bounded logical plant/controller semantics as the
Python functional model, using a distinct compiled implementation and explicit
signed rounding. The selected expected trace is tested; this is not an
independent organization or third-party simulator validation.

OpenModelica runner solves a simple analytic integrator and checks final
time/value. Verilator runner compiles a timed SystemVerilog fixture and verifies
a selected arithmetic result. Both are optional native executable runners;
they are not vehicle-wide co-simulation or proof of timing fidelity.

Reports identify source digests, tool version and observed results. Missing
tools fail explicitly; optional unit tests skip. No acceptance or physical
correlation implied. Provision licensed, trusted, approved tool versions
before execution; no dependency downloaded by these runners.

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_native_models -v`.
Remaining: full FMI/SSP runtime, CARLA, SystemC/TLM, ns-3/OMNeT++, ASAM XIL,
independent native model peer and actual synchronized multi-provider vehicle
integration. Partial trace ZARC-ENG-011/013, ZARC-VER-014, ZARC-ADOPT-047.
