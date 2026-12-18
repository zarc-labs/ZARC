# ZARC 5.0.0 System Architecture and High-Level Design

Status: **Maintainer owner direction confirmed** (`OWNER_DIRECTION_CONFIRMED`); the formal architecture baseline `5.0.0-draft.1` remains pending formal approval, independent review and freeze.

Maintainer decision: **`OWNER_DIRECTION_CONFIRMED`** (decision class `OWNER_DIRECTION`) on 2026-12-08 for the reviewed source snapshot `73ff514c03e1590d2449a8dddcc411dbf565546c`. The owner's recorded statement is unchanged: “Nothing is draft. I reviewed everything and APPROVED”. That direction stands as the owner's decision on the active requirements, architecture and design deliverables; it is a decision class, not a formal baseline approval. The controlled `docs/requirements/5.0.0/approval.json` remains `status: PENDING` with `signer: null` and `signature: null`, and `baseline.json` records `formal_approval: PENDING` in the `FORMAL_APPROVAL` vocabulary. Formal requirements signing, independent review and formal baseline freeze remain separate outstanding gates; product acceptance remains NOT RUN.
Requirements revision: **`requirements-v5.0.0-terminology-draft.1`, PENDING, acceptance NOT RUN** (see [baseline.json](baseline.json)).
Architecture recorded against commit `7b8192f8cf4b7cf7b023b6556aa6d3b1ad155d1c`; merged in draft state as `d0545e1` (PR #309). Merge is not approval.

This package is the architecture for the active ZARC 5.0.0 requirements. It does not modify the requirements, does not implement the product, and does not claim any acceptance evidence. Statements in this package are architecture decisions, analyses, or assumptions; they are labelled where the distinction matters.

The [owner decision register](owner-decisions.json) records the 30 confirmed strategic decisions of 2026-12-10 and their mapping to the 17 change requests. It authorizes controlled virtual realization and routine technical decisions, not formal signing, independent approval or product acceptance. Detailed architecture and profile choices still require reconciliation and verification under the existing change-control rules.

## Deliverable register

The formal maturity column below is distinct from the maintainer decision, which covers all listed deliverables.

| ID | Deliverable | Artefact | Formal maturity |
| --- | --- | --- | --- |
| ARC-001 | Architecture context, scope and constraints | [01-context-and-scope.md](01-context-and-scope.md) | Draft |
| ARC-002 | Architecture principles and modelling conventions | [02-principles.md](02-principles.md), [conventions.md](conventions.md) | Draft |
| ARC-003 | Stakeholders, concerns and architecture views | [03-stakeholders-views.md](03-stakeholders-views.md), [views/](views/) | Draft |
| ARC-004 | Capability model | [04-capabilities.md](04-capabilities.md), [capabilities.csv](capabilities.csv) | Draft |
| ARC-005 | System architecture (functional, logical, physical) | [05-system-architecture.md](05-system-architecture.md), [components.csv](components.csv) | Draft |
| ARC-006 | High-level software design | [06-software-design.md](06-software-design.md) | Draft |
| ARC-007 | Hardware and platform architecture | [07-hardware-architecture.md](07-hardware-architecture.md) | Draft |
| ARC-008 | Interface inventory and ICD plan | [08-interfaces.md](08-interfaces.md), [interfaces.csv](interfaces.csv) | Draft |
| ARC-009 | Communication and network architecture | [09-network.md](09-network.md) | Draft |
| ARC-010 | Data and information architecture | [10-data.md](10-data.md) | Draft |
| ARC-011 | Deployment and runtime architecture | [11-deployment-runtime.md](11-deployment-runtime.md) | Draft |
| ARC-012 | Safety architecture concept | [12-safety.md](12-safety.md) | Draft |
| ARC-013 | Cybersecurity architecture concept | [13-security.md](13-security.md) | Draft |
| ARC-014 | Simulation, virtualisation and digital-twin architecture | [14-simulation-twin.md](14-simulation-twin.md) | Draft |
| ARC-015 | AI architecture and authority boundary | [15-ai.md](15-ai.md) | Draft |
| ARC-016 | Evidence-based technology evaluation | [16-technology-evaluation.md](16-technology-evaluation.md) | Draft |
| ARC-017 | Architecture alternatives assessment | [17-alternatives.md](17-alternatives.md) | Draft |
| ARC-018 | Architecture decision records | [adr/](adr/) | Draft |
| ARC-019 | Machine-readable traceability and analysis | [traceability/](traceability/) | Draft |
| ARC-020 | Non-functional requirement allocation and budgets | [20-nfr-allocation.md](20-nfr-allocation.md) | Draft |
| ARC-021 | Verification and validation strategy | [21-vv-strategy.md](21-vv-strategy.md) | Draft |
| ARC-022 | Technical feasibility assessment | [22-feasibility.md](22-feasibility.md) | Draft |
| ARC-023 | Architecture risk register | [23-risks.md](23-risks.md) | Draft |
| ARC-024 | Requirements change-request register | [24-change-requests.md](24-change-requests.md) | Draft |
| ARC-025 | Dependency and licensing register | [25-dependencies-licensing.md](25-dependencies-licensing.md) | Draft |
| ARC-026 | Commercial feasibility and differentiation | [26-commercial.md](26-commercial.md) | Draft |
| ARC-027 | Detailed-design readiness and review record | [27-readiness.md](27-readiness.md), [review-record.md](review-record.md) | Draft |
| ARC-028 | Architecture finalization work package and status register | [28-architecture-finalization.md](28-architecture-finalization.md) | Draft |
| ARC-029 | External SDV and AI-defined vehicle alignment annex | [29-external-alignment.md](29-external-alignment.md) | Draft |
| ARC-030 | Deployment profile catalogue | [30-deployment-profiles.md](30-deployment-profiles.md) | Draft |

## Reproduce the checks

```sh
python docs/verify_requirements_5.py
python -m engineering.tooling.architecture.gen_architecture_traceability --check
python -m engineering.tooling.architecture.verify_architecture
python -m engineering.tooling.architecture.package_layering --check
python -m engineering architecture verify-allocation-review
```

`gen_architecture_traceability.py` regenerates [traceability/requirements-traceability.csv](traceability/requirements-traceability.csv) from the active requirement register and the allocation rules in [traceability/allocation-rules.csv](traceability/allocation-rules.csv). `verify_architecture.py` checks structure, schema, identifier uniqueness, allocation completeness, bidirectional trace, interface consistency, document links, ADR references, version consistency and requirement-artifact hashes. Neither script changes requirement content.

Each allocation row also records its provenance: `Allocation_Rule_ID` (which rule won)
and `Allocation_Basis`. A basis of `SEMANTIC_KEYWORD` means a keyword of that rule
actually occurred in the requirement; `BLANKET_DEFAULT` means the rule carries no
keyword at all and allocated the requirement from its identity prefix alone. The
report lists both counts separately. `verify-allocation-review` requires a recorded
review disposition for every `BLANKET_DEFAULT` requirement in
[review/allocation-review.csv](review/allocation-review.csv); those rows are seeded
`UNREVIEWED`, so the gate is red until a reviewer identity records a disposition.
What is recorded there is a **delegated owner disposition executed by an agent**, not a
human review: all 172 blanket rows carry the delegation disclosure `Owner (delegated -
orchestrator agent on behalf of owner)` and none records an independent human
assessment. Independent review of the blanket allocations remains **OPEN** (see
[review/independence-declaration.md](review/independence-declaration.md), an unsigned
template); `tests/test_review_provenance_truth.py` recomputes those counts from the rows
and refuses any text in this package that credits those rows to a person who read them.
Neither the attribution nor a passing gate claims that an allocation is correct.

## Scope boundary

- No production implementation is included. Isolated feasibility notes in [22-feasibility.md](22-feasibility.md) are analysis, not product code.
- Architecture does not silently edit requirements. Proposed requirement changes are recorded in [24-change-requests.md](24-change-requests.md).
- No claim of certification, qualification, compliance or acceptance is made anywhere in this package.
- Diagrams are Mermaid sources with rendered outputs; AI-generated illustrations are not used. All diagrams are normative architecture views unless explicitly labelled otherwise.
