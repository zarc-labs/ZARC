# Edition 6 change and evidence process (draft)

## Decision authority

The repository maintainers may accept engineering changes. A proposal does not create an industry governing body. Record the responsible organizations and their representatives publicly before claiming multi-party governance. A release decision requires the exact specification commit, pinned verifier, test run and attempt, affected profile and explicit owner decision. This development workflow cannot publish a release.

## Public proposal

Open a specification issue using the fields below. Identify the work items, migration effects, alternatives, rights owner and external dependencies. Link a pull request containing normative text, schema changes, positive and refusal cases and a reproducible integration example. A breaking change requires a new major edition or separately negotiated profile. Unrecognized required features block admission. Never overwrite an earlier decision.

| Field | Required information |
| --- | --- |
| Scope | Stable proposal ID, version, affected work IDs and consumers |
| Semantics | Before and after meaning, compatibility, loss and refusal conditions |
| Evidence | Immutable source and verifier commits, job URL, attempt, transcript hashes |
| Licensing | Origin, permitted use, rights contact and independent review |
| Review | Reviewer identity, affiliation, conflicts, dissent and recorded decision |
| Migration | Forward conversion, unsupported cases, rollback and old reader behavior |

## Independent implementation trial

A separate implementation team receives the specification, portable examples and cases. It must build its own reader or writer without importing the reference verifier. Exchange messages in both directions. Record exact environment, bytes, decoded values, timing scope and refusals. Publish failures as well as successes. Same-team codecs cannot satisfy this requirement. Do not treat generated sample approval fields as real reviewers.

## Evidence decisions

Use work.json to identify the missing evidence for each scoped claim. The generated matrix preserves those items even on successful runs. Require two distinct non-author reviewers for a proposed standard change. Record votes, unresolved objections and recusals. A conflict or missing review keeps the decision pending. Escalate unresolved disagreements to the named maintainers for a public rationale. Re-evaluate the evidence after a material change to the scope, specification, verifier or target. Evidence for one version or platform never transfers implicitly to another.
