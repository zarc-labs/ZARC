"""Validate explicit device writers, snapshot owners and shared-state synchronization."""
# SPDX-License-Identifier: Apache-2.0
import re

MAX_RECORDS = 4096
MAX_WRITERS = 128
MODES = {"single_writer", "approved_serialization"}


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", value):
        raise ValueError("invalid ownership identity")
    return value


def validate_state_ownership(document, *, expected_devices, expected_shared_objects, expected_build_sha256):
    """Refuse undeclared state and ambiguous writer/snapshot allocations.

    Inputs are the normalized inventories of the selected build and its
    approved ownership allocation; this does not verify physical enforcement.
    """
    if not isinstance(expected_build_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_build_sha256):
        raise ValueError("exact build identity required")
    def inventory(values):
        if not isinstance(values, (tuple, list)) or len(values) > MAX_RECORDS:
            raise ValueError("invalid state inventory")
        result = {_id(value) for value in values}
        if len(result) != len(values):
            raise ValueError("duplicate expected object")
        return result
    devices, shared = inventory(expected_devices), inventory(expected_shared_objects)
    if devices & shared or not (devices or shared):
        raise ValueError("ambiguous or empty expected inventory")
    if not isinstance(document, dict) or set(document) != {"schema", "build_sha256", "principals", "devices", "shared"}:
        raise ValueError("invalid ownership document")
    if document["schema"] != "zarc.state-ownership/1" or document["build_sha256"] != expected_build_sha256:
        raise ValueError("schema or build mismatch")
    principals = inventory(document["principals"])
    if not principals:
        raise ValueError("no declared principals")
    def principal(value):
        if _id(value) not in principals:
            raise ValueError("undeclared principal")
        return value
    def rows(values, expected, is_device):
        if not isinstance(values, list) or len(values) != len(expected):
            raise ValueError("missing or extra state allocation")
        seen, result = set(), []
        for row in values:
            fields = {"id", "snapshot_owner", "mode", "writers", "synchronization_ref", "decision_ref"}
            if not isinstance(row, dict) or set(row) != fields:
                raise ValueError("invalid state record")
            identity = _id(row["id"])
            if identity not in expected or identity in seen:
                raise ValueError("unknown or duplicate state")
            seen.add(identity)
            snapshot = principal(row["snapshot_owner"])
            _id(row["decision_ref"])
            mode = row["mode"]
            if not isinstance(mode, str) or mode not in MODES:
                raise ValueError("unknown concurrency mode")
            writers = row["writers"]
            if not isinstance(writers, list) or not 1 <= len(writers) <= MAX_WRITERS:
                raise ValueError("invalid writers")
            declared = {principal(writer) for writer in writers}
            if len(declared) != len(writers):
                raise ValueError("duplicate writer")
            if is_device and mode != "single_writer":
                raise ValueError("device requires exactly one writer")
            if mode == "single_writer":
                if len(declared) != 1 or row["synchronization_ref"] is not None:
                    raise ValueError("ambiguous single-writer allocation")
            else:
                _id(row["synchronization_ref"])
            result.append({"id": identity, "mode": mode, "writers": sorted(declared),
                           "snapshot_owner": snapshot, "synchronization_ref": row["synchronization_ref"],
                           "decision_ref": row["decision_ref"]})
        return sorted(result, key=lambda row: row["id"])
    return {"schema": "zarc.state-ownership-validation/1",
            "build_sha256": expected_build_sha256,
            "devices": rows(document["devices"], devices, True),
            "shared": rows(document["shared"], shared, False),
            "validation": "VALID", "approval_authenticity": "NOT ASSESSED",
            "runtime_enforcement": "NOT RUN", "snapshot_consistency": "NOT RUN",
            "acceptance": "NOT RUN"}


ACCELERATOR_KINDS = {"dsp", "gpu", "npu", "control"}
UNAVAILABLE_STATES = {"REFUSE_WORK", "FALLBACK_REVIEW"}
WORKLOAD_STATES = {"EXECUTED", "UNAVAILABLE"}
ACCELERATOR_BUDGETS = ("cpu_ticks", "memory_bytes", "io_messages")
MAX_ACCELERATORS = 64
MAX_BUDGET = 2**32 - 1


