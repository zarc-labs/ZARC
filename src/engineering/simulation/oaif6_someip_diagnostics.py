# SPDX-License-Identifier: Apache-2.0
"""Selected ZARC OAIF 6 diagnostic operation over local SOME/IP UDP.

Explicit ZARC payload profile, not a normative OAIF composite layout or full
AUTOSAR serialization/SD implementation. The provider is caller-supplied;
no vehicle diagnosis, network authority, deadline or independent peer claim.
"""
from __future__ import annotations

import hashlib
import re
import socket
from struct import Struct

from .service_someip import packet, parse, MAX_PACKET

SERVICE, METHOD, MAJOR = 0x1234, 0x0001, 1
REQUEST, RESPONSE, ERROR = 0x00, 0x80, 0x81
REQ = Struct("<B")
REPLY = Struct("<BBH")
ERR = Struct("<H")
PIN = re.compile(r"sha256:[0-9a-f]{64}")
ZONES = {"central": 0, "frontLeft": 1, "frontRight": 2, "rearLeft": 3, "rearRight": 4, "cabin": 5}
HEALTH = {"ready": 0, "degraded": 1, "unavailable": 2}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def uint(value, limit):
    return type(value) is int and 0 <= value <= limit


def mapping(bundle, expected_bundle_sha256, acknowledged_losses):
    require(type(expected_bundle_sha256) is str and PIN.fullmatch(expected_bundle_sha256)
            and bundle.bundle_digest == expected_bundle_sha256, f"expected_bundle_sha256 {expected_bundle_sha256!r} vs bundle.digest {bundle.bundle_digest}: bundle identity mismatch; expected a 64-hex pin equal to the admitted bundle digest")
    row = bundle.mapping("SOME/IP", "AUTOSAR R23-11", "1234:0001")
    member = bundle.member(row["member"])
    require(row["member"] == "requestDiagnostics" and row["datatype"] == member["type"] == "@DiagnosticReply"
            and member["kind"] == "operation" and member["access"] == "invoke"
            and row["unit"] == member["unit"] == "1"
            and row["meaning"] == member["meaning"] == "virtual-diagnostic-read-result",
            f"service row 1234:0001 member {row['member']!r} datatype {row['datatype']!r} vs member.type {member.get('type')!r}: unsupported operation mapping; expected requestDiagnostics of @DiagnosticReply, an invoke operation with unit 1 and the virtual-diagnostic meaning")
    require(acknowledged_losses == row["loss"] == ["deadline"] and "deadline" not in row["mandatory"]
            and set(row["mandatory"]) <= {"meaning", "unit"}, "explicit deadline loss required")
    require(member["wire"] == {"order": "little", "alignment": 4, "maxBytes": 16},
            "unsupported diagnostic result wire profile")
    call = member["call"]
    require(call["mode"] == "sync"
            and call["inputs"] == [{"name": "zone", "type": "@Zone", "optional": False}]
            and call["errors"] == [{"name": "code", "type": "uint16", "optional": False}],
            f"member {member['name']} call.mode/call.inputs/call.errors: unsupported diagnostic signature; expected sync mode, one @Zone input named zone and one uint16 error named code")
    types = {x["name"]: x for x in bundle.contract().get("types", [])}
    for name, symbols in (("Zone", ZONES), ("Health", HEALTH)):
        definition = types.get(name, {})
        require(definition.get("kind") == "enum" and definition.get("bits") == 8
                and {x["name"]: x["value"] for x in definition.get("symbols", [])} == symbols,
                f"contract.types[{name}].kind/bits/symbols: unsupported diagnostic enum; expected an 8-bit enum carrying exactly the {name} symbols this profile pins")
    require(types.get("DiagnosticReply", {}).get("kind") == "record"
            and types["DiagnosticReply"].get("fields") == [
                {"name": "zone", "type": "@Zone", "optional": False},
                {"name": "state", "type": "@Health", "optional": False},
                {"name": "code", "type": "uint16", "optional": False}],
            "unsupported diagnostic record profile")
    return member["name"]


def request_packet(zone, client, session):
    require(uint(zone, 5) and uint(client, 65535) and client > 0
            and uint(session, 65535) and session > 0, f"request.zone {zone!r} client {client!r} session {session!r}: invalid diagnostic request; expected zone 0..5 and client and session ints in 1..65535")
    return packet(SERVICE, METHOD, client, session, MAJOR, REQUEST, REQ.pack(zone))


def read_request(raw, client, session):
    header = parse(raw)
    require(header[:7] == (SERVICE, METHOD, client, session, MAJOR, REQUEST, 0)
            and len(header[7]) == REQ.size, "unexpected diagnostic request")
    zone, = REQ.unpack(header[7])
    require(uint(zone, 5), f"request.zone {zone!r}: unknown zone; expected an int in 0..5 from the pinned Zone enum")
    return {"zone": zone}


