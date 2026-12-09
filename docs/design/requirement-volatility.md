# Requirement volatility measurement

Candidate MAN.6 / #370 increment for the measurement plan in `docs/verification/measurement-plan.md`. Compare two separately retained 5.0.0 register snapshots using the same CSV schema. Supply the full source revision and externally retained SHA-256 of both requirements and clauses for each snapshot.

Run `python -m engineering.tooling.requirements.requirement_volatility --previous-revision OLD_SHA --previous-requirements OLD_REQUIREMENTS --previous-requirements-sha256 OLD_REQ_HASH --previous-clauses OLD_CLAUSES --previous-clauses-sha256 OLD_CLAUSE_HASH --current-revision NEW_SHA --current-requirements NEW_REQUIREMENTS --current-requirements-sha256 NEW_REQ_HASH --current-clauses NEW_CLAUSES --current-clauses-sha256 NEW_CLAUSE_HASH`.

The deterministic JSON separates added, removed, modified, administrative-only and unchanged records by stable identifier for parents and clauses. Changes solely to Status and Evidence are administrative; a mixed change counts as modified. Controlled change count is added plus removed plus modified, not a rate. Exact textual comparison ignores row order, not whitespace within fields. Reject unknown schema, malformed rows, duplicate IDs, orphan clauses and mismatched hashes. Retain the report with both source snapshots and review changes against the change request register. No semantic equivalence, provenance authenticity, signature, approved disposition or acceptance is asserted. Schema migration requires an explicit reviewed mapping rather than this comparator.

Scoped regression: `python -m unittest discover -s tests -p test_requirement_volatility.py`.
