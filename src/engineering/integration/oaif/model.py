# SPDX-License-Identifier: Apache-2.0
"""Typed models for the pinned OAIF release and the semantics schemas cannot state.

Field sets are transcribed from the `schemas/*.schema.json` bytes the authority record pins,
NOT from ZARC's own `interfaces/schemas/` directory: those sixteen hand-maintained files are a
separate, still-authoritative ZARC product surface and are neither conformed nor retired by this
package. The transcription is not taken on trust — `tests/test_oaif_model_field_tables.py`
re-derives the derivable module-level tables in this module from the pinned schema bytes and the
pinned `specification/core.md` tables, and fails on drift in either direction: a member this
module still carries that the grammar no longer admits, a member the grammar admits that this
module dropped, and a membership match whose declaration order moved. `DEC_RX`, `RAT_RX` and
`INT_WIDTH_RX` are patterns rather than field lists, so no pinned table states them; that test
pins them by lexical differential instead (nothing they let through is refused by the pinned
range pattern, and `INT_WIDTH_RX` selects exactly the widths `core.md` enumerates). `JSON` is a
typing alias, not a table. The register is enumerated from this module's own source, so a new
hand-transcribed table fails there until it is adjudicated instead of joining an unguarded set.
Not differentially enforced, and not claimed to be: the obligations below the tables — reference
resolution and acyclicity, exact range arithmetic, the profile and facet conflicts — are ZARC's
reading of `core.md` prose rather than field lists, and the facet fields and enum literals that
reading compares against are checked only for still existing in the grammar, so a grammar value
that appears or disappears is a tripwire to be re-read, not an automatic edit to this module.

Structural acceptance is decided by `validate.py`; this module adds the parts a
JSON Schema subset cannot express: named-type reference resolution and
acyclicity, exact range arithmetic, profile facet obligations from
`schemas/profiles.json`, the effect/trust/timing/delivery conflicts of
`specification/core.md` section 4, and the mandatory-extension refusal of
section 6. Findings are returned as a list so a caller can report the whole set
instead of stopping at the first one, mirroring the reference checker's ordering.

Nothing here grants approval: `VALID_CANDIDATE` means the document is a
structurally and semantically well-formed *candidate*, and a non-empty
`required_extensions` still yields `UNSUPPORTED_REQUIRED_EXTENSION`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Iterable, Mapping, Sequence

from engineering.integration.oaif.canonical import digest
from engineering.integration.oaif.validate import ValidationError, validate

JSON = Any
#: `$defs/exactEndpoint` in the pinned `interface.schema.json` is one alternation over an integer,
#: a decimal and a rational spelling. These are those three alternatives, split at the slash
#: because the model needs the numerator and denominator apart, and pinned to the same refusals:
#: no signed zero, no trailing-zero fraction, no denominator of one. The lexical rule lives here
#: once, so `exact_value` adds only the reducedness test a pattern cannot express.
DEC_RX = re.compile(r"(?:0|-?[1-9][0-9]*|-?(?:0|[1-9][0-9]*)\.[0-9]*[1-9])\Z")
RAT_RX = re.compile(r"(-?[1-9][0-9]*)/((?:[2-9]|[1-9][0-9]+))\Z")
INT_WIDTH_RX = re.compile(r"(u?)int(8|16|32|64)\Z")

PRIMITIVES = frozenset(
    {"bool", "unit", "decimal", "rational", "float16", "float32", "float64", "bfloat16"}
    | {f"{prefix}{bits}" for prefix in ("int", "uint") for bits in (8, 16, 32, 64)}
)
NUMERIC = PRIMITIVES - {"bool", "unit"}
TENSOR_ELEMENTS = NUMERIC | {"bool"}
FACET_NAMES = (
    "resource", "timing", "delivery", "state", "trust", "safety", "distribution",
    "adaptation", "ai", "agent", "compute", "robotics", "simulation", "diagnostics",
)
NAMED_TYPE_KINDS = (
    "scalar", "text", "bytes", "record", "enum", "union", "sequence", "array",
    "map", "nullable", "tensor", "external",
)
MEMBER_KINDS = ("property", "operation", "action", "event", "stream")

INTERFACE_FIELDS = (
    "format", "id", "version", "description", "types", "members", "profiles",
    "facets", "extensions", "required_extensions",
)
INTERFACE_REQUIRED = ("format", "id", "version", "description", "members")
BINDING_FIELDS = (
    "format", "id", "version", "status", "contract", "technology",
    "technology_version", "rights", "members",
)
#: `rights` is declared by `binding.schema.json` but absent from its `required` list, so this is
#: the schema's own required tuple rather than an alias of the field tuple.
BINDING_REQUIRED = ("format", "id", "version", "status", "contract", "technology",
                    "technology_version", "members")
BINDING_MEMBER_FIELDS = ("target", "classification", "assumptions", "losses", "evidence_refs")
COMPOSITION_FIELDS = (
    "format", "id", "version", "description", "profiles", "contracts", "components",
    "connections",
)
#: `profiles` is declared by `composition.schema.json` and optional there.
COMPOSITION_REQUIRED = ("format", "id", "version", "description", "contracts", "components",
                        "connections")
COMPONENT_FIELDS = ("provides", "requires")
CONNECTION_FIELDS = ("provider", "consumer", "contract")
VALUE_FIELDS = ("format", "type", "member", "binding", "value")
VALUE_REQUIRED = ("format", "value")
REVIEW_FIELDS = ("format", "contract", "document")
REVIEW_REQUIRED = ("format", "contract", "document")
CONTRACT_PIN_FIELDS = ("id", "version", "sha256")
ARTIFACT_REF_FIELDS = ("uri", "version", "sha256")
REQUIRED_EXTENSION_FIELDS = ("specification", "scope")
RECORD_FIELD_FIELDS = ("type", "required", "description")
RECORD_FIELD_REQUIRED = ("type", "required")
PROFILE_NAMES = (
    "embedded", "realtime", "safety", "secure", "stateful", "stateless", "asynchronous",
    "streaming", "distributed", "adaptive", "ai", "agent", "robotics", "hpc",
    "accelerated", "iot", "cloud", "simulation", "diagnostics",
)

#: variant -> (declared fields, mandatory fields) for `$defs/namedType.oneOf`.
NAMED_TYPE_VARIANTS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "scalar": (("kind", "base", "unit", "range"), ("kind", "base")),
    "text": (("kind", "max_bytes"), ("kind", "max_bytes")),
    "bytes": (("kind", "max_bytes"), ("kind", "max_bytes")),
    "record": (("kind", "fields"), ("kind", "fields")),
    "enum": (("kind", "values"), ("kind", "values")),
    "union": (("kind", "variants"), ("kind", "variants")),
    "sequence": (("kind", "items", "max_items"), ("kind", "items", "max_items")),
    "array": (("kind", "items", "length"), ("kind", "items", "length")),
    "map": (("kind", "values", "max_items", "max_key_bytes"),
            ("kind", "values", "max_items", "max_key_bytes")),
    "nullable": (("kind", "value"), ("kind", "value")),
    "tensor": (("kind", "element", "shape", "layout"), ("kind", "element", "shape", "layout")),
    "external": (("kind", "artifact", "selector", "media_type", "max_bytes"),
                 ("kind", "artifact", "selector", "media_type", "max_bytes")),
}

#: variant -> (declared fields, mandatory fields) for `$defs/member.oneOf`.
MEMBER_VARIANTS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "property": (("kind", "description", "type", "unit", "range", "access", "effect", "outcomes",
                  "availability"), ("kind", "type", "access")),
    "operation": (("kind", "description", "input", "output", "execution", "effect", "errors",
                   "outcomes", "availability"),
                  ("kind", "input", "output", "execution", "effect", "errors")),
    "action": (("kind", "description", "input", "output", "feedback", "effect", "errors",
                "outcomes", "availability"),
               ("kind", "input", "output", "feedback", "effect", "errors")),
    "event": (("kind", "description", "type", "unit", "range", "availability"), ("kind", "type")),
    "stream": (("kind", "description", "type", "unit", "range", "availability"), ("kind", "type")),
}


class ModelError(ValueError):
    """A document does not project onto the model derived from the pinned schema."""


def _check_shape(document: Any, fields: Sequence[str], required: Sequence[str], path: str) -> None:
    if not isinstance(document, Mapping):
        raise ModelError(f"{path}: expected an object, got {type(document).__name__}")
    unknown = sorted(set(document) - set(fields))
    if unknown:
        raise ModelError(f"{path}: undeclared field(s) " + ", ".join(unknown))
    missing = [name for name in required if name not in document]
    if missing:
        raise ModelError(f"{path}: missing field(s) " + ", ".join(missing))


class _Absent:
    __slots__ = ()

    def __repr__(self) -> str:
        return "<absent>"


_ABSENT = _Absent()


def exact_value(text: str, path: str) -> Fraction:
    """Parse an exact decimal or reduced rational endpoint, lexically as declared."""
    if not isinstance(text, str):
        raise ModelError(f"{path}: range endpoints must be quoted exact strings")
    rational = RAT_RX.fullmatch(text)
    if rational:
        value = Fraction(int(rational[1]), int(rational[2]))
        if value.denominator <= 1 or str(value) != text:
            raise ModelError(f"{path}: rational must be reduced, denominator greater than one")
        return value
    if not DEC_RX.fullmatch(text):
        raise ModelError(f"{path}: expected canonical exact decimal or reduced rational string")
    return Fraction(text)


def check_range(endpoints: Sequence[str], base: str, path: str) -> tuple[Fraction, Fraction]:
    """Bound a declared range by the primitive's own domain, exactly."""
    if base not in NUMERIC:
        raise ModelError(f"{path}: range requires a numeric scalar")
    low, high = (exact_value(text, path) for text in endpoints)
    if low > high:
        raise ModelError(f"{path}: range endpoints reversed")
    width = INT_WIDTH_RX.fullmatch(base)
    if width:
        bits = int(width[2])
        floor, ceiling = (0, (1 << bits) - 1) if width[1] else (-(1 << (bits - 1)), (1 << (bits - 1)) - 1)
        if any(value.denominator != 1 or not floor <= value <= ceiling for value in (low, high)):
            raise ModelError(f"{path}: range not representable by {base}")
    return low, high


