# ZARC Studio source realization and gap register

Source audit of main at `a0fddf0e082c669a10c6ee2c2323bcb42cab1938`. This is a development assessment, not an
approved requirement change, formal review, or evidence of execution. The
Studio workstream names below are not the numbering of the 18-product-package
closure register. The controlled 380 requirements and 46 clauses remain
unchanged. No acceptance or physical qualification is inferred.

## Initial virtual demonstration

| Priority | Candidate implementation on main | Remaining work |
| --- | --- | --- |
| P0 | Real individual native ECU providers: `src/engineering/simulation/native_ecu_live.py`, `native_ecu_renode.py`, `native_ecu_fleet.py` | `src/engineering/tooling/simulation/vhl_orchestrator.py` boot_all and execute_campaign still stage and report zero executions. Integrate the actual five-node P01 launch, process ownership, readiness, shutdown, failure/cancellation and fresh repeat into one Studio operation. |
| P0 | `simulation/renode/run-p01-hpc.sh`, `simulation/renode/p01-network.robot`; `src/engineering/simulation/combined_native_campaign.py` and `provider_coordinator.py` execute a separate selected Renode/SIL Kit/QEMU scalar fixture | A single P01 session using four embedded roles and central Linux HPC, not just independent fleet batches or the scalar exchange. Provision pinned tools; reuse the native P01 gate. Logical grants are not a common native clock. |
| P0 | `simulation/renode/p01_plant.py` already closes selected ADC/PWM thermal feedback using observed firmware outputs and HPC acknowledgement | Expose existing bounded scenarios and admitted virtual stimuli through the same P01 session; expand native observation coverage only where required for the selected demo. Do not substitute host model output for firmware output. |
| P1 | `src/engineering/simulation/p01_vehicle_view.py`, `reference_native_view.py`, `reference_studio.py`, `reference_vehicle_view.py`: native P01 capture source, retained native bundle, shared 3D geometry, source selector (PR 925 and follow-on) | Source implementation exists for the selected visualization adapter; execute actual capture and browser tests. Body/power lack per-grant values in the P01 thermal trace, liveness/authentication not established, no claimed bus-frame or physical movement observation. |
| P0 | `src/engineering/local_exchange/studio_desktop.py` provides provider coordination and selected combined campaign; `reference_studio.py` offers read-only views/headless evidence | Dedicated single P01 demo workflow with run identity, launch, bounded input, observed state, stop/reset and evidence. The read-only viewer must remain observation-only; local authorized simulator control belongs in the execution service. |
| P0 | `simulation/virtual-lab/verification/p01_gate.py`, `.github/workflows/verify-renode.yml`, `tests/simulation/test_p01_vehicle_view.py`, `test_studio_headless.py` | Run an exact-revision integrated Studio-to-native-to-3D campaign twice, retain raw captures, report provider limits, verify state progression, failed-run isolation and replay. No fabricated acceptance. |

At inspection the exact-revision Actions inventory reported 32 runs: 31
queued and one cancelled smoke workflow. These counts are a snapshot, not
a lasting verdict.

## Studio product workstreams

| Area | Merged source contribution | Remaining implementation / evidence |
| --- | --- | --- |
| Unified application | Desktop tabs, browser Reference Studio, headless report | One project/run service and observation source identity across views; connect P01 launch to shared renderer. |
| Project model | `studio_project.py:46-59` exact five-field case schema; functional workspace separate | Versioned unified native/functional topology, provider/firmware, stimuli and run references; lifecycle isolation, migration and save/reopen round-trip. |
| Architecture | `website/studio-workspace.js:78-87` (migrated to ZARC-Studio) fixed native graph or functional ECU inventory | Editable native network/port/signal topology and validated configuration generation; functional graph currently does not generate native networks. |
| Native ECU | `native_ecu_live.py`, `native_ecu_renode.py`, `native_ecu_fleet.py` | Admit selected firmware/board/peripheral combinations and connect their actual inter-ECU execution to the project. Fleet batches are isolated. |
| Simulator lifecycle | `provider_coordinator.py` capability negotiation, QMP local pause/resume, pre-run Renode variant, combined-native repeat | Whole-vehicle session control, bounded cancellation and cleanup, live native stimulus where supported, explicit time domains and no unsupported-operation claims. |
| Communication | `studio_communication.py`, `studio_virtual_graph.py`, `studio_provider_inputs.py`; integrated regression and gateway inspection | Graph socket transport still declares target/wire NOT RUN; connect actual target frames and transport status to the selected native topology, retain provider-specific evidence. No need for every protocol for P01. |
| Digital twin | `p01_vehicle_view.py`, `reference_native_view.py`, mapped glTF/GLB geometry | Runtime/browser verification, full selected observable identity, source freshness and capture correlation; do not treat geometry or host model values as physical measurements. |
| Scenario authoring | `closed_loop_scenario.py`, `studio_sessions.py`, P01 Robot scenarios | Versioned scenario selection/authoring tied to native provider and controlled stimuli, expected/observed distinction, repeat and failure lifecycle. |
| Diagnostics | `diagnostic_dashboard.py`, `diagnostic_native_capture.py`, Desktop recorded diagnostics | Session-scoped live native observations, explicit freshness, actual diagnostic campaign from demo runtime and raw retention. |
| Acquisition | P01 cross-checked grants, multi-telemetry, retained native view | One bounded per-run observation schema/registry, sequence/clock and provenance continuity, stale/disconnect handling, export and comparison. |
| Supplier exchange | `engineering_studio.py` synthetic local loopback; evidence validity and recipient verifier candidates | Generalized supplier change and approval/pilot; not an initial virtual demo blocker. |
| Evidence | `studio_project.py` native evidence check, headless report, P01 gate | Unified run provenance and artifact registry, no stale result reuse, actual selected CI and independent evidence where applicable. |
| Installation | `install_studio.py` revision-bound source-checkout launcher | Clean-host dependency bootstrap and reproducible native demo setup; packaging and OS support outside the first selected demo. |
| UI | Desktop and interactive shared browser views | Native demo workspace; explicit run lifecycle, progress/cancel, errors, project switch isolation, browser and GUI end-to-end testing. |
| Quality | Source tests and CI definitions | Exact merged revision runtime/GUI regression with native inputs; no passed verdict from a test definition. |
| Physical correlation | Scoped methodology and evidence gates | Authorized physical fixtures, calibration and independent comparison only for later qualification. Excluded from initial demo. |