def response_packet(outcome, zone, client, session):
    require(uint(zone, 5) and uint(client, 65535) and client > 0
            and uint(session, 65535) and session > 0, "invalid diagnostic response correlation")
    require(type(outcome) is dict and set(outcome) in ({"result"}, {"error"}), f"provider outcome is {sorted(outcome) if type(outcome) is dict else type(outcome).__name__}: invalid provider outcome; expected an object holding exactly result or exactly error")
    if "result" in outcome:
        data = outcome["result"]
        require(type(data) is dict and set(data) == {"zone", "state", "code"}
                and type(data["zone"]) is int and data["zone"] == zone
                and uint(data["state"], 2) and uint(data["code"], 65535), f"result.zone/state/code for the request zone {zone}: invalid diagnostic record; expected zone to equal the request zone, state 0..2 and a uint16 code")
        return packet(SERVICE, METHOD, client, session, MAJOR, RESPONSE,
                      REPLY.pack(zone, data["state"], data["code"]))
    data = outcome["error"]
    require(type(data) is dict and set(data) == {"code"} and uint(data["code"], 65535),
            f"error keys {sorted(data) if type(data) is dict else type(data).__name__}: invalid diagnostic error; expected an object holding a single code in 0..65535")
    # SOME/IP E_NOT_OK for the selected application error; the exact declared
    # diagnostic error code is the little-endian uint16 payload.
    return packet(SERVICE, METHOD, client, session, MAJOR, ERROR, ERR.pack(data["code"]), code=1)


def read_response(raw, zone, client, session):
    header = parse(raw)
    require(header[:5] == (SERVICE, METHOD, client, session, MAJOR), f"response header {header[:5]}: response correlation mismatch; expected service {SERVICE}, method {METHOD}, client {client}, session {session}, major {MAJOR}")
    kind, code, payload = header[5:]
    if kind == RESPONSE and code == 0:
        require(len(payload) == REPLY.size, "invalid diagnostic reply size")
        result_zone, state, diagnostic = REPLY.unpack(payload)
        require(result_zone == zone and uint(state, 2), "diagnostic reply scope mismatch")
        return {"result": {"zone": result_zone, "state": state, "code": diagnostic}}
    require(kind == ERROR and code == 1 and len(payload) == ERR.size, f"reply message type {kind!r} code {code!r} with {len(payload)} payload bytes: unsupported diagnostic return; expected RESPONSE code 0 with {REPLY.size} bytes or ERROR code 1 with {ERR.size} bytes")
    diagnostic, = ERR.unpack(payload)
    return {"error": {"code": diagnostic}}


def exchange_local(bundle, expected_bundle_sha256, acknowledged_losses, zone, provider,
                   *, client=1, session=1):
    """Run a bounded request/response through two real loopback UDP sockets.

    The caller owns provider authorization and supplies the actual read
    callback. Both sockets are owned by this invocation. No external address,
    discovery, retries or arbitrary operation are admitted.
    """
    member = mapping(bundle, expected_bundle_sha256, acknowledged_losses)
    require(callable(provider), "diagnostic read provider required")
    bundle.validate_call(member, {"zone": zone})
    request = request_packet(zone, client, session)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as requester, \
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as responder:
        for peer in (requester, responder):
            peer.bind(("127.0.0.1", 0))
            peer.settimeout(2)
        caller, endpoint = requester.getsockname(), responder.getsockname()
        require(requester.sendto(request, endpoint) == len(request), f"request datagram of {len(request)} bytes: incomplete request; expected sendto to accept the whole datagram")
        received, address = responder.recvfrom(MAX_PACKET + 1)
        require(address == caller and received == request, "unexpected diagnostic peer or request")
        inputs = read_request(received, client, session)
        bundle.validate_call(member, inputs)
        outcome = provider(inputs.copy())
        require(type(outcome) is dict and set(outcome) in ({"result"}, {"error"}), f"provider outcome is {sorted(outcome) if type(outcome) is dict else type(outcome).__name__}: invalid diagnostic outcome; expected an object holding exactly result or exactly error")
        if "result" in outcome:
            bundle.validate_member_value(member, outcome["result"], purpose="result")
        else:
            bundle.validate_call(member, outcome["error"], phase="errors")
        response = response_packet(outcome, zone, client, session)
        require(responder.sendto(response, caller) == len(response), f"response datagram of {len(response)} bytes: incomplete response; expected sendto to accept the whole datagram")
        observed, address = requester.recvfrom(MAX_PACKET + 1)
        require(address == endpoint and observed == response, "unexpected diagnostic peer or reply")
        decoded = read_response(observed, zone, client, session)
        if "result" in decoded:
            bundle.validate_member_value(member, decoded["result"], purpose="result")
        else:
            bundle.validate_call(member, decoded["error"], phase="errors")
        require(decoded == outcome, "diagnostic outcome changed in transport")
    return {"schema": "zarc.oaif6-someip-diagnostic/1", "bundle_sha256": bundle.bundle_digest,
            "contract_sha256": bundle.contract_digest, "mapping": "1234:0001", "member": member,
            "client": client, "session": session, "request": inputs, "outcome": decoded,
            "request_sha256": hashlib.sha256(received).hexdigest(),
            "response_sha256": hashlib.sha256(observed).hexdigest(),
            "request_hex": received.hex(), "response_hex": observed.hex(),
            "declared_loss": ["deadline"], "scope": "LOCAL_UDP_CALLER_SUPPLIED_READ_PROVIDER",
            "deadline": "NOT ASSERTED", "independent_peer": "NOT RUN", "acceptance": "NOT RUN"}
