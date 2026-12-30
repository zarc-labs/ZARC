# SPDX-License-Identifier: Apache-2.0
"""ZARC Edition 6 Sparkplug B payload codec, topic grammar and birth/data/death session law.

Built directly on :mod:`engineering.simulation.oaif6_protobuf_wire`, the ZARC protobuf wire codec
written in this same lane: the payload is encoded and parsed as protobuf wire fields against Python
field tables, because there is no ``protoc`` here and this module vendors no ``.proto`` file. The field
numbers below are ZARC's own hand transcription of the Sparkplug B payload shape as it is publicly
described (the Tahu ``sparkplug_b`` family), written from that description rather than from a descriptor:
this repository holds no ``sparkplug_b.proto`` to diff them against, so a number here may differ from the
one a host implementation uses. That possibility is assumed, not excluded. The transcription is what
makes the bytes meaningful *inside ZARC*, and nothing more.

No transport. The MQTT packet layer is **not** implemented or imported here: another lane owns it and it
does not exist in this worktree. A topic is a ``str`` --
``spBv1.0/<group_id>/<msg_type>/<node_id>[/<device_id>]`` -- and :func:`encode_topic` /
:func:`parse_topic` are a pure string codec over that shape. Nothing opens a socket, and no QoS, retain
flag, session_present or will is modelled.

Honest boundary, stated plainly: this is ZARC speaking its own encoder and reading it back with its own
decoder. It has **not** been validated against a real MQTT broker, an Eclipse Tahu host, an IBM
Ignition/Sparkplug server or any other implementation. Nothing here may be read as "compatible with
Sparkplug B hosts". The ledger's tier law caps an in-process encode at SYNTHETIC_EXCHANGE, and the
semantics below (alias tables, ``seq``/``bd_seq`` continuity, birth-before-data) are exercised against a
ZARC-side state machine, not a counterparty.

Edition 6 keying: the tuple :func:`edition6_sparkplug_exchange` carries is resolved against the pinned
mapping register at call time -- :func:`register_mapping_row` reads
``engineering.integration.oaif.edition6_interop_ledger.catalogue_rows()`` and refuses
``MAPPING_ROW_ABSENT`` when the catalogue declares no row for it. No tuple table is kept here and a row
handed in by a caller is no longer accepted as authority for itself.
"""
from __future__ import annotations

import re

from engineering.simulation.oaif6_protobuf_wire import (
    DecodedMessage, encode_message, decode_message, require, WireRefusal, schema_from_table,
)

#: The one namespace prefix this grammar accepts.
TOPIC_ROOT = "spBv1.0"
#: Node-scoped message types carry four topic parts; device-scoped types carry five.
NODE_MESSAGE_TYPES = ("NBIRTH", "NDEATH", "NDATA", "NCMD")
DEVICE_MESSAGE_TYPES = ("DBIRTH", "DDEATH", "DDATA", "DCMD")
MESSAGE_TYPES = NODE_MESSAGE_TYPES + DEVICE_MESSAGE_TYPES
#: Every topic part is one MQTT path segment: no separator, no wildcard, no whitespace, bounded.
SAFE_SEGMENT = re.compile(r"[^/+#\s][^/+#\s]{0,255}")
#: ``seq`` and ``bd_seq`` are one octet in the Sparkplug B session law, so they wrap at 256.
SEQ_MODULUS = 256
#: The metric name that carries the birth datum across a birth/death pair.
BDSEQ_METRIC = "bdSeq"
MAX_METRICS = 4096

#: Payload datatype name -> wire code: ZARC's hand transcription over the carriers the metric oneof
#: offers. The codes are the ones this module itself writes and reads back; no published descriptor was
#: consulted, so a foreign host is free to number them differently. ``ByteArray`` is the byte-array
#: carrier named in the brief and ``Image`` shares its slot, which is why both are spelled out.
DATATYPE_CODES = {
    "Unknown": 0, "Int8": 1, "Int16": 2, "Int32": 3, "Int64": 4, "UInt8": 5, "UInt16": 6, "UInt32": 7,
    "UInt64": 8, "Float": 9, "Double": 10, "Boolean": 11, "String": 12, "DateTime": 13, "Text": 14,
    "Image": 15, "Template": 16, "DataSet": 17, "PropertyValue": 18, "ByteArray": 19,
}
CODE_TO_DATATYPE = {code: name for name, code in DATATYPE_CODES.items()}
#: datatype -> (value slot, scalar kind, integer width or None, signed or None).
#: The integer slots are unsigned on the wire, so a signed datatype travels as two's complement.
DATATYPE_SLOTS = {
    "Int8": ("int_value", "uint32", 8, True), "Int16": ("int_value", "uint32", 16, True),
    "Int32": ("int_value", "uint32", 32, True), "UInt8": ("int_value", "uint32", 8, False),
    "UInt16": ("int_value", "uint32", 16, False), "UInt32": ("int_value", "uint32", 32, False),
    "Int64": ("long_value", "uint64", 64, True), "DateTime": ("long_value", "uint64", 64, True),
    "UInt64": ("long_value", "uint64", 64, False), "Float": ("float_value", "float", None, None),
    "Double": ("double_value", "double", None, None), "Boolean": ("boolean_value", "bool", None, None),
    "String": ("string_value", "string", None, None), "Text": ("string_value", "string", None, None),
    "ByteArray": ("bytes_value", "bytes", None, None), "Image": ("bytes_value", "bytes", None, None),
    "DataSet": ("dataset_value", "message", None, None),
    "PropertyValue": ("property_value", "message", None, None),
}
#: The Edition 6 datatype spellings the ledger uses, mapped onto a payload datatype and its carrier.
LEDGER_DATATYPES = {"uint8": ("UInt8", "int_value"), "uint16": ("UInt16", "int_value"),
                    "uint32": ("UInt32", "int_value"), "uint64": ("UInt64", "long_value"),
                    "int32": ("Int32", "int_value"), "int64": ("Int64", "long_value"),
                    "bool": ("Boolean", "boolean_value"), "float": ("Float", "float_value"),
                    "float32": ("Float", "float_value"), "double": ("Double", "double_value"),
                    "string": ("String", "string_value")}


