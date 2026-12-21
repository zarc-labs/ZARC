# SPDX-License-Identifier: Apache-2.0
"""Scoped engineering-client access admission for measurement/calibration interfaces.

Authorizes read, measure and calibration requests against an allocated
typed-data policy and a caller-declared authority record. This is an
admission fixture: it is not an XCP/A2L transport, a live measurement
authorization, an authenticated client or an independent peer.
"""
import re

POLICY_SCHEMA = "zarc.engineering-access-policy/1"
REQUEST_SCHEMA = "zarc.engineering-access-request/1"
OPERATIONS = ("read", "measure", "calibrate")
MAX_FIELDS = 64
MAX_VALUE = (1 << 31) - 1
PIN = re.compile(r"[0-9a-f]{64}")


class AccessError(ValueError):
    """Invalid access policy or request."""


def _pin(value):
    return isinstance(value, str) and PIN.fullmatch(value) is not None


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value) is not None


def _integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


class EngineeringClientAccess:
    """One allocated client scope; no device writes or transport authority."""

    def __init__(self, policy):
        if not isinstance(policy, dict) or set(policy) != {
                "schema", "client", "operations", "data_fields", "authority"}:
            raise AccessError("invalid access policy fields")
        if policy["schema"] != POLICY_SCHEMA or not _identifier(policy["client"]):
            raise AccessError("invalid access policy identity")
        operations = policy["operations"]
        if not isinstance(operations, list) or not 1 <= len(operations) <= len(OPERATIONS) \
                or any(op not in OPERATIONS for op in operations) \
                or len(set(operations)) != len(operations):
            raise AccessError("invalid operation allocation")
        fields = policy["data_fields"]
        if not isinstance(fields, dict) or not 1 <= len(fields) <= MAX_FIELDS:
            raise AccessError("invalid typed data inventory")
        for identity, field in fields.items():
            if not isinstance(field, dict) or set(field) != {"type", "unit", "minimum", "maximum"}:
                raise AccessError("invalid typed field")
            if not _identifier(identity):
                raise AccessError("invalid field identity")
            if field["type"] == "BOOL":
                if field["minimum"] is not None or field["maximum"] is not None \
                        or field["unit"] != "boolean":
                    raise AccessError("invalid boolean allocation")
            elif field["type"] != "INT32" or not _integer(field["minimum"], -MAX_VALUE - 1, MAX_VALUE) \
                    or not _integer(field["maximum"], field["minimum"], MAX_VALUE):
                raise AccessError("invalid integer allocation")
        authority = policy["authority"]
        if not isinstance(authority, dict) or set(authority) != {
                "approval_reference", "approval_sha256", "approved"}:
            raise AccessError("invalid authority record")
        if not isinstance(authority["approval_reference"], str) \
                or not 1 <= len(authority["approval_reference"]) <= 128 \
                or not _pin(authority["approval_sha256"]) \
                or type(authority["approved"]) is not bool:
            raise AccessError("invalid authority record")
        self._policy = policy

    def authorize(self, request):
        """Admit one scoped request or refuse it with a defined reason token."""
        result = {"decision": "REFUSED", "reason": None,
                  "authority": "CALLER_DECLARED_NOT_AUTHENTICATED", "acceptance": "NOT RUN"}
        if not isinstance(request, dict) or set(request) != {
                "schema", "client", "operation", "field", "value"}:
            result["reason"] = "INVALID_REQUEST"
            return result
        if request["schema"] != REQUEST_SCHEMA:
            result["reason"] = "INVALID_REQUEST"
            return result
        if request["client"] != self._policy["client"]:
            result["reason"] = "CLIENT_MISMATCH"
            return result
        operation, field = request["operation"], request["field"]
        if operation not in OPERATIONS or operation not in self._policy["operations"]:
            result["reason"] = "OPERATION_NOT_APPROVED"
            return result
        if not _identifier(field) or field not in self._policy["data_fields"]:
            result["reason"] = "FIELD_NOT_APPROVED"
            return result
        if not self._policy["authority"]["approved"]:
            result["reason"] = "AUTHORITY_NOT_APPROVED"
            return result
        declaration = self._policy["data_fields"][field]
        if operation == "calibrate":
            value = request["value"]
            if declaration["type"] == "BOOL":
                if type(value) is not bool:
                    result["reason"] = "VALUE_TYPE"
                    return result
            elif not _integer(value, declaration["minimum"], declaration["maximum"]):
                result["reason"] = "VALUE_RANGE" if type(value) is int else "VALUE_TYPE"
                return result
        elif request["value"] is not None:
            result["reason"] = "VALUE_TYPE"
            return result
        result.update(decision="ADMITTED", reason=None)
        return result
