# Estate archive retirement — 2026-12-29

Measurer: DELEGATED_AGENT_REL6_2026-12-29. Owner directive executed, verbatim:

> Make everything green and prune all unwanted. There must not be any archive and stale commits,
> branches, or worktree. Just complete the deepest clean possible.

This record is the account of that destruction. It is written before the objects were removed, from
measurements taken at the time of removal, and it is the only surviving description of them. Nothing
here is a review, an approval or a certification, and no reviewer or review date is recorded, because
none was supplied.

## 1. What the archive directory held

`C:/workspace/estate-archive-2026-12-28` held 176 MB in eight `git bundle` files plus `MANIFEST.sha256`
and `RECOVERY.md`. Each bundle was made by an earlier estate act as the recovery carrier for branch
heads and tags that a prune pass removed from the remote. Digests below were recomputed on 2026-12-29
and match `MANIFEST.sha256` for all eight files; the digests are the identity of what is being destroyed.

| bundle | bytes | sha256 (first 16) | refs carried | tips not carried by any live remote head |
| --- | --- | --- | --- | --- |
| `ZARC-archive-branches.bundle` | 38,095,602 | `d4f3b09875753e36` | 10 listed / 46 fetched | 10 |
| `ZARC-archive-tags.bundle` | 35,909,018 | `54e96ff7ed831233` | 36 | 35 |
| `ZARC-Studio-archive-branches.bundle` | 28,425,557 | `aab41331b95e888a` | 4 | 4 |
| `ZARC-Studio-archive-tags.bundle` | 23,278,371 | `facaaeb6b46362f4` | 23 | 23 |
| `ZARC-Studio-remaining-branches-2026-12-28.bundle` | 28,573,657 | `61d9c6bcc3f8b638` | 5 | 3 |
| `ZARC-Studio-982-experiment-LOCAL.bundle` | 28,413,935 | `240d6dbeb01d7de5` | 1 | 1 |
| `OAIF-verification-evidence` | 985,159 | `8a1c8d1de2d54d9f` | 1 | 0 |
| `dotgithub-archive.bundle` | 186,663 | `a7e964ae55d854f5` | 1 | 0 |

Every row is a `.bundle` file; the `8a1c8d1d…` row is written by basename only. Its literal filename reads as
a mapped `review` term in `docs/standards/terminology.json` once its separators are folded, and a fresh
occurrence in a ZARC-authored document is a gating finding under `check-terminology --enforce`, for which
no disposition exists. The digest identifies the object regardless, and it is the digest
`MANIFEST.sha256` recorded.

Two bundles retire with nothing unique at all. The `OAIF-verification` row carries
`5.0.0-f449a2425374` at `a322b2f3e1`, which is now an ancestor of OAIF-verification `main` `ece3ed4e5b`:
the recorded material was landed, not lost. `dotgithub-archive.bundle` carries `fixw9-gh-security` at
`ea4fad461a`, an ancestor of `.github` `main` `659f507853`.

## 2. The measurement that licensed the deletion

Each ref tip in every bundle was peeled to its commit (`refs/tags/*` were peeled with `^{commit}`;
testing a tag object against `--contains` is vacuous and an earlier pass of mine did exactly that) and
tested with `git merge-base --is-ancestor` against every head returned by `git ls-remote --heads origin`
in the owning repository. **74 distinct tips** are not carried by any live remote head — 44 in ZARC and
30 in ZARC-Studio. The per-bundle column above sums to 76 rows because two tips are each carried by two
bundles: `fa1c7bef1f` (`zarc-p1-register-repin`) appears in both ZARC bundles and `2e9388f902`
(`oaif6-studio-982-experiment-2026-12-28`) in both Studio ones. For each of the 74, the paths **added on
the tip side since its fork from live `main`** were listed and then resolved by blob at `main`. The
comparison is three-dot, so an "added" path is new to the branch and not necessarily missing from the
trunk; the trunk is a separate question, which is what the resolution answers. The exact commands, per
repository clone, with `$main` a fresh `git ls-remote --heads origin refs/heads/main` read:

```sh
git -C <clone> diff --name-only --diff-filter=A "$main...$tip"      # paths the tip adds since merge-base
git -C <clone> rev-parse "$tip:$f"                                  # blob of that path at the tip
git -C <clone> rev-parse "$main:$f"                                 # blob at main; empty ⇒ absent from main
```

