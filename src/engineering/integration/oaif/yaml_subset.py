# SPDX-License-Identifier: Apache-2.0
"""Dependency-free parser for the restricted YAML subset OAIF 2.0.0 admits.

OAIF 2.0.0 authors contracts in "a restricted YAML 1.2-style JSON-compatible
subset" (`specification/core.md` section 2) and the pinned reference checker is
built on PyYAML with `BaseLoader`. ZARC must reach the same verdict on the same
bytes without inheriting a permissive YAML dependency, because a general-purpose
parser silently *accepts* documents OAIF refuses: merge keys, anchors,
timestamps as dates, `yes`/`on` as booleans, `.inf` as a float. Each of those
would change the canonical digest or smuggle a non-integer structural number
into a contract. So this module implements the admitted subset and refuses
everything else rather than guessing a meaning.

Admitted: one document, optionally opened by a `---` marker; block mappings;
block sequences, including the same-indentation form the pinned examples use
for `range:` and `transitions:`; single-line flow mappings and sequences (the
examples use the empty `{}` form); plain, single-quoted and double-quoted
scalars; whole-line and trailing comments; and `true`, `false`, `null` and
canonical integer tokens as the only implicit interpretations.

Refused: tabs anywhere outside a quoted scalar or a comment, anchors, aliases, explicit tags,
directives, multiple documents, duplicate keys, non-string mapping keys, block scalars
(`|`, `>`), multi-line plain scalars, flow collections spanning lines, explicit
`? key` entries, merge keys, decimal and exponent numeric tokens, non-finite
numeric tokens, integer tokens outside +/- (2^53-1) and documents past the
nesting, node or byte limits.

Implicit typing follows the reference `parse_yaml` exactly: a quoted scalar is
always a string. No third-party imports.
"""
from __future__ import annotations

import re
import json

MAX_BYTES = 1_048_576
MAX_DEPTH = 48
MAX_NODES = 50_000
SAFE_INT = (1 << 53) - 1

INT_RX = re.compile(r"-?(?:0|[1-9][0-9]*)\Z")
NUM_LIKE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")

BLOCK_INDICATORS = "#,[]{}&*!|>%@`"
ANCHOR_LIKE = "#&*!`@"
DOUBLE_ESCAPES = {
    "0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v",
    "f": "\f", "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\",
    "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029",
}


#: The `specification/core.md:24` obligations this module's own wording refuses, named with
#: the refusal codes this package attaches to them. They were aligned to a separate designated
#: read-dialect authority, and that alignment no longer exists: the module was
#: `engineering.integration.oaif_candidate.source` (not the `...oaif.source` this text used to
#: name, which never existed at that path) and it was deleted at e93bdceb5, and the differential
#: suite `tests/test_oaif200_read_dialect_differential.py` that fed the same vectors to both
#: readers was deleted at 0ed7ebc20. So nothing compares these verdicts against a second
#: implementation any more, and this table must not be read as an echo of an authority. What
#: remains is narrower and is the only claim made here:
#: `tests/test_oaif_yaml_subset_dialect.py` asserts that each message below carries exactly this
#: code together with the `DIALECT_CLAUSE` citation, so loosening, rewording or reclassifying one
#: turns that suite red. Nothing here invents a code the table does not use.
DIALECT_CLAUSE = "core.md:24"
SOURCE_REFUSAL_CODES = (
    ("duplicate key", "duplicate-member"),
    ("non-integer or non-finite numeric token", "non-integer-number"),
    ("integer token exceeds interoperable range", "integer-range"),
    ("noncanonical or oversized integer token", "noncanonical-integer"),
    ("invalid Unicode surrogate", "lone-surrogate"),
    ("mapping keys must be strings", "non-string-key"),
    ("content before the document start marker", "multiple-documents"),
    ("YAML directives are not supported", "authoring-construct"),
    ("unsupported scalar indicator", "authoring-construct"),
    ("exceeds the", "resource-limit"),
    ("nesting", "resource-limit"),
)


class InvalidContract(ValueError):
    """Expected invalid source, structure or proposed semantics.

    ``clause`` and ``refusal`` are empty unless the refusal is one of the read-dialect
    obligations mapped in :data:`SOURCE_REFUSAL_CODES`; a structure or semantics refusal is
    not a `core.md:24` refusal and must not borrow the citation.
    """

    clause = ""
    refusal = ""


def fail(where: str, message: str) -> None:
    exc = InvalidContract(f"{where}: {message}")
    if where == "source":
        for needle, code in SOURCE_REFUSAL_CODES:
            if needle in message:
                exc.clause = DIALECT_CLAUSE
                exc.refusal = code
                break
    raise exc