def carrier_declared(datatype, slot, kind):
    """True when the Metric field table declares ``slot`` as a ``kind`` field, for ``datatype``'s sake.

    Wave C added this because two guards that read as carrier laws were not laws about input at all. The
    encode-side one compared a datatype against :data:`SLOT_DATATYPES`, which is the inverse grouping of
    :data:`DATATYPE_SLOTS` built from that same table at import: no edit of either table can make it
    false. The real drift is between the two tables someone edits apart -- :data:`DATATYPE_SLOTS`, the
    ledger's :data:`LEDGER_DATATYPES`, and ``METRIC_SCHEMA`` above -- so the drift assertions compare a
    declared carrier against the field table that has to carry it. They refuse under their own token,
    :data:`CARRIER_TABLE_DRIFT`, which keeps ``METRIC_ONEOF_DATATYPE`` saying the one thing an input can
    reach: this metric names a datatype and a carrier that contradict each other.
    """
    declared = DATATYPE_SLOTS.get(datatype)
    if declared is None or declared[0] != slot or declared[1] != kind:
        return False
    field = {item.name: item for item in METRIC_SCHEMA.fields}.get(slot)
    return field is not None and field.kind == kind


#: The refusal a table drift raises: the tables disagree with each other, not the input with the tables.
CARRIER_TABLE_DRIFT = "CARRIER_TABLE_DRIFT"


def decode_topic(topic):
    """The paired decoder of :func:`encode_topic`, so the topic grammar reads as a codec.

    Same contract as :func:`parse_topic`, which is the implementation: a ``str`` in, a parts dict out.
    """
    return parse_topic(topic)


# --------------------------------------------------------------------------- payload schemas

#: ``DataSetValue`` nests nothing, so the row schema closes without self-reference.
DATASET_VALUE_SCHEMA = schema_from_table("DataSetValue", [
    ("int_value", 1, "uint32"), ("long_value", 2, "uint64"), ("float_value", 3, "float"),
    ("double_value", 4, "double"), ("boolean_value", 5, "bool"), ("string_value", 6, "string"),
    ("bytes_value", 7, "bytes"),
])
DATA_SET_SCHEMA = schema_from_table("DataSet", [
    ("num_of_columns", 1, "uint32"),
    ("columns", 2, "string", {"repeated": True}),
    ("types", 3, "uint32", {"repeated": True}),
    ("rows", 4, "message", {"repeated": True, "message": DATASET_VALUE_SCHEMA}),
])
PROPERTY_VALUE_SCHEMA = schema_from_table("PropertyValue", [
    ("key", 1, "string"), ("datatype", 2, "uint32"), ("is_null", 3, "bool"), ("int_value", 4, "uint32"),
    ("long_value", 5, "uint64"), ("float_value", 6, "float"), ("double_value", 7, "double"),
    ("boolean_value", 8, "bool"), ("string_value", 9, "string"),
])
METRIC_SCHEMA = schema_from_table("Metric", [
    ("name", 1, "string"), ("alias", 2, "uint64"), ("timestamp", 3, "uint64"), ("datatype", 4, "uint32"),
    ("is_null", 7, "bool"), ("int_value", 9, "uint32"), ("long_value", 10, "uint64"),
    ("float_value", 11, "float"), ("double_value", 12, "double"), ("boolean_value", 13, "bool"),
    ("string_value", 14, "string"), ("bytes_value", 15, "bytes"),
    ("dataset_value", 16, "message", {"message": DATA_SET_SCHEMA}),
    ("property_value", 17, "message", {"message": PROPERTY_VALUE_SCHEMA}),
])
PAYLOAD_SCHEMA = schema_from_table("Payload", [
    ("metrics", 4, "message", {"repeated": True, "message": METRIC_SCHEMA}),
    ("timestamp", 5, "uint64"), ("seq", 6, "uint64"), ("uuid", 7, "string"),
])
#: Which datatypes legitimately own each value slot, built from the table above so they cannot drift.
SLOT_DATATYPES = {}
for _name, (_slot, _kind, _width, _signed) in DATATYPE_SLOTS.items():
    SLOT_DATATYPES.setdefault(_slot, []).append(_name)
#: Nested metric carriers reach the payload as a repeated message, so slots map to sub-schemas.
NESTED_SLOTS = {"dataset_value": "DataSet", "property_value": "PropertyValue"}


# --------------------------------------------------------------------------- topic grammar


def check_segment(label, value):
    require(value != "" and SAFE_SEGMENT.fullmatch(value) is not None, "TOPIC_SEGMENT_UNSAFE",
            f"{label} {value!r} is not a single safe MQTT path segment",
            "a 1..256 character segment with no '/', no wildcard and no whitespace")


