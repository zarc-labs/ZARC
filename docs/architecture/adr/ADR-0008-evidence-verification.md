# ADR-0008 - Attributable evidence with independent verification

Status: Accepted (draft architecture).
Decision owners: Verification Owner, Quality Owner.

## Context

ZARC-VER-001/003/004/006/008/009/022 require traceable requirements, verifiable artefacts, recorded configurations and raw observations, rejection of acceptance when evidence is missing, and accountable reviewers. ZARC-EVD-002/003 require an evidence-reuse contract and profile evidence packs. ZARC-ENG-005/009/006 require declared validity boundaries and separation of source evidence from recipient acceptance. ZARC-R3-VE-04 keeps execution states distinct from acceptance.

## Decision

- CMP-012 records immutable evidence items: requirement/verification ID, method, configuration digest, environment, raw observations, result state, artefact digests and identity.
- CMP-013 verifies bundles offline: schema, digests, signatures, provenance, configuration binding and replay preconditions. Its verdicts are `PASS`, `FAIL`, `INCONCLUSIVE` and `MISSING`; `INCONCLUSIVE`/`MISSING` cannot be treated as acceptance.
- Result state (skipped, failed, unavailable, partial, passed) is stored separately from the recipient's acceptance decision.
- Evidence reuse has an explicit contract (scope, validity, invalidation triggers). Simulation and physical evidence carry distinct environment tags.
- NOT RUN remains the active register's evidence value until actual execution occurs.

## Consequences

- A recipient can verify without trusting the author, which is the core H1 value proposition.
- Evidence schema and canonicalisation become long-lived compatibility surfaces requiring governance.
- Cryptographic signing depends on key management that the security concept must provide.

## Alternatives considered

- Author-signed reports with summary verdicts only: rejected because recipients cannot reproduce or scope-check them.
- Central hosted evidence service: rejected by H0/H1 offline and no-hosted-account requirements.
- Database-backed evidence: rejected for portability and long-term readability; files plus digests are used.

## Requirements addressed

ZARC-VER-001, ZARC-VER-003, ZARC-VER-004, ZARC-VER-006, ZARC-VER-008, ZARC-VER-009, ZARC-VER-022, ZARC-EVD-002, ZARC-EVD-003, ZARC-ENG-005, ZARC-ENG-009, ZARC-R3-VE-04.
