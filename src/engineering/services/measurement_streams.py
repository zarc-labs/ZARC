"""Typed measurement signal streams for virtual and recorded evidence.

Z-WP11 data services: an ingest point for a declared signal catalog plus an append-only,
sequence- and clock-ordered event stream, and a read path that keeps missing values explicit.
This is an engineering data service over offline datasets or the synthetic simulation. It is
not a physical target interface: any request that names a target operation is refused by
``measurement_evidence.require_not_physical`` before it touches data.

Requirement anchors (pinned, read from ``docs/traceability/reports/master-rtm.csv``):
ZARC-ADOPT-002 (typed sensor samples carrying units, calibration identity, timestamp and
quality), ZARC-CON-033 (versioned engineering records; each export declares schema, units,
unsupported fields and conformance scope). The event envelope, signal-definition and quality
vocabularies are the frontend's own, read at ZARC-Studio main ``b60e3241d`` from
``lab/measurement.mjs:10,25,33,38`` and ``core/contracts.mjs:1187``.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
import math

from .composition import validate_exact_fields
from .measurement_evidence import (EVIDENCE_CLASSES, bounded_text, envelope, evidence_class_for,
                                   identifier, require, require_not_physical, validate_provenance,
                                   validate_execution_identity, reject)

SIGNAL_TYPES = ("number", "integer", "boolean", "string")
# lab/measurement.mjs:10 — the frontend's closed quality set, carried verbatim.
QUALITY_STATES = ("valid", "invalid", "stale", "missing", "unavailable", "disconnected",
                  "unknown", "unverified")
EVENT_TYPES = ("signal", "diagnostic", "lifecycle")
OBSERVED_EVENT_KINDS = ("communication", "task", "service", "runtime")
DEFINITION_FIELDS = ("namespace", "schemaVersion", "localId", "sourceId", "clockDomain", "type",
                     "unit", "min", "max", "staleAfterMs")
# core/contracts.mjs:1188 — the event envelope the frontend admits.
EVENT_FIELDS = ("version", "identity", "sequence", "timestamp", "type", "payload")
SIGNAL_PAYLOAD_FIELDS = ("schema", "signalKey", "quality", "value")
EVENT_PAYLOAD_FIELDS = ("schema", "kind", "sourceId", "eventId", "quality", "sender", "receiver",
                        "channel", "label")
MAX_SIGNALS = 256
MAX_EVENTS = 10000
MAX_CLOCK_DOMAINS = 64
# lab/measurement.mjs:35 admits integers only up to Number.isSafeInteger. ZARC keeps the full
# integer in the stream and refuses at the crossing instead of narrowing it silently.
STUDIO_SAFE_INTEGER = (1 << 53) - 1


def signal_key(definition):
    """The frontend's identity projection, byte-for-byte (lab/measurement.mjs:32)."""
    return json.dumps([definition["namespace"], definition["schemaVersion"],
                       definition["localId"], definition["sourceId"],
                       definition["clockDomain"]], ensure_ascii=True, separators=(",", ":"))