def encode_topic(group_id, message_type, node_id, device_id=None):
    """The ``spBv1.0`` topic as a plain string. No MQTT packet and no transport object is built."""
    parts = (TOPIC_ROOT, group_id, message_type, node_id) if device_id is None \
        else (TOPIC_ROOT, group_id, message_type, node_id, device_id)
    for part in parts:
        require(type(part) is str, "TOPIC_TYPE", f"a topic part of type {type(part).__name__}",
                "str parts: this codec spells a topic, it does not own an MQTT client")
    check_segment("group_id", group_id)
    require(message_type in MESSAGE_TYPES, "TOPIC_MESSAGE_TYPE_UNKNOWN",
            f"message type {message_type!r}: the grammar knows {list(MESSAGE_TYPES)}",
            "one of the birth/data/death and command types. 'NDATH' and 'DDATH' are misspellings of "
            "NDEATH and DDEATH and are not accepted")
    check_segment("node_id", node_id)
    require((message_type in NODE_MESSAGE_TYPES) == (device_id is None), "TOPIC_SHAPE",
            f"{message_type} with device_id {device_id!r}",
            "four parts for a node-scoped type and five for a device-scoped type")
    if device_id is not None:
        check_segment("device_id", device_id)
    return "/".join(parts)


def parse_topic(topic):
    """``str`` -> ``{"group_id", "message_type", "node_id", "device_id"}``, refusing on any drift."""
    require(type(topic) is str, "TOPIC_TYPE", f"topic is {type(topic).__name__}", "a str topic")
    parts = topic.split("/")
    require(len(parts) in (4, 5), "TOPIC_SHAPE", f"topic {topic!r} has {len(parts)} parts",
            "four parts for a node-scoped message and five for a device-scoped one")
    require(parts[0] == TOPIC_ROOT, "TOPIC_ROOT_MISMATCH",
            f"topic {topic!r} opens with {parts[0]!r}", f"the {TOPIC_ROOT!r} namespace prefix")
    check_segment("group_id", parts[1])
    require(parts[2] in MESSAGE_TYPES, "TOPIC_MESSAGE_TYPE_UNKNOWN",
            f"topic {topic!r} names message type {parts[2]!r}", f"one of {list(MESSAGE_TYPES)}")
    check_segment("node_id", parts[3])
    device_id = None
    if len(parts) == 5:
        check_segment("device_id", parts[4])
        device_id = parts[4]
    require((parts[2] in NODE_MESSAGE_TYPES) == (device_id is None), "TOPIC_SHAPE",
            f"topic {topic!r}: {parts[2]} carries device_id {device_id!r}",
            "a node-scoped type without a device and a device-scoped type with one")
    return {"group_id": parts[1], "message_type": parts[2], "node_id": parts[3], "device_id": device_id}


# --------------------------------------------------------------------------- metric values


def metric_value_encode(datatype, value):
    """``(slot, kind, wire_value)`` for one metric value of the declared datatype."""
    require(datatype in DATATYPE_CODES, "METRIC_DATATYPE_UNKNOWN", f"datatype {datatype!r}",
            f"one of {sorted(DATATYPE_CODES)}")
    require(datatype in DATATYPE_SLOTS, "METRIC_DATATYPE_UNSUPPORTED",
            f"datatype {datatype!r} has no value slot in this ZARC profile",
            "one of the Int/Long/Float/Double/Boolean/String/ByteArray/DataSet/PropertyValue carriers")
    slot, kind, width, signed = DATATYPE_SLOTS[datatype]
    if width is None:
        return slot, kind, value
    require(type(value) is int, "METRIC_VALUE_TYPE",
            f"{datatype} metric value is {type(value).__name__}", "an exact int for an integer datatype")
    if signed:
        limit = 1 << (width - 1)
        require(-limit <= value < limit, "METRIC_VALUE_RANGE",
                f"{datatype} value {value} is outside {-limit}..{limit - 1}",
                "a value inside the signed width")
        return slot, kind, value & ((1 << (32 if width <= 32 else 64)) - 1)
    require(0 <= value < (1 << width), "METRIC_VALUE_RANGE",
            f"{datatype} value {value} is outside 0..{(1 << width) - 1}",
            "a value inside the unsigned width")
    return slot, kind, value


def metric_value_decode(datatype, slot, raw):
    """Inverse of :func:`metric_value_encode`, reading the width back out of the declared datatype."""
    if slot not in ("int_value", "long_value") or datatype not in DATATYPE_SLOTS:
        return raw
    width, signed = DATATYPE_SLOTS[datatype][2], DATATYPE_SLOTS[datatype][3]
    if not signed:
        return raw
    # Int8 and Int16 travel inside the uint32 carrier, so the sign is restored from 32 bits, not from
    # the declared width: that is what the unsigned slot on the wire forces.
    bits = width if width > 32 else 32
    limit = 1 << bits
    return raw - limit if raw >= (limit >> 1) else raw


