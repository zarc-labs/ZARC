"""Conservative candidate change classification and shadow regression selection."""
# SPDX-License-Identifier: Apache-2.0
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
                     "recipient_decision": "NOT_RECORDED"})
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
    """Score proposed selection against a separately supplied expected set.

    The report names missed affected checks and unnecessary reruns, the
    comparison uncertainty and the unresolved dependencies carried by the
    assessment, and any mandatory check the proposed selection would waive
    without recorded approval. The reference stays unauthenticated and no
    comparison authorizes reduction.
    """
    require(isinstance(expected_recheck, list) and all(identifier(x) for x in expected_recheck)
            and len(set(expected_recheck)) == len(expected_recheck), "invalid reference inventory")
    reference = set(expected_recheck)
    all_checks = set(assessment["required_execution"])
    require(reference <= all_checks, "unknown reference check")
    proposed = set(assessment["proposed_recheck"])
    require(proposed <= all_checks, "unknown proposed check")
    unresolved = sorted(assessment["unknown_dependencies"])
    unknown_checks = sorted(row["check_id"] for row in assessment["checks"]
                            if row["unknown_dependencies"])
    mandatory = sorted(assessment["mandatory_execution"])
    return {"expected_recheck": sorted(reference), "proposed_recheck": sorted(proposed),
            "missed_affected_checks": sorted(reference - proposed),
            "unnecessary_rechecks": sorted(proposed - reference),
            "reference_matches": reference == proposed, "reference_authority": "NOT VERIFIED",
            "uncertainty": {
                "reference_authority": "NOT VERIFIED",
                "unresolved_dependencies": unresolved,
                "checks_with_unknown_dependencies": unknown_checks,
                "resolution": "UNRESOLVED" if (unresolved or unknown_checks)
                else "NO_OPEN_DEPENDENCY_UNCERTAINTY"},
            "unresolved_dependencies": unresolved,
            "mandatory_execution": mandatory,
            "mandatory_waived_without_approval": sorted(set(mandatory) - proposed),
            "reduction_allowed": False, "acceptance": "NOT RUN"}


# ZARC-ENG-005: explicit per-evidence validity declarations.
SCOPE_FIELDS = {"configuration_sha256", "workload_sha256", "method_id",
                "method_version", "assumptions", "validity_boundaries",
                "invalidation_triggers"}


def _scope_text(value):
    return isinstance(value, str) and 0 < len(value) <= 1024 and bool(value.strip())


def _scope_fields(scope, configuration, dependencies, evidence=None, source=False):
    """Return field-specific declaration issues; do not authenticate claims."""
    expected = SCOPE_FIELDS | ({"evidence_sha256"} if source else set())
    if not isinstance(scope, dict):
        return [(field, "MISSING") for field in sorted(expected)]
    issues = [(field, "MISSING") for field in sorted(expected - scope.keys())]
    if scope.keys() - expected:
        issues.append(("$scope", "UNKNOWN_FIELDS"))
    validators = {
        "configuration_sha256": lambda v: digest(v) and v == configuration,
        "workload_sha256": digest,
        "method_id": identifier,
        "method_version": identifier,
        "assumptions": lambda v: isinstance(v, list) and 0 < len(v) <= 256
        and all(_scope_text(x) for x in v) and len(set(v)) == len(v),
        "validity_boundaries": lambda v: isinstance(v, dict) and 0 < len(v) <= 256
        and all(identifier(k) and _scope_text(x) for k, x in v.items()),
        "invalidation_triggers": lambda v: isinstance(v, list)
        and all(identifier(x) for x in v) and bool(v)
        and len(set(v)) == len(v) and set(v) == set(dependencies),
    }
    if source:
        validators["evidence_sha256"] = lambda v: digest(v) and v == evidence
    for field in sorted(expected & scope.keys()):
        if not validators[field](scope[field]):
            issues.append((field, "INVALID_OR_UNBOUND"))
    return issues


