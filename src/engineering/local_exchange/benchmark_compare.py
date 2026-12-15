"""Matched engineering workflow measurement calculator; never an acceptance verdict."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
from .serialization import sha256_object

WORKFLOWS = ("INCUMBENT", "ZARC")
PARTIES = ("SUPPLIER", "RECIPIENT")
TASKS = ("setup", "training", "inspection", "change_assessment", "verification",
         "evidence_preparation", "review", "rework", "maintenance", "exit")
DIRECT = ("licenses", "hardware", "compute", "external_support")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def bounded_integer(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def compare_matched(protocol, records):
    """Calculate per-party totals only for complete, identical-scope paired trials.

    Active seconds are labor; wait seconds are recorded but not charged twice.
    Direct costs are separately attributed once in the relevant task. Values
    are supplied measurements, not independently authenticated by arithmetic.
    """
    require(isinstance(protocol, dict) and set(protocol) == {
        "schema", "task_id", "input_sha256", "configuration_sha256",
        "obligations_sha256", "expected_output_sha256", "trials",
        "currency", "party_hourly_rate_cents", "party_budget_cents",
        "protocol_authority"}, "invalid protocol fields")
    require(protocol["schema"] == "zarc.matched-benchmark/1" and protocol["currency"] == "EUR"
            and isinstance(protocol["task_id"], str) and 1 <= len(protocol["task_id"]) <= 120
            and bounded_integer(protocol["trials"], 30) and protocol["trials"] > 0,
            "unsupported protocol scope")
    for field in ("input_sha256", "configuration_sha256", "obligations_sha256", "expected_output_sha256"):
        require(digest(protocol[field]), "missing task identity")
    rates, budgets = protocol["party_hourly_rate_cents"], protocol["party_budget_cents"]
    for field in (rates, budgets):
        require(isinstance(field, dict) and set(field) == set(PARTIES)
                and all(bounded_integer(v, 10**12) for v in field.values()), "invalid party amount")
    require(protocol["protocol_authority"] == "CANDIDATE_NOT_APPROVED",
            "this calculator does not validate approval authority")
    expected = {(workflow, party, trial, task)
                for workflow in WORKFLOWS for party in PARTIES
                for trial in range(1, protocol["trials"] + 1) for task in TASKS}
    require(isinstance(records, list) and len(records) == len(expected), "incomplete paired measurement inventory")
    protocol_pin = sha256_object(protocol)
    seen, totals = set(), {}
    for record in records:
        require(isinstance(record, dict) and set(record) == {
            "workflow", "party", "trial", "task", "protocol_sha256", "input_sha256",
            "configuration_sha256", "obligations_sha256", "output_sha256", "evidence_sha256",
            "active_seconds", "wait_seconds", "direct_cost_cents"}, "invalid measurement fields")
        key = (record["workflow"], record["party"], record["trial"], record["task"])
        require(type(record["trial"]) is int and key in expected and key not in seen,
                "unexpected or duplicate measurement")
        seen.add(key)
        require(record["protocol_sha256"] == protocol_pin
                and record["input_sha256"] == protocol["input_sha256"]
                and record["configuration_sha256"] == protocol["configuration_sha256"]
                and record["obligations_sha256"] == protocol["obligations_sha256"]
                and record["output_sha256"] == protocol["expected_output_sha256"]
                and digest(record["evidence_sha256"]), "unmatched measurement or missing evidence pin")
        active, wait, direct = record["active_seconds"], record["wait_seconds"], record["direct_cost_cents"]
        require(bounded_integer(active, 10**9) and bounded_integer(wait, 10**9)
                and isinstance(direct, dict) and set(direct) == set(DIRECT)
                and all(bounded_integer(v, 10**12) for v in direct.values()), "invalid measurement")
        total = totals.setdefault(key[:3], {"active_seconds": 0, "wait_seconds": 0,
                                         "direct_cost_cents": dict.fromkeys(DIRECT, 0)})
        total["active_seconds"] += active
        total["wait_seconds"] += wait
        for category in DIRECT:
            total["direct_cost_cents"][category] += direct[category]
    require(seen == expected, "measurement inventory mismatch")
    for (workflow, party, trial), total in totals.items():
        total["labor_cents"] = (total["active_seconds"] * rates[party] + 1800) // 3600
        total["total_cents"] = total["labor_cents"] + sum(total["direct_cost_cents"].values())
    rows, unresolved = [], []
    for party in PARTIES:
        for trial in range(1, protocol["trials"]+1):
            old, new = (totals[(workflow, party, trial)] for workflow in WORKFLOWS)
            difference = new["total_cents"] - old["total_cents"]
            budget_exceeded = new["total_cents"] > budgets[party]
            if difference > 0 or budget_exceeded:
                unresolved.append({"party": party, "trial": trial,
                                   "reason": "COST_TRANSFER_OR_BUDGET_REQUIRES_OWNER_DECISION"})
            rows.append({"party": party, "trial": trial, "incumbent": old, "zarc": new,
                         "cost_difference_cents": difference, "budget_exceeded": budget_exceeded,
                         "cost_transfer_approval": "NOT RECORDED"})
    return {"schema": "zarc.matched-benchmark-comparison/1", "protocol_sha256": protocol_pin,
            "measurement_sha256": sha256_object(records), "currency": "EUR",
            "rows": rows, "unresolved": unresolved, "measurement_authenticity": "NOT VERIFIED",
            "scope_equivalence": "DECLARED_PINS_MATCH", "independent_acceptance": "NOT RUN",
            "commercial_benefit": "NOT ESTABLISHED", "acceptance": "NOT RUN", "conformance": "C0"}
