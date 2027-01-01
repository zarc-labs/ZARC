# ZARC 7.0.0 RC — 20-minute evaluator journey

> **Dated record, not current-state prose.** Written 2027-01-01 against ZARC `97e81434` and
> ZARC-Studio `817971f5`; the demonstration it walks through executed at ZARC
> `3405d0461864b96f803c1029a6dc201d7c90207f`, and its retained evidence sits beside it under
> `docs/verification/demo-run-7.0.0-2027-01-01/`. **Pointer basis, corrected:** the `R:` numbers were
> taken against the run manifest as it stood at `574324bf`; commit `97e81434` then inserted 14 lines
> at line 148 of that file, which moved every `R:` number at or above 148. All `R:` pointers in this
> file were re-derived against the manifest at `57c46c39` (754 lines) by translating each number
> through that commit's own diff map, then checked pointer by pointer against the content it names.
> Interpreter paths of the form `/tmp/zarc-700/…` are **host scratch outside the repository and not
> part of the release** — the venv was CPython 3.14.4 installed with
> `pip install -e . --no-deps --no-build-isolation`. Substitute your own interpreter; every claim
> below that depends on a host path also names the in-tree artifact that carries the measurement.

**Record class: AGENT EXECUTION RECORD.** Not a review, not an approval, not a certification, not
product acceptance, not hardware qualification. Conformance is `C0` throughout.

`R` = `ZARC:docs/verification/demo-run-7.0.0-2027-01-01`.
Interpreter on this host: `/tmp/zarc-700/venv/bin/python` (bare `python` is absent —
`R:run-manifest.json:75`).

## Numbering note, before anything else

The mandate for these pages says **ten** evaluator-journey steps; the brief's ten do not appear in
the tree. The scope matrix numbers **eleven** legs plus an `11b`
(`ZARC:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md:37`), and at `574324bf` section F.3
that heading was corrected to "The eleven demonstration legs of this run" because the two counts
never named the same object: the legs are this record's rows, while the **product** journey the code
declares is **nine** guided steps (`ZARC:src/engineering/simulation/genesis_journey.py:51`) of which
the scenario completes **eight** — it appends `JOURNEY_STEPS[:-1]` on purpose
(`ZARC:src/engineering/simulation/genesis_reference_scenario.py:465`, asserted at
`ZARC:tests/test_genesis_reference_scenario.py:162`).
This script covers **all twelve rows the matrix records (1–11 plus 11b)**, which is the superset of
the brief's ten, and says so rather than silently picking a number. The matrix's step 11b is the
only row whose step did **not** pass — see Leg 11b.

Every command below maps to a step whose recorded verdict is `PASS`
(`R:run-manifest.json:185-747`). One journey row has no passing step and is marked `NOT RUN`.

| Leg | Matrix row | Steps | Verdicts | Wall |
| --- | --- | --- | --- | --- |
| 1 | 1 | `s01-revision`, `s02a-copy` | PASS | 0.11 s |
| 2 | 2 | `s02b`…`s02f` | PASS ×5 | 7.8 s |
| 3 | 3 | `s03a-vehicle`, `s03b-zonal` | PASS | 0.25 s |
| 4 | 4 | `s04-admit-×3`, `s04-refuse` | PASS ×4 | 1.08 s |
| 5 | 5 | `s05-baseline/rerun1/rerun2` | PASS ×3 | 0.49 s |
| 6 | 6 | `s06-signals` | PASS | 0.18 s |
| 7 | 7 | `s07-recording` | PASS | 0.18 s |
| 8 | 8 | `s08-variants` | PASS | 0.23 s |
| 9 | 9 | `s09a`, `s09b`, `s09d`, `s09c` | PASS ×4 | 1.33 s |
| 10 | 10 | `s10a`…`s10e` | PASS ×5 | 1.03 s |
| 11 | 11 | `s11a-bad-commit`, `s11b-tampered` | PASS | 0.30 s |
| 11b | 11b | `s11c-prereq` | **NOT RUN** | 0.09 s |
| 12 | supporting | `s12-oaif-gates`, `s12b-wp13-suite`, `s12c-tooling-surface`, `s13-socketcan` | PASS ×4 | 7.9 s |

