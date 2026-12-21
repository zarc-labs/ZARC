"""Versioned bounded security-event interface and accountable incident review (ZARC-SEC-002)."""
# SPDX-License-Identifier: Apache-2.0
import re
from copy import deepcopy
from hashlib import sha256
import json

SCHEMA = "zarc.security-events/1"
MAX_EVENTS = 512
MAX_CLASSES = 16
MAX_REASON = 256
MAX_VALUE = (1 << 63) - 1
UNBOUNDED = "UNBOUNDED"

EVENT_CLASSES = ("authentication_denied", "authorization_denied", "integrity_check_failed",
                 "policy_violation", "secure_boot_mismatch", "update_rejected",
                 "key_lifecycle_failed", "isolation_pressure", "monitoring_self_failed",
                 "evidence_access_denied")
RESPONSE_ACTIONS = ("TRIAGE", "CONTAIN", "ESCALATE", "MITIGATE", "CLOSE", "NO_ACTION")
RECORD_FIELDS = ("schema", "version", "class", "sequence", "position", "reason")
ENVELOPE_FIELDS = ("record", "record_sha256")


def is_bounded(value):
    return type(value) is int and 0 <= value <= MAX_VALUE


def _reason(detail):
    if detail is None:
        return None
    if type(detail) is not str or not 0 < len(detail) <= MAX_REASON:
        raise ValueError("invalid event reason")
    return detail


def _canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)


