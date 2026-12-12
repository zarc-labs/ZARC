# ARC-010 - Data and information architecture

Status: draft. View: VIEW-011.

## 1. Data classes

| Class | Examples | Owner | Persistence | Sensitivity |
| --- | --- | --- | --- | --- |
| Engineering facts | requirement IDs, component descriptors, wiring, contracts | supplier / recipient | native tools and exchange packages | contractually scoped |
| Configuration records | manifest, resolved selection, identities | platform | build artefacts and evidence packages | low, but integrity-critical |
| Runtime observations | sensor values, timing, health, faults | controller | bounded buffers/retention | may be personal/vehicle-sensitive |
| Evidence records | verification results, raw observations, digests | verification owner | immutable bundles | disclosure-scoped |
| Model and AI data | model artefacts, evaluation datasets, proposals | AI owner | registry and bundles | rights and privacy constrained |
| Calibration and policy | calibration records, product policy | product | versioned stores | product-confidential |
| Provenance and licence | SBOM-aligned records | quality | release artefacts | public or contract-scoped |

## 2. Data semantics rules

- Every externally visible value carries unit, validity, quality, timestamp and producer identity where meaningful (ZARC-ADOPT-002, ZARC-SYS-004, ZARC-CON-009).
- Sensor samples carry calibration identity and timestamp (ZARC-ADOPT-002); actuator commands are bounded semantic services with feedback (ZARC-ADOPT-003).
- Ordered streams carry producer epoch and sequence so consumers detect gaps and reuse (ZARC-TEC-013, ZARC-CON-015).
- Snapshots and events reconcile generations; a snapshot without a generation is invalid (ZARC-CON-015).
- Signal conversion preserves type, scale, units, timestamp, quality and unavailable-state meaning (ZARC-SVC-021, ZARC-CON-022).
- Unknown mandatory values are rejected; unknown applicability is unresolved, not accepted (ZARC-CON-004, ZARC-ENG-007).

## 3. Evidence information model

An evidence item contains:

1. identity of the producing organisation and tool version;
2. requirement ID, clause ID, verification ID and method;
3. configuration digest (manifest, build, target);
4. environment (physical, SIL, HIL, host) and model limits;
5. raw observations and artefact digests;
6. result state (skipped, failed, unavailable, partial, passed);
7. validity boundaries, invalidation triggers and disclosure scope;
8. signatures and provenance chain.

Recipient acceptance is a separate record, never merged into the source evidence (ZARC-ENG-009, ZARC-R3-VE-04).

## 4. Retention and lifecycle

- Runtime logs, faults, telemetry and traces have allocated retention, priority, sampling and resource limits (ZARC-SVC-009).
- Diagnostic event enable/storage conditions are configured and enforced (ZARC-SVC-025).
- Persistent blocks declare consistency, schema version, defaults, integrity and storage-specific limits (ZARC-SVC-010).
- Personal/sensitive data follows purpose, minimisation, retention, access and deletion policy where selected (ZARC-ADOPT-029).
- Replacement/decommissioning disposes of retained data, credentials and identity bindings per approved policy (ZARC-ASR-027).

### CR-006 owner direction and candidate rule

The [owner direction](../../governance/cr-006-retention-direction.json) confirms local-first data, default-deny external transmission, deployment-configured class durations and expiry disposal only for eligible non-required records. Required evidence, active records and legal holds are protected. The pure candidate evaluator `engineering.services.retention.assess_expiry` does not delete or disclose; trusted storage must recheck approved policy, exact identity and holds before any mutation. No universal legal duration or completed CR disposition is asserted.

## 5. Data exchange and portability

- Exchange packages bind identity, scope, content digests, decisions and exit records (INT-021); they are self-contained and offline-verifiable.
- Stable requirement, configuration, test and evidence identifiers survive version changes (ZARC-SUP-014).
- Redacted/derived packages retain auditable supersession, expiry and attribution (ZARC-STD-031).
- VSS-mapped vehicle signals use stable identifiers and schema-evolution rules (ZARC-ADOPT-019); twin exchange reuses those mappings (INT-017).
- The AI data and evaluation loop is outbound-only: training or evaluation data leaves under the same disclosure controls as telemetry, external MLOps is outside ZARC, and an approved model returns through the model registry and policy gate (VIEW-024). No inbound data path bypasses the gate.

## 6. Data quality and source attribution

- Every imported fact records origin, version and responsible owner (ZARC-ENG-001).
- Conflicting independently revised inputs are refused, not merged silently (ZARC-ENG-002).
- Evidence validity boundaries and invalidation triggers are declared (ZARC-ENG-005).
- AI inputs carry provenance, quality, units, age and preprocessing identity; missing or out-of-scope input is reported as unavailable or low confidence (ZARC-ADOPT-058).

## 7. Privacy and legal boundaries

ZARC does not decide the right to disclose or reuse. The architecture enforces allocated access boundaries (ZARC-ENG-018, ZARC-ASR-029) and records disclosure scope; legal sufficiency remains with the organisations. Regional compliance kits are a programme document obligation (ZARC-GOV-003), not a runtime feature.

## 8. Open data issues

| Issue | Status | Tracking |
| --- | --- | --- |
| Canonicalisation format for cross-platform hashing | Assumption A-03; to be proven | RISK-004 |
| Evidence schema long-term compatibility | Design rule, no implementation yet | ADR-0008 |
| Dataset rights for AI evaluation | Product/legal decision | CR-006 |
| Twin schema binding | Profile decision | ICD-017 |
