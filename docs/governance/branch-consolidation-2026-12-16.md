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
