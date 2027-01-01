# Test and command map

Derived by `python3 -m engineering.tooling.verification.generate_test_command_map --write` from the
commands the repository's own CI definitions execute, not from prose. `--check` regenerates
and compares, so the map cannot drift away from the workflows. Issue #1214 exit evidence.

## Measured totals

| fact | value |
|---|---|
| `test_*.py` files in the tree | 754 |
| of those, under `tests/` | 704 |
| discovery rules declared in CI sources | 56 |
| suites reached by exactly one command | 332 |
| suites whose only command is the aggregate Python campaign | 312 |
| suites with no CI command | 1 |
| CI source files parsed | 140 |

## How discovery is rooted

Every `unittest discover` invocation that starts inside `tests/` passes `-t .`, which keeps
`tests/platform` from shadowing the standard-library `platform` module. That rule is enforced
by `tests/test_workflow_discovery_root.py`, which also scans the shell entry points where the
commands are executed. This map re-states the measured counts; it does not replace that gate.

## Suites per directory

| directory | suites | reached by more than one command | only through the aggregate campaign |
|---|---|---|---|
| `simulation/hardware-validation` | 1 | 0 | 0 |
| `simulation/os-profiles` | 2 | 0 | 0 |
| `simulation/peripheral-models` | 2 | 0 | 0 |
| `simulation/providers` | 1 | 0 | 0 |
| `simulation/renode` | 5 | 5 | 0 |
| `simulation/virtual-communication` | 4 | 4 | 0 |
| `simulation/virtual-lab` | 31 | 19 | 0 |
| `src/engineering` | 1 | 0 | 0 |
| `src/runtime` | 3 | 1 | 0 |
| `tests/engineering_services` | 62 | 62 | 0 |
| `tests/local_exchange` | 49 | 49 | 0 |
| `tests/platform` | 102 | 8 | 94 |
| `tests/simulation` | 207 | 207 | 0 |
| `tests/test_acceptance_no_claim_ratchet.py` | 1 | 0 | 1 |
| `tests/test_acceptance_verdict.py` | 1 | 0 | 1 |
| `tests/test_action_pin_consistency.py` | 1 | 1 | 0 |
| `tests/test_actionable_refusal_pattern.py` | 1 | 0 | 1 |
| `tests/test_advisory_drill.py` | 1 | 0 | 1 |
| `tests/test_aggregate_verification.py` | 1 | 1 | 0 |
| `tests/test_ai_assessment_review.py` | 1 | 0 | 1 |
| `tests/test_allocation_candidate_generator.py` | 1 | 0 | 1 |
| `tests/test_allocation_review_gate.py` | 1 | 1 | 0 |
| `tests/test_apache_policy.py` | 1 | 0 | 1 |
| `tests/test_approval_vocabulary.py` | 1 | 1 | 0 |
| `tests/test_architecture_relationships.py` | 1 | 0 | 1 |
| `tests/test_architecture_startup.py` | 1 | 0 | 1 |
| `tests/test_architecture_trace_report.py` | 1 | 1 | 0 |
| `tests/test_architecture_verification.py` | 1 | 0 | 1 |
| `tests/test_architecture_views.py` | 1 | 0 | 1 |
| `tests/test_assess_stakeholder_needs.py` | 1 | 0 | 1 |
| `tests/test_assessment_identities.py` | 1 | 1 | 0 |
| `tests/test_assessment_pin_verification.py` | 1 | 1 | 0 |
| `tests/test_assessment_reconciliation.py` | 1 | 0 | 1 |
| `tests/test_automation_surface_pins.py` | 1 | 1 | 0 |
| `tests/test_b01_runtime_core_inventory.py` | 1 | 0 | 1 |
| `tests/test_b02_native_contract_gate.py` | 1 | 0 | 1 |
| `tests/test_b03_composition_gate_caller.py` | 1 | 0 | 1 |
| `tests/test_b03_distributed_composition.py` | 1 | 0 | 1 |
| `tests/test_b03_lifecycle_transitions.py` | 1 | 0 | 1 |
| `tests/test_b04_resource_budget.py` | 1 | 0 | 1 |
| `tests/test_b04_timing_campaign.py` | 1 | 0 | 1 |
| `tests/test_b04_virtual_workload_stress.py` | 1 | 0 | 1 |
| `tests/test_b05_cyclic_exchange.py` | 1 | 0 | 1 |
| `tests/test_b05_iso_tp.py` | 1 | 0 | 1 |
| `tests/test_b05_lin_schedule.py` | 1 | 0 | 1 |
| `tests/test_b05_someip_discovery.py` | 1 | 0 | 1 |
| `tests/test_b06_capability_discovery.py` | 1 | 0 | 1 |
| `tests/test_b06_execution_classifier.py` | 1 | 0 | 1 |
| `tests/test_b06_os_profile_validation.py` | 1 | 0 | 1 |
| `tests/test_b06_platform_manifest.py` | 1 | 0 | 1 |
| `tests/test_b07_fault_models.py` | 1 | 0 | 1 |
| `tests/test_b07_orchestration.py` | 1 | 0 | 1 |
| `tests/test_b07_peripheral_model_inventory.py` | 1 | 0 | 1 |
| `tests/test_b08_diagnostic_catalog_contract.py` | 1 | 0 | 1 |
| `tests/test_b08_persistence_regression_campaign.py` | 1 | 0 | 1 |
| `tests/test_b08_update_lifecycle_campaign.py` | 1 | 0 | 1 |
| `tests/test_b09_artifact_reuse.py` | 1 | 0 | 1 |
| `tests/test_b09_pipeline_stages.py` | 1 | 0 | 1 |
| `tests/test_b09_pipeline_trace_impact.py` | 1 | 0 | 1 |
| `tests/test_b09_two_environment_workflow.py` | 1 | 0 | 1 |
| `tests/test_b10_ai_boundary_native.py` | 1 | 0 | 1 |
| `tests/test_b10_assurance_quality.py` | 1 | 0 | 1 |
| `tests/test_baseline_approval.py` | 1 | 0 | 1 |
| `tests/test_bidirectional_trace.py` | 1 | 1 | 0 |
| `tests/test_branch_coverage_gate.py` | 1 | 0 | 1 |
| `tests/test_build_requirements_site.py` | 1 | 0 | 1 |
| `tests/test_change_history_migration.py` | 1 | 0 | 1 |
| `tests/test_check_release_evidence.py` | 1 | 0 | 1 |
| `tests/test_checkout_anchor_ledger.py` | 1 | 0 | 1 |
| `tests/test_ci_artifact_manifest.py` | 1 | 0 | 1 |
| `tests/test_clause_review_verifier.py` | 1 | 1 | 0 |
| `tests/test_committee_ballot.py` | 1 | 0 | 1 |
| `tests/test_compare_release_artifacts.py` | 1 | 1 | 0 |
| `tests/test_completion_inventory.py` | 1 | 0 | 1 |
| `tests/test_component_delegation_gate.py` | 1 | 1 | 0 |
| `tests/test_component_ownership_registry_gate.py` | 1 | 0 | 1 |
| `tests/test_configuration_snapshot.py` | 1 | 0 | 1 |
| `tests/test_corpus_dispositions.py` | 1 | 0 | 1 |
| `tests/test_corpus_recount.py` | 1 | 0 | 1 |
| `tests/test_coverage_measurement_gate.py` | 1 | 1 | 0 |
| `tests/test_data_subject_inventory.py` | 1 | 0 | 1 |
| `tests/test_declaration_conformance_fixtures.py` | 1 | 0 | 1 |
| `tests/test_deep_obligation_trace.py` | 1 | 1 | 0 |
| `tests/test_dependency_advisories.py` | 1 | 0 | 1 |
| `tests/test_dependency_aggregate_pagination.py` | 1 | 0 | 1 |
| `tests/test_dependency_apt_snapshot.py` | 1 | 0 | 1 |
| `tests/test_dependency_asset_distribution.py` | 1 | 0 | 1 |
| `tests/test_dependency_campaign_pins.py` | 1 | 0 | 1 |
| `tests/test_dependency_commonapi_qualification.py` | 1 | 0 | 1 |
| `tests/test_dependency_cycles.py` | 1 | 0 | 1 |
| `tests/test_dependency_import_usage.py` | 1 | 0 | 1 |
| `tests/test_dependency_native_cycles.py` | 1 | 0 | 1 |
| `tests/test_dependency_native_sbom.py` | 1 | 0 | 1 |
| `tests/test_dependency_python_lock.py` | 1 | 0 | 1 |
| `tests/test_dependency_qemu_provisioning.py` | 1 | 0 | 1 |
| `tests/test_dependency_review.py` | 1 | 0 | 1 |
| `tests/test_dependency_sbom.py` | 1 | 0 | 1 |
| `tests/test_dependency_sbom_ci.py` | 1 | 1 | 0 |
| `tests/test_dependency_shared_provisioning.py` | 1 | 0 | 1 |
| `tests/test_dependency_source_identity.py` | 1 | 0 | 1 |
| `tests/test_detailed_design_trace.py` | 1 | 0 | 1 |
| `tests/test_distribution_packaging.py` | 1 | 1 | 0 |
| `tests/test_docs_citation_integrity.py` | 1 | 0 | 1 |
| `tests/test_duplicate_key_rejector_ledger.py` | 1 | 0 | 1 |
| `tests/test_duplication_baseline_gate.py` | 1 | 0 | 1 |
| `tests/test_duplication_review.py` | 1 | 0 | 1 |
| `tests/test_e01_contract_parity.py` | 1 | 1 | 0 |
| `tests/test_e02_oaif_authority_reproducible.py` | 1 | 0 | 1 |
| `tests/test_e02_oaif_consumer.py` | 1 | 0 | 1 |
| `tests/test_e02_oaif_contract_surface.py` | 1 | 0 | 1 |
| `tests/test_e04_project_identity.py` | 1 | 0 | 1 |
| `tests/test_e06_lifecycle_campaign.py` | 1 | 0 | 1 |
| `tests/test_e07_reference_host.py` | 1 | 0 | 1 |
| `tests/test_edition6_boundary_vectors.py` | 1 | 0 | 1 |
| `tests/test_edition6_candidate.py` | 1 | 1 | 0 |
| `tests/test_edition6_observation_identity.py` | 1 | 0 | 1 |
| `tests/test_edition6_projection_identity.py` | 1 | 0 | 1 |
| `tests/test_edition6_responsibility_map.py` | 1 | 0 | 1 |
| `tests/test_edition6_reverse_lookup.py` | 1 | 0 | 1 |
| `tests/test_edition6_timing_boundary.py` | 1 | 0 | 1 |
| `tests/test_engineering_test_reach.py` | 1 | 0 | 1 |
| `tests/test_execution_benchmark_report.py` | 1 | 0 | 1 |
| `tests/test_execution_evidence.py` | 1 | 0 | 1 |
| `tests/test_execution_ledger.py` | 1 | 0 | 1 |
| `tests/test_experience_browser.py` | 1 | 0 | 1 |
| `tests/test_free_quota_gate.py` | 1 | 1 | 0 |
| `tests/test_freeze_readiness_gate.py` | 1 | 1 | 0 |
| `tests/test_gap_analysis_report.py` | 1 | 0 | 1 |
| `tests/test_gate_diagnostics.py` | 1 | 0 | 1 |
| `tests/test_gate_restoration.py` | 1 | 0 | 1 |
| `tests/test_generate_test_command_map.py` | 1 | 0 | 1 |
| `tests/test_genesis_capture.py` | 1 | 1 | 0 |
| `tests/test_genesis_command_surface.py` | 1 | 0 | 1 |
| `tests/test_genesis_deployment.py` | 1 | 0 | 1 |
| `tests/test_genesis_diagnostics.py` | 1 | 0 | 1 |
| `tests/test_genesis_journey.py` | 1 | 0 | 1 |
| `tests/test_genesis_network_launch.py` | 1 | 1 | 0 |
| `tests/test_genesis_network_session.py` | 1 | 0 | 1 |
| `tests/test_genesis_reference_scenario.py` | 1 | 0 | 1 |
| `tests/test_genesis_refusal_texts.py` | 1 | 0 | 1 |
| `tests/test_genesis_scenario.py` | 1 | 0 | 1 |
| `tests/test_genesis_topology_identity.py` | 1 | 0 | 1 |
| `tests/test_genesis_virtual_replacement.py` | 1 | 0 | 1 |
| `tests/test_governance_review.py` | 1 | 0 | 1 |
| `tests/test_h0_reconciliation.py` | 1 | 0 | 1 |
| `tests/test_header_status_surface.py` | 1 | 1 | 0 |
| `tests/test_hosting_capacity.py` | 1 | 1 | 0 |
| `tests/test_identity_grammar_census.py` | 1 | 0 | 1 |
| `tests/test_implementation_assessment.py` | 1 | 1 | 0 |
| `tests/test_implementation_register.py` | 1 | 0 | 1 |
| `tests/test_independence_declaration_pin.py` | 1 | 1 | 0 |
| `tests/test_independent_review_pack.py` | 1 | 0 | 1 |
| `tests/test_interface_package_inventory.py` | 1 | 0 | 1 |
| `tests/test_interfaces_coverage_integrity.py` | 1 | 0 | 1 |
| `tests/test_interfaces_delivery_contract.py` | 1 | 0 | 1 |
| `tests/test_interfaces_schema_package.py` | 1 | 1 | 0 |
| `tests/test_lab_entrypoint_preamble.py` | 1 | 0 | 1 |
| `tests/test_licensing_inventory.py` | 1 | 1 | 0 |
| `tests/test_master_rtm.py` | 1 | 1 | 0 |
| `tests/test_master_task_register_bootstrap.py` | 1 | 0 | 1 |
| `tests/test_master_task_register_updates.py` | 1 | 0 | 1 |
| `tests/test_md_d1_runtime_hardening.py` | 1 | 0 | 1 |
| `tests/test_merge_assessment_batches.py` | 1 | 0 | 1 |
| `tests/test_migration_references.py` | 1 | 1 | 0 |
| `tests/test_model_scope_gate.py` | 1 | 0 | 1 |
| `tests/test_module_forward.py` | 1 | 0 | 1 |
| `tests/test_module_size_ledger.py` | 1 | 0 | 1 |
| `tests/test_native_evidence.py` | 1 | 1 | 0 |
| `tests/test_native_sdk_surface.py` | 1 | 1 | 0 |
| `tests/test_native_source_anchors.py` | 1 | 1 | 0 |
| `tests/test_need_review.py` | 1 | 1 | 0 |
| `tests/test_oaif200_binding_catalog_accounting.py` | 1 | 1 | 0 |
| `tests/test_oaif200_legacy_token_adjudication.py` | 1 | 1 | 0 |
| `tests/test_oaif6_conformance_corpus.py` | 1 | 0 | 1 |
| `tests/test_oaif6_data_projection.py` | 1 | 1 | 0 |
| `tests/test_oaif6_health_stream.py` | 1 | 1 | 0 |
| `tests/test_oaif6_interop_ledger.py` | 1 | 0 | 1 |
| `tests/test_oaif6_peer_session.py` | 1 | 1 | 0 |
| `tests/test_oaif6_vendor_navigation.py` | 1 | 0 | 1 |
| `tests/test_oaif_canonical_core.py` | 1 | 0 | 1 |
| `tests/test_oaif_consumer_review.py` | 1 | 0 | 1 |
| `tests/test_oaif_model_field_tables.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_admission.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_composition.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_domain_catalog.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_encoding.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_interactions.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_measurement_document.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_module_package.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_representations.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_semantics.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_timing.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_value_document.py` | 1 | 0 | 1 |
| `tests/test_oaif_native_values.py` | 1 | 0 | 1 |
| `tests/test_oaif_validate_keywords.py` | 1 | 0 | 1 |
| `tests/test_oaif_vendor_subset.py` | 1 | 0 | 1 |
| `tests/test_oaif_yaml_subset_dialect.py` | 1 | 0 | 1 |
| `tests/test_offline_gate_selection_parity.py` | 1 | 0 | 1 |
| `tests/test_output_policy.py` | 1 | 0 | 1 |
| `tests/test_outreach_gate.py` | 1 | 1 | 0 |
| `tests/test_overview_claims.py` | 1 | 0 | 1 |
| `tests/test_owner_decisions.py` | 1 | 1 | 0 |
| `tests/test_p01_interactive.py` | 1 | 0 | 1 |
| `tests/test_package_layering.py` | 1 | 1 | 0 |
| `tests/test_physical_sourcing_inventory.py` | 1 | 1 | 0 |
| `tests/test_portal_claims.py` | 1 | 1 | 0 |
| `tests/test_prerequisite_doctor.py` | 1 | 0 | 1 |
| `tests/test_project_work_plan.py` | 1 | 0 | 1 |
| `tests/test_provider_pair_audit.py` | 1 | 0 | 1 |
| `tests/test_public_comment_review.py` | 1 | 0 | 1 |
| `tests/test_public_engineering_evidence.py` | 1 | 0 | 1 |
| `tests/test_publication_consistency.py` | 1 | 0 | 1 |
| `tests/test_python_api_compatibility.py` | 1 | 1 | 0 |
| `tests/test_quality_gate_cli.py` | 1 | 0 | 1 |
| `tests/test_quality_measurements.py` | 1 | 0 | 1 |
| `tests/test_raise_message_census.py` | 1 | 0 | 1 |
| `tests/test_reference_host_benchmark_record.py` | 1 | 0 | 1 |
| `tests/test_release_version_consistency.py` | 1 | 0 | 1 |
| `tests/test_repository_inventory.py` | 1 | 1 | 0 |
| `tests/test_repository_naming.py` | 1 | 1 | 0 |
| `tests/test_requirement_review_basis.py` | 1 | 1 | 0 |
| `tests/test_requirement_volatility.py` | 1 | 0 | 1 |
| `tests/test_requirements_approval_anchor.py` | 1 | 0 | 1 |
| `tests/test_requirements_quality.py` | 1 | 1 | 0 |
| `tests/test_requirements_verifier.py` | 1 | 0 | 1 |
| `tests/test_retention.py` | 1 | 0 | 1 |
| `tests/test_reusable_caller_shape.py` | 1 | 0 | 1 |
| `tests/test_reuse_coverage.py` | 1 | 1 | 0 |
| `tests/test_review_context_findings.py` | 1 | 1 | 0 |
| `tests/test_review_inventory.py` | 1 | 1 | 0 |
| `tests/test_review_provenance_truth.py` | 1 | 0 | 1 |
| `tests/test_review_register_currency.py` | 1 | 1 | 0 |
| `tests/test_rt001_zephyr_audit_carrier.py` | 1 | 0 | 1 |
| `tests/test_runtime_include_direction.py` | 1 | 0 | 1 |
| `tests/test_scenario_snapshot.py` | 1 | 0 | 1 |
| `tests/test_site_verification.py` | 1 | 0 | 1 |
| `tests/test_skip_budget.py` | 1 | 0 | 1 |
| `tests/test_source_discovery_inventory.py` | 1 | 0 | 1 |
| `tests/test_source_quality.py` | 1 | 0 | 1 |
| `tests/test_source_quality_screening.py` | 1 | 1 | 0 |
| `tests/test_stakeholder_evidence_register.py` | 1 | 0 | 1 |
| `tests/test_structural_coverage_gate.py` | 1 | 0 | 1 |
| `tests/test_studio_edition6_parity.py` | 1 | 0 | 1 |
| `tests/test_studio_install.py` | 1 | 0 | 1 |
| `tests/test_studio_operation_matrix.py` | 1 | 0 | 1 |
| `tests/test_studio_pin_shared_gate.py` | 1 | 0 | 1 |
| `tests/test_studio_portable.py` | 1 | 0 | 1 |
| `tests/test_studio_portal_link.py` | 1 | 1 | 0 |
| `tests/test_substitution_comparison.py` | 1 | 0 | 1 |
| `tests/test_supplier_responsibility_gate.py` | 1 | 0 | 1 |
| `tests/test_technology_change_review.py` | 1 | 0 | 1 |
| `tests/test_terminology_inventory.py` | 1 | 1 | 0 |
| `tests/test_test_category_gate.py` | 1 | 0 | 1 |
| `tests/test_timing_dependency.py` | 1 | 0 | 1 |
| `tests/test_tooling_catalog_reachability.py` | 1 | 0 | 1 |
| `tests/test_tooling_layout.py` | 1 | 1 | 0 |
| `tests/test_typed_cbor_profile.py` | 1 | 0 | 1 |
| `tests/test_unit_execution_record.py` | 1 | 1 | 0 |
| `tests/test_update_authorization_binding.py` | 1 | 0 | 1 |
| `tests/test_validation_plan.py` | 1 | 0 | 1 |
| `tests/test_verdict_surface.py` | 1 | 0 | 1 |
| `tests/test_verification_commit_pins.py` | 1 | 1 | 0 |
| `tests/test_verify_source_syntax.py` | 1 | 0 | 1 |
| `tests/test_version_authority.py` | 1 | 0 | 1 |
| `tests/test_version_authority_reconciliation.py` | 1 | 0 | 1 |
| `tests/test_vhl_completion_dashboard.py` | 1 | 0 | 1 |
| `tests/test_vhl_host_models.py` | 1 | 0 | 1 |
| `tests/test_vhl_infrastructure.py` | 1 | 1 | 0 |
| `tests/test_vhl_integrity.py` | 1 | 1 | 0 |
| `tests/test_vhl_observation.py` | 1 | 1 | 0 |
| `tests/test_vhl_orchestrator.py` | 1 | 1 | 0 |
| `tests/test_vhl_trace.py` | 1 | 1 | 0 |
| `tests/test_virtual_lab_campaign_verdict.py` | 1 | 0 | 1 |
| `tests/test_virtual_lab_surface.py` | 1 | 0 | 1 |
| `tests/test_website_i18n.py` | 1 | 0 | 1 |
| `tests/test_workflow_actions.py` | 1 | 1 | 0 |
| `tests/test_workflow_discovery_root.py` | 1 | 0 | 1 |
| `tests/test_workflow_history_depth.py` | 1 | 0 | 1 |
| `tests/test_workflow_test_refs.py` | 1 | 0 | 1 |
| `tests/test_workflow_triggers.py` | 1 | 1 | 0 |
| `tests/test_wp04_evolution.py` | 1 | 0 | 1 |
| `tests/test_wp04_input_rigor.py` | 1 | 0 | 1 |
| `tests/test_wp04_unit_range.py` | 1 | 0 | 1 |
| `tests/test_wp13_evolution_cases.py` | 1 | 0 | 1 |
| `tests/test_wp13_export_reimport.py` | 1 | 0 | 1 |
| `tests/test_wp13_extensions.py` | 1 | 0 | 1 |
| `tests/test_wp13_gate_scoring.py` | 1 | 0 | 1 |
| `tests/test_wp13_matrix_gate.py` | 1 | 0 | 1 |
| `tests/test_wp13_paired_admission.py` | 1 | 0 | 1 |
| `tests/test_wp13_review_values.py` | 1 | 0 | 1 |
| `tests/test_wp13_semantic_cases.py` | 1 | 0 | 1 |
| `tests/test_wp13_session_replay.py` | 1 | 0 | 1 |
| `tests/test_wp14_register_binding.py` | 1 | 0 | 1 |
| `tests/test_wp_completion_register.py` | 1 | 0 | 1 |
| `tests/test_zero_legacy_inventory_consistency.py` | 1 | 0 | 1 |
| `tests/test_zonal_deployment_record.py` | 1 | 0 | 1 |
| `tests/traceability` | 1 | 0 | 1 |

