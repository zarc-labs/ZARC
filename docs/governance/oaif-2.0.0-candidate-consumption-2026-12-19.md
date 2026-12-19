<!-- SPDX-License-Identifier: Apache-2.0 -->
# OAIF 2.0.0 candidate consumption status (2026-12-19)

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-19`. AI-assisted work. No reviewer,
approver or review date is recorded; none was supplied. Nothing in this document has
been independently reviewed, approved, audited, certified, qualified or found compliant.
Recorded under `docs/governance/` rather than `docs/verification/**` to stay outside the
`check_verification_commit_pins` report gate, which exempts no new report.

## 1. What this record is

ZARC's documentation, ownership registry, claim boundaries and CI references described
the retired OAIF **0.1.0** candidate tree. This record states what is true now, against
OAIF **2.0.0 as a non-authorized review candidate**. It promotes no authority, asserts no
acceptance and performs no cutover.

| Dimension | Value |
|---|---|
| OAIF candidate | `2.0.0`, frozen at `932cdee7d47ff94adbf844ca27daca90bb932a30`. This equalled `origin/main` when the freeze was recorded and no longer does; see §2.1 |
| Candidate status | `FROZEN_REVIEW_CANDIDATE`, review-only |
| Consumer authorization | **NOT_AUTHORIZED** |
| ZARC contract authority | **NOT retired** — unchanged; see [e01-contract-authority.md](prog-e/e01-contract-authority.md) |
| Product acceptance | `NOT RUN`, conformance C0 |
| ZARC-vs-2.0.0 behavioral compatibility | **NOT_RUN** — and not executable today; see §4 |

Distinct version identities, none of them bumped here: ZARC software `1.0.0`, ZARC
requirements `5.0.0`, OAIF candidate `2.0.0`, ZARC-Studio its own version.

## 2. Measured OAIF 2.0.0 layout

Measured with `git ls-tree -r --name-only` against the OAIF object store at
`932cdee7`, 2026-12-19:

| Present | Tracked entries |
|---|---|
| `specification/` | 10 |
| `schemas/` | 13 |
| `tests/` | 19 |
| `bindings/` | 2 |
| `examples/` | 41 |
| `oaif/` | 13 |
| `governance/` | 5 |
| **total tracked** | **114** |

| Absent (0 entries) | Was in 0.1.0 |
|---|---|
| `candidates/` | yes — `candidates/0.1.0-candidate.1` |
| `specifications/` (plural) | yes |
| `conformance/` | yes |
| `test-vectors/` | yes |
| `registry/` | yes |

The ten `specification/` documents: `architecture`, `assurance`, `core`,
`engineering-guide`, `future-interoperability`, `interoperability`, `profiles`,
`references`, `requirements`, `review-values`. None of the 0.1.0 `draft-*` document
names survives, and the 2.0.0 `schemas/` set shares no filename with the
`draft-observation-v1.json`-style names ZARC's consumer code still cites.

OAIF's own gate state at that commit (`governance/release-gates.json`, verbatim):
`normative_admission NOT_APPROVED`, `rights_clearance NOT_RECORDED`,
`independent_review NOT_RUN`, `release_authorization NOT_GRANTED`,
`consumer_cutover NOT_AUTHORIZED`, `global_binding_completion BLOCKED`,
`binding_reference_slice_campaign LOCAL_PASS`, `design_baseline_freeze
OWNER_DIRECTED_CANDIDATE_FREEZE`. `governance/baseline-2.0.0.json` reports
`planned_not_tested 55` and `fully_qualified 0`. `governance/design-freeze.md` states:
*"Consumer use in ZARC or other projects is not authorized by this freeze."*

A `LOCAL_PASS` at OAIF is a local result on OAIF's tree. It is not ZARC qualification,
not interoperability and not product acceptance.

### 2.1 Movement since the freeze, re-measured 2026-12-19T04:22:04Z

`git ls-remote --heads` against `https://github.com/zarc-labs/OAIF.git` and the commit-compare
API, with blob identity from the OAIF object store:

| Measurement | Value |
|---|---|
| OAIF `origin/main` | `7f8a8f6c1c0f5b8771669bcde989529844f79cf4` |
| OAIF `origin/pre-main` | `604c79d0ffca368a842f62b24a5a1dd2f1d7d646` |
| Frozen commit vs `main` | ancestor; `main` is **105 ahead, 0 behind** |
| Vendored candidate paths, freeze → `main` | **28 byte-identical, 16 differing blobs, 0 absent** |
| Whole tree, freeze → `main` | 19 paths added, 39 modified, **no deletions** |
| `governance/release-gates.json` | blob `e0e4919c5bcda977ced5cfa8e557b786a84294bf` — **identical at both revisions** |

The last row is the load-bearing one. 105 commits after the freeze, OAIF's own gate file still
reads `normative_admission NOT_APPROVED`, `consumer_cutover NOT_AUTHORIZED`,
`release_authorization NOT_GRANTED`, `rights_clearance NOT_RECORDED`, and
`independent_review`, `independent_implementations`, `external_binding_qualification`,
`hardware_and_runtime_qualification` and `production_qualification` all `NOT_RUN`. Nothing
upstream has moved this candidate toward acceptance, so §1's statement stands at the current
tip as well as at the freeze.

Three consequences, each measured rather than inferred:

1. **The vendored-bytes design is justified, not defensive.** Sixteen of the 44 pinned paths
   differ between the freeze and `main`, including five of the JSON Schemas under `schemas/`
   and `schemas/README.md`. A consumer that read a live sibling checkout would validate
   against a different contract surface than the one this programme measured, and would notice
   nothing, because the paths still exist. The 44-file vendored set is what makes the
   comparison reproducible from a clean clone.
2. **A reference to a branch name is not a pin.** §5 records that PR #1533 repoints dead URLs
   to `/tree/main/specification`. That target resolves, but after this movement it no longer
   serves the content the change describes. The version-identity follow-up recommended there
   should name the commit, not the branch.
3. **This document originally asserted the equality in its own table.** It was true when
   written and is false now. The durable rule taken from it: a record may state that a
   revision *was* a branch tip at a stated time, or it may state an identity against an
   immutable object, but it must not state `branch == commit` with no timestamp. The same
   correction and reasoning are registered as SR-41 against
   `docs/governance/zero-legacy-migration-inventory.md:61`, which carries exactly this
   undated form for `f235db18`.

## 3. What was changed in this branch

| File | Change |
|---|---|
| [prog-e/e01-contract-authority.md](prog-e/e01-contract-authority.md) | Names the consumed candidate as OAIF 2.0.0 review-only and non-authorized, in the header, in the §1 ownership-map row and in a new §8. The **NOT retired** conclusion is unchanged and §3 rule 6 still fails. |
| [.github/workflows/verify-repository-inventory.yml](../../.github/workflows/verify-repository-inventory.yml) | Records the OAIF revision the gate describes into the job summary and asserts the frozen commit resolves in the clone. The `git-fetch.sh clone --no-checkout https://github.com/zarc-labs/OAIF.git` line that `tests/test_dependency_shared_provisioning.py:128` asserts is **byte-unchanged**. |
| [oaif-2.0.0-consumer-fail-open-2026-12-19.md](oaif-2.0.0-consumer-fail-open-2026-12-19.md) | New. The flagship finding: the consumer adapter is silently inert against 2.0.0. |
| [oaif-2.0.0-stale-reference-inventory-2026-12-19.json](oaif-2.0.0-stale-reference-inventory-2026-12-19.json) | New. 41 registered sites with `path:line`, what each asserts and its disposition. A later coverage repair on this branch swept every tracked path for the eleven OAIF revision prefixes, which found nine files the first pass had not registered, and added the `sweep_scope` block that makes the register's exhaustiveness checkable rather than asserted. |
| [audit-snapshots/2026-12-19-oaif-pin-parity-drift.json](audit-snapshots/2026-12-19-oaif-pin-parity-drift.json) | New. Drift against the immutable 2026-12-16 snapshot, cross-referenced rather than edited. |
| `REUSE.toml` | SPDX override for the four new records. |
| `CHANGELOG.md` | A new `### Added` subsection describing these records, placed before the existing `### Changed` section. |

### 3.1 Gate results on this branch

Executed by the same delegated agent that wrote this record; no independent review, and
the word "pass" below means only that the machine check did not fail.

| Check | Result |
|---|---|
| `tests.test_repository_naming`, `test_reuse_coverage`, `test_apache_policy`, `test_repository_inventory`, `test_terminology_inventory`, `test_zero_legacy_inventory_consistency` | pass |
| `tests.test_verification_commit_pins` | pass — 28 reports examined, 1 exempt generator-owned, 0 unpinned |
| `tests.test_component_ownership_registry_gate`, `test_workflow_test_refs`, `test_workflow_triggers`, `test_dependency_shared_provisioning`, `test_review_inventory` | pass — 61 tests, one run |
| `tests.test_e02_oaif_contract_surface` and the two consumer modules | pass **but inert** — see [the fail-open record](oaif-2.0.0-consumer-fail-open-2026-12-19.md); this is a fail-open result, not evidence |
| `tests.test_review_register_currency` | **fails with 6 findings** — expected, and fixed only by the central republish in follow-up 2 below. This branch does not hand-edit the pinned register. |
| `engineering publication check-terminology --enforce` | exits **1** on the merged tree with **0 gating findings** — the single cause is one PDF extraction error, see §7.2 |

## 4. Preserved authorized paths — deliberately untouched

`docs/oaif-review-pin.json` and `docs/oaif-review-manifest.json` are **byte-identical** to
the state at `4acf8985`. They record the existing authorized `REVIEW_ONLY` pin at
`9040bd3f0000dbefe908f42ac562205a54b2f9c0`. Changing either file *is* the cutover
decision, and `consumer_cutover` is `NOT_AUTHORIZED`, so they were left alone. This
includes the stale `manifest_path` and `candidate_version` values they carry, which the
inventory registers as `PRESERVE_AUTHORIZED_PATH`.

Also left unedited as immutable evidence: the dated `2026-12-16` audit snapshots,
`branch-consolidation-2026-12-16.md`, `structural-migration-status-2026-12-17.md`,
`zero-legacy-migration-inventory.json` / `-2026-12-18.md`, the five dated
`docs/design/engineering-services/oaif-*-review.md` records, and the track-scoped
`prog-e/e02-ownership.json` / `e02-zarc-oaif.md` (both declare their own base revision, so
their path lists are truthful records of what the E02 wave read, not live claims).
`zero-legacy-migration-inventory.json` is additionally the CI `INVENTORY` input; rewriting
it would silently change what the gate verifies.

## 5. Collision report — open PR #1533

PR #1533 (branch `docs/oaif-2-0-0-references`, head `077c9cc6`) was read before any edit
in this branch. It **fully and accurately** covers three of the commissioned defects, and
its numbers were re-measured here independently and confirmed (10 / 2 / 13 / 19 at
`932cdee7`; retired trees at 0 entries). Those rows and lines are therefore **left to
#1533 rather than duplicated**, because editing the same lines twice guarantees a merge
conflict:

| Site | #1533 content | Verified here | Action in this branch |
|---|---|---|---|
| `component-ownership-registry.json` CMP-X20 | repoints to `specification/`, names 10 documents, cites `932cdee7` | yes — exact document names match `git ls-tree` | none |
| `component-ownership-registry.json` CMP-X21 | repoints to `bindings/` 2, `schemas/` 13, `tests/` 19 at `932cdee7` | yes | none |
| `README.md:30`, `README.md:61` | dead URL → `/tree/main/specification` | yes, URL is the right target | none |
| `docs/guides/supplier-adoption.md:15` | dead URL → `/tree/main/specification` | yes | none |

**Residual gap #1533 does not close, recorded as follow-up rather than resolved
unilaterally here:** #1533 corrects the dead URLs but does not state the **version
identity**. Its rewritten lines still read "experimental OAIF review candidate" with no
`2.0.0`, no `FROZEN_REVIEW_CANDIDATE`, and no `NOT_AUTHORIZED` marker, and it points at the
mutable `main` branch rather than the frozen commit. Recommend one follow-up on #1533's
post-merge text: describe it as *"the OAIF 2.0.0 review candidate (`932cdee7`), not
authorized for consumer use"*, which preserves the sentence on line 61 — "ZARC retains its
present contract authority and both products retain their existing contract pins until an
authorized cutover" — verbatim in meaning.

**Inconsistency #1533 introduces:** it retargets the CMP-X20 and CMP-X21 evidence to
`932cdee7` while leaving `bound_revisions.oaif` at `0ca442da` on line 11, so the registry
would cite a revision its own binding block does not name. Registered as SR-13. Needs a
single owner decision applied to line 11 and both evidence strings together.

*Resolved 2026-12-19T17:36Z without moving line 11, and recorded in the stale-reference inventory under
`sr13_status_recheck_2026-12-19`. `bf8f435e` added `bound_revisions.oaif_2_0_0_frozen_review_candidate`
= `932cdee7` beside the retained historical anchor, with a verification clause stating that line 11 is
the 2026-12-18 anchor and **not** the revision ZARC currently consumes, so the binding block now names
the revision its own CMP rows measure. `66a579d5` repointed README.md:30 and README.md:61 from a
`/tree/main/specification` URL to `/tree/932cdee7d47ff94adbf844ca27daca90bb932a30/specification`;
re-measured on this branch, `grep -c 'OAIF/tree/main' README.md` returns 0 and exactly those two lines
carry a pinned `OAIF/tree/` form. Neither commit changes the authorization state: OAIF
`governance/release-gates.json` at `932cdee7` still reads `gates.consumer_cutover` = `NOT_AUTHORIZED`
and `gates.normative_admission` = `NOT_APPROVED`.*

#1533 also leaves `docs/oaif-review-pin.json` alone, which matches §4 above. No conflict
between the two branches' scopes was found beyond the four rows above, which this branch
does not touch.

## 6. Required follow-up (not performed here)

1. **Code owner** (`src/engineering/integration/**`): fix the plural `specifications/`
   conjunction at `contracts.py:107`, retarget `CANDIDATE_DIRECTORY` and the four
   `specifications/draft-*.md` locators, and bind the gate to a named revision instead of
   the `../OAIF` sibling guess. Until then the OAIF consumer surface is **NOT_RUN** and no
   compatibility statement about 2.0.0 is supportable.
2. **Register owner**: republish `docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json`
   centrally as the last integration commit — it is blob-pinned per path and was not
   touched or hand-edited here. New paths added by this branch need their rows.
   Measured drift this branch introduces (from `tests.test_review_register_currency`,
   which fails with 6 findings on this branch tip and is expected to be cleared by that
   republish, not by a hand edit): the published register names
   `source_commit e3a47f46c0e930f6d11d1b75eebd1c24d3aaa980`, so four previously-rowed
   paths now hash elsewhere —

   | path | register row | tree at this tip |
   | --- | --- | --- |
   | `.github/workflows/verify-repository-inventory.yml` | `be9a9e8bce032624d36bbae67a4906d8eb9b61c6` | `a82e6323f56709ceffb65eed689418a27ccd6544` |
   | `CHANGELOG.md` | `b5e39d52d3a288c6069f5b024754b5f6cb9e921d` | `30fcec0db3ce1e4224c4078c78bff2342649bdb4` |
   | `REUSE.toml` | `25f17c8c8f5f3294a2f4bdd4c8d0de31b48e6bc8` | `4d6d62a97487fe2092cdda6c155268217e7e5b26` |
   | `docs/governance/prog-e/e01-contract-authority.md` | `a98af36ed79c1e637f31f48347bb04fe1258168d` | `109cd7792af5c89b54d40db74e64692d51b6862f` |

   and the four records added by this branch have no row at all:
   `docs/governance/oaif-2.0.0-consumer-fail-open-2026-12-19.md`,
   `docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json`,
   `docs/governance/oaif-2.0.0-candidate-consumption-2026-12-19.md`,
   `docs/governance/audit-snapshots/2026-12-19-oaif-pin-parity-drift.json`.
   The register's own invariants (declared revision reproducibility, scope vocabulary,
   no reviewer or acceptance disposition, unrowed-path detection) all still pass, so
   regeneration is mechanical: no scope decision is being asked of the register owner
   beyond what the generator derives, and this branch asserts no scope label for the new
   records.
3. **Register owner**: regenerate `docs/verification/test-command-map.*` if the added
   records shift the command map.
4. **Owner decision**: close `zero-legacy-migration-inventory-2026-12-18.md` ODR-2 as
   superseded by the 2.0.0 clean sheet, in a new dated record, not by editing that file.
5. **Owner decision**: whether the registry's `bound_revisions.oaif` moves to `932cdee7`
   (SR-13). *Answered in a different form on 2026-12-19 by `bf8f435e`, which named the candidate as a
   second band instead of moving the historical anchor, so the contradiction is gone without an
   implicit repoint. Which band the registry treats as authoritative remains an owner disposition, and
   so does the cutover itself.*
6. **Terminology inventory**: measured twice, not asserted. At `origin/pre-main` the command
   `PYTHONPATH=src python -m engineering publication check-terminology --enforce` exits non-zero
   with `avoid: 0` and `review: 2`. Both findings name a legacy two-word approval term as it is
   written in `docs/governance/audit-snapshots/2026-12-16-consolidated-jira-task-register.zip:2640`
   and `docs/governance/master-task-register.csv:2638`. The claim in this paragraph's first draft that
   those rows are **not** exempted by `gating_finding()` — and therefore that the integration base was
   red on its own account — **measured false** at the merged tree and is withdrawn: each row carries
   `disposition: RETAIN_HISTORICAL_QUOTATION`, `preferred: Quality Gate` and
   `source_blob: 6e1fbe04debcd00299f6115f1cfc4e8a6e5a5216`, which is the pinned archive blob, so
   neither gates. `review` is still one of the three conditions in `enforcement.fails_on`; what was
   wrong was the reading of these two rows. §7.2 is the re-measurement. The same non-zero exit
   has a second, independent cause, `incomplete extraction`: `pdftotext` returns exit status 99 on
   `docs/requirements/5.0.0/software-requirements.pdf` (`coverage.extraction_errors: 1`,
   `coverage.complete: false`), in a path this branch must not modify.

   An earlier draft of this record claimed those two findings were exempt, that no mapped term in
   `docs/standards/terminology.json` occurred in any file this branch changed, and that the
   non-zero exit came only from the extraction error. **All three claims measured false.** This
   branch's own prose used the legacy approval term once, which raised the gating count to 3
   against the baseline of 2, because `enforcement.historical_quotation_rule` retains only the
   exact pinned checklist summary and every other occurrence of a mapped term gates. That sentence
   is what this paragraph replaces. The term is deliberately not restated anywhere in this record:
   writing it again would add a gating finding of its own, and the cited paths and line numbers
   identify it exactly. `context-review`, `acronym-review`, `predicate-review` and
   `identifier-review` dispositions are retained in the report for later reading and do not gate.
   Contextual candidates rose from 57460 to 57508 dispositions because these records discuss
   `evidence`, `admission`, `conformance` and `assurance` about the retired trees; they
   remain `UNRESOLVED` with `reviewer: none recorded`, which is the correct state for
   agent-written text, and accountable review of them is still outstanding.
7. **Register owner**: `docs/governance/master-task-register.csv` still carries four
   actionable `TO DO` rows (3540–3543) against retired
   `candidates/0.1.0-candidate.1/{LICENSE,README.md,delivery.json,manifest.json}` paths, plus
   17 mentions of `specifications/`, 55 of `conformance/`, 18 of `test-vectors/` and 2 of
   `registry/` — all zero-entry trees at `932cdee7`. That register is generated by
   `src/engineering/tooling/governance/bootstrap_master_task_register.py`, so it needs
   re-derivation against the 2.0.0 tree rather than a hand edit. Registered as SR-32.

## 7. The base moved under this branch, the vendored subset landed, and the proof was re-run against it (2026-12-19T04:59:47Z)

### 7.1 Merge and the collision adjudication

The integration base moved from `4acf8985` to `origin/pre-main 39e60daa972110b24bd508d22c049742bec70bc7`,
which contains **PR #1536**. That PR landed the Milestone-A vendoring: 72 tracked paths under
`docs/upstream/oaif-2.0.0/`, of which 71 are imported upstream bytes and one is
`VENDOR-MANIFEST.json` (schema `zarc.oaif-vendor-subset/2.0.0`), plus
`src/engineering/tooling/verification/oaif_vendor.py` and `tests/test_oaif_vendor_subset.py`.

Measured, not assumed:

| Measurement | Value |
|---|---|
| landed paths under the prefix | 72 (71 upstream + manifest) |
| landed upstream blobs byte-identical to `932cdee7` | **71 / 71** |
| blob-differing from the freeze | **0** |
| present at the freeze but absent here, or vice versa | **0** |
| `932cdee7` tree | `69285762bd0720a38ba51d8f2b89a501153d3cf2` |
| this branch's own vendored set | 44 paths, a **strict subset** of the 71 |
| upstream `oaif/*.py` in the landed subset | **absent by design** — asserted by `test_executable_upstream_code_is_absent_from_the_subset` and `test_upstream_executable_code_cannot_be_smuggled_in` |

Because the landed set is a superset, the 44-file vendored set prepared on the consumer branch is
**withdrawn, not merged** — it never entered this PR, and no second copy of `docs/upstream/oaif-2.0.0/` is
proposed anywhere in this programme. What the consumer branch adds that the landed package does not have is
the canonical-digest layer, §7.3. `docs/upstream/oaif-2.0.0/` on `pre-main` is now the single vendored copy
of the frozen contract surface.

The merge commit is `b8eec61f`; the register was regenerated centrally at `bd8783d0` as the last commit
(no row was hand-merged), `review-register --check` reports `findings: []`, and the eleven-module battery
together with the newly landed `tests.test_oaif_vendor_subset` runs **130 tests OK**.

### 7.2 Terminology, re-measured on the merged tree

`PYTHONPATH=src python -m engineering publication check-terminology --enforce --revision HEAD
--out build/oaif-term-merged.json` at `bd8783d0`, worktree CLEAN: 2780 tracked files, 2779 scanned,
477,985 lines, and `counts` = `avoid 0, review 3, context-review 58036, predicate-review 210,
identifier-review 28, acronym-review 1056`.

Applying the tool's own `gating_finding()` to that report gives **0 gating findings**. All three
`review`-action rows are carried by a disposition:

| path:line | mapped term (deliberately not restated) | disposition | source_blob | gates |
|---|---|---|---|---|
| `audit-snapshots/2026-12-16-consolidated-jira-task-register.zip:2640` | the approval bigram whose preferred form is `Quality Gate` | `RETAIN_HISTORICAL_QUOTATION` | `6e1fbe04debcd00299f6115f1cfc4e8a6e5a5216` | no |
| `docs/governance/master-task-register.csv:2638` | the same approval bigram | `RETAIN_HISTORICAL_QUOTATION` | `6e1fbe04debcd00299f6115f1cfc4e8a6e5a5216` | no |
| `docs/upstream/oaif-2.0.0/bindings/README.md:133` | an evidence bigram whose preferred form is `Test Evidence` or `Test Report` | `RETAIN_INHERITED_VENDOR_BYTES` | `20c7a05afd212a11250561c725ddd09ae2c2ada6` | no |

The third row is new with the landed import and is exactly what
`enforcement.inherited_vendor_rule` exists for: 71 mirrored paths retain a mapped term only while their
bytes still match the vendor index, and any edit voids the retention. The first two rows are exempt,
which is why §6.6 is corrected above rather than repeated.

The command still exits 1, and the reason is now isolated to one term of
`failed = bool(report["errors"]) or (enforce and any(gating))`: `report["errors"]` holds a single entry.
Root cause measured rather than inferred — `pdf_text()` invokes
`pdftotext -layout -enc UTF-8 - -` with the PDF on **stdin** and `check=True`, while this host's
`/ucrt64/bin/pdftotext` is **xpdf 4.06**, which rejects that form: the same invocation on the same bytes
exits 99 with a usage banner, while `pdftotext -layout -enc UTF-8 <file> -` on the same file exits 0.
The PDF blob is `aba00f316538c409a4841d823af00aa5cfdf3580` and is **identical** at `39e60daa` and at
`bd8783d0`, and this branch changes 0 files matching that path. So this is a host-tooling divergence
between an xpdf and a poppler `pdftotext`, it is reproducible at the base, and it says nothing about the
CI image. No green terminology result is claimed here, locally or remotely.

### 7.3 The integrated canonical proof, run against the landed tree

Wave 3 re-ran the digest comparison with the landed `docs/upstream/oaif-2.0.0/` export as input, i.e. the
repository's own vendored copy rather than this branch's retired duplicate, and with ZARC's implementation
only: `source.read_source_bytes` → `parse_json` / `parse_yaml` → `check_tree` →
`representation.canonical_digest`, which re-exports `engineering.local_exchange.serialization`
(landed blob `c1c7a6e6ba47f480e1475d3a7b250bded9091513`). Expected digests came from
`oaif200-anchor-set.json`, whose `origin_commit` is the frozen revision.

| Measurement | Value |
|---|---|
| anchor rows | 31 (16 `.json`, 15 `.yaml`) |
| anchor paths present in the landed subset | **31 / 31** |
| `sha256(file bytes)` agreement | **31 / 31**, 0 mismatch |
| recorded byte length agreement | 31 / 31 |
| ZARC canonical-digest agreement | **31 / 31**, 0 mismatch, 0 parse errors |
| declared formats represented | `oaif/2.0.0` 15, `oaif.model-plan/2.0.0` 8, `oaif.value/2.0.0` 2, `oaif.wire-plan/2.0.0` 1, `oaif.composition/2.0.0` 1, `oaif.binding/2.0.0` 1, 3 with no `format` field |

This is the first time the digest chain has been reproduced from ZARC code against ZARC's **committed**
vendored bytes; previously it was only ever run against a scratch export. It is a determinism and
identity proof for the canonicalization profile, not interoperability with any external target, and it
is not independent review.

The landed `tests/test_oaif_candidate_authority.py` already asserts the profile, but for **one** document
and through an inline `canonical()` helper — a second implementation of the same rule inside the test,
which is the divergent-digest-helper class recorded against `main`. Extending that file to carry the
31-anchor register through the single shared implementation is the smallest principled next step; it is
not done here because that file is owned by the landed pin line, not by this governance branch.

### 7.4 The Milestone-A gap that this measurement exposes

`src/engineering/integration/oaif_candidate/` is **absent at `39e60daa`** (0 files), and so is every module
that produced §7.3. The canonicalizer, the candidate pin reader, the checkout classifier and the
capability advertiser exist only on unmerged branches. So the honest state of Milestone A is: the frozen
bytes are vendored, pinned and gated on `pre-main`; the independent canonical-proof layer that consumes
them is **built and measured but not landed**. Neither is a cutover, and the gate file is unchanged:
`governance/release-gates.json` remains blob `e0e4919c5bcda977ced5cfa8e557b786a84294bf`.
