# SPDX-License-Identifier: Apache-2.0
"""ZARC Edition 6 GraphQL SDL metadata projection: an emitter and a reader for the same subset.

The row this module serves is ``GraphQL`` / ``October 2021`` / ``Speed``, carried in the pinned corpus
(``edition6/mappings.json``) and graded ``ABSENT`` in the interoperability ledger because no ZARC module
named GraphQL at all. This module closes that gap with code that both writes and reads the artifact: it
resolves Edition 6 mapping tuples, emits GraphQL SDL, and reads that SDL back through a subset parser, so
the projection is checkable rather than asserted.

What the document is. A schema declaration: a ``Query`` root whose fields come from row selectors, one
object type per row ``member`` grouping that member's projected selectors, a ``scalar`` declaration for
each type name the projection introduces, ``@deprecated(reason:)`` carrying the row's declared loss
instead of hiding it, and field descriptions preserving ``meaning`` and ``unit`` in a form
:func:`extract_rows` reads back. The tuple travels twice -- description and ``@oaif6`` directive -- and the
reader refuses a document where the copies disagree: an emitter and a reader that share one source always
agree on their own output, so the disagreement tests are what prove the reader reads.

What it is not. **No GraphQL server, validator or client has ever executed these documents.** There is no
resolver runtime, no schema registry, no query parser, no execution engine, no HTTP transport. This is a
schema projection, not a queryable API: ``query_execution``, ``validator``, ``acceptance`` and
``delivery`` are ``NOT RUN`` in every record and ``write_authority`` is ``NONE``.

Name law, as the rule rather than a style note. GraphQL names are ``[_A-Za-z][_0-9A-Za-z]*`` and ``__`` is
reserved for introspection. :func:`check_graphql_name` implements that law and *refuses* a selector or
member that breaks it instead of sanitizing it into a legal-but-different name: a renamed member is silent
loss, and the projected tuple stops being the tuple the ledger names. Because no sanitizing map exists,
two distinct inputs cannot collide by transformation -- so the collision rule covers the whole emitted
namespace and refuses case-folded as well as exact repeats. That is a deliberate over-refusal relative to
a specification that treats names case-sensitively: a document needing case to keep two members apart has
already lost one in every tool that folds, and this emitter declines to produce it.

The read-only rule and the unit rule come from the ledger, not from memory here:
:data:`engineering.integration.oaif.edition6_interop_ledger.READ_ONLY_TARGETS` names GraphQL
(LANGUAGE.md:48), and :func:`assert_unit_identity` routes through that module's
:func:`conversion_factor`, so an identity translation is the only one a schema can carry.
"""
from __future__ import annotations

import hashlib
import re

from engineering.integration.oaif.edition6_interop_ledger import (
    READ_ONLY_TARGETS, assess, assert_no_mandatory_loss, catalogue_rows, conversion_factor,
    schema_target_vocabulary,
)


#: Refusal type. ``reason`` is the machine token a caller branches on; ``missing_authority`` names what
#: would have to exist for the request to succeed.
class GraphqlRefusal(ValueError):
    def __init__(self, reason: str, detail: str, missing_authority: str = "") -> None:
        self.reason = reason
        self.missing_authority = missing_authority
        super().__init__(f"{reason}: {detail}" + (f" Missing authority: {missing_authority}."
                                                 if missing_authority else ""))


TARGET = "GraphQL"  #: the one family this module projects, read-only per LANGUAGE.md:48
SCOPE = "ZARC_EDITION6_GRAPHQL_SCHEMA_TEXT_PROJECTION_NOT_QUERYABLE"
NOT_RUN = "NOT RUN"

#: GraphQL's built-in scalars (October 2021, "Scalar Types"). A document may not re-declare them and a
#: projected name may not take one: a selector indistinguishable from a type name reads back as nothing.
BUILT_IN_SCALARS = ("Boolean", "Float", "ID", "Int", "String")
QUERY_ROOT = "Query"  #: the operation root this schema emits, per the default-root naming

NAME_LAW = re.compile(r"[_A-Za-z][_0-9A-Za-z]*")  #: the GraphQL name law, implemented not delegated
RESERVED_PREFIX = "__"  #: introspection-reserved by the same specification
ASCII_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
ASCII_ALNUM = ASCII_LETTERS | frozenset("0123456789")
PUNCTUATION = "{}[]():!@=|&"

