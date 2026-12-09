"""Report review-pin, review-base and candidate-mapping divergence in the assessments.

Compares the pins recorded in implementation-assessments.json and the candidate
links in candidate-implementation-links.json against the committed blob identities
of the current checkout. The identity is the Git index SHA-1 blob ID, the same one
src/engineering/tooling/pipeline/assess_implementation.py compares a record against, so the comparison means
the same thing in both tools.

The tool never rewrites review provenance. A recorded review base and its reviewed
file pins describe the revision and content a reviewer inspected; moving the base to
the current commit or re-hashing the pins without a new reviewer record would erase
the staleness that the assessment consumer exists to detect. The default run is a dry
run that writes only under build/. The controlled candidate link register is written
only with an explicit --apply from a clean tracked checkout, and only when a candidate
mapping is genuinely missing.
"""
# SPDX-License-Identifier: MIT
import argparse
from collections import Counter
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
ASSESSMENTS_REL = "docs/design/engineering-services/implementation-assessments.json"
LINKS_REL = "docs/design/engineering-services/candidate-implementation-links.json"
REGISTER = (("docs/requirements/5.0.0/requirements.csv", "ID"),
            ("docs/requirements/5.0.0/clauses.csv", "Clause_ID"))
DEFAULT_OUT = Path("build") / "reconcile-assessment-pins"
COMMIT_ID = re.compile(r"[a-f0-9]{40}")
REVIEW_BASE_FIELDS = ("reviewed_base", "allocation_review_base")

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

def git_text(root, *args) -> str:
    """Run Git and let any failure raise; an unchecked status would hide it."""
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    if result.returncode != 0:
        raise RuntimeError("git " + " ".join(args) + f" exited {result.returncode}")
    return result.stdout


def current_head(root: Path) -> str:
    head = git_text(root, "rev-parse", "HEAD").strip()
    if not COMMIT_ID.fullmatch(head):
        raise ValueError("git rev-parse HEAD did not return a commit ID: " + repr(head))
    return head


def tracked_checkout_is_clean(root: Path) -> bool:
    return not git_text(root, "status", "--porcelain", "--untracked-files=no").strip()


def committed_blob_identities(root: Path) -> dict[str, str]:
    """Git index blob IDs, matching tracked_blobs() in src/engineering/tooling/pipeline/assess_implementation.py."""
    identities = {}
    for entry in git_text(root, "ls-files", "-s", "-z").split("\0"):
        if not entry:
            continue
        metadata, path = entry.split("\t", 1)
        mode, digest, stage = metadata.split()
        if stage != "0":
            raise ValueError("unmerged checkout index")
        if path in identities:
            raise ValueError("duplicate checkout index entry: " + path)
        if mode in {"100644", "100755"}:
            identities[path] = digest
    return identities


def compare_review_bases(records: list, head: str) -> dict:
    """Count diverging review bases. A base is never moved by this tool."""
    diverging = {field: sum(record.get(field, "") != head for record in records)
                 for field in REVIEW_BASE_FIELDS}
    return {
        "head": head,
        "records": len(records),
        "reviewed_base_diverging": diverging["reviewed_base"],
        "allocation_review_base_diverging": diverging["allocation_review_base"],
        "recorded_reviewed_bases": dict(Counter(record.get("reviewed_base", "") for record in records)),
        "action": "review bases left unchanged; a base may only move when a new reviewer record exists",
    }


def compare_file_pins(records: list, blobs: dict[str, str], root: Path) -> dict:
    """Classify recorded pins against committed blob identities without editing them."""
    states = Counter()
    details = []
    for record in records:
        rid = record.get("requirement_id", "")
        for path, digest in sorted(record.get("reviewed_files", {}).items()):
            committed = blobs.get(path)
            if committed is None:
                state = "PATH_NOT_TRACKED"
            elif len(digest) != 40:
                # The consumer marks every non-SHA-1 pin permanently stale, so a
                # recorded SHA-256 content hash can never satisfy it.
                state = "NON_BLOB_IDENTITY_FORMAT"
            elif digest == committed:
                state = "UNCHANGED"
            else:
                state = "CHANGED"
            matches_worktree = None
            if state == "NON_BLOB_IDENTITY_FORMAT":
                source = root / path
                matches_worktree = (source.is_file()
                                    and hashlib.sha256(source.read_bytes()).hexdigest() == digest)
            states[state] += 1
            if state != "UNCHANGED":
                details.append({"requirement_id": rid, "path": path, "state": state,
                                "recorded_identity": digest, "committed_blob": committed,
                                "still_matches_working_tree": matches_worktree})
    return {"pin_states": dict(states),
            "pins_still_matching_working_tree": sum(1 for row in details if row["still_matches_working_tree"]),
            "changed_or_untracked_pins": len([row for row in details if row["state"] != "NON_BLOB_IDENTITY_FORMAT"]),
            "details": details,
            "action": "pins left unchanged; refreshing a pin without a reviewer record would claim an unperformed review"}


