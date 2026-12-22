# ADR-0011 - Security concept: provider-backed services, fail-closed decisions, no certification claim

Status: Accepted (draft architecture).
Decision owners: Security Owner.

## Context

ZARC-SEC-001 requires allocated security obligations and evidence interfaces. ZARC-ASR-003/004/005/011/014/026/027/029 require risk-to-control traceability, approved intents only, device identity and credential lifecycle, debug lifecycle conflict resolution, crypto provider migration, verified boot, data disposition and access classification. ZARC-ADOPT-026/027/029/030/031 require ISO/SAE 21434 work products, UN R155/R156 evidence support, privacy handling, applicability assessment and vulnerability response.

## Decision

- ZARC allocates security controls and evidence interfaces; it does not claim compliance or certification.
- Identity, key storage, crypto operations and access decisions are provided through CMP-016 over approved providers, hardware-backed where allocated.
- Access is deny-by-default: only approved, authorized intents are admitted; decisions are audited.
- Crypto interfaces abstract algorithms and key formats so migration does not change application logic or silently weaken policy.
- Verified boot, update authenticity, debug lifecycle and data disposition are profile-selected and tied to the product trust chain.
- Vulnerability handling is an organisational process; architecture provides component-level version identity to scope impact.
- Security monitoring, where selected, is allocated to CMP-016 and reports through INT-012; it has no direct actuation authority. Scope and response obligations are not explicit in the active SRS and are raised as CR-016.
- Device attestation is an INT-012 query with a product-selected scheme; the evidence format remains open under CR-007. UNECE R155/R156 support is an evidence-interface position, not a type-approval claim.

## Consequences

- Security-profile evidence is configuration-specific and provider-dependent.
- A weak or missing provider blocks admission rather than degrading silently.
- Key management and provisioning responsibility must be assigned by the product, not assumed by the platform.
- Monitoring and attestation claims are configuration- and provider-specific; a monitoring event is evidence, not proof of a secure state.

## Alternatives considered

- Platform-internal crypto implementation: rejected; providers and certification evidence vary by silicon.
- Optional authentication on internal links: rejected by approved-intent requirements.
- Bundling a compliance claim with the platform: rejected as unsupported.

## Requirements addressed

ZARC-SEC-001, ZARC-ASR-003, ZARC-ASR-004, ZARC-ASR-005, ZARC-ASR-011, ZARC-ASR-014, ZARC-ASR-026, ZARC-ASR-029, ZARC-ADOPT-026, ZARC-ADOPT-027, ZARC-ADOPT-031.
