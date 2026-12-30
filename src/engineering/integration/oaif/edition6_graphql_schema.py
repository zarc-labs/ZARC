# SPDX-License-Identifier: Apache-2.0
"""The GraphQL SDL subset this lane writes and reads: names, literals, tokens, the parsed document.

This is the grammar half of the Edition 6 GraphQL surface, split out of
:mod:`engineering.integration.oaif.edition6_graphql_projection` because that module measured 995 lines,
inside the 900-1000 band the size ledger reviews. The seam is the one the code already has rather than a
line count: this module knows GraphQL's October 2021 text grammar and nothing else -- the name law, the
single-line and block-string literal codec, the ``OAIF6`` description carrier, the token stream and the
subset parser -- while
:mod:`engineering.integration.oaif.edition6_graphql_projection` holds the Edition 6 layer: resolving
ledger mapping rows into projection tuples, emitting SDL for them, and cross-checking a parsed document
column for column against the tuple the ledger names. The projection module imports this one and re-exports
every name below, so ``from engineering.integration.oaif.edition6_graphql_projection import parse_sdl`` and
the other public paths do not move.

The dependency runs one way and this module is the leaf: it imports no ZARC module at all, so no edge in
the package-layering model moves with the split. :func:`tuple_for_row`, :func:`scalar_for`,
:func:`assert_unit_identity` and :func:`extract_rows` -- the ledger-keyed halves -- stay put because a
grammar that knows Edition 6 datatypes, units and the read-only target law is not a grammar any more.

What this is not. **No GraphQL server, validator or client has ever executed these documents.** There is
no resolver runtime, no schema registry, no query execution engine, no HTTP transport; :func:`tokenize` and
:func:`parse_sdl` build a ZARC-internal structure from text, and query execution and schema validation are
``NOT RUN`` in every record the projection half writes. The parser's job is therefore to refuse, not to
accept: a reader that admits what the writer never emits has untested surface, which is why
:func:`parse_sdl` and its helpers carry their own refusal tokens -- among them ``SDL_TOKEN_INVALID``, ``SDL_STRING_UNTERMINATED``, ``SDL_SYNTAX``, ``SDL_TRUNCATED``,
``SDL_BRACES_UNBALANCED``, ``SDL_EMPTY_TYPE``, ``SDL_TRAILING_TOKENS``, ``SDL_NO_TYPES``,
``DUPLICATE_TYPE_NAME``, ``BUILTIN_SCALAR_REDECLARED``, ``DIRECTIVE_UNDECLARED``, ``DIRECTIVE_LOCATION``,
``DIRECTIVE_REDECLARED``, ``DIRECTIVE_ARGUMENT_DUPLICATE``, ``SCHEMA_DEFINITION_UNSUPPORTED``,
``SDL_CONSTRUCT_UNSUPPORTED``, ``SDL_VALUE_UNSUPPORTED``, ``SDL_NAME_EXPECTED``, ``SDL_TYPE_EXPECTED``,
``SDL_COLON_EXPECTED``, ``SDL_KEYWORD_EXPECTED``, ``SDL_KEYWORD_UNKNOWN``, ``SDL_DANGLING_DESCRIPTION``,
``SDL_TOO_LARGE``, ``SDL_EMPTY``, ``STRING_MALFORMED``, ``STRING_ESCAPE_INVALID``, ``NAME_INVALID``,
``NAME_RESERVED``, ``NAME_TAKEN_BY_BUILT_IN``, ``NAME_COLLISION``, ``DESCRIPTION_MALFORMED``) instead of
letting a stdlib error escape.

:data:`TARGET` is declared here rather than in the projection half because this parser's own
``SCHEMA_DEFINITION_UNSUPPORTED`` refusal cites the read-only family (LANGUAGE.md:48) that a ``schema``
definition or a Mutation root would breach; the projection module re-exports it unchanged.
"""
from __future__ import annotations

import re