Wall-clock totals are the recorded `wall_seconds` sums per leg, not an estimate.

---

## Leg 1 — Obtain the source at an exact revision (matrix row 1)

```sh
git rev-parse HEAD
git ls-files -z | tar --null -cf - -T - | tar -xf - -C "$SCRATCH/srccopy"
```
**Expected:** `3405d0461864b96f803c1029a6dc201d7c90207f` (`R:steps/s01-revision.log`) and exit 0
(`R:run-manifest.json:196-212`). Requirement `ZARC-SUP-016` → `ZRS-ORG-014`
(`ZARC:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md:41`).

**Correct one recorded number here.** The step reason says "tracked paths copied 3706"; that is the
driver's recursive entry count **including directories** (`R:run_demo.py:190-191`,
`(SCRATCH/'srccopy').rglob('*')`). At `3405d046` the true split is **3 423 tracked files + 283
directories = 3 706**. Quote 3 423.

## Leg 2 — Build, install offline, verify the console (matrix row 2)

```sh
$PY -m pip wheel --no-deps --no-build-isolation -w "$DIST" "$SCRATCH/srccopy"
$PY -m venv "$RUNVENV"
$RUNVENV/bin/python -m pip install --no-index --no-deps "$DIST/zarc_engineering-7.0.0-py3-none-any.whl"
$RUNVENV/bin/zarc --version --json
$RUNVENV/bin/zarc list
```
**Expected:** wheel **2 662 835 bytes**, sha256
`f0ead9b1df2639e1be6b757db2f9c668ba327f0373101f405cd9b42c3142ab48` (`R:run-manifest.json:213-223`);
install exit 0 with **no index** (`s02d`); version line verbatim as in the 5-minute script; and
`zarc list` exit 0 printing **140 command lines across 12 domains**
(`R:artifacts/console-list.txt`, counted; `R:run-manifest.json:269-285`).

> **Discrepancy to disclose if an evaluator counts.** `zarc list` prints 140 here. Two guides say
> 139 (`ZARC:docs/guides/installation.md:165`, `ZARC:docs/guides/getting-started.md:14`) and one says
> "the remaining 137 entries" (`ZARC:docs/guides/surface-prerequisites.md:29`). The difference is
> exactly the special case at `ZARC:src/engineering/cli.py:161-162`, which adds `requirements verify`
> on top of `125 executable + 14 aliases = 139`. The docs' census predates this revision.

## Leg 3 — Load a multi-ECU synthetic project (matrix row 3)

```sh
$PY -m engineering.simulation.reference_vehicle_demo > artifacts/reference-vehicle-demo.json
$PY $R/drivers/demo_steps.py /run/media/sharp/white/projects/zarc/ZARC contract-topology \
   $R/artifacts 3405d0461864b96f803c1029a6dc201d7c90207f
```
**Expected:** `s03a` exit 0, `ecu_count 21` / `network_count 5` / `route_count 39` /
`provider_count 1`, with `configuration_check "PASS"` **and** `execution "NOT RUN"`,
`authority "CALLER_PINNED_NOT_AUTHENTICATED"` (`R:artifacts/reference-vehicle-demo.json`).
`s03b-zonal` exit 0 (**stdout is empty** — the evidence is `R:artifacts/oaif-zonal-topology.json`):
`declared_node_count: 6`, `declared_node_ids_match_module: true`,
`contract_bytes_pinned == contract_bytes_vendored == 25288`,
`contract_document_digest: sha256:fb85bfa38c8f057d6b95a34e4d83c5c5fce51e6b0a73412a3dd1698e45f298b6`,
and every node carrying `"deployment_evidence": "declared"`
(`R:artifacts/oaif-zonal-topology.json`).

**Say:** the zonal topology is **declared**, deployment evidence is `declared` on all six nodes, and
the pinned bytes equal the vendored bytes exactly. That is byte identity, not deployment.

## Leg 4 — OAIF 7.0.0 native admission: three admits, one refusal (matrix row 4)

