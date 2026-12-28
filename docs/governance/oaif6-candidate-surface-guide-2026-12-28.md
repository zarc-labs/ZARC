# Edition 6 candidate: module surface, distribution split, and what is not run

Recorded 2026-12-28 by the Z-WP15 docs lane at candidate revision `3f922db8` (branch
`feat/e6c-docs-2026-12-28`). Every statement below is either a **read** of a file in this tree at
that revision (marked MEASURED, with `path:line`) or a figure **inherited** from the campaign
records (marked RECORDED). Nothing here was built, imported, executed or tested locally; per the
campaign mandate, gate execution and hosted CI remain the following stage, so no command in this
document has been run by the author of this document.

## Non-claims

This record makes no claim of the following kinds, and a reader should not infer any of them from
it:

- No file described here is reviewed. The every-file register at this tip carries 3,261 rows of
  which 3,259 are `METADATA_ONLY`, with `content_accessed: 2` and `semantic_review_complete: false`
  (RECORDED, `INTEGRATION.md`, cascade commit `3f922db8`). An agent-authored description is
  structure-reading, not a human review, and `Review status NOT_RECORDED` applies to this file too.
- No performance figure, budget verdict or numerical qualification exists in this candidate. The
  Z-WP14 half that landed is a harness and a binder; see "Z-WP14" below.
- No interoperability, transport, native support, hardware observation, release, tag, approval,
  cutover or product acceptance is established by any module listed here. The fail-closed tokens
  stay failing and are quoted where the code states them: `normative_admission NOT_APPROVED`,
  `consumer_cutover NOT_AUTHORIZED`, `release_authorization NOT_GRANTED`, `rights_clearance
  NOT_RECORDED`, `independent_review NOT_RUN`, `upstream_status CONTRACT_REVIEW_CANDIDATE`,
  provider-protocol `acceptance: NOT RUN`, publication `blocked`.
- The version axes are distinct and are not unified anywhere in this document: ZARC software
  `4.0.0` (`pyproject.toml:16`), ZARC requirements baseline `3.0.0` with approval PENDING, OAIF
  specification edition `6.0.0` **candidate**, Edition 6 bundle format `oaif/6.0.0`, the historical
  consumer's interface format `oaif/3.0.0`, canonicalisation profile `oaif-canonical-json/1` at
  profile version `4.0.0`, and studio bridge protocol `1.0.0` with `acceptance NOT RUN`.

## 1. The three-way split: installed, checkout-only, native

`pyproject.toml:125` declares the install include as `include = ["engineering*", "website*"]`,
`:126` declares `exclude = ["runtime*"]`, `:127` disables namespace discovery, and discovery is
rooted at `where = ["src"]`. Three consequences, all measured at `3f922db8`:

| Surface | Tracked paths | In the wheel? | Evidence |
| --- | --- | --- | --- |
| `src/engineering/**` (Python) | yes | **installed** | `pyproject.toml:125` |
| `src/website/**` (Python) | yes | **installed** | `pyproject.toml:125` |
| `src/runtime/core/` (C, CMake, Zephyr) | **387** (MEASURED: `git ls-tree -r --name-only HEAD src/runtime/core/ \| wc -l`) | **NOT installed** | `pyproject.toml:126` excludes `runtime*`; `docs/guides/python-packaging-boundary.md` "Deliberately excluded" |
| repository-root `simulation/` | yes | **NOT installed** | outside `where = ["src"]`; exclusion row in the same guide |
| `docs/`, `interfaces/`, `tests/`, `docker/` | yes | **NOT installed** (docs/tests are excluded; an sdist may carry top-level tests) | same guide, "Deliberately excluded" |

So the runtime core is **real and native but not shipped**: a wheel built from this tree contains
no `src/runtime/core/` byte, and no documentation may imply that installing `zarc-engineering`
provides a C/Zephyr runtime. The 387-path census is the same figure the runtime-authority lane
independently measured (RECORDED, `LEDGER.md` §"Census lane returned"), and it is restated in the
new responsibility-map module's own docstring at
`src/engineering/integration/oaif/edition6_responsibility_map.py:31-33`.