def nested_metric_body(datatype, value):
    """The field-table body for a DataSet or PropertyValue metric value."""
    if datatype == "PropertyValue":
        require(type(value) is dict and set(value) <= {"key", "datatype", "is_null", "value"},
                "PROPERTY_VALUE_KEYS",
                f"property value keys {sorted(value) if type(value) is dict else type(value).__name__}",
                "a dict of key, datatype, is_null and value")
        body = {}
        for key in ("key", "is_null"):
            if key in value:
                body[key] = bool(value[key]) if key == "is_null" else value[key]
        if "datatype" in value:
            require(value["datatype"] in DATATYPE_SLOTS, "PROPERTY_DATATYPE_UNSUPPORTED",
                    f"property datatype {value['datatype']!r}", "a datatype with a scalar carrier")
            slot = DATATYPE_SLOTS[value["datatype"]][0]
            require(slot in ("int_value", "long_value", "float_value", "double_value", "boolean_value",
                             "string_value"), "PROPERTY_DATATYPE_UNSUPPORTED",
                    f"property datatype {value['datatype']!r} uses slot {slot!r}",
                    "a scalar property carrier: Int, Long, Float, Double, Boolean or String")
            body["datatype"] = DATATYPE_CODES[value["datatype"]]
            if "value" in value and not value.get("is_null", False):
                # PropertyValue's own slot numbering differs from Metric's.
                shifted = {"int_value": "int_value", "long_value": "long_value",
                           "float_value": "float_value", "double_value": "double_value",
                           "boolean_value": "boolean_value", "string_value": "string_value"}
                body[shifted[slot]] = metric_value_encode(value["datatype"], value["value"])[2]
        return body
    require(datatype == "DataSet", "METRIC_DATATYPE_UNSUPPORTED", f"nested datatype {datatype!r}",
            "DataSet or PropertyValue")
    require(type(value) is dict and {"columns", "types", "rows"} <= set(value), "DATASET_KEYS",
            f"data set keys {sorted(value) if type(value) is dict else type(value).__name__}",
            "a dict naming columns, types and rows")
    require(len(value["columns"]) == len(value["types"]), "DATASET_SHAPE",
            f"{len(value['columns'])} columns against {len(value['types'])} types",
            "one declared type per column")
    require(value["columns"], "DATASET_SHAPE", "a data set with no columns", "at least one column")
    columns, types = list(value["columns"]), list(value["types"])
    unnamed = [name for name in types if name not in DATATYPE_CODES]
    require(not unnamed, "METRIC_DATATYPE_UNKNOWN",
            f"data set column types {unnamed} are codes this grammar does not define",
            f"one of {sorted(DATATYPE_CODES)}")
    body = {"num_of_columns": len(columns), "columns": columns,
            "types": [DATATYPE_CODES[name] for name in types],
            "rows": [nested_row_body(row, columns, types) for row in value["rows"]]}
    return body


def nested_row_body(row, columns, types):
    """One DataSet row: a mapping of column name to value, flattened into a DataSetValue body."""
    declared = dict(zip(columns, types))
    require(type(row) is dict and row and set(row) <= set(columns), "DATASET_ROW_KEYS",
            f"row keys {sorted(row) if type(row) is dict else type(row).__name__} against columns "
            f"{columns}", "a non-empty dict naming declared columns only")
    body = {}
    for column, value in row.items():
        datatype = declared[column]
        slot, kind, encoded = metric_value_encode(datatype, value)
        require(slot in DATASET_VALUE_SLOTS, "DATASET_ROW_UNSUPPORTED",
                f"column {column!r} of datatype {datatype!r} has no DataSetValue carrier",
                "a scalar column datatype: Int, Long, Float, Double, Boolean, String, ByteArray or "
                "Image, which shares the ByteArray carrier")
        body[slot] = encoded
    return body


def metric_body(metric):
    """Validate one metric dict and return the field-table body the payload schema expects."""
    require(type(metric) is dict, "METRIC_TYPE", f"metric is {type(metric).__name__}", "a dict")
    allowed = {"name", "alias", "timestamp", "datatype", "is_null", "value"}
    extra = sorted(set(metric) - allowed)
    require(not extra, "METRIC_KEYS", f"metric keys {extra}", f"only {sorted(allowed)}")
    require("name" in metric or "alias" in metric, "METRIC_IDENTITY",
            "a metric with neither name nor alias", "a name, an alias, or both")
    body = {}
    for key in ("name", "alias", "timestamp"):
        if key not in metric:
            continue
        value = metric[key]
        if key == "name":
            require(type(value) is str and value != "", "METRIC_NAME_TYPE",
                    f"metric name is {type(value).__name__}", "a non-empty str")
        else:
            require(type(value) is int and 0 <= value < (1 << 64), "METRIC_FIELD_RANGE",
                    f"{key} {value!r} is not an unsigned 64-bit integer", "an int in 0..2**64-1")
        body[key] = value
    datatype = metric.get("datatype")
    if datatype is not None:
        require(datatype in DATATYPE_CODES, "METRIC_DATATYPE_UNKNOWN", f"datatype {datatype!r}",
                f"one of {sorted(DATATYPE_CODES)}")
        body["datatype"] = DATATYPE_CODES[datatype]
    if "is_null" in metric:
        require(type(metric["is_null"]) is bool, "METRIC_ISNULL_TYPE",
                f"is_null is {type(metric['is_null']).__name__}", "a bool")
        body["is_null"] = metric["is_null"]
    if "value" in metric:
        require(datatype is not None, "METRIC_DATATYPE_MISSING",
                "a valued metric with no datatype", "a datatype naming the value's carrier")
        if metric.get("is_null") is True:
            require(metric["value"] is None, "METRIC_ISNULL_VALUE_CONFLICT",
                    f"is_null=True alongside value {metric['value']!r}",
                    "no value on a null metric: is_null and a payload are two different statements")
            return body
        slot, kind, encoded = metric_value_encode(datatype, metric["value"])
        require(carrier_declared(datatype, slot, kind), "CARRIER_TABLE_DRIFT",
                f"datatype {datatype!r} reaches slot {slot!r} as kind {kind!r}, which this module's "
                f"carrier and Metric field tables do not both declare",
                "a datatype whose carrier slot exists in METRIC_SCHEMA with the kind the table names")
        body[slot] = nested_metric_body(datatype, metric["value"]) if kind == "message" else encoded
    return body


def encode_metric(metric):
    """One metric dict -> its own protobuf wire bytes (the payload encoder does the framing)."""
    return encode_message(METRIC_SCHEMA, metric_body(metric))