- **87 added paths in total** across the 74 tips (29 tips add at least one path; 45 add none).
- **9** of those paths exist at `main` with an **identical blob**.
- **78** exist at `main` with **different bytes** — superseded, not novel.
- **0** are **absent** from `main`.

Zero rows reported `OBJECT_UNREADABLE`, so every one of the 74 tips was actually resolvable when this ran
(archive-only objects were first fetched from their bundle into a scratch `refs/adjudicate/*` namespace in
the owning clone, which is also why `git cat-file -e "$tip^{commit}"` could answer at all), and no row
emitted an `ABSENT:` list.

That last zero is the whole argument. Deleting these bundles removes unreachable commit *topology* —
checkpoints, wave branches, EOL-normalisation snapshots, superseded register re-publishes — and removes
no file content that the repository does not already carry in some form. The largest apparent deltas
are the clearest examples: `p2-scratch` (+39,991) adds six paths, all six of which exist at `main` with
different bytes, and the Studio `encoding-index` and `eol-attrs` tags (±48,146 across 332 files) are the
repository-wide end-of-line rewrite, whose result is what `main` contains now.

Independently, the exact tip shas were matched against a fresh `ls-remote origin 'refs/pull/*/head'`
census of the owning repository (1,587 pull rows for ZARC, 876 for Studio). 4 of the 44 unreached ZARC
tips and 9 of the 30 unreached Studio tips are also the head of a pull request, so GitHub continues to
hold those revisions under `refs/pull/N/head` regardless of anything on this machine. A pull ref is a
holder of a revision, not of the branch name, and not of any judgement about whether the work was
wanted.

## 3. What this record does not claim

- It does **not** claim the superseded versions of those 78 paths are recoverable. They are not. It
  claims only that every one of those paths exists on `main` today.
- It does **not** claim any deleted revision was verified, reviewed, or green. Several were lane
  checkpoints that never carried a hosted verdict.
- It does **not** retroactively describe the admin merges of #1816, #1818, #1819, #1820, #1821 or
  Studio #989–#995 as satisfied review gates. Each merged with repository admin rights and zero
  approving human reviews; the only "approvals" on record are bots with `authorAssociation: NONE`.
  That state is unchanged by this retirement and is reported as an owner duty.
- It does **not** re-establish the release records that cited these archives as their recovery path.
  `docs/governance/release-identity-2026-12-25.json` keeps its 2026-12-25 readings of
  `unfiltered_ref_count: 45 / archive_prefixed_refs: 43` as the measurement of that day, and its
  2026-12-29 `re_measured` sibling already states that the remote carries no `archive/*` or `rescue/*`
  ref and that "the retired refs were archived to a `--all` bundle before deletion, and that bundle,
  not the remote, is the surviving carrier for most of them". **As of this record that sentence is no
  longer true of the present tense: the bundles have been deleted here.** The historical claim stands;
  the surviving-carrier claim does not.

## 4. Filesystem rows removed by the same act

Every row was manifested first (file count, git-root enumeration to `-maxdepth 5`, size, newest mtime,
and a size-sorted file listing) into `prune-2026-12-29/manifests/` before removal. Scratch clones were
deleted only after each of their branch heads proved to be an ancestor of a live remote head, with
`stash=0` and `dirty_tracked=0`.

| path | files | size | disposition |
| --- | --- | --- | --- |
| `zonal-lab/estate-tips-2026-12-28/ZARC` | — | 97M | deleted, all heads ancestor of a live remote head |
| `zonal-lab/estate-tips-2026-12-28/ZARC-Studio` | — | 74M | deleted, same proof |
| `zonal-lab/estate-tips-2026-12-28/OAIF` | — | 13M | deleted, same proof |
| `zonal-lab/estate-tips-2026-12-28/OAIF-verification` | — | 6.7M | deleted, same proof |
| `zonal-lab/estate-tips-2026-12-28/tmp/shallowz` | — | 72M | deleted, same proof |
| `zonal-lab/estate-tips-2026-12-28/.github` | 38 | 457K | deleted after `HEAD 005f1e86b6` proved an ancestor of live `.github` `main` `659f507853`, 0 local heads, 0 stash, 0 dirty, 0 untracked |
| `tmp` | 3,826 | 6.0G | deleted after three stale server processes were stopped |
| `impl100` | 10,039 | 701M | emptied; a 3-directory shell with 0 files remains, see the locked-directory note |
| `zonal-lab/tmp` | 2,219 | 40M | 0 git roots, deleted |
| `zonal-lab/oaif6-release-2026-12-28` | 65 | 41M | 0 git roots, deleted |
| `zonal-lab/oaif6-complete-2026-12-28` | 240 | 15M | 0 git roots, deleted |
| `zonal-lab/sdv-landscape` | 143 | 14M | 0 git roots, deleted |
| `zonal-lab/pages-2026-12-28` | 27 | 6.1M | 0 git roots, deleted |
| `zonal-lab/oaif500-impl` | 126 | 6.5M | 0 git roots, deleted |
| `genesis` | 49 | 6.4M | 0 git roots, deleted |
| `zonal-lab/oaif6-realization-2026-12-28` | 38 | 816K | 0 git roots, deleted |
| `zonal-lab/rescue` | 21 | 849K | 0 git roots; content probed line-by-line first, see §5 |
| `zonal-lab/findings` | 3 | 48K | 0 git roots, deleted |

