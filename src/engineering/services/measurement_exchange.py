"""Canonical exchange codecs for measurement data services: JSON and the frontend's CSV profile.

Supported formats are decided by measurement, not by the mandate's list. This module implements
the two that exist on both sides of the bridge:

* canonical JSON — the repository's own deterministic encoder (``local_exchange/serialization``);
* the measurement CSV profile defined by the frontend at
  ``Studio-parity-basis/lab/measurement.mjs:176-190``: a fixed eight-column header, a metadata
  row carrying the whole record minus events as JSON, one quoted cell per field with ``"`` doubled,
  a ``'`` prefix on any cell whose first non-space character is ``=``, ``+``, ``-`` or ``@``, a
  trailing newline, and an import that demands a byte-identical re-export.

MDF is deliberately absent. ZARC's only MDF path is the loss-declaring, optional-dependency
export candidate in ``local_exchange/studio_recording.py:318`` (pinned ``asammdf==8.8.35``), and
the frontend's own compatibility matrix marks legacy MDF ``NOT_SUPPORTED`` for both parse and
write (``lab/comm-compatibility.mjs:34``), with only a bounded MF4 *reader*
(``lab/de-mdf-reader.mjs``, schema ``zarc-studio.format-mdf4-ingest/1``). No ZARC-side MDF reader
or import exists, so no MDF round-trip can be claimed here.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json

from engineering.local_exchange.serialization import canonical_bytes, sha256_object
from .measurement_evidence import (MeasurementRejection, bounded_text, require, reject)
from .measurement_streams import MAX_EVENTS, QUALITY_STATES, signal_key

CSV_COLUMNS = ("row", "sequence", "clockDomain", "timeMs", "source", "quality", "value", "json")
MAX_CSV = 16000000
_FORMULA_PREFIX = ("=", "+", "-", "@")


def encode_json(record):
    """Deterministic canonical JSON; the digest is the record's identity, not its rendering."""
    raw = canonical_bytes(record)
    require(len(raw) <= MAX_CSV, "record exceeds the exchange limit", constraint="exchange-bound")
    return raw.decode("utf-8"), sha256_object(record)


def decode_json(text, *, expected_sha256=None):
    require(isinstance(text, str) and 0 < len(text) <= MAX_CSV, "invalid or oversized JSON input",
            constraint="exchange-bound")
    try:
        record = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise MeasurementRejection("the text argument is not decodable JSON: expected one JSON "
                                   "object, per the canonical exchange profile",
                                   constraint="exchange-encoding") from exc
    require(isinstance(record, dict), "expected a JSON object", constraint="exchange-encoding")
    if expected_sha256 is not None:
        require(sha256_object(record) == expected_sha256,
                "decoded record does not match the pinned fingerprint",
                constraint="digest-pin")
    return record


def _cell(value):
    """Quote every cell; neutralise a spreadsheet formula; double an inner quote.

    The guard follows the frontend exactly (``lab/measurement.mjs:177-178``): it applies only to
    *string* cells whose first non-space character is ``=``, ``+``, ``-`` or ``@``. A negative
    number is a number, so ``-5`` renders as ``"-5"`` and not ``"'-5"``. Values are rendered as
    their JSON scalar text, so an integer never passes through a float rendering.
    """
    if value is None:
        text = ""
    elif isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, int):
        text = str(value)
    elif isinstance(value, float):
        text = json.dumps(value)
    elif isinstance(value, str):
        text = "'" + value if value.lstrip().startswith(_FORMULA_PREFIX) else value
    else:
        reject("CSV cells carry scalar values only", constraint="csv-profile")
    return '"' + text.replace('"', '""') + '"'


def _row(values):
    return ",".join(_cell(value) for value in values)


def export_csv(record):
    """Serialize a frontend recording with the exact canonical profile the frontend expects."""
    require(isinstance(record, dict), "a recording is a JSON object", constraint="exchange-encoding")
    metadata = {key: value for key, value in record.items() if key != "events"}
    lines = [_row(CSV_COLUMNS),
             _row(("metadata", None, None, None, None, None, None,
                   json.dumps(metadata, ensure_ascii=True, separators=(",", ":"))))]
    for event in record.get("events", []):
        payload = event["payload"]
        signal = event["type"] == "signal"
        lines.append(_row((
            "event", event["sequence"], event["timestamp"]["clockDomain"],
            event["timestamp"]["timeMs"],
            payload["signalKey"] if signal else payload["sourceId"], payload["quality"],
            payload["value"] if signal else payload["label"],
            json.dumps(event, ensure_ascii=True, separators=(",", ":")))))
    text = "\n".join(lines) + "\n"
    require(len(text) <= MAX_CSV, "CSV exceeds exchange limit", constraint="exchange-bound")
    return text


def _parse_line(line):
    parts = []
    index = 0
    length = len(line)
    while index < length:
        require(line[index] == '"', "expected quoted CSV cell", constraint="csv-profile")
        index += 1
        cell = ""
        closed = False
        while index < length:
            char = line[index]
            index += 1
            if char != '"':
                cell += char
                continue
            if index < length and line[index] == '"':
                cell += '"'
                index += 1
                continue
            closed = True
            break
        require(closed,
                "csv.row: unterminated CSV cell; expected a closing quote before"
                " the row ends", constraint="csv-profile")
        require(index == length or (line[index] == "," and index + 1 < length),
                "csv.row: invalid CSV separator; expected a comma between cells,"
                " or the row end", constraint="csv-profile")
        index += 1
        parts.append(cell)
    require(len(parts) == len(CSV_COLUMNS), "invalid CSV column count", constraint="csv-profile")
    return parts


