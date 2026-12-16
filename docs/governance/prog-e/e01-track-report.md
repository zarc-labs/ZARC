# E01 track report — Shared contract authority

Programme E track E01. Repository: ZARC. Branch `prog-e/e01-contract-authority`,
base `8101c5bd` (origin/main). Worktree `C:\workspace\prog-e-wt\e01`.
Sibling Studio checkout `C:/workspace/ZARC-Studio` (main `e09625b`) used
strictly read-only.

## 1. Audit — plan §7.1 target → current state → implemented → remaining

**Target (§7.1):** maintain the existing 16/16 exact shared contract parity
between ZARC and Studio; prepare the OAIF transition with explicit contract
ownership, version identities, compatibility rules, consumer migration and
rollback; do NOT retire ZARC's contract authority until OAIF's approved
replacement and both consumers have established compatibility.

**Current state at base (verified, not assumed):**

- ZARC `interfaces/schemas/**` publishes exactly 16 files; Studio
  `contracts/zarc-interfaces/**` vendors exactly the same 16 paths.
- All 16 files byte-identical at base (verified by `cmp` during track work
  and now permanently by `tests/test_e01_contract_parity.py`).
- ZARC `coverage-manifest.json` declares exactly those 16 published files
  (`zarc.interface-coverage-manifest/1.0.0`, package basis
  `923972b09ee1bc4521e9ac8781caed6195a28d1b`).
- Studio `contracts/integrity.json` (`zarc.studio-contract-integrity/1.0.0`)
  pins the vendored bytes (git blob SHA-1 + SHA-256) against ZARC source
  commit `65268916e223012287b5a90c1415287ffe0bb6be`.
- B-track PR #1356 (B02) declares contract-gate work around this zone; its
  declared files (`docs/governance/prog-b/B02-*.json/md`,
  `tests/test_b02_native_contract_gate.py`) do not overlap any E01 file.

**Implemented (this track, new files only):**

1. `docs/governance/prog-e/e01-ownership.json` — committed FIRST (commit
   `e1f9b549`): owned new files, read-only inputs, not-owned list.
2. `tests/test_e01_contract_parity.py` — programmatically discovers the
   parity set (paths present in both trees), asserts the documented 16/16
   identity, reports any drift with exact paths and SHA-256 digests, asserts
   no one-sided files inside the shared subtrees, and cross-checks the
   coverage manifest's declared published-file list. Sibling root from env
   `ZARC_STUDIO_ROOT` (default `../../ZARC-Studio` relative to repo root);
   absent checkout → SKIP with explicit reason (verified by running with a
   bogus `ZARC_STUDIO_ROOT`: 2 passed, 2 skipped with the skip reason
   printed). Present-but-missing-subtree → FAIL (drift, not environment).
   All 16 contract files treated strictly read-only.
3. `docs/governance/prog-e/e01-contract-authority.md` — contract ownership
   map, version identities (registry 1.0.0, 12 record schemas
   `zarc.<type>/1.0.0`, coverage manifest, delivery schema, provider bridge
   protocol 1.0.0, Studio integrity pins), compatibility rules (byte
   identity, major-version discipline, one dialect, fail-closed gates,
   change control, OAIF precondition), consumer migration sequence (the
   manifest's sanctioned vendor + pin refresh path), rollback plan (pins make
   every rollback target verifiable), and explicit record that ZARC contract
   authority is NOT retired (transition governed by ZARC issue #1231
   coordinated through #1219).

**Remaining / PENDING:**

- OAIF replacement contract: PENDING — Programme D scope (OAIF repository);
  no approved replacement exists at base. Referenced, never duplicated.
- Three-way compatibility (ZARC + Studio + OAIF): PENDING — prerequisite:
  merged B/C/D increments and the approved OAIF replacement
  (issue #1231 via #1219).
- Retiring ZARC contract authority: NOT PERFORMED and explicitly out of
  scope until the §3 rule-6 precondition in the authority document holds.

## 2. Gate totals (verbatim)

Targeted (with `PYTHONPATH=src`, the ZARC editable-install hazard
neutralised):

```
============================= test session starts =============================
platform win32 -- Python 3.14.10, pytest-9.2.0, pluggy-1.7.0 -- C:\Python314\python.exe
cachedir: .pytest_cache
rootdir: C:\workspace\prog-e-wt\e01
configfile: pyproject.toml
collecting ... collected 4 items

tests/test_e01_contract_parity.py::test_zarc_package_directory_present PASSED [ 25%]
tests/test_e01_contract_parity.py::test_shared_parity_set_is_the_documented_sixteen PASSED [ 50%]
tests/test_e01_contract_parity.py::test_all_shared_contract_files_are_byte_identical PASSED [ 75%]
tests/test_e01_contract_parity.py::test_coverage_manifest_declares_the_sixteen_published_files PASSED [100%]

============================== 4 passed in 0.62s ==============================
```

SKIP-path verification (bogus `ZARC_STUDIO_ROOT`, confirms explicit skip
rather than silent pass): `2 passed, 2 skipped in 0.22s` with skip reason
"sibling ZARC-Studio checkout absent: resolved root ... (set ZARC_STUDIO_ROOT
or place the checkout at ../../ZARC-Studio relative to the repository root);
cross-repo parity cannot be verified here -- this is an explicit SKIP, never
a silent pass".

Full suite (background, `PYTHONPATH=src python -m pytest tests/ -q`,
integrator re-run on head `43bffd75` under concurrent Programme D/E host
load, 22.5-minute wall time):

```
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_inventory - Ass...
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_no_legacy_imports_or_script_references
2 failed, 2608 passed, 134 skipped, 3 warnings, 2601 subtests passed in 1348.73s (0:22:28)
```

Baseline expectation: exactly 2 pre-existing failures
(`tests/test_tooling_layout.py::test_inventory`,
`tests/test_tooling_layout.py::test_no_legacy_imports_or_script_references`).
**Result matches the baseline exactly** — the only 2 failures are the
pre-existing tooling_layout pair; all 4 E01 tests pass within the suite.
Load-flake rule applied: no failure outside the baseline set occurred, so no
standalone attribution re-runs were needed.

## 3. Honest gaps / NOT RUN

- Full suite: COMPLETE — exactly the 2 baseline failures, 2608 passed
  (integrator re-run; the track agent's own run did not complete under
  concurrent host load and was superseded).
- No integrated execution against an OAIF replacement contract — NOT RUN
  (dependency: Programme D approved replacement, issue #1231 via #1219).
- Parity test requires the sibling checkout at run time; CI wiring would
  touch `.github/workflows/**` (forbidden for this track) — left to owner
  decision.
- No Studio-side changes: any pin refresh or validator change is a Studio /
  C-track integration item.

## 4. Integration items

- B02 PR #1356: same 16-file zone; E01 adds no edits there — pure additive
  test + governance docs.
- Studio track: refresh path documented in
  `docs/governance/prog-e/e01-contract-authority.md` §4; execute in the
  Studio repo when a new ZARC contract revision publishes.
- Programme D / OAIF: authority transfer preconditions recorded in the
  authority document §3 rule 6; coordinate via ZARC issue #1231 (#1219).
- Owner review gate stands; this PR is not merged.