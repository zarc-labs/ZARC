"""Read-only diagnostic sessions over digest-pinned native fixture captures."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path
import re
import secrets
from time import monotonic_ns

from engineering.local_exchange.serialization import sha256_object
from .provider import ROLES, VARIANTS, RenodeArtifactProvider
from .topology import validate_topology

SCHEMA = "zarc.fixture-diagnostics/1"
OPERATIONS = ("catalog", "inventory", "observations", "events", "availability", "export")
MAX_SESSIONS = 16
MAX_AUDIT = 64
MAX_DURATION_MS = 300_000


class DiagnosticRefusal(ValueError):
    """Stable local refusal semantics, not UDS negative response codes."""


def require(condition, reason):
    if not condition:
        raise DiagnosticRefusal(reason)


class DiagnosticSessions:
    """Single-threaded local API; callers must authenticate principal upstream.

    No transport, target writes, clearing, unlocking or diagnostic actuation.
    Authority is an injected, trusted local configuration, not a client request.
    """

    def __init__(self, topology, coverage, capture, variant, expected_digests,
                 *, grants, max_sessions, idle_ms, lifetime_ms,
                 clock=lambda: monotonic_ns() // 1_000_000, journal=None):
        require(type(max_sessions) is int and 1 <= max_sessions <= MAX_SESSIONS,
                "INVALID_LIMIT")
        require(type(idle_ms) is int and type(lifetime_ms) is int
                and 0 < idle_ms <= lifetime_ms <= MAX_DURATION_MS, "INVALID_LIMIT")
        require(type(grants) is dict and 0 < len(grants) <= 64, "INVALID_GRANTS")
        self._grants = {}
        for principal, roles in grants.items():
            require(type(principal) is str and 0 < len(principal) <= 128
                    and type(roles) in (list, tuple) and len(roles) > 0
                    and all(type(role) is str and role in ROLES for role in roles)
                    and len(set(roles)) == len(roles), "INVALID_GRANTS")
            self._grants[principal] = frozenset(roles)
        require(type(variant) is str and variant in VARIANTS
                and type(expected_digests) is dict
                and set(expected_digests) == set(ROLES)
                and all(type(v) is str and re.fullmatch(r"[0-9a-f]{64}", v)
                        for v in expected_digests.values()), "INVALID_CAPTURE_PINS")
        config = validate_topology(topology, coverage)
        capture_record = RenodeArtifactProvider().observe(Path(capture), variant)
        actual = {role: capture_record["nodes"][role]["sha256"] for role in ROLES}
        require(actual == expected_digests, "CAPTURE_DIGEST_MISMATCH")
        self._nodes = capture_record["nodes"]
        self._identity = {"provider": config["provider"], "scenario": config["scenario"],
                          "variant": variant,
                          "configuration_sha256": sha256_object({"topology": topology,
                                                                 "coverage": coverage})}
        self._limits = (max_sessions, idle_ms, lifetime_ms)
        self._clock = clock
        self._last_time = None
        self._sessions = {}
        self._journal = journal

    def _time(self):
        now = self._clock()
        require(type(now) is int and now >= 0
                and (self._last_time is None or now >= self._last_time), "CLOCK_INVALID")
        self._last_time = now
        for token, session in list(self._sessions.items()):
            if now >= session["deadline"] or now >= session["idle_deadline"]:
                self._retain(session, "EXPIRED")
                del self._sessions[token]
        return now

    def _principal(self, principal):
        require(type(principal) is str and principal in self._grants, "UNAUTHORIZED")
        return self._grants[principal]

    def open(self, principal, role):
        grants = self._principal(principal)
        require(type(role) is str and role in grants, "UNAUTHORIZED")
        now = self._time()
        require(len(self._sessions) < self._limits[0], "SESSION_LIMIT")
        token = secrets.token_urlsafe(24)
        require(token not in self._sessions, "SESSION_ID_COLLISION")
        self._sessions[token] = {"principal": principal, "role": role,
                                 "deadline": now + self._limits[2],
                                 "idle_deadline": now + self._limits[1],
                                 "audit": [], "journal_id": secrets.token_hex(16)}
        return token

    def _session(self, principal, token):
        grants = self._principal(principal)
        require(type(token) is str and len(token) <= 64, "SESSION_UNAVAILABLE")
        session = self._sessions.get(token)
        require(session is not None and session["principal"] == principal
                and session["role"] in grants, "SESSION_UNAVAILABLE")
        return session

    def close(self, principal, token):
        """Close and discard the volatile audit; export first to retain evidence."""
        self._time()
        session = self._session(principal, token)
        self._retain(session, "CLOSED")
        del self._sessions[token]
        return {"status": "CLOSED"}

    def _retain(self, session, reason):
        if self._journal is not None:
            self._journal.retain(session["journal_id"], {
                "schema": "zarc.diagnostic-journal-entry/1",
                "identity": dict(self._identity, source=session["role"],
                    capture_sha256=self._nodes[session["role"]]["sha256"]),
                "principal": session["principal"], "reason": reason,
                "audit": deepcopy(session["audit"]), "mode": "RECORDED_REPLAY",
                "acceptance": "NOT RUN"})

    def _records(self, role):
        node = self._nodes[role]
        common = {"schema": SCHEMA, "source": role,
                  "capture_sha256": node["sha256"],
                  "configuration_sha256": self._identity["configuration_sha256"],
                  "epoch": "CAPTURE_SCOPED", "quality": "RECORDED_VALIDATED_FIXTURE",
                  "clock_synchronization": "UNAVAILABLE",
                  "build_identity": "UNAVAILABLE",
                  "mode": "RECORDED_REPLAY"}
        observations = [dict(common, correlation_id=f'{role}:{event["sequence"]}',
                             monotonic_timestamp_ms=event["device_uptime_ms"],
                             logical_sequence=event["sequence"],
                             button=event["button"], duty_command_percent=event["duty"])
                        for event in node["events"]]
        events = []
        if "ZARC-VEH REJECT gateway malformed" in node["markers"]:
            events.append(dict(common, correlation_id="gateway:rejection-marker",
                               event="FIXTURE_MALFORMED_INPUT_REJECTED",
                               event_status="OBSERVED_HISTORICAL", diagnostic_code=None,
                               monotonic_timestamp_ms=None, freeze_frame=None,
                               qualification="UNAVAILABLE"))
        return observations, events

    def _catalog(self):
        return {"version": SCHEMA, "operations": list(OPERATIONS),
                "bindings": {"local": "CANDIDATE", "UDS": "NOT IMPLEMENTED",
                             "ISO-TP": "NOT IMPLEMENTED", "DoIP": "NOT IMPLEMENTED",
                             "OBD": "NOT IMPLEMENTED", "SOVD": "NOT IMPLEMENTED"},
                "unsupported": ["clear", "write", "routine", "reset", "calibration"],
                "authorization": "TRUSTED_LOCAL_CALLER",
                "max_sessions": self._limits[0], "idle_ms": self._limits[1],
                "lifetime_ms": self._limits[2], "max_audit_records": MAX_AUDIT}

    def request(self, principal, token, operation):
        now = self._time()
        session = self._session(principal, token)
        require(type(operation) is str and operation in OPERATIONS, "UNSUPPORTED_OPERATION")
        require(len(session["audit"]) < MAX_AUDIT, "AUDIT_LIMIT")
        role = session["role"]
        identity = dict(self._identity, source=role,
                        capture_sha256=self._nodes[role]["sha256"])
        availability = {"capture": "AVAILABLE", "live_ecu": "UNAVAILABLE",
                        "current_health": "UNKNOWN", "function_availability": "UNKNOWN",
                        "dtc_catalog": "UNAVAILABLE", "persistent_event_memory": "UNAVAILABLE"}
        if operation in ("observations", "events", "export"):
            observations, events = self._records(role)
        if operation == "catalog":
            payload = self._catalog()
        elif operation == "inventory":
            payload = {"role": role, "identity": identity}
        elif operation == "observations":
            payload = observations
        elif operation == "events":
            payload = events
        else:
            payload = availability
        audit = {"sequence": len(session["audit"]), "operation": operation,
                 "session_clock_ms": now, "result": "OK"}
        session["audit"].append(audit)
        session["idle_deadline"] = min(now + self._limits[1], session["deadline"])
        if operation == "export":
            record = {"schema": SCHEMA, "identity": identity, "catalog": self._catalog(),
                      "observations": observations, "events": events,
                      "availability": availability, "audit": session["audit"],
                      "mode": "RECORDED_REPLAY", "conformance": "C0",
                      "native_execution": "NOT RUN", "acceptance": "NOT RUN"}
            return deepcopy({"record": record, "record_sha256": sha256_object(record)})
        return deepcopy({"schema": SCHEMA, "status": "OK", "identity": identity,
                         "operation": operation, "payload": payload,
                         "acceptance": "NOT RUN"})
