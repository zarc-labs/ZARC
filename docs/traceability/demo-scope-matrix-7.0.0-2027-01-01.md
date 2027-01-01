# Demo scope matrix — ZARC 7.0.0 release candidate, 2027-01-01

| Field | Value |
| --- | --- |
| Record class | **AGENT EXECUTION RECORD** — not a review, not an approval, not a product acceptance |
| ZARC revision measured | `3405d0461864b96f803c1029a6dc201d7c90207f` on `release/7.0.0-rc` (mandate opened at `6d223fed76b197ce4fd7251a01e7f12807973588`; both recorded in the run manifest) |
| Paired revisions | `docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json` |
| Evidence root | `docs/verification/demo-run-7.0.0-2027-01-01/` (`run-manifest.json`, `steps/*.log`, `artifacts/*`) |
| Host | Linux 7.0.0-56-generic, one interpreter throughout: `/tmp/zarc-700/venv/bin/python`, CPython 3.14.4 (first published here as "CPython 3.12"; see §F.1), no display, no `torch`, no `tkinter`, no Chrome/Chromium |
| Scope | Software-only demonstration of the ZARC side of the estate. No board, no physical bus, no target build. |

## How to read the classification column

Exactly one value per row:

| Value | Meaning in this matrix |
| --- | --- |
| `DEMONSTRATED` | A command was executed on this host at the revision above and its bytes are retained under the evidence root. |
| `VERIFIED-SEPARATELY` | An existing in-tree record or committed suite covers it; this run re-ran a guard around it but did not re-perform the demonstration. |
| `OUTSIDE-FIRST-DEMO` | Real estate capability that the eleven demonstration legs in section A do not ask for; untouched here. |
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

## A. The eleven demonstration legs of this run

Numbered 1–11, with `11b` a feedback leg inside number 11. These are this record's legs, not the
product's evaluator journey, which the code declares as nine guided steps and this run completed
eight of — see §F.3.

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
| 10 | `ZARC-R3-AD-01` → `ZRS-EXO-003`, `ZARC-SUP-014` → `ZRS-EXO-006` | Re-import and re-execute with deterministic restoration verified offline: package verify, archive under its measured digest, archive verify, read-only inspect (run against the writable fixture workspace, not the row-9 read-only copy — see §F.2), requirement→evidence trace | `exchange verify-package`, `archive-package`, `verify-archive`, `inspect`, `trace` | `artifacts/package-verification.json`, `artifacts/h0-archive.bin`, `artifacts/archive-verification.json`, `artifacts/workspace-inspection.json`, `artifacts/traceability.json`, `steps/s10{a,b,c,d,e}-*.log` | `DEMONSTRATED` |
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

## F. Corrections and clarifications, dated 2027-01-01

Provenance: `DELEGATED_AGENT_REMEDIATION_2027-01-01`. A documentation-versus-evidence sweep on
2027-01-01 opened four questions against this record and the bytes under the evidence root. Nothing
below rewrites a measurement: each value that stands is named with the file and line that produced
it, the sweep claims the tree did not support are stated as unsupported, and prose changed only where
this record or the reading of one was misleading. No retained measurement JSON was edited.

### F.1 Interpreter — the Host line was wrong; one interpreter, CPython 3.14.4, ran everything

- First published here: `/tmp/zarc-700/venv/bin/python` "(CPython 3.12)". That is the figure this
  section corrects.
- The run's own bytes disagreed with it from the start: `run-manifest.json:80-81` records
  `"python": "/tmp/zarc-700/venv/bin/python"` with `"python_version": "3.14.4"`, and
  `artifacts/h0/report.md:15` prints `Python: 3.14.4` because
  `artifacts/h0/execution-record.json` carries `"python":"3.14.4"`.
- Measured on this host 2027-01-01: `/tmp/zarc-700/venv/bin/python -V` → `Python 3.14.4`;
  `/tmp/zarc-700/venv/pyvenv.cfg` → `version = 3.14.4`, `executable = /usr/bin/python3.14`. The host
  has no 3.12 binary at all — `/usr/bin` carries `python3` and `python3.14` only. The isolated install
  lane's environment is the same interpreter: `/tmp/zarc-700-lane-c/venv/pyvenv.cfg` records it was
  created by `/tmp/zarc-700/venv/bin/python -m venv`.