def assess_scoped_dependency_change(baseline, active, checks, scopes):
    """Apply ENG-005 scope checks in addition to the existing impact analysis.

    Scopes are keyed by check_id, with a declared owner, source declaration and
    requested declaration. The source also binds the prior evidence digest.
    Exact declaration equality is conservative, not proof of semantic equivalence.
    No successful comparison grants reuse, test reduction or recipient approval.
    """
    report = assess_dependency_change(baseline, active, checks)
    by_id = {row["check_id"]: row for row in checks}
    require(isinstance(scopes, dict) and set(scopes) <= set(by_id),
            "unknown scope check identity")
    for result in report["checks"]:
        key = result["check_id"]
        check = by_id[key]
        item = scopes.get(key)
        issues = []
        if not isinstance(item, dict):
            item = {}
        if item.keys() - {"owner", "source", "requested"}:
            issues.append(("$scope", "UNKNOWN_FIELDS"))
        owner = item.get("owner")
        if not _scope_text(owner):
            owner = "UNASSIGNED"
            issues.append(("owner", "MISSING_OR_INVALID"))
        source, requested = item.get("source"), item.get("requested")
        for label, scope, config in (
                ("source", source, check["source_configuration_sha256"]),
                ("requested", requested, active["configuration_sha256"])):
            issues.extend((label + "." + field, reason) for field, reason in
                          _scope_fields(scope, config, check["dependencies"],
                                        check["source_evidence_sha256"], label == "source"))
        if not issues:
            for field in sorted(SCOPE_FIELDS):
                a, b = source[field], requested[field]
                if field == "invalidation_triggers":
                    a, b = sorted(a), sorted(b)
                if a != b:
                    issues.append(("requested." + field, "INCOMPATIBLE"))
        result["scope_review"] = {
            "owner": owner,
            "state": "REJECTED" if issues else "COMPATIBLE_DECLARATIONS",
            "issues": [{"field": field, "reason": reason, "owner": owner}
                       for field, reason in issues],
        }
        if issues:
            result["reasons"].append("EVIDENCE_SCOPE_REJECTED")
            if result["state"] != "INVALIDATED":
                result["state"] = "HELD"
    report["schema"] = "synthetic.scoped-dependency-impact/1"
    report["scope_declarations_sha256"] = sha256_object(scopes)
    report["proposed_recheck"] = [row["check_id"] for row in report["checks"]
                                  if row["state"] != "CANDIDATE_UNCHANGED"]
    return report


# ZARC-ENG-005: evidence package integration above the declaration interface.
PACKAGE_FIELDS = {"schema", "package_id", "owner", "declaration", "files"}
PACKAGE_DECLARATION_CHECKS = {
    "configuration_sha256": digest,
    "workload_sha256": digest,
    "method_id": identifier,
    "method_version": identifier,
    "assumptions": lambda v: isinstance(v, list) and 0 < len(v) <= 256
    and all(_scope_text(x) for x in v) and len(set(v)) == len(v),
    "validity_boundaries": lambda v: isinstance(v, dict) and 0 < len(v) <= 256
    and all(identifier(k) and _scope_text(x) for k, x in v.items()),
    "invalidation_triggers": lambda v: isinstance(v, list) and bool(v)
    and all(identifier(x) for x in v) and len(set(v)) == len(v),
}