#: The datatypes this projection maps, as ``datatype: (graphql_scalar, states_whole_domain)``. A built-in
#: name states the domain exactly, so carrying it loses nothing; a name this projection introduces has no
#: serialization defined by the document, which is a loss the row must declare before the field exists.
SCALAR_VOCABULARY = {
    "bool": ("Boolean", True), "string": ("String", True),
    "int8": ("Int", True), "int16": ("Int", True), "int32": ("Int", True),
    "uint8": ("Int", True), "uint16": ("Int", True),
    "float16": ("Float", True), "float32": ("Float", True), "float64": ("Float", True),
    "uint32": ("Uint32", False), "uint64": ("Uint64", False), "int64": ("Int64", False),
    "bytes": ("Bytes", False),
}
#: Datatypes Edition 6 declares that have no honest schema spelling here, reason stated, so
#: "unsupported" cannot be read as "unconsidered". Anything else refuses as outside the vocabulary.
UNSUPPORTED_DATATYPES = {
    "timestamp": "a type name states no clock basis, so the projection would assert an interpretation "
                 "the Edition 6 row does not carry",
    "duration": "a type name states neither the unit basis nor the span limit",
    "void": "a field must declare a type; there is no absence of value to declare in a schema",
}
#: The loss every projection causes (a schema carries no live value, so nothing in it is fresh) plus the
#: extra loss an introduced scalar causes (its octet form is undefined here).
CAUSED_LOSS_BASE = frozenset({"freshness"})
CAUSED_LOSS_SERIALIZATION = frozenset({"serialization"})

TUPLE_COLUMNS = ("selector", "member", "datatype", "unit", "edition", "direction")
DESCRIPTION_COLUMNS = TUPLE_COLUMNS + ("meaning", "target")
PRESERVED = frozenset(DESCRIPTION_COLUMNS)  #: obligations carried by construction
#: Obligations a schema document cannot honour whatever the row declares.
UNPRESERVABLE = frozenset({"quality", "value", "freshness", "deadline", "sequence"})

DESCRIPTION_KIND = "OAIF6"  #: description marker: ``OAIF6 <kind> | key="value" | ...``
OAIF6_DIRECTIVE = "oaif6"  #: the tuple carrier this module declares
OAIF6_LOCATIONS = frozenset({"FIELD_DEFINITION", "OBJECT", "SCALAR"})
#: ``@deprecated`` is built in and is the loss carrier; its admitted locations per October 2021.
BUILT_IN_DIRECTIVES = {"deprecated": frozenset({"ARGUMENT_DEFINITION", "ENUM_VALUE",
                                                "INPUT_FIELD_DEFINITION"} | OAIF6_LOCATIONS)}
#: Constructs outside the emitted subset. The reader refuses them rather than skipping them: a reader
#: that accepts what its writer never emits has untested surface.
UNSUPPORTED_CONSTRUCTS = ("interface", "union", "input", "enum", "extend")
LOSS_MARKER = "OAIF6 permitted loss: "
MAX_INPUT = 256 * 1024
MAX_FIELD_LINE = 500
_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_BLOCK = '"""'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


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


def scalar_for(datatype: object) -> tuple[str, bool]:
    """The GraphQL scalar for an Edition 6 datatype, or a refusal naming the unmapped type."""
    if type(datatype) is not str or not datatype:
        raise GraphqlRefusal("DATATYPE_INVALID", f"datatype {datatype!r} is not a non-empty string; an "
                             "Edition 6 row must name one")
    entry = SCALAR_VOCABULARY.get(datatype)
    if entry is None:
        reason = UNSUPPORTED_DATATYPES.get(datatype, "it is outside this projection's vocabulary, which "
                                           "covers the Edition 6 primitives whose domain a GraphQL "
                                           "scalar name states exactly")
        raise GraphqlRefusal("DATATYPE_UNSUPPORTED", f"datatype {datatype!r}: {reason}; the projection "
                             "refuses rather than mapping it to String, trading a typed value for one")
    return entry


