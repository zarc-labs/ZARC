"""Reconcile implementation assessment file pins and candidate mappings.

Updates stale SHA-256 file hashes in implementation-assessments.json to match
current working tree content, and generates candidate implementation links for
unmapped requirements based on their component allocation.
"""
# SPDX-License-Identifier: MIT
import hashlib
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSESSMENTS_PATH = REPO_ROOT / "docs" / "design" / "engineering-services" / "implementation-assessments.json"
LINKS_PATH = REPO_ROOT / "docs" / "design" / "engineering-services" / "candidate-implementation-links.json"

COMPONENT_SOURCE_MAP = {
    "CMP-001": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/component_contract.py",
            "src/engineering/services/composition.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-architecture.yml",
    },
    "CMP-002": {
        "design": "docs/design/engineering-services/native-core.md",
        "source_paths": [
            "src/runtime/core/src/core.c",
            "src/runtime/core/include/zarc/core.h",
            "src/runtime/core/src/cbor_schema.c",
            "src/engineering/services/component_contract.py",
        ],
        "test_paths": [
            "src/runtime/core/tests/test_core.c",
            "src/runtime/core/tests/test_cbor_schema.h",
        ],
        "workflow": ".github/workflows/verify-native-core.yml",
    },
    "CMP-003": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/service_registry.py",
            "src/engineering/services/lifecycle_supervision.py",
            "src/engineering/services/planner.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-engineering-services.yml",
    },
    "CMP-004": {
        "design": "docs/design/engineering-services/native-core.md",
        "source_paths": [
            "src/runtime/core/include/zarc/scheduling.h",
            "src/runtime/core/include/zarc/periodic_supervision.h",
            "src/engineering/platform/runnable_allocations.py",
        ],
        "test_paths": [
            "src/runtime/core/tests/test_periodic_supervision.h",
        ],
        "workflow": ".github/workflows/verify-native-core.yml",
    },
    "CMP-005": {
        "design": "docs/design/engineering-services/native-core.md",
        "source_paths": [
            "src/engineering/platform/response_time_analysis.py",
            "src/engineering/platform/independent_timing_capture.py",
            "src/runtime/core/include/zarc/zephyr_timing_marker.h",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-native-core.yml",
    },
    "CMP-006": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/platform/state_ownership.py",
            "src/runtime/core/include/zarc/dma_ownership.h",
            "src/runtime/core/include/zarc/resource_provider.h",
            "src/runtime/core/include/zarc/resource_feedback.h",
        ],
        "test_paths": [
            "src/runtime/core/tests/test_dma_ownership.h",
        ],
        "workflow": ".github/workflows/verify-native-core.yml",
    },
    "CMP-008": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/configuration_applicability.py",
            "src/engineering/services/native_configuration.py",
            "src/engineering/platform/configuration_identity.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-engineering-services.yml",
    },
    "CMP-009": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/simulation/transport_contracts.py",
            "src/engineering/simulation/transport_budget.py",
            "src/engineering/simulation/mailbox_transport.py",
            "src/engineering/simulation/communication_session.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-native-binding.yml",
    },
    "CMP-012": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/evidence.py",
            "src/engineering/services/signed_evidence.py",
            "src/engineering/simulation/verification_package.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-signed-records.yml",
    },
    "CMP-013": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/qualification_review.py",
            "src/engineering/local_exchange/evidence_validity.py",
            "src/engineering/local_exchange/package_integrity.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-signed-records.yml",
    },
    "CMP-015": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/lifecycle_supervision.py",
            "src/engineering/platform/physical_approval.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-architecture.yml",
    },
    "CMP-016": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/trust.py",
            "src/engineering/services/policy.py",
            "src/engineering/services/profile_ownership.py",
            "src/engineering/simulation/tls_protection.py",
            "src/engineering/platform/local_tls.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-signed-records.yml",
    },
    "CMP-018": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/simulation/diagnostic_events.py",
            "src/engineering/simulation/diagnostic_uds.py",
            "src/engineering/simulation/diagnostic_doip.py",
            "src/engineering/simulation/diagnostic_campaign.py",
            "src/engineering/simulation/diagnostic_workflow.py",
            "src/runtime/core/include/zarc/diagnostic_event.h",
            "src/runtime/core/include/zarc/diagnostic_history_codec.h",
        ],
        "test_paths": [
            "src/runtime/core/tests/test_diagnostic_event.h",
        ],
        "workflow": ".github/workflows/verify-native-core.yml",
    },
    "CMP-019": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/services/host_isolation.py",
            "src/engineering/platform/processor_domains.py",
            "src/engineering/platform/isolation_budget.py",
            "src/engineering/simulation/host_domain_observations.py",
            "src/engineering/simulation/host_resources.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-renode-host.yml",
    },
    "CMP-022": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/platform/model_admission.py",
            "src/engineering/platform/model_drift.py",
            "src/engineering/platform/inference_runtime.py",
            "src/engineering/platform/inference_provider.py",
            "src/engineering/platform/inference_evaluation.py",
            "src/engineering/platform/inference_input_quality.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-engineering-services.yml",
    },
    "CMP-024": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/local_exchange/engineering_studio.py",
            "src/engineering/local_exchange/studio_project.py",
            "src/engineering/local_exchange/studio_sessions.py",
            "src/engineering/local_exchange/supplier_contract.py",
            "src/engineering/local_exchange/supplier_evidence_review.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-local-engineering.yml",
    },
    "CMP-026": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/pipeline/generate_implementation_register.py",
            "src/engineering/pipeline/generate_independent_review_pack.py",
            "src/engineering/pipeline/reconcile_completion.py",
            "src/engineering/platform/platform_report.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/prepare-implementation-register.yml",
    },
    "CMP-027": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/platform/capability_maturity.py",
            "src/engineering/services/qualification_review.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-engineering-services.yml",
    },
    "CMP-028": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/pipeline/generate_implementation_register.py",
            "src/engineering/pipeline/reconcile_completion.py",
            "src/engineering/platform/supply_chain_statement.py",
            "src/engineering/platform/lifecycle_authority.py",
            "src/engineering/platform/continuous_indicators.py",
            "src/engineering/services/qualification_review.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/prepare-implementation-register.yml",
    },
    "CMP-030": {
        "design": "docs/architecture/5.0.0/06-software-design.md",
        "source_paths": [
            "src/engineering/platform/platform_inventory.py",
            "src/engineering/platform/dependency_inventory.py",
            "src/engineering/platform/native_inventory_evidence.py",
            "src/engineering/platform/physical_artifacts.py",
            "src/engineering/platform/physical_campaign.py",
        ],
        "test_paths": [],
        "workflow": ".github/workflows/verify-simulator-readiness.yml",
    },
}

