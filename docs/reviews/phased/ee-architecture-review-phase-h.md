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
- `simulation/renode/peripherals/adc-voltage/` — analog sensor interface. Zephyr native test app on the Renode STM32H743 model; compares exact 16-bit simulated counts, "not physical accuracy or calibration"
- `simulation/renode/peripherals/dac/` — analog actuator output. Zephyr native test app; "no physical voltage, duty cycle or reset timing is implied by any of these records"
- `simulation/renode/peripherals/gpio/` — digital I/O. Zephyr native test app; "no timing or electrical claim"
- `simulation/renode/peripherals/pwm-duty/` — PWM actuator control. Zephyr native test app; "attempts to measure 20 ms period / 50% duty against virtual time and model output. Does not establish physical timing"
- `simulation/virtual-lab/models/sensors/` — virtual lab sensor models
- `simulation/virtual-lab/models/actuators/` — virtual lab actuator models

The four entries above were corrected on 2026-12-19: they were cited at
`simulation/peripheral-models/<name>/`, which does not exist for any of them. The fixtures
live under `simulation/renode/peripherals/` and are Zephyr native test applications that
drive Renode's built-in STM32H743 peripherals, not peripheral models of their own — see
`simulation/renode/peripherals/README.md`, "Candidate feasibility only; acceptance NOT RUN".

### 3.3 Gateway Models
- CAN FD binding (CMP-010) with frame mapping and timeout rules
- Ethernet binding (CMP-011) with SOME/IP/DDS/MQTT profiles
- Host adapter (CMP-019) with broker/partition/VHAL mappings
- IO fabric peripheral model for custom routing

---

## 4. Communication Channel Modelling

| Channel | Model | Provider | Fidelity |
|---|---|---|---|
| CAN/CAN FD | `src/runtime/core/bindings/canfd/`, `simulation/renode/peripherals/canfd/`, `simulation/renode/peripherals/canfd-peer/`, `simulation/virtual-lab/models/peripherals/can.py` | Renode / native | Frame-level. The two Renode-side entries are Zephyr native test applications driving Renode's built-in STM32H743 peripheral: the loopback fixture verifies a 64-byte payload with "no physical bit timing or multi-node FD claim", the peer fixture has "no real-world bus connection". The virtual-lab model self-declares `MODEL_SCOPE = "behavioural-approximation, not protocol-conformant"` and `PROTOCOL_CONFORMANT = False`, so it is frame-level without protocol conformance. This row previously cited `simulation/peripheral-models/canfd/`, which does not exist |
| FlexRay | `simulation/providers/flexray/`, `silkit/` | SIL Kit | Protocol-level |
| Ethernet | SOME/IP, DDS, MQTT bindings | CMP-011 | Middleware-level |
| I2C/I3C | `simulation/renode/peripherals/i2c/`, `simulation/peripheral-models/i3c-qemu/` | Renode/QEMU | Declared mock. The I2C fixture uses the stock board pin mapping against a Renode mock target at 0x42 and the firmware must match both bytes — "a declared mock, not a sensor model or bus electrical validation". This row previously cited `simulation/peripheral-models/i2c/` and graded the result "Register-level"; the path does not exist and the grading was wrong for the fixture that does |
| SPI | `simulation/renode/peripherals/spi/`, `simulation/peripheral-models/mspi-native/` | Renode | Candidate model extension. The SPI1 fixture uses the real H7 register model at the address and IRQ in the pinned Zephyr DTS, registered to the existing SPI1 RCC alias, "with an explicit mock response, not a physical sensor or a proven chip-select or DMA implementation"; the pinned common STM32H7 model declares SPI4 and QSPI, not SPI1. This row previously cited `simulation/peripheral-models/spi/`, which does not exist |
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