def assert_unit_identity(row_unit: object, wanted_unit: object) -> str:
    """Refuse any unit translation: a schema declaration carries no value for a factor to act on.

    Routed through the ledger's :func:`conversion_factor`, so the one implicit conversion Edition 6
    admits (km/h to m/s at 5/18) is refused here for the right reason -- it converts values, and this
    artifact contains none.
    """
    if type(row_unit) is not str or type(wanted_unit) is not str:
        raise GraphqlRefusal("UNIT_INVALID", f"unit {row_unit!r} against {wanted_unit!r}: units are "
                             "strings on an Edition 6 row")
    factor = conversion_factor(wanted_unit, row_unit)
    if factor != 1:
        raise GraphqlRefusal("UNIT_TRANSLATION_UNSUPPORTED", f"unit {wanted_unit!r} to {row_unit!r} is "
                             f"the factor {factor}; a schema carries no value for a factor to act on")
    return row_unit


def tuple_for_row(row: dict[str, object], *, direction: str) -> dict[str, object]:
    """Resolve one Edition 6 mapping row into a projection tuple, refusing every bad row.

    Shape first, then meaning: the target must be the family this module serves, the mandatory and lost
    sets must not intersect (the ledger's own rule), the datatype must be in the vocabulary, the
    direction must not claim a write into a read-only target, and every loss the projection causes must
    sit inside the losses the row permits.
    """
    if type(row) is not dict:
        raise GraphqlRefusal("ROW_SHAPE_INVALID", f"mapping row is {type(row).__name__}, expected an "
                             "Edition 6 mapping object")
    needed = ("target", "edition", "selector", "member", "datatype", "unit", "meaning")
    missing = [key for key in needed if key not in row]
    if missing:
        raise GraphqlRefusal("ROW_SHAPE_INVALID", f"mapping row omits {missing}; an Edition 6 tuple names "
                             "all of target, edition, selector, member, datatype, unit, meaning")
    for key in needed:
        if type(row[key]) is not str or not row[key]:
            raise GraphqlRefusal("ROW_SHAPE_INVALID", f"mapping row field {key} is {row[key]!r}; "
                                 "expected a non-empty string")
    if row["target"] != TARGET:
        raise GraphqlRefusal("TARGET_UNSUPPORTED", f"row target {row['target']!r} is not {TARGET!r}; "
                             "this module projects the GraphQL family only")
    loss, mandatory = row.get("loss"), row.get("mandatory")
    if type(loss) is not list or any(type(item) is not str for item in loss):
        raise GraphqlRefusal("ROW_SHAPE_INVALID", f"row loss {loss!r}: expected a list of strings")
    if type(mandatory) is not list or any(type(item) is not str for item in mandatory):
        raise GraphqlRefusal("ROW_SHAPE_INVALID", f"row mandatory {mandatory!r}: expected a list of "
                             "strings")
    assert_no_mandatory_loss(dict(row), f"{row['target']} {row['edition']} {row['selector']}")
    for obligation in mandatory:
        if obligation in UNPRESERVABLE:
            raise GraphqlRefusal("PRESERVATION_UNAVAILABLE", f"row declares {obligation!r} mandatory; a "
                                 "schema carries no value, quality or freshness, so honouring it would be a "
                                 "claim with no bytes behind it")
    unnamed = sorted(set(mandatory) - PRESERVED - UNPRESERVABLE)
    if unnamed:
        raise GraphqlRefusal("PRESERVATION_UNAVAILABLE", f"row declares {unnamed} mandatory and this "
                             "projection cannot name it")
    scalar, states_domain = scalar_for(row["datatype"])
    if direction not in ("in", "out", "both"):
        raise GraphqlRefusal("DIRECTION_INVALID", f"direction {direction!r} is not in, out or both")
    if direction in ("in", "both") and TARGET in READ_ONLY_TARGETS:
        raise GraphqlRefusal("TARGET_READ_ONLY",
            f"{TARGET} {row['edition']} {row['selector']} with direction {direction!r}: LANGUAGE.md:48 "
            "declares GraphQL read-only, so a target-to-OAIF leg needs a write path this projection "
            "refuses to pretend it has; a Mutation root is refused for the same reason.",
            "an Edition 6 rule permitting writes to GraphQL, which LANGUAGE.md:48 does not carry")
    caused = set(CAUSED_LOSS_BASE) | (set() if states_domain else set(CAUSED_LOSS_SERIALIZATION))
    omitted = sorted(caused - set(loss))
    if omitted:
        raise GraphqlRefusal("LOSS_UNDECLARED", f"the projection causes {omitted} for selector "
                             f"{row['selector']!r} but the row permits {sorted(loss)}; publishing a loss in "
                             "@deprecated is honest only when the row declared it, so this refuses")
    return {"target": row["target"], "edition": row["edition"], "selector": row["selector"],
            "member": row["member"], "datatype": row["datatype"], "unit": row["unit"],
            "meaning": row["meaning"], "direction": direction, "scalar": scalar,
            "loss": sorted(set(loss))}


