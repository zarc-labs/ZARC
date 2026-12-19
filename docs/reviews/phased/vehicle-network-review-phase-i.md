# Phase I — Vehicle Network Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-i/vehicle-network-20261212`
**Scope:** Virtual communication adapters (CAN, CAN FD, LIN, FlexRay, Ethernet), timing/arbitration/latency modelling, signal consistency — directive Phase 9

---

## 1. Executive Summary

The ZARC repository implements virtual communication adapters for multiple automotive network protocols through Renode peripheral models, simulation providers, and runtime bindings. The architecture defines transport abstraction (CMP-009) with binding-specific adapters for CAN/CAN FD (CMP-010) and Ethernet (CMP-011), plus FlexRay through SIL Kit integration.

**Key findings:**

- **CAN/CAN FD:** Three distinct assets, previously conflated into one. The native binding is at `src/runtime/core/bindings/canfd/`. The Renode-side asset is `simulation/renode/peripherals/canfd/`, with a peer at `simulation/renode/peripherals/canfd-peer/`; both are Zephyr native test applications (`project(zarc_canfd)`, `project(zarc_canfd_peer)`) driving Renode's built-in STM32H743 peripheral through the Zephyr CAN driver, the loopback fixture setting `CAN_MODE_LOOPBACK | CAN_MODE_FD` for a 64-byte roundtrip. Per `simulation/renode/peripherals/README.md` the loopback carries "no physical bit timing or multi-node FD claim" and the peer fixture has "no real-world bus connection". Separately, the virtual-lab model at `simulation/virtual-lab/models/peripherals/can.py` self-declares `MODEL_SCOPE = "behavioural-approximation, not protocol-conformant"` with `PROTOCOL_CONFORMANT = False`, does not model CAN 2.0A bus-off recovery, and uses error thresholds deliberately not equal to the CAN 2.0A values. This bullet previously cited `simulation/peripheral-models/canfd/` as a "full peripheral model implementation"; that path does not exist. A retraction recorded on 2026-12-19 went too far by withdrawing the peer-variant assertion with it — the peer fixture does exist, at `simulation/renode/peripherals/canfd-peer/`
- **FlexRay:** SIL Kit-based provider (`simulation/providers/flexray/`, `simulation/providers/silkit/`) for protocol-level FlexRay simulation
- **Ethernet:** Architecture defines SOME/IP, DDS, MQTT binding profiles (INT-026, CMP-011) — implementation is design-intent
- **I2C/I3C:** Register-level peripheral models for sensor bus emulation
- **SPI:** Multiple SPI variants (standard, MSPI native, QSPI) for memory and sensor interfaces
- **UART:** Runtime binding for byte-stream communication
- **TSN:** TAPRIO scheduling model with kernel-level verification workflow (`verify-tsn-taprio.yml`)
- **LIN:** Implemented at frame and schedule level, though not as a Renode peripheral model. `src/runtime/core/src/lin_schedule.c` is wired into the runtime build at `src/runtime/core/CMakeLists.txt:21` (header listed at `:76`) and exposes commander/responder roles, sleep/operational states, `ZARC_LIN_FRAMES 8`, `ZARC_LIN_ID_MAX 63` and `ZARC_LIN_DIAGNOSTIC_ID 60`, with a native test at `src/runtime/core/tests/test_lin_schedule.c`. On the engineering side `src/engineering/simulation/lin.py`, `lin_cluster.py`, `ldf.py` and `lin_peer_quality.py` (612 lines together) implement an in-process functional model documented by `simulation/providers/lin-reference.md` — "an engineering-side, in-process model, not an actual LIN driver or a new transport protocol" — and `simulation/providers/lin-cluster.md`. Python coverage is `tests/simulation/test_lin.py` and `tests/simulation/test_lin_bounds.py`. This bullet previously read "No explicit LIN peripheral model exists", which is a false negative: the absence is of a Renode peripheral model, not of LIN

---

## 2. Protocol Adapter Assessment

### 2.1 CAN/CAN FD

| Aspect | Implementation | Assessment |
|---|---|---|
| Renode-side fixture | `simulation/renode/peripherals/canfd/` | Zephyr native test app on the Renode STM32H743 model. This row previously cited `simulation/peripheral-models/canfd/` as a "register-level Renode peripheral"; that path does not exist and the fixture is application code driving Renode's built-in peripheral |
| Peer fixture | `simulation/renode/peripherals/canfd-peer/` | Two virtual ECUs on a local CAN hub, non-loopback, full 64-byte payload on both nodes — "no real-world bus connection". Previously cited as `simulation/peripheral-models/canfd-peer/` |
| Runtime binding | `src/runtime/core/bindings/canfd/` | C binding with typed contract interface |
| CI verification | `verify-canopen-virtual.yml`, `verify-canxl-virtual.yml` | CANopen and CAN XL virtual verification workflows |
| Frame mapping | INT-025 ICD plan | Planned — not yet detailed |
| Timing model | Bus arbitration, propagation delay | Not modelled at electrical level |

**CANopen verification** (`verify-canopen-virtual.yml`): Python-based virtual CAN bus test using `python-can` library. Tests CANopen-style NMT, SDO, and PDO flows against the engineering simulation layer.