#: Refusal type. ``reason`` is the machine token a caller branches on; ``missing_authority`` names what
#: would have to exist for the request to succeed.
class GraphqlRefusal(ValueError):
    def __init__(self, reason: str, detail: str, missing_authority: str = "") -> None:
        self.reason = reason
        self.missing_authority = missing_authority
        super().__init__(f"{reason}: {detail}" + (f" Missing authority: {missing_authority}."
                                                 if missing_authority else ""))

TARGET = "GraphQL"  #: the one family this grammar and its projection cover, read-only per LANGUAGE.md:48

#: GraphQL's built-in scalars (October 2021, "Scalar Types"). A document may not re-declare them and a
#: projected name may not take one: a selector indistinguishable from a type name reads back as nothing.
BUILT_IN_SCALARS = ("Boolean", "Float", "ID", "Int", "String")
QUERY_ROOT = "Query"  #: the operation root this schema emits, per the default-root naming

NAME_LAW = re.compile(r"[_A-Za-z][_0-9A-Za-z]*")  #: the GraphQL name law, implemented not delegated
RESERVED_PREFIX = "__"  #: introspection-reserved by the same specification
ASCII_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
ASCII_ALNUM = ASCII_LETTERS | frozenset("0123456789")
PUNCTUATION = "{}[]():!@=|&"

DESCRIPTION_KIND = "OAIF6"  #: description marker: ``OAIF6 <kind> | key="value" | ...``
OAIF6_DIRECTIVE = "oaif6"  #: the tuple carrier this module declares
OAIF6_LOCATIONS = frozenset({"FIELD_DEFINITION", "OBJECT", "SCALAR"})
#: ``@deprecated`` is built in and is the loss carrier; its admitted locations per October 2021.
BUILT_IN_DIRECTIVES = {"deprecated": frozenset({"ARGUMENT_DEFINITION", "ENUM_VALUE",
                                                "INPUT_FIELD_DEFINITION"} | OAIF6_LOCATIONS)}
#: Constructs outside the emitted subset. The reader refuses them rather than skipping them: a reader
#: that accepts what its writer never emits has untested surface.
UNSUPPORTED_CONSTRUCTS = ("interface", "union", "input", "enum", "extend")

MAX_INPUT = 256 * 1024

_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_BLOCK = '"""'

def is_graphql_name(value: object) -> bool:
    """Whether ``value`` matches the GraphQL name grammar; the reserved-prefix law is check_graphql_name's."""
    return type(value) is str and NAME_LAW.fullmatch(value) is not None


def check_graphql_name(value: object, kind: str, taken: dict[str, str] | None = None) -> str:
    """Return ``value`` when it is already a legal name; refuse otherwise. Never rewrite it.

    The refusal is the point. ``Vehicle.Speed`` is a legal Edition 6 selector and an illegal GraphQL
    name; folding the dots yields a document that still type-checks and no longer names the ledger row --
    silent loss wearing a passing test.
    """
    if type(value) is not str or not value:
        raise GraphqlRefusal("NAME_INVALID", f"{kind} name {value!r} is not a non-empty string; the "
                             "GraphQL name law is [_A-Za-z][_0-9A-Za-z]*")
    if not NAME_LAW.fullmatch(value):
        raise GraphqlRefusal("NAME_INVALID", f"{kind} name {value!r} violates the GraphQL name law "
                             "[_A-Za-z][_0-9A-Za-z]*; this emitter refuses rather than sanitizing")
    if value.startswith(RESERVED_PREFIX):
        raise GraphqlRefusal("NAME_RESERVED", f"{kind} name {value!r} begins with the introspection "
                             "reserved prefix '__'")
    if value in BUILT_IN_SCALARS:
        raise GraphqlRefusal("NAME_TAKEN_BY_BUILT_IN", f"{kind} name {value!r} occupies the built-in "
                             f"scalar name {value!r} from {list(BUILT_IN_SCALARS)}")
    if taken is not None:
        claim_field(taken, value, kind)
    return value