def decode_metric(parsed):
    """Wire bytes or a nested decode result -> a metric dict with the datatype name and value."""
    if type(parsed) is bytes:
        parsed = decode_message(METRIC_SCHEMA, parsed)
    require(isinstance(parsed, DecodedMessage), "METRIC_TYPE",
            f"decode_metric got {type(parsed).__name__}", "bytes or a DecodedMessage")
    values = parsed.values
    metric = {}
    for key in ("name", "alias", "timestamp"):
        if key in values:
            metric[key] = values[key]
    code = values.get("datatype")
    datatype = None
    if code is not None:
        require(code in CODE_TO_DATATYPE, "METRIC_DATATYPE_UNKNOWN", f"payload datatype code {code!r}",
                "a code this grammar defines")
        datatype = CODE_TO_DATATYPE[code]
        metric["datatype"] = datatype
    if "is_null" in values:
        metric["is_null"] = values["is_null"]
    present = [slot for slot in SLOT_DATATYPES if slot in values]
    require(len(present) <= 1, "METRIC_ONEOF_MULTIPLE",
            f"a metric carrying several value slots {present}", "at most one carrier in the value oneof")
    if present:
        slot = present[0]
        require(datatype is not None, "METRIC_DATATYPE_MISSING",
                f"a metric carrying {slot!r} with no datatype field", "a datatype naming the carrier")
        require(datatype in SLOT_DATATYPES[slot], "METRIC_ONEOF_DATATYPE",
                f"datatype {datatype!r} cannot own the observed slot {slot!r}",
                "the carrier the datatype declares")
        observed = values[slot]
        if slot in NESTED_SLOTS:
            metric["value"] = nested_metric_decode(datatype, observed)
        else:
            metric["value"] = metric_value_decode(datatype, slot, observed)
    metric["unknown_fields"] = len(parsed.unknown)
    return metric


#: The value slots ``DataSetValue`` declares, so a row cannot smuggle in a nested carrier.
DATASET_VALUE_SLOTS = frozenset({"int_value", "long_value", "float_value", "double_value",
                                 "boolean_value", "string_value", "bytes_value"})


def nested_metric_decode(datatype, parsed):
    """Turn a nested DataSet/PropertyValue decode result back into the ZARC-side dict."""
    require(isinstance(parsed, DecodedMessage), "METRIC_TYPE",
            f"nested value is {type(parsed).__name__}", "a decoded nested message")
    values = parsed.values
    if datatype == "PropertyValue":
        result = {"datatype": CODE_TO_DATATYPE.get(values.get("datatype", 0), "Unknown")}
        for key in ("key", "is_null"):
            if key in values:
                result[key] = values[key]
        for slot in ("int_value", "long_value", "float_value", "double_value", "boolean_value",
                     "string_value"):
            if slot in values:
                result["value"] = metric_value_decode(result["datatype"], slot, values[slot])
                break
        return result
    columns = list(values.get("columns", ()))
    types = [CODE_TO_DATATYPE.get(code, "Unknown") for code in values.get("types", ())]
    require(len(columns) == len(types), "DATASET_SHAPE",
            f"a decoded data set with {len(columns)} columns and {len(types)} types",
            "one declared type per column")
    require(values.get("num_of_columns") == len(columns), "DATASET_SHAPE",
            f"num_of_columns {values.get('num_of_columns')} against {len(columns)} column names",
            "a header that agrees with its own column list")
    rows = []
    for entry in values.get("rows", ()):
        require(isinstance(entry, DecodedMessage), "DATASET_ROW_KEYS",
                f"a decoded row of type {type(entry).__name__}", "a decoded DataSetValue")
        row = {}
        for index, column in enumerate(columns):
            slot = DATATYPE_SLOTS[types[index]][0]
            if slot in entry.values:
                row[column] = metric_value_decode(types[index], slot, entry.values[slot])
        rows.append(row)
    return {"columns": columns, "types": types, "rows": rows}


def encode_payload(payload):
    """``{"timestamp", "seq", "uuid", "metrics": [...]}`` -> protobuf wire bytes for ``Payload``."""
    require(type(payload) is dict, "PAYLOAD_TYPE", f"payload is {type(payload).__name__}", "a dict")
    extra = sorted(set(payload) - {"timestamp", "seq", "uuid", "metrics"})
    require(not extra, "PAYLOAD_KEYS", f"payload keys {extra}", "only timestamp, seq, uuid and metrics")
    body = {}
    for key in ("timestamp", "seq"):
        if key in payload:
            value = payload[key]
            require(type(value) is int and 0 <= value < (1 << 64), "PAYLOAD_FIELD_RANGE",
                    f"{key} {value!r} is not an unsigned 64-bit integer", "an int in 0..2**64-1")
            body[key] = value
    if "uuid" in payload:
        require(type(payload["uuid"]) is str, "PAYLOAD_KEYS", "uuid is not a str", "a str uuid")
        body["uuid"] = payload["uuid"]
    metrics = payload.get("metrics", [])
    require(type(metrics) in (tuple, list) and len(metrics) <= MAX_METRICS, "PAYLOAD_METRICS",
            f"metrics is {type(metrics).__name__} with "
            f"{len(metrics) if type(metrics) in (tuple, list) else 0} entries",
            f"a sequence of at most {MAX_METRICS} metrics")
    if metrics:
        body["metrics"] = [metric_body(entry) for entry in metrics]
    return encode_message(PAYLOAD_SCHEMA, body)


def decode_payload(raw):
    """Wire bytes -> the payload dict, with every metric's bytes decoded rather than kept opaque."""
    require(type(raw) is bytes, "INPUT_TYPE", f"payload bytes are {type(raw).__name__}", "bytes")
    parsed = decode_message(PAYLOAD_SCHEMA, raw)
    result = {"metrics": []}
    for key in ("timestamp", "seq", "uuid"):
        if key in parsed.values:
            result[key] = parsed.values[key]
    for entry in parsed.values.get("metrics", ()):
        result["metrics"].append(decode_metric(entry))
    result["unknown_fields"] = len(parsed.unknown)
    return result


# --------------------------------------------------------------------------- session law


