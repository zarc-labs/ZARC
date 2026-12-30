# SPDX-License-Identifier: Apache-2.0
"""Edition 6 tuples projected into OpenAPI 3.1 and AsyncAPI 3.0 documents.

What this module does. It takes a pinned Edition 6 mapping row resolved by
:mod:`engineering.integration.oaif.edition6_document_schema` -- which reads it through
:mod:`engineering.integration.oaif.edition6_interop_ledger`, so the target vocabulary, the primitive type
names, the unit and the source revision all arrive from the corpus rather than from memory -- and emits a
structurally complete interface description: `openapi`/`info`/`paths`/`components.schemas` for the
REST-shaped target, `asyncapi`/`info`/`channels`/`operations`/`components.schemas` for the event-shaped one.
The Edition 6 tuple rides in `x-oaif-*` extension members and in a fixed-grammar description mirror, so a
reader can see which ledger row and which source bytes produced the document. It then encodes the document
as JSON, parses it back, re-extracts the tuple and compares.

What this module is not. It is a metadata projector at the ledger's `METADATA_PROJECTION` tier, not a
binding. No OpenAPI or AsyncAPI validator binary ran against these documents, no specification suite
executed, no broker, gateway or code generator was opened, and nothing here shows that a third-party tool
accepts the output. `LANGUAGE.md:46` states that mapping acceptance confers no native protocol support and
`README.md:19` requires separate serialization and transport evidence; this module supplies neither. Every
emitted document says so in its own body (:data:`SCOPE_TOKEN`, :data:`NOT_RUN_TOKEN`), so a consumer cannot
mistake the artifact for support.

The validator is ZARC's own structural check, not a third-party suite. It reports findings for a wrong
root version, empty `paths` or `channels`, a missing or duplicated `operationId`, a `$ref` to a component
that is not there, a channel key that is not the slug of its own address, an operation action that
contradicts the projected direction, a schema that mounts no recoverable unit, and a description mirror
that disagrees with its extension. It can fail: the tests hand-corrupt a good document and require each
invariant to catch it.

Round-trip law. :func:`assert_preserved` is this module's half of the ledger's no-mandatory-loss rule:
the selector, member, datatype, unit, edition and direction that went in must come back out, and meaning
and quality with them. A lossy projection refuses instead of shipping a document with a quiet hole, and a
document that reports quality `valid` is rejected outright, because a projection made no observation.

Output format: JSON only. :func:`yaml_support` discloses whether a YAML module is importable in this build
and never imports one; the answer changes nothing, because the emitter may not depend on a third-party
package and both builds produce the same bytes.
"""
from __future__ import annotations

import hashlib
from typing import Any

from engineering.integration.oaif import edition6_interop_ledger as ledger
from engineering.integration.oaif.edition6_document_schema import (
    ADDRESS_SELECTOR, ASYNCAPI_ACTIONS, ASYNCAPI_DIRECTIONS, ASYNCAPI_TARGET, ASYNCAPI_VERSION,
    COVERED_OTHER_TYPES, DESCRIPTION_FIELDS, DESCRIPTION_PREFIX, EXTENSION_PREFIX, HTTP_METHODS, INTEGER_BOUNDS,
    INEXPRESSIBLE_TYPES, KEY_TOKEN, MANDATORY_TUPLE_FIELDS, MAX_DOCUMENT_BYTES, MAX_DOCUMENT_ROWS,
    NOT_RUN_TOKEN, NUMBER_FORMATS, OPENAPI_METHODS, OPENAPI_TARGET, OPENAPI_VERSION,
    PATH_SELECTOR, QUALITY_TOKEN, ROUND_TRIP_FIELDS, SANCTIONED_TYPE_SPELLINGS, SCOPE_TOKEN,
    SUPPORTED_ASYNC_KINDS, SYNCHRONOUS_TARGETS, UNIT_VALUE, ProjectionRefusal,
    canonical_type, channel_key, decode_document, description_mirror, encode_json, extension_members,
    is_pointer_resolvable, iter_refs, json_schema_for, operation_id, parse_description, pointer_node,
    provenance_block, refuse, resolve_tuple, scope_fields, schema_name, source_revision, yaml_support,
)