- Which interpreter each surface used, read from the retained invocations rather than inferred: of the
  37 logs under `steps/`, 31 open with `$ /tmp/zarc-700/venv/bin/python` — including the suite step
  (`steps/s12b-wp13-suite.log`), so the demonstration steps and the pytest suite ran on the same
  3.14.4 venv and there is no split to report. Three open on the isolated install lane
  (`/tmp/zarc-700-lane-c/venv/bin/…`), an environment that same interpreter created, and three invoke
  `git`, `tar` or `unshare` without a Python binary. No 3.12 invocation appears in any retained log.
  The bare `python` in the three prerequisite probes and in the SocketCAN recipe resolves through
  `/tmp/zarc-700/pyshim/python`, a symlink to `/usr/bin/python3`, also 3.14.4
  (`run-manifest.json:75`).
- **Verdict: 3.14.4 stands and the matrix line was the error.** The likely origin of "3.12" is the
  CI-pinned interpreter this lane did not run on, documented at
  `docs/guides/installation.md:91` and `docs/guides/surface-prerequisites.md:20`.

### F.2 The two read-only readings measure different roots — both values stand

- `artifacts/h0/report.md:28` prints `Workspace filesystem read-only | True`. The line is rendered, not
  authored: `src/engineering/local_exchange/report.py:93` prints
  `h0_01.get('workspace_read_only')`, whose input is `artifacts/h0/execution-record.json`
  (`cases.H0-01.workspace_read_only: true`). That document was measured against a **per-file read-only
  copy the demo made for this case**: `src/engineering/local_exchange/cli.py:221` calls
  `make_read_only_copy(workspace_root, out_dir / "workspace-readonly")` before
  `_prepare(readonly_root, …)`, which inspects it at `src/engineering/local_exchange/cli.py:52`. The
  copy is retained at `artifacts/h0/workspace-readonly/`.
- `artifacts/workspace-inspection.json:374` prints `false`. Its producing step is `s10d-inspect`,
  recorded command `/tmp/zarc-700/venv/bin/python -m engineering exchange inspect` with no
  `--workspace` (`run-manifest.json:612`), so it read `DEFAULT_WORKSPACE` — the writable fixture
  checkout `tests/fixtures/local-engineering/supplier-workspace`
  (`src/engineering/local_exchange/cli.py:27`, used at `:85`, defaulted at `:305`).
- The predicate is a file mode, not a mount: `src/engineering/local_exchange/input_inspection.py:155`
  is true only when every snapshotted regular file lacks the owner-write bit, which is set per entry at
  `src/engineering/local_exchange/model.py:254` and stripped by
  `src/engineering/local_exchange/cases.py:51`.
- Reproduced 2027-01-01 with the committed code and both roots: the default fixture workspace reports
  `workspace_read_only: false` with `file_count: 11`; the retained
  `artifacts/h0/workspace-readonly` tree reports `workspace_read_only: true` with `file_count: 11` and
  `oracle_match: true`. Same eleven documents, different permission state.
- **Verdict: not a contradiction, and neither value is wrong.** The report sentence claims what its
  name says — that the workspace the H0-01 case inspected had no writable file — and that workspace
  was the sandboxed copy. The inspection artifact claims the same predicate about the fixture tree it
  was pointed at. Neither measurement changed: `artifacts/h0/execution-record.json` and
  `artifacts/workspace-inspection.json` keep their bytes, and this section — plus a dated note under the
  H0-01 table in `artifacts/h0/report.md` — is the reading.
- That note has a consequence worth naming: it changes the bytes of a rendered artifact, so the digest
  row `run-manifest.json:483` pinned for step `s09a-h0-demo` (2871 bytes, `660b87ac…`) lags the committed
  blob (4056 bytes, `5e8bfa3c…`). The row already lagged before this section — commit `0de83602` added the
  report's `Commit pin:` header, giving 3135 bytes / `6b8dda1f…` — and recomputing every pinned artifact row under
  `artifacts` at this tip (30 rows, plus the four digest-bearing rows of the two
  `record_amendments` entries) finds this one blob disagreeing; the other absolute-path row, the lane-C wheel at
  `run-manifest.json:193`, still hashes to its pinned `f0ead9b1…`. Restating a pinned row belongs to the
  `record_amendments` mechanism at `run-manifest.json:120`, whose precedent records both the new digest
  and the superseded one, so it is named here rather than made here, and no manifest or measurement JSON
  was touched by this section.

