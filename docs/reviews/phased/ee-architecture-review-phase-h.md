# Phase H — E/E Architecture Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-h/ee-architecture-20261212`
**Scope:** Machine-readable vehicle E/E architecture, distributed/domain/centralized/zonal topologies, ECU/sensor/actuator modelling, communication channels, validation — directive Phase 8

---

## 1. Executive Summary

The ZARC architecture defines a comprehensive E/E architecture through 30 components, 28 interfaces, 9 deployment classes, and multiple network binding options. The architecture supports distributed, domain-based, centralized, zonal, and HPC topologies through deployment profiles (ARC-030). The machine-readable foundation exists in the form of architecture traceability CSVs, interface inventory CSVs, component CSVs, and JSON Schema contracts.

**Key findings:**

- **9 deployment classes** defined: single MCU, resource-constrained MCU, heterogeneous SoC, zonal/hybrid, HPC+hypervisor, service-oriented vehicle, SIL/virtual, HIL, offline engineering host
- **30 components** with explicit requirement allocation and dependency rules
- **28 interfaces** with provider/consumer assignments and ICD plan
- **Network bindings** include CAN/CAN FD (INT-025, CMP-010), Ethernet/SOME/IP (INT-026, CMP-011), FlexRay (SIL Kit provider), UART, host link
- **Machine-readable artifacts:** `components.csv`, `interfaces.csv`, `capabilities.csv`, `traceability/requirements-traceability.csv`, JSON Schema registry
- **Virtual lab** models the E/E topology with inventory, topology definitions, and scenario orchestration

---

## 2. Topology Support Assessment

### 2.1 Distributed Architecture
- Single MCU deployment with Zephyr image + board support + reference kit
- 10 ms class timing, 20% headroom requirement (ZARC-ADOPT-053)
- Peripheral models emulate distributed sensors/actuators

### 2.2 Domain-Based Architecture
- Heterogeneous SoC deployment: real-time domain plus accelerators/DSP/NPU
- Accelerator contracts and admission (ZARC-RT-029, ZARC-PL-018)
- Domain-specific peripheral profiles

### 2.3 Centralized/Zonal Architecture
- Zonal/hybrid deployment: multiple controllers and gateway bindings
- End-to-end budgets (ZARC-ENG-038), zonal traffic classes (ZARC-NET-007)
- Gateway binding components (CMP-010, CMP-011)

### 2.4 HPC + Hypervisor
- HPC deployment: ZARC services in guest partitions
- Broker-mediated host link (ZARC-HOST-011), substantiated isolation
- AAOS has no real-time authority (ZARC-HOST-012)

---

## 3. ECU/Sensor/Actuator/Gateway Modelling

### 3.1 ECU Models
- Runtime core (`src/runtime/core/`) represents the ECU software platform
- Zephyr-based with board support, pinmux, clocks, power, MPU/MMU
- 14 Zephyr test configurations validate specific requirements

### 3.2 Sensor/Actuator Models
- `simulation/peripheral-models/sensor-actuator/` — generic sensor and actuator peripheral
- `simulation/peripheral-models/adc-voltage/` — analog sensor interface
- `simulation/peripheral-models/dac/` — analog actuator output
- `simulation/peripheral-models/gpio/` — digital I/O
- `simulation/peripheral-models/pwm-duty/` — PWM actuator control
- `simulation/virtual-lab/models/sensors/` — virtual lab sensor models
- `simulation/virtual-lab/models/actuators/` — virtual lab actuator models

### 3.3 Gateway Models
- CAN FD binding (CMP-010) with frame mapping and timeout rules
- Ethernet binding (CMP-011) with SOME/IP/DDS/MQTT profiles
- Host adapter (CMP-019) with broker/partition/VHAL mappings
- IO fabric peripheral model for custom routing

---

## 4. Communication Channel Modelling

| Channel | Model | Provider | Fidelity |
|---|---|---|---|
| CAN/CAN FD | `src/runtime/core/bindings/canfd/`, `simulation/virtual-lab/models/peripherals/can.py` | Renode / native | Frame-level. The virtual-lab model self-declares `MODEL_SCOPE = "behavioural-approximation, not protocol-conformant"` and `PROTOCOL_CONFORMANT = False`, so this is frame-level without protocol conformance |
| FlexRay | `simulation/providers/flexray/`, `silkit/` | SIL Kit | Protocol-level |
| Ethernet | SOME/IP, DDS, MQTT bindings | CMP-011 | Middleware-level |
| I2C/I3C | `simulation/renode/peripherals/i2c/`, `simulation/peripheral-models/i3c-qemu/` | Renode/QEMU | Register-level. The I2C path previously cited here, `simulation/peripheral-models/i2c/`, does not exist; the model lives under `simulation/renode/peripherals/` |
| SPI | `simulation/peripheral-models/spi/`, `mspi-native/` | Renode | Register-level |
| UART | `src/runtime/core/bindings/uart/` | Runtime | Byte-stream |
| Host link | `src/runtime/core/bindings/native-app/` | Runtime | Broker-mediated |

---

## 5. Validation and Compatibility Checks

The architecture validator (`verify_architecture.py`) checks:
- Structure and schema compliance
- Identifier uniqueness
- Allocation completeness (requirement → component → capability)
- Bidirectional trace
- Interface consistency (provider/consumer, INT uniqueness)
- Document links and ADR references
- Version consistency and requirement-artifact hashes

**Gaps:**
- No electrical equivalence validation (software-defined connections do not establish electrical equivalence — ARC-014 §9)
- No automated connection compatibility checking (voltage, current, protocol version)
- No message routing validation across zonal topologies

---

## 6. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| H-001 | WARNING | No machine-readable E/E topology model (only component/interface CSVs) | Create a machine-readable topology model (JSON/YAML) with ECU instances, connections, and constraints |
| H-002 | WARNING | No electrical validation | Add voltage/current/protocol compatibility checking for connection validation |
| H-003 | SUGGESTION | No message routing validation | Implement routing table validation for zonal/domain topologies |
| H-004 | SUGGESTION | Wiring model is implicit | Add explicit wiring model to virtual lab topology definitions |
| H-005 | NOTE | Architecture supports all major topologies | Deployment profile catalogue (ARC-030) provides good coverage |
