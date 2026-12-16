# Programme B — Track B10 report: assurance, AI boundaries and software quality

Branch: `prog-b/b10-assurance-ai` (base `origin/main` 8101c5bd).
Ownership: `docs/governance/prog-b/b10-ownership.json` (committed first).

Honesty statement: every result below is a software-level check run locally
(no network). Nothing here is automotive safety certification, physical system
assurance, on-target validation, or owner acceptance. All requirement records
in `docs/requirements/5.0.0/` remain DRAFT / NOT RUN; the controlled documents
are read-only for this track and their status was not changed. Approval
boundaries (independent review, reviewer allocation, tool policy, deletion and
transfer authority) remain owner-gated external activities.

## 1. Audit of applicable controlled requirements

B10-relevant requirements identified in `requirements.csv` (all `DRAFT`,
evidence `NOT RUN` at base):

| Pillar | Requirement IDs | State at base |
|---|---|---|
| Advisory AI boundary (no physical authority, model admission, budgets, I/O quality, output semantics, authenticity, rollback, drift) | ZARC-ADOPT-054, 056, 057, 058, 059, 061, 062, 067 | Implemented in `src/runtime/core/src/ai_gate.c` + `advisory_inference.c` with headers claiming these IDs; C unit tests exist in `src/runtime/core/tests/` (ctest-only, not locally runnable via pytest) |
| AI-assisted engineering data boundaries | ZARC-ENG-023 | Implemented in `src/engineering/services/policy.py` (`review_external_ai_inputs`) with existing tests |
| AI-generated assessment may not grant acceptance | ZARC-ENG-024, ZARC-VER-019 | Implemented in `engineering.tooling.verification.ai_assessment_review` with existing `tests/test_ai_assessment_review.py` |
| Assurance review / safety work-product records | ZARC-ADOPT-069 structure, tool/function/lifecycle review slots | Implemented in `src/engineering/services/assurance_review.py` with existing tests; independent assessment against ISO/PAS 8800-class references remains external |
| Conformance review chain | ZARC-STD-038 | Implemented in `src/engineering/services/conformance_appeals.py` with existing tests |
| Retention decisions | retention candidate decisions (CR-006 lineage) | Implemented in `src/engineering/services/retention.py` with existing `tests/test_retention.py` |
| Host isolation fixture | selected-host process isolation | Implemented in `src/engineering/services/host_isolation.py` with existing tests |

Audit outcome: the owned mechanisms substantially existed. The genuinely
missing applicable parts were (a) locally runnable automated verification of
the runtime AI boundary modules (previously only reachable through a cmake/ctest
build), and (b) specific defensive/integrity coverage gaps listed below. No
owned production source needed a behavioral change; existing C unit tests for
`ai_gate` and `advisory_inference` were re-verified unchanged.

## 2. Implemented in this track

- `tests/test_b10_ai_boundary_native.py` (new): compiles the owned runtime
  sources `ai_gate.c` and `advisory_inference.c` with a host C compiler
  (same warning discipline as CMake: `-Wall -Wextra -Wpedantic -Werror`) and
  exercises B10 acceptance criteria from pytest with no network: refusal of
  unapproved profiles/models (authenticity, digest integrity, schema, precision,
  epoch), budget refusal by measurement, activation without measurement,
  output policy refusals (non-advisory, provider/model mismatch, confidence
  bounds, staleness, invalidity) with counted refusals, input quality policy
  (missing/stale/out-of-range/mismatched never usable), deterministic
  independence in every inference state including disabled, rollback recovery
  of the last accepted model then explicit disabled state, bounded drift
  summary with retention-bound closure, out-of-scope input refusal, provider
  restart/withdrawal invalidation, and bounded overload refusal.
- `tests/test_b10_assurance_quality.py` (new): closes coverage gaps —
  advisory decision records are integrity-bound (`proposal_sha256`) and
  authority-free; malformed proposal shapes refused; all boundary reasons
  accumulate without granting anything; confidence-floor and time-window
  boundaries; classified-but-unallocated external-AI input is excluded and the
  request holds; a RESTRICTED class cannot enter an approved policy at all;
  public-only input keeps advisory semantics; conformance WITHDRAW validation
  (unallocated actor and unbound observation pin refused, valid withdrawal
  closes the chain without recognition authority); assurance review report
  fingerprints are recomputable, deterministic, and never approving.

## 3. Pre-existing (audited, unchanged)

All owned production sources: `ai_gate.c/.h`, `advisory_inference.c/.h`,
`assurance_review.py`, `policy.py`, `retention.py`, `conformance_appeals.py`,
`host_isolation.py`; plus adjacent non-owned assets `ai_assessment_review`
tooling, `test_ai_assessment_review.py`, dependency advisory/pin tests.

## 4. Test evidence (local, no network)

- New: `python -m pytest tests/test_b10_ai_boundary_native.py tests/test_b10_assurance_quality.py -q` — 12 passed (+6 subtests).
- Targeted: apache policy, AI assessment review, retention, assurance review,
  AI data eligibility, conformance appeals — 38 passed (+43 subtests) combined
  with the new files.
- Owned C modules: `gcc -std=c11 -Wall -Wextra -Wpedantic -Werror` compile and
  run of the existing `test_ai_gate.c` and `test_advisory_inference.c` — both
  PASS (ZARC-AI-GATE PASS, ZARC-ADVISORY-INFERENCE PASS).
- Full suite: see PR body for the `python -m pytest tests -q` total.

## 5. Integration items and honest gaps

1. ZARC-ADOPT-057/054/059 acceptance criteria include on-target measurement
   and target fixtures; B10 verifies the reference gate logic only. On-target
   measurement remains an integration/owner activity.
2. ZARC-ADOPT-069 independent assessment against applicable references
   (ISO/PAS 8800 class) is an external accountable activity; the review-input
   structures exist but no assessment was run.
3. Dependency review automation lives in tooling outside B10 ownership
   (dependency advisory/campaign-pin tests audited only).
4. `drift_delay_ms` in the AI gate profile is documented as an allocated delay
   bound; the implementation reports within that window (immediately). No
   change was made because the existing C unit test pins current semantics.
5. Runtime integrity-record modules (`record_identity.c`, `model_identity.c`)
   are outside B10 ownership; only the owned services' integrity records were
   validated here.

No files outside the declared ownership list were modified.