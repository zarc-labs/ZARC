# SPDX-License-Identifier: Apache-2.0
"""Candidate OAIF 2.0.0 contract validation for the quarantined consumer path.

Scope and honesty statement
---------------------------
This module is a *consumer-side* validator for the OAIF 2.0.0 review candidate.
It enforces the structural closure and the semantic refusals that a consumer
must not waive, and it stops there: it does not reproduce the reference tool's
whole obligation set, it grants no admission, and every result it returns is
carried with ``release_eligibility`` and ``qualification`` fields that say so.
Where a rule is delegated, :data:`DELEGATED_RULES` records it in prose: it names
the facet-internal combinations the pinned reference checker enforces and this
module does not re-implement, and it carries no rule id, so it is not a per-id
delegation register. What each enforced id actually does is measured by
``tests/test_oaif200_contract_rule_matrix.py``, which carries one instrument per
rule id raised below -- a committed candidate contract that passes, then the
single-field perturbation that triggers the refusal, asserted by id, prose and
location. No test in this repository compares a verdict against the reference
tool's own output, and none claims to: the reference tool remains the authority,
which is why every record this module returns carries ``release_eligibility`` and
``qualification`` fields stating the limit.

Enforced here, because waiving any of them would let a candidate contract be
silently over-read:

* closed objects everywhere except ``extensions.*`` payloads (OAIF2-004/005),
* the ``oaif/2.0.0`` format dialect, reverse-domain identity and
  no-leading-zero semver version (OAIF2-005),
* the five member kinds only, with no invented ``direction`` field and state as
  a facet rather than a kind (OAIF2-009/014),
* the closed type system: 16 primitives, 12 named-type kinds, unresolved and
  recursive references refused, depth bounded at 64 (OAIF2-006/007),
* exact quantities as strings, with ``-0``, trailing-zero decimals and
  unreduced rationals refused, and range endpoints ordered and representable
  for their integer base (OAIF2-008),
* member availability defaulting to ``required`` (OAIF2-034),
* ``required_extensions`` refusing the whole contract, since no extension is
  admitted at this revision (OAIF2-033),
* ``external`` types being reported but never resolved or executed
  (OAIF2-029, ``external_semantics`` stays ``NOT_ASSESSED``),
* profile obligations, contradictions and the facet consequences of effects and
  asynchronous members (OAIF2-011/012/013/015/016/028).
"""
from __future__ import annotations

import re

from engineering.integration.oaif_candidate.source import (
    SAFE_INT,
    SourceError,
    check_tree,
    load_source,
)
# The authority record and the gate that keeps it unpinned are read from the resolver that
# owns them, not restated here. `pin_resolution` is a pure reader: it loads
# docs/governance/oaif-2-0-0-candidate-pin.json, verifies digests and returns named states; it
# writes nothing, applies nothing, fetches nothing and never falls back to a sibling checkout.
# Only its two constants are used below, so this module performs no filesystem read on the
# refusal path.
from engineering.integration.oaif_consumer import pin_resolution

FORMAT_DIALECT = "oaif/2.0.0"

#: Bare ``oaif/<MAJOR.MINOR.PATCH>`` contract dialects that are known to exist and are not the
#: pinned one. Enumerated from the OAIF object store at the observed upstream ``main`` revision
#: -- never from memory -- and recorded with its measurement, its read paths and the reading
#: command in ``docs/governance/oaif-200-format-token-coverage-2026-12-19.json`` under
#: ``upstream_dialect_observation``. Before that observation this module saw one undifferentiated
#: miss, so a contract written in a foreign generation and a mistyped token produced byte-identical
#: text and sent a reader to the wrong owner: one is an unpinned-generation question for the pin
#: owner, the other is a malformed document.
#:
#: Membership here changes the *wording* of the OAIF2-005 refusal and nothing else. No value other
#: than :data:`FORMAT_DIALECT` is accepted, in either branch, and both branches raise the same
#: exception with the same ``where`` and the same rule. Widening this set would be a cutover, which
#: is an owner decision that upstream has not authorized.
UNPINNED_DIALECT_OBSERVATIONS = {
    # Published at the observed revision as the closing const of schemas/interface.schema.json,
    # as CONTRACT_FORMAT in every sdk/<language>/ contract emitter, and as the format value of
    # the contracts under collection-4.0.0/dialect4/contracts/.
    "oaif/4.0.0": "published at the observed upstream revision in schemas/interface.schema.json "
                  "and sdk/*/oaif_contract.*",
    # The generation the 4.0.0 collection still carries as legacy input, under
    # collection-4.0.0/contracts/, and named in governance/relocation/.
    "oaif/3.0.0": "published at the observed upstream revision in collection-4.0.0/contracts/ "
                  "and governance/relocation/",
    # Not observed in the published surface at that revision: ZARC's own coverage record carries
    # it as the stale token its F-CONST refusal legs exercise, so it is known-and-unpinned here
    # rather than unknown.
    "oaif/1.0.0": "the generation ZARC's format-token coverage record carries as its retired token",
}
KNOWN_UNPINNED_DIALECTS = frozenset(UNPINNED_DIALECT_OBSERVATIONS)

PRIMITIVES = frozenset(
    ["bool", "unit", "decimal", "rational", "float16", "float32", "float64", "bfloat16"]
    + [f"{prefix}{bits}" for prefix in ("int", "uint") for bits in (8, 16, 32, 64)]
)
NUMERIC_PRIMITIVES = PRIMITIVES - {"bool", "unit"}
NAMED_TYPE_KINDS = frozenset(
    ["scalar", "text", "bytes", "record", "enum", "union", "sequence", "array",
     "map", "nullable", "tensor", "external"]
)
MEMBER_KINDS = frozenset(["property", "operation", "action", "event", "stream"])
PROFILES = ("embedded", "realtime", "safety", "secure", "stateful", "stateless",
            "asynchronous", "streaming", "distributed", "adaptive", "ai", "agent",
            "robotics", "hpc", "accelerated", "iot", "cloud", "simulation",
            "diagnostics")
