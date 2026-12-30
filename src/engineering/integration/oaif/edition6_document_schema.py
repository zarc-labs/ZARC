# SPDX-License-Identifier: Apache-2.0
"""Edition 6 tuple resolution and JSON Schema building blocks for document projection.

This is the tuple half of the OpenAPI and AsyncAPI document surface. It resolves a pinned Edition 6
mapping row through :mod:`engineering.integration.oaif.edition6_interop_ledger`, turns the row's datatype
into JSON Schema using the ledger's own primitive vocabulary, mounts unit, meaning, quality and the source
revision as `x-oaif-` members plus a fixed-grammar description mirror, and gives the document half the
names it needs. :mod:`engineering.integration.oaif.edition6_document_projection` is the only intended
consumer and holds the emitters, the validators and the round trip.

Nothing here produces a document, opens a socket, or claims target behaviour. It is metadata at the
ledger's `METADATA_PROJECTION` tier: `LANGUAGE.md:46` states that mapping acceptance confers no native
protocol support and `README.md:19` requires separate serialization and transport evidence, and neither is
supplied by resolving a tuple or by naming a type. Refusals are :class:`ProjectionRefusal`, a
:data:`ledger.InteropRefusal` subclass, so a caller can catch this half and the ledger together; an
undeclared target, an unresolvable datatype, a unit with no schema home, a selector that is not a legal
path or address, a direction the edition does not admit and a source revision the ledger does not name all
refuse here rather than degrading into a document with a hole in it.

JSON only. :func:`yaml_support` discloses whether a YAML module is importable in this build and never
imports one, because the emitter may not depend on a third-party package.
"""
from __future__ import annotations

import importlib.util
import json
import re
from typing import Any, Iterator

from engineering.integration.oaif import edition6_interop_ledger as ledger
from engineering.local_exchange.serialization import duplicate_key_rejector

#: Refusal type for this module. Carries the ledger's `reason`/`missing_authority` shape unchanged, so a
#: caller cannot tell a ledger refusal from a projection refusal by type alone and does not have to.
class ProjectionRefusal(ledger.InteropRefusal):
    pass


#: The document versions emitted, and the only ones accepted back.
OPENAPI_VERSION = "3.1.0"
ASYNCAPI_VERSION = "3.0.0"

#: The two Edition 6 targets this module can project, spelled as the ledger spells them.
OPENAPI_TARGET = "OpenAPI"
ASYNCAPI_TARGET = "AsyncAPI"
SUPPORTED_FORMAT_TARGETS = (OPENAPI_TARGET, ASYNCAPI_TARGET)

#: Every projection member carries this prefix, which is a legal extension prefix in both formats.
EXTENSION_PREFIX = "x-oaif-"

#: Written into every document body. A consumer that strips the extensions still cannot lose the scope.
SCOPE_TOKEN = "OAIF6_METADATA_PROJECTION_NOT_TARGET_INTEROPERABILITY"
NOT_RUN_TOKEN = "NOT RUN"
#: The only quality marker a projection may carry. An interface description holds no reading, so a
#: document that wrote `valid` here would be LANGUAGE.md:30's forbidden promotion in artifact form.
QUALITY_TOKEN = "NOT_OBSERVED_METADATA_ONLY"

#: The description mirror prefix. The tuple is recoverable from here as well as from the extensions, so
#: a reader that drops `x-` members still finds the unit instead of guessing it.
DESCRIPTION_PREFIX = "oaif6:"
DESCRIPTION_FIELDS = ("unit", "meaning", "datatype", "member", "direction", "edition")

#: The tuple fields a round trip must reproduce, and the ones :func:`assert_preserved` compares.
MANDATORY_TUPLE_FIELDS = ("selector", "member", "datatype", "unit", "edition", "direction")
ROUND_TRIP_FIELDS = MANDATORY_TUPLE_FIELDS + ("meaning", "quality")

#: A unit is mounted as an extension value and mirrored in a description pair, so a space, `=` or `;`
#: would make the read-back ambiguous. Such a unit has no schema home: :func:`resolve_tuple` refuses.
UNIT_VALUE = re.compile(r"[A-Za-z0-9/._%^*+-]{1,24}")