```sh
for d in semantic-library engineering-package module-set; do
  $PY -m engineering oaif native-admit artifacts/$d ; done
$PY -m engineering oaif native-admit $R/artifacts/invalid-declaration.json ; echo "exit=$?"
```
**Expected:** three `"outcome": "ADMIT"` at exit 0
(`R:steps/s04-admit-semantic-library.log`, `…-engineering-package.log`, `…-module-set.log`;
each artifact 238 bytes), then `"outcome": "PARSE_REFUSE"` at exit **1**
(`R:steps/s04-refuse.log`). All four carry
`"scope": "document admission only; no product acceptance"` and name the pinned commit
`1afe750752a7501aa4808703b4e66c90703f5c52`.

## Leg 5 — Determinism across three processes (matrix row 5)

Three `genesis_reference_scenario` invocations; expected stdout line is the evidence path only.
Measured: `all_identical: true`, three × `checks_passed "5/5"`,
`evaluation_verdict "REFERENCE_MODEL_PASS"` (`R:run-manifest.json:2-37`).

**State the dependency honestly:** the `scenario_definition_digest` that makes "pinned parameter
snapshot" mean anything comes from `subsystem_parameters()` at
`ZARC:src/engineering/simulation/genesis_reference_scenario.py:211`, used at line 241. Before the
repair, a baseline and a `+2000`-threshold variant reported the **same** digest
`sha256:bd2fc55572d620088dddc9286489921685a30604a9491100539f757eaa846c20`
(`R:run-manifest.json:166-178`). At `3405d046` that function is **not in the committed tree**
(verified: `git grep subsystem_parameters 3405d046…` → no match); it landed in `58d59e9d`.

## Leg 6 — Signal outputs from the same run (matrix row 6)

```sh
$PY $R/drivers/demo_steps.py /run/media/sharp/white/projects/zarc/ZARC signals $R/artifacts 3405d046…
```
**Expected:** exit 0, **empty stdout**; read the artifacts.
`R:artifacts/signal-outputs-summary.json`:
```json
"discrete_declared_samples": 84,
"clock": {"kind": "logical-step", "step_ms": 100, "ticks": 12},
"time_series_rows": 192,
"native_ecu_execution": "NOT RUN",
"physical_timing": "NOT ASSERTED",
"acceptance": "NOT RUN"
```
plus 7 `discrete_ports` (`cabin/door`, `cabin/temperature`, `central/speed`,
`front-left/distance`, `front-right/distance`, `rear-left/wheel_speed`, `rear-right/wheel_speed`).
CSV headers verbatim:
`port,tick,declared_value,kind` (`R:artifacts/signals-discrete.csv:1`) and
`tick,logical_time_ms,node,port,value,kind` (`R:artifacts/signals-time-series.csv:1`).

**Important for reproducibility:** these three artifact rows were **restated** after the run.
`R:run-manifest.json:120-163` (`record_amendments`) records that the driver originally wrote the
CSVs with CRLF while `.gitattributes` normalises to LF, so the run-time digests described
working-copy bytes a clean checkout would not reproduce. Committed digests are now
`9ec4358a41cb…` (time-series, 6 354 bytes) and `8a36d6a54e75…` (discrete, 3 688 bytes); the row
counts 192 / 84 did not change.

## Leg 7 — Seal a recording, replay it (matrix row 7)

```sh
$PY $R/drivers/demo_steps.py … recording …        # exit 0, empty stdout
python3 -I -m json.tool artifacts/recording-replay.json | head
```
**Expected** (`R:artifacts/recording-replay.json`): `recorded_rows: 192`,
`recording_schema: "zarc.studio-recording/2"`, `replay_matched: 12`, `replay_truncated: false`,
`source_authentication: "NOT VERIFIED"`, `acceptance: "NOT RUN"`, and 12 `cabin/fan` observations
`0,0,0,0,0,0,4000,8000,10000,10000,10000,10000` on ticks 1–12, all
`clock: "LOGICAL_TICK"`, `unit: "raw"`.

