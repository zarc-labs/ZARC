"""Read-only, local platform interoperability fixtures; no native peer claims."""
from dataclasses import dataclass
import hashlib
import json
import math

ECOSYSTEMS = frozenset(("AUTOSAR Classic", "AUTOSAR Adaptive", "Eclipse S-CORE",
                        "Eclipse SDV", "AGL", "SoDeV", "Android Automotive", "SOAFEE"))
MAX_FIELDS = 128
DIMENSIONS = ("data_semantics", "tooling", "source", "binary", "target_behavior")


@dataclass(frozen=True)
class FieldMapping:
    external: str
    canonical: str
    unit: str
    required: bool = True


@dataclass(frozen=True)
class Binding:
    ecosystem: str
    version: str
    configuration: str
    authority: str
    fields: tuple[FieldMapping, ...]

    def __post_init__(self):
        if self.ecosystem not in ECOSYSTEMS:
            raise ValueError("unsupported ecosystem")
        for value in (self.version, self.configuration, self.authority):
            if not isinstance(value, str) or not value.strip() or len(value) > 128:
                raise ValueError("invalid binding identity")
        if not isinstance(self.fields, tuple) or not 1 <= len(self.fields) <= MAX_FIELDS:
            raise ValueError("invalid mapping size")
        external, canonical = set(), set()
        for field in self.fields:
            if not isinstance(field, FieldMapping) or type(field.required) is not bool:
                raise ValueError("invalid field mapping")
            for value in (field.external, field.canonical, field.unit):
                if not isinstance(value, str) or not value.strip() or len(value) > 128:
                    raise ValueError("invalid field identity")
            if field.external in external or field.canonical in canonical:
                raise ValueError("ambiguous field mapping")
            external.add(field.external)
            canonical.add(field.canonical)



