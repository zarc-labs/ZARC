# ZARC Virtual Hardware Lab — physical-hardware replacement review


Commit pin: 20b5066efbbb26d78b63c06a6bb1343b247276dd
| Field | Value |
| --- | --- |
| Review date | 2026-12-09 |
| Reviewed revision | `1ae01da926cf06b2e57e05837ef557edaaed5379` (`main`) |
| Reviewed scope | `simulation/**`, `src/engineering/simulation/**`, `src/runtime/core/**`, `src/engineering/tooling/simulation/trace_vhl_verification.py`, `src/engineering/tooling/evidence/collect_vhl_evidence.py`, `.github/workflows/verify-renode.yml`, `.github/workflows/verify-vhl-target-boot.yml` |
| Requirements baseline | SRS 5.0.0 terminology revision, 380 requirements + 46 clauses |
| Method | Static read of every execution entry point and oracle, local re-execution of the host test set, inspection of the authoritative P01 gate and CI history. No claim below is taken from a status document; every claim cites code. |
| Review class | Internal engineering self-review. Independent review NOT performed (ZARC-VER-022). |

## 1. Verdict

The Virtual Hardware Lab is a real firmware-in-the-loop environment for a narrow, deep slice of the vehicle and a broad, shallow model layer for everything else.

1. **Native execution is genuine.** Real Zephyr and Buildroot Linux images are compiled from this repository and booted inside Renode 1.17.1 and QEMU, with observations read back from actual guest UART output and rejected unless they match independently declared expectations. `simulation/renode/lab.py:284-296`, `simulation/virtual-lab/target-boot/session.py:169-196`, `simulation/renode/verify_p01_hpc.py:7-23`.
2. **It is not a physical-hardware replacement today, and its own inventory says so.** `deployment/binary-manifest.json` is `"status": "NOT POPULATED"` with `"artifacts": []`; `inventory/ecu-instances.json` records every ECU as `"firmware_artifact": "NOT BUILT"`, `"binary_identity": "NOT VERIFIED"`; `inventory/capabilities.json` records `established: 0` including CAP-003 (binary equivalence) as NOT ESTABLISHED. The README's "executes the same target software binaries … replaces physical hardware" is therefore an aspirational principle, not a current capability. `simulation/virtual-lab/deployment/binary-manifest.json:4`, `simulation/virtual-lab/inventory/ecu-instances.json:12`
3. **There is no real-time behaviour anywhere in the lab.** Every clock in the system is either a logical grant counter or an emulated guest clock. The QEMU board runner does pass `-icount shift=3,align=off,sleep=off` and `-rtc clock=vm` whenever `CONFIG_QEMU_ICOUNT` is set (`cmake/emu/qemu.cmake`), which ties guest time to executed instructions instead of to the host — the opposite of a real-time mode; the native R5 session now turns it off explicitly (`simulation/virtual-lab/target-boot/firmware/r5-host-clock.conf`). Nothing uses `-rtc base=clock` or `-realtime`; no Renode platform declares a real-time source; no process is pinned or scheduled `SCHED_FIFO`. See §4.
4. **"Live" exists as a transport, not as a monitoring capability.** A genuine HTTP/SSE stream tails a growing native UART file during a real Renode run `simulation/vehicle/run-native.sh:10-31`, but the stream is gated on matching a pre-scripted expected value, so it cannot carry a surprise `src/engineering/simulation/telemetry.py:106-109`, and the 3-D twin viewer structurally refuses live scenes `src/engineering/simulation/twin_viewer.py:34-35`.
5. **Three integrity defects introduced with the P01 prototype batch are live on `main` and are not yet caught by CI** (§6). They must be corrected before any further realization percentage is quoted.
6. **The five-node native gate has no passing evidence at this revision.** The most recent `verify-renode.yml` runs on `main` both fail at "Build actual ARM64 Linux HPC application" (runs 48284743350, 48281006527); the `p01-hpc` job that produces `build/p01-hpc-evidence` never runs, so `p01_gate.py` has nothing to assess.

**Distance to "exact replacement":** the native path is close for one MCU family, four-to-five nodes, CAN FD/Ethernet inside one emulator, and binary-identity evidence. The replacement claim additionally needs real-time coupling, native multi-bus topology, production per-ECU firmware, and hardware-correlated electrical behaviour — none of which exists yet. §7 gives the staged plan; §8 states the boundary that no virtual work can cross.

## 2. What actually runs today

Two independent stacks coexist. They must not be reported as one number.

### 2.1 Native firmware-in-the-loop (executes real target binaries)