def claim_field(taken: dict[str, str], value: str, kind: str) -> str:
    """Register ``value`` in a namespace, refusing an exact or case-folded collision.

    The case-folded key is the over-refusal named in the module docstring: the two spellings are distinct
    names to a server, and this document has no server, so the only thing that would consume them is a
    reader that folds.
    """
    key = value.lower()
    prior = taken.get(key)
    if prior is not None:
        shape = "exactly" if prior == value else "case-insensitively"
        raise GraphqlRefusal("NAME_COLLISION", f"{kind} name {value!r} collides {shape} with the already "
                             f"emitted {prior!r}; refusing rather than choosing one spelling")
    taken[key] = value
    return value


def encode_string(value: str) -> str:
    """A GraphQL single-line string literal, escaping what the subset needs and refusing the rest."""
    out = ['"']
    for char in value:
        if char in ('"', "\\"):
            out.append("\\" + char)
        elif char in "\n\r\t":
            out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}[char])
        elif ord(char) < 0x20:
            out.append("\\u%04x" % ord(char))
        elif ord(char) < 0x7F:
            out.append(char)
        else:
            raise GraphqlRefusal("VALUE_UNENCODABLE", f"literal holds non-ASCII U+{ord(char):04X}; "
                                 "this projection emits ASCII-only literals")
    out.append('"')
    return "".join(out)


def encode_description(kind: str, pairs: dict[str, str]) -> str:
    """``OAIF6 <kind> | key="value" | ...`` with columns sorted, so the output is fixed."""
    parts = [f"{DESCRIPTION_KIND} {kind}"]
    for key in sorted(pairs):
        parts.append(f"{key}={encode_string(pairs[key])}")
    return " | ".join(parts)


def split_pipes(body: str) -> list[str]:
    """Split on ``|`` outside string literals, so a quoted value may itself contain a pipe."""
    parts, current, in_string, escaped = [], [], False, False
    for char in body:
        if in_string:
            current.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            current.append(char)
        elif char == "|":
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return parts


def decode_description(text: str) -> dict[str, str] | None:
    """Parse an ``OAIF6`` description back into its columns, or return None when it is not ours."""
    if not text.startswith(DESCRIPTION_KIND + " "):
        return None
    fields = [part.strip() for part in split_pipes(text[len(DESCRIPTION_KIND):].strip())]
    if not fields or not fields[0]:
        raise GraphqlRefusal("DESCRIPTION_MALFORMED", f"description {text!r} names no kind after the "
                             f"{DESCRIPTION_KIND} marker")
    pairs = {"kind": fields[0]}
    for part in fields[1:]:
        key, sep, raw = part.partition("=")
        if not sep or not raw.startswith('"'):
            raise GraphqlRefusal("DESCRIPTION_MALFORMED", f"description part {part!r} is not "
                                 'key="value"; a body carrying the OAIF6 marker must read back whole')
        pairs[key.strip()] = decode_string(raw)
    return pairs


def decode_string(literal: str) -> str:
    """Decode a captured string literal token, refusing an incomplete literal or a bad escape."""
    if literal.startswith(_BLOCK):
        if len(literal) < 6 or not literal.endswith(_BLOCK):
            raise GraphqlRefusal("SDL_STRING_UNTERMINATED", f"block string {literal!r} has no closing "
                                 "triple quote")
        body = literal[3:-3]
        if body.startswith("\n"):
            body = body[1:]
        return body.replace("\\" + _BLOCK, _BLOCK)
    if len(literal) < 2 or not literal.startswith('"') or not literal.endswith('"'):
        raise GraphqlRefusal("STRING_MALFORMED", f"string literal {literal!r} is not a complete quoted "
                             "GraphQL string; an unterminated string is a truncation, not a value")
    body, out, index = literal[1:-1], [], 0
    while index < len(body):
        char = body[index]
        if char != "\\":
            out.append(char)
            index += 1
            continue
        if index + 1 >= len(body):
            raise GraphqlRefusal("STRING_MALFORMED", f"string literal {literal!r} ends on a dangling "
                                 "escape character")
        marker = body[index + 1]
        if marker == "u":
            digits = body[index + 2:index + 6]
            if len(digits) != 4 or any(digit not in "0123456789abcdefABCDEF" for digit in digits):
                raise GraphqlRefusal("STRING_ESCAPE_INVALID", f"string literal {literal!r} carries a "
                                     f"truncated \\u escape {digits!r}")
            out.append(chr(int(digits, 16)))
            index += 6
            continue
        if marker not in _ESCAPES:
            raise GraphqlRefusal("STRING_ESCAPE_INVALID", f"string literal {literal!r} carries the "
                                 f"undefined escape \\{marker}")
        out.append(_ESCAPES[marker])
        index += 2
    return "".join(out)


