# OAIF 2.0.0 migration residue — 2026-12-19

> **This document is agent-authored. It is NOT an independent human review.** No independent
> human review happened. No reviewer, approver or review date is recorded here, because none was
> supplied. No legal determination is made here.
>
> Provenance: `DELEGATED_AGENT_GOVERNANCE_2026-12-19`
> Measured: 2026-12-19. Remote refs quoted below were resolved by `git ls-remote` at
> **2026-12-19T08:21:32Z** unless a different timestamp is given. `origin/main` on OAIF moved
> repeatedly during this work; every ref is timestamped or named by its own commit SHA.
>
> Record class: a residue register. It records what the OAIF 2.0.0 migration has **not** resolved.
> It is not an approval, a review disposition, a verification result, a release claim or an
> authority transfer.

---

## 1. Three concurrent ZARC 2.0.0 surfaces — not reconciled

ZARC currently carries three live OAIF-facing surfaces. They are **not** reconciled with each
other, and this document does not reconcile them.

| Surface | Where it lives | State at 2026-12-19T08:21:32Z | Candidate pin it names |
| --- | --- | --- | --- |
| `src/engineering/oaif2/` | branch `feat/oaif2-2-0-0-integration`, head `67af0dfcd36f42891fe82b96f5744a49c1b06b01` | **open PR [zarc-labs/ZARC#1535](https://github.com/zarc-labs/ZARC/pull/1535)**, base `pre-main`, state `OPEN` | `docs/governance/oaif-2-0-0-candidate-pin.json` |
| `src/engineering/integration/oaif_candidate/` | branch `feat/oaif2-z2-contracts`, head `96531b11` | **no pull request**; local-only, not published to `origin` | `docs/oaif-2.0.0-candidate-pin.json` |
| `src/engineering/integration/oaif_consumer/` | `origin/pre-main` | merged and live | `docs/oaif-review-pin.json` (the superseded 0.1.0-era pin) |

### 1.1 `src/engineering/oaif2/` (PR #1535)

Measured module list at `67af0dfc` (`git ls-tree -r --name-only 67af0dfc -- src/engineering/oaif2/`),
seven files, positive-controlled against `git ls-tree --name-only 67af0dfc -- src/engineering/`
which lists `oaif2` among the engine packages:

```
src/engineering/oaif2/__init__.py
src/engineering/oaif2/authority.py
src/engineering/oaif2/canonical.py
src/engineering/oaif2/crosscheck.py
src/engineering/oaif2/model.py
src/engineering/oaif2/validate.py
src/engineering/oaif2/yaml_subset.py
```

PR #1535 touches **nothing** under `src/engineering/integration/`:
`git diff --name-only origin/pre-main...67af0dfc -- src/engineering/integration/` returns empty
(positive control: the same command without the path filter returns changes). So surface 1 and
surface 2 are disjoint in path space, which means neither one supersedes the other by overlap.

Its pin, `docs/governance/oaif-2-0-0-candidate-pin.json`, carries `status: CANDIDATE_NOT_AUTHORIZED`
and `authorization.gates.consumer_cutover: "NOT_AUTHORIZED"`, with an explicit statement that
consumer use in ZARC or ZARC-Studio is not authorized by the upstream freeze. It is absent from
`origin/pre-main` at measurement time
(`git cat-file -e origin/pre-main:docs/governance/oaif-2-0-0-candidate-pin.json` → exit 128).

### 1.2 `src/engineering/integration/oaif_candidate/` (`feat/oaif2-z2-contracts`)

`origin/pre-main` carries only four files here
(`git ls-tree -r --name-only origin/pre-main -- src/engineering/integration/oaif_candidate/`):

```
__init__.py
representation.py
source.py
vectors/oaif200-anchor-set.json
```

`feat/oaif2-z2-contracts` (`96531b11`) adds, measured by
`git diff --stat origin/pre-main...96531b11` → **64 files changed, 8759 insertions(+), 24 deletions(-)**,
of which 61 are additions:

- four new modules under `oaif_candidate/`: `capabilities.py`, `checkout.py`, `contract.py`, `pin.py`;
- two new JSONs at the `vectors/` level: `oaif200-artifact-set.json`, `oaif200-vector-index.json`;
- **46** files under `vectors/oaif200-candidate/` (the vendored upstream tree, including
  `vendor-manifest.json`, `governance/release-gates.json`, 13 schemas and 30 example/binding files).
  The tasking brief said 44; the measured figure at this ref is 46, and 46 is what is recorded here.

This branch has **no upstream** (`git for-each-ref --format='%(upstream:short)' refs/heads/feat/oaif2-z2-contracts`
→ empty) and no remote ref in `git ls-remote origin 'refs/heads/feat/oaif*'`. It names
`docs/oaif-2.0.0-candidate-pin.json`, a **different path** from the pin on PR #1535.

### 1.3 `src/engineering/integration/oaif_consumer/` (legacy path on `pre-main`)

Still resolving content through mutable sibling-checkout defaults. At `origin/pre-main`,
`src/engineering/integration/oaif_consumer/contracts.py`:

- line 27: `DEFAULT_OAIF_ROOT = "../../OAIF"` — commented "Legacy single-candidate default, kept for API compatibility."
- line 30: `DEFAULT_OAIF_ROOT_CANDIDATES = ("../OAIF", "../../OAIF")`

These are relative paths into sibling checkouts, so what the surface resolves depends on the
checkout present at run time rather than on a pinned revision.

### 1.4 The unreconciled state, stated plainly

**Two ZARC candidate pins now exist for the same upstream OAIF 2.0.0 candidate**:
`docs/oaif-2.0.0-candidate-pin.json` (on `pre-main`, cited by surface 2) and
`docs/governance/oaif-2-0-0-candidate-pin.json` (on open PR #1535, cited by surface 1).

Their reconciliation is **NOT done**. It is **NOT claimed by this document**. Nothing here decides
which surface supersedes which, which pin is authoritative, or whether both persist. That decision
is the subject of `ZL-LEG-07` (§3) and remains open.

### 1.4.1 Dated correction, 2026-12-19T09:45Z — the split described above has closed

Nothing in §1.4 is rewritten. It is kept as the state at its measurement, and that state was
accurate: PR #1535 was open, and `git cat-file -e origin/pre-main:docs/governance/oaif-2-0-0-candidate-pin.json`
returned exit 128 when it was written.

Measured at `f59ae7277c2eebd45e4fe47b7fa6826c22af6a24`, re-read as `refs/heads/pre-main` with
`git ls-remote --heads` rather than inferred from a local ref:

| Revision | `docs/oaif-2.0.0-candidate-pin.json` | `docs/governance/oaif-2-0-0-candidate-pin.json` |
|---|---|---|
| `fe96f42c^1` — `pre-main` immediately before PR #1535 merged | present | **absent** |
| `fe96f42c` — that merge, 2026-12-19T08:26:01Z | present | **present** |
| `f59ae727` — the tip, which is the merge of PR #1545 | present | **present** |

**Both pins are now tracked in one branch.** The condition moved from "split across a PR boundary"
to "unreconciled inside `pre-main`", so `ZL-LEG-07` is a live state on the integration branch rather
than a prospective one.

Neither file names the other: `git grep -c 'oaif-2-0-0-candidate-pin' docs/oaif-2.0.0-candidate-pin.json`
is 0, and the reverse test against `docs/governance/oaif-2-0-0-candidate-pin.json` is 0. Their readers
are disjoint. The `docs/` pin (`oaif.consumer-review-pin/2`, `status FROZEN_REVIEW_CANDIDATE`, added by
`594e1f57`) is read by `src/engineering/integration/oaif_candidate/pin.py` and `checkout.py`,
`src/engineering/tooling/verification/oaif_vendor.py`,
`src/engineering/tooling/publication/check_terminology.py`, `tests/test_oaif_candidate_authority.py`,
`tests/test_oaif_vendor_subset.py` and `README.md`. The `docs/governance/` pin
(`zarc.oaif-candidate-pin/1`, `status CANDIDATE_NOT_AUTHORIZED`, added by `1ca5c4b3`, header
"Single source of truth for the frozen OAIF 2.0.0 review-candidate reference consumed by ZARC and
cited by ZARC-Studio") is read by `src/engineering/integration/oaif_consumer/consumer.py` and
`pin_resolution.py`, `src/engineering/oaif2/authority.py`,
`src/engineering/tooling/verification/oaif_revision_authority.py` and `tests/test_oaif2_canonical_core.py`.
`src/engineering/integration/oaif_candidate/pin.py` is absent at `fe96f42c` and reached `pre-main`
through `f59ae727`.

**This section still decides nothing.** Which pin is authoritative, whether the other becomes a
derived restatement or is retired, and whether `ZL-LEG-07` closes as an owner decision or as a code
change are all open. `docs/oaif-2.0.0-candidate-pin.json` carries `reviewer: null`,
`review_date: null` and `formal_approval: NOT_RECORDED`; nothing here records a reviewer, an approver,
a review date or an acceptance.

Recorded by `DELEGATED_AGENT_EXECUTED_2026-12-19`. Cross-references RC-6 of
`docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json` and campaign residual **B9**.

---

## 2. Branches that are fully superseded — with the proof

### 2.1 `feat/oaif200-zpa4-checkout-layout` (`19857649`) — retire with no loss

**Premise correction.** The tasking brief named this branch `feat/oaif2-zpa4-checkout-layout` and
described it as published. Measured: the local ref is
`refs/heads/feat/oaif200-zpa4-checkout-layout` (`200`, not `2`), and it is **NOT published** —
`git ls-remote origin 'refs/heads/feat/oaif*'` does not list it, and
`git for-each-ref --format='%(upstream:short)'` for it is empty. It carries two commits over
`origin/pre-main`:

```
19857649 gov(register): re-publish the revision-bound review register
fd5177f2 fix(oaif200): classify the checkout by layout instead of failing open on a skip
```

**Re-run patch-id comparison** (the load-bearing measurement):

```
$ git show fd5177f2 | git patch-id --stable
3df03bd82e66f15a29fd6db2af261f3e36bf8bd3 fd5177f2fe4693f1d6ab533f17264c3243c5b4e4

$ git show 90ae3b3d | git patch-id --stable
3df03bd82e66f15a29fd6db2af261f3e36bf8bd3 90ae3b3d0a046c44bbe87d588acc5675d98e7eba
```

Identical `git patch-id --stable` output: **`3df03bd82e66f15a29fd6db2af261f3e36bf8bd3`** for both.
`90ae3b3d` is already on `pre-main` — positive-controlled with
`git merge-base --is-ancestor 90ae3b3d origin/pre-main` → success, and
`git log --oneline -1 90ae3b3d` → `90ae3b3d fix(oaif200): classify the checkout by layout instead
of failing open on a skip`.

Its only other commit, `19857649`, is a review-register republication — a derived artefact, not
source content.

**Conclusion:** `feat/oaif200-zpa4-checkout-layout` can be retired with no loss. Its substantive
change is already on `pre-main` as `90ae3b3d`, and the restacked equivalent landed through
**PR [zarc-labs/ZARC#1541](https://github.com/zarc-labs/ZARC/pull/1541)** (head
`feat/oaif200-zpa4-restacked` `80ca68f7`, state `MERGED`). This document does not delete the branch.

### 2.2 `feat/oaif-2-0-0-candidate` (`ea2908a8`) and `feat/oaif2-z1-authority` (`47802584`)

Both are **published** (`git ls-remote origin` at 2026-12-19T08:21:32Z returns
`ea2908a89cad213cecd4f4d9fbecb12d3589dde3 refs/heads/feat/oaif-2-0-0-candidate` and
`478025845e145ee4ed18f0e4c61342133fd6ff05 refs/heads/feat/oaif2-z1-authority`), and neither has
an open pull request in `gh pr list --repo zarc-labs/ZARC --state all`.

Both are superseded by PR #1535. The tree-identity proof was re-run over the 17 commits in
`git rev-list origin/pre-main..67af0dfc`:

| Superseded branch | its tree | commit on the PR #1535 range with that same tree |
| --- | --- | --- |
| `feat/oaif2-z1-authority` `47802584` | `7332ff0e06d18622479dbb5b598f81cdb8bea85b` | `ec10d3eeb9ba156114324ae33c3d3e713c9f0db4` — MATCH |
| `feat/oaif-2-0-0-candidate` `ea2908a8` | `4a0acab0ed702b6b51d55b77f4e3c95b6d0f238d` | `0f11e154aec7f0fcb21a6e794d554fb09d2e74bf` — MATCH |

Because those trees are reproduced inside the open PR's own history, retiring the two branches
loses no content that PR #1535 does not already carry. This document does not delete them.

---

## 3. Why `ZL-LEG-07` cannot yet cite the migration decision record

`ZL-LEG-07` in `docs/governance/zero-legacy-migration-inventory.json` is
`state: NO-MIGRATION-DECISION-RECORDED`, `action: REVIEW-REQUIRED`, title "Two parallel OAIF-facing
surfaces inside ZARC awaiting a disposition".

**Measured revision binding.** Both ends of the leg resolve to the same revision:

- `legs[ZL-LEG-07].from.revision` = `7ab94793ed9c9c8b043895d5a0d1e939f025a640`
- `legs[ZL-LEG-07].to.revision` = `7ab94793ed9c9c8b043895d5a0d1e939f025a640`

**The decision record is absent at that revision.** The record that PR #1535 adds is
`docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md` (note: the brief called it a
"decision record"; the path PR #1535 actually adds has no `-record` suffix).

```
$ git cat-file -e 7ab94793ed9c9c8b043895d5a0d1e939f025a640:docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md
fatal: path 'docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md' does not exist in '7ab94793...'
exit=128

$ git cat-file -e 67af0dfc:docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md
PRESENT  (exit 0)

$ git cat-file -e origin/pre-main:docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md
fatal: ... does not exist in 'origin/pre-main'
exit=128
```

Positive control for the "absent" reads: `git ls-tree --name-only
7ab94793ed9c9c8b043895d5a0d1e939f025a640:docs/governance/` lists `oaif`-related entries and the
command itself resolves the tree, so the exit 128 is a genuine non-existence at a resolvable
revision, not a failed pathspec.

**Consequence.** `tests/test_migration_references.py` resolves every leg path at that leg's own
`revision`, and `tests/test_zero_legacy_inventory_consistency.py` exists alongside it (both present
at `origin/pre-main`). Adding a citation to a record that is absent at `7ab94793` therefore makes
**both** tests fail. Both test files exist; neither was run here (§6).

**Required ordering** (recorded, not executed by this change):

1. Land the decision record on `pre-main` (via PR #1535 or its successor).
2. **Then** rebind `to.revision` — and `from.revision` if appropriate — to a commit that carries
   the record. A rebind performed from a feature branch points at a revision the gate cannot resolve.
3. **Then**, and only then, re-publish the revision-bound review register. The register is a derived
   artefact and must be the LAST commit.

`docs/governance/zero-legacy-migration-inventory.json` was **NOT edited** by this change. Rebinding
`to.revision` requires a commit that already carries the record, so it must happen after the merge.

---

## 4. Explicitly out of scope — stays open

- **The 90 `OAIF-REQ-C*` rows.** Measured at `origin/pre-main` in
  `docs/traceability/reports/master-rtm.csv` — `git grep -c 'OAIF-REQ-C' origin/pre-main -- ...`
  → **90**, and all 90 carry `CROSS_REPO_MIRROR_NO_ZARC_REVIEW`
  (`git show origin/pre-main:docs/traceability/reports/master-rtm.csv | grep 'OAIF-REQ-C' | grep -c 'CROSS_REPO_MIRROR_NO_ZARC_REVIEW'` → **90**).
  **Path correction:** the brief cited `docs/traceability/master-rtm.csv`; that path does **not**
  exist at `origin/pre-main`
  (`git cat-file -e origin/pre-main:docs/traceability/master-rtm.csv` → exit 128). The real path is
  `docs/traceability/reports/master-rtm.csv`. Positive control: the same command against the
  corrected path returns the file.
  All 90 rows remain `NOT_ANALYZED / NOT_PLANNED / NOT_INTEGRATED`. None is analyzed, planned or
  integrated by this change.
- **Requirements 5.0.0 approval.** `docs/requirements/5.0.0/` carries 11 files at `origin/pre-main`
  including `approval.json`. That tree is approval-PENDING and was **not touched** by this change.
  A gate asserts every row keeps its draft status and un-run evidence; no requirement status or
  evidence value is written here. Positive control that the tree is readable and greppable:
  `git grep -c 'DRAFT' origin/pre-main -- docs/requirements/5.0.0/` →
  `requirements.csv:382`, `README.md:1`. (An earlier search for the literal string `Status: DRAFT`
  returned empty; that empty result was a literal-string mismatch in a CSV column layout, **not**
  absence of the tree.)
- **`ZL-LEG-01` authority transfer.** Measured `state: BLOCKED-ON-OWNER-ADMISSION`,
  `action: NOT-STARTED`, `from.revision` `7ab94793ed9c9c8b043895d5a0d1e939f025a640`, `to.revision`
  absent. It stays blocked. Nothing in this change transfers authority.
- **Studio-side follow-ups.** `zarc-labs/ZARC-Studio` has two open PRs at measurement time:
  **#810** (`feat/oaif2-studio-consumer-signed`, "OAIF 2.0.0: independent Node canonical core and a
  derived consumer pin") and **#813** (`feat/oaif-200-candidate-consumer`, "Additive OAIF 2.0.0
  candidate consumer path; merges #811 and #812"). Studio's `docs/oaif-review-pin.json` on
  `feat/oaif2-studio-consumer-signed` already carries `superseded_by:
  docs/oaif-2-0-0-consumer-pin.json`, asserted by
  `tests/oaif2-canonical.test.mjs` in the test "the superseded 0.1.0 pin keeps its historical claims
  auditable". Neither Studio PR is reconciled with the ZARC-side pins named in §1.4.

---

## 5. What this change does authorise — nothing

This change adds two artefacts and nothing else:

1. Additive keys on `docs/oaif-review-pin.json` naming the superseding authority record. Measured
   `git diff --numstat` → **18 added, 0 removed**; every pre-existing field value, its order and its
   formatting are unchanged.
2. This document.

It does **not**:

- transfer authority or record an authority transfer;
- change `authorization.gates.consumer_cutover`, which remains `NOT_AUTHORIZED`;
- grant normative admission, rights clearance, independent review, independent implementations,
  external binding qualification, hardware/runtime qualification, production qualification or
  release authorisation — every one of those gates in
  `docs/governance/oaif-2-0-0-candidate-pin.json` is still `NOT_APPROVED`, `NOT_RECORDED`,
  `NOT_RUN` or `NOT_GRANTED`;
- reconcile the two candidate pins or the three surfaces;
- record any human as reviewer, approver or decision-maker;
- make a legal determination;
- run CI or build anything locally.

---

## 6. How this was measured

Every claim above is re-derivable from the commands named inline. The full set, run from worktree
`C:/workspace/wt/oaif200-i3` on branch `feat/oaif200-superseded-markers` at
`18b44a6fca48ec803e55c916fe1676b3c93c3620`:

```
git ls-remote origin refs/heads/main refs/heads/pre-main \
  refs/heads/feat/oaif-2-0-0-candidate refs/heads/feat/oaif2-2-0-0-integration \
  refs/heads/feat/oaif2-z1-authority          # -> 2026-12-19T08:21:32Z; main 708d5788, pre-main 18b44a6f
git ls-remote origin 'refs/heads/feat/oaif*'
git for-each-ref --format='%(refname) %(objectname:short) upstream=%(upstream:short)'
gh pr view 1535 --repo zarc-labs/ZARC --json number,state,headRefName,headRefOid,baseRefName,title
gh pr list --repo zarc-labs/ZARC --state all --limit 40 --json number,state,headRefName,title
gh pr list --repo zarc-labs/ZARC-Studio --state open --limit 10 --json number,headRefName,title
git show fd5177f2 | git patch-id --stable     # -> 3df03bd82e66f15a29fd6db2af261f3e36bf8bd3
git show 90ae3b3d | git patch-id --stable     # -> 3df03bd82e66f15a29fd6db2af261f3e36bf8bd3
git merge-base --is-ancestor 90ae3b3d origin/pre-main
git log --oneline origin/pre-main..feat/oaif200-zpa4-checkout-layout
git rev-parse 47802584^{tree} ea2908a8^{tree} 67af0dfc^{tree}
git rev-list origin/pre-main..67af0dfc        # 17 commits; each tree compared to the two above
git ls-tree -r --name-only 67af0dfc -- src/engineering/oaif2/
git ls-tree -r --name-only origin/pre-main -- src/engineering/integration/oaif_candidate/
git diff --name-status origin/pre-main...67af0dfc -- docs/governance/
git diff --stat origin/pre-main...96531b11
git diff --name-only origin/pre-main...96531b11 -- src/engineering/integration/oaif_candidate/
git show origin/pre-main:src/engineering/integration/oaif_consumer/contracts.py
git show origin/pre-main:docs/governance/zero-legacy-migration-inventory.json
git cat-file -e <rev>:docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md
git grep -c 'OAIF-REQ-C' origin/pre-main -- docs/traceability/reports/master-rtm.csv
git grep -c 'DRAFT' origin/pre-main -- docs/requirements/5.0.0/     # positive control
git grep -n 'oaif-review-pin' origin/pre-main -- tests/ .github/ src/
```

**Not run.** No test suite was executed and nothing was built locally, per the standing directive
that GitHub Actions owns the build. In particular `tests/test_migration_references.py`,
`tests/test_zero_legacy_inventory_consistency.py`, `tests/test_e02_oaif_contract_surface.py` and
`tests/test_interfaces_schema_package.py` were **read, not run**. The statements in §3 about which
tests would fail are derived from reading their resolution logic, not from an executed failure.
No CI run is cited as verification for anything in this document.

---

## 7. Derived artefacts and generator impact

This change touches no source file and no workflow, so no generated artefact is recomputed by it.
Recorded for whoever lands the surrounding work:

- `docs/verification/test-command-map.{json,md}` — not tripped (no test file added or renamed).
- `docs/architecture/5.0.0/package-layering.{json,md}` — not tripped (no package membership change).
- `docs/governance/audit-snapshots/*review-register*.json` — **not** re-published here, deliberately.
  Per §3 the register re-publication must be the LAST commit, after the inventory `to.revision`
  rebind. `docs/oaif-review-pin.json` is listed in the `zarc_paths` array of
  `docs/governance/prog-e/duplication-cross-repo-baseline.json`; that baseline enumerates **paths**,
  not digests, and the path is unchanged, so the entry stays valid.
- `docs/governance/zero-legacy-migration-inventory.json` — deliberately **not** edited (§3).
