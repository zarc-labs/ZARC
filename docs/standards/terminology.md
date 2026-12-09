# Engineering terminology standard

Status: first migration increment. These rules govern all tracked content, including existing content. The repository-wide semantic review and directory migration are incomplete. This standard does not confer approval or compliance.

Applies to every tracked path and every line of repository content, including requirements, publications, diagrams, source, configuration, interfaces, tests, documentation, website sources and continuous integration (CI). The same rules apply to contributors and automated coding tools. Approval status is not a terminology exemption.

## Rules

1. Use one name for each concept. Prefer familiar software engineering terms, then established automotive terms, then established software-defined vehicle (SDV) terms.
2. Use simple English and introduce acronyms with their full meaning on first use in a document or user-facing page. Link to the [glossary](../glossary.md).
3. Name software by its responsibility, not by a marketing metaphor. Use nouns for components and verbs for functions.
4. Use the same names in requirements, design, code, tests, reports and the website. Review singular/plural forms and identifiers together.
5. The [machine-readable terminology map](terminology.json) records discouraged phrases and preferred alternatives from the repository standard. A review entry requires checking meaning; it is not permission to change semantics mechanically.
6. Retain precise distinctions: an authentication decision is not authorization; a commanded signal is not a measured signal; integrity verification is not attestation; a test result is not independent product acceptance; conformance is not certification.
7. Do not invent claims about standards compliance, hardware, simulation fidelity or approval.

## Preferred vocabulary

| Area | Preferred words |
| --- | --- |
| Vehicle architecture | Vehicle, ECU, virtual ECU, zonal controller, central compute, sensor, actuator, gateway, vehicle network |
| Software | Application, service, module, component, runtime, middleware, interface, adapter, driver, hardware abstraction layer |
| Communication | Message, event, publisher, subscriber, CAN, CAN FD, LIN, Automotive Ethernet, SOME/IP, DDS, MQTT |
| Data | Vehicle signal, signal mapping, data model, data broker, telemetry, vehicle state, VSS |
| Simulation | Simulator, simulation model, virtual ECU, simulation environment, digital twin, test scenario, co-simulation |
| Testing | Unit test, integration test, system test, regression test, test case, test report, test coverage |
| Safety and security | Functional safety, safety requirement, authentication, authorization, secure boot, HARA, FMEA, TARA, SBOM |
| Deployment | Build, package, container, deployment, release, OTA update, rollback, monitoring, logging, diagnostics |
| AI | AI model, AI agent, inference, training, prediction, decision support, model evaluation |
| Systems engineering | Stakeholder requirement, system requirement, software requirement, architecture, detailed design, traceability, verification, validation |

## Terminology decisions

Use deployment configuration for selected services, capabilities and applicability rules; use service configuration for a particular service. Use evidence package for a collection of records, and verification report for the report alone. These distinctions apply to requirements, schemas, implementation and documentation alike. An existing approval is not a reason to retain confusing terminology. Revise the active baseline and regenerate its publications and approval metadata whenever the text changes.

## Context-sensitive vocabulary

Use the glossary definitions for precise engineering concepts. A broad word match does not establish that the word is incorrect. In particular:

| Context | Rule |
| --- | --- |
| Evidence and conformance | Retain these terms for verification records and specified conformance decisions. Use test results or test report only where the meaning is the same. |
| Admission control | Retain for request authorization and bounded resource or workload decisions. Use configuration validation or selection for a simple configuration check. Do not equate admission with product acceptance. |
| Assurance | Retain for safety/security assurance arguments and assurance levels. Prefer verification or quality checks for ordinary development checks. |
| Canonical serialization | Retain for deterministic byte representations and cryptographic digests; use authoritative source or main register for ordinary document references. |
| Semantic compatibility | Retain for meaning and behavior compatibility, including semantic versioning. Use clear descriptions in introductory pages. |
| Engineering handoff | Retain where transfer of responsibility is material; otherwise use engineering exchange or transfer. |
| Test oracle | Retain when an independent expected-result mechanism matters; use expected results in general explanations. |
| Orchestration | Retain for dependency-aware service or simulation coordination, not as a generic project label. |

The audit continues to report every occurrence of these words for contextual review; these definitions are not automatic exemptions. Do not reduce the finding count by suppressing matches, and do not claim independent review based on these rules alone.

## Requirements and contracts

Revise all applicable terminology, including the requirements and their Word and PDF publications. A cryptographic approval authenticates exact bytes, not future edits. Regenerate affected publications, mappings, hashes and approval records together. Until a new valid approval exists, label the revised requirements pending approval. Do not copy an old signature or silently weaken the verifier. Versioned external APIs and schemas may be migrated with explicit compatibility and test coverage; do not silently change their meanings.

## References

Use [Automotive SPICE](https://vda-qmc.de/en/automotive-spice/), [Eclipse SDV](https://sdv.eclipse.org/), [AUTOSAR](https://www.autosar.org/), [COVESA](https://covesa.global/), [ASAM](https://www.asam.net/), [SOAFEE](https://www.soafee.io/), [Zephyr](https://www.zephyrproject.org/), [Renode](https://renode.io/), [QEMU](https://www.qemu.org/), [SIL Kit](https://github.com/vectorgrp/sil-kit), [OpenAPI](https://www.openapis.org/), [C4](https://c4model.com/) and [GitHub](https://docs.github.com/) as vocabulary references, not as evidence of integration or compliance.

## Verification

Run the [repository terminology audit](../../src/engineering/tooling/publication/check_terminology.py). Its report inventories every path and text line, including extracted Word and PDF content. Enforcement fails on filename or directory violations, prohibited phrases, unresolved mapped phrases, or incomplete extraction. Context-dependent words remain visible for semantic review. Each contextual match records the exact extracted line or path and its SHA-256 digest so a reviewer can tie a disposition to the reviewed text; counts are grouped by word. A changed line requires renewed review. Automated matching finds candidates; it cannot judge every technical use or visual label. A complete migration requires human or accountable semantic review of every file, documented dispositions, and passing builds, tests, links and traceability. The audit does not confer approval.
