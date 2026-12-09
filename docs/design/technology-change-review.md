# ZARC-ENG-030 — portfolio change assessment

Candidate implementation for ZARC-ENG-030, separate from the controlled
requirements and acceptance register. Run before proposing changes to supported
baseline identity or mandatory core scope, alongside ARC-016 and the existing
ARC-024 change process.

Supply a JSON proposal with schema `zarc.technology-change-proposal/1`,
SHA-256 identities for current_baseline, proposed_baseline, current_core and
proposed_core, and a changes list. Each change includes id, trigger
(PROVIDER_OBSOLESCENCE, STANDARD_CHANGE or STAKEHOLDER_REQUIREMENT), source_ref,
source_sha256, source_date and summary. The owner is responsible for identifying
significant changes and for the completeness of the declared trigger inventory.

Run with an empty reviews list to obtain the exact proposal_sha256, then
collect actual review records containing change_id, proposal_sha256, reviewer,
organization, review_date, impact, core_impact, alternatives (one explanation
each for REUSE, DEFER and DEVELOP), decision (one of those three), rationale,
and evidence_sha256. Dates use YYYY-MM-DD. A changed proposal invalidates the
review association. Missing triggers on a changed baseline, missing reviews and
reviews predating their source are holds; malformed inputs are rejected.

```sh
python -m engineering.tooling.governance.technology_change_review --proposal proposal.json --reviews reviews.json --as-of YYYY-MM-DD --output assessment.json
python -m unittest tests.test_technology_change_review -v
```

For artifact-bound review provide all four optional CLI arguments:
`--current-baseline`, `--proposed-baseline`, `--current-core`, and
`--proposed-core`, each naming the corresponding snapshot file. Their actual
SHA-256 digests must match the proposal. Supplying only some arguments or
a mismatched snapshot is refused. When omitted, the report explicitly
records null for verified_artifact_sha256 (metadata-only assessment).
A fresh output path is mandatory: existing reports are never overwritten.
Artifact identity verification does not authenticate approval or prove that
the supplied snapshots are the authoritative controlled baseline.

Exit 1 is a hold; exit 0 means no declared change or review inputs present,
never an approved change. The tool does not verify external evidence,
reviewer authority, actual source completeness or controlled baseline
admission. Accountable program and change owners must complete those steps
through the existing governance process. No physical device is required.
Acceptance remains NOT RUN.

Trace: ZARC-ENG-030 / V-ZARC-ENG-030, candidate software
`src/engineering/tooling/governance/technology_change_review.py`, synthetic regression
`tests/test_technology_change_review.py`. The predefined three trigger
examples and all three dispositions are exercised, with missing, stale,
future, malformed and duplicate review cases. Full integration into the
portfolio admission process and actual reviewed records remain open.
