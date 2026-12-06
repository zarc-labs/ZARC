# DD-003 — Engineering contract and data model

Status: Draft. Schemas under `interfaces/schemas/local-engineering/`; fixture under `tests/fixtures/local-engineering/`.

## 1. Principles

1. Every record is a UTF-8 JSON object with an explicit schema identifier of the form
   `zarc.<name>/<major>.<minor>.<patch>`.
2. Identity is separate from value: records carry stable IDs, revisions and authority.
3. Source facts and derived facts are distinguishable (`authority_kind`).
4. Unknown, unavailable and not-applicable are distinct states; unknown is never
   silently treated as satisfied.
5. Nothing is accepted merely because it parsed. Schema validity and semantic validity
   are separate results.
6. Digests have distinct domains: source-file and package-artifact pins cover exact bytes; derived object identity uses canonical JSON. Do not substitute one for the other.

## 2. Identifier grammar

| Kind | Pattern | Example |
| --- | --- | --- |
| Workspace | `WS-[A-Z0-9-]+` | `WS-H0-SYNTHETIC-001` |
| Configuration | `CFG-[A-Z0-9-]+` | `CFG-H0-001` |
| Source authority | `SUP-[A-Z0-9-]+` | `SUP-ALPHA` |
| Inventory | `INV-[A-Z0-9-]+` | `INV-ALPHA-001` |
| Item | `ITM-[A-Z0-9-]+` | `ITM-BAT-001` |
| Fact | `FACT-[A-Z0-9-]+` | `FACT-BAT-MAXCHG` |
| Requirement | `REQ-[A-Z0-9-]+` | `REQ-CHARGE-001` |
| Design | `DES-[A-Z0-9-]+` | `DES-CHARGE-001` |
| Verification | `VER-[A-Z0-9-]+` | `VER-CHARGE-001` |
| Evidence | `EVD-[A-Z0-9-]+` | `EVD-CHARGE-001` |
| Change request | `CR-[A-Z0-9-]+` | `CR-H0-001` |
| Conformance declaration | `CD-[A-Z0-9-]+` | `CD-H0-0001` |
| Package | `PKG-H0-<12 hex>` | `PKG-H0-31CEABE8C798` |
| Artifact | `ART-[A-Z0-9_-]+` | `ART-SOURCE_EVIDENCE` |
| View / audit | `VIEW-<ROLE>-<CFG>` | `VIEW-SUPPLIER-EXPORT-CFG-H0-001` |

Identifiers are opaque strings. No meaning may be derived from a prefix other than the
kind checks above.

## 3. Schema catalog (`registry.json`, all 1.0.0)

| Schema | Role | Key content |
| --- | --- | --- |
| `zarc.workspace/1.0.0` | workspace manifest | identity, profiles, revisions, sources, pinned files with digests |
| `zarc.needs/1.0.0` | stakeholder needs | need IDs, statements, owners |
| `zarc.inventory/1.0.0` | versioned inventory | items, facts, typed values, provenance, sensitivity, optional status |
| `zarc.requirements/1.0.0` | requirement subset | requirement IDs, need links, statements, owners |
| `zarc.design/1.0.0` | design allocations | design IDs, requirement links, responsibilities |
| `zarc.verification/1.0.0` | verification records | verification IDs, requirement links, methods |
| `zarc.evidence/1.0.0` | source evidence | evidence IDs, verification links, artifact digest, class, verdict, state |
| `zarc.permissions/1.0.0` | disclosure policy | roles, allowed sensitivities, field classification, audit visibility |
| `zarc.change-request/1.0.0` | controlled change | change ID, revisions, declared changes, owner |
| `zarc.conformance/1.0.0` | conformance declaration | level, profile, configuration, evidence IDs, verdicts, deviations |
| `zarc.exchange-package/1.0.0` | package manifest | package identity, scope, schema registry, artifacts, evidence, decisions, open items, exit record |
| `zarc.case/1.0.0` | test case manifest | workspace pointer, stimulus, expected result, oracle |

Schema resolution is by exact identity. A document whose major version is outside the
supported range is refused (`SCHEMA_INCOMPATIBLE`); an unknown identity is refused
(`SCHEMA_UNKNOWN`); a document whose `$id` does not match the resolved schema is
refused (`SCHEMA_ID_MISMATCH`).

