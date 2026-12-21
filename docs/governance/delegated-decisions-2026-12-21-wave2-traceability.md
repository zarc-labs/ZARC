# Delegated owner-decision addendum — 2026-12-21, Wave 2 traceability decomposition

Provenance: `DELEGATED_AGENT_DECISIONS_2026-12-21`

Status: controlled governance record. This is a **dated addendum**. It does not
edit, narrow or reverse any conclusion in
`docs/governance/delegated-decisions-2026-12-18.md` or
`docs/governance/delegated-decisions-2026-12-19.md`; it records the decisions
taken in Wave 2 and cross-references those records where a premise was corrected.

Measured base: `main` and `pre-main` were both `6b8cea8057d4a028e8c1db81b2e9baaaa42fc269`
when this wave started (re-measured with `git ls-remote origin`), and the
every-file review register was green (`"findings": []`, 2975 rows against
2976 tracked paths) at that revision.

No human identity is asserted anywhere in this record. There is no `reviewer`,
`review_date`, `approver` or `signer` field, and none was written.

---

## 1. Where the citation register actually lives (corrects the Wave 2 brief)

The Wave 2 brief directed decomposition "in `docs/traceability/mappings/*.csv`".
That is **not** a writable surface. `docs/traceability/README.md:3-14` states that
every file under `reports/`, `mappings/` and `manifest.json` is rewritten by

```text
python -m engineering evidence master-rtm
```

and `src/engineering/tooling/evidence/master_rtm.py:486-550` (`build_mappings`)
derives all six mapping tables from `data["links"]`, which
`master_rtm.py:177` reads from

```text
docs/design/engineering-services/candidate-implementation-links.json
```

The controlled input register is therefore
`candidate-implementation-links.json`, and `requirements-to-source.csv` and
`requirements-to-tests.csv` are generated output. Hand-editing them would have
been overwritten by the next regeneration and would have desynchronised the
`input_digest` in `manifest.json`. All edits in this wave were made to the
controlled register, and the artifacts were regenerated.

`candidate-implementation-links.json` carries one record per obligation with
`source_paths`, `test_paths`, `unit_test_ids`, `workflow_test_refs`, a `scope`
narrative, and a `reviewed_base` / `reviewed_files` pin set. `reviewed_files`
values are SHA-256 of file content (verified by re-hashing
`src/engineering/platform/compliance_kits.py` against the recorded pin for
`ZARC-GOV-003`), not Git SHA-1 blob IDs, despite
`src/engineering/tooling/pipeline/reconcile_assessment_pins.py:5-7` describing
the assessments tool's identity as a SHA-1 blob ID. The two tools use different
identities; this record follows the links register's own convention.

### 1.1 A latent data-integrity defect, recorded and deliberately not fixed

`candidate-implementation-links.json` contains **one record with duplicate JSON
keys**: `ZARC-TEC-001.1` declares `workflow`, `scope` and `workflow_test_refs`
twice. `json.loads` keeps only the last occurrence, so a whole-file round-trip
silently drops **3 of the 4 `workflow_test_refs` entries** on that record (a
3-reference block followed by a 1-reference block collapses to 1). Measured:
`json.loads` yields `len(workflow_test_refs) == 1` for that obligation.

This wave therefore edited the register **surgically, field by field**, and never
by round-trip. The `test_path` token count across the file was asserted unchanged
(676 before, 676 after) and the `ZARC-TEC-001.1` region still carries all four
`test_path` tokens.

**Recommended next action, not taken here:** merge the duplicate blocks for
`ZARC-TEC-001.1` into a single record carrying the union of the references, then
regenerate. It is left alone because it is outside the Wave 2 write mandate and
because merging changes the generated `WORKFLOW_TEST_REF` population, which would
move a census that `tests/test_master_rtm.py` pins.

---

## 2. D-14 — the shared fallback bucket is dissolved

### 2.1 The brief's counts were wrong at this revision

Re-measured against `6b8cea80`, the brief's figures do not hold:

| Brief | Measured at `6b8cea80` |
| --- | --- |
| 381 requirements carrying a source link | **428** |
| 272 distinct file-sets | **293** |
| 117 requirements (30.7%) share a non-unique citation | **199 (46.5%)** |
| a ten-obligation bucket on one 7-file set | a **twelve**-obligation bucket |
| bucket includes `ZARC-STD-059` and `ZARC-GOV-003` | neither is in it |