def register_ids(root: Path) -> set[str]:
    """The controlled register is the coverage denominator, not the assessment file."""
    ids = set()
    for relative, key in REGISTER:
        path = root / relative
        if not path.is_file():
            raise ValueError("missing controlled register: " + relative)
        with path.open(encoding="utf-8", newline="") as handle:
            ids |= {row[key] for row in csv.DictReader(handle) if row.get(key)}
    return ids


def coverage(links: list, records: list, register: set[str], blobs: dict[str, str]) -> dict:
    mapped = {link["requirement_id"] for link in links}
    tracked = {link["requirement_id"] for link in links
               if link.get("source_paths") and all(path in blobs for path in link["source_paths"])}
    assessed = {record["requirement_id"] for record in records}
    return {"register_total": len(register),
            "mapped": len(mapped & register),
            "mapped_with_tracked_source": len(tracked & register),
            "unmapped": len(register - mapped),
            "links_outside_register": len(mapped - register),
            "assessments_outside_register": len(assessed - register),
            "denominator": "controlled register rows in " + ", ".join(path for path, _ in REGISTER)}


def mapping_note(rid: str, disposition: str, alloc: dict) -> str:
    """State what this tool did; never attribute an inspection or verification to it."""
    component = alloc.get("component", "unallocated")
    parts = [f"Tool-generated candidate mapping for {rid} from the {component} component template"]
    if alloc.get("interfaces"):
        parts.append("interfaces " + ", ".join(alloc["interfaces"]))
    if alloc.get("gate"):
        parts.append("gate " + alloc["gate"])
    parts.append("scope " + str(alloc.get("scope", "P")))
    parts.append({
        "NOT_DEMONSTRATED": "assessment record states integrated execution not demonstrated",
        "NOT_VERIFIED": "assessment record states independent verification pending",
        "EXTERNAL_GATE": "assessment record requires an external gate or independent review",
        "PHYSICAL_GATE": "assessment record requires physical hardware verification",
        "PARTIAL": "assessment record states partial implementation; this tool inspected no source",
    }.get(disposition, "assessment record disposition " + str(disposition) + "; this tool inspected no source"))
    parts.append("no source inspection, test execution or review was performed by this tool")
    return "; ".join(parts) + "."


def build_candidate_links(records: list, links: list, blobs: dict[str, str]) -> tuple[list, list]:
    """Generate mappings for unlinked records; paths must exist in the checkout index."""
    mapped = {link["requirement_id"] for link in links}
    generated = []
    skipped = []
    for record in records:
        rid = record["requirement_id"]
        if rid in mapped:
            continue
        alloc = record.get("reviewed_allocation", {})
        component = alloc.get("component", "")
        template = COMPONENT_SOURCE_MAP.get(component)
        if template is None:
            skipped.append({"requirement_id": rid, "component": component,
                            "reason": "no reviewed component mapping template"})
            continue
        design = template["design"] if template["design"] in blobs else None
        workflow = template["workflow"] if template.get("workflow") in blobs else None
        source_paths = [path for path in template["source_paths"] if path in blobs]
        test_paths = [path for path in template["test_paths"] if path in blobs]
        if design is None or workflow is None or not source_paths:
            skipped.append({"requirement_id": rid, "component": component,
                            "reason": "template design, workflow or source path is not tracked"})
            continue
        generated.append({"requirement_id": rid, "design": design, "source_paths": source_paths,
                          "test_paths": test_paths, "workflow": workflow,
                          "scope": mapping_note(rid, record.get("disposition", ""), alloc),
                          "workflow_test_refs": []})
    return generated, skipped


