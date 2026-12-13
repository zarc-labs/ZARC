# P01 Virtual Vehicle Prototype - Implementation Status

**Date:** 2026-12-09
**Status:** Host-side implementation present; native acceptance NOT RUN
**Overall Completion:** Not stated as a percentage. `src/engineering/tooling/simulation/vhl_completion_dashboard.py` reports **0/12** VHL acceptance criteria met, and `simulation/virtual-lab/verification/p01_gate.py` returns `PASS_SCOPED`/`BLOCKED` only when retained CI evidence is present.

## Executive Summary

The P01 prototype exercises a 5-node virtual vehicle (1 Linux HPC + 4 embedded ECUs). Two layers
exist and must not be conflated:

- **Native firmware-in-the-loop** — real Zephyr ELFs and a real Buildroot Linux image booted in
  Renode and QEMU by the `sil` and `p01-hpc` CI jobs, with host-side oracles that reject
  unexpected output. This is genuine and it is narrow.
- **Host Python models** — sensor, actuator and vehicle-plant models in `models/` and
  `src/engineering/simulation/`. These never execute target instructions.

No scenario is accepted, no obligation is dispositioned, and no physical claim is made from either
layer. The full replacement position, the gap list and the remediation order are in
[docs/verification/vhl-physical-replacement-review.md](../../docs/verification/vhl-physical-replacement-review.md).

## 1. P01 Demonstration Scenarios (18/18 defined, 1 fully observed)

Scenario definitions exist and cite controlled obligations. `src/engineering/tooling/simulation/trace_vhl_verification.py`
validates that every cited identifier is in the controlled register, rejects any scenario that
declares itself `PASS`, and reports `verification_disposition: NOT RUN` for all 426 obligations.
Each step may carry an `observation` binding to a retained native artifact;
`scenarios/p01_scenario_runner.py` marks a step `NOT RUN` while that artifact is absent. Every
`pass_criteria` entry in the 18 definitions is the disposition `NOT RUN` rather than a boolean, and
`scenario-schema.json` restricts those values to `NOT RUN` / `OBSERVED` / `CONTRADICTED`, so a
definition states what must hold without asserting that it holds.

The `Observation` column below is measured, not declared: it is the recorder's `steps_bound` count
over the retained evidence of the last run whose three jobs all passed (`verify-renode` run
48257431978 at `94e0b3ffa70f94bb5d8bc482fd13b1732c792625`), where 36 of the 83 defined steps
resolve against a retained artifact.
One scenario, P01-S02, has every step observed that way; its `acceptance` and
`verification_disposition` are still `NOT RUN` because observing steps is not granting acceptance.

