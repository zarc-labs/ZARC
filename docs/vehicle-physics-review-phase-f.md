# Phase F — Vehicle Physics and Dynamics Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-f/vehicle-physics-20261212`
**Scope:** Simulation models, vehicle dynamics, peripheral models, processor profiles, physical correlation — directive Phase 6

---

## 1. Executive Summary

The ZARC repository contains a substantial simulation infrastructure with 494 files across peripheral models, processor profiles, simulation providers, Renode peripherals, vehicle models, and a virtual laboratory. The simulation architecture follows the design in ARC-014: virtual execution is a provider behind a stable contract, with simulated data marked at the boundary and fidelity as a declared property.

**Key findings:**

- **13 peripheral model types** implemented as Renode peripherals (ADC, CAN FD, DAC, flash, GPIO, I2C, I3C, IO fabric, MSPI, native media, QSPI, sensor/actuator, SPI, watchdog) — each with C source and Renode registration
- **15 Renode peripheral variants** including peer configurations (CAN FD peer, integrated peripherals)
- **Vehicle simulation** includes firmware, ROS service bridge, and vehicle plant models
- **Virtual lab** provides orchestration, inventory, scenarios, topology, monitoring, target boot, and verification
- **Provider system** supports FlexRay (SIL Kit), QEMU, lockstep, and SIL Kit backends
- **No explicit vehicle dynamics models** (mass, tire forces, suspension kinematics) exist in the current codebase — vehicle simulation focuses on E/E architecture validation, not physical dynamics

---

## 2. Peripheral Model Assessment

### 2.1 Model Inventory

| Model | Path | Type | Fidelity |
|---|---|---|---|
| ADC voltage | `simulation/peripheral-models/adc-voltage/` | Renode peripheral | Register-level analog-to-digital |
| CAN FD | `simulation/peripheral-models/canfd/` | Renode peripheral | Frame-level CAN with FD support |
| CAN FD peer | `simulation/peripheral-models/canfd-peer/` | Renode peripheral | Peer endpoint for CAN FD bus |
| DAC | `simulation/peripheral-models/dac/` | Renode peripheral | Digital-to-analog output |
| Flash | `simulation/peripheral-models/flash/` | Renode peripheral | Flash memory emulation |
| GPIO | `simulation/peripheral-models/gpio/` | Renode peripheral | General-purpose I/O pins |
| I2C | `simulation/peripheral-models/i2c/` | Renode peripheral | I2C bus master/slave |
| I3C | `simulation/peripheral-models/i3c-qemu/` | QEMU peripheral | I3C sensor bus |
| IO fabric | `simulation/peripheral-models/io-fabric/` | Renode peripheral | I/O routing fabric |
| MSPI native | `simulation/peripheral-models/mspi-native/` | Renode peripheral | SPI master native binding |
| Native media | `simulation/peripheral-models/native-media/` | Renode peripheral | Host media passthrough |
| QSPI (Renode) | `simulation/peripheral-models/renode-qspi/` | Renode peripheral | Quad-SPI flash controller |
| Sensor/actuator | `simulation/peripheral-models/sensor-actuator/` | Renode peripheral | Generic sensor and actuator |
| Sensor links | `simulation/peripheral-models/sensor-links/` | Configuration | Sensor connection definitions |
| SPI | `simulation/peripheral-models/spi/` | Renode peripheral | SPI bus |
| Watchdog | `simulation/peripheral-models/watchdog/` | Renode peripheral | Watchdog timer |

### 2.2 Model Quality

Each peripheral model follows a consistent pattern:
- C source implementing Renode peripheral registration
- Register-level access emulation
- IRQ signal wiring
- Platform description integration

**Assessment:** Models are register-accurate for the emulated hardware. They do not model physical phenomena (electrical characteristics, timing jitter, thermal effects). This is appropriate for firmware validation but not for physical correlation.

---

## 3. Vehicle Simulation Assessment

### 3.1 Vehicle Firmware
- `simulation/vehicle/firmware/` — Vehicle-level firmware running on simulated MCU
- Exercises peripheral models through application-layer scenarios

### 3.2 ROS Service Bridge
- `simulation/vehicle/ros-service/` — ROS 2 service bridge for vehicle micro-services
- `zarc_micro_service_peer` and `zarc_service_fixture_interfaces` provide fixture control
- Enables HIL/SIL testing with ROS-based tooling

### 3.3 Vehicle Plant Models
- `simulation/virtual-lab/models/vehicle-plant/` — Vehicle plant model for virtual lab
- Models actuators, peripherals, processors, sensors
- Provides the simulated physical environment for firmware execution

---

## 4. Physical Dynamics Gap Analysis

The directive Phase 6 scope includes vehicle mechanics models (mass, dynamics, tire forces, powertrain). The current ZARC codebase does **not** contain:

- Explicit mass/spring/damper vehicle dynamics models
- Tire force models (Pacejka, brush, physical)
- Powertrain models (EV, ICE, hybrid)
- Suspension kinematics or compliance models
- Longitudinal/lateral/vertical dynamics solvers

**Rationale:** ZARC's simulation focus is E/E architecture validation (firmware correctness, contract verification, peripheral emulation), not vehicle physical dynamics. The architecture (ARC-014) explicitly scopes simulation as "virtual execution as a provider" for firmware and contract validation. Physical dynamics models would be an additional fidelity layer for correlation campaigns.

---

## 5. Numerical Correctness Assessment

### 5.1 Dimensional Consistency
- Peripheral models operate on register values and bit fields — no physical units
- TSN models (gate schedule, base time) use nanosecond clock domains
- Virtual lab observations carry units and provenance (INT-017)

### 5.2 Stability and Convergence
- Not applicable to current peripheral models (discrete event emulation, not continuous solvers)
- Virtual lab orchestration uses deterministic scenario execution (ZARC-ADOPT-047)

---

## 6. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| F-001 | WARNING | No vehicle dynamics models exist | If physical correlation is required, implement mass/spring/tire models as virtual lab plant extensions |
| F-002 | SUGGESTION | Peripheral models lack physical timing | Add timing jitter and electrical characteristic models for correlation campaigns |
| F-003 | SUGGESTION | No powertrain models | Implement EV/ICE/hybrid powertrain models if energy-aware simulation is needed |
| F-004 | NOTE | Simulation focus is E/E validation, not physical dynamics | This is architecturally correct per ARC-014; physical models are optional fidelity extensions |
| F-005 | SUGGESTION | No FMI co-simulation interface | Implement FMI 3.0 wrapper for external solver integration (ARC-014 §8 open item) |
