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
import math
from typing import Any

from engineering.integration.oaif.yaml_subset import (
    INT_RX, MAX_BYTES, MAX_DEPTH, MAX_NODES, SAFE_INT, InvalidContract, fail,
    parse_yaml, strict_int,
)

_ESCAPES = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n",
            "\r": "\\r", "\t": "\\t"}


def check_tree(value: Any, *, carrier: bool = False) -> None:
    """Bound the parsed structure and refuse anything JSON cannot carry exactly.

    ``carrier`` relaxes exactly one rule and nothing else: a JSON Schema carrier states its
    numeric bounds as JSON numbers, and `1.7976931348623157e+308` is neither an integer nor a
    quoted exact value, so the instance-document ban on non-integer tokens cannot be applied to
    it without refusing upstream's own normative file. Finite floats only -- the source ceiling,
    the node and depth ceilings, the duplicate-key refusal, the surrogate refusal and the
    integer-range rule are untouched, and a carrier tree still refuses to canonicalise.
    """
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
        elif carrier and isinstance(node, float):
            if not math.isfinite(node):
                fail("source", "carrier holds a non-finite numeric bound")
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


def bound_encoded_source(text: str) -> None:
    """The clause's first ceiling, measured on the encoded form it bounds.

    ``surrogatepass`` because a parsed string may already hold an unpaired surrogate,
    which the refusal below is not about: :func:`check_tree` rejects that separately, as
    an invalid Unicode surrogate rather than as an oversized source.
    """
    if len(text.encode("utf-8", errors="surrogatepass")) > MAX_BYTES:
        fail("source", f"source exceeds the {MAX_BYTES}-byte (1 MiB) ceiling")


def read_json_source(text: str) -> Any:
    """One RFC 8259 source under the whole `specification/core.md` section 2 read dialect.

    This is the composition the clause describes, not a new policy: the encoded-source
    ceiling, :func:`parse_json` under the structural refusals, then :func:`check_tree`.
    It is offered in text form, and without the top-level-object rule
    :func:`load_document` layers on, so one string can be handed to the JSON leg and to the YAML
    leg of this module without either one re-encoding it first. The second reader this used to
    name no longer exists: the designated read-dialect authority was
    `engineering.integration.oaif_candidate.source` (not the `...oaif.source` cited here, which
    never existed at that path), it was deleted at e93bdceb5, and
    `tests/test_oaif200_read_dialect_differential.py`, which compared the two verdicts case for
    case, was deleted at 0ed7ebc20. This is therefore the only ZARC implementation of the
    `core.md` section 2 read dialect, not a second opinion on one; the independent check that
    used to make that claim is `tests/test_oaif_yaml_subset_dialect.py` plus the pinned reference
    behaviour the corpus vectors encode.
    """
    bound_encoded_source(text)
    value = parse_json(text)
    check_tree(value)
    return value


def parse_schema_json(text: str) -> Any:
    """RFC 8259 input for a declared schema carrier.

    Same structural refusals as :func:`parse_json` -- depth scan, duplicate keys, strict
    integers, and `NaN`/`Infinity` literals still refused outright -- except numeric tokens that
    JSON writes as floats reach :func:`check_tree` as floats instead of being rejected unreadable.
    """
    scan_json_depth(text)
    return json.loads(text, object_pairs_hook=unique_dict, parse_int=strict_int,
                      parse_float=float, parse_constant=no_number)


def read_schema_carrier(text: str) -> Any:
    """The carrier leg of the same `core.md` section 2 composition."""
    bound_encoded_source(text)
    value = parse_schema_json(text)
    check_tree(value, carrier=True)
    return value


def load_schema_carrier(data: bytes, name: str) -> Any:
    """Parse pinned bytes that are declared to be a JSON Schema carrier, not an instance document.

    `edition6/bundle.schema.json` at `154a7585` bounds its float fields with the IEEE-754 limits
    written as JSON numbers, which the instance-document rule of `specification/core.md` section 2
    refuses by design -- that rule is about what an author may declare, and upstream applies no
    such rule to its own schema, reading it with `Draft202012Validator` in
    `.github/workflows/edition6.yml`. This route is the narrow place where that difference is
    admitted: it stays byte-pinned through `authority.artifact_bytes`, keeps every ceiling, and is
    reachable only for a path on `authority.SCHEMA_CARRIERS`.
    """
    if len(data) > MAX_BYTES:
        fail("source", "file exceeds 1 MiB")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        fail("source", f"source must be valid UTF-8: {exc}")
    if not name.lower().endswith(".json"):
        fail("source", "a schema carrier must be .json")
    value = read_schema_carrier(text)
    if not isinstance(value, dict):
        fail("source", "top-level document must be an object")
    return value


def read_yaml_source(text: str) -> Any:
    """The restricted YAML subset leg of the same `core.md` section 2 composition."""
    bound_encoded_source(text)
    value = parse_yaml(text)
    check_tree(value)
    return value


def load_edition6_payload(data: bytes, name: str) -> Any:
    """Parse pinned bytes declared to be an Edition 6 bundle payload document.

    `edition6/LANGUAGE.md`, "Read rules" at `154a75858`, states the Edition 6 numeric law for
    payloads: reject duplicate object keys before validation, reject non-finite numbers and
    integers outside the safe interval, and carry the declared floating formats (binary16/32/64
    with finite values; the twin fields and the km/h-to-m/s conversions are floats by design).
    That is the same composition the carrier leg already implements -- `parse_schema_json` plus
    `check_tree` with finite floats admitted -- so this route reuses it rather than widening
    :func:`load_document`, which must keep refusing float tokens for the documents
    `specification/core.md` section 2 governs. The caller must present a top-level object, like
    any other document; the example-file admission itself lives in
    `authority.edition6_payload_document`, so a path outside the corpus-named example set cannot
    reach this reader by accident.
    """
    if len(data) > MAX_BYTES:
        fail("source", "file exceeds 1 MiB")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        fail("source", f"source must be valid UTF-8: {exc}")
    if not name.lower().endswith(".json"):
        fail("source", "an edition-6 payload document must be .json")
    value = read_schema_carrier(text)
    if not isinstance(value, dict):
        fail("source", "top-level document must be an object")
    return value


def load_document(data: bytes, name: str) -> Any:
    """Decode pinned bytes and parse them by the extension OAIF recognises.

    The final check is a document-kind rule, not a read-dialect rule: `core.md` section 2
    bounds the *source*, and "top-level document must be an object" comes from the contract
    grammar. It stays out of `read_json_source`/`read_yaml_source` for that reason.
    """
    if len(data) > MAX_BYTES:
        fail("source", "file exceeds 1 MiB")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        fail("source", f"source must be valid UTF-8: {exc}")
    lowered = name.lower()
    if lowered.endswith(".json"):
        value = read_json_source(text)
    elif lowered.endswith((".yaml", ".yml")):
        value = read_yaml_source(text)
    else:
        fail("source", "expected .json, .yaml or .yml")
    if not isinstance(value, dict):
        fail("source", "top-level document must be an object")
    return value


__all__ = ["InvalidContract", "INT_RX", "MAX_BYTES", "MAX_DEPTH", "MAX_NODES", "SAFE_INT",
           "bound_encoded_source", "canonical", "canonical_file", "check_tree", "digest",
           "load_document", "load_edition6_payload", "load_schema_carrier", "no_number",
           "parse_json", "parse_schema_json",
           "parse_yaml", "read_json_source", "read_schema_carrier",
           "read_yaml_source", "scan_json_depth", "strict_int", "unique_dict"]
