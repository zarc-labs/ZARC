# SPDX-License-Identifier: Apache-2.0
"""Compose the one automotive stack this repository carries into a single reviewable result.

`automotive_binding`, `zonal_placement` and `sdv_classes` each enforce their own clause, and each was
reachable only from its own test module. Three correct libraries that nothing joins is not a working
stack: the reader still has to believe that the frame belongs to the architecture and that the
architecture's contract pin is the one the projection graded. This module makes those joins
executable and refuses where a join is not supported by the pinned bytes.

What is derived rather than declared, and why that matters here:

* the **contract identity** a frame carries comes from the pinned instance document's own `id` and
  `version`, so a segment cannot cite a contract that the release does not publish;
* the **member** a link projects must exist in that document, and its kind must be one the projection
  row's declared `source` can describe -- `bounded sample` for CAN FD, `property` for LIN;
* the **bit width** must equal the width the member's declared OAIF integer type names, so a 16-bit
  signal cannot be packed for a `uint32` member;
* the **value** must sit inside the range the document itself declares, and a signed member whose
  range dips below zero is refused rather than wrapped, because `pack` places unsigned bits;
* the **profile** the projection is admitted under must be one the pinned row lists as applicable,
  read from `bindings/projections.json`, and the **catalog row** for the target is carried verbatim
  from `bindings/catalog.json` -- including its absence, which is measured, not assumed;
* every link's **component** must be one the zonal placement actually placed, so a bus plan cannot
  describe an ECU the architecture refused.

The verdict fields are capped on purpose. A packed frame that decodes back through ZARC's own CAN FD
decoder is arithmetic plus a decoder leg, not a qualified projection: `projection_qualified` stays
`NOT_QUALIFIED`, `consumer_cutover` stays `NOT_AUTHORIZED`, and `acceptance` stays `NOT RUN` for every
segment, because no bus was opened, no peer fixture ran and the upstream authorization block grants
none of that. `tests/platform/test_automotive_stack.py` keeps each of those caps pinned.
"""
from __future__ import annotations

import json
import re
from typing import Any

from engineering.integration.oaif.conformance import (
    CorpusError, authority, read_source, source_text)
from engineering.output_policy import require
from engineering.platform import automotive_binding as BUS
from engineering.platform import zonal_placement as ZONE
from engineering.platform import sdv_classes as SDV

SCHEMA = "zarc.automotive-stack/1"
REPORT = "zarc.automotive-stack-review/1"
STACK_FIELDS = {"schema", "stack_id", "deployment", "segments", "requirement_ids"}
SEGMENT_FIELDS = {"segment_id", "target", "pin", "frame_id", "payload_bytes", "links"}
LINK_FIELDS = {"signal", "component", "start_bit", "bit_width", "value"}

#: Which OAIF member kinds the pinned row's own `source` selector can describe. This mapping is
#: ZARC's, not the contract's, and the report says so per segment: a `bounded sample` is a value read
#: from a bounded domain (a `stream` or a `property`), while a LIN `property` is exactly that kind. An
#: `operation` or an `action` member declares no type or range to place, so it is refused outright.
SOURCE_KINDS = {"CAN FD": ("stream", "property"), "LIN": ("property",)}
INTEGER_TYPE = re.compile(r"^(?P<sign>uint|int)(?P<bits>8|16|32|64)$")

#: The binding-catalog identifiers that describe each target's transport, when the pinned catalog
#: carries one. Absence is a measured state, recorded per segment as `ABSENT`.
CATALOG_IDS = {"CAN FD": "CAN-CLASSIC", "LIN": "LIN-SCHEDULE"}
CATALOG_FORMAT = "oaif.binding-catalog/4.0.0"

#: The clauses this composition exists to join, in the order a reader meets them.
CLAUSES = ("OAIF2-025", "OAIF2-069", "OAIF2-085", "OAIF2-086", "OAIF2-087", "OAIF2-088")


