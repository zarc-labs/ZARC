# ADR-0016 - Governance records in-repo, machine-checked

Status: Accepted (draft architecture).
Decision owners: Quality Owner, Programme Owner.

## Context

ZARC-R3-GV-04..07, ZARC-GOV-001..003, ZARC-VER-001/008/021/022 and ZARC-STD-002/003/039 require controlled baselines, change reconciliation, review independence, public governance and conformance-mark control. The current repository already binds the active requirements with hashes and signatures.

## Decision

- Controlled records live in the repository: baseline binding, change requests, review findings, approvals, deviations and traceability.
- A verifier checks hashes, signatures, counts and references; architecture checks are separate but run in the same pipeline.
- Requirements changes are proposed as change requests and never applied inside an architecture change.
- Review independence is recorded per acceptance verdict; the architecture package itself records that no independent human approval has occurred yet.
- Publication artefacts (site, catalog) are generated from the controlled records, not hand-edited.

## Consequences

- Governance is reproducible and reviewable, but requires discipline in every change.
- Machine checks can prove structure and integrity, not judgement; human approval remains mandatory.
- Public governance obligations (voting, IP policy) are process commitments outside code; they are allocated to documents and owners, not simulated here.

## Alternatives considered

- External document management: rejected for the baseline because the approved binding is already hash-bound in Git.
- Wiki-only records: rejected because they are not reviewable with the same integrity guarantees.
- Treating CI green as approval: rejected; CI is evidence of form, not of engineering judgement.

## Requirements addressed

ZARC-R3-GV-04, ZARC-R3-GV-05, ZARC-R3-GV-06, ZARC-R3-GV-07, ZARC-GOV-001, ZARC-VER-021, ZARC-VER-022, ZARC-STD-003, ZARC-STD-039.
