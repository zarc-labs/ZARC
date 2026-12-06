"""Conservative candidate change classification and shadow regression selection."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import re

from .serialization import sha256_object

CLASSES = {"requirement", "interface", "configuration", "implementation",
           "toolchain", "resource", "timing", "authority"}
RESULTS = {"PASS", "FAIL", "UNRESOLVED", "NOT RUN", "SKIPPED", "PARTIAL"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,120}", value) is not None


def validate_snapshot(snapshot):
    require(isinstance(snapshot, dict) and set(snapshot) == {"configuration_sha256", "dependencies"},
            "invalid snapshot shape")
    require(digest(snapshot["configuration_sha256"]), "invalid configuration pin")
    dependencies = snapshot["dependencies"]
    require(isinstance(dependencies, dict) and 0 < len(dependencies) <= 10000,
            "invalid dependency inventory")
    for key, row in dependencies.items():
        require(identifier(key) and isinstance(row, dict) and set(row) == {"kind", "semantic_sha256"},
                "invalid dependency declaration")
        require(isinstance(row["kind"], str) and row["kind"] in CLASSES
                and (row["semantic_sha256"] is None or digest(row["semantic_sha256"])),
                "invalid dependency kind or identity")


def assess_dependency_change(baseline, active, checks):
    """Classify explicit dependency pins; never authorize a test waiver.

    Each check binds an existing source result, exact source configuration and
    artifact. A null semantic pin means unknown. A different configuration
    conservatively invalidates otherwise passing evidence. This evaluates
    declarations and not authenticity, source data semantics or actual runtime.
    """
    validate_snapshot(baseline)
    validate_snapshot(active)
    before, after = baseline["dependencies"], active["dependencies"]
    changed, unknown = set(), set()
    for key in set(before) | set(after):
        old, new = before.get(key), after.get(key)
        if old is None or new is None:
            changed.add(key)
            unknown.add(key)  # addition/removal may change dependency closure
        elif old["semantic_sha256"] is None or new["semantic_sha256"] is None:
            unknown.add(key)
        elif old != new:
            changed.add(key)
    require(isinstance(checks, list) and 0 < len(checks) <= 10000, "invalid check inventory")
    rows, seen = [], set()
    config_changed = baseline["configuration_sha256"] != active["configuration_sha256"]
    for row in checks:
        require(isinstance(row, dict) and set(row) == {"check_id", "dependencies", "mandatory",
                "source_result", "source_configuration_sha256", "source_evidence_sha256"},
                "invalid check fields")
        key, deps = row["check_id"], row["dependencies"]
        require(identifier(key) and key not in seen, "duplicate or invalid check identity")
        seen.add(key)
        require(isinstance(deps, list) and all(identifier(dep) for dep in deps)
                and len(set(deps)) == len(deps), "invalid check dependency list")
        require(type(row["mandatory"]) is bool and isinstance(row["source_result"], str)
                and row["source_result"] in RESULTS and digest(row["source_configuration_sha256"])
                and (row["source_evidence_sha256"] is None or digest(row["source_evidence_sha256"])),
                "invalid source observation")
        reasons = []
        if config_changed or row["source_configuration_sha256"] != baseline["configuration_sha256"]:
            reasons.append("CONFIGURATION_CHANGED_OR_MISMATCH")
        relevant_changed = sorted(set(deps) & changed)
        relevant_unknown = sorted((set(deps) & unknown) | (set(deps) - set(before)) | (set(deps) - set(after)))
        if relevant_changed:
            reasons.append("DEPENDENCY_CHANGED")
        if relevant_unknown or not deps:
            reasons.append("DEPENDENCY_UNKNOWN")
        if row["source_evidence_sha256"] is None or row["source_result"] != "PASS":
            reasons.append("SOURCE_EVIDENCE_NOT_PASSING_OR_MISSING")
        if config_changed or row["source_configuration_sha256"] != baseline["configuration_sha256"] or relevant_changed:
            state = "INVALIDATED"
        elif reasons:
            state = "HELD"
        else:
            state = "CANDIDATE_UNCHANGED"
        rows.append({"check_id": key, "state": state, "reasons": reasons,
                     "changed_dependencies": relevant_changed, "unknown_dependencies": relevant_unknown,
                     "source_result": row["source_result"],
                     "source_evidence_sha256": row["source_evidence_sha256"],
                     "mandatory": row["mandatory"], "reuse_authorized": False,
                     "source_result_unchanged": True, "recipient_decision": "NOT_RECORDED"})
    rows.sort(key=lambda row: row["check_id"])
    return {"schema": "synthetic.dependency-impact/1",
            "baseline_sha256": sha256_object(baseline), "active_sha256": sha256_object(active),
            "checks_sha256": sha256_object(checks),
            "changed_dependencies": sorted(changed), "unknown_dependencies": sorted(unknown),
            "configuration_changed": config_changed, "checks": rows,
            "proposed_recheck": [r["check_id"] for r in rows if r["state"] != "CANDIDATE_UNCHANGED"],
            "required_execution": sorted(seen),  # full reference stays required
            "mandatory_execution": [r["check_id"] for r in rows if r["mandatory"]],
            "reduction_allowed": False, "reuse_authorized": False,
            "approval": "NOT RECORDED", "acceptance": "NOT RUN", "conformance": "C0"}


def compare_reference(assessment, expected_recheck):
    """Score proposed selection against a separately supplied expected set."""
    require(isinstance(expected_recheck, list) and all(identifier(x) for x in expected_recheck)
            and len(set(expected_recheck)) == len(expected_recheck), "invalid reference inventory")
    reference = set(expected_recheck)
    all_checks = set(assessment["required_execution"])
    require(reference <= all_checks, "unknown reference check")
    proposed = set(assessment["proposed_recheck"])
    require(proposed <= all_checks, "unknown proposed check")
    return {"expected_recheck": sorted(reference), "proposed_recheck": sorted(proposed),
            "missed_affected_checks": sorted(reference - proposed),
            "unnecessary_rechecks": sorted(proposed - reference),
            "reference_matches": reference == proposed, "reference_authority": "NOT VERIFIED",
            "reduction_allowed": False, "acceptance": "NOT RUN"}