> **Do not let an evaluator "catch you out" on digests here.** Two different digests appear for the
> same recording and both are correct: the **file bytes** sha256 is
> `43f463a6b5b363905be2584e95c19d6737892e7ba51b0f5b118d505d5b69a532`
> (`R:run-manifest.json:465-486`; reproduced from disk), while `recording_sha256` is the
> **sealed-content** digest `6e61ae76b91284dff31148568db1a774b4668ecfe6561e9d385170d9e71afeb7`,
> which is `seal["sha256"]` from `R:drivers/demo_steps.py:154`. The leg's own pass condition is
> `seal["sha256"] == replay["recording"]["sha256"]` (`R:drivers/demo_steps.py:165`), not a
> file-bytes comparison.

## Leg 8 — Compare two variants and explain the difference (matrix row 8)

```sh
$PY $R/drivers/demo_steps.py … variants …         # exit 0, empty stdout
```
**Expected** (`R:artifacts/variant-comparison.json`): `baseline_threshold: 26000` →
`revised_threshold: 28000`; `first_divergent_tick: 7`; fan peak `10000` → `8000`;
`definition_digests_differ: true`; `recordings_differ: true`; `CHK-SUB-THERMAL`
`verdict: "PASS"` → `verdict: "FAIL"`
(`thermal_check_revised.observed: monotone_above_threshold false, peak_fan 8000,
fan_at_final_tick 4000`). Verbatim from the artifact's own `explanation`:
"Raising the declared thermal threshold by 2000 engineering units (0.01 degC) delays fan
actuation … it is a behaviour of the ZARC software model under claim class modeled, with
acceptance NOT RUN."

**This is the strongest beat in the journey** — the tool reports a `FAIL` for the model and still
grades its *own comparison leg* `PASS`, because the task was to explain a difference, not to win.
`comparison_alignment` is `NOT ASSERTED`, and the limits block states "declared waveforms; no sensor
physics, no bus arbitration, no fault injection" and "software-model actuation values on lab
PWM/DAC ports; no physical actuation path exists".

## Leg 9 — Export the package and the report (matrix row 9)

```sh
$PY -m engineering exchange demo --out artifacts/h0
$PY -m engineering exchange package --out artifacts/h0-package --created 2027-01-01T00:00:00Z
$PY -m engineering oaif automotive-stack
```
**Expected:** the `s09a` block (`Overall: PASS` **and** `Traceability closure: BLOCKED (acceptance
NOT RUN)`); `s09b` `"artifact_count": 23`, `"package_id": "PKG-H0-62BFAB199E82"`,
`"verdict": "PASS"`; and `s09d` verbatim, from `R:steps/s09d-automotive-stack.log`:
```
architecture: 29 classes over 7 placed components, 5 external dependency row(s), coverage DECLARED_ONLY
  ADMITTED canfd-front-wheel-speed [CAN FD] id=0x310 (standard) payload=8B 5700000000000000
  REFUSED lin-cabin-temperature [LIN] id=0x5 (standard) payload=4B 15000000
verdict: NOT_QUALIFIED, cutover NOT_AUTHORIZED, acceptance NOT RUN
  8 of 8 cited requirement(s) report Evidence NOT RUN
coherence: COHERENT
```
Read `s09d`'s own closing line aloud: "exit 0 = coherent and over-claiming nothing; the stack stays
`NOT_QUALIFIED`, cutover `NOT_AUTHORIZED`, acceptance `NOT RUN`." Note the refusal is specific:
`examples/temperature.yaml.members.temperature.type: 'float32' names no fixed-width OAIF integer
type` — the tool refuses rather than inferring a width. Also `clause OAIF2-069 … enforcement mode
in the pinned record is MANUAL` and three clauses `EXTERNAL`: enforcement mode is reported, not
performed.

## Leg 10 — Re-import, archive, verify, inspect, trace (matrix row 10)

