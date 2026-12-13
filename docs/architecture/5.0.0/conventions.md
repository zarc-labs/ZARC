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

`traceability.csv` contains exactly one row per active requirement:

`Requirement_ID, Scope, Gate, Profile, Capability_ID, Subsystem, Component_ID, Interface_IDs, ADR_IDs, Disposition, Verification_Strategy, Evidence_Plan, Review_Note`

- `Capability_ID` and `Component_ID` use semicolon-separated values when a requirement genuinely spans several elements.
- `Disposition` is one of `COMPONENT`, `PROCESS`, `DOCUMENT`, `OUTCOME`.
- `Interface_IDs`/`ADR_IDs` use `;` separators or `-` when not applicable.
- `Verification_Strategy` is carried over from the active register; it is not a result.
- `Evidence_Plan` names the gate evidence that will eventually satisfy the requirement; it is never an acceptance claim.

## Rules for editing

1. Never edit `traceability.csv` by hand; edit `allocation-rules.csv` (or the override row) and regenerate.
2. Adding a capability/component/interface requires a row in the matching CSV and a definition in the narrative document.
3. Deleting an ADR requires that no trace row references it.
4. Documents referenced from `README.md` must exist; links are validated.
5. A rule whose `Any_Keyword` is empty allocates its whole family without reading any
   requirement. Every requirement it decides is recorded in
   `review/allocation-review.csv` and needs a named review disposition before
   `verify-allocation-review` passes. Seeding a row as `UNREVIEWED` is not a sign-off,
   and a sign-off must not be entered without a reviewer who read the requirement.