def signal_definition(definition, *, storage_bits=None):
    """Validate one declared signal, keeping unit, declared range and storage width distinct.

    ``storage_bits`` is a ZARC-side fidelity declaration; it is deliberately not part of the
    frontend definition, and it never rewrites the declared range.
    """
    validate_exact_fields(definition, DEFINITION_FIELDS, source="signal definition")
    require(isinstance(definition["namespace"], str)
            and bounded_text(definition["namespace"], 96)
            and definition["namespace"].replace(".", "").replace("-", "").isalnum()
            and definition["namespace"][0].isalnum(),
                    "definition.namespace: invalid signal namespace; expected an"
                    " alphanumeric dotted name of at most 96 characters")
    require(type(definition["schemaVersion"]) is int and definition["schemaVersion"] > 0,
            "invalid signal schema version")
    for key in ("localId", "sourceId", "clockDomain"):
        require(identifier(definition[key]), "invalid signal identity field: " + key)
    require(definition["type"] in SIGNAL_TYPES, "unknown signal type: " + str(definition["type"]))
    require(bounded_text(definition["unit"], 100),
            "unit is required and is never inferred from spelling", constraint="units")
    numeric = definition["type"] in ("number", "integer")
    for key in ("min", "max"):
        bound = definition[key]
        require(bound is None or (numeric and type(bound) in (int, float) and math.isfinite(bound)),
                "declared range is not numeric: " + key)
    require(definition["min"] is None or definition["max"] is None
            or definition["min"] <= definition["max"],
                    "definition.min/max: inverted declared range; expected min not"
                    " greater than max when both are declared")
    require(definition["staleAfterMs"] is None
            or (type(definition["staleAfterMs"]) is int and definition["staleAfterMs"] >= 0),
            "definition.staleAfterMs: invalid freshness threshold; expected"
            " an integer of 0 or more when declared")
    if storage_bits is not None:
        require(definition["type"] in ("integer", "number")
                and type(storage_bits) is int and storage_bits in (8, 16, 32, 64),
                "storage width is declared only for numeric signals", constraint="precision")
    return {"definition": deepcopy(definition), "signal_key": signal_key(definition),
            "storage_bits": storage_bits}


def create_signal_catalog(entries):
    """Duplicate signal identities are refused, exactly as the frontend refuses them."""
    require(isinstance(entries, (list, tuple)) and 1 <= len(entries) <= MAX_SIGNALS,
            "catalog: invalid catalog size; expected 1 to MAX_SIGNALS entries")
    prepared = [signal_definition(entry["definition"], storage_bits=entry.get("storage_bits"))
                if isinstance(entry, dict) and "definition" in entry else
                signal_definition(entry) for entry in entries]
    keys = [row["signal_key"] for row in prepared]
    require(len(set(keys)) == len(keys), "duplicate signal identity in catalog")
    return prepared


