# Candidate decision and risk review

AI-assisted review of the declared decision/context of all 20 ADRs and
the 20 original risk records at cb7caf89cccff5c67e3c459f3a856fedb718d71a, extended to all 23 risks at e324f3d6534ba5f63bdec465281462cce9a107a8. No owner disposition, approval or risk
acceptance is asserted. Preserve ADR identifiers and controlling SRS.

The [owner decision register](../owner-decisions.json) now reconciles strategic direction against all 20 ADRs and 23 risks. The detailed assessments below remain review inputs; none of their closure evidence or risk acceptance is inferred from that mapping.

## Architecture decisions

| ADR | Candidate assessment | Remaining closure |
| --- | --- | --- |
| ADR-0001 | Retain requirements-first primary allocation; supplement with reviewed supporting responsibilities and clause-specific review. Rule output is not semantic proof. | Owner approval of all semantic allocations and trace rules. |
| ADR-0002 | Retain native Zephyr reference and autonomous control. Host and SIL are not physical schedulability evidence. | Pinned G1 workload, ISR/DMA interference, actual partitions and budget evidence. |
| ADR-0003 | Retain binding-neutral contracts. Candidate hand-coded 20-byte fixture is not generated normative encoding. | Pinned semantic schema/codec profile, golden vectors, retention and compatibility. |
| ADR-0004 | Retain lifecycle manager and explicit deadlines. Current logical-state model lacks actual transition side effects. | Callback ordering, rollback/release, cancellation, reset and restart policy. |
| ADR-0005 | Retain exclusive or approved arbitrated ownership. Registry declarations alone are not hardware enforcement. | Access enforcement, ownership phase, DMA lifetime and authority delegation. |
| ADR-0006 | Retain deterministic composition and native wiring. Virtual model identity must be separately recorded. | Resolved build and boot identity reconciliation and budget admission. |
| ADR-0007 | Retain binding neutrality. Selected CAN XL/FlexRay and IPC profiles require independent capability, not Ethernet reuse. | Pinned bindings, ordering/backpressure, failure mapping and peer evidence. |
| ADR-0008 | Retain evidence source/recipient separation. Candidate signatures establish integrity under a pinned key, not production authority. | Canonical record schema, disclosure, trust lifecycle and independent applicability. |
| ADR-0009 | Retain distinct evidence environments. Add explicit virtual-first model/wiring and time-owner invariants. | Synchronized data exchange, deterministic seed/replay and approved correlation scope. |
| ADR-0010 | Retain product-owned safety decision. Partition support is not demonstrated interference freedom. | Allocated FTTI, mechanisms, assumptions, safety manual and independent work-product assessment. |
| ADR-0011 | Retain provider-neutral identity, fail-closed authorization and migration. No implicit security assurance. | Attestation profile, credential lifecycle and hardware-backed evidence where allocated. |
| ADR-0012 | Retain optional update/diagnostics. Signed metadata and logical recovery are partial, not persisted device recovery. | Selected diagnostic ICD, multi-controller compatibility windows, interrupted activation and rollback. |
| ADR-0013 | Retain optional host/hypervisor; isolated guest/device assignment requires actual evidence. | Broker quotas, device/DMA/reset ownership, restart and isolation verification. |
| ADR-0014 | Retain advisory-only AI; correct paid-pilot requirement citation in companion PR. | Approved model policy, unavailable/overload tests, evaluation and independent control budgets. |
| ADR-0015 | Retain read-only native adapter and portable exchange. Existing offline pipeline is synthetic/SIL, not H1. | Independent authorized recipient, native tool retention, export rights and exit. |
| ADR-0016 | Retain controlled records. Correct contradictory freeze process in companion PR; no machine-granted approval. | Owner dispositions, actual independent review, signed exact candidate identity. |
| ADR-0017 | Retain provenance and licence admission. Correct VSS licence in this PR; upstream license is not whole-distribution review. | Pinned transitive SBOM, notices, supplier replacement and release obligations. |
| ADR-0018 | Retain generated publication and profile catalog. Current support matrix and onboarding not independently accepted. | Authoritative edition/translation, executable applicability and clean supported-host timed run. |
| ADR-0019 | Retain portable pinned conformance kit; expected results and acceptance independent from producer. | Independent implementation/reader, oracle, unsupported results and redistributability. |
| ADR-0020 | Retain one architecture with optional profiles; a virtual reference target does not mandate simulator runtime. | Explicit build exclusion, target class capabilities and measured profile resource budgets. |

