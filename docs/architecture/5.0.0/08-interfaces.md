# ARC-008 - Interface inventory and ICD plan

Status: draft. Machine-readable inventory: `interfaces.csv` (28 interfaces).

## 1. Inventory summary

| Group | Interfaces | Provider(s) |
| --- | --- | --- |
| Contract and schema | INT-001, INT-023 | CMP-001, CMP-026 |
| Service execution | INT-002, INT-003, INT-004, INT-028 | CMP-003, CMP-002, CMP-004 |
| Composition | INT-005, INT-006 | CMP-007, CMP-008 |
| Resource and time | INT-027, INT-028 | CMP-006, CMP-004 |
| Timing and evidence | INT-007, INT-008, INT-009 | CMP-005, CMP-012, CMP-013 |
| Verification | INT-010, INT-022 | CMP-014, CMP-027 |
| Safety and security | INT-011, INT-012, INT-013 | CMP-015, CMP-016, CMP-017 |
| Diagnostics and update | INT-013, INT-014 | CMP-017, CMP-018 |
| Host and virtual | INT-015, INT-016, INT-017 | CMP-019, CMP-020, CMP-021 |
| AI | INT-018, INT-019 | CMP-022, CMP-023 |
| Engineering exchange | INT-020, INT-021 | CMP-024, CMP-025 |
| Provenance | INT-024 | CMP-029 |
| Network bindings | INT-025, INT-026 | CMP-010, CMP-011 |

Every interface record contains: ID, name, provider, consumer, purpose, data content, protocol/binding, interaction pattern, timing, error behaviour, security, compatibility, availability, verification and requirements. The CSV is the authoritative interface summary; ICDs elaborate it. The Requirements column lists representative primary and cross-cutting requirement anchors, not an exhaustive allocation list. The generated requirement/clause traceability registers own primary allocations. Each catalog anchor outside its primary allocation requires an explicit secondary rationale in the controlled interface anchor reconciliation record under engineering services design. Secondary anchors do not change component responsibility or acceptance.

## 2. Interface rules

1. A provider may serve many consumers; a consumer may use many interfaces. Providers are named by component ID, consumers by component ID or role. Explicit component endpoints are reciprocal in components.csv. A consumer includes a component using the interface for integration or tooling; it does not imply a new runtime authority. CMP-001 uses the published specification catalog; CMP-003 uses timing telemetry; CMP-009 integrates invocation and events; CMP-030 uses configuration, network bindings and time for reference integration; CMP-002 uses the time interface. Generalized roles remain for other participants. These draft allocations are not approved implementation contracts.
2. The data content field names the semantic payload, not a wire layout. Wire layout belongs to the binding (INT-025/026) or to the ICD.
3. Error behaviour is mandatory. "Undefined" is not an acceptable error behaviour for a selected interface.
4. Compatibility states the versioning rule. Major-incompatible behaviour must refuse, not translate implicitly.
5. Security states the control expected at the boundary, including "none with justification" where applicable.
6. Timing states a bound or a declared class; it may not promise a number the SRS does not fix.
7. Verification names the planned method; it is not a result.

## 3. ICD plan

Each ICD will be a controlled document at detailed design. The architecture fixes its scope and owner now.

