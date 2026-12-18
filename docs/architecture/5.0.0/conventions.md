# Modelling conventions

This file fixes the identifier and traceability conventions used by every artefact in `docs/architecture/5.0.0/` and enforced by `src/engineering/tooling/architecture/verify_architecture.py`.

## Identifier namespaces

| Prefix | Element | Registry |
| --- | --- | --- |
| `ZARC-...` | Controlled requirement or clause | `docs/requirements/5.0.0/requirements.csv`, `clauses.csv` - never renumbered here |
| `CAP-###` | Capability | `capabilities.csv` |
| `CMP-###` | Architecture component | `components.csv` |
| `INT-###` | Interface | `interfaces.csv` |
| `ADR-####` | Architecture decision | `adr/ADR-####-*.md` |
| `VIEW-###` | Architecture view | `03-stakeholders-views.md`, `views/*.mmd` |
| `NFR-###` | Non-functional allocation | `20-nfr-allocation.md` |
| `RISK-###` | Risk | `23-risks.md` |
| `CR-###` | Change request against the active SRS | `24-change-requests.md` |
| `DEP-###` | External dependency | `25-dependencies-licensing.md` |
| `RF-###` | Review finding | `review-record.md` |

## Trace columns

`traceability/requirements-traceability.csv` contains exactly one row per active requirement:

`Requirement_ID, Scope, Gate, Profile, Capability_ID, Subsystem, Component_ID, Interface_IDs, ADR_IDs, Disposition, Verification_Strategy, Evidence_Plan, Review_Note`

- `Capability_ID` and `Component_ID` use semicolon-separated values when a requirement genuinely spans several elements.
- `Disposition` is one of `COMPONENT`, `PROCESS`, `DOCUMENT`, `OUTCOME`.
- `Interface_IDs`/`ADR_IDs` use `;` separators or `-` when not applicable.
- `Verification_Strategy` is carried over from the active register; it is not a result.
- `Evidence_Plan` names the gate evidence that will eventually satisfy the requirement; it is never an acceptance claim.

## Component implementation status

`components.csv` records, for every component, whether the advertised behaviour is
provided by ZARC material or delegated to an external subsystem. The two columns exist
so an allocation can never silently claim behaviour the native library does not
provide. `src/engineering/tooling/architecture/verify_component_delegation.py` enforces
them; a status label is a declaration of record, not evidence of implementation.

| `Implementation_Status` | Meaning |
| --- | --- |
| `EXTERNAL_DELEGATED` | The defining behaviour is provided by the named external subsystem; the ZARC native library does not provide it. |
| `NOT_IMPLEMENTED` | The declared behaviour has no implementation in this revision. |
| `NATIVE_PROVIDED` | The defining behaviour is provided by ZARC source in this checkout. |
| `PARTIALLY_NATIVE` | Part of the defining behaviour exists in ZARC source; the remainder is delegated. |
| `NOT_ASSESSED` | No implementation-status claim has been recorded or reviewed for this component. This is an open inventory item, never a pass. |

A component in `EXTERNAL_DELEGATED` or `NOT_IMPLEMENTED` must carry a
`Delegation_Qualifier` of exactly this `;`-separated grammar, with every field present
and non-placeholder:

`DELEGATED_TO:<external subsystem>;ALLOCATION_MARKER:<phrase>;ZARC_PROVIDES:<path#symbol ...>;ZARC_DOES_NOT_PROVIDE:<behaviours>;HARDWARE_DEMONSTRATION:NOT RUN`

- `ZARC_PROVIDES` lists concrete `path#symbol` references that must exist in this
  checkout, so the record states what ZARC itself implements.
- `ALLOCATION_MARKER` is the exact phrase every affected traceability row must carry in
  `Review_Note`, which keeps the requirement allocation and the component record in
  agreement.
- `HARDWARE_DEMONSTRATION` is pinned to `NOT RUN`: the delegated behaviour of a
  component is not demonstrated by this repository, and the record may not be quietly
  upgraded.
- `-` is the only permitted qualifier value for statuses outside the delegated set.

## Rules for editing

1. Never edit `traceability/requirements-traceability.csv` by hand; edit `traceability/allocation-rules.csv` (or the override row) and regenerate.
2. Adding a capability/component/interface requires a row in the matching CSV and a definition in the narrative document.
3. Deleting an ADR requires that no trace row references it.
4. Documents referenced from `README.md` must exist; links are validated.
5. Allocating a requirement to a delegated component requires the rule `Note` to carry the component's `ALLOCATION_MARKER`; both are checked by `verify_component_delegation`.
6. A rule whose `Any_Keyword` is empty allocates its whole family without reading any
   requirement. Every requirement it decides is recorded in
   `review/allocation-review.csv` and needs a recorded review disposition before
   `verify-allocation-review` passes. Seeding a row as `UNREVIEWED` is not a sign-off,
   and a disposition must not be entered without stating who or what read the
   requirement: a delegated, agent-executed owner disposition is permitted only when the
   row discloses its delegation, and no such row may be described as an independent
   human review. The recorded delegation counts are recomputed by
   `tests/test_review_provenance_truth.py`.
