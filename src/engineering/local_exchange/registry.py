"""Versioned schema registry with explicit incompatibility behaviour."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import re

from .serialization import load_json, sha256_file
from .json_schema import SchemaDefinitionError, validate
from engineering.output_policy import require_checkout


class SchemaError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ResolvedSchema:
    name: str
    schema_id: str
    version: str
    path: Path
    schema: dict
    sha256: str


class SchemaRegistry:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else require_checkout(__file__) / "interfaces" / "schemas" / "local-engineering"
        registry_path = self.root / "registry.json"
        if not registry_path.exists():
            raise SchemaError("SCHEMA_REGISTRY_MISSING", f"schema registry not found: {registry_path}")
        self.registry = load_json(registry_path)
        if self.registry.get("schema") != "zarc.schema-registry/1.0.0":
            raise SchemaError("SCHEMA_REGISTRY_INVALID", "unexpected schema registry format")
        self._cache: dict[str, ResolvedSchema] = {}

    def resolve(self, schema_id: str) -> ResolvedSchema:
        if schema_id in self._cache:
            return self._cache[schema_id]
        if not isinstance(schema_id, str) or "/" not in schema_id:
            raise SchemaError("SCHEMA_INCOMPATIBLE", f"invalid schema identifier: {schema_id!r}")
        name, version = schema_id.rsplit("/", 1)
        key = name[5:] if name.startswith("zarc.") else name
        entry = self.registry.get("schemas", {}).get(key)
        if not entry:
            raise SchemaError("SCHEMA_UNKNOWN", f"unknown schema: {schema_id}")
        try:
            major = int(version.split(".")[0])
        except ValueError as exc:
            raise SchemaError("SCHEMA_INCOMPATIBLE", f"invalid schema version: {schema_id}") from exc
        if major not in entry.get("supported_major", []):
            raise SchemaError(
                "SCHEMA_INCOMPATIBLE",
                f"{schema_id} has unsupported major version {major}; "
                f"supported major(s): {entry.get('supported_major')}",
            )
        if version != entry.get("current"):
            raise SchemaError(
                "SCHEMA_UNSUPPORTED",
                f"{schema_id} is not the supported version {name}/{entry.get('current')}",
            )
        path = self.root / entry["file"]
        schema = load_json(path)
        if schema.get("$id") != schema_id:
            raise SchemaError(
                "SCHEMA_ID_MISMATCH",
                f"{path.name} declares $id {schema.get('$id')!r}, expected {schema_id!r}",
            )
        try:
            validate({}, schema)
        except SchemaDefinitionError as exc:
            raise SchemaError("SCHEMA_DEFINITION_INVALID", f"{path.name}: {exc}") from exc
        resolved = ResolvedSchema(
            name=key,
            schema_id=schema_id,
            version=version,
            path=path,
            schema=schema,
            sha256=sha256_file(path),
        )
        self._cache[schema_id] = resolved
        return resolved

    def all_schemas(self) -> dict[str, ResolvedSchema]:
        for key, entry in self.registry.get("schemas", {}).items():
            self.resolve(f"zarc.{key}/{entry['current']}")
        return dict(self._cache)


OPERATION_CONTRACT_SCHEMA_ID = "zarc.external-operation-contract/1.0.0"
OPERATION_CONTRACT_CURRENT = "1.0.0"
OPERATION_CONTRACT_SUPPORTED_MAJOR = (1,)
_NAME_PATTERN = "^[A-Za-z][A-Za-z0-9._-]{0,63}$"

# Every external operation declares its type, unit, authorized role, bounds,
# response and physical-effect semantics. The contract describes those
# semantics; it never confers raw hardware authority (ZARC-SYS-003): the
# actuation_authority constant is false for every conforming record.
OPERATION_CONTRACT_DEFINITION: dict = {
    "$id": OPERATION_CONTRACT_SCHEMA_ID,
    "title": "ZARC external operation contract",
    "type": "object",
    "additionalProperties": False,
    "required": ["schema", "operation", "type", "unit", "authorized_role", "bounds",
                 "response", "physical_effect", "contract_version"],
    "properties": {
        "schema": {"const": "zarc.external-operation/1"},
        "operation": {"type": "string", "pattern": _NAME_PATTERN},
        "type": {"enum": ["scalar", "boolean", "enumeration", "structure"]},
        "unit": {"type": "string", "minLength": 1, "maxLength": 32},
        "authorized_role": {"type": "string", "pattern": _NAME_PATTERN},
        "bounds": {
            "type": "object",
            "additionalProperties": False,
            "required": ["minimum", "maximum"],
            "properties": {"minimum": {"type": ["number", "null"]},
                           "maximum": {"type": ["number", "null"]}},
        },
        "response": {
            "type": "object",
            "additionalProperties": False,
            "required": ["completion", "latency_class"],
            "properties": {"completion": {"enum": ["acknowledged",
                                                   "acknowledged_and_confirmed"]},
                           "latency_class": {"enum": ["bounded", "unbounded", "unknown"]}},
        },
        "physical_effect": {
            "type": "object",
            "additionalProperties": False,
            "required": ["class", "actuation_authority"],
            "properties": {"class": {"enum": ["none", "indication", "actuation"]},
                           "actuation_authority": {"const": False}},
        },
        "contract_version": {"type": "string",
                             "pattern": "^[0-9]+\\.[0-9]+\\.[0-9]+$"},
    },
}


def operation_contract() -> dict:
    """Detached copy of the versioned external operation contract definition."""
    return deepcopy(OPERATION_CONTRACT_DEFINITION)


def validate_operation_contract(record: dict) -> dict:
    """Validate one external operation record; never grants hardware authority.

    Major-version incompatibility and unregistered editions are refused before
    field validation, mirroring the registry's schema resolution behaviour.
    """
    if type(record) is not dict:
        raise SchemaError("CONTRACT_INVALID", "operation contract record must be an object")
    version = record.get("contract_version")
    if not isinstance(version, str) or re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) is None:
        raise SchemaError("SCHEMA_INCOMPATIBLE",
                          "operation contract: invalid contract_version")
    major = int(version.split(".")[0])
    if major not in OPERATION_CONTRACT_SUPPORTED_MAJOR:
        raise SchemaError(
            "SCHEMA_INCOMPATIBLE",
            f"external operation contract major version {major} is incompatible; "
            f"supported major(s): {list(OPERATION_CONTRACT_SUPPORTED_MAJOR)}",
        )
    if version != OPERATION_CONTRACT_CURRENT:
        raise SchemaError(
            "SCHEMA_UNSUPPORTED",
            f"external operation contract {version} is not the supported version "
            f"{OPERATION_CONTRACT_CURRENT}",
        )
    errors = validate(record, OPERATION_CONTRACT_DEFINITION)
    if errors:
        raise SchemaError("CONTRACT_INVALID", "; ".join(errors))
    return {"schema_id": OPERATION_CONTRACT_SCHEMA_ID, "contract_version": version,
            "operation": record["operation"],
            "physical_effect_class": record["physical_effect"]["class"],
            "actuation_authority": "NOT CONFERRED BY CONTRACT"}
