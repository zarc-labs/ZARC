# ADR-0015 - Read-only engineering adapters and signed exchange packages

Status: Accepted (draft architecture).
Decision owners: Programme Owner, Product Owner.

## Context

ZARC-ENG-001/002/006/007/009/015/017 require source attribution, conflict refusal, independent package verification, unresolved applicability, separation of source evidence from acceptance, reproduction packages and no hosted account. ZARC-R3-AD-01/03/04 require local read-only inspection, documented exit path and independent first-use. ZARC-OUT-002/004 and ZARC-SUP-006/014 require portability and stable identifiers. ZARC-TEC-002 requires alternatives-before-ownership.

## Decision

- CMP-024 imports supported native artefacts read-only, records origin/version/owner/units, and reports unsupported constructs without guessing.
- CMP-025 assembles signed exchange packages binding identity, scope, content digests, decisions and an exit record. Verification is independent (ADR-0008).
- No hosted account, network service or ZARC-specific tooling is required for the H0/H1 path; tools operate offline.
- The exit path preserves the supplier's native workflow and records.
- Native formats remain authoritative on the supplier side; ZARC does not become the system of record for engineering data.

## Consequences

- Adoption is incremental and reversible, which is central to the commercial proposition.
- Adapter coverage becomes the practical adoption limit and must be declared per tool/version.
- Signed packages require key/provenance handling but not a central service.

## Alternatives considered

- Hub-and-spoke hosted platform: rejected by H0/H1 constraints and supplier data rights.
- Requiring suppliers to migrate to ZARC tools: rejected by the native-tool boundary.
- Loose CSV exports without scope binding: rejected because recipients could not verify scope or attribution.

## Requirements addressed

ZARC-ENG-001, ZARC-ENG-002, ZARC-ENG-006, ZARC-ENG-009, ZARC-ENG-017, ZARC-R3-AD-01, ZARC-R3-AD-03, ZARC-R3-AD-04, ZARC-OUT-002, ZARC-SUP-014.
