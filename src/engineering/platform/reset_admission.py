"""Selected reset recovery admission with explicit session invalidation."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import re

MAX_PAYLOAD = 65536
MAX_EPOCH = (1 << 32) - 1
CAUSES = frozenset({"power_on","software","watchdog","brownout","external","unknown"})


def _epoch(value):
    if type(value) is not int or not 1 <= value <= MAX_EPOCH:
        raise ValueError("invalid epoch")
    return value


def _digest(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{64}",value):
        raise ValueError("invalid digest")
    return value


def assess_reset(*, previous_epoch, current_epoch, cause, allowed_retention_causes,
                 expected_schema, retained, snapshot):
    """Gate reuse using trusted native reset metadata and selected policy.

    The caller independently authenticates retained metadata and the current
    snapshot. SHA-256 checks payload integrity against the supplied digest, not
    authenticity. Session IDs are never restored from retained state.
    No output command or product readiness decision is issued.
    """
    previous_epoch, current_epoch = _epoch(previous_epoch), _epoch(current_epoch)
    if current_epoch <= previous_epoch:
        raise ValueError("reset must establish a new nonwrapping epoch")
    if not isinstance(cause,str) or cause not in CAUSES:
        raise ValueError("invalid reset cause")
    if not isinstance(allowed_retention_causes,(list,tuple)) or any(
        not isinstance(c,str) or c not in CAUSES - {"unknown","brownout","power_on"}
        for c in allowed_retention_causes
    ) or len(set(allowed_retention_causes)) != len(allowed_retention_causes):
        raise ValueError("invalid selected retention policy")
    if type(expected_schema) is not int or not 1 <= expected_schema <= MAX_EPOCH:
        raise ValueError("invalid schema")
    retention = "ABSENT"
    payload = None
    if retained is not None:
        if not isinstance(retained,dict) or set(retained) != {"epoch","schema","payload","sha256"}:
            raise ValueError("invalid retained record")
        record_epoch = _epoch(retained["epoch"])
        schema = retained["schema"]
        if type(schema) is not int or not 1 <= schema <= MAX_EPOCH:
            raise ValueError("invalid retained schema")
        data = retained["payload"]
        digest = _digest(retained["sha256"])
        if not isinstance(data,bytes) or len(data)>MAX_PAYLOAD:
            raise ValueError("invalid retained payload")
        if cause not in allowed_retention_causes:
            retention = "CAUSE_REFUSED"
        elif record_epoch != previous_epoch:
            retention = "STALE_EPOCH"
        elif schema != expected_schema:
            retention = "SCHEMA_MISMATCH"
        elif hashlib.sha256(data).hexdigest()!=digest:
            retention = "INTEGRITY_FAILURE"
        else:
            retention = "CANDIDATE_VALID"
            payload = data
    fresh = False
    if snapshot is not None:
        if not isinstance(snapshot,dict) or set(snapshot)!={"epoch","generation","complete","valid"}:
            raise ValueError("invalid snapshot")
        generation = snapshot["generation"]
        if type(generation) is not int or not 0 <= generation <= MAX_EPOCH:
            raise ValueError("invalid snapshot generation")
        if type(snapshot["complete"]) is not bool or type(snapshot["valid"]) is not bool:
            raise ValueError("invalid snapshot flags")
        fresh = (_epoch(snapshot["epoch"]) == current_epoch
                 and snapshot["complete"] and snapshot["valid"])
    return {"schema":"zarc.reset-admission/1","epoch":current_epoch,"cause":cause,
            "prior_sessions":"INVALIDATION_REQUIRED","retention":retention,
            "snapshot":"CURRENT_COMPLETE" if fresh else "REQUIRED",
            "reuse_payload":payload if fresh else None,
            "candidate_recovery":"REVIEW_READY" if fresh else "HOLD",
            "metadata_authenticity":"NOT ASSESSED","native_reset_execution":"NOT RUN",
            "acceptance":"NOT RUN"}
