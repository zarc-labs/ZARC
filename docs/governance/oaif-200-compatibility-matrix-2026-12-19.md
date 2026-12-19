# OAIF 2.0.0 frozen review candidate — measured compatibility matrix

Record id: `OAIF200-COMPAT-MATRIX-2026-12-19`
Machine-readable authority for every value below: [`oaif-200-compatibility-matrix-2026-12-19.json`](oaif-200-compatibility-matrix-2026-12-19.json). This page is prose over that record; where the two disagree the JSON is the record and this page is the defect.

Provenance: `DELEGATED_AGENT_MEASURED_MATRIX_2026-12-19`.

## What this is, and what it is not

This is a **measured** statement of how far ZARC and ZARC-Studio agree with each other and with the
frozen OAIF 2.0.0 review candidate, row by row, with each row carrying the command or artifact that
produced it.

It is **not** an approval, a qualification, an acceptance record or an independent review. `reviewer`,
`approver` and `review_date` are absent by design rather than left blank in hope. No row asserts that any
real target — vehicle, ECU, runtime, transport or tool — interoperates.

The reason is upstream's own gate state, carried verbatim from the byte-verified copy of
`governance/release-gates.json` at the candidate revision:

| gate | state |
|---|---|
| `normative_admission` | `NOT_APPROVED` |
| `release_authorization` | `NOT_GRANTED` |
| `consumer_cutover` | `NOT_AUTHORIZED` |
| `independent_review` | `NOT_RUN` |
| `independent_implementations` | `NOT_RUN` |
| `rights_clearance` | `NOT_RECORDED` |
| `global_binding_completion` | `BLOCKED` |

Because of those states, everything in this campaign is **Milestone A**: the candidate development and
integration path is built and verified against exact pins. Retiring a previous authority, changing a
production pin, publishing a tag or declaring acceptance is **Milestone B** and was not executed, and no
wording in this record should be read as having done it.

## Revisions this was measured at