def tokenize(text: object) -> list[tuple[str, str]]:
    """The subset token stream. Junk, an unterminated literal or a stray sign refuse, never skip."""
    if type(text) is not str or not text:
        raise GraphqlRefusal("SDL_INVALID", f"SDL input is {type(text).__name__}; expected non-empty text")
    if len(text) > MAX_INPUT:
        raise GraphqlRefusal("SDL_TOO_LARGE", f"SDL input is {len(text)} characters, above the "
                             f"{MAX_INPUT} character bound this reader accepts")
    tokens: list[tuple[str, str]] = []
    index, size = 0, len(text)
    while index < size:
        char = text[index]
        if char in " \t\r\n,":
            index += 1
            continue
        if char == "#":
            while index < size and text[index] not in "\n\r":
                index += 1
            continue
        if text.startswith(_BLOCK, index):
            stop, closed = index + 3, False
            while stop < size:
                if text.startswith("\\" + _BLOCK, stop):
                    stop += 4
                    continue
                if text.startswith(_BLOCK, stop):
                    closed = True
                    break
                stop += 1
            if not closed:
                raise GraphqlRefusal("SDL_STRING_UNTERMINATED", f"block string at offset {index} has no "
                                     "closing triple quote")
            tokens.append(("block", text[index:stop + 3]))
            index = stop + 3
            continue
        if char == '"':
            stop, body, terminated = index + 1, ['"'], False
            while stop < size:
                current = text[stop]
                if current == "\\":
                    if stop + 1 >= size:
                        break
                    body.append(text[stop:stop + 2])
                    stop += 2
                    continue
                if current in "\n\r":
                    raise GraphqlRefusal("SDL_STRING_UNTERMINATED", f"single-line string at offset "
                                         f"{index} runs into a raw newline; the literal is truncated")
                body.append(current)
                if current == '"':
                    terminated = True
                    break
                stop += 1
            if not terminated:
                raise GraphqlRefusal("SDL_STRING_UNTERMINATED", f"string at offset {index} is never "
                                     "closed by a quote")
            tokens.append(("string", "".join(body)))
            index = stop + 1
            continue
        if char in ASCII_LETTERS:
            stop = index
            while stop < size and text[stop] in ASCII_ALNUM:
                stop += 1
            tokens.append(("name", text[index:stop]))
            index = stop
            continue
        if char.isdigit() or (char == "-" and index + 1 < size and text[index + 1].isdigit()):
            match = _NUMBER.match(text, index)
            if match is None:
                raise GraphqlRefusal("SDL_TOKEN_INVALID", f"unreadable number at offset {index}")
            tokens.append(("number", match.group()))
            index = match.end()
            continue
        if char in PUNCTUATION:
            tokens.append(("punct", char))
            index += 1
            continue
        raise GraphqlRefusal("SDL_TOKEN_INVALID", f"unexpected character {char!r} at offset {index}; "
                             "this reader covers type, field, argument, directive, description, scalar")
    if not tokens:
        raise GraphqlRefusal("SDL_EMPTY", "the document yields no tokens once comments are dropped")
    return tokens