#: The Edition 6 integer primitives and their bounds. Membership is checked against
#: `schema_primitive_type_names()` at call time, so a name invented here cannot survive.
INTEGER_BOUNDS = {
    "int8": (-128, 127), "int16": (-32768, 32767), "int32": (-2147483648, 2147483647),
    "int64": (-9223372036854775808, 9223372036854775807), "uint8": (0, 255),
    "uint16": (0, 65535), "uint32": (0, 4294967295), "uint64": (0, 18446744073709551615),
}
#: Where a well-known format token already exists it is used; elsewhere the bounds above carry the
#: meaning and `x-oaif-edition-type` keeps the Edition 6 spelling losslessly.
NUMBER_FORMATS = {"float32": "float", "float64": "double", "float16": "float16"}
#: Primitives inside the edition's vocabulary that this emitted subset cannot express, each with the
#: reason its refusal quotes. Anything else unseen in the subset refuses by the same token.
INEXPRESSIBLE_TYPES = {
    "duration": "JSON Schema carries no standard duration format, and inventing one here would assert a "
                "conformance claim nobody tested",
    "void": "the edition's void member carries no payload, while any schema this module can emit would "
            "assert that a payload node exists",
}
#: The other primitives this emitter covers. Derived at call time so the two tables together must be a
#: subset of the pinned vocabulary.
COVERED_OTHER_TYPES = ("bool", "string", "bytes", "timestamp")
#: The single type change LANGUAGE.md:46 permits: the declared float32-to-float VSS/KUKSA spelling,
#: scoped to exactly those two targets. A bare `float` anywhere else is not in the primitive enum and
#: `resolve_named_type` refuses it, which is the point of scoping it this way.
SANCTIONED_TYPE_SPELLINGS = {("VSS", "float"): "float32", ("KUKSA", "float"): "float32"}

#: The member kinds `bundle.schema.json` declares under `$defs.member.kind`, with the synchronous request
#: method each projects to. A stream has no synchronous REST spelling and therefore refuses.
OPENAPI_METHODS = {"property": "get", "event": "get", "operation": "post"}
HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
#: LANGUAGE.md:48, read from the ledger: these targets' operations are synchronous, so an asynchronous
#: channel document for one of them contradicts the edition it supposedly projects.
SYNCHRONOUS_TARGETS = ledger.SYNCHRONOUS_OPERATION_TARGETS
#: The ledger direction mapped to the AsyncAPI 3.0 operation action. `out` is OAIF_TO_TARGET, i.e. the
#: projecting application publishes; `in` is the application receiving.
ASYNCAPI_ACTIONS = {"out": "send", "in": "receive"}
ASYNCAPI_DIRECTIONS = {"send": "out", "receive": "in"}
#: A member whose kind has no action for the row's direction cannot be bound, so the row refuses rather
#: than emitting an operation that misstates which side publishes.
SUPPORTED_ASYNC_KINDS = ("event", "property", "operation", "stream")

#: The literal and templated segment grammars for each format's selector.
PATH_SELECTOR = re.compile(r"/(?:/|[A-Za-z0-9._~%-]+)(?:/[A-Za-z0-9._~%-]+)*")
ADDRESS_SELECTOR = re.compile(r"[A-Za-z0-9._~%-]+(?:/[A-Za-z0-9._~%-]+)*")
SEGMENT = re.compile(r"[A-Za-z0-9._~%-]+")
SEGMENT_PARAMETER = re.compile(r"\{[A-Za-z][A-Za-z0-9_]{0,31}\}")
KEY_TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}")
SLUG = re.compile(r"[^a-z0-9_-]+")
MAX_DOCUMENT_ROWS = 64
MAX_DOCUMENT_BYTES = 4 * 1024 * 1024


def refuse(reason: str, detail: str, missing_authority: str = "") -> None:
    """Raise the module's typed refusal. One route, so no refusal can arrive without a token."""
    raise ProjectionRefusal(reason, detail, missing_authority)