## 4. Entity model

```
workspace 1---* source-authority
workspace 1---* pinned-file (role -> document)
document(role) 1---* record
need 1---* requirement
requirement 1---* design
requirement 1---* verification
verification 1---* evidence
evidence *---1 artifact digest (sha256)
change-request 1---* declared-change (JSON pointer + value)
conformance *---1 profile, configuration, requirement set
package 1---* artifact
package 1---* evidence-claim
package 1---* open-item, decision
```

### 4.1 Fact record

| Field | Meaning | Constraint |
| --- | --- | --- |
| `fact_id` | versioned fact record identity | unique per revision; cross-revision comparison uses the semantic key `(subject_id, attribute)` |
| `subject_id` | item the fact describes | item must exist |
| `attribute` | snake_case attribute name | `^[a-z][a-z0-9_]*$` |
| `value` | typed value | string, number, integer or boolean |
| `unit` | engineering unit when numeric | optional |
| `value_type` | declared type | must match `value` |
| `authority` | which source owns the value | must resolve to a declared source |
| `authority_kind` | `source` or `derived` | derived facts cite `derived_from` |
| `derived_from` | upstream fact IDs | unique |
| `revision` | revision in which the value holds | must be declared |
| `sensitivity` | `public`, `contract`, `restricted` | controls disclosure |
| `optional_status` | `verified`, `not_applicable`, `unknown` | `unknown` yields a warning |
| `note` | free text | non-normative |

### 4.2 Revisions and change

The workspace declares `revisions`, a `baseline_revision` and an `active_revision`.
A change request declares `from_revision`, `to_revision` and a list of changes
(`pointer`, `expected`, `value`). The validator recomputes the fact-level diff between
the two revisions and requires the declaration to match exactly. Any observed
difference that is not declared is `CHANGE_DECLARATION_MISMATCH`.

### 4.3 Evidence versus decision

An evidence record carries the source's `result_state` (`PASS`, `FAIL`, `SKIPPED`,
`UNAVAILABLE`, `PARTIAL`), a free-text `source_verdict`, and an `evidence_class`
(`SYNTHETIC_HOST`, `SUPPLIER_RECORD`, `INDEPENDENT`, `SIL`, `HIL`, `PHYSICAL`). A
recipient decision is never stored in the evidence record. H0 records decisions as
`NOT_RECORDED` or `DEFERRED` only. C1–C3 conformance may not cite synthetic-only
evidence; C0 cites no evidence at all.

## 5. Canonicalisation and digests

- Object keys sorted ascending; no insignificant whitespace; UTF-8; trailing newline
  added only for file output.
- `sha256` is lowercase hex over the canonical bytes.
- The workspace manifest pins each file by its raw-byte SHA-256. Inspection compares
  raw bytes before parsing.
- The package manifest is hashed canonically (excluding nothing) to derive the
  `package_id`; the README carries no absolute path, so package identity is
  location-independent.

## 6. Disclosure contract

A filtered view has `default_visibility: deny`, includes only permitted facts, and
reports `denied_count` plus reason codes. The denial audit is separate and is only
visible at `internal-audit`. A denial entry contains the field reference and reason
but never the value.

## 7. Compatibility rules

- Adding an optional field with a new minor schema version is compatible.
- Removing a field, changing a type or changing meaning requires a major version.
- A workspace pin and a document declaration must agree; disagreement is refused
  rather than migrated automatically.
- The package schema version is independent of the workspace schema versions; the
  package manifest lists both so a verifier can bind them.

## 8. Inventory-reference comparison and inspection integrity (candidate)

For H0-01, the reference may carry explanatory metadata outside the compared
inventory fields. Workspace, configuration and active-revision identities are
required. File records are keyed by path and fact records by fact ID within
an explicitly present revision. Record ordering does not affect the result;
missing revisions (including empty ones), duplicate identities, invalid
record structures and differing canonical records are refused. Difference
messages identify records without including their fact values. Invalid or
unreadable reference JSON yields a failed inspection comparison.