def strict_int(token: str) -> int:
    if token == "-0" or len(token) > 17 or not INT_RX.fullmatch(token):
        fail("source", "noncanonical or oversized integer token")
    value = int(token)
    if abs(value) > SAFE_INT:
        fail("source", "integer token exceeds interoperable range; use a string for exact quantities")
    return value


def plain_scalar(value: str) -> object:
    """The reference implicit interpretation: three keywords and canonical integers only."""
    if value in ("true", "false", "null"):
        return {"true": True, "false": False, "null": None}[value]
    if not value:
        fail("source", "empty plain scalar; use null or quoted empty string")
    if INT_RX.fullmatch(value):
        return strict_int(value)
    if NUM_LIKE.fullmatch(value) or value.lower() in (".nan", ".inf", "+.inf", "-.inf"):
        fail("source", f"non-integer or non-finite numeric token {value[:40]!r}; use a quoted exact value")
    return value


class _Cursor:
    """Per-parse counters, so the reference node and nesting ceilings hold."""

    __slots__ = ("nodes",)

    def __init__(self) -> None:
        self.nodes = 0

    def counted(self, depth: int) -> None:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            fail("source", "document event limit exceeded")
        if depth > MAX_DEPTH:
            fail("source", "document nesting limit exceeded")


class _Line:
    __slots__ = ("indent", "text", "number")

    def __init__(self, indent: int, text: str, number: int) -> None:
        self.indent = indent
        self.text = text
        self.number = number


def _strip_comment(text: str) -> str:
    quote = None
    escaped = False
    for position, char in enumerate(text):
        if quote:
            if escaped:
                escaped = False
            elif quote == '"' and char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "'\"":
            quote = char
        elif char == "#" and (position == 0 or text[position - 1] in " \t"):
            return text[:position].rstrip(" ")
    return text.rstrip(" ")


def _refuse_stray_tabs(text: str, number: int) -> None:
    """Refuse every tab outside a quoted scalar, which is every tab the reference refuses.

    `yaml.scan.Scanner.scan_to_next_token` steps over a space and nothing else, so PyYAML under
    `BaseLoader` answers "found character TAB that cannot start any token" for `a:`+TAB+`b`,
    `-`+TAB+`1`, `a: b`+TAB, `a: [1,`+TAB+`2]` and a tab-only blank line, and admits a tab only inside
    a quoted scalar or inside comment prose. Before this guard existed the module refused the
    indentation position alone and *valued* the rest: a document of `a:` / two-space `b:`+TAB+`c`
    came back as `{"a": "b:`+TAB+`c"}` — a parsed document with a canonical digest, where the pinned
    reference has no document at all. That is the false PASS this parser exists to prevent, and it is
    why the whole content line is scanned rather than only its leading indentation.

    `text` arrives with any trailing comment already removed by :func:`_strip_comment`, which walks the
    same quote state, so a tab inside comment prose is never seen here and stays admitted. The
    quotation marks and tab characters are spelled out in words above because a literal tab inside
    this docstring would be exactly the byte this function refuses to admit.
    """
    quote = None
    escaped = False
    for char in text:
        if quote:
            if escaped:
                escaped = False
            elif quote == '"' and char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "'\"":
            quote = char
        elif char == "\t":
            fail("source", f"line {number}: a tab is not admitted separation outside a quoted scalar")


def _logical_lines(text: str) -> list[_Line]:
    lines: list[_Line] = []
    for number, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        body = raw.lstrip(" ")
        if body.startswith("\t") and body.strip():
            fail("source", f"line {number}: tab used in indentation")
        indent = len(raw) - len(body)
        content = _strip_comment(body)
        if not content:
            continue
        _refuse_stray_tabs(content, number)
        if content.startswith("%"):
            fail("source", f"line {number}: YAML directives are not supported")
        if content == "...":
            fail("source", f"line {number}: explicit document end markers are not supported")
        if content.startswith("--- "):
            fail("source", f"line {number}: content on the document start marker is not supported")
        lines.append(_Line(indent, content, number))
    return lines


def _split_documents(lines: list[_Line]) -> list[_Line]:
    markers = [index for index, line in enumerate(lines) if line.text == "---" and line.indent == 0]
    if not markers:
        return lines
    if markers[0] != 0:
        fail("source", "content before the document start marker is not supported")
    if len(markers) > 1:
        fail("source", "multiple documents and YAML directives are not supported")
    return lines[1:]


def _is_sequence_item(text: str) -> bool:
    return text == "-" or text.startswith("- ")