def validate_accelerator_allocation(document, *, expected_build_sha256):
    """Allocate authority, explicit budgets and unavailable-state semantics to
    delegated DSP/GPU/NPU/specialized-control accelerators (ZARC-SYS-009).

    Only the declared allocation is validated. Provider authority, isolation,
    runtime enforcement and independent local independence are not assessed
    here and are reported as such.
    """
    if not isinstance(expected_build_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_build_sha256):
        raise ValueError("exact build identity required")
    if not isinstance(document, dict) or set(document) != {"schema", "build_sha256", "principals", "accelerators"}:
        raise ValueError("invalid accelerator allocation document")
    if document["schema"] != "zarc.accelerator-allocation/1" or document["build_sha256"] != expected_build_sha256:
        raise ValueError("schema or build mismatch")
    declared = [_id(value) for value in document["principals"]]
    principals = set(declared)
    if not principals or len(principals) != len(declared):
        raise ValueError("declared principals required")
    accelerators = document["accelerators"]
    if not isinstance(accelerators, list) or not 1 <= len(accelerators) <= MAX_ACCELERATORS:
        raise ValueError("invalid accelerator inventory")
    seen, result = set(), []
    for row in accelerators:
        fields = {"id", "kind", "authority", "budget", "unavailable_state", "decision_ref"}
        if not isinstance(row, dict) or set(row) != fields:
            raise ValueError("invalid accelerator record")
        identity = _id(row["id"])
        if identity in seen:
            raise ValueError("duplicate accelerator")
        seen.add(identity)
        if row["kind"] not in ACCELERATOR_KINDS:
            raise ValueError("unknown accelerator kind")
        if _id(row["authority"]) not in principals:
            raise ValueError("undeclared accelerator authority")
        if row["unavailable_state"] not in UNAVAILABLE_STATES:
            raise ValueError("unknown unavailable-state semantics")
        _id(row["decision_ref"])
        budget = row["budget"]
        if not isinstance(budget, dict) or set(budget) != set(ACCELERATOR_BUDGETS):
            raise ValueError("invalid accelerator budget")
        for field in ACCELERATOR_BUDGETS:
            value = budget[field]
            if type(value) is not int or not 1 <= value <= MAX_BUDGET:
                raise ValueError("accelerator budget out of bounds")
        result.append({"id": identity, "kind": row["kind"], "authority": row["authority"],
                       "budget": {k: budget[k] for k in ACCELERATOR_BUDGETS},
                       "unavailable_state": row["unavailable_state"], "decision_ref": row["decision_ref"]})
    return {"schema": "zarc.accelerator-allocation-validation/1",
            "build_sha256": expected_build_sha256,
            "allocations": sorted(result, key=lambda row: row["id"]),
            "validation": "VALID", "provider_authority": "NOT ASSESSED",
            "isolation": "NOT RUN", "runtime_enforcement": "NOT RUN", "acceptance": "NOT RUN"}


def check_accelerator_workload(allocation, workload):
    """Compare one bounded declared workload against the allocated budgets.

    Evidence is logical only: an independent local function remaining within
    allocation is declared here, not physically measured or independently
    verified.
    """
    if not isinstance(allocation, dict) or allocation.get("schema") != "zarc.accelerator-allocation-validation/1":
        raise ValueError("validated accelerator allocation required")
    if not isinstance(workload, dict) or set(workload) != {"accelerator", "state", *ACCELERATOR_BUDGETS}:
        raise ValueError("invalid workload record")
    if workload["state"] not in WORKLOAD_STATES:
        raise ValueError("unknown workload state")
    used = {k: workload[k] for k in ACCELERATOR_BUDGETS}
    for value in used.values():
        if type(value) is not int or not 0 <= value <= MAX_BUDGET:
            raise ValueError("workload budget out of bounds")
    _id(workload["accelerator"])
    row = next((r for r in allocation["allocations"] if r["id"] == workload["accelerator"]), None)
    if row is None:
        return {"accelerator": workload["accelerator"], "state": workload["state"],
                "result": "UNAVAILABLE", "reason": "UNKNOWN_ALLOCATION", "value": None,
                "acceptance": "NOT RUN"}
    if workload["state"] == "UNAVAILABLE":
        if any(used.values()):
            raise ValueError("unavailable workload cannot claim consumption")
        return {"accelerator": row["id"], "state": "UNAVAILABLE",
                "result": "UNAVAILABLE_HONORED", "reason": row["unavailable_state"],
                "value": None, "acceptance": "NOT RUN"}
    exceeded = [k for k in ACCELERATOR_BUDGETS if used[k] > row["budget"][k]]
    return {"accelerator": row["id"], "state": "EXECUTED",
            "result": "EXCEEDED" if exceeded else "WITHIN",
            "reason": ",".join(exceeded) if exceeded else "ALLOCATED",
            "value": None if exceeded else dict(used),
            "acceptance": "NOT RUN"}