class SignalStream:
    """Append-only typed stream over one declared catalog, with explicit loss accounting."""

    def __init__(self, identity, provenance, catalog, *, evidence_class, capacity=MAX_EVENTS,
                 operation="observe", basis=None):
        require_not_physical(operation)
        require(evidence_class in EVIDENCE_CLASSES,
                "a stream states where its evidence came from", constraint="evidence-class")
        # The class/basis binding is checked at construction, so a synthetic stream cannot be
        # created now and have its basis invented later at export time.
        axes, basis = evidence_class_for(identity, evidence_class, basis)
        self._identity = axes
        self._provenance = validate_provenance(provenance)
        self._evidence_class = evidence_class
        self._basis = basis
        self._catalog = create_signal_catalog(catalog)
        self._by_key = {row["signal_key"]: row for row in self._catalog}
        require(type(capacity) is int and 1 <= capacity <= MAX_EVENTS,
                "capacity: invalid retention capacity; expected an integer from 1"
                " to MAX_EVENTS")
        self._capacity = capacity
        self._events = []
        self._seen = 0
        self._dropped = 0
        self._dropped_signals = 0
        self._clocks = {}

    @property
    def evidence_class(self):
        return self._evidence_class

    def definition(self, key):
        row = self._by_key.get(key)
        if row is None:
            reject("unknown signal key", constraint="signal-catalog")
        return row

    def _admit_value(self, row, quality, value):
        definition = row["definition"]
        declared_type = definition["type"]
        if quality == "valid":
            requires_value = True
        elif quality == "unverified":
            requires_value = value is not None
        else:
            requires_value = None
        if requires_value is None:
            # Missing, stale, unavailable, disconnected, unknown, invalid: the absence is the
            # observation. It is never represented as zero, and never defaulted.
            # ``str`` because a refusal is never allowed to crash on the shape of the value it is
            # refusing: concatenating a non-string here raised TypeError instead of refusing.
            require(value is None, "quality " + str(quality) + " must carry an explicit null value; "
                    "absent data is not zero", constraint="quality-states")
            return None
        require(_matches(declared_type, value), "value does not match declared signal type "
                + declared_type + " for quality " + str(quality), constraint="typed-values")
        minimum, maximum = definition["min"], definition["max"]
        if declared_type in ("number", "integer"):
            require(minimum is None or value >= minimum, "value below the declared range")
            require(maximum is None or value <= maximum, "value above the declared range")
        return value

    def append_signal(self, *, signal_key_value, timestamp_clock_domain, timestamp_ms, quality,
                      value, expected_identity=None):
        """Record one observation. Integers stay integers; a float is never accepted for one."""
        # The quality set is closed (lab/measurement.mjs:10, carried verbatim in QUALITY_STATES), so
        # an undeclared state is refused here rather than reaching a recording that validate_recording
        # would reject (measurement_exchange.py:199) — the writer and the contract must not disagree.
        require(quality in QUALITY_STATES, "unknown quality state: " + str(quality)
                + "; the frontend admits " + ", ".join(QUALITY_STATES), constraint="quality-states")
        require(timestamp_clock_domain in {row["definition"]["clockDomain"]
                                           for row in self._catalog},
                "clock_domain: unknown clock domain; expected a domain one of the"
                " catalog's signals declares")
        require(type(timestamp_ms) is int and timestamp_ms >= 0,
                "timestamp is required as a non-negative integer in the declared clock domain")
        row = self.definition(signal_key_value)
        require(row["definition"]["clockDomain"] == timestamp_clock_domain,
                "signal clock domain mismatch", constraint="timestamps")
        admitted = self._admit_value(row, quality, value)
        self._advance_clock(timestamp_clock_domain, timestamp_ms)
        event = {"version": 1, "identity": deepcopy(self._identity), "sequence": self._seen,
                 "timestamp": {"clockDomain": timestamp_clock_domain, "timeMs": timestamp_ms},
                 "type": "signal",
                 "payload": {"schema": "zarc-studio.measurement/1",
                             "signalKey": signal_key_value, "quality": quality,
                             "value": admitted}}
        if expected_identity is not None:
            require(validate_execution_identity(expected_identity) == self._identity,
                    "expected_identity: execution session mismatch; expected this"
                    " stream's own execution identity", constraint="observation-identity")
        self._commit(event, is_signal=True)
        return deepcopy(event)

    def append_observed_event(self, *, kind, source_id, event_id, quality, label, sender=None,
                              receiver=None, channel=None, timestamp_clock_domain, timestamp_ms):
        require(kind in OBSERVED_EVENT_KINDS, "unsupported observed event kind")
        require(identifier(timestamp_clock_domain),
                "timestamp_clock_domain: invalid clock domain; expected an"
                " identifier of [A-Za-z0-9][A-Za-z0-9._:-], at most 96 characters")
        require(type(timestamp_ms) is int and timestamp_ms >= 0,
                "timestamp_ms: invalid event timestamp; expected an integer of 0"
                " or more")
        require(identifier(source_id) and identifier(event_id), "invalid event source or id")
        require(bounded_text(label), "event label is required descriptive text")
        for name, role in (("sender", sender), ("receiver", receiver), ("channel", channel)):
            require(role is None or identifier(role), "invalid communication identity: " + name)
        if kind == "communication":
            require(timestamp_clock_domain and all(x is not None for x in (sender, receiver,
                                                                          channel)),
                    "a communication event states sender, receiver and channel",
                    constraint="event-kind")
        else:
            require(sender is None and receiver is None and channel is None,
                    "only communication events carry route identities", constraint="event-kind")
        require(quality in QUALITY_STATES,
                "quality: unknown quality state; expected one of QUALITY_STATES")
        self._advance_clock(timestamp_clock_domain, timestamp_ms)
        event = {"version": 1, "identity": deepcopy(self._identity), "sequence": self._seen,
                 "timestamp": {"clockDomain": timestamp_clock_domain, "timeMs": timestamp_ms},
                 "type": "diagnostic",
                 "payload": {"schema": "zarc-studio.observed-event/1", "kind": kind,
                             "sourceId": source_id, "eventId": event_id, "quality": quality,
                             "sender": sender, "receiver": receiver, "channel": channel,
                             "label": label}}
        self._commit(event, is_signal=False)
        return deepcopy(event)

    def _advance_clock(self, clock_domain, timestamp_ms):
        if clock_domain not in self._clocks and len(self._clocks) >= MAX_CLOCK_DOMAINS:
            reject("too many clock domains", constraint="timestamps")
        previous = self._clocks.get(clock_domain)
        require(previous is None or timestamp_ms >= previous,
                "clock " + str(clock_domain) + " moved backwards", constraint="timestamps")
        self._clocks[clock_domain] = timestamp_ms

    def _commit(self, event, *, is_signal):
        self._seen += 1
        self._events.append(event)
        if len(self._events) > self._capacity:
            evicted = self._events.pop(0)
            self._dropped += 1
            if evicted["type"] == "signal":
                self._dropped_signals += 1

    def series(self, key, *, now_ms=None, quality_filter=None):
        """Retained points for one signal, with freshness derived, never rewritten."""
        row = self.definition(key)
        threshold = row["definition"]["staleAfterMs"]
        points = []
        for event in self._events:
            if event["type"] != "signal" or event["payload"]["signalKey"] != key:
                continue
            quality = event["payload"]["quality"]
            value = event["payload"]["value"]
            if threshold is not None and quality == "valid" and now_ms is not None:
                if now_ms - event["timestamp"]["timeMs"] >= threshold:
                    quality, value = "stale", None
            if quality_filter is not None and quality not in quality_filter:
                continue
            points.append({"sequence": event["sequence"],
                           "clock_domain": event["timestamp"]["clockDomain"],
                           "time_ms": event["timestamp"]["timeMs"], "quality": quality,
                           "value": value})
        return {"schema": "zarc.measurement-series/1", "signal_key": key,
                "definition": deepcopy(row["definition"]), "storage_bits": row["storage_bits"],
                "evidence_class": self._evidence_class, "basis": self._basis,
                "identity": deepcopy(self._identity), "provenance": deepcopy(self._provenance),
                "points": points, "retained_samples": len(points),
                "dropped_events": self._dropped, "dropped_signal_samples": self._dropped_signals,
                "freshness": ("NOT_EVALUATED" if now_ms is None or threshold is None else
                              "CALLER_DECLARED_NOW"),
                "acceptance": "NOT RUN"}

    def as_recording(self):
        """The frontend's recording shape, with the fidelity assertions kept in ZARC only.

        Refuses rather than narrows: an integer outside the frontend's safe-integer range cannot
        cross this boundary, so the view would be wrong instead of visibly incomplete.
        """
        for event in self._events:
            if event["type"] == "signal":
                value = event["payload"]["value"]
                require(not (isinstance(value, int) and not isinstance(value, bool)
                             and abs(value) > STUDIO_SAFE_INTEGER),
                        "integer sample exceeds the frontend safe-integer range; export would "
                        "silently narrow it", constraint="precision")
        if self._evidence_class == "live":
            require(self._identity["mode"] in ("native-host", "recorded"),
                    "live evidence requires a host or recorded execution mode",
                    constraint="evidence-class")
        return {"schema": "zarc-studio.measurement-recording/1",
                "identity": deepcopy(self._identity), "provenance": deepcopy(self._provenance),
                "catalog": [deepcopy(row["definition"]) for row in self._catalog],
                "capacity": self._capacity, "dropped": self._dropped,
                "droppedSignals": self._dropped_signals,
                "events": [deepcopy(event) for event in self._events]}

    def snapshot(self):
        """A provenance-bearing statement of the whole stream for a data-service response."""
        recording = self.as_recording()
        return envelope("measurement-stream", self._evidence_class, self._identity,
                        self._provenance, _payload_digest(recording), basis=self._basis,
                        count=len(self._events), truncated=self._dropped > 0)


def _matches(declared_type, value):
    if declared_type == "integer":
        return type(value) is int
    if declared_type == "number":
        return type(value) in (int, float) and math.isfinite(value)
    if declared_type == "boolean":
        return type(value) is bool
    return bounded_text(value, MAX_EVENTS)


def _payload_digest(value):
    from engineering.local_exchange.serialization import sha256_object
    return sha256_object(value)
