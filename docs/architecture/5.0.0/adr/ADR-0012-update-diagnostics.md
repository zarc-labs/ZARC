# ADR-0012 - Optional update, integrity and diagnostics services

Status: Accepted (draft architecture).
Decision owners: Platform Owner, Product Owner.

## Context

ZARC-ASR-006/007/017/019/030 require update authenticity and compatibility admission, recovery validation, version separation and state-schema compatibility. ZARC-CON-019/020/033 require diagnostic exchange profiles; ZARC-SVC-008/009/015/016/025/026 require diagnostic records, retention and session semantics; ZARC-ADOPT-028/038 require multi-controller update coordination and API deprecation policy.

## Decision

- Update and diagnostics are optional profile services, not core boot dependencies (P-UPDATE, P-DIAG).
- CMP-017 verifies signed update packages for authenticity, target, configuration and dependency compatibility before staged activation; rollback status is reported. Recovery paths are allow-listed.
- CMP-018 exposes fault records, health and diagnostic sessions through a declared binding (e.g., ISO-TP/DoIP/UDS-like or SOVD), with configured retention and availability policy.
- Update policy distinguishes artefact version, compatibility version and anti-rollback counter.
- Multi-controller update coordination is a product-level plan; the platform exposes readiness and dependency state.

## Consequences

- Core images remain small and boot deterministically when update/diagnostics profiles are absent.
- Diagnostic and update evidence is profile-specific and testable.
- Update state schemas become compatibility surfaces requiring migration tests.

## Alternatives considered

- Update service in the mandatory core: rejected for footprint and attack surface.
- Diagnostics owned by each service: rejected because fault correlation and retention would fragment.
- A/B images as the only strategy: rejected because supported activation configurations vary with storage and boot.

## Requirements addressed

ZARC-ASR-006, ZARC-ASR-007, ZARC-ASR-017, ZARC-ASR-019, ZARC-ASR-030, ZARC-CON-019, ZARC-CON-020, ZARC-SVC-016, ZARC-SVC-025, ZARC-ADOPT-028.

## CR-005 owner direction

The [diagnostic binding direction](../../../governance/cr-005-diagnostic-binding-direction.json) records the approved selectable ISO-TP and DoIP approach. The candidate selection matrix separates neither, either and both bindings and preserves product-owned diagnostic authority. Coexistence and transitions require explicit configuration allocation and applicable evidence; selection does not imply live write access or standardized conformance. CR-005 was dispositioned for the 5.1.0 lane on 2026-12-17 (docs/governance/delegated-decisions-2026-12-17.md §3); the detailed design and verification above remain outstanding.