class SecurityEvents:
    """Selected serialized collector for an explicitly approved event scope.

    The buffer is bounded: an admitted event never grows the store, and a
    collected event whose position is older than the retention horizon is
    expired by ``sweep``. Retention is a non-negative epoch span, or the
    explicit ``UNBOUNDED`` token when the approved allocation declares no
    expiry; ``UNBOUNDED`` never expires a collected event and never grows the
    store beyond the fixed capacity. Producer authentication, transport
    protection, deletion of exported copies and the approval of the event
    scope itself are supplied by, or reviewed against, the selected trusted
    boundary; a recorded reviewer identity and response action are an
    accountability statement, not an authenticated authority or an executed
    response, and monitoring never actuates a control.
    """

    __slots__ = ("_scope", "_retention", "_capacity", "_rows", "_acks", "_next",
                 "_recorded", "_dropped", "_expired", "_refused", "_pressure", "_reviewer",
                 "_provider")

    def __init__(self, approved_classes, retention, *, capacity=MAX_EVENTS):
        if not isinstance(approved_classes, (tuple, list)):
            raise ValueError("approved event scope required")
        if not 1 <= len(approved_classes) <= MAX_CLASSES:
            raise ValueError("invalid approved event scope size")
        if any(type(token) is not str or token not in EVENT_CLASSES for token in approved_classes):
            raise ValueError("unapproved event scope entry")
        if len(set(approved_classes)) != len(approved_classes):
            raise ValueError("duplicate event scope entry")
        if retention != UNBOUNDED and not is_bounded(retention):
            raise ValueError("invalid retention horizon")
        if not is_bounded(capacity) or not 1 <= capacity <= MAX_EVENTS:
            raise ValueError("invalid event capacity")
        self._scope = tuple(approved_classes)
        self._retention = retention
        self._capacity = capacity
        self._rows = {}
        self._acks = {}
        self._next = 1
        self._recorded = self._dropped = self._expired = self._refused = 0
        self._pressure = False
        self._reviewer = None
        self._provider = True

    def set_provider(self, available):
        """Declare the event provider's availability; an unavailable provider admits nothing.

        The declaration is a fixture-facing availability statement for the selected
        provider boundary, not provider authentication.
        """
        if type(available) is not bool:
            raise ValueError("invalid provider availability")
        self._provider = available
        return available

    def record(self, class_token, epoch, *, detail=None):
        """Admit one event; an unknown class and an over-capacity event are refusals, not errors."""
        reason = _reason(detail)
        if not is_bounded(epoch):
            raise ValueError("invalid event position")
        if not self._provider:
            self._refused += 1
            return "PROVIDER_UNAVAILABLE", None
        if type(class_token) is not str or class_token not in self._scope:
            self._refused += 1
            return "UNKNOWN_CLASS", None
        if len(self._rows) >= self._capacity:
            self._pressure = True
            self._dropped += 1
            return "FULL", None
        if self._next > MAX_VALUE:
            self._pressure = True
            self._dropped += 1
            return "EXHAUSTED", None
        record = {"schema": SCHEMA, "version": 1, "class": class_token,
                  "sequence": self._next, "position": epoch, "reason": reason}
        sequence = self._next
        self._next += 1
        self._rows[sequence] = {"record": record, "record_sha256":
                                sha256(_canonical(record).encode("utf-8")).hexdigest()}
        self._recorded += 1
        return "OK", sequence

    def sweep(self, now_epoch):
        """Expire events whose position is at or before ``now_epoch - retention``, counting each.

        Returns the expired count; an ``UNBOUNDED`` horizon never expires an
        event, and expiry of the collected copy does not prove deletion of any
        already-exported record.
        """
        if not is_bounded(now_epoch):
            raise ValueError("invalid sweep position")
        if self._retention == UNBOUNDED:
            return 0
        horizon = now_epoch - self._retention
        stale = [key for key, row in self._rows.items() if row["record"]["position"] <= horizon]
        for key in stale:
            del self._rows[key]
        self._expired += len(stale)
        return len(stale)

    def events(self):
        """Retained event envelopes in strictly monotonic sequence order, detached from state."""
        return [deepcopy(row) for _, row in sorted(self._rows.items())]

    def export(self, *, reviewer):
        """Disclose retained envelopes only to the registered accountable reviewer.

        The gate is an accountability statement, not an authenticated authority or
        an enforced secret store; a refused disclosure is counted and returns no
        envelope, so retained evidence is not disclosed to an unregistered reader.
        """
        if type(reviewer) is not str or self._reviewer is None or reviewer != self._reviewer:
            self._refused += 1
            return "UNAUTHORIZED_DISCLOSURE", None
        return "OK", self.events()

    def reconcile(self):
        """Reconcile generated, retained, dropped, expired and refused event accounting.

        Every admitted event is either retained or expired, pressure latches with
        the first drop, the loss verdict follows the counters and every
        acknowledgment references an admitted sequence. A DIVERGENT verdict means
        the ledger accounting is inconsistent and the fixture must be re-run.
        """
        counts = {"recorded": self._recorded, "retained": len(self._rows),
                  "dropped": self._dropped, "expired": self._expired, "refused": self._refused}
        loss = self.report()["loss_report"]
        checks = [
            {"check": "generated_equals_retained_plus_expired",
             "status": "PASS" if counts["recorded"] == counts["retained"] + counts["expired"]
             else "FAIL"},
            {"check": "pressure_latched_with_drops",
             "status": "PASS" if self._pressure == (counts["dropped"] > 0) else "FAIL"},
            {"check": "loss_report_verdict_consistent",
             "status": "PASS" if loss["verdict"] == (
                 "INCOMPLETE" if (counts["dropped"] or counts["expired"] or self._pressure)
                 else "COMPLETE") else "FAIL"},
            {"check": "acknowledgments_within_admitted_sequences",
             "status": "PASS" if all(0 < seq < self._next for seq in self._acks) else "FAIL"},
        ]
        return {"schema": SCHEMA, "version": 1, "counts": counts, "checks": checks,
                "verdict": "RECONCILED" if all(item["status"] == "PASS" for item in checks)
                else "DIVERGENT", "acceptance": "NOT RUN"}

    def verify_events(self, rows):
        """Pin the schema tag and recompute every canonical digest, refusing a divergent row."""
        if not isinstance(rows, list):
            raise ValueError("security event inventory required")
        records = []
        for row in rows:
            if type(row) is not dict or set(row) != set(ENVELOPE_FIELDS):
                raise ValueError("invalid security event envelope")
            record = row["record"]
            if type(record) is not dict or set(record) != set(RECORD_FIELDS):
                raise ValueError("incomplete security event record")
            if sha256(_canonical(record).encode("utf-8")).hexdigest() != row["record_sha256"]:
                raise ValueError("security event record digest mismatch")
            if record["schema"] != SCHEMA or record["version"] != 1:
                raise ValueError("unsupported security event schema")
            records.append(deepcopy(record))
        return records

    def set_reviewer(self, identity):
        """Bind the one accountable reviewer name for subsequent incident responses."""
        if type(identity) is not str or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",
                                                     identity) is None:
            raise ValueError("invalid reviewer identity")
        self._reviewer = identity
        return identity

    def ack(self, sequence, action):
        """Record one response decision; without a reviewer no decision is attributable."""
        if type(sequence) is not int or not 0 < sequence <= MAX_VALUE:
            raise ValueError("invalid event sequence")
        if self._reviewer is None:
            self._refused += 1
            return "NO_AUTHORITY", None
        if type(action) is not str or action not in RESPONSE_ACTIONS:
            self._refused += 1
            return "UNKNOWN_ACTION", None
        if sequence in self._acks:
            return "CONFLICT", None
        if sequence not in self._rows:
            self._refused += 1
            return "EXPIRED" if sequence < self._next else "UNKNOWN_EVENT", None
        self._acks[sequence] = {"schema": SCHEMA, "sequence": sequence,
                                "reviewer": self._reviewer, "action": action}
        return "OK", sequence

    def report(self):
        acked = {key for key in self._acks if key in self._rows}
        return {"schema": SCHEMA, "version": 1, "scope": sorted(self._scope),
                "capacity": self._capacity, "retention": self._retention,
                "counts": {"recorded": self._recorded, "retained": len(self._rows),
                           "dropped": self._dropped, "expired": self._expired,
                           "refused": self._refused},
                "pressure": self._pressure,
                "loss_report": {"dropped": self._dropped, "expired": self._expired,
                                "pressure": self._pressure,
                                "verdict": "INCOMPLETE" if (self._dropped or self._expired
                                                            or self._pressure) else "COMPLETE"},
                "review": {"reviewer": self._reviewer, "acknowledged": len(self._acks),
                           "retained_unacknowledged": len(self._rows) - len(acked),
                           "acknowledgments": deepcopy(sorted(self._acks.values(),
                                                             key=lambda row: row["sequence"]))},
                "scope_approval": "NOT VERIFIED", "producer_authentication": "NOT VERIFIED",
                "reviewer_authentication": "NOT VERIFIED", "retention_enforcement": "NOT ASSESSED",
                "transport_protection": "NOT ASSESSED", "response_execution": "NOT ASSESSED",
                "critical_execution_impact": "NOT ASSESSED", "acceptance": "NOT RUN"}