def catalog_rows() -> dict[str, dict[str, Any]]:
    """The pinned binding-catalog rows, keyed by catalog `id`, without re-typing any of them."""
    document = json.loads(source_text("bindings/catalog.json"))
    if document.get("format") != CATALOG_FORMAT:
        raise CorpusError(f"bindings/catalog.json: expected format {CATALOG_FORMAT!r}, the format "
                          f"this release publishes, got {document.get('format')!r}")
    return {row["id"]: row for row in document["entries"]}


def contract_document(pin: str) -> dict[str, Any]:
    """One pinned instance document, read through the same restricted reader the placement uses."""
    paths = authority()["executed_paths"]
    require(pin in paths, f"segments[].pin={pin!r}",
            "no such path is part of the pinned release this build holds",
            expected="a path named by authority()['executed_paths']", rule=SCHEMA)
    readers = {"yaml": "restricted-yaml", "yml": "restricted-yaml", "json": "strict-json"}
    suffix = pin.rpartition(".")[2].lower()
    require(suffix in readers, f"segments[].pin={pin!r}",
            "names a document this release's read dialects do not cover",
            expected=f"a path ending in {'/'.join(sorted(readers))}", rule=SCHEMA)
    document = read_source(source_text(pin), readers[suffix])
    if not isinstance(document, dict) or not isinstance(document.get("members"), dict):
        raise CorpusError(f"{pin}: expected a contract instance declaring `members`, got a document "
                          f"whose top-level keys are {sorted(document) if isinstance(document, dict) else type(document).__name__}")
    if document.get("format") != authority()["format"]:
        raise CorpusError(f"{pin}: expected format {authority()['format']!r} to match the pinned "
                          f"release, got {document.get('format')!r}")
    return document


def _integer_width(type_name: Any) -> dict[str, Any]:
    """The width and signedness an OAIF fixed-width integer type declares, or an empty result."""
    match = INTEGER_TYPE.match(type_name) if isinstance(type_name, str) else None
    if match is None:
        return {"declared": False}
    return {"declared": True, "bits": int(match.group("bits")),
            "signed": match.group("sign") == "int"}


def _range_endpoints(member: dict[str, Any]) -> tuple[int, int] | None:
    """The inclusive integer range a member declares, when both endpoints are exact integers."""
    raw = member.get("range")
    if not isinstance(raw, list) or len(raw) != 2:
        return None
    try:
        return (int(str(raw[0])), int(str(raw[1])))
    except ValueError:
        return None