@dataclass(frozen=True)
class ContractPin:
    id: str
    version: str
    sha256: str

    @classmethod
    def from_document(cls, document: Any, path: str = "contract") -> "ContractPin":
        _check_shape(document, CONTRACT_PIN_FIELDS, CONTRACT_PIN_FIELDS, path)
        return cls(id=document["id"], version=document["version"], sha256=document["sha256"])

    def to_document(self) -> dict[str, Any]:
        return {"id": self.id, "version": self.version, "sha256": self.sha256}


@dataclass(frozen=True)
class ArtifactRef:
    uri: str
    version: str
    sha256: str

    @classmethod
    def from_document(cls, document: Any, path: str = "artifact") -> "ArtifactRef":
        _check_shape(document, ARTIFACT_REF_FIELDS, ARTIFACT_REF_FIELDS, path)
        return cls(uri=document["uri"], version=document["version"], sha256=document["sha256"])

    def to_document(self) -> dict[str, Any]:
        return {"uri": self.uri, "version": self.version, "sha256": self.sha256}


@dataclass(frozen=True)
class RequiredExtension:
    specification: ArtifactRef
    scope: str

    @classmethod
    def from_document(cls, document: Any, path: str) -> "RequiredExtension":
        _check_shape(document, REQUIRED_EXTENSION_FIELDS, REQUIRED_EXTENSION_FIELDS, path)
        return cls(specification=ArtifactRef.from_document(document["specification"],
                                                           path + ".specification"),
                   scope=document["scope"])

    def to_document(self) -> dict[str, Any]:
        return {"specification": self.specification.to_document(), "scope": self.scope}