A fourth category the wave makes necessary is **installed-but-checkout-dependent**: a module that
ships inside `engineering.simulation` or `engineering.local_exchange` yet reads repository files
that the wheel does not carry. `src/engineering/simulation/scenario_snapshot.py:91-92` names
`docs/requirements/requirements.csv` as a requirement register, and
`src/engineering/simulation/virtual_lab_surface.py:161-162` cites
`docs/governance/master-task-register.csv`. Both are installed modules whose functions require the
checkout, so `pip install` gives you the import, not the capability. Package membership itself did
not change in this candidate: `git diff --name-only a4e693ab..HEAD` contains **0** `__init__.py`
paths (MEASURED), so every new module falls inside a package the packaging gate already records in
`EXPECTED_PACKAGES` (`tests/test_distribution_packaging.py:61`).

## 2. The fifteen modules this candidate added, and what each one actually does

Fourteen of the fifteen are libraries, not commands. Measured at `3f922db8`, `src/engineering/tooling/catalog.py`
held 145 `Tool(` entries (MEASURED positive control that the grep counts entries) and **0** of them
named any of these fifteen modules (MEASURED per-name grep). The one exception is the Z-WP14 binder,
which arrived guarded-but-unregistered and is registered by this record's companion commit; §2.5
explains the rule that forced the choice. Documenting a `zarc` verb for any of the other fourteen
would create a dead citation, which `tests/test_tooling_catalog_reachability.py:446`
(`DocumentedCommandCurrencyTests`) exists to refuse.

### 2.1 OAIF Edition 6 (`engineering.integration.oaif`) — installed

| module | what the code does | reach |
| --- | --- | --- |
| `edition6_interop_ledger.py` (479 lines) | Reads the committed ledger `docs/governance/oaif6-interop-capability-ledger-2026-12-28.json` (`:63`) plus the pinned Edition 6 corpus, and answers whether ZARC can project a target at all; every refusal names the rule it holds and the missing authority (`InteropRefusal`, `:43`). The target vocabulary and primitive type names are read from `contract/edition6/bundle.schema.json` (`:100`, `:111`), mapping rows from `contract/edition6/mappings.json` (`:122`), so expectations come from the pinned specification and not from ZARC's implementation. Tiers rank `NONE … VIRTUAL_WIRE_EVIDENCE` (`:53`) and a row may not report above what its backing code supports (`:189`). It opens no socket and never converts an unsupported mapping into a nearest match (docstring `:26-29`). | `tests/test_oaif6_interop_ledger.py` |
| `edition6_responsibility_map.py` (358 lines) | States the Edition 6 concept → responsible-component map **as data** with verified anchors. The section list is derived from `contract/edition6/bundle.schema.json#/properties` (`:39-41`, `:248`), so an upstream section ZARC has not assigned shows up in `unassigned_sections()` (`:254`) instead of going missing; `verify_citations()` (`:260`) opens each cited file and checks the line and the symbol; absence is a value (`NONE_EXISTS_*` dispositions, `:47-56`). Records host-side versus target-side separately (`:28-33`). | `tests/test_edition6_responsibility_map.py` |

### 2.2 Studio bridge and project exchange (`engineering.local_exchange`) — installed

