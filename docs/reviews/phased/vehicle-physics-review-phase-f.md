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
| ADC voltage | `simulation/renode/peripherals/adc-voltage/` | Zephyr native test app on the Renode STM32H743 model | Supplies 0, 1.65 and 3.3 V to the pinned model's channel 15 and compares exact 16-bit simulated counts — "not physical accuracy or calibration" |
| CAN FD | `simulation/renode/peripherals/canfd/` | Zephyr native test app on the Renode STM32H743 model | "native CAN FD loopback verifies a 64-byte payload; no physical bit timing or multi-node FD claim" |
| CAN FD peer | `simulation/renode/peripherals/canfd-peer/` | Zephyr native test app on the Renode STM32H743 model | Two virtual ECUs on a local CAN hub, non-loopback, full 64-byte payload on both nodes — "no real-world bus connection" |
| DAC | `simulation/renode/peripherals/dac/` | Zephyr native test app on the Renode STM32H743 model | Appends one UART-asserted observation row per record; "no physical voltage … is implied by any of these records" |
| Flash | `simulation/renode/peripherals/flash/` | Zephyr native test app on the Renode STM32H743 model | Erase/write/read/erase on the dedicated storage partition — "not a wear/endurance or retention test" |
| GPIO | `simulation/renode/peripherals/gpio/` | Zephyr native test app on the Renode STM32H743 model | Independently observed LED changes and ordered UART records — "no timing or electrical claim" |
| I2C | `simulation/renode/peripherals/i2c/` | Zephyr native test app on the Renode STM32H743 model | Stock board pin mapping against a Renode mock target at 0x42 — "a declared mock, not a sensor model or bus electrical validation" |
| I3C | `simulation/peripheral-models/i3c-qemu/` | QEMU peripheral | I3C sensor bus |
| IO fabric | `simulation/peripheral-models/io-fabric/` | Renode peripheral | I/O routing fabric |
| MSPI native | `simulation/peripheral-models/mspi-native/` | Renode peripheral | SPI master native binding |
| Native media | `simulation/peripheral-models/native-media/` | Renode peripheral | Host media passthrough |
| QSPI (Renode) | `simulation/peripheral-models/renode-qspi/` | Renode peripheral | Quad-SPI flash controller |
| Sensor/actuator | `simulation/peripheral-models/sensor-actuator/` | Renode peripheral | Generic sensor and actuator |
| Sensor links | `simulation/peripheral-models/sensor-links/` | Configuration | Sensor connection definitions |
| SPI | `simulation/renode/peripherals/spi/` | Zephyr native test app on the Renode STM32H743 model | SPI1 extension against the real H7 register model at the pinned DTS address and IRQ, with an explicit mock response — "not a physical sensor or a proven chip-select or DMA implementation"; the pinned common STM32H7 model declares SPI4 and QSPI, not SPI1 |
| Watchdog | `simulation/renode/peripherals/watchdog/` | Zephyr native test app on the Renode STM32H743 model | Prints the feed sequence, stops feeding, boots again — "no physical reset time" |

The nine rows above this note were corrected on 2026-12-19: they cited
`simulation/peripheral-models/<name>/`, which does not exist for any of them. The
fixtures live under `simulation/renode/peripherals/`, and the rows the note does not
cover (I3C, IO fabric, MSPI native, native media, QSPI, sensor/actuator, sensor links)
are correctly rooted at `simulation/peripheral-models/` and were left as written.
`simulation/renode/peripherals/README.md` states the class plainly: "The images are
separate native test applications, not a single integrated ZARC product", each image
targets Zephyr v4.2.0 `nucleo_h743zi` and "run on the Renode v1.17.1 STM32H743 model
with explicit board pin mapping", and "Candidate feasibility only; acceptance NOT RUN."
Every fixture carries `CMakeLists.txt`, `prj.conf` and `src/main.c`; the CAN FD fixture's
`src/main.c` selects `DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus))` and puts the device in
`CAN_MODE_LOOPBACK | CAN_MODE_FD`, so it drives Renode's built-in peripheral through the
Zephyr CAN driver rather than registering a peripheral of its own.

### 2.2 Model Quality

This section previously described one uniform pattern — "C source implementing Renode
peripheral registration", "Register-level access emulation", "IRQ signal wiring",
"Platform description integration" — and concluded that "Models are register-accurate for
the emulated hardware". Neither survives measurement. All nine fixtures are Zephyr
applications: each `CMakeLists.txt` declares `project(zarc_*)` and
`target_sources(app PRIVATE src/main.c)`. Eight bind a Zephyr driver header (`adc.h`,
`can.h` in the CAN FD and peer fixtures, `dac.h`, `gpio.h`, `i2c.h`, `spi.h`,
`watchdog.h`); `flash` binds `<zephyr/storage/flash_map.h>` instead. The CAN FD fixture
binds its device with `DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus))` and sets
`CAN_MODE_LOOPBACK | CAN_MODE_FD`, so it drives Renode's built-in STM32H743 peripheral
through the Zephyr driver API rather than registering a peripheral of its own.

Register-level fidelity is claimed for one fixture, the SPI1 extension, and even
there `simulation/renode/peripherals/README.md` calls it "a candidate model extension,
with an explicit mock response, not a physical sensor or a proven chip-select or DMA
implementation". The I2C fixture is "a declared mock, not a sensor model or bus electrical
validation".

**Assessment:** The fixtures exercise Renode's built-in peripheral models from Zephyr
application code. They do not model physical phenomena (electrical characteristics, timing
jitter, thermal effects), and the README states per fixture that no physical voltage, duty
cycle or reset timing is implied by the retained records, that CAN FD carries "no physical
bit timing or multi-node FD claim", and that ADC compares simulated counts, "not physical
accuracy or calibration". The README closes with "Every new test is pending CI" and "All
new checks are unverified until their actual CI results pass", so this remains appropriate
for firmware validation in principle but is not evidence of physical correlation, and not
yet of firmware validation as retained evidence.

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
