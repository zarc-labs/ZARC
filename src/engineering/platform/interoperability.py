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

    def import_observation(self, records: dict, *, authority: str, timestamp_ns: int):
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
        report["verdicts"]["data_semantics"] = "BLOCKED" if losses else "PASS"
        report["aggregate"] = "BLOCKED" if losses else "NOT RUN"
        encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return {"report": report, "sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest()}