The twelve members actually sharing the 7-file set are `ZARC-ADOPT-032`,
`ZARC-ADOPT-039.1`, `ZARC-GOV-003.1`, `ZARC-R3-GV-05.1`, `ZARC-R3-GV-06.1`,
`ZARC-STD-004`, `ZARC-STD-005`, `ZARC-STD-008`, `ZARC-STD-036`, `ZARC-STD-062`,
`ZARC-STD-063`, `ZARC-STD-064`. The brief's list omitted the four `.1`/R3 members
and named `ZARC-STD-059` and `ZARC-GOV-003`, which commit `521fdb13` had already
re-allocated.

The seven files are as the brief names them, except that the last is
`src/engineering/services/qualification_review.py`, not
`src/engineering/platform/qualification_review.py`.

### 2.2 Verdict per obligation

Six obligations received a **distinct, verified pointer**; six are recorded as
**admitted gaps**. A gap is the honest outcome where no module exercises the
obligation's distinctive behaviour; the fallback was withdrawn rather than reused.

| Obligation | Verdict | Pointer or gap reason |
| --- | --- | --- |
| `ZARC-ADOPT-032` | **GAP** | No independent Automotive SPICE process gap assessment or action register exists. The only `SPICE` hits in `src/` are an allocation rule at `gen_allocation_rules.py:209` and a bibliography entry in `website/data.py`. |
| `ZARC-ADOPT-039.1` | **GAP** | `component-ownership-registry.json` assigns ownership but carries no succession, custody-transfer or recovery record. |
| `ZARC-GOV-003.1` | **GAP** | `compliance_kits.py` is the parent `ZARC-GOV-003`'s pointer and models clause areas, not vehicle categories. The clause's only other `src/` mention is `CLAUSE_BLANKET_OUT_OF_SCOPE` at `verify_allocation_review.py:116`, which records that it is *out* of scope, not implemented. |
| `ZARC-R3-GV-05.1` | **POINTER** | `docs/requirements/5.0.0/mapping-1.0.0-to-5.0.0.csv` + `manifest.json`, bound to `ReleaseIdentityTests`, whose docstring names this clause. |
| `ZARC-R3-GV-06.1` | **GAP** | No per-requirement handoff declaration register. Only mention is `CLAUSE_BLANKET_OUT_OF_SCOPE` at `verify_allocation_review.py:119`. |
| `ZARC-STD-004` | **POINTER** | `CONTRIBUTING.md`, `LICENSING.md`, `GOVERNANCE.md`, `REUSE.toml`, bound to `ContributionPolicyTests`, which asserts the patent-rights clearance statement and notice-retention rule. |
| `ZARC-STD-005` | **POINTER** | `REUSE.toml`, `LICENSING.md`, `LICENSE-MIT`, `LICENSE`, bound to `ContributionPolicyTests.test_new_and_legacy_grants_remain_distinguishable` and `test_reuse_identifiers_each_have_license_text`. |
| `ZARC-STD-008` | **GAP** | No evidence-backed submission package record for any standards body. |
| `ZARC-STD-036` | **POINTER** | `src/engineering/platform/interoperability.py` + `cr-012-independent-interoperability-direction.json`, which names `ZARC-STD-036` in its `requirements` array. |
| `ZARC-STD-062` | **GAP** | No register of consented commitments from distinct OEM, supplier or tooling participants. `supplier-adoption.md` is a guide addressed *to* suppliers. |
| `ZARC-STD-063` | **POINTER** | `src/engineering/services/conformance_appeals.py`, the immutable observation/appeal/reassessment chain that refuses a withdrawal not tied to the current observation. |
| `ZARC-STD-064` | **POINTER** | `verify_publications.py` + `iso-5230-2020-assessment-candidate.json`; the record's existing bound-claim tests are preserved. |

**Result:** the 7-file fallback bucket is now **empty**. Distinct non-empty
file-sets rose 293 → 300; obligations sharing a non-unique citation fell
199 → 182; `source_realization_traceability` fell 428/428 (100.0%) →
**419/428 (97.9%)**. That decrease is the honest measurement of nine admitted
gaps and is reported rather than adjusted.

