# Virtual lab orchestration

Coordination of complete virtual vehicle execution.

## Purpose

The orchestration layer manages the startup, synchronization and monitoring of all virtual ECUs, networks, sensors, actuators and the vehicle plant model as a single coordinated system.

## Target pipeline

1. Validate SRS and configuration
2. Build all target software
3. Publish immutable binaries
4. Provision virtual hardware
5. Deploy original binaries (without rebuilding)
6. Boot the complete vehicle
7. Establish communication
8. Execute scenarios
9. Collect evidence
10. Generate verification verdict
11. Promote binaries for physical deployment

## Current status

- Separate verification suites exist (Renode, QEMU, native tests)
- No single coordinated complete vehicle execution is implemented
- The `zarc-ci.yml` virtual mode calls `virtual-lab-campaign.yml` to orchestrate separate suites, not a unified vehicle

## Design goals

- Single entry point for complete vehicle execution
- Deterministic startup ordering and synchronization
- Centralized logging and observation collection
- Scenario selection and execution control
- Evidence aggregation and traceability

## Limitations

- Orchestration infrastructure is not yet implemented
- Requires complete topology and binary artifacts before implementation
- Coordination between heterogeneous simulators (Renode, QEMU, vendor platforms) requires further design