| module | what the code does | reach |
| --- | --- | --- |
| `studio_operations.py` (764 lines) | The ZARC-side operation registry for the Studio provider bridge, written against the client at ZARC-Studio `b60e3241d` (`:70`), because `interfaces/schemas/studio-bridge/provider-protocol.json` is a header that enumerates no request, response, event or artifact (docstring `:4-8`). It declares the four axes — operation, terminal result, provider health, frontend display — as disjoint tuples (`:74-84`) and makes `project_display` the only derivation of a display state. Refusal causes stay distinct (`:92-95`), interactive control is refused as a class (`:112-114`), and nothing executes: "No operation in this module executes anything, contacts Studio, or observes a device" (docstring `:44-46`). Companion matrix: `docs/governance/oaif6-studio-operation-matrix-2026-12-28.json`. | `tests/test_studio_operation_matrix.py` |
| `studio_project_exchange.py` (643 lines) | Versioned project/configuration exchange for the virtual lab, scoped virtual-and-synthetic: records carry `deployed: False` / `production_update: False` explicitly rather than omitting the field (`:94-104`, docstring `:26-29`). Four different failure conditions stay four different causes (`:104-106`). `migrate_project` returns forward, reverse and a digest triple and refuses a migration whose inverse does not reproduce the original `document_sha256` (`:424`, `:468`, docstring `:31-35`). Build and result records are identity-bound to project revision, provider profile and toolchain (`:487`, `:525`). | `tests/local_exchange/test_studio_project_exchange.py` |

### 2.3 Measurement, calibration and diagnostics services (`engineering.services`) — installed

Six modules for Z-WP11. Their common law is that evidence classes are enforced by code, not prose:
`src/engineering/services/measurement_evidence.py:24-41` defines the classes
(`unavailable`, `synthetic`, `recorded`, `live`) and the execution modes, and
`admit()` (`:164`) refuses a recorded fixture in a live slot.

| module | what the code does | suite |
| --- | --- | --- |
| `measurement_evidence.py` (212) | Observation identity, provenance and envelope; frontend-shaped fields stay in the `zarc-studio.` camelCase contract read at Studio `b60e3241d` (`:8-11`), ZARC-owned records stay snake_case. `require_not_physical()` (`:178`) refuses target operations. | `tests/engineering_services/test_measurement_evidence.py` |
| `measurement_streams.py` (304) | Declared signal catalog plus an append-only, sequence- and clock-ordered event stream with eight quality states kept explicit (`:28`), bounded at 256 signals / 10,000 events / 64 clock domains (`:39-41`). | `tests/engineering_services/test_measurement_streams.py` |
| `measurement_metrics.py` (216) | Aggregates over typed series using the frontend's statistical method (`:25-27`), returning `null` rather than `0` when no valid sample exists, and reporting the mean and population variance as an **exact rational** pair with any float64 rendering labelled an approximation (docstring `:12-18`). | `tests/engineering_services/test_measurement_metrics.py` |
| `measurement_exchange.py` (216) | Exactly two codecs: canonical JSON and the frontend's eight-column CSV profile with formula-prefix guarding (`:28-31`) and an import that must byte-re-export (`:133`). **MDF is deliberately absent** and the docstring says why (`:14-19`): ZARC has only a loss-declaring export path and the frontend marks legacy MDF `NOT_SUPPORTED`, so no MDF round-trip may be claimed. | `tests/engineering_services/test_measurement_exchange.py` |
| `calibration_datasets.py` (306) | Offline calibration dataset import/export, snapshot/restore, comparison and fidelity; Studio-parity field sets (`:32-40`), INT32 stays integer and out-of-range is refused rather than clamped (docstring `:15-18`), conversion onto the device record shape is an explicit checked step (`to_zarc_record`, `:271`). | `tests/engineering_services/test_calibration_datasets.py` |
| `diagnosis_records.py` (300) | Diagnosis inspection: paged synthetic event history (`DiagnosticHistory`, `:75`), bundle assembly labelled with the **strongest class actually present** (`:229`, `:296`), and offline snapshot checks against a pinned fingerprint. Inspection only: it addresses no target, clears no fault memory, downloads nothing and performs no security access (docstring `:12-15`). | `tests/engineering_services/test_diagnosis_records.py` |

### 2.4 Simulation (`engineering.simulation`) — installed modules, checkout-dependent data

