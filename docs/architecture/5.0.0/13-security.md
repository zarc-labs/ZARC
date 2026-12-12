# ARC-013 - Security architecture

Status: draft. View: VIEW-012.

## 1. Security posture

ZARC defines security mechanisms and lifecycle obligations; it does not claim that any configuration is secure. Security properties depend on approved providers, product-allocated threat analysis and correct operation. Claims in this package are architectural: what the platform enables, enforces and records.

## 2. Threat traceability

Cybersecurity risks are traced to their control allocations (ZARC-ASR-003). The traceability register (ARC-019) carries the allocation; the security review records the mapping. Where a threat has no allocated control, it is an open finding, not an implicit acceptance.

## 3. Identity and credentials

Device identity and credential lifecycle use approved security providers, with hardware-backed storage where allocated (ZARC-ASR-005). Each provider declares its capabilities, credential ownership and regional constraints. The architecture does not assume a specific secure element, HSM or TPM; it requires that the chosen provider's limits are recorded and that application logic sees a stable contract (INT-012).

## 4. Cryptographic agility

Cryptographic provider interfaces support controlled algorithm and key-format migration without changing application logic or silently weakening policy (ZARC-ASR-014). Migration is an update scenario with its own admission, validation and rollback policy. Silent weakening - falling back to a weaker algorithm because the preferred one is unavailable - is a defect, not a degradation mode.

## 5. Secure boot and update

Update admission verifies authenticity, artifact identity, target hardware, configuration and dependency compatibility before activation (ZARC-ASR-006). Anti-rollback epoch, artifact version and compatibility version are distinct (ZARC-ASR-017). Recovery is limited to explicitly approved paths (ZARC-TEC-004). Boot and flash behaviour must be validated per supported configuration (ZARC-ASR-007).

## 6. Network protection

Selected in-vehicle network protection uses approved standards and providers, with key lifecycle, latency and failure policy allocated explicitly (ZARC-NET-011). Security does not exempt a path from timing budgets: protection overhead counts against the path budget.

## 7. Debug and service access

Debug lifecycle, manufacturing access and service recovery create conflicts between safety, security and maintainability. These conflicts are resolved in security review, with approved supply-chain provenance evidence (ZARC-ASR-011). Third-party repair and bodybuilder access conform to product-allocated rights and safety boundaries (ZARC-TEC-008).

## 8. Supply chain and lifecycle

The security lifecycle covers SBOM, coordinated vulnerability disclosure, CVE triage, secure update, key management and incident response (ZARC-SEC-001). Vulnerability disclosure assesses affected versions at component level, assigns accountable remediation and records disposition (ZARC-ADOPT-031). Provenance records are exported through INT-024.

## 9. Runtime security services and evidence

INT-012 exposes security operations (attestation queries, credential operations, policy checks) as contracts with declared authority and failure behaviour. Security-relevant events produce evidence records (INT-008) that the independent verifier (INT-009) can check. Evidence is not accepted merely because it was produced by the platform; the recipient decides (ZARC-EVD-002).

Where a product selects security monitoring, CMP-016 receives monitoring events and exposes response actions through INT-012. Monitoring reports to the security service and evidence recorder; it does not create a direct actuation authority or a second safety path. Scope, retention and response obligations are not explicit in the active SRS and are raised as CR-016. UNECE R155/R156 support is an evidence-interface position, not a type-approval claim (ZARC-ADOPT-026, ZARC-ADOPT-027).

## 10. Boundary between platform and product

The platform enforces allocated security, privacy and assurance boundaries for supported configurations without transferring vehicle-level approval responsibilities to the platform (ZARC-OUT-011). Regional compliance obligations (privacy, export control, homologation, localization) are provided as compliance kits (ZARC-GOV-003) and applied by the product.

## 11. Open security decisions

- Key management provider for each supported configuration: product decision, not fixed here.
- Attestation scheme and its evidence format: open, tracked as CR-007.
- Security monitoring scope, retention and response: open, tracked as CR-016.
- Secure debug policy: product-allocated, with review record required.
- Threat analysis ownership: product safety/security team; ZARC supplies allocation structure only.

## 12. CR-007 owner direction

The [device trust direction](../../governance/cr-007-device-trust-direction.json) records the approved vendor-neutral provider approach, separating virtual development, software development and hardware-backed candidate evidence. The product security owner must select the exact scheme, evidence format and approved configuration. Existing artifact signature verification does not establish device attestation. No silent policy downgrade or inferred qualification is permitted; CR-007 remains open.

## 13. CR-016 owner direction

The [security monitoring direction](../../governance/cr-016-security-monitoring-direction.json) records the approved local-first, configurable defensive monitoring policy and candidate review groups. Monitoring must preserve independently allocated deterministic operation, minimize data and follow CR-006 retention and existing typed authority boundaries. The missing explicit monitoring obligation requires controlled requirements review; no runtime IDS or certification claim is made. CR-016 remains open.
