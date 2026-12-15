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
