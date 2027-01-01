# ZARC tool surface (derived from `src/engineering/tooling/catalog.py`: 148 tools in 12 domains, 14 aliases)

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

Domain counts: architecture 11, dependencies 11, evidence 14, governance 17, oaif 8, pipeline 16, publication 8, quality 5, requirements 6, simulation 12, studio 3, verification 37

## architecture (11)

| invocation | module | executable |
| --- | --- | --- |
| `architecture_relationships` | `engineering.tooling.architecture.architecture_relationships` | False |
| `check_detailed_design_trace` | `engineering.tooling.architecture.check_detailed_design_trace` | True |
| `export_zonal_deployment` | `engineering.tooling.architecture.export_zonal_deployment` | True |
| `gen_architecture_traceability` | `engineering.tooling.architecture.gen_architecture_traceability` | True |
| `package_layering` | `engineering.tooling.architecture.package_layering` | True |
| `runtime_include_direction` | `engineering.tooling.architecture.runtime_include_direction` | True |
| `verify_allocation_review` | `engineering.tooling.architecture.verify_allocation_review` | True |
| `verify_architecture` | `engineering.tooling.architecture.verify_architecture` | True |
| `verify_architecture_views` | `engineering.tooling.architecture.verify_architecture_views` | False |
| `verify_clause_review` | `engineering.tooling.architecture.verify_clause_review` | True |
| `verify_component_delegation` | `engineering.tooling.architecture.verify_component_delegation` | True |

## dependencies (11)

| invocation | module | executable |
| --- | --- | --- |
| `audit_provider_pair` | `engineering.tooling.dependencies.audit_provider_pair` | False |
| `check_campaign_pins` | `engineering.tooling.dependencies.check_campaign_pins` | True |
| `check_python_advisories` | `engineering.tooling.dependencies.check_python_advisories` | True |
| `dependency_review` | `engineering.tooling.dependencies.dependency_review` | True |
| `export_native_workspace_sbom` | `engineering.tooling.dependencies.export_native_workspace_sbom` | True |
| `export_python_sbom` | `engineering.tooling.dependencies.export_python_sbom` | True |
| `lock_python_report` | `engineering.tooling.dependencies.lock_python_report` | True |
| `report_native_dependency_cycles` | `engineering.tooling.dependencies.report_native_dependency_cycles` | True |
| `report_python_dependency_cycles` | `engineering.tooling.dependencies.report_python_dependency_cycles` | True |
| `report_python_import_usage` | `engineering.tooling.dependencies.report_python_import_usage` | True |
| `run_commonapi_qualification` | `engineering.tooling.dependencies.run_commonapi_qualification` | True |

## evidence (14)

| invocation | module | executable |
| --- | --- | --- |
| `ci_artifact_manifest` | `engineering.tooling.evidence.ci_artifact_manifest` | True |
| `collect_vhl_evidence` | `engineering.tooling.evidence.collect_vhl_evidence` | True |
| `configuration_snapshot` | `engineering.tooling.evidence.configuration_snapshot` | True |
| `execution_benchmark_report` | `engineering.tooling.evidence.execution_benchmark_report` | True |
| `execution_evidence` | `engineering.tooling.evidence.execution_evidence` | True |
| `execution_ledger` | `engineering.tooling.evidence.execution_ledger` | True |
| `gap_analysis` | `engineering.tooling.evidence.gap_analysis` | True |
| `generate_build_manifest` | `engineering.tooling.evidence.generate_build_manifest` | True |
| `master_rtm` | `engineering.tooling.evidence.master_rtm` | True |
| `native_evidence` | `engineering.tooling.evidence.native_evidence` | True |
| `quality_measurements` | `engineering.tooling.evidence.quality_measurements` | True |
| `verdict_surface` | `engineering.tooling.evidence.verdict_surface` | True |
| `verify_binary_identity` | `engineering.tooling.evidence.verify_binary_identity` | True |
| `wp14_register_binding` | `engineering.tooling.evidence.wp14_register_binding` | True |