def openapi_document(tuple_rows: list[dict[str, Any]], *, title: str | None = None,
                     version: str = OPENAPI_VERSION) -> dict[str, Any]:
    """Emit an OpenAPI 3.1 document for resolved Edition 6 tuples, or refuse before returning.

    Every tuple must be an OpenAPI one, its selector must be a distinct path, its folded component
    schema name must be distinct too, and the finished document must pass :func:`validate_openapi`. A
    document that cannot be built cleanly is a refusal, never a partial artifact.

    Ordering fact, recorded by the wave C audit of the :cdata:`DOCUMENT_INVALID` self-check. Some of
    what the self-check can find is already refused earlier with a more specific token -- but only when
    the caller went through :func:`resolve_tuple`, which no bad unit or foreign target survives
    (:cdata:`UNIT_UNMOUNTABLE`, :cdata:`TARGET_FORMAT_UNSUPPORTED`); the builders are public entry
    points and also take caller-built tuples that never passed through it. Before wave C the
    operationId-fold shape reached :cdata:`DOCUMENT_INVALID` with nothing earlier refusing it -- so the
    belt was load-bearing, and it still is for the classes only the finished document shows (wave B
    pins a direct-caller unit finding and a quality promotion there). Wave C's in-loop schemas guard
    now stops the fold shape earlier as :cdata:`DUPLICATE_SELECTOR`, since :func:`operation_id` and
    :func:`schema_name` normalize the same member-plus-selector text. The in-loop refusals fire before
    the build; :cdata:`DOCUMENT_INVALID` fires after it because its law is a property of the finished
    document, not of any single tuple.
    """
    tuples = list(tuple_rows)
    if not tuples or len(tuples) > MAX_DOCUMENT_ROWS:
        refuse("ROW_SET_INVALID", f"{len(tuples)} tuples; a document projects 1..{MAX_DOCUMENT_ROWS}",
               "a non-empty, bounded set of Edition 6 rows")
    paths: dict[str, Any] = {}
    schemas: dict[str, Any] = {}
    for tuple_row in tuples:
        if tuple_row["target"] != OPENAPI_TARGET:
            refuse("TARGET_FORMAT_UNSUPPORTED", f"tuple {tuple_row['selector']!r} is a "
                                                f"{tuple_row['target']} row, not an OpenAPI one",
                   "a row whose target matches the document format being emitted")
        if tuple_row["selector"] in paths:
            refuse("DUPLICATE_SELECTOR", f"path {tuple_row['selector']!r} appears twice across the "
                                         "bundle documents in this document; one Edition 6 row per path",
                   "distinct selectors per document target")
        if tuple_row["kind"] not in OPENAPI_METHODS:
            refuse("MEMBER_KIND_UNMAPPED", f"{tuple_row['selector']}: kind {tuple_row['kind']!r} has no "
                                          "synchronous request method in this emitter, so no path "
                                          "operation can be built for it",
                   "a member kind LANGUAGE.md declares for a synchronous request")
        method = OPENAPI_METHODS[tuple_row["kind"]]
        operation = {"operationId": operation_id(tuple_row, method),
                     "summary": f"Edition 6 {tuple_row['kind']} {tuple_row['member']}",
                     "responses": {"200": dict(scope_fields(tuple_row),
                                               content={"application/json": {
                                                   "schema": {"$ref": "#/components/schemas/"
                                                               + schema_name(tuple_row)}}})}}
        operation.update(scope_fields(tuple_row))
        operation.update(extension_members(tuple_row))
        paths[tuple_row["selector"]] = {method: operation}
        payload_name = schema_name(tuple_row)
        if payload_name in schemas:
            prior = schemas[payload_name].get(EXTENSION_PREFIX + "selector")
            refuse("DUPLICATE_SELECTOR", f"selectors {prior!r} and {tuple_row['selector']!r} fold to "
                                         f"component schema name {payload_name!r}; one Edition 6 tuple "
                                         "may not silently replace another's payload schema, so this "
                                         "refuses rather than keeping whichever row the dict wrote last "
                                         "(the validator cannot see the loss: every $ref still resolves)",
                   "distinct selectors and members per component schema name")
        schemas[payload_name] = json_schema_for(tuple_row)
    document: dict[str, Any] = {
        "openapi": version,
        "info": {"title": title or "ZARC Edition 6 projected interface", "version": version,
                 "description": description_mirror(tuples[0]),
                 "x-oaif-provenance": provenance_block(tuples)},
        "paths": paths, "components": {"schemas": schemas}}
    document.update({"x-oaif-scope": SCOPE_TOKEN, "x-oaif-acceptance": NOT_RUN_TOKEN,
                     "x-oaif-delivery": NOT_RUN_TOKEN,
                     "x-oaif-format": "application/json"})
    findings = validate_openapi(document)
    if findings:
        refuse("DOCUMENT_INVALID", f"the emitted OpenAPI document fails its own structural checks: "
                                   f"{findings}", "a projector that satisfies the invariants it claims")
    return document