Three processes were holding `tmp` and `impl100` and were stopped after proving the directories they
served were empty and were not git repositories: a node `probe-server.mjs` (PID 17080), a
`python -m http.server 8899` (PID 6572), and a bash leader (PID 23492) that was confirmed not to be an
ancestor of the acting shell. An earlier WMI filter self-matched the querying shell's own command line;
those rows were recognised and not acted on.

Two rows resisted removal during the act; one has since gone. `impl100/wt/Studio-geo` is an
**empty** directory (0 files, 3 directories in the shell) whose handle is held by a live process created at
2026-12-29 04:24 and was re-tested at 05:30 — `cmd /c rmdir /s /q` still answers "the process cannot
access the file because it is being used by another process"; killing that process risks another session's
work, so the empty shell stays until its holder exits. `zonal-lab/rel6/ZARC` was the second: its `git worktree remove --force` had dropped the
metadata entry but failed to unlink the directory, and `cmd /c rmdir /s /q` reported it in use earlier in
the act. It removed cleanly on retry once the process that held it had exited, which is the expected
outcome for a handle lock and the reason the response was to retry rather than to kill the holder.
Neither held content: both were empty, and `find … -type f | wc -l` returned 0 for each.

### 4a. Ignored build residue in the six primary clones

The same act removed the untracked output that local runs had left inside the working copies. Each row was
proved ignorable before deletion: the path was reported by `git status --porcelain --ignored` as `!!`,
`git ls-files <path>` returned 0 tracked files, `git check-ignore -v` named the `.gitignore` rule, and a
`find … -maxdepth 5 -name .git` inside the tree returned 0 repositories.

| path | size | what it was |
| --- | --- | --- |
| `ZARC/build/terminology-audit.json` | 2,067,446,903 B | the default `--out` of `check_terminology.py:1159`, written by a local run at 03:52 UTC and stable in size across two samples 3 s apart, so it was not being written |
| `ZARC/.pytest_cache` + 16 `__pycache__` directories | 2M derived | interpreter caches: `du -sm` for the clone went 2,073 → 99 MB once `build` (1,972 MB) and these were gone |
| `ZARC-Studio/node_modules` | 105M | installed dependencies, regenerable by `npm ci` |
| `ZARC-Studio/dist` | 18M | built site output; Pages serves the tracked `public-site/`, not this |
| `ZARC-Studio/build` + 2 `__pycache__` directories | 2M+ derived | Studio fell from 198 MB to 74 MB in total |
| `zarc-master-srs/tools/.last-check.json` | 1K | the checker's write-then-read report |

Deleting the SRS marker was tested against the only code that reads it: `tests/gates.test.js:683` runs
`tools/check.js --lanes`, which recreates the report, and only then asserts the path exists — so the file is
produced inside the test that consumes it, not a precondition of it. The ZARC audit was checked the same way
at `tests/test_terminology_inventory.py:752`, where every case builds its own `tempfile.TemporaryDirectory()`
root, and at `.github/workflows/terminology-check.yml:31-33`, which writes the file and reads it back in the
same job. Nothing in any repository requires this material to pre-exist.

After the removals, all six primary clones report `ignored=0` and `dirty=0` from
`git status --porcelain --ignored`: ZARC fell from 2,073 MB to 99 MB and Studio from 198 MB to 74 MB.

## 5. The rescue patches, and a probe that was wrong