## governance (17)

| invocation | module | executable |
| --- | --- | --- |
| `approval_vocabulary` | `engineering.tooling.governance.approval_vocabulary` | True |
| `baseline_approval` | `engineering.tooling.governance.baseline_approval` | True |
| `bootstrap_master_task_register` | `engineering.tooling.governance.bootstrap_master_task_register` | True |
| `change_history_migration` | `engineering.tooling.governance.change_history_migration` | False |
| `committee_ballot` | `engineering.tooling.governance.committee_ballot` | False |
| `governance_review` | `engineering.tooling.governance.governance_review` | True |
| `outreach_gate` | `engineering.tooling.governance.outreach_gate` | False |
| `ownership_registry` | `engineering.tooling.governance.ownership_registry` | False |
| `project_work_plan` | `engineering.tooling.governance.project_work_plan` | True |
| `public_comment_review` | `engineering.tooling.governance.public_comment_review` | False |
| `reconcile_master_task_register` | `engineering.tooling.governance.reconcile_master_task_register` | True |
| `review_register` | `engineering.tooling.governance.review_register` | True |
| `substitution_comparison` | `engineering.tooling.governance.substitution_comparison` | False |
| `supplier_responsibility_gate` | `engineering.tooling.governance.supplier_responsibility_gate` | False |
| `technology_change_review` | `engineering.tooling.governance.technology_change_review` | True |
| `update_master_task_register` | `engineering.tooling.governance.update_master_task_register` | True |
| `wp_closure` | `engineering.tooling.governance.wp_closure` | True |

## oaif (8)

| invocation | module | executable |
| --- | --- | --- |
| `authority` | `engineering.tooling.verification.check_oaif_authority` | True |
| `automotive_stack` | `engineering.tooling.verification.check_automotive_stack` | True |
| `contract` | `engineering.tooling.verification.check_oaif_contract` | True |
| `native_admit` | `engineering.tooling.verification.oaif_native_admit` | True |
| `oaif6_can_binding` | `engineering.tooling.verification.oaif6_can_binding` | True |
| `oaif6_candidate` | `engineering.tooling.verification.oaif6_candidate` | True |
| `oaif6_corpus_census` | `engineering.tooling.verification.oaif6_corpus_census` | True |
| `oaif6_data_projection` | `engineering.tooling.verification.oaif6_data_projection` | True |

## pipeline (16)

| invocation | module | executable |
| --- | --- | --- |
| `assess_implementation` | `engineering.tooling.pipeline.assess_implementation` | True |
| `bidirectional_trace` | `engineering.tooling.pipeline.bidirectional_trace` | False |
| `deep_obligation_trace` | `engineering.tooling.pipeline.deep_obligation_trace` | False |
| `generate_implementation_register` | `engineering.pipeline.implementation_register_cli` | True |
| `generate_independent_review_pack` | `engineering.pipeline.generate_independent_review_pack` | True |
| `merge_assessment_batches` | `engineering.tooling.pipeline.merge_assessment_batches` | True |
| `reconcile_assessment_identities` | `engineering.tooling.pipeline.reconcile_assessment_identities` | True |
| `reconcile_assessment_pins` | `engineering.tooling.pipeline.reconcile_assessment_pins` | True |
| `reconcile_completion` | `engineering.pipeline.reconcile_completion` | True |
| `reconcile_h0` | `engineering.tooling.pipeline.reconcile_h0` | True |
| `record_unit_execution` | `engineering.pipeline.record_unit_execution` | True |
| `review_context_findings` | `engineering.tooling.pipeline.review_context_findings` | True |
| `source_discovery_inventory` | `engineering.tooling.pipeline.source_discovery_inventory` | True |
| `verify_assessment_pins` | `engineering.tooling.pipeline.verify_assessment_pins` | True |
| `verify_freeze_readiness` | `engineering.tooling.pipeline.verify_freeze_readiness` | True |
| `workflow_test_refs` | `engineering.pipeline.workflow_test_refs` | False |