The inspection verdict requires unchanged source snapshots and zero counted
network attempts even when no reference is supplied. Without a reference,
`oracle_match` remains null; a successful inspection is not evidence that an
independent semantic comparison has passed. The application socket guard is
not an operating-system isolation boundary. The separately configured
read-only mount and isolated network namespace remain required for the
applicable H0 evidence. This change supports ZARC-R3-AD-01 and ZARC-INT-002
only in the candidate synthetic scope; no H1 clause or product acceptance is
recorded. Tests: `tests.local_exchange.test_inspection_integrity`.

## 9. Accountable fact provenance (candidate)

For schema-admitted inputs, the H0 validator requires a unique source identifier
with nonempty organization, responsible owner and source revision. Workspace,
inventory and fact authority references must resolve to declared sources.
Inventory and fact identifiers must be unambiguous. Derivation dependencies
must resolve to known facts and form an acyclic graph; unresolved or cyclic
origins block validation. Cross-revision dependencies may be declared explicitly;
this check does not assume that such evidence remains applicable after a change.

The local provenance assessment returns each fact's origin, inventory and file
identity, fact revision, authority kind, declared source owner and source revision
without including fact values. It suppresses resolved records on failure. The
normal workspace validator records the scoped verdict and count, not the entire
local report. It neither authenticates source declarations nor authorizes onward
disclosure. Independent ownership confirmation, conflict resolution and full
ZARC-ENG-001 acceptance remain open. Tests: `tests.local_exchange.test_provenance`.

## 10. Two-source change reconciliation (candidate)

The local pure reconciliation API uses a canonical baseline digest and two
explicit source/revision declarations. Each proposal maps a stable fact key
to a typed value/unit record or null for a deletion. A missing edit is not
a deletion. No-op edits, stale baseline pins, invalid value types and duplicate
declared source identities are refused. Identical concurrent edits and
nonoverlapping edits remain compatible. Differing concurrent edits generate
conflict identities over the baseline, fact key and both source revisions and
values. Each conflict must have a disposition bound to its exact digest with
a declared actor, rationale and selection of left, right or baseline. Unknown
or stale disposition identifiers are refused.

The returned local report preserves both proposals and compatible keys without
mutating input objects. If any conflict is unresolved, no candidate inventory
is returned. A resolved proposal is only READY FOR REVIEW; authentication,
actual workspace admission and acceptance remain NOT VERIFIED or NOT RUN.
The report contains engineering values and is not a recipient-filtered export.
The caller must enforce appropriate data-access policy and independently
verify the actor's authority before using any disposition for admission.
This supports a bounded synthetic portion of ZARC-ENG-002, not an authorized
supplier workflow or full acceptance. Tests:
`tests.local_exchange.test_change_reconciliation`.

## 11. Reciprocal trace integrity (candidate)

Schema-admitted local records are audited for duplicate stable identities,
missing allocations and owners, missing targets and reverse edges between
requirements, design, verification and evidence. Needs use a one-directional
reference in the schema; their existence and orphan status are checked rather
than inventing a reverse field. The conformance declaration must identify the
workspace configuration, requirement set and declared profiles. Evidence scope
must match the configuration and linked verification requirements. The trace
report records structural findings and blocks overall closure on any finding;
row-level evidence outside the requirement scope is not counted as passing.
Missing or nonpassing source evidence remains unresolved, not a structural
schema error solely because it is missing or nonpassing. No source result is
promoted to acceptance. This is bounded H0 structural support for ZARC-VER-001,
not full implementation allocation or independent review. Tests:
`tests.local_exchange.test_trace_integrity`.

## 12. Evidence package correspondence (candidate)

The local offline verifier validates the manifest against its installed
supported exchange-package schema and requires the packaged schema bytes to
match. Every registered schema identifier must correspond to exactly one
parsed schema artifact and its actual byte digest. Duplicate schema and
evidence identities are rejected; every evidence record, claimed or not,
references a declared artifact. The conformance document must be declared in
the manifest with its conformance role and agree with the package configuration,
requirement set, declaration identity, level, evidence references and verdicts.
A missing or failed package verification does not report claims as PASS.
These checks establish bounded structural correspondence, not authenticated
provenance, independent verification, resolved licensing or acceptance.
The existing package generator and schema version are unchanged. Tests:
`tests.local_exchange.test_package_integrity`.
