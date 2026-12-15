"""CR-006: candidate retention decisions, not deletion or disclosure authority."""
# SPDX-License-Identifier: Apache-2.0

CLASSES = frozenset((
    "engineering-facts", "configuration-records", "runtime-observations",
    "evidence-records", "model-ai-data", "calibration-policy", "provenance-licence",
))
MAX_MS = 2**53 - 1
DAY_MS = 86_400_000


def _integer(value):
    return type(value) is int and 0 <= value <= MAX_MS


def _fields(obj, names):
    return type(obj) is dict and set(obj) == set(names)


def assess_expiry(rule, record, *, now_ms):
    """Pure review of a single classified record and an explicit class rule.

    The caller must independently verify the deployment's approved rule, time
    basis, record identity and current holds before performing any mutation.
    """
    if not _integer(now_ms):
        raise ValueError("invalid review time")
    if (not _fields(record, ("data_class", "retention_start_ms", "active",
                             "required_evidence", "legal_hold"))
            or record["data_class"] not in CLASSES
            or not _integer(record["retention_start_ms"])
            or record["retention_start_ms"] > now_ms
            or any(type(record[k]) is not bool for k in
                   ("active", "required_evidence", "legal_hold"))):
        raise ValueError("invalid or unclassified record")
    result = {"decision": "RETAIN", "reason": "POLICY_UNAVAILABLE",
              "deletion_authority": False, "external_transfer_authority": False}
    for key in ("legal_hold", "required_evidence", "active"):
        if record[key]:
            return dict(result, reason=key.upper())
    if rule is None:
        return result
    if (not _fields(rule, ("data_class", "minimum_days", "maximum_days",
                           "retention_days", "approval_ref"))
            or rule["data_class"] != record["data_class"]
            or not isinstance(rule["approval_ref"], str)
            or not rule["approval_ref"].strip()
            or any(not _integer(rule[k]) or rule[k] > MAX_MS // DAY_MS
                   for k in ("minimum_days", "maximum_days", "retention_days"))
            or not rule["minimum_days"] <= rule["retention_days"] <= rule["maximum_days"]):
        raise ValueError("invalid retention rule")
    age = now_ms - record["retention_start_ms"]
    if age < rule["retention_days"] * DAY_MS:
        return dict(result, reason="NOT_EXPIRED")
    return dict(result, decision="DISPOSAL_CANDIDATE", reason="EXPIRED")
