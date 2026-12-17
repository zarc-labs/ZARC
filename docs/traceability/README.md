# ZARC 5.0.0 - Master Traceability Matrix

**Generated directory.** Every file under `reports/`, `mappings/` and
`manifest.json` is rewritten by

```text
python -m engineering evidence master-rtm
```

and verified by

```text
python -m engineering evidence master-rtm --check
```

which fails when a committed file no longer matches the controlled registers at
the current revision. This directory is derived reporting output; the controlled
registers under `docs/requirements/5.0.0/` and the design, architecture, review
and task registers remain authoritative and are never modified here.

## What the matrix contains

One row per obligation at obligation granularity, five row classes tallied in
`manifest.json`:

| Row class | Count | Source |
| --- | ---: | --- |
| `BASELINE_REQUIREMENT` | 380 | `docs/requirements/5.0.0/requirements.csv` |
| `BASELINE_CLAUSE` | 46 | `docs/requirements/5.0.0/clauses.csv` |
| `CROSS_REPO_CANDIDATE` | 161 | `docs/governance/master-task-register.csv` mirror rows (71 ZARC-Studio `STU-*`, 90 OAIF `OAIF-REQ-C*` candidate rows) |

The normalized tables under `mappings/` stay authoritative for individual
edges; the matrix also transcribes the pointer edges verbatim per row (G4-02),
so `stakeholder_need_id`, `source_file` and `test_file` carry semicolon-joined
value sets instead of a single entry:

- `needs-to-requirements.csv`
- `requirements-to-clauses.csv`
- `requirements-to-source.csv` (feeds the RTM `source_file` column)
- `requirements-to-tests.csv` (kinds: `CANDIDATE_TEST_PATH`, `UNIT_SELECTOR`,
  `WORKFLOW_TEST_REF`; the first two path kinds feed the RTM `test_file`
  column. Because the matrix reads this register, the generator refreshes the
  mappings first and `--check` fails if the matrix predates a mapping refresh)
- `requirements-to-architecture.csv` (kinds: `CAPABILITY`, `COMPONENT`,
  `INTERFACE`, `ADR`)
- `requirements-to-evidence.csv` (current state: every obligation `MISSING`)

## Honest-status guarantees

- The baseline is DRAFT with approval PENDING (change request #345, closed 2026-12-08 as the historical terminology CR; formal signing outstanding); no row may claim an
  approved baseline.
- Every trace row records `NOT RUN`; `verification_status` is `NOT_EXECUTED`
  and `evidence_status` is `MISSING` for all baseline rows.
- Candidate links are linkage, not proof: no implementation row claims
  `FULLY_IMPLEMENTED`, and every row's exact assessment disposition is
  preserved in `assessment_disposition`.
- Simulated test paths are never physical verification; HIL-method rows carry
  `physical_verification_status = DEFERRED`.
- Cross-repository rows keep the source register's own status verbatim in
  `source_status` and claim no ZARC-side verification.
- "-" (a single hyphen) marks a field with no honestly recordable value; the
  pointer columns carry only value sets the controlled inputs record, and a
  populated pointer remains linkage, never executed evidence.

## Metrics

`reports/coverage.json` and `reports/traceability-metrics.md` publish every
metric with numerator, denominator, formula and exclusions, the reconciliation
of the TR-05 vs TR-11 census figures (41 vs 95 unlinked requirements;
`native_ecu_fleet`), and the definition-of-done block: with approval PENDING
and zero executed evidence rows, the program cannot claim completion.

## Schema

`schema/master-rtm.schema.json` defines every column, the status
vocabularies, the row classes and the mapping-table dispositions.