def _top_level_colon(text: str) -> int:
    """Index of the block-context key separator, or -1 when the line is a scalar."""
    quote = None
    escaped = False
    flow = 0
    for position, char in enumerate(text):
        if quote:
            if escaped:
                escaped = False
            elif quote == '"' and char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "'\"":
            quote = char
        elif char in "[{":
            flow += 1
        elif char in "]}":
            flow -= 1
            if flow < 0:
                fail("source", f"unbalanced flow collection: {text[:60]!r}")
        elif char == ":" and flow == 0 and (position + 1 == len(text) or text[position + 1] == " "):
            return position
    if quote or flow:
        fail("source", f"unterminated quoted or flow scalar: {text[:60]!r}")
    return -1


def _unquote_double(body: str, number: int) -> str:
    out: list[str] = []
    position = 1
    end = len(body) - 1
    while position < end:
        char = body[position]
        if char != "\\":
            out.append(char)
            position += 1
            continue
        position += 1
        if position >= end:
            fail("source", f"line {number}: truncated escape in double-quoted scalar")
        marker = body[position]
        position += 1
        if marker in ("x", "u", "U"):
            width = {"x": 2, "u": 4, "U": 8}[marker]
            digits = body[position:position + width]
            if len(digits) != width or not re.fullmatch("[0-9a-fA-F]+", digits):
                fail("source", f"line {number}: invalid {marker} escape sequence")
            out.append(chr(int(digits, 16)))
            position += width
            continue
        if marker not in DOUBLE_ESCAPES:
            fail("source", f"line {number}: unsupported escape \\{marker}")
        out.append(DOUBLE_ESCAPES[marker])
    return "".join(out)


def _unquote_single(body: str, number: int) -> str:
    out: list[str] = []
    position = 1
    end = len(body) - 1
    while position < end:
        char = body[position]
        if char != "'":
            out.append(char)
            position += 1
            continue
        if position + 1 >= end or body[position + 1] != "'":
            fail("source", f"line {number}: malformed single-quoted scalar")
        out.append("'")
        position += 2
    return "".join(out)


def _quoted_value(raw: str, number: int) -> str:
    if raw[0] == '"':
        return _unquote_double(raw, number)
    return _unquote_single(raw, number)


def _read_quoted(text: str, position: int, number: int) -> tuple[str, int]:
    quote = text[position]
    end = position + 1
    escaped = False
    while end < len(text):
        char = text[end]
        if escaped:
            escaped = False
        elif quote == '"' and char == "\\":
            escaped = True
        elif char == quote:
            if quote == "'" and end + 1 < len(text) and text[end + 1] == "'":
                end += 2
                continue
            return text[position:end + 1], end + 1
        end += 1
    fail("source", f"line {number}: unterminated quoted scalar in flow collection")


def _flow_scalar(text: str, position: int, number: int) -> tuple[str, int]:
    start = position
    while position < len(text) and text[position] not in ",:[]{}":
        position += 1
    if text[start:position].strip()[:1] in ("", "&", "*", "!"):
        fail("source", f"line {number}: anchors, aliases and tags are not supported")
    return text[start:position], position


def _skip_spaces(text: str, position: int) -> int:
    while position < len(text) and text[position] == " ":
        position += 1
    return position


def _parse_flow_value(text: str, position: int, number: int, cursor: _Cursor,
                       depth: int) -> tuple[object, int]:
    position = _skip_spaces(text, position)
    if position >= len(text):
        fail("source", f"line {number}: truncated flow collection")
    char = text[position]
    if char in "[{":
        return _parse_flow_collection(text, position, number, cursor, depth)
    if char in "'\"":
        raw, position = _read_quoted(text, position, number)
        cursor.counted(depth)
        return _quoted_value(raw, number), position
    cursor.counted(depth)
    raw, position = _flow_scalar(text, position, number)
    if not raw.strip():
        fail("source", f"line {number}: empty plain scalar in flow collection")
    if raw[0] in BLOCK_INDICATORS or raw[0] == "?":
        fail("source", f"line {number}: unsupported indicator {raw[0]!r} in flow scalar")
    return plain_scalar(raw.strip()), position


