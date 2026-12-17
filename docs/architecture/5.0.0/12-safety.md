# ARC-012 - Safety architecture

Status: draft. View: VIEW-013.

## 1. Scope and honesty statement

ZARC is designed to support an **ASIL-ready safety profile** (ZARC-SAF-001), whose readiness is not yet demonstrated or accepted: the architecture proposes the decomposition, timing, interference and documentation mechanisms a product safety programme needs. ZARC does not perform a vehicle-level safety assessment, does not claim an ASIL, and does not claim certification. Every safety claim depends on agreed item assumptions (ZARC-ASR-001) and product-allocated analysis. This document describes the mechanisms, not the outcome of any safety case.

## 2. Assumptions of use

A safety claim is only meaningful under recorded assumptions:

- The product defines the safety item, its intended functionality, FTTI and hazardous events.
- The product allocates hardware safety mechanisms (PMIC, clock, voltage, thermal monitors) and their independent responsibilities (ZARC-ASR-013).
- The product allocates communication fault models and residual error targets (ZARC-ASR-010).
- Silicon safety-manual allocations and errata tracking are maintained (ZARC-ADOPT-010).
- Calibration and safety assumptions live in domain packs, separate from framework code (ZARC-ADOPT-074).

These assumptions are inputs to the assurance argument, never outputs of it.

## 3. ASIL decomposition support

The architecture supports decomposition by keeping safety functions separable:

- Each safety-relevant function is owned by a component with an explicit capability boundary (CAP-xx).
- Shared resources are visible through the resource ownership contract (INT-027) so independence claims can be examined.
- Timing budgets are attributed to individual paths (INT-007), allowing detection-to-response budgets to be checked per allocated fault reaction (ZARC-ASR-028).
- Freedom from interference is addressed by partitioning services, bounded queues, memory protection where supported, and containment of failures between components (ZARC-SVC-013).

The decomposition itself is a product decision recorded against these mechanisms; ZARC supplies the structure and evidence.

## 4. Safety lifecycle placement

Reset, startup, update and shutdown are in scope of safety analysis (ZARC-ASR-009). The lifecycle state machine (ARC-006) therefore reports each phase transition as observed state, and the update architecture (ARC-011) requires approved recovery paths and staged verification. A fault during update must not silently degrade a safety function: update admission and post-activation health checks are explicit gates.

## 5. Fault reaction and supervision

INT-011 (Safety supervision) carries the contract by which a supervisory function observes health, timing and state, and requests a reaction. Reaction mechanisms allocated by the product include safe-state entry, degraded mode, restart and containment. The architecture requires the implementation and allocated verification to demonstrate:

- A reaction can be requested with bounded latency against the product FTTI.
- Supervision sees observed state, not only intended state.
- A reaction is traceable to a triggering condition and produces evidence.

The architecture does not choose the reaction; the product allocates it.

## 6. End-to-end protection

For selected safety-related communication paths, end-to-end protection (counter, timeout, identifier, CRC where allocated) is implemented through approved providers and contracts (ZARC-CON-029). The fault model and residual error are product-allocated (ZARC-ASR-010). Where end-to-end protection is not allocated, the architecture does not imply it exists.

## 7. AI-related safety

Where AI contributes to a safety-related function, the system-level assurance argument must cover output insufficiency, operating domain, integration assumptions and the boundary of permitted influence (ZARC-ADOPT-069). ARC-015 defines the AI boundary: AI output is a proposal subject to a policy gate and never direct physical authority. The safety case must treat the AI as one element whose failure and insufficiency modes are allocated and checked.

### 7.1 SOTIF analysis lens

ISO 21448 (SOTIF) is used as an analysis lens for performance limitations and reasonably foreseeable misuse; it is not a ZARC requirement and does not create a compliance claim. For each safety-relevant AI or perception function, the product should record the intended operating domain, triggering conditions, known performance limits and the validation strategy. The architecture supplies the separation, policy gate and evidence path needed to support that analysis (ZARC-SAF-001, ZARC-ADOPT-069). Whether SOTIF work products are mandatory is not stated in the active SRS and is raised as CR-017.

## 8. Tool and process confidence

Tool confidence and qualification needs are assessed for every safety-relevant toolchain (ZARC-ADOPT-033). Generators (traceability, manifests, evidence verifiers) declare their role: a generated artifact used in a safety argument must have a qualified or independently reviewed generation path. Independent human review is one possible tool-confidence measure, not a universal substitute for qualification. The approved tool assessment determines the necessary measures and records them.

## 9. Work products and independence

The safety profile defines required work products, responsibilities and independence, plus change-impact review for safety-related configuration changes (ZARC-ADOPT-025). The certification evidence pack contains all evidence allocated to the selected profile, including its plan, hazard analysis and safety case; a selected security profile separately includes TARA, controls and residual risk. Shared records retain separately reviewable conclusions (ZARC-EVD-003 and its clause). Product ownership of the vehicle-level case does not remove allocated platform work products. Independent review is a role, not a claim: this architecture package states which reviews have occurred and never asserts an approval that has not happened.

### CR-001 owner direction and work-product checklist

The [configuration-specific candidate checklist](../../governance/cr-001-safety-qualification-direction.json) records the approved virtual-first direction for configurable QM and ASIL A–D target architectures. The nine checklist entries trace to existing obligations, identify the required evidence, responsible role and due gate, and remain pending configuration allocation and independent assessment. Virtual demonstrations carry no ASIL claim. This checklist does not amend the active SRS or close CR-001.

## 10. Verification linkage

Every safety mechanism maps to requirements and to a verification strategy in the traceability register (ARC-019). Safety-related requirements are verified at the level the product allocates (unit, integration, HIL, analysis). Simulated results are labelled simulated and never promoted to physical evidence without a physical run.

## CR-017 owner direction

The [intended-functionality safety direction](../../governance/cr-017-sotif-applicability-direction.json) records the approved configuration-specific applicability and allocated work-product strategy. Assessment must consider selected safety-relevant functions, not AI presence alone. Missing or unresolved applicability cannot be treated as non-applicable. Virtual evidence does not replace required correlation or qualified review. The missing explicit work-product expectation requires controlled requirements review; no ISO 21448 conformity or qualification claim is made. CR-017 received its owner disposition on 2026-12-17 for the 5.1.0 lane (docs/governance/delegated-decisions-2026-12-17.md §3); normative applicability enters the controlled requirements only through that lane's approved revision.
