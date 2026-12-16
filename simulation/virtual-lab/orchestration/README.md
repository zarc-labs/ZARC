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

- `lab_orchestration.py` (Programme B track B07) implements a software-only,
  deterministic orchestration state machine over the target pipeline: ordered
  stages (validate, stage, provision, communicate, execute, evidence, verdict),
  provider-neutral scenario steps, provider rebinding without scenario rewrite
  (ZARC-ENG-011 seam) and a verdict that stays BLOCKED until every declared
  ECU has recorded evidence. Without injected execution hooks every run state
  is NOT RUN; no emulator is launched by the module itself.
- `fault-model-catalog.json` + `fault_model_catalog.py` (B07) allocate approved
  benign virtual fault cases across the startup, normal and shutdown lifecycle
  phases (ZARC-ADOPT-050) and statically validate them against the caller's
  fault vocabulary. Model-level only; no physical fault claim.
- Regression tests: `tests/test_b07_orchestration.py`,
  `tests/test_b07_fault_models.py`, `tests/test_b07_peripheral_model_inventory.py`.
- Separate verification suites exist (Renode, QEMU, native tests)
- The current `virtual-lab-campaign.yml` orchestrates separate suites, not a unified vehicle

## Design goals

- Single entry point for complete vehicle execution
- Deterministic startup ordering and synchronization
- Centralized logging and observation collection
- Scenario selection and execution control
- Evidence aggregation and traceability

## Limitations

- The state machine advances its own fixed logical step grid only. Time
  synchronisation across heterogeneous co-simulation participants (Renode, QEMU,
  vendor platforms) requires the lockstep providers owned by track B04 and is
  recorded as an integration item, not implemented here.
- Provider labels are routing names, not admissions (ZARC-TEC-010 open).
- Orchestrating actual emulator execution still requires provisioned
  Renode/QEMU/SIL Kit binaries and a trusted host; all such runs remain NOT RUN
  on the B07 authoring host.
- No physical, electrical or HIL claim of any kind.