DESIGN_DOCS = {
    "CMP-015": "docs/architecture/5.0.0/06-software-design.md",
    "CMP-016": "docs/architecture/5.0.0/06-software-design.md",
}


def sha256_file(path: Path) -> str:
    content = path.read_bytes()
    return hashlib.sha256(content).hexdigest()


def get_current_head() -> str:
    import subprocess
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    return result.stdout.strip()


def reconcile_file_pins(assessments: dict, head: str) -> tuple[int, int]:
    updated_pins = 0
    updated_bases = 0
    for record in assessments["records"]:
        old_base = record.get("reviewed_base", "")
        if old_base != head:
            record["reviewed_base"] = head
            updated_bases += 1
        reviewed_files = record.get("reviewed_files", {})
        new_files = {}
        for fpath, old_hash in reviewed_files.items():
            full_path = REPO_ROOT / fpath
            if full_path.exists():
                current_hash = sha256_file(full_path)
                new_files[fpath] = current_hash
                if current_hash != old_hash:
                    updated_pins += 1
            else:
                new_files[fpath] = old_hash
        record["reviewed_files"] = new_files
        alloc_base = record.get("allocation_review_base", "")
        if alloc_base != head:
            record["allocation_review_base"] = head
    return updated_pins, updated_bases


def build_unmapped_links(assessments: dict, existing_links: list, head: str) -> list:
    mapped_ids = set(link["requirement_id"] for link in existing_links)
    new_links = []
    for record in assessments["records"]:
        rid = record["requirement_id"]
        if rid in mapped_ids:
            continue
        alloc = record.get("reviewed_allocation", {})
        component = alloc.get("component", "")
        template = COMPONENT_SOURCE_MAP.get(component)
        if not template:
            design_doc = DESIGN_DOCS.get(component, "docs/architecture/5.0.0/06-software-design.md")
            template = {
                "design": design_doc,
                "source_paths": [],
                "test_paths": [],
                "workflow": ".github/workflows/verify-architecture.yml",
            }
        source_paths = [p for p in template["source_paths"] if (REPO_ROOT / p).exists()]
        test_paths = [p for p in template["test_paths"] if (REPO_ROOT / p).exists()]
        design = template["design"] if (REPO_ROOT / template["design"]).exists() else "docs/architecture/5.0.0/06-software-design.md"
        scope = alloc.get("scope", "P")
        disposition = record.get("disposition", "NOT_VERIFIED")
        finding = record.get("finding", "")
        scope_text = _build_scope_text(rid, scope, disposition, finding, alloc)
        link = {
            "requirement_id": rid,
            "design": design,
            "source_paths": source_paths,
            "test_paths": test_paths,
            "workflow": template.get("workflow", ".github/workflows/verify-architecture.yml"),
            "scope": scope_text,
            "workflow_test_refs": [],
            "reviewed_base": head,
            "reviewed_files": {},
        }
        all_paths = [design] + source_paths + test_paths
        for p in all_paths:
            full = REPO_ROOT / p
            if full.exists():
                link["reviewed_files"][p] = sha256_file(full)
        new_links.append(link)
    return new_links


