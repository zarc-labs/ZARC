# SPDX-License-Identifier: Apache-2.0
"""Explicit inventory of engineering tools and their command entry points."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    domain: str
    module: str
    executable: bool


# Every registered operation has exactly one canonical implementation.
#
# ``executable`` states one thing only: the registered module has a real
# ``if __name__ == "__main__":`` guard and is therefore safe to hand to the
# unified dispatcher. ``False`` means the module is a library or a report
# helper with no command behaviour of its own, so the dispatcher must refuse
# it rather than spawn a process that does nothing.
#
# The flag is authored rather than computed at import time: importing this
# catalog must not touch the filesystem, because the installed wheel surface
# uses it. Its truth is therefore enforced by a gate instead of by trust --
# tests/test_tooling_catalog_reachability.py reconciles every entry against
# the guard actually present in the module, in both directions, and
# python -m engineering quality check-tooling-surface additionally fails on a
# guarded module that the catalog omits.
TOOLS = {
    # The single OAIF release this build consumes is crosschecked from installed package data:
    # re-hashed corpus bytes, every vendored example against the schema beside it, then the
    # interface semantics model.py restates. Replaces the retired `contract` entry that read a
    # 4.0.0 dialect directory the pinned release no longer contains, and `check_oaif2_contract`,
    # which crosschecked a 2.0.0 pin through a sibling checkout.
    "contract": Tool("oaif", "engineering.tooling.verification.check_oaif_contract", True),
    # "Which OAIF is this build against, and do the bytes agree?" -- the consumer-side counterpart
    # to `oaif6_vendor --check`, which re-derives the record from the upstream commit.
    "authority": Tool("oaif", "engineering.tooling.verification.check_oaif_authority", True),
    # "Does one declared automotive stack survive the contract, the binding rows, the zonal placement
    # and the ABI leg together -- and does the report claim no more than the registers carry?" The
    # composition is `engineering.platform.automotive_stack`; this is the command surface over it, and
    # the only place the cited requirement IDs are read back against requirements.csv and trace.csv.
    # Exit 0 means coherent and over-claiming nothing, never that the stack is qualified.
    "automotive_stack": Tool("oaif", "engineering.tooling.verification.check_automotive_stack", True),
    # "How many cases does the pinned reference corpus actually carry, and which of them did ZARC
    # execute?" -- the recount the WP13 closing mandate asked for, parsed from the vendored bytes and
    # compared with the committed census record. Read-only in both modes: `--check` writes nothing and
    # exits 1 on any disagreement, `--show` prints the recount to stdout. A count is not a
    # conformance claim and an upstream validator pass is never product evidence; the record says
    # which rows name a ZARC test line and which are upstream-only.
    "oaif6_corpus_census": Tool("oaif", "engineering.tooling.verification.oaif6_corpus_census", True),
    # The GENESIS OAIF edition-6 command surface: thin forwards (engineering.tooling.module_forward)
    # onto the underlying modules' own argparse front ends, registered here so the capability is
    # reachable through `zarc oaif ...` instead of only by a hand-typed `python -m` path. Each command
    # prints the underlying module's JSON verbatim, including its NOT RUN / NOT_ESTABLISHED status
    # tokens, and refuses (exit 2) without a caller-provisioned pinned verifier environment.
    "oaif6_candidate": Tool("oaif", "engineering.tooling.verification.oaif6_candidate", True),
    "oaif6_can_binding": Tool("oaif", "engineering.tooling.verification.oaif6_can_binding", True),
    "oaif6_data_projection": Tool("oaif", "engineering.tooling.verification.oaif6_data_projection", True),
    "assess_stakeholder_needs": Tool("requirements", "engineering.tooling.requirements.assess_stakeholder_needs", True),
    "check_need_review": Tool("requirements", "engineering.tooling.requirements.check_need_review", True),
    "gen_allocation_rules": Tool("requirements", "engineering.tooling.requirements.gen_allocation_rules", True),
    "generate_validation_plan": Tool("requirements", "engineering.tooling.requirements.generate_validation_plan", True),
    "requirement_volatility": Tool("requirements", "engineering.tooling.requirements.requirement_volatility", True),
    "stakeholder_evidence_register": Tool("requirements", "engineering.tooling.requirements.stakeholder_evidence_register", True),
    "gen_architecture_traceability": Tool("architecture", "engineering.tooling.architecture.gen_architecture_traceability", True),
    # "Does the committed machine-readable zonal deployment still equal what the platform reviewers
    # derive from automotive_stack.REFERENCE_STACK?" Regenerates docs/architecture/zonal/ and refuses
    # byte drift, an absent record, an unexpected sibling file, and any movement of a fail-closed
    # token (DECLARED_ONLY, NOT_QUALIFIED, NOT_AUTHORIZED, NOT RUN, evidence=declared). `--check`
    # writes nothing; `--write` publishes. Exit 0 is byte agreement only -- never a qualification, and
    # never a claim that a requirement's evidence has been run.
    "export_zonal_deployment": Tool("architecture", "engineering.tooling.architecture.export_zonal_deployment", True),
    "verify_architecture": Tool("architecture", "engineering.tooling.architecture.verify_architecture", True),
    "verify_clause_review": Tool("architecture", "engineering.tooling.architecture.verify_clause_review", True),
    "verify_allocation_review": Tool("architecture", "engineering.tooling.architecture.verify_allocation_review", True),
    "verify_component_delegation": Tool("architecture", "engineering.tooling.architecture.verify_component_delegation", True),
    "check_detailed_design_trace": Tool("architecture", "engineering.tooling.architecture.check_detailed_design_trace", True),
    "package_layering": Tool("architecture", "engineering.tooling.architecture.package_layering", True),
    # The C-side counterpart of `package_layering`, which only ever measured Python imports:
    # a `#include` direction census over `src/runtime/` against the ARC-006 layer table
    # [Z1-009]. Guarded module, so it is a real command.
    "runtime_include_direction": Tool("architecture", "engineering.tooling.architecture.runtime_include_direction", True),
    "architecture_relationships": Tool("architecture", "engineering.tooling.architecture.architecture_relationships", False),
    "verify_architecture_views": Tool("architecture", "engineering.tooling.architecture.verify_architecture_views", False),
    # The executable form of step 2 of `docs/verification/dependency-exact-main-closure.md`, which
    # until now was prose. Sibling of `aggregate_verification`, which *produces* the summary this reads.
    "verify_exact_main_summary": Tool("verification", "engineering.tooling.verification.verify_exact_main_summary", True),
    "aggregate_verification": Tool("verification", "engineering.tooling.verification.aggregate_verification", True),
    "check_oaif_consumer_review": Tool("verification", "engineering.tooling.verification.check_oaif_consumer_review", True),
    "check_oaif_governed_history": Tool("verification", "engineering.tooling.verification.check_oaif_governed_history", True),
    "check_oaif_numeric": Tool("verification", "engineering.tooling.verification.check_oaif_numeric", True),
    "oaif_governed_history": Tool("verification", "engineering.tooling.verification.oaif_governed_history", False),
    "oaif_provider_graph_native": Tool("verification", "engineering.tooling.verification.oaif_provider_graph_native", False),
    "oaif_vendor": Tool("verification", "engineering.tooling.verification.oaif_vendor", True),
    # Re-derives the one authority record this build reads -- `authority.json` and the vendored
    # corpus behind it -- from the pinned upstream commit. `--check` refuses drift and refuses to
    # vendor from a dirty checkout, so it is a real command rather than a generator script.
    "oaif6_vendor": Tool("verification", "engineering.tooling.verification.oaif6_vendor", True),
    # A pointer module, not a command: it carries no `__main__` guard, so the flag says False.
    # It still sits at command-shaped depth under tooling/verification/, which is where the
    # surface gate requires an entry.
    "oaif_revision_authority": Tool("verification", "engineering.tooling.verification.oaif_revision_authority", False),
    # The RI-13 legacy format-token census and adjudication gate: a real command, because it
    # prints the census as JSON and `--check` re-derives the adjudication register at
    # docs/governance/oaif-200-legacy-format-tokens-2026-12-19.json. Guarded, so True.
    # tests/test_oaif200_legacy_token_adjudication.py also imports census() and TOKEN_RE from it.
    "oaif200_token_census": Tool("verification", "engineering.tooling.verification.oaif200_token_census", True),
    # The cross-repo documentation reference resolver behind the OAIF 2.0.0 sweep: a real
    # command, because it reports dangling relative links and floating branch citations over
    # tracked sources and publishes the JSON inventory with --json. Guarded, so True.
    "oaif200_reference_sweep": Tool("verification", "engineering.tooling.verification.oaif200_reference_sweep", True),
    "check_release_evidence": Tool("verification", "engineering.tooling.verification.check_release_evidence", True),
    "check_ctest_scope": Tool("verification", "engineering.tooling.verification.check_ctest_scope", True),
    "compare_release_artifacts": Tool("verification", "engineering.tooling.verification.compare_release_artifacts", True),
    "declaration_conformance_fixtures": Tool("verification", "engineering.tooling.verification.declaration_conformance_fixtures", True),
    "header_status_surface": Tool("verification", "engineering.tooling.verification.header_status_surface", True),
    "test_category_gate": Tool("verification", "engineering.tooling.verification.test_category_gate", True),
    "generate_test_command_map": Tool("verification", "engineering.tooling.verification.generate_test_command_map", True),
    # The Z-08 automation-surface content-integrity gate: `--write` publishes
    # docs/governance/automation-surface-pin-register.json from the workflow surface
    # derived from `main-verification.yml`, and `--check` re-derives it and refuses any
    # drift. Guarded, so True. The register is "pinned, not reviewed": it asserts
    # content integrity only and must never be read as review coverage.
    "automation_surface_pins": Tool("verification", "engineering.tooling.verification.automation_surface_pins", True),
    "verify_source_syntax": Tool("verification", "engineering.tooling.verification.verify_source_syntax", True),
    "check_verification_commit_pins": Tool("verification", "engineering.tooling.verification.check_verification_commit_pins", True),
    "verify_workflow_actions": Tool("verification", "engineering.tooling.verification.verify_workflow_actions", True),
    "virtual_lab_campaign_verdict": Tool("verification", "engineering.tooling.verification.virtual_lab_campaign_verdict", True),
    "source_quality": Tool("verification", "engineering.tooling.verification.source_quality", True),
    "duplication_review": Tool("verification", "engineering.tooling.verification.duplication_review", True),
    "requirements_quality": Tool("verification", "engineering.tooling.verification.requirements_quality", True),
    "licensing_inventory": Tool("verification", "engineering.tooling.verification.licensing_inventory", True),
    "repository_inventory": Tool("verification", "engineering.tooling.verification.repository_inventory", True),
    "migration_references": Tool("verification", "engineering.tooling.verification.migration_references", True),
    # Reconciles the `pyproject.toml` declared version against the release-shaped tag
    # namespace on origin and against the published Release record
    # (`docs/governance/release-identity-2026-12-25.json`); a disagreement exits 1 unless a
    # non-expired OPEN/OWNER deviation carries it. It is a record-and-refuse checker, never
    # a release tool: it cannot tag, edit a Release, upload an asset or sign. The module has
    # a top-level `__main__` guard and an argparse front end (`--record`, `--live`), so it is
    # a real command; `--live` only reads the Releases API.
    "verify_release_identity": Tool("verification", "engineering.tooling.verification.verify_release_identity", True),
    "acceptance_verdict": Tool("verification", "engineering.tooling.verification.acceptance_verdict", False),
    "ai_assessment_review": Tool("verification", "engineering.tooling.verification.ai_assessment_review", False),
    "branch_coverage_gate": Tool("verification", "engineering.tooling.verification.branch_coverage_gate", False),
    "structural_coverage_gate": Tool("verification", "engineering.tooling.verification.structural_coverage_gate", False),
    "verify_requirement_review": Tool("verification", "engineering.tooling.verification.verify_requirement_review", True),
    "free_quota_gate": Tool("verification", "engineering.tooling.verification.free_quota_gate", False),
    "hosting_capacity": Tool("verification", "engineering.tooling.verification.hosting_capacity", False),
    "check_campaign_pins": Tool("dependencies", "engineering.tooling.dependencies.check_campaign_pins", True),
    "check_python_advisories": Tool("dependencies", "engineering.tooling.dependencies.check_python_advisories", True),
    "dependency_review": Tool("dependencies", "engineering.tooling.dependencies.dependency_review", True),
    "export_native_workspace_sbom": Tool("dependencies", "engineering.tooling.dependencies.export_native_workspace_sbom", True),
    "export_python_sbom": Tool("dependencies", "engineering.tooling.dependencies.export_python_sbom", True),
    "lock_python_report": Tool("dependencies", "engineering.tooling.dependencies.lock_python_report", True),
    "report_native_dependency_cycles": Tool("dependencies", "engineering.tooling.dependencies.report_native_dependency_cycles", True),
    "report_python_dependency_cycles": Tool("dependencies", "engineering.tooling.dependencies.report_python_dependency_cycles", True),
    "report_python_import_usage": Tool("dependencies", "engineering.tooling.dependencies.report_python_import_usage", True),
    "run_commonapi_qualification": Tool("dependencies", "engineering.tooling.dependencies.run_commonapi_qualification", True),
    "audit_provider_pair": Tool("dependencies", "engineering.tooling.dependencies.audit_provider_pair", False),
    "collect_vhl_evidence": Tool("evidence", "engineering.tooling.evidence.collect_vhl_evidence", True),
    "generate_build_manifest": Tool("evidence", "engineering.tooling.evidence.generate_build_manifest", True),
    "verify_binary_identity": Tool("evidence", "engineering.tooling.evidence.verify_binary_identity", True),
    "execution_benchmark_report": Tool("evidence", "engineering.tooling.evidence.execution_benchmark_report", True),
    "configuration_snapshot": Tool("evidence", "engineering.tooling.evidence.configuration_snapshot", True),
    "gap_analysis": Tool("evidence", "engineering.tooling.evidence.gap_analysis", True),
    "master_rtm": Tool("evidence", "engineering.tooling.evidence.master_rtm", True),
    # The producer and checker for the in-tree CI-artifact digest manifest named by audit finding
    # ZARC-REV-000003. `master_rtm` reads its output as the only source of an evidence binding for
    # `requirements-to-evidence.csv`, so this is the route an executed hosted result takes into the
    # RTM. `--check` verifies the committed rows against the tracked bytes and writes nothing; a
    # record without a runner-supplied `--source` writes the truthful zero-binding state.
    "ci_artifact_manifest": Tool("evidence", "engineering.tooling.evidence.ci_artifact_manifest",
                                 True),
    "execution_evidence": Tool("evidence", "engineering.tooling.evidence.execution_evidence", True),
    "quality_measurements": Tool("evidence", "engineering.tooling.evidence.quality_measurements", True),
    "native_evidence": Tool("evidence", "engineering.tooling.evidence.native_evidence", True),
    "execution_ledger": Tool("evidence", "engineering.tooling.evidence.execution_ledger", True),
    "verdict_surface": Tool("evidence", "engineering.tooling.evidence.verdict_surface", True),
    # The Z-WP14 register binder landed with a real `if __name__ == "__main__":` guard
    # (wp14_register_binding.py:579-580) but no catalog entry. That depth has no exemption route:
    # a module directly under `tooling/<domain>/` is command-shaped and must carry an entry
    # (check_tooling_surface.py:246-249), and tests/test_tooling_layout.py:22-31 compares that
    # glob against this catalog, so the exclusion register cannot cover it. Registered
    # `executable=True` because the guard is real, not because the binder measures anything: it
    # reads source text only, writes no file, and answers "does the register still describe this
    # checkout" -- never "is the obligation met". Its verdict is `CONSISTENT_WITH_CHECKOUT` or a
    # non-zero exit; `measurement` and `acceptance` in its own report stay `NOT RUN`.
    "wp14_register_binding": Tool("evidence", "engineering.tooling.evidence.wp14_register_binding", True),
    "bootstrap_master_task_register": Tool("governance", "engineering.tooling.governance.bootstrap_master_task_register", True),
    "reconcile_master_task_register": Tool("governance", "engineering.tooling.governance.reconcile_master_task_register", True),
    "update_master_task_register": Tool("governance", "engineering.tooling.governance.update_master_task_register", True),
    "governance_review": Tool("governance", "engineering.tooling.governance.governance_review", True),
    "baseline_approval": Tool("governance", "engineering.tooling.governance.baseline_approval", True),
    "approval_vocabulary": Tool("governance", "engineering.tooling.governance.approval_vocabulary", True),
    "technology_change_review": Tool("governance", "engineering.tooling.governance.technology_change_review", True),
    "project_work_plan": Tool("governance", "engineering.tooling.governance.project_work_plan", True),
    "wp_closure": Tool("governance", "engineering.tooling.governance.wp_closure", True),
    "change_history_migration": Tool("governance", "engineering.tooling.governance.change_history_migration", False),
    "committee_ballot": Tool("governance", "engineering.tooling.governance.committee_ballot", False),
    "public_comment_review": Tool("governance", "engineering.tooling.governance.public_comment_review", False),
    "substitution_comparison": Tool("governance", "engineering.tooling.governance.substitution_comparison", False),
    "supplier_responsibility_gate": Tool("governance", "engineering.tooling.governance.supplier_responsibility_gate", False),
    "outreach_gate": Tool("governance", "engineering.tooling.governance.outreach_gate", False),
    "review_register": Tool("governance", "engineering.tooling.governance.review_register", True),
    "ownership_registry": Tool("governance", "engineering.tooling.governance.ownership_registry", False),
    "assess_implementation": Tool("pipeline", "engineering.tooling.pipeline.assess_implementation", True),
    "verify_assessment_pins": Tool("pipeline", "engineering.tooling.pipeline.verify_assessment_pins", True),
    "verify_freeze_readiness": Tool("pipeline", "engineering.tooling.pipeline.verify_freeze_readiness", True),
    "merge_assessment_batches": Tool("pipeline", "engineering.tooling.pipeline.merge_assessment_batches", True),
    "reconcile_assessment_pins": Tool("pipeline", "engineering.tooling.pipeline.reconcile_assessment_pins", True),
    "reconcile_assessment_identities": Tool("pipeline", "engineering.tooling.pipeline.reconcile_assessment_identities", True),
    "reconcile_h0": Tool("pipeline", "engineering.tooling.pipeline.reconcile_h0", True),
    "source_discovery_inventory": Tool("pipeline", "engineering.tooling.pipeline.source_discovery_inventory", True),
    "review_context_findings": Tool("pipeline", "engineering.tooling.pipeline.review_context_findings", True),
    "bidirectional_trace": Tool("pipeline", "engineering.tooling.pipeline.bidirectional_trace", False),
    "deep_obligation_trace": Tool("pipeline", "engineering.tooling.pipeline.deep_obligation_trace", False),
    "exchange_recipient_verifier": Tool("studio", "engineering.tooling.studio.exchange_recipient_verifier", True),
    "install_studio": Tool("studio", "engineering.tooling.studio.install_studio", True),
    "studio_portable": Tool("studio", "engineering.tooling.studio.studio_portable", True),
    "build_requirements_site": Tool("publication", "engineering.tooling.publication.build_requirements_site", True),
    "check_terminology": Tool("publication", "engineering.tooling.publication.check_terminology", True),
    "verify_experience_browser": Tool("publication", "engineering.tooling.publication.verify_experience_browser", True),
    "verify_publications": Tool("publication", "engineering.tooling.publication.verify_publications", True),
    "verify_review_inventory": Tool("publication", "engineering.tooling.publication.verify_review_inventory", True),
    "verify_site": Tool("publication", "engineering.tooling.publication.verify_site", True),
    "verify_deployed_site": Tool("publication", "engineering.tooling.publication.verify_deployed_site", True),
    "simulation_evidence_claims": Tool("simulation", "engineering.tooling.simulation.simulation_evidence_claims", True),
    "trace_vhl_verification": Tool("simulation", "engineering.tooling.simulation.trace_vhl_verification", True),
    "validate_vhl_inventory": Tool("simulation", "engineering.tooling.simulation.validate_vhl_inventory", True),
    "verify_model_scope": Tool("simulation", "engineering.tooling.simulation.verify_model_scope", True),
    "verify_vhal_release": Tool("simulation", "engineering.tooling.simulation.verify_vhal_release", True),
    "vhl_completion_dashboard": Tool("simulation", "engineering.tooling.simulation.vhl_completion_dashboard", True),
    "vhl_orchestrator": Tool("simulation", "engineering.tooling.simulation.vhl_orchestrator", True),
    # The GENESIS virtual-lab command surface: thin forwards onto the product modules' own parsers.
    # The reports keep the underlying modules' NOT RUN / NOT_ESTABLISHED tokens verbatim; a zero exit
    # is the module's own matching-or-consistent path, never product acceptance.
    "genesis_capture": Tool("simulation", "engineering.tooling.simulation.genesis_capture", True),
    "genesis_deployment": Tool("simulation", "engineering.tooling.simulation.genesis_deployment", True),
    "genesis_diagnostics": Tool("simulation", "engineering.tooling.simulation.genesis_diagnostics", True),
    "genesis_scenario": Tool("simulation", "engineering.tooling.simulation.genesis_scenario", True),
    "genesis_virtual_replacement": Tool("simulation", "engineering.tooling.simulation.genesis_virtual_replacement", True),
    "generate_implementation_register": Tool("pipeline", "engineering.pipeline.implementation_register_cli", True),
    "generate_independent_review_pack": Tool("pipeline", "engineering.pipeline.generate_independent_review_pack", True),
    "reconcile_completion": Tool("pipeline", "engineering.pipeline.reconcile_completion", True),
    "record_unit_execution": Tool("pipeline", "engineering.pipeline.record_unit_execution", True),
    "workflow_test_refs": Tool("pipeline", "engineering.pipeline.workflow_test_refs", False),
    # The ``quality`` domain holds the gates that police this catalog and the
    # measurement the repository claims about itself. ``check_tooling_surface``
    # is stdlib-only; ``measure_coverage`` needs coverage.py and exits non-zero
    # when it is absent rather than reporting a vacuous pass.
    "check_tooling_surface": Tool("quality", "engineering.tooling.quality.check_tooling_surface", True),
    "measure_coverage": Tool("quality", "engineering.tooling.quality.measure_coverage", True),
    "skip_budget": Tool("quality", "engineering.tooling.quality.skip_budget", True),
    # The non-actionable-message ratchet [Z2-004]: measures the raises reachable from the command
    # surface that name no field and give no next step, and refuses any growth of the recorded
    # ceiling. Guarded module, so it is a real command.
    "raise_message_census": Tool("quality", "engineering.tooling.quality.raise_message_census", True),
    # `zarc doctor`: reports the prerequisites the README advertises (git history depth,
    # Python floor, OpenSSH, the pdftotext front-end, Node) instead of letting a gate fail
    # opaquely on a missing host package [Z3-009]. Guarded, so it is a real command.
    "prerequisite_doctor": Tool("quality", "engineering.tooling.quality.prerequisite_doctor", True),
}

# Explicit aliases for the common developer operations; no arbitrary module execution.
ALIASES = {
    ("architecture", "verify"): "verify_architecture",
    ("architecture", "verify-delegation"): "verify_component_delegation",
    ("architecture", "trace"): "gen_architecture_traceability",
    ("architecture", "layering"): "package_layering",
    ("architecture", "runtime-includes"): "runtime_include_direction",
    # The verb the tool prints as its own next step and the zonal README documents is not the
    # canonical module name, so it must be aliased or `command.replace("-", "_")` resolves to a
    # tool that was never registered.
    ("architecture", "zonal-deployment-record"): "export_zonal_deployment",
    ("dependencies", "audit"): "dependency_review",
    ("publication", "build"): "build_requirements_site",
    ("publication", "verify"): "verify_site",
    ("publication", "verify-deployed"): "verify_deployed_site",
    ("quality", "verify"): "check_tooling_surface",
    ("evidence", "collect"): "collect_vhl_evidence",
    ("simulation", "run"): "vhl_orchestrator",
    ("studio", "install"): "install_studio",
}
