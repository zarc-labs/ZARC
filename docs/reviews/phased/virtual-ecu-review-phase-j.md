# Phase J — Virtual ECU and Software Integration Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-j/virtual-ecu-20261212`
**Scope:** Renode/QEMU/SIL Kit providers, lifecycle control, deterministic scheduling, simulation-time sync, campaign binding — directive Phase 10

---

## 1. Executive Summary

The ZARC repository implements a comprehensive virtual ECU infrastructure through Renode simulation, QEMU providers, SIL Kit co-simulation, and a virtual laboratory orchestration layer. The architecture (ARC-014) defines virtual execution as a first-class provider behind a stable contract, with simulated data marked at the boundary.

**Key findings:**

- **Renode 1.17.1** is the primary native reference simulator, pinned with SHA-256 digest in the Docker lab
- **QEMU** providers for ARM Cortex-M3 and RISC-V32 with firmware execution
- **SIL Kit 5.0.8** for FlexRay and co-simulation participants
- **Lockstep provider** for deterministic synchronized execution
- **Virtual lab** (`simulation/virtual-lab/`) provides orchestration, inventory, scenarios, topology, monitoring, target boot, verification, and visualization
- **Campaign binding** is strong: source commits (40-hex), tool SHA-256 digests, Zephyr pin (v4.2.0), SDK version (0.17.2), emulator binary identity
- **Deterministic execution** requires controlled time, recorded seed, event replay (ZARC-ADOPT-047)

---

## 2. Provider Inventory

| Provider | Version | Pin Method | Execution Mode | Coverage |
|---|---|---|---|---|
| Renode | 1.17.1 | SHA-256 digest in Dockerfile | Peripheral-level MCU simulation | GPIO, SPI, I2C, CAN FD, ADC, DAC, flash, watchdog, PWM |
| QEMU (ARM) | System | Binary in Docker image | Firmware emulation | Cortex-M3 firmware execution |
| QEMU (RISC-V) | System | Binary in Docker image | Firmware emulation | RISC-V32 firmware execution |
| SIL Kit | 5.0.8 | Version pin + SHA verification | Co-simulation participant | FlexRay protocol, distributed simulation |
| Lockstep | Internal | Source commit | Deterministic synchronized | Interval-granular synchronized execution (ten 50 ms grants advancing the Renode clock), **not** cycle-accurate |
| Native host | Host tools | Version pin in dependency files | Host-process execution | Engineering tooling, verification |

---

## 3. Lifecycle Control Assessment

### 3.1 Service Lifecycle (CMP-003)
States: `REGISTERED → RESOLVING → STARTING → READY → QUIESCING → STOPPED`, with `FAULTED` reachable from any active state.

- Activation requires dependency readiness and resource claims
- Failure releases initialized resources in reverse order
- Quiescence rejects new work outside permitted scope
- Resume revalidates dependencies; stopped services reinitialize
- Reset invalidates prior sessions

### 3.2 Virtual Lab Lifecycle
- `simulation/virtual-lab/orchestration/` — scenario orchestration
- `simulation/virtual-lab/target-boot/` — target boot sequence with firmware
- `simulation/virtual-lab/monitoring/` — runtime monitoring
- `simulation/virtual-lab/verification/` — post-run verification
- Docker entrypoint (`docker/entrypoint.sh`, 507 lines) implements step runner with logging, timing, and verdict recording

### 3.3 Gap Analysis
- **No interactive lifecycle:** No pause/resume/step capability during execution
- **No FMI/FMU co-simulation:** Architecture acknowledges as open item (ARC-014 §8)
- **No checkpointing:** Runs are batch-oriented; no mid-execution state save/restore
- **No distributed simulation interface:** SIL Kit provides basic co-simulation but no HLA/DSE-level distribution

---

## 4. Deterministic Scheduling Assessment

### 4.1 Time Model
- Monotonic counter with defined wrap (ZARC-RT-008)
- Synchronization status with uncertainty (ZARC-ADOPT-014)
- One declared logical time authority per run
- Seed, event order, and configuration recorded

### 4.2 Renode Determinism
- Renode provides deterministic execution given identical configuration
- Board/SoC revision, firmware digest, processor map, memory map, peripherals, model versions all recorded
- Initial conditions and fault model declared

### 4.3 Lockstep Determinism
- Interval-granular synchronized execution: a coordinated SIL Kit 5.0.8 participant owns the ten 50 ms grants and each grant calls the pinned Renode external-control client API to check the emulator clock and advance only that interval, per `simulation/providers/lockstep/README.md`. This bullet previously read "Cycle-accurate synchronized execution", which `docs/verification/vhl-physical-replacement-review.md` item 5 contradicts: no WCET tool, trace analyzer or cycle-accurate counter export exists, and `elapsed_cycles` is self-reported and unvalidated
- All participants complete declared step before acknowledging
- Clock/reset/epoch exposed per synchronization contract

---

## 5. Campaign Binding Assessment

| Binding Element | Implementation | Strength |
|---|---|---|
| Source commit | 40-hex SHA in evidence records | Strong |
| Tool digests | SHA-256 verification in Dockerfile | Strong |
| Zephyr pin | v4.2.0 tag with commit verification | Strong |
| SDK version | 0.17.2 with SHA-256 | Strong |
| Renode version | 1.17.1 with SHA-256 | Strong |
| Firmware identity | Recorded in virtual lab inventory | Strong |
| Configuration digest | Included in evidence packages (INT-008) | Strong |

---

## 6. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| J-001 | WARNING | No FMI 3.0 co-simulation interface | Implement FMI wrapper for external solver integration |
| J-002 | WARNING | No interactive lifecycle (pause/resume/step) | Design interactive lifecycle API for debugging and steering |
| J-003 | SUGGESTION | No checkpointing mechanism | Implement state save/restore for long-running simulations |
| J-004 | SUGGESTION | No distributed simulation interface beyond SIL Kit | Evaluate HLA/DDS-based distribution for multi-node scenarios |
| J-005 | NOTE | Campaign binding is strong | Source commit, tool digest, firmware identity all verified |
| J-006 | NOTE | Determinism model is architecturally sound | Seed recording, time authority, and configuration identity are well-defined |
