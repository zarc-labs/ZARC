# ARC-024 - Requirements change-request register

Status: draft.

## 1. Rules

The active SRS terminology revision is pending approval; this architecture register does not independently modify the requirements. When architecture work exposes an ambiguity, omission, contradiction or infeasibility, it is recorded here with evidence. A CR is a proposal to the requirements owner; it is not a decision. Status values: **Open** (recorded, no disposition), **Proposed** (architecture recommendation attached), **Dispositioned** (requirements board decided, record updated), **Withdrawn**.

No requirement text in this repository has been changed to make a CR disappear.

The [owner decision register](owner-decisions.json) records the confirmed strategic direction and remaining closure evidence for each of the 17 proposals. On 2026-12-17 the requirements owner, acting under the delegation recorded in [docs/governance/delegated-decisions-2026-12-17.md](../../governance/delegated-decisions-2026-12-17.md), completed the disposition step (§4 step 2 and step 4) for all 17 change requests: 15 accepted for the 5.1.0 lane and 2 deferred with named external dependencies. This is a formal owner disposition of each CR; it approves no requirement-text change, and §4 step 3 (a new baseline revision through the controlled change process, ZARC-R3-GV-07) remains outstanding for the 5.1.0 lane.

## 2. Register

| ID | Type | Affected | Issue | Evidence | Impact if unresolved | Proposed disposition | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CR-001 | Ambiguity | ZARC-SAF-001 | "ASIL-ready" has existing acceptance criteria but the architecture lacks the detailed work-product checklist | ARC-012; ZARC-SAF-001 requires independent assessment, shared-resource interference evidence and reviewed traceable assumptions | Safety profile cannot be accepted or rejected objectively | Operationalize the existing acceptance criteria in a readiness checklist; do not rewrite the active requirement | Requirements board | Dispositioned |
| CR-002 | Ambiguity | ZARC-RT-010, ZARC-RT-011 | 10 ms workload reapproval and 100 ms companion UART measurement need approved configuration identities and authority; the SRS already specifies the measurement boundaries | ARC-020 NFR-001/002; SRS text | Timing claims cannot be baselined | Pin each workload and named approval role using the existing SRS acceptance procedures | Requirements board | Dispositioned |
| CR-003 | Omission | ZARC-CON-001..023 | The contract schema language and encoding are not pinned | ARC-008 open topics; interfaces.csv | Each binding could invent a schema dialect, breaking portability | Select one schema language and one encoding family per binding, with a conformance kit | Architecture board | Dispositioned |
| CR-004 | Omission | ZARC-CON-021, ZARC-HOST-006 | SOME/IP binding version/profile and service-ID allocation authority are not pinned | ARC-008, ARC-009 | Interop with independent peers cannot be claimed | Pin SOME/IP revision and ID range policy per deployment | Architecture board | Dispositioned |
| CR-005 | Ambiguity | ZARC-CON-019, ZARC-CON-020 | Both ISO-TP and DoIP are admitted "selected" diagnostics, but selection criteria and coexistence on one target are not stated | ARC-008 diagnostic binding topic | Diagnostic architecture could double footprint or conflict on authority | State per-profile diagnostic binding and transition rules | Requirements board | Dispositioned |
| CR-006 | Omission | ZARC-VER-004, ZARC-HOST-014, ZARC-EVD-002 | Retention duration and deletion rules for evidence records and telemetry are unspecified | ARC-010 data issues; RISK-004 | Privacy compliance and evidence reuse cannot be bounded | Define retention classes and minimum/maximum durations per data class | Data owner + legal | Dispositioned |
| CR-007 | Omission | ZARC-ASR-005 | Attestation scheme and evidence format for device identity are unspecified | ARC-013 open decisions | Security claims and host trust decisions have no fixed evidence shape | Allocate an attestation profile per configuration with an evidence schema | Security board | Dispositioned |
| CR-008 | Omission | ZARC-ADOPT-054, ZARC-OUT-014 | The policy gate's expression language and configurability boundary are unspecified | ARC-015 open items | Different products could implement incompatible gates; review cannot compare them | Define a minimal gate predicate set and a review checklist | Architecture board | Dispositioned |
| CR-009 | Ambiguity | ZARC-EVD-003 | "Certification evidence pack" could be read as the product's safety/security case rather than a platform evidence subset | ARC-012, ARC-013 | Risk of over-claiming compliance (RISK-019) | Preserve all allocated work products and separately selectable safety/security evidence scopes; product-level case ownership does not remove the platform obligations | Requirements board | Dispositioned |
| CR-010 | Ambiguity | ZARC-ADP-001 | "Paid pilots" lack timing, minimum contract value and acceptance criteria | ARC-026 | Commercial gate cannot be evaluated | Define pilot acceptance per segment before the gate | Commercial lead | Dispositioned |
| CR-011 | Ambiguity | ZARC-DX-001 | "Supported host" is undefined (OS versions, hardware, network assumptions) | ARC-016, ARC-020 NFR-023 | The 30-minute claim is untestable | Publish a host support matrix used by the timed run | Developer experience lead | Dispositioned |
| CR-012 | Ambiguity | ZARC-NET-001 | "Independent peer" is undefined (different vendor? different stack? different team?) | ARC-009 | Interop evidence could be self-referential | Define independence levels for interop evidence | Verification lead | Dispositioned |
| CR-013 | Ambiguity | ZARC-R3-GV-04 | "Lawful interface access" has no evidence standard | ARC-027 H1 review | Handoff claims could rest on assumptions | Require a dated legal-access record per interface | Adoption lead | Dispositioned |
| CR-014 | Ambiguity | ZARC-CON-017 | "Separate console access" is not defined for targets with a single debug UART | ARC-007 | Lab and manufacturing workflows could conflict | State the allowed multiplexing policy per target class | Hardware lead | Dispositioned |
| CR-015 | Omission | ZARC-VER-014 | The FMI version and the tool qualification expectation for safety-related co-simulation are unspecified | ARC-014 open items | Safety-related simulation evidence could be inadmissible | Pin FMI version per profile and state qualification needs | Verification lead | Dispositioned |
| CR-016 | Omission | ZARC-ASR-003, ZARC-SEC-001 | Security monitoring and intrusion detection are allocated as controls but no explicit requirement defines scope, telemetry or response obligations | ARC-013, ARC-029; no explicit IDS clause in the active SRS | Monitoring implementations could diverge and cannot be compared or accepted consistently | Allocate monitoring scope, retention and response interfaces under CMP-016/INT-012 | Security board | Dispositioned |
| CR-017 | Omission | ZARC-ADOPT-069, ZARC-SAF-001 | ISO 21448/SOTIF is used as an analysis lens but the SRS does not state whether SOTIF work products are required for AI-enabled functions | ARC-012, ARC-015, ARC-029 | Products could omit SOTIF analysis or overclaim it without a common expectation | State SOTIF applicability per safety-relevant AI profile and evidence expectation | Safety board | Dispositioned |

## 3. Contradiction check

No direct contradiction between active requirements was found during allocation of all 380 requirements and 46 clauses. Cases that looked contradictory were conditional ("selected", "applicable", "allocated") and are recorded as ambiguities above rather than contradictions. If a genuine contradiction is later found, it is added here with the two clause references and is not resolved by architecture fiat.

## 4. Process

1. Architecture work records a CR with evidence and a proposed disposition.
2. The requirements owner evaluates impact against the active requirements revision and decides.
3. If approved, a new baseline revision is produced through the approved change process (ZARC-R3-GV-07) with immutable publication identity.
4. This register is updated to Dispositioned with the decision reference.

Until step 3 completes, the active revision and every hash in `baseline.json` identify the controlled draft or approved baseline, as applicable.
