"""Generate virtual hardware lab completion status dashboard."""
# SPDX-License-Identifier: MIT
import argparse
import json
from pathlib import Path


def check_hardware_equivalents(inventory_dir):
    hardware = json.loads((inventory_dir / "hardware.json").read_text(encoding="utf-8"))
    established = hardware["counts"].get("established", 0)
    total = hardware["counts"].get("hardware_groups", 0)
    return {
        "item": 1,
        "description": "Every selected physical ECU has an admitted virtual hardware equivalent",
        "status": "UNVERIFIED" if established == total and total > 0 else "INCOMPLETE",
        "evidence": f"{established}/{total} hardware groups established",
        "details": hardware["counts"]
    }


def check_deployable_artifacts(inventory_dir):
    ecus = json.loads((inventory_dir / "ecu-instances.json").read_text(encoding="utf-8"))
    built = ecus["counts"].get("firmware_built", 0)
    total = ecus["counts"].get("total", 0)
    return {
        "item": 2,
        "description": "Every target software component has a deployable artifact",
        "status": "UNVERIFIED" if built == total and total > 0 else "INCOMPLETE",
        "evidence": f"{built}/{total} firmware artifacts built",
        "details": ecus["counts"]
    }


def check_binary_identity(deployment_dir):
    manifest = json.loads((deployment_dir / "binary-manifest.json").read_text(encoding="utf-8"))
    artifacts = len(manifest.get("artifacts", []))
    return {
        "item": 3,
        "description": "Virtual and physical deployment artifacts have verified matching identities",
        "status": "UNVERIFIED" if artifacts > 0 and manifest.get("status") == "VERIFIED" else "INCOMPLETE",
        "evidence": f"{artifacts} artifacts in manifest, status: {manifest.get('status')}",
        "details": {"artifact_count": artifacts, "manifest_status": manifest.get("status")}
    }


def check_ecu_boot(evidence_dir):
    boot_evidence = list((evidence_dir / "boot").glob("*.json")) if (evidence_dir / "boot").exists() else []
    return {
        "item": 4,
        "description": "Every selected ECU boots its actual target software",
        "status": "UNVERIFIED" if len(boot_evidence) > 0 else "INCOMPLETE",
        "evidence": f"{len(boot_evidence)} boot evidence records",
        "details": {"boot_records": len(boot_evidence)}
    }


def check_networks_connected(topology_dir):
    networks = json.loads((topology_dir / "networks.json").read_text(encoding="utf-8"))
    established = networks["summary"].get("established", 0)
    total = networks["summary"].get("total", 0)
    return {
        "item": 5,
        "description": "All selected networks and peripheral models are connected",
        "status": "UNVERIFIED" if established == total and total > 0 else "INCOMPLETE",
        "evidence": f"{established}/{total} networks established",
        "details": networks["summary"]
    }


def check_runtime_execution(capabilities):
    cap_003 = next((c for c in capabilities if c["id"] == "CAP-003"), None)
    status = cap_003["status"] if cap_003 else "NOT FOUND"
    return {
        "item": 6,
        "description": "All applicable ZARC runtime components execute in their intended locations",
        "status": "UNVERIFIED" if status == "ESTABLISHED" else "INCOMPLETE",
        "evidence": f"CAP-003 (Binary-equivalent execution): {status}",
        "details": {"capability_status": status}
    }


def check_closed_loop(capabilities):
    cap_008 = next((c for c in capabilities if c["id"] == "CAP-008"), None)
    status = cap_008["status"] if cap_008 else "NOT FOUND"
    return {
        "item": 7,
        "description": "Closed-loop vehicle scenarios execute without software substitution",
        "status": "UNVERIFIED" if status == "ESTABLISHED" else "INCOMPLETE",
        "evidence": f"CAP-008 (Closed-loop vehicle simulation): {status}",
        "details": {"capability_status": status}
    }


def check_fault_recovery(evidence_dir):
    recovery_evidence = list((evidence_dir / "recovery").glob("*.json")) if (evidence_dir / "recovery").exists() else []
    return {
        "item": 8,
        "description": "Fault detection and recovery scenarios pass",
        "status": "UNVERIFIED" if len(recovery_evidence) > 0 else "INCOMPLETE",
        "evidence": f"{len(recovery_evidence)} recovery scenario evidence records",
        "details": {"recovery_records": len(recovery_evidence)}
    }