## Controlled requirement linkage

The existing candidate implementation register and technical assessments
record source-level partial contributions for ADOPT-046 (controller telemetry
and provenance), ENG-013 (logical-time responsibility), and ADOPT-052
(repeatable SIL/HIL orchestration). These are not complete requirement
realizations. The five-node native path, selected three-provider synchronization
fixture and host-reference graph are distinct execution scopes. No requirement
or clause is promoted to accepted; the frozen verification trace remains NOT RUN.

See the product closure register WP-06, WP-08, WP-09, WP-10, WP-11 and WP-12.
The broad closure activities remain PARTIALLY IMPLEMENTED because their exit
criteria are wider than the merged Studio slices.

## Follow-up review of concurrent merges

Main advanced to `3b21d9989fadb64d93ecd97aeda5c893f012c910` during this audit. The
additional source inspection records the following merged increments, without
claiming their test execution:

| Merge | Source contribution | Remaining boundary |
| --- | --- | --- |
| 53a74552 | `coordinated_ecu.py` and `provider_coordinator.py`: live QEMU start/pause/resume/reset/stop, bounded RAM observations and pinned Renode case stimulus | Independent native sessions, not the integrated P01 vehicle lifecycle. |
| 6b6e13e0 | `studio_transport_recording.py`: retained digest-checked host/graph transport replay and regression gates | Target and wire execution remain NOT RUN for the logical transport. |
| 620eec2f | `src/engineering/platform/profile_budget.py`: configuration-bound metric budget evaluator | Candidate resource policy evaluation, not native workload measurements or integration into a Studio run. |
| 2c292205 | `native_ecu_scenario.py` and Renode io-control fixture: bounded configurable GPIO/ADC/DAC/PWM/timer observations | Selected native fixture only; connect its admitted stimuli and evidence to the whole-vehicle demo if applicable. |
| 601cb7c0 / b90c85e8 | P01 geometry, source-independent renderer and digest-pinned spatial/expected context | Supplied context is simulation data, not physical geometry, live producer proof or complete native telemetry. |
| 3b21d998 | `studio_capture_view.py`: bounded retention, filters, same-device multi-signal charts and recording comparison | Cross-clock alignment and source authentication explicitly unverified; unified per-run acquisition remains open. |

The five-node P01 execution-to-renderer workflow remains the critical gap.
The capability, replay, and capture improvements are reflected in candidate
links and scoped assessments for ENG-010, ENG-013, ADOPT-046, ADOPT-047 and
ADOPT-052; no whole requirement is recorded as fully implemented or accepted.

## Studio topology and guided authoring increment (PR 961)

Candidate source changes add an accessible declared ECU/network inventory derived
from the same architecture layout as the 3D view, plus guided functional stimulus
creation and removal using the existing revision-bound workspace validation.
Contract tests cover membership projection, invalid input refusal, bounds and
non-mutating edits. This is source-level candidate evidence for ZARC-VER-024
and the stimulus-authoring portion of ZARC-ADOPT-052. Runtime/browser checks
remain pending; no acceptance, native network editing, target execution, wire
qualification, physical correlation, or independent review is asserted. The
frozen requirements and their acceptance records are unchanged.

The existing browser journey now exercises inventory updates, guided stimulus
addition/removal, native-mode refusal and stale display invalidation. The
journey is a test definition, not an observed browser pass.

## Guided peripheral and network membership editing

The functional browser editor now supports peripheral allocation/removal with
existing type/range validation and refuses deletion of dependent stimuli. The
local topology editor admits individual network membership edits through the
same transactional topology validator, refuses unreachable routes and preserves
pending JSON edits. Native execution and physical wiring are not established
by these configuration operations. Unit and browser journey definitions are
extended; actual execution and independent acceptance remain open. Candidate
links for ZARC-ADOPT-052, ZARC-VER-024 and ZARC-SYS-014 retain these limits.

## Host closed-loop motion integration

The Studio Scenario tab connects a selected functional proportional speed
controller and low-slip planar/longitudinal plant via the existing GraphMaster.
The host graph advances in fixed 50 ms grants, routes prior controller outputs
to the plant and prior plant speed to the controller, and retains unit-labelled
signals, exact commands, model limits and digest-bound completed results.
The UI plots only completed plant outputs. A failed or edited run clears its
motion display. This is not native ECU firmware, a native bus, tire/suspension
force modelling, physical correlation, FMI conformance, or product acceptance.
Candidate links ENG-013 and VER-014 record the scoped source/test contribution.