def _member_leg(pin: str, document: dict[str, Any], link: dict[str, Any], target: str,
               row: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Grade one link against the contract document that is supposed to produce it."""
    signal = str(link["signal"])
    where = f"{pin}.members.{signal}"
    bad: list[str] = []
    member = (document.get("members") or {}).get(signal)
    if not isinstance(member, dict):
        declared = sorted(document.get("members") or {})
        return ({"signal": signal, "leg_clean": False},
                bad + [f"{where}: the pinned contract declares no such member; expected one of "
                       f"{declared} [{SCHEMA}]"])
    kind = member.get("kind")
    admitted = SOURCE_KINDS[target]
    if kind not in admitted:
        bad.append(f"{where}.kind: {kind!r} is not a source the {target} row projects; expected one "
                   f"of {list(admitted)}, because the row declares source "
                   f"{row['source']!r} [{SCHEMA}]")
    width = _integer_width(member.get("type"))
    if not width["declared"]:
        bad.append(f"{where}.type: {member.get('type')!r} names no fixed-width OAIF integer type, so "
                   f"no bit width is derivable; expected one of uint8/uint16/uint32/uint64 or "
                   f"int8/int16/int32/int64 [{SCHEMA}]")
    elif int(link["bit_width"]) != width["bits"]:
        bad.append(f"{where}: the link allocates {link['bit_width']!r} bits but the contract declares "
                   f"{member['type']!r} at {width['bits']} bits [{SCHEMA}]")
    declared = _range_endpoints(member)
    bounds: dict[str, Any] = {"declared": declared is not None}
    if declared is not None:
        low, high = declared
        bounds.update({"low": low, "high": high, "unit": member.get("unit")})
        unit = f" {member['unit']}" if member.get("unit") else ""
        if not low <= int(link["value"]) <= high:
            bad.append(f"{where}.value: {link['value']!r} is outside the range the contract declares "
                       f"({low}..{high}{unit}) [{SCHEMA}]")
        if width.get("signed") and low < 0:
            bad.append(f"{where}: {member['type']!r} declares a range down to {low}, and the frame "
                       f"places unsigned bits, so the negative half is not representable on this "
                       f"projection [{SCHEMA}]")
    return ({"signal": signal, "kind": kind, "type": member.get("type"), "unit": member.get("unit"),
             "access": member.get("access"), "width_from_type": (width["bits"] if width["declared"]
                                                                 else None),
             "signed": width.get("signed"), "declared_range": bounds,
             "contract_identity": f"{document.get('id')}@{document.get('version')}",
             "leg_clean": not bad}, bad)


def _placement_leg(deployment: dict[str, Any]) -> dict[str, Any]:
    """The zonal placement this stack sits on, kept whole so its refusals cannot be lost."""
    placement = ZONE.review(deployment)
    return {"refusals": list(placement["refusals"]),
            "placements": list(placement["placements"]),
            "external_dependencies": list(placement["external_dependencies"]),
            "register_defects": list(placement["register_defects"]),
            "coverage": dict(placement["coverage"])}


def _zone_path(placements: list[dict[str, Any]], name: str) -> list[str]:
    """The containment chain of a placed component, innermost first, as the placement states it."""
    inside = {row["component"]: row["inside"] for row in placements}
    path: list[str] = []
    cursor: str | None = name
    while cursor is not None and cursor not in path:
        path.append(cursor)
        cursor = inside.get(cursor)
    return path


def _segment(deployment_place: dict[str, Any], segment: dict[str, Any],
            catalog: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Admit, allocate, pack and decode one bus segment, or report why it is refused."""
    target = str(segment["target"])
    row = BUS.row_for(target)
    document = contract_document(str(segment["pin"]))
    refusals: list[str] = []
    links = segment["links"]
    if not links:
        refusals.append(f"{segment['segment_id']}: a segment with no links projects nothing")
    profiles = set(document.get("profiles") or ())
    applicable = set(row["applicable_profiles"])
    used = sorted(profiles & applicable)
    if not used:
        refusals.append(
            f"{segment['segment_id']}: the {target} row applies to profiles {sorted(applicable)} but "
            f"the pinned contract {segment['pin']} declares {sorted(profiles)}, so this release "
            f"publishes no admission for this segment [{SCHEMA}]")

    placed = {row_["component"]: row_ for row_ in deployment_place["placements"]}
    members, contract_legs = [], []
    for link in links:
        leg, leg_bad = _member_leg(str(segment["pin"]), document, link, target, row)
        refusals.extend(leg_bad)
        contract_legs.append(leg)
        component = str(link["component"])
        if component not in placed:
            refusals.append(f"{segment['segment_id']}.{link['signal']}: component {component!r} is "
                            f"not placed by the zonal review, so the frame would belong to an ECU the "
                            f"architecture refused [{SCHEMA}]")
            continue
        leg["component"] = component
        leg["zone_path"] = _zone_path(deployment_place["placements"], component)
        leg["class"] = placed[component]["class"]
        members.append({"name": str(link["signal"]), "start_bit": int(link["start_bit"]),
                        "bit_width": int(link["bit_width"]), "value": int(link["value"])})

    metadata = {"target_edition": row["edition"], "source_selector": row["source"],
                "contract_identity": f"{document.get('id')}@{document.get('version')}",
                "frame_id": int(segment["frame_id"]), "payload_bytes": int(segment["payload_bytes"])}
    first = links[0] if links else {}
    if target == "CAN FD":
        metadata.update({"start_bit": int(first.get("start_bit", 0)),
                         "bit_width": int(first.get("bit_width", 1)),
                         "byte_order": BUS.bit_order(target, {}), "overlap": False})
    else:
        metadata.update({"publisher_count": 1,
                         "signal_offset": int(first.get("start_bit", 0)),
                         "signal_width": int(first.get("bit_width", 1))})

    projection = BUS.compose(target, metadata, members) if members else None
    frame_id = int(segment["frame_id"])
    catalog_id = CATALOG_IDS[target]
    catalog_row = catalog.get(catalog_id)
    if catalog_row is None:
        refusals.append(f"{segment['segment_id']}: the pinned binding catalog ({CATALOG_FORMAT}) "
                        f"carries no row named {catalog_id!r}, so no upstream binding slice is "
                        f"recorded for {target}; the projection row still applies "
                        f"[{SCHEMA}]")
    return {
        "segment_id": segment["segment_id"],
        "target": target,
        "pin": segment["pin"],
        "contract": {"identity": metadata["contract_identity"], "format": document.get("format"),
                     "profiles": sorted(profiles), "applicable_profiles": sorted(applicable),
                     "admitted_under": used, "timing_class": (
                         ((document.get("facets") or {}).get("timing") or {}).get("class"))},
        "projection_row": {"edition": row["edition"], "source": row["source"],
                           "projection": row["projection"], "refuse": row["refuse"],
                           "classification": row["classification"], "loss": row["loss"],
                           "fidelity_basis": row["fidelity_basis"],
                           "semantic_obligations": list(row["semantic_obligations"]),
                           "conformance_cases": list(row["conformance_cases"])},
        "binding_catalog": (None if catalog_row is None else
                            {"id": catalog_row["id"], "layer": catalog_row["layer"],
                             "state": catalog_row["state"],
                             "evidence_basis": catalog_row["evidence_basis"],
                             "profile": catalog_row.get("profile"),
                             "scope": catalog_row.get("scope")}),
        "frame_id": frame_id,
        "frame_id_form": "extended" if frame_id > 0x7FF else "standard",
        "allocation": metadata,
        "members": contract_legs,
        "wire": (None if projection is None else
                 {"payload_hex": projection["payload_hex"], "octets": projection["octets"],
                  "byte_order": projection["byte_order"],
                  "bit_numbering": projection["bit_numbering"],
                  "fields": projection["members"],
                  "cell_occupancy": {str(byte): [field["name"] for field in projection["members"]
                                                 if byte in field.get("bytes", [])]
                                     for byte in sorted({byte for field in projection["members"]
                                                         for byte in field.get("bytes", [])})},
                  "round_trip": projection["round_trip"],
                  "computed_while_refused": bool(refusals or projection["refusals"])}),
        "projection_refusals": list(projection["refusals"]) if projection else [],
        "refusals": refusals,
        "admitted": not refusals and not (projection and projection["refusals"]),
    }


def clause_posture() -> dict[str, str]:
    """Each clause's enforcement mode, read from the pinned enforcement record, never restated."""
    modes = json.loads(source_text("governance/enforcement.json"))
    missing = [clause for clause in CLAUSES if clause not in modes]
    require(not missing, "governance/enforcement.json",
            f"the pinned record names none of {missing}",
            expected=f"a mode for every clause in {list(CLAUSES)}", rule=SCHEMA)
    return {clause: modes[clause] for clause in CLAUSES}


def review(declaration: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the whole stack: contract, binding, projection law, placement, allocation, wire."""
    declaration = REFERENCE_STACK if declaration is None else declaration
    if not isinstance(declaration, dict) or set(declaration) != STACK_FIELDS:
        raise CorpusError(f"{SCHEMA}: a stack declaration must declare exactly "
                          f"{sorted(STACK_FIELDS)}, got {sorted(declaration) if isinstance(declaration, dict) else type(declaration).__name__}")
    if declaration["schema"] != SCHEMA:
        raise CorpusError(f"{SCHEMA}: unsupported declaration schema {declaration['schema']!r}")
    for segment in declaration["segments"]:
        if not isinstance(segment, dict) or set(segment) != SEGMENT_FIELDS:
            raise CorpusError(f"{SCHEMA}: a segment must declare exactly {sorted(SEGMENT_FIELDS)}, "
                              f"got {sorted(segment) if isinstance(segment, dict) else type(segment).__name__}")
        for link in segment["links"]:
            if not isinstance(link, dict) or set(link) != LINK_FIELDS:
                raise CorpusError(f"{SCHEMA}: a link must declare exactly {sorted(LINK_FIELDS)}, "
                                  f"got {sorted(link) if isinstance(link, dict) else type(link).__name__}")
    ids = [str(name) for name in declaration["requirement_ids"]]
    require(len(ids) == len(set(ids)), "requirement_ids",
            "the declaration cites a requirement twice",
            expected="distinct requirement identifiers", rule=SCHEMA)

    catalog = catalog_rows()
    placement = _placement_leg(declaration["deployment"])
    placed_names = {row["component"] for row in placement["placements"]}
    segments = [_segment(placement, segment, catalog) for segment in declaration["segments"]]
    replay = {target: BUS.replay(target) for target in BUS.TARGETS}
    refused = []
    for row in segments:
        root = str(row["segment_id"])
        for line in row["refusals"] + row["projection_refusals"]:
            # Each site roots its own text, so the aggregate prefixes only what arrives without this
            # segment's root: a refusal should name its location once, not twice.
            refused.append(line if line.startswith(root) else f"{root}: {line}")
    admitted = [segment for segment in segments if segment["admitted"]]
    return {
        "schema": REPORT,
        "stack_id": declaration["stack_id"],
        "contract": {"release": authority()["release"], "format": authority()["format"],
                     "profile": f"{authority()['profile']}/{authority()['profile_version']}",
                     "source_repository": authority()["source_repository"],
                     "source_commit": authority()["source_commit"],
                     "source_tree": authority()["source_tree"],
                     "pinned_paths": len(authority()["executed_paths"])},
        "architecture": {"classes": len(SDV.by_id()), "substrates": list(SDV.SUBSTRATES),
                         **placement},
        "segments": segments,
        "clause_modes": clause_posture(),
        "upstream_case_replay": {target: {"agreements": len(result["agreements"]),
                                          "disagreements": list(result["disagreements"])}
                                 for target, result in replay.items()},
        "requirement_ids": ids,
        "cell_occupancy": {segment["segment_id"]: segment["wire"]["cell_occupancy"]
                           for segment in segments if segment["wire"]},
        "totals": {"segments": len(segments), "admitted": len(admitted),
                   "refused": len(segments) - len(admitted),
                   "frames": sum(1 for segment in admitted if segment["wire"]),
                   "octets": sum(segment["wire"]["octets"] for segment in admitted
                                 if segment["wire"]),
                   "placed_components": len(placed_names),
                   "external_dependencies": len(placement["external_dependencies"])},
        "refusals": refused,
        "limits": {
            "source_kind_mapping": ("ZARC-authored: the row's declared source is mapped to an OAIF "
                                    "member kind here; the contract states no such mapping."),
            "catalog_slice": ("The CAN-CLASSIC catalog row describes a four-byte unsigned "
                              "little-endian payload slice; the admitted segments here project a "
                              "16-bit member into an eight-byte CAN FD frame. The two upstream "
                              "artifacts describe different slices and are reported apart."),
            "no_bus": "No controller was opened, no frame was transmitted, no peer fixture ran and no "
                      "timing was measured on hardware.",
            "no_scheduling": "The LIN row declares its loss as `Scheduling is external`; this module "
                             "models no schedule, and a refused LIN segment stays refused.",
        },
        "coverage": {"claim": "DECLARED_ONLY", "supported": False, "exercised": False,
                     "wire_verified_offline": bool(admitted),
                     "limit": ("A composed offline review of one declared automotive stack. It "
                               "describes an architecture and a frame, and proves the arithmetic "
                               "survives ZARC's own decoder leg; it reports no platform as supported "
                               "or exercised.")},
        "stack_qualified": "NOT_QUALIFIED",
        "projection_qualified": "NOT_QUALIFIED",
        "consumer_cutover": "NOT_AUTHORIZED",
        "acceptance": "NOT RUN",
        "granting": [],
    }


def _component(name: str, cls: str, substrate: str, inside: str | None, profiles: tuple[str, ...],
               pin: str, *, claim: str | None = None, reservation: str = "",
               dependencies: tuple[tuple[str, str], ...] = ()) -> dict[str, Any]:
    """One component of the reference declaration, in the field order the reviewer requires."""
    return {"name": name, "class": cls, "substrate": substrate, "inside": inside,
            "profiles": list(profiles), "pin": pin, "claimed_timing_class": claim,
            "reservation": reservation,
            "dependencies": [{"to": to, "scope": scope} for to, scope in dependencies]}


#: ZARC's own reference declaration: two zonal controllers on CAN FD carrying the pinned bench
#: wheel-speed contract, plus a LIN segment that is declared so its refusal is measured rather than
#: assumed. Every pin names a path the release publishes and every signal names a member it declares.
REFERENCE_STACK: dict[str, Any] = {
    "schema": SCHEMA,
    "stack_id": "zarc-sdv-canfd-lin-01",
    "deployment": {
        "schema": ZONE.SCHEMA,
        "deployment_id": "zarc-sdv-canfd-lin-01",
        "vehicle_connected": True,
        "operator_scope": "vehicle",
        "components": [
            _component("zc_front", "zone_controller", "soc", None,
                       ("embedded", "realtime"), "examples/embedded_speed.yaml", claim="hard",
                       reservation="fixed-cycle master outside zone load",
                       dependencies=(("wheel_speed_front", "vehicle"), ("fleet_telemetry", "cloud"))),
            _component("zc_rear", "zone_controller", "mcu", None,
                       ("embedded", "realtime"), "examples/embedded_speed.yaml", claim="hard",
                       reservation="fixed-cycle master outside zone load",
                       dependencies=(("wheel_speed_rear", "vehicle"),)),
            _component("legacy_bus_front", "legacy_bus_node", "mcu", "zc_front",
                       ("embedded",), "examples/embedded_speed.yaml", claim="hard",
                       reservation="fixed-cycle master outside zone load",
                       dependencies=(("wheel_speed_front", "vehicle"),)),
            _component("legacy_bus_rear", "legacy_bus_node", "mcu", "zc_rear",
                       ("embedded",), "examples/embedded_speed.yaml", claim="hard",
                       reservation="fixed-cycle master outside zone load",
                       dependencies=(("wheel_speed_rear", "vehicle"),)),
            _component("compute", "heterogeneous_compute", "heterogeneous_soc", None,
                       ("safety", "accelerated"), "examples/safety_observation.yaml",
                       claim="hard",
                       dependencies=(("zc_front", "vehicle"), ("zc_rear", "vehicle"))),
            _component("state_arbiter", "vehicle_state_arbiter", "mcu", "zc_front",
                       ("stateful", "safety"), "examples/safety_observation.yaml", claim="hard",
                       dependencies=(("compute", "vehicle"),)),
            _component("fleet_telemetry", "telemetry_exporter", "soc", None,
                       ("distributed", "asynchronous"), "examples/fleet_events.yaml",
                       dependencies=(("org.example.fleet_gateway", "cloud"),)),
        ],
    },
    "segments": [
        {"segment_id": "canfd-front-wheel-speed", "target": "CAN FD",
         "pin": "examples/embedded_speed.yaml", "frame_id": 0x310, "payload_bytes": 8,
         "links": [{"signal": "speed", "component": "legacy_bus_front", "start_bit": 0,
                    "bit_width": 16, "value": 87}]},
        {"segment_id": "canfd-rear-wheel-speed", "target": "CAN FD",
         "pin": "examples/embedded_speed.yaml", "frame_id": 0x311, "payload_bytes": 8,
         "links": [{"signal": "speed", "component": "legacy_bus_rear", "start_bit": 0,
                    "bit_width": 16, "value": 84}]},
        {"segment_id": "lin-cabin-temperature", "target": "LIN",
         "pin": "examples/temperature.yaml", "frame_id": 0x05, "payload_bytes": 4,
         "links": [{"signal": "temperature", "component": "legacy_bus_front", "start_bit": 0,
                    "bit_width": 16, "value": 21}]},
    ],
    "requirement_ids": ["ZARC-SYS-014", "ZARC-ADOPT-011", "ZARC-ADOPT-012", "ZARC-NET-004",
                        "ZARC-NET-007", "ZARC-INT-003", "ZARC-ENG-038", "ZARC-VER-023"],
}


def render(report: dict[str, Any]) -> str:
    """A human-readable reading of the report, with every cap and refusal in order."""
    lines = [f"automotive stack {report['stack_id']}",
             f"contract {report['contract']['release']} / {report['contract']['format']} "
             f"at {report['contract']['source_commit'][:9]} "
             f"(tree {report['contract']['source_tree'][:9]}), "
             f"{report['contract']['pinned_paths']} pinned paths",
             f"architecture: {report['architecture']['classes']} classes over "
             f"{len(report['architecture']['placements'])} placed components, "
             f"{report['totals']['external_dependencies']} external dependency row(s), "
             f"coverage {report['architecture']['coverage']['claim']}"]
    for segment in report["segments"]:
        state = "ADMITTED" if segment["admitted"] else "REFUSED"
        wire = segment["wire"]
        lines.append(f"  {state} {segment['segment_id']} [{segment['target']}] "
                     f"id=0x{segment['frame_id']:X} ({segment['frame_id_form']}) "
                     + (f"payload={wire['octets']}B {wire['payload_hex']}" if wire else "no frame"))
        for line in segment["refusals"] + segment["projection_refusals"]:
            lines.append(f"      refuse: {line}")
        trip = (wire or {}).get("round_trip")
        if trip:
            lines.append(f"      abi: {trip['raw_octets']} octets as {trip['abi_struct']}, decoded "
                         f"id=0x{trip['identifier']:X} ({trip['identifier_form']}), kind "
                         f"{trip['kind']}, length {trip['length']}/{trip['dlc']}, matches packed "
                         f"bytes: {trip['length_matches_octets']}")
    for clause, mode in report["clause_modes"].items():
        lines.append(f"  clause {clause}: enforcement mode in the pinned record is {mode}")
    for target, result in report["upstream_case_replay"].items():
        lines.append(f"  replay {target}: {result['agreements']} published case(s) reproduced, "
                     f"{len(result['disagreements'])} disagreement(s)")
    lines.append(f"requirements cited: {len(report['requirement_ids'])}")
    lines.append(f"verdict: {report['stack_qualified']}, cutover "
                 f"{report['consumer_cutover']}, acceptance {report['acceptance']}")
    lines.append(f"limit: {report['coverage']['limit']}")
    return "\n".join(lines)


__all__ = ["CATALOG_IDS", "CLAUSES", "LINK_FIELDS", "REFERENCE_STACK", "REPORT", "SCHEMA",
           "SEGMENT_FIELDS", "STACK_FIELDS", "catalog_rows", "clause_posture",
           "contract_document", "render", "review"]
