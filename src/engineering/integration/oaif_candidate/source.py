# SPDX-License-Identifier: Apache-2.0
"""Bounded, strict reading of a candidate OAIF 2.0.0 contract source.

The candidate revision refuses ambiguous input before any semantic question is
asked (OAIF2-004). The rules implemented here are the ones the frozen reference
checker applies: a 1 MiB file ceiling, nesting and node ceilings, no duplicate
keys, no non-string mapping keys, no anchors/aliases/explicit tags, no multiple
documents or YAML directives, and no inexact numeric tokens. Exact quantities are
strings, so a JSON ``1.5`` or a YAML ``1.50`` is a source-level refusal rather
than a value to be rounded; ``-0`` is refused as a noncanonical integer token.

YAML support is optional at runtime. ZARC declares no third-party runtime
dependency, and ``pyyaml`` is only hash-pinned in the CI tooling lock, so a
missing ``pyyaml`` raises :class:`SourceToolUnavailable` instead of being
silently substituted by a weaker reader. JSON sources load with the standard
library alone.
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

INT_RX = re.compile(r"-?(?:0|[1-9][0-9]*)\Z")
NUM_LIKE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
NON_FLOAT_TOKENS = (".nan", ".inf", "+.inf", "-.inf")


class SourceError(ValueError):
    """The source document is ambiguous, malformed or oversized."""

    def __init__(self, message):
        super().__init__(f"source: {message}")
        self.rule = "OAIF2-004"


class SourceToolUnavailable(SourceError):
    """A reader the source needs is not installed; nothing was inferred."""

    def __init__(self, message):
        ValueError.__init__(self, f"tool-unavailable: {message}")
        self.rule = "DEPENDENCY"


def _fail(message) -> None:
    raise SourceError(message)


def canonical_integer(token: str) -> int:
    """Parse a structural integer token, refusing noncanonical spellings."""
    if token == "-0" or len(token) > 17 or not INT_RX.fullmatch(token):
        _fail(f"noncanonical or oversized integer token {token[:40]!r}")
    value = int(token)
    if abs(value) > SAFE_INT:
        _fail("integer token exceeds interoperable range; use a string for exact quantities")
    return value


def refuse_number(token: str) -> None:
    _fail(f"non-integer or non-finite numeric token {token[:40]!r}; use a quoted exact value")


def unique_pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            _fail(f"duplicate key {key!r}")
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
                _fail("document nesting limit exceeded")
        elif char in "}]":
            level -= 1


def parse_json(text: str):
    _scan_json_depth(text)
    try:
        return json.loads(text, object_pairs_hook=unique_pairs, parse_int=canonical_integer,
                          parse_float=refuse_number, parse_constant=refuse_number)
    except json.JSONDecodeError as exc:
        raise SourceError(f"malformed JSON: {exc.msg}") from exc
    except RecursionError as exc:
        raise SourceError("source nesting exceeds the interpreter limit") from exc


def parse_yaml(text: str):
    if yaml is None:  # pragma: no cover - environment dependent
        raise SourceToolUnavailable(
            "pyyaml is not installed; controlled YAML sources cannot be read and no "
            "substitute parser was applied. JSON sources remain available.")
    try:
        return _parse_yaml_events(text)
    except yaml.YAMLError as exc:
        raise SourceError(f"malformed YAML: {str(exc)[:300]}") from exc
    except RecursionError as exc:
        raise SourceError("source nesting exceeds the interpreter limit") from exc


def _parse_yaml_events(text: str):
    from yaml.events import (AliasEvent, DocumentStartEvent, MappingEndEvent,
                             MappingStartEvent, SequenceEndEvent, SequenceStartEvent)
    from yaml.nodes import MappingNode, ScalarNode, SequenceNode

    level = documents = events = 0
    for event in yaml.parse(text, Loader=yaml.BaseLoader):
        events += 1
        if events > MAX_NODES * 2 + 10:
            _fail("document event limit exceeded")
        if isinstance(event, DocumentStartEvent):
            documents += 1
            if documents > 1 or event.version or event.tags:
                _fail("multiple documents and YAML directives are not supported")
        if isinstance(event, AliasEvent) or getattr(event, "anchor", None) is not None \
                or getattr(event, "tag", None) is not None:
            _fail("anchors, aliases and explicit YAML tags are not supported")
        if isinstance(event, (MappingStartEvent, SequenceStartEvent)):
            level += 1
            if level > MAX_DEPTH:
                _fail("document nesting limit exceeded")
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
                _fail("empty plain scalar; use null or quoted empty string")
            if INT_RX.fullmatch(value):
                return canonical_integer(value)
            if NUM_LIKE.fullmatch(value) or value.lower() in NON_FLOAT_TOKENS:
                refuse_number(value)
            return value
        if isinstance(node, SequenceNode):
            return [convert(child) for child in node.value]
        if isinstance(node, MappingNode):
            pairs = []
            for key, value in node.value:
                parsed_key = convert(key)
                if not isinstance(parsed_key, str):
                    _fail("mapping keys must be strings")
                pairs.append((parsed_key, convert(value)))
            return unique_pairs(pairs)
        _fail("empty or unsupported document")

    return convert(root)


def check_tree(value, depth: int = 1) -> None:
    """Bound the parsed tree and refuse anything the digest profile cannot carry."""
    pending = [(value, depth)]
    count = 0
    while pending:
        node, level = pending.pop()
        count += 1
        if count > MAX_NODES or level > MAX_DEPTH + 1:
            _fail("parsed node or depth limit exceeded")
        if isinstance(node, bool):
            continue
        if isinstance(node, dict):
            for key, child in node.items():
                if not isinstance(key, str):
                    _fail("mapping keys must be strings")
                pending.append((key, level + 1))
                pending.append((child, level + 1))
        elif isinstance(node, list):
            pending.extend((child, level + 1) for child in node)
        elif isinstance(node, str):
            try:
                node.encode("utf-8", errors="strict")
            except UnicodeEncodeError:
                _fail("invalid Unicode surrogate")
        elif node is None:
            continue
        elif isinstance(node, int):
            if abs(node) > SAFE_INT:
                _fail("integer exceeds interoperable range")
        else:
            _fail("unsupported structural value")


def read_source_bytes(path) -> bytes:
    path = Path(path)
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise SourceError(f"cannot read {path}: {exc}") from exc
    if len(data) > MAX_BYTES:
        _fail("file exceeds 1 MiB")
    return data


def load_source(path):
    """Parse a contract source file by extension, refusing ambiguous input."""
    path = Path(path)
    data = read_source_bytes(path)
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise SourceError(f"source is not valid UTF-8: {exc}") from exc
    suffix = path.suffix.lower()
    if suffix == ".json":
        value = parse_json(text)
    elif suffix in (".yaml", ".yml"):
        value = parse_yaml(text)
    else:
        _fail("expected .json, .yaml or .yml")
    check_tree(value)
    if not isinstance(value, dict):
        _fail("top-level document must be an object")
    return value


__all__ = [
    "MAX_BYTES",
    "MAX_DEPTH",
    "MAX_NODES",
    "SAFE_INT",
    "SourceError",
    "SourceToolUnavailable",
    "canonical_integer",
    "check_tree",
    "load_source",
    "parse_json",
    "parse_yaml",
    "refuse_number",
    "unique_pairs",
]
