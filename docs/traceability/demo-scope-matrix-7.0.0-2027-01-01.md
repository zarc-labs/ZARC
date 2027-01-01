# Demo scope matrix — ZARC 7.0.0 release candidate, 2027-01-01

| Field | Value |
| --- | --- |
| Record class | **AGENT EXECUTION RECORD** — not a review, not an approval, not a product acceptance |
| ZARC revision measured | `3405d0461864b96f803c1029a6dc201d7c90207f` on `release/7.0.0-rc` (mandate opened at `6d223fed76b197ce4fd7251a01e7f12807973588`; both recorded in the run manifest) |
| Paired revisions | `docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json` |
| Evidence root | `docs/verification/demo-run-7.0.0-2027-01-01/` (`run-manifest.json`, `steps/*.log`, `artifacts/*`) |
| Host | Linux 7.0.0-56-generic, `/tmp/zarc-700/venv/bin/python` (CPython 3.12), no display, no `torch`, no `tkinter`, no Chrome/Chromium |
| Scope | Software-only demonstration of the ZARC side of the estate. No board, no physical bus, no target build. |

## How to read the classification column

Exactly one value per row:

| Value | Meaning in this matrix |
| --- | --- |
| `DEMONSTRATED` | A command was executed on this host at the revision above and its bytes are retained under the evidence root. |
| `VERIFIED-SEPARATELY` | An existing in-tree record or committed suite covers it; this run re-ran a guard around it but did not re-perform the demonstration. |
| `OUTSIDE-FIRST-DEMO` | Real estate capability that the eleven evaluator-journey steps do not ask for; untouched here. |
| `EXPERIMENTAL` | The code path exists but the estate labels it experimental / non-authoritative, so it cannot carry a demo claim. |
| `HARDWARE-DEPENDENT` | Needs silicon, a physical bus or a bench; not reachable by a software-only run. |
| `EXTERNALLY-DEPENDENT` | Needs an artifact authored outside this estate (pinned external input, a hosted site, a second organization). |
| `BLOCKED` | The host lacks a prerequisite, so the capability could not be executed here. Recorded with measured error text. Never a pass. |

**Requirement-state disclosure, applies to every row.** At this revision every row of
`docs/requirements/requirements.csv` is `Status=DRAFT`, `Evidence=NOT RUN` (382 of 382), and
every row of `zarc-master-srs/registers/master.csv` is `Status=DRAFT`, `Evidence=NOT RUN`
(1183 of 1183). `DEMONSTRATED` below therefore means *this run produced retained bytes showing the
feature executes*; it does **not** close a requirement's `Evidence` field and it is **not** a
verification verdict. Closing those fields is the owner's and the independent reviewer's action,
and `docs/architecture/baseline.json` records `formal_approval: PENDING`,
`independent_review: NOT RECORDED`, `product_acceptance: NOT RUN`, `conformance: C0`.
Requirement IDs are unchanged by this record; the ZRS column is read from
`zarc-master-srs/registers/adopted.csv` `Prior_ID`, not invented.

## A. The eleven evaluator-journey steps

