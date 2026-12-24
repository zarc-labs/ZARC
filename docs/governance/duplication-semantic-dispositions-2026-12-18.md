<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cross-repository duplication semantic dispositions (2026-12-18)

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-18`.

Companion to [`component-ownership-registry.json`](component-ownership-registry.json)
under [#1208](https://github.com/zarc-labs/ZARC/issues/1208). The permanent
cross-repository duplication gate already exists and is green: job
`verify-cross-repo-duplication` in
[`.github/workflows/verify-offline-review-gates.yml`](../../.github/workflows/verify-offline-review-gates.yml)
(introduced by `b4d2d6b5`) runs
`engineering.tooling.verification.duplication_review --platform . --studio studio`
against the reviewed Studio pin and gates exact-blob groups through
`.github/scripts/check_duplication_baseline.py`. Function-level candidates are
explicitly **not** gated by the baseline ("Function-level duplication candidates
remain under semantic review", `check_duplication_baseline.py` docstring); this
document is that semantic review for the two cross-repository function candidate
groups. The baseline was not loosened; no gate was changed.

## Scan actually run (2026-12-18)

- Command: `PYTHONPATH=src python -B -m engineering.tooling.verification.duplication_review --platform . --studio <checkout of Studio pin 41e472837b1c8a1ef99c171ccc27e155fd959c28>`
- Revisions: ZARC `2eb68bfb2e12ce7890c8d2c401d35dc739f3e151` (origin/main == origin/pre-main) x ZARC-Studio `41e472837b1c8a1ef99c171ccc27e155fd959c28` (the pin of record in `.github/zarc-studio-pin.json`; verified merged into Studio main `9944724da405417140c670660f76036323dab529`, 36 commits behind, within tolerance 50). All three SHAs verified on the remote via `gh api repos/zarc-labs/<repo>/commits/<sha>`.
- Coverage: ZARC 2,636 tracked files (1,116 Python parsed, 0 failures); Studio 2,779 tracked files (78 Python parsed, 0 failures); 0 parse errors.
- Result: 267 exact-blob groups, 46 cross-repository exact groups (all accounted by the baseline), 38 Python function groups of which exactly **2 are cross-repository**.
- Gate re-run: `check_duplication_baseline.py` on this report exited 0 — "cross-repo duplication baseline gate: within reviewed baseline".

## Group 1 — fingerprint `8e36c71a5799557b8d634b58edaf40f3c4d84457605dbbe0bf02f60da952826c`

Locations (from the actual report):

| Repository | Path | Function | Line |
| --- | --- | --- | --- |
| ZARC | `src/engineering/tooling/pipeline/reconcile_assessment_pins.py` | `strict_object` | 335 |
| ZARC | `src/engineering/tooling/verification/source_quality.py` | `strict_object` | 121 |
| ZARC-Studio | `tools/hardware_compatibility.py` | `unique_pairs` | 14 |
| ZARC-Studio | `tools/tool_confidence.py` | `unique_pairs` | 15 |

**Inspected code.** All four bodies are the same seven-line strict-JSON decoder hook:
iterate `object_pairs_hook` pairs, raise `ValueError("duplicate JSON field: " + key)` on
a repeated key, otherwise accumulate and return the dict. Semantics are identical at all
four sites: reject duplicate JSON keys during decode.

**Disposition: JUSTIFIED PARALLEL IMPLEMENTATION — recorded exception; no elimination at this revision.**

Justification from the code:

1. Each site is embedded as the `object_pairs_hook` of a self-contained, size-bounded,
   offline reader. The Studio tools enforce their own bounds (`MAX_BYTES = 100_000` in
   `hardware_compatibility.py`, `LIMIT = 1_000_000` in `tool_confidence.py`) and are
   designed to run standalone on a clean clone; importing a shared module from another
   repository (or even a package root that may not be on the offline path) would break
   the documented standalone/offline property that #1208 itself requires preserving.
2. The duplicated idiom carries no behavioural divergence risk: the semantics are a
   single invariant (unique JSON keys) with the same error type and message at every
   site, so drift between copies cannot produce inconsistent acceptance behaviour.
3. The two ZARC-internal copies (`reconcile_assessment_pins.py` in the pipeline package,
   `source_quality.py` in the verification/audit library) sit in independent tool
   packages whose scripts are referenced by controlled assessment records; merging them
   would couple the audit library to the pipeline package for a seven-line idiom. That
   consolidation remains available under #1208 WP07 procedures but is not performed here:
   #1208 execution rules require consumers, equivalence and regression tests to be
   understood before consolidating a component, and no such consolidation is needed to
   keep the gate green.

#1208 WP08 explicitly warns against absolute clone thresholds that penalize legitimate
independent implementations; this group is that case.

## Group 2 — fingerprint `d235852fca064296c6e24ad85bc66ad45e1dd76dd0684515adbd164cb688976f`

Locations (from the actual report):

| Repository | Path | Function | Line |
| --- | --- | --- | --- |
| ZARC | `src/engineering/tooling/evidence/quality_measurements.py` | `unique_fields` | 151 |
| ZARC | `src/engineering/tooling/publication/check_terminology.py` | `strict_object` | 56 |
| ZARC-Studio | `tools/safety_applicability.py` | `unique_pairs` | 21 |

**Inspected code.** The same seven-line duplicate-key hook, in the `require()`-helper
micro-variant (`require(key not in result, "duplicate JSON field: " + key)`, where
`require` raises `ValueError`): `quality_measurements.py` and `check_terminology.py`
define their own local `require`; `safety_applicability.py` likewise. Each hook feeds a
bounded reader: `quality_measurements.load` pairs decode with a SHA-256 digest for
revision comparison; `check_terminology` is the publication gate decoder;
`safety_applicability.read_input` enforces `MAX_BYTES = 2_000_000` and returns
(value, digest) for the CTL-023 safety register.

**Disposition: JUSTIFIED PARALLEL IMPLEMENTATION — recorded exception; no elimination at this revision.**

Justification: identical reasoning to group 1 — the shared body is the minimal
duplicate-key invariant, every site is a standalone bounded offline reader (the Studio
safety register reader in particular must not import cross-repository code to qualify as
a controlled-input reader), and the two ZARC copies live in unrelated tool areas
(evidence measurement versus publication gating). Consolidation would add coupling
without removing any behavioural risk, and the gate does not fail on function groups.

## Gate and baseline state

- The duplication baseline (`docs/governance/prog-e/duplication-cross-repo-baseline.json`)
  was **not** modified; the gate remained green before and after this record (exit 0,
  "within reviewed baseline", run 2026-12-18 at the revisions above).
- Both groups are recorded as accounted semantic-review dispositions so the review loop
  for `semantic_review: REQUIRED` closes for these two cross-repository groups at the
  bound revisions. A future scan re-flagging them should cite this document.

Review, approval and review_date: NOT RUN. Independent re-verification of these
dispositions against a refreshed Studio main is a later step; nothing here asserts
product acceptance.

---

## Addendum (2026-12-24) — the intra-repository duplicate-key rejector class

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-24`, fix-wave lane `zarc.ci-p1c`, finding
Z2-007 / PRD-189. The groups above adjudicate cross-repository exact-blob copies only, and
`.github/scripts/check_duplication_baseline.py` says of itself that "Function-level
duplication candidates remain under semantic review and are not gated by this baseline".
That is exactly why one invariant — refuse a repeated JSON key while accumulating a dict —
could be re-written independently at 29 module-level sites inside this repository with no
gate noticing.

