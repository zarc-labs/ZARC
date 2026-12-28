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
| ZARC, campaign head after the repairs below | `5d14ff9a` (`70c02552` → `ebfab285` → `552a2fa5` → `11cf75c9` → `53237ffd` → `7f5f840d` → `ceda9bd1` → `5d14ff9a`) |
| ZARC `pre-main`, live value | `9978ac1ada7d2382af59927d1862c59a805bac77` |
| ZARC `pre-main`, superseded values | `39e60daa…` (PR #1536), then `b088e8d2` (PR #1541) |
| ZARC `main` | `708d578848f4400a84c175481a7f8ed420773a37` |
| Studio, measured head | `ecf6d4fa` (PR [#812](https://github.com/zarc-labs/ZARC-Studio/pull/812)) |
| Studio `pre-main` | `a6d432e3f6b2849454545d2a354f6462785af352` |
| Studio `main` | `539d1196a5d22b25d22a75361821060807714752` |
| OAIF candidate commit | `932cdee7d47ff94adbf844ca27daca90bb932a30` |
| OAIF candidate tree | `69285762bd0720a38ba51d8f2b89a501153d3cf2` |

Toolchain: Python 3.14.10, Node v26.13.0, git 2.56.0.windows.4, win32 x64.

Two rows in that table are claims about **remote** state, so they were re-read rather than carried:
`git ls-remote --heads origin` gave `pre-main 9978ac1a` and `main 708d5788`, and
`gh api repos/zarc-labs/OAIF/git/commits/932cdee7…` gave tree `69285762…` unchanged. All three superseded
`pre-main` values (`39e60daa`, `b088e8d2`, `9978ac1a`) and `main` are ancestors of `5d14ff9a`, so the branch
carries every one of them and PR #1540 merges against the live base instead of rebasing a head that already
produced a verdict.

**A measured correction, because an earlier sentence here was wrong.** This page first said the commit
publishing it "changes no measured surface". That held for the publish commit and stopped holding
immediately afterwards: the pre-merge verdict at `016412a4` was red on `tests.test_package_layering`, and
the repair touched a module this matrix measures plus the committed architecture census. The rows below
therefore describe `70c02552`. What did *not* move is the shared artifact —
`sha256 7df67c78…638993` re-verified by `--check` at the new head — so no digest row needed
re-derivation. `D-21` carries the episode rather than reporting only an unqualified agreement, and
register rows `MR-35`, `MR-37` and `RI-14` carry it as well.

**The same sentence, true the second time because the diff says so.** Commits that publish this record after
`7f5f840d` genuinely do change no measured surface — but that is established per publication rather than
declared once: `git diff --name-only 7f5f840d..5d14ff9a` lists exactly four paths, all under
`docs/governance/`, and filtering any later publish diff for `src/`, `tests/`, `docs/architecture/`,
`docs/upstream/` or `.github/` returns nothing. Every such commit is a governance record plus the
revision-bound review register republish, and nothing else. Then every gate was re-run at `5d14ff9a` and
reproduced the recorded values: vectors `--check`
`PASS` / `problems []` at digest `7df67c78…638993` and 26,571 bytes, `package-layering --check` and
`--verify-reproducible` both `PASS` at 20 edges over 7 packages, command map current at 576 suites / 52 rules,
`master_rtm --check` `CURRENT` for 10 artifacts, vendored subset 71/71 files and 301,724 bytes with
`failures []`, `verify-assessment-pins` `PASS` at 3,957 pins with 0 identity failures, 28 tests `OK` across
both OAIF candidate suites, 23 `OK` for register currency, `review_register --check` 2,789 rows /
`findings []`. Cross-repo byte identity was re-proven at both current heads rather than trusted from an
earlier run: git blob `e97b5d640c5d23572e0eaf16bdd3bf986bb2e743` in both repositories. A claim about a
commit's blast radius is a claim about a diff; the first version of it here was wrong because nobody read the
diff of the commits that followed.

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
| D-15 | format token coverage | `SINGLE_SIDE_MEASURED` |
| D-16 | legacy 1.x token residue | `SINGLE_SIDE_MEASURED` |
| D-17 | catalog truthfulness | `NOT_RUN` |
| D-18 | cross-repo integration lock | `SINGLE_SIDE_MEASURED` |
| D-19 | ZARC 3.0.0 requirement trace | `SINGLE_SIDE_MEASURED` |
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

- **D-09 `NOT_RUN`, with a dated correction.** The row first read "the YAML half of the read dialect was
  never exercised, because ZARC's candidate path reads no YAML and Studio has no parser." That was true of
  this branch's module and false of the repository after PR #1541 merged underneath it:
  `integration/oaif_candidate/source.py` defines `parse_yaml` and `_parse_yaml_events`. The token is still
  `NOT_RUN`, now for an accurate reason — ZARC's YAML path carries **one positive assertion**
  (`parse_yaml("a: 1")`, `tests/test_oaif200_canonical_anchors.py:236`) and **no refusal assertion at all**;
  all eight refusals in that suite go through `parse_json` or `check_tree` — while Studio still has no YAML
  dependency. "No parser" and "a parser whose refusals are untested" are different gaps, and conflating them
  is how a row like this quietly becomes a pass. Tracked as `RI-12`, with the duplicate reader as `RI-15`.
- **D-13 `AGREEMENT_NOT_INDEPENDENT`.** Studio's gate record and ZARC's reference suite agree, and that
  agreement is worth nothing as corroboration, because both transcribe the same upstream file.
- **D-15 `SINGLE_SIDE_MEASURED`, with two dated corrections.** The row first read that both
  repositories exercise the same **3 of 10** tokens. The first correction (RI-13 adjudication,
  `src/engineering/tooling/verification/oaif200_token_census.py`) fixed the denominator: the byte-verified vendored subset
  carries **13** distinct `format` tokens, not 10 — the earlier enumeration keyed on the
  `"format":` property and missed `oaif.native-plan/2.0.0`, `oaif.qualification-report/2.0.0`
  and `oaif.review-payload/2.0.0`, which appear only as JSON-Schema `const` values and never as
  instance keys. The second correction (whole-vocabulary fixture census) superseded the exercised
  count the same day: ZARC now exercises **10 of 10** instance tokens through consumer code
  (`oaif-200-format-token-coverage-2026-12-19.json`, measured over the fixture blob
  `e00f19fe6635ecdc77dd67ffb0de920d32979463`): `oaif/2.0.0` is `AGREE_MEASURED` against the
  upstream-published expectation and the other nine are `SINGLE_SIDE_MEASURED`. Studio's companion
  record of the same fixture classifies those nine as `AGREEMENT_NOT_INDEPENDENT`, because its legs
  re-derive from that fixture rather than from an independent Studio path — so nine tokens have one
  consumer, not two. The three schema-only tokens are `NOT_RUN` on both sides: no attempt, not a
  pass. The residual is independent corroboration, not breadth. *Slot for the D-15 owner: the
  coverage fraction against the measured denominator of 13 and the disposition of the three
  schema-only tokens are yours to write; this row records the corrections and the measurements,
  and nothing of your analysis.*
- **D-16 `SINGLE_SIDE_MEASURED`; the move to `AGREE_MEASURED` was not earned.** This row recorded
  "18 distinct non-2.0.0 tokens in ZARC and 17 in Studio" and "not individually adjudicated". Neither number
  reproduces. Re-measured with `src/engineering/tooling/verification/oaif200_token_census.py` over `git ls-files` in both trees: **17**
  distinct pre-2.0.0 format tokens in ZARC and **29** in Studio — 35 across both, 11 shared, 205 hit sites
  (78 ZARC, 127 Studio; 47 and 113 of those in source, tests or tooling rather than prose). The Studio figure
  was the material error. Two probe defects caused the earlier numbers: the pattern anchored on the literal
  `oaif` instead of the optional dotted namespace, so `draft.oaif.observation/1` was reported with its
  `draft.` namespace stripped — a name present in neither tree — and the band was taken as 10 where the vendored
  bytes measure 13. Every token now carries a disposition in
  [`oaif-200-legacy-format-tokens-2026-12-19.json`](oaif-200-legacy-format-tokens-2026-12-19.json):
  **27** `RETIRE_AFTER_AUTHORIZATION`, **4** `HISTORICAL_AUTHORIZED`, **3** `CONSUMER_OWNED_RECORD_SCHEMA`,
  **2** `INTENTIONAL_NEGATIVE_CONTROL`, **1** `CURRENT_2_0_0`, **0** `STALE_FIX`. That last zero is the
  substantive finding: no surviving token site says anything false about the present, so nothing in `src`
  was edited to close this residual — what was stale was the prose about the residue, corrected in these two
  records. The adjudication also forces a category correction: 17 of the 37 recorded tokens are ZARC's or
  Studio's own record-format identifiers (`oaif.candidate-vectors/1`, `oaif.consumer-review-pin/1`, the seven
  Studio `*-vectors/1` formats) and are not OAIF contract revisions at all, so counting them as migration
  residue was a category error; and `oaif/1.0.0` and `draft.oaif.observation/2` survive *because* a test
  needs a stale value to refuse. `tests/test_oaif200_legacy_token_adjudication.py` fails if a token appears
  in either tree without a disposition, which is what stops the residue silently regrowing.
  **Second pass, 2026-12-19, re-measured with the census as the tree carries it (`tools/oaif200_token_census.py`; moving it under `src/engineering/tooling/` is a separate tooling-layout change this record deliberately does not assume).** Two things in the paragraph above are now
  themselves stale, and both are corrected rather than quietly rewritten. (i) The `AGREE_MEASURED`
  status was claimed because "both trees are now measured and classified by one tool". They are not.
  The census is a ZARC module; ZARC-Studio at `cba177eb` carries no legacy-token test and no
  adjudication record — read over its 2998 tracked paths with
  `gh api repos/zarc-labs/ZARC-Studio/git/trees/cba177eb?recursive=1`, its nearest names
  (`lab/legacy-format-metadata.mjs`, `tests/agent06-legacy-formats.test.mjs`) inspect MDF/BLF/LDF/A2L/ASC
  file headers and never touch an OAIF format token, and its only OAIF token asset is the D-15 coverage
  record, which classifies exercise evidence rather than residue. The one genuinely shared artifact is
  `tests/fixtures/oaif-200/format-tokens.json`, byte-identical across the trees and carrying
  `oaif.candidate-format-tokens/1` on the same line on both sides — verified by reading the Studio blob —
  but a shared fixture is not an independent Studio adjudication. Dispositions exist on one side only, so
  the row reads `SINGLE_SIDE_MEASURED`; `AGREE_MEASURED` becomes available when Studio commits its own
  adjudication. (ii) The ZARC figure **17** was measured on the pre-register tree and cannot reproduce
  here: the census sweeps `docs/governance`, so this register and the corrected prose are themselves token
  sites, and the act of recording the adjudication inflated the population it pins. Re-measured at this
  tip over 2874 tracked files the ZARC population is **40** distinct out-of-band tokens, **38** of them
  pre-2.0.0, with the same 2 consumer-authored 2.x; `--check` returns *40 adjudicated, 0 unadjudicated,
  0 problems* at exit 0. The tally over 40 rows is **27** `RETIRE_AFTER_AUTHORIZATION`, **4**
  `HISTORICAL_AUTHORIZED`, **5** `CONSUMER_OWNED_RECORD_SCHEMA`, **3** `INTENTIONAL_NEGATIVE_CONTROL`,
  **1** `CURRENT_2_0_0`, **0** `STALE_FIX` — the second zero is the finding that still matters, because
  no production token site asserts anything false about the present. The three additions
  (`oaif.candidate-format-tokens/1`, `oaif.consumer-candidate-pin/1`, `oaif.release-gates/1`) are
  pre-existing ZARC record schemas and one pin-refusal negative control the earlier denominator missed,
  not new residue; the Studio figure **29** is left as published because Studio was not re-measured here.
  **Third pass, 2026-12-19 14:2xZ, re-measured at pre-main `ec95daa5`.** The 40-token / 38-pre-2.0.0 figures
  immediately above are superseded and are kept verbatim rather than rewritten, because they measured their own
  tip truthfully. PR #1562 (commit `37e70ca6`) landed a pin-validator repair that adds the literal
  `oaif.baseline/1.9.9` at `tests/test_oaif200_candidate_pin.py:286`, inside `BYTE_DERIVED_CLAIMS` — a probe that
  forces the loader to judge `manifest_format` against the vendored bytes rather than against the record's own
  prose. Because the census denominator is `git ls-files` over every text suffix *including* `tests`, that merge
  raised the ZARC population to **41** distinct out-of-band tokens, **39** pre-2.0.0, over the same 2874 tracked
  files, with the same 2 consumer-authored 2.x. The token is adjudicated `INTENTIONAL_NEGATIVE_CONTROL`, its row
  names the single site, and the tally over 41 rows is **27** `RETIRE_AFTER_AUTHORIZATION`, **4**
  `HISTORICAL_AUTHORIZED`, **5** `CONSUMER_OWNED_RECORD_SCHEMA`, **4** `INTENTIONAL_NEGATIVE_CONTROL`, **1**
  `CURRENT_2_0_0`, **0** `STALE_FIX`. Two things this pass establishes rather than assumes: the movement is a
  control string in a test, not new residue, and no production token site was edited; and the gate that caught it —
  `tests/test_oaif200_legacy_token_adjudication.py`, red on the integration branch after the merge and before any CI
  ran — is why row D-16 is a measurement rather than prose: ZARC's consolidated verdict fires on `main` pushes and
  dispatch, not on every `pre-main` merge, so a derived denominator drifts silently unless a pre-merge check
  recomputes it.
  **Fourth pass, 2026-12-23T16:3xZ, interface-parity lane, measured with the same census in this tree.** The
  numbers this row last carried are superseded again, and the movement is three passes of the adjudication
  register this row had not picked up: **42**, then **43**, then **47** distinct out-of-band tokens, of which
  **40** are pre-2.0.0, over **2989** tracked files, with **47 of 47** adjudicated and **0** unadjudicated.
  Both 2026-12-23 movements came from governance rather than from a production path. A dated observation record
  quotes the format identifier the OAIF `main` generation publishes for `bindings/catalog.json`; it is an
  upstream contract token that ZARC names while consuming nothing, so it takes a new `OBSERVED_NOT_ACCEPTED`
  disposition instead of a retirement — `RETIRE_AFTER_AUTHORIZATION` would have implied a Milestone B edit and
  `HISTORICAL_AUTHORIZED` would have called a live branch head a historical record. The other came from a
  rule-id instrument for the contract layer whose `OAIF2-005` case enumerates near-miss dialect spellings as
  refusal inputs, which moves `INTENTIONAL_NEGATIVE_CONTROL` from 4 rows to 8; correcting any of those strings
  would delete a rejection case. No production token site was edited in either movement, and the earlier
  figures above stay verbatim as the measurements of their own tips. This is the shape the row exists to
  record: the denominator is derived from the tree, so a token count quoted in prose decays the moment a
  governance file names a format, and the row must be re-measured rather than re-read.
  **Fifth pass, 2026-12-23T17:3xZ, interface-parity lane, same census.** After the dialect-refusal lane landed the figures are **78** distinct out-of-band tokens over **2990** tracked files, of which **40** are pre-2.0.0 -- the pre-2.0.0 denominator did NOT move -- with **78 of 78** adjudicated and **0** unadjudicated. The 47 to 78 movement is 31 real upstream identifiers, from `oaif.baseline/4.0.0` through `oaif/3.0.0` and `oaif/4.0.0`, that the lane wrote into ZARC's tree while recording what the unpinned OAIF `main` generation publishes; `KNOWN_UNPINNED_DIALECTS` in `src/engineering/integration/oaif_candidate/contract.py` is the production site, and it *refuses* every one of them under rule OAIF2-005. Each row in the adjudication register carries the upstream file count re-measured from the object store in the integrating change, not copied from the lane's report. Accepting a dialect is a cutover and stays an owner decision upstream has not authorised; recognising one is prose. Fifth consecutive pass where a documentation write moved one denominator and not the other.
  **Sixth pass, 2026-12-27, measured at ZARC `83d44a15`, same census module, actor `DELEGATED_AGENT_REMEASURED_2026-12-27`.** The consolidation onto a single OAIF 5.0.0 contract package (`src/engineering/integration/oaif/`) deleted the era-named packages and tools the five passes above swept -- `src/engineering/oaif2/`, `src/engineering/integration/oaif_consumer/`, `src/engineering/integration/oaif_candidate/` (including the `KNOWN_UNPINNED_DIALECTS` production site quoted in the pass above, which no longer exists at this tip), `src/engineering/integration/oaif4/`, `src/engineering/tooling/verification/oaif_format_tokens.py` and the `tests/fixtures/oaif4` corpora -- so the row now measures a different *site* population over **3094** tracked files rather than a different vocabulary: **87** distinct out-of-band tokens, **87 of 87** adjudicated, **0** unadjudicated. Not one of the 79 rows the fifth pass carried left the tree, so nothing is retired by this pass and no row was deleted from `oaif-200-legacy-format-tokens-2026-12-19.json`; **8** rows were added -- `draft.oaif.not-pinned/1` (an E02 refusal probe, `INTENTIONAL_NEGATIVE_CONTROL`), `oaif.contract-readiness/1` (upstream's own document-format identifier, quoted only inside the vendored 5.0.0 bytes, `OBSERVED_NOT_ACCEPTED`), and `oaif.capability-matrix/1`, `oaif.compatibility/1`, `oaif.contract-release/1`, `oaif.projection-cases/1`, `oaif.edition-scope/3`, `zarc.oaif.crosscheck/2` (ZARC's own record-format identifiers in the consolidated package, `CONSUMER_OWNED_RECORD_SCHEMA`). Six of the eight are document-format identifiers sitting in a revision-token denominator -- the same category error the fourth pass above already records -- which is why this denominator grows when governance is consolidated rather than when a consumer starts speaking an old dialect. The figures the earlier passes state (17, then 38, then 39, then 40) are carried verbatim as the measurements of their own tips; they are superseded here, not rewritten, and every row's pre-consolidation site list is preserved in `sites_recorded_before_2026_12_27` beside the live enumeration. No production token site was edited, no reviewer or approval is recorded, and Studio was not re-measured in this worktree, so the row stays `SINGLE_SIDE_MEASURED`. Measured 2026-12-27 at `83d44a15`: **46** distinct pre-2.0.0 format tokens in ZARC.
  **Seventh pass, 2026-12-28, the OAIF 6.0.0 authority retarget, same census module.** Re-measure with `PYTHONPATH=src python -m engineering.tooling.verification.oaif200_token_census .`: **48** distinct pre-2.0.0 format tokens in ZARC, of **98** distinct out-of-band tokens over **3187** tracked files -- the tracked-file figure this pass first printed as 3173 is corrected the same day: that number had been read in a throwaway worktree checked out at this branch's base revision 152a926e while pre-existing gate reds were separated from migration reds, and the tree this row describes tracks 3187 paths, with **98 of 98** adjudicated and **0** unadjudicated. This is the first pass of the row where the movement is in the numerator rather than the denominator: vendoring the edition-6 bundle layer of the pinned candidate `8db91c4f0` placed two upstream document-format identifiers whose version major is 1 into `src/engineering/integration/oaif/contract/edition6/` -- `oaif.clock/1` and `oaif.result/1` -- so the shape-based predicate counts them even though no legacy surface was reintroduced. Both took new rows (class `VENDORED_PINNED_CANDIDATE_BYTES`, disposition `OBSERVED_NOT_ACCEPTED`); the registers read those bytes and never edit them, so retiring an identifier there would delete an upstream declaration and calling either current would claim a cutover still recorded as NOT_AUTHORIZED. Four recorded sites moved with the vendor and corpus-suite rename, retargeted by exact line content, and no token-bearing text was edited beside the release prose the retarget required. The **46** and **96** figures above remain the measurements of their own trees: superseded here, not rewritten.
- **D-17.** Upstream counts are representative, not certification: 103 catalog entries, 48 executable
  reference slices (15 wire, 8 model, 25 native), 55 planned or untested, and **0 independently fully
  qualified**. This campaign changed no qualification state and relabels no reference exercise, schema
  pass, simulated exchange or generated review as interoperability.
- **D-21 `AGREE_MEASURED` is green at a repaired head, not first time.** The pre-merge run at `016412a4`
  was red on `tests.test_package_layering`: *"count drift on tooling->local_exchange: documented 27,
  measured 29"*, and both extra edges were this campaign's. One was a phantom —
  `oaif_candidate_vectors.py` imported `engineering.local_exchange.serialization` and never used it — so an
  architecture gate caught a dead import that no behavioural test would have surfaced. Deleting it gave
  27 vs 28; the remaining edge is the real delegation recorded as `RI-14`, so the census was refreshed with
  `package-layering --update`, which is the fix the gate itself prescribes. At `70c02552`: `--check` PASS,
  `--verify-reproducible` PASS, `tests.test_package_layering` 39 tests OK.
- **Electron is not assumed.** Studio's platform decision is recorded as deferred at `package.json:47`,
  so no row claims an admitted desktop runtime.

## Verification actually observed

Every run below was re-read from the remote on 2026-12-19 rather than carried from an earlier note, and each
row's `head_sha` was matched against the full 40-hex commit it claims to verify:

| repository | run | workflow | result |
|---|---|---|---|
| ZARC | [50443471190](https://github.com/zarc-labs/ZARC/actions/runs/50443471190) | Pre-merge verification subset | `completed` / `success` at `2b0614dc` |
| Studio | [50443352612](https://github.com/zarc-labs/ZARC-Studio/actions/runs/50443352612) | Consolidated main verification | `completed` / `success` at `c7d4e485` |
| Studio | [50451600338](https://github.com/zarc-labs/ZARC-Studio/actions/runs/50451600338) | Foundation checks | `completed` / `success` at `ecf6d4fa` |
| Studio | [50452283189](https://github.com/zarc-labs/ZARC-Studio/actions/runs/50452283189) | Foundation checks | `completed` / `success` at `2eeda4bf` |
| ZARC | [50453278132](https://github.com/zarc-labs/ZARC/actions/runs/50453278132) | Pre-merge verification subset | `completed` / `success` at `7f5f840d` |
| ZARC | [50453578941](https://github.com/zarc-labs/ZARC/actions/runs/50453578941) | Pre-merge verification subset | `completed` / `success` at `5d14ff9a` |
| OAIF | [50425732087](https://github.com/zarc-labs/OAIF/actions/runs/50425732087) | OAIF candidate verification | `completed` / `success` at `932cdee7` |

The newest ZARC row's head is not the head this record was authored at, and now neither is the one before it.
`pre-main` moved twice during review — PR #1541 then PR #1538, both from a parallel band of the same
programme — and the branch merged forward each time (`ebfab285`, `53237ffd`) rather than rebasing a published
head that carried a verdict, with the review register republished after each merge. `7f5f840d` is the head
with everything on it; `5d14ff9a` adds only this record and the register republish, which is the four-path
diff measured above. PR #1540 was re-read as `MERGEABLE` against base `9978ac1a` at that tip.

**What that green actually covers, read out of the job log rather than inferred from its colour.** The
description below was measured on run `50453278132` and applies unchanged to `50453578941`, whose only
additional commits are the four governance paths above. Six
jobs: `verify-architecture`, `verify-clause-review`, `verify-package-layering` (including *"Generated
import census against the documented model"* — the gate whose red produced the phantom-import fix),
`verify-requirement-review`, and the derived verdict job. The architecture job ran five unittest
invocations — 8, 39, 35, 3 and 15 tests, all `OK`. The whole thing took 29 seconds, which looks like a
skip until you open it. It is a **subset by its own declaration** ("Nothing is verified about product
behaviour here; `NOT RUN` is the standing value"): neither `test_oaif_200_shared_vectors` nor
`test_review_register_currency` is in it, and `master_rtm --check`, `generate_test_command_map --check`,
`pipeline verify-assessment-pins` and the vendored-subset verification are consolidated post-merge gates.
They were run locally at this head; the consolidated verdict arrives when the branch lands. "CI is green"
without naming which gates CI reached would overstate this.

**A platform fact that changed how a verdict must be read.** The push of `70c02552` produced *no run at
all*: `actions/runs?head_sha=<40-hex>` came back empty and the PR's `statusCheckRollup` was blank, while the
same workflow ran four other PR heads in that window. The PR was `CONFLICTING`. After the forward merge, the
run appeared within seconds of the push. So a PR that stops receiving verdicts can look merely idle, and
"no red" is not evidence — an absent check and a passing check are different states, and the only safe
reading is to query runs by the exact 40-hex head.

**A second platform fact, from trying to re-verify the pinned OAIF tree.** `gh api
repos/zarc-labs/OAIF/git/commits/932cdee7… --jq .commit.tree.sha` returns `null` — not because the tree
changed, but because GitHub's `git/commits` response puts the tree object at the **top level** (`.tree.sha`)
while `.commit` carries git's own commit metadata. Read the wrong path and a valid pin looks unverifiable,
which is how a real revision can be reported as missing. The same class of error as an empty `--jq` read in a
waiter: a null from a wrong path is a failed measurement, never a finding. Queried as `.tree.sha`, the pinned
candidate tree is `69285762…`, unchanged.

Two of the Studio rows matter for PR #812, and neither existed when this record was
first written. Studio runs no per-PR CI and its consolidated pilot fires on `push: [main]` or
`workflow_dispatch` only, so the number of workflow runs observed at `ecf6d4fa` was **zero** — measured,
not assumed: `actions/runs?head_sha=ecf6d4fa3a19867521c41e976f78671539fc7c97` returned
`total_count 0`, as did the same query by branch. Run `50443352612` is green at `c7d4e485`, which is not
this head, so it verifies Studio's *pre-campaign* tip and says nothing about the vectors PR.

`Foundation checks` was dispatched deliberately instead of the consolidated pilot: it declares
`permissions: contents: read` and publishes nothing, while the pilot's jobs hold `pages: write` —
dispatching that at a candidate ref would republish the live site from unmerged bytes, which is a
Milestone B act. Its `node_test_suite` step is the real `npm test`, so the new suite ran in CI: the job
log contains `ok 804 - the pre-existing code-unit canonicalisers stay a named residual and are not
silently migrated`, plus the byte-identity, refusal and live-control subtests by title. Grepping that
log for the *filename* returns 0 matches, which is a reporter shape — TAP prints subtest titles, never
file names — and would be the wrong way to conclude the file was skipped.

Neither consumer repository runs CI on a `pre-main` push, so the two older rows speak for the merged trees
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

6. **Nothing gates the currency of this page.** Both records sit under `docs/governance/`, outside the
   `REPORT_GLOB` of `engineering.tooling.verification.check_verification_commit_pins`
   (`docs/verification/**/*.md`), so no gate demands these digests and revision claims be re-pinned when
   they go stale. Their accuracy rests on the "re-measure before quoting" prerequisite written into the
   register rows and on the dated corrections above — which is why every superseded claim here was corrected
   in place with its date instead of being quietly rewritten. The concurrently landed
   `oaif-2.0.0-candidate-consumption-2026-12-19.md` says the same about itself, in its own opening section.

7. **One row is about to stop being true of the repository, and no row here moved because of it.** Open PR
   #1535 (head `67af0dfc`, not merged) adds `src/engineering/oaif2/{canonical.py,yaml_subset.py,crosscheck.py}`
   — a third canonicalisation implementation and a second YAML parser. Read at that ref, its suite already
   asserts what `D-09` records as absent: `test_oaif2_canonical_core.py:154` refuses YAML decimal and
   exponent tokens, and `:229` proves the no-trailing-LF rule through `parse_yaml`
   (`digest(parse_yaml(b"a: 1")) == digest(parse_yaml(b"a: 1\n"))`). So if it lands, `D-09`'s *reason* changes
   again — ZARC's half becomes "a YAML path whose refusals are asserted", Studio's stays "no parser" — while
   the token stays `NOT_RUN`, because an agreement row needs both sides. `canonical.py:81` sorts with
   `sorted(value)` over Python `str` keys, so its ordering is code-point and satisfies `core.md:26`; the
   concern is not that it is wrong, it is that three implementations agree by docstring rather than by one
   test. Carried as `RI-16`, and deliberately kept out of the rows until it merges.

8. **The frozen candidate is no longer upstream's head, which validates the pin and stales the prose.**
   Re-read at close: OAIF `main` == `pre-main` == `33e3f914`, `ahead_by 124` / `behind_by 0` over
   `932cdee7`, the candidate still reachable with tree `69285762…` unchanged, and the movement is real work
   (PR #234, `feat/oaif-2-0-0-wave3f`: PTPv2, EtherNet/IP, PROFINET native slices). Because the pin binds a
   commit-and-tree hash pair instead of a branch name, none of those commits can reach ZARC's consumed bytes —
   `oaif_vendor --check` still reports 71/71 files / 301,724 bytes / `failures []` and vectors `--check` still
   reports `PASS` / `problems []`. What does change is any sentence of the form "the candidate is current":
   the upstream census quoted in `D-17` (103 entries, 48 executable slices, 55 planned, 0 independently fully
   qualified) is a statement about `932cdee7` and was deliberately **not** re-derived at `33e3f914`, because a
   compatibility matrix pinned to one revision must not silently borrow numbers from another. Carried as
   `RI-17`.

## Integration: what the verified heads became

Both PRs are merged into `pre-main`, and the merges introduced no content of their own — which is the
proof that this matrix describes the merged tree rather than a branch that once passed checks:

| Repository | Merged at | Merge commit | Tree identity |
|---|---|---|---|
| ZARC #1540 | 2026-12-19 06:42:12Z | `e62c8d30d002f141681a4275049038650dce1da0` | equals `fd2f4651`'s tree `bd5a9a9c…`; `git diff --stat fd2f4651 e62c8d30` empty |
| ZARC-Studio #812 | 2026-12-19 06:46:22Z | `78ff41f24b73148a6c97484b6d91f7c6b952b3dc` | equals `2eeda4bf`'s tree `a0579325…`; `git diff --stat 2eeda4bf 78ff41f2` empty |

Both used `--delete-branch=false`, so the reviewed heads remain reachable by name after the merge. The
gates were then re-run **at the merged ZARC tip itself**, checked out rather than inferred from the
identical tree: vectors `PASS` / 22 / `problems []`; vendored subset `PASS` / 71 of 71 files / 301,724
bytes / `failures []` — and its own `acceptance` field still reads `NOT RUN` with the note *"Integrity
only. No admission, qualification or cutover is asserted."*; package-layering `PASS: 20 edges over 7
packages`; test-command-map current at 576 suites / 52 rules; master RTM `CURRENT: 10 artifacts`; review
register 0 findings; `test_oaif_200_shared_vectors` + `test_oaif200_canonical_anchors` +
`test_review_register_currency` → **Ran 51 tests, OK**. The shared artifact was re-compared across the
two *merged* tips: blob `e97b5d64…`, 26,571 bytes, `7df67c78…638993` in both.

Studio's coverage was read out of the job log, and the first read was a **measurement failure** worth
recording beside the platform facts: `gh api …/actions/jobs/<id>/logs` returned 0 bytes while stderr was
being discarded — indistinguishable from "the tests never ran". The response was being *refused* for
containing terminal escape sequences; with `--allow-escape-sequences` the log is 19,856 lines. In it the
vector suite runs by name — `ok 794` *the shared vector set in Studio is byte-identical to the steward
publication*, `ok 801` *the strict reader refuses all eight refusal vectors under the clause that forbids
them*, `ok 806` *the catalog truthfulness vector is reported NOT_RUN, never skipped and never faked* —
3,075 `ok` lines, **0 `not ok`**, TAP summaries `2,254 tests / 2,221 pass / 0 fail / 33 skipped` and
`821 tests / 813 pass / 0 fail / 8 skipped`. Every skip states a reason and the visible ones are
`Playwright unavailable`, an optional dependency; none is in a file this change added.

**This act has a verification gap, stated rather than omitted.** A push to `pre-main` produces no CI
verdict in either repository, so these record edits are checked pre-merge only; the merged tree's status
rests on the measurements above taken directly at it. That is the same asymmetry accepted before the
merge, restated where a post-merge reader will find it.

## Non-claims

No authorized cutover occurred or is claimed. No OAIF gate was altered, bypassed, self-certified or
synthesized. No tag, release or production artifact was published. No determinism, hardware conformance
or target interoperability is claimed. Candidate paths were exercised on synthetic fixtures only.
