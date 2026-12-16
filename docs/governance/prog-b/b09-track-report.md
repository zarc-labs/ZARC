# Programme B — Track B09 report: engineering exchange and supplier interoperability

- Branch: `prog-b/b09-engineering-exchange` (base `8101c5bd`, origin/main)
- Scope statement: the ZARC engineering exchange pipeline is exercised end to end
  across two separately configured synthetic supplier/recipient environments.
  Actual independent organizational adoption remains a separate gate and is not
  claimed, exercised, or implied anywhere in this track.

## 1. Audit of controlled requirements (read-only)

`docs/requirements/5.0.0/requirements.csv` holds 380 requirements; 203 match
exchange/supplier/recipient/package/trace/change/impact/evidence/verification
keywords. The B09-relevant subset for the exchange pipeline:

| Requirement | Stage | Coverage before B09 | Coverage after B09 |
| --- | --- | --- | --- |
| ZARC-VER-001 | bidirectional traceability | existing `trace.py` (need→requirement→design→verification→evidence) | extended by `build_pipeline_trace`: architecture allocation + test-case coverage joined into the structural trace |
| ZARC-VER-008 | canonical requirement catalog | existing workspace roles + validation | unchanged (pre-existing) |
| ZARC-VER-011 | positive/negative/boundary verification | no test-case stage in the exchange pipeline | new `zarc.test-case-plan/1` contract + `case_coverage` with documented approved waivers |
| ZARC-VER-021 | change-impact before release | existing `change_impact.py` | new projection onto components/designs/cases with mandatory re-validation cases |
| ZARC-ENG-004 | before/after configuration identity | implicit via revisions | new explicit `configuration_identity` (before/after SHA-256 pins) |
| ZARC-ENG-006 | recipient verifies identity/origin/integrity/scope | `verify_package.py`, `supplier_evidence_review.py`, `native_recipient_review.py` exist offline | new `run_recipient_pipeline` composes integrity + declared-scope + disclosure + configuration-separation checks into one recipient report |
| ZARC-ENG-009 | source verdict vs recipient decision separation | existing recipient review modules | recipient decision record explicitly carries `source_verdicts_modified: false` |
| ZARC-ENG-007 | unknown applicability unresolved | existing `trace.py` | unchanged (pre-existing, carried into pipeline trace) |
| ZARC-SUP-018 | exchange package contents | existing `package.py` | exercised end to end by the two-environment tests |
| ZARC-EVD-002 | evidence reuse contract | no reuse contract; reuse explicitly not authorized elsewhere | new `artifact_reuse.py`: explicit identity/scope/validity/invalidation-trigger contract, refuse-by-default |
| ZARC-R3-VE-04 | execution states independent of acceptance | existing | unchanged (pre-existing) |
| ZARC-INT-001 / ZARC-ENG-034 | interoperability bindings | existing `studio-bridge/provider-protocol.json` | unchanged; Studio-side consumption recorded as integration item B09-II-02 |

## 2. Pipeline-stage coverage after B09

needs → requirements → architecture → design → test cases → evidence →
traceability → controlled configurations → supplier package → recipient
verification → change-impact → reusable artifacts: every stage is now
exercised by `tests/test_b09_two_environment_workflow.py` end to end
(supplier environment `ENV-SUP-ALPHA`/`CFG-H0-001`; recipients
`ENV-RCV-OMEGA`/`CFG-RCV-700` broad and `ENV-RCV-NARROW`/`CFG-RCV-800` narrow).

## 3. Implemented vs pre-existing vs missing

**Implemented in this track (new files only; no existing file edited):**
- `src/engineering/local_exchange/pipeline.py` — architecture record contract
  (`zarc.architecture/1`), test-case-plan contract (`zarc.test-case-plan/1`),
  derivation helpers, pipeline traceability, change-impact projection with
  configuration identities, and the two-environment supplier/recipient
  orchestrators.
- `src/engineering/local_exchange/artifact_reuse.py` — explicit evidence-reuse
  contracts (ZARC-EVD-002) with refuse-by-default decisions.
- `tests/test_b09_pipeline_stages.py`, `tests/test_b09_pipeline_trace_impact.py`,
  `tests/test_b09_two_environment_workflow.py`, `tests/test_b09_artifact_reuse.py`.
- `docs/governance/prog-b/b09-ownership.json`, this report.

**Pre-existing and untouched:** workspace loading/validation, base traceability,
change-impact assessment, package generation and offline verification,
archive retrieval, one-to-many delivery, recipient review modules, all
`interfaces/schemas/**` files.

**Genuinely missing / deferred (not faked here):**
- Published JSON schemas for the architecture and test-case-plan stages and a
  widened workspace role enum: blocked because every file under
  `interfaces/schemas/` (including `local-engineering/**` and
  `coverage-manifest.json`) is digest-pinned by B02 for cross-repo parity with
  ZARC-Studio. Recorded as integration item B09-II-01; B09 ships the contracts
  as validated in-code schemas following the existing
  `zarc.prepared-pilot-plan/1` / `zarc.supplier-contract/1` pattern.
- Studio-side consumption of the new records: integration item B09-II-02.
- Real supplier/recipient organizational adoption, independent verification,
  certification: separate gate, integration item B09-II-03. All evidence in
  this track is synthetic (`SYNTHETIC_HOST` / derived provenance).

## 4. Files changed

- `docs/governance/prog-b/b09-ownership.json` (new)
- `docs/governance/prog-b/b09-track-report.md` (new)
- `src/engineering/local_exchange/pipeline.py` (new)
- `src/engineering/local_exchange/artifact_reuse.py` (new)
- `tests/test_b09_pipeline_stages.py` (new)
- `tests/test_b09_pipeline_trace_impact.py` (new)
- `tests/test_b09_two_environment_workflow.py` (new)
- `tests/test_b09_artifact_reuse.py` (new)

No prohibited path was touched; `git diff --stat 8101c5bd..HEAD` contains only
the files above.

## 5. Test evidence

Run with the worktree's own `src` on `PYTHONPATH` (the machine's editable
install currently resolves `engineering` to another worktree, `b06`).

- New B09 tests: 34 passed (`tests/test_b09_*.py`).
- `tests/test_apache_policy.py`: passed (2 tests).
- Architecture tests (`tests/test_architecture_*.py`): 30 passed, 29 subtests.
- Regression: `tests/local_exchange` + `tests/test_interfaces_schema_package.py`
  + `tests/test_bidirectional_trace.py`: 316 passed, 3 skipped, 226 subtests.
- Full suite (`PYTHONPATH=src python -m pytest tests -q`, 563 s): 2638 passed,
  134 skipped, 2 failed, 2601 subtests passed. Both failures are
  `tests/test_tooling_layout.py` (`test_inventory`,
  `test_no_legacy_imports_or_script_references`) and reproduce identically on a
  pristine main `8101c5bd` checkout — pre-existing, outside B09 ownership. No
  failure attributable to this branch.

## 6. Honesty statement

No adoption, certification, or independent-verification claim is made. The
workflow demonstrated is synthetic: derived architecture/test-case records are
labelled by provenance, recipient decisions record synthetic agreement to the
received scope only, and cross-configuration evidence reuse is never
authorized by this track.