def yaml_support() -> dict[str, Any]:
    """Whether a YAML module exists in this build -- disclosed, never used.

    The emitter publishes JSON either way, because importing a third-party package is outside this
    repository's stdlib rule. The answer is therefore a statement about the environment, not a switch:
    a build with PyYAML installed and a build without both produce the same bytes.
    """
    present = importlib.util.find_spec("yaml") is not None
    return {"schema": "zarc.oaif6-document-format-probe/1", "emitted_format": "application/json",
            "yaml_module_present": present, "yaml_module_imported": False,
            "yaml_document_emitted": False,
            "reason": ("a YAML module is importable here but was not imported: the emitter depends on the "
                       "standard library only, so YAML output is not offered" if present else
                       "no YAML module is importable here, so JSON is the only format this module could "
                       "emit anyway"),
            "acceptance": NOT_RUN_TOKEN}


def canonical_type(target: str, datatype: Any, *, where: str = "boundary") -> tuple[str, str | None]:
    """The Edition 6 primitive name for a row's datatype, plus the sanctioned spelling it came from.

    `resolve_named_type` is the authority: it accepts the pinned schema's primitive enum and `@`-prefixed
    contract types and refuses everything else, so no type name can be invented here. The one exception
    is LANGUAGE.md:46's float32-to-float VSS/KUKSA spelling, which is *returned as a spelling* rather than
    silently rewritten, so the document can show both the row's text and what it resolved to.

    Internal invariant, as wave C confirmed from the code: `TYPE_NOT_DECLARED` below the resolver call is
    false for every datatype while both authority reads see one consistent corpus -- the vocabulary
    captured here and the one `resolve_named_type` checks are separate reads of the same pinned schema,
    and the resolver returns a primitive name only from the set it just read. The condition can still
    differ, which is why the guard stays: it is a cross-read consistency check, and its refusal is pinned
    by wave B staging exactly that disagreement between the two reads
    (`test_canonical_type_refuses_a_primitive_absent_from_the_vocabulary_it_read`), paired with the sweep
    (`test_every_declared_primitive_leaves_the_type_not_declared_guard_unfired`) that goes red if a
    resolver/schema drift ever makes it a corpus-input guard.
    """
    if not isinstance(datatype, str) or not datatype:
        refuse("DATATYPE_INVALID", f"{where}: mapping datatype is {datatype!r}; the edition declares a "
                                   "non-empty type name on every mapping row",
               "an Edition 6 mapping row naming a datatype")
    vocabulary = ledger.schema_primitive_type_names()
    declared = SANCTIONED_TYPE_SPELLINGS.get((target, datatype))
    spelling = None
    if declared is not None:
        spelling, datatype = datatype, declared
    try:
        resolved = ledger.resolve_named_type({}, datatype, where=where)
    except ledger.InteropRefusal as error:
        if datatype.startswith("@") and error.reason in ("TYPE_UNSUPPORTED", "TYPE_UNRESOLVED"):
            refuse("TYPE_NOT_PROJECTABLE", f"{where}: datatype {datatype!r} names a contract definition, "
                                           "and this module projects scalar members only; the pinned "
                                           "catalogue rows for both document targets are scalar",
                   "the contract definition that row points at, plus a record-schema emitter this "
                   "module does not have")
        raise
    name = resolved.get("primitive")
    if not name:
        refuse("TYPE_NOT_PROJECTABLE", f"{where}: datatype {datatype!r} resolved to a contract type "
                                       "rather than a primitive", "a scalar primitive for this row")
    if name not in vocabulary:
        refuse("TYPE_NOT_DECLARED", f"{where}: {name!r} resolved but is not in the pinned primitive "
                                    f"vocabulary {sorted(vocabulary)}",
               "an Edition 6 primitive by that name")
    if name in INEXPRESSIBLE_TYPES:
        refuse("TYPE_NOT_EXPRESSIONABLE", f"{where}: datatype {name!r} is an Edition 6 primitive this "
                                          f"emitter cannot express: {INEXPRESSIBLE_TYPES[name]}",
               "a JSON Schema spelling for that type that a real validator has accepted")
    if name not in INTEGER_BOUNDS and name not in NUMBER_FORMATS and name not in COVERED_OTHER_TYPES:
        refuse("TYPE_NOT_EXPRESSIONABLE", f"{where}: datatype {name!r} is in the pinned primitive "
                                          "vocabulary but outside the JSON Schema subset this module "
                                          "emits, so projecting it would be a guess",
               "an explicit mapping from that primitive to a validated JSON Schema shape")
    return name, spelling


