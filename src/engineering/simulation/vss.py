"""Versioned read-only VSS signal mapping and schema evolution for selected fixtures."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping

SIGNAL = "Vehicle.Body.Lights.Beam.Low.IsOn"
QUALITY = "SIMULATED_COMMAND_PROJECTION"
AUTHORITY = "READ_ONLY_PROJECTION"


@dataclass(frozen=True)
class SignalMapping:
    """A selected mapping contract; stable_id is independent of catalog revision."""
    stable_id: str
    identifier: str
    catalog_version: str
    mapping_version: str
    source_role: str
    source_field: str
    datatype: str
    unit: str | None
    quality: str
    authority: str = AUTHORITY
    signal_kind: str = "actuator"

    def __post_init__(self):
        fields = (self.stable_id, self.identifier, self.catalog_version,
                  self.mapping_version, self.source_role, self.source_field,
                  self.datatype, self.quality, self.authority, self.signal_kind)
        if any(not isinstance(value, str) or not value.strip() for value in fields):
            raise ValueError("missing mapping contract identity or semantics")
        if self.datatype not in ("boolean", "uint8", "int32", "float", "double", "string"):
            raise ValueError("unsupported datatype")
        if self.unit is not None and (not isinstance(self.unit, str) or not self.unit.strip()):
            raise ValueError("invalid unit")
        if self.datatype in ("boolean", "string") and self.unit is not None:
            raise ValueError("non-numeric signal must not declare a unit")
        if self.authority != AUTHORITY:
            raise ValueError("reverse authority is not allocated")
        if self.signal_kind not in ("actuator", "sensor", "attribute"):
            raise ValueError("unsupported VSS signal kind")

    def semantics(self):
        return (self.identifier, self.source_role, self.source_field, self.datatype,
                self.unit, self.quality, self.authority, self.signal_kind)


VSS_5_MAPPING = SignalMapping(
    stable_id="zarc.bench.low-beam-command",
    identifier=SIGNAL, catalog_version="5.0", mapping_version="1",
    source_role="body", source_field="button", datatype="boolean", unit=None,
    quality=QUALITY,
)


def _index(mappings):
    result = {}
    paths = set()
    versions = set()
    for item in mappings:
        if not isinstance(item, SignalMapping):
            raise ValueError("invalid mapping entry")
        if item.stable_id in result or item.identifier in paths:
            raise ValueError("duplicate stable identity or catalog path")
        result[item.stable_id] = item
        paths.add(item.identifier)
        versions.add((item.catalog_version, item.mapping_version))
    if not result or len(versions) != 1:
        raise ValueError("mapping set must have one declared revision")
    return result, next(iter(versions))


def compare_schema(previous, candidate):
    """Compare explicit selected schemas, never infer a rename or conversion."""
    old, old_version = _index(previous)
    new, new_version = _index(candidate)
    removed = sorted(old.keys() - new.keys())
    added = sorted(new.keys() - old.keys())
    common = old.keys() & new.keys()
    incompatible = sorted(key for key in common if old[key].semantics() != new[key].semantics())
    # Changed content at an unchanged revision cannot be identified immutably.
    same_revision_changed = old_version == new_version and bool(removed or added or incompatible)
    return {
        "previous": {"catalog_version": old_version[0], "mapping_version": old_version[1]},
        "candidate": {"catalog_version": new_version[0], "mapping_version": new_version[1]},
        "compatible": not (removed or incompatible or same_revision_changed),
        "preserved": sorted(common - set(incompatible)),
        "unsupported_in_previous": added,
        "unsupported_in_candidate": removed,
        "incompatible": incompatible,
        "same_revision_changed": same_revision_changed,
    }


def admit_schema(previous, candidate):
    """Reject any evolution that would drop or reinterpret an allocated signal."""
    report = compare_schema(previous, candidate)
    if not report["compatible"]:
        raise ValueError("incompatible mapping evolution: " + repr(report))
    return report


def verify_catalog_mapping(mapping, catalog):
    """Require the exact selected VSS path, kind, datatype and unit."""
    if not isinstance(mapping, SignalMapping):
        raise ValueError("invalid mapping entry")
    node = catalog
    try:
        for part in mapping.identifier.split("."):
            node = node[part] if part in node else node["children"][part]
        if (node["type"], node["datatype"], node.get("unit")) != (
                mapping.signal_kind, mapping.datatype, mapping.unit):
            raise ValueError("catalog signal semantics changed")
    except (KeyError, TypeError) as exc:
        raise ValueError("unsupported or invalid catalog path") from exc


def _validate_value(value, datatype):
    if datatype == "boolean":
        valid = type(value) is bool
    elif datatype == "uint8":
        valid = type(value) is int and 0 <= value <= 255
    elif datatype == "int32":
        valid = type(value) is int and -(2**31) <= value < 2**31
    elif datatype in ("float", "double"):
        # Restrict to finite values representable by the selected numeric type.
        limit = 3.4028234663852886e38 if datatype == "float" else 1.7976931348623157e308
        valid = type(value) in (int, float) and -limit <= value <= limit and math.isfinite(value)
    else:
        valid = isinstance(value, str)
    if not valid:
        raise ValueError("signal value incompatible with mapping datatype")


def project_signal(event, mappings, stable_id, *, catalog_version, mapping_version):
    """Project only a declared signal of the exact selected mapping revision."""
    entries, versions = _index(mappings)
    if versions != (catalog_version, mapping_version):
        raise ValueError("unsupported catalog or mapping revision")
    if stable_id not in entries:
        raise ValueError("unsupported signal identity")
    mapping = entries[stable_id]
    if not isinstance(event, Mapping) or event.get("role") != mapping.source_role:
        raise ValueError("unexpected source role")
    if mapping.source_field not in event:
        raise ValueError("source field unavailable")
    if "unit" in event and event["unit"] != mapping.unit:
        raise ValueError("source unit differs from mapping")
    if "quality" in event and event["quality"] != mapping.quality:
        raise ValueError("source quality differs from mapping")
    if "reverse_authority" in event and event["reverse_authority"] is not False:
        raise ValueError("reverse authority is not allocated")
    value = event[mapping.source_field]
    _validate_value(value, mapping.datatype)
    timestamp = event.get("device_uptime_ms")
    if type(timestamp) is not int or timestamp < 0:
        raise ValueError("missing or invalid device-local timestamp")
    return {
        "catalog": "COVESA VSS " + mapping.catalog_version,
        "catalog_version": mapping.catalog_version,
        "mapping_version": mapping.mapping_version,
        "stable_id": mapping.stable_id,
        "identifier": mapping.identifier,
        "datatype": mapping.datatype,
        "unit": mapping.unit,
        "value": value,
        "quality": mapping.quality,
        "authority": mapping.authority,
        "environment": "SIL",
        "device_uptime_ms": timestamp,
        "reverse_authority": False,
    }



def verify_flat_catalog_mapping(mapping, catalog):
    """Verify one selected mapping against an explicit flat VSS JSON catalog.

    A flat path is looked up exactly. No inference from suffixes, aliases or
    undeclared unit/type conversions is performed.
    """
    if not isinstance(mapping, SignalMapping) or type(catalog) is not dict:
        raise ValueError("VSS: mapping and flat catalog required")
    node = catalog.get(mapping.identifier)
    if type(node) is not dict:
        raise ValueError("VSS: allocated flat path unavailable")
    if (node.get("type"), node.get("datatype"), node.get("unit")) != (
            mapping.signal_kind, mapping.datatype, mapping.unit):
        raise ValueError("VSS: flat catalog signal semantics changed")
    return mapping.identifier


def project_flat_catalog(event, mappings, catalog, *, catalog_version, mapping_version):
    """Project all declared mappings for an event after exact catalog review."""
    indexed, versions = _index(mappings)
    if versions != (catalog_version, mapping_version):
        raise ValueError("VSS: mapping revision mismatch")
    if not isinstance(event, Mapping):
        raise ValueError("VSS: source event required")
    selected = [item for item in indexed.values() if item.source_role == event.get("role")]
    if not selected:
        raise ValueError("VSS: no allocated source role")
    for item in selected:
        verify_flat_catalog_mapping(item, catalog)
    return tuple(project_signal(event, tuple(indexed.values()), item.stable_id,
                                catalog_version=catalog_version, mapping_version=mapping_version)
                 for item in sorted(selected, key=lambda x: x.stable_id))
