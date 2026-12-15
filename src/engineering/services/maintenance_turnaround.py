"""Offline maintenance turnaround measurement for a declared benign fixture."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re

STAGES = ("diagnosis", "recovery", "restoration")
MAX_NS = 2**63 - 1


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _exact(value, fields):
    _require(type(value) is dict and set(value) == set(fields),
             "unknown or missing measurement fields")


def _identifier(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def _pin(value, length):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{%d}" % length, value) is not None


def _ns(value):
    return type(value) is int and 0 <= value <= MAX_NS


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("utf-8")).hexdigest()


def evaluate(plan, observations, *, expected_plan_sha256, source_commit):
    """Measure a prefix of declared milestones from one declared observer clock.

    Observations are supplied records, not live operations or authenticated
    measurements. The caller must independently retain and resolve evidence
    digests and qualify the clock, observer, authority and target identity.
    """
    _exact(plan, ("scenario", "target", "clock", "observer", "roles",
                  "budgets_ns", "total_budget_ns", "source_commit"))
    _require(all(_identifier(plan[k]) for k in ("scenario", "target", "clock", "observer")),
             "invalid measurement identity")
    _require(_pin(source_commit, 40) and plan["source_commit"] == source_commit,
             "source revision mismatch")
    _exact(plan["roles"], STAGES)
    _exact(plan["budgets_ns"], STAGES)
    _require(all(_identifier(role) and role != plan["observer"]
                 for role in plan["roles"].values()), "invalid role separation")
    _require(all(_ns(v) and v > 0 for v in plan["budgets_ns"].values())
             and _ns(plan["total_budget_ns"]) and plan["total_budget_ns"] > 0,
             "invalid timing budget")
    _require(_pin(expected_plan_sha256, 64) and _digest(plan) == expected_plan_sha256,
             "plan identity mismatch")
    _require(type(observations) is list and 1 <= len(observations) <= 4,
             "invalid observation count")
    rows = []
    previous = None
    blocked = False
    start = None
    for index, obs in enumerate(observations):
        _exact(obs, ("stage", "timestamp_ns", "target", "clock", "observer",
                     "actor", "result", "evidence_sha256"))
        expected = "start" if index == 0 else STAGES[index - 1]
        _require(obs["stage"] == expected and not blocked, "unexpected milestone")
        _require(all(obs[k] == plan[k] for k in ("target", "clock", "observer")),
                 "observation identity mismatch")
        t = obs["timestamp_ns"]
        _require(_ns(t) and (previous is None or t >= previous), "non-monotonic clock")
        _require(_pin(obs["evidence_sha256"], 64), "invalid evidence reference")
        if index == 0:
            _require(obs["actor"] == plan["observer"] and obs["result"] == "OBSERVED",
                     "invalid start milestone")
            start = t
        else:
            _require(obs["actor"] == plan["roles"][expected], "unexpected responsible role")
            _require(obs["result"] in ("OBSERVED", "UNAVAILABLE"), "invalid milestone result")
            blocked = obs["result"] == "UNAVAILABLE"
            elapsed = t - previous
            rows.append({"stage": expected, "result": obs["result"],
                         "elapsed_ns": elapsed, "budget_ns": plan["budgets_ns"][expected],
                         "budget_state": ("NOT MEASURED" if blocked else
                                          "WITHIN" if elapsed <= plan["budgets_ns"][expected]
                                          else "EXCEEDED")})
        previous = t
    complete = len(rows) == len(STAGES) and not blocked
    elapsed = previous - start
    for stage in STAGES[len(rows):]:
        rows.append({"stage": stage, "result": "NOT RUN", "elapsed_ns": None,
                     "budget_ns": plan["budgets_ns"][stage], "budget_state": "NOT MEASURED"})
    state = ("UNAVAILABLE" if blocked else "INCOMPLETE" if not complete else
             "BUDGET_EXCEEDED" if elapsed > plan["total_budget_ns"] or
             any(row["budget_state"] == "EXCEEDED" for row in rows) else "WITHIN_BUDGET")
    report = {"schema": "zarc.maintenance-turnaround/1",
              "source_commit": source_commit, "plan_sha256": expected_plan_sha256,
              "observation_sha256": _digest(observations), "rows": rows,
              "observed_elapsed_ns": elapsed,
              "restoration_elapsed_ns": elapsed if complete else None,
              "total_budget_ns": plan["total_budget_ns"], "measurement_state": state,
              "independent_review": "NOT RUN", "physical_qualification": "NOT RUN",
              "acceptance": "NOT RUN", "whole_vehicle_uptime": "NOT ASSERTED"}
    return {**report, "report_sha256": _digest(report)}
