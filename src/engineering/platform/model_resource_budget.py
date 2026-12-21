"""Declared on-device model resource allocation; never a target measurement."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import digest, identity, time_value

DIMENSIONS = ("peak_working_memory_bytes", "persistent_storage_bytes",
              "execution_deadline_ms", "energy_millijoules", "concurrency_limit")
DECLARATION_SCHEMA = "zarc.model-resource-declaration/1"
BUDGET_SCHEMA = "zarc.model-resource-budget/1"
UNCERTAINTY_STATES = ("QUANTIFIED", "NOT_QUANTIFIED")
MAX_LIMIT = (1 << 63) - 1


def _bounded(value):
    return type(value) is int and 1 <= value <= MAX_LIMIT


def _limits(record):
    if not isinstance(record, dict) or set(record) != set(DIMENSIONS):
        raise ValueError("incomplete resource allocation")
    if any(not _bounded(value) for value in record.values()):
        raise ValueError("invalid resource quantity")
    return dict(record)


def declare_resource_budget(declaration, *, profile, now_ms):
    """Compare one declared model allocation against a caller-declared profile budget.

    The profile, the exact target identity and any measurement basis are declared by
    the caller and must be independently approved and authenticated by the product.
    This module measures nothing on any target, runs no inference, retains no
    workload data and grants no deployment authority. An unquantified declaration is
    reported as UNMEASURED rather than as a measured worst case.
    """
    if not isinstance(declaration, dict) or set(declaration) != {
            "schema", "model_id", "target", "artifact_sha256", "profile_ref",
            "budget_source_sha256", "limits", "measurement_basis", "uncertainty",
            "uncertainty_record_sha256"}:
        raise ValueError("invalid resource declaration fields")
    if not isinstance(profile, dict) or set(profile) != {
            "schema", "profile_ref", "target", "budget_source_sha256", "limits"}:
        raise ValueError("invalid profile budget fields")
    if (declaration["schema"] != DECLARATION_SCHEMA or profile["schema"] != BUDGET_SCHEMA
            or not identity(declaration["model_id"]) or not identity(declaration["target"])
            or not digest(declaration["artifact_sha256"])
            or not identity(declaration["profile_ref"])
            or not digest(declaration["budget_source_sha256"])
            or not identity(profile["profile_ref"])
            or not digest(profile["budget_source_sha256"])
            or declaration["profile_ref"] != profile["profile_ref"]
            or declaration["budget_source_sha256"] != profile["budget_source_sha256"]
            or declaration["target"] != profile["target"]
            or not time_value(now_ms)):
        raise ValueError("unbound resource declaration or profile")
    declared = _limits(declaration["limits"])
    maximum = _limits(profile["limits"])
    basis = declaration["measurement_basis"]
    record = declaration["uncertainty_record_sha256"]
    uncertainty = declaration["uncertainty"]
    if uncertainty not in UNCERTAINTY_STATES:
        raise ValueError("invalid uncertainty declaration")
    if uncertainty == "QUANTIFIED":
        if not identity(basis) or not digest(record):
            raise ValueError("quantified uncertainty requires a workload basis and record")
    elif basis is not None or record is not None:
        raise ValueError("unquantified uncertainty must not claim a measurement record")
    dimensions = [{"dimension": name, "declared": declared[name], "profile_maximum": maximum[name],
                   "within_budget": declared[name] <= maximum[name]} for name in DIMENSIONS]
    over = [row["dimension"] for row in dimensions if not row["within_budget"]]
    if over:
        state = "OVER_BUDGET"
    elif uncertainty == "NOT_QUANTIFIED" or basis is None:
        state = "UNMEASURED"
    else:
        state = "WITHIN_DECLARED_BUDGET"
    return {"schema": BUDGET_SCHEMA, "model_id": declaration["model_id"],
            "target": declaration["target"], "artifact_sha256": declaration["artifact_sha256"],
            "profile_ref": profile["profile_ref"], "budget_source_sha256": profile["budget_source_sha256"],
            "dimensions": dimensions, "over_budget_dimensions": over, "state": state,
            "measurement_basis": basis, "uncertainty": uncertainty,
            "uncertainty_record_sha256": record, "on_target_measurement": "NOT RUN",
            "worst_observed_behavior": "NOT MEASURED", "deployment_authority": False,
            "acceptance": "NOT RUN"}


def admit_resource_allocation(declaration, *, profile, now_ms):
    """Refuse an allocation beyond the declared profile budget; never activate a model."""
    report = declare_resource_budget(declaration, profile=profile, now_ms=now_ms)
    if report["state"] == "OVER_BUDGET":
        raise ValueError("allocation beyond profile budget: " + ", ".join(report["over_budget_dimensions"]))
    return report