def import_csv(text):
    """Parse the canonical profile and refuse anything that is not exactly canonical."""
    require(isinstance(text, str) and 0 < len(text) <= MAX_CSV and text.endswith("\n"),
            "csv.text: invalid CSV; expected a non-empty string of at most"
            " MAX_CSV characters ending in a newline", constraint="csv-profile")
    lines = text[:-1].split("\n")
    require(2 <= len(lines) <= MAX_EVENTS + 2, "invalid CSV row count",
            constraint="csv-profile")
    rows = [_parse_line(line) for line in lines]
    require(tuple(rows[0]) == CSV_COLUMNS, "unexpected CSV header", constraint="csv-profile")
    require(rows[1][0] == "metadata", "missing canonical metadata row", constraint="csv-profile")
    metadata = json.loads(rows[1][7])
    events = [json.loads(row[7]) for row in rows[2:]]
    record = dict(metadata)
    record["events"] = events
    require(export_csv(record) == text, "noncanonical or inconsistent CSV",
            constraint="csv-profile")
    return record


def validate_recording(record):
    """The frontend's recording contract, restated from its source, not from our writer.

    Source: ``lab/measurement.mjs:56-70`` (validateRecording), ``:38-53`` (admit). Every rule here
    cites that file; none is derived from ``measurement_streams`` behaviour.
    """
    require(isinstance(record, dict), "a recording is an object", constraint="recording-contract")
    keys = tuple(sorted(record))
    require(set(keys) == {"schema", "identity", "provenance", "catalog", "capacity", "dropped",
                          "droppedSignals", "events"}, "unknown or missing recording keys",
            constraint="recording-contract")
    require(record["schema"] == "zarc-studio.measurement-recording/1",
            "record.schema: unsupported recording schema; expected"
            " zarc-studio.measurement-recording/1")
    require(type(record["dropped"]) is int and type(record["droppedSignals"]) is int
            and record["dropped"] >= 0 and 0 <= record["droppedSignals"] <= record["dropped"],
            "loss accounting must be monotonic: droppedSignals <= dropped",
            constraint="loss-accounting")
    events = record["events"]
    require(isinstance(events, list) and len(events) <= record["capacity"],
            "retained events exceed capacity", constraint="loss-accounting")
    require(len(events) == record["capacity"] or record["dropped"] == 0,
            "a partially retained stream must report its evictions", constraint="loss-accounting")
    by_key = {}
    for definition in record["catalog"]:
        by_key[signal_key(definition)] = definition
    seen = record["dropped"]
    clocks = {}
    for event in events:
        require(tuple(sorted(event)) == tuple(sorted(("version", "identity", "sequence",
                                                      "timestamp", "type", "payload"))),
                "unknown or missing event keys", constraint="recording-contract")
        require(event["version"] == 1 and event["identity"] == record["identity"],
                "event.identity: execution session mismatch; expected the"
                " recording's own execution identity", constraint="observation-identity")
        require(event["sequence"] == seen, "stream is not gap-free", constraint="sequence-ordering")
        seen += 1
        domain = event["timestamp"]["clockDomain"]
        stamp = event["timestamp"]["timeMs"]
        require(type(stamp) is int and stamp >= 0,
                "event.time_ms: invalid event timestamp; expected an integer of 0"
                " or more",
                constraint="timestamps")
        require(domain not in clocks or stamp >= clocks[domain],
                "event.time_ms: clock moved backwards; expected a timestamp at or"
                " after the previous one in that clock domain",
                constraint="timestamps")
        clocks[domain] = stamp
        payload = event["payload"]
        if event["type"] == "signal":
            require(tuple(sorted(payload)) == tuple(sorted(("schema", "signalKey", "quality",
                                                            "value"))),
                    "unknown or missing measurement payload keys", constraint="recording-contract")
            require(payload["schema"] == "zarc-studio.measurement/1",
                    "payload.schema: unsupported payload schema; expected"
                    " zarc-studio.measurement/1")
            require(payload["quality"] in QUALITY_STATES,
                    "payload.quality: unknown quality state; expected one of"
                    " QUALITY_STATES",
                    constraint="quality-states")
            definition = by_key.get(payload["signalKey"])
            require(definition is not None and definition["clockDomain"] == domain,
                    "unknown signal or clock domain mismatch", constraint="signal-catalog")
            if payload["quality"] not in ("valid", "unverified"):
                require(payload["value"] is None, "absent data must stay explicit",
                        constraint="quality-states")
        else:
            require(set(payload) == set(("schema", "kind", "sourceId", "eventId", "quality",
                                         "sender", "receiver", "channel", "label")),
                    "unknown or missing observed-event keys", constraint="recording-contract")
            require(payload["schema"] == "zarc-studio.observed-event/1",
                    "payload.schema: unsupported payload schema; expected"
                    " zarc-studio.observed-event/1")
            require(payload["kind"] in ("communication", "task", "service", "runtime"),
                    "unsupported observed event kind", constraint="event-kind")
            require(bounded_text(payload["label"]), "event label is required",
                    constraint="event-kind")
    return deepcopy(record)