| module | what the code does | suite |
| --- | --- | --- |
| `genesis_journey.py` (417) | The nine-step Studio Genesis journey **contract**, a recorded-fixture replayer, and the guard that a recorded fixture can never fill a live-demonstration slot (`guard_evidence_slot`, `:249`; modes `declared/simulated/recorded/live`, `:62`, `:70-78`). It validates a live transcript's shape and cannot manufacture one (docstring `:22-26`). It is not a third Genesis engine and imports no capture code, process or socket (docstring `:28-33`). | `tests/test_genesis_journey.py` |
| `genesis_topology_identity.py` (469) | Maps the same six nodes across three vocabularies — the vendored contract (blob `83e8a3d5b`, 25,288 bytes, `:47-48`), the Studio architecture (`central` vs `hpc`, `:62-71`) and the ZARC binder — with a claim class per row (`:59`). `apply_attestation` is the only route to `executed` (`:387`) and, absent one, every execution axis stays `unavailable`; `assert_no_physical_actuation` (`:370`) refuses the whole report if any member reaches an actuation surface. | `tests/test_genesis_topology_identity.py` |
| `scenario_snapshot.py` (577) | Scenario draft creation against the pinned `scenario-schema.json` dialect with register-derived requirement citations (`:91-95`), full input-surface digests (`parameter_snapshot`, `:283`) and run-record comparison (`compare_runs`, `:470`). A draft's status is capped at `DEFINED` and an unbound `executed` claim is refused (`:119`, `:384`). Writes no file, spawns no process (docstring `:26-28`). | `tests/test_scenario_snapshot.py` |
| `virtual_lab_surface.py` (653) | A reader over six existing virtual-lab surfaces, producing one claim map with the four non-blendable classes (`:42-47`). `refuse_hardware_claim` (`:515`) scans an outgoing record and raises on hardware/physical-ECU/HIL/production/actuation language; `provider_inventory` (`:477`) keeps ZARC-owned, external open-source and proprietary families separately identified. It adds no second catalogue (docstring `:5-12`). | `tests/test_virtual_lab_surface.py` |

**Consumer of the last two rows:** `simulation/virtual-lab/surface_report.py` (155 lines) is the
referrer that makes the pair reachable from a command (`:33-34` import both as `snap`/`surface`).
It is an argparse script (`:121`) ending in
`raise SystemExit(main())` (`:155`), and it is **a
checkout-only script, not an installed entry point**: it lives under the repository-root
`simulation/` tree, which `pyproject.toml:125` does not include, so an installed `zarc-engineering`
wheel contains neither the script nor a console entry point for it. It is reached as
`python simulation/virtual-lab/surface_report.py [--snapshot SCN-XXX-NNN|--compare A.json B.json|--draft D.json|--out PATH]`
from a source checkout with the repository root importable (`PYTHONPATH=src`). Its own docstring
states the limit — "What it never does: run a scenario, start a provider or emulator, touch a
build, or turn a report into an execution claim" (`:19-22`) — and `tests/test_scenario_snapshot.py:29-35`
loads it **by file path** rather than as a package module, which is the proof that it is not part
of the installed surface.

### 2.5 Tooling (`engineering.tooling.evidence`) — installed module, guarded, registered by this lane

`src/engineering/tooling/evidence/wp14_register_binding.py` (580 lines) is the fail-closed
structural binder for the two Z-WP14 registers
(`docs/governance/oaif6-performance-budget-register-2026-12-28.json`,
`docs/governance/oaif6-numerical-quality-ledger-2026-12-28.json`; `:37-38`). It reads source text
only and answers three questions: do the cited `path:line` anchors still resolve (`check_anchor`,
`:150`), do the summary numbers reproduce from the rows (`:218`, `:394`), and has any row crossed
the ceiling law (`TIER_CEILING`, `:75`; `TIER_FORBIDDEN_THIS_WAVE = ("LIMIT_BOUND", "MEASURED",
"QUALIFIED")`, `:76`). An empty finding list means "the register still describes this checkout",
never "the obligation is met" (docstring `:20-22`).

