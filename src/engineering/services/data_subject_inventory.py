"""Bounded review of a declared personal or sensitive-data inventory."""
# SPDX-License-Identifier: Apache-2.0
from .retention import CLASSES, assess_expiry

SCHEMA = "zarc.data-subject-inventory/1"
ENTRY_FIELDS = ("entry_ref", "subject_ref", "purpose", "accountable_owner", "data_class",
                "jurisdiction", "retention_start_ms", "active", "required_evidence",
                "legal_hold", "disposal_path", "raw_value_sha256")
DISPOSAL_PATHS = ("DELETION", "ANONYMIZATION", "RETAIN_WITH_HOLD")
MAX_ENTRIES = 256
MAX_TIME = 2**53 - 1


def _identity(value):
    return isinstance(value, str) and 0 < len(value) <= 80


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _time(value):
    return type(value) is int and 0 <= value <= MAX_TIME


def assess_inventory(entries, *, policy, now_ms):
    """Review a declared inventory for purpose, owner, scope, expiry and disposal.

    Entries are identified by a pseudonymous subject reference and a digest of the
    raw value; the inventory refuses any entry that would carry a raw personal value
    because the field set is exact. Out-of-scope purposes and unreviewed
    jurisdictions are excluded rather than filtered silently, and expiry reuses the
    classified-record rule review. No entry is deleted, anonymized, exported or
    transferred; host export stays with ZARC-HOST-014.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "approved_purposes", "approved_jurisdictions",
            "retention_rules", "max_entries"}:
        raise ValueError("invalid data inventory policy fields")
    if (policy["schema"] != "zarc.data-inventory-policy/1" or not _identity(policy["policy_ref"])
            or not isinstance(policy["approved_purposes"], list) or not policy["approved_purposes"]
            or not all(_identity(v) for v in policy["approved_purposes"])
            or not isinstance(policy["approved_jurisdictions"], list) or not policy["approved_jurisdictions"]
            or not all(_identity(v) for v in policy["approved_jurisdictions"])
            or not isinstance(policy["retention_rules"], list)
            or type(policy["max_entries"]) is not int
            or not 1 <= policy["max_entries"] <= MAX_ENTRIES
            or not _time(now_ms)):
        raise ValueError("invalid data inventory policy")
    if not isinstance(entries, list) or not 1 <= len(entries) <= policy["max_entries"]:
        raise ValueError("inventory outside the declared budget")
    rules = {}
    for rule in policy["retention_rules"]:
        if not isinstance(rule, dict) or rule.get("data_class") in rules:
            raise ValueError("invalid or duplicate retention rule")
        rules[rule["data_class"]] = rule
    rows, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != set(ENTRY_FIELDS):
            raise ValueError("inventory entry must declare exactly the bounded field set")
        if (not _identity(entry["entry_ref"]) or entry["entry_ref"] in seen
                or not _identity(entry["subject_ref"]) or not _identity(entry["purpose"])
                or not _identity(entry["accountable_owner"]) or not _identity(entry["jurisdiction"])
                or not _digest(entry["raw_value_sha256"])
                or not _time(entry["retention_start_ms"]) or entry["retention_start_ms"] > now_ms
                or any(type(entry[k]) is not bool for k in ("active", "required_evidence", "legal_hold"))
                or entry["disposal_path"] not in DISPOSAL_PATHS):
            raise ValueError("invalid or duplicate inventory entry")
        seen.add(entry["entry_ref"])
        reasons = []
        if entry["purpose"] not in policy["approved_purposes"]:
            reasons.append("PURPOSE_NOT_APPROVED")
        if entry["jurisdiction"] not in policy["approved_jurisdictions"]:
            reasons.append("JURISDICTION_NOT_REVIEWED")
        if entry["data_class"] not in CLASSES:
            reasons.append("DATA_CLASS_UNCLASSIFIED")
        if entry["disposal_path"] == "RETAIN_WITH_HOLD" and not (entry["legal_hold"] or entry["required_evidence"]):
            reasons.append("DISPOSAL_PATH_UNEARNED")
        decision = "EXCLUDED" if reasons else "INCLUDED"
        expiry = None
        if not reasons:
            record = {"data_class": entry["data_class"], "retention_start_ms": entry["retention_start_ms"],
                      "active": entry["active"], "required_evidence": entry["required_evidence"],
                      "legal_hold": entry["legal_hold"]}
            expiry = assess_expiry(rules.get(entry["data_class"]), record, now_ms=now_ms)
            if expiry["decision"] == "DISPOSAL_CANDIDATE":
                decision = "DISPOSAL_CANDIDATE"
        rows.append({"entry_ref": entry["entry_ref"], "subject_ref": entry["subject_ref"],
                     "purpose": entry["purpose"], "accountable_owner": entry["accountable_owner"],
                     "data_class": entry["data_class"], "jurisdiction": entry["jurisdiction"],
                     "disposal_path": entry["disposal_path"], "decision": decision,
                     "exclusion_reasons": reasons, "expiry_decision": expiry["decision"] if expiry else None,
                     "expiry_reason": expiry["reason"] if expiry else None})
    included = [row for row in rows if row["decision"] != "EXCLUDED"]
    return {"schema": SCHEMA, "policy_ref": policy["policy_ref"], "entry_count": len(rows),
            "included_count": len(included),
            "excluded_count": len(rows) - len(included),
            "disposal_candidates": sum(row["decision"] == "DISPOSAL_CANDIDATE" for row in rows),
            "entries": rows, "owner_approval": "NOT SUPPLIED",
            "jurisdictional_review": "DECLARED_ONLY", "raw_values_retained": False,
            "deletion_authority": False, "anonymization_authority": False,
            "external_transfer_authority": False, "host_export_authority": False,
            "host_export_constraint": "ZARC-HOST-014", "acceptance": "NOT RUN"}