**What changed.** `engineering.local_exchange.serialization.duplicate_key_rejector(message,
*, guard=...)` is now the shared form of the idiom. Four sites were converted, each by
extending the `serialization` import statement that module already carried, so no
cross-package import count in `docs/architecture/package-layering.json` moves:
`src/engineering/local_exchange/benchmark_evidence.py` (`_unique_pairs`),
`src/engineering/tooling/governance/technology_change_review.py` (`_unique_pairs`),
`src/engineering/tooling/requirements/stakeholder_evidence_register.py` (`unique_pairs`),
`src/engineering/tooling/verification/source_quality.py` (`strict_object`). Every converted
site keeps its own refusal route (it passes its own `require` / `_check` / `check` guard as
`guard=`) and its own wording, including the forms that name the offending key, so the
exception type and message are unchanged.

**Residual population: 25 recorded bodies, and why they survive.** The remaining sites live
in `simulation` (10), `tooling/evidence`, `tooling/governance`, `tooling/pipeline`,
`tooling/verification`, `tooling/studio`, `tooling/dependencies`, `tooling/publication` and
`platform` (15 together). Converting any of them adds an import statement from that package
into `local_exchange`; `tests/test_package_layering.py` compares the tree against the counts
committed in `docs/architecture/package-layering.json` and fails on count drift, and moving
that census is a re-publication the lane contract reserves to the lead, not a lane edit. The
justification that carried the original groups — each site is a bounded offline reader of a
controlled document — still holds for them; what changes is that the copies are now counted.

**Gate.** `tests/test_duplication_baseline_gate.py::IntraRepoRejectorPopulationTests` now
measures the population, holds it at 25, fails on a 26th hand-written body, and proves the
counter itself is live with a synthetic copy. Scope limit recorded honestly: the counter
matches module-level `def <name>(pairs):` bodies only; 18 further nested `(pairs)` closures
exist inside functions and are outside what it measures.

No review, approval or review_date is recorded here, and nothing in this addendum asserts
product acceptance.