| | revision |
|---|---|
| ZARC, measured head | `4ca59672` |
| ZARC `pre-main` | `39e60daa972110b24bd508d22c049742bec70bc7` |
| ZARC `main` | `708d578848f4400a84c175481a7f8ed420773a37` |
| Studio, measured head | `ecf6d4fa` (PR [#812](https://github.com/zarc-labs/ZARC-Studio/pull/812)) |
| Studio `pre-main` | `a6d432e3f6b2849454545d2a354f6462785af352` |
| Studio `main` | `539d1196a5d22b25d22a75361821060807714752` |
| OAIF candidate commit | `932cdee7d47ff94adbf844ca27daca90bb932a30` |
| OAIF candidate tree | `69285762bd0720a38ba51d8f2b89a501153d3cf2` |

Toolchain: Python 3.14.10, Node v26.13.0, git 2.56.0.windows.4, win32 x64. The commit that publishes this
record is later than both measured heads and changes no measured surface.

## Legend

Six status tokens, deliberately not two. A binary pass/fail matrix would have to record the untested rows
as passes, which is exactly the failure mode this campaign is meant to avoid.

- **`AGREE_MEASURED`** — both consumers ran against the same published expectation and agreed.
- **`DISAGREE_MEASURED`** — a divergence was produced and measured, not inferred.
- **`SINGLE_SIDE_MEASURED`** — established on one consumer; the other was not run for that row.
- **`NOT_RUN`** — no attempt. Never a pass. The row states why.
- **`CARRIED_VERBATIM`** — an upstream state copied through; it reports upstream's position, not ours.
- **`AGREEMENT_NOT_INDEPENDENT`** — both sides transcribe the same upstream record, so their agreement is
  bookkeeping, not corroboration.

## The shared artifact that makes the agreement non-trivial

`tests/fixtures/oaif-200/vectors.json` — 22 vectors, 26,571 bytes,
`sha256 7df67c787d14cbedb066326b5899e8429bf9f4bff3f4c85b4bd2fb9e90638993` — is carried **byte-identical**
in both repositories and re-derived by two independent implementations. ZARC generates it with
`oaif_candidate_vectors.py`; Studio re-derives it through `tools/oaif-200-rule.mjs`, written against the
same two upstream clauses without sharing a line of ZARC's code.

One vector is an **independent upstream anchor** rather than something this campaign computed: `C-01`
reproduces the digest OAIF itself published in `examples/temperature.binding.json`
(`aa8a6ea7aef95749…`). The stored example file's own digest is different (`d58c990d989590b8…`) because
those bytes are indented and LF-terminated — which is also the boundary that makes the rule testable at
all. The other 19 vectors are `RULE_DERIVED` and 2 are `STEWARD_TRANSCRIPTION`.

Class split: 6 canonical, 8 read-refusal, 1 read-acceptance, 5 structural, 2 truthfulness. Evidence-class
split: 1 independent anchor, 19 rule-derived, 2 steward-transcription.

Studio additionally pins the set's two **superseded** digests (`4fe2614d…` before the amendment,
`18c62bca…` before the C-05 repair) as values that must not validate, so a stale copy cannot pass by
accident.

## Rows

| id | surface | token |
|---|---|---|
| D-01 | canonicalization — keys sorted by code point | `AGREE_MEASURED` |
| D-02 | canonicalization — code-unit comparator divergence | `DISAGREE_MEASURED` |
| D-03 | canonicalization — digest excludes the final LF | `AGREE_MEASURED` |
| D-04 | canonicalization — array order, raw non-ASCII, compact separators | `AGREE_MEASURED` |
| D-05 | read dialect — duplicate member names refused | `AGREE_MEASURED` |
| D-06 | read dialect — non-integer and out-of-range numbers refused, boundary admitted | `AGREE_MEASURED` |
| D-07 | read dialect — NaN / Infinity refused | `AGREE_MEASURED` |
| D-08 | read dialect — lone surrogates refused before re-encoding | `AGREE_MEASURED` |
| D-09 | read dialect — multi-document, aliases, anchors, tags, directives | `NOT_RUN` |
| D-10 | structural validation against the interface schema | `AGREE_MEASURED` |
| D-11 | no duplicate semantic authority | `AGREE_MEASURED` |
| D-12 | release-gate positions | `CARRIED_VERBATIM` |
| D-13 | gate-map transcription in consumer records | `AGREEMENT_NOT_INDEPENDENT` |
| D-14 | pin completeness against the upstream gate map | `DISAGREE_MEASURED` |
| D-15 | format token coverage | `AGREE_MEASURED` |
| D-16 | legacy 1.x token residue | `SINGLE_SIDE_MEASURED` |
| D-17 | catalog truthfulness | `NOT_RUN` |
| D-18 | cross-repo integration lock | `SINGLE_SIDE_MEASURED` |
| D-19 | ZARC 5.0.0 requirement trace | `SINGLE_SIDE_MEASURED` |
| D-20 | Studio local-first authoring workflow | `SINGLE_SIDE_MEASURED` |
| D-21 | dependency direction and cycles | `AGREE_MEASURED` |
| D-22 | offline conversion and review path | `SINGLE_SIDE_MEASURED` |

11 / 2 / 5 / 2 / 1 / 1 across the six tokens.

## The two disagreements are the useful part

**D-02 is a real divergence inside shipped code, found by the other repository's suite.** Studio carries
eight canonicalisers that sort by UTF-16 **code unit** while `core.md:26` requires **code point**. The
control is measured rather than argued: on a non-ASCII key the code-unit comparator yields
`28c95d1bbb220922` and the code-point comparator yields `871954531859c757`. The new rule module matches
the clause; the eight legacy sites still reproduce the published negative.

They were deliberately **not** rewritten. Several feed digests pinned elsewhere, so consolidating them
changes evidence that other records depend on — an owner decision that has not been made. To keep the
residual from rotting quietly, `tests/zarc-oaif-200-vectors.test.mjs` asserts that **none of the eight
sites imports the new module**, so neither a silent partial migration nor a silent widening of the
problem can pass unnoticed. Tracked as `RI-11`.

**D-14 is a gap in our own record, measured as a set difference.** ZARC's consumer pin carries
**10 of upstream's 13** gates: **0** value mismatches, **0** invented keys, and **3** upstream gates
absent — `owner_design_direction` (`RECORDED`), `independent_implementations` (`NOT_RUN`),
`binding_reference_slice_campaign` (`LOCAL_PASS`). Two of those three carry a *positive* upstream state,
so omitting them can read as if they were unmet. Tracked as `RI-10`.

## Where the matrix refuses to claim credit

- **D-09 `NOT_RUN`.** The YAML half of the read dialect was never exercised. ZARC has pyyaml 6.0.3
  installed and its candidate path reads no YAML; Studio has no YAML dependency and no parser. Both
  reasons are in the row, and the row is not a pass. Tracked as `RI-12`.
- **D-13 `AGREEMENT_NOT_INDEPENDENT`.** Studio's gate record and ZARC's reference suite agree, and that
  agreement is worth nothing as corroboration, because both transcribe the same upstream file.
- **D-15.** Both repositories exercise the **same 3 of 10** 2.0.0 `format` tokens
  (`oaif/2.0.0`, `oaif.binding-catalog/2.0.0`, `oaif.release-gates/2`). The other seven —
  `oaif.baseline/2.0.0`, `oaif.binding/2.0.0`, `oaif.composition/2.0.0`, `oaif.model-plan/2.0.0`,
  `oaif.profiles/2`, `oaif.value/2.0.0`, `oaif.wire-plan/2.0.0` — are read as vendored bytes and never
  through a consumer code path.
- **D-17.** Upstream counts are representative, not certification: 103 catalog entries, 48 executable
  reference slices (15 wire, 8 model, 25 native), 55 planned or untested, and **0 independently fully
  qualified**. This campaign changed no qualification state and relabels no reference exercise, schema
  pass, simulated exchange or generated review as interoperability.
- **Electron is not assumed.** Studio's platform decision is recorded as deferred at `package.json:47`,
  so no row claims an admitted desktop runtime.

## Verification actually observed

All three runs were re-read from the remote on 2026-12-19 rather than carried from an earlier note:

| repository | run | workflow | result |
|---|---|---|---|
| ZARC | [50443471190](https://github.com/zarc-labs/ZARC/actions/runs/50443471190) | Pre-merge verification subset | `completed` / `success` at `2b0614dc` |
| Studio | [50443352612](https://github.com/zarc-labs/ZARC-Studio/actions/runs/50443352612) | Consolidated main verification | `completed` / `success` at `c7d4e485` |
| OAIF | [50425732087](https://github.com/zarc-labs/OAIF/actions/runs/50425732087) | OAIF candidate verification | `completed` / `success` at `932cdee7` |

Neither consumer repository runs CI on a `pre-main` push, so those verdicts speak for the merged trees
only because each merged commit's **tree object** was measured identical to the verified head
(ZARC `2b11a187…` == `39e60daa` tree; Studio `b5097d1b…` == `a6d432e3` tree) — not because CI observed
the merge. The OAIF row records that upstream's own verdict exists at the pinned revision; it confers no
admission on either consumer.

A verdict for each new head in this campaign is dispatched at push time and must be reported when it
concludes. No row above cites an in-flight run as verification.

## Limits a reader should carry forward

1. Every measurement is from **one Windows host**, one Python, one Node. No second OS, no clean clone
   with the sibling checkout provably absent, no hardware or runtime path.
2. `engineering pipeline verify-assessment-pins` **PASS**es at this head — 3,957 pins reproduced against
   the bases they declare, 0 identity failures, 0 non-validating pins — **and simultaneously** reports
   1,727 pins across 350 records differing from this tip as `CONTENT_CHANGED_AT_HEAD`. Green means no pin
   was silently refreshed. It does not mean the ledger is current.
3. 18 (ZARC) and 17 (Studio) distinct pre-2.0.0 `format` tokens are still referenced by tracked files.
   These belong to the authorized existing paths that Milestone A preserves; they were not individually
   adjudicated here and are tracked as `RI-13`.
4. **The independence has a precise extent.** ZARC's canonicalisation is a delegation:
   `oaif_candidate_authority.canonical_bytes()` calls
   `engineering.local_exchange.serialization.canonical_bytes()`, a repository-wide helper that predates
   the 2.0.0 band. That helper was checked against `core.md:26` and satisfies it — code-point ordering via
   Python's `str` comparison, compact separators, `ensure_ascii=False`, `allow_nan=False`, no trailing LF —
   so the agreement is genuine. But the `AGREE_MEASURED` in D-01 is independence **between the two
   repositories and their suites**, not between two purpose-written rule modules. Studio wrote one; ZARC
   reused its existing canonicaliser rather than instantiating a second, which is the behaviour rule 1
   asks for and the coupling `RI-11`'s counterpart would eventually regret. Recorded as `RI-14`.
5. The C-05 defect in ZARC's own published artifact — an ordering claim whose shipped input text was
   already sorted, making the claim unfalsifiable — was found by **Studio's** suite, not ZARC's. The
   repair made the claim demonstrable and added an invariant to `--check` plus a test, rather than
   deleting the vector.

## Non-claims

No authorized cutover occurred or is claimed. No OAIF gate was altered, bypassed, self-certified or
synthesized. No tag, release or production artifact was published. No determinism, hardware conformance
or target interoperability is claimed. Candidate paths were exercised on synthetic fixtures only.
