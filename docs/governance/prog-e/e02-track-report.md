# E02 Track Report — ZARC–OAIF integration (Programme E, Wave 1)

Branch `prog-e/e02-zarc-oaif-integration`, base ZARC `origin/main 8101c5bd`.
Worktree `C:\workspace\prog-e-wt\e02`. Sibling OAIF checkout
`C:/workspace/OAIF` (main `8b700b6`) used strictly read-only.

This report follows the Programme E honesty rule: no fabricated tests,
measurements or results. Approval, acceptance, certification, marketplace
participation and physical qualification remain owner-gated or deferred.
Anything not executable on the current trees is recorded PENDING (naming the
prerequisite) or NOT RUN (naming the missing dependency).

## 1. Audit — plan §7.2 target → current state → implemented → remaining

### Target (plan §7.2)

Connect approved OAIF semantics to ZARC's runtime through complete typed
interfaces, native bindings, lifecycle behavior, observation handling,
negotiation and communication adapters. Existing synthetic OAIF review
integrations should evolve into qualified software consumers rather than
remaining isolated demonstration modules.

### Current state at base `8101c5bd`

ZARC main contains synthetic OAIF *producer/review* integrations only:

- `src/engineering/simulation/oaif_review.py`, `oaif_host_review.py`,
  `oaif_collection_review.py` project pinned ZARC evidence into OAIF draft
  review contracts (`draft.oaif.diagnostic-correlation/1`,
  `draft.oaif.resource-measurement/1`), each marked `normative_admission:
  false`, `acceptance: "NOT RUN"`.
- `src/engineering/tooling/verification/check_oaif_consumer_review.py` plus the
  `oaif_*` numeric/governed-history/provider-graph/mapping companions run
  offline cross-repository review over pinned checkouts.
- Committed fixtures under `tests/simulation/test_oaif_*.py` and
  `tests/test_oaif_consumer_review.py`.

These are producer-side and review-side. The consumer direction required by
§7.2 — ZARC admitting, sequencing, driving lifecycle for and negotiating OAIF
contracts as a typed *consumer* — did not exist. No OAIF contract carries
normative admission (Programme D running), so "approved OAIF semantics" is
absent.

### Implemented by this track (new files only)

New package `src/engineering/integration/oaif_consumer/`:

- `contracts.py` — read-only OAIF surface resolution via `OAIF_ROOT`
  (default `../../OAIF`), explicit SKIP-with-reason when absent, SHA-256
  provenance for schema/spec/vector/registry files, best-effort OAIF HEAD
  commit from local `.git`, and MIT candidate `0.1.0-candidate.1` comparison
  with self-declared delivery digest re-verification.
- `observation.py` — typed admission of `draft.oaif.observation/1` and
  `draft.oaif.observation-envelope/1`; clock projection; declared-domain
  freshness; bounded explicit stream sequencing (refusals preserve state).
- `lifecycle.py` — review-only `draft.oaif.clock-quality/1`,
  `draft.oaif.record-sequence/1` and `draft.oaif.service-lifecycle/1` models;
  no clock I/O, no vehicle effects, refusal never mutates state.
- `negotiation.py` — `draft.oaif.compatibility/1` and
  `draft.oaif.negotiated-admission/1`; consumer endpoint declaration;
  `admit_with_context` (unsupported selections refused, never coerced).
- `report.py` — fixed draft/non-normative markers + canonical content digest.
- `consumer.py` — `OaifConsumer` facade; degrades to SKIP with reason.

Tests `tests/test_e02_oaif_consumer.py` (in-process fixtures, no checkout) and
`tests/test_e02_oaif_contract_surface.py` (real sibling-checkout review
vectors; SKIP with reason when absent). Docs
`docs/governance/prog-e/e02-zarc-oaif.md`, `e02-ownership.json`, this report.

The integration was validated against the sibling checkout's own review
vectors: 38 observation, 10 envelope, 5 negotiated-admission, and the
stateful clock/sequence/service/compatibility sections all agree with the
`expected` fields (see §2 and §3).

### Remaining / PENDING

- PENDING — Programme D OAIF normative admission. Until it lands, no output of
  this package is approved semantics; qualified-consumer status is NOT claimed.
- PENDING — merged B/C increments for integrated execution beyond current
  trees (Wave-1 rule).
- NOT RUN — native bindings, communication/transport adapters, hardware or
  emulator execution, and independent organizational review (no dependency in
  this track; §3 names them).