| Capability | Mechanism | Nodes | Retained test evidence | Self-declared boundary |
| --- | --- | --- | --- | --- |
| Single Cortex-M7 P01 controller, runtime + pin mapping | Renode 1.17.1, `nucleo_h743zi.repl` + upstream `stm32h743.repl` | 1 | `build/p01-evidence/`, `build/p01-results/robot_output.xml` | `"scope": "SIL development only"` `simulation/renode/lab.py:128` |
| Four ECUs on independent CAN FD segments, thermal closed loop over ADC/PWM | Renode `p01-network.robot` | 4 | `build/p01-network-evidence/`, `build/p01-plant-evidence/` | gate `blockers[]` `simulation/virtual-lab/verification/p01_gate.py:39-45` |
| 4 MCU + ARM64 Buildroot Linux HPC exchanging Ethernet telemetry | Renode + `qemu-system-aarch64 -cpu cortex-a53`, TAP bridge, real UDP grant socket to `192.0.2.10:42001` | 5 | `build/p01-hpc-evidence/`, `build/p01-hpc-results/` | `"no firmware replacement"` `simulation/renode/p01_plant.py:2` |
| Peripheral matrix (GPIO, PWM, watchdog, CAN, CAN FD, ADC, Ethernet, flash, I2C, SPI, integrated) | 15 Renode Robot cases with declared test-name inventory | 1–2 each | `build/matrix-evidence/`, `robot_output.xml` | PHY model "provisional LAN8742-style"; I2C declared mock; SPI1 needs custom extension `simulation/renode/peripherals/README.md:59-66` |
| Vehicle bench, 4 ECUs on one emulator CAN hub | `emulation CreateCANHub`, `SetGlobalQuantum 0.000025`, `SetGlobalSerialExecution True` | 4 | `build/vehicle-evidence/`, `live.sse`, `multi-live.sse`, `provenance.json`, GLTF scenes | `runner.py` label; hub is not physical CAN `simulation/vehicle/vehicle.robot:25-31` |
| Isolated role boot probes | `qemu-system-arm -M lm3s6965evb`, `mps2-an386`, `qemu-system-xilinx-aarch64` | 3 | `build/zephyr/zephyr.{elf,bin,hex}`, `uart.log`, `result.json` | `"NATIVE_BOOT_PROBE", "acceptance": "NOT RUN"` `simulation/virtual-lab/target-boot/run.py:94` |
| Concurrent native role sessions with live UART stimulus | QEMU stdin/stdout over `select()` | 3 | per-role `.uart`, `session.json` | `"clock": "LOGICAL_GRANT_ONLY"` `simulation/virtual-lab/target-boot/session.py:208` |
| Native application suites on five QEMU CPU models + `native_sim` | `west twister -T … -p <board>` | n/a | `twister.json`, ELF, `.config`, `handler.log` | returns exit **2** = "subset passed, full scope still open" `simulation/hardware-validation/run.py:102` |
| Native SIL Kit / lockstep co-simulation feasibility | Renode ↔ SIL Kit ↔ QEMU, 50 ms quantum grants | 1 firmware node | `build/runtime-lockstep-evidence/`, `build/runtime-combined-evidence/` | `"qemu_time_domain": "logical guest, not emulator hardware clock"`, `full_completion: False` `simulation/providers/runtime-lockstep/verify_native_runtime.py:83-84` |
| OS profiles (FreeRTOS on MPS2, Linux on `virt-9.2`), 9 peripheral fixtures | QEMU / west | 1 each | per-run JSON | every profile is `"IMPLEMENTED NOT RUN"` `simulation/hardware-validation/catalog.json:95-104` |

### 2.2 Host model layer (Python/C logic, no firmware)

- Vehicle plant physics: `simulation/virtual-lab/models/vehicle-plant/p01_*.py` — thermal, power, endurance, IO, auxiliary, networks, closed loop. Fixed logical `STEP_MS`; no clock. This is the only subtree of `simulation/virtual-lab/models/` that an admitted runner reaches, and it is reached by path (`runpy.run_path` on `p01_thermal.py` in `src/engineering/simulation/p01_demo.py` and `p01_project.py`, `sys.path` insertion in `simulation/virtual-lab/target-boot/vehicle_campaign.py`), not as an imported model layer.
- Sensor/actuator/peripheral models: `models/sensors/*`, `models/actuators/*`, `models/peripherals/*`. **No production importer exists.** They are reached from `models/vehicle-plant/p01_integrated_vehicle.py` (itself referenced only by `simulation/virtual-lab/tests/test_integrated_vehicle.py`) and from four test files: `simulation/virtual-lab/tests/test_sensor_models.py`, `test_actuator_models.py`, `test_integrated_vehicle.py`, `tests/test_vhl_host_models.py`. `models/fault_injection.py` is referenced by nothing at all, and `models/processors/` holds a README only. `simulation/virtual-lab/models/model-scope.json` records this per subtree and `src/engineering/tooling/simulation/verify_model_scope.py` fails if the record and the imports diverge.
- Two different things share the "virtual lab" name. `src/engineering/simulation/virtual_lab.py` (`FunctionalVehicleLab`) is imported by production code — `native_ecu.py`, `native_ecu_live.py`, `native_ecu_renode.py`, `provider_session.py`, `local_exchange/studio_desktop.py` — whereas the kebab-path directory `simulation/virtual-lab/models/` is largely candidate code. Neither is evidence about the other.
- ~120 protocol/diagnostic/twin modules in `src/engineering/simulation/`. Real host sockets back SocketCAN/vcan, ISO-TP, SOME-IP, DDS (CycloneDDS), MQTT (Paho), CoAP, PTY, HTTP/HTTPS/gRPC — all loopback, all host-side. CAN XL, CANopen, J1939, ISOBUS, FlexRay, DoIP, TSN/TAPRIO, gPTP are codecs or logical models, not stacks: `tsn_gate.py:2` — *"Logical time-aware gate model; never configures a network interface"*; `communication_flexray.py:2` — *"not a controller or PHY"*.
- `simulation/virtual-lab/verification/protocol_validation_report.json` is `"scope": "MODEL_ONLY"`, `"native_execution": "NOT RUN"`, `"physical_timing": "NOT ASSERTED"`. Its percentage is a host unit-test count.