MAX_TYPE_DEPTH = 64
MAX_KEYS = {"types": 128, "members": 128, "extensions": 32, "required_extensions": 32}

# Transcribed from schemas/profiles.json at the pinned candidate revision. The
# parity test asserts this table still equals the checkout's registry; the
# consumer needs it offline to refuse a profile whose facets are absent.
PINNED_PROFILE_FACETS = {
    "embedded": ("resource",),
    "realtime": ("timing", "resource"),
    "safety": ("safety", "timing", "trust"),
    "secure": ("trust",),
    "stateful": ("state",),
    "stateless": ("state",),
    "asynchronous": ("delivery",),
    "streaming": ("delivery",),
    "distributed": ("distribution", "delivery", "trust"),
    "adaptive": ("adaptation", "distribution", "trust"),
    "ai": ("ai", "resource"),
    "agent": ("agent", "trust"),
    "robotics": ("robotics", "timing"),
    "hpc": ("compute", "resource"),
    "accelerated": ("compute", "resource"),
    "iot": ("distribution", "resource", "delivery"),
    "cloud": ("distribution", "delivery", "trust"),
    "simulation": ("simulation", "timing"),
    "diagnostics": ("diagnostics",),
}
DELEGATED_RULES = (
    "timing.jitter_ns versus period_ns, hard-real-time discovery and partition "
    "combinations, delivery history versus queue depth, adaptation mode versus "
    "allowed changes, compute buffer transfer versus lifetime and synchronization, "
    "robotics reference frame membership, simulation time mode versus clock kind, "
    "agent exposed-member effect approval: enforced by the pinned reference "
    "checker, not re-implemented here, because none of them can turn an admitted "
    "candidate into an over-read claim"
)

NAME_RX = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
DOMAIN_RX = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){2,}\Z")
VERSION_RX = re.compile(r"(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})\Z")
EXACT_RX = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+|/[1-9][0-9]*)?\Z")
SHA256_RX = re.compile(r"[0-9a-f]{64}\Z")
URI_RX = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:\S+\Z")
MEDIA_RX = re.compile(r"[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+\Z")
NS_COUNT_RX = re.compile(r"[1-9][0-9]{0,24}\Z")
NS_OPTIONAL_ZERO_RX = re.compile(r"(?:0|[1-9][0-9]{0,24})\Z")

TOP_KEYS = frozenset(["format", "id", "version", "description", "types", "members",
                      "profiles", "facets", "extensions", "required_extensions"])
TOP_REQUIRED = ("format", "id", "version", "description", "members")
FACET_KEYS = frozenset(["resource", "timing", "delivery", "state", "trust", "safety",
                        "distribution", "adaptation", "ai", "agent", "compute",
                        "robotics", "simulation", "diagnostics"])

MEMBER_KEYS = {
    "property": (frozenset(["kind", "description", "type", "unit", "range", "access",
                            "effect", "availability"]),
                 ("kind", "type", "access")),
    "operation": (frozenset(["kind", "description", "input", "output", "execution",
                             "effect", "errors", "availability"]),
                  ("kind", "input", "output", "execution", "effect", "errors")),
    "action": (frozenset(["kind", "description", "input", "output", "feedback", "effect",
                          "errors", "availability"]),
               ("kind", "input", "output", "feedback", "effect", "errors")),
    "event": (frozenset(["kind", "description", "type", "unit", "range", "availability"]),
              ("kind", "type")),
    "stream": (frozenset(["kind", "description", "type", "unit", "range", "availability"]),
               ("kind", "type")),
}
MEMBER_ENUMS = {
    "access": frozenset(["read", "write", "readwrite"]),
    "effect": frozenset(["read_only", "logical_write", "physical"]),
    "availability": frozenset(["required", "optional"]),
    "execution": frozenset(["sync", "async"]),
}
TYPE_KEYS = {
    "scalar": (frozenset(["kind", "base", "unit", "range"]), ("kind", "base")),
    "text": (frozenset(["kind", "max_bytes"]), ("kind", "max_bytes")),
    "bytes": (frozenset(["kind", "max_bytes"]), ("kind", "max_bytes")),
    "record": (frozenset(["kind", "fields"]), ("kind", "fields")),
    "enum": (frozenset(["kind", "values"]), ("kind", "values")),
    "union": (frozenset(["kind", "variants"]), ("kind", "variants")),
    "sequence": (frozenset(["kind", "items", "max_items"]), ("kind", "items", "max_items")),
    "array": (frozenset(["kind", "items", "length"]), ("kind", "items", "length")),
    "map": (frozenset(["kind", "values", "max_items", "max_key_bytes"]),
            ("kind", "values", "max_items", "max_key_bytes")),
    "nullable": (frozenset(["kind", "value"]), ("kind", "value")),
    "tensor": (frozenset(["kind", "element", "shape", "layout"]),
               ("kind", "element", "shape", "layout")),
    "external": (frozenset(["kind", "artifact", "selector", "media_type", "max_bytes"]),
                 ("kind", "artifact", "selector", "media_type", "max_bytes")),
}
SCALAR_BASES = NUMERIC_PRIMITIVES
TENSOR_ELEMENTS = NUMERIC_PRIMITIVES | {"bool"}
FACET_SHAPES = {
    "resource": (frozenset(["max_payload_bytes", "max_memory_bytes", "max_concurrency",
                            "allocation"]),
                 ("max_payload_bytes", "max_memory_bytes", "max_concurrency", "allocation")),
    "timing": (frozenset(["class", "clock", "deadline_ns", "freshness_ns", "jitter_ns",
                          "period_ns", "on_miss"]),
               ("class", "clock", "deadline_ns", "freshness_ns", "jitter_ns", "on_miss")),
    "delivery": (frozenset(["reliability", "ordering", "queue_depth", "history", "overflow",
                            "deduplication"]),
                 ("reliability", "ordering", "queue_depth", "history", "overflow",
                  "deduplication")),
    "trust": (frozenset(["identity", "policy_ref", "integrity", "confidentiality", "audit",
                         "revocation"]),
              ("identity", "policy_ref", "integrity", "confidentiality", "audit",
               "revocation")),
    "safety": (frozenset(["context", "assumptions", "failure_response", "evidence_ref"]),
               ("context", "assumptions", "failure_response", "evidence_ref")),
    "distribution": (frozenset(["scope", "connectivity", "discovery", "partition"]),
                     ("scope", "connectivity", "discovery", "partition")),
    "adaptation": (frozenset(["mode", "allowed_changes", "fallback", "evidence_ref"]),
                   ("mode", "allowed_changes", "fallback", "evidence_ref")),
    "ai": (frozenset(["model_format", "model_ref", "model_version", "artifact_sha256",
                      "intended_use", "uncertainty", "fallback"]),
           ("model_format", "model_ref", "model_version", "artifact_sha256", "intended_use",
            "uncertainty", "fallback")),
    "agent": (frozenset(["exposed_members", "approval", "policy_ref"]),
              ("exposed_members", "approval", "policy_ref")),
    "compute": (frozenset(["devices", "transfer", "synchronization", "lifetime",
                           "max_inflight", "fallback"]),
                ("devices", "transfer", "synchronization", "lifetime", "max_inflight",
                 "fallback")),
    "robotics": (frozenset(["frames", "reference_frame", "convention", "time_semantics"]),
                 ("frames", "reference_frame", "convention", "time_semantics")),
    "simulation": (frozenset(["time_mode", "seed", "replay", "scenario_ref"]),
                   ("time_mode", "seed", "replay", "scenario_ref")),
    "diagnostics": (frozenset(["health_semantics", "correlation", "redaction_policy"]),
                    ("health_semantics", "correlation", "redaction_policy")),
}
FACET_ENUMS = {
    "allocation": frozenset(["static", "bounded", "dynamic"]),
    "class": frozenset(["hard", "firm", "soft", "best_effort"]),
    "on_miss": frozenset(["reject", "discard", "degrade", "fail_safe"]),
    "reliability": frozenset(["best_effort", "reliable"]),
    "ordering": frozenset(["none", "per_source", "total"]),
    "overflow": frozenset(["reject", "drop_oldest", "drop_newest", "block_bounded"]),
    "deduplication": frozenset(["none", "idempotent", "window"]),
    "identity": frozenset(["local", "mutual", "federated"]),
    "revocation": frozenset(["required", "not_applicable"]),
    "scope": frozenset(["local", "vehicle", "edge", "cloud", "federated"]),
    "connectivity": frozenset(["connected", "intermittent", "offline"]),
    "discovery": frozenset(["static", "startup", "dynamic"]),
    "partition": frozenset(["reject", "local_fallback", "store_forward"]),
    "mode": frozenset(["static", "approved_only"]),
    "approval": frozenset(["read_only", "explicit_for_effects", "always"]),
    "transfer": frozenset(["copied", "borrowed", "shared"]),
    "synchronization": frozenset(["none", "explicit", "fence", "event"]),
    "lifetime": frozenset(["copied", "owner_retained", "transferred"]),
    "time_mode": frozenset(["virtual", "real"]),
    "replay": frozenset(["deterministic_required", "best_effort"]),
}