def source_revision(record: dict[str, Any], authority_source: str) -> dict[str, Any]:
    """The pinned bytes the row's authority came from, quoted from the ledger rather than re-hashed.

    This is the document's source revision: which file the row was read out of, its git blob and digest,
    and the ledger that graded it. A reader can attribute the artifact without trusting this module to
    have verified anything itself.
    """
    authority = record.get("authority") or {}
    stem = {ledger.CATALOGUE: "catalogue", ledger.PROJECTED_BUNDLES[0]: "scoped_instance"}.get(
        authority_source)
    if stem is None:
        refuse("AUTHORITY_SOURCE_UNKNOWN", f"the ledger authority block names no fields for "
                                           f"{authority_source!r}",
               "a ledger authority block describing the document this row came from")
    revision = {"document": authority.get(f"{stem}_document"),
                "git_blob": authority.get(f"{stem}_git_blob"),
                "sha256": authority.get(f"{stem}_sha256"),
                "format": authority.get(f"{stem}_format"),
                "authority_source": authority_source,
                "ledger_schema": record.get("schema"), "ledger_recorded": record.get("recorded"),
                "ledger_provenance": record.get("provenance")}
    if not revision["document"] or not revision["git_blob"]:
        refuse("SOURCE_REVISION_INCOMPLETE", f"no document path or git blob is recorded for "
                                             f"{authority_source!r}: {revision}",
               "a ledger authority block naming this row's source document and blob")
    return revision