def _digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _pin(value):
    return (type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def dimension_verdicts(binding, observations, losses, evidence=None, expected_sha256=None):
    """Report each dimension; supplied evidence is pinned, not independently verified.

    The local observation determines data semantics and cannot be overwritten.
    Other dimensions accept only an explicitly scoped evidence manifest.
    Unresolved or missing dimensions never become PASS.
    """
    identity = {"ecosystem": binding.ecosystem, "binding_version": binding.version,
                "configuration": binding.configuration}
    dimensions = {
        name: {**identity, "dimension": name, "applicability": "UNRESOLVED",
               "verdict": "NOT RUN", "evidence_id": None, "reason": "No scoped evidence supplied",
               "origin": "NOT SUPPLIED"} for name in DIMENSIONS
    }
    dimensions["data_semantics"].update(
        applicability="APPLICABLE", verdict="BLOCKED" if losses else "PASS",
        evidence_id=_digest({**identity, "observations": observations, "losses": losses}),
        reason="Mapping losses" if losses else "Local mapped observation",
        origin="LOCAL FIXTURE")
    if (evidence is None) != (expected_sha256 is None):
        raise ValueError("evidence and expected identity required together")
    if evidence is not None:
        if (type(evidence) is not dict or set(evidence) != {
                "schema", "ecosystem", "binding_version", "configuration", "dimensions"}
                or evidence["schema"] != "zarc.compatibility-evidence/1"
                or any(evidence[k] != v for k, v in identity.items())
                or not _pin(expected_sha256)):
            raise ValueError("compatibility evidence scope mismatch")
        rows = evidence["dimensions"]
        if type(rows) is not dict or not set(rows) <= set(DIMENSIONS) - {"data_semantics"}:
            raise ValueError("invalid compatibility dimension inventory")
        for name, row in rows.items():
            if (type(row) is not dict or set(row) != {
                    "applicability", "verdict", "evidence_id", "reason"}
                    or row["applicability"] not in ("APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED")
                    or type(row["reason"]) is not str or not 1 <= len(row["reason"].strip()) <= 512
                    or len(row["reason"]) > 512
                    or not _pin(row["evidence_id"])):
                raise ValueError("invalid dimension evidence")
            allowed = {
                "APPLICABLE": ("PASS", "FAIL", "BLOCKED", "NOT RUN"),
                "NOT_APPLICABLE": ("NOT APPLICABLE",),
                "UNRESOLVED": ("BLOCKED", "NOT RUN"),
            }
            if row["verdict"] not in allowed[row["applicability"]]:
                raise ValueError("inconsistent dimension applicability and verdict")
            dimensions[name].update(row, origin="PINNED SUPPLIED RECORD")
        if _digest(evidence) != expected_sha256:
            raise ValueError("compatibility evidence identity mismatch")
    verdicts = {name: row["verdict"] for name, row in dimensions.items()}
    for status in ("FAIL", "BLOCKED", "NOT RUN"):
        if status in verdicts.values():
            aggregate = status
            break
    else:
        aggregate = "PASS"
    return dimensions, verdicts, aggregate


class FixtureAdapter:
    """Single-threaded local importer; the caller owns trusted authorization."""

    def __init__(self, binding: Binding):
        if not isinstance(binding, Binding):
            raise ValueError("invalid binding")
        self.binding = binding
        self.is_connected = False

    def connect(self, *, version: str, configuration: str, authority: str):
        self.is_connected = False
        if (version, configuration, authority) != (
            self.binding.version, self.binding.configuration, self.binding.authority
        ):
            raise ValueError("binding identity or authority mismatch")
        self.is_connected = True

    def disconnect(self):
        self.is_connected = False

    def import_observation(self, records: dict, *, authority: str, timestamp_ns: int,
                           dimension_evidence=None, evidence_sha256=None):
        if not self.is_connected:
            raise ValueError("binding unavailable")
        if authority != self.binding.authority:
            raise ValueError("authority mismatch")
        if type(timestamp_ns) is not int or not 0 <= timestamp_ns < 2**63:
            raise ValueError("invalid timestamp")
        if not isinstance(records, dict) or len(records) > MAX_FIELDS:
            raise ValueError("invalid observation size")
        if any(not isinstance(key, str) or not key or len(key) > 128 for key in records):
            raise ValueError("invalid observation identity")
        known = {field.external for field in self.binding.fields}
        losses = [{"field": key, "reason": "unmapped"} for key in sorted(set(records) - known)]
        observations = {}
        for field in self.binding.fields:
            if field.external not in records:
                if field.required:
                    raise ValueError("required field unavailable")
                losses.append({"field": field.external, "reason": "optional field absent"})
                continue
            record = records[field.external]
            if not isinstance(record, dict) or set(record) != {"value", "unit", "quality"}:
                raise ValueError("unsupported observation structure")
            value = record["value"]
            if type(value) not in (int, float, bool) or (
                type(value) is int and not -(2**63) <= value < 2**63
            ) or (type(value) is float and not math.isfinite(value)):
                raise ValueError("invalid observation value")
            if record["unit"] != field.unit or record["quality"] not in ("valid", "stale", "unknown"):
                raise ValueError("unit or quality mismatch")
            observations[field.canonical] = {
                "value": value, "unit": field.unit, "quality": record["quality"]
            }
        report = {
            "ecosystem": self.binding.ecosystem, "binding_version": self.binding.version,
            "configuration": self.binding.configuration, "authority": authority,
            "timestamp_ns": timestamp_ns, "scope": "local fixture only",
            "observations": observations, "losses": losses,
            "verdicts": {name: "NOT RUN" for name in DIMENSIONS},
            "independent_peer": "NOT RUN", "acceptance": "NOT RUN",
        }
        dimensions, verdicts, aggregate = dimension_verdicts(
            self.binding, observations, losses, dimension_evidence, evidence_sha256)
        report.update(dimensions=dimensions, verdicts=verdicts, aggregate=aggregate,
                      dimension_evidence_sha256=evidence_sha256)
        encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return {"report": report, "sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest()}


def compatibility_matrix(*, runtime_versions, data_versions, peer_versions,
                         configuration, evidence=(), expected_sha256=None):
    """Enumerate the complete selected version product (R3-CO-05).

    Evidence records are supplied by the caller and content-pinned, not
    authenticated or independently verified here. Missing cells/dimensions
    remain NOT RUN; a failed dimension cannot be hidden by an aggregate.
    """
    from itertools import product

    def identity(value):
        return type(value) is str and 0 < len(value) <= 128 and value == value.strip()

    axes = (runtime_versions, data_versions, peer_versions)
    for axis in axes:
        if (type(axis) is not tuple or not 1 <= len(axis) <= 16
                or not all(identity(v) for v in axis)
                or len(set(axis)) != len(axis)):
            raise ValueError("invalid version inventory")
    if not identity(configuration) or math.prod(map(len, axes)) > 256:
        raise ValueError("invalid compatibility matrix scope")
    keys = tuple(product(*axes))
    if type(evidence) is not tuple or len(evidence) > len(keys):
        raise ValueError("invalid compatibility evidence inventory")
    if evidence or expected_sha256 is not None:
        if not _pin(expected_sha256) or _digest(evidence) != expected_sha256:
            raise ValueError("matrix evidence identity mismatch")
    indexed = {}
    allowed = {
        "APPLICABLE": ("PASS", "FAIL", "BLOCKED", "NOT RUN"),
        "NOT_APPLICABLE": ("NOT APPLICABLE",),
        "UNRESOLVED": ("BLOCKED", "NOT RUN"),
    }
    for entry in evidence:
        if (type(entry) is not dict or set(entry) != {
                "runtime_version", "data_version", "peer_version",
                "configuration", "dimensions"} or entry["configuration"] != configuration):
            raise ValueError("matrix evidence scope mismatch")
        key = tuple(entry[field] for field in
                    ("runtime_version", "data_version", "peer_version"))
        if not all(identity(v) for v in key) or key not in keys or key in indexed:
            raise ValueError("unknown or duplicate matrix coordinate")
        dimensions = entry["dimensions"]
        if type(dimensions) is not dict or not set(dimensions) <= set(DIMENSIONS):
            raise ValueError("invalid matrix dimensions")
        for row in dimensions.values():
            if (type(row) is not dict or set(row) != {
                    "applicability", "verdict", "evidence_id", "reason"}
                    or type(row["applicability"]) is not str
                    or row["applicability"] not in allowed
                    or row["verdict"] not in allowed[row["applicability"]]
                    or not _pin(row["evidence_id"])
                    or type(row["reason"]) is not str
                    or not 1 <= len(row["reason"]) <= 512
                    or not row["reason"].strip()):
                raise ValueError("invalid matrix dimension evidence")
        indexed[key] = dimensions

    def aggregate(verdicts):
        for state in ("FAIL", "BLOCKED", "NOT RUN", "PASS"):
            if state in verdicts:
                return state
        return "NOT APPLICABLE"

    cells = []
    for key in keys:
        scope = dict(zip(("runtime_version", "data_version", "peer_version"), key),
                     configuration=configuration)
        dimensions = {}
        for dimension in DIMENSIONS:
            row = indexed.get(key, {}).get(dimension)
            dimensions[dimension] = {
                **scope, "dimension": dimension,
                **(dict(row, origin="PINNED SUPPLIED RECORD") if row is not None else {
                    "applicability": "UNRESOLVED", "verdict": "NOT RUN",
                    "evidence_id": None, "reason": "No scoped evidence supplied",
                    "origin": "NOT SUPPLIED"}),
            }
        cells.append({**scope, "dimensions": dimensions,
                      "aggregate": aggregate([r["verdict"] for r in dimensions.values()])})
    report = {"schema": "zarc.version-compatibility-matrix/1",
              "cells": cells, "configuration": configuration,
              "aggregate": aggregate([c["aggregate"] for c in cells]),
              "evidence_sha256": expected_sha256,
              "independent_peer": "NOT RUN", "acceptance": "NOT RUN"}
    return {"report": report, "sha256": _digest(report)}