def project_bundle(document: object, *, target: str = TARGET, edition: str, direction: str = "out",
                   unit: str | None = None,
                   catalogue: dict[tuple[str, str, str], dict[str, object]] | None = None
                   ) -> dict[str, object]:
    """Emit GraphQL SDL for the Edition 6 rows in ``document``, or refuse naming the gap.

    ``document`` is an Edition 6 bundle document -- a ``mapping`` list in the shape of
    ``edition6/mappings.json``. ``catalogue`` is the pinned row set from the ledger module's
    :func:`~engineering.integration.oaif.edition6_interop_ledger.catalogue_rows`: when supplied, every
    projected tuple must appear there identically, so a caller can prove the schema names real Edition 6
    bytes rather than a convenient invention.
    """
    if type(document) is not dict or type(document.get("mapping")) is not list:
        raise GraphqlRefusal("BUNDLE_SHAPE_INVALID", "expected an Edition 6 bundle document with a "
                             "'mapping' list; anything else has no rows to project")
    if not document["mapping"]:
        raise GraphqlRefusal("BUNDLE_EMPTY", "the bundle document carries zero mapping rows; an empty "
                             "schema is not a projection, it is a page with a header on it")
    if target != TARGET:
        raise GraphqlRefusal("TARGET_UNSUPPORTED", f"this module projects {TARGET!r} only, not {target!r}")
    if TARGET not in set(schema_target_vocabulary()):
        raise GraphqlRefusal("TARGET_NOT_DECLARED", f"the pinned Edition 6 schema does not declare "
                             f"{TARGET!r} in its target vocabulary; refusing to project a family the "
                             "edition does not name")
    rows = [row for row in document["mapping"] if type(row) is dict and row.get("target") == TARGET]
    if not rows:
        raise GraphqlRefusal("ROWS_EMPTY_FOR_TARGET", f"the bundle carries {len(document['mapping'])} "
                             f"rows and none names {TARGET!r}; this projection has nothing to emit")
    if type(edition) is not str or not edition:
        raise GraphqlRefusal("EDITION_INVALID", f"edition {edition!r}: the caller must name one edition")
    mixed = sorted({str(row.get("edition")) for row in rows if row.get("edition") != edition})
    if mixed:
        raise GraphqlRefusal("EDITION_MIXED", f"rows for editions {mixed} are present but the caller "
                             f"named {edition!r}; one schema projects one edition")
    tuples = []
    for row in rows:
        resolved = tuple_for_row(row, direction=direction)
        if unit is not None:
            assert_unit_identity(resolved["unit"], unit)
        if catalogue is not None:
            key = (resolved["target"], resolved["edition"], resolved["selector"])
            pinned = catalogue.get(key)
            if pinned is None:
                raise GraphqlRefusal("PINNED_ROW_ABSENT", f"tuple {key} is not in the pinned Edition 6 "
                                     "catalogue; this schema would name a row the corpus does not carry")
            disagree = sorted(name for name in ("member", "datatype", "unit", "meaning", "loss")
                              if pinned.get(name) != row.get(name))
            if disagree:
                raise GraphqlRefusal("PINNED_ROW_DISAGREES", f"tuple {key} differs from the pinned row "
                                     f"in {disagree}; the projection follows the corpus, not the caller")
        tuples.append(resolved)
    # The document emits Query fields grouped by member, so the resolved rows are sorted the same way:
    # extract_rows(parse_sdl(result["sdl"])) equals result["rows"] element for element, not just as a set.
    tuples.sort(key=lambda item: (str(item["member"]), str(item["selector"])))
    sdl = emit_sdl(tuples, edition=edition)
    return {"schema": "zarc.oaif6-graphql-projection/1", "target": TARGET, "edition": edition,
            "direction": direction, "sdl": sdl, "sdl_sha256": sha(sdl.encode("utf-8")),
            "rows": tuples, "row_count": len(tuples), "read_only_target": TARGET in READ_ONLY_TARGETS,
            "scope": SCOPE, "query_execution": NOT_RUN, "validator": NOT_RUN, "delivery": NOT_RUN,
            "acceptance": NOT_RUN, "write_authority": "NONE",
            "native_protocol_support": "NOT_CONFERRED"}