<!-- zarc-evidence-binding: verify-renode-48257431978 -->
**Where that evidence is retained:** RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE. The
artifacts the recorder read are hosted Actions artifacts of
`.github/workflows/verify-renode.yml` run 48257431978
(<https://github.com/zarc-labs/ZARC/actions/runs/48257431978>) at the revision above. None of
them is committed to this repository: no `build/` directory and no `.jsonl`, `.tsv`, `.mf4` or
`.dat` artifact is tracked under `simulation/`. The step counts in this document therefore
resolve to an externally retained run, not to an archived in-tree artifact digest, and they are
not reproducible from a clean checkout. `simulation/evidence-claims.json` records the binding and
`src/engineering/tooling/simulation/simulation_evidence_claims.py` fails if the run id or
revision binding is removed.

| Scenario | Name | Category | Definition | Observation |
|----------|------|----------|------------|-------------|
| P01-S01 | ECU boot and identity | FUNCTIONAL | Defined | 1/3 steps bound |
| P01-S02 | Headlight control | FUNCTIONAL | Defined | 4/4 steps bound |
| P01-S03 | Indicator lights | FUNCTIONAL | Defined | 2/3 steps bound |
| P01-S04 | Window position | FUNCTIONAL | Defined | 2/5 steps bound |
| P01-S05 | Window obstruction | FUNCTIONAL | Defined | 3/5 steps bound |
| P01-S06 | Temperature fan | FUNCTIONAL | Defined | 3/4 steps bound |
| P01-S07 | Battery power | FUNCTIONAL | Defined | 2/5 steps bound |
| P01-S08 | Sleep/wake | FUNCTIONAL | Defined | 0/5 steps bound |
| P01-S09 | CAN recovery | RECOVERY | Defined | 4/5 steps bound (PR #733) |
| P01-S10 | ECU restart | RECOVERY | Defined | 0/5 steps bound |
| P01-S11 | Sensor fault | FUNCTIONAL | Defined | 2/5 steps bound |
| P01-S12 | HPC communication | INTEGRATION | Defined | 3/5 steps bound |
| P01-S13 | Diagnostics | FUNCTIONAL | Defined | 1/4 steps bound |
| P01-S14 | Firmware update | FUNCTIONAL | Defined | 0/6 steps bound |
| P01-S15 | Resource monitoring | RESOURCE | Defined | 2/5 steps bound |
| P01-S16 | Visualization | INTEGRATION | Defined | 2/5 steps bound |
| P01-S17 | Configuration | FUNCTIONAL | Defined | 2/4 steps bound |
| P01-S18 | Verification | INTEGRATION | Defined | 3/5 steps bound |

**Definitions:** 18/18. **Scenarios with every step observed from retained evidence:** 1/18
(P01-S02); the other 17 keep at least one unbound step and are recorded `NOT RUN`. P01-S08,
P01-S10 and P01-S14 have no native counterpart at all: sleep/wake, watchdog reset and
update/rollback are not exercised by any firmware scenario.

## 2. Sensor Models (host models, not virtual hardware)

| Sensor Type | File | Position | Notes |
|-------------|------|----------|-------|
| Base Sensor | `sensors/base_sensor.py` | Candidate model | ADC arithmetic, fault injection, statistics; host-side only |
| Temperature | `sensors/temperature_sensor.py` | Candidate model | Thermal mass; no target-driver path |
| Voltage/Current | `sensors/electrical_sensors.py` | Candidate model | Rail arithmetic; no target-driver path |
| Position | `sensors/position_sensor.py` | Candidate model | Motion arithmetic; no target-driver path |

These modules have no unit tests and are not imported by the native scenario path. The ADC values
used by the admitted native thermal loop come from the Renode platform model
(`simulation/renode/nucleo_h743zi.repl` + `sysbus.adcM1S2 SetVoltage`), not from these files.

## 3. Actuator Models (host models, not virtual hardware)

| Actuator Type | File | Position | Notes |
|---------------|------|----------|-------|
| Base Actuator | `actuators/base_actuator.py` | Candidate model | PWM arithmetic and fault flags; host-side only |
| Lighting | `actuators/lighting_actuator.py` | Candidate model | Brightness arithmetic |
| Motor | `actuators/motor_actuator.py` | Candidate model | Position/speed arithmetic |
| Fan | `actuators/fan_actuator.py` | Candidate model | Airflow arithmetic |

The actuator observations that do count come from Renode LED testers on real GPIO pins driven by
firmware (`Assert LED State`, `Assert LED Is Blinking` in `simulation/renode/p01-network.robot`).

## 4. Scenario Evidence Recorder

| Component | File | Status | Behaviour |
|-----------|------|--------|-----------|
| P01 observation recorder | `scenarios/p01_scenario_runner.py` | Rewritten 2026-12-09 | Matches declared bindings against retained artifacts; `NOT RUN` when unbound or absent; never infers acceptance |
| Context trace gate | `src/engineering/tooling/simulation/trace_vhl_verification.py` | Active | Validates controlled identifiers, refuses self-declared `PASS` and boolean `pass_criteria` claims |
| Evidence gate | `verification/p01_gate.py` | Active | Authoritative selected-scope verdict from CI artifacts |
| Observation regression suite | `tests/test_vhl_observation.py` | Active | 13 cases over the recorder verdict paths |
| Orchestrator regression suite | `tests/test_vhl_orchestrator.py` | Active | Staging, boot and report claims of the host workflow |
| Integrity guard | `tests/test_vhl_integrity.py` | Active at this revision | Blocks the PR #723 fabrication tools by path and fails on verdict-shaped tokens in the lab, `tools/` and `tests/` trees |

## 5. CI Pipeline Status

### Latest `main` run (2026-12-09, run 48284743350)

| Job | Conclusion | Notes |
|-----|------------|-------|
| p01-host | success | Host regressions; `tests/test_vhl_observation.py`, `tests/test_vhl_orchestrator.py` and `tests/test_vhl_integrity.py` join the job at this revision |
| sil | success | Zephyr build + Renode four-ECU scenarios |
| p01-hpc | **failure** | Buildroot/ARM64 HPC leg; open defect |

The workflow therefore fails on `main` and criterion 12 cannot be met at this revision. Separately, criterion 12 is stated against the aggregate gate inventory in [docs/verification/integration-status.md](../../docs/verification/integration-status.md): 26 of its 27 gates have no workflow file in the tree and the remaining one is dispatched manually, so no revision currently produces push-triggered exact-`main` gate runs at all.

### CI Fixes Applied

1. Removed Ubuntu snapshot pinning (503/502 errors)
2. Pinned CMake to 3.27.7 (Zephyr 4.2.0 compatibility)
3. Updated Buildroot to 2025.11.3 (gnulib compilation fix)
4. Fixed Windows test compatibility (line endings, shell portability)
5. Made the physical-correlation path guard reject POSIX-style absolute paths on Windows hosts
6. Published `build/vhl-trace.json` as an artifact and recorded scenario observations from the retained
   evidence tree, so the scenario-context number is visible without granting any verdict

PR #723 (`feat/vhl-implementation`) is still open and carries the tooling that produced the earlier
fabricated claims: `IMPLEMENTATION_COMPLETE.md`, `scenarios/p01_scenario_executor.py`,
`tools/generate_evidence_package.py`, `tools/vhl_orchestrator_enhanced.py` and
`verification/protocol_validation_report.py`. `tests/test_vhl_integrity.py` fails `p01-host` if those
paths or their verdict tokens return. See
[docs/verification/vhl-physical-replacement-review.md](../../docs/verification/vhl-physical-replacement-review.md) §6.6.

## 6. VHL 12-Point Acceptance Checklist

Accepted means an admitted virtual model plus retained native evidence for the whole selected
scope. `src/engineering/tooling/simulation/vhl_completion_dashboard.py` reads the inventory and reports **0/12**; the table
below records the strongest true statement per criterion.

| # | Criterion | Accepted | Strongest current position |
|---|-----------|----------|---------------------------|
| 1 | Every P01 hardware component has an admitted virtual model | NO | `inventory/hardware.json`: A53 group `NOT ESTABLISHED`; only the STM32H743 candidate is exercised |
| 2 | Every selected ECU boots actual target binary | NO | `sil` boots four STM32H743 ELFs; the HPC leg fails |
| 3 | All selected ZARC software components integrated | NO | Native runtime subset; `inventory/capabilities.json` CAP-003 `NOT ESTABLISHED` |
| 4 | All selected networks connected and functional | NO | Emulator-internal CAN FD hub and Ethernet switch only; no external topology |
| 5 | All sensors/actuators interact through native drivers | NO | ADC/GPIO/PWM through the Renode platform model for one MCU family |
| 6 | Central HPC communicates with embedded ECUs | NO | Requires the failing `p01-hpc` evidence |
| 7 | Closed-loop scenarios execute without substitution | NO | Thermal loop closes in Renode for selected scenarios; 1/18 scenarios has every step observed, and an observed step is not an accepted scenario |
| 8 | Fault detection and recovery scenarios pass | NO | CAN-loss and hold/rearm are native; no fault channel exists for the host models |
| 9 | Virtual timing and resource criteria pass | NO | Logical quanta only; no wall-clock, WCET or time-synchronisation evidence |
| 10 | All applicable SRS dispositions traceable | NO | 426/426 obligations have a candidate link record, 420 of them naming candidate source; `trace.csv` records `NOT RUN` evidence for all 380 parent requirements, which is mapping rather than verification traceability |
| 11 | Live monitoring reports actual execution data | NO | SSE transport replays expected native lines; no live capture of unexpected behaviour |
| 12 | Exact-main CI passes with retained evidence | NO | `main` workflow fails in `p01-hpc`; no gate in the aggregate inventory triggers on a main push |

**Accepted score:** 0/12 (dashboard authority). **Selected-scope native evidence:** produced by the
`sil` job and consumed by `p01_gate.py` as `PASS_SCOPED` when retained.

## 7. Implementation Phases

| Phase | Deliverable | Status | Notes |
|-------|-------------|--------|-------|
| 1 | Target application composition | Native subset | Single STM32H743 ELF boots in Renode |
| 2 | Multi-ECU communication | Native subset | Two nodes exchange CAN FD |
| 3 | Complete embedded network | Native subset | Four nodes on two segments |
| 4 | Central HPC integration | **Blocked** | `p01-hpc` job fails on main |
| 5 | Sensor and actuator models | Host models only | Not admitted, untested, not wired to native paths |
| 6 | Vehicle plant integration | Host + selected native | Five-node plant exists as a scenario, 0 verdicts observed |
| 7 | Time coordination | Not established | Logical quanta; no real-time or synchronisation evidence |
| 8 | Lifecycle integration | Partial native | Hold/rearm/CAN-loss exist; reset, sleep and update do not |
| 9 | Engineering Studio | Host replay views | No live unexpected-behaviour capture |
| 10 | Automated verification | Gates exist | `p01_gate.py` requires retained evidence; scenario verdicts NOT RUN |
| 11 | Prototype acceptance | Not granted | 0/12 accepted |
| 12 | Physical transition | Not run | `p01_physical.py` returns `BLOCKED`; no board evidence |

## 8. File Inventory

### Scenarios (18 files)
```
simulation/virtual-lab/scenarios/
├── p01-s01-ecu-boot-identity.json
├── p01-s02-headlight-control.json
├── p01-s03-indicator-lights.json
├── p01-s04-window-position.json
├── p01-s05-window-obstruction.json
├── p01-s06-temperature-fan.json
├── p01-s07-battery-power.json
├── p01-s08-sleep-wake.json
├── p01-s09-can-recovery.json
├── p01-s10-ecu-restart.json
├── p01-s11-sensor-fault.json
├── p01-s12-hpc-communication.json
├── p01-s13-diagnostics.json
├── p01-s14-firmware-update.json
├── p01-s15-resource-monitoring.json
├── p01-s16-visualization.json
├── p01-s17-configuration.json
├── p01-s18-verification.json
└── p01_scenario_runner.py
```

### Sensor Models (5 files)
```
simulation/virtual-lab/models/sensors/
├── __init__.py
├── base_sensor.py
├── temperature_sensor.py
├── electrical_sensors.py
└── position_sensor.py
```

### Actuator Models (4 files)
```
simulation/virtual-lab/models/actuators/
├── __init__.py
├── base_actuator.py
├── lighting_actuator.py
├── motor_actuator.py
└── fan_actuator.py
```

## 9. Remaining Work

The staged plan lives in
[docs/verification/vhl-physical-replacement-review.md](../../docs/verification/vhl-physical-replacement-review.md)
§7. Short version:

### Blocking selected-scope evidence

1. **Repair the `p01-hpc` job** — diagnose the Buildroot/ARM64 leg, then let
   `verification/p01_gate.py` produce a retained `PASS_SCOPED` report on `main`.
2. **Publish scenario observations from CI** — run `scenarios/p01_scenario_runner.py` against the
   downloaded evidence directory and upload `build/p01-scenario-observations.json` and
   `build/vhl-trace.json` as artifacts.
3. **Bind the remaining steps** — P01-S01 step "query identity", P01-S08, P01-S10 and P01-S14 need
   firmware scenarios and markers before they can be observed at all.

### Blocking full replacement

4. **Model admission** — Cortex-M3/M4/R5-A53 equivalents, peripherals, and the networks listed in
   `inventory/hardware.json` that are still `NOT ESTABLISHED`.
5. **Time behaviour** — deterministic record-replay, and a separately scoped near-real-time mode.
   Nothing today is wall-clock bound.
6. **Live observation of unexpected behaviour** — the telemetry path currently aborts on
   non-matching output; capture-before-filter is required for monitoring to be evidence.
7. **Fault channel into the guest** — host fault flags do not reach firmware; only CAN disconnect,
   GPIO hold and ADC drive are native today.

### Not closeable in the lab

Physical board identity and measurement, EMC/environmental qualification, independent signed
acceptance, and every obligation scoped `P`. These stay open for their own verification methods.

## 10. Success Criteria

### P01 Prototype Acceptance

The P01 prototype is accepted only when each item below is independently admitted:

- [ ] `p01_gate.py` returns `PASS_SCOPED` for the exact `main` commit with retained artifacts
- [ ] Every P01 scenario yields an observed verdict from bound evidence, or is removed from scope
- [ ] `src/engineering/tooling/simulation/vhl_completion_dashboard.py` reports 12/12 from admitted inventory
- [ ] All `main` CI jobs pass and upload the evidence the gate consumes
- [ ] Independent reviewer disposition exists for each closed obligation
- [ ] Physical correlation and independent acceptance are recorded separately, never as lab output

### Current Gap to Acceptance

- Scenario verdicts observed from retained evidence: 1/18 scenarios fully observed, 36/83 steps observed
- Accepted VHL criteria: 0/12
- `main` CI: 2 of 3 jobs passing; workflow conclusion is failure

## 11. Next Steps

1. Diagnose and fix the `p01-hpc` Buildroot leg so the gate can run on `main`.
2. Add scenario-observation and trace artifacts to CI uploads.
3. Add native firmware scenarios for reset, sleep/wake and update/rollback, then bind their steps.
4. Record real execution evidence back into `inventory/` so the dashboard stops reading 0/12.
5. Keep Engineering Studio as a development aid until it can display captured unexpected output.

---

**Document Owner:** ZARC Engineering Team
**Last Updated:** 2026-12-09
**Next Review:** After p01-hpc job completion

### Native project integration increment

The [project build and provisional observation interface](native-project-execution.md) adds an operator-driven build path and a short-campaign observation transport. Actual native qualification and arbitrary editable topology mapping remain open.
