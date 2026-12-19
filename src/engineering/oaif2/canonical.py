# SPDX-License-Identifier: Apache-2.0
"""OAIF 2.0.0 canonical JSON representation and semantic digest.

`specification/core.md` section 2 declares the representation: UTF-8, object
keys sorted by Unicode code point, compact ```,` and `:` separators, no
whitespace, no ASCII escaping beyond what JSON requires, array order preserved,
one final LF as a file delimiter, and a SHA-256 digest over the canonical bytes
*without* that LF. It is an OAIF-declared profile, explicitly not RFC 8785
compatible, so the encoder is written here instead of borrowing a generic JSON
library's defaults: `json.dumps` happens to agree today, and an independent
implementation that proves agreement is the evidence cross-repo identity needs.

Refusals are the load-bearing part. Only integers may appear as structural
numbers, so a float reaching the encoder is a defect rather than a formatting
choice; strings must encode as UTF-8 without surrogates; keys must be strings;
mapping order, depth and node count stay inside the reference ceilings.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from engineering.oaif2.yaml_subset import (
    INT_RX, MAX_BYTES, MAX_DEPTH, MAX_NODES, SAFE_INT, InvalidContract, fail,
    parse_yaml, strict_int,
)

_ESCAPES = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n",
            "\r": "\\r", "\t": "\\t"}


def check_tree(value: Any) -> None:
    """Bound the parsed structure and refuse anything JSON cannot carry exactly."""
    pending: list[tuple[Any, int]] = [(value, 1)]
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        if count > MAX_NODES or depth > MAX_DEPTH + 1:
            fail("source", "parsed node or depth limit exceeded")
        if isinstance(node, dict):
            for key, child in node.items():
                if not isinstance(key, str):
                    fail("source", "mapping keys must be strings")
                pending.append((key, depth + 1))
                pending.append((child, depth + 1))
        elif isinstance(node, list):
            pending.extend((child, depth + 1) for child in node)
        elif isinstance(node, str):
            try:
                node.encode("utf-8", errors="strict")
            except UnicodeEncodeError:
                fail("source", "invalid Unicode surrogate")
        elif node is None or isinstance(node, bool):
            continue
        elif isinstance(node, int):
            if abs(node) > SAFE_INT:
                fail("source", "integer exceeds interoperable range")
        else:
            fail("source", "unsupported structural value")


def _encode_string(value: str, out: list[str]) -> None:
    chunks = ['"']
    for char in value:
        replacement = _ESCAPES.get(char)
        if replacement is not None:
            chunks.append(replacement)
        elif ord(char) < 0x20:
            chunks.append(f"\\u{ord(char):04x}")
        else:
            chunks.append(char)
    chunks.append('"')
    out.append("".join(chunks))


def _encode(value: Any, out: list[str]) -> None:
    if isinstance(value, dict):
        out.append("{")
        for position, key in enumerate(sorted(value)):
            if position:
                out.append(",")
            _encode_string(key, out)
            out.append(":")
            _encode(value[key], out)
        out.append("}")
        return
    if isinstance(value, list):
        out.append("[")
        for position, child in enumerate(value):
            if position:
                out.append(",")
            _encode(child, out)
        out.append("]")
        return
    if isinstance(value, str):
        _encode_string(value, out)
        return
    if isinstance(value, bool):
        out.append("true" if value else "false")
        return
    if isinstance(value, int):
        out.append(str(value))
        return
    if value is None:
        out.append("null")
        return
    fail("canonical", "unsupported structural value")


def canonical(document: Any) -> bytes:
    """The canonical bytes the digest covers: no whitespace, no final LF."""
    check_tree(document)
    out: list[str] = []
    _encode(document, out)
    try:
        return "".join(out).encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        fail("canonical", "invalid Unicode surrogate")
        raise


def canonical_file(document: Any) -> bytes:
    """Canonical bytes plus the single LF that delimits an OAIF file."""
    return canonical(document) + b"\n"


def digest(document: Any) -> str:
    return hashlib.sha256(canonical(document)).hexdigest()


def unique_dict(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            fail("source", f"duplicate key {key!r}")
        result[key] = value
    return result


def no_number(token: str) -> None:
    fail("source", f"non-integer or non-finite numeric token {str(token)[:40]!r}; use a quoted exact value")


def scan_json_depth(text: str) -> None:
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
                fail("source", "document nesting limit exceeded")
        elif char in "}]":
            level -= 1


def parse_json(text: str) -> Any:
    """RFC 8259 input under the same structural refusals OAIF declares."""
    scan_json_depth(text)
    return json.loads(text, object_pairs_hook=unique_dict, parse_int=strict_int,
                      parse_float=no_number, parse_constant=no_number)


def load_document(data: bytes, name: str) -> Any:
    """Decode pinned bytes and parse them by the extension OAIF recognises."""
    if len(data) > MAX_BYTES:
        fail("source", "file exceeds 1 MiB")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        fail("source", f"source must be valid UTF-8: {exc}")
    lowered = name.lower()
    if lowered.endswith(".json"):
        value = parse_json(text)
    elif lowered.endswith((".yaml", ".yml")):
        value = parse_yaml(text)
    else:
        fail("source", "expected .json, .yaml or .yml")
    check_tree(value)
    if not isinstance(value, dict):
        fail("source", "top-level document must be an object")
    return value


__all__ = ["InvalidContract", "INT_RX", "MAX_BYTES", "MAX_DEPTH", "MAX_NODES", "SAFE_INT",
           "canonical", "canonical_file", "check_tree", "digest", "load_document",
           "no_number", "parse_json", "parse_yaml", "scan_json_depth", "strict_int",
           "unique_dict"]
