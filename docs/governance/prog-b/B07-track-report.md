# Programme B track B07 report — virtual hardware and ECU providers

- Branch: `prog-b/b07-virtual-hardware` (based on `origin/main` 8101c5bd)
- Ownership: [B07-ownership.json](B07-ownership.json)
- Date: 2026-12-16
- Host: Windows, no Renode / QEMU / SIL Kit / Zephyr SDK installed (and none
  installed by this track). All emulator-dependent checks are reported
  NOT RUN with the missing binary named.

## 1. Requirement audit

Controlled baseline `docs/requirements/5.0.0/requirements.csv` holds 380
requirements; all 380 `trace.csv` rows currently record `NOT RUN` evidence.
A keyword scan (renode|qemu|silkit|virtual|emulat|peripheral|processor|fault
model|orchestr|cosim|simulation provider) matched 12 requirements; the
curated B07 core set is the 16 IDs below.

| Requirement | Subject | B07 state after this track |
| --- | --- | --- |
| ZARC-ENG-010 | Provider fidelity/timing semantics | PARTLY PRE-EXISTING: `simulation/providers/README.md` fidelity table, `simulation/vehicle/coverage-matrix.json`, provider READMEs. Machine-readable per-provider fidelity register remains open. |
| ZARC-ENG-011 | Provider replacement without logic rewrite | IMPLEMENTED (software-only seam): `swap_provider` + provider-neutral steps in `simulation/virtual-lab/orchestration/lab_orchestration.py`, proven by `tests/test_b07_orchestration.py`. Real Renode/QEMU swap still NOT RUN. |
| ZARC-ENG-012 | Virtual-to-physical tolerances | MISSING / deferred: requires physical correlation runs; no in-tree asset defines tolerances. Recorded as open. |
| ZARC-ENG-013 | Co-simulation time responsibility | PARTIAL: orchestrator owns a fixed logical step grid; cross-participant synchronisation delegated to B04 lockstep providers (integration item below). |
| ZARC-ENG-014 | Standard test-bench interface | PRE-EXISTING (candidate): SIL Kit probes in `simulation/providers/silkit`, `runtime-qemu` grant protocol; admission open. |
| ZARC-ADOPT-047 | Deterministic scenario execution | PARTIAL: orchestration runs are deterministic on logical time (test-proven). Emulator-level determinism NOT RUN. |
| ZARC-ADOPT-050 | Benign fault cases per lifecycle phase | IMPLEMENTED (model-level): `fault_model_catalog.json` (12 cases across startup/normal/shutdown) + static validator + framework walkthrough tests. |
| ZARC-ADOPT-052 | Repeatable SIL/HIL orchestration | PARTIAL: software-only orchestration state machine implemented; HIL stays deferred per track mandate. |
| ZARC-TEC-010 | Independent provider admission | OPEN: provider labels in the orchestrator are routing names only; admission evidence requires real toolchain runs. |
| ZARC-VER-005 | Simulation limits / physical correlation | PRE-EXISTING: scope records (`model-scope.json`, provider READMEs, `evidence-claims.json`) state limits; correlation runs NOT RUN. |
| ZARC-VER-014 | FMI exposure | PRE-EXISTING (candidate): `simulation/vehicle/fmi-execution.md`, `tests/simulation/test_fmi_execution.py`. Not extended here. |
| ZARC-PL-023 | Virtual device provider contracts | PARTIAL: new `simulation/peripheral-models/inventory.json` records per-model contracts/status; application-facing contract admission remains open. |
| ZARC-PL-012 / ZARC-RT-001 | Zephyr native reference targets | PRE-EXISTING: `simulation/processor-profiles/**` (5 QEMU/native platforms), `simulation/virtual-lab/native-ecu/**`; all NOT RUN on this host. |
| ZARC-ADOPT-006 | Native peripheral interfaces | PRE-EXISTING: 10 candidate model dirs; inventory now pins their state. |
| ZARC-ASR-010 | Communication fault model | PARTIAL: catalog covers bus fault cases at model level; safety allocation analysis remains open (not a B07 deliverable). |
| ZARC-PL-014 | Lockstep configuration | B04-owned; integration item recorded below. |

## 2. Asset inventory (pre-existing)

| Area | Pre-existing state |
| --- | --- |
| Renode provider | `simulation/renode/**` (100 files: P01 plant/twin/lab, robot suites, repl, verification scripts). Emulator runs NOT RUN (no Renode 1.17.1 binary). Note: `simulation/providers/renode/` does not exist; Renode assets live under `simulation/renode/`. |
| QEMU providers | `simulation/providers/qemu/**`, `runtime-qemu/**` (grant/co-sim probes, guest/host C). Runs NOT RUN (no qemu-system-arm/binary). |
| SIL Kit | `simulation/providers/silkit/**` probe; FlexRay fixture is B05-owned. Runs NOT RUN (no SIL Kit 5.0.8). |
| Processor profiles | `simulation/processor-profiles/**`: Zephyr 4.2.0 fixture project for qemu_cortex_m3/r5/a53, qemu_riscv32/64; README pins toolchain and refusal rules. Twister NOT RUN. |
| Peripheral models | 10 candidate dirs (camera-link, environmental-sensor, i3c-qemu, io-fabric, mspi-native, native-media, renode-qspi, sensor-actuator, sensor-links, transaction-io). |
| Hardware validation | `simulation/hardware-validation/**`: catalog + runner + host parser tests. Native execution NOT RUN. |
| Vehicle | 94 markdown contracts, firmware fixtures, coverage matrix, reference campaigns. |
| Virtual lab | models (host arithmetic + behavioural CAN/GPIO stand-ins), 9 test modules, target-boot campaign, ECU inventory (6 PROPOSED instances). Orchestration was README-only before this track. |
| Evidence claims | `simulation/evidence-claims.json`: audited; schema binds claims to external CI runs or in-tree digests. No new claim type needed; NOT modified. |