## 2. Gate totals (verbatim)

Targeted pytest, `PYTHONPATH=src` from the worktree root:

```
$ PYTHONPATH=src python -m pytest tests/test_e02_oaif_consumer.py tests/test_e02_oaif_contract_surface.py -q
......................................................                   [100%]
54 passed in 2.10s
```

Full suite (background, `PYTHONPATH=src`): the documented baseline suite is the
`tests/` tree (~2600 passed / ~147 skipped, exactly the 2 pre-existing
`test_tooling_layout` failures). A bare repo-root `pytest` instead collects the
`simulation/` tree and is interrupted by 7 PRE-EXISTING collection errors that
are unrelated to E02 (no E02 file touches `simulation/`): duplicate
`test_run.py` basenames across `simulation/os-profiles`,
`simulation/peripheral-models` and `simulation/virtual-lab/target-boot`
(import-file-mismatch, no `__init__.py`) and `simulation/.../session.py`
importing `PROFILES` from a `run.py` that does not define it. Each `simulation/`
test file collects fine individually (e.g. `simulation/os-profiles/test_run.py`
→ 3 tests), confirming the errors are a repo-root collection artifact, not a
regression. The canonical `tests/` run is reported verbatim in §2a.

### 2a. Full-suite verbatim totals

Run 1 — head `537f351b`, integrator background run (full log captured,
under concurrent Programme D/E host load, 13-minute wall time):

```
FAILED tests/test_distribution_packaging.py::PackagingBoundaryTests::test_discovery_matches_the_recorded_public_surface
FAILED tests/test_package_layering.py::CommittedModelTests::test_documentation_block_matches_generated_census
FAILED tests/test_package_layering.py::CommittedModelTests::test_model_is_an_exhaustive_allowlist_without_wildcards
FAILED tests/test_package_layering.py::CommittedModelTests::test_real_tree_agrees_with_committed_model
FAILED tests/test_package_layering.py::ReproducibilityTests::test_the_repository_checkout_satisfies_the_replacement_gate
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_inventory - Ass...
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_no_legacy_imports_or_script_references
7 failed, 2653 passed, 134 skipped, 3 warnings, 2601 subtests passed in 776.96s (0:12:56)
```

Attribution (load-flake rule — every non-baseline failure re-run standalone
on the branch before attribution): all 5 non-baseline failures reproduce
standalone (`5 failed, 35 passed in 9.10s`) — deterministic, not load
flakes. Cause: this track creates the new `src/engineering/integration`
package (plan-prescribed location), and the committed 5.0.0 architecture
surface (`docs/architecture/5.0.0/package-layering.json` declares exactly
`local_exchange, pipeline, platform, services, simulation, tooling`;
`docs/guides/python-packaging-boundary.md` records the published surface)
predates it. Two distinct violations:

1. An `integration` -> `local_exchange` import edge (2 statements importing
   `serialization.sha256_object`) — FIXED within ownership (see §2a.1).
2. The undeclared package set itself — NOT fixable within this track's
   new-files-only ownership: the layering gate demands
   `package-layering --update` and the packaging gate demands the
   boundary-document change. Declaring a new architecture layer is an
   owner/architecture decision → integration item #7 below.

### 2a.1 In-ownership remediation (integrator, post-run-1)

`contracts.py` and `report.py` (both E02-owned) no longer import
`engineering.local_exchange.serialization`. `sha256_object` is mirrored
locally with byte-identical canonical encoding (sorted keys, compact
separators, `ensure_ascii=False`, `allow_nan=False`, UTF-8) so recorded
digests stay interchangeable; parity verified programmatically
(`local(v) == ref(v)` → True on a nested unicode payload). Re-verification:

```
$ PYTHONPATH=src python -m pytest tests/test_e02_oaif_consumer.py tests/test_e02_oaif_contract_surface.py -q
54 passed in 0.67s
$ PYTHONPATH=src python -m pytest tests/test_package_layering.py tests/test_distribution_packaging.py -q
2 failed, 53 passed, 1 warning, 12 subtests passed in 46.83s
```