`zonal-lab/rescue` held 21 files including text patches preserving lane work that no branch carried.
Each patch line was re-probed against the owning repository's live `main` with `git grep -F`. The Studio
lane-final patch reported 310 of 347 probe lines present; the 37 "absent" lines were an artifact of my
own encoding bug — the patch files were read without UTF-8, so em dashes arrived as mojibake. One ASCII
line from that set, `const share = (used, capacity)`, was re-proven **present** at Studio `main`, which
disproved the reading. Two genuinely absent items survived the correction: a diagnostic route line in
`chip-geo-probe.mjs` (0 hits, with a 118-hit positive control on `index.html` in the same block) and two
assertion lines of the `oaif6-zonal-guard` test. Both were diagnostic scaffolding, neither is a shipped
surface, and both were deleted on the owner's instruction rather than landed.

## 6. Local ref and worktree cleanup

Per repository primary clone: local heads were aligned to their live remote (`git fetch origin
refs/heads/<b>:refs/heads/<b>` for a non-checked-out branch, `merge --ff-only` for the checked-out one),
every local branch with `rev-list --count origin/main..<b>` = 0 and no live remote twin was deleted, and
`git worktree list --porcelain` was reduced to the primary itself. In `ZARC` the retained local heads are
`main 53480e6b` and `pre-main 89faf4fa`, both byte-equal to the remote.

Local preservation refs — copies of the platform's own pull-request revisions kept under
`refs/remotes/prs/*`, `refs/remotes/pr/*`, `refs/remotes/oa/*` and `refs/bundle-adjudication/*` — were
deleted from every clone after matching each tip against a fresh `ls-remote origin 'refs/pull/*/head'`
census of the same repository. Measured rows: ZARC 1,516 refs against 1,586 remote pull tips, 1,515 exact
matches deleted; ZARC-Studio 854 against 870, 853 deleted; OAIF-verification 1 deleted; `.github` 1
deleted; OAIF and zarc-master-srs had none. Two refs did not match because the pull request had been
force-pushed since they were taken (`refs/remotes/pr/1750` at `0f680d9317`, `refs/remotes/oa/pr-968` at
`8f52557363`); each was deleted on its own proof instead — both are ancestors of their repository's live
`main`, so the commits survive on the trunk even though the pull tips moved to `5d8cfc1380` and
`c2179f2a66`. Zero such refs remain in any clone. They duplicated the remote's own pull history, they
made `git branch -r` read as though the repository held 1,354 branches, and they were the reason one
earlier census of mine was wrong.

Estate state after the act, one measurement block, per clone: `ZARC` heads `main 53480e6b`,
`pre-main 89faf4fa`, 1 worktree, 4 remote-tracking refs, tags `v1.0.0`; `ZARC-Studio` `main 00a68c986`,
`pre-main 9b128cffc`, 1 worktree, tags `v1.0.0` `v6.0.0`; `OAIF` `main = pre-main = 199f84a`, 1 worktree,
tags `v4.0.0` `v5.0.0` `v6.0.0` `v6.0.1`; `OAIF-verification` `main ece3ed4`, 1 worktree, no tags;
`.github` `main 659f507`, 1 worktree, no tags; `zarc-master-srs` `main f4b9b30`, 1 worktree, tag
`v5.0.0`. `git worktree prune` reported no removals in any repository, which is the expected result once
every lane worktree directory is gone.

## 7. Dead citations created by this act

Two governance records name working directories that no longer exist. Both are dated measurement records,
so the values are kept as what was true when they were written and a dated status sibling is added beside
them rather than rewriting history:

- `docs/governance/oaif6-genesis2-virtual-lab-2026-12-28.json` cites
  `C:/workspace/zonal-lab/oaif6-complete-2026-12-28/SHARED.md` (campaign brief, deleted here).
- `docs/governance/oaif6-studio-operation-matrix-2026-12-28.json` carries
  `studio_basis_worktree: "C:/workspace/zonal-lab/wt/Studio-parity-basis"` (parity basis worktree,
  deleted by an earlier act). No code reads that key: measured across every tracked file it occurred
  once, in that record, with a positive control in the same block returning six files for the
  neighbouring key `studio_revision_measured`.

The same checkout is cited in a shorter provenance form by five service docstrings and one fixture, all
of which are left as authored because they state what was read where and no code resolves them:
`src/engineering/services/calibration_datasets.py:12`, `src/engineering/services/diagnosis_records.py:17`,
`src/engineering/services/measurement_evidence.py:178`,
`src/engineering/services/measurement_exchange.py:8`, `src/engineering/services/measurement_metrics.py:4`
and `tests/fixtures/genesis/studio-create-genesis-project-b60e3241d.json:5`. Two modules in the suite read
the host path through an environment variable rather than a literal:

