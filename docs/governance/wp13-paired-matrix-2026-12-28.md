# WP13 paired interoperability acceptance matrix (2026-12-28)

Machine-readable rows: `docs/governance/wp13-paired-matrix-2026-12-28.json` (this file is its
human wrapper). Provenance: `DELEGATED_AGENT_100PCT_WAVE_2026-12-28`; review status NOT_RECORDED
— an agent review is not a human review and nothing here admits, approves, certifies or
qualifies OAIF 5.0.0 or any release. Base: ZARC `main` `afb0c2bd`, branch `impl/wp13-paired-matrix`.

## Posture kept explicit (mandate constraints honoured)
- OAIF 5.0.0 remains `CANDIDATE_INTEGRATION`: `authority.json` untouched (read-only for this
  lane), `release_authorization NOT_GRANTED`, `rights_clearance NOT_RECORDED`; the `oaif/3.0.0`
  interface token and `4.0.0` related-record grammars stay as declared. No production default
  changed; no vendored bytes under `contract/**` written.
- Expectation source: every published verdict is read from the digest-pinned corpus bytes
  (`conformance/semantic-cases.json`, `conformance/evolution-cases.json`, `conformance/vectors`,
  `extensions/register.json`) or from hand-authored independent vectors inside the owned test
  files. Nothing was regenerated from the implementation under test.

## What this wave found and executed
The pinned 5.0.0 corpus already shipped 38 semantic cases and 7 OAIF2-084 evolution cases with
published answers, and no ZARC test scored them (only vendor lists and census comments
referenced them). New suites: `tests/test_wp13_semantic_cases.py`,
`tests/test_wp13_evolution_cases.py`, `tests/test_wp13_export_reimport.py`,
`tests/test_wp13_extensions.py`, `tests/test_wp13_session_replay.py`, and the matrix gate
`tests/test_wp13_matrix_gate.py`.

## Row summary (see the JSON for citations and limits)
| Row | Scenario (mandate 7) | Disposition |
|---|---|---|
| a | export -> import -> unchanged re-export identity | DONE |
| b | Studio-authored edit, intended changes only | PARTIAL (Studio paired run) |
| c | YAML/JSON equivalence, non-ASCII, exact tokens | DONE |
| d | duplicate/unknown/malformed/oversize refusal, no partial state | DONE |
| e | mandatory extension refused, opaque optional preserved | DONE |
| f | named scalars, inheritance, bounds/widening/conflict | DONE (value grammar disclosed) |
| g | evolution change list/class, identity refusal | PARTIAL (classifier is suite-side) |
| h | binding fidelity, explicit limits, gates | PARTIAL (gates unmapped; pin leg done) |
| i | complete/incomplete composition pins | DONE |
| j | synthetic session replay, exact time basis | PARTIAL (Studio side) |
| k | interrupted migration/rollback/repeat import | PARTIAL (Studio side) |
| l | installed distribution, disconnected operation | PARTIAL (wheel-leg hosted job) |

No row is DONE without a test that runs it; PARTIAL rows name their exact missing evidence in
the JSON. A row was never marked green from a skipped or absent run.

## Defects observed while measuring (report-only; not edited — owned elsewhere)
- `src/engineering/integration/oaif/model.py` `Member.to_document()` raises
  `AttributeError: 'Member' object has no attribute 'outcomes'` for an R1-shaped property member
  (measured 2026-12-28). Any consumer round-tripping through `Interface.to_document()` will hit
  it; the WP13 opaque-preservation leg therefore asserts transport through the canonical read
  path instead.

## NEEDS-INTEGRATION (acts this lane may not take)
1. Hosted invocation: add `python -m unittest -v tests.test_wp13_semantic_cases
   tests.test_wp13_evolution_cases tests.test_wp13_export_reimport tests.test_wp13_extensions
   tests.test_wp13_session_replay tests.test_wp13_matrix_gate` to the consumer-contract verification
   job, or rely on the tests/ discovery leg, per the integration lead's choice.
2. Regenerate `docs/verification/test-command-map.{md,json}` (`generate_test_command_map --write`)
   so the committed map includes the six new suites; the read-only `--check` is integration's to
   run in CI afterwards.
3. Audit-snapshot/every-file review register (`docs/governance/audit-snapshots/**`) must be
   refreshed by its generator to carry the new owned paths.
4. Product-side OAIF2-084 classifier entry point (row g) and release-gates format mapping (row h)
   belong to the `integration/oaif` lane; WP13 pins the expectations so the moment those entry
   points exist, the suites can switch from suite-side to product-side scoring.
5. Studio-side acts (rows b, j, k): replay of the pinned fixture and paired edited-declaration run
   live in the Studio-wp13 lane and its hosted jobs.
