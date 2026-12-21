"""Advisory provider availability and the independent deterministic continuation."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import digest, identity, time_value

SCHEMA = "zarc.advisory-availability-boundary/1"
AVAILABILITY_STATES = ("AVAILABLE", "TIMEOUT", "OVERLOAD", "UNAVAILABLE", "RESET")
ADVISORY_KINDS = ("PREDICTIVE_MAINTENANCE", "SENSOR_ANOMALY")


def _bounded(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def evaluate_advisory_boundary(advisory, deterministic, *, policy, now_ms):
    """Show that advisory failure never blocks the independently allocated function.

    The advisory path is classified and may be marked unusable; it is never allowed
    to grant execution, acceptance or physical authority, and its unavailability,
    timeout, overload or reset does not stop the separately allocated deterministic
    function from continuing inside its own budget. The deterministic allocation is
    compared with the declared budget; nothing is scheduled, measured on a target or
    activated here. AI-disabled exclusion follows ZARC-SYS-010 and external advice
    provenance follows ZARC-ADOPT-059.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "admitted_kinds", "max_age_ms", "deterministic_budget"}:
        raise ValueError("invalid advisory boundary policy fields")
    budget = policy["deterministic_budget"]
    if (policy["schema"] != "zarc.advisory-boundary-policy/1" or not identity(policy["policy_ref"])
            or not isinstance(policy["admitted_kinds"], list) or not policy["admitted_kinds"]
            or not all(isinstance(v, str) and v in ADVISORY_KINDS for v in policy["admitted_kinds"])
            or not _bounded(policy["max_age_ms"], (1 << 63) - 1)
            or not isinstance(budget, dict) or set(budget) != {"cpu_ns", "ram_bytes", "deadline_ms"}
            or not all(_bounded(budget[k], (1 << 63) - 1) for k in budget)
            or not time_value(now_ms)):
        raise ValueError("invalid advisory boundary policy")
    if not isinstance(advisory, dict) or set(advisory) != {
            "schema", "advisory_ref", "provider_ref", "kind", "observed_state",
            "observed_at", "expires_at", "output_sha256"}:
        raise ValueError("invalid advisory observation fields")
    if (advisory["schema"] != "zarc.advisory-observation/1" or not identity(advisory["advisory_ref"])
            or not identity(advisory["provider_ref"]) or advisory["kind"] not in ADVISORY_KINDS
            or advisory["observed_state"] not in AVAILABILITY_STATES
            or not time_value(advisory["observed_at"]) or advisory["observed_at"] > now_ms
            or not time_value(advisory["expires_at"])
            or not digest(advisory["output_sha256"])):
        raise ValueError("invalid advisory observation")
    if not isinstance(deterministic, dict) or set(deterministic) != {
            "schema", "function_ref", "allocation"}:
        raise ValueError("invalid deterministic allocation fields")
    allocation = deterministic["allocation"]
    if (deterministic["schema"] != "zarc.deterministic-function/1"
            or not identity(deterministic["function_ref"])
            or not isinstance(allocation, dict) or set(allocation) != {"cpu_ns", "ram_bytes", "deadline_ms"}
            or not all(_bounded(allocation[k], (1 << 63) - 1) for k in allocation)):
        raise ValueError("invalid deterministic allocation")
    reasons = []
    if advisory["kind"] not in policy["admitted_kinds"]:
        reasons.append("KIND_NOT_ADMITTED")
    if advisory["observed_state"] != "AVAILABLE":
        reasons.append("PROVIDER_" + advisory["observed_state"])
    if now_ms > advisory["expires_at"]:
        reasons.append("EXPIRED")
    if now_ms - advisory["observed_at"] > policy["max_age_ms"]:
        reasons.append("STALE")
    usable = not reasons
    over = [k for k in allocation if allocation[k] > budget[k]]
    return {"schema": SCHEMA, "advisory_ref": advisory["advisory_ref"],
            "provider_ref": advisory["provider_ref"], "kind": advisory["kind"],
            "observed_state": advisory["observed_state"], "advisory_usable": usable,
            "advisory_refusal_reasons": reasons,
            "deterministic_function_ref": deterministic["function_ref"],
            "deterministic_continues": True,
            "deterministic_within_allocation": not over,
            "deterministic_over_allocation_dimensions": over,
            "state": ("ADVISORY_ONLY" if usable else "ADVISORY_UNAVAILABLE_DETERMINISTIC_CONTINUES")
            if not over else "DETERMINISTIC_OVER_ALLOCATION",
            "execution_authority": False, "acceptance_authority": False,
            "physical_authority": False, "deployment_authority": False,
            "target_measurement": "NOT RUN", "acceptance": "NOT RUN"}
