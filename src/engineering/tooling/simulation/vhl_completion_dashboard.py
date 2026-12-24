"""Plan-level virtual hardware lab completion dashboard; no item admits evidence.

Every item below reads a planning inventory or the presence of a retained record.
Nothing here is an admitted full-scope observation, so an item can be INCOMPLETE
(measured deficit), UNVERIFIED (the record lines up but is not admitted) or
NOT ESTABLISHED (the fields that would make the claim are absent). Use
simulation/virtual-lab/verification/p01_gate.py for the native evidence gate.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[4]
# The guard is what keeps the import side-effect free: REPO is derived from the source
# layout, so inside an installed wheel it names a path that does not exist and inserting
# it on every import would rewrite the consumer's import path. The direct-script route
# still needs it, which is why the block stays rather than being deleted.
if not __package__:
    for directory in (REPO, REPO / "src"):
        if str(directory) not in sys.path:
            sys.path.insert(0, str(directory))

from engineering.output_policy import (  # late import: the path is prepared above
    add_read_only_option,
    dry_run_notice,
    resolve_report_path,
)

ITEMS = 12
UNVERIFIED = "UNVERIFIED"
NOT_ESTABLISHED = "NOT ESTABLISHED"
INCOMPLETE = "INCOMPLETE"
COMMIT = re.compile(r"[0-9a-f]{40}")
PIN = re.compile(r"[0-9a-f]{64}")
# Retained evidence only counts as a record when it states what it is and which
# revision it belongs to; a bare JSON file states nothing.
REQUIRED_RECORD_FIELDS = ("schema", "source_commit")


def outcome(item, description, status, evidence, details, reason):
    """One dashboard line. 'admitted' is false for every planning observation."""
    return {"item": item, "description": description, "status": status, "evidence": evidence,
            "details": details, "reason": reason, "admitted": False}


def load(path):
    """Return (document, error) for a planning record without asserting a verdict."""
    if not path.is_file():
        return None, f"no {path.name} record"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None, f"unreadable {path.name}"
    if type(document) is not dict:
        return None, f"{path.name} is not a JSON object"
    return document, None


def inventory_counts(document):
    """Return a declared counts block, or None when the record does not carry one."""
    for key in ("counts", "summary"):
        value = document.get(key)
        if type(value) is dict:
            return value
    return None


def stated(value):
    return type(value) is int and not isinstance(value, bool) and value >= 0


def evidence_records(directory):
    """Split retained evidence files into records that state their schema and revision."""
    valid, incomplete = [], []
    if not directory.is_dir():
        return valid, incomplete, True
    for path in sorted(directory.glob("*.json")):
        document, error = load(path)
        if error or any(not document.get(field) for field in REQUIRED_RECORD_FIELDS):
            incomplete.append(path.name)
            continue
        if not COMMIT.fullmatch(str(document["source_commit"])):
            incomplete.append(path.name)
            continue
        valid.append(path.name)
    return valid, incomplete, False


def record_check(item, description, directory, label):
    """Score an evidence directory: presence alone is never UNVERIFIED-by-declaration."""
    valid, incomplete, missing = evidence_records(directory)
    details = {"valid_records": len(valid), "incomplete_records": len(incomplete)}
    if missing and not valid:
        return outcome(item, description, NOT_ESTABLISHED,
                       f"no {label} evidence records under {directory.name}/", details,
                       "EVIDENCE_DIRECTORY_ABSENT")
    if incomplete and not valid:
        return outcome(item, description, NOT_ESTABLISHED,
                       f"{len(incomplete)} {label} records without schema and revision", details,
                       "EVIDENCE_FIELDS_ABSENT")
    if not valid:
        return outcome(item, description, NOT_ESTABLISHED, f"no valid {label} records", details,
                       "EVIDENCE_FIELDS_ABSENT")
    reason = "EVIDENCE_FIELDS_INCOMPLETE" if incomplete else "NOT_INDEPENDENTLY_ADMITTED"
    status = INCOMPLETE if incomplete else UNVERIFIED
    return outcome(item, description, status,
                   f"{len(valid)} {label} evidence records", details, reason)


def count_check(item, description, path, key, total_key, label):
    """Compare two declared counters; agreement is UNVERIFIED, never completion."""
    document, error = load(path)
    if error:
        return outcome(item, description, NOT_ESTABLISHED, error, {}, "INVENTORY_RECORD_ABSENT")
    counts = inventory_counts(document)
    if counts is None or not all(stated(counts.get(name)) for name in (key, total_key)):
        return outcome(item, description, NOT_ESTABLISHED,
                       f"{path.name} does not record {key}/{total_key}", {},
                       "INVENTORY_COUNTS_ABSENT")
    done, total = counts[key], counts[total_key]
    details = dict(counts)
    if total == 0:
        return outcome(item, description, NOT_ESTABLISHED, f"no {label} scope declared",
                       details, "EMPTY_DECLARED_SCOPE")
    if done == total:
        return outcome(item, description, UNVERIFIED, f"{done}/{total} {label}",
                       details, "NOT_INDEPENDENTLY_ADMITTED")
    return outcome(item, description, INCOMPLETE, f"{done}/{total} {label}",
                   details, "DECLARED_DEFICIT")


def check_hardware_equivalents(inventory_dir):
    return count_check(1, "Every selected physical ECU has an admitted virtual hardware equivalent",
                       inventory_dir / "hardware.json", "established", "hardware_groups",
                       "hardware groups established")


def check_deployable_artifacts(inventory_dir):
    return count_check(2, "Every target software component has a deployable artifact",
                       inventory_dir / "ecu-instances.json", "firmware_built", "total",
                       "firmware artifacts built")


def check_binary_identity(deployment_dir):
    description = "Virtual and physical deployment artifacts have verified matching identities"
    document, error = load(deployment_dir / "binary-manifest.json")
    if error:
        return outcome(3, description, NOT_ESTABLISHED, error, {}, "MANIFEST_RECORD_ABSENT")
    artifacts = document.get("artifacts")
    declared = document.get("status")
    details = {"artifact_count": len(artifacts) if type(artifacts) is list else None,
               "manifest_status": declared}
    if type(artifacts) is not list:
        return outcome(3, description, NOT_ESTABLISHED, "manifest records no artifact inventory",
                       details, "MANIFEST_ARTIFACTS_ABSENT")
    identified = [row for row in artifacts if type(row) is dict
                  and PIN.fullmatch(str(row.get("sha256", "")))
                  and stated(row.get("size_bytes")) and row["size_bytes"] > 0]
    details["artifacts_with_recorded_identity"] = len(identified)
    if not COMMIT.fullmatch(str(document.get("source_commit", ""))):
        return outcome(3, description, NOT_ESTABLISHED,
                       f"manifest declares status {declared!r} without a source_commit revision",
                       details, "MANIFEST_REVISION_ABSENT")
    if not artifacts or len(identified) != len(artifacts):
        return outcome(3, description, NOT_ESTABLISHED,
                       f"{len(identified)}/{len(artifacts)} artifacts record a nonempty identity",
                       details, "ARTIFACT_IDENTITY_ABSENT")
    if declared != "VERIFIED":
        return outcome(3, description, INCOMPLETE,
                       f"{len(artifacts)} artifacts, manifest status: {declared}",
                       details, "MANIFEST_STATUS_NOT_VERIFIED")
    # A manifest-declared status is a claim by the writer, not a verified identity.
    return outcome(3, description, UNVERIFIED,
                   f"{len(artifacts)} artifacts, manifest self-declares VERIFIED",
                   details, "NOT_INDEPENDENTLY_ADMITTED")


def check_networks_connected(topology_dir):
    return count_check(5, "All selected networks and peripheral models are connected",
                       topology_dir / "networks.json", "established", "total",
                       "networks established")


def capability_status(capabilities, capability_id):
    """Report a declared capability state; the declaration is never an admission."""
    row = next((c for c in capabilities if type(c) is dict and c.get("id") == capability_id), None)
    if row is None:
        return None, None
    status = row.get("status")
    return status if type(status) is str and status.strip() else None, status


def capability_check(item, description, capability_id, capabilities):
    rows = capabilities if type(capabilities) is list else []
    status, declared = capability_status(rows, capability_id)
    details = {"capability_status": declared, "declared": True}
    if not rows:
        return outcome(item, description, NOT_ESTABLISHED,
                       f"capability inventory records no {capability_id}", details,
                       "CAPABILITY_RECORD_ABSENT")
    if status is None:
        return outcome(item, description, NOT_ESTABLISHED,
                       f"{capability_id} declares no capability status", details,
                       "CAPABILITY_STATUS_ABSENT")
    if status != "ESTABLISHED":
        return outcome(item, description, INCOMPLETE,
                       f"{capability_id}: {status}", details, "DECLARED_DEFICIT")
    return outcome(item, description, UNVERIFIED,
                   f"{capability_id} self-declares ESTABLISHED", details,
                   "NOT_INDEPENDENTLY_ADMITTED")


def check_runtime_execution(capabilities):
    return capability_check(6, "All applicable ZARC runtime components execute in their "
                            "intended locations", "CAP-003", capabilities)


def check_closed_loop(capabilities):
    return capability_check(7, "Closed-loop vehicle scenarios execute without software "
                            "substitution", "CAP-008", capabilities)


def check_fault_recovery(evidence_dir):
    return record_check(8, "Fault detection and recovery scenarios pass",
                        evidence_dir / "recovery", "recovery scenario")


def check_time_resource(evidence_dir):
    description = ("Time synchronization and resource evidence meet declared virtual-scope "
                   "criteria")
    timing = record_check(9, description, evidence_dir / "timing", "timing")
    resource = record_check(9, description, evidence_dir / "resources", "resource")
    details = {"timing_records": timing["details"], "resource_records": resource["details"]}
    if timing["status"] != UNVERIFIED or resource["status"] != UNVERIFIED:
        statuses = (timing["status"], resource["status"])
        status = INCOMPLETE if INCOMPLETE in statuses else NOT_ESTABLISHED
        reason = f"TIMING_{timing['status']}; RESOURCE_{resource['status']}"
        evidence = (f"{timing['details']['valid_records']} valid timing records, "
                    f"{resource['details']['valid_records']} valid resource records")
        return outcome(9, description, status, evidence, details, reason)
    return outcome(9, description, UNVERIFIED,
                   f"{timing['details']['valid_records']} valid timing records, "
                   f"{resource['details']['valid_records']} valid resource records", details,
                   "NOT_INDEPENDENTLY_ADMITTED")


def check_requirement_traceability(verification_dir):
    description = ("All applicable SRS requirements and clauses have traceable verification "
                   "dispositions")
    document, error = load(verification_dir / "traceability.json")
    if error:
        return outcome(10, description, NOT_ESTABLISHED, error, {}, "TRACEABILITY_RECORD_ABSENT")
    covered = document.get("requirements_covered")
    # The controlled obligation count, not the referenced subset, is the scope this item
    # claims: a requirement nobody traced is still an applicable obligation.
    total = document.get("controlled_obligations")
    details = {"covered": covered, "total": total,
               "referenced": document.get("requirements_referenced"),
               "uncovered": document.get("requirements_uncovered")}
    if not all(stated(value) for value in (covered, total)) or total is None:
        return outcome(10, description, NOT_ESTABLISHED,
                       "traceability report records no obligation counts", details,
                       "TRACEABILITY_COUNTS_ABSENT")
    if total == 0:
        return outcome(10, description, NOT_ESTABLISHED, "no controlled obligations declared",
                       details, "EMPTY_DECLARED_SCOPE")
    if covered == 0:
        return outcome(10, description, INCOMPLETE,
                       f"{covered}/{total} controlled obligations have an admitted disposition",
                       details, "NO_ADMITTED_DISPOSITIONS")
    if covered < total:
        return outcome(10, description, INCOMPLETE,
                       f"{covered}/{total} controlled obligations have an admitted disposition",
                       details, "PARTIAL_ADMITTED_DISPOSITIONS")
    return outcome(10, description, UNVERIFIED,
                   f"{covered}/{total} obligations dispositioned, none admitted here",
                   details, "NOT_INDEPENDENTLY_ADMITTED")


def check_gap_documentation(inventory_dir):
    # Known gaps are a determinate deficit; an inventory that records no gaps has not
    # established that any gap assessment happened at all.
    description = ("Documented missing models and unsupported capabilities keep full-scope "
                   "completion unestablished")
    document, error = load(inventory_dir / "capabilities.json")
    if error:
        return outcome(11, description, NOT_ESTABLISHED, error, {}, "CAPABILITY_RECORD_ABSENT")
    summary = inventory_counts(document)
    if summary is None or not stated(summary.get("not_established")):
        return outcome(11, description, NOT_ESTABLISHED,
                       "capabilities record declares no gap count", summary or {},
                       "GAP_COUNT_ABSENT")
    gaps = summary["not_established"]
    if gaps == 0:
        return outcome(11, description, NOT_ESTABLISHED,
                       "0 capabilities recorded as not established; no gap assessment documented",
                       summary, "GAPS_NOT_DOCUMENTED")
    return outcome(11, description, INCOMPLETE,
                   f"{gaps} capabilities not established (documented gaps block full scope)",
                   summary, "DOCUMENTED_GAPS")


def check_ci_campaign(evidence_dir):
    return record_check(12, "The exact-main CI campaign passes with retained evidence",
                        evidence_dir / "ci", "CI campaign")


def build_checks(vhl_dir):
    inventory_dir = vhl_dir / "inventory"
    capabilities = load(inventory_dir / "capabilities.json")[0] or {}
    return [
        check_hardware_equivalents(inventory_dir),
        check_deployable_artifacts(inventory_dir),
        check_binary_identity(vhl_dir / "deployment"),
        record_check(4, "Every selected ECU boots its actual target software",
                     vhl_dir / "evidence" / "boot", "boot"),
        check_networks_connected(vhl_dir / "topology"),
        check_runtime_execution(capabilities.get("capabilities")),
        check_closed_loop(capabilities.get("capabilities")),
        check_fault_recovery(vhl_dir / "evidence"),
        check_time_resource(vhl_dir / "evidence"),
        check_requirement_traceability(vhl_dir / "verification"),
        check_gap_documentation(inventory_dir),
        check_ci_campaign(vhl_dir / "evidence"),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vhl-dir", type=Path, required=True,
                        help="Virtual lab root directory")
    parser.add_argument("--out", type=Path, required=True,
                        help="Status dashboard JSON destination: under build/ or anywhere "
                             "outside the controlled tree")
    add_read_only_option(parser)
    args = parser.parse_args()
    out = resolve_report_path(args.out, REPO, usage=parser.error)

    checks = build_checks(args.vhl_dir)
    counts = {status: sum(1 for row in checks if row["status"] == status)
              for status in (UNVERIFIED, NOT_ESTABLISHED, INCOMPLETE)}
    # Planning counts and file presence are never admitted evidence, so no item is
    # established here; the count is derived rather than assumed complete.
    established = sum(1 for row in checks if row["admitted"])

    dashboard = {
        "schema": "zarc.vhl-completion-dashboard/1",
        "completion": f"{established}/{ITEMS}",
        "established_count": established,
        "unverified_count": counts[UNVERIFIED],
        "not_established_count": counts[NOT_ESTABLISHED],
        "incomplete_count": counts[INCOMPLETE],
        "total_count": len(checks),
        "checks": checks,
        "full_scope_verdict": "BLOCKED",
        "acceptance": "NOT RUN",
        "limitations": ["Planning dashboard only; independent evidence admission required.",
                        "No item here reports an established or accepted state.",
                        "NOT ESTABLISHED means the record lacks the fields that would make "
                        "the claim; it is not a measured pass or failure."]
    }
    if len(checks) != ITEMS:
        raise ValueError(f"dashboard inventory changed: {len(checks)} items")

    if not dry_run_notice(out, dry_run=args.dry_run):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8")
    print(f"VHL Completion: {dashboard['completion']}")
    for check in checks:
        # An unverified item is not established; it is never reported as a determinate
        # failure, because that would contradict the status just written to the JSON.
        marker = "[INCOMPLETE]" if check["status"] == INCOMPLETE else "[NOT ESTABLISHED]"
        print(f"  {marker} Item {check['item']} ({check['status']}): {check['evidence']}")
    print(f"Full-scope verdict: {dashboard['full_scope_verdict']}; acceptance NOT RUN.")
    return int(dashboard["full_scope_verdict"] == "BLOCKED")


if __name__ == "__main__":
    raise SystemExit(main())