@dataclass(frozen=True)
class NamedType:
    kind: str
    base: str | None = _ABSENT
    unit: str | None = _ABSENT
    range: tuple[str, str] | None = _ABSENT
    max_bytes: int | None = _ABSENT
    fields: Mapping[str, Mapping[str, Any]] | None = _ABSENT
    values: Mapping[str, int] | str | None = _ABSENT
    variants: Mapping[str, str] | None = _ABSENT
    items: str | None = _ABSENT
    length: int | None = _ABSENT
    max_items: int | None = _ABSENT
    max_key_bytes: int | None = _ABSENT
    value: str | None = _ABSENT
    element: str | None = _ABSENT
    shape: tuple[Any, ...] | None = _ABSENT
    layout: str | None = _ABSENT
    artifact: ArtifactRef | None = _ABSENT
    selector: str | None = _ABSENT
    media_type: str | None = _ABSENT
    declared: tuple[str, ...] = ()

    @classmethod
    def from_document(cls, document: Any, path: str) -> "NamedType":
        if not isinstance(document, Mapping) or not isinstance(document.get("kind"), str):
            raise ModelError(f"{path}: named type must declare a kind")
        kind = document["kind"]
        if kind not in NAMED_TYPE_VARIANTS:
            raise ModelError(f"{path}: unknown named type kind {kind!r}")
        fields, required = NAMED_TYPE_VARIANTS[kind]
        _check_shape(document, fields, required, path)
        built = {name: document[name] for name in fields if name != "kind" and name in document}
        for name in ("range", "shape"):
            if isinstance(built.get(name), list):
                built[name] = tuple(built[name])
        if "artifact" in built:
            built["artifact"] = ArtifactRef.from_document(built["artifact"], path + ".artifact")
        for name in ("fields", "variants"):
            if name in built:
                built[name] = dict(built[name])
        if isinstance(built.get("values"), Mapping):
            built["values"] = dict(built["values"])
        return cls(kind=kind, declared=tuple(sorted(document)), **built)

    def to_document(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind}
        for name in NAMED_TYPE_VARIANTS[self.kind][0]:
            if name == "kind":
                continue
            value = getattr(self, name)
            if value is _ABSENT:
                continue
            if name == "artifact":
                value = value.to_document()
            elif isinstance(value, tuple):
                value = list(value)
            out[name] = value
        return out


@dataclass(frozen=True)
class Member:
    kind: str
    description: str | None = _ABSENT
    type: str | None = _ABSENT
    unit: str | None = _ABSENT
    range: tuple[str, str] | None = _ABSENT
    access: str | None = _ABSENT
    effect: str | None = _ABSENT
    availability: str | None = _ABSENT
    input: str | None = _ABSENT
    output: str | None = _ABSENT
    execution: str | None = _ABSENT
    feedback: str | None = _ABSENT
    errors: Mapping[str, str] | None = _ABSENT
    declared: tuple[str, ...] = ()

    @classmethod
    def from_document(cls, document: Any, path: str) -> "Member":
        if not isinstance(document, Mapping) or not isinstance(document.get("kind"), str):
            raise ModelError(f"{path}: member must declare a kind")
        kind = document["kind"]
        if kind not in MEMBER_VARIANTS:
            raise ModelError(f"{path}: unknown member kind {kind!r}")
        fields, required = MEMBER_VARIANTS[kind]
        _check_shape(document, fields, required, path)
        built = {name: document[name] for name in fields if name != "kind" and name in document}
        if isinstance(built.get("range"), list):
            built["range"] = tuple(built["range"])
        if "errors" in built:
            built["errors"] = dict(built["errors"])
        return cls(kind=kind, declared=tuple(sorted(document)), **built)

    def to_document(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind}
        for name in MEMBER_VARIANTS[self.kind][0]:
            if name == "kind":
                continue
            value = getattr(self, name)
            if value is _ABSENT:
                continue
            out[name] = list(value) if isinstance(value, tuple) else value
        return out

    @property
    def declared_effect(self) -> str:
        return "read_only" if self.effect is _ABSENT or self.effect is None else str(self.effect)

    @property
    def required(self) -> bool:
        return self.availability is _ABSENT or self.availability != "optional"


@dataclass(frozen=True)
class Profile:
    name: str
    required_facets: tuple[str, ...]

    @classmethod
    def from_registry(cls, name: str, entry: Mapping[str, Any]) -> "Profile":
        return cls(name=name, required_facets=tuple(entry["required_facets"]))


