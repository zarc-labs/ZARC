"""Validate candidate acceptance-verdict reviewer metadata (ZARC-VER-022)."""
# SPDX-License-Identifier: Apache-2.0
from datetime import date
import re


_LEVEL = {"SELF": 0, "SEPARATE_REVIEWER": 1, "EXTERNAL_ORGANIZATION": 2}


def _text(value):
    return type(value) is str and bool(value.strip()) and value == value.strip()


def _digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _strings(values):
    return (type(values) is list and all(_text(v) for v in values)
            and len(set(values)) == len(values))


def _date(value):
    if type(value) is not str or re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is None:
        raise ValueError("invalid review date")
    return date.fromisoformat(value)


def validate_verdict(policy, verdict, *, as_of):
    """Match one candidate verdict to externally supplied gate policy.

    A matching record is review input, not independent authentication, a
    signature, competence accreditation, or an authorized gate decision.
    """
    fields = {"requirement_id", "gate", "scope", "evidence_sha256",
              "required_independence", "required_competence",
              "author_ids", "author_organizations"}
    if type(policy) is not dict or set(policy) != fields:
        raise ValueError("invalid gate policy fields")
    if (not all(_text(policy[k]) for k in ("requirement_id", "gate", "scope"))
            or not _digest(policy["evidence_sha256"])
            or not _text(policy["required_independence"])
            or policy["required_independence"] not in _LEVEL
            or not all(_strings(policy[k]) and policy[k] for k in
                       ("required_competence", "author_ids", "author_organizations"))):
        raise ValueError("invalid gate policy values")
    deadline = _date(as_of)
    reasons = []
    actual = None
    if verdict is None:
        reasons.append("VERDICT_MISSING")
    else:
        fields = {"requirement_id", "gate", "scope", "evidence_sha256", "reviewer_id",
                  "reviewer_name", "organization", "competence", "conflict_declaration",
                  "independence_level", "date", "verdict"}
        if type(verdict) is not dict or set(verdict) != fields:
            raise ValueError("invalid verdict fields")
        if (not all(_text(verdict[k]) for k in ("requirement_id", "gate", "scope",
                    "reviewer_id", "reviewer_name", "organization", "conflict_declaration",
                    "independence_level", "verdict"))
                or not _digest(verdict["evidence_sha256"])
                or not _strings(verdict["competence"])
                or verdict["conflict_declaration"] not in ("NONE_DECLARED", "CONFLICT", "UNKNOWN")
                or verdict["independence_level"] not in _LEVEL
                or verdict["verdict"] not in ("PASS", "FAIL", "INCONCLUSIVE")):
            raise ValueError("invalid verdict values")
        reviewed = _date(verdict["date"])
        if reviewed > deadline:
            reasons.append("FUTURE_REVIEW_DATE")
        for key in ("requirement_id", "gate", "scope", "evidence_sha256"):
            if verdict[key] != policy[key]:
                reasons.append(key.upper() + "_MISMATCH")
        if verdict["reviewer_id"] in policy["author_ids"]:
            actual = "SELF"
            if verdict["organization"] not in policy["author_organizations"]:
                reasons.append("AUTHOR_AFFILIATION_MISMATCH")
        elif verdict["organization"] in policy["author_organizations"]:
            actual = "SEPARATE_REVIEWER"
        else:
            actual = "EXTERNAL_ORGANIZATION"
        if verdict["independence_level"] != actual:
            reasons.append("INDEPENDENCE_DECLARATION_MISMATCH")
        if _LEVEL[actual] < _LEVEL[policy["required_independence"]]:
            reasons.append("INSUFFICIENT_INDEPENDENCE")
        if verdict["conflict_declaration"] != "NONE_DECLARED":
            reasons.append("CONFLICT_NOT_CLEARED")
        if not set(policy["required_competence"]).issubset(verdict["competence"]):
            reasons.append("COMPETENCE_MISSING")
        if verdict["verdict"] != "PASS":
            reasons.append("NON_PASS_VERDICT")
    return {
        "requirement_id": policy["requirement_id"],
        "gate": policy["gate"],
        "scope": policy["scope"],
        "evidence_sha256": policy["evidence_sha256"],
        "required_independence": policy["required_independence"],
        "derived_independence": actual,
        "reviewer_id": None if verdict is None else verdict["reviewer_id"],
        "reviewer_name": None if verdict is None else verdict["reviewer_name"],
        "organization": None if verdict is None else verdict["organization"],
        "review_date": None if verdict is None else verdict["date"],
        "result": "HOLD" if reasons else "REVIEW_INPUT_MATCHES",
        "reasons": reasons,
        "authorization_verified": False,
        "acceptance": "NOT RUN",
    }
