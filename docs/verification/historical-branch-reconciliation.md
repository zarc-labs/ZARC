# Historical branch reconciliation


Commit pin: 6b3b249463ef4a00b271cce7094c3247745fe06d
<!-- SPDX-License-Identifier: MIT -->

Snapshot: 2026-12-10, main `d7f7b0c97166840a39f93b341608543868e45d3f`. Development history reconciliation only; not technical acceptance.

All 13 corresponding historical PRs are recorded merged. Compared archive changes relative to their merge bases with the pinned main tree. 169 changed-path instances: 130 byte-identical, 39 differing, none absent. Rechecked the differing files by scope. The 24 shared library/test CMake differences were additions to module lists: all archive-added source modules, installed headers and CTest entries appear in the pinned main lists. The eight older smoke workflow variants retain their 24 Python suite names in the current 27-name list and retain host CTest. PR 795's native review, smoke and VHL definitions still trigger on main pushes (Renode definition identical); the VHL workflow's repository-level state is disabled_manually and is a separate execution blocker. The changed advisory test in PR 800 only adds zero initialization of three locals. PR 803's architecture workflow adds aggregate and owner-decision tests; the integration status and aggregate inventory now reflect all 27 restored gate files rather than the old deferred set. No test-execution result is inferred from this file-level review.

| Archive ref | Exact commit | Paths | Identical | Disposition |
| --- | --- | ---: | ---: | --- |
| `archive/pre-rebase-pr-788-fc0d3cbb` | `fc0d3cbbf8f913f6cf58c683e43c1849e16e47ee` | 5 | 3 | Safety monitor; library, headers and CTest retained |
| `archive/pre-rebase-pr-789-7bebba53` | `7bebba537ff48c901506366f07ae110546f504ce` | 10 | 7 | Update admission and plan; build and smoke coverage retained |
| `archive/pre-rebase-pr-790-daacf4dd` | `daacf4dd82ef6584ed5e5eb48b3f3b38fb3ed947` | 5 | 3 | AI gate; build registration retained |
| `archive/pre-rebase-pr-790-e457446e` | `e457446e14bf62cd37191103152342ba4c041396` | 7 | 4 | AI gate plus fixture and smoke coverage retained |
| `archive/pre-rebase-pr-791-e9296904` | `e9296904052707948ad318778fbd074088facf28` | 10 | 7 | Access policy and security lifecycle; build and smoke coverage retained |
| `archive/pre-rebase-pr-792-c0ada65c` | `c0ada65c3650c48d2851af12415acc725b32d7e7` | 16 | 13 | Host adapter, binding, services and relocation; build and smoke coverage retained |
| `archive/pre-rebase-pr-793-5a7a9e85` | `5a7a9e85d7b65f8cfce46b3d28fe081b254b268b` | 19 | 16 | Transport, zonal traffic, routing, network management and LIN; build and smoke coverage retained |
| `archive/pre-rebase-pr-795-3ace7e16` | `3ace7e16b2cde4f2c367cc97969f97ce4601e022` | 4 | 1 | Main push triggers retained; VHL execution disabled separately |
| `archive/pre-rebase-pr-796-4a72d75c` | `4a72d75cd638a6ec69fefaa730a58cfe3032286d` | 22 | 19 | Contract semantics, descriptors, ownership, reset, placement and actuators; build and smoke coverage retained |
| `archive/pre-rebase-pr-797-dbd55953` | `dbd55953ab177e33c7ad05b6572822fdfec91226` | 19 | 16 | Lock policy, power, time, sampling and device; build and smoke coverage retained |
| `archive/pre-rebase-pr-798-584eb779` | `584eb7796ddd8d9560fd11fb62a8a08abb378d40` | 19 | 16 | Diagnostic catalog, domain, interoperability, IPC and identity; build and smoke coverage retained |
| `archive/pre-rebase-pr-799-6802a2b7` | `6802a2b7a3437ced1686fe0c808f917584b0b451` | 15 | 13 | Guest lifecycle, broker quota, HAL and telemetry; build registration retained |
| `archive/pre-rebase-pr-800-c9115083` | `c9115083f00990ca37802ccc870e93609b6b042e` | 14 | 11 | Model deployment, budget, identity and inference; advisory fixture now zero-initializes locals |
| `archive/pre-rebase-pr-803-4f7d1598` | `4f7d15984ec3810f3194e847d722cf06920bd25f` | 4 | 1 | Architecture and clause gates retained; 27-gate inventory supersedes old deferred set |