def _parse_flow_collection(text: str, position: int, number: int, cursor: _Cursor,
                            depth: int) -> tuple[object, int]:
    opening = text[position]
    closing = "]" if opening == "[" else "}"
    if depth > MAX_DEPTH:
        fail("source", "document nesting limit exceeded")
    cursor.counted(depth)
    position = _skip_spaces(text, position + 1)
    if position < len(text) and text[position] == closing:
        return ([] if opening == "[" else {}), position + 1
    if opening == "[":
        items: list[object] = []
        while True:
            value, position = _parse_flow_value(text, position, number, cursor, depth + 1)
            items.append(value)
            position = _skip_spaces(text, position)
            if position >= len(text):
                fail("source", f"line {number}: unterminated flow sequence")
            if text[position] == ",":
                position = _skip_spaces(text, position + 1)
                if position < len(text) and text[position] == closing:
                    fail("source", f"line {number}: trailing comma in flow sequence")
                continue
            if text[position] == closing:
                return items, position + 1
            fail("source", f"line {number}: expected ',' or ']' in flow sequence")
    mapping: dict[str, object] = {}
    while True:
        key, position = _parse_flow_value(text, position, number, cursor, depth + 1)
        if not isinstance(key, str):
            fail("source", "mapping keys must be strings")
        position = _skip_spaces(text, position)
        if position >= len(text) or text[position] != ":":
            fail("source", f"line {number}: flow mapping entry needs ':' after its key")
        value, position = _parse_flow_value(text, position + 1, number, cursor, depth + 1)
        if key in mapping:
            fail("source", f"duplicate key {key!r}")
        mapping[key] = value
        position = _skip_spaces(text, position)
        if position >= len(text):
            fail("source", f"line {number}: unterminated flow mapping")
        if text[position] == ",":
            position = _skip_spaces(text, position + 1)
            if position < len(text) and text[position] == closing:
                fail("source", f"line {number}: trailing comma in flow mapping")
            continue
        if text[position] == closing:
            return mapping, position + 1
        fail("source", f"line {number}: expected ',' or '{closing}' in flow mapping")


def _scalar_value(text: str, cursor: _Cursor, depth: int, number: int) -> object:
    cursor.counted(depth)
    head = text[0]
    if head in ANCHOR_LIKE:
        fail("source", f"line {number}: unsupported scalar indicator {head!r}")
    if head == "?":
        fail("source", f"line {number}: explicit keys are not supported")
    if head in "'\"":
        # A lone pair of matching quotes is a complete empty quoted scalar, not an
        # unterminated one; the flow-mapping reader accepts `{a: ""}` the same way.
        if len(text) == 2 and text[1] == text[0]:
            return _quoted_value(text, number)
        if len(text) < 2 or text[-1] != text[0] or text[1] == text[0]:
            fail("source", f"line {number}: unterminated quoted scalar")
        return _quoted_value(text, number)
    if head in "[{":
        value, position = _parse_flow_collection(text, 0, number, cursor, depth)
        if position != len(text):
            fail("source", f"line {number}: trailing content after flow collection")
        return value
    if head in BLOCK_INDICATORS or head == "|" or head == ">" or text[-1] == ":":
        fail("source", f"line {number}: unsupported construct {text[:40]!r}")
    return plain_scalar(text)


def _parse_block(lines: list[_Line], index: int, indent: int, cursor: _Cursor,
                  depth: int) -> tuple[object, int]:
    if index >= len(lines):
        fail("source", "empty or unsupported document")
    if lines[index].indent != indent:
        fail("source", f"line {lines[index].number}: inconsistent indentation")
    if _is_sequence_item(lines[index].text):
        return _parse_sequence(lines, index, indent, cursor, depth)
    if _top_level_colon(lines[index].text) >= 0:
        return _parse_mapping(lines, index, indent, cursor, depth)
    value = _scalar_value(lines[index].text, cursor, depth, lines[index].number)
    index += 1
    if index < len(lines) and lines[index].indent > indent:
        fail("source", f"line {lines[index].number}: multi-line plain scalars are not supported")
    return value, index


def _parse_sequence(lines: list[_Line], index: int, indent: int, cursor: _Cursor,
                    depth: int) -> tuple[list[object], int]:
    cursor.counted(depth)
    items: list[object] = []
    while index < len(lines):
        line = lines[index]
        if line.indent < indent:
            break
        if line.indent > indent:
            fail("source", f"line {line.number}: unexpected indentation inside a sequence")
        if not _is_sequence_item(line.text):
            break
        rest = line.text[1:].lstrip(" ")
        offset = indent + 1 + (len(line.text) - 1 - len(rest))
        if not rest:
            index += 1
            if index >= len(lines) or lines[index].indent <= indent:
                fail("source", f"line {line.number}: empty sequence entry")
            value, index = _parse_block(lines, index, lines[index].indent, cursor, depth + 1)
        else:
            lines[index] = _Line(offset, rest, line.number)
            value, index = _parse_block(lines, index, offset, cursor, depth + 1)
        items.append(value)
    return items, index