The 2 remaining failures are exactly the controlled-document ones
(`test_the_repository_checkout_satisfies_the_replacement_gate` →
"committed model disagrees with the measured census; run
`package-layering --update`"; `test_discovery_matches_the_recorded_public_surface`
→ "the declared surface in docs/guides/python-packaging-boundary.md must
change with it"). Three of the five original non-baseline failures are
eliminated by the in-ownership fix; the rest need the owner architecture
decision.

Run 2 — post-fix full suite (integrator background run, full log captured,
9-minute wall time):

```
FAILED tests/test_distribution_packaging.py::PackagingBoundaryTests::test_discovery_matches_the_recorded_public_surface
FAILED tests/test_package_layering.py::ReproducibilityTests::test_the_repository_checkout_satisfies_the_replacement_gate
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_inventory - Ass...
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_no_legacy_imports_or_script_references
4 failed, 2656 passed, 134 skipped, 3 warnings, 2601 subtests passed in 551.09s (0:09:11)
```

4 failures = the 2 pre-existing `test_tooling_layout` baseline failures +
exactly the 2 controlled-document failures identified in Run 1 attribution
(the undeclared `integration` package surface). No other regression; all
E02 tests pass within the suite.

## 3. Honest NOT RUN gaps

- Native bindings / C-ABI consumer path: NOT RUN (no native consumer binding
  in scope; existing `oaif_provider_graph_native.py` and the compatibility
  campaign are producer/review-side and unchanged here).
- Communication / transport adapters over a wire: NOT RUN (profiles operate on
  parsed values, "not a standardized transport"; no network by rule).
- Hardware, emulator, browser and physical qualification checks: NOT RUN
  (naming dependency: qualified OAIF admission + owner-gated qualification).
- Independent organizational review / cross-language consumer agreement:
  NOT RUN (naming dependency: Programme D admission and independent
  implementations; vector agreement here is illustrative only).
- Durable replay protection, authentication, freshness/trusted-clock proof:
  explicitly out of scope of the draft profiles and NOT asserted here.

## 4. Integration items (cross-repo needs → PR body)

- OAIF: publish a normative-admission gate result that a consumer can pin
  (currently only `governance/draft_admission.py --require-production` exits
  2 by design). E02 consumes DRAFT contracts only.
- OAIF: a stable machine-readable registry digest per admitted revision so the
  consumer endpoint declaration can move from the SHA-256-of-schema-file
  convention to a registry-pinned digest without code change.
- OAIF/ZARC: align the envelope `identity_fields`/metadata source so the
  consumer and producer agree on sequencing identity without importing OAIF
  generated bindings into ZARC.
- ZARC: decide whether `oaif_consumer` should eventually wrap or replace the
  producer-side `simulation/oaif_*` projections once admission exists; this
  track adds the consumer direction alongside them, changing nothing existing.
- Programme D: record E02 as a downstream consumer awaiting admission; no
  qualified-consumer claim until D completes.
- Owner/architecture (PROGRAMME-LEVEL, affects every ZARC E track adding
  `src/engineering/integration/` modules — E02, E04, E06, E07): declare the
  new `integration` layer in the committed architecture surface. Sanctioned
  tooling: `python -m engineering.tooling.architecture.package_layering
  --update` (regenerates `docs/architecture/5.0.0/package-layering.json` +
  census doc) and the corresponding
  `docs/guides/python-packaging-boundary.md` public-surface update. Until
  then, `test_package_layering.py::ReproducibilityTests` and
  `test_distribution_packaging.py::PackagingBoundaryTests` fail on any
  branch that adds these packages (deterministic; reproduced standalone).
  This track deliberately did NOT edit those controlled documents
  (new-files-only ownership); E07 additionally imports
  `engineering.local_exchange.studio_recording` by design (it measures the
  recording runtime), so its branch will need the model to permit an
  `integration` -> `local_exchange` edge — an explicit owner decision.

## 5. Ownership and prohibition compliance

- Only the files declared in `e02-ownership.json` were added; no file on
  `origin/main` was edited, and no open-PR-owned path
  (`docs/design/engineering-services/**`, `docs/verification/**`,
  `docs/governance/master-task-register.csv`, `docs/requirements/**`,
  `.github/workflows/**`, `LICENSE`, `REUSE.toml`, B-track declared files,
  controlled architecture documents) was touched. (Post-run-1 remediation
  §2a.1 modified two E02-owned files created by this branch — `contracts.py`,
  `report.py` — and this report; nothing pre-existing or controlled.)
- The sibling OAIF checkout was read-only: no branch, commit, or write.
- No network, no installs, in-process fixtures only.
- Never merged; owner review gate stands.