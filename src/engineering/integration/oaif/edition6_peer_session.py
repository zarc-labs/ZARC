# SPDX-License-Identifier: Apache-2.0
"""Bounded local OAIF 6 candidate peer session for typed observation and calls.

A ZARC-specific length-prefixed JSON host protocol, not an OAIF wire encoding.
A caller-supplied trusted provider and allowed-member set are mandatory.
No physical authority, authentication, durable replay, shared clock or
reliable stream delivery is granted by a local session.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import secrets
import socket
from struct import Struct
from time import monotonic_ns

SCHEMA = "zarc.oaif6-local-peer/1"
MAX_BYTES = 16 * 1024
MAX_NODES = 2048
MAX_DEPTH = 24
SAFE_INT = 2**53 - 1
MAX_LEASE = 60 * 10**9
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
PIN = re.compile(r"sha256:[0-9a-f]{64}")
PREFIX = Struct("!I")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity(value):
    return type(value) is str and IDENTITY.fullmatch(value) is not None


def pin(value):
    return type(value) is str and PIN.fullmatch(value) is not None


def exact(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), "invalid " + label)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"JSON object member {key!r}: duplicate JSON member; expected each key once per object")
        result[key] = value
    return result


def finite_tree(value, depth=0, budget=None):
    if budget is None:
        budget = [MAX_NODES]
    budget[0] -= 1
    require(budget[0] >= 0 and depth <= MAX_DEPTH, f"JSON tree node budget: {budget[0]} nodes left at depth {depth}; JSON tree bound expects budget >= 0 and depth <= {MAX_DEPTH}")
    if type(value) is int:
        require(-SAFE_INT <= value <= SAFE_INT, "integer outside portable JSON range")
    elif type(value) is float:
        require(math.isfinite(value), f"JSON number {value}: nonfinite JSON value; expected a finite float")
    elif type(value) is str:
        require(len(value) <= MAX_BYTES, f"JSON string length {len(value)}: string bound; expected at most {MAX_BYTES} characters")
        value.encode("utf-8")
    elif type(value) is list:
        require(len(value) <= MAX_NODES, f"JSON array length {len(value)}: array bound; expected at most {MAX_NODES} items")
        for child in value:
            finite_tree(child, depth + 1, budget)
    elif type(value) is dict:
        require(len(value) <= MAX_NODES, f"JSON object size {len(value)}: object bound; expected at most {MAX_NODES} members")
        for key, child in value.items():
            require(type(key) is str, "JSON object key required")
            finite_tree(key, depth + 1, budget)
            finite_tree(child, depth + 1, budget)
    else:
        require(value is None or type(value) is bool, f"JSON value of type {type(value).__name__}: unsupported JSON value; expected null, bool, int, float, str, list or dict")


def encode(value):
    finite_tree(value)
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    require(0 < len(raw) <= MAX_BYTES, "JSON frame exceeds bound")
    return PREFIX.pack(len(raw)) + raw


def decode(raw):
    require(type(raw) is bytes and PREFIX.size < len(raw) <= MAX_BYTES + PREFIX.size,
            "invalid framed JSON size")
    length, = PREFIX.unpack_from(raw)
    require(length == len(raw) - PREFIX.size, f"frame.length prefix {length}: invalid frame length; expected the payload bytes actually read")
    try:
        value = json.loads(raw[PREFIX.size:].decode("utf-8"), object_pairs_hook=unique)
        finite_tree(value)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid bounded JSON") from error
    require(type(value) is dict, "JSON message object required")
    return value


def recv_exact(peer, length):
    require(0 <= length <= MAX_BYTES, f"recv_exact length {length}: receive bound; expected an int in 0..{MAX_BYTES}")
    chunks = bytearray()
    while len(chunks) < length:
        chunk = peer.recv(length - len(chunks))
        require(bool(chunk), f"peer.recv at {len(chunks)} of {length} bytes: truncated peer frame; expected a non-empty read")
        chunks.extend(chunk)
    return bytes(chunks)


def recv_message(peer):
    header = recv_exact(peer, PREFIX.size)
    length, = PREFIX.unpack(header)
    require(0 < length <= MAX_BYTES, "peer frame exceeds bound")
    raw = header + recv_exact(peer, length)
    return raw, decode(raw)


class PeerSession:
    """One local connection, exact contract pin, monotonic request counter."""
    def __init__(self, bundle, expected_bundle_sha256, expected_contract_sha256,
                 provider_id, client_id, allowed_members, provider, *, lease_ns=MAX_LEASE,
                 clock=monotonic_ns):
        require(pin(expected_bundle_sha256) and pin(expected_contract_sha256)
                and bundle.bundle_digest == expected_bundle_sha256
                and bundle.contract_digest == expected_contract_sha256, f"bundle.digest {bundle.bundle_digest} contract.digest {bundle.contract_digest}: candidate identity mismatch; expected the pinned bundle_sha256 and contract_sha256")
        require(identity(provider_id) and identity(client_id) and provider_id != client_id,
                f"provider_id {provider_id!r} client_id {client_id!r}: invalid peer identity; expected both to match IDENTITY and to differ")
        require(type(allowed_members) is tuple and 0 < len(allowed_members) <= 128
                and all(identity(name) for name in allowed_members)
                and len(set(allowed_members)) == len(allowed_members) and callable(provider),
                "explicit allowed-member inventory and provider required")
        require(type(lease_ns) is int and 0 < lease_ns <= MAX_LEASE and callable(clock), f"lease_ns {lease_ns!r}: invalid host lease; expected an int in 1..{MAX_LEASE} and a callable clock")
        services = bundle.document().get("service", [])
        members = {}
        for name in allowed_members:
            member = bundle.member(name)
            purpose = {"property": "read", "event": "payload", "stream": "payload",
                       "operation": "result"}.get(member["kind"])
            feature = "invoke" if purpose == "result" else "read"
            rows = [row for row in services if row["member"] == name and row["provider"] == provider_id]
            require(purpose is not None and len(rows) == 1 and rows[0]["discovered"] is True
                    and rows[0]["authorized"] is True and rows[0]["revoked"] is False
                    and feature in rows[0]["supported"] and set(rows[0]["required"]) <= {"read", "invoke"},
                    "member unavailable in selected provider profile: " + name)
            if purpose == "result":
                call = member["call"]
                require(member["access"] == "invoke" and call["mode"] == "sync"
                        and call["idempotent"] is True, f"member {name!r} access/call.mode/call.idempotent: unsupported local operation; expected access 'invoke', mode 'sync' and idempotent true")
            elif purpose == "read":
                require(member["access"] == "read", f"member {name!r} access={member['access']!r}: read-only property required; expected 'read'")
            members[name] = (purpose, feature)
        self.bundle = bundle
        self.bundle_sha256 = expected_bundle_sha256
        self.contract_sha256 = expected_contract_sha256
        self.provider_id = provider_id
        self.client_id = client_id
        self.members = members
        self.provider = provider
        self.clock = clock
        self.lease_ns = lease_ns
        self.session = None
        self.deadline = None
        self.next_sequence = 1
        self.closed = False

    def _time(self):
        value = self.clock()
        require(type(value) is int and value >= 0, f"clock() returned {value!r}: invalid host clock; expected an int of at least 0")
        return value

    def handle(self, request):
        finite_tree(request)
        require(not self.closed and type(request) is dict and request.get("schema") == SCHEMA,
                "session closed or invalid message")
        if self.session is None:
            exact(request, ("schema", "kind", "client", "provider", "bundle_sha256", "contract_sha256", "features"),
                  "hello")
            require(request["kind"] == "hello" and request["client"] == self.client_id
                    and request["provider"] == self.provider_id and request["bundle_sha256"] == self.bundle_sha256
                    and request["contract_sha256"] == self.contract_sha256, f"hello kind/client/provider/bundle_sha256/contract_sha256: peer hello mismatch; expected kind 'hello' with this session's client, provider and pinned digests, got {request.get('client')!r}/{request.get('provider')!r}")
            features = request["features"]
            offered = {feature for _, feature in self.members.values()}
            require(type(features) is list and 0 < len(features) <= 2
                    and all(type(feature) is str and feature in offered for feature in features)
                    and len(set(features)) == len(features), f"hello request.features = {features!r}: unsupported peer features; expected 1..2 distinct names from {sorted(offered)}")
            self.features = frozenset(features)
            self.session = secrets.token_hex(16)
            self.deadline = self._time() + self.lease_ns
            return {"schema": SCHEMA, "kind": "opened", "session": self.session,
                    "bundle_sha256": self.bundle_sha256, "contract_sha256": self.contract_sha256,
                    "features": sorted(self.features), "lease_ns": str(self.lease_ns),
                    "scope": "LOCAL_SESSION_NOT_AUTHENTICATED"}
        require(self._time() < self.deadline, "session.deadline: host lease expired; expected the monotonic clock below the lease deadline")
        exact(request, ("schema", "kind", "session", "sequence", "member", "inputs"), "request")
        require(request["session"] == self.session and type(request["sequence"]) is int
                and request["sequence"] == self.next_sequence and self.next_sequence <= SAFE_INT,
                "session or request sequence mismatch")
        if request["kind"] == "close":
            require(request["member"] is None and request["inputs"] is None, f"close request.member/request.inputs = {request['member']!r}/{request['inputs']!r}: invalid close; expected both to be null")
            self.closed = True
            return {"schema": SCHEMA, "kind": "closed", "session": self.session, "sequence": self.next_sequence}
        require(request["kind"] == "request" and type(request["member"]) is str
                and request["member"] in self.members, "member outside selected provider inventory")
        name, inputs = request["member"], request["inputs"]
        purpose, feature = self.members[name]
        require(feature in self.features, f"member {name!r} requires feature {feature!r}: feature not negotiated; expected it among the negotiated hello features")
        if purpose == "result":
            self.bundle.validate_call(name, inputs)
        else:
            require(inputs is None, "observation takes no inputs")
        sequence = self.next_sequence
        # Consume sequence before invoking caller code. A malformed provider
        # result or exception cannot permit an automatic repeat of the call.
        self.next_sequence += 1
        outcome = self.provider(name, purpose, inputs)
        finite_tree(outcome)
        if type(outcome) is dict and set(outcome) == {"error"}:
            require(purpose == "result", "observation cannot use operation error")
            self.bundle.validate_call(name, outcome["error"], phase="errors")
        else:
            exact(outcome, ("value", "quality"), "provider observation")
            self.bundle.validate_member_value(name, outcome["value"], purpose=purpose, quality=outcome["quality"])
        return {"schema": SCHEMA, "kind": "response", "session": self.session,
                "sequence": sequence, "member": name, "outcome": outcome,
                "scope": "TYPED_LOCAL_OBSERVATION_NOT_STREAM_REPLAY"}


def exchange_local(session, requests):
    """Exercise exact framed messages on real local sockets, no external listener.

    Requests are explicit, with session and sequence supplied by this local
    client for each non-hello message. A failed operation is never retried.
    """
    require(isinstance(session, PeerSession) and type(requests) is list
            and 0 < len(requests) <= 128, "bounded local peer campaign required")
    evidence = []
    token = None
    sequence = 1
    pair = socket.socketpair()
    with pair[0] as client, pair[1] as server:
        for peer in pair:
            peer.settimeout(2)
        for draft in requests:
            require(type(draft) is dict, f"campaign request is {type(draft).__name__}: invalid local request; expected a dict")
            if token is None:
                request = dict(draft)
            else:
                require("session" not in draft and "sequence" not in draft, "client owns session correlation")
                request = {**draft, "session": token, "sequence": sequence}
            raw = encode(request)
            client.sendall(raw)
            incoming, decoded = recv_message(server)
            require(incoming == raw, "local request frame changed")
            answer = session.handle(decoded)
            reply = encode(answer)
            server.sendall(reply)
            observed, parsed = recv_message(client)
            require(reply == observed and parsed == answer, "local response frame changed")
            if token is None:
                require(parsed["kind"] == "opened", "expected session admission")
                token = parsed["session"]
            else:
                require(parsed["session"] == token and parsed["sequence"] == sequence,
                        "local response correlation mismatch")
                sequence += 1
            evidence.append({"request_sha256": hashlib.sha256(incoming).hexdigest(),
                             "response_sha256": hashlib.sha256(observed).hexdigest(),
                             "response": parsed})
    return {"schema": "zarc.oaif6-local-peer-campaign/1", "bundle_sha256": session.bundle_sha256,
            "contract_sha256": session.contract_sha256, "exchanges": evidence,
            "scope": "LOCAL_SOCKETPAIR_CALLER_SUPPLIED_PROVIDER", "independent_peer": "NOT RUN",
            "stream_delivery": "NOT RUN", "acceptance": "NOT RUN"}