def inspect_evidence_package(package):
    """Inspect a retained evidence package for complete declared scope.

    The package carries its file inventory with retained digests plus the
    configuration, workload, method version, assumptions, validity boundaries
    and invalidation triggers the obligation requires. A rejection names every
    missing or incompatible field together with the responsible owner. Package
    bytes are caller-retained: producer authenticity is not established here
    and this inspection never authorizes reuse.
    """
    require(isinstance(package, dict) and set(package) == PACKAGE_FIELDS,
            "invalid evidence package")
    require(package["schema"] == "zarc.evidence-package/1",
            "unsupported evidence package schema")
    require(identifier(package["package_id"]), "invalid package identity")
    owner = package["owner"]
    require(_scope_text(owner), "invalid responsible owner")
    files = package["files"]
    require(isinstance(files, list) and 0 < len(files) <= 4096,
            "invalid package file inventory")
    paths = set()
    for entry in files:
        require(isinstance(entry, dict) and set(entry) == {"path", "sha256"}
                and _scope_text(entry["path"]) and digest(entry["sha256"]),
                "invalid package file declaration")
        require(entry["path"] not in paths, "duplicate package file path")
        paths.add(entry["path"])
    declaration = package["declaration"]
    issues = []
    if not isinstance(declaration, dict):
        issues = [(field, "MISSING") for field in sorted(SCOPE_FIELDS)]
    else:
        if declaration.keys() - SCOPE_FIELDS:
            issues.append(("$declaration", "UNKNOWN_FIELDS"))
        for field in sorted(SCOPE_FIELDS):
            if field not in declaration:
                issues.append((field, "MISSING"))
            elif not PACKAGE_DECLARATION_CHECKS[field](declaration[field]):
                issues.append((field, "INCOMPATIBLE"))
    return {
        "schema": "zarc.evidence-package-inspection/1",
        "package_id": package["package_id"],
        "package_sha256": sha256_object(package),
        "file_count": len(files),
        "owner": owner,
        "state": "REJECTED" if issues else "SCOPE_COMPLETE",
        "missing_or_incompatible_fields": [
            {"field": field, "reason": reason, "owner": owner} for field, reason in issues],
        "reuse_authorized": False,
        "producer_authentication": "NOT VERIFIED",
        "acceptance": "NOT RUN",
    }


REUSE_DECISION_SCHEMA = "zarc.evidence-reuse-decision/1"
REUSE_ACTIONS = ("ACCEPT_REUSE", "REJECT_REUSE", "DEFER")
REUSE_DECISION_FIELDS = {"schema", "package_id", "package_sha256",
                         "recipient_organization", "action", "rationale"}


def record_reuse_decision(package, decision, *, expected_package_sha256):
    """Bind a recipient-organization reuse decision to one inspected package.

    The decision must name the exact package identity and digest that the
    caller expects; a package that is not scope-complete is never accepted for
    reuse. An ACCEPT_REUSE action authorizes reuse within the recorded scope
    only; independent review and reviewer independence remain outside this
    software boundary.
    """
    inspection = inspect_evidence_package(package)
    require(digest(expected_package_sha256), "invalid expected package digest")
    require(inspection["package_sha256"] == expected_package_sha256,
            "package pin mismatch")
    require(inspection["state"] == "SCOPE_COMPLETE",
            "evidence package scope incomplete")
    require(isinstance(decision, dict) and set(decision) == REUSE_DECISION_FIELDS,
            "invalid reuse decision fields")
    require(decision["schema"] == REUSE_DECISION_SCHEMA,
            "unsupported reuse decision schema")
    require(decision["package_id"] == inspection["package_id"]
            and decision["package_sha256"] == expected_package_sha256,
            "decision does not bind the inspected package")
    require(_scope_text(decision["recipient_organization"]),
            "invalid recipient organization")
    require(decision["action"] in REUSE_ACTIONS, "unsupported reuse action")
    require(_scope_text(decision["rationale"]),
            "explicit bounded rationale required")
    return {
        "schema": REUSE_DECISION_SCHEMA,
        "evidence_id": {
            "package_id": inspection["package_id"],
            "package_sha256": expected_package_sha256,
        },
        "recipient_organization": decision["recipient_organization"],
        "action": decision["action"],
        "rationale": decision["rationale"],
        "reuse_authorized": decision["action"] == "ACCEPT_REUSE",
        "independent_review": "NOT VERIFIED",
        "reviewer_independence": "NOT ESTABLISHED",
        "acceptance": "NOT RUN",
    }