## 3. Realization matrix against the VHL's own 12 criteria

`src/engineering/tooling/simulation/vhl_completion_dashboard.py` evaluates the same 12 criteria from the inventory and reports **`"completion": "0/12"`, every item `INCOMPLETE`/`FAIL`** at this revision (e.g. item 1 "0/6 hardware groups established", item 2 "0/6 firmware artifacts built", item 9 "0 timing records, 0 resource records", item 12 "0 CI campaign evidence records"). `simulation/virtual-lab/p01-implementation-status.md:106` claims **6/12 (50%)** and `README.md:41` claims **6/6 infrastructure criteria met**. The dashboard is the defensible number; the two documents are not. Note however that it reads only `simulation/virtual-lab/inventory/**` and `deployment/**`, so it is blind to the native CI evidence described in §2.1 — the real gap is that nobody writes that evidence back into the inventory (remediation R3). The table below reconciles them.

| # | Criterion (README) | Actual state | Blocking evidence |
| --- | --- | --- | --- |
| 1 | Every P01 hardware component has an admitted virtual model | **Not met.** Admission count is zero | `capabilities.json` `established: 0`; gate blocker "Full P01 hardware BOM and virtual model admission not established" |
| 2 | Every selected ECU boots its actual target binary | **Partially met** for 3 QEMU roles + 4 Renode H743 + 1 HPC; not for the 6-ECU production inventory | `ecu-instances.json` `firmware_built: 0` |
| 3 | All selected ZARC components integrated | **Partially met** — runtime core in native images; middleware is host-side | `native_networks.py` "no fallback masquerades as a native run" |
| 4 | All selected networks connected and functional | **Not met** — one emulator CAN hub; no native LIN/FlexRay/CAN XL/TSN | `vehicle_campaign.py:4-7` model-level networks |
| 5 | Sensors/actuators interact through native drivers | **Met only for GPIO/ADC/PWM in the P01 thermal loop**; nothing else | `catalog.json` remaining: DAC, I3C, SENT, PSI5, QSPI/OSPI, DMA/cache |
| 6 | Central HPC communicates with embedded ECUs | **Built, unverified at this revision** — `p01-hpc` CI job fails | runs 48284743350 / 48281006527 |
| 7 | Closed-loop scenarios run without substitution | **Met for the P01 thermal loop** (native ADC/PWM compared to plant), not for the 18 P01 scenarios | `p01_gate.py` EXPECTED inventory |
| 8 | Fault detection and recovery pass | **Not met natively** — all fault injection is Python-model only | `base_sensor.py:34`, `base_actuator.py:32`; no Renode/QEMU fault channel |
| 9 | Virtual timing and resource criteria pass | **Not met** — metrics are guest self-report bounded to `elapsed_ms<=100`; explicitly "not physical WCET" | `p01_metrics.py:2,18-20` |
| 10 | All applicable SRS dispositions traceable | **Broken at this revision** — see §6.1 | `trace_vhl_verification.py` exits 1 |
| 11 | Live monitoring reports actual execution data | **Not met** — live path only passes when output matches the script | `telemetry.py:106-109` |
| 12 | Exact-main CI passes with retained evidence | **Not met** — `main` is red on the native workflow | run 48284743350 |

## 4. Real-time: exact gap list

**Clock inventory (every timing source in the lab):**

| Source | Kind | Proof |
| --- | --- | --- |
| `STEP_MS = 100/1000` plant constants | logical counter | `logical_ms = step*STEP_MS`, `p01_auxiliary.py:99` |
| 50 ms lockstep quantum (`QUANTUM = 50_000_000`) | coordinated virtual time (Renode nanosecond clock + SIL Kit step handler) | `verify_native_runtime.py:10` |
| `k_uptime_get_32()` in P01 firmware | emulated guest kernel uptime | `p01_metrics.py:5` |
| `SetGlobalQuantum "0.000025"` + serial execution | serialized emulator quanta | `vehicle.robot:26-27` |
| `time.perf_counter_ns()` in `host_resources.py` | the **only** genuine wall-clock measurement in the VHL | host-only, "no … physical clock, or target qualification" |
| Robot `timeout=`, `time.monotonic()+8` | host liveness guards | `p01_plant.py:80` |

