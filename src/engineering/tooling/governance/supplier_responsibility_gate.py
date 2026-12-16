"""Reconcile supplier admission responsibility allocations (ZARC-SUP-004)."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re


def digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def fields(record, names):
    require(type(record) is dict and set(record) == set(names.split()), "invalid record fields")


def text(value):
    return type(value) is str and 0 < len(value) <= 512 and bool(value.strip()) and value == value.strip()


def pin(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def reconcile(inventory, allocation, *, inventory_sha256, allocation_sha256):
    """Match responsibilities to the complete caller-pinned supplier inventory.

    Approval references are supplied metadata, not authenticated decisions.
    """
    require(pin(inventory_sha256) and digest(inventory) == inventory_sha256
            and pin(allocation_sha256) and digest(allocation) == allocation_sha256,
            "input identity mismatch")
    fields(inventory, "schema supplier configuration dependencies")
    fields(allocation, "schema inventory_sha256 supplier configuration responsibilities")
    require(inventory["schema"] == "zarc.supplier-dependency-inventory/1"
            and allocation["schema"] == "zarc.supplier-responsibilities/1"
            and allocation["inventory_sha256"] == inventory_sha256
            and all(text(inventory[k]) and inventory[k] == allocation[k]
                    for k in ("supplier", "configuration")), "supplier scope mismatch")
    deps = inventory["dependencies"]
    assignments = allocation["responsibilities"]
    require(type(deps) is dict and 0 < len(deps) <= 1024
            and type(assignments) is dict and set(assignments) <= set(deps),
            "invalid dependency or assignment inventory")
    rows = []
    for key, dep in sorted(deps.items()):
        fields(dep, "version artifact_sha256")
        require(text(key) and text(dep["version"]) and pin(dep["artifact_sha256"]),
                "invalid dependency identity")
        row = assignments.get(key)
        reasons = []
        if row is None:
            reasons.append("RESPONSIBILITY_MISSING")
        else:
            fields(row, "version artifact_sha256 maintenance_owner change_impact_owner escalation_owner maintenance_scope impact_scope approval")
            require(row["version"] == dep["version"] and row["artifact_sha256"] == dep["artifact_sha256"],
                    "assignment dependency mismatch")
            for name in ("maintenance_owner", "change_impact_owner", "escalation_owner",
                         "maintenance_scope", "impact_scope"):
                require(row[name] is None or text(row[name]), "invalid responsibility value")
                if row[name] is None:
                    reasons.append(name.upper() + "_MISSING")
            approval = row["approval"]
            if approval is None:
                reasons.append("APPROVAL_MISSING")
            else:
                fields(approval, "reviewer decision record_sha256")
                require(text(approval["reviewer"]) and pin(approval["record_sha256"])
                        and approval["decision"] in ("APPROVED", "REJECTED", "PENDING"),
                        "invalid approval reference")
                if approval["decision"] != "APPROVED":
                    reasons.append("APPROVAL_NOT_GRANTED")
        rows.append({"dependency": key, **dep, "responsibility": row,
                     "reasons": reasons, "status": "HOLD" if reasons else "RECORD_COMPLETE"})
    return {"schema": "zarc.supplier-responsibility-review/1", "requirement_id": "ZARC-SUP-004",
            "supplier": inventory["supplier"], "configuration": inventory["configuration"],
            "inventory_sha256": inventory_sha256, "allocation_sha256": allocation_sha256,
            "rows": rows, "development_verdict": "HOLD" if any(r["reasons"] for r in rows) else "RECORDS_COMPLETE",
            "approval_authenticity": "NOT VERIFIED", "acceptance": "NOT RUN"}
