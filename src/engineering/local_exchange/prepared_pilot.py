# SPDX-License-Identifier: Apache-2.0
"""Prepared-environment first-build and porting pilot measurements.

ZARC-ADOPT-081 / ZARC-TEC-009. Exact declared scope, not independently
authenticated participation, equivalence, or commercial acceptance.
"""
from copy import deepcopy
import re

from .benchmark_compare import require, bounded_integer
from .benchmark_evidence import _parse
from .serialization import is_digest, sha256_object

WORKFLOWS = ("INCUMBENT", "ZARC")
PHASES = ("first_build", "porting", "diagnosis", "reverification")
OUTCOMES = ("COMPLETED", "FAILED", "UNAVAILABLE")
FIRST_BUILD_TARGET_SECONDS = 1800
MAX_SECONDS = 10**8


def exact(value, keys, message):
    require(type(value) is dict and set(value) == set(keys), message)


def identity(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", value) is not None


def count(value, maximum=MAX_SECONDS):
    return bounded_integer(value, maximum)


def validate_plan(plan, expected_plan_sha256):
    exact(plan, ("schema", "pilot_id", "task_sha256", "staffing_model_sha256",
                 "expected_outputs", "trials", "staffing", "environments",
                 "equivalence_review_sha256"), "invalid pilot plan")
    require(plan["schema"] == "zarc.prepared-pilot-plan/1"
            and identity(plan["pilot_id"]) and is_digest(expected_plan_sha256)
            and sha256_object(plan) == expected_plan_sha256
            and is_digest(plan["task_sha256"]) and is_digest(plan["staffing_model_sha256"])
            and count(plan["trials"], 30) and plan["trials"] > 0,
            "invalid pinned task or trial identity")
    exact(plan["expected_outputs"], PHASES, "missing expected phase outputs")
    require(all(is_digest(v) for v in plan["expected_outputs"].values()),
            "invalid expected output identity")
    staff = plan["staffing"]
    require(type(staff) is dict and 1 <= len(staff) <= 16
            and all(identity(role) and count(n, 16) and n > 0 for role, n in staff.items())
            and sum(staff.values()) <= 16, "invalid staffing allocation")
    exact(plan["environments"], WORKFLOWS, "missing workflow environment")
    require(is_digest(plan["environments"]["ZARC"]), "prepared ZARC environment required")
    require(plan["environments"]["INCUMBENT"] is None
            or is_digest(plan["environments"]["INCUMBENT"]), "invalid incumbent environment")
    review = plan["equivalence_review_sha256"]
    require(review is None or is_digest(review), "invalid equivalence review reference")
    return {(workflow, trial) for workflow in WORKFLOWS
            for trial in range(1, plan["trials"] + 1)}


def phase_result(phase, row, expected_output, staff):
    exact(row, ("outcome", "reason", "start_seconds", "end_seconds", "person_seconds",
                "manual_actions", "failed_attempts", "output_sha256", "artifact_sha256",
                "build_attempts"), "invalid phase record")
    outcome = row["outcome"]
    require(outcome in OUTCOMES and type(row["reason"]) is str
            and len(row["reason"]) <= 512, "invalid phase outcome")
    if outcome == "UNAVAILABLE":
        require(row["reason"].strip() and all(row[k] is None for k in (
            "start_seconds", "end_seconds", "person_seconds", "manual_actions",
            "failed_attempts", "output_sha256", "artifact_sha256", "build_attempts")),
            "unavailable phase must not fabricate measurements")
        return {"outcome": outcome, "reason": row["reason"], "elapsed_seconds": None,
                "person_seconds": None, "manual_actions": None, "failed_attempts": None,
                "artifact_sha256": None}
    start, end = row["start_seconds"], row["end_seconds"]
    require(count(start) and count(end) and start <= end and is_digest(row["artifact_sha256"])
            and count(row["manual_actions"]) and count(row["failed_attempts"]),
            "invalid measured phase")
    labor = row["person_seconds"]
    exact(labor, staff, "staffing role inventory mismatch")
    require(all(count(n, MAX_SECONDS * 16) and n <= (end - start) * staff[role]
                for role, n in labor.items()), "labor exceeds allocated staffing/time")
    require((outcome == "COMPLETED" and row["output_sha256"] == expected_output)
            or (outcome == "FAILED" and row["output_sha256"] is None and row["reason"].strip()),
            "unexpected output or missing failure reason")
    if phase == "first_build":
        attempts = row["build_attempts"]
        require(type(attempts) is list and 1 <= len(attempts) <= 256 and start == 0,
                "first-build must start at prepared environment time zero")
        last = start
        failures = 0
        for i, attempt in enumerate(attempts):
            exact(attempt, ("end_seconds", "outcome", "log_sha256"), "invalid build attempt")
            stamp = attempt["end_seconds"]
            require(count(stamp) and last <= stamp <= end and is_digest(attempt["log_sha256"])
                    and attempt["outcome"] in ("SUCCESS", "FAILURE"),
                    "invalid build attempt observation")
            if attempt["outcome"] == "SUCCESS":
                require(i == len(attempts) - 1 and outcome == "COMPLETED" and stamp == end,
                        "first success must end measurement")
            else:
                failures += 1
            last = stamp
        require(last == end and failures == row["failed_attempts"]
                and (attempts[-1]["outcome"] == "SUCCESS") == (outcome == "COMPLETED"),
                "build attempt inventory mismatch")
    else:
        require(row["build_attempts"] is None, "build attempts belong to first-build only")
    return {"outcome": outcome, "reason": row["reason"], "elapsed_seconds": end - start,
            "person_seconds": sum(labor.values()), "person_seconds_by_role": dict(labor),
            "manual_actions": row["manual_actions"], "failed_attempts": row["failed_attempts"],
            "artifact_sha256": row["artifact_sha256"], "output_sha256": row["output_sha256"],
            "start_seconds": start, "end_seconds": end}


def evaluate(plan, observations, *, expected_plan_sha256, expected_observation_sha256):
    """Preserve partial observations and compare only completed equivalent tasks."""
    expected = validate_plan(plan, expected_plan_sha256)
    require(type(observations) is list and type(expected_observation_sha256) is list
            and len(observations) == len(expected_observation_sha256) <= len(expected),
            "invalid pilot observation inventory")
    trials = {}
    for raw, pin in zip(observations, expected_observation_sha256):
        item = _parse(raw, pin)
        exact(item, ("schema", "plan_sha256", "workflow", "trial", "environment_sha256",
                     "participant", "organization", "independence_declaration_sha256",
                     "phases"), "invalid pilot trial record")
        workflow, trial = item["workflow"], item["trial"]
        key = (workflow, trial)
        require(item["schema"] == "zarc.prepared-pilot-observation/1"
                and item["plan_sha256"] == expected_plan_sha256
                and type(workflow) is str and type(trial) is int and key in expected and key not in trials
                and is_digest(plan["environments"][workflow])
                and item["environment_sha256"] == plan["environments"][workflow]
                and identity(item["participant"]) and identity(item["organization"])
                and is_digest(item["independence_declaration_sha256"]),
                "unmatched, duplicate or unbound participant trial")
        exact(item["phases"], PHASES, "missing explicit phase outcome")
        phases = {}
        last_end = 0
        for phase in PHASES:
            result = phase_result(phase, item["phases"][phase],
                                  plan["expected_outputs"][phase], plan["staffing"])
            if result["outcome"] != "UNAVAILABLE":
                require(result["start_seconds"] >= last_end, "overlapping phase measurements")
                last_end = result["end_seconds"]
            phases[phase] = result
        trials[key] = {"participant": item["participant"], "organization": item["organization"],
                       "environment_sha256": item["environment_sha256"],
                       "independence_declaration_sha256": item["independence_declaration_sha256"],
                       "observation_sha256": pin, "phases": phases}
    rows = []
    for trial in range(1, plan["trials"] + 1):
        incumbent, zarc = (trials.get((workflow, trial)) for workflow in WORKFLOWS)
        build = zarc["phases"]["first_build"] if zarc else None
        first = "NOT MEASURED"
        if build and build["outcome"] == "COMPLETED":
            first = "MET" if build["elapsed_seconds"] <= FIRST_BUILD_TARGET_SECONDS else "MISSED"
        elif build and build["outcome"] == "FAILED":
            first = "NO SUCCESSFUL BUILD"
        comparison = {"status": "UNAVAILABLE", "porting_person_seconds_difference": None,
                      "manual_actions_difference": None}
        if incumbent is not None and zarc is not None and is_digest(plan["equivalence_review_sha256"]):
            old, new = (entry["phases"]["porting"] for entry in (incumbent, zarc))
            if old["outcome"] == new["outcome"] == "COMPLETED":
                comparison = {"status": "DECLARED_EQUIVALENT_INPUTS_COMPARED",
                              "porting_person_seconds_difference": new["person_seconds"] - old["person_seconds"],
                              "manual_actions_difference": new["manual_actions"] - old["manual_actions"]}
        rows.append({"trial": trial, "incumbent": incumbent, "zarc": zarc,
                     "first_build_target_seconds": FIRST_BUILD_TARGET_SECONDS,
                     "first_build_target": first, "porting_comparison": comparison})
    report = {"schema": "zarc.prepared-pilot-result/1",
              "requirements": ["ZARC-ADOPT-081", "ZARC-TEC-009"],
              "plan_sha256": expected_plan_sha256, "pilot_id": plan["pilot_id"],
              "task_sha256": plan["task_sha256"], "staffing_model_sha256": plan["staffing_model_sha256"],
              "staffing": deepcopy(plan["staffing"]), "environments": deepcopy(plan["environments"]),
              "equivalence_review_sha256": plan["equivalence_review_sha256"], "rows": rows,
              "observation_authenticity": "NOT ASSERTED", "independence": "NOT VERIFIED",
              "baseline_approval": "NOT VERIFIED", "commercial_benefit": "NOT ESTABLISHED",
              "acceptance": "NOT RUN"}
    return {"record": report, "sha256": sha256_object(report)}