## Risk dispositions

| Risk | Candidate status | Evidence needed to close or accept |
| --- | --- | --- |
| RISK-001 | Open: native smoke and virtual timing are useful but physical DMA/cache/flash interference is unmeasured. | Approved physical 24-hour workload and response-time analysis. |
| RISK-002 | Open: fixed fixture codec works; generated general schema codec overhead not measured. | Pinned maximal codec workload on admitted smallest target. |
| RISK-003 | Open: 16 peripheral virtual passes reduce software uncertainty, not correlation cost. | Preapproved per-behavior physical tolerance and actual cost/uncertainty. |
| RISK-004 | Open: evidence policy and retention need data/legal owner; no universal retention period. | Scoped data class and location policy, refusal and disposition evidence. |
| RISK-005 | Partially mitigated: live read-only SSE and catalog projection verified; full schema/retention open. | Approved INT-017 quality, identity, freshness, buffering and data policy. |
| RISK-006 | Open: advisory policy tested, actual model drift/energy/privacy not established. | Model profile budgets, admitted datasets, bounded drift summary and evaluation. |
| RISK-007 | External: no verified paid-pilot outcomes in this audit. | Named signed pilots, equivalent baseline and independent measured outcomes. |
| RISK-008 | Open: pinned licences checked; VSS mismatch corrected; bundled and commercial terms remain. | Per-profile redistribution review, approved alternatives and cost model. |
| RISK-009 | External: independent review pack exists; no named independent verdict. | Reviewer identity, competence, conflicts, decision and authentic signature. |
| RISK-010 | Partially mitigated: safety/security pack scope clarified; vehicle item allocation open. | Product-owned case and all allocated platform work products independently assessed. |
| RISK-011 | Open: virtual reference configuration cannot exclude silicon errata. | Physical revision and errata register, approved replacement/port evidence. |
| RISK-012 | Open: human review is not universal tool qualification. | Safety tool-confidence assessment and approved confidence measures. |
| RISK-013 | Open: 17 candidate change-request recommendations prepared, not owner-approved. | Record authorized decisions and impact; preserve frozen source. |
| RISK-014 | External: governance charter and independent maintainer decision needed. | Worked vote, conflicts, funding/succession and decision authority. |
| RISK-015 | Open: no hypervisor isolation proof from SIL. | Actual admitted partition and reset/device assignment with measured isolation. |
| RISK-016 | Partially mitigated: signed candidate update state model passes; real persistent recovery open. | Target-approved rollback and interruption/power-loss observations. |
| RISK-017 | Partially mitigated: stronger register validation and corrected anchors submitted. | Final integrated diagrams/registers and semantic review on exact revision. |
| RISK-018 | External: offline envelope works in developer fixture, no real supplier handoff. | Lawful independent stakeholder and recipient matched workflow. |
| RISK-019 | Partially mitigated: no approval/acceptance labels, corrected safety wording and freeze rules. | Owner-approved claim vocabulary and independent decision. |
| RISK-020 | Open: QEMU logical portability does not prove second-silicon reference port. | Second admitted silicon family and scoped independent verification. |
| RISK-021 | Open: ARC-029 and its external references are labelled non-normative; public use can still imply endorsement or certification. | Architecture lead reviews public claims against actual referenced scope and records the allowed wording, source versions and prohibited claims. |
| RISK-022 | Open: ARC-030 defines profile candidates, not verified or accepted product configurations; C0 alone cannot support a verified claim. | Programme lead checks selected profile, exact configuration, limitations and separately attributable verification records before any proposal; unsupported claims are refused. |
| RISK-023 | Open: security monitoring and SOTIF are analysis inputs; CR-016 and CR-017 are not authorized normative changes. | Requirements, security and safety owners decide applicability and required work products, record rationale and update the controlled requirements and traceability if accepted. |

No risk is marked closed by elapsed time or passing a different class of test.
The designated owners must accept residual risk, record rationale and identify
the affected scope and due gate. Physical, legal, commercial and independent
review obligations remain separate.
