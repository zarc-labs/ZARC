# Phase L — Standards and Interoperability Applicability Matrix (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-l/standards-20261212`
**Scope:** Standards applicability matrix — ISO 26262, ISO 21434, AUTOSAR, ASAM, SAE, IEEE — scope, edition, supported features, evidence — directive Phase 12

---

## 1. Executive Summary

The ZARC architecture is designed with standards awareness embedded in the requirement structure. Requirements are prefixed by domain (ZARC-RT, ZARC-SVC, ZARC-CON, ZARC-PL, ZARC-SYS, ZARC-ASR, ZARC-AI, ZARC-HOST, ZARC-NET, ZARC-ENG, ZARC-VER, ZARC-EVD, ZARC-ADOPT, ZARC-OUT, ZARC-TEC, ZARC-R3) reflecting the standards landscape. However, no formal standards applicability matrix has been documented, and no claim of compliance or certification is made.

**Key findings:**

- **No formal standards applicability matrix exists** — this document establishes the baseline
- **ISO 26262 (functional safety):** Architecture addresses safety lifecycle, safety mechanisms, and fault containment but does not claim ASIL rating
- **ISO/SAE 21434 (cybersecurity):** Security concept addresses identity, keys, crypto, and access control but does not claim compliance
- **AUTOSAR:** Architecture is independent of AUTOSAR; no AUTOSAR API compatibility claimed
- **ASAM:** No ASAM standard directly applicable; OpenX (OpenSCENARIO) could inform simulation scenarios
- **SAE J1939:** Implemented as virtual verification workflow (`verify-j1939-virtual.yml`)
- **IEEE 802.x:** Ethernet bindings reference SOME/IP, DDS, MQTT middleware standards
- **ISO 11898 (CAN):** CAN/CAN FD peripheral models implement frame-level behaviour
- **ISO 17458 (FlexRay):** FlexRay provider through SIL Kit integration

---

## 2. Standards Applicability Matrix

### 2.1 Functional Safety — ISO 26262:2018

| Aspect | Edition | ZARC Scope | Support Level | Evidence |
|---|---|---|---|---|
| Safety lifecycle | Part 2 | ARC-012 safety concept | Partial — lifecycle model defined, not verified | Design-intent |
| Concept phase | Part 3 | Safety mechanisms (CMP-015) | Partial — heartbeat, plausibility, safe state | Architecture draft |
| Development | Part 6 | Layered architecture, dependency rules | Strong — enforceable dependency direction | `verify_architecture.py` |
| Verification | Part 4 | V&V strategy (ARC-021) | Partial — strategy defined, execution planned | Test infrastructure exists |
| FMEA/FTA | Part 5 | Risk register (ARC-023) | Partial — risks identified, FMEA not performed | Risk register |
| ASIL decomposition | Part 9 | Safe state is product-defined | Correct boundary — ZARC does not invent safe states | ARC-006 §6 |
| Tool qualification | Part 8 | CI workflows, verification tools | Partial — tools used, not qualified | 37+ CI workflows |

**ASIL claim:** None. ZARC provides the architectural foundation for safety-relevant development but does not claim ASIL rating.

### 2.2 Cybersecurity — ISO/SAE 21434:2021

| Aspect | Edition | ZARC Scope | Support Level | Evidence |
|---|---|---|---|---|
| Risk assessment | Part 5 | Security concept (ARC-013) | Partial — threat model not documented | Architecture draft |
| Development | Part 8 | Security services (CMP-016) | Partial — identity, keys, crypto, access | Design-intent |
| Verification | Part 9 | Signed records, allowed signers | Strong — SHA-256 verification, git signature | CI workflows |
| Supply chain | Part 10 | Dependency hash pins, REUSE compliance | Strong — SHA-256 pins, SPDX annotations | `.github/dependencies/` |
| Monitoring | Part 11 | Security monitoring (CR-016) | Open — interface scope not explicit | INT-012, CR-016 |

**Compliance claim:** None. ZARC provides security building blocks without formal 21434 compliance.

### 2.3 Automotive Protocols

| Standard | Edition | ZARC Scope | Support Level | Evidence |
|---|---|---|---|---|
| SAE J1939 | Current | CAN-based heavy vehicle protocol | Implemented | `verify-j1939-virtual.yml` |
| ISO 11898 (CAN) | 2012+ | CAN/CAN FD frame handling | Partially implemented | Native binding `src/runtime/core/bindings/canfd/`; the Renode-side fixture `simulation/renode/peripherals/canfd/` is a Zephyr native test application driving Renode's built-in STM32H743 peripheral in loopback and verifying a 64-byte payload, with "no physical bit timing or multi-node FD claim"; the virtual-lab model `simulation/virtual-lab/models/peripherals/can.py` self-declares `MODEL_SCOPE = "behavioural-approximation, not protocol-conformant"` and `PROTOCOL_CONFORMANT = False`, and does not model CAN 2.0A bus-off recovery. The path this row previously cited, `simulation/peripheral-models/canfd/`, does not exist in this tree |
| ISO 17458 (FlexRay) | 2013+ | FlexRay protocol simulation | Implemented | SIL Kit provider |
| ISO 13400 (DoIP) | 2019+ | Diagnostic over IP | Implemented on the default branch | `src/runtime/core/doip.c`, wired at `src/runtime/core/CMakeLists.txt:15`; the branch this row previously cited, `feat/native-doip`, is absent from the remote. The fixture/runtime version split recorded by #1586 is pinned, not resolved |
| SOME/IP | R2020 | Ethernet service-oriented middleware | Design-intent | INT-026 ICD planned |
| ISO 27145 (WWH-OBD) | N/A | Not in scope | Not addressed | — |

