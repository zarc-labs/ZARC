# SPDX-License-Identifier: MIT
"""Explicit inventory of engineering tools and their command entry points."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    domain: str
    module: str
    executable: bool


# Each legacy tools/*.py path has exactly one canonical implementation.
TOOLS = {
    "assess_stakeholder_needs": Tool("requirements", "engineering.tooling.requirements.assess_stakeholder_needs", True),
    "check_need_review": Tool("requirements", "engineering.tooling.requirements.check_need_review", True),
    "gen_allocation_rules": Tool("requirements", "engineering.tooling.requirements.gen_allocation_rules", True),
    "generate_validation_plan": Tool("requirements", "engineering.tooling.requirements.generate_validation_plan", True),
    "requirement_volatility": Tool("requirements", "engineering.tooling.requirements.requirement_volatility", True),
    "stakeholder_evidence_register": Tool("requirements", "engineering.tooling.requirements.stakeholder_evidence_register", True),
    "gen_architecture_traceability": Tool("architecture", "engineering.tooling.architecture.gen_architecture_traceability", True),
    "verify_architecture": Tool("architecture", "engineering.tooling.architecture.verify_architecture", True),
    "verify_clause_review": Tool("architecture", "engineering.tooling.architecture.verify_clause_review", True),
    "check_detailed_design_trace": Tool("architecture", "engineering.tooling.architecture.check_detailed_design_trace", True),
    "architecture_relationships": Tool("architecture", "engineering.tooling.architecture.architecture_relationships", False),
    "verify_architecture_views": Tool("architecture", "engineering.tooling.architecture.verify_architecture_views", False),
    "aggregate_verification": Tool("verification", "engineering.tooling.verification.aggregate_verification", True),
    "check_release_evidence": Tool("verification", "engineering.tooling.verification.check_release_evidence", True),
    "compare_release_artifacts": Tool("verification", "engineering.tooling.verification.compare_release_artifacts", True),
    "declaration_conformance_fixtures": Tool("verification", "engineering.tooling.verification.declaration_conformance_fixtures", True),
    "test_category_gate": Tool("verification", "engineering.tooling.verification.test_category_gate", True),
    "verify_source_syntax": Tool("verification", "engineering.tooling.verification.verify_source_syntax", True),
    "verify_workflow_actions": Tool("verification", "engineering.tooling.verification.verify_workflow_actions", True),
    "virtual_lab_campaign_verdict": Tool("verification", "engineering.tooling.verification.virtual_lab_campaign_verdict", True),
    "source_quality": Tool("verification", "engineering.tooling.verification.source_quality", True),
    "acceptance_verdict": Tool("verification", "engineering.tooling.verification.acceptance_verdict", False),
    "ai_assessment_review": Tool("verification", "engineering.tooling.verification.ai_assessment_review", False),
    "branch_coverage_gate": Tool("verification", "engineering.tooling.verification.branch_coverage_gate", False),
    "structural_coverage_gate": Tool("verification", "engineering.tooling.verification.structural_coverage_gate", False),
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
    "quality_measurements": Tool("evidence", "engineering.tooling.evidence.quality_measurements", True),
    "governance_review": Tool("governance", "engineering.tooling.governance.governance_review", True),
    "technology_change_review": Tool("governance", "engineering.tooling.governance.technology_change_review", True),
    "project_work_plan": Tool("governance", "engineering.tooling.governance.project_work_plan", True),
    "change_history_migration": Tool("governance", "engineering.tooling.governance.change_history_migration", False),
    "committee_ballot": Tool("governance", "engineering.tooling.governance.committee_ballot", False),
    "public_comment_review": Tool("governance", "engineering.tooling.governance.public_comment_review", False),
    "substitution_comparison": Tool("governance", "engineering.tooling.governance.substitution_comparison", False),
    "supplier_responsibility_gate": Tool("governance", "engineering.tooling.governance.supplier_responsibility_gate", False),
    "assess_implementation": Tool("pipeline", "engineering.tooling.pipeline.assess_implementation", True),
    "merge_assessment_batches": Tool("pipeline", "engineering.tooling.pipeline.merge_assessment_batches", True),
    "reconcile_assessment_pins": Tool("pipeline", "engineering.tooling.pipeline.reconcile_assessment_pins", True),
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
    "trace_vhl_verification": Tool("simulation", "engineering.tooling.simulation.trace_vhl_verification", True),
    "validate_vhl_inventory": Tool("simulation", "engineering.tooling.simulation.validate_vhl_inventory", True),
    "verify_vhal_release": Tool("simulation", "engineering.tooling.simulation.verify_vhal_release", True),
    "vhl_completion_dashboard": Tool("simulation", "engineering.tooling.simulation.vhl_completion_dashboard", True),
    "vhl_orchestrator": Tool("simulation", "engineering.tooling.simulation.vhl_orchestrator", True),
    "generate_implementation_register": Tool("pipeline", "engineering.pipeline.generate_implementation_register", True),
    "generate_independent_review_pack": Tool("pipeline", "engineering.pipeline.generate_independent_review_pack", True),
    "reconcile_completion": Tool("pipeline", "engineering.pipeline.reconcile_completion", True),
    "record_unit_execution": Tool("pipeline", "engineering.pipeline.record_unit_execution", True),
    "workflow_test_refs": Tool("pipeline", "engineering.pipeline.workflow_test_refs", False),
}

# Explicit aliases for the common developer operations; no arbitrary module execution.
ALIASES = {
    ("architecture", "verify"): "verify_architecture",
    ("architecture", "trace"): "gen_architecture_traceability",
    ("dependencies", "audit"): "dependency_review",
    ("publication", "build"): "build_requirements_site",
    ("publication", "verify"): "verify_site",
    ("evidence", "collect"): "collect_vhl_evidence",
    ("simulation", "run"): "vhl_orchestrator",
    ("studio", "install"): "install_studio",
}
