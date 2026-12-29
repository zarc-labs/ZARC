# Branch consolidation — 2026-12-16

The original product main revision is `71554e77d64122f5c492c827a23f1ec5e6803aa9`. All open product PRs observed in the consolidation had been merged. The following preserves the exact branch tips and distinguishes active work from historical snapshots. It does not assert release, hardware, runtime, or licensing acceptance.

- The four temporary verification workflow branches are preserved through merge-parent ancestry without activating their obsolete workflows.
- The superseded claim branch records a claim in a different register format. The canonical live task-register already has this task in IN REVIEW with evidence; do not overwrite that row or activate the one-time claim workflow.
- The live task-register branch remains the authoritative coordination branch and must remain live. Main's existing register is a historical/product-tree representation, not a replacement for the live register. See [live instructions](https://github.com/zarc-labs/ZARC/blob/task-register/docs/governance/master-task-register.md).
- The licensing candidate remains an active unmerged branch. Full tree comparison found 1,483 changed paths (1,478 clean file-level changes and five overlapping changes). The candidate includes broad SPDX and REUSE changes and a branch-specific drift report. Existing licensing policy requires artifact-level authority/provenance and distribution verification; those checks have not been independently completed here. Do not mark the candidate merged or delete it. Retain the exact source for a separately reviewed migration. The branch base is f2fdb1697c9c66fadb3218de92f05d16ae4dc545.
- No full test suite was executed in this session. No tags or historical commits were rewritten.

| Original branch | Exact head | Disposition |
|---|---|---|
| `archive/pr-1329-before-rebase-65d5c6f` | `65d5c6f3c2c4d739b48c7d62cc52ba9549831239` | Already contained in main history |
| `governance/claim-zl-zr-aud-zr-20261216-06` | `402c2ed85013fe8c04835efd5891ad5ef78bb447` | Historical revision preserved in ancestry; not installed |
| `licensing/first-party-apache-headers` | `624807e3570e554718e9f6228bb19410779ea1cb` | Active, pending scoped licensing reconciliation |
| `ops/verify-consolidated-ci-repair-20261215` | `5c80af02210505a5b79ccb7dcfc980f4d558bf6f` | Historical revision preserved in ancestry; not installed |
| `ops/verify-master-register-1329-67e48d1` | `9e9d2f1e306e62584c50f489319fb98d02b030a2` | Historical revision preserved in ancestry; not installed |
| `ops/verify-memory-image-coverage-20261215` | `d996be647b999d59f29adc055562bd3bf0b7ce15` | Historical revision preserved in ancestry; not installed |
| `ops/verify-memory-startup-capacity-20261215` | `c66c0a5019dbb4b5ebb3daa1d90f087b5566549a` | Historical revision preserved in ancestry; not installed |
| `register/claim-zl-zr-aud-zr-20261216-06-0134` | `7c283e8e7b46e373efeba1317cdce1599eb5c301` | Already contained in main history |
| `register/claim-zl-zr-aud-zr-20261216-06-20261216t0133` | `e32fee959601197a139e78fbd90d65972f049f5b` | Already contained in main history |
| `task-register` | `ac4078dafac35a18a2260e8092fff36547578aa1` | Active, retained |

