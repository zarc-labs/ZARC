# Common simulation and twin asset campaign

IDC-15/16, WP35/39. The exact same logical scenario is executed by two
distinct implementations of the integer functional model: Python and compiled
C++17. The complete ordered sensor, command, speed and position observations
must match at zero integer tolerance before a twin asset is generated.
The campaign retains both result envelopes, portable numeric checks and USDA
asset with digest links. A failed numeric check is not a pass; a model mismatch
refuses asset export. No actual ECU firmware, independent organization,
external standard conformance, physical correlation or product acceptance is
established. Private fixture signal names are not standard VSS mappings.

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_simulation_campaign -v`.
Requires trusted g++. This is a portable local bench equivalent for the selected
functional fixture, not ASAM XIL or a portable HIL qualification.
Candidate partial trace ZARC-ENG-011/013, ZARC-ADOPT-047/046, ZARC-VER-014.