def asyncapi_document(tuple_rows: list[dict[str, Any]], *, title: str | None = None,
                      version: str = ASYNCAPI_VERSION) -> dict[str, Any]:
    """Emit an AsyncAPI 3.0 document for resolved Edition 6 tuples, or refuse before returning.

    Channel keys come from slug-ifying the row's selector, so two selectors that collapse onto one key
    refuse as `DUPLICATE_SELECTOR` instead of keeping whichever row a dictionary happened to hold. The
    same fold law now binds the other two dict writes in the loop: operation names (action plus member)
    and component schema names refuse there too, because an overwrite there drops a tuple the validator
    cannot notice -- every `$ref` still resolves against whichever row landed last. That was the wave C
    finding on the AsyncAPI leg: an input with two distinct channels and one shared operation name was
    *accepted* with zero findings -- measured before the guard -- so the `DUPLICATE_SELECTOR` law held
    for `channels` only. The `DOCUMENT_INVALID` ordering fact recorded on :func:`openapi_document`
    applies to this leg unchanged: the self-check runs after the build because its law is about the
    built document, and direct builder callers bypass every `resolve_tuple` upstream token.
    """
    tuples = list(tuple_rows)
    if not tuples or len(tuples) > MAX_DOCUMENT_ROWS:
        refuse("ROW_SET_INVALID", f"{len(tuples)} tuples; a document projects 1..{MAX_DOCUMENT_ROWS}",
               "a non-empty, bounded set of Edition 6 rows")
    channels: dict[str, Any] = {}
    operations: dict[str, Any] = {}
    schemas: dict[str, Any] = {}
    addresses: dict[str, str] = {}
    for tuple_row in tuples:
        if tuple_row["target"] != ASYNCAPI_TARGET:
            refuse("TARGET_FORMAT_UNSUPPORTED", f"tuple {tuple_row['selector']!r} is a "
                                                f"{tuple_row['target']} row, not an AsyncAPI one",
                   "a row whose target matches the document format being emitted")
        if tuple_row["target"] in SYNCHRONOUS_TARGETS:
            refuse("TARGET_SYNCHRONOUS_ONLY", f"{tuple_row['target']}: LANGUAGE.md:48 declares this "
                                              "target's operations synchronous, so a channel document "
                                              "would contradict the edition it projects",
                   "an Edition 6 rule making this target asynchronous, which does not exist")
        if tuple_row["kind"] not in SUPPORTED_ASYNC_KINDS:
            refuse("MEMBER_KIND_UNMAPPED", f"{tuple_row['selector']}: kind {tuple_row['kind']!r} has no "
                                           "channel binding rule in this emitter",
                                           "a member kind the edition declares for an async channel")
        key = channel_key(tuple_row["selector"])
        if key in channels:
            refuse("DUPLICATE_SELECTOR", f"selectors {addresses[key]!r} and {tuple_row['selector']!r} "
                                         f"both slug-ify to channel key {key!r}; one channel key may not "
                                         "carry two Edition 6 rows",
                   "distinct Edition 6 selectors per document target")
        action = ASYNCAPI_ACTIONS[tuple_row["direction"]]
        message_name = f"{key}Message"
        payload_name = schema_name(tuple_row)
        if payload_name in schemas:
            prior = schemas[payload_name].get(EXTENSION_PREFIX + "selector")
            refuse("DUPLICATE_SELECTOR", f"selectors {prior!r} and {tuple_row['selector']!r} fold to "
                                         f"component schema name {payload_name!r}; one Edition 6 tuple "
                                         "may not silently replace another's payload schema, so this "
                                         "refuses rather than keeping whichever row the dict wrote last "
                                         "(the validator cannot see the loss: every $ref still resolves)",
                   "distinct selectors and members per component schema name")
        message = {"name": message_name, "title": f"Edition 6 {tuple_row['member']} payload",
                   "summary": f"{tuple_row['kind']} projected from ledger row "
                              f"{tuple_row['ledger_row_id']}",
                   "contentType": "application/json",
                   "payload": {"$ref": f"#/components/schemas/{payload_name}"}}
        message.update(scope_fields(tuple_row))
        message.update(extension_members(tuple_row))
        channels[key] = dict(scope_fields(tuple_row),
                             address=tuple_row["selector"],
                             title=f"{tuple_row['member']} channel",
                             messages={message_name: message})
        operation_name = f"{action}{tuple_row['member'][:1].upper()}{tuple_row['member'][1:]}"
        operation = {"action": action, "channel": {"$ref": f"#/channels/{key}"},
                     "title": f"Edition 6 {tuple_row['direction']} projection of "
                              f"{tuple_row['selector']}",
                     "messages": [{"$ref": f"#/channels/{key}/messages/{message_name}"}]}
        operation.update(scope_fields(tuple_row))
        operation.update(extension_members(tuple_row))
        if operation_name in operations:
            prior = operations[operation_name].get(EXTENSION_PREFIX + "selector")
            refuse("DUPLICATE_SELECTOR", f"selectors {prior!r} and {tuple_row['selector']!r} both "
                                         f"spell the operation name {operation_name!r} for action "
                                         f"{action!r} and member {tuple_row['member']!r}; one Edition 6 "
                                         "operation name may not carry two rows, so this refuses rather "
                                         "than keeping whichever row the dict wrote last (the validator "
                                         "cannot see the loss: the surviving operation is well-formed)",
                   "distinct Edition 6 operations per document target")
        operations[operation_name] = operation
        schemas[payload_name] = json_schema_for(tuple_row)
        addresses[key] = tuple_row["selector"]
    document: dict[str, Any] = {
        "asyncapi": version,
        "info": {"title": title or "ZARC Edition 6 projected event channels", "version": version,
                 "description": description_mirror(tuples[0]),
                 "x-oaif-provenance": provenance_block(tuples)},
        "defaultContentType": "application/json",
        "channels": channels, "operations": operations, "components": {"schemas": schemas}}
    document.update({"x-oaif-scope": SCOPE_TOKEN, "x-oaif-acceptance": NOT_RUN_TOKEN,
                     "x-oaif-delivery": NOT_RUN_TOKEN,
                     "x-oaif-format": "application/json"})
    findings = validate_asyncapi(document)
    if findings:
        refuse("DOCUMENT_INVALID", f"the emitted AsyncAPI document fails its own structural checks: "
                                   f"{findings}", "a projector that satisfies the invariants it claims")
    return document


def project_document(target: str, edition: str, selector: str, *, direction: str = "out",
                     record: dict[str, Any] | None = None,
                     title: str | None = None) -> dict[str, Any]:
    """One Edition 6 tuple in, one validated document out -- the route a ledger row cites.

    :func:`document_binding` is consulted first, so the tuple has to exist in the pinned register before
    this module will emit anything that claims to project it; the root version and the emitter both come
    from that binding rather than from a private default. :func:`resolve_tuple` then applies the rest of
    the edition's law to the same tuple, which is why the register gap and the format/selector/unit
    refusals stay separately nameable.
    """
    binding = document_binding(target, edition, selector)
    tuple_row = resolve_tuple(target, edition, selector, direction=direction, record=record)
    return binding["emitter"]([tuple_row], title=title, version=binding["version"])

def _ref_findings(document: dict[str, Any], root: str) -> list[str]:
    findings = []
    for location, ref in iter_refs(document):
        if not ref.startswith("#/"):
            findings.append(f"{root}: $ref {ref!r} at {location} is external or bare; this projection "
                            "emits local pointers only")
        elif not is_pointer_resolvable(document, ref):
            findings.append(f"{root}: $ref {ref!r} at {location} resolves to no node in the document")
    return findings