def resolve_tuple(target: str, edition: str, selector: str, *, direction: str = "out",
                  record: dict[str, Any] | None = None) -> dict[str, Any]:
    """Resolve one Edition 6 tuple into everything a document projection needs, or refuse.

    Nothing is remembered from the ledger text: the row, the target vocabulary, the primitive names, the
    authority digests and the ledger row id are read from the pinned corpus and the committed register at
    call time. `record` lets a caller pass an already-loaded ledger, which the tests use to hand in a
    deliberately corrupted row.
    """
    if direction not in ("in", "out", "both"):
        refuse("DIRECTION_INVALID", f"direction {direction!r} is not in, out or both",
               "a caller naming the projection direction it means")
    vocabulary = set(ledger.schema_target_vocabulary())
    if target not in vocabulary:
        refuse("TARGET_NOT_DECLARED", f"target {target!r} is not in the pinned schema target vocabulary; "
                                      "schema_target_vocabulary() says no",
               "an Edition 6 target by that name, which only the OAIF maintainers can add")
    if target in ledger.READ_ONLY_TARGETS and direction == "in":
        # Ordered before the capability check on purpose: LANGUAGE.md:48's read-only rule is the edition
        # refusing, and that distinction must survive a caller asking about a target this module cannot
        # project anyway.
        refuse("TARGET_READ_ONLY", f"{target}: LANGUAGE.md:48 declares this target read-only, so no "
                                   "inverse document leg may be projected onto it",
               "an Edition 6 rule permitting an inverse leg for this target, which does not exist")
    if target not in SUPPORTED_FORMAT_TARGETS:
        refuse("TARGET_FORMAT_UNSUPPORTED", f"target {target!r} is declared in the edition, but this "
                                            f"module emits documents for {list(SUPPORTED_FORMAT_TARGETS)}"
                                            " only", f"a projector for {target} documents")
    if not isinstance(selector, str) or not selector:
        refuse("SELECTOR", f"{target} {edition}: no selector was named, so no document member can "
                           "be keyed", "an Edition 6 mapping row selector")
    pattern = PATH_SELECTOR if target == OPENAPI_TARGET else ADDRESS_SELECTOR
    shape = "path" if target == OPENAPI_TARGET else "channel address"
    if pattern.fullmatch(selector) is None:
        refuse("SELECTOR", f"{target} {edition} {selector!r}: not a legal {shape} for the {target} "
                           "document format; Edition 6 requires the projection to use the full selector "
                           "pattern from the mapping table",
               f"an Edition 6 {target} selector written in that target's own selector grammar")
    for segment in selector.strip("/").split("/"):
        if not segment or not (SEGMENT.fullmatch(segment) or SEGMENT_PARAMETER.fullmatch(segment)):
            refuse("SELECTOR", f"{target} {edition} {selector!r}: segment {segment!r} is neither a "
                               "literal token nor a {parameter} template in the document format",
                   "a selector every segment of which is projectable")
    loaded = record or ledger.load_ledger()
    try:
        assessed = ledger.assess(target, edition, selector, loaded)
    except ledger.InteropRefusal as error:
        if error.reason == "MAPPING_ROW_ABSENT":
            editions = sorted({key[1] for key in ledger.catalogue_rows()
                               if key[0] == target and key[2] == selector})
            refuse("EDITION", f"{target} {selector}: no Edition 6 row for edition {edition!r}; that "
                              f"selector is declared at {editions or 'no edition'}",
                   "an Edition 6 mapping row for that exact target, edition and selector tuple")
        raise
    row = assessed["authority_row"]
    ledger_row = assessed["catalogue_row"] or assessed["best"]
    where = f"{target} {edition} {selector}"
    ledger_row_id = ledger_row.get("id")
    if not isinstance(ledger_row_id, str) or not ledger_row_id:
        refuse("LEDGER_ROW_UNNAMED", f"{where}: the covering ledger row carries no id, so the document "
                                     "could not be attributed", "one ledger row with an id per tuple")
    if not isinstance(row.get("loss"), list) or not row["loss"]:
        refuse("MISSING_LOSS", f"{where}: the row declares no loss marker, so a projection could not say "
                               "what it admits it does not carry",
               "an Edition 6 row naming its mandatory loss")
    ledger.assert_no_mandatory_loss(row, where)
    mandatory = sorted(set(row.get("mandatory", [])))
    unmountable = sorted(set(mandatory) - {"meaning", "unit"})
    if unmountable:
        refuse("MANDATORY_UNMOUNTABLE", f"{where}: mandatory {unmountable} has no home in an interface "
                                        "description; this module mounts meaning and unit, so honouring "
                                        "the row would mean inventing a slot for it",
               "an Edition 6 rule naming where that obligation lives in a document")
    unit = row.get("unit")
    if not isinstance(unit, str) or UNIT_VALUE.fullmatch(unit) is None:
        refuse("UNIT_UNMOUNTABLE", f"{where}: unit {unit!r} cannot be mounted in a schema extension or "
                                   "read back out of a description pair, so preserving it exactly needs a "
                                   "spelling this emitter does not have",
               "a unit string the projection can carry losslessly")
    if row.get("selector") != selector:
        refuse("SELECTOR_NOT_IN_ROW", f"{where}: the authority row reached by this key states selector "
                                      f"{row.get('selector')!r}, which is not the selector projected; a "
                                      "document must describe the row it was keyed from",
               "an Edition 6 row whose own selector field matches the tuple projected")
    name, spelling = canonical_type(target, row.get("datatype"), where=where)
    member = row.get("member")
    if not isinstance(member, str) or not KEY_TOKEN.fullmatch(member):
        refuse("MEMBER_ILLEGAL", f"{where}: member {member!r} is not a compact token, so no schema or "
                                 "operation name can be derived from it", "an Edition 6 member name")
    kind = member if member in OPENAPI_METHODS else None
    if kind is None:
        refuse("MEMBER_KIND_UNMAPPED", f"{where}: member {member!r} does not name one of the "
                                       f"$defs.member.kind values this module can project "
                                       f"{sorted(OPENAPI_METHODS)}",
               f"a member kind declaration for {member!r} in the pinned bundle schema")
    if direction == "both":
        refuse("DIRECTION_AMBIGUOUS", f"{where}: direction 'both' names two documents at once; a "
                                      "projection names the one it means", "a caller choosing one leg")
    if direction == "in":
        refuse("INVERSE_NOT_ADMITTED", f"{where}: LANGUAGE.md:46 admits a reverse lookup only for an "
                                       "unambiguous Vehicle.Speed entry, and a document projection is a "
                                       "forward artifact",
               "an Edition 6 inverse rule for this tuple, which does not exist")
    return {"schema": "zarc.oaif6-document-tuple/1", "target": target, "edition": edition,
            "selector": selector, "member": member, "kind": kind,
            "datatype": row["datatype"], "primitive": name, "type_spelling": spelling,
            "unit": unit, "meaning": row["meaning"], "quality": QUALITY_TOKEN,
            "direction": direction, "loss": list(row["loss"]), "mandatory": mandatory,
            "authority_source": assessed["authority_source"], "ledger_row_id": ledger_row_id,
            "evidence_tier": ledger_row["evidence_tier"],
            "binding_surface": ledger_row["binding_surface"],
            "source_revision": source_revision(loaded, assessed["authority_source"]),
            "scope": SCOPE_TOKEN, "acceptance": NOT_RUN_TOKEN, "delivery": NOT_RUN_TOKEN}