## Estate integration result — 2026-12-18

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-18`, under the owner directive of
2026-12-18 to integrate every change, branch and pull request onto `main` in each
repository with GitHub Actions as the build arbiter. No local test battery was
executed for this consolidation and no published branch was rewritten.

Every repository in the estate converged with `pre-main` equal to `main` and no
open pull requests:

| Repository | `main` == `pre-main` | Open pull requests |
|---|---|---|
| `zarc-labs/ZARC` | `121d6d8ac93c094ee9f3a6175efcb188cd44f045` | none |
| `zarc-labs/ZARC-Studio` | `75bd6feb491228db0aea46bfd15e7c613d40454f` | none |
| `zarc-labs/OAIF` | `f235db18928c68dc77ad7c9b0363644cc68cb1d1` | none |
| `zarc-labs/.github` | `3ea0ad54984d9d01741ce4a1213cd01135bad985` | none |

The OAIF codename cutover (104 paths renamed to semantic names) landed as
[zarc-labs/OAIF#173](https://github.com/zarc-labs/OAIF/pull/173). Its
reviewed-successor digest pins were refreshed in the same branch for
`registry/draft-interfaces.json`, `metamodel/review-01/contracts.json`,
`conformance/run_review.py` and `tests/test_review_metamodel.py`, and the
`tests/test_review_metamodel.py` evidence-revision gate now resolves a renamed
specification through
`governance/codename-cutover-decision-2026-12-18.json`, requiring the pinned blob
at both the evidence revision and `HEAD` so an unrecorded or content-drifted
rename still fails.

The branches below were each adjudicated against the measured `main` tree rather
than merged, and are retained locally as exact revisions so no unique work is
lost. `git branch` is a shared namespace across concurrent sessions, so none of
these refs was deleted here.

| Repository | Branch | Exact head | Measured disposition |
|---|---|---|---|
| `zarc-labs/ZARC` | `rescue/zarc-wp-epics-fb27a4cd` | `fb27a4cd309d5a07f93f005417b65001bb2329ea` | Regressive. Its only commit regenerates the master RTM to `BASELINE_REQUIREMENT 380` while `main` measures `382`, and `git merge-tree` against `main` exits `1`. Both substantive assertions it carries are already on `main` at `tests/test_master_rtm.py:138` and `:360`. Do not merge. |
| `zarc-labs/ZARC` | `tmp/1446` | `fb27a4cd309d5a07f93f005417b65001bb2329ea` | Scratch alias of the row above; same commit, no unique content. |
| `zarc-labs/ZARC` | `feat/1269-migration-inventory` | `aa7e0beb456b57919ea6975124e7da9f3b962b49` | Superseded. `main` carries the single revision-bound inventory `docs/governance/zero-legacy-migration-inventory-2026-12-18.md` under the same provenance token and issue reference, and no `main` artifact cites the branch's `.json`/`.md` pair. |
| `zarc-labs/ZARC-Studio` | `rescue/diag-projection-724-4e4b98ee` | `4e4b98ee6409f6d55d3cd4a27b9e59d3861f4ffc` | Archive snapshot. The deliverable for issue #724 landed through pull request #744 and the upstream `diag/projection-724` ref was pruned; the two retained commits are the one-time projection experiment and its stderr shim, which also introduce a temporary workflow and regress the derived boundaries, maturity-ladder and sdk-manifest registers against `main`. |
| `zarc-labs/OAIF` | `cutover/104-path-completion` | `dcc9a54b5ea63f7aa67187367234aa5ee2483c3a` | Superseded predecessor of pull request #173; it differs from `main` only in the files the merged branch repaired. |
| `zarc-labs/OAIF` | `owner-codename-cutover` | `b8aed731632fd5cd01913f377340f333981b3b7f` | Stale local ref for the merged branch; the integrated tip is `e47e1b8f9bd6057b4dcff59914f5a590a2d780ef`. |
| `zarc-labs/OAIF` | `wave2/governance-gates` | `e98b5a97e7e81e5d7fcae9c580726ab328e3ae3e` | Salvage checkpoint only; its own subject records work left uncommitted by a capped agent, and the `main` blobs for its touched registers are strictly newer. |

Tags remain gated on a green consolidated verification run for each `main`
revision, so `v0.1.0` (`zarc-labs/ZARC`) and `v0.3.0-rc.1`
(`zarc-labs/ZARC-Studio`) were not created by this pass. This section asserts no
release, hardware, runtime or licensing acceptance.

### Pre-1.0.0 tag namespace retirement — 2026-12-18 (later pass)

The paragraph above is retained verbatim as the record of that pass. Its premise no
longer holds: on 2026-12-18 the owner directed that every tag in all three code
repositories be deleted so that `1.0.0` could be cut as the first release from a
clean namespace. The pre-1.0.0 tags (`v0.1.0`, `v0.3.0-rc.1`, `requirements-v1.0.0`,
`requirements-v1.1.0`, `requirements-v3.0.0` and the terminology candidates) are
therefore absent, not pending, and no `releases/tag/...` link resolves for them.
Each historical baseline is now addressed by the immutable commit recorded in
`docs/architecture/baseline.json` and asserted in
`docs/verify_requirements.py`, which is a stronger immutability claim than a
movable ref. No content was lost by the deletion: every baseline tag named a commit
that is an ancestor of the current `main` of its repository (checked 2026-12-18 for
`v0.1.0`, `requirements-v1.0.0`, `requirements-v1.1.0`, `requirements-v3.0.0` and the
Studio `v0.3.0-rc.1`), so the commits survive in the branch history even though the
names do not. The separate `archive/2026-12-18/*` rescue tags did name commits that
were already unreachable from any branch; those commits were reported as held only by
`refs/rescue/*` pins in the maintainer's local clones and by the three
`estate-recovery-2026-12-18/*-rescue-refs-2026-12-18.bundle` archives, and as **not
recoverable from the remotes**. That final clause is falsified by direct re-measurement
and is corrected below.

#### Remote re-measurement correction — 2026-12-18 (same-day re-check at `c9e23c85`)

Re-measured on the live remotes at this branch's base revision, the deletion pass
removed the **product** tag namespace but left the **`archive/2026-12-18/*` rescue
namespace live on all three remotes**:

- ZARC: `git ls-remote --tags origin` and
  `gh api repos/zarc-labs/ZARC/git/refs/tags --jq '.[].ref'` both return **25 refs, all
  under `refs/tags/archive/2026-12-18/`** (4 `prebundle-2026-12-17/*`, 7 `zarc-2026-12-18/*`,
  14 `zarc-residual-final/*`); the non-`archive/` tag count is **0**. Each of the 25 tagged
  commits resolves to an object unreachable from `origin/main` (`git merge-base
  --is-ancestor` against `origin/main` fails for 25 of 25), so the rescue targets **are**
  currently recoverable from the ZARC remote.
- ZARC-Studio: `gh api repos/zarc-labs/ZARC-Studio/git/refs/tags` returns **23 refs, all
  `archive/*`**; OAIF: `gh api repos/zarc-labs/OAIF/git/refs/tags` returns **11 refs, all
  `archive/*`**. These match the 25/23/11 census recorded in
  [`release-1.0.0-baseline-2026-12-18.md`](release-1.0.0-baseline-2026-12-18.md) §3.

The correct statement is therefore: product tags (`v0.1.0`, `v0.3.0-rc.1`,
`requirements-v1.0.0`, `requirements-v1.1.0`, `requirements-v3.0.0`, terminology
candidates) are absent from the remotes, while the `archive/2026-12-18/*` rescue tags
are live remote refs and remain one of the retention layers for otherwise-unreachable
commits, alongside the local `refs/rescue/*` pins and the bundles. Anyone deciding
whether to delete the rescue namespace should treat the remote tags as the only
remote-side pin holding those commits; deleting them would leave the local pins and
bundles as the sole copies again. The earlier "not recoverable from the remotes"
sentence stands above only as the superseded report of that moment. Cutting `1.0.0` tags or GitHub Releases remains a
separate authorised step.

## Consolidated-run remedy and the Studio repair refs — 2026-12-18 (later pass)

The consolidated run at `18d919ea` failed three jobs, and both causes were committed
metadata that no longer described the tree, not code defects:

| Job | Cause | Remedy |
|---|---|---|
| `verify-studio-paired-native / studio-native`, `verify-offline-review-gates / verify-cross-repo-duplication` | `.github/zarc-studio-pin.json` still pinned Studio `9944724d` after Studio advanced through #745, #746 and #747 | [ZARC#1449](https://github.com/zarc-labs/ZARC/pull/1449) pinned `7b14793c`, the Studio `main` whose own `Consolidated main verification` reports success |
| `verify-assessment-pins / assessment-pins` | the derived pin-drift ledger recorded `drifted_pins 1626` / `drifted_records 324` against a tree that measures `1675` / `326` | same pull request refreshed the ledger with the repo's writer, leaving `pins 3957`, `records 428` and `implementation-assessments.json` untouched, then proved `"ledger_changed": false` on a re-run |

The pin file's own recorded refresh command was wrong: it said
`gh api repos/zarc-labs/ZARC-Studio/branches/main --jq .sha`, and that filter returns an
empty string because the branch object nests the revision under `commit.sha`. Following
the instruction verbatim writes an empty pin, which satisfies no rule and fails every
consumer, so the recorded procedure was corrected in the same change. The pin is not
re-advanced towards a moving `main` beyond that: the gate rule is ancestor plus a lag of
at most `max_commits_behind_main`, and at the time of writing the pin lags Studio `main`
by 12 commits, so refreshing it again would buy nothing and would pin an unverified tip.

Two ZARC-Studio refs from the same red-clearing episode had no in-repo disposition. Both
are retained, not merged, and neither was deleted here; their heads are archived as
patches under `branch-archive-2026-12-18/`.

| Repository | Ref | Exact head | Measured disposition |
|---|---|---|---|
| `zarc-labs/ZARC-Studio` | `fix/743-ladder-digest-repair` | `edaaf6020586b9a7e8be0df9b9fd933fe9da1fe6` | Content no-op. Its `docs/maturity-ladder.json` blob `8a28440dafaf8d3dec44549c7aefa3e7237f4b00` is byte-identical to the `main` blob, and `git merge-tree --write-tree` against `main` wrote `c7f5052c7bd73b1a52df8af9a9a8395bd4999a75`, which equals `main`'s tree exactly with an empty diff. The branch is not an ancestor of `main` only because its own blobs are strictly older revisions of files `main` has since repaired, so merging it changes nothing. |
| `zarc-labs/ZARC-Studio` | `fix/reds-75bd6feb-ladder-and-interop` | `0a668e644cb8e342a799cfc25810fe52a4145087` | Weaker than what shipped, and conflicting. It is the head of [ZARC-Studio#749](https://github.com/zarc-labs/ZARC-Studio/pull/749), closed unmerged at 02:55:26Z on 2026-12-18 with `mergedAt` null; `git merge-tree` against `main` exits `1`. Its `tests/zarc-peer-interop-report.test.mjs` blob `181954bf` deletes the derivation helper that `main` carries at `2e0a2ec1` and asserts a literal `PARTIAL` for the MDF peer, which pins one host outcome instead of asserting that the peer equals the halves that executed. The root-cause analysis it contributes was already recorded on `main` by #747. |

`zarc-labs/ZARC` `fix/estate-tail-2026-12-18` independently produced the identical remedy
for the same two ZARC jobs; its ledger blob matched this pass byte for byte, and its
unique `#1269` inventory-pointer edit landed when it merged as
[ZARC#1450](https://github.com/zarc-labs/ZARC/pull/1450). The register row for
`feat/1269-migration-inventory` above names head `aa7e0beb`; that branch has since moved
and its owning session still holds uncommitted edits to the same two files, so it was left
untouched rather than adjudicated twice.

This section asserts no release, hardware, runtime or licensing acceptance.

## Ref-liveness correction to the task-register instruction and the branch table — 2026-12-29

Measured 2026-12-29 at `main` tip `181f1891c918485b06a3ddaf92513fefdccf97a0` by the deep-review fix
lane `Z4-govdocs`. Nothing above is rewritten: the 2026-12-16 bullets and the 2026-12-18 passes remain
the record of what was observed on those dates. This section records only that the *present tense* of
one bullet, and the liveness of every ref this document names, are no longer true.

1. The third bullet instructs writers that "The live task-register branch remains the authoritative
   coordination branch and must remain live", linking
   `https://github.com/zarc-labs/ZARC/blob/task-register/docs/governance/master-task-register.md`.
   That instruction is inert. `git ls-remote --heads origin task-register` returns 0 lines, and
   `git ls-remote --heads origin` returns exactly two heads for this repository: `main` and
   `pre-main`. The linked blob URL returns HTTP 404, as does the raw URL
   `https://raw.githubusercontent.com/zarc-labs/ZARC/task-register/docs/governance/master-task-register.md`.
   The path it points at does not exist on `main` either — `docs/governance/master-task-register.md`
   is absent from the tree; the register content lives on `main` as
   `docs/governance/master-task-register.csv` plus the reconciliation records
   (`master-task-register-reconciliation-2026-12-16.json`/`.md`,
   `master-task-register-priority-map.json`) and the audit snapshots under `docs/governance/audit-snapshots/`.
   The same instruction is repeated in the present tense at
   `docs/governance/audit-snapshots/2026-12-16-qualification-gate-reconciliation.md`, which is an
   immutable dated snapshot and is therefore left untouched; this section is its correction.
   The retirement that removed the branch is recorded, in aggregate, by
   [`estate-archive-retirement-2026-12-29.md`](estate-archive-retirement-2026-12-29.md), which does not
   name `task-register` individually — so a writer following the 2026-12-16 instruction today has no
   redirect, which is the reason this section exists.
   **Replacement instruction, effective 2026-12-29:** treat `main`'s
   `docs/governance/master-task-register.csv` and the tooling that republishes it as the coordination
   authority. No branch name in this document may be treated as live without re-measuring it.

2. Anchor liveness was re-measured, and the review's own claim about it needs refining. This document
   publishes 27 distinct 40-hex tokens in 23 table rows (19 of those rows name a branch and its tip;
   4 name a repository and its tip). Resolving each token:
   - In the clones available to this lane (`git cat-file -t` against the ZARC worktree, the
     `ZARC-Studio` snapshot and the `OAIF` snapshot): **18 of 27 resolve, 9 are absent**.
   - On the host (`gh api repos/zarc-labs/<repo>/git/commits/<sha>`): **8 of those 9 return 200**, so
     the misses above are objects that the local clones never fetched or have garbage-collected, not
     objects GitHub has lost.
   - Exactly **one token resolves nowhere**: `aa7e0beb456b57919ea6975124e7da9f3b962b49`, the recorded
     head of `zarc-labs/ZARC feat/1269-migration-inventory` at line 61 above (HTTP 404 from the host,
     absent from every local clone, and absent from `git ls-remote origin 'refs/pull/*/head'`). The
     paragraph following the 2026-12-18 table already notes that branch moved and was left
     unadjudicated; as of today its recorded tip is unrecoverable, so that row's "exact head" is no
     longer a preserved identity.
3. Ref-level state, which is what a reader can act on: `git ls-remote --heads origin` gives 2 heads
   (`main`, `pre-main`) in `ZARC`, `ZARC-Studio` and `OAIF`, and 1 head (`main`) in `zarc-master-srs`
   and `OAIF-verification`. **None of the 19 branches named by this document is live**, including the
   row whose disposition reads "Active, pending scoped licensing reconciliation"
   (`licensing/first-party-apache-headers`, line 15) and the recovery carrier
   `archive/pr-1329-before-rebase-65d5c6f` (line 13), which the same table calls "Already contained in
   main history" and whose branch is gone regardless. The document's stated purpose
   — "preserves the exact branch tips" — is therefore now a statement about commit objects, not about
   refs a writer can check out, and the SHA-pinned readings above are the only surviving handle.

This section asserts no release, hardware, runtime or licensing acceptance, records no reviewer or
approval, and was authored by an agent without independent review.