### F.3 Journey step count — "eleven" named this run's legs, and the product journey is nine declared / eight completed

- The sweep read "eleven" against a journey of ten. The tree supports neither reading as one journey.
- The only journey constant in the product is `src/engineering/simulation/genesis_journey.py:51`,
  whose comment at `:50` states "The nine guided steps", and
  `src/engineering/simulation/genesis_reference_scenario.py:13` repeats "the nine steps"; the same
  nine are transcribed at `tests/test_genesis_journey.py:46`.
- Completed steps are deliberately one fewer: the scenario appends only
  `JOURNEY_STEPS[:-1]` (`src/engineering/simulation/genesis_reference_scenario.py:465`), asserted at
  `tests/test_genesis_reference_scenario.py:162`, and the retained
  `artifacts/scenario-baseline.json`, `artifacts/scenario-rerun1.json` and
  `artifacts/scenario-rerun2.json` each record a `journey.completed_steps` list of eight entries.
- The eleven the matrix counted are its own section-A rows: numbered 1–11 with `11b` a feedback leg.
  The heading and the `OUTSIDE-FIRST-DEMO` definition said "evaluator-journey steps" for them, which
  collides with the product term, so both now read "demonstration legs". No count of this run's
  evidence changed.
- **Verdict: nine declared, eight completed for the product journey; eleven legs for this record.**
  Nothing in the tree states a ten-step journey.

### F.4 Command census — the dated 139/137 figures stand, and 140 is this tip's count

- Re-measured 2027-01-01 from the repo root, two ways that agree:
  `PATH=/tmp/zarc-700/pyshim:$PATH /tmp/zarc-700/venv/bin/zarc list` and, from the checkout,
  `PYTHONPATH=src … -m engineering list` — each prints 152 lines, of which 140 are command entries
  under 12 `Usage:` domain headers. The installed console script in that venv reports
  `zarc-engineering 6.0.1`, so this is a count of the dispatcher's listing, not a fresh clean-room
  install on a new host. `engineering.cli:main` is the console entry point (`pyproject.toml:73`);
  `engineering.local_exchange` has no `list` subcommand, so the suggested
  `-m engineering.local_exchange list` form refuses with argparse exit 2 and prints zero.
  The console-script output is byte-identical to the retained `artifacts/console-list.txt` from step
  `s02f-list`, so 140 was also the count at the revision this run executed against.
- The original figures are not restated: **139 commands across 12 domains, and 137 = 139 − 2, are dated
  measurements of 2026-12-31** on Windows 11 AMD64 / CPython 3.14.10 from base revision `8d338adcf7f5`
  (`docs/verification/clean-install-2026-12-31.json`, keys `host`, `repository`,
  `console_surface.commands_listed_by_installed_zarc_list`), where the wheel reported product `6.0.0`.
- Reconciliation of 148 catalogued rows against the 140 printed, measured at this tip:
  `src/engineering/tooling/catalog.py` declares 148 `TOOLS` rows, of which 23 carry
  `executable=False` — library or report helpers with no `if __name__ == "__main__":` guard, which the
  dispatcher must refuse rather than list — leaving 125. `src/engineering/cli.py:157-163` then adds the
  14 names in `catalog.ALIASES` (architecture 6, publication 3, dependencies 1, evidence 1, quality 1,
  simulation 1, studio 1) and one hardcoded `requirements verify`, giving 140.
- The single row that moved since 2026-12-31 is `oaif native-admit`, added by commit `ad5b74c9` on
  2027-01-01, which is why the `oaif` domain reads 8 where the dated census recorded 7. Every other
  domain matches the dated per-domain counts.
- **Verdict: 140 at this tip on Linux x86-64 / CPython 3.14.4; 139 stands for 2026-12-31 on the host it
  names.** The per-command outcome census (which of them complete from an installed wheel outside a
  checkout) was **not** re-run here, so the "2 of 139" result and the derived 137 remain the only
  measured outcome figures, and `docs/guides/installation.md` now says so.