def _extension_findings(node: dict[str, Any], location: str, root: str) -> list[str]:
    """The tuple must be readable from extensions, and its quality marker must not be a promotion."""
    findings = []
    for field in MANDATORY_TUPLE_FIELDS + ("meaning", "ledger-row"):
        key = EXTENSION_PREFIX + field
        if key not in node:
            findings.append(f"{root}: {location} carries no {key!r}, so the tuple cannot be read back "
                            "from the document alone")
    quality = node.get(EXTENSION_PREFIX + "quality")
    if quality == "valid":
        findings.append(f"{root}: {location} promotes the projection to quality 'valid'; an interface "
                        "description carries no reading, and LANGUAGE.md:30 forbids relabelling one")
    elif quality is not None and quality != QUALITY_TOKEN:
        findings.append(f"{root}: {location} carries unknown quality token {quality!r}")
    revision = node.get(EXTENSION_PREFIX + "source-revision")
    if not isinstance(revision, dict) or not revision.get("document") or not revision.get("git_blob"):
        findings.append(f"{root}: {location} names no source revision, so the document cannot be "
                        "attributed to pinned Edition 6 bytes")
    return findings


def _description_findings(node: dict[str, Any], location: str, root: str) -> list[str]:
    description = node.get("description")
    if not isinstance(description, str) or not description.startswith(DESCRIPTION_PREFIX):
        return [f"{root}: {location} has no {DESCRIPTION_PREFIX} description mirror, so a reader that "
                "drops extensions loses the unit"]
    parsed = parse_description(description)
    missing = sorted(field for field in DESCRIPTION_FIELDS if field not in parsed)
    if missing:
        return [f"{root}: {location} description mirror omits {missing}"]
    findings = []
    for field in DESCRIPTION_FIELDS:
        declared = node.get(EXTENSION_PREFIX + field)
        if declared is not None and parsed[field] != str(declared):
            findings.append(f"{root}: {location} description {field} {parsed[field]!r} disagrees with "
                            f"{EXTENSION_PREFIX}{field} {declared!r}")
    return findings


def _schema_body_findings(schema: Any, location: str, root: str) -> list[str]:
    if not isinstance(schema, dict):
        return [f"{root}: {location} is not a schema object"]
    findings = []
    if schema.get("type") not in ("object", "string", "number", "integer", "boolean", "array"):
        findings.append(f"{root}: {location} declares no JSON Schema type")
    low, high = schema.get("minimum"), schema.get("maximum")
    if isinstance(low, int) and isinstance(high, int) and low > high:
        findings.append(f"{root}: {location} bounds are inverted")
    unit = schema.get(EXTENSION_PREFIX + "unit")
    if not isinstance(unit, str) or UNIT_VALUE.fullmatch(unit) is None:
        findings.append(f"{root}: {location} mounts no recoverable {EXTENSION_PREFIX}unit")
    findings.extend(_extension_findings(schema, location, root))
    findings.extend(_description_findings(schema, location, root))
    return findings


def _component_findings(document: dict[str, Any], root: str) -> list[str]:
    components = document.get("components")
    schemas = components.get("schemas") if isinstance(components, dict) else None
    if not isinstance(schemas, dict) or not schemas:
        return [f"{root}: components.schemas is empty or absent, so no payload has a declared shape"]
    findings: list[str] = []
    for name, schema in schemas.items():
        if not KEY_TOKEN.fullmatch(str(name)):
            findings.append(f"{root}: component schema name {name!r} is not a compact token")
        findings.extend(_schema_body_findings(schema, f"components.schemas.{name}", root))
    return findings


def _operation_container_findings(document: dict[str, Any], root: str) -> list[str]:
    """Every schema reachable from an operation, whether inline or behind a local pointer."""
    findings: list[str] = []
    containers = document.get("paths") if root == "openapi" else document.get("channels")
    if not isinstance(containers, dict) or not containers:
        return [f"{root}: {containers is None and 'member' or ''} is empty or absent, so the document "
                "describes no interface"]
    for name, item in containers.items():
        if root == "openapi":
            if PATH_SELECTOR.fullmatch(str(name)) is None:
                findings.append(f"openapi: path key {name!r} is not a legal path template")
            yield_items = item.values() if isinstance(item, dict) else []
            for operation in yield_items:
                if not isinstance(operation, dict):
                    continue
                for status, response in (operation.get("responses") or {}).items() \
                        if isinstance(operation.get("responses"), dict) else []:
                    media = response.get("content") if isinstance(response, dict) else None
                    if not isinstance(media, dict) or not media:
                        findings.append(f"openapi: response {status} declares no content")
                        continue
                    for media_type, entry in media.items():
                        schema = entry.get("schema") if isinstance(entry, dict) else None
                        if not isinstance(schema, dict):
                            findings.append(f"openapi: {media_type} on {status} has no schema")
                            continue
                        if "$ref" in schema:
                            target = pointer_node(document, schema["$ref"])
                            if target is None:
                                findings.append(f"openapi: response schema $ref {schema['$ref']!r} "
                                                "dangles")
                            else:
                                findings.extend(_schema_body_findings(
                                    target, f"response.{status}.{media_type}", root))
                        else:
                            findings.extend(_schema_body_findings(
                                schema, f"response.{status}.{media_type}", root))
        else:
            if not isinstance(item, dict):
                findings.append(f"asyncapi: channel {name!r} is not an object")
                continue
            address = item.get("address")
            if not isinstance(address, str) or ADDRESS_SELECTOR.fullmatch(address) is None:
                findings.append(f"asyncapi: channel {name!r} has no legal address")
                continue
            if channel_key(address) != name:
                findings.append(f"asyncapi: channel key {name!r} is not the slug of its address "
                                f"{address!r}")
            messages = item.get("messages")
            if not isinstance(messages, dict) or not messages:
                findings.append(f"asyncapi: channel {name!r} declares no messages")
                continue
            for message_name, message in messages.items():
                payload = message.get("payload") if isinstance(message, dict) else None
                if not isinstance(payload, dict) or "$ref" not in payload:
                    findings.append(f"asyncapi: channel {name!r} message {message_name!r} has no "
                                    "payload $ref")
                    continue
                target = pointer_node(document, payload["$ref"])
                if target is None:
                    findings.append(f"asyncapi: payload $ref {payload['$ref']!r} dangles")
                else:
                    findings.extend(_schema_body_findings(
                        target, f"channel.{name}.{message_name}.payload", root))
    return findings


