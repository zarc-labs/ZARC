# SPDX-License-Identifier: MIT
"""Digest-bound measured benchmark input; no independent approval or cost claim."""
import hashlib
import json
from fractions import Fraction

from .benchmark_compare import (
    WORKFLOWS, PARTIES, TASKS, DIRECT, bounded_integer, compare_matched, digest, require,
)
from .serialization import sha256_object

MAX_EVIDENCE_BYTES = 16384
MAX_RECORDS = len(WORKFLOWS) * len(PARTIES) * len(TASKS) * 30


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate evidence key")
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError("nonfinite evidence number")


def _parse(raw, pin):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_EVIDENCE_BYTES
            and digest(pin) and hashlib.sha256(raw).hexdigest() == pin,
            "evidence bytes or fingerprint mismatch")
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                            parse_constant=_nonfinite)
    except (UnicodeError, RecursionError, ValueError) as exc:
        raise ValueError("invalid evidence JSON") from exc
    require(type(record) is dict, "evidence must be an object")
    return record


def compare_evidenced(plan, evidence, *, expected_plan_sha256, expected_evidence_sha256):
    """Preserve every matched task outcome and conservatively bound costs.

    The caller supplies separately retained plan and raw observation pins.
    Exact bytes and scope can be checked; authorship, measurement accuracy,
    legal rights and independently approved equivalence cannot be inferred.
    """
    require(isinstance(plan, dict) and set(plan) ==
            {"schema", "protocol", "baselines", "equivalence_review_sha256"}
            and plan["schema"] == "zarc.evidenced-benchmark-plan/1"
            and digest(expected_plan_sha256) and sha256_object(plan) == expected_plan_sha256
            and digest(plan["equivalence_review_sha256"]), "invalid benchmark plan or pin")
    protocol = plan["protocol"]
    require(isinstance(protocol, dict) and type(protocol.get("trials")) is int
            and 1 <= protocol["trials"] <= 30, "invalid trial inventory")
    # Use the same calculator validation even when observations are incomplete.
    provisional = [{"workflow": workflow, "party": party, "trial": trial, "task": task,
                    "protocol_sha256": sha256_object(protocol),
                    **{k: protocol.get(k) for k in ("input_sha256", "configuration_sha256", "obligations_sha256")},
                    "output_sha256": protocol.get("expected_output_sha256"), "evidence_sha256": "0"*64,
                    "active_seconds": 0, "wait_seconds": 0, "direct_cost_cents": dict.fromkeys(DIRECT, 0)}
                   for workflow in WORKFLOWS for party in PARTIES
                   for trial in range(1, protocol["trials"]+1) for task in TASKS]
    compare_matched(protocol, provisional)
    baselines = plan["baselines"]
    require(isinstance(baselines, dict) and set(baselines) == set(WORKFLOWS), "missing baseline")
    for baseline in baselines.values():
        require(isinstance(baseline, dict) and set(baseline) ==
                {"tool_sha256", "hardware_sha256", "compiler_sha256",
                 "instrumentation_sha256", "lawful_access_review_sha256"}
                and all(digest(v) for v in baseline.values()), "invalid baseline identity")
    for field in ("hardware_sha256", "compiler_sha256", "instrumentation_sha256"):
        require(baselines["INCUMBENT"][field] == baselines["ZARC"][field],
                "unmatched hardware, compiler or instrumentation")
    require(isinstance(evidence, list) and isinstance(expected_evidence_sha256, list)
            and len(evidence) == len(expected_evidence_sha256) <= MAX_RECORDS,
            "invalid evidence inventory")
    key_fields = ("workflow", "party", "trial", "task")
    expected = {tuple(row[k] for k in key_fields) for row in provisional}
    seen, audit, measures, errors = set(), [], [], {}
    for raw, pin in zip(evidence, expected_evidence_sha256):
        item = _parse(raw, pin)
        require(set(item) == {"schema", *key_fields, "plan_sha256", "baseline_sha256",
                              "observer", "outcome", "reason", "output_sha256", "measurement"}
                and item["schema"] == "zarc.benchmark-task-observation/1"
                and item["plan_sha256"] == expected_plan_sha256, "invalid observation scope")
        require(all(type(item[k]) is str for k in ("workflow", "party", "task"))
                and type(item["trial"]) is int, "invalid observation identity")
        key = tuple(item[k] for k in key_fields)
        require(key in expected and key not in seen, "unexpected or duplicate task observation")
        seen.add(key)
        require(item["baseline_sha256"] == sha256_object(baselines[item["workflow"]])
                and isinstance(item["observer"], str) and 1 <= len(item["observer"].strip()) <= 128,
                "unmatched baseline or observer")
        outcome = item["outcome"]
        require(outcome in ("COMPLETED", "FAILED", "UNAVAILABLE"), "invalid task outcome")
        entry = {**{k: item[k] for k in key_fields}, "outcome": outcome,
                 "observer": item["observer"], "evidence_sha256": pin}
        if outcome != "COMPLETED":
            require(isinstance(item["reason"], str) and 1 <= len(item["reason"].strip()) <= 512
                    and item["output_sha256"] is None and item["measurement"] is None,
                    "failed or unavailable task must carry reason, not successful measurements")
            entry["reason"] = item["reason"]
        else:
            require(item["reason"] is None and item["output_sha256"] == protocol["expected_output_sha256"],
                    "completed task output differs from matched oracle")
            m = item["measurement"]
            require(isinstance(m, dict) and set(m) == {"active_seconds", "wait_seconds",
                    "direct_cost_cents", "active_uncertainty_seconds", "direct_uncertainty_cents",
                    "manual_actions"}, "invalid measurement fields")
            require(all(bounded_integer(m[k], 10**9) for k in
                        ("active_seconds", "wait_seconds", "active_uncertainty_seconds", "manual_actions")),
                    "invalid timing or manual count")
            for field in ("direct_cost_cents", "direct_uncertainty_cents"):
                require(isinstance(m[field], dict) and set(m[field]) == set(DIRECT)
                        and all(bounded_integer(v, 10**12) for v in m[field].values()),
                        "invalid direct costs or uncertainty")
            measures.append({**{k: item[k] for k in key_fields}, "protocol_sha256": sha256_object(protocol),
                             **{k: protocol[k] for k in ("input_sha256", "configuration_sha256", "obligations_sha256")},
                             "output_sha256": item["output_sha256"], "evidence_sha256": pin,
                             **{k: m[k] for k in ("active_seconds", "wait_seconds", "direct_cost_cents")}})
            errors[key] = m
            entry["manual_actions"] = m["manual_actions"]
        audit.append(entry)
    for key in sorted(expected - seen):
        audit.append({**dict(zip(key_fields, key)), "outcome": "UNAVAILABLE",
                      "reason": "observation not supplied", "observer": None, "evidence_sha256": None})
    counts = {state: sum(row["outcome"] == state for row in audit)
              for state in ("COMPLETED", "FAILED", "UNAVAILABLE")}
    comparison, intervals = None, []
    if counts["COMPLETED"] == len(expected):
        comparison = compare_matched(protocol, measures)

        def interval(workflow, party, trial):
            lower, upper = Fraction(0), Fraction(0)
            manual = 0
            rate = protocol["party_hourly_rate_cents"][party]
            for task in TASKS:
                m = errors[(workflow, party, trial, task)]
                active, uncertainty = m["active_seconds"], m["active_uncertainty_seconds"]
                lower += Fraction(max(0, active-uncertainty)*rate, 3600)
                upper += Fraction((active+uncertainty)*rate, 3600)
                for category in DIRECT:
                    cost, error = m["direct_cost_cents"][category], m["direct_uncertainty_cents"][category]
                    lower += max(0, cost-error)
                    upper += cost+error
                manual += m["manual_actions"]
            return {"minimum_cents": lower.numerator//lower.denominator,
                    "maximum_cents": -(-upper.numerator//upper.denominator),
                    "manual_actions": manual}

        for party in PARTIES:
            for trial in range(1, protocol["trials"]+1):
                old, new = (interval(w, party, trial) for w in WORKFLOWS)
                intervals.append({"party": party, "trial": trial, "incumbent": old, "zarc": new,
                                  "difference_minimum_cents": new["minimum_cents"]-old["maximum_cents"],
                                  "difference_maximum_cents": new["maximum_cents"]-old["minimum_cents"]})
    report = {"schema": "zarc.evidenced-benchmark-review/1", "plan_sha256": expected_plan_sha256,
              "counts": counts, "observations": sorted(audit, key=lambda row: tuple(row[k] for k in key_fields)),
              "comparison": comparison, "conservative_cost_intervals": intervals,
              "result": "HOLD" if comparison is None else "REVIEW_REQUIRED",
              "raw_evidence_integrity": "VERIFIED_FOR_SUPPLIED_BYTES",
              "measurement_authenticity": "NOT VERIFIED", "scope_equivalence": "DECLARED_PINS_MATCH",
              "independent_review": "NOT RUN", "commercial_benefit": "NOT ESTABLISHED",
              "acceptance": "NOT RUN"}
    return {**report, "report_sha256": sha256_object(report)}
