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

---

## Addendum (2026-12-25) — a justification entry for every surviving duplicate-key rejector [PRD-194]

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-25`, lane `zarc.dx`, row PRD-194 (cross-referenced as
PRD-189 by the earlier lane). The 2026-12-24 addendum above adjudicated the survivor class in bulk --
"the justification that carried the original groups ... still holds for them" -- and the row's
acceptance asks for more than a bulk sentence: *"each surviving copy carries an explicit justification
entry"*. This section is that entry per file. It records no review, approval or `review_date`, and
asserts no product acceptance.

Re-measured at ZARC `5bb8aab0c`, over `src/`:

- `tests/test_duplicate_key_rejector_ledger.py` (finding Z2-007) measures **41 hand-written rejector
  bodies in 41 modules**, **14** modules routed through
  `engineering.local_exchange.serialization.duplicate_key_rejector`, and **41** distinct refusal
  wordings. The register's "40 lines across ~34 modules" and "57 files use `object_pairs_hook`"
  reproduce at the same order of magnitude on this base (45 matching literal lines, 58 hook files).
- The class the row complained was invisible is **no longer invisible at this base**: the Z2-007
  ledger counts every `object_pairs_hook` at any nesting depth, pins the survivor set by exact
  equality with a shrink-only instruction, and its `test_this_ledger_sees_bodies_the_module_level_gate_cannot`
  proves it catches what `tests/test_duplication_baseline_gate.py::IntraRepoRejectorPopulationTests`
  (module-level `def <name>(pairs):` only, 25 bodies) cannot. That falsifies the row's premise that
  "the whole intra-repo duplication class [is] structurally unobservable to the only duplication gate".
- **No survivor here can be converted inside a lane edit**, and this lane verified the claim rather
  than inheriting it: for each of the 41 modules above, the module's existing import statements were
  listed, and none carries an import from `engineering.local_exchange` -- so every conversion adds a
  cross-package import *statement*, which `tests/test_package_layering.py` compares against the exact
  per-edge counts committed in `docs/architecture/package-layering.json`. That re-publication is the
  lead's. A second, independent blocker applies to this lane: converting a body also requires editing
  the Z2-007 ledger's own `LEDGER`/`SHARED_USERS` tables, and a lane may not edit a test it did not write.

Class key, as used in the ledger's source comments: **B** = conversion needs a new cross-package
import edge (layering census); **C** = the refusal contract is not "raise on the first repeat";
**Y** = a non-JSON grammar, or a domain refusal channel the shared helper does not carry.

The three non-B-only survivors, verified by reading them at this base:

- `local_exchange/studio_protocol.py` (`_pairwise`) -- class **C**, and same-package, so it *could*
  import the helper for free. It does not, correctly: `_pairwise(repeated)` is a factory closing over
  a report list, and its docstring records that "an exception raised inside a JSON object hook is
  rewritten by the decoder and the offending field name would be lost". The protocol surface needs
  `_refuse("repeats the field " + repeated[0])` with the field name intact, which a raising hook
  cannot deliver. Left as a body on contract grounds, not on import grounds.
- `integration/oaif_candidate/source.py` (`unique_pairs`) -- class **Y, B**. It takes a `where` scope
  argument and refuses through `_fail(f"{where}: duplicate member {key!r}",
  refusal="duplicate-member")`, i.e. a structured candidate refusal with its own refusal code, over a
  YAML-subset reader whose refusal taxonomy the JSON helper does not own.
- `oaif2/canonical.py` (`unique_dict`) -- class **Y, B**. Same shape from the other direction: it
  refuses via `fail("source", f"duplicate key {key!r}")`, the module's own domain-error channel.

The remaining 38 are class **B**: a bounded offline reader, correct idiom, correct wording, and the
only obstacle is the import edge. Their per-file detail (body, hook binding, refusal route, wording)
is the table below; the queue is converted by whoever re-publishes the layering census, one import
statement at a time.

| module (under `src/engineering/`) | hand-written body | hook binding | refusal route today | wording(s) in `src/` |
|---|---|---|---|---|
| `integration/oaif_candidate/source.py` | `unique_pairs` | `unique_pairs` | `_fail` | `: duplicate member `; `duplicate key`; `duplicate member`; `duplicate-member` |
| `local_exchange/studio_protocol.py` | `call@76` | `_pairwise` | direct `raise` | `duplicate key` |
| `oaif2/canonical.py` | `unique_dict` | `unique_dict` | `fail` | `duplicate key`; `duplicate key ` |
| `platform/memory_linker_evidence.py` | `unique_fields` | `unique_fields` | `require` | `duplicate inventory field` |
| `platform/memory_runtime_evidence.py` | `unique_fields` | `unique_fields` | `require` | names the key in an f-string |
| `platform/mobility_formats.py` | `unique` | `unique` | direct `raise` | `duplicate message field` |
| `platform/native_inventory_evidence.py` | `unique` | `unique` | direct `raise` | `duplicate expected inventory key` |
| `platform/oci_layout.py` | `unique` | `unique` | direct `raise` | `Duplicate JSON key`; `duplicate JSON key` |
| `platform/physical_artifacts.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `platform/runtime_contexts.py` | `unique` | `unique` | direct `raise` | `duplicate context snapshot field` |
| `simulation/interchange.py` | `pairs` | `pairs` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `simulation/p01_project.py` | `unique` | `unique` | `require` | `duplicate native project key` |
| `simulation/p01_retained.py` | `unique` | `unique` | `require` | names the key in an f-string |
| `simulation/p01_vehicle_view.py` | `unique_object` | `unique_object` | `require` | `duplicate JSON field` |
| `simulation/portable_topology_build.py` | `unique` | `unique` | `require` | `Duplicate topology field` |
| `simulation/qemu_native_evidence.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `simulation/reference_view_context.py` | `unique_object` | `unique_object` | `require` | `duplicate context key` |
| `simulation/scenario_interchange.py` | `_pairs` | `_pairs` | direct `raise` | `duplicate key`; `duplicate key ` |
| `simulation/service_ipc.py` | `unique` | `unique` | direct `raise` | `duplicate key`; `duplicate key ` |
| `simulation/studio_provider_inputs.py` | `unique` | `unique` | direct `raise` | `duplicate capture key` |
| `simulation/studio_transport_recording.py` | `_unique` | `_unique` | direct `raise` | `duplicate recording key` |
| `simulation/synchronized_campaign.py` | `unique` | `unique` | `require` | `duplicate manifest key` |
| `simulation/transport_budget.py` | `_unique_capture_fields` | `_unique_capture_fields` | direct `raise` | `duplicate capture field` |
| `simulation/typed_observation.py` | `_pairs` | `_pairs` | direct `raise` | `DUPLICATE_FIELD` |
| `simulation/vss_release_pair.py` | `_unique` | `_unique` | direct `raise` | names the key in an f-string |
| `tooling/dependencies/dependency_review.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `tooling/evidence/configuration_snapshot.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `tooling/evidence/quality_measurements.py` | `unique_fields` | `unique_fields` | `require` | `duplicate JSON field`; `duplicate JSON field: ` |
| `tooling/governance/governance_review.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `tooling/governance/project_work_plan.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `tooling/governance/wp_closure.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key`; `duplicate JSON key: ` |
| `tooling/pipeline/merge_assessment_batches.py` | `unique_fields` | `unique_fields` | direct `raise` | `duplicate JSON field`; `duplicate JSON field: ` |
| `tooling/pipeline/reconcile_assessment_identities.py` | `unique` | `unique` | direct `raise` | `duplicate JSON field`; `duplicate JSON field ` |
| `tooling/pipeline/reconcile_assessment_pins.py` | `strict_object` | `strict_object` | direct `raise` | `duplicate JSON field`; `duplicate JSON field: ` |
| `tooling/pipeline/review_context_findings.py` | `strict_object` | `strict_object` | direct `raise` | `duplicate JSON field`; `duplicate JSON field: ` |
| `tooling/publication/check_terminology.py` | `strict_object` | `strict_object` | `require` | `duplicate JSON field`; `duplicate JSON field: ` |
| `tooling/studio/exchange_recipient_verifier.py` | `unique_pairs` | `unique_pairs` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `tooling/verification/check_release_evidence.py` | `unique_object` | `unique_object` | `require` | `Duplicate JSON key`; `duplicate JSON key` |
| `tooling/verification/declaration_conformance_fixtures.py` | `_pairs` | `_pairs` | direct `raise` | `Duplicate JSON key`; `duplicate JSON key` |
| `tooling/verification/migration_references.py` | `strict_object` | `strict_object` | direct `raise` | `duplicate JSON field`; `duplicate JSON field: ` |
| `tooling/verification/oaif_governed_history.py` | `unique_object` | `unique_object` | `require` | names the key in an f-string |

After conversion each row's wording must be preserved verbatim (module tests assert the refusal text,
which is why `LITERAL_BASELINE = 41` is pinned by exact equality), and the row is deleted from the Z2-007
`LEDGER` in the same commit.

Review, approval and review_date: NOT RUN.

---

## Addendum (2026-12-25) — four `duplicate JSON field: ` copies converted by a same-package route

Provenance: `DELEGATED_AGENT_ZARC_W8_ZARC_ERRMSG_2026-12-25`, lane `zarc.errmsg`, row Z2-007. This
addendum corrects one sentence of the section above — "No survivor here can be converted inside a
lane edit" — which was measured against *direct* helper imports only. A survivor whose refusal contract
is already the helper's, and whose package already contains a module that imports the helper, can be
converted for free by importing that module: the layering census counts cross-package import
statements, and `tooling` -> `tooling` is one package
(`tests/test_package_layering.py::test_same_package_relative_and_foreign_imports_are_not_counted`).

Converted, each by deleting its body and importing
`engineering.tooling.verification.source_quality.strict_object` (which *is*
`duplicate_key_rejector(lambda key: "duplicate JSON field: " + key)`):

| module | body removed | refusal before | refusal after |
| --- | --- | --- | --- |
| `tooling/pipeline/merge_assessment_batches.py` | `unique_fields` | `ValueError(f"duplicate JSON field: {key}")` | identical text, identical type |
| `tooling/pipeline/reconcile_assessment_pins.py` | `strict_object` | `ValueError("duplicate JSON field: " + key)` | identical |
| `tooling/pipeline/review_context_findings.py` | `strict_object` | `ValueError("duplicate JSON field: " + key)` | identical |
| `tooling/verification/migration_references.py` | `strict_object` | `ValueError("duplicate JSON field: " + key)` | identical |

`merge_assessment_batches` renders the key without quotes because JSON object keys are always `str`,
so `f"{key}"` and `+ key` produce the same bytes; the converted hook was probed and refuses
`duplicate JSON field: a`, exactly the string the deleted body produced. The four sites now share
**one** implementation, which is what the row's impact paragraph asked for ("a caller cannot handle it
uniformly").

Measured with `tests.test_duplicate_key_rejector_ledger.census()` under
`PYTHONPATH=src python` (host CPython 3.14.10, so a host-local reading): hand-written bodies
**41 -> 38**, helper-routing modules **15 -> 15** (unchanged: the conversion adds no helper import),
distinct refusal wordings **41 -> 41** (unchanged: every wording survives in the shared body). The
shrink-only `LEDGER` table lost the four rows and gained
`tooling/verification/source_quality.py: 1`, because the ledger attributes an imported hook to the
module that writes the body. Group 1's 2026-12-18 objection to this exact merge — "coupling the audit
library to the pipeline package for a seven-line idiom" — was written before the idiom had a canonical
form; the coupling is now `tooling.pipeline` -> `tooling.verification` for a hook, cannot cycle
(`source_quality.py` imports no `engineering.tooling` module), and removes four copies rather than
adding one.

Not converted, and why: the two Group 2 sites in the same wording family
(`tooling/publication/check_terminology.py`, `tooling/evidence/quality_measurements.py`) refuse through
a locally defined `require` and are adjudicated above as bounded offline readers, and
`check_terminology.strict_object` is another module's import (`verify_review_inventory.py`), so it is a
re-export to retire deliberately. `tooling/pipeline/reconcile_assessment_identities.py` (`unique`)
refuses `duplicate JSON field {key!r}` — a different text — and is left as class **B**. The 15
cycle-package survivors (`simulation` 10, `platform` 5) plus `integration/oaif_candidate/source.py`,
`oaif2/canonical.py` and `local_exchange/studio_protocol.py` remain as recorded: they need either a
`local_exchange` import statement (layering census, lead re-publication) or a contract the helper does
not carry.

Review, approval and review_date: NOT RUN.