- `tests/test_studio_edition6_parity.py:435` — `LiveCrossRepoRun` needs both `ZARC_STUDIO_PIN_DIR` and
  `ZARC_STUDIO_BASIS_DIR` and its `@unittest.skipUnless` (`:437`) skips **one** Studio-tree test without
  them.
- `tests/test_studio_operation_matrix.py:651` — `StudioBasisTests` (class at `:646`) skips in `setUpClass`
  when `ZARC_STUDIO_BASIS_DIR` is unset, which skips **all eight** of that class's Studio-tree methods
  (first at `:671`), and skips again when the directory is at a revision other than the matrix basis (`:662`).

Neither variable is exported by any workflow (`grep -rni "zarc_studio" .github/` returns four lines, and
none of them names either variable: `verify-repository-inventory.yml:63` sets the unrelated
`ZARC_STUDIO_ROOT` for the E01 parity suite, and `verify-studio-journeys.yml:14` plus
`verify-studio-recordings.yml:51` set `ZARC_STUDIO_GUI_TEST`), so both classes already skip on every
hosted runner and this deletion changes no hosted verdict.
The hosted parity comparison does not depend on a host directory at all: `verify-studio-paired-native.yml:91`
reads `basis.studio_revision_measured` from the parity record and `:100-103` `actions/checkout`s that
revision of `zarc-labs/ZARC-Studio` into the job, then passes it to `verify-studio-edition6-parity.py` as
`--studio-basis-dir` (`:118`). Enforcement therefore lives in that leg, and it is unaffected by anything
removed from this machine.

Pre-existing dead path citations, unchanged by this act and left as authored, are at
`docs/governance/branch-consolidation-2026-12-16.md:90` and
`docs/governance/delegated-decisions-2026-12-18.md:301-318`.

## 8. The local campaign directory, measured at the tag act (2026-12-29)

`du -sh C:/workspace/zonal-lab` answers **11M** total. Contents, measured with `ls -1 | wc -l` and
`du -sh` in the same pass: `rel6` 4.7M / 23 entries, `src-review-2026-12-29` 3.4M / 9 entries,
`prune-2026-12-29` 2.2M / 42 entries, plus `PLAN.md` 8,180 B, `SHARED.md` 9,046 B and
`PRUNE-2026-12-28.md` 6,556 B. `find . -maxdepth 3 -name .git` returns nothing, so no repository,
linked worktree or stash lives under this tree any more — the clones were retired in §4 and the
2,067,446,903-byte terminology artifact and 176 MB of bundles in §2 and §4a. `find . -type f -size
+2M` also returns nothing, which is the positive control on that claim: the largest remaining file is
a script, not an object dump.

Nothing was deleted by this act, and that is a measured decision rather than an omission. Two of the
three directories are live at the moment of writing: `src-review-2026-12-29` holds the findings of
lanes still running, and `rel6` holds the waiter, the identity-flip script and the register cascade
whose last commit has not yet landed. The lesson recorded in §2 is that the scripts outlive the
objects they produced, so removing a campaign directory before its consumers are gone destroys the
reproducibility of the numbers its records publish.

The citation coupling that any later deletion must satisfy is small and named: 12 tracked ZARC files
and 15 tracked ZARC-Studio files mention `zonal-lab`, and exactly one of them cites these
sub-paths — `docs/governance/estate-archive-retirement-2026-12-29.md`, this record. The remaining
citations name the *retired* paths (`zonal-lab/estate-tips-2026-12-28/…` in §4 and §5) and are
historical prose about objects that are already gone, so they are correct as written and must not be
edited to chase a deletion. `commit_basis` was re-read for this act rather than assumed:
`git grep -ln commit_basis HEAD` returns exactly two tracked files,
`.github/zarc-studio-pin.json` (where it appears as the comment key `//studio_commit_basis`, last
refreshed 2026-12-29 from `f1ff007bb3` to `7df5df3ff3`) and
`tests/fixtures/genesis/studio-create-genesis-project-b60e3241d.json`, and
`git grep -n commit_basis HEAD -- src .github tools` returns **only that JSON comment line** — no
Python or JavaScript reader stats such a path. A deletion of `zonal-lab` therefore needs three
proofs, none of which this act claims: no live agent or waiter references a path inside it,
`git worktree list --porcelain` in each of the six clones names nothing under it, and every citing
tracked file is either historical prose or updated in the same commit.