def build_report(root: Path, head: str, blobs: dict[str, str], records: list, links: list,
                 register: set[str]) -> dict:
    generated, skipped = build_candidate_links(records, links, blobs)
    return {"schema": "zarc.assessment-pin-reconciliation-report/1", "source_commit": head,
            "assessment_records": len(records),
            "review_bases": compare_review_bases(records, head),
            "file_pins": compare_file_pins(records, blobs, root),
            "coverage": coverage(links, records, register, blobs),
            "candidate_links_generated": generated, "candidate_links_skipped": skipped,
            "controlled_writes": [],
            "limitations": ["Recorded review bases and pins are left exactly as reviewed; this report is not a review.",
                            "A stale review requires a new reviewer record, not a rewritten base or digest.",
                            "Generated candidate mappings are template joins and record no inspection or acceptance."]}


def write_json(path: Path, payload) -> None:
    path.write_bytes((json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def load_controlled(root: Path) -> tuple[list, list]:
    records = json.loads((root / ASSESSMENTS_REL).read_text(encoding="utf-8"))["records"]
    links = json.loads((root / LINKS_REL).read_text(encoding="utf-8"))["links"]
    return records, links


def summarize(report: dict) -> None:
    bases = report["review_bases"]
    print("HEAD: " + report["source_commit"])
    print(f"Review bases unchanged: {bases['reviewed_base_diverging']} reviewed_base and "
          f"{bases['allocation_review_base_diverging']} allocation_review_base records differ from HEAD; "
          "moving a base requires a new reviewer record.")
    pins = report["file_pins"]
    print("Recorded pins by identity state: " + json.dumps(pins["pin_states"], sort_keys=True)
          + f"; {pins['pins_still_matching_working_tree']} historical pins still match the working tree")
    cover = report["coverage"]
    print(f"Candidate mappings with tracked source: {cover['mapped_with_tracked_source']}/"
          f"{cover['register_total']} "
          f"({100 * cover['mapped_with_tracked_source'] / cover['register_total']:.1f}%); the denominator is the "
          + cover["denominator"])
    print(f"Candidate mappings without any tracked source path: "
          f"{cover['mapped'] - cover['mapped_with_tracked_source']}; register entries with no mapping: "
          f"{cover['unmapped']}; mappings outside the register: {cover['links_outside_register']}")
    print(f"Candidate links generated: {len(report['candidate_links_generated'])}; skipped for no template or "
          f"untracked paths: {len(report['candidate_links_skipped'])}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true",
                        help="write the controlled candidate link register; requires a clean tracked checkout")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="dry-run report directory, under build/ (default: build/reconcile-assessment-pins)")
    args = parser.parse_args(argv)
    root = REPO_ROOT
    out = (root / args.out).resolve()
    if not out.is_relative_to((root / "build").resolve()):
        parser.error("output must be under build/")
    head = current_head(root)
    blobs = committed_blob_identities(root)
    records, links = load_controlled(root)
    report = build_report(root, head, blobs, records, links, register_ids(root))
    report["mode"] = "apply" if args.apply else "dry-run"
    report["tracked_checkout_clean"] = tracked_checkout_is_clean(root)
    summarize(report)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "reconciliation-report.json", report)
    write_json(out / "candidate-links-proposed.json", {"schema": 1, "links": report["candidate_links_generated"]})
    if not args.apply:
        print("Dry run: controlled documents not modified; the report is under "
              + out.relative_to(root).as_posix() + ". Re-run with --apply from a clean checkout "
              "to append only the generated candidate links.")
        return 0
    if not report["tracked_checkout_clean"]:
        print("REFUSED: --apply writes controlled documents only from a clean tracked checkout; "
              "the dry-run report under build/ is unchanged.", file=sys.stderr)
        return 2
    if report["candidate_links_generated"]:
        links_data = json.loads((root / LINKS_REL).read_text(encoding="utf-8"))
        links_data["links"].extend(report["candidate_links_generated"])
        write_json(root / LINKS_REL, links_data)
        report["controlled_writes"] = [LINKS_REL]
        write_json(out / "reconciliation-report.json", report)
        print(f"Applied: appended {len(report['candidate_links_generated'])} candidate links to {LINKS_REL}")
    else:
        print("Applied: no candidate link was missing; no controlled document changed.")
    print("Assessment records were not written: review bases and file pins may not be refreshed by this tool.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

