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

The virtual laboratory integrates into an 11-step CI/CD pipeline:

1. Source revision locked
2. Target configuration selected
3. Toolchain invoked
4. Firmware image built
5. Artifact SHA-256 recorded
6. Binary manifest updated
7. Artifact deployed to virtual hardware
8. Virtual hardware executes firmware
9. Test scenarios run against virtual vehicle
10. Results collected and verified
11. Binary identity compared with physical deployment path

## Completion Checklist

- [ ] Hardware inventory complete and validated
- [ ] ECU instances defined and provisioned
- [ ] Capability gaps documented and tracked
- [ ] Vehicle topology approved
- [ ] Network topology implemented
- [ ] Wiring definitions complete
- [ ] Binary manifest populated with production artifacts
- [ ] Artifact verification process operational
- [ ] Orchestration layer coordinating full vehicle boot
- [ ] Test scenarios defined and passing
- [ ] Monitoring, verification and visualization operational
- [ ] Binary identity verified between virtual and physical deployment

## Current State

**0 / 12 complete.**

All areas are in planning or candidate status. No firmware artifacts have been built for virtual
deployment. Binary identity verification is pending production-target builds.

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
