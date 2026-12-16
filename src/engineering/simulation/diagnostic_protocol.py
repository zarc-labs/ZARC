"""Bounded local diagnostic protocol adapter; no external listener or actuation."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import canonical_bytes
from engineering.platform.oci_layout import json_object
from engineering.services.composition import is_valid_identifier
from .diagnostic_session import DiagnosticRefusal

SCHEMA = "zarc.local-diagnostic-protocol/1"
MAX_REQUEST = 4096
MAX_RESPONSE = 256 * 1024
REFUSALS = {"UNAUTHORIZED", "SESSION_UNAVAILABLE", "SESSION_LIMIT", "UNSUPPORTED_OPERATION",
            "AUDIT_LIMIT", "CLOCK_INVALID", "SESSION_ID_COLLISION"}


class DiagnosticProtocol:
    """One trusted, authenticated transport binding, serialized by its caller."""
    def __init__(self, sessions, authenticated_principal):
        if not is_valid_identifier(authenticated_principal):
            raise ValueError("invalid authenticated principal")
        self.sessions = sessions
        self.principal = authenticated_principal

    def exchange(self, raw):
        request_id = None
        try:
            if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_REQUEST:
                raise ValueError("request size")
            message = json_object(raw)
            if (message.get("schema") != SCHEMA or
                    not is_valid_identifier(message.get("request_id"))):
                raise ValueError("request identity")
            request_id = message["request_id"]
            command = message.get("command")
            common = {"schema", "request_id", "command"}
            if command == "open" and set(message) == common | {"role"}:
                result = {"token": self.sessions.open(self.principal, message["role"])}
            elif command == "request" and set(message) == common | {"token", "operation"}:
                result = self.sessions.request(self.principal, message["token"], message["operation"])
            elif command == "close" and set(message) == common | {"token"}:
                result = self.sessions.close(self.principal, message["token"])
            else:
                raise ValueError("invalid command fields")
            response = {"schema": SCHEMA, "request_id": request_id, "status": "OK", "payload": result}
            encoded = canonical_bytes(response)
            if len(encoded) > MAX_RESPONSE:
                return self._refusal(request_id, "RESPONSE_LIMIT")
            return encoded
        except DiagnosticRefusal as exc:
            code = str(exc)
            return self._refusal(request_id, code if code in REFUSALS else "REFUSED")
        except (ValueError, TypeError, RecursionError):
            return self._refusal(request_id, "INVALID_REQUEST")

    @staticmethod
    def _refusal(request_id, code):
        return canonical_bytes({"schema": SCHEMA, "request_id": request_id,
                                "status": "REFUSED", "code": code})
