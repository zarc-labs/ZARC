"""Diagnosis record inspection and structured event histories for engineering data services.

Two things existed before this module and neither was an inspection surface:
``services/diagnostic_identity.py:12`` reconciles the seven diagnostic identity axes
(ZARC-SVC-008: source, epoch, monotonic timestamp, quality, schema version, allocated correlation
id, build/configuration identity) and ``simulation/diagnostic_events.py:232`` persists a digest-
pinned synthetic memory snapshot. There was no way for an engineering client to page through a
diagnostic event history, to bundle diagnosed results with their evidence classes stated, or to
check an offline snapshot against its pinned fingerprint.

Diagnostics here are **inspection and synthetic result reporting only**. Nothing in this module
addresses a target, clears a fault memory, downloads content or performs a security access: an
operation that would do so is refused with a message that names the scope boundary.

The evidence-class separation is structural, not advisory. A history entry and every bundled
section carry an explicit information class drawn from the frontend's closed set
(``Studio-parity-basis/diagnostics/session.mjs:19``), and a bundle must be labelled with the
strongest class actually present in its classed sections — the rule the frontend enforces at
``diagnostics/export.mjs:59-63``. A recorded section inside a synthetic bundle is refused; an
unbacked claim is refused.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
import json

from engineering.local_exchange.serialization import sha256_object
from engineering.services.diagnostic_identity import FIELDS as IDENTITY_FIELDS, SCHEMA as IDENTITY_SCHEMA
from engineering.services.diagnostic_identity import reconcile_records
from .composition import validate_exact_fields
from .deployment import valid_digest
from .measurement_evidence import (STUDIO_INFORMATION_CLASSES, admit, envelope, identifier,
                                   require, require_not_physical)

HISTORY_SCHEMA = "zarc-studio.diagnostic-history-entry/1"
HISTORY_PAGE_SCHEMA = "zarc-studio.diagnostic-history-page/1"
HISTORY_EXPORT_SCHEMA = "zarc-studio.diagnostic-history/1"
BUNDLE_SCHEMA = "zarc-studio.diagnostic-results/1"
EVENT_MEMORY_SCHEMA = "zarc.synthetic-diagnostic-memory/1"
# diagnostics/history.mjs:17
HISTORY_KINDS = ("fault-injected", "fault-detected", "fault-cleared", "recovery-verified",
                 "session-event", "dtc-event", "health-event", "custom")
# diagnostics/export.mjs:15
BUNDLE_SECTIONS = ("environment", "faultMemory", "health", "faultTreeEvaluation",
                   "recoveryVerification", "history", "sessionRequestLog")
SECTION_SCHEMAS = {"faultMemory": "zarc-studio.dtc-memory/1",
                   "health": "zarc-studio.ecu-health-report/1",
                   "faultTreeEvaluation": "zarc-studio.fault-tree-evaluation/1",
                   "recoveryVerification": "zarc-studio.recovery-verification/1",
                   "history": "zarc-studio.diagnostic-history/1"}
MAX_TIME = 0xffffffff
MAX_CAPACITY = 100000
MAX_ENTRIES = 100000
INFORMATION_RANK = {name: rank for rank, name in enumerate(STUDIO_INFORMATION_CLASSES)}
EVIDENCE_TO_INFORMATION = {"live": "MEASURED", "recorded": "RECORDED", "synthetic": "SIMULATED",
                           "unavailable": None}


def validate_history_entry(entry):
    """The frontend's entry contract, restated from its source (diagnostics/history.mjs:20-23)."""
    validate_exact_fields(entry, ("schema", "sequence", "timeMs", "kind", "informationClass",
                                  "payload"), source="diagnostic history entry")
    require(entry["schema"] == HISTORY_SCHEMA, "unsupported diagnostic history schema")
    require(type(entry["sequence"]) is int and entry["sequence"] >= 0,
            "entry.sequence: invalid entry sequence; expected an integer of 0"
            " or more")
    require(type(entry["timeMs"]) is int and 0 <= entry["timeMs"] <= MAX_TIME,
            "an explicit caller-declared clock time is required", constraint="timestamps")
    require(entry["kind"] in HISTORY_KINDS, "unknown history kind: " + str(entry["kind"]),
            constraint="event-kind")
    require(entry["informationClass"] in STUDIO_INFORMATION_CLASSES,
            "entry.informationClass: invalid information class; expected one"
            " of STUDIO_INFORMATION_CLASSES",
            constraint="evidence-class")
    require(isinstance(entry["payload"], dict), "history payload must be an object")
    return deepcopy(entry)


