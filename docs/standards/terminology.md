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
| Certification | `certification`, `certified`, `certify`, `certifies` and `certifying` are review words: the audit reports every occurrence for contextual review and grants no exemption. Use them only where a bound certification record exists — the issuing body, the scope, the date and the artifact it covers. At this revision no such record exists for the release assets, the requirements baseline or the product: `verify-distribution-packaging.yml` records signing, provenance attestation and publication as NOT CONFIGURED, and the published release is titled an unsigned engineering candidate. A disclaimer written as a negation ("carries no certification") is admissible; an adjective on an artifact is not. `certificate` names a document object (TLS, X.509, a review certificate) and is deliberately not in the review list, so that security vocabulary is not conflated with a certification claim. |

The audit continues to report every occurrence of these words for contextual review; these definitions are not automatic exemptions. Do not reduce the finding count by suppressing matches, and do not claim independent review based on these rules alone.

## Requirements and contracts

Revise all applicable terminology, including the requirements and their Word and PDF publications. A cryptographic approval authenticates exact bytes, not future edits. Regenerate affected publications, mappings, hashes and approval records together. Until a new valid approval exists, label the revised requirements pending approval. Do not copy an old signature or silently weaken the verifier. Versioned external APIs and schemas may be migrated with explicit compatibility and test coverage; do not silently change their meanings.

## References

Use [Automotive SPICE](https://vda-qmc.de/en/automotive-spice/), [Eclipse SDV](https://sdv.eclipse.org/), [AUTOSAR](https://www.autosar.org/), [COVESA](https://covesa.global/), [ASAM](https://www.asam.net/), [SOAFEE](https://www.soafee.io/), [Zephyr](https://www.zephyrproject.org/), [Renode](https://renode.io/), [QEMU](https://www.qemu.org/), [SIL Kit](https://github.com/vectorgrp/sil-kit), [OpenAPI](https://www.openapis.org/), [C4](https://c4model.com/) and [GitHub](https://docs.github.com/) as vocabulary references, not as evidence of integration or compliance.

## Verification

Run the [repository terminology audit](../../src/engineering/tooling/publication/check_terminology.py) with `python -m engineering publication check-terminology`. Its report inventories every path and text line at a pinned revision, including extracted Word and PDF content. The tool reads each blob from the scanned commit rather than the working tree, records the commit before scanning and reports whether the checkout was clean, so a reference cannot describe a tree that has since changed. The terminology policy and the naming exception register are loaded with duplicate-field rejection and schema, action, duplicate-term and owner validation.

Enforcement fails on filename or directory violations, prohibited phrases, unresolved mapped phrases, or incomplete extraction. That is the whole scope of a passing run: it does not assert that contextual dispositions, acronym introductions or boolean predicate names were reviewed. Context-dependent words remain visible for semantic review. Every occurrence is recorded with its line and its position in the normalized line, and each contextual match records the exact extracted line and its SHA-256 digest, so a reviewer can tie a disposition to the reviewed text and to each instance within it. Counts are grouped by word. A changed line requires renewed review.

The immutable task-register snapshot and the live register preserve one original
checklist summary (`ZL-ZR-GH-1208-C14`) verbatim. Its exact source blob and row
identity are checked before the original mapped phrase is recorded as a retained
historical quotation. The occurrence remains in the audit counts and findings;
only that source quotation is not a current naming violation. Any other use,
changed summary or unpinned snapshot still fails the applicable enforcement gate.
This mechanical provenance classification is not accountable semantic approval.

The controlled acronym inventory is consumed by the scanner. For every Markdown file it reports the first use of an inventory acronym whose expansion is not present on that line, and it refuses an inventory entry without a spelling or an expansion. Those candidates, boolean predicate candidates and heuristic constant/local-variable candidates are retained and counted without blocking enforcement. `--require-review-complete` refuses to report completed semantic review: the automated scan never grants it.

The report writes a new file inside the scanned repository and refuses to overwrite an existing audit report or a tracked file. Automated matching finds candidates; it cannot judge every technical use or visual label. A complete migration requires human or accountable semantic review of every file, documented dispositions, and passing builds, tests, links and traceability. The audit does not confer approval.
