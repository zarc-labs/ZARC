# SPDX-License-Identifier: Apache-2.0
"""Offline COVESA VSS flat descriptive entries encoded as JSON.

A bounded ZARC interchange dialect, not the VSS exporter or service protocol.
Maps fictional engineering data descriptions to frozen OAIF semantic objects.
No values are acquired or written to an external system.
"""
from copy import deepcopy
import json
import re
from .serialization import canonical_bytes
from .virtual_engineering_project import _decode, _fields, _require, _size
from ..integration.oaif_schema_bundle import SCHEMA_BYTES
from ..integration.oaif_semantics import admit_semantic_library

FORMAT = "zarc.vss-oaif-descriptions/1"
SOURCE_VERSION = "4.2"
PATH = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*")
NUMERIC = {**{f"{prefix}{n}": f"{prefix}{n}" for prefix in ("int", "uint") for n in (8,16,32,64)},
           "float": "float32", "double": "float64"}
TYPES = {**NUMERIC, "boolean": "bool", "string": "string"}


def _ratio(n, d=1):
    return {"numerator": str(n), "denominator": str(d)}


def import_vss_descriptions(data, version):
    _require(version == SOURCE_VERSION, "VSS source version")
    raw = _decode(data)
    _require(type(raw) is dict and 1 <= len(raw) <= 1024, "VSS description count")
    entries = []
    for path, entry in sorted(raw.items()):
        _require(type(path) is str and len(path) <= 128 and PATH.fullmatch(path), "VSS path")
        _require(type(entry) is dict and "type" in entry and "description" in entry, "VSS entry")
        kind = entry["type"]
        _require(kind in ("branch", "sensor", "attribute"), "unsupported VSS entry kind")
        _require(type(entry["description"]) is str and 0 < len(entry["description"]) <= 512,
                 "VSS description")
        if kind == "branch":
            _fields(entry, "type description", "VSS branch")
        else:
            _require(set(entry) in ({"type", "description", "datatype"}, {"type", "description", "datatype", "unit"}),
                     "VSS leaf fields")
            dtype = entry["datatype"]
            _require(type(dtype) is str and dtype in TYPES, "unsupported VSS datatype")
            if "unit" in entry:
                _require(dtype in NUMERIC and entry["unit"] in ("m", "mm"), "unsupported VSS unit")
        if "." in path:
            parent = path.rsplit(".", 1)[0]
            _require(type(raw.get(parent)) is dict and raw[parent].get("type") == "branch", "missing VSS branch")
        entries.append({"path": path, **entry})
    doc = {"format": FORMAT, "sourceVersion": version, "entries": entries}
    _size(doc)
    return doc


def export_vss_descriptions(doc):
    _fields(doc, "format sourceVersion entries", "VSS descriptions")
    _require(doc["format"] == FORMAT and doc["sourceVersion"] == SOURCE_VERSION, "VSS metadata")
    _require(type(doc["entries"]) is list and 1 <= len(doc["entries"]) <= 1024, "VSS entries")
    raw = {}
    for entry in doc["entries"]:
        _require(type(entry) is dict and type(entry.get("path")) is str and entry["path"] not in raw, "VSS path")
        raw[entry["path"]] = {k: v for k, v in entry.items() if k != "path"}
    data = canonical_bytes(raw)
    _require(import_vss_descriptions(data, SOURCE_VERSION) == doc, "VSS round-trip mismatch")
    return data


def derive_oaif_semantics(doc):
    """Produce admitted OAIF declaration plus explicit information-loss ledger."""
    parsed = import_vss_descriptions(export_vss_descriptions(doc), SOURCE_VERSION)
    dimension = [1, 0, 0, 0, 0, 0, 0]
    units, quantities, fields = [], [], []
    unit_ids = {"m": "metre", "mm": "millimetre"}
    ledger = []
    for row in parsed["entries"]:
        path = row["path"]
        if row["type"] == "branch":
            ledger.append({"path": path, "omitted": ["branch description and hierarchy as native VSS metadata"]})
            continue
        field = {"name": path, "type": TYPES[row["datatype"]], "optional": False}
        omitted = ["VSS entry kind", "VSS original datatype spelling"]
        if "unit" in row:
            field.update(quantity=path, unit=unit_ids[row["unit"]])
            quantities.append({"id": path, "meaning": row["description"], "dimension": dimension, "unit": "metre"})
        else:
            omitted.append("description (unitless OAIF field)")
        fields.append(field)
        ledger.append({"path": path, "omitted": omitted})
    if quantities:
        units.append({"id": "metre", "symbol": "m", "dimension": dimension, "scale": _ratio(1), "offset": _ratio(0)})
        if any(f.get("unit") == "millimetre" for f in fields):
            units.append({"id": "millimetre", "symbol": "mm", "dimension": dimension,
                          "scale": _ratio(1, 1000), "offset": _ratio(0)})
    library = {"format": "oaif.semantic-library/1", "library": "org.example.vssDescriptions", "version": "1.0.0",
               "units": units, "quantities": quantities, "frames": [],
               "types": [{"id": "DescriptionRecord", "kind": "record", "fields": fields}] if fields else []}
    schema = json.loads(SCHEMA_BYTES["semantic-library"])
    _require(admit_semantic_library(library, schema) == "ADMIT", "derived OAIF semantic library not admitted")
    return {"format": "zarc.vss-semantic-derivation/1", "source": parsed,
            "oaifEdition": "7.0.0", "semanticLibrary": deepcopy(library),
            "semanticLoss": ledger, "independentQualification": "NOT RUN"}