```sh
$PY -m engineering exchange verify-package --package artifacts/h0-package
$PY -m engineering exchange archive-package --package artifacts/h0-package \
    --manifest-sha256 357d0675e3525a6184fad9e34ac38bac8577e282ce008f69391ea272d1bb1112 \
    --out artifacts/h0-archive.bin
$PY -m engineering exchange verify-archive --archive artifacts/h0-archive.bin \
    --archive-sha256 d6b4020c6adb2c3ea17aca8075d0721704019ee565ee95ab1914f6ef21992b4f \
    --manifest-sha256 357d0675e3525a6184fad9e34ac38bac8577e282ce008f69391ea272d1bb1112
$PY -m engineering exchange inspect
$PY -m engineering exchange trace
```
**Expected:** `s10a` `"verdict": "PASS"`, `"conformance_level": "C0"`, 23 artifacts each
`"status": "PASS"`, `"missing_artifacts": []`. `s10b` `"bytes": 58420`, archive sha256
`d6b4020c…992b4f`. `s10c` `"interpretation": "PASS"`, `"restored_bytes": 55216`,
`"restored_file_count": 24`, `"acceptance": "NOT RUN"`, `"independent_review": "NOT RUN"`,
`"semantic_loss": "NOT ASSESSED beyond scoped package verification"`. `s10d` `"verdict": "PASS"`,
`"oracle_match": true`, `"network_attempts": 0`, `"offline": true`, 12 validation checks `PASS`,
`error_count 0`, `warning_count 0`. `s10e` `"closure": "BLOCKED"`, `"acceptance_state": "NOT RUN"`,
`counts`: `requirements 4, traceable 2, unresolved 2`, with named blockers
`APPLICABILITY_UNKNOWN:VER-COMMS-001`, `EVIDENCE_NOT_PASS:EVD-COMMS-001`,
`EVIDENCE_MISSING:VER-DIAG-001`.

> **Two disclosure items in this leg; raise them yourself.**
> 1. **`s10e` is logged `PASS` while its own document says `closure: BLOCKED`**
>    (`R:run-manifest.json:645-649` reason `closure=BLOCKED`; `R:artifacts/traceability.json`).
>    The step measures "the trace ran and reported", not "traceability closed". Never summarise it
>    as a trace pass without the word BLOCKED next to it.
> 2. **`s10d` is labelled "read-only offline inspection" but its artifact reports
>    `"workspace_read_only": false`** (`R:artifacts/workspace-inspection.json:374`), while
>    `R:artifacts/h0/report.md:28` prints the same field as `True` for the *same* H0-01 check.
>    Two evidence files in one run disagree. `offline: true` and `network_attempts: 0` are
>    consistent in both. Use the field name, not the adjective, and quote `known-limitations.md` §3.

## Leg 11 — Benign invalid input, named cause (matrix row 11)

Covered in the 5-minute script (beats 3 and 7): exit **2** with
`Genesis reference scenario refused: a 40-hex source commit is required for traceable evidence`
(`R:steps/s11a-bad-commit.log`) and exit **2** with `error: archive digest or size mismatch`
(`R:steps/s11b-tampered.log`). Both steps recorded `PASS` because the refusal is the contract.

## Leg 11b — Missing-prerequisite feedback: **`NOT RUN`** (matrix row 11b)

**There is no passing step for this row.** `s11c-prereq` carries the verdict `NOT RUN`
(`R:run-manifest.json:684-694`) even though the driver exited 0 and wrote
`R:artifacts/missing-prerequisites.json`, and the scope matrix grades it
`DEMONSTRATED (feedback leg; the capabilities it reports on stay BLOCKED)`
(`ZARC:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md:52`).
Per the rule for these pages, a `NOT RUN` step is **not** turned into a demo instruction.

What you *can* show without claiming a pass is the recorded probe text
(`R:artifacts/missing-prerequisites.json`):
`ModuleNotFoundError: No module named 'torch'`;
`ModuleNotFoundError: No module named 'tkinter'`;
browser probe `"measured": "none found"` with `firefox` present but not in the gate's list;
and `RuntimeError: dedicated virtual interface unavailable` (`required_mtu: 72`, observed `2060`).

**What would be needed to make it a demo instruction:** a host with `torch`, `tkinter` and a
`google-chrome`/`chromium`/`chromium-browser` binary on `PATH`
(`R:run-manifest.json:39-70`), then re-run
`tests/platform/test_inference_evaluation.py`,
`tests/local_exchange/test_studio_recording_gui.py` with `ZARC_STUDIO_GUI_TEST=1`, and
`python -m engineering publication verify-experience-browser <site>`. None of those ran here.
Until they do, the classification is `ENVIRONMENTAL-EXCLUSION` — "not a pass and not a defect"
(`R:run-manifest.json:44, 52, 60, 68`).