class SparkplugSession:
    """Birth-before-data, alias scoping and the ``seq``/``bd_seq`` continuity law.

    The state is explicit: ``aliases`` maps ``(group_id, node_id, device_id)`` to the alias-to-name
    table that scope's birth declared, ``devices`` lists the device scopes with an open birth,
    ``next_seq`` is the sequence the node's next payload must carry and ``bd_seq`` is the birth datum
    the last node birth announced. A gap in ``seq`` refuses rather than resyncing, because accepting a
    gap is how a stale metric silently becomes current.
    """

    def __init__(self):
        self.born = False
        self.bd_seq = None
        self.next_seq = 0
        self.last_seq = None
        self.devices = set()
        self.aliases = {}
        self.alias_owners = {}
        self.accepted = []

    def note_publish(self, topic, payload_bytes):
        """Apply one publish to the session state, refusing anything the law does not allow."""
        parts = parse_topic(topic)
        message_type = parts["message_type"]
        payload = decode_payload(payload_bytes)
        key = (parts["group_id"], parts["node_id"], parts["device_id"])
        if message_type == "NBIRTH":
            return self._note_node_birth(parts, payload)
        require(self.born, "BIRTH_REQUIRED",
                f"{message_type} on {topic!r} before any node birth",
                "an NBIRTH first: nothing is published into a session nobody announced")
        if message_type == "NDEATH":
            return self._note_node_death(parts, payload)
        if message_type in ("NDATA", "NCMD"):
            return self._note_data(parts, payload, "node")
        if message_type == "DBIRTH":
            return self._note_device_birth(key, parts, payload)
        require(key in self.devices, "BIRTH_REQUIRED",
                f"{message_type} for device {parts['device_id']!r} with no DBIRTH under this node birth",
                "a device birth before that device's data or death")
        if message_type == "DDATA":
            return self._note_data(parts, payload, "device")
        return self._note_device_death(key, parts, payload)

    def _note_node_birth(self, parts, payload):
        require(not self.born, "SESSION_ALREADY_BORN",
                f"a second NBIRTH on node {parts['node_id']!r} without an NDEATH",
                "one open node birth per session object")
        seq = payload.get("seq")
        self._require_seq_shape(seq)
        require(seq == 0, "NBIRTH_SEQ", f"an NBIRTH carrying seq {seq}",
                "seq 0 on a node birth: a birth starts the sequence, it does not continue one")
        announced = self._bdseq_of(payload)
        node_key = (parts["group_id"], parts["node_id"], None)
        table = self._plan_aliases(node_key, payload)
        self.born = True
        self.bd_seq = announced
        self.devices.add(node_key)
        self._commit_aliases(node_key, table)
        self._advance(seq)
        self._accepted("NBIRTH_ACCEPTED", parts, seq)
        return {"state": "NBIRTH_ACCEPTED", "seq": seq, "bd_seq": announced, "aliases": len(table)}

    def _note_data(self, parts, payload, scope):
        """A data or command publish: the law it carries is sequence continuity and nothing else."""
        seq = self._check_seq(parts["node_id"], payload, scope)
        self._accepted("SEQ_ACCEPTED", parts, seq)
        return {"state": "SEQ_ACCEPTED", "seq": seq, "scope": scope}

    def _note_device_birth(self, key, parts, payload):
        require(key not in self.devices, "DBIRTH_REPLAY",
                f"a second DBIRTH for device {parts['device_id']!r} under the same node birth",
                "one device birth per device per node session")
        for metric in payload["metrics"]:
            require("value" in metric, "DBIRTH_VALUE_MISSING",
                    f"birth metric {metric.get('name') or metric.get('alias')!r} carries no value",
                    "a birth metric with its value, so the alias table means something")
        table = self._plan_aliases(key, payload)
        seq = self._check_seq(parts["node_id"], payload, "device")
        self._commit_aliases(key, table)
        self.devices.add(key)
        self._accepted("DBIRTH_ACCEPTED", parts, seq)
        return {"state": "DBIRTH_ACCEPTED", "seq": seq, "aliases": len(table)}

    def _note_node_death(self, parts, payload):
        self._require_bdseq(payload)
        seq = self._check_seq(parts["node_id"], payload, "node")
        self.born = False
        self.devices.clear()
        self.aliases.clear()
        self.alias_owners.clear()
        self._accepted("NDEATH_ACCEPTED", parts, seq)
        return {"state": "NDEATH_ACCEPTED", "seq": seq, "bd_seq": self.bd_seq}

    def _note_device_death(self, key, parts, payload):
        self._require_bdseq(payload)
        require(len(payload["metrics"]) <= 1, "DDEATH_METRICS",
                f"a device death carrying {len(payload['metrics'])} metrics",
                "a death that says only goodbye, at most the bdSeq datum")
        seq = self._check_seq(parts["node_id"], payload, "device")
        self.devices.discard(key)
        self.aliases.pop(key, None)
        for owner in [o for o, bound in self.alias_owners.items() if bound == key]:
            self.alias_owners.pop(owner, None)
        self._accepted("DDEATH_ACCEPTED", parts, seq)
        return {"state": "DDEATH_ACCEPTED", "seq": seq, "bd_seq": self.bd_seq}

    def _check_seq(self, node_id, payload, scope):
        seq = payload.get("seq")
        self._require_seq_shape(seq)
        require(seq == self.next_seq, "SEQ_GAP",
                f"{scope} seq {seq} where the next admissible was {self.next_seq} on node "
                f"{node_id!r}; the last accepted was {self.last_seq}",
                "contiguous sequence numbers wrapping 255 to 0. A gap refuses instead of resyncing, "
                "because silently accepting one is how a stale metric becomes current")
        self._advance(seq)
        return seq

    def _require_seq_shape(self, seq):
        require(seq is not None, "SEQ_MISSING", "a birth, data or death payload with no seq field",
                "seq on every payload this session law grades")
        require(0 <= seq < SEQ_MODULUS, "SEQ_RANGE", f"seq {seq}", "an 8-bit sequence number 0..255")

    def _advance(self, seq):
        self.last_seq = seq
        self.next_seq = (seq + 1) % SEQ_MODULUS

    def _accepted(self, state, parts, seq):
        self.accepted.append({"state": state, "topic_parts": parts, "seq": seq})

    def _bdseq_of(self, payload):
        named = [m for m in payload["metrics"] if m.get("name") == BDSEQ_METRIC]
        require(len(named) <= 1, "BDSEQ_DUPLICATE", f"{len(named)} bdSeq metrics in one birth",
                "at most one birth datum named bdSeq")
        if not named:
            return None
        value = named[0].get("value")
        require(type(value) is int and 0 <= value < SEQ_MODULUS, "BDSEQ_RANGE",
                f"bdSeq value {value!r}", "an 8-bit birth datum 0..255")
        return value

    def _require_bdseq(self, payload):
        require(self.bd_seq is not None, "BDSEQ_NOT_ANNOUNCED",
                "a death certificate checked against a node birth that announced no bdSeq",
                "an NBIRTH carrying the bdSeq datum before its death may be graded")
        named = [m for m in payload["metrics"] if m.get("name") == BDSEQ_METRIC]
        require(len(named) == 1, "DEATH_BDSEQ_MISSING",
                f"a death payload with {len(named)} bdSeq metrics",
                "exactly one bdSeq metric in a death certificate")
        require(named[0].get("value") == self.bd_seq, "DEATH_BDSEQ_MISMATCH",
                f"death bdSeq {named[0].get('value')!r} against the announced {self.bd_seq}",
                "a death certificate repeating the birth datum of the birth it follows")

    def _plan_aliases(self, key, payload):
        """Check a birth's alias declarations and return the table without mutating the session.

        Split from the commit so a refused birth leaves the state untouched: a message that was
        rejected must not have bound an alias on the way out, nor consumed a ``seq`` slot.
        """
        table = {}
        for metric in payload["metrics"]:
            alias, name = metric.get("alias"), metric.get("name")
            if alias is None:
                continue
            require(name is not None, "ALIAS_NAMELESS", f"alias {alias} declared without a name",
                    "a birth metric pairing alias and name")
            require(alias not in table, "ALIAS_REUSED",
                    f"alias {alias} declared twice inside the birth of device {key[2]!r}",
                    "one metric per alias in a birth")
            owner = self.alias_owners.get((key[0], key[1], alias))
            require(owner is None or owner == key, "ALIAS_REUSED",
                    f"alias {alias} is already bound to {owner!r} inside group {key[0]!r} node "
                    f"{key[1]!r}", "one device per alias inside a node")
            table[alias] = name
        return table

    def _commit_aliases(self, key, table):
        """Record an alias table planned by :meth:`_plan_aliases` as this scope's binding."""
        for alias in table:
            self.alias_owners[(key[0], key[1], alias)] = key
        self.aliases[key] = table
        return table

    def resolve(self, topic, metric):
        """Alias -> metric name for a publish, refusing an alias no birth in scope declared."""
        parts = parse_topic(topic)
        node_key = (parts["group_id"], parts["node_id"], None)
        device_key = (parts["group_id"], parts["node_id"], parts["device_id"])
        require(self.born, "BIRTH_REQUIRED", f"resolving {metric!r} before any node birth",
                "an NBIRTH first")
        if metric.get("name") is not None:
            return metric["name"]
        alias = metric.get("alias")
        require(alias is not None, "METRIC_IDENTITY", "a metric with neither name nor alias",
                "one of the two identities the payload grammar offers")
        scoped = self.aliases.get(device_key if parts["device_id"] else node_key, {})
        parent = self.aliases.get(node_key, {})
        require(alias in scoped or alias in parent, "ALIAS_UNKNOWN",
                f"alias {alias} was never born for {parts['device_id'] or parts['node_id']!r}",
                "an alias the corresponding birth declared")
        return scoped.get(alias, parent.get(alias))