The archive history is joined through explicit merge parents; current-main content is retained except for this reconciliation record. No archive ref, published tag or historical commit is deleted. This records a maintainer-level content disposition, not independent review or a claim that the old and new builds have identical behaviour.

## Separate deferred audit branch

`fix/audit-register-batch-2` at `bebd0d1e74e68f7277248490f5720d983d8193cb` is excluded. Its PR #768 was closed in favor of the five-file subset #774, leaving 161 paths deferred. At the pinned main, 5 of 166 changed paths match, 149 differ and 12 are absent at the old path. Selective porting and exact-revision testing are required; do not mark the branch fully reconciled or merge it wholesale. See [#825](https://github.com/zarc-labs/ZARC/issues/825) and [#826](https://github.com/zarc-labs/ZARC/issues/826).

## 2026-12-12 historical ref consolidation

Owner requested a single active main history. This entry supersedes the earlier branch-retention disposition only; it does not close #825 or #826. Historical head `bebd0d1e74e68f7277248490f5720d983d8193cb` is retained as a merge parent, with current main `12cd04353b3b21ed72abb3eeb94d8b59a0f1d051` authoritative for the working tree. This is explicit historical integration, not wholesale adoption of the obsolete patch or technical acceptance. All historical commits remain reachable. No published tag is changed.

The 166 changed paths were compared by tree identity against the historical base `6520250c502c29108e3da129ab7cd31c01b787a6` and pinned main. This is a path-level inventory, not semantic equivalence. Counts: DIFFERENT_UNREVIEWED=119; IDENTICAL=30; OLD_PATH_ABSENT=2; BASE_EQUAL_UNREVIEWED=15. The selected historical empty-counter assertion was ported to the current `zarc_event_count_reinitialize` regression; the old reset interface is not restored. The current DMA initialization contract already documents zero initialization. The historical resource-provider patch contains unreachable code after an unconditional return; the historical work-buffer test expects FULL despite the current distinction between FULL and UNAVAILABLE. Those old changes are not adopted. All other nonidentical paths remain deferred for semantic review, including base-equal paths; the merge does not waive any finding or independently validate any evidence. No tests were executed in this operation.