### 2.3 A search-method correction that changed three verdicts

An initial pass concluded that `ZARC-STD-004`, `ZARC-STD-005` and `ZARC-R3-GV-05.1`
were gaps, on the strength of a `src/`-only grep. That was a **measurement
failure**, not a finding: `tests/traceability/test_publication_governance.py`
names all three in its class docstrings and exercises them. `CONTRIBUTING.md`
genuinely contains no patent or CLA clause, but `LICENSING.md` does carry the
patent-rights clearance statement that `ContributionPolicyTests` asserts. The
verdicts above were corrected after searching `tests/` as well as `src/`.

---

## 3. D-16 — the untraced obligations

Measured at `6b8cea80`: 417 of 428 obligations carried test rows. The eleven with
none were the nine named in the brief **plus `ZARC-ADOPT-041.1` and
`ZARC-GOV-003.1`**.

Four received a **genuine test binding**. No new test file was written, because a
defensible test already existed and authoring a duplicate would have been worse
than binding the real one:

| Obligation | Bound realization |
| --- | --- |
| `ZARC-PL-014` | `src/engineering/platform/lockstep_configuration.py` names `ZARC-PL-014` in its own docstring; `tests/platform/test_lockstep_configuration.py` exercises both modes, the core and topology preconditions, and refusal of contradictory vendor assumptions. |
| `ZARC-SAF-002` | `src/engineering/services/applicability_decision.py` names `ZARC-SAF-002`; its test exercises applicable, justified non-applicable and unresolved cases and refuses inferred non-applicability. |
| `ZARC-STD-036` | `tests/platform/test_interoperability.py` over the CR-012 binding model. |
| `ZARC-STD-063` | `tests/engineering_services/test_conformance_appeals.py`. |

All four modules were executed: 29 tests, `OK`.

Seven remain **admitted gaps** with no test path: `ZARC-ADOPT-041.1`,
`ZARC-ADOPT-045`, `ZARC-GOV-003.1`, `ZARC-HOST-010`, `ZARC-STD-008`,
`ZARC-STD-062`, and `ZARC-ADOPT-041` (terminology limb only — see §5).

`test_path_traceability` rose 417/428 → **421/428 (98.4%)**;
`unit_selector_traceability` rose 320/382 → **324/382 (84.8%)**.

`ZARC-HOST-010` is a **hand-back**: implementing broker principal-to-capability
delegation requires `src/`, which is outside the authorised write set.

---

## 4. D-15, D-17, D-18 — premises already discharged by commit `521fdb13`