## Discovery rules in CI

| start | top | pattern | declared in |
|---|---|---|---|
| `tests` | `` | `test_*.py` | `.github/scripts/full-python-campaign.sh` |
| `simulation/virtual-lab/tests` | `simulation/virtual-lab/tests` | `test_*.py` | `.github/workflows/smoke-test.yml (glob)` |
| `tests/simulation` | `` | `test_canopen_dimensions.py` | `.github/workflows/verify-canopen-virtual.yml` |
| `tests/simulation` | `` | `test_communication_canopen.py` | `.github/workflows/verify-canopen-virtual.yml` |
| `tests/simulation` | `` | `test_communication_canxl.py` | `.github/workflows/verify-canxl-virtual.yml` |
| `tests/engineering_services` | `` | `test_*.py` | `.github/workflows/verify-engineering-services.yml` |
| `tests/simulation` | `` | `test_communication_flexray.py` | `.github/workflows/verify-flexray-silkit.yml` |
| `tests/simulation` | `` | `test_flexray_dimensions.py` | `.github/workflows/verify-flexray-silkit.yml` |
| `tests/simulation` | `` | `test_isobus_dimensions.py` | `.github/workflows/verify-isobus-virtual.yml` |
| `tests/simulation` | `` | `test_isobus_gateway.py` | `.github/workflows/verify-isobus-virtual.yml` |
| `tests/simulation` | `` | `test_communication_isotp.py` | `.github/workflows/verify-isotp-virtual.yml` |
| `tests/simulation` | `` | `test_diagnostic_isotp.py` | `.github/workflows/verify-isotp-virtual.yml` |
| `tests/simulation` | `` | `test_isotp_dimensions.py` | `.github/workflows/verify-isotp-virtual.yml` |
| `tests/simulation` | `` | `test_communication_j1939.py` | `.github/workflows/verify-j1939-virtual.yml` |
| `tests/simulation` | `` | `test_j1939_dimensions.py` | `.github/workflows/verify-j1939-virtual.yml` |
| `tests/local_exchange` | `` | `test_*.py` | `.github/workflows/verify-local-engineering.yml` |
| `src/runtime/core/bindings/canfd` | `src/runtime/core/bindings/canfd` | `test_verify_metrics.py` | `.github/workflows/verify-native-binding.yml` |
| `simulation/virtual-communication` | `simulation/virtual-communication` | `test_*.py` | `.github/workflows/verify-native-core.yml` |
| `simulation/virtual-communication` | `simulation/virtual-communication` | `test_bus_campaign.py` | `.github/workflows/verify-native-core.yml` |
| `src/runtime/core/zephyr` | `src/runtime/core/zephyr` | `test_verify_execution_dependencies.py` | `.github/workflows/verify-native-core.yml` |
| `tests` | `` | `test_coverage_measurement_gate.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_free_quota_gate.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_freeze_readiness_gate.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_hosting_capacity.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_master_rtm.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_need_review.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_outreach_gate.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_physical_sourcing_inventory.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_source_quality_screening.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests` | `` | `test_verification_commit_pins.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests/simulation` | `` | `test_can_*.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests/simulation` | `` | `test_communication_socketcan.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `tests/simulation` | `` | `test_socketcan_frame_dimensions.py` | `.github/workflows/verify-offline-review-gates.yml` |
| `simulation/hardware-validation` | `simulation/hardware-validation` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `simulation/os-profiles` | `simulation/os-profiles` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `simulation/os-profiles/linux-virt` | `simulation/os-profiles/linux-virt` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `simulation/peripheral-models/i3c-qemu` | `simulation/peripheral-models/i3c-qemu` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `simulation/peripheral-models/native-media` | `simulation/peripheral-models/native-media` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `simulation/renode` | `simulation/renode` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `simulation/virtual-lab/models/vehicle-plant` | `simulation/virtual-lab/models/vehicle-plant` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `simulation/virtual-lab/verification` | `simulation/virtual-lab/verification` | `test_*.py` | `.github/workflows/verify-renode-host.yml` |
| `tests` | `` | `test_vhl_infrastructure.py` | `.github/workflows/verify-renode.yml` |
| `tests` | `` | `test_vhl_integrity.py` | `.github/workflows/verify-renode.yml` |
| `tests` | `` | `test_vhl_observation.py` | `.github/workflows/verify-renode.yml` |
| `tests` | `` | `test_vhl_orchestrator.py` | `.github/workflows/verify-renode.yml` |
| `tests` | `` | `test_vhl_trace.py` | `.github/workflows/verify-renode.yml` |
| `simulation/providers/runtime-lockstep` | `simulation/providers/runtime-lockstep` | `test_verify_native_runtime.py` | `.github/workflows/verify-synchronized-simulation.yml` |
| `tests/simulation` | `` | `test_*.py` | `.github/workflows/verify-vehicle-demonstrator.yml` |
| `simulation/virtual-lab/target-boot` | `simulation/virtual-lab/target-boot` | `test_*.py` | `.github/workflows/verify-vhl-target-boot.yml` |
| `simulation/virtual-communication` | `simulation/virtual-communication` | `test_*.py` | `.github/workflows/virtual-communication-demo.yml` |
| `simulation/virtual-lab/target-boot` | `simulation/virtual-lab/target-boot` | `test_*.py` | `docker/entrypoint.sh` |
| `tests` | `` | `test_vhl_infrastructure.py` | `docker/entrypoint.sh` |
| `tests` | `` | `test_vhl_integrity.py` | `docker/entrypoint.sh` |
| `tests` | `` | `test_vhl_observation.py` | `docker/entrypoint.sh` |
| `tests` | `` | `test_vhl_orchestrator.py` | `docker/entrypoint.sh` |
| `tests` | `` | `test_vhl_trace.py` | `docker/entrypoint.sh` |

## Suites with no CI command

- `src/engineering/tooling/verification/test_category_gate.py` - exempt, not a suite: a verification CLI whose subject is the positive/negative/boundary test-category plan, not a suite; its own behaviour is exercised by tests/test_test_category_gate.py.
Every other `test_*.py` in the tree is reached by at least one command above; the full
per-suite executor list is in `test-command-map.json`.

## Limits of this map

- It is static. Specifiers assembled at runtime, `--test-name-pattern` style subsetting and
  job-level `if:` conditions are not modelled, so a listed command can still be skipped by a
  workflow guard.
- Reaching a suite is not the same as executing it: the heavyweight aggregate campaign job is
  the only executor for the count shown above, so its prerequisites bound how much of the
  inventory produces evidence in a given run.
- Coverage is measured and carries a committed floor of 2.6 percent.
  `pyproject.toml` declares `[tool.coverage.run]` and
  `.github/dependencies/verification-requirements.txt` pins `coverage==7.16.2`.
  The `verify-coverage-ratchet` job of `verify-offline-review-gates.yml` installs
  that lock and runs `engineering.tooling.quality.measure_coverage --check`, so a
  committed floor that drops is a red consolidated run.
  `src/engineering/tooling/quality/coverage-floor.json` records status `MEASURED` with
  a floor of `2.6` percent adopted from a measured `2.64` percent; the gate refuses rather than inventing a number, so the published
  figure moves only when an admitted run ratchets the floor upward.
Nothing in `.github/` runs the `coverage` CLI directly (`-m coverage`, `pytest-cov`,
`--cov`) because the measurement is driven through that module, and the one
`--coverage` occurrence in `verify-native-core.yml` is the C `gcov` compiler flag
over a single translation unit — a separate scope with no threshold asserted.