### 2.4 AUTOSAR

| Aspect | ZARC Position | Notes |
|---|---|---|
| Classic AUTOSAR | Independent — Zephyr-based, not AUTOSAR OS | Different runtime model |
| Adaptive AUTOSAR | Independent — no POSIX/CAAPI coupling | Different execution model |
| AUTOSAR CP compatibility | Not claimed | ZARC uses typed contracts, not AUTOSAR SWC |
| Foundation (FO) | Monitored — could inform future alignment | ZARC-STD-* requirements |

### 2.5 ASAM / Open Standards

| Standard | Scope | ZARC Relevance |
|---|---|---|
| ASAM OpenSCENARIO | Simulation scenario description | Could inform virtual lab scenario format |
| ASAM OpenDRIVE | Road network description | Not applicable — ZARC is E/E focused |
| ASAM OSI | Environment simulation | Could inform sensor model interface |
| FMI 3.0 | Co-simulation interface | Open item — architecture acknowledges need (ARC-014 §8) |
| VSS (COVESA) | Vehicle signal specification | INT-017 twin exchange uses VSS mapping (ZARC-ADOPT-019) |

### 2.6 Other Standards

| Standard | Scope | ZARC Position |
|---|---|---|
| IEEE 802.1 (TSN) | Time-sensitive networking | Implemented — TAPRIO verification workflow |
| ROS 2 | Robot operating system | Implemented — vehicle ROS service bridge |
| REUSE/SPDX | License compliance | Implemented — REUSE.toml with SPDX annotations |
| ISO 5232 (requirements) | Requirements engineering | Partial — structured requirements with traceability |

---

## 3. Interoperability Assessment

| Interface | Standard | Interoperability Level | Notes |
|---|---|---|---|
| CAN/CAN FD | ISO 11898 | Frame-level | Native binding plus a behavioural-approximation model that self-declares `PROTOCOL_CONFORMANT = False` and uses error thresholds deliberately not equal to the CAN 2.0A values. This row previously claimed "register-accurate emulation", which the model's own declarations contradict |
| FlexRay | ISO 17458 | Protocol-level | SIL Kit participant |
| Ethernet | IEEE 802.3 | Not implemented | Middleware-level planned |
| VSS signals | COVESA VSS | Mapped | INT-017 twin exchange |
| ROS 2 | ROS 2 DDS | Service bridge | Vehicle ROS service |
| FMI | FMI 3.0 | Not implemented | Open item |

---

## 4. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| L-001 | WARNING | No formal standards applicability matrix existed prior to this review | Maintain and update this matrix as the architecture matures |
| L-002 | WARNING | No ASIL or compliance claim | Explicitly document the non-claim in architecture deliverables |
| L-003 | SUGGESTION | FMI 3.0 not implemented | Prioritize FMI for co-simulation interoperability |
| L-004 | SUGGESTION | No AUTOSAR alignment assessment | Document the deliberate independence and any future alignment path |
| L-005 | NOTE | VSS mapping is architecturally defined | INT-017 with declared schema evolution is correct approach |
| L-006 | SUGGESTION | Tool qualification (ISO 26262 Part 8) not addressed | Assess CI tools for tool qualification if safety claims are pursued |

---

## 5. Addendum, 2026-12-21: the DoIP source path cited in §2.3

Append-only correction; the §2.3 row is left exactly as written on 2026-12-12.

The ISO 13400 row cites `src/runtime/core/doip.c`. That path does not resolve. It is
not decay from a later move either: `git ls-tree 5691bd1b src/runtime/core/` — `main`
at 2026-12-12 17:54 -0500, the revision in force when this matrix was written — lists
no `doip.c` at that level, only the `src/` subdirectory, and
`git ls-tree --name-only 5691bd1b src/runtime/core/src/ | grep doip` returns
`src/runtime/core/src/doip.c`. The same path is the tracked one at 2026-12-21.

The row's companion citation is confirmed correct and unchanged:
`src/runtime/core/CMakeLists.txt:15` does list `src/doip.c`, so the wiring statement
was always accurate and only the fully-qualified source path was mis-transcribed by one
directory level. Header and test for the same unit are
`src/runtime/core/include/zarc/doip.h` and `src/runtime/core/tests/test_doip.c`.

This addendum corrects a path pointer only. It neither strengthens nor weakens the row's
existing scope language: "Implemented on the default branch" remains a source-presence
statement, the fixture/runtime version split recorded by #1586 stays pinned rather than
resolved, and no conformance, qualification or compliance claim is made or implied here.