| # | Requirement (ZARC → master SRS) | Feature demonstrated | Command / test executed | Retained evidence | Classification |
| --- | --- | --- | --- | --- | --- |
| 1 | `ZARC-SUP-016` → `ZRS-ORG-014` | Source obtained at an exact revision and copied without build residue | `git rev-parse HEAD`; `git ls-files -z \| tar --null -cf - -T -` | `steps/s01-revision.log`, `steps/s02a-copy.log` | `DEMONSTRATED` |
| 2 | `ZARC-R3-AD-04` → `ZRS-DXP-002` | Console entrypoint built, installed offline, and verified; three namespaces stay separate | `pip wheel --no-deps --no-build-isolation`; `venv`; `pip install --no-index`; `zarc --version --json`; `zarc list` | `steps/s02b-wheel.log`…`s02f-list.log`, `artifacts/console-version.json`, `artifacts/console-list.txt` | `DEMONSTRATED` |
| 3 | `ZARC-SYS-014` → `ZRS-CFG-010`, `ZARC-SYS-011` → `ZRS-IFC-015` | Multi-ECU synthetic project load: whole-vehicle fixture plus the pinned OAIF zonal contract (six logical ECUs) | `python -m engineering.simulation.reference_vehicle_demo`; `drivers/demo_steps.py contract-topology` | `artifacts/reference-vehicle-demo.json`, `artifacts/oaif-zonal-topology.json`, `steps/s03a-vehicle.log`, `steps/s03b-zonal.log` | `DEMONSTRATED` |
| 4 | `ZARC-INT-002` → `ZRS-EXO-002`, `ZARC-PRF-003` → `ZRS-PRF-009` | OAIF 7.0.0 declarations inspected through native admission (three kinds), and an invalid one refused with `PARSE_REFUSE`, exit 1 | `python -m engineering oaif native-admit artifacts/{semantic-library,engineering-package,module-set}`; same command on `artifacts/invalid-declaration.json` | `artifacts/admit-*.json`, `steps/s04-admit-*.log`, `steps/s04-refuse.log` | `DEMONSTRATED` |
| 5 | `ZARC-ADOPT-047` → `ZRS-SIM-001`, `ZARC-ENG-013` → `ZRS-SIM-006` | Deterministic synthetic scenario: integer logical clock, 12 ticks × 100 ms, `REFERENCE_MODEL_PASS 5/5` in three separate processes | `python -m engineering.simulation.genesis_reference_scenario --source-commit 3405d046… --out …` (×3) | `artifacts/scenario-{baseline,rerun1,rerun2}.json`, `steps/s05-*.log`, `run-manifest.json → determinism` | `DEMONSTRATED` |
| 6 | `ZARC-ENG-010` → `ZRS-SIM-003` | Time-series and discrete signal outputs from the same run (7 declared waveforms; 192 timed rows, 84 discrete rows) | `drivers/demo_steps.py signals` | `artifacts/signals-time-series.csv`, `artifacts/signals-discrete.csv`, `artifacts/signal-outputs-summary.json`, `steps/s06-signals.log` | `DEMONSTRATED` |
| 7 | `ZARC-PL-023` → `ZRS-BRG-017`, `ZARC-ADOPT-047` → `ZRS-SIM-001` | Sealed recording written and replayed: `zarc.studio-recording/2`, 192 observation rows between the header and the digest seal; replay through the sealed reader returned the selected `cabin/fan` trace for all 12 ticks with a seal digest equal to the recorded one; admitted `FUNCTIONAL_MODEL`/`LOGICAL_TICK`/`FUNCTIONAL_MODEL` mapping; `source_authentication: NOT VERIFIED` | `drivers/demo_steps.py recording` | `artifacts/recording-baseline.jsonl`, `artifacts/recording-replay.json`, `steps/s07-recording.log` | `DEMONSTRATED` |
| 8 | `ZARC-ADOPT-036` → `ZRS-CFG-002` | Two parameter variants compared with the observable difference explained (thermal threshold 26000 → 28000; first divergent tick 7; fan peak 10000 → 8000; `CHK-SUB-THERMAL` PASS → FAIL) | `drivers/demo_steps.py variants` | `artifacts/variant-comparison.json`, `artifacts/recording-{baseline,revised}.jsonl`, `steps/s08-variants.log` | `DEMONSTRATED` |
| 9 | `ZARC-VER-003` → `ZRS-EVI-024`, `ZARC-ENG-001` → `ZRS-TRC-003`, `ZARC-ENG-009` → `ZRS-EVI-009` | Engineering package and report exported with scenario identity, runtime revision, inputs, outputs, requirement ids, results and limitations; source verdict kept separate from any recipient acceptance (`acceptance: NOT RUN`) | `python -m engineering exchange demo --out artifacts/h0`; `exchange package --out artifacts/h0-package`; `oaif automotive-stack` | `artifacts/h0/`, `artifacts/h0-package/`, `artifacts/package-export.json`, `artifacts/automotive-stack.json`, `steps/s09{a,b,d}-*.log` | `DEMONSTRATED` |
| 10 | `ZARC-R3-AD-01` → `ZRS-EXO-003`, `ZARC-SUP-014` → `ZRS-EXO-006` | Re-import and re-execute with deterministic restoration verified offline: package verify, archive under its measured digest, archive verify, read-only inspect, requirement→evidence trace | `exchange verify-package`, `archive-package`, `verify-archive`, `inspect`, `trace` | `artifacts/package-verification.json`, `artifacts/h0-archive.bin`, `artifacts/archive-verification.json`, `artifacts/workspace-inspection.json`, `artifacts/traceability.json`, `steps/s10{a,b,c,d,e}-*.log` | `DEMONSTRATED` |
| 11 | `ZARC-ENG-002` → `ZRS-CHG-001`, `ZARC-CON-004` → `ZRS-IFC-002` | Benign invalid input rejected with named cause: a non-40-hex `--source-commit` (exit 2) and a tampered archive digest (exit 2, `archive digest or size mismatch`) | `genesis_reference_scenario --source-commit deadbeef --summary`; `exchange verify-archive` with a wrong digest | `steps/s11a-bad-commit.log`, `steps/s11b-tampered.log` | `DEMONSTRATED` |
| 11b | `ZARC-ENG-007` → `ZRS-EVI-008` | Missing optional prerequisite reported as absent rather than assumed satisfied (`torch`, `tkinter`, chrome/chromium, and `virtual_interface()` on the default namespace) | `drivers/demo_steps.py prerequisites` | `artifacts/missing-prerequisites.json`, `steps/s11c-prereq.log` | `DEMONSTRATED` (feedback leg; the capabilities it reports on stay `BLOCKED` — see section C) |