def project_pinned(edition: str, selector: str) -> dict[str, object]:
    """Project the pinned Edition 6 GraphQL tuple itself, resolved from corpus bytes at call time.

    The row, its direction and its loss list come from the digest-pinned catalogue and the committed
    ledger through ``assess``; nothing about the tuple is restated from memory here.
    """
    assessed = assess(TARGET, edition, selector)
    ledger_row = assessed["best"]
    result = project_bundle({"mapping": [dict(assessed["authority_row"])]}, edition=edition,
                            direction=ledger_row["direction"], catalogue=catalogue_rows())
    result["ledger_row_id"] = ledger_row["id"]
    result["authority_source"] = assessed["authority_source"]
    result["ledger_evidence_tier"] = ledger_row["evidence_tier"]
    result["binding_surface_before"] = ledger_row["binding_surface"]
    return result


def emit_sdl(tuples: list[dict[str, object]], *, edition: str) -> str:
    """Render resolved tuples as GraphQL SDL text. Deterministic, so a digest pins the document."""
    if type(tuples) is not list or not tuples:
        raise GraphqlRefusal("ROWS_EMPTY_FOR_TARGET", "emit_sdl needs at least one resolved tuple; an "
                             "empty type body is not a schema")
    if type(edition) is not str or not edition:
        raise GraphqlRefusal("EDITION_INVALID", f"edition {edition!r}: the caller must name one edition")
    selectors: dict[str, str] = {}
    groups: dict[str, list[dict[str, object]]] = {}
    introduced: dict[str, str] = {}
    for item in tuples:
        if type(item) is not dict:
            raise GraphqlRefusal("ROW_SHAPE_INVALID", f"resolved tuple is {type(item).__name__}")
        for key in DESCRIPTION_COLUMNS + ("scalar", "loss"):
            if key not in item:
                raise GraphqlRefusal("ROW_SHAPE_INVALID", f"resolved tuple omits {key!r}")
        check_graphql_name(item["selector"], "selector", selectors)
        check_graphql_name(item["member"], "member")
        if QUERY_ROOT in (item["selector"], item["member"]):
            raise GraphqlRefusal("NAME_TAKEN_BY_ROOT", f"selector or member {QUERY_ROOT!r} would occupy "
                                 f"the {QUERY_ROOT} type this schema emits")
        groups.setdefault(str(item["member"]), []).append(item)
        if item["scalar"] not in BUILT_IN_SCALARS:
            introduced[str(item["scalar"])] = str(item["datatype"])
    # Type-space names: member groups and introduced scalars share one namespace, because SDL puts both
    # at the top level and a reader that folds case could not tell a group from a scalar.
    type_names: dict[str, str] = {}
    for member in sorted(groups):
        check_graphql_name(member, "member", type_names)
    for scalar in sorted(introduced):
        check_graphql_name(scalar, "scalar", type_names)
    lines: list[str] = []
    for scalar in sorted(introduced):
        lines.append(encode_string(encode_description("introduced scalar", {
            "target": TARGET, "edition": edition,
            "datatype": introduced[scalar], "serialization": "NOT_DEFINED_BY_THIS_DOCUMENT"})))
        lines.append(f"scalar {scalar}")
        lines.append("")
    lines.append(f"directive @{OAIF6_DIRECTIVE}(target: String!, edition: String!, selector: String!,"
                 " member: String!, datatype: String!, unit: String!, meaning: String!,"
                 " direction: String!) repeatable on FIELD_DEFINITION | OBJECT | SCALAR")
    lines.append("")
    lines.append(encode_string(encode_description("query root", {"target": TARGET, "edition": edition,
                                                                 "write_path": "NONE_READ_ONLY_TARGET"})))
    lines.append(f"type {QUERY_ROOT} {{")
    for member in sorted(groups):
        for item in sorted(groups[member], key=lambda row: str(row["selector"])):
            lines.append("  " + encode_string(encode_description("projected selector", _columns(item))))
            lines.append(_field_line(item, str(item["scalar"])))
    lines.append("}")
    lines.append("")
    for member in sorted(groups):
        lines.append(encode_string(encode_description("member group", {"target": TARGET,
                                                                       "edition": edition,
                                                                       "member": member})))
        lines.append(f"type {member} {{")
        for item in sorted(groups[member], key=lambda row: str(row["selector"])):
            lines.append("  " + encode_string(encode_description("projected member", _columns(item))))
            lines.append(_field_line(item, str(item["scalar"])))
        lines.append("}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def _columns(item: dict[str, object]) -> dict[str, str]:
    return {key: str(item[key]) for key in DESCRIPTION_COLUMNS}


def _field_line(item: dict[str, object], scalar: str) -> str:
    """One field line: the tuple directive, then the loss directive when the row declared a loss.

    ``@deprecated`` carries the loss on purpose: it is the built-in directive whose whole meaning is
    "there is something here the consumer must be told", and October 2021 admits it on
    ``FIELD_DEFINITION``, so a declared loss rides a real GraphQL construct instead of a comment no
    validator would ever check.
    """
    args = ", ".join(f"{key}: {encode_string(str(item[key]))}" for key in DESCRIPTION_COLUMNS)
    parts = [f"  {item['selector']}: {scalar}", f"@{OAIF6_DIRECTIVE}({args})"]
    if item["loss"]:
        parts.append(f"@deprecated(reason: {encode_string(LOSS_MARKER + ';'.join(item['loss']))})")
    line = " ".join(parts)
    if len(line) > MAX_FIELD_LINE:
        raise GraphqlRefusal("VALUE_UNENCODABLE", f"field line for {item['selector']!r} exceeds "
                             f"{MAX_FIELD_LINE} characters; a row this large is not a selector")
    return line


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
 tokens, an interface or union.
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
            name = check_graphql_name(name_token("scalar"), "scalar")
            if name in BUILT_IN_SCALARS:
                raise GraphqlRefusal("BUILTIN_SCALAR_REDECLARED", f"scalar {name!r} is built in; the "
                                     "specification does not allow a document to redefine it")
            if name in scalars or name in types:
                raise GraphqlRefusal("DUPLICATE_TYPE_NAME", f"scalar {name!r} duplicates a definition "
                                     "already in this document")
            read_directives(f"scalar {name}")
            scalars[name] = {"description": description}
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
            continue
        if word != "type":
            raise GraphqlRefusal("SDL_KEYWORD_UNKNOWN", f"{word!r} is not a keyword this reader covers "
                                 "(scalar, type, directive, schema)")
        name = check_graphql_name(name_token("type"), "type")
        if name in BUILT_IN_SCALARS:
            raise GraphqlRefusal("BUILTIN_SCALAR_REDECLARED", f"type {name!r} takes a built-in scalar "
                                 "name")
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
    if state[0] != len(tokens):
        raise GraphqlRefusal("SDL_TRAILING_TOKENS", f"{len(tokens) - state[0]} tokens follow the last "
                             "definition")
    if not types:
        raise GraphqlRefusal("SDL_NO_TYPES", "the document declares no object type, so it projects "
                             "nothing")
    return document


def extract_rows(document: dict[str, object]) -> list[dict[str, object]]:
    """Pull Edition 6 tuples out of a parsed document, cross-checking every two-channel claim.

    Each ``Query`` field names a projected selector and its ``@oaif6`` directive names the member group;
    that group must carry the same selector with a matching directive. Description and ``@oaif6``
    must agree on ``meaning`` and ``unit``, the Query and member copies must agree column for column, and
    the field's scalar must be the one its datatype projects to. A member group may not hold a field the
    query root does not project either: that half of the tuple would be readable only from one channel.
    """
    if type(document) is not dict or "types" not in document:
        raise GraphqlRefusal("SDL_PARSED_FORM_INVALID", "expected the structure parse_sdl returns")
    types = document["types"]
    root_name = QUERY_ROOT  # parse_sdl refuses a schema definition, so the root name is fixed
    if root_name not in types:
        raise GraphqlRefusal("QUERY_ROOT_MISSING", f"the query root {root_name!r} is not defined here")
    scalars = document["scalars"]
    rows, seen = [], {}
    for field in types[root_name]["fields"]:
        where = f"Query.{field['name']}"
        scalar = str(field["type"]).rstrip("!")
        if scalar not in BUILT_IN_SCALARS and scalar not in scalars:
            raise GraphqlRefusal("SCALAR_UNDECLARED", f"field {where} uses {scalar!r}, which is neither "
                                 "a built-in scalar nor declared in this document")
        member = _group_name(field, where)
        if member not in types:
            raise GraphqlRefusal("MEMBER_GROUP_MISSING", f"Query field {where} claims member {member!r}, "
                                 "which the document never defines as an object type")
        group = types[member]
        description = decode_description(str(group.get("description") or ""))
        if description is None or description.get("member") != member:
            raise GraphqlRefusal("DECLARATION_DISAGREEMENT", f"type {member!r} does not describe itself "
                                 f"as the member group for {member!r}")
        matches = [leaf for leaf in group["fields"] if leaf["name"] == field["name"]]
        if len(matches) != 1:
            raise GraphqlRefusal("MEMBER_FIELD_AMBIGUOUS", f"member group {member!r} carries "
                                 f"{len(matches)} fields named {field['name']!r}; exactly one is required")
        item = _merge(field, matches[0], scalar, member)
        seen[item["selector"]] = item["member"]
        rows.append(item)
    for name, group in types.items():
        if name == root_name:
            continue
        unbacked = sorted(str(field["name"]) for field in group["fields"] if seen.get(field["name"]) != name)
        if unbacked:
            raise GraphqlRefusal("GROUP_FIELD_UNBACKED", f"member group {name!r} declares {unbacked}, "
                                 "which the query root does not project; a field only in the group is a "
                                 "tuple the schema claims without exposing")
    return rows


def _group_name(field: dict[str, object], where: str) -> str:
    """The member a Query field claims, read from its directive before the group is located."""
    directives = [item for item in field["directives"] if item["name"] == OAIF6_DIRECTIVE]
    if len(directives) != 1:
        raise GraphqlRefusal("ROW_INCOMPLETE", f"{where} carries {len(directives)} @{OAIF6_DIRECTIVE} "
                             f"directives; exactly one carries the tuple")
    return _directive_value(directives[0], "member", where)


def _directive_value(directive: dict[str, object], key: str, where: str) -> str:
    arguments = directive["arguments"]
    if key not in arguments:
        raise GraphqlRefusal("ROW_INCOMPLETE", f"directive on {where} carries no {key!r} argument; the "
                             "tuple has to be complete for the round-trip to mean anything")
    value = arguments[key]
    if type(value) is not str:
        raise GraphqlRefusal("ROW_INCOMPLETE", f"directive argument {key!r} on {where} is "
                             f"{type(value).__name__}, expected a string value")
    return str(value)


def parse_loss_reason(reason: str) -> list[str]:
    """The losses an ``@deprecated`` reason carries, or a refusal when it is not a loss we spell."""
    if not reason.startswith(LOSS_MARKER):
        raise GraphqlRefusal("REASON_MALFORMED", f"@deprecated reason {reason!r} does not carry the loss "
                             "marker, so this reader cannot say what loss it names")
    return [part for part in reason[len(LOSS_MARKER):].split(";") if part]


def _losses(field: dict[str, object], where: str) -> list[str]:
    losses: list[str] = []
    for directive in field["directives"]:
        if directive["name"] == "deprecated":
            losses.extend(parse_loss_reason(_directive_value(directive, "reason", where)))
    return sorted(set(losses))


def _read_pair(field: dict[str, object], where: str, member: str) -> tuple[dict[str, str], list[str]]:
    """One field's two copies of the tuple: the directive columns and the description's semantics."""
    directives = [item for item in field["directives"] if item["name"] == OAIF6_DIRECTIVE]
    if len(directives) != 1:
        raise GraphqlRefusal("ROW_INCOMPLETE", f"{where} carries {len(directives)} @{OAIF6_DIRECTIVE} "
                             f"directives; exactly one carries the tuple")
    directive = directives[0]
    pairs = {key: _directive_value(directive, key, where) for key in DESCRIPTION_COLUMNS}
    if pairs["selector"] != field["name"]:
        raise GraphqlRefusal("DECLARATION_DISAGREEMENT", f"{where}: the field is named {field['name']!r} "
                             f"but its directive says selector {pairs['selector']!r}")
    if pairs["member"] != member:
        raise GraphqlRefusal("DECLARATION_DISAGREEMENT", f"{where}: the directive says member "
                             f"{pairs['member']!r} while the field sits in group {member!r}")
    description = decode_description(str(field.get("description") or ""))
    if description is None:
        raise GraphqlRefusal("DESCRIPTION_MISSING", f"{where} carries no {DESCRIPTION_KIND} description; "
                             "meaning and unit have to survive outside the directive too")
    for key in ("meaning", "unit"):
        if description.get(key) != pairs[key]:
            raise GraphqlRefusal("DECLARATION_DISAGREEMENT", f"{where}: description says {key}="
                                 f"{description.get(key)!r} while the directive says {pairs[key]!r}")
    return pairs, _losses(field, where)


def _merge(root_field: dict[str, object], leaf_field: dict[str, object], scalar: str,
           member: str) -> dict[str, object]:
    """Combine the Query-level and member-level copies of one tuple, refusing any disagreement."""
    root_pairs, root_losses = _read_pair(root_field, f"Query.{root_field['name']}", member)
    leaf_pairs, leaf_losses = _read_pair(leaf_field, f"{member}.{leaf_field['name']}", member)
    disagree = sorted(key for key in DESCRIPTION_COLUMNS if root_pairs[key] != leaf_pairs[key])
    if disagree:
        raise GraphqlRefusal("DECLARATION_DISAGREEMENT", f"the Query copy and the member copy of "
                             f"{root_pairs['selector']!r} disagree in {disagree}")
    if root_losses != leaf_losses:
        raise GraphqlRefusal("DECLARATION_DISAGREEMENT",
                             f"the loss carried on Query.{root_pairs['selector']} {root_losses} is not "
                             f"the loss carried on {member}.{leaf_pairs['selector']} {leaf_losses}")
    if str(root_field["type"]) != str(leaf_field["type"]):
        raise GraphqlRefusal("DECLARATION_DISAGREEMENT", f"{root_pairs['selector']!r} is typed "
                             f"{root_field['type']!r} in Query and {leaf_field['type']!r} in {member}")
    expected = scalar_for(leaf_pairs["datatype"])[0]
    if scalar != expected:
        raise GraphqlRefusal("DECLARATION_DISAGREEMENT", f"{member}.{leaf_pairs['selector']}: datatype "
                             f"{leaf_pairs['datatype']!r} projects to {expected!r}, field declares {scalar!r}")
    # The write law binds a read as hard as it binds an emit: a document whose directive claims an inbound
    # leg for a read-only target names a tuple :func:`tuple_for_row` refuses to project, so accepting it
    # would make the reader richer than the writer.
    if leaf_pairs["target"] != TARGET:
        raise GraphqlRefusal("TARGET_UNSUPPORTED", f"{member}.{leaf_pairs['selector']}: the directive "
                             f"names target {leaf_pairs['target']!r}, not {TARGET!r}; this reader carries "
                             "only the family this module writes")
    if leaf_pairs["direction"] in ("in", "both") and leaf_pairs["target"] in READ_ONLY_TARGETS:
        raise GraphqlRefusal("TARGET_READ_ONLY", f"{member}.{leaf_pairs['selector']}: the directive claims "
                             f"direction {leaf_pairs['direction']!r} for the read-only target "
                             f"{leaf_pairs['target']!r} per LANGUAGE.md:48, which is the tuple the emitter "
                             "refuses to project", "an Edition 6 rule permitting writes to this target")
    item = dict(leaf_pairs)
    item["scalar"] = scalar
    item["loss"] = leaf_losses
    return item


__all__ = ["GraphqlRefusal", "project_bundle", "project_pinned", "emit_sdl", "parse_sdl", "extract_rows",
           "check_graphql_name", "is_graphql_name", "claim_field", "scalar_for",
           "assert_unit_identity", "tuple_for_row", "encode_description", "decode_description",
           "tokenize", "SCALAR_VOCABULARY", "BUILT_IN_SCALARS", "NAME_LAW", "TARGET",
           "SCOPE", "TUPLE_COLUMNS"]
