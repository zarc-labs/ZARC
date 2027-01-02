# SPDX-License-Identifier: Apache-2.0
"""Offline Protobuf measurement-file subset; no transport or generated services.

The versioned file envelope retains OAIF document and row metadata as UTF-8
JSON and the four rational pairs as explicitly present signed/unsigned integer
fields. Admission of the reconstructed document remains the OAIF authority.
"""
from __future__ import annotations

from functools import lru_cache

from ..local_exchange.serialization import canonical_bytes
from .virtual_engineering_project import MAX_BYTES, ProjectError, _decode, _fields, _require
from .oaif_measurement_document import export_measurement_document, import_measurement_document

FORMAT = "zarc.protobuf-measurement/1"
PARTS = (("value", "value"), ("absoluteUncertainty", "absolute_uncertainty"),
         ("canonicalValue", "canonical_value"), ("canonicalUncertainty", "canonical_uncertainty"))
NUMERIC = {name for name, _ in PARTS}


@lru_cache(maxsize=1)
def _message_class():
    try:
        from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
    except ImportError as exc:
        raise ProjectError("Protobuf interchange requires optional google.protobuf") from exc
    field_type = descriptor_pb2.FieldDescriptorProto
    descriptor = descriptor_pb2.FileDescriptorProto(name="zarc_offline_measurement.proto",
                                                     package="zarc.offline.measurement", syntax="proto2")

    def field(message, name, number, kind, message_type=None, repeated=False):
        result = message.field.add(name=name, number=number, type=kind,
                                   label=field_type.LABEL_REPEATED if repeated else field_type.LABEL_OPTIONAL)
        if message_type:
            result.type_name = ".zarc.offline.measurement." + message_type

    for name, numerator in (("SignedRational", field_type.TYPE_SINT64),
                            ("UnsignedRational", field_type.TYPE_UINT64)):
        rational = descriptor.message_type.add(name=name)
        field(rational, "numerator", 1, numerator)
        field(rational, "denominator", 2, field_type.TYPE_UINT64)
    row = descriptor.message_type.add(name="Measurement")
    field(row, "metadata_json", 1, field_type.TYPE_BYTES)
    for number, (_, name) in enumerate(PARTS, 2):
        field(row, name, number, field_type.TYPE_MESSAGE,
              "UnsignedRational" if "uncertainty" in name else "SignedRational")
    envelope = descriptor.message_type.add(name="MeasurementFile")
    field(envelope, "format", 1, field_type.TYPE_STRING)
    field(envelope, "header_json", 2, field_type.TYPE_BYTES)
    field(envelope, "measurements", 3, field_type.TYPE_MESSAGE, "Measurement", repeated=True)
    pool = descriptor_pool.DescriptorPool()
    pool.Add(descriptor)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("zarc.offline.measurement.MeasurementFile"))


def export_protobuf_measurement(document, schemas):
    """Return a binary Protobuf file representing an admitted OAIF document."""
    admitted = import_measurement_document(export_measurement_document(document, schemas), schemas)
    rows = admitted.pop("measurements")
    message = _message_class()(format=FORMAT, header_json=canonical_bytes(admitted))
    for row in rows:
        entry = message.measurements.add(metadata_json=canonical_bytes({k: v for k, v in row.items() if k not in NUMERIC}))
        for key, name in PARTS:
            if key in row:
                rational = getattr(entry, name)
                rational.numerator = int(row[key]["numerator"])
                rational.denominator = int(row[key]["denominator"])
    result = message.SerializeToString(deterministic=True)
    _require(len(result) <= MAX_BYTES, "Protobuf artifact size")
    return result


def import_protobuf_measurement(data, schemas):
    """Decode the declared file layout, retain exact values and invoke OAIF admission."""
    _require(type(data) is bytes and 0 < len(data) <= MAX_BYTES, "Protobuf artifact bytes")
    message = _message_class()()
    from google.protobuf.message import DecodeError
    try:
        message.ParseFromString(data)
    except DecodeError as exc:
        raise ProjectError("invalid Protobuf artifact") from exc
    # Unknown fields indicate an unsupported file layout, not discardable data.
    parsed = message.SerializeToString(deterministic=True)
    message.DiscardUnknownFields()
    _require(message.SerializeToString(deterministic=True) == parsed, "unsupported Protobuf fields")
    _require(message.HasField("format") and message.format == FORMAT and message.HasField("header_json"),
             "Protobuf artifact format or header")
    document = _decode(message.header_json)
    _fields(document, "format semanticLibrary timing", "Protobuf document header")
    _require(len(message.measurements) <= 4096, "Protobuf measurement count")
    rows = []
    for entry in message.measurements:
        _require(entry.HasField("metadata_json"), "Protobuf row metadata required")
        row = _decode(entry.metadata_json)
        _require(type(row) is dict and not set(row) & NUMERIC, "Protobuf row metadata fields")
        available = row.get("quality") != "unavailable"
        for key, name in PARTS:
            _require(entry.HasField(name) == available, "Protobuf rational presence disagreement")
            if not available:
                continue
            rational = getattr(entry, name)
            _require(rational.HasField("numerator") and rational.HasField("denominator") and rational.denominator != 0,
                     "incomplete Protobuf rational")
            row[key] = {"numerator": str(rational.numerator), "denominator": str(rational.denominator)}
        rows.append(row)
    document["measurements"] = rows
    return import_measurement_document(canonical_bytes(document), schemas)
