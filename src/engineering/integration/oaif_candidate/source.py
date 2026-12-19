# SPDX-License-Identifier: Apache-2.0
"""The single ZARC implementation of the OAIF 2.0.0 read dialect: the authority.

Designated read-dialect authority for the 2.0.0 candidate band (resolves RI-15).
``specification/core.md:24`` is the clause, and the designation follows from what
that clause actually obliges rather than from preference:

* "Author in a restricted YAML 1.2-style JSON-compatible subset or RFC 8259 JSON"
  - both source forms are read here (:func:`parse_yaml`, :func:`parse_json`);
* "The parser rejects aliases, anchors, explicit tags, directives, duplicate keys
  and multiple documents" - all six are refused here;
* "JSON rejects duplicate names and nonstandard constants" - both are refused here;
* "UTF-8 only; invalid Unicode surrogate code points refused" - refused in
  :func:`check_tree`;
* "Structural integer tokens are restricted to +/- (2^53-1)" and "Only lowercase
  true/false/null and canonical integer tokens are implicitly interpreted" - the
  range bound and the canonical-spelling bound (which refuses ``-0``) are both
  enforced in :func:`canonical_integer`;
* "The reference parser limits encoded source to 1 MiB, nesting to 48 levels and
  parsed nodes to 50,000" - :data:`MAX_BYTES`, :data:`MAX_DEPTH`, :data:`MAX_NODES`.

Every refusal carries :attr:`SourceError.clause`, the ``core.md`` line that imposes
it, and :attr:`SourceError.refusal`, a stable machine code. Those two attributes are
what let a differential test require agreement between readers on the *reason* for a
refusal and not merely on the fact of one.

The candidate revision refuses ambiguous input before any semantic question is
asked (OAIF2-004). YAML support is optional at runtime. ZARC declares no
third-party runtime dependency, and ``pyyaml`` is only hash-pinned in the CI
tooling lock, so a missing ``pyyaml`` raises :class:`SourceToolUnavailable` instead
of being silently substituted by a weaker reader. JSON sources load with the
standard library alone.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

try:  # optional engineering-tooling dependency, never a runtime requirement
    import yaml
except ImportError:  # pragma: no cover - exercised only on installs without pyyaml
    yaml = None

MAX_BYTES = 1_048_576
MAX_DEPTH = 48
MAX_NODES = 50_000
SAFE_INT = (1 << 53) - 1

# The clause each refusal implements. core.md:24 is the read dialect; core.md:26 is
# the canonicalisation profile, which lives in ``representation`` rather than here.
READ_DIALECT_CLAUSE = "core.md:24"
CANONICALISATION_CLAUSE = "core.md:26"
READ_DIALECT_AUTHORITY = "engineering.integration.oaif_candidate.source"
READ_DIALECT_CLAUSE_PATH = "docs/upstream/oaif-2.0.0/specification/core.md:24"

INT_RX = re.compile(r"-?(?:0|[1-9][0-9]*)\Z")
NUM_LIKE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
NON_FLOAT_TOKENS = (".nan", ".inf", "+.inf", "-.inf")


class SourceError(ValueError):
    """The source document is ambiguous, malformed or oversized.

    ``clause`` and ``refusal`` are part of the contract this module publishes: the
    refusal codes are stable identifiers for the obligation that fired, and every one
    of them resolves to a line of ``specification/core.md``. A reader that disagrees
    with this module about either is detected by
    ``tests/test_oaif200_read_dialect_differential.py``.
    """

    def __init__(self, message, refusal: str = "malformed-source",
                 clause: str = READ_DIALECT_CLAUSE):
        super().__init__(f"source: {message}")
        self.rule = "OAIF2-004"
        self.refusal = refusal
        self.clause = clause
        self.detail = message


class SourceToolUnavailable(SourceError):
    """A reader the source needs is not installed; nothing was inferred."""

    def __init__(self, message):
        ValueError.__init__(self, f"tool-unavailable: {message}")
        self.rule = "DEPENDENCY"
        self.refusal = "tool-unavailable"
        self.clause = None
        self.detail = message


def _fail(message, refusal: str = "malformed-source") -> None:
    raise SourceError(message, refusal=refusal)


def canonical_integer(token: str, where: str = "structural position") -> int:
    """Parse a structural integer token, refusing noncanonical spellings.

    ``core.md:24`` interprets only "canonical integer tokens" implicitly, so ``-0``,
    ``+7``, ``007`` and a 0-padded form are refused rather than read as a number, and
    the +/- (2^53-1) bound is a separate refusal so the two obligations can be told
    apart downstream.
    """
    if token == "-0" or len(token) > 17 or not INT_RX.fullmatch(token):
        _fail(f"{where}: noncanonical integer token {token[:40]!r}; only canonical "
              f"integer tokens are implicitly interpreted", refusal="noncanonical-integer")
    value = int(token)
    if abs(value) > SAFE_INT:
        _fail(f"{where}: integer {value} exceeds +/- (2^53-1); use a string for exact "
              f"quantities", refusal="integer-range")
    return value


def refuse_number(token: str, where: str = "structural position") -> None:
    _fail(f"{where}: non-integer structural number {token[:40]!r}; exact quantities use "
          f"strings", refusal="non-integer-number")


def refuse_constant(token: str, where: str = "structural position") -> None:
    _fail(f"{where}: nonstandard constant {token!r}", refusal="nonstandard-constant")


def unique_pairs(pairs, where: str = "document") -> dict:
    seen = {}
    for key, value in pairs:
        if key in seen:
            _fail(f"{where}: duplicate member {key!r}", refusal="duplicate-member")
        seen[key] = value
    return seen


def _scan_json_depth(text: str) -> None:
    level = 0
    quote = escape = False
    for char in text:
        if quote:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                quote = False
        elif char == '"':
            quote = True
        elif char in "{[":
            level += 1
            if level > MAX_DEPTH:
                _fail(f"document nesting exceeds {MAX_DEPTH} levels", refusal="resource-limit")
        elif char in "}]":
            level -= 1


def parse_json(text: str):
    _scan_json_depth(text)
    try:
        return json.loads(text, object_pairs_hook=unique_pairs, parse_int=canonical_integer,
                          parse_float=refuse_number, parse_constant=refuse_constant)
    except json.JSONDecodeError as exc:
        # ``exc.msg`` keeps the underlying reason ("Extra data" is how a second document
        # in one stream surfaces), so the refusal stays attributable to core.md:24's
        # "rejects ... multiple documents" rather than to an opaque decode failure.
        raise SourceError(f"malformed JSON: {exc.msg}", refusal="malformed-source") from exc
    except RecursionError as exc:
        raise SourceError("source nesting exceeds the interpreter limit",
                          refusal="resource-limit") from exc


def parse_yaml(text: str):
    if yaml is None:  # pragma: no cover - environment dependent
        raise SourceToolUnavailable(
            "pyyaml is not installed; controlled YAML sources cannot be read and no "
            "substitute parser was applied. JSON sources remain available.")
    try:
        return _parse_yaml_events(text)
    except yaml.YAMLError as exc:
        raise SourceError(f"malformed YAML: {str(exc)[:300]}", refusal="malformed-source") from exc
    except RecursionError as exc:
        raise SourceError("source nesting exceeds the interpreter limit",
                          refusal="resource-limit") from exc


def _parse_yaml_events(text: str):
    from yaml.events import (AliasEvent, DocumentStartEvent, MappingEndEvent,
                             MappingStartEvent, SequenceEndEvent, SequenceStartEvent)
    from yaml.nodes import MappingNode, ScalarNode, SequenceNode

    level = documents = events = 0
    for event in yaml.parse(text, Loader=yaml.BaseLoader):
        events += 1
        if events > MAX_NODES * 2 + 10:
            _fail(f"document events exceed the {MAX_NODES} parsed-node ceiling",
                  refusal="resource-limit")
        if isinstance(event, DocumentStartEvent):
            documents += 1
            if documents > 1 or event.version or event.tags:
                _fail("multiple documents and YAML directives are not supported",
                      refusal="multiple-documents")
        if isinstance(event, AliasEvent) or getattr(event, "anchor", None) is not None \
                or getattr(event, "tag", None) is not None:
            _fail("anchors, aliases and explicit YAML tags are not supported",
                  refusal="authoring-construct")
        if isinstance(event, (MappingStartEvent, SequenceStartEvent)):
            level += 1
            if level > MAX_DEPTH:
                _fail(f"document nesting exceeds {MAX_DEPTH} levels", refusal="resource-limit")
        elif isinstance(event, (MappingEndEvent, SequenceEndEvent)):
            level -= 1

    root = yaml.compose(text, Loader=yaml.BaseLoader)

    def convert(node):
        if isinstance(node, ScalarNode):
            value = node.value
            if node.style is not None:
                return value
            if value in ("true", "false", "null"):
                return {"true": True, "false": False, "null": None}[value]
            if not value:
                _fail("empty plain scalar; use null or quoted empty string",
                      refusal="empty-scalar")
            if INT_RX.fullmatch(value):
                return canonical_integer(value, where="plain scalar")
            if NUM_LIKE.fullmatch(value):
                refuse_number(value, where="plain scalar")
            if value.lower() in NON_FLOAT_TOKENS:
                refuse_constant(value, where="plain scalar")
            return value
        if isinstance(node, SequenceNode):
            return [convert(child) for child in node.value]
        if isinstance(node, MappingNode):
            pairs = []
            for key, value in node.value:
                parsed_key = convert(key)
                if not isinstance(parsed_key, str):
                    _fail("mapping keys must be strings", refusal="non-string-key")
                pairs.append((parsed_key, convert(value)))
            return unique_pairs(pairs)
        _fail("empty or unsupported document", refusal="malformed-source")

    return convert(root)


def check_tree(value, depth: int = 1) -> None:
    """Bound the parsed tree and refuse anything the digest profile cannot carry.

    This is the read-path half of ``core.md:24`` that a parser alone cannot do: the
    node and nesting ceilings, the string-key rule, the surrogate rule and the
    integer bound are properties of the parsed tree, not of the token stream. It is
    therefore part of the dialect, not an extra, and :func:`read_json_source` and
    :func:`read_yaml_source` apply it unconditionally.
    """
    pending = [(value, depth, "document")]
    count = 0
    while pending:
        node, level, path = pending.pop()
        count += 1
        if count > MAX_NODES or level > MAX_DEPTH + 1:
            _fail(f"{path}: parsed node or depth limit exceeded", refusal="resource-limit")
        if isinstance(node, bool):
            continue
        if isinstance(node, dict):
            for key, child in node.items():
                if not isinstance(key, str):
                    _fail(f"{path}: mapping keys must be strings", refusal="non-string-key")
                pending.append((key, level + 1, f"{path}.{key}"))
                pending.append((child, level + 1, f"{path}.{key}"))
        elif isinstance(node, list):
            pending.extend((child, level + 1, f"{path}[{index}]")
                           for index, child in enumerate(node))
        elif isinstance(node, str):
            try:
                node.encode("utf-8", errors="strict")
            except UnicodeEncodeError:
                _fail(f"{path}: lone surrogate code point", refusal="lone-surrogate")
        elif node is None:
            continue
        elif isinstance(node, int):
            if abs(node) > SAFE_INT:
                _fail(f"{path}: integer {node} exceeds +/- (2^53-1)", refusal="integer-range")
        else:
            _fail(f"{path}: unsupported structural value {type(node).__name__}",
                  refusal="unsupported-value")


def read_source_bytes(path) -> bytes:
    path = Path(path)
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise SourceError(f"cannot read {path}: {exc}", refusal="unreadable-source") from exc
    if len(data) > MAX_BYTES:
        _fail(f"file exceeds the {MAX_BYTES}-byte (1 MiB) source ceiling",
              refusal="resource-limit")
    return data


def _bound_encoded_source(text: str) -> None:
    """Apply the 1 MiB ceiling to a source handed over already decoded."""
    if len(text.encode("utf-8", errors="surrogatepass")) > MAX_BYTES:
        _fail(f"encoded source exceeds the {MAX_BYTES}-byte (1 MiB) ceiling",
              refusal="resource-limit")


def read_json_source(text: str):
    """Read one complete JSON source under the whole of the core.md:24 dialect.

    The ceiling, the token refusals and the tree checks are one read, not three
    steps a caller has to remember to compose; this is the entry point a consumer
    band uses, and :func:`load_source` delegates to it.
    """
    _bound_encoded_source(text)
    value = parse_json(text)
    check_tree(value)
    return value


def read_yaml_source(text: str):
    """Read one complete YAML source under the whole of the core.md:24 dialect."""
    _bound_encoded_source(text)
    value = parse_yaml(text)
    check_tree(value)
    return value


def load_source(path):
    """Parse a contract source file by extension, refusing ambiguous input."""
    path = Path(path)
    data = read_source_bytes(path)
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise SourceError(f"source is not valid UTF-8: {exc}", refusal="invalid-utf8") from exc
    suffix = path.suffix.lower()
    if suffix == ".json":
        value = read_json_source(text)
    elif suffix in (".yaml", ".yml"):
        value = read_yaml_source(text)
    else:
        _fail("expected .json, .yaml or .yml", refusal="unsupported-extension")
    if not isinstance(value, dict):
        _fail("top-level document must be an object", refusal="non-object-document")
    return value


__all__ = [
    "CANONICALISATION_CLAUSE",
    "MAX_BYTES",
    "MAX_DEPTH",
    "MAX_NODES",
    "READ_DIALECT_AUTHORITY",
    "READ_DIALECT_CLAUSE",
    "READ_DIALECT_CLAUSE_PATH",
    "SAFE_INT",
    "SourceError",
    "SourceToolUnavailable",
    "canonical_integer",
    "check_tree",
    "load_source",
    "parse_json",
    "parse_yaml",
    "read_json_source",
    "read_yaml_source",
    "refuse_constant",
    "refuse_number",
    "unique_pairs",
]