## publication (8)

| invocation | module | executable |
| --- | --- | --- |
| `build_requirements_site` | `engineering.tooling.publication.build_requirements_site` | True |
| `check_terminology` | `engineering.tooling.publication.check_terminology` | True |
| `terminology_retentions` | `engineering.tooling.publication.terminology_retentions` | False |
| `verify_deployed_site` | `engineering.tooling.publication.verify_deployed_site` | True |
| `verify_experience_browser` | `engineering.tooling.publication.verify_experience_browser` | True |
| `verify_publications` | `engineering.tooling.publication.verify_publications` | True |
| `verify_review_inventory` | `engineering.tooling.publication.verify_review_inventory` | True |
| `verify_site` | `engineering.tooling.publication.verify_site` | True |

## quality (5)

| invocation | module | executable |
| --- | --- | --- |
| `check_tooling_surface` | `engineering.tooling.quality.check_tooling_surface` | True |
| `measure_coverage` | `engineering.tooling.quality.measure_coverage` | True |
| `prerequisite_doctor` | `engineering.tooling.quality.prerequisite_doctor` | True |
| `raise_message_census` | `engineering.tooling.quality.raise_message_census` | True |
| `skip_budget` | `engineering.tooling.quality.skip_budget` | True |

## requirements (6)

| invocation | module | executable |
| --- | --- | --- |
| `assess_stakeholder_needs` | `engineering.tooling.requirements.assess_stakeholder_needs` | True |
| `check_need_review` | `engineering.tooling.requirements.check_need_review` | True |
| `gen_allocation_rules` | `engineering.tooling.requirements.gen_allocation_rules` | True |
| `generate_validation_plan` | `engineering.tooling.requirements.generate_validation_plan` | True |
| `requirement_volatility` | `engineering.tooling.requirements.requirement_volatility` | True |
| `stakeholder_evidence_register` | `engineering.tooling.requirements.stakeholder_evidence_register` | True |

## simulation (12)

| invocation | module | executable |
| --- | --- | --- |
| `genesis_capture` | `engineering.tooling.simulation.genesis_capture` | True |
| `genesis_deployment` | `engineering.tooling.simulation.genesis_deployment` | True |
| `genesis_diagnostics` | `engineering.tooling.simulation.genesis_diagnostics` | True |
| `genesis_scenario` | `engineering.tooling.simulation.genesis_scenario` | True |
| `genesis_virtual_replacement` | `engineering.tooling.simulation.genesis_virtual_replacement` | True |
| `simulation_evidence_claims` | `engineering.tooling.simulation.simulation_evidence_claims` | True |
| `trace_vhl_verification` | `engineering.tooling.simulation.trace_vhl_verification` | True |
| `validate_vhl_inventory` | `engineering.tooling.simulation.validate_vhl_inventory` | True |
| `verify_model_scope` | `engineering.tooling.simulation.verify_model_scope` | True |
| `verify_vhal_release` | `engineering.tooling.simulation.verify_vhal_release` | True |
| `vhl_completion_dashboard` | `engineering.tooling.simulation.vhl_completion_dashboard` | True |
| `vhl_orchestrator` | `engineering.tooling.simulation.vhl_orchestrator` | True |

## studio (3)

| invocation | module | executable |
| --- | --- | --- |
| `exchange_recipient_verifier` | `engineering.tooling.studio.exchange_recipient_verifier` | True |
| `install_studio` | `engineering.tooling.studio.install_studio` | True |
| `studio_portable` | `engineering.tooling.studio.studio_portable` | True |

## verification (37)

