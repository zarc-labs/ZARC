# SPDX-License-Identifier: Apache-2.0
"""Static OpenDRIVE 1.8.1 straight-line plan-view fragment interchange.

Supports offline design visualization data only, not a complete road document,
navigation, traffic semantics, or a runnable scenario. Fragment version is
caller-declared because a planView element contains no version header.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from fractions import Fraction
import re
from xml.etree import ElementTree as ET

from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size

VERSION = "1.8.1"
FORMAT = "zarc.static-planview/1"
ATTRIBUTES = ("s", "x", "y", "hdg", "length")
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _decimal(value):
    _require(type(value) is str and 0 < len(value) <= 128 and DECIMAL.fullmatch(value), "plan-view decimal")
    try:
        decimal = Decimal(value)
    except InvalidOperation as exc:
        raise ProjectError("plan-view decimal") from exc
    _require(decimal.is_finite() and -60 <= decimal.as_tuple().exponent <= 60
             and -60 <= decimal.adjusted() <= 60, "plan-view decimal range")
    text = format(decimal, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if decimal == 0 else text


def _segments(rows):
    _require(type(rows) is list and 1 <= len(rows) <= 4096, "plan-view segment count")
    end = Fraction(0)
    normalized = []
    for row in rows:
        _fields(row, "s x y hdg length", "plan-view geometry")
        item = {key: _decimal(row[key]) for key in ATTRIBUTES}
        start, length = Fraction(item["s"]), Fraction(item["length"])
        _require(start == end and length > 0, "plan-view distance ordering or length")
        end += length
        normalized.append(item)
    return normalized


def _blank(text):
    return text is None or not text.strip()


def import_planview_fragment(data, source_version):
    """Normalize exact decimal fields in a static straight-line XML fragment."""
    _require(source_version == VERSION, "unsupported plan-view source version")
    _require(type(data) is bytes and 0 < len(data) <= MAX_BYTES, "plan-view XML bytes")
    try:
        text = data.decode("utf-8")
        root = ET.fromstring(text)
    except (UnicodeError, ET.ParseError) as exc:
        raise ProjectError("invalid plan-view XML") from exc
    _require(root.tag == "planView" and not root.attrib and _blank(root.text), "plan-view fragment root")
    rows = []
    for segment in root:
        _require(segment.tag == "geometry" and set(segment.attrib) == set(ATTRIBUTES) and
                 _blank(segment.text) and _blank(segment.tail), "plan-view geometry subset")
        _require(len(segment) == 1, "plan-view geometry primitive")
        line = segment[0]
        _require(line.tag == "line" and not line.attrib and not len(line) and _blank(line.text)
                 and _blank(line.tail), "unsupported plan-view primitive")
        rows.append(dict(segment.attrib))
    result = {"format": FORMAT, "sourceVersion": VERSION, "distanceUnit": "metre", "headingUnit": "radian",
              "segments": _segments(rows), "spatialContinuity": "NOT ASSESSED"}
    _size(result)
    return result


def export_planview_fragment(document):
    """Render exact admitted fields, without inventing road/lane metadata."""
    _fields(document, "format sourceVersion distanceUnit headingUnit segments spatialContinuity", "static plan-view")
    _require(document["format"] == FORMAT and document["sourceVersion"] == VERSION, "plan-view version")
    _require(document["distanceUnit"] == "metre" and document["headingUnit"] == "radian" and
             document["spatialContinuity"] == "NOT ASSESSED", "plan-view units or assessment")
    rows = _segments(document["segments"])
    _require(rows == document["segments"], "noncanonical plan-view decimal")
    root = ET.Element("planView")
    for row in rows:
        ET.SubElement(ET.SubElement(root, "geometry", row), "line")
    result = ET.tostring(root, encoding="utf-8")
    _require(import_planview_fragment(result, VERSION) == document, "plan-view round-trip mismatch")
    return result