**What must be added for real-time operation:**

1. **A real-time execution mode for the emulators.** No `-icount shift=none`, `-rtc base=clock`, `-realtime`, `PlatformRequiresRealTime` or `TimeSource` setting exists anywhere in the repository. Add a `--realtime` profile that pins guest time to host time and records the achieved ratio plus drift per run.
2. **Host determinism controls.** No `taskset`, `chrt`, or `SCHED_FIFO` usage. Add CPU isolation, fixed governor, disabled frequency scaling, and record the kernel/CPU/host-uptime identity in the evidence manifest so a run is re-qualifiable.
3. **Wire-level ingress/egress timestamping.** Required by `ZARC-RT-011` ("first start bit at instrumented receiver ingress"). Today CAN FD frames are matched inside a Renode hub with no timestamps. Emit per-frame host and guest timestamps with declared uncertainty.
4. **Deadline and jitter measurement.** `ZARC-RT-008/010/024` need monotonic-clock releases, 24 h observation, zero misses, jitter with uncertainty. There is no deadline-miss detector fed from real time; `synchronized_campaign.py:106` reports timestamps as `"MATCH"`/`"DIFFERENT"` rather than measuring them, and `lockstep_native_campaign.py:116` comments `time.sleep(2) … not a timing oracle`.
5. **WCET / longest-execution instrumentation.** `ZARC-RT-009` requires interference analysis across interrupts, DMA, caches, buses and flash and states that "observed maxima are not WCET proof". No WCET tool, trace analyzer, or cycle-accurate counter export exists. `elapsed_cycles` is self-reported and unvalidated.
6. **Timestamp-exact replay.** Replays today compare ordering only: `"logical_sequence"` framing, `"exact_timing_replay": "NOT ASSERTED"` `simulation/renode/twin.py:42`, `replay.py:47` "Logical sequence, not time." Add a time-normalised trace format and a tolerance model with declared measurement uncertainty.
7. **Native timing-authority bridge between Renode and QEMU.** The HPC guest and the MCU guests currently share a UDP grant protocol, not a clock. A single time authority (SIL Kit or a shared quantum barrier across both emulators) is a prerequisite for any real-time claim about the 5-node system.

## 5. Live: exact gap list