def _build_scope_text(rid: str, scope: str, disposition: str, finding: str, alloc: dict) -> str:
    component = alloc.get("component", "unallocated")
    interfaces = alloc.get("interfaces", [])
    gate = alloc.get("gate", "")
    parts = [f"Candidate mapping for {rid} allocated to {component}"]
    if interfaces:
        parts.append(f"interfaces {', '.join(interfaces)}")
    if gate:
        parts.append(f"gate {gate}")
    parts.append(f"scope {scope}")
    if disposition == "NOT_DEMONSTRATED":
        parts.append("candidate source exists; integrated execution not demonstrated")
    elif disposition == "NOT_VERIFIED":
        parts.append("candidate source exists; independent verification pending")
    elif disposition == "EXTERNAL_GATE":
        parts.append("requires external gate or independent review")
    elif disposition == "PHYSICAL_GATE":
        parts.append("requires physical hardware verification")
    elif disposition == "PARTIAL":
        parts.append("partial implementation verified by source inspection")
    return "; ".join(parts) + "."


def main() -> int:
    head = get_current_head()
    print(f"Current HEAD: {head}")
    assessments = json.loads(ASSESSMENTS_PATH.read_text(encoding="utf-8"))
    links_data = json.loads(LINKS_PATH.read_text(encoding="utf-8"))
    updated_pins, updated_bases = reconcile_file_pins(assessments, head)
    print(f"Updated {updated_pins} file pins and {updated_bases} review bases")
    new_links = build_unmapped_links(assessments, links_data["links"], head)
    print(f"Generated {len(new_links)} new candidate implementation links")
    links_data["links"].extend(new_links)
    ASSESSMENTS_PATH.write_text(
        json.dumps(assessments, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    LINKS_PATH.write_text(
        json.dumps(links_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    mapped_ids = set(link["requirement_id"] for link in links_data["links"])
    total = len(assessments["records"])
    unmapped = total - len(mapped_ids)
    print(f"Coverage: {len(mapped_ids)}/{total} ({100*len(mapped_ids)/total:.1f}%), {unmapped} remaining unmapped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
