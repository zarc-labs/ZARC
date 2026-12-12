"""Local Studio projections of existing trace and dependency review engines."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path
import subprocess

from . import studio_project as studio
from .evidence_validity import assess_dependency_change, identifier as valid_identity
from .serialization import canonical_bytes, sha256_object
from engineering.pipeline.generate_implementation_register import make, read
from engineering.tooling.pipeline.bidirectional_trace import build_trace

CONTROLLED = Path("docs/requirements/5.0.0")


def require_revision(root, revision):
    """Refuse a different or modified tracked source revision."""
    if (studio.git_head(root) != revision or subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=root, text=True).strip()):
        raise ValueError("Studio review requires the pinned clean tracked checkout")


def select_trace(report, identifier):
    """Find a requirement, clause, verification ID or stakeholder need."""
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError("Enter a requirement, clause, verification or need ID")
    identifier = identifier.strip()
    rows = {row["id"]: row for row in report["rows"]}
    ids = {identifier} if identifier in rows else set()
    for key in ("needs", "verification_ids"):
        ids.update(report["reverse"][key].get(identifier, []))
    if identifier in rows:
        ids.update(report["reverse"]["clauses"].get(identifier, []))
    if not ids and identifier not in report["reverse"]["needs"]:
        raise ValueError("Unknown trace identity")
    if not ids <= rows.keys():
        raise ValueError("Trace index refers to an unknown obligation")
    return [rows[key] for key in sorted(ids)]


def trace_view(project, root, identifier):
    """Use the canonical development register; do not infer executed evidence."""
    root = Path(root)
    revision = studio.project(project)["source_commit"]
    require_revision(root, revision)
    register = make(root)
    report = build_trace(
        register, read(root, CONTROLLED / "needs.csv", "ID"),
        read(root, CONTROLLED / "requirements.csv", "ID"),
        read(root, CONTROLLED / "clauses.csv", "Clause_ID"),
        read(root, CONTROLLED / "trace.csv", "Requirement_ID"),
    )
    require_revision(root, revision)
    if report["source_commit"] != revision or report["acceptance"] != "NOT RUN":
        raise ValueError("Trace report revision or scope differs")
    rows = select_trace(report, identifier)
    return studio.seal({
        "schema": "zarc.studio-trace-view/1",
        "source_commit": revision,
        "requirements_manifest_sha256": report["requirements_manifest_sha256"],
        "query": identifier.strip(),
        "rows": rows,
        "limitations": report["limitations"],
        "execution": "NOT JOINED",
        "acceptance": "NOT RUN",
        "conformance": "C0",
    })


def dependency_view(project, baseline, active, checks):
    """Assess locally supplied declared pins using the existing conservative policy."""
    revision = studio.project(project)["source_commit"]
    report = assess_dependency_change(
        studio.read(baseline), studio.read(active), studio.read(checks))
    return studio.seal({
        "schema": "zarc.studio-dependency-view/1",
        "project_source_commit": revision,
        "input_source_authentication": "NOT VERIFIED",
        "assessment": report,
        "reuse_authorized": False,
        "recipient_decision": "NOT_RECORDED",
        "native_execution": "NOT RUN",
        "acceptance": "NOT RUN",
        "conformance": "C0",
    })


def recipient_campaign(project, document):
    """Assess explicit local recipient configurations without merging their authority."""
    p = studio.project(project)
    if (type(document) is not dict or set(document) != {"schema", "source_commit", "recipients"}
            or document["schema"] != "zarc.studio-recipient-campaign/1"
            or document["source_commit"] != p["source_commit"]):
        raise ValueError("Invalid recipient campaign or project revision")
    recipients = document["recipients"]
    if type(recipients) is not list or not 1 <= len(recipients) <= 32:
        raise ValueError("Select 1 to 32 recipient configurations")
    seen, rows, total = set(), [], 0
    for entry in recipients:
        if type(entry) is not dict or set(entry) != {
                "supplier_id", "recipient_id", "configuration_id", "baseline", "active", "checks"}:
            raise ValueError("Invalid recipient campaign fields")
        key = tuple(entry[field] for field in ("supplier_id", "recipient_id", "configuration_id"))
        if not all(valid_identity(value) for value in key) or key in seen:
            raise ValueError("Invalid or duplicate supplier/recipient/configuration identity")
        seen.add(key)
        checks = entry["checks"]
        if type(checks) is not list:
            raise ValueError("Invalid check inventory")
        total += len(checks)
        if total > 10000:
            raise ValueError("Campaign exceeds total check limit")
        assessment = assess_dependency_change(entry["baseline"], entry["active"], checks)
        record = {"supplier_id": key[0], "recipient_id": key[1], "configuration_id": key[2],
                  "assessment": assessment, "recipient_decision": "NOT_RECORDED",
                  "reuse_authorized": False, "acceptance": "NOT RUN"}
        rows.append(studio.seal(record))
    rows.sort(key=lambda item: tuple(item["record"][field] for field in
                                     ("supplier_id", "recipient_id", "configuration_id")))
    report = studio.seal({
        "schema": "zarc.studio-recipient-campaign-report/1",
        "source_commit": p["source_commit"],
        "project_sha256": sha256_object(p),
        "campaign_sha256": sha256_object(document),
        "recipients": rows,
        "recipient_configurations": len(rows),
        "required_check_count": total,
        "input_source_authentication": "NOT VERIFIED",
        "recipient_decision": "NOT_RECORDED",
        "reuse_authorized": False,
        "native_execution": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0",
    })
    if len(canonical_bytes(report)) + 1 > 2_000_000:
        raise ValueError("Campaign report exceeds local review file limit; split the campaign")
    return report


def recipient_campaign_view(project, path):
    return recipient_campaign(project, studio.read(path))


def verify_recipient_campaign(project, campaign_path, report_path, expected_sha256):
    """Recompute a retained report; a matching digest is not recipient approval."""
    if type(expected_sha256) is not str or not studio.HASH.fullmatch(expected_sha256):
        raise ValueError("Expected campaign report digest required")
    report = studio.read(report_path)
    if (type(report) is not dict or set(report) != {"record", "record_sha256"}
            or report["record_sha256"] != expected_sha256
            or sha256_object(report["record"]) != expected_sha256):
        raise ValueError("Campaign report digest mismatch")
    if report != recipient_campaign_view(project, campaign_path):
        raise ValueError("Campaign report differs from independently recomputed declarations")
    return studio.seal({
        "schema": "zarc.studio-recipient-campaign-verification/1",
        "source_commit": studio.project(project)["source_commit"],
        "campaign_report_sha256": expected_sha256,
        "local_recomputation": "MATCH",
        "input_source_authentication": "NOT VERIFIED",
        "recipient_decision": "NOT_RECORDED",
        "reuse_authorized": False,
        "native_execution": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0",
    })