## Leg 12 — Supporting legs and guards (matrix section B, plus the SocketCAN extra)

```sh
$PY $R/drivers/demo_steps.py … wp13 …
$PY -m pytest -q tests/test_wp13_export_reimport.py \
     tests/test_genesis_reference_scenario.py tests/local_exchange/test_studio_recording.py
$PY -m engineering quality verify
```
**Expected:** WP13 → `"round_trips": 12`, `"all_bytes_identical": true`,
`"all_identity_preserved": true`, `"all_invalid_refused": true` (5 invalid stimuli), with the
artifact's own disclaimer "This is not conformance to the OAIF specification and not product
acceptance" (`R:artifacts/wp13-export-reimport.json`).
Suite → verbatim `34 passed, 5 subtests passed in 2.09s` (`R:steps/s12b-wp13-suite.log`).
Guards → verbatim (`R:steps/s12c-tooling-surface.log`):
```json
{ "catalog_entries": 148, "catalog_executable": 125, "exclusion_register_entries": 71,
  "guarded_and_catalogued": 125, "guarded_modules": 196, "tooling_modules": 146,
  "tooling_modules_unregistered": 0 }
```
**Serial only:** `pytest -p xdist` is broken on this host (`INTERNALERROR KeyError WorkerController`
while exiting 0), so no parallel number exists — `R:run-manifest.json:76`.

**SocketCAN (`s13-socketcan`, `PASS`, wall 0.075 s).** Reproduce the *order*, not a shortcut:
```sh
unshare -rn --mount bash -c 'ip link add dev vcan-zarc type vcan \
  && ip link set dev vcan-zarc mtu 72 && ip link set up dev vcan-zarc && …exchange()…'
```
Expected verbatim (`R:steps/s13-socketcan.log`):
```json
{"acceptance": "NOT RUN", "observations": [{"fd": false, "payload_hex": "5a415243"}, {"fd": true, "payload_hex": "000102030405060708090a0b"}], "physical_timing": "NOT ASSERTED", "transport": "LINUX_VCAN"}
```
The mtu **must** be set while the link is DOWN: this kernel refuses it on an already-UP vcan with
`RTNETLINK … Device or resource busy` and brings a fresh vcan up at mtu 2060
(`R:run-manifest.json:83-85`). And this leg is a **virtual** vcan in a private namespace with
`physical_timing: NOT ASSERTED` — it is not a CAN qualification. See `known-limitations.md` §1 item S1
for the manifest entry that still calls this capability `NOT RUN`.

---

## Journey-level close

| Axis | Value at this revision | Source |
| --- | --- | --- |
| Steps | 35 recorded, 34 `PASS`, 0 `FAIL`, 1 `NOT RUN` | `R:run-manifest.json:742-747` |
| Conformance | `C0` on every emitted document; no C1–C3 evidence resolves | `R:artifacts/package-verification.json`; `R:artifacts/h0/report.md`; scope matrix line 83 |
| Runtime functionality | `PARTIAL` — synthetic reference-model path only; `native_ecu_execution: NOT RUN` | `paired-release-manifest…json` → `gate_scope_separation`; `R:artifacts/signal-outputs-summary.json` |
| Hardware qualification | `NOT RUN` — no board, no physical CAN, no serial link | `paired-release-manifest…json` → `gate_scope_separation.hardware_qualification` |
| Product acceptance | `NOT RUN` | `R:run-manifest.json:94-99` |
| Independent review | not performed; OAIF's own release record says `not-performed-owner-review-accepted` | `paired-release-manifest…json` → `gate_scope_separation.conformance` |
| Requirement evidence | 382 / 382 ZARC rows and 1 183 / 1 183 master SRS rows still `DRAFT` / `Evidence=NOT RUN` | `ZARC:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md:31-34` |

**Nothing in this journey closes a requirement `Evidence` field, and no row above is a certification,
a safety approval, a hardware qualification or a production-readiness statement.**