def _parse_mapping(lines: list[_Line], index: int, indent: int, cursor: _Cursor,
                   depth: int) -> tuple[dict[str, object], int]:
    cursor.counted(depth)
    mapping: dict[str, object] = {}
    while index < len(lines):
        line = lines[index]
        if line.indent < indent:
            break
        if line.indent > indent:
            fail("source", f"line {line.number}: unexpected indentation inside a mapping")
        if _is_sequence_item(line.text):
            break
        position = _top_level_colon(line.text)
        if position < 0:
            fail("source", f"line {line.number}: expected 'key: value' in a block mapping")
        key_text = line.text[:position].strip()
        rest = line.text[position + 1:].strip()
        if key_text.startswith("<<") or key_text[:1] in ("|", ">"):
            fail("source", f"line {line.number}: merge keys and block scalars are not supported")
        if not key_text:
            fail("source", f"line {line.number}: empty mapping key")
        key = _scalar_value(key_text, cursor, depth + 1, line.number)
        if not isinstance(key, str):
            fail("source", "mapping keys must be strings")
        if key in mapping:
            fail("source", f"duplicate key {key!r}")
        index += 1
        if rest:
            mapping[key] = _scalar_value(rest, cursor, depth + 1, line.number)
            if index < len(lines) and lines[index].indent > indent:
                fail("source", f"line {lines[index].number}: multi-line plain scalars are not supported")
            continue
        if index < len(lines) and lines[index].indent > indent:
            mapping[key], index = _parse_block(lines, index, lines[index].indent, cursor, depth + 1)
            continue
        if index < len(lines) and lines[index].indent == indent and _is_sequence_item(lines[index].text):
            mapping[key], index = _parse_sequence(lines, index, indent, cursor, depth + 1)
            continue
        fail("source", f"line {line.number}: empty plain scalar; use null or quoted empty string")
    return mapping, index


def parse_yaml(text: str | bytes) -> object:
    """Parse the admitted subset; every other construct raises InvalidContract."""
    if isinstance(text, (bytes, bytearray)):
        data = bytes(text)
        if len(data) > MAX_BYTES:
            fail("source", "file exceeds 1 MiB")
        try:
            decoded = data.decode("utf-8", errors="strict")
        except UnicodeError as exc:
            fail("source", f"source must be valid UTF-8: {exc}")
        text = decoded
    if text.startswith("\ufeff"):
        fail("source", "a UTF-8 byte order mark is outside the admitted subset")
    lines = _split_documents(_logical_lines(text))
    if not lines:
        fail("source", "empty or unsupported document")
    root, index = _parse_block(lines, 0, lines[0].indent, _Cursor(), 1)
    if index != len(lines):
        fail("source", f"line {lines[index].number}: content after the document root")
    return root


def load_yaml(data: bytes | str) -> dict[str, object]:
    """Parse and require the object root every OAIF contract document must have."""
    value = parse_yaml(data)
    if not isinstance(value, dict):
        fail("source", "top-level document must be an object")
    return value


def dump_yaml(value: object) -> bytes:
    """Emit deterministic JSON-compatible YAML for the admitted scalar/tree subset."""
    tokens: list[bytes] = []
    size = 0
    cursor = _Cursor()

    def emit(token: str) -> None:
        nonlocal size
        try:
            raw = token.encode("utf-8", errors="strict")
        except UnicodeError:
            fail("source", "invalid Unicode surrogate")
        size += len(raw)
        if size > MAX_BYTES:
            fail("source", "file exceeds 1 MiB")
        tokens.append(raw)

    def visit(item: object, depth: int) -> None:
        cursor.counted(depth)
        if item is None or type(item) is bool:
            emit(json.dumps(item))
        elif type(item) is int:
            if abs(item) > SAFE_INT:
                fail("source", "integer token exceeds interoperable range")
            emit(str(item))
        elif type(item) is str:
            if len(item) > MAX_BYTES:
                fail("source", "file exceeds 1 MiB")
            emit(json.dumps(item, ensure_ascii=False))
        elif type(item) is list:
            emit("[")
            for index, child in enumerate(item):
                if index:
                    emit(",")
                visit(child, depth + 1)
            emit("]")
        elif type(item) is dict:
            if any(type(key) is not str for key in item):
                fail("source", "mapping keys must be strings")
            emit("{")
            for index, key in enumerate(sorted(item)):
                if index:
                    emit(",")
                visit(key, depth + 1)
                emit(": ")
                visit(item[key], depth + 1)
            emit("}")
        else:
            fail("source", "unsupported YAML value")

    visit(value, 1)
    emit("\n")
    raw = b"".join(tokens)
    # The reader is the final authority for the admitted dialect.
    if parse_yaml(raw) != value:
        fail("source", "YAML round trip changed the value")
    return raw