| Historical changed path | Pinned tree comparison / disposition |
| --- | --- |
| `.github/workflows/smoke-test.yml` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `.github/workflows/verify-renode.yml` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `REUSE.toml` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/architecture/5.0.0/02-principles.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/architecture/5.0.0/review/clause-review.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-adopt-a.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-adopt-b.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-asr-host-saf-sec.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-con-net.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-eng-ver.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-gov-std-dx-adp.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-r3-prf-int-sup-evd.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-rt-pl.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-sys-svc.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/review/requirements-tec-out.csv` | IDENTICAL; no port needed |
| `docs/architecture/5.0.0/traceability/allocation-rules.csv` | IDENTICAL; no port needed |
| `docs/design/dependency-review.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/candidate-implementation-links.json` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/diagnostic-qualification-collection.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/eng-024-ai-assessment-review.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/g1-physical-campaign.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/implementation-assessment.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/implementation-assessments.json` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/native-occurrence-and-grouped-signals.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/rt-015-periodic.md` | IDENTICAL; no port needed |
| `docs/design/engineering-services/rt-023-dma-ownership.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/rt-024-trigger-observation.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/svc-009-native-record-buffer.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/svc-027-power-loss-response.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/engineering-services/work-package-sequence.csv` | IDENTICAL; no port needed |
| `docs/design/project-work-plan.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/design/release-evidence-readiness.md` | IDENTICAL; no port needed |
| `docs/design/requirement-volatility.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/standards/naming-conventions.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/standards/naming-exceptions.json` | IDENTICAL; no port needed |
| `docs/standards/terminology.json` | IDENTICAL; no port needed |
| `docs/standards/terminology.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/verification/qualification-plan.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/verification/review/README.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `docs/verify_requirements_5.py` | IDENTICAL; no port needed |
| `requirements-gap-analysis.md` | OLD_PATH_ABSENT; current main retained; review open |
| `simulation/vehicle/diagnostic-events.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/pipeline/generate_implementation_register.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/pipeline/generate_independent_review_pack.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/pipeline/reconcile_completion.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/pipeline/record_unit_execution.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/pipeline/workflow_test_refs.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/services/qualification_review.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/simulation/diagnostic_events.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/simulation/diagnostic_session.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/architecture/gen_architecture_traceability.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/architecture/verify_architecture.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/architecture/verify_clause_review.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/catalog.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/dependencies/dependency_review.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/dependencies/report_native_dependency_cycles.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/dependencies/report_python_dependency_cycles.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/dependencies/report_python_import_usage.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/evidence/quality_measurements.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/governance/project_work_plan.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/pipeline/assess_implementation.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/pipeline/bidirectional_trace.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/pipeline/deep_obligation_trace.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/pipeline/merge_assessment_batches.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/pipeline/reconcile_assessment_identities.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/pipeline/reconcile_assessment_pins.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/pipeline/review_context_findings.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/publication/check_terminology.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/publication/verify_review_inventory.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/requirements/assess_stakeholder_needs.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/requirements/check_need_review.py` | IDENTICAL; no port needed |
| `src/engineering/tooling/requirements/generate_validation_plan.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/requirements/requirement_volatility.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/verification/aggregate_verification.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/verification/ai_assessment_review.py` | IDENTICAL; no port needed |
| `src/engineering/tooling/verification/check_ctest_scope.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/engineering/tooling/verification/check_release_evidence.py` | IDENTICAL; no port needed |
| `src/engineering/tooling/verification/source_quality.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/CMakeLists.txt` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/PACKAGE-SCOPE.md` | OLD_PATH_ABSENT; current main retained; review open |
| `src/runtime/core/README.md` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/applications/p01-hpc/test_diagnostic_file.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/applications/p01-network/test_diagnostic_journal.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/campaign_capture.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/core.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/diagnostic_event.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/diagnostic_history_codec.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/diagnostic_journal.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/diagnostic_readonly.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/dma_ownership.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/event_count.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/grouped_signals.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/native_app.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/native_arbitration.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/native_diagnostic_gate.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/native_indicator_sampler.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/native_selection.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/periodic_supervision.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/power_loss_response.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/record_buffer.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/redundant_observation.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/replica_observation.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/resource_feedback.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/resource_provider.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/scheduling.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/trigger_observation.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/include/zarc/work_buffer.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/src/core.c` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/src/native_app.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/src/replica_observation.c` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/CMakeLists.txt` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/benchmark_execution.cpp` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/package-consumer/CMakeLists.txt` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/package-consumer/main.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_core.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_diagnostic_event.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_dma_ownership.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_event_count.h` | BASE_EQUAL_UNREVIEWED; selected empty-counter assertion ported, remainder deferred |
| `src/runtime/core/tests/test_grouped_signals.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_native_app.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_native_cpp.cpp` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_native_teardown.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_periodic_supervision.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_power_loss_response.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_trigger_observation.h` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/tests/test_work_buffer.h` | BASE_EQUAL_UNREVIEWED; current main retained; review open |
| `src/runtime/core/zephyr-tests/rt-010/src/main.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/runtime/core/zephyr-tests/svc-029/src/main.c` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `src/website/data.py` | IDENTICAL; no port needed |
| `src/website/layout.py` | IDENTICAL; no port needed |
| `tests/engineering_services/test_qualification_review.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/platform/test_record_buffer.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/simulation/test_diagnostic_events.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_aggregate_verification.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_ai_assessment_review.py` | IDENTICAL; no port needed |
| `tests/test_architecture_trace_report.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_architecture_verification.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_assess_stakeholder_needs.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_assessment_identities.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_assessment_reconciliation.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_bidirectional_trace.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_check_release_evidence.py` | IDENTICAL; no port needed |
| `tests/test_clause_review_verifier.py` | IDENTICAL; no port needed |
| `tests/test_completion_inventory.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_configuration_snapshot.py` | IDENTICAL; no port needed |
| `tests/test_deep_obligation_trace.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_dependency_review.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_implementation_assessment.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_implementation_register.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_independent_review_pack.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_merge_assessment_batches.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_need_review.py` | IDENTICAL; no port needed |
| `tests/test_project_work_plan.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_quality_measurements.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_repository_naming.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_requirement_volatility.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_requirements_verifier.py` | IDENTICAL; no port needed |
| `tests/test_reuse_coverage.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_review_context_findings.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_review_inventory.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_site_verification.py` | IDENTICAL; no port needed |
| `tests/test_source_quality.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_terminology_inventory.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_unit_execution_record.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_validation_plan.py` | DIFFERENT_UNREVIEWED; current main retained; review open |
| `tests/test_workflow_test_refs.py` | DIFFERENT_UNREVIEWED; current main retained; review open |

## Follow-up semantic review (2026-12-12)

Reviewed against main `695027b72b7e3047a1d6ef466526a180824ca6b3`. These are scoped source dispositions, not execution evidence or closure of #825/#826.

| Historical path | Disposition |
| --- | --- |
| `requirements-gap-analysis.md` | Superseded by the generated `docs/verification/requirements-gap-analysis.md`; do not recreate root copy. |
| `src/runtime/core/PACKAGE-SCOPE.md` | Superseded by lowercase `src/runtime/core/package-scope.md`; current installed header and test scope is authoritative, not the historical package list. |
| `src/runtime/core/include/zarc/record_buffer.h` | Existing native record policy/lane names are distinct; current combined-header fixture confirms intended coexistence. Ported historical accounting-retention and starvation documentation; retain existing ABI. |
| `tests/platform/test_record_buffer.py` | Current fixture includes both headers and exercises both APIs; no historical rename necessary. Execution not checked. |
| `src/runtime/core/include/zarc/dma_ownership.h` | Both owner and registry zero-initialization preconditions already explicit. |
| `src/runtime/core/include/zarc/scheduling.h` | Current evidence retains priority, period, blocking, deadline and execution budget and refuses changes within an epoch; historical reduced identity would regress scope. |
| `src/runtime/core/include/zarc/work_buffer.h` | Existing return codes distinguish temporary FULL from permanent UNAVAILABLE; do not adopt obsolete FULL-for-exhaustion contract. |
| `src/runtime/core/tests/test_work_buffer.h` | Existing fixture asserts FULL and UNAVAILABLE separately; historical contradictory assertion rejected. |
| `src/engineering/tooling/requirements/requirement_volatility.py` | Existing register-specific identity patterns, padded-cell rejection, parent binding and byte limit cover historical changes. |
| `tests/test_requirement_volatility.py` | Current negative cases cover historical identity/padding cases. |
| `src/engineering/tooling/verification/check_ctest_scope.py` | Current checker reconciles registration and execution, rejects duplicate JUnit identity and never grants acceptance. Historical narrower scope not restored. |
| `src/engineering/tooling/dependencies/dependency_review.py` | Current exclusive-create records and distinct output paths retain historical preservation behavior. |
| `src/engineering/tooling/dependencies/report_python_import_usage.py` | Existing environment identity retained; normalized distribution identities and reconciled owner names, refusing conflicting versions or missing owners. |

Remaining historical paths still require review. No execution result is claimed by this record.