## B. Supporting legs and re-measured gates at this tip

| Requirement (ZARC → master SRS) | Feature | Command / test | Retained evidence | Classification |
| --- | --- | --- | --- | --- |
| `ZARC-INT-002` → `ZRS-EXO-002`, `ZARC-SUP-014` → `ZRS-EXO-006` | WP13 canonical export → re-import → re-export over all 12 OAIF examples: bytes identical and identity preserved; 5 invalid stimuli refused, each naming its real rule (duplicate key, non-integer token, array-topped document, noncanonical token, oversized integer) | `drivers/demo_steps.py wp13`; `pytest -q tests/test_wp13_export_reimport.py` (serial) | `artifacts/wp13-export-reimport.json`, `steps/s09c-wp13.log`, `steps/s12b-wp13-suite.log` | `DEMONSTRATED` |
| — (guard, not a requirement claim) | Tooling catalog reachability and release identity guards hold at this tip: `guarded_modules 196`, `tooling_modules_unregistered 0` | `python -m engineering quality verify` | `steps/s12c-tooling-surface.log` | `VERIFIED-SEPARATELY` |
| — | OAIF pinned-byte authority: `PASS: OAIF 7.0.0 at 1afe750752a7501aa4808703b4e66c90703f5c52, 10 verified schemas` | `python -m engineering oaif authority` | `steps/oaif-authority.log`, `run-manifest.json → pinned_oaif_identity` | `DEMONSTRATED` (contract surface only) |
| — | Portable contract corpus: `PASS: 459/459 portable cases; portable contract cases only; no runtime qualification or product acceptance` | `python -m engineering oaif contract` | `steps/oaif-contract.log` | `DEMONSTRATED` (contract surface only) |
| `ZARC-ADOPT-047` → `ZRS-SIM-001` | Determinism measured across three processes: identical `file_sha256`, `evidence_digest`, `transcript_sha256`, `scenario_definition_digest` (`all_identical: true`) | three `genesis_reference_scenario` invocations compared in the manifest | `run-manifest.json → determinism` | `DEMONSTRATED` |
| — | Root-cause defect repaired: the scenario digest carried only subsystem *key names*, so two runs with different laws reported the same "parameter snapshot"; parameter values now enter the digest | `subsystem_parameters()` in `src/engineering/simulation/genesis_reference_scenario.py:211`, used at line 241; `pytest -q tests/test_genesis_reference_scenario.py` (serial) | `steps/s12b-wp13-suite.log`, `run-manifest.json → root_cause_fixes` | `VERIFIED-SEPARATELY` (the committed test recomputes the expectation, so no guard ledger was re-recorded) |

## C. Capabilities the matrix must not imply were demonstrated

