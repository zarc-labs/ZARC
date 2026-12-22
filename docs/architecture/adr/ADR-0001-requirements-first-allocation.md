# ADR-0001 - Requirements-first baseline and explicit allocation

Status: Accepted (draft architecture).
Decision owners: Programme Owner, Quality Owner.

## Context

The active ZARC 3.0.0 terminology revision is pending approval: 380 requirements, 46 scoped clauses, 54 stakeholder needs, with acceptance evidence NOT RUN. The architecture must allocate every requirement without rewriting it. A large part of the register is process, governance and portfolio scope, not software behaviour.

## Decision

1. The architecture binds to commit `7b8192f` and the hashes in `baseline.json`; the verifier is run in CI before architecture checks.
2. Every requirement receives exactly one traceability row with an explicit disposition: `COMPONENT`, `PROCESS`, `DOCUMENT` or `OUTCOME`.
3. Allocation is defined by a reviewed rule table (`traceability/allocation-rules.csv`) and generated mechanically; the generated CSV is committed and diffed in CI.
4. Requirements that cannot be satisfied by the current architecture are not edited; they are raised as `CR-###` in `24-change-requests.md`.

## Consequences

- The architecture can be audited requirement by requirement, and no requirement can silently disappear.
- Rule-based allocation is coarse where requirements differ inside a family; the review sample and per-ID overrides limit that risk.
- Governance requirements are allocated to process/document owners rather than forced onto software components.

## Alternatives considered

- Hand-written trace table: rejected because it drifts from the active register and cannot be regenerated.
- Allocating only "architecture-relevant" requirements: rejected because it hides unallocated process and portfolio obligations.

## Requirements addressed

ZARC-R3-GV-05, ZARC-R3-GV-06, ZARC-R3-GV-07, ZARC-VER-001, ZARC-VER-008, ZARC-VER-021, ZARC-ENG-001.