Unlike most of its directory it arrived with a real `if __name__ == "__main__":` guard
(`:579-580`) and **no catalog entry**, which is not a state this tree allows: a module directly
under `src/engineering/tooling/<domain>/` is command-shaped and must carry an entry
(`src/engineering/tooling/quality/check_tooling_surface.py:246-249`), and
`tests/test_tooling_layout.py:22-31` compares that glob against the catalog with exactly one named
helper exempt, so the exclusion register cannot cover it either. Measured at `3f922db8`, of the 141
modules at that depth, `wp14_register_binding` was the **only** one with no catalog stem (positive
control: the same comparison over `src/engineering/pipeline/` yields only
`generate_implementation_register`, which the test exempts by name at `:30`). This lane registered it
as `zarc evidence wp14-register-binding` (`src/engineering/tooling/catalog.py:185-187`) rather than
weakening either gate; the flag says only that the guard is real. The binder writes no file —
MEASURED: zero `open(` calls in the module — so its output-policy footprint is stdout only, and
`main` exits non-zero unless the verdict is `CONSISTENT_WITH_CHECKOUT` (`:561-577`).

Its report keeps the fail-closed fields failing —
`measurement: NOT RUN`, `budget_verdict: NOT ASSESSED`, `independent_review: NOT RUN`,
`review_status: NOT_RECORDED`, `acceptance: NOT RUN`, and
`performed: {... "sources_executed": 0, "benchmarks_run": 0, "figures_produced": 0}` (`:540-549`).
Its suite is `tests/test_wp14_register_binding.py`, which imports it as a module (`:43`).

## 3. Z-WP14: the harness exists, the measurement does not

What is true of the performance and numerical work at `3f922db8`, and what a document may say:

- Two registers exist: 28 rows, tier census `ABSENT 8 / HARNESS_BUILT 14 / HARNESS_HOSTED 6`,
  `rows_with_a_budget_instance: 0`, `LIMIT_BOUND/MEASURED/QUALIFIED` all 0 (RECORDED, read out of
  `docs/governance/oaif6-performance-budget-register-2026-12-28.json` `summary` at this tip).
- No budget instance exists, therefore no performance verdict of any kind is expressible in this
  repository today (same file, `what_this_register_does_not_claim`).
- `HARNESS_HOSTED` means a hosted command names the test; it never means a limit was compared, met
  or approved (same file, `tier_vocabulary`, and `tier_ceiling_law`).
- The determinism claim in `simulation/providers/lockstep/reference_host_benchmark.py` is now
  falsifiable rather than prose: the record derives `determinism` from distinct digests, a
  single-repeat run is marked not evidence-bearing, and `execution`/`acceptance` stay `NOT RUN`
  (RECORDED, `INTEGRATION.md` §"`perf` (Z-WP14)", commits `b1fcdc7f`/`84a741ce`).
- Nothing in the candidate has been run: "no benchmark, campaign, compile, build or measurement was
  executed by the lane that wrote this file" (quoted from the register's own non-claims).

Consequently a correct sentence is: *the harness and the binder exist, the registers describe them,
and the measurement is NOT RUN pending hosted CI.* An incorrect sentence is any that quotes a
figure, a pass, a budget verdict or a qualification for this candidate. Historical developer-host
figures in earlier track reports (`docs/governance/prog-b/b04-track-report.md`,
`docs/governance/prog-e/e07-reference-host-qualification.md`) are dated records of their own hosts
and revisions, are already labelled `NOT RUN` on the axes they could not reach, and are not this
candidate's evidence; they are left as authored.

## 4. Documented commands that are dead, and the one that is not

The campaign's residue list named four citation sites. Measured at `3f922db8`:

| citation | site | verdict | evidence |
| --- | --- | --- | --- |
| `python -m engineering architecture zonal-deployment-record --write/--check` | `docs/architecture/zonal/README.md:3-4` | **LIVE — not a defect** | `src/engineering/tooling/catalog.py:263` maps `("architecture","zonal-deployment-record") → export_zonal_deployment`; the module is tracked; `tests/test_tooling_catalog_reachability.py:652-656` dispatches the verb through `cli.main` |
| `verification oaif200-cross-repo-inventory` (`--check`, `--write`) + its `generated_by` path | `docs/governance/oaif-200-cross-repo-inventory-2026-12-19.json:47,189` | **DEAD, already on record** | `docs/governance/retired-tooling-citations.json` entries for the verb and for `src/engineering/tooling/verification/oaif200_cross_repo_inventory.py`, retired at `e93bdceb`; the module is absent from `git ls-files` |
| `verification oaif-format-tokens` | `docs/governance/oaif-upstream-dialect-claim-2026-12-23.json:64` | **DEAD, already on record** | same register, verb entry and path entry for `src/engineering/tooling/verification/oaif_format_tokens.py`, retired at `e93bdceb`; module absent from the tree |
| `oaif6-reference-corpus-census` neighbour | — | **SUPERSEDED NAME, live successor** | the register's `engineering.tooling.oaif5_corpus_census` entry points at `engineering.tooling.verification.oaif6_corpus_census`, which is tracked |

