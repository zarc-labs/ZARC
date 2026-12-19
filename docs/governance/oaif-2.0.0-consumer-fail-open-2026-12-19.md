<!-- SPDX-License-Identifier: Apache-2.0 -->
# OAIF 2.0.0 consumer adapter cannot recognise the candidate layout — fail-open predicate (2026-12-19)

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-19`. AI-assisted work. No reviewer,
approver or review date is recorded here; none was supplied. Nothing in this document
has been independently reviewed, approved, audited, certified, qualified or found
compliant, and it must not be read as such.

Record location: this file lives under `docs/governance/` deliberately. Placing a new
report under `docs/verification/**` would require a `Commit pin:` line under
`check_verification_commit_pins`, which states that a new report is never exempt. This
record is a governance finding, not a verification report.

## 1. Finding

ZARC's OAIF consumer adapter does not recognise an OAIF 2.0.0 checkout. The gate that
decides whether the OAIF consumer surface is exercised requires a directory named
`specifications/` (plural). No such directory exists anywhere in the OAIF 2.0.0 tree;
2.0.0 spells it `specification/` (singular). The gate therefore never reports a valid
checkout, `resolve_oaif_root()` returns `None`, and every test that would compare ZARC's
consumer surface against the OAIF candidate skips.

The suite still exits green. **`tests/test_e02_oaif_contract_surface.py` is 12 tests out
of 12 — the entire module is inert.** This is a fail-open condition: the absence of the
evidence and the success of the gate are reported by the same result line.

ZARC's own [README](../../README.md) claim boundary states that "a skipped test is not a
passed test". This finding is the case that rule exists for.

## 2. Root cause, at the exact site

`src/engineering/integration/oaif_consumer/contracts.py`:

| Line | Code | Effect |
|---|---|---|
| 103 | `def _oaif_checkout_status(candidate: Path) -> str:` | classifier for every candidate root |
| 107 | `if (candidate / "schemas").is_dir() and (candidate / "specifications").is_dir():` | **the defect** — conjunctive presence test naming the plural tree |
| 109 | `return "incomplete"` | any 2.0.0 checkout lands here |
| 142, 156 | `f"OAIF checkout at {candidate} lacks schemas/ or specifications/ "` | the reason text carries the same stale plural name |
| 65 | `CANDIDATE_DIRECTORY = "candidates/0.1.0-candidate.1"` | retired 0.1.0 tree name |
| 48, 53, 58, 62 | `"specification": "specifications/draft-*.md"` | four pinned 0.1.0 specification locators |

The brief that commissioned this record cited `contracts.py:137-142`. On the tree at
`4acf8985` the operative conjunction is at **line 107** inside
`_oaif_checkout_status()`; lines 142 and 156 are the two message sites that restate the
same plural name. This document records the measured location.

`src/` is owned by a different agent in this programme. No code was changed here. The
whole inventory, including these lines, is registered in
[`oaif-2.0.0-stale-reference-inventory-2026-12-19.json`](oaif-2.0.0-stale-reference-inventory-2026-12-19.json).

## 3. Reproduction, exactly as measured

From the repository root of this worktree, with no `OAIF_ROOT` override:

```sh
PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="C:/workspace/wt/zarc-oaif200-gov/src;C:/workspace/wt/zarc-oaif200-gov" \
python -m unittest tests.test_e02_oaif_contract_surface \
                    tests.test_e02_oaif_consumer \
                    tests.test_oaif_consumer_review
```

Measured output, verbatim:

```text
ssssssssssss....................................................
----------------------------------------------------------------------
Ran 64 tests in 17.339s

OK (skipped=12)
```

Per-module attribution of that same run, to show where the twelve skips live:

| Module | Result |
|---|---|
| `tests.test_e02_oaif_contract_surface` | `Ran 12 tests` — `OK (skipped=12)` — **100 % inert** |
| `tests.test_e02_oaif_consumer` | `Ran 44 tests` — `OK` (0 skips) |
| `tests.test_oaif_consumer_review` | `Ran 8 tests` — `OK` (0 skips) |

The 44 and 8 passing tests are not evidence of OAIF compatibility. They exercise the
skip machinery and the offline review helpers; two of them,
`ConsumerSkipTests.test_default_root_is_sibling_relative` and
`ConsumerSkipTests.test_environment_root_precedence`, assert that skipping happens — so
the harness that hides the gap is itself under test and stays green while the gap exists.

Representative skip reason, verbatim from `python -m unittest -v`:

```text
skipped 'OAIF sibling checkout unavailable: OAIF checkout at C:\\workspace\\OAIF lacks
schemas/ or specifications/ (resolved from default: no valid candidate among
(C:\\workspace\\wt\\OAIF, C:\\workspace\\OAIF))'
```

All twelve skips in the module carry this same reason string.

## 4. The inertness is not a missing checkout

A missing sibling checkout would be an environment limit and would classify as `absent`.
That is not what happens. A populated on-disk OAIF 2.0.0-layout checkout — `schemas/`
present, `specification/` present — is still refused:

```text
populated 2.0.0-layout checkout: C:\workspace\OAIF
  schemas/ present : True
  specification/ present (singular): True
  specifications/ present (plural) : False
  status -> incomplete
  resolve -> (None, "OAIF checkout at C:\\workspace\\OAIF lacks schemas/ or
             specifications/ (resolved from explicit='C:\\workspace\\OAIF')")
```

The checkout is healthy; the gate's path expectation is stale. A future contributor
pointing `OAIF_ROOT` at a correct 2.0.0 tree gets the same silent skip, which is why
this is classified fail-open rather than as an unavailable-dependency `NOT_RUN`.

## 5. Why the plural test cannot simply be relaxed

The default root candidates are `("../OAIF", "../../OAIF")` (`contracts.py:30`). Those
are filesystem-relative sibling paths, so whichever OAIF tree happens to sit next to the
ZARC checkout decides which revision the consumer surface is compared against. Accepting
`specification/` alongside `specifications/` would make the suite run, but against an
unrecorded revision — trading a visible gap for a silently substituted authority. The
correction has to bind the gate to a named revision, not merely widen the directory
predicate. That is a code-owner and owner decision, not this record's to make.

## 6. Classification

| Dimension | Value |
|---|---|
| Condition class | **FAIL-OPEN** (a required comparison does not execute and the gate reports success) |
| Consumer disposition | **BLOCKED_PENDING_APPROVAL** — correction belongs to the code owner of `src/engineering/integration/**`; no authority is asserted here |
| OAIF 2.0.0 candidate status | **MIGRATED_CANDIDATE**, review-only, not authorized for consumer use |
| Existing authorized pin `9040bd3f` | **PRESERVED_AUTHORIZED_PATH** — `docs/oaif-review-pin.json` and `docs/oaif-review-manifest.json` are byte-unchanged in this branch |
| Behavioral compatibility of ZARC against 2.0.0 | **NOT_RUN** — never executed, because the tests that would execute it skip |
| Claim permitted on the strength of this run | none. `OK (skipped=12)` is not a pass, not coverage and not compatibility |

## 7. Required correction, stated as follow-up only

Recorded as required work for the candidate path; not performed here and not a claim
that any part of it is complete:

1. Code owner: make the 2.0.0 tree layout the recognised shape in
   `_oaif_checkout_status()`, and name the revision the consumer surface is bound to so
   the gate cannot silently compare an arbitrary sibling checkout.
2. Code owner: retarget `CANDIDATE_DIRECTORY` and the four `specifications/draft-*.md`
   locators at the 2.0.0 layout, or retire them with the 0.1.0 candidate.
3. Owner decision: until (1) lands, no statement that ZARC's consumer surface was
   exercised against OAIF 2.0.0 is supportable.
4. Register owner: re-publish the revision-bound review register after these paths settle.

## 8. Correction to this record, and its resolution (2026-12-19)

**§1 and §3 over-stated the symptom, and the correction is recorded rather than
rewritten.** This document says the module is "12 tests out of 12 — the entire module is
inert" and that the skips are silent. That measurement is true of `67af0dfc`, the head of
the parallel PR #1535 line, which carries 12 `def test_` methods, one bare
`unittest.skipUnless(OAIF_ROOT is not None, …)` and no revision guard. It is **not** true
of the integration base: at `origin/pre-main 39e60daa` the same file has **15** tests —
12 class-level `@requires_oaif` skips whose reason text already reads `NOT_RUN … not
evidence of compatibility`, a `LEGACY_PINNED_COMMIT` guard that rejects a
wrong-revision checkout *loudly*, and 3 tests that always run. Proof of the direction:
`git diff --stat origin/pre-main 67af0dfc -- tests/test_e02_oaif_contract_surface.py` is
**1 insertion, 74 deletions**, i.e. that branch is behind the base, not ahead of it.

So the skips were **named, not silent**, and "a skipped test is not a passed test" was
already partly honored by the reason text. What survives this correction is the defect
that matters: the predicate collapsed `oaif200` / `incomplete` / `absent` into the single
label `incomplete`, nothing accounted for the coverage the collapse left as a gap, and a
green job therefore could not distinguish "2.0.0 works" from "2.0.0 was never looked at".
The classification in §6 is unchanged for that reason.

**Resolution of §7 item 1, landed.** PR **#1541**, merged into `pre-main` at
`b088e8d2` (commits `90ae3b3d`, `80ca68f7`), makes `_oaif_checkout_status()` return four
measured states — `legacy` / `oaif200` / `incomplete` / `absent` — with **only `legacy`
resolving**: a 2.0.0 tree is named `oaif200` and refused with the reason upstream records
`consumer_cutover NOT_AUTHORIZED`, pointing at `engineering.integration.oaif_candidate`
as the candidate path. `describe_checkout()` reports the retired paths that are absent and
how much of the legacy surface survives. The suite grows 15 → 28 tests with `skipped` still
**12 by design**, because the added tests are the always-running ones
(`CheckoutLayoutPredicateTests`, `LegacySurfaceAccountingTests`); the accounting class maps
each skipped class to the surviving counterpart that covers it, names the open gaps, and
constrains counterparts to a sanctioned-module allowlist so a gap cannot be papered over by
citing a module that does not exist. Verified at `80ca68f7`:
`PYTHONPATH=src python -m unittest tests.test_package_layering tests.test_oaif_vendor_subset
tests.test_oaif_candidate_authority tests.test_oaif200_canonical_anchors
tests.test_e02_oaif_contract_surface` → **Ran 92, OK (skipped=12)**.

**What item 1 does not do.** It names the 2.0.0 layout; it does not *accept* it as a
consumer root, because acceptance is the cutover decision. §5's objection stands in full:
`DEFAULT_OAIF_ROOT_CANDIDATES = ("../OAIF", "../../OAIF")` is still filesystem coincidence,
so register row **SR-05 remains `BLOCKED_PENDING_APPROVAL`** pending an owner decision on
revision binding. **SR-03 and SR-04** (`CANDIDATE_DIRECTORY` and the four
`specifications/draft-*.md` locators) are deliberately **not** retargeted: they are the
legacy DRAFT surface this module still reads, and retiring them *is* Milestone B.

§7 item 3 is therefore still in force: **no statement that ZARC's consumer surface was
exercised against OAIF 2.0.0 is supportable.** `skipped=12` is still not a pass. Item 4 is
discharged by this branch's final commit, which re-publishes the register with the
repository's own generator.