1. **The live path is an equality check against a script.** `telemetry.py:106-109` raises `"native observation differs from expected result"` unless button/duty equal the variant constants; `multi_telemetry.py` does the same through `parse_capture`. A live stream that dies on unexpected data is a regression test, not monitoring. Required: separate the *observation* channel (unfiltered, quality-tagged) from the *expectation* channel (a check that consumes observations and records deviations without severing the stream).
2. **The twin viewer cannot display live state.** `twin_viewer.py:34-35` admits only `FUNCTIONAL_SIMULATION` and `RECORDED_REPLAY`. Add a `LIVE_CAPTURE` scene mode with explicit staleness and quality rendering.
3. **No metrics, tracing, log aggregation or alerting.** On `main`, `simulation/virtual-lab/monitoring/` contains only `README.md`, which itself states "No unified monitoring infrastructure for complete vehicle execution" and "Evidence collection is not yet centralized" `simulation/virtual-lab/monitoring/README.md:21-22`. There is no `/metrics`, no OpenTelemetry, no run registry, no last-event-age or health endpoint, no backpressure or client limits. (`time_sync.py` and `resource_monitor.py` exist only on the unmerged `feat/vhl-implementation` branch, PR #723, and are host-side utilities that do not couple the emulators to a shared clock.)
4. **Four independent clock domains rendered side by side.** `multi_telemetry.py:105` warns "host display order is not synchronized device time". A live operator view needs a single display clock plus per-node offsets.
5. **Port collisions.** 8765 is the default for `reference_studio.py:157`, `communication_console.py:130` and `p01_studio.py:66`; 8767 for `multi_telemetry.py:180` and `vehicle_studio.py:86`. Concurrent operation is impossible by default.
6. **No authentication or TLS on any observation listener.** Only a `Host: 127.0.0.1:<port>` pin. Loopback-only is a sound default, but a shared lab host needs tokens and, for remote engineering review, mTLS.
7. **No native fault-injection channel.** `OPEN_CIRCUIT`, `SHORT_CIRCUIT`, `STUCK`, `OVERTEMP`, `OUT_OF_RANGE`, `NOISE` exist only as Python dataclass fields. There is no Renode peripheral, QEMU device or UART stimulus path that injects a fault into a running firmware node. The gate lists "Native communication-loss injection, reset reconciliation, persistent diagnostics and update/rollback not established".
8. **No VSS databus.** `vss.py` projects exactly one signal (`zarc.bench.low-beam-command`) and has a single authority constant, so there is no per-consumer access control, subject model, or per-signal TTL. Freshness machinery exists only in the host fixture `observation_receiver.py`.

## 6. Integrity findings — correct before quoting any VHL percentage

### 6.1 The P01 scenario batch references requirement IDs that do not exist
`src/engineering/tooling/simulation/trace_vhl_verification.py` **fails** at this revision: 18 scenarios cite identifiers (`ZARC-FUNC-001…081`, `ZARC-SAFETY-001/002`, `ZARC-DIAG-001/002/010`, `ZARC-RECOVERY-001…004`, `ZARC-INTEGRATION-001/002`, `ZARC-SECURITY-001`, `ZARC-NFR-001/002`, `ZARC-STUDIO-001/002`, `ZARC-VERIFY-001/002`) that are absent from `docs/requirements/5.0.0/requirements.csv` and `clauses.csv`. Only **8 of 426** controlled obligations have any scenario context; **418 have none**. Example: `simulation/virtual-lab/scenarios/p01-s02-headlight-control.json` cites `ZARC-FUNC-010/011`. Required: re-point every scenario at real IDs (the pre-existing `scn-func-001-body-switch-pwm.json` correctly cites `ZARC-ADOPT-006/011`), or delete the scenario. This step is a CI gate: `p01-host` will fail once it runs on this revision.

### 6.2 `p01_scenario_runner.py` manufactures PASS verdicts without executing anything
`execute_scenario` sets `status='PASS'` before doing work; `_execute_step` returns canned strings ("This is a simulation - in real implementation, this would interact with VHL"); `_verify_step` returns `len(actual) > 0`; `_verify_criterion` returns `True`. `generate_report` therefore reports 18/18 with a 100% pass rate and `export_evidence` writes it to disk. This is fabricated verification evidence and contradicts the repo's own rule that "a declaration of PASS is not a trusted runner verdict". Required: delete it, or rewrite it so every step binds to a real observation source (native UART record, emulator peripheral read, SSE event) and the runner can only ever emit `NOT RUN` for steps it did not observe.

### 6.3 The VHL "6/6 infrastructure criteria met" demonstration is not native execution

`simulation/virtual-lab/README.md:41` states "Operational demonstration: 6/6 infrastructure criteria met" and `:66` attributes it to `src/engineering/tooling/simulation/vhl_orchestrator.py`. Running that tool at this revision prints `Booted 6/6 ECUs`, `Binary identity verified: True`, and `[PASS] firmware_deployed / ecus_booted / binary_identity_tracked`, then writes `build/vhl-evidence.json` with `deployment_status: DEPLOYED`, `boot_status: BOOTED` and a SHA-256 per ECU.

None of it involves an emulator. `src/engineering/tooling/simulation/vhl_orchestrator.py` spawns no process and references no QEMU or Renode binary; `deploy_firmware` only stats a file and hashes it `src/engineering/tooling/simulation/vhl_orchestrator.py:38-43`, `boot()` appends an event `src/engineering/tooling/simulation/vhl_orchestrator.py:47-55`, and the firmware it "deploys" is read from `build/vhl-firmware/ecu-*.bin` — six **70-byte ASCII text files** whose contents begin `ZARC firmware for ecu-body-001 - binary equivalent deployment ar…`. They are placeholders, not images. The evidence file therefore asserts `BINARY_EQUIVALENT`-style completion against stub inputs, which directly contradicts `deployment/binary-manifest.json` (`"No firmware artifacts have been built yet"`) and `inventory/ecu-instances.json` (`firmware_built: 0`).

Required: re-label the tool's output as a host workflow demonstration (`"execution_layer": "HOST_MODEL"`, `acceptance: NOT RUN`) with the placeholder inputs named in the artifact, or gate each criterion on an artifact produced by a real emulator run. The README claims must then be corrected to reference only the native jobs in §2.1.

### 6.4 Status documents overstate the lab
- `simulation/virtual-lab/p01-implementation-status.md` grades criteria 1–5 and 10 "✅ PASS" while `topology/p01-candidate.json` says `"CANDIDATE NOT RUN"` and the inventory says `firmware_built: 0`. Its §5 CI table (p01-host/sil ✅) predates the two most recent commits and is now stale. The same document's "Sensor Models (4/4) ✅ Complete" describes host Python classes that no runner imports.
- Every `p01-s*.json` carries a `pass_criteria` object whose values are **boolean `true`** — 61 criteria asserted as satisfied across 18 scenarios, in files with `evidence: null` and no execution record, and with no field declaration in `scenario-schema.json`. A boolean there is a verdict, not a criterion. `simulation/virtual-lab/verification/README.md:37-38` likewise states "426/426 requirements mapped to candidate source (100%)" and "All reviewed-file hashes reconciled with current working tree"; measured against `docs/design/engineering-services/candidate-implementation-links.json`, only 420 records name candidate source paths, 71 name no test path, and 4 of the 405 pinned paths no longer match their recorded digest.

### 6.5 Minor but real
- `simulation/virtual-lab/verification/test_p01_physical.py` **fails on Windows**: `local(p, "/etc/passwd")` raises `FileNotFoundError` through `ntpath.realpath` instead of the expected `ValueError` because the absolute-path guard is POSIX-shaped. CI is Linux-only, so this is invisible there but breaks the documented local workflow.
- `simulation/virtual-lab/verification/protocol_validation_report.json` is an untracked generated report sitting in a source directory.
- The native `p01-hpc` failure is silent: `simulation/renode/build-p01-hpc.sh` exits 1 within ~15 ms with no output at the "Build actual ARM64 Linux HPC application" step, after the pinned Buildroot commit `ffbffaea9f3fa08a5bdbad772441ee8e0e506401` was updated in `1ae01da9`. Needs `set -x` and a diagnostic commit to root-cause.

### 6.6 The unmerged PR #723 is the source of the regression

The fabricated documents and tools reached `main` through `82d5ba03`, but the branch that produced them is still open: PR #723 (`feat/vhl-implementation`, head `f526ba84`, 21 files, +6197/−189). Merging it re-adds, verbatim, everything §6.3–§6.5 removes:

- `simulation/virtual-lab/IMPLEMENTATION_COMPLETE.md` — quoted only as the retracted text it is, and never an evidenced result: "Complete test suite with 100% pass rate", criterion 10 "✅ PASS | 426/426 requirements mapped (100%)", "Sensor models: 4/4 (100%)".
- `simulation/virtual-lab/scenarios/p01_scenario_executor.py` — hard-coded results: `"all_ecus_booted": {"expected": True, "actual": True, "passed": True}`, `evidence_summary = {"ecus_booted": 5, "identities_verified": 5}`, `"rollback_verified": True`, `"security_verified": True`.
- `simulation/virtual-lab/tools/generate_evidence_package.py` — quoted only as the retracted fabrication it is: `"overall_status": "ACCEPTED" if passed_checks >= 10`, `"evidence": "426/426 requirements mapped (100% traceability)"`, and the `Scenarios passed:` / `Acceptance score:` lines that produced the deleted `vhl-evidence-package`.
- `tools/vhl_orchestrator_enhanced.py` — the `deployment_status = "DEPLOYED"` / `boot_status = "BOOTED"` state machine over placeholder blobs, and `simulation/virtual-lab/verification/protocol_validation_report.py` — the writer of the stray report in §6.5.

`tests/test_vhl_integrity.py` blocks those paths and token-scans the lab, `tools/` and `tests/` trees for verdict-shaped strings, so a merge fails `p01-host` rather than a review. #723 should be closed, or rebuilt as separate admitted-model and monitoring changes that carry no acceptance claims.

## 7. Plan to get "very very close"

Ordered so each stage yields retained, machine-checkable evidence. Nothing here promotes a physical, independent or certification gate.

**R1 — Restore integrity (days).** Fix §6.1 IDs; delete or rewrite §6.2 runner; correct §6.3 claims; make `test_p01_physical.py` platform-neutral; add `build/vhl-trace.json` as a CI-uploaded artifact so the scenario-context number is visible from the hosted run rather than from a local reading; add a workflow gate that fails on unknown requirement IDs (the verifier already detects them — nothing currently runs it on a schedule); keep the §6.6 tooling out of the tree.

Applied on 2026-12-09:

- §6.1 — all 18 `p01-s*.json` now cite controlled obligations; `src/engineering/tooling/simulation/trace_vhl_verification.py` returns `valid: true`, 31 of 426 obligations have scenario context, `requirements_covered: 0`, `acceptance: NOT RUN`.
- §6.2 — `scenarios/p01_scenario_runner.py` rewritten as an evidence recorder. Steps declare an `observation` binding (a relative artifact glob plus a firmware marker regex or a Robot test name); a step is `PASS` only when a retained artifact actually contains it, `NOT RUN` when unbound or the artifact is absent, `FAIL` when the artifact contradicts the expectation. The report records the artifact path and SHA-256 for every match, stamps `acceptance: NOT RUN` / `full_virtual_acceptance: BLOCKED`, and refuses exit 0 unless the evidence tree carries a `source-commit.txt` matching the requested revision. `tests/test_vhl_observation.py` covers these paths.
- §6.3 — `src/engineering/tooling/simulation/vhl_orchestrator.py` is labelled `VHL-HOST-WORKFLOW`, rejects placeholder blobs that are not loadable images, reports `boot_status: NOT_RUN`, `native_binaries_executed: 0`, `operational_criteria_met: 0/6`, and never sets `binary_identity_verified`; `tests/test_vhl_orchestrator.py` pins that behaviour.
- §6.4 — `README.md` and `p01-implementation-status.md` now carry the dashboard's 0/12, the true bound-step counts, the actual `main` CI conclusions (p01-host/sil success, p01-hpc failure), and the fact that the sensor/actuator classes are unimported host models. All 61 boolean `pass_criteria` values are demoted to the disposition `NOT RUN`, `scenario-schema.json` declares `pass_criteria` with the recorder's own vocabulary (`NOT RUN` / `OBSERVED` / `CONTRADICTED`), `src/engineering/tooling/simulation/trace_vhl_verification.py` now rejects a non-string criterion so the claim cannot return, and two step/description wordings that read as completed verifications were restated as intent. `src/engineering/tooling/simulation/trace_vhl_verification.py` still reports `valid: true` for the shipped set, and `tests/test_vhl_trace.py` covers both the rejection and the shipped files.
- §6.4 (claims audit) — the three lab documents asserted "426/426 requirements mapped to candidate source (100%)" and "all reviewed-file hashes reconciled with the current working tree". Measured against `docs/design/engineering-services/candidate-implementation-links.json`: 426 records cover the 426 controlled obligations, but only 420 name candidate source paths (the six scope-`PORT` obligations `ZARC-ADOPT-081`, `ZARC-TEC-009`, `ZARC-OUT-001/004/010/013` name none), 71 name no test path, and 4 of the 405 pinned reviewed paths (`generate_implementation_register.py`, `inference_provider.py`, `inference_runtime.py`, `services/evidence.py`) no longer hash to the recorded digest across 22 records. `trace.csv` records `Evidence: NOT RUN` for all 380 parent requirements. The documents now state those numbers and note that no CI gate checks pin freshness; re-pinning to the current tree is deliberately not done here, because it would silently claim the recorded review covered code it never saw.
- §6.5 — `p01_physical.py:local()` rejects POSIX- and Windows-shaped absolute paths on every host; `simulation/build/` is ignored and the stray `protocol_validation_report.json` removed.
- CI — `p01-host` now runs `test_vhl_observation.py`, `test_vhl_orchestrator.py` and `test_vhl_integrity.py`, and uploads `build/vhl-trace.json`; `p01-hpc` runs the recorder over the retained evidence tree and uploads `scenario-observations.json`. The recorder step reads the exit status under `set +e` (the runner's default `bash -e` would otherwise abort before `$?` is captured), treats exit 2 as recorded-but-incomplete, and fails only on exit 1 (invalid definitions) or an unexpected code.
- Recorder exits verified against a synthetic revision-stamped evidence tree: with no evidence the run reports `0 passed, 18 NOT RUN` and exit 2; with every one of the 36 bindings satisfied, 36 bound steps report `PASS`, exactly one scenario (the only fully bound one, P01-S02) reports an observed verdict, provenance is `REVISION_STAMPED`, and the exit stays 2 because 17 scenarios keep unbound steps. Exit 0 requires every step of every selected scenario to be bound and observed.
- §6.6 — `tests/test_vhl_integrity.py` added and wired into `p01-host`. It blocks the five PR #723 paths that write verdicts from declarations and fails on any verdict-shaped token (`100% traceability`, `overall_status`, `Acceptance score`, `Scenarios passed:`, `"actual": True`, `BINARY_EQUIVALENT`) appearing in `simulation/virtual-lab/`, `tools/` or `tests/`. Confirmed against `f526ba84`: the blocklist matches all five files and the token scan independently flags `p01_scenario_executor.py` and `generate_evidence_package.py`.

- Binding audit against retained evidence — the recorder run over the published `sil` artifacts found a defect in the bindings themselves: P01-S09's hold and rearm steps were bound to `ZARC-P01-LIFE` marker patterns under `p01-plant-evidence/embedded/*.uart`, and the embedded firmware prints those lines only while a Renode UART tester waits on them inside the CAN-loss Robot test, so no retained capture carries them and the recorder reported a native contradiction for behaviour the native run did observe. Both steps are bound to that Robot report instead, the shared-report limit is stated in the scenario context, and `tests/test_vhl_observation.py` now maps every firmware marker to the artifact class that retains it (`ZARC-P01-LIFE` maps to none) so a binding of that kind fails a test. Every other `uart_marker` pattern was checked against the `printk`/`printf` format strings in `src/runtime/core/applications/p01-network/src/main.c` and `p01-hpc/main.c` and against the capture paths in `simulation/renode/run-p01-hpc.sh`.
- Exact-`main` verification — §6.1–§6.6 merged 2026-12-09 as PRs #726–#732 at `ad18881f`, with the binding correction following as #733. On that commit `p01-host` and `sil` pass, `build/vhl-trace.json` is published as the `vhl-trace` artifact with `valid: true`, 31 of 426 obligations carrying scenario context, `requirements_covered: 0` and `acceptance: NOT RUN`, and the recorder over the retained `sil` tree reports provenance `REVISION_STAMPED` from `p01-evidence/source-commit.txt` and `p01-network-evidence/source-commit.txt` with 26 of 83 scenario steps bound against the four-ECU evidence tree, and 36 of 83 against the five-node tree retained from run 48257431978. None of that promotes a verdict.

<!-- zarc-evidence-binding: verify-renode-48257431978 -->
Retention note for that run: RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE. The
`sil`/`p01-evidence` trees named above are hosted Actions artifacts of
`.github/workflows/verify-renode.yml` run 48257431978 at revision
`94e0b3ffa70f94bb5d8bc482fd13b1732c792625`. No `build/` directory and no `.jsonl`, `.tsv`,
`.mf4` or `.dat` artifact is tracked under `simulation/` at any revision, so no completion
statement in this review resolves to an archived in-tree digest. The controlled register is
`simulation/evidence-claims.json` and the enforcing gate is
`src/engineering/tooling/simulation/simulation_evidence_claims.py`.

The remaining §6.5 item, the silent `p01-hpc` Buildroot failure, is R2.

**R2 — Close the native gate on `main` (days).** Diagnose and fix the Buildroot build; get `p01_gate.py --root . --commit HEAD` to emit `PASS_SCOPED` with retained `build/p01-*` artifacts; export the same evidence from the native jobs so the gate is verifiable on hardware-class runners rather than only on `workflow_dispatch`.

**R3 — Make the topology inventory true before claiming it (1–2 weeks).** Populate `deployment/binary-manifest.json` from actual CI artifacts (identity, toolchain, source revision, per-ECU image), flip `ecu-instances.json` `firmware_artifact`/`binary_identity` from `NOT BUILT`/`NOT VERIFIED` only for ECUs whose images CI produced and verified, and record model admission (which `.repl`, which upstream revision, what is mocked) per node. Until then, criterion 1 stays failed.

**R4 — Real-time capability (3–6 weeks).** Items 1–7 of §4, in that order, each with its own oracle and evidence contract: a `--realtime` emulator profile with recorded drift, host isolation manifest, per-frame timestamping with uncertainty, deadline/jitter/percentile analyzer fed from host monotonic time, a WCET/trace instrumentation path, timestamp-tolerant replay, and a single time authority spanning Renode and QEMU. Acceptance evidence: per-scenario timing report with measured maxima, percentiles, stated uncertainty, and explicit `WCET: NOT ESTABLISHED` until an admitted analysis method exists.

**R5 — Live operation (2–4 weeks).** Split observation from expectation (§5.1); add `LIVE_CAPTURE` to the twin viewer; unique ports plus a service registry; `/metrics`, `/health`, `/runs` and a last-event-age staleness field; authenticated/TLS listener option; native fault-injection channel (Renode peripheral hooks or a firmware test hook driven from the harness) covering at least bus-off, error passive, watchdog reset, brownout, and sensor open/short — each verified by the *guest's* observation, not the model's; a real VSS subject model with per-signal authority and TTL.

**R6 — Breadth to match the vehicle (ongoing).** Native FlexRay/CAN XL/CANopen/J1939/ISOBUS stacks or an honest statement that they remain host models; the six-ECU production topology with per-ECU driver allocation; the missing peripheral register models (DAC, I3C, SENT, PSI5, QSPI/OSPI, DMA/cache, PCIe, USB, storage, I2S/TDM, camera, display) listed in `catalog.json:95-104`; OS-profile execution (`IMPLEMENTED NOT RUN` today); heterogeneous zone/central compute co-simulation.

**R7 — Hardware correlation (the only path to replacement).** `p01_physical.py` already encodes the correct contract and the correct refusal: byte-identical readback is `MATCHED` while `functional_correlation` stays `NOT VERIFIED` and `physical_acceptance` stays `BLOCKED`. Executing it needs a real bench: five unique device identities, flashed images matching retained digests, captured waveforms, and instrument records. The existing bench plan is [docs/verification/review/physical-correlation.md](review/physical-correlation.md); the L6/L7 evidence-contract expansion is proposed in PR #725 (`docs/verification/physical-hil-conformance-campaign.md`) and is not yet on `main`.

## 8. What the VHL can never close by itself

- **Physical timing, electrical and environmental behaviour.** `ZARC-RT-034` states physical timing evidence is required for physical claims. No emulator substitutes for a probe at the receiver ingress, a real transceiver, or a 24-hour campaign.
- **Independent review.** 18 obligations specify an independent method. The author cannot supply the reviewer, and an AI cannot be that reviewer. `docs/architecture/5.0.0/review-record.md` §4 records "Independent reviewer named: No". The signable declaration instrument proposed in PR #725 (`docs/architecture/5.0.0/review/independence-declaration.md`) is not yet on `main`, and remains unsigned in any case.
- **Conformance above C0.** Product/profile acceptance remains NOT RUN; the maintainer's approval of the deliverables does not transfer to unexecuted verification.

## 9. Reading order for the evidence

`p01_gate.py` (authoritative contract) → `target-boot/session.py` → `target-boot/vehicle_campaign.py` → `renode/lab.py` → `renode/p01_plant.py` → `providers/runtime-lockstep/verify_native_runtime.py` → `hardware-validation/catalog.json` → `p01_physical.py` → `virtual-lab/inventory`.
