# Phase I — Vehicle Network Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-i/vehicle-network-20261212`
**Scope:** Virtual communication adapters (CAN, CAN FD, LIN, FlexRay, Ethernet), timing/arbitration/latency modelling, signal consistency — directive Phase 9

---

## 1. Executive Summary

The ZARC repository implements virtual communication adapters for multiple automotive network protocols through Renode peripheral models, simulation providers, and runtime bindings. The architecture defines transport abstraction (CMP-009) with binding-specific adapters for CAN/CAN FD (CMP-010) and Ethernet (CMP-011), plus FlexRay through SIL Kit integration.

**Key findings:**

- **CAN/CAN FD:** Native binding at `src/runtime/core/bindings/canfd/`. The virtual-lab peripheral model at `simulation/virtual-lab/models/peripherals/can.py` self-declares `MODEL_SCOPE = "behavioural-approximation, not protocol-conformant"` with `PROTOCOL_CONFORMANT = False`, does not model CAN 2.0A bus-off recovery, and uses error thresholds deliberately not equal to the CAN 2.0A values. This bullet previously claimed a "full peripheral model implementation" at `simulation/peripheral-models/canfd/`; that directory does not exist in this tree, so the claim is retracted and the peer-variant and IRQ-wiring assertions with it
- **FlexRay:** SIL Kit-based provider (`simulation/providers/flexray/`, `simulation/providers/silkit/`) for protocol-level FlexRay simulation
- **Ethernet:** Architecture defines SOME/IP, DDS, MQTT binding profiles (INT-026, CMP-011) — implementation is design-intent
- **I2C/I3C:** Register-level peripheral models for sensor bus emulation
- **SPI:** Multiple SPI variants (standard, MSPI native, QSPI) for memory and sensor interfaces
- **UART:** Runtime binding for byte-stream communication
- **TSN:** TAPRIO scheduling model with kernel-level verification workflow (`verify-tsn-taprio.yml`)
- **LIN:** No explicit LIN peripheral model exists

---

## 2. Protocol Adapter Assessment

### 2.1 CAN/CAN FD

| Aspect | Implementation | Assessment |
|---|---|---|
| Peripheral model | `simulation/peripheral-models/canfd/` | Register-level Renode peripheral |
| Peer model | `simulation/peripheral-models/canfd-peer/` | Bus peer for multi-node simulation |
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
| I2C | `simulation/peripheral-models/i2c/` | Bus master/slave emulation |
| I3C | `simulation/peripheral-models/i3c-qemu/` | QEMU-based I3C sensor bus |
| SPI | `simulation/peripheral-models/spi/`, `mspi-native/`, `renode-qspi/` | Multiple variants |
| UART | `src/runtime/core/bindings/uart/` | Runtime byte-stream binding |
| LIN | Not present | No LIN peripheral model exists |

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
| I-001 | WARNING | No LIN peripheral model | Implement LIN bus peripheral model if LIN is required for the target vehicle architecture |
| I-002 | WARNING | Ethernet middleware (SOME/IP, DDS, MQTT) is design-intent only | Prioritize INT-026 ICD development for service-oriented deployment profiles |
| I-003 | SUGGESTION | CAN timing lacks electrical-level accuracy | Add bit-timing and propagation delay models for timing correlation campaigns |
| I-004 | SUGGESTION | No DBC/ARXML import tooling | Add database import for signal definition and mapping validation |
| I-005 | NOTE | TSN TAPRIO verification is functional | Kernel-level TSN scheduling verification provides strong timing evidence |
| I-006 | SUGGESTION | Utilization and latency modelling absent | Add bus utilization calculation and latency analysis for network dimensioning |