def _unique_operation_findings(document: dict[str, Any], root: str) -> list[str]:
    """Collect operation identifiers across the document and report collisions."""
    seen: dict[str, str] = {}
    findings: list[str] = []
    entries: list[tuple[str, dict[str, Any]]] = []
    if root == "openapi":
        for path, item in (document.get("paths") or {}).items():
            if not isinstance(item, dict):
                continue
            for method, operation in item.items():
                if method in HTTP_METHODS and isinstance(operation, dict):
                    entries.append((f"paths.{path}.{method}", operation))
    else:
        for name, operation in (document.get("operations") or {}).items():
            if isinstance(operation, dict):
                entries.append((f"operations.{name}", operation))
    for location, operation in entries:
        identifier = operation.get("operationId") if root == "openapi" else location.rsplit(".", 1)[-1]
        if root == "openapi" and (not isinstance(identifier, str) or not KEY_TOKEN.fullmatch(identifier)):
            findings.append(f"{root}: {location} has no well-formed operationId")
            continue
        if identifier in seen:
            findings.append(f"{root}: operation {identifier!r} is declared at {seen[identifier]} and "
                            f"again at {location}; operation names must be unique per document")
        else:
            seen[identifier] = location
        findings.extend(_extension_findings(operation, location, root))
        findings.extend(_description_findings(operation, location, root))
    if not seen:
        findings.append(f"{root}: the document declares no operations at all")
    return findings


def validate_openapi(document: dict[str, Any]) -> list[str]:
    """Structural findings for an OpenAPI 3.1 document. Empty means every claimed invariant holds.

    The invariants are the ones this module says it satisfies: the root version, a titled and attributed
    `info`, a non-empty `paths`, a legal path template per key, a unique well-formed `operationId` per
    operation, a response body whose schema resolves to a declared component, no `$ref` to a missing
    component, a recoverable unit on every schema, and a scope member that cannot be quietly removed.
    """
    if not isinstance(document, dict):
        return ["openapi: document is not an object"]
    findings: list[str] = []
    if document.get("openapi") != OPENAPI_VERSION:
        findings.append(f"openapi: root version is {document.get('openapi')!r}, expected "
                        f"{OPENAPI_VERSION!r}")
    for key in ("info", "paths", "components"):
        if key not in document:
            findings.append(f"openapi: document has no {key!r} member")
    findings.extend(_info_findings(document, "openapi"))
    paths = document.get("paths")
    if not isinstance(paths, dict) or not paths:
        findings.append("openapi: paths is empty or absent; a document describing no interface is not an "
                        "interface description")
    findings.extend(_operation_container_findings(document, "openapi"))
    findings.extend(_unique_operation_findings(document, "openapi"))
    findings.extend(_component_findings(document, "openapi"))
    findings.extend(_ref_findings(document, "openapi"))
    if document.get("x-oaif-scope") != SCOPE_TOKEN:
        findings.append(f"openapi: document carries no x-oaif-scope {SCOPE_TOKEN!r} member")
    return findings


