# Functional closed-loop scenario candidate

IDC-15/16; WP34–39 foundation, not a declaration of standard support.
The versioned logical input carries an explicit seed, initial speed, bounded step
count, target speed per step and ordered sensor-unavailability events. One clock
owner advances 100 ms per step. Sensor, controller, plant and observation phases
are ordered; the sensor samples pre-step state, the plant exposes post-step state.
The integer point model integrates bounded acceleration and trapezoidal distance.
An unavailable sensor yields null and a zero-acceleration fixture response.
This is not a real vehicle safety behavior.

The read-only observation projection supplies private fixture signal identifiers,
units, quality, phase-specific logical timestamps, model identity, scenario
digest and reset epoch. No reverse authority, physical connection or live ECU
claim. The bounded campaign returns a digest-bound envelope and exact logical
replay verifier. The digest is not a producer signature. Replay is local model
regeneration, not independent provider evidence.

Run from repository root:
`PYTHONPATH=src python -m unittest tests.simulation.test_closed_loop_scenario -v`

| Work package | Candidate increment | Still open |
|---|---|---|
| WP34 FMI/FMU, SSP | Versioned logical inputs/outputs and step contract | FMI 2/3, SSP, independent model peer |
| WP35 Portable test bench | Deterministic bounded scenario and replay oracle | XIL or justified equivalent across independent environments |
| WP36 Scenario interchange | Versioned local fixture, sensor fault events | OSI/OpenSCENARIO/OpenDRIVE/OpenCRG/OpenLABEL interchange |
| WP37 Traffic/physics | Longitudinal closed-loop functional model | CARLA, SUMO, OpenModelica and traffic/road/solver fidelity |
| WP38 Network/hardware modeling | Explicit logical clock and phase ordering | ns-3/OMNeT++, SystemC/TLM, Verilator |
| WP39 Digital twin | Read-only typed simulated projection | Actual controller integration with this scenario, independent asset validation and OpenUSD |

Candidate trace: ZARC-ADOPT-047, ZARC-ENG-010, ZARC-ENG-013 and
ZARC-VER-014 (partial). ZARC-ADOPT-046, ZARC-ADOPT-019, ZARC-ENG-011,
ZARC-ENG-012, ZARC-VER-005, ZARC-ADOPT-052 and ZARC-OUT-007 remain open
for the applicable independent, native and physical evidence. Existing native
Renode and glTF paths are not replaced. No frozen requirement or acceptance
status changes. No external dependencies added; MIT repository source.
