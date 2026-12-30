# SPDX-License-Identifier: Apache-2.0
"""ZARC Edition 6 GraphQL SDL metadata projection: an emitter and a reader for the same subset.

The row this module serves is ``GraphQL`` / ``October 2021`` / ``Speed``, carried in the pinned corpus
(``edition6/mappings.json``) and graded ``ABSENT`` in the interoperability ledger because no ZARC module
named GraphQL at all. This module closes that gap with code that both writes and reads the artifact: it
resolves Edition 6 mapping tuples, emits GraphQL SDL, and reads that SDL back through a subset parser, so
the projection is checkable rather than asserted.

The seam, as of this split. The SDL text grammar lives in
:mod:`engineering.integration.oaif.edition6_graphql_schema` -- :class:`GraphqlRefusal`, the name law, the
literal and description codecs, :func:`tokenize`, :func:`parse_sdl` and the constants they are written
against -- and this module holds the Edition 6 half: :func:`tuple_for_row`, :func:`project_bundle`,
:func:`project_pinned`, :func:`emit_sdl`, :func:`extract_rows` and the two-channel cross-checks that make a
document read back answer to a ledger row. The grammar names are re-exported here, so the import path every
caller and test uses did not move; the grammar module is the leaf and imports no ZARC code at all.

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

from engineering.integration.oaif.edition6_graphql_schema import (
    ASCII_ALNUM, ASCII_LETTERS, BUILT_IN_DIRECTIVES, BUILT_IN_SCALARS, DESCRIPTION_KIND, GraphqlRefusal,
    MAX_INPUT, NAME_LAW, OAIF6_DIRECTIVE, OAIF6_LOCATIONS, PUNCTUATION, QUERY_ROOT, RESERVED_PREFIX,
    TARGET, UNSUPPORTED_CONSTRUCTS, check_graphql_name, claim_field, decode_description, decode_string,
    encode_description, encode_string, is_graphql_name, parse_sdl, split_pipes, tokenize,
)
from engineering.integration.oaif.edition6_interop_ledger import (
    READ_ONLY_TARGETS, assess, assert_no_mandatory_loss, catalogue_rows, conversion_factor,
    schema_target_vocabulary,
)


SCOPE = "ZARC_EDITION6_GRAPHQL_SCHEMA_TEXT_PROJECTION_NOT_QUERYABLE"
NOT_RUN = "NOT RUN"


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

LOSS_MARKER = "OAIF6 permitted loss: "
MAX_FIELD_LINE = 500


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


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

    Two rows are named in the result. ``ledger_row_id`` is the strongest ledger row that admits the
    tuple, which is the row the projection is performed under; ``authority_row_id`` is the ledger's
    ``kind: catalogue`` row for the same tuple, which is where the Edition 6 declaration lives. Since
    interoperability wave A of 2026-12-30 those are different rows -- the catalogue row stays
    ``DECLARATION`` because LANGUAGE.md:46 confines the credit to the projection row -- and an artifact
    that reported only the admitting row would read as a catalogue promotion that never happened.
    """
    assessed = assess(TARGET, edition, selector)
    ledger_row = assessed["best"]
    result = project_bundle({"mapping": [dict(assessed["authority_row"])]}, edition=edition,
                            direction=ledger_row["direction"], catalogue=catalogue_rows())
    catalogue_row = assessed["catalogue_row"]
    result["ledger_row_id"] = ledger_row["id"]
    result["authority_row_id"] = catalogue_row["id"] if catalogue_row else None
    result["authority_evidence_tier"] = catalogue_row["evidence_tier"] if catalogue_row else None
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
           "check_graphql_name", "is_graphql_name", "claim_field", "scalar_for", "assert_unit_identity",
           "tuple_for_row", "encode_description", "decode_description", "encode_string", "split_pipes",
           "decode_string", "tokenize", "sha", "SCALAR_VOCABULARY", "UNSUPPORTED_DATATYPES",
           "BUILT_IN_SCALARS", "NAME_LAW", "RESERVED_PREFIX", "ASCII_LETTERS", "ASCII_ALNUM", "PUNCTUATION",
           "TARGET", "QUERY_ROOT", "DESCRIPTION_KIND", "OAIF6_DIRECTIVE", "OAIF6_LOCATIONS",
           "BUILT_IN_DIRECTIVES", "UNSUPPORTED_CONSTRUCTS", "MAX_INPUT", "MAX_FIELD_LINE", "LOSS_MARKER",
           "SCOPE", "TUPLE_COLUMNS", "DESCRIPTION_COLUMNS"]