| Area | Requirement (ZARC → master SRS) | Why it is not in column A | Evidence / measured text | Classification |
| --- | --- | --- | --- | --- |
| Inference / model evaluation | (no ID closes it here) | `torch` absent, so the suite cannot even be collected | `ModuleNotFoundError: No module named 'torch'` — `tests/platform/test_inference_evaluation.py` | `BLOCKED` |
| Studio desktop GUI recording journey | `ZARC-PL-023` → `ZRS-BRG-017` (GUI part) | `tkinter` absent; the suite is opt-in behind `ZARC_STUDIO_GUI_TEST=1` | `ModuleNotFoundError: No module named 'tkinter'` — `tests/local_exchange/test_studio_recording_gui.py` | `BLOCKED` |
| Published-site experience verification | `ZARC-VER-003` → `ZRS-EVI-024` (publication part) | The gate looks for `google-chrome`, `chromium`, `chromium-browser`; this host has only `/usr/bin/firefox`, which is not in that list | `none found` — `python -m engineering publication verify-experience-browser <site>` | `EXTERNALLY-DEPENDENT` |
| Physical CAN / real ECU execution / timing | `ZARC-VER-005` → `ZRS-SIM-008` | No board, no transceiver, no oscilloscope in a software-only lane. The scenario states `native_ecu_execution: NOT RUN`, `physical_timing: NOT ASSERTED`, claim class `modeled` | `artifacts/scenario-baseline.json` limitation block; `docs/verification/physical-hil-conformance-campaign.md` | `HARDWARE-DEPENDENT` |
| Genesis CLI tools needing externally authored pinned artifacts | `ZARC-R3-CO-01` → `ZRS-IFC-011` | Their inputs must be authored outside this estate; fabricating them locally would not exercise the requirement | `src/engineering/tooling/catalog.py` domain entries; not invoked | `EXTERNALLY-DEPENDENT` |
| Independent recipient acceptance, two-organization exchange | `ZARC-ENG-006` → `ZRS-EVI-007`, `ZARC-EVD-002` → `ZRS-EVI-014` | H1 obligations that require a second party and an acceptance decision this record may not author | register `Scope=H1`, `Gate=H1`; `ZARC-VER-003` acceptance text: "An H0 fixture never satisfies independent or physical evidence obligations." | `OUTSIDE-FIRST-DEMO` |
| Conformance declaration publication | `ZARC-PRF-003` → `ZRS-PRF-009` | Still `conformance: C0`; no C1–C3 evidence identifier resolves | `docs/architecture/baseline.json → maintainer_approval` | `OUTSIDE-FIRST-DEMO` |
| Public support matrix generation | `ZARC-ADOPT-043` → `ZRS-ORG-002` | Generated by other lanes; not exercised here | `docs/traceability/` derived reports | `VERIFIED-SEPARATELY` |
| Studio↔ZARC GUI-side exchange authoring | `ZARC-ENG-001` → `ZRS-TRC-003` | ZARC-side build/result/artifact records and `validate_project` were exercised; the Studio application that authors them is a different repo and was not run | `artifacts/h0/`, `paired-release-manifest-7.0.0-2027-01-01.json` (ZARC-Studio tip dirty) | `OUTSIDE-FIRST-DEMO` |
| Change-impact regression selection | `ZARC-VER-021` → `ZRS-TRC-009`, `ZARC-ENG-008` → `ZRS-TST-002` | `exchange change-impact` runs inside `exchange demo`, but the approved reference set of known impacts is a governance input this lane does not own | `steps/s09a-h0-demo.log` | `EXPERIMENTAL` |

## D. SocketCAN: where the run differs from the mandate's host recipe

| Requirement | Feature | Command | Retained evidence | Classification |
| --- | --- | --- | --- | --- |
| `ZARC-ENG-010` → `ZRS-SIM-003` (transport leg) | Linux SocketCAN CAN-FD classic + FD frames over a dedicated `vcan-zarc` at mtu 72: `transport LINUX_VCAN`, `acceptance NOT RUN`, `physical_timing NOT ASSERTED` | `unshare -rn --mount` then `ip link add dev vcan-zarc type vcan && ip link set dev vcan-zarc mtu 72 && ip link set up dev vcan-zarc` before `communication_socketcan.exchange()` | `artifacts/socketcan-exchange.json`, `steps/s13-socketcan.log` | `DEMONSTRATED` |
| — | The same call on the default namespace refuses: `RuntimeError: dedicated virtual interface unavailable` (required mtu 72 vs 2060) | `virtual_interface()` | `artifacts/missing-prerequisites.json` | `BLOCKED` |
| — | Host finding, measured: kernel 7.0.0-56-generic rejects `ip link set dev vcan-zarc mtu 72` on an already-UP vcan with `RTNETLINK answers: Device or resource busy` (exit 2), and brings a fresh vcan up at mtu 2060. The mtu must be set while the link is DOWN. | — | `run-manifest.json → host_findings` | not a repo defect; recorded so the recipe is reproducible |

## E. What this record does not establish

- No hardware qualification, certification, production deployment, or product acceptance.
- No conformance verdict; the two OAIF gates measure portable contract-surface agreement only, and
  OAIF's own `release.json` records `independentReview: not-performed-owner-review-accepted`.
- No closure of any `Evidence` field. All 382 ZARC rows and all 1183 master SRS rows remain
  `DRAFT` / `NOT RUN` at this revision, and the 7.0.0 RC tips are not published releases
  (see `paired-release-manifest-7.0.0-2027-01-01.json`).
- No guard ledger was re-recorded by this lane, and no ceiling, glob, skip, assertion or review
  register was edited.