# --------------------------------------------------------------------------- Edition 6 binding


def register_mapping_row(target, edition, selector):
    """The pinned Edition 6 mapping row for one ``(target, edition, selector)`` tuple, or a refusal.

    Wave D replaced this module's private read here. ``ledger_row`` used to filter the ledger *document*
    for a hand-copied row id and the entrypoint below encoded whatever mapping its caller supplied, so
    nothing checked the tuple against the authority the rest of the repository treats as pinned. Now the
    selector, member, datatype and unit come out of the digest-pinned Edition 6 catalogue: a tuple the
    register does not declare refuses with ``MAPPING_ROW_ABSENT`` before a payload is built, and a row
    whose mandatory obligations intersect its declared loss refuses with the ledger's own
    ``MANDATORY_LOSS``. This is also the only honest route for a target whose ledger row is graded
    ``binding_surface: ABSENT``: the claim recorded here is about the register, not about a host binding.
    """
    from engineering.integration.oaif import edition6_interop_ledger as ledger

    for name, part in (("target", target), ("edition", edition), ("selector", selector)):
        require(type(part) is str and part != "", "MAPPING_TUPLE_TYPE",
                f"the mapping {name} is {type(part).__name__} {part!r}; a row is resolved from a tuple of "
                f"strings, never from a pre-supplied row", "a non-empty str")
    try:
        rows = ledger.catalogue_rows()
    except ledger.InteropRefusal as error:
        raise WireRefusal("MAPPING_REGISTER_UNREADABLE",
                          f"the pinned Edition 6 catalogue cannot be read, so no tuple can be resolved "
                          f"against it: {error}",
                          "the digest-pinned contract/edition6/mappings.json corpus") from error
    key = (target, edition, selector)
    row = rows.get(key)
    require(row is not None, "MAPPING_ROW_ABSENT",
            f"the pinned Edition 6 register declares no mapping row for {key}, so this codec will not "
            f"emit a payload for it", "a (target, edition, selector) the Edition 6 catalogue declares")
    require((row.get("target"), row.get("edition"), row.get("selector")) == key, "MAPPING_ROW_DRIFT",
            f"the register row filed under {key} spells its own tuple "
            f"{(row.get('target'), row.get('edition'), row.get('selector'))!r}",
            "a row whose target, edition and selector are the tuple it is keyed by")
    try:
        ledger.assert_no_mandatory_loss(row, f"{key[0]} {key[1]} {key[2]}")
    except ledger.InteropRefusal as error:
        raise WireRefusal("MANDATORY_LOSS", str(error),
                          "a register row whose mandatory and loss sets do not intersect") from error
    return row


