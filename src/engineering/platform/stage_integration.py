# SPDX-License-Identifier: Apache-2.0
"""Synthetic multistage identity and responsibility reconciliation."""
from copy import deepcopy
import re

MAX_STAGES = 16
FIELDS = {"stage", "owner", "component", "component_sha256", "update_owner"}
OBSERVED = FIELDS | {"upstream_sha256", "compatibility", "approval_holder", "authorization_ref"}


def _identifier(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value) is not None


def _digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _row(row, fields):
    return (type(row) is dict and set(row) == fields
            and all(_identifier(row[k]) for k in FIELDS - {"component_sha256"})
            and _digest(row["component_sha256"]))


def reconcile_stages(plan, observations, *, approval_holder):
    """Compare a bounded ordered synthetic plan; never approve a real integration."""
    if not (_identifier(approval_holder) and type(plan) is list
            and 2 <= len(plan) <= MAX_STAGES and type(observations) is list
            and len(observations) <= MAX_STAGES):
        raise ValueError("invalid stage inventory")
    if not all(_row(row, FIELDS) for row in plan):
        raise ValueError("invalid planned stage")
    for key in ("stage", "owner", "component", "component_sha256"):
        if len({row[key] for row in plan}) != len(plan):
            raise ValueError("fixture stages must retain distinct " + key)
    observed = {}
    for row in observations:
        if not (_row(row, OBSERVED)
                and (row["upstream_sha256"] is None or _digest(row["upstream_sha256"]))
                and row["compatibility"] in ("COMPATIBLE", "INCOMPATIBLE", "UNKNOWN")
                and _identifier(row["approval_holder"])
                and (row["authorization_ref"] is None or _identifier(row["authorization_ref"]))):
            raise ValueError("invalid observed stage")
        if row["stage"] in observed:
            raise ValueError("duplicate observed stage")
        observed[row["stage"]] = row
    findings, stages = [], []
    upstream = None
    for expected in plan:
        stage = expected["stage"]
        actual = observed.pop(stage, None)
        reasons = []
        if actual is None:
            reasons.append("MISSING_STAGE")
        else:
            if any(actual[k] != expected[k] for k in FIELDS):
                reasons.append("IDENTITY_OR_RESPONSIBILITY_MISMATCH")
            if actual["upstream_sha256"] != upstream:
                reasons.append("UPSTREAM_IDENTITY_MISMATCH")
            if actual["compatibility"] != "COMPATIBLE":
                reasons.append("COMPATIBILITY_UNRESOLVED")
            if actual["approval_holder"] != approval_holder or actual["authorization_ref"] is None:
                reasons.append("AUTHORIZATION_UNRESOLVED")
        findings.extend({"stage": stage, "code": reason} for reason in reasons)
        stages.append({"expected": deepcopy(expected), "observed": deepcopy(actual)})
        upstream = expected["component_sha256"]
    findings.extend({"stage": stage, "code": "UNEXPECTED_STAGE"} for stage in sorted(observed))
    return {"schema": "zarc.synthetic-stage-integration/1", "stages": stages,
            "findings": findings, "approval_holder": approval_holder,
            "result": "HOLD" if findings else "READY_FOR_EXTERNAL_REVIEW",
            "authorization_verified": False, "deployment_authority": False,
            "acceptance": "NOT RUN"}
