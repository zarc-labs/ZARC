<!-- SPDX-License-Identifier: Apache-2.0 -->
# Wave 6 claim-honesty record: negative results and falsified premises

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-25` (wave 6, lane `zarc.docs`).

Date: 2026-12-25. Revision measured: `5bb8aab0c5f5f17c10d768faec03ca9a0db5c258`
(`git rev-parse HEAD` in the lane worktree; branch `fixw6/zarc.docs`).
Recorded by: `DELEGATED_AGENT <delegated-agent@localhost>` (lane `zarc.docs`, wave 6).
Status: **non-normative dated observation**. It records no approval, review, sign-off or
certification, and it is not evidence that any file was semantically reviewed.

Every figure below was produced by the command printed next to it, in this session, at the
revision named above. Nothing here is carried over from an earlier register without being
re-measured; where an earlier register's figure does not survive re-measurement, the
disagreement is recorded instead of quietly dropped.

## 1. Authoritative posture wording

`PYTHONPATH=src python -B -m engineering requirements verify` prints, verbatim, at this revision:

> `PASS: 382 requirements, 46 clauses, 267 historical dispositions; DOCX rendering and artifact
> hashes match. Approval: PENDING; trust anchor: EMPTY (anchor at .github/allowed-signers/requirements
> admits no key for namespace zarc-requirements-approval); signature check: NOT RUN (no signature to
> check while the approval is pending); acceptance: NOT RUN.`

That wording is the authority for how this repository's approval state may be described. A page may
not render the same state as certified, signed, approved or accepted. `git verify-tag v1.0.0` reports
no signature for the published release, and
`.github/workflows/verify-distribution-packaging.yml` records signing, provenance attestation and
publication as NOT CONFIGURED; the retained digests are unsigned.

## 2. Register premises that did not survive re-measurement

The campaign register cited line numbers and wordings for four claim-honesty rows. At this revision
the *defect* each describes is already corrected; the *cited line* is stale. Both facts belong in the
record: a later lane that trusts the line number will conclude the file still makes the claim.

| row | register claim | measured at this revision | command |
| --- | --- | --- | --- |
| PRD-067 | `docs/overview/executive-summary.md:152` answers the vendor-lock-in row with "Open standards, MIT license" | corrected: line 159 reads "Open standards; Apache-2.0 default license, MIT preserved for identified files (see LICENSING.md)"; no line in the file pairs "MIT license" with the project | `grep -n -i "Apache\|MIT" docs/overview/executive-summary.md` |
| PRD-202 | `executive-summary.md:87` states "Requirements (380)" | corrected: `:94` reads `Requirements (382)` and `:38` reads "382 requirements, 46 clauses"; the register holds 382 data rows | `PYTHONPATH=src python -B -c "import csv;print(len(list(csv.DictReader(open('docs/requirements/requirements.csv',encoding='utf-8')))))"` → `382` |
| PRD-212 (wording) | `README.md:27` lists "a certified distribution archive" | corrected: the asset is listed as "a distribution archive (unsigned candidate)"; `certified` and `certifying` are absent from README | `grep -n "distribution archive (unsigned candidate)" README.md` |
| PRD-072 | README states the tree holds "candidate Renode, QEMU and SIL Kit verification fixtures" without its evidence state | corrected: the same sentence names 43 claims, zero in-tree artifact bindings, two external CI run bindings, `0/12` completion and the Linux-only path; the table row reads "Run candidate virtual tests (Linux only; no retained execution evidence)" | `python -c "import json;d=json.load(open('simulation/evidence-claims.json',encoding='utf-8'));print(len(d['claims']),d['retention_summary']['in_tree_artifact_bindings'],d['retention_summary']['external_ci_run_bindings'])"` → `43 0 2` |
| PRD-236 | "README.md never mentions" the `zarc` console script | premise false: `README.md:19` and `:95` name the `zarc` command surface and `docs/guides/python-tooling.md:188` states the console script is `engineering.cli:main`; `pyproject.toml:43-44` is the authority | `grep -n "zarc" docs/guides/python-tooling.md` |

The gate for rows PRD-067, PRD-202, PRD-072 and the PRD-212 wording is
`tests/test_overview_claims.py`, which re-derives each figure from its own authority rather than
hardcoding it: 24 tests passed at this base before wave 6, 28 after the wave-6 certification-wording
tests were added.

## 3. Negative results kept so the audit is falsifiable both ways

These are checked-and-not-found observations. They are recorded because the absence of a finding is
itself a claim about the probe, not because anything was fixed.

### N-1 Vacuous assertions: not found

- `git grep -n "assertTrue(True)" -- tests` → exactly one hit,
  `tests/test_unit_execution_record.py:18`, inside a nested `class Fixture(unittest.TestCase)` used as
  input to the outcome recorder. It is not a product claim and the class is not collected.
- AST sweep of every `tests/**/test_*.py` (602 files), counting `test_*` methods defined directly on a
  module-level `TestCase` whose body is empty or a bare docstring/`pass`: **0**.
- The same sweep counting intentionally-empty nested fixture methods: **3**, all in
  `tests/test_unit_execution_record.py` (`:24` decorated `@unittest.expectedFailure`, `:43`, `:125`),
  each an input to a recorder assertion rather than a collected claim.

### N-2 Zero-file discovery globs: not found

- `git grep -n "unittest discover" -- .github/workflows | wc -l` → **45** invocations.
- Of those, **42** carry an explicit `-p` pattern; parsing each `-s <dir> -p <glob>` pair and globbing
  the directory gives **0** zero-file globs. The remaining **3** run a directory with `-v` and no `-p`
  (`verify-engineering-services.yml:27`, `verify-local-engineering.yml:34`,
  `verify-vehicle-demonstrator.yml:24`), which is a different shape and not a broken glob.
- Explicit module references: **109** distinct `tests.*` dotted tokens follow a
  `python -m unittest` invocation in `.github/workflows`. Every one resolves to a tracked test file
  except the token `tests.log`, which is this probe's own artifact: it is the `| tee build/.../tests.log`
  output path, not a test reference.
- **Correction to the register.** The register states "63 of 64 explicit module references resolve
  (the 64th is a Class.method selector,
  `tests.local_exchange.test_studio_native_recording.PeerTests`)". At this revision that selector is
  used once, in `.github/workflows/verify-mdf-source-boundary.yml:25`, and it resolves: the module is
  `tests/local_exchange/test_studio_native_recording.py` and the class is declared at line 148
  (`grep -n "^class" tests/local_exchange/test_studio_native_recording.py`). Nothing in the workflow
  corpus is unresolvable; the 64-vs-109 population difference is a difference of extraction rule, and
  the register's count is not reproducible with the command it names.

### N-3 Threshold lowering to force a pass: not found

- `git show --stat 155346a00` → `fix(quality): round a coverage floor down to the step it reached`,
  touching `src/engineering/tooling/quality/measure_coverage.py` and
  `tests/test_coverage_measurement_gate.py` only.
- `git show 155346a00` replaces `round(measured.percent, 1)` with a new `floor_step()` helper and moves
  the two test expectations from `61.3` to `61.2`. `61.3` was a published claim above the measurement
  that produced it; the change makes the floor the largest value actually reached. It lowers a
  published *claim*, not a gate threshold that was being missed.
- `grep -n "math.floor" src/engineering/tooling/quality/measure_coverage.py` → line 363,
  `return math.floor(percent * 10 + 1e-9) / 10`, inside `floor_step` (defined at line 353).
- The ratchet's own docstring at `measure_coverage.py:387`:
  "Raise the floor or establish it once. Lowering it is not an available mode."
- Current pin state read in this session: `src/engineering/tooling/quality/coverage-floor.json` carries
  `line_floor: 2.6` with `status: MEASURED` and an `admitted_leg_2026_12_24` note that records a
  2.6534608147281697 measurement taken outside the admitted environment and explicitly refused as a
  floor. No number was moved in wave 6.

## 4. Wave 6 change recorded here

`docs/standards/terminology.json` gained five certification-family review words
(`certification`, `certified`, `certify`, `certifies`, `certifying`); `review_words` went from 17 to 22
entries while `terms` stayed 34 and `acronyms` stayed 28 (`load_policy` on the working-tree file).
Blob `62a62081aa06f90713214dca019f479642f7e4f7` → `369379f0c7614385f3828acf84113b38df044c1f`.
`docs/standards/terminology.md` records the rule in the context-sensitive vocabulary table.

Population the words were added for, counted at the base revision:
`git grep -oiw -e certification HEAD | wc -l` → 237; `certified` → 121; `certify` → 23;
`certifies` → 13; `certifying` → 3. `git grep -in certif HEAD | wc -l` → 445 lines across 203 files.

Why the review list and not `terms`: `GATING_ACTIONS = ("avoid", "review")`
(`src/engineering/tooling/publication/check_terminology.py:67`) and a `review_words` hit is emitted
with `action: "context-review"` (`:943`), which `--enforce` reports but does not fail on (`:1111`).
`load_policy` admits only `avoid` and `review` for `terms`, so a certification form placed in `terms`
would turn every legitimate negated use ("carries no certification", "conformance is not
certification", "Compliance certification" in the overview's exclusion list) into a gating failure —
roughly 400 occurrences, which would then have to be swallowed by exceptions. That would suppress
findings rather than police them, so the enforceable part of the acceptance lives in
`tests/test_overview_claims.py` (`CertificationWordingTest`), which binds the two claim surfaces:
README may use the family only as a negation, and the executive summary may use it only inside the
"This baseline is **not** suitable for" block. `certificate` is deliberately **not** a review word: it
names a document object (TLS, X.509, a review certificate) and is not a certification claim.

## 5. Not proven by this file

- The full terminology scan **was run after the change**, at commit `c30f7f6c3c6955959cbf38e8df2a24202714f7f4`
  (the tree then contained the policy change but not this file or the overview edit):
  `PYTHONPATH=src python -B -m engineering publication check-terminology --enforce
  --out build/wave6-terms-after.json` → printed `counts` `avoid 23 / review 3 / context-review 60868 /
  predicate-review 276 / identifier-review 36 / acronym-review 1095`,
  `unresolved_findings 60868`, `candidate_findings 62275`, `scanned_lines 553796` and **exit 1**.
  The exit is not a regression from the new review words: the report carries one `errors` entry,
  `PDFTOTEXT_FRONT_END_NOT_POPPLER` on `docs/requirements/software-requirements.pdf` — this host's
  `PATH` holds xpdf 4.06 while the gate is validated against Poppler 24.02.0-1ubuntu9.11. The same
  error was present in the baseline scan of `5bb8aab0c`, which is why `coverage.complete` was `false`
  there too. The enforcement scope of a green run in the qualified environment is unchanged by this
  lane: `context-review` remains outside `GATING_ACTIONS`.
  Before → after on the same host: `context-review 60398 → 60868` (+470), and the roll-up prints
  exactly the five new terms: `UNRESOLVED certification: 277`, `certified: 147`, `certify: 25`,
  `certifies: 15`, `certifying: 6` — 470 total, matching the delta. The per-term scan counts exceed
  the `git grep -w` figures in §4 because the scanner also reads extracted Word/PDF text and matches
  each path line, so it is a different population and both numbers are recorded rather than reconciled.
- No claim is made about the exit status of the baseline scan run before the change: its code was
  lost to the pipe trap (`echo rc=$?` after `| tail` reports `tail`, not the command).
- No lead-owned register was regenerated or hand-edited here. `docs/governance/zero-legacy-migration-inventory.json`
  pins `docs/standards/terminology.json` at blob `d82ae6e8b0be9661ba59496c0a8114ec6ba49379` / 14 review
  words, and the every-file review register pins path digests; both were already stale for this file at
  the base revision (`git hash-object` at HEAD gave `62a62081aa06f90713214dca019f479642f7e4f7`, 17
  words), and wave 6 moves it again to `369379f0c7614385f3828acf84113b38df044c1f`. Re-derivation is the
  lead's step.
- Adding a test class to `tests/test_overview_claims.py` changes that file's digest and the suite set
  the test-command-map derives from; the map was **NOT** regenerated here.
- The full Python suite was **NOT RUN** in this session. Executed here:
  `test_overview_claims.py` (24 → 31 tests, OK), `test_terminology_inventory.py` (37, OK),
  `test_repository_naming.py` (20, OK), `test_zero_legacy_inventory_consistency.py` (7, OK),
  `test_reuse_coverage.py` (6, OK), `test_architecture_verification.py` (12, OK),
  `test_portal_claims.py` (5, OK), plus `requirements verify` and two terminology scans.
- **Expected drift this lane introduced:** `test_review_register_currency.py` reports
  `FAILED (failures=7)` at this lane's tip. Every failure names only files this lane edited —
  `docs/overview/executive-summary.md`, `docs/standards/terminology.json`,
  `docs/standards/terminology.md`, `tests/test_overview_claims.py` and the new
  `docs/governance/wave6-claim-honesty-negative-results-2026-12-25.md`
  ("recorded blob is not the tree's", "TRACKED_PATH_WITHOUT_ROW"). The register was current for those
  paths at the base revision: for each one, the recorded blob in
  `docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json` equals
  `git rev-parse 5bb8aab0c5f5f17c10d768faec03ca9a0db5c258:<path>`. Re-deriving that register is the
  lead's step; this lane neither regenerated nor hand-edited it, and the register's own
  `content_accessed` / `semantic_review_complete: false` / `approval: PENDING` metadata is unchanged by
  a docs edit, so nothing here should be read as the files having been reviewed.
- Nothing here demonstrates that the virtual fixtures execute, that the requirements baseline is
  approved, or that any artifact is signed. Those states remain as the tool prints them in §1.
