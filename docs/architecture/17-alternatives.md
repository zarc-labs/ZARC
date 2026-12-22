# ARC-017 - Architecture alternatives and decision

Status: draft. View: VIEW-009, VIEW-010.

## 1. Alternatives considered

**ALT-A - Contract-centric layered platform with native Zephyr core (selected).**
A small native real-time core owns lifecycle, contracts, manifests and evidence; profile services (update, diagnostics, security, safety supervision, host, AI, simulation) are optional; transports are bindings of contracts. ADRs 0001-0020 record the subordinate decisions.

**ALT-B - AUTOSAR-centric platform.**
Classic Platform BSW for MCU targets and Adaptive Platform for HPC, with ZARC providing only extensions and integration.

**ALT-C - Cloud-native SDV platform.**
Linux/SOAFEE-style containerised services on HPC nodes, with containers and orchestrators as the primary composition unit, MCU support through proxy ECUs.

**ALT-D - Hypervisor-first microkernel platform.**
QNX or equivalent hypervisor as the primary composition boundary; each function in its own VM or partition; ZARC services run as guests.

## 2. Decision gates

These are design-screening judgments, not executed conformance verdicts. A failing gate eliminates an alternative regardless of weighted score; partial or unverified capability requires a documented mitigation. The table compares the stated mandatory base configurations, not every possible product using those technologies.

| Gate | Requirement | ALT-A | ALT-B | ALT-C | ALT-D |
| --- | --- | --- | --- | --- | --- |
| G1 Core buildable/bootable on a single MCU with minimal feature set | ZARC-PRF-002 | Pass | Pass (Classic) | Fail | Fail |
| G2 Domain logic independent of RTOS and vendor APIs | ZARC-TEC-001 | Pass | Partial: BSW ties logic to RTE | Partial: container APIs become the dependency | Partial: hypervisor APIs become the dependency |
| G3 Contract semantics survive transport replacement | ZARC-CON-018, ZARC-ENG-011 | Pass | Partial | Partial | Partial |
| G4 Permissive/open licence for the core; no mandatory paid runtime | ZARC-TEC-002, ZARC-ADOPT-031 | Pass | Fail: specification and BSW licensing | Pass (Linux) but GPL obligations in core | Fail: commercial hypervisor |
| G5 Offline, pinned, reproducible build | ZARC-ADOPT-035, ZARC-TEC-011 | Pass | Partial | Partial: container registries and toolchains | Partial |
| G6 Independent evidence with replay | ZARC-VER-004, ZARC-ADOPT-047 | Pass | Partial | Partial | Partial |
| G7 Host presence never gates real-time core | ZARC-HOST-007, ZARC-SYS-001 | Pass | Pass | Fail: host carries core functions | Pass |
| G8 Update recovery with approved paths only | ZARC-TEC-004, ZARC-ASR-017 | Pass | Partial | Partial | Partial |

ALT-C and ALT-D are eliminated by G1/G4/G7. ALT-B is eliminated as the mandatory base by G4 and is weak on G2/G3; it remains an interop target, not the base.

## 3. Requirement-derived criteria and weights

Weights express how directly a criterion is anchored in active requirements. Weight 3 = scope-defining requirement family; 2 = strong cross-cutting requirement; 1 = quality preference. Scores 0-3 with written rationale; totals are indicative, not a substitute for the gates.

| # | Criterion | Anchor | Weight | ALT-A | ALT-B | ALT-C | ALT-D |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | MCU real-time fitness and footprint | ZARC-RT, ZARC-SYS-001 | 3 | 3 | 3 | 0 | 1 |
| C2 | Contract/transport separation | ZARC-CON-001..033 | 3 | 3 | 1 | 1 | 2 |
| C3 | Open licence and cost control | ZARC-TEC-002 | 3 | 3 | 0 | 2 | 0 |
| C4 | Offline reproducible toolchain | ZARC-TEC-011 | 2 | 3 | 2 | 1 | 2 |
| C5 | Evidence and replay support | ZARC-VER-004 | 3 | 3 | 2 | 2 | 2 |
| C6 | Profile composition without core growth | ZARC-PRF-001/002 | 3 | 3 | 2 | 2 | 2 |
| C7 | Host/SDV integration without gating | ZARC-HOST-007/012 | 2 | 3 | 2 | 1 | 3 |
| C8 | Update and recovery control | ZARC-ASR-006/017 | 2 | 3 | 2 | 2 | 2 |
| C9 | Safety artefact traceability | ZARC-SAF-001, ZARC-ADOPT-024 | 2 | 3 | 3 | 1 | 2 |
| C10 | Governance and long-term maintainability | ZARC-GOV-001/002 | 2 | 2 | 1 | 2 | 1 |
| C11 | Simulation/twin interoperability | ZARC-VER-014, ZARC-ADOPT-052 | 2 | 3 | 2 | 2 | 2 |
| C12 | AI boundary enforcement | ZARC-ADOPT-054 | 1 | 3 | 2 | 2 | 2 |

Weighted totals (sum of weight x score, maximum 84):

| Alternative | Total | Note |
| --- | --- | --- |
| ALT-A | 82 | Selected |
| ALT-B | 50 | Strong safety artefacts; licence and coupling costs |
| ALT-C | 41 | Strong SDV story; fails core MCU and gating gates |
| ALT-D | 47 | Strong isolation; commercial licence and footprint |

## 4. Decision

ALT-A is selected. The decisive factors are the gates, not the totals: ALT-A is the only candidate rated Pass on all eight design-screening gates. Actual conformance to those gates remains subject to verification. ALT-B remains the reference for interoperability semantics (RTE, diagnostic descriptions); ALT-C remains the reference for host-side cloud-native integration; ALT-D remains the reference for isolation mechanisms in HPC deployments. None of them is prohibited as a *provider* behind admitted boundaries (ZARC-TEC-010).

## 5. Sensitivity

If a future product requires certification credit inherited from a certified commercial RTOS or hypervisor, ALT-D becomes viable for that product. The architecture supports this because the execution provider is admitted behind contracts (ZARC-TEC-010) and the evidence model does not depend on the kernel identity. If a future product mandates AUTOSAR conformance, ALT-B's role expands to the host-side adaptive boundary while the MCU core remains ALT-A.

## 6. What this decision does not claim

- It does not claim ALT-A is cheaper than alternatives for every product; commercial validation is in ARC-026.
- It does not claim any alternative is technically defective; it claims the gates are not met.
- It does not claim the weighted totals are precise; they are an audit trail for a gate-driven decision.
