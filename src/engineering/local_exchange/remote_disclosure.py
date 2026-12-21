"""Local-boundary disclosure decisions; remote egress is default-deny and never executed."""
# SPDX-License-Identifier: Apache-2.0
from .serialization import sha256_object

SCHEMA = "zarc.remote-disclosure-decision/1"
REQUEST_FIELDS = ("schema", "request_ref", "package_sha256", "recipient_role", "operation",
                  "destination", "requested_at", "expires_at")
OPERATIONS = ("VIEW", "RETRIEVAL", "TRANSFER", "UPLOAD")
REMOTE_OPERATIONS = ("RETRIEVAL", "TRANSFER", "UPLOAD")
MAX_TIME = 2**63 - 1


def _identity(value):
    return isinstance(value, str) and 0 < len(value) <= 80


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _time(value):
    return type(value) is int and 0 <= value <= MAX_TIME


def authorize_disclosure(request, *, policy, now_ms):
    """Permit an authorized local recipient view and refuse unapproved remote egress.

    A VIEW is answered inside the local boundary. A retrieval, transfer or upload is
    refused unless the recipient, the operation and the destination are each
    explicitly approved by the declared disclosure policy; absence of an approval is
    a refusal, never a permission. This module performs no network I/O, moves no
    package and grants no transfer authority.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "permission_register_sha256", "approved_recipients",
            "approved_operations", "approved_destinations", "max_age_seconds"}:
        raise ValueError("invalid disclosure policy fields")
    if (policy["schema"] != "zarc.disclosure-policy/1" or not _identity(policy["policy_ref"])
            or not _digest(policy["permission_register_sha256"])
            or not isinstance(policy["approved_recipients"], list)
            or not all(_identity(v) for v in policy["approved_recipients"])
            or not isinstance(policy["approved_operations"], list)
            or not all(isinstance(v, str) and v in OPERATIONS for v in policy["approved_operations"])
            or not isinstance(policy["approved_destinations"], list)
            or not all(_identity(v) for v in policy["approved_destinations"])
            or not _time(policy["max_age_seconds"]) or policy["max_age_seconds"] <= 0
            or not _time(now_ms)):
        raise ValueError("invalid disclosure policy")
    if not isinstance(request, dict) or set(request) != set(REQUEST_FIELDS):
        raise ValueError("invalid disclosure request fields")
    if (request["schema"] != "zarc.disclosure-request/1" or not _identity(request["request_ref"])
            or not _digest(request["package_sha256"]) or not _identity(request["recipient_role"])
            or request["operation"] not in OPERATIONS
            or not _time(request["requested_at"]) or request["requested_at"] > now_ms
            or not _time(request["expires_at"])):
        raise ValueError("invalid disclosure request")
    reasons = []
    if request["recipient_role"] not in policy["approved_recipients"]:
        reasons.append("RECIPIENT_NOT_APPROVED")
    if now_ms - request["requested_at"] > policy["max_age_seconds"]:
        reasons.append("REQUEST_STALE")
    if request["expires_at"] <= now_ms:
        reasons.append("REQUEST_EXPIRED")
    remote = request["operation"] in REMOTE_OPERATIONS
    if remote:
        if request["operation"] not in policy["approved_operations"]:
            reasons.append("REMOTE_OPERATION_NOT_APPROVED")
        if not _identity(request["destination"]) or request["destination"] not in policy["approved_destinations"]:
            reasons.append("DESTINATION_NOT_APPROVED")
    elif request["destination"] is not None:
        reasons.append("LOCAL_VIEW_MUST_NOT_CARRY_A_DESTINATION")
    permitted = not reasons
    if not remote:
        decision = "AUTHORIZED_LOCAL_VIEW" if permitted else "REFUSED_LOCAL_VIEW"
    else:
        decision = "AUTHORIZED_REMOTE_DISCLOSURE" if permitted else "REFUSED_UNAPPROVED_REMOTE_OPERATION"
    return {"schema": SCHEMA, "policy_ref": policy["policy_ref"],
            "request_ref": request["request_ref"], "request_sha256": sha256_object(request),
            "package_sha256": request["package_sha256"], "recipient_role": request["recipient_role"],
            "operation": request["operation"], "destination": request["destination"],
            "remote_operation": remote, "decision": decision, "permitted": permitted,
            "reasons": reasons, "local_view_permitted": permitted and not remote,
            "remote_egress": False, "transfer_authority": False, "upload_authority": False,
            "network_io": "NOT RUN", "acceptance": "NOT RUN"}
