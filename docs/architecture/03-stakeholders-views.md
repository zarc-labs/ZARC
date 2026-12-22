# ARC-003 - Stakeholders, concerns and architecture views

Status: draft. Views are Mermaid sources in `views/`; rendered SVG files carry the same name.

## 1. Stakeholder perspectives

The review in `review-record.md` uses these eleven perspectives. They are derived from SRS §7.3 needs and §2.1 responsibilities, not invented personas.

| ID | Perspective | Primary concerns | Needs referenced |
| --- | --- | --- | --- |
| S1 | OEM / recipient engineering | verifiable scope, evidence independence, integration cost, exit | N01-N16 |
| S2 | Tier supplier | native tools preserved, read-only access, licensing boundaries, portability | N17-N30 |
| S3 | Platform / tool / silicon provider | stable contracts, admission path, support matrix, vendor differentiation | N31-N38 |
| S4 | Safety engineer | freedom from interference, supervision, fault reaction, assumptions of use | N39-N44 |
| S5 | Security engineer | identity, access, update integrity, vulnerability response, debug lifecycle | N45-N48 |
| S6 | Verification / independent assessor | reproducible evidence, conformance kit, independence, verdict separation | N09, N49-N51 |
| S7 | Programme manager | scope decisions, gates, cost/benefit, risk, adoption readiness | N52-N54 |
| S8 | Application developer | SDK, deterministic behaviour, templates, diagnostics, docs | N31-N38 |
| S9 | Regulator / standards body | traceable obligations, neutral governance, sourced claims, maintenance | §7.4, ZARC-STD-* |
| S10 | Operations / maintenance | update, diagnostics, service transitions, fleet telemetry, repair rights | N25-N30 |
| S11 | Legal / commercial | licence obligations, IP boundaries, data rights, exit, claims discipline | §2.1, ZARC-SUP-* |

## 2. Architecture views

| View | Name | Stakeholders | Concerns addressed | Source |
| --- | --- | --- | --- | --- |
| VIEW-001 | System context | S1-S11 | boundary, actors, authority | `views/VIEW-001-context.mmd` |
| VIEW-002 | Stakeholder and concern map | S1-S11 | concern coverage | `views/VIEW-002-stakeholder-concerns.mmd` |
| VIEW-003 | Capability map | S3,S7,S8 | capability ownership | `views/VIEW-003-capabilities.mmd` |
| VIEW-004 | Scope and profile structure | S1,S7,S9 | H0..R, P profiles, gates | `views/VIEW-004-scopes-profiles.mmd` |
| VIEW-005 | Functional decomposition | S3,S6,S8 | functions and allocation | `views/VIEW-005-functions.mmd` |
| VIEW-006 | Logical component architecture | S3,S4,S8 | components and dependencies | `views/VIEW-006-components.mmd` |
| VIEW-007 | Contract and service interaction | S1,S2,S3 | typed contracts, bindings | `views/VIEW-007-contracts.mmd` |
| VIEW-008 | Deployment topologies | S1,S3,S10 | MCU, zonal, HPC, SIL | `views/VIEW-008-deployment.mmd` |
| VIEW-009 | Hardware and platform | S3,S4 | board, electrical, isolation | `views/VIEW-009-hardware.mmd` |
| VIEW-010 | Network and transport bindings | S1,S3,S5 | CAN, Ethernet, SOME/IP, TSN | `views/VIEW-010-network.mmd` |
| VIEW-011 | Data and evidence lifecycle | S1,S6,S11 | evidence provenance and reuse | `views/VIEW-011-evidence-lifecycle.mmd` |
| VIEW-012 | Security architecture | S5,S9 | trust zones, controls, key lifecycle | `views/VIEW-012-security.mmd` |
| VIEW-013 | Safety architecture | S4,S6 | supervision, safe state, isolation | `views/VIEW-013-safety.mmd` |
| VIEW-014 | Update and diagnostics lifecycle | S5,S10 | staged update, rollback, diagnostics | `views/VIEW-014-update-diagnostics.mmd` |
| VIEW-015 | Simulation and digital twin | S3,S6 | SIL/HIL, twin, fidelity labels | `views/VIEW-015-simulation-twin.mmd` |
| VIEW-016 | AI authority boundary | S4,S5,S9 | proposals, policy gate, no authority | `views/VIEW-016-ai-boundary.mmd` |
| VIEW-017 | Traceability and evidence flow | S1,S6,S7 | requirement to evidence | `views/VIEW-017-traceability.mmd` |
| VIEW-018 | Profile variability and configuration | S3,S7,S8 | manifest selection, no forks | `views/VIEW-018-variability.mmd` |
| VIEW-019 | Timing and concurrency budgets | S4,S6,S8 | deadline classes, headroom, queues | `views/VIEW-019-timing.mmd` |
| VIEW-020 | Lifecycle and gates G0-G5 | S1,S7,S9 | evidence gates and decisions | `views/VIEW-020-gates.mmd` |
| VIEW-021 | Exchange and supply chain | S1,S2,S11 | adapters, packages, provenance | `views/VIEW-021-exchange.mmd` |
| VIEW-022 | Operational states and failure behaviour | S4,S10 | boot, quiescence, fault, shutdown | `views/VIEW-022-states.mmd` |
| VIEW-023 | Central, zonal and HPC topology | S1,S3,S4,S8 | compute placement, zone boundaries, external handoff | `views/VIEW-023-zonal-hpc-topology.mmd` |
| VIEW-024 | AI-defined vehicle data and authority loop | S4,S5,S9 | external data loop, model admission, advisory authority | `views/VIEW-024-ai-data-loop.mmd` |

## 3. View consistency rules

1. Every component in a view exists in `components.csv`; every interface exists in `interfaces.csv`.
2. Capability names and IDs match `capabilities.csv`.
3. A view may show a subset, but may not rename elements.
4. Simulated and physical environments are visually and textually distinct.
5. No view implies authority ZARC does not have (vehicle safety, certification, supplier data rights).

## 4. Concerns not fully answered by architecture

| Concern | Why architecture cannot close it | Where tracked |
| --- | --- | --- |
| Actual timing on a specific board | Requires measurement (NOT RUN) | NFR-001..003, risk RISK-003 |
| Real certification outcome | External assessment not performed | `24-change-requests.md`, review record |
| Supplier adoption cost | Empirical pilot required | commercial assessment, RISK-006 |
| Standards recognition | External body decision | CAP-19, RISK-008 |
| Legal sufficiency of evidence reuse | Contract law, not architecture | CR register, risk RISK-009 |

These are recorded as limitations rather than answered with claims.
