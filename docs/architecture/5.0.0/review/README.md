# Architecture closure campaign — proposed candidate inputs

This campaign is an AI-assisted engineering review, not independent review.
Source main: cb7caf89cccff5c67e3c459f3a856fedb718d71a; previous requirements tag requirements-v5.0.0 retained as history; re-review ZARC-VER-023 against the active terminology revision.
The architecture identity remains 5.0.0-draft.1. No approval or acceptance is granted.

## Candidate decisions for owner review

The owner confirmed 30 strategic decisions on 2026-12-10; see the [owner decision register](../owner-decisions.json) for the applicable direction and remaining evidence for each CR.

All 17 change requests remain formally Proposed until their named
authority records a disposition. These recommendations avoid changing the SRS.

| CR | Proposed decision or bounded configuration parameter | Required exit evidence |
| --- | --- | --- |
| CR-001 | Keep existing safety acceptance; selected scope checklist includes decomposition, FTTI, interference for every shared resource, reviewed safety manual and traced assumptions. | Safety owner/assessor approves checklist and scope. |
| CR-002 | Platform owner approves exact G1 workload and measurement configuration; retain 10 ms/24 h and 100 ms UART acceptance boundaries and uncertainty as written. | Named workload authority and pinned configuration; physical evidence remains later gate. |
| CR-003 | Separate normative semantic schema from wire encoding. Candidate JSON schema documents with mandatory type/unit/bounds/authority/effect semantics; binding-specific generated codecs and golden vectors. Fixed 20-byte fixture not normative. | Architecture owner selects pinned schema dialect, encoding profiles, generator and compatibility rules. |
| CR-004 | Pin a SOME/IP edition and supported features per admitted binding; register unique service/instance IDs and ownership; reject collisions, mismatch and stale subscriptions. | Approved version/profile and independent peer conformance plan. |
| CR-005 | ISO-TP and DoIP independently selected; common diagnostic authority, separate link lifecycle, quotas and resource owners; coexistence only after admission. | Approved ICD, independent peers and coexistence allocation. |
| CR-006 | Retention and deletion are scoped data-policy parameters, default deny export; retain evidence identity and disposition when lawful. No invented universal duration. | Data/legal owner approves class matrix, locations, retention, access and disposition. |
| CR-007 | Provider-neutral identity/credential contract; pin attestation capabilities, evidence format, trust anchors, rotation and revocation per admitted target; hardware-backed storage when allocated. | Security owner approves profile and provider evidence. |
| CR-008 | Deterministic deny-by-default typed policy predicates for identity, authenticity, compatibility, scope, validity, confidence/uncertainty, budgets and permitted influence. No executable expressions from model output; proposals never self-approve. | Architecture and AI/safety owners approve semantics and negative fixtures. |
| CR-009 | Separate selectable safety and security packs, retain every allocated work product and separately reviewable conclusions. No automatic certification or transfer of product ownership. | Owners approve applicability/ownership checklist against active requirement and clause. |
| CR-010 | Preserve three paid pilot obligations; require signed scope, budget, accountable owner, matched baseline, measured outcomes, independent verdict and published negative results. | Commercial lead approves segment-specific plan; actual pilots remain external. |
| CR-011 | Candidate supported host matrix pins OS/toolchain/resources, offline dependencies, clean machine and no private credentials; retain 30-minute requirement. | Developer experience owner approves host matrix and timed onboarding. |
| CR-012 | Declare independence level, actor, organization, stack, authorship, conflicts and permitted scope; no self-produced peer fixture may satisfy independent acceptance. | Verification owner approves definitions and named independent peer. |
| CR-013 | Record dated legal basis, permitted interface/version/data/use, geographic restrictions, authorized parties, scope and exit. | Adoption/legal owner and independent stakeholder confirm lawful access. |
| CR-014 | Exclusive UART owner and separate console access; any multiplexing requires an explicit admitted design proving isolation and recovery, not an implicit waiver. | Hardware/platform owner approves target-specific arrangement. |
| CR-015 | FMI or equivalent versioned co-simulation profile; explicit solver/time owner, input/output types, ordering, resets and fidelity; tool qualification decided by safety tool-confidence assessment. | Verification/safety owner pins version and admissible use. |
| CR-016 | Recommend a scoped security-monitoring profile only where the product's cybersecurity risk analysis requires it. Define event classes, source identity, timestamp, buffering, authorized access, retention, detection criteria and response interface. Fail closed on unresolved authority; monitoring must not create direct actuation authority. Do not prescribe one detector, universal retention period or claim type approval. | Security board selects the applicable configurations, data-policy owner, monitored threats, required detection/response tests and independently assessed residual risk. If normative scope changes, revise the active requirements and associated clauses and verification plan before approval. |
| CR-017 | Recommend explicit applicability assessment of ISO 21448 (SOTIF) for selected safety-relevant functions where functional insufficiency or foreseeable misuse is relevant, not a blanket requirement on every AI model. Record intended operating domain, triggering conditions, known limits, scenario coverage, interactions with functional safety and residual risk. Preserve the advisory-only AI authority boundary. | Safety board determines product-specific applicability, applicable standard edition, responsibilities, work products and independent assessment criteria; revise the active requirements if normative obligations change. |

## Architecture-blocking review items

- Resolve CR-003, CR-004, CR-005, CR-007, CR-008 and CR-015 at the level
  needed to define interoperable boundaries; bounded profile-specific choices
  are acceptable only when owner, allowed values and admission rules are fixed.
- Resolve CR-001, CR-002, CR-009 and CR-012 as approval and evidence rules.
- Resolve CR-016 and CR-017 with the security and safety boards before making monitoring or SOTIF claims.
- Remaining CRs may be explicit profile/programme parameters only with approved
  ownership and due gates.
- Full semantic audit of 380 requirements and 46 clauses remains open. Machine
  allocation is not sufficient. Review 30 component responsibilities, 28
  interfaces, 20 ADRs and 24 views against actual interactions and failure paths.
- Dependency admission is conditional on exact version, distribution model and
  reviewed per-component obligations. SDK, CARLA/Unreal and vendor NPU terms
  remain open; OpenSSL used in development signatures needs its own inventory.
- Actual independent review and signoff on the final candidate are mandatory.
  No physical test or independent recipient verdict is inferred from SIL.

See [cross-cutting review](cross-cutting-review.md) and ARC-027.