def profile_registry(record: Mapping[str, Any]) -> dict[str, Profile]:
    """Project `schemas/profiles.json`; `core` is implicit and never listed."""
    if record.get("format") != "oaif.profiles/4.0.0":
        raise ModelError(f"profiles: format must be 'oaif.profiles/4.0.0', got {record.get('format')!r}")
    if record.get("core") != "implicit":
        raise ModelError(f"profiles: core must be 'implicit', got {record.get('core')!r}")
    raw = record.get("profiles")
    if not isinstance(raw, Mapping) or not raw:
        raise ModelError("profiles: profiles map must be non-empty")
    return {name: Profile.from_registry(name, entry) for name, entry in sorted(raw.items())}


@dataclass(frozen=True)
class Interface:
    format: str
    id: str
    version: str
    description: str
    members: Mapping[str, Member]
    types: Mapping[str, NamedType] = field(default_factory=dict)
    profiles: tuple[str, ...] = ()
    facets: Mapping[str, Any] = field(default_factory=dict)
    extensions: Mapping[str, Any] = field(default_factory=dict)
    required_extensions: Mapping[str, RequiredExtension] = field(default_factory=dict)
    document: Mapping[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_document(cls, document: Any) -> "Interface":
        _check_shape(document, INTERFACE_FIELDS, INTERFACE_REQUIRED, "$")
        types = {name: NamedType.from_document(spec, f"types.{name}")
                 for name, spec in (document.get("types") or {}).items()}
        members = {name: Member.from_document(spec, f"members.{name}")
                   for name, spec in document["members"].items()}
        required = {name: RequiredExtension.from_document(entry, f"required_extensions.{name}")
                    for name, entry in (document.get("required_extensions") or {}).items()}
        return cls(
            format=document["format"], id=document["id"], version=document["version"],
            description=document["description"], members=members, types=types,
            profiles=tuple(document.get("profiles") or ()),
            facets=dict(document.get("facets") or {}),
            extensions=dict(document.get("extensions") or {}),
            required_extensions=required, document=dict(document),
        )

    def to_document(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "format": self.format, "id": self.id, "version": self.version,
            "description": self.description,
            "members": {name: member.to_document() for name, member in self.members.items()},
        }
        if self.document.get("types") is not None:
            out["types"] = {name: spec.to_document() for name, spec in self.types.items()}
        if self.document.get("profiles") is not None:
            out["profiles"] = list(self.profiles)
        if self.document.get("facets") is not None:
            out["facets"] = dict(self.facets)
        if self.document.get("extensions") is not None:
            out["extensions"] = dict(self.extensions)
        if self.document.get("required_extensions") is not None:
            out["required_extensions"] = {name: entry.to_document()
                                          for name, entry in self.required_extensions.items()}
        return out

    @property
    def digest(self) -> str:
        return digest(dict(self.document))


@dataclass(frozen=True)
class ValueDocument:
    format: str
    value: JSON
    type: str | None = _ABSENT
    member: str | None = _ABSENT

    @classmethod
    def from_document(cls, document: Any) -> "ValueDocument":
        _check_shape(document, VALUE_FIELDS, VALUE_REQUIRED, "$")
        if ("type" in document) == ("member" in document):
            raise ModelError("$: oneOf violated; declare exactly one of 'type' or 'member'")
        return cls(format=document["format"], value=document["value"],
                   type=document.get("type", _ABSENT), member=document.get("member", _ABSENT))

    def to_document(self) -> dict[str, Any]:
        out: dict[str, Any] = {"format": self.format, "value": self.value}
        for name in ("type", "member"):
            value = getattr(self, name)
            if value is not _ABSENT:
                out[name] = value
        return out


@dataclass(frozen=True)
class BindingMember:
    target: str | None
    classification: str
    assumptions: tuple[str, ...]
    losses: tuple[str, ...]
    evidence_refs: tuple[str, ...]

    @classmethod
    def from_document(cls, document: Any, path: str) -> "BindingMember":
        _check_shape(document, BINDING_MEMBER_FIELDS, BINDING_MEMBER_FIELDS, path)
        return cls(target=document["target"], classification=document["classification"],
                   assumptions=tuple(document["assumptions"]), losses=tuple(document["losses"]),
                   evidence_refs=tuple(document["evidence_refs"]))

    def to_document(self) -> dict[str, Any]:
        return {"target": self.target, "classification": self.classification,
                "assumptions": list(self.assumptions), "losses": list(self.losses),
                "evidence_refs": list(self.evidence_refs)}


@dataclass(frozen=True)
class Binding:
    format: str
    id: str
    version: str
    status: str
    contract: ContractPin
    technology: str
    technology_version: str
    members: Mapping[str, BindingMember]
    document: Mapping[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_document(cls, document: Any) -> "Binding":
        _check_shape(document, BINDING_FIELDS, BINDING_REQUIRED, "$")
        return cls(
            format=document["format"], id=document["id"], version=document["version"],
            status=document["status"],
            contract=ContractPin.from_document(document["contract"], "contract"),
            technology=document["technology"], technology_version=document["technology_version"],
            members={name: BindingMember.from_document(entry, f"members.{name}")
                     for name, entry in document["members"].items()},
            document=dict(document),
        )

    def to_document(self) -> dict[str, Any]:
        return {
            "format": self.format, "id": self.id, "version": self.version,
            "status": self.status, "contract": self.contract.to_document(),
            "technology": self.technology, "technology_version": self.technology_version,
            "members": {name: entry.to_document() for name, entry in self.members.items()},
        }


@dataclass(frozen=True)
class Component:
    provides: tuple[str, ...]
    requires: tuple[str, ...]

    @classmethod
    def from_document(cls, document: Any, path: str) -> "Component":
        _check_shape(document, COMPONENT_FIELDS, COMPONENT_FIELDS, path)
        return cls(provides=tuple(document["provides"]), requires=tuple(document["requires"]))

    def to_document(self) -> dict[str, Any]:
        return {"provides": list(self.provides), "requires": list(self.requires)}


@dataclass(frozen=True)
class Connection:
    provider: str
    consumer: str
    contract: str

    @classmethod
    def from_document(cls, document: Any, path: str) -> "Connection":
        _check_shape(document, CONNECTION_FIELDS, CONNECTION_FIELDS, path)
        return cls(provider=document["provider"], consumer=document["consumer"],
                   contract=document["contract"])

    def to_document(self) -> dict[str, Any]:
        return {"provider": self.provider, "consumer": self.consumer, "contract": self.contract}


@dataclass(frozen=True)
class Composition:
    format: str
    id: str
    version: str
    description: str
    contracts: Mapping[str, ContractPin]
    components: Mapping[str, Component]
    connections: tuple[Connection, ...]
    document: Mapping[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_document(cls, document: Any) -> "Composition":
        _check_shape(document, COMPOSITION_FIELDS, COMPOSITION_REQUIRED, "$")
        return cls(
            format=document["format"], id=document["id"], version=document["version"],
            description=document["description"],
            contracts={alias: ContractPin.from_document(pin, f"contracts.{alias}")
                       for alias, pin in document["contracts"].items()},
            components={name: Component.from_document(entry, f"components.{name}")
                        for name, entry in document["components"].items()},
            connections=tuple(Connection.from_document(edge, f"connections[{position}]")
                              for position, edge in enumerate(document["connections"])),
            document=dict(document),
        )

    def to_document(self) -> dict[str, Any]:
        return {
            "format": self.format, "id": self.id, "version": self.version,
            "description": self.description,
            "contracts": {alias: pin.to_document() for alias, pin in self.contracts.items()},
            "components": {name: part.to_document() for name, part in self.components.items()},
            "connections": [edge.to_document() for edge in self.connections],
        }


@dataclass(frozen=True)
class ReviewPayload:
    format: str
    contract: ContractPin
    document: ValueDocument

    @classmethod
    def from_document(cls, document: Any) -> "ReviewPayload":
        _check_shape(document, REVIEW_FIELDS, REVIEW_REQUIRED, "$")
        return cls(format=document["format"],
                   contract=ContractPin.from_document(document["contract"], "contract"),
                   document=ValueDocument.from_document(document["document"]))

    def to_document(self) -> dict[str, Any]:
        return {"format": self.format, "contract": self.contract.to_document(),
                "document": self.document.to_document()}

    @staticmethod
    def pin(interface: Mapping[str, Any]) -> dict[str, Any]:
        return {"id": interface["id"], "version": interface["version"], "sha256": digest(interface)}


def _type_references(spec: NamedType) -> tuple[str, ...]:
    if spec.kind == "scalar":
        return (str(spec.base),)
    if spec.kind == "record":
        return tuple(entry["type"] for entry in spec.fields.values())
    if spec.kind == "union":
        return tuple(spec.variants.values())
    if spec.kind in ("sequence", "array"):
        return (str(spec.items),)
    if spec.kind == "map":
        return (str(spec.values),)
    if spec.kind == "nullable":
        return (str(spec.value),)
    if spec.kind == "tensor":
        return (str(spec.element),)
    return ()


def _named_base(name: str, types: Mapping[str, NamedType]) -> str:
    """Follow a scalar alias to the primitive it names; anything else is its own base."""
    seen: set[str] = set()
    while name in types and name not in seen:
        seen.add(name)
        spec = types[name]
        if spec.kind != "scalar":
            return name
        name = str(spec.base)
    return name


def profile_findings(profiles: Iterable[str], facets: Mapping[str, Any],
                     registry: Mapping[str, Profile]) -> list[str]:
    findings: list[str] = []
    for name in sorted(set(profiles)):
        if name not in registry:
            findings.append(f"profiles.{name}: undeclared profile")
            continue
        missing = set(registry[name].required_facets) - set(facets)
        if missing:
            findings.append(f"profiles.{name}: missing facet(s) " + ", ".join(sorted(missing)))
    return findings


def interface_findings(
    document: Mapping[str, Any],
    registry: Mapping[str, Profile],
    *,
    allow_unadmitted: bool = False,
) -> list[str]:
    """Every semantic objection to a structurally valid interface, in reference order."""
    findings: list[str] = []
    try:
        types = {name: NamedType.from_document(spec, f"types.{name}")
                 for name, spec in (document.get("types") or {}).items()}
        members = {name: Member.from_document(spec, f"members.{name}")
                   for name, spec in (document.get("members") or {}).items()}
    except ModelError as exc:
        return [str(exc)]
    facets = document.get("facets") or {}
    profiles = set(document.get("profiles") or ())
    extensions = document.get("extensions") or {}
    required = document.get("required_extensions") or {}

    if "members" in document and not members:
        findings.append("members: at least one interaction is required")
    if not set(required) <= set(extensions):
        findings.append("required_extensions: a mandatory extension needs matching extension data")
    reserved = PRIMITIVES & set(types)
    if reserved:
        findings.append("types: primitive name reserved: " + ", ".join(sorted(reserved)))

    heights: dict[str, int] = {}
    visiting: list[str] = []

    def resolve(name: str, path: str, depth: int = 0) -> int:
        if name in PRIMITIVES:
            return 0
        if name not in types:
            findings.append(f"{path}: unresolved type {name}")
            return 0
        if name in visiting:
            findings.append(f"{path}: recursive type {name} via " + " -> ".join(visiting + [name]))
            return 0
        if depth + heights.get(name, 1) > 64:
            findings.append(f"{path}: named-type path exceeds 64 nodes")
            return 0
        if name in heights:
            return heights[name]
        visiting.append(name)
        height = 1
        for child in _type_references(types[name]):
            height = max(height, 1 + resolve(child, f"types.{name}", depth + 1))
        visiting.pop()
        heights[name] = height
        return height

    for name, spec in sorted(types.items()):
        path = f"types.{name}"
        before = len(findings)
        resolve(name, path)
        if len(findings) > before:
            continue
        if spec.kind == "enum" and len(set(spec.values.values())) != len(spec.values):
            findings.append(f"{path}: duplicate enum code")
        if spec.kind == "scalar" and spec.range is not _ABSENT:
            try:
                check_range(tuple(spec.range), str(spec.base), path + ".range")
            except ModelError as exc:
                findings.append(str(exc))

    for name, member in sorted(members.items()):
        path = f"members.{name}"
        for key in ("type", "input", "output", "feedback"):
            ref = getattr(member, key)
            if ref is not _ABSENT and ref is not None:
                resolve(str(ref), f"{path}.{key}")
        if member.errors is not _ABSENT:
            for error, ref in sorted(member.errors.items()):
                resolve(str(ref), f"{path}.errors.{error}")
        if member.type is not _ABSENT and (member.unit is not _ABSENT or member.range is not _ABSENT):
            alias = types.get(str(member.type))
            base = _named_base(str(member.type), types)
            if base not in NUMERIC:
                findings.append(f"{path}: unit/range requires a numeric scalar")
            if member.unit is not _ABSENT and alias is not None and alias.unit is not _ABSENT \
                    and member.unit != alias.unit:
                findings.append(f"{path}: member unit conflicts with the named type")
            if member.range is not _ABSENT:
                try:
                    low, high = check_range(tuple(member.range), base, path + ".range")
                    if alias is not None and alias.range is not _ABSENT:
                        floor, ceiling = check_range(tuple(alias.range), base, path + ".type_range")
                        if low < floor or high > ceiling:
                            findings.append(f"{path}: member range widens the named type range")
                except ModelError as exc:
                    findings.append(str(exc))
        effect = member.declared_effect
        if member.kind == "property":
            if member.access == "read" and member.effect is not _ABSENT and effect != "read_only":
                findings.append(f"{path}: a read-only property cannot declare a write effect")
            if member.access != "read" and effect == "read_only":
                findings.append(f"{path}: a writable property needs logical_write or physical effect")
        if effect != "read_only" and "trust" not in facets:
            findings.append(f"{path}: an effectful member needs an explicit trust facet")
        if effect == "physical" and not {"safety", "timing"} <= set(facets):
            findings.append(f"{path}: a physical effect needs safety and timing facets")
        if (member.kind == "action" or member.execution == "async") and "delivery" not in facets:
            findings.append(f"{path}: an asynchronous member needs a delivery facet")

    findings.extend(profile_findings(profiles, facets, registry))
    if {"stateful", "stateless"} <= profiles:
        findings.append("profiles: stateful and stateless conflict")
    for name in ("stateful", "stateless"):
        if name in profiles:
            mode = (facets.get("state") or {}).get("mode")
            if mode != name:
                findings.append(f"facets.state.mode: must be {name}")
    if "streaming" in profiles and not any(m.kind == "stream" for m in members.values()):
        findings.append("profiles.streaming: requires a stream member")
    resource = facets.get("resource")
    if "embedded" in profiles and resource and resource.get("allocation") == "dynamic":
        findings.append("facets.resource.allocation: embedded needs static or bounded allocation")
    timing = facets.get("timing")
    if timing:
        jitter, period = timing.get("jitter_ns"), timing.get("period_ns")
        if period is not None and jitter is not None and int(jitter) > int(period):
            findings.append("facets.timing.jitter_ns: cannot exceed period_ns")
        physical = any(m.declared_effect == "physical" for m in members.values())
        if timing.get("class") == "best_effort" and (
            "realtime" in profiles or "safety" in profiles or physical
        ):
            findings.append("facets.timing.class: cannot be best effort for realtime, "
                            "safety or physical effect obligations")
        distribution = facets.get("distribution")
        if timing.get("class") == "hard" and distribution:
            if distribution.get("discovery") == "dynamic":
                findings.append("facets.distribution.discovery: dynamic discovery is forbidden "
                                "on a hard real-time contract")
            if distribution.get("connectivity") in ("intermittent", "offline") \
                    and distribution.get("partition") != "local_fallback":
                findings.append("facets.distribution.partition: hard real-time intermittent or "
                                "offline connectivity needs local fallback")
    trust = facets.get("trust")
    if "secure" in profiles:
        if not trust:
            findings.append("facets.trust: secure profile needs a trust facet")
        elif not trust.get("integrity") or trust.get("revocation") != "required":
            findings.append("facets.trust: secure profile requires integrity and required revocation")
    effectful = any(m.declared_effect != "read_only" for m in members.values())
    if effectful and trust is not None and not trust.get("integrity"):
        findings.append("facets.trust.integrity: an effectful member requires integrity")
    delivery = facets.get("delivery")
    if delivery and delivery.get("history", 0) > delivery.get("queue_depth", 0):
        findings.append("facets.delivery.history: cannot exceed queue_depth")
    state = facets.get("state")
    if state and state.get("mode") == "stateful":
        states = set(state["states"])
        if state["initial"] not in states:
            findings.append("facets.state.initial: unknown initial state")
        system_events = set(state["system_events"])
        if set(members) & system_events:
            findings.append("facets.state.system_events: system event shadows a member")
        triggers = set(members) | system_events
        seen: set[tuple[str, str]] = set()
        for position, edge in enumerate(state["transitions"]):
            key = (edge["from"], edge["trigger"])
            if edge["from"] not in states or edge["to"] not in states \
                    or edge["trigger"] not in triggers:
                findings.append(f"facets.state.transitions[{position}]: unknown state or trigger")
            if edge["trigger"] in members and not members[edge["trigger"]].required:
                findings.append(f"facets.state.transitions[{position}]: an optional member cannot "
                                "trigger a required state transition")
            if key in seen:
                findings.append(f"facets.state.transitions[{position}]: ambiguous transition")
            seen.add(key)
    adaptation = facets.get("adaptation")
    if adaptation and ((adaptation["mode"] == "static") != (not adaptation["allowed_changes"])):
        findings.append("facets.adaptation: static needs no allowed changes; "
                        "approved_only needs a permitted change")
    agent = facets.get("agent")
    if agent:
        for exposed in agent["exposed_members"]:
            if exposed not in members:
                findings.append(f"facets.agent.exposed_members: unknown member {exposed}")
            elif agent["approval"] == "read_only" and members[exposed].declared_effect != "read_only":
                findings.append("facets.agent.approval: a read-only agent cannot expose "
                                f"the effectful member {exposed}")
    compute = facets.get("compute")
    if compute:
        if compute["transfer"] != "copied" and (compute["synchronization"] == "none"
                                               or compute["lifetime"] == "copied"):
            findings.append("facets.compute: borrowed or shared buffers need explicit "
                            "synchronization and lifetime")
        if compute["transfer"] == "copied" and compute["lifetime"] != "copied":
            findings.append("facets.compute: a copied buffer needs the copied lifetime")
    robotics = facets.get("robotics")
    if robotics and robotics["reference_frame"] not in robotics["frames"]:
        findings.append("facets.robotics.reference_frame: reference frame undeclared")
    simulation = facets.get("simulation")
    if simulation:
        clock = (timing or {}).get("clock") or {}
        agree = (simulation["time_mode"] == "virtual") == (clock.get("kind") == "simulation")
        if not timing or not agree:
            findings.append("facets.simulation.time_mode: simulation time mode and the timing "
                            "clock kind must agree")
    if required and not allow_unadmitted:
        findings.append("required_extensions: UNSUPPORTED_REQUIRED_EXTENSION: "
                        + ", ".join(sorted(required)))
    return findings


def inspect_interface(document: Mapping[str, Any], registry: Mapping[str, Profile]) -> dict[str, Any]:
    """The reference checker's inspection result: candidate status plus unassessed claims."""
    findings = interface_findings(document, registry, allow_unadmitted=True)
    required = sorted(document.get("required_extensions") or {})
    external = sorted(name for name, spec in (document.get("types") or {}).items()
                      if spec.get("kind") == "external")
    status = ("UNSUPPORTED_REQUIRED_EXTENSION" if required
              else "INVALID_CANDIDATE" if findings else "VALID_CANDIDATE")
    return {"status": status, "sha256": digest(dict(document)),
            "profiles": list(document.get("profiles") or []),
            "unadmitted_required_extensions": required, "external_types": external,
            "external_semantics": "NOT_ASSESSED" if external else "NOT_DECLARED",
            "runtime_conformance": "NOT_ASSESSED", "findings": findings}


def binding_findings(interface: Mapping[str, Any], binding: Mapping[str, Any]) -> list[str]:
    """Cross-document obligations of a binding against its exact interface source."""
    findings: list[str] = []
    pin = {"id": interface["id"], "version": interface["version"], "sha256": digest(dict(interface))}
    if binding.get("contract") != pin:
        findings.append("binding.contract: reference does not match the exact source")
    members = binding.get("members") or {}
    if set(members) != set(interface["members"]):
        missing = sorted(set(interface["members"]) - set(members))
        extra = sorted(set(members) - set(interface["members"]))
        if missing:
            findings.append("binding.members: unmapped " + ", ".join(missing))
        if extra:
            findings.append("binding.members: unknown " + ", ".join(extra))
    for name, raw in sorted(members.items()):
        entry = BindingMember.from_document(raw, f"binding.members.{name}")
        path = f"binding.members.{name}"
        if entry.classification == "unsupported":
            if entry.target is not None:
                findings.append(f"{path}: an unsupported mapping must not advertise a target")
        elif entry.target is None:
            findings.append(f"{path}: a mapping requires a target")
        if entry.classification in ("exact", "conditional") and not entry.evidence_refs:
            findings.append(f"{path}: exact/conditional proposals need an evidence reference")
        if entry.classification == "conditional" and not entry.assumptions:
            findings.append(f"{path}: a conditional mapping needs assumptions")
        if entry.classification == "lossy" and not entry.losses:
            findings.append(f"{path}: a lossy mapping must enumerate the loss")
        if entry.classification in ("exact", "conditional") and entry.losses:
            findings.append(f"{path}: a mapping with loss cannot claim exact equivalence")
    return findings


def binding_disposition(interface: Mapping[str, Any], binding: Mapping[str, Any]) -> dict[str, Any]:
    """Classify a structurally valid binding as blocked or review-pending."""
    blocked: list[str] = []
    degraded: list[str] = []
    for name, raw in sorted((binding.get("members") or {}).items()):
        entry = BindingMember.from_document(raw, f"binding.members.{name}")
        if entry.classification not in ("unsupported", "lossy"):
            continue
        availability = (interface["members"].get(name) or {}).get("availability", "required")
        (blocked if availability == "required" else degraded).append(name)
    return {"status": "VALID_REVIEW_RECORD",
            "disposition": "REQUIRED_MAPPING_BLOCKED" if blocked else "REVIEW_REQUIRED",
            "blocked_required_members": blocked, "degraded_optional_members": degraded,
            "wire_equivalence": "NOT_ASSESSED"}


def composition_findings(
    composition: Mapping[str, Any],
    contracts: Sequence[Mapping[str, Any]],
    *,
    digest_of=None,
) -> list[str]:
    """Cross-document obligations of a composition against its pinned contracts."""
    digest_of = digest_of or digest
    findings: list[str] = []
    pins = composition.get("contracts") or {}
    components = composition.get("components") or {}
    identities = [(pin["id"], pin["version"], pin["sha256"]) for pin in pins.values()]
    if len({(i, v) for i, v, _ in identities}) != len(identities):
        findings.append("contracts: the same id and version cannot pin conflicting digests")
    if len(set(identities)) != len(identities):
        findings.append("contracts: an exact contract may have only one alias")
    if len(contracts) > 128:
        findings.append("contracts: too many supplied contracts")
    supplied = set()
    for document in contracts:
        identity = (document["id"], document["version"], digest_of(dict(document)))
        if identity in supplied:
            findings.append("contracts: duplicate supplied contract")
        supplied.add(identity)
    if supplied != set(identities):
        findings.append("contracts: supply exactly the documents matching all pinned contracts")
    used: set[str] = set()
    required: set[tuple[str, str]] = set()
    for name, component in sorted(components.items()):
        part = Component.from_document(component, f"components.{name}")
        roles = set(part.provides) | set(part.requires)
        if not roles or not roles <= set(pins):
            findings.append(f"components.{name}: needs at least one known contract role")
        used.update(roles)
        required.update((name, alias) for alias in part.requires)
    if used != set(pins):
        findings.append("contracts: every pinned contract needs a component role")
    resolved: set[tuple[str, str]] = set()
    for position, raw in enumerate(composition.get("connections") or ()):
        edge = Connection.from_document(raw, f"connections[{position}]")
        provider = components.get(edge.provider)
        consumer = components.get(edge.consumer)
        if provider is None or consumer is None or edge.contract not in pins:
            findings.append(f"connections[{position}]: unknown component or contract alias")
            continue
        if edge.contract not in (provider["provides"] or ()) \
                or edge.contract not in (consumer["requires"] or ()):
            findings.append(f"connections[{position}]: connection must match provider "
                            "and consumer roles")
        resolved.add((edge.consumer, edge.contract))
    for consumer, alias in sorted(required - resolved):
        findings.append(f"connections: {consumer} requires {alias} with no provider connection")
    return findings


def load_interface(document: Any, schema: Mapping[str, Any], registry: Mapping[str, Profile],
                   *, path: str = "document", allow_unadmitted: bool = False) -> Interface:
    """Structural then semantic admission of one interface document."""
    errors = validate(document, schema, location="$")
    if errors:
        raise ValidationError(path, errors)
    findings = interface_findings(document, registry, allow_unadmitted=allow_unadmitted)
    if findings:
        raise ValidationError(path, findings)
    return Interface.from_document(document)


PROJECTED: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "interface": (INTERFACE_FIELDS, INTERFACE_REQUIRED),
    "binding": (BINDING_FIELDS, BINDING_REQUIRED),
    "composition": (COMPOSITION_FIELDS, COMPOSITION_REQUIRED),
    "value": (VALUE_FIELDS, VALUE_REQUIRED),
    "review_payload": (REVIEW_FIELDS, REVIEW_REQUIRED),
}

__all__ = ["ARTIFACT_REF_FIELDS", "BINDING_FIELDS", "BINDING_MEMBER_FIELDS", "BINDING_REQUIRED",
           "COMPOSITION_FIELDS", "COMPONENT_FIELDS", "COMPOSITION_REQUIRED", "CONNECTION_FIELDS",
           "CONTRACT_PIN_FIELDS", "DEC_RX", "FACET_NAMES", "INTERFACE_FIELDS", "INTERFACE_REQUIRED",
           "INT_WIDTH_RX", "JSON", "MEMBER_KINDS", "MEMBER_VARIANTS", "ModelError",
           "NAMED_TYPE_KINDS", "NAMED_TYPE_VARIANTS", "NUMERIC", "PRIMITIVES", "Profile",
           "PROFILE_NAMES", "PROJECTED", "RECORD_FIELD_FIELDS", "RECORD_FIELD_REQUIRED",
           "REVIEW_FIELDS", "REVIEW_REQUIRED", "RAT_RX", "TENSOR_ELEMENTS", "Binding",
           "BindingMember", "Component", "Composition", "Connection", "ContractPin",
           "ArtifactRef", "Interface", "NamedType", "Member", "RequiredExtension",
           "ValueDocument", "ReviewPayload", "binding_disposition", "binding_findings",
           "check_range", "composition_findings", "exact_value", "inspect_interface",
           "interface_findings", "load_interface", "profile_findings", "profile_registry"]
