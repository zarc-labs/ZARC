# ADR-0014 - AI boundary: proposals only, policy-gated, fully traceable

Status: Accepted (draft architecture).
Decision owners: AI Owner, Safety Owner.

## Context

ZARC-ADOPT-054 requires AI-enabled services to remain advisory with no direct physical-resource authority. ZARC-ASR-005 addresses identity and credentials; ZARC-ADOPT-054 prohibits AI physical-resource authority and requires independence of non-AI function; 056-070 require model identity, resource limits, input provenance, output confidence, authenticity, rollback, evaluation, equivalence and drift summaries. ZARC-ENG-024 prohibits AI from granting acceptance verdicts. ZARC-TEC-005 disables unapproved online learning.

## Decision

- AI components produce typed proposals with model identity, confidence/uncertainty, input provenance and limitations (INT-018).
- A policy gate validates model authenticity, runtime/schema compatibility, resource admission and domain constraints before a proposal is offered to any consumer; consumers must still apply their own safety/security policy.
- AI output can never command a physical resource directly and cannot substitute for a safety mechanism, watchdog or acceptance decision.
- Model registry (CMP-023) versions artefacts with intended use, evaluation results and digests; deployment requires approved change impact; online learning is disabled unless explicitly approved.
- Failure, expiry or unavailability of inference leaves independent functions running.

- The external data and evaluation loop is outbound-only: vehicle data exits through INT-017, and an approved model returns through CMP-023 and CMP-022. No external system obtains direct command authority (VIEW-024).

## Consequences

- AI features are additive and degradable; they cannot become a single point of failure.
- Evaluation and drift evidence are mandatory for production model revisions.
- Model and firmware compatibility is maintained as separate version axes.

- "AI-defined vehicle" positioning does not change the authority boundary; SOTIF applicability is tracked as CR-017.

## Alternatives considered

- Direct AI control with safety supervision: rejected because ZARC-ADOPT-054 forbids direct physical-resource authority.
- Unbounded online learning: rejected by ZARC-TEC-005 and change-impact requirements.
- AI-only verification or acceptance: rejected by ZARC-ENG-024 and evidence independence.

## Requirements addressed

ZARC-ASR-005, ZARC-ADOPT-054, ZARC-ADOPT-056, ZARC-ADOPT-059, ZARC-ADOPT-061, ZARC-ADOPT-068, ZARC-ADOPT-070, ZARC-ENG-024, ZARC-TEC-005.
