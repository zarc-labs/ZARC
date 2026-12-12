# ARC-007 - Hardware and platform architecture

Status: draft. The architecture specifies platform classes and constraints, not a bill of materials for a vehicle programme.

## 1. Reference platform classes

| Class | Characteristics | Required capabilities | Relevant requirements |
| --- | --- | --- | --- |
| Automotive MCU (single core or lockstep) | Cortex-M/R class, MPU, flash/RAM budgets, CAN/CAN FD, Ethernet optional | native Zephyr, MPU, watchdog, time base | ZARC-ADOPT-001, ZARC-PL-012/014, ZARC-RT-001 |
| Resource-constrained MCU | limited flash/RAM, peripheral subset | minimal Core profile, explicit budgets | ZARC-ADOPT-001, ZARC-ADOPT-053 |
| Heterogeneous SoC | real-time cores plus DSP/NPU/GPU | accelerator contracts and admission | ZARC-RT-029, ZARC-PL-018, ZARC-ADOPT-023 |
| Zonal controller | multi-bus gateway, wake/power management | CAN/Ethernet bindings, zonal budgets | ZARC-NET-004/007, ZARC-SYS-014, ZARC-ENG-038 |
| HPC/hypervisor host | application SoC with guests | broker, VHAL/SOME/IP mappings | ZARC-HOST-001..015 |
| SIL/HIL host | development workstation or HIL rack | fixture control, simulated time | ZARC-VER-014, ZARC-ADOPT-052 |

The reference kit (CMP-030) covers electrical constraints, transceiver selection, power integrity, environmental limits and board revisions for the selected class (ZARC-ADOPT-004, ZARC-ADOPT-010). It does not select a production ECU.

Heterogeneous compute is a deployment class, not a performance claim. P-ACCEL admits CPU, GPU, NPU and DSP work under declared memory, time and energy budgets; a non-AI job remains an ordinary contracted workload, while an AI-producing job additionally selects P-AI. Silicon runtimes and drivers remain external dependencies (ZARC-SYS-009, ZARC-RT-029, ZARC-PL-018).

## 2. Hardware architecture constraints

- Voltage/current domains: 12 V and 48 V classes, smart switches and current-sense feedback are declared per board; measurements carry quality and validity (ZARC-ADOPT-004/007).
- Peripherals: GPIO, ADC, PWM, SPI, I2C, UART, capture, SENT/PSI5 only through supported native interfaces (ZARC-ADOPT-006); exclusive ownership is enforced (ZARC-CON-017).
- Memory: TCM, cacheability, executable regions, MPU/MMU and DMA protection capabilities declared per target; admission rejects unsupported configurations (ZARC-PL-013/019).
- Lockstep/split-lock: explicitly configured and reconciled with vendor assumptions (ZARC-PL-014).
- Silicon lifecycle: errata, stepping, board revision and substitutions tracked (ZARC-ADOPT-010).
- Time: synchronized time with uncertainty and loss-of-sync state (ZARC-ADOPT-014); TSN-capable Ethernet where selected (ZARC-ADOPT-015).

## 3. Isolation architecture

| Mechanism | Purpose | Evidence |
| --- | --- | --- |
| MPU/MMU regions | memory isolation between services and partitions | configuration + negative tests |
| Privilege separation | unprivileged application code, privileged services | target declaration and tests |
| DMA protection | prevent unauthorized memory writes | MPU/DMA configuration, fault injection |
| Core reservation | protect real-time partition from bulk work | timing measurements |
| Hypervisor partitioning (P-HPC) | isolation between guests | substantiated resource assignment (ZARC-HOST-011) |
| Watchdogs | detect loss of progress | watchdog service tests |

Isolation claims are only as strong as the evidence for the exact target. The architecture does not assume that a vendor's isolation feature is effective without configuration and test evidence.

## 4. Board support and target admission

A target is admitted only if it has a maintained or explicitly owned Zephyr port, an authorized SDK, a supported toolchain and declared capabilities (ZARC-PL-012). Unsupported capabilities are stated, not hidden (ZARC-PL-007). Lockstep, cache and memory configuration are part of the immutable manifest (ZARC-PL-001).

## 5. Power and wake behaviour

- Wake sources, sleep modes and wake reasons are allocated and reported (ZARC-ADOPT-008).
- Power-domain sequencing declares dependencies, inrush constraints, feedback validity and fallback (ZARC-SVC-023).
- Power management preserves allocated deadlines, time quality and peripheral availability (ZARC-RT-021).
- Power-loss notification triggers only product-allocated bounded shutdown or persistence (ZARC-SVC-027).

## 6. Manufacturing and service interfaces

Factory provisioning and end-of-line records bind unit identity, configuration and verification results (ZARC-ADOPT-009). Service tooling provides authorised read-only inventory, diagnostic history and approved maintenance transitions with provenance (ZARC-ADOPT-077). Repair and bodybuilder access follows product-allocated rights and safety boundaries (ZARC-TEC-007/008).

The P-MANUFACTURING profile in ARC-030 covers identity and key provisioning, manifest binding, configuration-lock verification and the end-of-line evidence record. It does not integrate MES, line controllers or plant IT; those systems consume the exposed interface under product ownership. Secret material is never written to the provisioning record.

## 7. Explicit non-claims

- No specific board is qualified by this document.
- No environmental, EMC or functional-safety qualification is asserted.
- No pinout or schematic is fixed here; the reference kit will provide it under configuration control at detailed design.

## 8. Views

`views/VIEW-009-hardware.mmd` shows the platform classes, isolation mechanisms and interfaces. `views/VIEW-008-deployment.mmd` shows deployment topologies. `views/VIEW-023-zonal-hpc-topology.mmd` shows central, zonal and HPC placement together with the external fleet handoff boundary.

## CR-014 owner direction

The [UART ownership direction](../../governance/cr-014-uart-ownership-direction.json) records the approved exclusive-owner and configurable-provider strategy. Single-UART multiplexing is a candidate only where logical console separation, a single native API and owner, allocated isolation and timing are demonstrable. An unresolved target configuration is not an exception to CON-017 or RT-011. Existing physical qualification and review remain required.