## 3. Implemented by this track

1. `simulation/virtual-lab/orchestration/lab_orchestration.py` — deterministic,
   software-only multi-ECU orchestration state machine: ordered pipeline
   stages, per-ECU provider binding, provider-neutral scenario steps,
   `swap_provider` replacement seam (ZARC-ENG-011), lifecycle-phase fault hook
   (dependency-injected; never imports the model tree), BLOCKED-until-evidenced
   verdict, and a permanent emulation-distinction statement in every report.
2. `simulation/virtual-lab/orchestration/fault_model_catalog.json` — 12 approved
   benign virtual fault cases allocated across startup / normal / shutdown
   (ZARC-ADOPT-050), each with `physical_equivalence: false`.
3. `simulation/virtual-lab/orchestration/fault_model_catalog.py` — static
   catalog validator (schema, vocabulary, phase coverage, duplicate ids,
   benign-only, equivalence refusal).
4. `simulation/peripheral-models/inventory.json` — static per-model inventory
   pinning build system, execution targets, test rig and honest NOT_RUN state.
5. Tests: `tests/test_b07_orchestration.py`, `tests/test_b07_fault_models.py`,
   `tests/test_b07_peripheral_model_inventory.py`.
6. Updated `simulation/virtual-lab/models/model-scope.json` (fault module entry
   now declares its test importer and revised note) and
   `simulation/virtual-lab/orchestration/README.md` (status/limitations).

## 4. Test evidence (2026-12-16, this host)

Environment note: a stale `.pth` entry puts another checkout's `src` on
`sys.path`; all runs below used `PYTHONPATH=<worktree>/src` so the worktree's
own `engineering` package is imported. Without it, pre-existing failures
appear that are unrelated to this track (verified against the untouched tree).

- New B07 tests + `test_model_scope_gate` + `test_apache_policy` +
  `test_reuse_coverage`: 57 passed, 89 subtests passed.
- Full `python -m pytest tests -q` (complete run, 9 m 51 s): 2630 passed,
  2 failed, 134 skipped, 2637 subtests passed. The 2 failures are
  `tests/test_tooling_layout.py::test_inventory` and
  `::test_no_legacy_imports_or_script_references`; both reproduce on the
  untouched base commit 8101c5bd and concern legacy
  master-task-register bootstrap tool references (track A01 territory), not
  anything in this track's diff.

## 5. NOT RUN (missing binaries named)

- All Renode executions (Renode 1.17.1 absent): `simulation/renode/**` robot
  suites, `renode-qspi/qspi.robot`, P01 verification scripts.
- All QEMU executions (qemu-system-arm/binary absent): i3c-qemu run.py,
  twister qemu platforms in processor-profiles and io-fabric/transaction-io/
  camera-link/sensor-actuator, `providers/qemu` and `runtime-qemu` probes.
- All SIL Kit executions (SIL Kit 5.0.8 absent): silkit and flexray probes.
- native_sim / Zephyr builds (Zephyr SDK 0.17.2 and west workspace absent):
  mspi-native, native-media, processor-profiles, hardware-validation runner.
- Existing fixture-based parser/unit tests that need no emulator still pass
  (covered by the full-suite run).

## 6. Integration items

- B04 (lockstep/runtime-lockstep): cross-participant logical-time
  synchronisation for co-simulation (ZARC-ENG-013 full scope). The B07
  orchestrator advances only its own fixed step grid and records this as an
  explicit limitation; wiring coordinated grants from the lockstep providers
  into the orchestrator's step loop is the joint follow-up.
- B05 (flexray): the SIL Kit event-injection fixture can be bound as an
  orchestrator execution hook under the `silkit` provider label; fixture
  ownership stays with B05.
- A01/A05: no edits to the master task register, reconciliation reports,
  `docs/design/engineering-services/**` or `docs/verification/**`.
- Owner-level: provider admission (ZARC-TEC-010), virtual-to-physical
  tolerance definition (ZARC-ENG-012) and Linux-host emulator campaigns
  remain open for the coordinator.

## 7. Honesty statement

No emulation equals hardware behavior. Nothing in this track claims physical
behavior, timing fidelity, electrical characteristics, HIL results or
certification. All runs recorded here are host-side software checks on the
authoring host; emulator-dependent items are NOT RUN with the missing binary
named.