def extension_members(tuple_row: dict[str, Any]) -> dict[str, Any]:
    """The projection's own metadata, as the extension members a reader needs to attribute it."""
    return {EXTENSION_PREFIX + "selector": tuple_row["selector"],
            EXTENSION_PREFIX + "member": tuple_row["member"],
            EXTENSION_PREFIX + "kind": tuple_row["kind"],
            EXTENSION_PREFIX + "datatype": tuple_row["datatype"],
            EXTENSION_PREFIX + "edition-type": tuple_row["primitive"],
            EXTENSION_PREFIX + "type-spelling": tuple_row["type_spelling"],
            EXTENSION_PREFIX + "unit": tuple_row["unit"],
            EXTENSION_PREFIX + "meaning": tuple_row["meaning"],
            EXTENSION_PREFIX + "quality": tuple_row["quality"],
            EXTENSION_PREFIX + "direction": tuple_row["direction"],
            EXTENSION_PREFIX + "mandatory": list(tuple_row["mandatory"]),
            EXTENSION_PREFIX + "declared-loss": list(tuple_row["loss"]),
            EXTENSION_PREFIX + "target": tuple_row["target"],
            EXTENSION_PREFIX + "edition": tuple_row["edition"],
            EXTENSION_PREFIX + "ledger-row": tuple_row["ledger_row_id"],
            EXTENSION_PREFIX + "source-revision": dict(tuple_row["source_revision"]),
            EXTENSION_PREFIX + "scope": tuple_row["scope"],
            EXTENSION_PREFIX + "acceptance": tuple_row["acceptance"],
            EXTENSION_PREFIX + "delivery": tuple_row["delivery"]}


def description_mirror(tuple_row: dict[str, Any]) -> str:
    """The same tuple as a fixed-grammar description string, so extensions are not its only home."""
    return DESCRIPTION_PREFIX + ";".join(f"{field}={tuple_row[field]}"
                                         for field in DESCRIPTION_FIELDS)


def schema_name(tuple_row: dict[str, Any]) -> str:
    """A deterministic component schema name, unique per (selector, member) within a document.

    The uniqueness is enforced, not assumed: the document builders refuse two tuples whose folded names
    collide (`DUPLICATE_SELECTOR` in :mod:`edition6_document_projection`), because the fold loses a
    payload schema silently -- every `$ref` still resolves against whichever row landed last.
    """
    parts = re.split(r"[^A-Za-z0-9]+", f"{tuple_row['member']}-{tuple_row['selector']}")
    return "Oaif6" + "".join(part[:1].upper() + part[1:] for part in parts if part)


def operation_id(tuple_row: dict[str, Any], verb: str) -> str:
    """A unique-by-construction operation identifier for one tuple and verb."""
    parts = re.split(r"[^A-Za-z0-9]+", tuple_row["selector"])
    tail = "".join(part[:1].upper() + part[1:] for part in parts if part)
    return f"{verb}{tuple_row['member'][:1].upper()}{tuple_row['member'][1:]}{tail}"


