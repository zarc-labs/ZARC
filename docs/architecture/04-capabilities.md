# ARC-004 - Capability model

Status: draft. Machine-readable register: `capabilities.csv` (23 capabilities).

## 1. Purpose

The capability model is the stable link between requirements and architecture. A capability groups requirements that must be satisfied together and names the subsystem and components that own them. It is not a feature list: governance, specification publication and portfolio outcomes are capabilities too, because the register demands them.

## 2. Capability register

| Capability | Owner subsystem | Components | Scope emphasis |
| --- | --- | --- | --- |
| CAP-01 Requirements baseline integrity and change control | SYS-GOV | CMP-028 | D, R |
| CAP-02 Engineering exchange | SYS-ENG | CMP-024, CMP-025 | H0, H1 |
| CAP-03 Public specification and profile catalog | SYS-SPEC | CMP-026 | D, R |
| CAP-04 Typed contracts and schema governance | SYS-CON | CMP-001, CMP-002 | LAB, P |
| CAP-05 Service lifecycle management | SYS-SVC | CMP-003 | LAB, P |
| CAP-06 Real-time execution and budgets | SYS-RT | CMP-004, CMP-005 | LAB, P |
| CAP-07 System autonomy and resource ownership | SYS-SYS | CMP-006 | LAB, P |
| CAP-08 Platform manifest and configuration | SYS-PL | CMP-007, CMP-008 | LAB, P |
| CAP-09 Network transport and interoperability | SYS-NET | CMP-009, CMP-010, CMP-011 | LAB, P-INTEROP |
| CAP-10 Evidence capture, verification and reproducibility | SYS-EVD | CMP-012, CMP-013 | H0, LAB, P |
| CAP-11 Safety assurance mechanisms | SYS-SAF | CMP-015 | P-SAFETY |
| CAP-12 Cybersecurity mechanisms | SYS-SEC | CMP-016 | P-SECURITY |
| CAP-13 Update, integrity and diagnostics lifecycle | SYS-UPD | CMP-017, CMP-018 | P-UPDATE, P-DIAG |
| CAP-14 Host, HPC and hypervisor integration | SYS-HOST | CMP-019 | P-HPC |
| CAP-15 Simulation, virtualisation and digital twin | SYS-SIM | CMP-020, CMP-021 | P-VIRTUAL |
| CAP-16 Bounded AI-enabled services | SYS-AI | CMP-022, CMP-023 | P-AI |
| CAP-17 Deployment-profile adoption and portfolio outcomes | PROGRAMME | - | P, PORT |
| CAP-18 Supply chain, licensing and provenance | SYS-GOV | CMP-029 | H0, P |
| CAP-19 Standards alignment and formal recognition | PROGRAMME | CMP-028 | D, R |
| CAP-20 Tooling and developer experience | SYS-SPEC | CMP-024, CMP-026 | H0, D |
| CAP-21 Traceability, review and governance records | SYS-GOV | CMP-028 | ALL |
| CAP-22 Independent verification and conformance kit | SYS-VER | CMP-014, CMP-027 | H1, LAB, R |
| CAP-23 Reference platform portfolio | SYS-PLATFORM | CMP-030, CMP-026 | P-PLATFORM, P-ZONAL |

## 3. Allocation result

`traceability/requirements-traceability.csv` allocates all 382 requirements:

| Disposition | Count | Meaning |
| --- | --- | --- |
| COMPONENT | 315 | Realised by an architecture component. |
| PROCESS | 38 | Realised by a named engineering/governance process and controlled record. |
| DOCUMENT | 11 | Realised by a controlled specification or publication. |
| OUTCOME | 18 | Portfolio/commercial outcome owned by the programme, not the product. |

All 46 clauses inherit their parent requirement's allocation (`clause-traceability.csv`), with the clause scope retained. No requirement is unallocated; no capability or component is orphaned. The allocation is generated from `traceability/allocation-rules.csv`; the rules are part of the reviewed architecture.

## 4. Capability ownership

- Each capability has one owner subsystem and one accountable role from the requirement register (Platform, Safety, Security, Verification, Product, Quality, Programme, AI, Tooling, DX owners).
- Components may realise more than one capability (CMP-024 supports CAP-02 and CAP-20), but the requirement row names the primary capability.
- CAP-17 is programme-owned without a component. CAP-19 is programme-owned and supported by CMP-028 controlled records; neither implies an executable product component or formal recognition.

## 5. What the model deliberately excludes

- No capability is allocated to an unnamed owner; every row has an owner subsystem; programme-only CAP-17 has no component.
- No capability implies certification, qualification or acceptance. Evidence plans name planned gates only.
- No capability owns customer-specific application logic; that remains outside ZARC (SRS §2.1).

## 6. Related views and decisions

- Capability map: `views/VIEW-003-capabilities.mmd`.
- Allocation rationale: ADR-0001, ADR-0020.
- Detailed allocation: `traceability/requirements-traceability.csv`.