**CAN XL verification** (`verify-canxl-virtual.yml`): Validates CAN XL frame handling with extended data lengths and segment support.

### 2.2 FlexRay

| Aspect | Implementation | Assessment |
|---|---|---|
| Provider | `simulation/providers/flexray/` | SIL Kit participant |
| SIL Kit integration | `simulation/providers/silkit/` | Protocol-level FlexRay bus |
| CI verification | `verify-flexray-silkit.yml` | FlexRay SIL Kit verification |
| Timing model | Static slot, dynamic slot, symbol window | Per FlexRay protocol specification |

### 2.3 Ethernet

| Aspect | Implementation | Assessment |
|---|---|---|
| Runtime binding | `src/runtime/core/bindings/` (commonapi) | Common API binding framework |
| SOME/IP | Design-intent (INT-026) | Not implemented |
| DDS | Design-intent (INT-026) | Not implemented |
| MQTT | Design-intent (INT-026) | Not implemented |
| DoIP | `feat/native-doip` branch | Diagnostic over IP — feature branch exists |
| TSN | `verify-tsn-taprio.yml` | TAPRIO scheduling verification with kernel namespaces |

### 2.4 Other Protocols

| Protocol | Model | Notes |
|---|---|---|
| I2C | `simulation/renode/peripherals/i2c/` | Zephyr native test app; stock board pin mapping against a Renode mock target at 0x42, firmware must match both bytes — "a declared mock, not a sensor model or bus electrical validation". Previously cited as `simulation/peripheral-models/i2c/`, which does not exist |
| I3C | `simulation/peripheral-models/i3c-qemu/` | QEMU-based I3C sensor bus |
| SPI | `simulation/renode/peripherals/spi/`, `simulation/peripheral-models/mspi-native/`, `simulation/peripheral-models/renode-qspi/` | Multiple variants. This row previously cited `simulation/peripheral-models/spi/`, which does not exist; `mspi-native/` and `renode-qspi/` were correctly rooted and keep theirs |
| UART | `src/runtime/core/bindings/uart/` | Runtime byte-stream binding |
| LIN | `src/runtime/core/src/lin_schedule.c`, `src/engineering/simulation/lin.py`, `lin_cluster.py`, `ldf.py` | Native schedule binding wired at `src/runtime/core/CMakeLists.txt:21` with `src/runtime/core/tests/test_lin_schedule.c`, plus an engineering-side in-process functional model and Python tests. This row previously read "Not present / No LIN peripheral model exists", a false negative |

---

## 3. Timing and Arbitration Assessment

### 3.1 CAN Timing
- Frame-level emulation (not bit-level electrical)
- No bus arbitration timing model (propagation delay, bit timing)
- CAN FD data rate switching is modelled at frame level

### 3.2 FlexRay Timing
- SIL Kit provides protocol-level timing (static/dynamic slots)
- Clock synchronization per FlexRay specification
- Bus guardian enforcement

### 3.3 TSN Timing
- TAPRIO qdisc model with scheduled entry gates
- Base time, gate schedule, clock ID configuration
- Kernel-level verification with private network namespace
- Per-queue scheduling with traffic class mapping

---

## 4. Signal Consistency Assessment

The architecture requires consistent signal timestamps, data types, units, and validity (directive Phase 9):

- **INT-017 (twin exchange):** Identified signals with units, quality, provenance, epoch, and validity
- **VSS mapping:** Stable identifiers with declared schema evolution (ZARC-ADOPT-019)
- **Provenance:** Attached to telemetry (ZARC-ADOPT-046)
- **Typed observations:** `simulation/typed-observation-native/` with generated observation types

**Assessment:** The signal consistency framework is architecturally defined (INT-017) and the typed observation system provides the structural foundation. Full implementation requires ICD-level detail.

---

## 5. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| I-001 | WARNING | This finding was wrong as written: "No LIN peripheral model" was recorded against a tree that does implement LIN at frame and schedule level | The residual gap is narrower than stated — a Renode *peripheral* model for LIN is still absent, while `src/runtime/core/src/lin_schedule.c` (wired at `src/runtime/core/CMakeLists.txt:21`, native test at `src/runtime/core/tests/test_lin_schedule.c`) and the engineering-side `src/engineering/simulation/lin.py`, `lin_cluster.py`, `ldf.py` already cover the schedule and frame layers. Assess whether a peripheral model is needed for those layers only |
| I-002 | WARNING | Ethernet middleware (SOME/IP, DDS, MQTT) is design-intent only | Prioritize INT-026 ICD development for service-oriented deployment profiles |
| I-003 | SUGGESTION | CAN timing lacks electrical-level accuracy | Add bit-timing and propagation delay models for timing correlation campaigns |
| I-004 | SUGGESTION | No DBC/ARXML import tooling | Add database import for signal definition and mapping validation |
| I-005 | NOTE | TSN TAPRIO verification is functional | Kernel-level TSN scheduling verification provides strong timing evidence |
| I-006 | SUGGESTION | Utilization and latency modelling absent | Add bus utilization calculation and latency analysis for network dimensioning |