def channel_key(selector: str) -> str:
    """The AsyncAPI channel key for a selector address, slug-ified and length-checked."""
    slug = SLUG.sub("-", selector.strip("/").lower()).strip("-")
    if not slug or len(slug) > 64:
        refuse("SELECTOR", f"selector {selector!r} does not slug-ify to a bounded channel key",
               "a selector whose address projects to a short channel key")
    return slug


def json_schema_for(tuple_row: dict[str, Any]) -> dict[str, Any]:
    """The JSON Schema for one Edition 6 tuple, built from the ledger's own type vocabulary.

    Unit, meaning and the Edition 6 type spelling are mounted twice -- extensions and description mirror --
    and an integer primitive additionally carries its bounds, so losing one home does not lose the tuple.
    A unit that cannot be mounted refuses upstream in :func:`resolve_tuple`; nothing is dropped here.
    """
    primitive = tuple_row["primitive"]
    schema: dict[str, Any] = {}
    if primitive in ("bool", "string"):
        schema["type"] = primitive
    elif primitive == "bytes":
        schema.update({"type": "string", "contentEncoding": "base64"})
    elif primitive == "timestamp":
        schema.update({"type": "string", "format": "date-time"})
    elif primitive in INTEGER_BOUNDS:
        low, high = INTEGER_BOUNDS[primitive]
        schema.update({"type": "integer", "minimum": low, "maximum": high})
    else:
        schema.update({"type": "number", "format": NUMBER_FORMATS[primitive]})
    schema["description"] = description_mirror(tuple_row)
    schema.update(extension_members(tuple_row))
    schema["name"] = schema_name(tuple_row)
    return schema


def provenance_block(tuples: list[dict[str, Any]]) -> dict[str, Any]:
    """The attribution a reader needs: which ledger rows, which source bytes, which scope."""
    return {"derived_from_edition6_rows": True, "producer": "zarc.oaif6-document-projection/1",
            "ledger_rows": [tuple_row["ledger_row_id"] for tuple_row in tuples],
            "source_revisions": [tuple_row["source_revision"] for tuple_row in tuples],
            "tier": "METADATA_PROJECTION", "scope": SCOPE_TOKEN,
            "native_protocol_support": "NOT_CONFERRED", "target_behavior": "NOT_CLAIMED",
            "validator_executed": "NONE_ZARC_STRUCTURAL_CHECKS_ONLY",
            "acceptance": NOT_RUN_TOKEN, "delivery": NOT_RUN_TOKEN,
            "external_owner": "OpenAPI Initiative / AsyncAPI Initiative + OAIF maintainers"}


def scope_fields(tuple_row: dict[str, Any]) -> dict[str, Any]:
    return {"description": description_mirror(tuple_row), "x-oaif-scope": SCOPE_TOKEN}