class ContractRefusal(ValueError):
    """The candidate contract is refused, with the location and rule recorded."""

    def __init__(self, where: str, message: str, rule: str = ""):
        location = where or "$"
        super().__init__(f"{location}: {message}" + (f" [{rule}]" if rule else ""))
        self.where = location
        self.reason = message
        self.rule = rule


def _exact(value: str, where: str):
    """Parse an exact decimal or reduced rational endpoint as a Fraction."""
    from fractions import Fraction

    match = re.fullmatch(r"(-?(?:0|[1-9][0-9]*))/([1-9][0-9]*)", value)
    if match:
        fraction = Fraction(int(match[1]), int(match[2]))
        if fraction.denominator <= 1 or str(fraction) != value:
            raise ContractRefusal(where,
                                  "rational must be reduced, with denominator greater than one",
                                  "OAIF2-008")
        return fraction
    if not EXACT_RX.fullmatch(value) or value == "-0" or ("." in value and value.endswith("0")):
        raise ContractRefusal(
            where, "expected canonical exact decimal or reduced rational string "
                   "(quoted; -0, trailing-zero decimals and unreduced rationals are refused)",
            "OAIF2-008")
    return Fraction(value)


def _integer(value, where: str, *, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum \
            or value > SAFE_INT:
        raise ContractRefusal(where, f"expected a bounded integer of at least {minimum}",
                              "OAIF2-007")
    return value


def _text(value, where: str, *, limit: int, pattern=None, label: str = "text") -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= limit \
            or (pattern is not None and not pattern.fullmatch(value)):
        detail = f" matching {pattern.pattern!r}" if pattern is not None else ""
        raise ContractRefusal(where, f"expected {label} of 1..{limit} characters{detail}",
                              "OAIF2-005")
    return value


def _closed(where: str, value, allowed: frozenset, required, *, label: str = "object"):
    if not isinstance(value, dict):
        raise ContractRefusal(where, f"expected a closed {label} object", "OAIF2-004")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ContractRefusal(
            where, f"unknown field(s) {', '.join(repr(k) for k in unknown)}; "
                   f"the shape is closed to {', '.join(sorted(allowed))}", "OAIF2-004")
    missing = [key for key in required if key not in value]
    if missing:
        raise ContractRefusal(where, f"missing required field(s) {', '.join(missing)}",
                              "OAIF2-004")


def _enum(where: str, value, allowed: frozenset, label: str) -> str:
    if value not in allowed:
        raise ContractRefusal(where, f"{label} must be one of {', '.join(sorted(allowed))}",
                              "OAIF2-004")
    return value


def _artifact_ref(where: str, value) -> None:
    _closed(where, value, frozenset(["uri", "version", "sha256"]),
            ("uri", "version", "sha256"), label="artifact reference")
    _text(value["uri"], f"{where}.uri", limit=4096, pattern=URI_RX, label="URI")
    _text(value["version"], f"{where}.version", limit=128, label="version string")
    _text(value["sha256"], f"{where}.sha256", limit=64, pattern=SHA256_RX,
          label="lowercase sha256 hex")


def _type_ref(where: str, value) -> str:
    return _text(value, where, limit=80, pattern=NAME_RX, label="type reference")


def _range(where: str, value, base: str):
    from fractions import Fraction

    if not isinstance(value, list) or len(value) != 2 \
            or not all(isinstance(endpoint, str) for endpoint in value):
        raise ContractRefusal(where, "range must be exactly two quoted exact endpoint strings",
                              "OAIF2-008")
    if base not in NUMERIC_PRIMITIVES:
        raise ContractRefusal(where, "range requires numeric scalar", "OAIF2-008")
    low, high = (_exact(endpoint, f"{where}[{index}]") for index, endpoint in enumerate(value))
    if low > high:
        raise ContractRefusal(where, "range endpoints reversed", "OAIF2-008")
    signed = re.fullmatch(r"(u?)int(8|16|32|64)", base)
    if signed:
        bits = int(signed[2])
        floor = 0 if signed[1] else -(1 << (bits - 1))
        ceiling = (1 << bits) - 1 if signed[1] else (1 << (bits - 1)) - 1
        if any(endpoint.denominator != 1 or endpoint < floor or endpoint > ceiling
               for endpoint in (low, high)):
            raise ContractRefusal(where, f"range not representable by {base}", "OAIF2-008")
    return low, high


def _check_types(document: dict) -> dict:
    types = document.get("types", {})
    if not isinstance(types, dict):
        raise ContractRefusal("types", "expected an object", "OAIF2-004")
    if len(types) > MAX_KEYS["types"]:
        raise ContractRefusal("types", f"at most {MAX_KEYS['types']} named types", "OAIF2-007")
    for name, spec in types.items():
        _text(name, "types", limit=80, pattern=NAME_RX, label="type name")
        if name in PRIMITIVES:
            raise ContractRefusal(f"types.{name}", "primitive name reserved", "OAIF2-006")
        if not isinstance(spec, dict) or spec.get("kind") not in NAMED_TYPE_KINDS:
            kind = spec.get("kind") if isinstance(spec, dict) else None
            raise ContractRefusal(
                f"types.{name}", f"named-type kind {kind!r} is outside the closed set "
                f"{', '.join(sorted(NAMED_TYPE_KINDS))}", "OAIF2-004")
        allowed, required = TYPE_KEYS[spec["kind"]]
        _closed(f"types.{name}", spec, allowed, required, label="named type")
    _check_type_graph(document)
    for name, spec in types.items():
        if spec["kind"] == "enum":
            _check_enum_type(f"types.{name}", spec)
        elif spec["kind"] == "record":
            _check_record_type(f"types.{name}", spec)
        elif spec["kind"] in ("sequence", "array", "map", "nullable", "union"):
            _check_composite_type(f"types.{name}", spec)
        elif spec["kind"] == "scalar" and "range" in spec:
            _range(f"types.{name}.range", spec["range"], spec["base"])
        elif spec["kind"] == "tensor":
            _check_tensor_type(f"types.{name}", spec)
        elif spec["kind"] == "external":
            _check_external_type(f"types.{name}", spec)
        elif spec["kind"] in ("text", "bytes"):
            _integer(spec["max_bytes"], f"types.{name}.max_bytes")
    return types


def _type_references(spec: dict) -> list:
    kind = spec["kind"]
    if kind == "scalar":
        return []
    if kind == "record":
        return [(f"fields.{field}", child["type"]) for field, child in spec["fields"].items()]
    if kind == "union":
        return [(f"variants.{variant}", child) for variant, child in spec["variants"].items()]
    if kind in ("sequence", "array"):
        return [("items", spec["items"])]
    if kind == "map":
        return [("values", spec["values"])]
    if kind == "nullable":
        return [("value", spec["value"])]
    return []


def _check_type_graph(document: dict) -> None:
    types = document.get("types", {})
    heights: dict = {}
    visiting: set = set()

    def visit(name: str, where: str, depth: int = 0) -> int:
        if name in PRIMITIVES:
            return 0
        if name not in types:
            raise ContractRefusal(where, f"unresolved type {name}", "OAIF2-006")
        if name in visiting:
            raise ContractRefusal(where, f"recursive type {name}", "OAIF2-006")
        if depth > MAX_TYPE_DEPTH:
            raise ContractRefusal(where, f"type graph depth exceeds {MAX_TYPE_DEPTH}",
                                  "OAIF2-007")
        if name in heights:
            if depth + heights[name] > MAX_TYPE_DEPTH:
                raise ContractRefusal(where, f"type graph depth exceeds {MAX_TYPE_DEPTH}",
                                      "OAIF2-007")
            return heights[name]
        visiting.add(name)
        height = 1 + max((visit(child, f"types.{name}.{path}", depth + 1)
                          for path, child in _type_references(types[name])), default=0)
        visiting.discard(name)
        if depth + height > MAX_TYPE_DEPTH:
            raise ContractRefusal(where, f"type graph depth exceeds {MAX_TYPE_DEPTH}",
                                  "OAIF2-007")
        heights[name] = height
        return height

    for name in types:
        visit(name, f"types.{name}")
    for member_name, member in document.get("members", {}).items():
        where = f"members.{member_name}"
        for key in ("type", "input", "output", "feedback"):
            if key in member:
                visit(_type_ref(f"{where}.{key}", member[key]), f"{where}.{key}")
        for error_name, error_type in (member.get("errors") or {}).items():
            visit(_type_ref(f"{where}.errors.{error_name}", error_type),
                  f"{where}.errors.{error_name}")


def _check_enum_type(where: str, spec: dict) -> None:
    values = spec["values"]
    _closed_keys(where + ".values", values, 128)
    for name, code in values.items():
        _text(name, where + ".values", limit=80, pattern=NAME_RX, label="enum member name")
        if isinstance(code, bool) or not isinstance(code, int) or abs(code) > SAFE_INT:
            raise ContractRefusal(f"{where}.values.{name}",
                                  "enum code must be a bounded integer", "OAIF2-007")
    if len(set(values.values())) != len(values):
        raise ContractRefusal(where + ".values", "duplicate enum code", "OAIF2-007")


def _check_record_type(where: str, spec: dict) -> None:
    fields = spec["fields"]
    _closed_keys(where + ".fields", fields, 128)
    for name, field in fields.items():
        _text(name, where + ".fields", limit=80, pattern=NAME_RX, label="field name")
        _closed(f"{where}.fields.{name}", field, frozenset(["type", "required", "description"]),
                ("type", "required"), label="record field")
        _type_ref(f"{where}.fields.{name}.type", field["type"])
        if not isinstance(field["required"], bool):
            raise ContractRefusal(f"{where}.fields.{name}.required", "expected a boolean",
                                  "OAIF2-004")
        if "description" in field:
            _text(field["description"], f"{where}.fields.{name}.description", limit=4096)


def _check_composite_type(where: str, spec: dict) -> None:
    kind = spec["kind"]
    if kind == "union":
        _closed_keys(where + ".variants", spec["variants"], 128)
        for name in spec["variants"]:
            _text(name, where + ".variants", limit=80, pattern=NAME_RX, label="variant name")
    elif kind == "sequence":
        _integer(spec["max_items"], f"{where}.max_items")
    elif kind == "array":
        _integer(spec["length"], f"{where}.length")
    elif kind == "map":
        _integer(spec["max_items"], f"{where}.max_items")
        _integer(spec["max_key_bytes"], f"{where}.max_key_bytes")


def _check_tensor_type(where: str, spec: dict) -> None:
    if spec["element"] not in TENSOR_ELEMENTS:
        raise ContractRefusal(f"{where}.element",
                              f"tensor element must be one of {', '.join(sorted(TENSOR_ELEMENTS))}",
                              "OAIF2-004")
    _enum(f"{where}.layout", spec["layout"],
          frozenset(["row_major", "column_major", "opaque"]), "tensor layout")
    shape = spec["shape"]
    if not isinstance(shape, list) or not 1 <= len(shape) <= 16:
        raise ContractRefusal(where + ".shape", "tensor shape must hold 1..16 dimensions",
                              "OAIF2-007")
    for index, dimension in enumerate(shape):
        spot = f"{where}.shape[{index}]"
        if isinstance(dimension, dict):
            _closed(spot, dimension, frozenset(["max"]), ("max",), label="tensor dimension")
            _integer(dimension["max"], spot + ".max")
        else:
            _integer(dimension, spot)


def _check_external_type(where: str, spec: dict) -> None:
    _artifact_ref(f"{where}.artifact", spec["artifact"])
    _text(spec["selector"], f"{where}.selector", limit=4096)
    _text(spec["media_type"], f"{where}.media_type", limit=255, pattern=MEDIA_RX,
          label="media type")
    _integer(spec["max_bytes"], f"{where}.max_bytes")


def _closed_keys(where: str, value, limit: int) -> None:
    if not isinstance(value, dict) or not 1 <= len(value) <= limit:
        raise ContractRefusal(where, f"expected an object holding 1..{limit} entries",
                              "OAIF2-007")


def _check_members(document: dict) -> None:
    members = document["members"]
    if not isinstance(members, dict) or not 1 <= len(members) <= MAX_KEYS["members"]:
        raise ContractRefusal("members", "members must hold 1..128 entries", "OAIF2-007")
    for name, member in members.items():
        where = f"members.{name}"
        _text(name, "members", limit=80, pattern=NAME_RX, label="member name")
        if not isinstance(member, dict) or member.get("kind") not in MEMBER_KINDS:
            kind = member.get("kind") if isinstance(member, dict) else None
            raise ContractRefusal(
                where, f"member kind {kind!r} is outside the closed set "
                f"{', '.join(sorted(MEMBER_KINDS))}; OAIF 2.0.0 has no direction field and "
                "state is a facet, not a member kind", "OAIF2-009")
        allowed, required = MEMBER_KEYS[member["kind"]]
        _closed(where, member, allowed, required, label="member")
        for field, values in MEMBER_ENUMS.items():
            if field in member:
                _enum(f"{where}.{field}", member[field], values, field)
        if "description" in member:
            _text(member["description"], f"{where}.description", limit=4096)
        if "errors" in member:
            errors = member["errors"]
            if not isinstance(errors, dict) or len(errors) > 128:
                raise ContractRefusal(f"{where}.errors", "expected an object holding 0..128 entries",
                                      "OAIF2-007")
            for error_name in errors:
                _text(error_name, f"{where}.errors", limit=80, pattern=NAME_RX,
                      label="error name")
        if member["kind"] == "property" and "access" in member:
            effect = member.get("effect", "read_only")
            if member["access"] == "read" and effect != "read_only":
                raise ContractRefusal(where, "read-only property cannot declare write effect",
                                      "OAIF2-015")
            if member["access"] != "read" and effect == "read_only":
                raise ContractRefusal(where,
                                      "writable property requires logical_write or physical effect",
                                      "OAIF2-015")


def _check_types_against_members(document: dict) -> None:
    types = document.get("types", {})
    for name, member in document["members"].items():
        where = f"members.{name}"
        if "type" not in member or ("range" not in member and "unit" not in member):
            continue
        alias = types.get(member["type"], {})
        base = alias["base"] if alias.get("kind") == "scalar" else member["type"]
        if base not in NUMERIC_PRIMITIVES:
            raise ContractRefusal(where, "unit/range requires numeric scalar", "OAIF2-008")
        if "unit" in member and "unit" in alias and member["unit"] != alias["unit"]:
            raise ContractRefusal(where, "member unit conflicts with named type", "OAIF2-008")
        if "range" in member:
            low, high = _range(f"{where}.range", member["range"], base)
            if "range" in alias:
                floor, ceiling = _range(f"{where}.type_range", alias["range"], base)
                if low < floor or high > ceiling:
                    raise ContractRefusal(where, "member range widens named type range",
                                          "OAIF2-008")


def _check_facets(document: dict) -> dict:
    facets = document.get("facets", {})
    if not isinstance(facets, dict):
        raise ContractRefusal("facets", "expected an object", "OAIF2-004")
    unknown = sorted(set(facets) - FACET_KEYS)
    if unknown:
        raise ContractRefusal("facets", f"unknown facet(s) {', '.join(unknown)}", "OAIF2-004")
    for name, facet in facets.items():
        where = f"facets.{name}"
        if name == "state":
            _check_state_facet(where, facet, document)
            continue
        allowed, required = FACET_SHAPES[name]
        _closed(where, facet, allowed, required, label=name + " facet")
        for field, values in FACET_ENUMS.items():
            if field in facet:
                _enum(f"{where}.{field}", facet[field], values, f"{name} {field}")
        for field in ("max_payload_bytes", "max_memory_bytes", "max_concurrency",
                      "queue_depth", "max_inflight"):
            if field in facet:
                _integer(facet[field], f"{where}.{field}")
        if "history" in facet:
            _integer(facet["history"], f"{where}.history", minimum=0)
        for field in ("deadline_ns", "freshness_ns", "jitter_ns", "period_ns", "seed"):
            if field in facet:
                pattern = NS_OPTIONAL_ZERO_RX if field in ("jitter_ns", "seed") else NS_COUNT_RX
                _text(facet[field], f"{where}.{field}", limit=25, pattern=pattern,
                      label="non-negative nanosecond string" if pattern is NS_OPTIONAL_ZERO_RX
                      else "positive nanosecond string")
        if name == "timing":
            _clock_facet(f"{where}.clock", facet["clock"])
        if name == "safety":
            assumptions = facet["assumptions"]
            if not isinstance(assumptions, list) or not 1 <= len(assumptions) <= 128:
                raise ContractRefusal(f"{where}.assumptions",
                                      "expected 1..128 unique assumption strings", "OAIF2-016")
            _unique_strings(f"{where}.assumptions", assumptions, 4096)
        if name in ("resource", "trust", "delivery", "distribution", "adaptation", "ai",
                    "agent", "compute", "robotics", "simulation", "diagnostics"):
            _facet_payload_strings(where, facet)
    return facets


def _facet_payload_strings(where: str, facet: dict) -> None:
    limits = {"policy_ref": 4096, "context": 4096, "failure_response": 4096,
              "evidence_ref": 4096, "fallback": 4096, "model_format": 80, "model_ref": 4096,
              "model_version": 128, "intended_use": 4096, "uncertainty": 4096,
              "convention": 4096, "time_semantics": 4096, "scenario_ref": 4096,
              "health_semantics": 4096, "correlation": 4096, "redaction_policy": 4096}
    for field, limit in limits.items():
        if field in facet:
            _text(facet[field], f"{where}.{field}", limit=limit)
    for field in ("integrity", "confidentiality", "audit"):
        if field in facet and not isinstance(facet[field], bool):
            raise ContractRefusal(f"{where}.{field}", "expected a boolean", "OAIF2-015")
    if "artifact_sha256" in facet:
        _text(facet["artifact_sha256"], f"{where}.artifact_sha256", limit=64,
              pattern=SHA256_RX, label="lowercase sha256 hex")
    if "allowed_changes" in facet:
        _unique_strings(f"{where}.allowed_changes", facet["allowed_changes"], 80,
                        allowed=frozenset(["provider", "binding", "resource", "mode"]),
                        maximum=4)
    if "devices" in facet:
        _unique_strings(f"{where}.devices", facet["devices"], 80,
                        allowed=frozenset(["cpu", "gpu", "npu", "fpga", "dsp", "other"]))
    for field in ("exposed_members", "frames"):
        if field in facet:
            _unique_strings(f"{where}.{field}", facet[field], 80, minimum=1, maximum=128)


def _unique_strings(where: str, value, limit: int, *, allowed=None, minimum: int = 1,
                    maximum: int = 128) -> None:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum \
            or len(set(value)) != len(value) or any(not isinstance(item, str) for item in value):
        raise ContractRefusal(where, f"expected {minimum}..{maximum} unique strings", "OAIF2-007")
    for item in value:
        _text(item, where, limit=limit)
        if allowed is not None and item not in allowed:
            raise ContractRefusal(where, f"must be drawn from {', '.join(sorted(allowed))}",
                                  "OAIF2-004")


def _clock_facet(where: str, clock) -> None:
    _closed(where, clock, frozenset(["id", "kind"]), ("id", "kind"), label="clock")
    _text(clock["id"], f"{where}.id", limit=128)
    _enum(f"{where}.kind", clock["kind"],
          frozenset(["monotonic", "utc", "simulation", "external"]), "clock kind")


def _check_state_facet(where: str, facet, document: dict) -> None:
    if not isinstance(facet, dict):
        raise ContractRefusal(where, "expected a state facet object", "OAIF2-004")
    if facet.get("mode") == "stateless":
        _closed(where, facet, frozenset(["mode"]), ("mode",), label="state facet")
        return
    if facet.get("mode") != "stateful":
        raise ContractRefusal(f"{where}.mode", "state facet mode must be stateless or stateful",
                              "OAIF2-004")
    _closed(where, facet,
            frozenset(["mode", "states", "initial", "system_events", "transitions",
                       "persistence", "recovery"]),
            ("mode", "states", "initial", "system_events", "transitions", "persistence",
             "recovery"), label="state facet")
    states = set()
    for name in facet["states"]:
        _text(name, f"{where}.states", limit=80, pattern=NAME_RX, label="state name")
        states.add(name)
    if len(states) != len(facet["states"]) or not facet["states"]:
        raise ContractRefusal(f"{where}.states", "expected 1..128 unique states", "OAIF2-014")
    _text(facet["initial"], f"{where}.initial", limit=80, pattern=NAME_RX, label="state name")
    if facet["initial"] not in states:
        raise ContractRefusal(f"{where}.initial", "unknown initial state", "OAIF2-014")
    _unique_strings(f"{where}.system_events", facet["system_events"], 80, maximum=128)
    events = set(facet["system_events"])
    members = document.get("members", {})
    if isinstance(members, dict) and set(members) & events:
        raise ContractRefusal(f"{where}.system_events", "system event shadows a member",
                              "OAIF2-014")
    _enum(f"{where}.persistence", facet["persistence"],
          frozenset(["volatile", "durable"]), "persistence")
    _enum(f"{where}.recovery", facet["recovery"],
          frozenset(["reset", "restore", "reconcile"]), "recovery")
    triggers = set(members if isinstance(members, dict) else ()) | events
    seen = set()
    transitions = facet["transitions"]
    if not isinstance(transitions, list) or len(transitions) > 512:
        raise ContractRefusal(f"{where}.transitions", "expected 0..512 transitions", "OAIF2-007")
    for index, transition in enumerate(transitions):
        spot = f"{where}.transitions[{index}]"
        _closed(spot, transition, frozenset(["from", "trigger", "to"]),
                ("from", "trigger", "to"), label="transition")
        for field in ("from", "trigger", "to"):
            _text(transition[field], f"{spot}.{field}", limit=80, pattern=NAME_RX,
                  label="state or trigger name")
        if transition["from"] not in states or transition["to"] not in states \
                or transition["trigger"] not in triggers:
            raise ContractRefusal(spot, "unknown state or trigger", "OAIF2-014")
        trigger = members.get(transition["trigger"], {}) if isinstance(members, dict) else {}
        if transition["trigger"] in members and trigger.get("availability") == "optional":
            raise ContractRefusal(spot,
                                  "optional member cannot trigger a required state transition",
                                  "OAIF2-034")
        key = (transition["from"], transition["trigger"])
        if key in seen:
            raise ContractRefusal(spot, "ambiguous transition", "OAIF2-014")
        seen.add(key)


def _check_profiles(document: dict, facets: dict, registry: dict) -> None:
    profiles = document.get("profiles", [])
    if not isinstance(profiles, list) or len(profiles) > len(PROFILES) \
            or len(set(profiles)) != len(profiles):
        raise ContractRefusal("profiles", "expected a unique list of at most 19 profiles",
                              "OAIF2-011")
    for profile in profiles:
        if profile not in PROFILES:
            raise ContractRefusal("profiles",
                                  f"profile {profile!r} is outside the closed registry "
                                  f"{', '.join(PROFILES)}", "OAIF2-011")
    selected = set(profiles)
    if {"stateful", "stateless"} <= selected:
        raise ContractRefusal("profiles", "stateful and stateless conflict", "OAIF2-011")
    for profile in sorted(selected):
        missing = [facet for facet in registry.get(profile, ()) if facet not in facets]
        if missing:
            raise ContractRefusal(f"profiles.{profile}",
                                  "missing facet(s): " + ", ".join(sorted(missing)),
                                  "OAIF2-011")
    for name in ("stateful", "stateless"):
        if name in selected and facets.get("state", {}).get("mode") != name:
            raise ContractRefusal("facets.state.mode", f"must be {name}", "OAIF2-011")
    members = document.get("members", {})
    if "streaming" in selected and not any(
            isinstance(member, dict) and member.get("kind") == "stream"
            for member in members.values()):
        raise ContractRefusal("profiles.streaming", "requires a stream member", "OAIF2-011")
    if "embedded" in selected and facets.get("resource", {}).get("allocation") == "dynamic":
        raise ContractRefusal("facets.resource.allocation",
                              "embedded requires static or bounded allocation", "OAIF2-012")
    if "secure" in selected:
        trust = facets.get("trust", {})
        if not trust.get("integrity") or trust.get("revocation") != "required":
            raise ContractRefusal("facets.trust", "secure profile requires integrity and "
                                  "revocation", "OAIF2-015")


def _check_effect_obligations(document: dict, facets: dict) -> None:
    """A consumer must not read past a declaration that needs an obligation."""
    members = document["members"]
    effectful = False
    physical = False
    for name, member in members.items():
        where = f"members.{name}"
        effect = member.get("effect", "read_only")
        effectful = effectful or effect != "read_only"
        physical = physical or effect == "physical"
        if effect != "read_only" and "trust" not in facets:
            raise ContractRefusal(where, "effectful member requires explicit trust facet",
                                  "OAIF2-015")
        if effect == "physical" and not {"safety", "timing"} <= set(facets):
            raise ContractRefusal(where, "physical effect requires safety and timing facets",
                                  "OAIF2-016")
        if (member["kind"] == "action" or member.get("execution") == "async") \
                and "delivery" not in facets:
            raise ContractRefusal(where, "asynchronous member requires delivery facet",
                                  "OAIF2-010")
    if effectful:
        trust = facets.get("trust", {})
        if not trust.get("integrity"):
            raise ContractRefusal("facets.trust.integrity",
                                  "effectful member requires integrity", "OAIF2-015")
        if physical and facets.get("timing", {}).get("class") == "best_effort":
            raise ContractRefusal("facets.timing.class",
                                  "cannot be best effort for a physical effect", "OAIF2-016")


def _unpinned_dialect_refusal(observed: str) -> str:
    """Say *which* refusal this is: an unpinned generation, not a malformed token.

    Both halves name the same rule and the same location, so no caller that branches on
    ``where`` or ``rule`` changes behaviour. Only the prose differs, and it differs by
    stating the facts that decide who owns the question: the observed dialect, the pinned
    dialect, the authority record that pins it, and the upstream gate that keeps that record
    where it is.
    """
    return (f"observed dialect {observed!r} is an unpinned generation, not a malformed token: ZARC "
            f"pins {FORMAT_DIALECT!r} in {pin_resolution.CANDIDATE_PIN_PATH}, whose authorization "
            f"block records consumer_cutover {pin_resolution.CONSUMER_CUTOVER} "
            f"({UNPINNED_DIALECT_OBSERVATIONS[observed]}). Recognising this dialect is "
            f"observation, not acceptance -- admitting it would advance the pin, which is an "
            f"owner decision upstream has not authorized, so the document is refused and only "
            f"{FORMAT_DIALECT!r} is accepted")


def _check_identity(document: dict) -> None:
    observed = document.get("format")
    if observed != FORMAT_DIALECT:
        # Unhashable values cannot be dialects, so the membership test is string-only and the
        # generic refusal below keeps covering every other shape exactly as it did before.
        if isinstance(observed, str) and observed in KNOWN_UNPINNED_DIALECTS:
            raise ContractRefusal("format", _unpinned_dialect_refusal(observed), "OAIF2-005")
        raise ContractRefusal("format", f"must be the constant {FORMAT_DIALECT!r}",
                              "OAIF2-005")
    _text(document["id"], "id", limit=240, pattern=DOMAIN_RX,
          label="reverse-domain identifier of at least three lowercase segments")
    _text(document["version"], "version", limit=32, pattern=VERSION_RX,
          label="MAJOR.MINOR.PATCH without leading zeros")
    _text(document["description"], "description", limit=4096)


def _check_extensions(document: dict, *, report_unadmitted: bool) -> list:
    for field in ("extensions", "required_extensions"):
        value = document.get(field, {})
        if not isinstance(value, dict) or len(value) > MAX_KEYS[field]:
            raise ContractRefusal(field, f"expected an object holding 0..{MAX_KEYS[field]} "
                                         "namespaced entries", "OAIF2-033")
        for key in value:
            _text(key, field, limit=240, pattern=DOMAIN_RX, label="namespaced extension key")
    required = sorted(document.get("required_extensions", {}))
    # An extension payload is the only place OAIF leaves an object open.
    for key, entry in document.get("required_extensions", {}).items():
        _closed(f"required_extensions.{key}", entry,
                frozenset(["specification", "scope"]), ("specification", "scope"),
                label="required extension declaration")
        _artifact_ref(f"required_extensions.{key}.specification", entry["specification"])
        _text(entry["scope"], f"required_extensions.{key}.scope", limit=4096)
    if required and not report_unadmitted:
        raise ContractRefusal(
            "required_extensions",
            "UNSUPPORTED_REQUIRED_EXTENSION: no extension is admitted at this revision, so the "
            "contract is refused rather than downgraded: " + ", ".join(required),
            "OAIF2-033")
    return required


def validate_contract(document, *, profile_registry=None, report_unadmitted: bool = False) -> dict:
    """Validate a candidate contract document, refusing it on the first breach.

    ``report_unadmitted`` only lets :func:`inspect_candidate` enumerate the
    unadmitted mandatory extension keys it must then report; it never admits
    them, and the caller must not treat a report-mode pass as acceptance.
    """
    if profile_registry is None:
        profile_registry = {name: list(facets) for name, facets in PINNED_PROFILE_FACETS.items()}
    check_tree(document)
    _closed("$", document, TOP_KEYS, TOP_REQUIRED, label="contract")
    _check_identity(document)
    _check_extensions(document, report_unadmitted=report_unadmitted)
    _check_types(document)
    _check_members(document)
    _check_types_against_members(document)
    facets = _check_facets(document)
    _check_profiles(document, facets, profile_registry)
    _check_effect_obligations(document, facets)
    return document


def external_types(document: dict) -> list:
    if not isinstance(document, dict):
        return []
    types = document.get("types", {})
    if not isinstance(types, dict):
        return []
    return sorted(name for name, spec in types.items()
                  if isinstance(spec, dict) and spec.get("kind") == "external")


def inspect_candidate(document, *, profile_registry=None) -> dict:
    """Return the honest candidate status record for a parsed contract document.

    ``VALID_CANDIDATE`` means the structural and consumer-side semantic rules
    above accept the declaration at the pinned candidate revision. It is not
    conformance, certification, qualification or approval, and it says nothing
    about a runtime, a target or the value of any payload.
    """
    try:
        validate_contract(document, profile_registry=profile_registry, report_unadmitted=True)
    except (ContractRefusal, SourceError) as exc:
        return {"status": "INVALID", "reason": str(exc),
                "release_eligibility": "BLOCKED",
                "qualification": "NOT_ASSESSED_BY_REFERENCE_TOOL",
                "runtime_conformance": "NOT_ASSESSED",
                "normative_admission": False,
                "consumer_cutover": "NOT_AUTHORIZED"}
    required = sorted(document.get("required_extensions", {}))
    external = external_types(document)
    return {
        "status": "UNSUPPORTED_REQUIRED_EXTENSION" if required else "VALID_CANDIDATE",
        "unadmitted_required_extensions": required,
        "external_types": external,
        "external_semantics": "NOT_ASSESSED" if external else "NOT_DECLARED",
        "runtime_conformance": "NOT_ASSESSED",
        "qualification": "NOT_ASSESSED_BY_REFERENCE_TOOL",
        "release_eligibility": "BLOCKED",
        "normative_admission": False,
        "consumer_cutover": "NOT_AUTHORIZED",
        "enforced_rule_scope": "structural closure plus consumer-side semantic refusals; "
                               "the reference tool remains the authority",
    }


def load_candidate_contract(path, *, profile_registry=None) -> dict:
    """Load and validate one contract source, returning the parsed document."""
    document = load_source(path)
    return validate_contract(document, profile_registry=profile_registry)


__all__ = [
    "ContractRefusal",
    "DELEGATED_RULES",
    "FORMAT_DIALECT",
    "KNOWN_UNPINNED_DIALECTS",
    "MEMBER_KINDS",
    "NAMED_TYPE_KINDS",
    "PINNED_PROFILE_FACETS",
    "PRIMITIVES",
    "PROFILES",
    "UNPINNED_DIALECT_OBSERVATIONS",
    "inspect_candidate",
    "load_candidate_contract",
    "validate_contract",
]