def check_time_resource(evidence_dir):
    timing_evidence = list((evidence_dir / "timing").glob("*.json")) if (evidence_dir / "timing").exists() else []
    resource_evidence = list((evidence_dir / "resources").glob("*.json")) if (evidence_dir / "resources").exists() else []
    return {
        "item": 9,
        "description": "Time synchronization and resource evidence meet declared virtual-scope criteria",
        "status": "UNVERIFIED" if len(timing_evidence) > 0 and len(resource_evidence) > 0 else "INCOMPLETE",
        "evidence": f"{len(timing_evidence)} timing records, {len(resource_evidence)} resource records",
        "details": {"timing_records": len(timing_evidence), "resource_records": len(resource_evidence)}
    }


def check_requirement_traceability(verification_dir):
    traceability = (verification_dir / "traceability.json") if verification_dir.exists() else None
    if traceability and traceability.exists():
        report = json.loads(traceability.read_text(encoding="utf-8"))
        covered = report.get("requirements_covered", 0)
        total = report.get("requirements_referenced", 0)
        return {
            "item": 10,
            "description": "All applicable SRS requirements and clauses have traceable verification dispositions",
            "status": "UNVERIFIED" if covered > 0 else "INCOMPLETE",
            "evidence": f"{covered}/{total} requirements covered",
            "details": {"covered": covered, "total": total}
        }
    return {
        "item": 10,
        "description": "All applicable SRS requirements and clauses have traceable verification dispositions",
        "status": "INCOMPLETE",
        "evidence": "No traceability report found",
        "details": {}
    }


def check_gap_documentation(inventory_dir):
    capabilities = json.loads((inventory_dir / "capabilities.json").read_text(encoding="utf-8"))
    not_established = capabilities["summary"].get("not_established", 0)
    return {
        "item": 11,
        "description": "Missing models and unsupported capabilities block full-scope completion",
        "status": "UNVERIFIED" if not_established > 0 else "INCOMPLETE",
        "evidence": f"{not_established} capabilities not established (gaps documented)",
        "details": capabilities["summary"]
    }


def check_ci_campaign(evidence_dir):
    ci_evidence = list((evidence_dir / "ci").glob("*.json")) if (evidence_dir / "ci").exists() else []
    return {
        "item": 12,
        "description": "The exact-main CI campaign passes with retained evidence",
        "status": "UNVERIFIED" if len(ci_evidence) > 0 else "INCOMPLETE",
        "evidence": f"{len(ci_evidence)} CI campaign evidence records",
        "details": {"ci_records": len(ci_evidence)}
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vhl-dir", type=Path, required=True,
                        help="Virtual lab root directory")
    parser.add_argument("--out", type=Path, required=True,
                        help="Output status dashboard JSON")
    args = parser.parse_args()

    inventory_dir = args.vhl_dir / "inventory"
    topology_dir = args.vhl_dir / "topology"
    deployment_dir = args.vhl_dir / "deployment"
    evidence_dir = args.vhl_dir / "evidence"
    verification_dir = args.vhl_dir / "verification"

    capabilities = json.loads((inventory_dir / "capabilities.json").read_text(encoding="utf-8"))["capabilities"]

    checks = [
        check_hardware_equivalents(inventory_dir),
        check_deployable_artifacts(inventory_dir),
        check_binary_identity(deployment_dir),
        check_ecu_boot(evidence_dir),
        check_networks_connected(topology_dir),
        check_runtime_execution(capabilities),
        check_closed_loop(capabilities),
        check_fault_recovery(evidence_dir),
        check_time_resource(evidence_dir),
        check_requirement_traceability(verification_dir),
        check_gap_documentation(inventory_dir),
        check_ci_campaign(evidence_dir)
    ]

    # Counts and file presence are planning observations, not admitted evidence.
    complete = sum(1 for c in checks if c["status"] == "COMPLETE")

    dashboard = {
        "schema": "zarc.vhl-completion-dashboard/1",
        "completion": f"{complete}/12",
        "complete_count": complete,
        "total_count": 12,
        "checks": checks,
        "full_scope_verdict": "BLOCKED",
        "limitations": ["Planning dashboard only; independent evidence admission required."] ,
        "timestamp": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
    print(f"VHL Completion: {dashboard['completion']}")
    for check in checks:
        status_marker = "[PASS]" if check["status"] == "COMPLETE" else "[FAIL]"
        print(f"  {status_marker} Item {check['item']}: {check['evidence']}")
    return 2  # Full-scope gate remains blocked pending admitted evidence.


if __name__ == "__main__":
    raise SystemExit(main())
