# ZARC Virtual Hardware Lab (ZARC-VHL)

## Purpose

Design target: a binary-equivalent virtual vehicle laboratory. ZARC-VHL is intended to
execute the same target software binaries meant for physical prototypes, without
recompilation or simulation-specific software substitutions. This capability is not
established today — see Scope and the Completion Checklist below (accepted criteria:
0 of 12).

## Principle

**Develop for physical hardware. Build once per target. Deploy same binaries to virtual hardware.**

The virtual laboratory is not a parallel development path. It is not a simulation that
replaces production software with host-native equivalents. The design is to run the
identical firmware images that are loaded onto physical ECU hardware, which would enable
continuous integration and testing without requiring physical bench equipment for every
pipeline stage; that execution is not yet evidenced for the full scope.

## Scope

ZARC-VHL is designed to replace physical hardware, not ZARC software. Under that design,
the ZARC middleware, runtime, application logic, and all production software components
would execute unchanged; only the hardware platform would be virtualised.

That is the design target, not a current claim. The admitted scope today is a selected P01 subset:
up to four STM32H743-class MCU nodes in Renode plus one Buildroot Linux HPC in QEMU, with CAN FD and
Ethernet limited to what those emulated models implement, under logically-quantised time. The lab's
own inventory records less than that: `inventory/hardware.json` marks the Cortex-A53 group
`NOT ESTABLISHED` and `inventory/capabilities.json` marks CAP-003 "Binary-equivalent execution"
`NOT ESTABLISHED`. See
[docs/verification/vhl-physical-replacement-review.md](../../docs/verification/vhl-physical-replacement-review.md)
for the criterion-by-criterion position.

## Two different "virtual lab" components

The lab directory and a source module share a name. They are not the same thing and
must not be cited for each other:

| Component | What it is | Integration |
| --- | --- | --- |
| `simulation/virtual-lab/models/` | candidate host-side Python model tree (vehicle plant, sensors, actuators, peripheral stand-ins, a processors README) | only `models/vehicle-plant/` is reached from outside, and by file path; `models/sensors/`, `models/actuators/`, `models/peripherals/` have no production importer, `models/processors/` is documentation-only and `models/fault_injection.py` is referenced by nothing. Declared per subtree in `models/model-scope.json` |
| `src/engineering/simulation/virtual_lab.py` | the `FunctionalVehicleLab` module — integer logical ticks, declared resources, no CPU emulation, no native firmware or timing claim | imported by `native_ecu.py`, `native_ecu_live.py`, `native_ecu_renode.py`, `provider_session.py` and `local_exchange/studio_desktop.py` |

`python -m engineering.tooling.simulation.verify_model_scope` re-derives both facts
from the repository and reports `HOLD` on any drift. See
[models/README.md](models/README.md).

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

**Accepted VHL criteria: 0 of 12** as reported by `src/engineering/tooling/simulation/vhl_completion_dashboard.py` from the lab
inventory. The default `host` mode of `src/engineering/tooling/simulation/vhl_orchestrator.py` exercises host workflow stages only and starts no emulator.
The explicit `native-p01` mode delegates to the selected revision-bound native campaign. The authoritative gate is
`verification/p01_gate.py`, which needs retained Renode/QEMU evidence and always reports
`full_virtual_acceptance: BLOCKED` for the selected P01 scope.

Accepted criteria require admitted virtual models and retained native evidence:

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

**Traceability status**: `docs/design/engineering-services/candidate-implementation-links.json` carries
one candidate link record for each of the 426 controlled obligations (380 parent requirements + 46
clauses). 420 records name candidate source paths; the six scope-`PORT` obligations `ZARC-ADOPT-081`,
`ZARC-TEC-009` and `ZARC-OUT-001/004/010/013` name none, and 71 name no test path.
`docs/requirements/5.0.0/trace.csv` records all 380 parent requirements with `Evidence: NOT RUN`, so no
obligation has a verification disposition. Mapping makes automated verification possible once execution
evidence exists; it verifies nothing by itself.

**Infrastructure status**: the default host workflow loads the inventory, refuses staged files
without the selected image signatures, starts no emulator, and writes
`build/vhl-evidence.json` with `native_binaries_executed: 0`, `virtual_execution: NOT RUN`
and `acceptance: NOT RUN`. For the selected real native campaign, explicitly select the native mode
from a clean, provisioned and isolated Linux checkout with its revision-bound images:

```sh
PYTHONPATH=src:. python -m engineering.tooling.simulation.vhl_orchestrator native-p01 \
  --source "$PWD" --commit "$(git rev-parse HEAD)" --output /tmp/zarc-p01-native-run
```

The existing native runner owns preflight, guest execution, observation verification, cancellation,
cleanup and report publication. A second fresh output may be requested with `--second-output`;
optional `--scenario` or `--project` selects an admitted demand schedule. Native failure does not
fall back to the host demonstration, and a scoped pass is not full virtual or physical acceptance.
The host report and native campaign report remain distinct. Scenario steps in `scenarios/p01-s*.json` carry `observation` bindings to
retained native artifacts, and `scenarios/p01_scenario_runner.py` reports `NOT RUN` until the CI
evidence tree is supplied; a scenario is only observed when every one of its steps is bound and the
bound artifact matches.

All 380 parent requirements and 46 independently scoped clauses should be accounted for. Requirements that genuinely require physical testing or independent qualification must remain open for those verification methods rather than being incorrectly passed through simulation.

## Relationship to Existing Simulation Infrastructure

ZARC-VHL is intended to build on and unify existing simulation capabilities once
admitted; the integration below is the design, not a current state:

- **Renode** (`simulation/renode/`): Provides STM32H743ZI and other MCU models. Used for
  peripheral-level verification and multi-node CAN bus demonstrations. ZARC-VHL would extend
  Renode from component-level tests to complete vehicle execution.
- **QEMU** (`simulation/providers/qemu/`): Provides ARM Cortex-A class processor models for
  higher-performance computing targets. ZARC-VHL would use QEMU for heterogeneous processor
  execution alongside Renode MCU models.
- **Vehicle simulation** (`simulation/vehicle/`): Contains communication protocol models,
  sensor/actuator definitions, and closed-loop scenario infrastructure. ZARC-VHL would
  integrate these into a coordinated virtual vehicle execution.

ZARC-VHL does not replace these components. The design is for it to orchestrate them into
a single coordinated virtual vehicle that would execute production firmware binaries; the
lab's own inventory marks binary-equivalent execution (CAP-003) `NOT ESTABLISHED`.

## Evidence Boundaries

The virtual lab is designed to replace hardware, not ZARC software. Any evidence collected
through ZARC-VHL would be subject to the same acceptance criteria as evidence from physical
hardware. The virtual laboratory would enable earlier and more frequent testing; it does
not lower the evidence standard.