def parse_sdl(text: object) -> dict[str, object]:
    """Read the emitted subset back into structures, refusing anything the writer never makes.

    Rejects, each with its own token: non-text input, an unbalanced brace or bracket, a field with no
    type or no name, an empty object type, a duplicate type or scalar name, a re-declared built-in
    scalar or built-in directive, a directive used with no declaration or at an undeclared location, a
    description with nothing after it, a schema definition, a value the writer never emits, trailing
    tokens, an interface or union. Two ordering laws, each pinned by a test in
    ``tests/engineering_services/test_edition6_graphql_projection.py``. (1) A declaration taking a
    built-in scalar name refuses with the specific ``BUILTIN_SCALAR_REDECLARED``, tested before the
    general ``NAME_TAKEN_BY_BUILT_IN`` of :func:`check_graphql_name` -- both refuse; the specific law
    names the fault. The general law keeps every other name slot (a field, a directive definition, the
    writer's selector and member). (2) The definition loop ends at a document boundary as well as at
    token exhaustion: once a definition is complete, a bare top-level ``{`` is an executable selection
    set -- a second document root glued onto the schema text -- refused by the trailing-token guard
    rather than read into the definition-keyword slot or ignored. A ``{`` before any completed
    definition, and every other non-keyword start, keep their existing refusals.
    """
    tokens = tokenize(text)
    document: dict[str, object] = {"scalars": {}, "types": {}}
    scalars: dict[str, dict[str, object]] = document["scalars"]  # type: ignore[assignment]
    types: dict[str, dict[str, object]] = document["types"]  # type: ignore[assignment]
    # @oaif6 is pre-seeded so a document that never declares it still validates uses against the
    # locations this module's own declaration admits; a document that does declare it replaces the seed.
    declared: dict[str, frozenset[str]] = dict(BUILT_IN_DIRECTIVES)
    declared[OAIF6_DIRECTIVE] = OAIF6_LOCATIONS
    written: set[str] = set()
    state = [0]
    # True once at least one definition has parsed. A top-level '{' after that point is not a malformed
    # definition keyword: the type-system document is complete and an executable selection set -- a
    # second document root -- has been glued after it. The loop ends there so the trailing-token guard
    # below refuses the remainder; nothing past the boundary is re-read or ignored.
    complete = False

    def peek() -> tuple[str, str] | None:
        return tokens[state[0]] if state[0] < len(tokens) else None

    def take() -> tuple[str, str]:
        token = peek()
        if token is None:
            raise GraphqlRefusal("SDL_TRUNCATED", "the document ends where a token was required")
        state[0] += 1
        return token

    def expect(token: tuple[str, str], where: str) -> None:
        found = take()
        if found != token:
            raise GraphqlRefusal("SDL_SYNTAX", f"{where} expected {token[1]!r}, found {found[1]!r}")

    def name_token(where: str) -> str:
        kind, value = take()
        if kind != "name":
            raise GraphqlRefusal("SDL_NAME_EXPECTED", f"{where} expected a name, found {value!r}")
        return value

    def read_description() -> str | None:
        token = peek()
        if token is not None and token[0] in ("string", "block"):
            take()
            return decode_string(token[1])
        return None

    def read_type() -> str:
        kind, value = take()
        if kind == "punct" and value == "[":
            base = f"[{read_type()}]"
            expect(("punct", "]"), "list type")
        elif kind == "name":
            base = value
        else:
            raise GraphqlRefusal("SDL_TYPE_EXPECTED", f"a field type was required, found {value!r}")
        if peek() == ("punct", "!"):
            take()
            base += "!"
        return base

    def read_value(where: str) -> str:
        """A directive argument value. The tuple this document encodes is strings, and nothing else."""
        kind, value = take()
        if kind not in ("string", "block"):
            raise GraphqlRefusal("SDL_VALUE_UNSUPPORTED", f"{where} carries a {kind} value {value!r}; a "
                                 "reader that accepts what its writer never emits has untested surface")
        return decode_string(value)

    def read_arguments(uses: bool) -> list[dict[str, object]]:
        """An argument list: ``name: Type`` declarations, or ``name: Value`` pairs at a directive use."""
        found: list[dict[str, object]] = []
        if peek() != ("punct", "("):
            return found
        take()
        while True:
            token = peek()
            if token is None:
                raise GraphqlRefusal("SDL_BRACES_UNBALANCED", "an argument list is never closed")
            if token == ("punct", ")"):
                take()
                return found
            if uses:
                key = name_token("directive argument")
                expect(("punct", ":"), f"directive argument {key!r}")
                if any(item["name"] == key for item in found):
                    raise GraphqlRefusal("DIRECTIVE_ARGUMENT_DUPLICATE", f"directive argument {key!r} "
                                         "appears twice; the second copy would silently win")
                found.append({"name": key, "value": read_value(f"directive argument {key!r}")})
                continue
            read_description()
            name = check_graphql_name(name_token("argument"), "argument")
            expect(("punct", ":"), f"argument {name!r}")  # SDL spells an argument `name: Type`
            if peek() == ("punct", "="):
                raise GraphqlRefusal("SDL_VALUE_UNSUPPORTED", f"argument {name!r} declares a default; a "
                                     "schema projection carries no value for a default to supply")
            found.append({"name": name, "type": read_type()})

    def read_directives(where: str) -> list[dict[str, object]]:
        """Directive uses, each checked against a declaration and against its admitted locations."""
        found = []
        while peek() == ("punct", "@"):
            take()
            name = name_token("directive")
            if name not in declared:
                raise GraphqlRefusal("DIRECTIVE_UNDECLARED", f"directive @{name} on {where} has no "
                                     "declaration; a directive on nothing is not a claim this reader carries")
            location = ("FIELD_DEFINITION" if where.startswith("field ")
                        else "SCALAR" if where.startswith("scalar ") else "OBJECT")
            if location not in declared[name]:
                raise GraphqlRefusal("DIRECTIVE_LOCATION", f"directive @{name} on {where}: the "
                                     f"declaration admits {sorted(declared[name])}, not {location}")
            pairs = {str(item["name"]): item["value"] for item in read_arguments(True)}
            found.append({"name": name, "arguments": pairs})
        return found

    while state[0] < len(tokens):
        if complete and peek() == ("punct", "{"):
            break
        description = read_description()
        if peek() is None:
            raise GraphqlRefusal("SDL_DANGLING_DESCRIPTION", "a description is not followed by a "
                                 "definition")
        kind, word = take()
        if kind != "name":
            raise GraphqlRefusal("SDL_KEYWORD_EXPECTED", f"expected a definition keyword, found {word!r}")
        if word in UNSUPPORTED_CONSTRUCTS:
            raise GraphqlRefusal("SDL_CONSTRUCT_UNSUPPORTED", f"{word} definitions are outside the "
                                 "subset this module writes and reads; accepting them is untested surface")
        if word == "schema":
            raise GraphqlRefusal("SCHEMA_DEFINITION_UNSUPPORTED", "a schema definition is outside the "
                                 f"subset this projection writes: it binds {QUERY_ROOT} by the default-root "
                                 "rule, and a Mutation or Subscription root would be a write path into "
                                 f"{TARGET}, which LANGUAGE.md:48 declares read-only")
        if word == "scalar":
            # The redeclaration law is tested before the general name law on purpose (wave C ordering
            # repair): a scalar declaration that takes a built-in name redefines the specification's own
            # type, which is the fault the reader should report. Both orders refuse the same inputs.
            name = name_token("scalar")
            if name in BUILT_IN_SCALARS:
                raise GraphqlRefusal("BUILTIN_SCALAR_REDECLARED", f"scalar {name!r} is built in; the "
                                     "specification does not allow a document to redefine it")
            name = check_graphql_name(name, "scalar")
            if name in scalars or name in types:
                raise GraphqlRefusal("DUPLICATE_TYPE_NAME", f"scalar {name!r} duplicates a definition "
                                     "already in this document")
            read_directives(f"scalar {name}")
            scalars[name] = {"description": description}
            complete = True
            continue
        if word == "directive":
            expect(("punct", "@"), "directive definition")
            name = check_graphql_name(name_token("directive definition"), "directive")
            if name in BUILT_IN_DIRECTIVES:
                raise GraphqlRefusal("DIRECTIVE_REDECLARED", f"directive @{name} is declared by the "
                                     "specification, so a document may not redefine it")
            if name in written:
                raise GraphqlRefusal("DIRECTIVE_REDECLARED", f"directive @{name} is declared twice in "
                                     "this document")
            written.add(name)
            read_arguments(False)  # a directive definition declares `name: Type`, like a field
            if peek() == ("name", "repeatable"):
                take()
            expect(("name", "on"), f"directive definition @{name}")
            locations: set[str] = set()
            while True:
                locations.add(name_token("directive location"))
                if peek() != ("punct", "|"):
                    break
                take()
            declared[name] = frozenset(locations)
            complete = True
            continue
        if word != "type":
            raise GraphqlRefusal("SDL_KEYWORD_UNKNOWN", f"{word!r} is not a keyword this reader covers "
                                 "(scalar, type, directive, schema)")
        # Same wave C ordering as the scalar site: the redefinition law speaks before the general name
        # law, and both orders refuse.
        name = name_token("type")
        if name in BUILT_IN_SCALARS:
            raise GraphqlRefusal("BUILTIN_SCALAR_REDECLARED", f"type {name!r} takes a built-in scalar "
                                 "name")
        name = check_graphql_name(name, "type")
        if name in scalars or name in types:
            raise GraphqlRefusal("DUPLICATE_TYPE_NAME", f"type {name!r} duplicates a definition already "
                                 "in this document")
        read_directives(f"type {name}")
        if peek() == ("punct", "&"):
            raise GraphqlRefusal("SDL_CONSTRUCT_UNSUPPORTED", "interface implementation is outside the "
                                 "subset this module writes and reads")
        expect(("punct", "{"), f"type {name}")
        fields: list[dict[str, object]] = []
        taken_fields: dict[str, str] = {}
        while True:
            token = peek()
            if token is None:
                raise GraphqlRefusal("SDL_BRACES_UNBALANCED", f"the body of type {name!r} is never "
                                     "closed: no '}' after its last field")
            if token == ("punct", "}"):
                take()
                break
            field_description = read_description()
            if peek() is None:
                raise GraphqlRefusal("SDL_TRUNCATED", f"type {name!r} ends inside its body")
            field_name = check_graphql_name(name_token(f"field of {name}"), "field")
            claim_field(taken_fields, field_name, f"field of {name}")
            read_arguments(False)
            if peek() != ("punct", ":"):
                missing = peek()
                seen = missing[1] if missing else "end of document"
                raise GraphqlRefusal("SDL_COLON_EXPECTED", f"field {field_name!r} of type {name!r} has "
                                     f"no ':' before its type (found {seen!r}): not a declaration")
            take()
            field_type = read_type()
            field_directives = read_directives(f"field {name}.{field_name}")
            fields.append({"name": field_name, "type": field_type, "directives": field_directives,
                           "description": field_description})
        if not fields:
            raise GraphqlRefusal("SDL_EMPTY_TYPE", f"type {name!r} declares no fields")
        types[name] = {"description": description, "fields": fields}
        complete = True
    # The boundary break in the loop above is what makes this guard live: a completed schema document
    # followed by an executable selection set leaves genuinely unconsumed tokens, and refusing them is
    # the law (the reader covers schema text; a second document root is neither re-read nor ignored).
    # Stray '}' and a half-written keyword still stop earlier -- SDL_KEYWORD_EXPECTED and SDL_TRUNCATED
    # -- which their wave B pins hold; deleting the check above turns this one red rather than silent.
    if state[0] != len(tokens):
        raise GraphqlRefusal("SDL_TRAILING_TOKENS", f"{len(tokens) - state[0]} tokens follow the last "
                             "definition")
    if not types:
        raise GraphqlRefusal("SDL_NO_TYPES", "the document declares no object type, so it projects "
                             "nothing")
    return document


__all__ = ["GraphqlRefusal", "TARGET", "BUILT_IN_SCALARS", "QUERY_ROOT", "NAME_LAW", "RESERVED_PREFIX",
           "ASCII_LETTERS", "ASCII_ALNUM", "PUNCTUATION", "DESCRIPTION_KIND", "OAIF6_DIRECTIVE",
           "OAIF6_LOCATIONS", "BUILT_IN_DIRECTIVES", "UNSUPPORTED_CONSTRUCTS", "MAX_INPUT",
           "is_graphql_name", "check_graphql_name", "claim_field", "encode_string", "encode_description",
           "split_pipes", "decode_description", "decode_string", "tokenize", "parse_sdl"]