def validate_asyncapi(document: dict[str, Any]) -> list[str]:
    """Structural findings for an AsyncAPI 3.0 document. Empty means every claimed invariant holds.

    Adds the format's own laws: a non-empty `channels` whose key is the slug of its `address`, no two
    channels collapsing onto one key, a non-empty `operations` per the 3.0 split of channels from
    operations, an `action` of exactly `send` or `receive` matching the projected direction, a channel
    binding that resolves, and a payload that resolves to a schema mounting a unit.
    """
    if not isinstance(document, dict):
        return ["asyncapi: document is not an object"]
    findings: list[str] = []
    if document.get("asyncapi") != ASYNCAPI_VERSION:
        findings.append(f"asyncapi: root version is {document.get('asyncapi')!r}, expected "
                        f"{ASYNCAPI_VERSION!r}")
    for key in ("info", "channels", "operations", "components"):
        if key not in document:
            findings.append(f"asyncapi: document has no {key!r} member")
    findings.extend(_info_findings(document, "asyncapi"))
    channels = document.get("channels")
    if not isinstance(channels, dict) or not channels:
        findings.append("asyncapi: channels is empty or absent")
    else:
        for name in channels:
            if not KEY_TOKEN.fullmatch(str(name)):
                findings.append(f"asyncapi: channel key {name!r} is not a compact token")
    operations = document.get("operations")
    if not isinstance(operations, dict) or not operations:
        findings.append("asyncapi: operations is empty or absent; 3.0 separates operations from channels, "
                        "and a channel nobody binds describes nothing")
    else:
        for name, operation in operations.items():
            if not isinstance(operation, dict):
                findings.append(f"asyncapi: operation {name!r} is not an object")
                continue
            action = operation.get("action")
            if action not in ("send", "receive"):
                findings.append(f"asyncapi: operations.{name} action {action!r} is neither send nor "
                                "receive")
            elif ASYNCAPI_DIRECTIONS[action] != operation.get(EXTENSION_PREFIX + "direction"):
                findings.append(f"asyncapi: operations.{name} action {action!r} contradicts the projected "
                                f"direction {operation.get(EXTENSION_PREFIX + 'direction')!r}")
            binding = operation.get("channel")
            if not isinstance(binding, dict) or "$ref" not in binding:
                findings.append(f"asyncapi: operations.{name} binds no channel")
                continue
            bound = pointer_node(document, binding["$ref"])
            if bound is None:
                findings.append(f"asyncapi: operations.{name} channel $ref {binding['$ref']!r} dangles")
                continue
            if not isinstance(bound, dict) or not isinstance(bound.get("messages"), dict) \
                    or not bound.get("messages"):
                findings.append(f"asyncapi: operations.{name} binds a channel with no messages")
            for message in (operation.get("messages") or []):
                if not isinstance(message, dict) or "$ref" not in message:
                    findings.append(f"asyncapi: operations.{name} lists a message with no $ref")
                elif pointer_node(document, message["$ref"]) is None:
                    findings.append(f"asyncapi: operations.{name} message $ref {message['$ref']!r} "
                                    "dangles")
    findings.extend(_operation_container_findings(document, "asyncapi"))
    findings.extend(_unique_operation_findings(document, "asyncapi"))
    findings.extend(_component_findings(document, "asyncapi"))
    findings.extend(_ref_findings(document, "asyncapi"))
    if document.get("x-oaif-scope") != SCOPE_TOKEN:
        findings.append("asyncapi: document carries no x-oaif-scope member")
    return findings


def _info_findings(document: dict[str, Any], root: str) -> list[str]:
    info = document.get("info")
    if not isinstance(info, dict):
        return [f"{root}: info is not an object"]
    findings = []
    for field in ("title", "version"):
        if not isinstance(info.get(field), str) or not info[field]:
            findings.append(f"{root}: info names no {field}")
    provenance = info.get("x-oaif-provenance")
    if not isinstance(provenance, dict) or not provenance.get("ledger_rows"):
        findings.append(f"{root}: info carries no x-oaif-provenance ledger rows, so the document cannot "
                        "be attributed")
    elif provenance.get("scope") != SCOPE_TOKEN:
        findings.append(f"{root}: provenance scope is {provenance.get('scope')!r}, not {SCOPE_TOKEN!r}")
    return findings


