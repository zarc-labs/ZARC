# ADR-0019 - Conformance kit separated from evidence verification

Status: Accepted (draft architecture).
Decision owners: Verification Owner.

## Context

ZARC-EVD-001 requires an executable, versioned conformance kit usable without private tooling for each selected public profile. ZARC-VER-021 and ZARC-R3-VE-04 separate execution states from recipient acceptance. ZARC-STD-036/038/039 require independent implementations, a versioned harness/oracle, assessor qualification and mark control. ZARC-STD-008/062-064 require evidence-backed recognition submissions and sourced claims.

## Decision

- CMP-027 executes profile conformance tests and emits signed, reproducible results; it is usable offline and does not require ZARC-hosted services.
- CMP-013 verifies evidence packages. Conformance results and evidence packages are different artefacts; a passing conformance run is not an acceptance decision.
- Harness, oracle and test versions are pinned to the specification edition; results record both.
- Assessor qualification, appeals and mark control are governance processes (ADR-0016) outside the kit.
- Claims cite exact edition, scope and evidence; no recognition is asserted by the kit.

## Consequences

- External implementations can self-test before engaging an assessor.
- Harness bugs become a shared risk; oracle review and versioning are mandatory.
- Two independently governed implementations are still required before stable-standard promotion.

## Alternatives considered

- Bundling evidence verification into the kit: rejected because independent verification must not depend on the author's tooling.
- Hosted test service: rejected by offline and independent-use requirements.
- Checklist-only conformance: rejected because executable fixtures are required.

## Requirements addressed

ZARC-EVD-001, ZARC-VER-021, ZARC-R3-VE-04, ZARC-STD-036, ZARC-STD-038, ZARC-STD-039, ZARC-STD-064.
