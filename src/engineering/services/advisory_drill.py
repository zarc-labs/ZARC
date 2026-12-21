"""Synthetic-advisory maintenance drill; unresolved findings block the allocated gate."""
# SPDX-License-Identifier: Apache-2.0
import datetime as dt
import re

SCHEMA = "zarc.advisory-maintenance-drill/1"
ADVISORY_FIELDS = ("advisory_ref", "source", "received_on", "affected_component",
                   "affected_versions", "severity", "disclosure_state")
COMPONENT_FIELDS = ("component_id", "owner", "version", "supported", "distribution")
SEVERITY_LEVELS = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
DISCLOSURE_STATES = ("WITHDRAWN", "PUBLIC", "COORDINATED", "SUPPLIER_ONLY")
NOTIFICATION_ROLES = ("accountable_owner", "integration_maintainer", "security_contact")
MAX_ADVISING = 64


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("invalid drill date")
    return dt.date.fromisoformat(value)


def _identity(value):
    return isinstance(value, str) and 0 < len(value) <= 80


def _versions(value):
    return isinstance(value, list) and value and all(_identity(v) for v in value)


def run_advisory_drill(advisories, components, *, policy, as_of):
    """Trace intake, affected releases, triage, notification and remediation.

    Every advisory is synthetic input; the drill records what a maintenance
    response would decide for each stage and whether the allocated gate is clear.
    No notification is dispatched, no component is upgraded and no release is
    approved here — those authorities stay outside this module.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "severities", "notification_deadline_days",
            "remediation_deadline_days", "gate"}:
        raise ValueError("invalid advisory drill policy fields")
    if (policy["schema"] != "zarc.advisory-drill-policy/1"
            or not _identity(policy["policy_ref"]) or policy["gate"] != "ZARC-ADOPT-031"
            or not isinstance(policy["severities"], list)
            or not all(isinstance(v, str) and v in SEVERITY_LEVELS for v in policy["severities"])
            or not all(type(v) is int and 0 < v <= 90
                       for v in (policy["notification_deadline_days"],
                                 policy["remediation_deadline_days"]))):
        raise ValueError("invalid advisory drill policy")
    as_of = _date(as_of) if isinstance(as_of, str) else as_of
    if type(as_of) is not dt.date:
        raise ValueError("invalid drill as-of date")
    if not isinstance(advisories, list) or len(advisories) > MAX_ADVISING:
        raise ValueError("advisory list is not bounded")
    resolved = {}
    for item in components:
        if not isinstance(item, dict) or set(item) != set(COMPONENT_FIELDS):
            raise ValueError("invalid component inventory fields")
        if (not _identity(item["component_id"]) or not _identity(item["owner"])
                or not _identity(item["version"]) or item["supported"] not in ("supported", "ended", "unknown")
                or item["distribution"] not in ("distributed", "not-distributed", "unknown")):
            raise ValueError("invalid component inventory entry")
        if item["component_id"] in resolved:
            raise ValueError("duplicate component inventory entry")
        resolved[item["component_id"]] = item
    rows, findings = [], []
    for advisory in advisories:
        if not isinstance(advisory, dict) or set(advisory) != set(ADVISORY_FIELDS):
            raise ValueError("invalid advisory fields")
        if (not _identity(advisory["advisory_ref"]) or not _identity(advisory["source"])
                or not _identity(advisory["affected_component"])
                or not _versions(advisory["affected_versions"])
                or advisory["severity"] not in SEVERITY_LEVELS
                or advisory["disclosure_state"] not in DISCLOSURE_STATES):
            raise ValueError("invalid advisory entry")
        received = _date(advisory["received_on"])
        row_findings = []
        if received > as_of:
            row_findings.append("INTAKE_IN_FUTURE")
        if advisory["severity"] not in policy["severities"]:
            row_findings.append("TRIAGE_SEVERITY_NOT_IN_SCOPE")
        if advisory["disclosure_state"] in ("COORDINATED", "SUPPLIER_ONLY"):
            row_findings.append("DISCLOSURE_STATE_OPEN")
        component = resolved.get(advisory["affected_component"])
        if component is None:
            affected = []
            row_findings.append("AFFECTED_RELEASE_UNDETERMINED")
        else:
            affected = [version for version in advisory["affected_versions"]
                        if version == component["version"]]
            if component["supported"] == "ended":
                row_findings.append("AFFECTED_COMPONENT_SUPPORT_ENDED")
            if component["distribution"] == "unknown":
                row_findings.append("AFFECTED_DISTRIBUTION_UNRESOLVED")
        notification_due = received + dt.timedelta(days=policy["notification_deadline_days"])
        remediation_due = received + dt.timedelta(days=policy["remediation_deadline_days"])
        if affected and notification_due < as_of:
            row_findings.append("NOTIFICATION_OVERDUE")
        if affected and remediation_due < as_of:
            row_findings.append("REMEDIATION_OVERDUE")
        rows.append({"advisory_ref": advisory["advisory_ref"], "source": advisory["source"],
                     "intake": {"received_on": received.isoformat(),
                                "intake_record": "RECORDED_SYNTHETIC",
                                "source_authenticated": False},
                     "affected_component": advisory["affected_component"],
                     "affected_releases": affected,
                     "triage": {"severity": advisory["severity"],
                                "in_scope": advisory["severity"] in policy["severities"]},
                     "notification": {"recipient_role": component["owner"] if component else None,
                                      "due": notification_due.isoformat(),
                                      "overdue": bool(affected) and notification_due < as_of,
                                      "dispatch": "NOT RUN"},
                     "remediation": {"owner": component["owner"] if component else None,
                                     "due": remediation_due.isoformat(),
                                     "overdue": bool(affected) and remediation_due < as_of},
                     "findings": row_findings,
                     "status": "HOLD" if row_findings else "TRACE_COMPLETE"})
        for finding in row_findings:
            findings.append({"advisory_ref": advisory["advisory_ref"], "finding": finding})
    unresolved_count = sum(row["status"] == "HOLD" for row in rows)
    return {"schema": SCHEMA, "policy_ref": policy["policy_ref"], "as_of": as_of.isoformat(),
            "advisories": rows, "unresolved_findings": findings,
            "unresolved_count": unresolved_count,
            "gate": "BLOCKED" if unresolved_count else "CLEAR", "gate_authority": False,
            "release_approved": False, "notification_dispatch": "NOT RUN",
            "component_upgraded": False, "independent_review": "NOT RUN",
            "human_review": "NOT RUN", "acceptance": "NOT RUN"}
