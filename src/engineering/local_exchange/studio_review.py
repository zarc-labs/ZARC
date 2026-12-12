"""Local Studio projections of existing trace and dependency review engines."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path
import subprocess

from . import studio_project as studio
from .evidence_validity import assess_dependency_change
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