| ICD | Interface | Content at detailed design | Owner | Status |
| --- | --- | --- | --- | --- |
| ICD-001 | INT-001 | schema language profile, registry API, version/deprecation rules | Platform | Planned |
| ICD-002 | INT-002 | lifecycle API, state model, fault policy fields | Platform | Planned |
| ICD-003 | INT-003 | invocation API, timeout/error mapping, correlation | Platform | Planned |
| ICD-004 | INT-004 | event API, queue/drop semantics, sequences | Platform | Planned |
| ICD-005 | INT-005 | manifest schema, resolution order, defaults | Platform | Planned |
| ICD-006 | INT-006 | validation report schema and rule catalogue | Platform | Planned |
| ICD-007 | INT-007 | timing record schema, sampling, retention | Verification | Planned |
| ICD-008 | INT-008 | evidence package schema, canonical serialization, signatures | Verification | Planned |
| ICD-009 | INT-009 | verifier CLI/API, verdict semantics | Verification | Planned |
| ICD-010 | INT-010 | fixture API, scenario format, time control | Verification | Planned |
| ICD-011 | INT-011 | supervision API, safe-state signalling | Safety | Planned |
| ICD-012 | INT-012 | security service API and provider abstraction | Security | Planned |
| ICD-013 | INT-013 | update package and activation protocol | Platform/Security | Planned |
| ICD-014 | INT-014 | diagnostic service catalog and session rules | Platform | Planned |
| ICD-015 | INT-015 | host partition and broker integration | Platform | Planned |
| ICD-016 | INT-016 | simulated environment backend API | Verification | Planned |
| ICD-017 | INT-017 | twin exchange schema and VSS mapping | Platform | Planned |
| ICD-018 | INT-018 | AI proposal schema and policy decision record | AI | Planned |
| ICD-019 | INT-019 | model registry schema and authenticity | AI | Planned |
| ICD-020 | INT-020 | adapter mapping model and unsupported-construct report | Programme/Platform | Planned |
| ICD-021 | INT-021 | exchange package schema and exit record | Programme/Platform | Planned |
| ICD-022 | INT-022 | conformance kit API and result schema | Verification | Planned |
| ICD-023 | INT-023 | catalog/JSON publication schema | Programme | Planned |
| ICD-024 | INT-024 | provenance record and SBOM alignment | Quality | Planned |
| ICD-025 | INT-025 | CAN/CAN FD frame mapping and timeout rules | Platform | Planned |
| ICD-026 | INT-026 | Ethernet/SOME/IP/DDS/MQTT binding profiles | Platform | Planned |
| ICD-027 | INT-027 | ownership registry API and arbitration model | Platform | Planned |
| ICD-028 | INT-028 | time API, sync status and uncertainty | Platform | Planned |

## 4. Cross-interface consistency checks

- No interface may duplicate another with a different name; the validator checks ID uniqueness and that referenced components exist.
- Binding-specific interfaces (INT-025/026) inherit the semantics of INT-003/004 and may not redefine types.
- The evidence format (INT-008) is independent of transport; bundles must survive copy between media without re-encoding.
- Security interfaces must be available before dependent services start; the lifecycle manager enforces that ordering.
- INT-012 carries security service calls and, where a product selects monitoring, the monitoring event and response records. Monitoring does not create a new authority path; it reports to the security service and evidence recorder (CR-016).

## 5. Open ICD topics (tracked, not silently assumed)

| Topic | Why open | Tracked in |
| --- | --- | --- |
| Exact schema language and tool support | Technology decision not frozen by SRS | `16-technology-evaluation.md`, CR-003 |
| SOME/IP service-instance lifecycle details | Depends on pinned upstream edition | ICD-026, CR-004 |
| Diagnostic binding selection per profile | Product decision | ICD-014, `24-change-requests.md` |
| Twin protocol binding | Profile selection depends on consumer | ICD-017 |
| Signature/key management format | Depends on product trust chain | ICD-008/013, security concept |
| Security monitoring event and response interface | Scope not explicit in active SRS | INT-012, CR-016 |
| Device attestation evidence format | Scheme not pinned | INT-012, CR-007 |

## 6. CR-003 owner direction

The [semantic contract direction](../../governance/cr-003-semantic-contract-direction.json) records the approved separation of a vendor-neutral semantic schema from versioned binding-specific encodings. JSON Schema draft 2020-12 and the existing JSON, bounded CBOR and proto2 fixture routes are candidate technology selections, not universal wire-format or conformance claims. Complete ICD-001 and selected binding profiles with exact schema, mapping and fixture identities before dispositioning CR-003.