class DiagnosticHistory:
    """Append-only, inspectable event history; entries are never rewritten.

    ``sequence`` is the global append ordinal and survives capacity trimming, so a page never
    renumbers history. ``persist`` is an explicit sink the caller owns; nothing here writes to a
    device or claims durability.
    """

    def __init__(self, history_id, *, capacity=4096, evidence_class="synthetic"):
        require(identifier(history_id),
                "history_id: invalid history identifier; expected an identifier"
                " of [A-Za-z0-9][A-Za-z0-9._:-], at most 96 characters")
        require(type(capacity) is int and 1 <= capacity <= MAX_CAPACITY,
                "capacity: invalid history capacity; expected an integer from 1"
                " to MAX_CAPACITY")
        self._id = history_id
        self._capacity = capacity
        self._entries = []
        self._appended = 0
        self._clock = -1
        self._evidence_class = evidence_class
        admit(evidence_class, evidence_class)

    def append(self, *, time_ms, kind, information_class, payload, persist=None):
        require(type(time_ms) is int and 0 <= time_ms <= MAX_TIME,
                "time_ms: invalid history time; expected an integer from 0 to"
                " MAX_TIME",
                constraint="timestamps")
        require(time_ms >= self._clock, "history clock moved backwards", constraint="timestamps")
        require(information_class in STUDIO_INFORMATION_CLASSES,
                "information_class: invalid information class; expected one of"
                " STUDIO_INFORMATION_CLASSES",
                constraint="evidence-class")
        admitted = EVIDENCE_TO_INFORMATION.get(self._evidence_class)
        require(admitted is None or admitted == information_class or
                INFORMATION_RANK[information_class] <= INFORMATION_RANK[admitted],
                "a " + self._evidence_class + " history cannot carry " + information_class
                + " evidence", constraint="evidence-class")
        entry = {"schema": HISTORY_SCHEMA, "sequence": self._appended, "timeMs": time_ms,
                 "kind": kind, "informationClass": information_class, "payload": deepcopy(payload)}
        validate_history_entry(entry)
        self._clock = time_ms
        self._appended += 1
        self._entries.append(entry)
        if len(self._entries) > self._capacity:
            self._entries.pop(0)
        if persist is not None:
            persist(dict(entry))
        return deepcopy(entry)

    def page(self, offset=0, limit=1000):
        require(type(offset) is int and 0 <= offset <= len(self._entries),
                "offset: invalid page offset; expected an integer from 0 to the"
                " retained entry count")
        require(type(limit) is int and 1 <= limit <= 10000,
                "limit: invalid page limit; expected an integer from 1 to 10000")
        return {"schema": HISTORY_PAGE_SCHEMA, "historyId": self._id, "offset": offset,
                "totalEntries": len(self._entries),
                "entries": [deepcopy(row) for row in self._entries[offset:offset + limit]],
                "append_only": True, "evidence_class": self._evidence_class,
                "acceptance": "NOT RUN"}

    def export(self):
        return {"schema": HISTORY_EXPORT_SCHEMA, "historyId": self._id,
                "informationClasses": list(STUDIO_INFORMATION_CLASSES),
                "totalEntries": len(self._entries), "appendOnly": True,
                "entries": [deepcopy(row) for row in self._entries],
                "evidence_class": self._evidence_class,
                "interpretation": "Append-only virtual diagnostic history; persistence is "
                                  "delegated to the caller's sink",
                "physical_authority": False, "acceptance": "NOT RUN"}

    def strongest_class(self):
        require(bool(self._entries), "no classed evidence to summarise", constraint="evidence-class")
        return max((row["informationClass"] for row in self._entries),
                   key=lambda name: INFORMATION_RANK[name])