def encode_json(document: dict[str, Any]) -> bytes:
    """Deterministic UTF-8 JSON bytes for an emitted document: sorted keys, no NaN, no trailing space."""
    return json.dumps(document, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("utf-8")


def _refuse_repeated_key(condition: bool, detail: str) -> None:
    """Adapt the shared rejector's guard to this module's typed refusal, reason token included.

    `duplicate_key_rejector` takes the repository's `require(condition, detail)` guard shape; this
    module refuses with `ProjectionRefusal` and its own token, so the guard is the seam that keeps the
    typed refusal while the accumulation loop stays shared.
    """
    if not condition:
        raise ProjectionRefusal("DUPLICATE_MEMBER", detail, "a JSON object naming each key once")


#: JSON parse hook that refuses a duplicate member instead of keeping whichever came last. One
#: implementation for the idiom, held by `engineering.local_exchange.serialization`; what this module
#: contributes is the typed guard above, not a second copy of the accumulate-and-refuse loop. The
#: refusal token, the message text and the raise-on-first-repeat order are unchanged from the local
#: body this replaced, and `tests/engineering_services/test_edition6_document_projection.py` pins the
#: token through `decode_document`.
unique_pairs = duplicate_key_rejector(
    lambda key: f"object member {key!r} appears twice in the parsed document",
    guard=_refuse_repeated_key)


def decode_document(raw: bytes) -> dict[str, Any]:
    """Parse document bytes back into a dict, refusing malformed, non-object or duplicated input."""
    if not isinstance(raw, (bytes, bytearray)):
        raise ProjectionRefusal("DOCUMENT_BYTES_INVALID", f"document is {type(raw).__name__}, expected "
                                    "bytes", "an encoded document to read back")
    if not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
        raise ProjectionRefusal("DOCUMENT_BYTES_INVALID", f"document is {len(raw)} bytes; expected "
                                    f"1..{MAX_DOCUMENT_BYTES}", "a bounded encoded document")
    try:
        text = bytes(raw).decode("utf-8")
    except UnicodeError as error:
        raise ProjectionRefusal("DOCUMENT_NOT_UTF8", f"the document bytes are not UTF-8: {error}",
                                "a UTF-8 encoded document") from error
    try:
        document = json.loads(text, object_pairs_hook=unique_pairs)
    except ProjectionRefusal:
        raise
    except json.JSONDecodeError as error:
        raise ProjectionRefusal("DOCUMENT_NOT_JSON", f"the document does not parse as JSON: {error}",
                                "a well-formed JSON document") from error
    if not isinstance(document, dict):
        raise ProjectionRefusal("DOCUMENT_NOT_OBJECT", f"parsed document is {type(document).__name__}",
                                "a JSON object")
    return document


def iter_refs(node: Any, location: str = "$") -> Iterator[tuple[str, str]]:
    """Every `$ref` string in a document with its location, for the dangling-reference check."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield location, value
            else:
                yield from iter_refs(value, f"{location}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from iter_refs(value, f"{location}/{index}")


def is_pointer_resolvable(document: dict[str, Any], ref: str) -> bool:
    """Whether a local JSON pointer names a node that exists in this document."""
    return pointer_node(document, ref) is not None


def pointer_node(document: Any, ref: str) -> Any:
    """The node a local `#/...` pointer names, or None when it dangles or is not local."""
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    node: Any = document
    for token in ref[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and token.isdigit() and int(token) < len(node):
            node = node[int(token)]
        else:
            return None
    return node


def parse_description(text: Any) -> dict[str, str]:
    """Read a description mirror back into its fields; an unprefixed string yields nothing."""
    if not isinstance(text, str) or not text.startswith(DESCRIPTION_PREFIX):
        return {}
    fields: dict[str, str] = {}
    for pair in text[len(DESCRIPTION_PREFIX):].split(";"):
        key, _, value = pair.partition("=")
        if key in DESCRIPTION_FIELDS and key not in fields:
            fields[key] = value
    return fields

__all__ = ["ProjectionRefusal", "refuse", "yaml_support", "canonical_type", "source_revision",
           "resolve_tuple", "extension_members", "description_mirror", "scope_fields", "schema_name",
           "operation_id", "channel_key", "json_schema_for", "provenance_block", "encode_json",
           "unique_pairs", "decode_document", "iter_refs", "is_pointer_resolvable", "pointer_node",
           "parse_description", "SCOPE_TOKEN", "QUALITY_TOKEN", "NOT_RUN_TOKEN", "OPENAPI_VERSION",
           "ASYNCAPI_VERSION", "OPENAPI_TARGET", "ASYNCAPI_TARGET", "EXTENSION_PREFIX",
           "MANDATORY_TUPLE_FIELDS", "ROUND_TRIP_FIELDS", "DESCRIPTION_FIELDS", "DESCRIPTION_PREFIX",
           "INTEGER_BOUNDS", "NUMBER_FORMATS", "INEXPRESSIBLE_TYPES", "OPENAPI_METHODS", "HTTP_METHODS",
           "ASYNCAPI_ACTIONS", "ASYNCAPI_DIRECTIONS", "UNIT_VALUE", "KEY_TOKEN", "PATH_SELECTOR",
           "ADDRESS_SELECTOR", "MAX_DOCUMENT_ROWS", "MAX_DOCUMENT_BYTES"]