The two dead governance records are **not** edited here, for two reasons. They are derived
inventories whose own text says "Generated; not hand-edited"
(`docs/governance/oaif-200-cross-repo-inventory-2026-12-19.json:188`), and the currency gate matches
an entry's `found_in` set against the files that still carry the citation
(`tests/test_tooling_catalog_reachability.py:543-548`), so deleting a citation from a record without
retiring the register entry turns a passing gate red. The disposition is recorded, the bytes stay.

### Hosted steps that exist as tools but have no hosted invocation

`export-zonal-deployment`, `oaif200-token-census` and `oaif200-reference-sweep` are **tools that
exist**, not missing implementations: `src/engineering/tooling/architecture/export_zonal_deployment.py`,
`src/engineering/tooling/verification/oaif200_token_census.py` and
`src/engineering/tooling/verification/oaif200_reference_sweep.py` are all tracked (MEASURED:
`git ls-files --error-unmatch`), and the latter two are catalogued
(`src/engineering/tooling/catalog.py:105`, `:109`). What they lack is a workflow step: grepping
`export_zonal_deployment`, `zonal-deployment-record`, `oaif200_token_census`, `oaif200-token-census`,
`oaif200_reference_sweep` and `oaif200-reference-sweep` over `.github/` returns **0 files for every
form** (MEASURED; positive control on the same instrument: `review_register` matches
`.github/workflows/verify-architecture.yml`, and `python -m engineering` appears 18 times across
`.github/workflows/`). This is a "no hosted invocation" finding, not a "tool missing" finding, and
adding the step is a `.github/**` change that lanes are barred from making: it is **reported to the
orchestrator** as WP16 work, with the caveat that any workflow edit obliges an
`automation_surface_pins --write` re-pin in the same commit set (`LEDGER.md` §"Workflow-surface
couplings").

## 5. The historical consumer, restated without smoothing it

`docs/oaif-consumption.md` distinguishes the two consumers and was already corrected on
2026-12-28 for the edition-scope attribution. One more axis needs stating in words rather than in a
table, because the campaign brief itself carried it wrong: the historical `oaif/3.0.0`-format
consumer's **pin is the same `154a75858` revision as the Edition 6 candidate**, not the older
`8db91c4f0`. MEASURED at `3f922db8`,
`src/engineering/integration/oaif/authority.json` records `source_commit
154a7585881b06a0e45547a9b7536eec277e62d3`, `source_tree 6b3383249af01d112cf28739d8de2ceb5b4786de`,
`release 6.0.0`, `format oaif/3.0.0`, `profile oaif-canonical-json/1` at `profile_version 4.0.0`,
`status CANDIDATE_INTEGRATION`. The authority lane independently measured that the string
`8db91c4f` occurs 0 times in `authority.json` and survives in only two prose sentences
(`docs/governance/oaif6-authority-reconciliation-2026-12-28.json:30`; the prose site is
`src/engineering/integration/oaif/__init__.py:14-15`, which uses the 9-hex form and describes it as
the earlier re-key point, not as a live pin). Reading: the two consumers differ by **code path and
scope**, not by upstream revision — `engineering.integration.oaif.edition6_candidate` for the
candidate, and the offline contract consumer for the historical surface, both against the same
pinned bytes. No version axis is unified by this statement, and neither consumer is a cutover.