| invocation | module | executable |
| --- | --- | --- |
| `acceptance_verdict` | `engineering.tooling.verification.acceptance_verdict` | False |
| `aggregate_verification` | `engineering.tooling.verification.aggregate_verification` | True |
| `ai_assessment_review` | `engineering.tooling.verification.ai_assessment_review` | False |
| `automation_surface_pins` | `engineering.tooling.verification.automation_surface_pins` | True |
| `branch_coverage_gate` | `engineering.tooling.verification.branch_coverage_gate` | False |
| `check_ctest_scope` | `engineering.tooling.verification.check_ctest_scope` | True |
| `check_oaif_consumer_review` | `engineering.tooling.verification.check_oaif_consumer_review` | True |
| `check_oaif_governed_history` | `engineering.tooling.verification.check_oaif_governed_history` | True |
| `check_oaif_numeric` | `engineering.tooling.verification.check_oaif_numeric` | True |
| `check_release_evidence` | `engineering.tooling.verification.check_release_evidence` | True |
| `check_verification_commit_pins` | `engineering.tooling.verification.check_verification_commit_pins` | True |
| `compare_release_artifacts` | `engineering.tooling.verification.compare_release_artifacts` | True |
| `declaration_conformance_fixtures` | `engineering.tooling.verification.declaration_conformance_fixtures` | True |
| `duplication_review` | `engineering.tooling.verification.duplication_review` | True |
| `free_quota_gate` | `engineering.tooling.verification.free_quota_gate` | False |
| `generate_test_command_map` | `engineering.tooling.verification.generate_test_command_map` | True |
| `header_status_surface` | `engineering.tooling.verification.header_status_surface` | True |
| `hosting_capacity` | `engineering.tooling.verification.hosting_capacity` | False |
| `licensing_inventory` | `engineering.tooling.verification.licensing_inventory` | True |
| `migration_references` | `engineering.tooling.verification.migration_references` | True |
| `oaif200_reference_sweep` | `engineering.tooling.verification.oaif200_reference_sweep` | True |
| `oaif200_token_census` | `engineering.tooling.verification.oaif200_token_census` | True |
| `oaif6_vendor` | `engineering.tooling.verification.oaif6_vendor` | True |
| `oaif_governed_history` | `engineering.tooling.verification.oaif_governed_history` | False |
| `oaif_provider_graph_native` | `engineering.tooling.verification.oaif_provider_graph_native` | False |
| `oaif_revision_authority` | `engineering.tooling.verification.oaif_revision_authority` | False |
| `oaif_vendor` | `engineering.tooling.verification.oaif_vendor` | True |
| `repository_inventory` | `engineering.tooling.verification.repository_inventory` | True |
| `requirements_quality` | `engineering.tooling.verification.requirements_quality` | True |
| `source_quality` | `engineering.tooling.verification.source_quality` | True |
| `structural_coverage_gate` | `engineering.tooling.verification.structural_coverage_gate` | False |
| `test_category_gate` | `engineering.tooling.verification.test_category_gate` | True |
| `verify_release_identity` | `engineering.tooling.verification.verify_release_identity` | True |
| `verify_requirement_review` | `engineering.tooling.verification.verify_requirement_review` | True |
| `verify_source_syntax` | `engineering.tooling.verification.verify_source_syntax` | True |
| `verify_workflow_actions` | `engineering.tooling.verification.verify_workflow_actions` | True |
| `virtual_lab_campaign_verdict` | `engineering.tooling.verification.virtual_lab_campaign_verdict` | True |

## Aliases

- `('architecture', 'layering')` -> package_layering
- `('architecture', 'runtime-includes')` -> runtime_include_direction
- `('architecture', 'trace')` -> gen_architecture_traceability
- `('architecture', 'verify')` -> verify_architecture
- `('architecture', 'verify-delegation')` -> verify_component_delegation
- `('architecture', 'zonal-deployment-record')` -> export_zonal_deployment
- `('dependencies', 'audit')` -> dependency_review
- `('evidence', 'collect')` -> collect_vhl_evidence
- `('publication', 'build')` -> build_requirements_site
- `('publication', 'verify')` -> verify_site
- `('publication', 'verify-deployed')` -> verify_deployed_site
- `('quality', 'verify')` -> check_tooling_surface
- `('simulation', 'run')` -> vhl_orchestrator
- `('studio', 'install')` -> install_studio
