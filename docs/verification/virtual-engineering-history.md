<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline project revision and experiment history

The ZARC-local envelope `zarc.virtual-engineering-history/1` groups an ordered
sequence of authored project revisions and distinct experiment records. Each
experiment is admitted against its original project document, including the
exact project digest, rather than against the most recent revision. The history
does not represent a source-control repository or a recipient acceptance decision.

The API in `engineering.integration.virtual_engineering_history` provides
`create_history`, `validate_history`, `append_project_revision`,
`append_experiment`, `resolve_historical_experiment`, `export_history` and
`import_history`. Appending returns a new document and retains the old records;
duplicate project digests, duplicate experiment ids, foreign project ids and
experiments referencing an unknown revision are refused. Import recomputes
the ordered revision comparisons, experiment identifiers and summary counts.

`append_unit_edited_experiment` creates a separately identified version of an
existing complete result, changes an exact measurement unit representation and
retains the original record and original project revision. It returns an
unchanged version-1 history envelope plus an explicit source/result derivation
record. The edited representation is not an independent experiment observation.
A project change never marks earlier evidence applicable to a newer revision.
The current revision starts with no results unless records are explicitly
provided for it. The history is not proof of authenticity of imported records.

This is partial implementation evidence for project lifecycle (WP01), result
bookkeeping (WP03/WP07), portable engineering data (WP08) and evidence retention
(WP09). Candidate requirement links: ZARC-ENG-004 (before/after identity) and
ZARC-ENG-007 (unassessed applicability). The acceptance requirements are broader
than these tests; no controlled status is changed.

Staged local verification with Python 3.14.10: nineteen virtual engineering
tests and twenty-five existing OAIF native tests passed. New tests cover
deterministic round trips, immutable revision history, duplicate/refusal paths,
and retention of historical incomplete results. Consolidated hosted verification
and Studio peer verification remain outstanding.