def tuples_from_openapi(document: dict[str, Any]) -> list[dict[str, Any]]:
    """Re-extract the Edition 6 tuples an OpenAPI document was projected from."""
    tuples = []
    for path, item in (document.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in HTTP_METHODS and isinstance(operation, dict):
                tuples.append(extract_tuple(operation, path, document))
    return tuples


def tuples_from_asyncapi(document: dict[str, Any]) -> list[dict[str, Any]]:
    """Re-extract the Edition 6 tuples an AsyncAPI document was projected from."""
    tuples = []
    for name, operation in (document.get("operations") or {}).items():
        if not isinstance(operation, dict):
            continue
        binding = operation.get("channel")
        address = name
        if isinstance(binding, dict) and isinstance(binding.get("$ref"), str):
            bound = pointer_node(document, binding["$ref"])
            if isinstance(bound, dict) and isinstance(bound.get("address"), str):
                address = bound["address"]
        tuples.append(extract_tuple(operation, address, document))
    return tuples


#: Which leg of this module projects a register target, keyed by the target spelling the pinned register
#: uses. This is a route table, not a tuple table: it holds no Edition 6 selector, edition or datatype, and
#: membership means nothing until :func:`document_binding` has found the tuple in the register. Wave D
#: replaced the three `target == OPENAPI_TARGET else ...` ternaries this module routed on -- the emitter in
#: :func:`project_document`, the validator and the re-extractor in :func:`round_trip` -- with this one table
#: read against the register, and took the emitted root document version off the private
#: :data:`OPENAPI_VERSION`/:data:`ASYNCAPI_VERSION` defaults onto the register row's own `edition` text.
#: Those constants stay where they are load-bearing: they are the version the structural validators accept
#: back, which is a law of the emitted format rather than a fact about one tuple.
_DOCUMENT_ROUTES: dict[str, tuple] = {
    OPENAPI_TARGET: (openapi_document, validate_openapi, tuples_from_openapi),
    ASYNCAPI_TARGET: (asyncapi_document, validate_asyncapi, tuples_from_asyncapi),
}


def document_binding(target: str, edition: str, selector: str) -> dict[str, Any]:
    """The pinned register's row for one document tuple, plus the leg that projects it.

    This is the seam the document surface is anchored to. Before any bytes are emitted the exact
    `(target, edition, selector)` tuple is looked up in the Edition 6 register the rest of the repository
    treats as authority -- the catalogue document plus the bundles ZARC actually projects, the same two
    halves :func:`ledger.assess` reads -- and the emitter, the validator and the re-extractor come from the
    target the register names. A tuple the register does not hold refuses here, with
    :cdata:`REGISTER_TUPLE_ABSENT`, before there is a document that could carry the claim; a tuple the
    register holds for a target with no document emitter refuses with :cdata:`TARGET_FORMAT_UNSUPPORTED`,
    naming the targets this module can spell.

    Nothing is copied out of the register into a table kept here: :data:`_DOCUMENT_ROUTES` maps a target to
    this module's own functions, and `version` is the row's `edition` field read at call time. That is why
    the emitted root version tracks the corpus -- if a register edition and the version the format validator
    accepts ever disagree, the document fails its own :cdata:`DOCUMENT_INVALID` self-check instead of quietly
    shipping the constant.
    """
    key = (target, edition, selector)
    catalogue = ledger.catalogue_rows()
    row = catalogue.get(key)
    authority_source = ledger.CATALOGUE
    if row is None:
        for bundle in ledger.PROJECTED_BUNDLES:
            found = ledger.bundle_mapping_rows(bundle).get(key)
            if found is not None:
                row, authority_source = found, bundle
                break
    if row is None:
        declared = sorted({known[2] for known in catalogue if known[0] == target})
        near = declared or ["no selector this corpus declares for that target"]
        refuse("REGISTER_TUPLE_ABSENT", f"the pinned Edition 6 register carries no mapping row for {key}; "
                                       f"that target is declared at selectors {near}, so a document built "
                                       "on it would attribute itself to a row that does not exist",
               "an Edition 6 mapping row for that exact target, edition and selector tuple, which only the "
               "OAIF maintainers can add")
    route = _DOCUMENT_ROUTES.get(target)
    if route is None:
        refuse("TARGET_FORMAT_UNSUPPORTED", f"{key}: the register declares this tuple, but {target} has no "
                                           f"document emitter here; this module projects "
                                           f"{sorted(_DOCUMENT_ROUTES)} documents only",
               f"a projector for {target} interface documents")
    emitter, validator, extractor = route
    return {"schema": "zarc.oaif6-document-binding/1", "key": key, "row": row,
            "authority_source": authority_source, "emitter": emitter, "validator": validator,
            "extractor": extractor, "version": row["edition"], "member": row["member"],
            "unit": row["unit"], "datatype": row["datatype"], "scope": SCOPE_TOKEN,
            "acceptance": NOT_RUN_TOKEN, "delivery": NOT_RUN_TOKEN}


def extract_tuple(node: dict[str, Any], selector: str, document: dict[str, Any]) -> dict[str, Any]:
    """Pull one tuple out of a parsed document, cross-checking the extensions against the mirror.

    Where a description pair and its extension disagree, the disagreement is the refusal: choosing one
    silently would let a half-corrupted document read as clean. `document` is kept in the signature
    because a caller may point this at a node reached through a `$ref`.
    """
    del document
    fields = {field: node.get(EXTENSION_PREFIX + field) for field in ROUND_TRIP_FIELDS}
    if fields["selector"] in (None, ""):
        fields["selector"] = selector
    mirror = parse_description(node.get("description"))
    for field in DESCRIPTION_FIELDS:
        value = fields.get(field)
        if field in mirror and value not in (None, "") and mirror[field] != str(value):
            raise ProjectionRefusal("TUPLE_DISAGREEMENT", f"{selector}: extension {field} {value!r} "
                                    f"disagrees with the description mirror {mirror[field]!r}; the "
                                    "document states the tuple two ways and they differ",
                                    "a document whose two copies of the tuple agree")
    for field in MANDATORY_TUPLE_FIELDS:
        if fields.get(field) in (None, ""):
            raise ProjectionRefusal("TUPLE_INCOMPLETE", f"{selector}: the document carries no "
                                    f"{EXTENSION_PREFIX}{field}, so the tuple cannot be re-extracted",
                                    "a projection that preserved the tuple it claims to preserve")
    quality = fields.get("quality")
    if quality != QUALITY_TOKEN:
        raise ProjectionRefusal("QUALITY_TOKEN_UNEXPECTED", f"{selector}: quality marker {quality!r} is "
                                    f"not {QUALITY_TOKEN!r}; a metadata projection states that it observed"
                                    " nothing", "a document whose quality marker is this module's own")
    return {"selector": fields["selector"], "member": fields["member"],
            "datatype": fields["datatype"], "unit": fields["unit"], "edition": fields["edition"],
            "direction": fields["direction"], "meaning": fields["meaning"], "quality": quality,
            "ledger_row": node.get(EXTENSION_PREFIX + "ledger-row"),
            "target": node.get(EXTENSION_PREFIX + "target")}


def assert_preserved(source: dict[str, Any], extracted: dict[str, Any], *, where: str) -> None:
    """The projection's own no-mandatory-loss law, applied after the round trip.

    :func:`ledger.assert_no_mandatory_loss` keeps a row's mandatory set and its loss set from overlapping.
    This is the other half of the same rule: everything the emitted document claims to carry must still be
    there when the document is read back, field for field, and meaning, unit and type must survive. A
    silently dropped unit is exactly the failure README.md:19 exists to prevent.
    """
    ledger.assert_no_mandatory_loss({"mandatory": source.get("mandatory"),
                                     "loss": source.get("loss")}, where)
    for field in MANDATORY_TUPLE_FIELDS:
        if source.get(field) != extracted.get(field):
            raise ProjectionRefusal("PRESERVATION_LOST", f"{where}: {field} went in as "
                                    f"{source.get(field)!r} and came back as {extracted.get(field)!r}; "
                                    "the projection did not preserve the tuple it projected",
                                    "a projector that carries that field through the document")
    for field in ("meaning", "quality", "ledger_row_id"):
        wanted = source.get(field)
        got = extracted.get(field if field != "ledger_row_id" else "ledger_row")
        if wanted is not None and got != wanted:
            raise ProjectionRefusal("PRESERVATION_LOST", f"{where}: {field} is {got!r} after the round "
                                    f"trip, expected {wanted!r}", "the meaning and quality the row "
                                    "declared and the ledger row the document claims to come from")
    if extracted.get("quality") == "valid":
        raise ProjectionRefusal("QUALITY_PROMOTION_REFUSED", f"{where}: a projected document reports "
                                    "quality 'valid'; no observation was made, and LANGUAGE.md:30 forbids "
                                    "creating one by relabelling",
                                    "an actual valid reading, which a document cannot supply")


def round_trip(target: str, edition: str, selector: str, *, direction: str = "out",
               record: dict[str, Any] | None = None) -> dict[str, Any]:
    """Project, encode, re-parse, re-extract and compare, with the verdict in the returned record.

    `tuple_matches` is computed against the resolved Edition 6 tuple, not against a copy of this module's
    own output, so a projection that is merely self-consistent still fails here.

    Which validator reads the document back and which extractor re-yields the tuple come from
    :func:`document_binding`, i.e. from the target the register names for the tuple, not from a comparison
    this function makes against its own arguments.

    `TUPLE_UNREADABLE` is an internal invariant of this function, not an input-reachable refusal, and
    wave C re-confirmed that from the code: `project_document` hands the builder exactly one tuple, the
    builders write one operation per tuple and refuse before returning a document with an empty
    `paths`/`operations` member, and the JSON encode/decode pair preserves the count -- so no corpus
    row can leave `len(extracted) != 1`. The guard stays as the arithmetic backstop for a future emitter
    that loses the one-operation-per-tuple property: wave B falsifies it by injecting a two-path and an
    empty-path document at this module's own seam (the two `test_round_trip_refuses_a_document_that_yields_*`
    pins), and both go red if the check is deleted.
    """
    source = resolve_tuple(target, edition, selector, direction=direction, record=record)
    binding = document_binding(target, edition, selector)
    document = project_document(target, edition, selector, direction=direction, record=record,
                                title=None)
    raw = encode_json(document)
    parsed = decode_document(raw)
    findings = binding["validator"](parsed)
    extracted = binding["extractor"](parsed)
    if len(extracted) != 1:
        raise ProjectionRefusal("TUPLE_UNREADABLE", f"{target} {edition} {selector}: the document yields "
                                    f"{len(extracted)} tuples, expected exactly 1",
                                    "a document with one projected operation per tuple")
    assert_preserved(source, extracted[0], where=f"{target} {edition} {selector}")
    return {"schema": "zarc.oaif6-document-round-trip/1", "target": target, "edition": edition,
            "selector": selector, "source": source, "document_sha256": hashlib.sha256(raw).hexdigest(),
            "document_bytes": len(raw), "extracted": extracted[0], "findings": findings,
            "structural_findings": len(findings),
            "tuple_matches": all(source[field] == extracted[0][field]
                                 for field in MANDATORY_TUPLE_FIELDS),
            "scope": SCOPE_TOKEN, "tier": "METADATA_PROJECTION",
            "validator_executed": "NONE_NO_THIRD_PARTY_VALIDATOR_RAN",
            "acceptance": NOT_RUN_TOKEN, "delivery": NOT_RUN_TOKEN}


def admission_state(target: str, edition: str, selector: str, *,
                    direction: str = "out") -> dict[str, Any]:
    """What the ledger itself says about admitting this projection, measured rather than asserted.

    :func:`ledger.require_admitted` grades from the committed register. Corrected 2026-12-30
    (interoperability wave E integration): when this function was written its two document rows said
    `DECLARATION` with a `binding_surface` of `ABSENT`, so the honest answer was a refusal, and
    interoperability wave D earned `E6I-S-OPENAPI-FWD` and `E6I-S-ASYNCAPI-FWD` at
    `METADATA_PROJECTION` with `REAL_IMPLEMENTATION` surfaces. The function is unchanged by that: it
    reports whichever state the register holds, including the winning row's tier and surface when the
    tuple is admitted, and it never manufactures either.
    """
    try:
        row = ledger.require_admitted(target, edition, selector, direction)
    except ledger.InteropRefusal as error:
        return {"schema": "zarc.oaif6-document-admission-state/1", "admitted": False,
                "reason": error.reason, "detail": str(error), "document_emitted_by_this_module": True,
                "acceptance": NOT_RUN_TOKEN}
    return {"schema": "zarc.oaif6-document-admission-state/1", "admitted": True,
            "evidence_tier": row["evidence_tier"], "binding_surface": row["binding_surface"],
            "document_emitted_by_this_module": True, "acceptance": NOT_RUN_TOKEN}


__all__ = ["ProjectionRefusal", "openapi_document", "asyncapi_document", "project_document",
           "document_binding", "validate_openapi", "validate_asyncapi", "tuples_from_openapi", "tuples_from_asyncapi",
           "extract_tuple", "assert_preserved", "round_trip", "admission_state",
           "resolve_tuple", "canonical_type", "json_schema_for", "encode_json", "decode_document",
           "channel_key", "parse_description", "pointer_node", "is_pointer_resolvable", "iter_refs",
           "extension_members", "provenance_block", "source_revision", "schema_name", "operation_id",
           "yaml_support", "SCOPE_TOKEN", "QUALITY_TOKEN", "NOT_RUN_TOKEN", "OPENAPI_VERSION",
           "ASYNCAPI_VERSION", "OPENAPI_TARGET", "ASYNCAPI_TARGET", "EXTENSION_PREFIX"]