def inspect_records(records, allocation, *, expected_allocation_sha256, evidence_class,
                    operation="inspect"):
    """Read-only inspection over the existing seven-axis diagnostic identity reconciliation."""
    require_not_physical(operation)
    admit(evidence_class, evidence_class)
    require(evidence_class in ("synthetic", "recorded", "unavailable"),
            "live diagnostic evidence requires a target session, which is outside this mandate",
            constraint="scope-boundary")
    for record in records:
        require(isinstance(record, dict) and record.get("schema") == IDENTITY_SCHEMA,
                "inspection covers diagnostic identity records only",
                constraint="observation-identity")
    reconciled = reconcile_records(records, allocation,
                                   expected_allocation_sha256=expected_allocation_sha256)
    incomplete = [row["correlation_id"] for row in reconciled["correlations"]
                  if not row["complete"]]
    return {"schema": "zarc.diagnosis-inspection/1", "evidence_class": evidence_class,
            "identity_axes": list(IDENTITY_FIELDS),
            "allocation_sha256": reconciled["allocation_sha256"],
            "correlations": reconciled["correlations"], "incomplete_correlations": incomplete,
            "record_count": len(records),
            "monotonic_within_source_epoch": True,
            "distributed_time_order_verified": False,
            "distributed_time_order_reason": "reconcile_records states cross-clock ordering is not "
                                             "verified (diagnostic_identity.py:60); this service "
                                             "does not upgrade that claim",
            "protected_payload_disclosed": reconciled["protected_payload_disclosed"],
            "target_operation_performed": False, "acceptance": "NOT RUN"}


def inspect_event_memory(record, expected_sha256, *, evidence_class="synthetic"):
    """Verify an offline synthetic event-memory snapshot against its pinned digest.

    Independent of the generator: the digest is recomputed from the canonical JSON encoding of the
    record exactly as ``simulation/diagnostic_events.py:160-181`` defines it, and the inventory is
    re-derived here rather than trusted from the writer.
    """
    require_not_physical("import")
    admit(evidence_class, evidence_class)
    require(evidence_class == "synthetic",
            "an event-memory snapshot is generated by the synthetic fixture; "
            + evidence_class + " evidence cannot be inspected through this path",
            constraint="evidence-class")
    require(isinstance(expected_sha256, str) and len(expected_sha256) == 64,
            "invalid trusted history fingerprint", constraint="digest-pin")
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    require(digest == expected_sha256,
            "expected_sha256: snapshot digest mismatch; expected the sha256"
            " of the snapshot bytes this call returned", constraint="digest-pin")
    validate_exact_fields(record, ("schema", "policy_sha256", "fixture_time_ms", "history"),
                          source="event memory")
    require(record["schema"] == EVENT_MEMORY_SCHEMA, "unsupported event memory schema")
    require(valid_digest(record["policy_sha256"]),
            "record.policy_sha256: invalid policy identity; expected a"
            " lowercase 64-character hex digest",
            constraint="observation-identity")
    require(type(record["fixture_time_ms"]) is int and 0 <= record["fixture_time_ms"],
            "record.fixture_time_ms: invalid fixture time; expected an"
            " integer of 0 or more", constraint="timestamps")
    history = record["history"]
    require(isinstance(history, dict) and len(history) <= 32,
            "record.history: invalid history inventory; expected an object of"
            " at most 32 entries",
            constraint="exchange-bound")
    rows = []
    for code, entry in sorted(history.items()):
        require(identifier(code),
                "code: invalid event code; expected an identifier of"
                " [A-Za-z0-9][A-Za-z0-9._:-], at most 96 characters")
        validate_exact_fields(entry, ("stored", "occurrences", "freeze_frame"), source="history row")
        require(type(entry["stored"]) is bool and type(entry["occurrences"]) is int
                and 0 <= entry["occurrences"] <= 65535,
                        "history[code]: invalid history record; expected stored a bool"
                        " and occurrences an integer from 0 to 65535")
        frame = entry["freeze_frame"]
        if entry["stored"]:
            require(entry["occurrences"] > 0 and isinstance(frame, dict)
                    and set(frame) == {"fixture_time_ms", "measurement"}
                    and type(frame["fixture_time_ms"]) is int
                    and frame["fixture_time_ms"] <= record["fixture_time_ms"]
                    and (frame["measurement"] is None or type(frame["measurement"]) is int),
                    "invalid historical freeze frame", constraint="typed-values")
        else:
            require(frame is None, "a non-stored event declares no freeze frame",
                    constraint="quality-states")
        rows.append({"code": code, "stored": entry["stored"],
                     "occurrences": entry["occurrences"],
                     "freeze_frame": deepcopy(frame),
                     "measurement_explicit": frame is None or frame["measurement"] is not None})
    return {"schema": "zarc.diagnosis-event-memory/1", "evidence_class": evidence_class,
            "snapshot_sha256": digest, "policy_sha256": record["policy_sha256"],
            "fixture_time_ms": record["fixture_time_ms"], "events": rows,
            "event_count": len(rows), "stored_count": sum(1 for row in rows if row["stored"]),
            "persistence": "EXPLICIT_SNAPSHOT_ONLY",
            "acceptance": "NOT RUN"}


