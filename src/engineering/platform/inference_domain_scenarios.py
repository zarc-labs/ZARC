"""Versioned operating-domain scenarios for the declared linear fixture."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import identity, numeric, time_value
from .virtual_mobility import digest, evaluate_model

SCHEMA = "zarc.inference-domain-scenarios/1"
POLICY_SCHEMA = "zarc.domain-scenario-policy/1"
DOMAIN_STATES = ("INSIDE", "BOUNDARY", "OUTSIDE", "UNKNOWN")
HOLDING_STATES = ("REPORTED_UNKNOWN", "PERFORMANCE_HOLD", "OUTSIDE_APPROVED_DOMAIN")
MAX_SCENARIOS = 32


def evaluate_domain_scenarios(model, scenarios, *, policy, now_ms):
    """Quantify declared benign scenarios and record fallback need; run no fallback.

    An UNKNOWN operating domain is reported as reported-unknown rather than assumed
    valid. Degradation and shift magnitudes are caller-declared inputs; nothing here
    measures a sensor, activates a fallback or authorizes deployment.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "model_sha256", "approved_domains", "fallback_ref",
            "max_mean_absolute_error", "max_scenarios"}:
        raise ValueError("invalid domain scenario policy fields")
    if (policy["schema"] != POLICY_SCHEMA or not identity(policy["policy_ref"])
            or not digest(policy["model_sha256"])
            or not isinstance(policy["approved_domains"], list) or not policy["approved_domains"]
            or not all(identity(v) for v in policy["approved_domains"])
            or not identity(policy["fallback_ref"]) or not policy["fallback_ref"].strip()
            or not numeric(policy["max_mean_absolute_error"])
            or policy["max_mean_absolute_error"] < 0
            or type(policy["max_scenarios"]) is not int
            or not 1 <= policy["max_scenarios"] <= MAX_SCENARIOS
            or not time_value(now_ms)):
        raise ValueError("invalid domain scenario policy")
    if policy["model_sha256"] != digest(model):
        raise ValueError("scenarios are not bound to the declared model")
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= policy["max_scenarios"]:
        raise ValueError("scenario inventory outside the declared budget")
    rows, seen = [], set()
    for scenario in scenarios:
        if not isinstance(scenario, dict) or set(scenario) != {
                "scenario_id", "version", "declared_domain", "sensor_degradation",
                "distribution_shift", "samples"}:
            raise ValueError("invalid operating-domain scenario fields")
        if (not identity(scenario["scenario_id"]) or scenario["scenario_id"] in seen
                or not identity(scenario["version"])
                or scenario["declared_domain"] not in DOMAIN_STATES
                or not numeric(scenario["sensor_degradation"]) or scenario["sensor_degradation"] < 0
                or not numeric(scenario["distribution_shift"]) or scenario["distribution_shift"] < 0):
            raise ValueError("invalid or duplicate operating-domain scenario")
        seen.add(scenario["scenario_id"])
        measured = evaluate_model(model, scenario["samples"])
        if measured["mean_absolute_error"] > policy["max_mean_absolute_error"]:
            verdict = "PERFORMANCE_HOLD"
        elif scenario["declared_domain"] == "UNKNOWN":
            verdict = "REPORTED_UNKNOWN"
        elif scenario["declared_domain"] == "OUTSIDE":
            verdict = "OUTSIDE_APPROVED_DOMAIN"
        elif scenario["declared_domain"] == "BOUNDARY":
            verdict = "BOUNDARY_WITHIN_LIMIT"
        else:
            verdict = "INSIDE_DOMAIN"
        rows.append({"scenario_id": scenario["scenario_id"], "version": scenario["version"],
                     "declared_domain": scenario["declared_domain"],
                     "sensor_degradation": scenario["sensor_degradation"],
                     "distribution_shift": scenario["distribution_shift"],
                     "sample_count": measured["sample_count"],
                     "mean_absolute_error": measured["mean_absolute_error"],
                     "domain_verdict": verdict,
                     "fallback_activation": "REQUIRED" if verdict in HOLDING_STATES else "NOT_REQUIRED",
                     "fallback_execution": "NOT RUN"})
    holding = [row["scenario_id"] for row in rows if row["domain_verdict"] in HOLDING_STATES]
    return {"schema": SCHEMA, "policy_ref": policy["policy_ref"],
            "model_sha256": policy["model_sha256"], "scenario_count": len(rows),
            "scenarios": rows, "holding_scenarios": holding,
            "state": "REPORTED_WITH_HOLD" if holding else "REPORTED",
            "fallback_ref": policy["fallback_ref"], "uncertainty": "DECLARED_ONLY",
            "subgroup_coverage": "NOT DECLARED", "independent_review": "NOT RUN",
            "deployment_authority": False, "acceptance": "NOT RUN"}
