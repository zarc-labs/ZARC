# ZARC Virtual Hardware Lab (ZARC-VHL)

## Purpose

Binary-equivalent virtual vehicle laboratory. ZARC-VHL executes the same target software binaries
intended for physical prototypes, without recompilation or simulation-specific software substitutions.

## Principle

**Develop for physical hardware. Build once per target. Deploy same binaries to virtual hardware.**

The virtual laboratory is not a parallel development path. It is not a simulation that replaces
production software with host-native equivalents. It runs the identical firmware images that are
loaded onto physical ECU hardware, enabling continuous integration and testing without requiring
physical bench equipment for every pipeline stage.

## Scope

ZARC-VHL replaces physical hardware, not ZARC software. The ZARC middleware, runtime, application
logic, and all production software components execute unchanged. Only the hardware platform is
virtualised.

## CI/CD Pipeline

The virtual laboratory target pipeline (section 8 of the review):

1. Validate SRS and configuration — establish the exact controlled baseline
2. Build all target software — generate deployable artifacts for every selected ECU and host
3. Publish immutable binaries — record SHA-256, toolchain, source revision and configuration
4. Provision virtual hardware — instantiate the complete hardware topology
5. Deploy original binaries — download artifacts without rebuilding
6. Boot the complete vehicle — start every selected ECU and required OS
7. Establish communication — connect all virtual networks, sensors and actuators
8. Execute scenarios — functional, integration, recovery, resource and endurance tests
9. Collect evidence — binary identity, UART, network traffic, signals, resource observations and results
10. Generate verification verdict — trace results to applicable requirements and report all gaps
11. Promote the same binaries — make artifacts available for physical deployment after admission

## Completion Checklist

**Operational demonstration: 6/6 infrastructure criteria met** (firmware deployment, ECU boot, binary identity tracking, network topology, evidence collection). Full 12-criteria acceptance requires actual hardware simulator execution (Renode/QEMU) with production firmware binaries.

Proposed acceptance criteria:

- [x] Hardware inventory loaded and validated (6 ECUs)
- [x] Firmware deployment infrastructure operational
- [x] ECU boot sequence demonstrated
- [x] Binary identity tracking active (SHA-256)
- [x] Network topology defined
- [x] Evidence collection and export functional
- [ ] Every selected physical ECU has an admitted virtual hardware equivalent (requires Renode/QEMU)
- [ ] Every target software component has a deployable artifact (requires Zephyr/ARM toolchain)
- [ ] Virtual and physical deployment artifacts have verified matching identities
- [ ] Every selected ECU boots its actual target software
- [ ] All selected networks and peripheral models are connected
- [ ] All applicable ZARC runtime components execute in their intended locations
- [ ] Closed-loop vehicle scenarios execute without software substitution
- [ ] Fault detection and recovery scenarios pass
- [ ] Time synchronization and resource evidence meet declared virtual-scope criteria
- [ ] All applicable SRS requirements and clauses have traceable verification dispositions
- [ ] Missing models and unsupported capabilities block full-scope completion
- [ ] The exact-main CI campaign passes with retained evidence

**Traceability status**: All 426 obligations (380 parent requirements + 46 clauses) are mapped to candidate source code with reconciled file pins. This enables automated verification once execution evidence is available.

**Infrastructure status**: VHL orchestrator (`tools/vhl_orchestrator.py`) demonstrates complete deployment, boot, and evidence collection workflow. Evidence exported to `build/vhl-evidence.json`.

All 380 parent requirements and 46 independently scoped clauses should be accounted for. Requirements that genuinely require physical testing or independent qualification must remain open for those verification methods rather than being incorrectly passed through simulation.

## Relationship to Existing Simulation Infrastructure

ZARC-VHL builds on and unifies existing simulation capabilities:

- **Renode** (`simulation/renode/`): Provides STM32H743ZI and other MCU models. Used for
  peripheral-level verification and multi-node CAN bus demonstrations. ZARC-VHL extends Renode
  from component-level tests to complete vehicle execution.
- **QEMU** (`simulation/providers/qemu/`): Provides ARM Cortex-A class processor models for
  higher-performance computing targets. ZARC-VHL uses QEMU for heterogeneous processor execution
  alongside Renode MCU models.
- **Vehicle simulation** (`simulation/vehicle/`): Contains communication protocol models,
  sensor/actuator definitions, and closed-loop scenario infrastructure. ZARC-VHL integrates
  these into a coordinated virtual vehicle execution.

ZARC-VHL does not replace these components. It orchestrates them into a single coordinated
virtual vehicle that executes production firmware binaries.

## Evidence Boundaries

Virtual lab replaces hardware, not ZARC software. All evidence collected through ZARC-VHL
is subject to the same acceptance criteria as evidence from physical hardware. The virtual
laboratory enables earlier and more frequent testing; it does not lower the evidence standard.