def bundle_results(environment_id, information_class, sections, *, history=None):
    """Assemble and check a diagnostic results bundle with the frontend's own strength rule."""
    require(identifier(environment_id),
            "environment_id: invalid environment identifier; expected an"
            " identifier of [A-Za-z0-9][A-Za-z0-9._:-], at most 96 characters")
    require(information_class in STUDIO_INFORMATION_CLASSES,
            "information_class: invalid information class; expected one of"
            " STUDIO_INFORMATION_CLASSES",
            constraint="evidence-class")
    require(isinstance(sections, dict) and set(sections) == set(BUNDLE_SECTIONS),
            "a diagnostic bundle carries exactly the declared sections",
            constraint="bundle-shape")
    classed = []
    for name in ("faultMemory", "health", "faultTreeEvaluation", "recoveryVerification"):
        section = sections[name]
        if section is None:
            continue
        require(isinstance(section, dict) and section.get("schema") == SECTION_SCHEMAS[name],
                "section " + name + " does not declare the expected schema",
                constraint="bundle-shape")
        require(section["informationClass"] in STUDIO_INFORMATION_CLASSES,
                "section " + name + " states no information class", constraint="evidence-class")
        classed.append(section["informationClass"])
    require(bool(classed), "diagnostic result bundle has no classed sections",
            constraint="evidence-class")
    strongest = max(classed, key=lambda name: INFORMATION_RANK[name])
    require(INFORMATION_RANK[strongest] == INFORMATION_RANK[information_class],
            "diagnostic result bundle information class does not match the section evidence: "
            "strongest section class is " + strongest + ", bundle declares " + information_class,
            constraint="evidence-class")
    if history is not None:
        require(sections["history"] is None or sections["history"] == history,
                "the history section and the supplied history disagree",
                constraint="bundle-shape")
    bundle = {"schema": BUNDLE_SCHEMA, "environmentId": environment_id,
              "informationClass": information_class,
              "sections": {name: deepcopy(sections[name]) for name in BUNDLE_SECTIONS},
              "provenance": {"note": "Virtual diagnostic environment export; every section keeps "
                                     "its own information class",
                             "classes": list(STUDIO_INFORMATION_CLASSES),
                             "strongest_section_class": strongest},
              "acceptance": "NOT RUN"}
    return {"bundle": bundle, "bundle_sha256": sha256_object(bundle),
            "strongest_section_class": strongest, "target_operation_performed": False,
            "class_upgraded": False}


def diagnosis_response(evidence_class, environment_id, sections, *, identity, provenance,
                       history=None, operation="inspect"):
    """One end-to-end data-service answer: evidence-bound, provenance-bearing, never promoted.

    The bundle's information class is derived from the sections themselves, never supplied by the
    caller, so a response cannot be labelled better than the evidence it carries.
    """
    require_not_physical(operation)
    admit(evidence_class, evidence_class)
    information = EVIDENCE_TO_INFORMATION[evidence_class]
    require(information is not None,
            "unavailable evidence carries no diagnosable sections; report the absence instead",
            constraint="evidence-class")
    bundled = bundle_results(environment_id, information, sections, history=history)
    payload = bundled["bundle"]
    record = envelope("diagnosis-bundle", evidence_class, identity, provenance,
                      bundled["bundle_sha256"], basis=information,
                      count=len(payload["sections"]), truncated=False)
    record["bundle_sha256"] = bundled["bundle_sha256"]
    record["strongest_section_class"] = bundled["strongest_section_class"]
    record["target_operation_performed"] = False
    return record


def information_class_for(evidence_class):
    """Project an evidence class onto the frontend's information class, or return null."""
    require(evidence_class in EVIDENCE_TO_INFORMATION,
            "unknown evidence class: " + str(evidence_class), constraint="evidence-class")
    return EVIDENCE_TO_INFORMATION[evidence_class]
