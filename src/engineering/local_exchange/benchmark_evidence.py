# SPDX-License-Identifier: Apache-2.0
"""Digest-bound measured benchmark input; no independent approval or cost claim."""
import hashlib
import json
from fractions import Fraction

from .benchmark_compare import (
    WORKFLOWS, PARTIES, TASKS, DIRECT, bounded_integer, compare_matched, require,
)
from .serialization import is_digest, sha256_object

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
            and is_digest(pin) and hashlib.sha256(raw).hexdigest() == pin,
            "evidence bytes or fingerprint mismatch")
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                            parse_constant=_nonfinite)
    except (UnicodeError, RecursionError, ValueError) as exc:
        raise ValueError("invalid evidence JSON") from exc
    require(type(record) is dict, "evidence must be an object")
    return record



ATTRIBUTIONS = ("PLATFORM", "EXTERNAL_PROVIDER", "PRODUCT_SPECIFIC")
EFFORT_FIELDS = ("manual_active_seconds", "automated_active_seconds", "wait_seconds",
                 "manual_actions", "active_uncertainty_seconds")


def validate_attribution(measurement):
    """Partition a task's supplied effort without multiplying its labor total."""
    parts = measurement["attribution"]
    require(type(parts) is list and 1 <= len(parts) <= 64,
            "invalid work attribution inventory")
    seen, totals = set(), dict.fromkeys(EFFORT_FIELDS, 0)
    for part in parts:
        require(type(part) is dict and set(part) == {
            "segment_id", "category", "role", "task_boundary_sha256",
            "reused_capability_sha256", *EFFORT_FIELDS}, "invalid work attribution fields")
        segment = part["segment_id"]
        require(type(segment) is str and 1 <= len(segment.strip()) <= 128
                and len(segment) <= 128 and segment not in seen,
                "duplicate or invalid work segment")
        seen.add(segment)
        require(part["category"] in ATTRIBUTIONS
                and type(part["role"]) is str and 1 <= len(part["role"].strip()) <= 128
                and len(part["role"]) <= 128 and is_digest(part["task_boundary_sha256"]),
                "invalid work owner or boundary")
        pin = part["reused_capability_sha256"]
        require(pin is None or is_digest(pin), "invalid reused capability identity")
        require(all(bounded_integer(part[k], 10**9) for k in EFFORT_FIELDS),
                "invalid attributed effort")
        for field in EFFORT_FIELDS:
            totals[field] += part[field]
    require(totals["manual_active_seconds"] + totals["automated_active_seconds"]
            == measurement["active_seconds"]
            and all(totals[k] == measurement[k] for k in
                    ("wait_seconds", "manual_actions", "active_uncertainty_seconds")),
            "attributed effort does not reconcile with task totals")
    return [dict(part) for part in parts]


def summarize_attribution(audit):
    """Report each workflow/party/trial only if its complete task split is known."""
    groups = {}
    for row in audit:
        key = (row["workflow"], row["party"], row["trial"])
        groups.setdefault(key, []).append(row)
    result = []
    for (workflow, party, trial), rows in sorted(groups.items()):
        missing = sorted(row["task"] for row in rows
                         if row["outcome"] != "COMPLETED" or "attribution" not in row)
        categories = None
        if not missing:
            categories = {name: {**dict.fromkeys(EFFORT_FIELDS, 0),
                                 "reused_capability_sha256": []} for name in ATTRIBUTIONS}
            for row in rows:
                for part in row["attribution"]:
                    bucket = categories[part["category"]]
                    for field in EFFORT_FIELDS:
                        bucket[field] += part[field]
                    pin = part["reused_capability_sha256"]
                    if pin is not None and pin not in bucket["reused_capability_sha256"]:
                        bucket["reused_capability_sha256"].append(pin)
            for bucket in categories.values():
                bucket["reused_capability_sha256"].sort()
        result.append({"workflow": workflow, "party": party, "trial": trial,
                       "state": "COMPLETE_PARTITION" if not missing else "UNRESOLVED",
                       "missing_tasks": missing, "categories": categories})
    return result


def compare_evidenced(plan, evidence, *, expected_plan_sha256, expected_evidence_sha256):
    """Preserve every matched task outcome and conservatively bound costs.

    The caller supplies separately retained plan and raw observation pins.
    Exact bytes and scope can be checked; authorship, measurement accuracy,
    legal rights and independently approved equivalence cannot be inferred.
    """
    require(isinstance(plan, dict) and set(plan) ==
            {"schema", "protocol", "baselines", "equivalence_review_sha256"}
            and plan["schema"] == "zarc.evidenced-benchmark-plan/1"
            and is_digest(expected_plan_sha256) and sha256_object(plan) == expected_plan_sha256
            and is_digest(plan["equivalence_review_sha256"]), "invalid benchmark plan or pin")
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
                and all(is_digest(v) for v in baseline.values()), "invalid baseline identity")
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
            required_fields = {"active_seconds", "wait_seconds", "direct_cost_cents",
                               "active_uncertainty_seconds", "direct_uncertainty_cents", "manual_actions"}
            require(isinstance(m, dict) and set(m) in
                    (required_fields, required_fields | {"attribution"}), "invalid measurement fields")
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
            if "attribution" in m:
                entry["attribution"] = validate_attribution(m)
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
              "work_attribution": summarize_attribution(audit),
              "result": "HOLD" if comparison is None else "REVIEW_REQUIRED",
              "raw_evidence_integrity": "VERIFIED_FOR_SUPPLIED_BYTES",
              "measurement_authenticity": "NOT VERIFIED", "scope_equivalence": "DECLARED_PINS_MATCH",
              "independent_review": "NOT RUN", "commercial_benefit": "NOT ESTABLISHED",
              "acceptance": "NOT RUN"}
    return {**report, "report_sha256": sha256_object(report)}