def sparkplug_metric_for(row, value, *, name=None, alias=None, timestamp=None):
    """A metric that carries an Edition 6 tuple: name from the selector, datatype from the row."""
    require(type(row) is dict and "selector" in row and "datatype" in row and "unit" in row,
            "LEDGER_ROW_FIELDS",
            f"row keys {sorted(row) if type(row) is dict else type(row).__name__}",
            "a ledger row naming selector, datatype and unit")
    mapped = LEDGER_DATATYPES.get(row["datatype"])
    require(mapped is not None, "LEDGER_DATATYPE_UNMAPPED",
            f"ledger datatype {row['datatype']!r} has no payload carrier here",
            f"one of {sorted(LEDGER_DATATYPES)}")
    datatype, slot = mapped
    declared = DATATYPE_SLOTS.get(datatype)
    require(carrier_declared(datatype, slot, declared[1] if declared else slot), "CARRIER_TABLE_DRIFT",
            f"ledger datatype {row['datatype']!r} maps to {datatype!r} for slot {slot!r}, which this "
            f"module's carrier and Metric field tables do not both declare (the carrier table holds "
            f"{declared if declared is not None else 'no entry'} for {datatype!r})",
            "a row mapping whose datatype, carrier slot and scalar kind the tables agree on")
    metric = {"name": row["selector"] if name is None else name, "datatype": datatype, "value": value}
    if alias is not None:
        metric["alias"] = alias
    if timestamp is not None:
        metric["timestamp"] = timestamp
    return metric


def edition6_sparkplug_exchange(topic, target, edition, selector, value, *, alias=None, seq=0,
                                timestamp=None):
    """Resolve the tuple in the register, then value -> payload bytes -> parsed value and its unit.

    The caller hands a tuple, not a row: :func:`register_mapping_row` is what produces the Edition 6
    mapping this payload carries, and a tuple the register does not declare refuses with
    ``MAPPING_ROW_ABSENT`` before a metric is built.

    A Sparkplug B metric has no unit slot, so the unit is carried in the ZARC-side ``unit`` field of the
    result and reported as ``unit_on_wire: False``. The resolved row states its own loss, so the
    conversion law is exercised on its identity branch only and never invented for a pair Edition 6 does
    not convert.
    """
    row = register_mapping_row(target, edition, selector)
    metric = sparkplug_metric_for(row, value, alias=alias, timestamp=timestamp)
    payload = {"metrics": [metric], "seq": seq}
    if timestamp is not None:
        payload["timestamp"] = timestamp
    raw = encode_payload(payload)
    parsed = decode_payload(raw)
    resolved = parsed["metrics"][0]
    session = SparkplugSession()
    parts = parse_topic(topic)
    conversion = conversion_law(row)
    return {"schema": "zarc.oaif6-sparkplug-b/1", "topic": topic, "topic_parts": parts,
            "register_key": [row["target"], row["edition"], row["selector"]],
            "mapping_source": "contract/edition6/mappings.json",
            "selector": row["selector"], "member": row.get("member"),
            "datatype": row["datatype"], "unit": row["unit"], "meaning": row.get("meaning"),
            "metric_name": resolved.get("name"), "metric_alias": resolved.get("alias"),
            "metric_datatype": resolved.get("datatype"), "wire_hex": raw.hex(), "wire_len": len(raw),
            "value": value, "reparsed_value": resolved.get("value"),
            "round_trip": resolved.get("value") == value, "is_null": resolved.get("is_null"),
            "seq": parsed.get("seq"), "unit_on_wire": False, "conversion_law": conversion,
            "declared_loss": list(row.get("permitted_loss") or row.get("loss") or []),
            "session_state": session.born,
            "scope": "SPARKPLUG_B_PAYLOAD_AND_TOPIC_CODEC_INPROCESS_NO_MQTT_TRANSPORT",
            "target_validated": "NO_EXTERNAL_PARTY", "acceptance": "NOT RUN", "transport": "NOT RUN"}


def conversion_law(row):
    """What the ledger's conversion rule says about this row's unit, read through the ledger module."""
    from engineering.integration.oaif.edition6_interop_ledger import InteropRefusal, conversion_factor

    unit = row["unit"]
    identity = str(conversion_factor(unit, unit))
    try:
        outbound = str(conversion_factor(unit, "km/h"))
    except InteropRefusal as error:
        outbound = error.reason
    return {"identity_factor": identity, "row_unit_to_km_per_h": outbound,
            "km_per_h_to_m_per_s": str(conversion_factor("km/h", "m/s")),
            "row_unit_is_placeholder": unit == "1",
            "note": "the only implicit conversion Edition 6 admits is km/h to m/s at 5/18; a row whose "
                    "unit is '1' is not that pair, so no scaling is applied to this payload"}