Three brief premises were measured **false** at `6b8cea80`. Commit
`521fdb13` ("docs(traceability): link ZARC-SEC-002, ADOPT-023, ADP-001, GOV-003
and STD-059 candidates and re-derive the master RTM", 2026-12-20) is an ancestor
of `6b8cea80` (verified with `git merge-base --is-ancestor`, rc=0) and already
discharged them.

- **D-15 / `ZARC-SEC-002`.** The brief states 0 rows in both mappings. Measured:
  **1** source row (`src/engineering/platform/security_events.py`) and **6** test
  rows including five `UNIT_SELECTOR` entries. `coverage.json`'s
  `obligation_candidate_link_coverage = 428/428` is therefore honest, not a
  claim over an unlinked obligation. No gap record was needed and none was
  fabricated.
- **D-17 / `ZARC-ADOPT-023`.** The brief states `lidar`/`LIDAR` appears nowhere
  in `src/`, `simulation/`, `tests/` or `interfaces/`. Measured: it appears in
  `src/engineering/platform/perception_traffic.py` and
  `tests/platform/test_perception_traffic.py`. A positive control in the same
  block (`camera` in `src/`) returned hits, so the absence claim was testable and
  failed. The perception-traffic allocation model and its bound test already
  exist. **No hand-back was required.**
- **D-18.** All three citations were already re-allocated away from the
  topically-unrelated modules: `ZARC-ADP-001` → `prepared_pilot.py` +
  `cr-010-commercial-pilot-direction.json`; `ZARC-GOV-003` →
  `compliance_kits.py` + five jurisdictional kit records; `ZARC-STD-059` →
  `barrier_review.py` + `participation-barrier-review-candidate.json`. Each
  already separates its source-verifiable limb from its `NOT_VERIFIABLE` external
  limb in the `scope` narrative.

Nothing was re-done here, and no existing conclusion was edited.

---

## 5. `ZARC-ADOPT-041` — a documentary pointer with a human limb

`ZARC-ADOPT-041` is the one obligation that now carries a source pointer but no
test path. `docs/standards/terminology.json` is the controlled terminology
register (terms with preferred form and action, acronyms, `review_words`) and
realizes the language-independent terminology identity and glossary limb.

The acceptance criterion reviews selected **Chinese and Korean** glossary and
quickstart translations. No translation artifact, localized quickstart or
translation process record exists in the tree, and a reviewed localized
quickstart preserving technical meaning is an external human act. That limb is
**`NOT_VERIFIABLE` from source** and is recorded as such in the obligation's
`scope` narrative. It is not silently dropped.

---

## 6. D-23 — the Dependabot recurrence guard

`.github/dependencies/studio-mdf-verification-requirements.txt` pins
`asammdf==8.8.35` (line 6) and `canmatrix==1.2` (line 10). Commit `5891fbb5`
reverted `canmatrix` from 1.3.3 because `asammdf` 8.8.35 requires
`canmatrix[arxml,dbc]==1.2` exactly, and the lock is `--require-hashes`, so a
mismatch is fatal rather than advisory.

An `ignore` rule for `canmatrix` was added to the `pip` entry for
`/.github/dependencies`. The file's YAML was re-parsed and validated: 3 updates,
and `ignore` is present on the first entry and **absent** (verified with `has()`-
style membership, not `//`, which cannot distinguish `false` from absent) on the
other two.

This **hardens** the configuration. It does not relax any check: the hash-pinned
lock still fails loudly if the pin is moved by hand, and the ignore only stops
Dependabot from *proposing* a change that is known to break the lock.

No test asserts on `dependabot.yml`'s content. The only `dependabot` hit under
`tests/` is a historical comment at `tests/test_distribution_packaging.py:575`.
A positive control in the same block confirmed the grep was live.

---

## 7. Gates run, and what would catch each claim

| Claim | Gate that would catch it if false |
| --- | --- |
| The 7-file fallback bucket is dissolved | `tests/test_master_rtm.py::test_source_file_pointers_mirror_the_candidate_link_exactly` — mirrors every row's `source_file` against the register and fails on any mismatch |
| Every cited path exists | the same test asserts `(ROOT / path).exists()` for every pointer |
| The generated artifacts match the registers | `python -m engineering evidence master-rtm --check` and `MasterRtmFreshnessTests::test_the_committed_artifacts_match_the_registers` |
| The four bound tests genuinely exercise their obligations | `tests/platform/test_lockstep_configuration.py`, `tests/engineering_services/test_applicability_decision.py`, `tests/platform/test_interoperability.py`, `tests/engineering_services/test_conformance_appeals.py` — 29 tests, all `OK` |
| The register's duplicate-key defect was not triggered | `test_path` token count asserted 676 → 676; `ZARC-TEC-001.1` region retains 4 tokens |
| `dependabot.yml` is valid YAML with the rule on the right entry | re-parsed with `yaml.safe_load`; `ignore` present on entry 1, absent on entries 2 and 3 |
| No human identity was recorded | this record contains no `reviewer`, `review_date`, `approver` or `signer` field |

Census assertions in `tests/test_master_rtm.py` were **updated to the newly
measured values, not removed or narrowed**. Each remains an exact-value
assertion, so any further unexplained drift still fails. The mirroring invariants
above them were untouched.

---

## 8. What this wave did NOT verify

- The four bound test modules were executed, but the *other* obligations' test
  links inherited from earlier waves were not individually re-verified.
- `reconcile_assessment_pins.py` was read but **not executed**; whether it reports
  new staleness for the re-allocated records was not measured.
- No CI run was observed. Nothing here is evidenced by a queued or in-flight run.
- The external limbs — paid pilots, participant review, bilingual review, HIL,
  reference-kit reproduction, receiving-body arrangements — were not performed and
  remain `NOT_VERIFIABLE`.
- §30 baseline state was not touched: `approval.json` remains `PENDING` with
  `signer: null` and `selected_scope: null`, `product_acceptance` remains
  `NOT RUN`, and conformance remains `C0`.
