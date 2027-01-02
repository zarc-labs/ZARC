# SPDX-License-Identifier: Apache-2.0
"""Flat measurement interchange and descriptive exact experiment statistics.

This module handles offline documents only. The table dialect is ZARC-specific;
its independently supplied OAIF metadata is required for semantic admission.
"""
from __future__ import annotations

import csv
from copy import deepcopy
from fractions import Fraction
from io import StringIO

from .serialization import canonical_bytes
from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, compare_experiments
from ..integration.oaif_native import rational_value
from ..integration.oaif_measurement_document import export_measurement_document, import_measurement_document

FLAT_FORMAT = "zarc.flat-measurement-table/1"
TEXT_FIELDS = ("id", "quantity", "unit", "referenceFrame", "observation", "quality", "source", "unavailableReason")
RATIO_FIELDS = ("value", "absoluteUncertainty", "canonicalValue", "canonicalUncertainty")
COLUMNS = (*TEXT_FIELDS, *(f"{name}.{part}" for name in RATIO_FIELDS for part in ("numerator", "denominator")))


def export_flat_measurement(document, schemas):
    """Return metadata JSON and an ordered, rectangular UTF-8 CSV table."""
    doc = import_measurement_document(export_measurement_document(document, schemas), schemas)
    rows = doc.pop("measurements")
    metadata = canonical_bytes(doc)
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow([FLAT_FORMAT])
    writer.writerow(COLUMNS)
    for row in rows:
        fields = [row.get(k) if row.get(k) is not None else "" for k in TEXT_FIELDS]
        fields.extend(row.get(k, {}).get(p, "") for k in RATIO_FIELDS for p in ("numerator", "denominator"))
        _require(all(len(x) <= csv.field_size_limit() for x in fields), "flat table field limit")
        writer.writerow(fields)
    data = output.getvalue().encode("utf-8")
    _require(len(data) <= MAX_BYTES and len(metadata) <= MAX_BYTES, "flat exchange size")
    return metadata, data


def import_flat_measurement(metadata, table, schemas):
    """Require exact columns and complete rational pairs; blank is not numeric zero."""
    from .virtual_engineering_project import _decode

    doc = _decode(metadata)
    _fields(doc, "format semanticLibrary timing", "measurement metadata")
    _require(type(table) is bytes and len(table) <= MAX_BYTES, "flat table bytes")
    try:
        reader = csv.reader(StringIO(table.decode("utf-8"), newline=""), strict=True)
        _require(next(reader, None) == [FLAT_FORMAT], "flat table version")
        _require(next(reader, None) == list(COLUMNS), "flat table columns")
        rows = []
        for i, raw in enumerate(reader):
            _require(i < 4096 and len(raw) == len(COLUMNS), "flat table row width or count")
            values = dict(zip(COLUMNS, raw))
            record = {k: values[k] for k in TEXT_FIELDS if k != "unavailableReason"}
            record["referenceFrame"] = record["referenceFrame"] or None
            if values["quality"] == "unavailable":
                _require(all(not values[f"{k}.{p}"] for k in RATIO_FIELDS for p in ("numerator", "denominator")), "unavailable sample has numbers")
                record["unavailableReason"] = values["unavailableReason"]
            else:
                _require(not values["unavailableReason"], "present sample has unavailable reason")
                for k in RATIO_FIELDS:
                    n, d = values[f"{k}.numerator"], values[f"{k}.denominator"]
                    _require(bool(n) and bool(d), "missing rational field")
                    record[k] = {"numerator": n, "denominator": d}
            rows.append(record)
        doc["measurements"] = rows
        return import_measurement_document(canonical_bytes(doc), schemas)
    except (csv.Error, UnicodeError) as exc:
        raise ProjectError("invalid flat table") from exc


def _fraction(value):
    return Fraction(int(value["numerator"]), int(value["denominator"]))


def _wire(value):
    return None if value is None else {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def analyze_experiments(project, reference, candidate, mapping, tolerance, schemas):
    """Describe exact nominal-time differences with a declared absolute tolerance.

    Statistics apply only to paired present observations. Missing/unavailable
    counts are retained. The tolerance comparison is descriptive, not acceptance.
    """
    threshold = rational_value(tolerance)
    _require(threshold >= 0, "negative absolute tolerance")
    result = compare_experiments(project, reference, candidate, mapping, schemas)
    comparison = result["comparison"]
    deltas = [_fraction(row["delta"]) for row in comparison["rows"] if row["delta"] is not None]
    magnitudes = [abs(delta) for delta in deltas]
    stats = {"paired": len(deltas), "withinTolerance": sum(x <= threshold for x in magnitudes),
             "outsideTolerance": sum(x > threshold for x in magnitudes),
             "minDelta": _wire(min(deltas, default=None)), "maxDelta": _wire(max(deltas, default=None)),
             "meanDelta": _wire(sum(deltas, Fraction(0)) / len(deltas) if deltas else None),
             "meanAbsoluteDelta": _wire(sum(magnitudes, Fraction(0)) / len(magnitudes) if magnitudes else None),
             "maxAbsoluteDelta": _wire(max(magnitudes, default=None))}
    return {"format": "zarc.experiment-statistics/1", "projectDigest": result["projectDigest"],
            "referenceDigest": result["referenceDigest"], "candidateDigest": result["candidateDigest"],
            "referenceMode": result["referenceMode"], "candidateMode": result["candidateMode"],
            "mapping": deepcopy(mapping), "unit": comparison["referenceCanonicalUnit"],
            "absoluteTolerance": _wire(threshold), "counts": deepcopy(comparison["counts"]),
            "statistics": stats, "qualification": "NOT RUN"}
