# SPDX-License-Identifier: Apache-2.0
"""Product-owner intended-functionality safety applicability decisions (ZARC-SAF-002).

Records supplied, owner-attributed applicability decisions for the allocated
function inventory of one selected safety scope. The module never derives a
decision: non-applicability is recorded only when justified and attributed, and
is never inferred from AI tooling state or any other runtime condition. The
qualified independent review, the selected standard's edition applicability and
vehicle-level conclusions remain external obligations; no result here authorizes
a function, a tool or a vehicle.
"""
import re

from engineering.local_exchange.serialization import sha256_object

MAX_FUNCTIONS = 64
DECISIONS = ("APPLICABLE", "NON_APPLICABLE_JUSTIFIED", "UNRESOLVED")
RECORD_FIELDS = ("function_id", "decision", "rationale", "owner", "review_ref",
                 "evidence_sha256", "source_commit", "configuration_sha256")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _identifier(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def _pin(value, length=64):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{%d}" % length, value) is not None


def _rationale(value):
    return type(value) is str and 0 < len(value) <= 4096 and bool(value.strip())


def record_decisions(configuration, decisions, *, source_commit, expected_configuration_sha256):
    """Resolve one scope's applicability decisions against its allocated inventory."""
    if type(configuration) is not dict or set(configuration) != {
            "id", "standard_scope", "edition", "functions"}:
        raise ValueError("invalid applicability scope")
    scope = configuration
    _require(_identifier(scope["id"]) and _identifier(scope["standard_scope"])
             and _identifier(scope["edition"]), "invalid scope identity")
    functions = scope["functions"]
    _require(type(functions) is list and 1 <= len(functions) <= MAX_FUNCTIONS
             and all(_identifier(f) for f in functions)
             and len(set(functions)) == len(functions), "invalid function inventory")
    _require(_pin(source_commit, 40) and _pin(expected_configuration_sha256)
             and sha256_object(scope) == expected_configuration_sha256,
             "scope identity mismatch")
    _require(type(decisions) is list and len(decisions) <= len(functions),
             "invalid decision inventory")
    supplied, seen = {}, set()
    for record in decisions:
        if type(record) is not dict or set(record) != set(RECORD_FIELDS):
            raise ValueError("invalid applicability decision record")
        function_id = record["function_id"]
        _require(_identifier(function_id) and function_id in functions,
                 "decision outside the allocated inventory")
        _require(function_id not in seen, "duplicate applicability decision")
        seen.add(function_id)
        _require(record["source_commit"] == source_commit
                 and record["configuration_sha256"] == expected_configuration_sha256,
                 "decision scope mismatch")
        _require(record["decision"] in DECISIONS, "unknown applicability decision")
        _require(_rationale(record["rationale"]), "undocumented applicability rationale")
        _require(_identifier(record["owner"]) and _identifier(record["review_ref"]),
                 "invalid decision attribution")
        evidence = record["evidence_sha256"]
        _require(evidence is None or _pin(evidence), "invalid retained evidence digest")
        if record["decision"] == "APPLICABLE":
            _require(evidence is not None, "applicable function without retained work products")
        supplied[function_id] = record
    rows = []
    for function_id in sorted(functions):
        record = supplied.get(function_id)
        if record is None or record["decision"] == "UNRESOLVED":
            state = "OPEN"
        elif record["decision"] == "APPLICABLE":
            state = "RECORDED"
        else:
            state = "JUSTIFIED_NON_APPLICABLE"
        rows.append({"function_id": function_id,
                     "decision": record["decision"] if record else None,
                     "owner": record["owner"] if record else None,
                     "state": state,
                     "evidence_sha256": record["evidence_sha256"] if record else None})
    open_count = sum(row["state"] == "OPEN" for row in rows)
    report = {"schema": "zarc.applicability-decision/1", "source_commit": source_commit,
              "configuration_sha256": expected_configuration_sha256,
              "standard_scope": scope["standard_scope"], "edition": scope["edition"],
              "rows": rows, "open_count": open_count,
              "verdict": "HOLD" if open_count else "RECORDED",
              "independent_review": "NOT RUN", "authority_granted": False,
              "acceptance": "NOT RUN"}
    return {**report, "report_sha256": sha256_object(report)}
