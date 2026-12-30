# SPDX-License-Identifier: Apache-2.0
"""ZARC's AMQP 0-9-1 routing law, connection state machine and Edition 6 exchange leg.

Companion to :mod:`engineering.simulation.oaif6_amqp_frames`, which holds the wire
primitives: the protocol header and its version-refusal law, the frame envelope, the
streaming reader, the method codec, the content-header property-flag law and the
field-table type tags. This half holds what a framing layer is *for*: the direct and
topic routing model, the per-connection state machine that refuses an unexpected
frame type, an unopened channel, a zero prefetch or a phantom acknowledgement, the
``socket.socketpair()`` link the tests drive, and the Edition 6 AMQP projection that
publishes one ledger-keyed value and reads it back.

There is no broker in either file. :class:`Session` is not a server: it binds no
port, accepts no connection, and retains nothing past the process. It exists so that
ZARC's encoder has a ZARC decoder on the far end of a real local socket that also
*holds the rules* -- and so that the rules it holds can be seen refusing. The
``delivery`` obligation the Edition 6 row lists as permitted loss is exactly what
cannot be discharged here, and every report from this module says so by name rather
than leaving the field out.
"""
from __future__ import annotations

import hashlib
import socket
import threading

from . import oaif6_binding_seam as binding_seam
from .oaif6_amqp_frames import (
    CHANNEL_CONNECTION, DATATYPE_TAGS, DEFAULT_CHANNEL_MAX, DEFAULT_FRAME_MAX, FIELD_RANGES,
    FIELD_TAGS, FRAME_BODY, FRAME_HEADER, FRAME_HEARTBEAT, FRAME_METHOD, FRAME_OVERHEAD,
    FRAME_TYPE_NAMES,
    HEADER_OCTETS, PROTOCOL_HEADER, PROTOCOL_NAME, AmqpRefusal, FrameReader, _check_bounds,
    _whole, decode_content_header, decode_field_table, decode_method, encode_field_table,
    encode_message, encode_method, negotiate_protocol_header, publish_sequence, require,
)

__all__ = ["Router", "topic_matches", "direct_matches", "split_topic_key", "Session", "serve", "Link",
           "bind_edition6_row", "edition6_record", "edition6_body", "edition6_exchange",
           "SUPPORTED_EXCHANGE_TYPES", "STATE_ORDER", "NOT_RUN"]


# --------------------------------------------------------------------------- #
# routing model: direct and topic
# --------------------------------------------------------------------------- #
SUPPORTED_EXCHANGE_TYPES = ("direct", "topic")
TOPIC_SINGLE = "*"
TOPIC_ANY = "#"
TOPIC_MAX_WORDS = 64
NO_ROUTE_CODE = 312
DEFAULT_EXCHANGES = ("", "amq.topic", "amq.match")


def split_topic_key(text: str, where: str) -> tuple[str, ...]:
    require(type(text) is str, "ARG_TYPE", f"{where} {text!r}: expected a dot-separated str")
    if text == "":
        return ()
    words = tuple(text.split("."))
    require(len(words) <= TOPIC_MAX_WORDS, "TOPIC_TOO_LONG",
            f"{where} {text!r} has {len(words)} words: the ZARC bound is {TOPIC_MAX_WORDS}")
    require(all(words), "TOPIC_EMPTY_WORD", f"{where} {text!r} has an empty word between dots")
    return words


def topic_matches(pattern: str, routing_key: str) -> bool:
    """The 0-9-1 topic law: '*' matches exactly one word, '#' zero or more words."""
    words = split_topic_key(routing_key, "routing key")
    parts = split_topic_key(pattern, "binding pattern")
    for part in parts:
        require(part in (TOPIC_SINGLE, TOPIC_ANY) or not set(part) & {TOPIC_SINGLE, TOPIC_ANY},
                "TOPIC_PATTERN_INVALID",
                f"binding pattern {pattern!r} mixes a wildcard into the word {part!r}: {TOPIC_SINGLE} and"
                f" {TOPIC_ANY} must each stand alone")
    reachable = {0}
    for part in parts:
        nxt: set[int] = set()
        for head in sorted(reachable):
            if part == TOPIC_ANY:
                nxt.update(range(head, len(words) + 1))
            elif head < len(words) and (part == TOPIC_SINGLE or words[head] == part):
                nxt.add(head + 1)
        if not nxt:
            return False
        reachable = nxt
    return len(words) in reachable


def direct_matches(pattern: str, routing_key: str) -> bool:
    require(type(pattern) is str and type(routing_key) is str, "ARG_TYPE",
            "direct routing compares two strings, nothing else")
    return pattern == routing_key


class Router:
    """Exchange and queue tables: enough routing to exercise the law, not a server."""

    def __init__(self) -> None:
        self.exchanges: dict[str, dict] = {name: {"type": "direct", "internal": False}
                                           for name in DEFAULT_EXCHANGES}
        self.queues: dict[str, list] = {}
        self.bindings: list[dict] = []

    def declare_exchange(self, name: str, ex_type: str, *, internal: bool = False) -> dict:
        require(type(name) is str and 0 <= len(name) <= 255, "RESOURCE_NAME_INVALID",
                f"exchange name {name!r}: expected at most 255 characters")
        require(ex_type in SUPPORTED_EXCHANGE_TYPES, "EXCHANGE_TYPE_UNSUPPORTED",
                f"exchange {name!r} asks for type {ex_type!r}: ZARC implements the routing law for"
                f" {list(SUPPORTED_EXCHANGE_TYPES)} only, and declaring an unimplemented type would route"
                " nothing while answering declare-ok")
        current = self.exchanges.get(name)
        held = current["type"] if current else None
        require(held is None or held == ex_type, "EXCHANGE_REDEFINED",
                f"exchange {name!r} already exists as {held!r}, not {ex_type!r}: redeclaring a live"
                " exchange with a different type is refused rather than overwritten")
        self.exchanges[name] = {"type": ex_type, "internal": internal}
        return self.exchanges[name]

    def declare_queue(self, name: str) -> str:
        require(type(name) is str and 0 < len(name) <= 255, "RESOURCE_NAME_INVALID",
                f"queue name {name!r}: expected 1..255 characters")
        self.queues.setdefault(name, [])
        return name

    def bind(self, queue: str, exchange: str, pattern: str) -> dict:
        require(exchange in self.exchanges, "EXCHANGE_UNKNOWN",
                f"binding queue {queue!r} to {exchange!r}: no such exchange is declared")
        require(queue in self.queues, "QUEUE_UNKNOWN", f"binding {queue!r}: the queue does not exist")
        if self.exchanges[exchange]["type"] == "topic":
            split_topic_key(pattern, "binding pattern")
        binding = {"queue": queue, "exchange": exchange, "pattern": pattern}
        require(binding not in self.bindings, "BINDING_DUPLICATE",
                f"{exchange!r} already binds {pattern!r} to {queue!r}")
        self.bindings.append(binding)
        return binding

    def route(self, exchange: str, routing_key: str) -> tuple[str, ...]:
        if exchange == "":
            require(routing_key in self.queues, "QUEUE_UNKNOWN",
                    f"the default exchange routes to the queue named by the key {routing_key!r}, which"
                    " does not exist")
            return (routing_key,)
        current = self.exchanges.get(exchange)
        require(current is not None, "EXCHANGE_UNKNOWN",
                f"publish to {exchange!r}: no such exchange is declared on this connection")
        if current["type"] == "topic":
            split_topic_key(routing_key, "routing key")
            picker = topic_matches
        else:
            picker = direct_matches
        return tuple(binding["queue"] for binding in self.bindings
                     if binding["exchange"] == exchange and picker(binding["pattern"], routing_key))


# --------------------------------------------------------------------------- #
# connection state machine
# --------------------------------------------------------------------------- #
STATE_ORDER = ("header", "start", "tune", "open", "closing", "closed")
MAX_PENDING_CONTENT = 4 * 1024 * 1024
MAX_PREFETCH = 65535
#: Methods that may run before the connection is open, on channel 0.
CHANNEL_ZERO_METHODS = ("connection.start-ok", "connection.tune-ok", "connection.open",
                        "connection.close", "connection.close-ok")


class Session:
    """One AMQP connection's ZARC-side state: methods in, methods out, queues held in RAM.

    This is a state machine the tests drive, not a server: it listens on no port,
    accepts no client, and retains nothing past the process. Its worth is what it
    refuses -- a frame type the state cannot use, a method on a channel nobody
    opened, a QoS prefetch of zero, an acknowledgement for a delivery tag it never
    issued, a content frame with no publish in front of it.
    """

    def __init__(self, *, frame_max: int = DEFAULT_FRAME_MAX, channel_max: int = DEFAULT_CHANNEL_MAX,
                 heartbeat: int = 0, virtual_host: str = "/") -> None:
        _check_bounds(frame_max, channel_max)
        self.frame_max = frame_max
        self.channel_max = channel_max
        self.heartbeat = heartbeat
        self.virtual_host = virtual_host
        self.state = "header"
        self.router = Router()
        self.queues = self.router.queues
        self.open_channels: set[int] = set()
        self.consumers: dict[tuple[int, str], str] = {}
        self.pending: dict[int, dict] = {}
        self.unacked: dict[int, dict] = {}
        self.qos: dict[int, int] = {}
        self.delivery_tag = 0
        self.delivered: list[dict] = []
        self.returns: list[dict] = []
        self.dropped: list[dict] = []
        self.refusals: list[str] = []

    # -- outbound ---------------------------------------------------------- #
    def _method(self, channel: int, name: str, args: dict | None = None) -> bytes:
        return encode_method(name, args or {}, channel=channel, frame_max=self.frame_max)

    def server_properties(self) -> dict:
        return {"product": ("S", "ZARC synthetic AMQP framer"), "version": ("s", PROTOCOL_NAME),
                "platform": ("S", "cpython-stdlib"), "broker": ("V", None),
                "zarc_native_peer": ("t", False)}

    def negotiate_header(self, raw: bytes) -> bytes:
        """Take the peer's header bytes; anything but 0-9-1 refuses before state moves."""
        require(self.state == "header", "UNEXPECTED_FRAME",
                f"a protocol header arrived while the connection is in state {self.state!r}")
        self.header = negotiate_protocol_header(raw)
        self.state = "start"
        return self._method(CHANNEL_CONNECTION, "connection.start",
                            {"version-major": 0, "version-minor": 9,
                             "server-properties": self.server_properties(),
                             "mechanisms": "PLAIN", "locales": "en_US"})

    def handle(self, frame: dict) -> list[bytes]:
        """One decoded frame in; the frames ZARC sends back out, possibly none."""
        require(self.state != "header", "UNEXPECTED_FRAME",
                "a frame arrived before the protocol header was negotiated, so no channel exists yet")
        kind = frame["type"]
        channel = frame["channel"]
        if kind == FRAME_HEARTBEAT:
            require(channel == CHANNEL_CONNECTION and frame["size"] == 0, "HEARTBEAT_MALFORMED",
                    f"heartbeat on channel {channel} with {frame['size']} payload octets")
            return []
        if kind in (FRAME_HEADER, FRAME_BODY):
            return self._content(channel, kind, frame["payload"])
        method = decode_method(frame["payload"], where=f"channel {channel}")
        return self._dispatch(channel, method)

    def _dispatch(self, channel: int, method: dict) -> list[bytes]:
        name = method["name"]
        args = method["args"]
        if channel == CHANNEL_CONNECTION:
            return self._connection(name, args)
        if name == "channel.open":
            require(self.state == "open", "UNEXPECTED_FRAME",
                    f"channel.open on {channel} while the connection is in state {self.state!r}")
            _whole(channel, 1, self.channel_max, "channel", "channel.open", "CHANNEL_OUT_OF_DOMAIN")
            require(channel not in self.open_channels, "CHANNEL_ALREADY_OPEN",
                    f"channel {channel} is opened twice; a live channel is not re-opened")
            self.open_channels.add(channel)
            return [self._method(channel, "channel.open-ok", {"reserved-1": ""})]
        require(channel in self.open_channels, "CHANNEL_NOT_OPEN",
                f"{name} arrived on channel {channel}, which was never opened: 0-9-1 opens a channel with"
                " channel.open before any class on it may run")
        if name == "channel.close":
            self.open_channels.discard(channel)
            self.pending.pop(channel, None)
            self.consumers = {tag: queue for tag, queue in self.consumers.items() if tag[0] != channel}
            return [self._method(channel, "channel.close-ok")]
        handler = getattr(self, "_on_" + name.replace(".", "_").replace("-", "_"), None)
        require(handler is not None, "METHOD_UNSUPPORTED",
                f"{name} is a method ZARC decodes but does not act on in this build")
        return handler(channel, args)

    def _connection(self, name: str, args: dict) -> list[bytes]:
        require(name in CHANNEL_ZERO_METHODS, "METHOD_UNKNOWN",
                f"{name} cannot run on channel 0; channel 0 carries {list(CHANNEL_ZERO_METHODS)}")
        if name == "connection.start-ok":
            require(self.state == "start", "UNEXPECTED_FRAME",
                    f"connection.start-ok in state {self.state!r}: tune follows start-ok and nothing else")
            self.state = "tune"
            return [self._method(CHANNEL_CONNECTION, "connection.tune",
                                 {"channel-max": self.channel_max, "frame-max": self.frame_max,
                                  "heartbeat": self.heartbeat})]
        if name == "connection.tune-ok":
            require(self.state == "tune", "UNEXPECTED_FRAME",
                    f"connection.tune-ok in state {self.state!r}: connection.tune must precede it")
            agreed = args["frame-max"]
            require(agreed == 0 or agreed >= FRAME_OVERHEAD + 1, "FRAME_MAX_OUT_OF_DOMAIN",
                    f"peer tune-ok frame-max {agreed}: a nonzero ceiling must exceed the"
                    f" {FRAME_OVERHEAD}-octet envelope")
            if agreed:
                self.frame_max = min(self.frame_max, agreed)
            # Bound is the ceiling this session advertised in its own connection.tune, not the u16
            # wire domain the codec enforced: 0-9-1 negotiates down, so a peer cannot widen a limit.
            _whole(args["channel-max"], 0, self.channel_max, "channel-max", "connection.tune-ok",
                   "CHANNEL_MAX_OUT_OF_DOMAIN")
            if args["channel-max"]:
                self.channel_max = min(self.channel_max, args["channel-max"])
            return []
        if name == "connection.open":
            require(self.state == "tune", "UNEXPECTED_FRAME",
                    f"connection.open in state {self.state!r}: tune-ok must precede it")
            require(args["virtual-host"] == self.virtual_host, "VIRTUAL_HOST_UNKNOWN",
                    f"peer asks for virtual host {args['virtual-host']!r}; this session holds"
                    f" {self.virtual_host!r} and offers no fallback")
            self.state = "open"
            return [self._method(CHANNEL_CONNECTION, "connection.open-ok", {"reserved-1": ""})]
        if name == "connection.close":
            self.state = "closing"
            self.open_channels.clear()
            self.pending.clear()
            return [self._method(CHANNEL_CONNECTION, "connection.close-ok")]
        self.state = "closed"
        return []

    # -- handlers ---------------------------------------------------------- #
    def _on_exchange_declare(self, channel: int, args: dict) -> list[bytes]:
        self.router.declare_exchange(args["exchange"], args["type"], internal=args["internal"])
        return [] if args["no-wait"] else [self._method(channel, "exchange.declare-ok")]

    def _on_queue_declare(self, channel: int, args: dict) -> list[bytes]:
        queue = self.router.declare_queue(args["queue"])
        if args["no-wait"]:
            return []
        return [self._method(channel, "queue.declare-ok",
                             {"message-count": len(self.queues[queue]),
                              "consumer-count": sum(1 for held in self.consumers.values()
                                                    if held == queue)})]

    def _on_queue_bind(self, channel: int, args: dict) -> list[bytes]:
        self.router.bind(args["queue"], args["exchange"], args["routing-key"])
        return [] if args["no-wait"] else [self._method(channel, "queue.bind-ok")]

    def _on_basic_qos(self, channel: int, args: dict) -> list[bytes]:
        count = args["prefetch-count"]
        require(count != 0, "QOS_PREFETCH_INVALID",
                "basic.qos with prefetch-count zero is refused: a zero prefetch cannot be honoured as a"
                " limit, and reading it as 'unbounded' would be a silent policy change")
        require(count <= MAX_PREFETCH, "QOS_PREFETCH_INVALID",
                f"basic.qos prefetch-count {count} exceeds the ZARC bound {MAX_PREFETCH}")
        self.qos[channel] = count
        return [self._method(channel, "basic.qos-ok")]

    def _on_basic_consume(self, channel: int, args: dict) -> list[bytes]:
        require(args["queue"] in self.queues, "QUEUE_UNKNOWN",
                f"basic.consume asks for {args['queue']!r}: no such queue on this connection")
        tag = args["consumer-tag"] or f"zarc-consumer-{len(self.consumers) + 1}"
        require((channel, tag) not in self.consumers, "CONSUMER_DUPLICATE",
                f"consumer tag {tag!r} is already active on channel {channel}")
        self.consumers[(channel, tag)] = args["queue"]
        return [] if args["no-wait"] else [self._method(channel, "basic.consume-ok",
                                                        {"consumer-tag": tag})]

    def _on_basic_publish(self, channel: int, args: dict) -> list[bytes]:
        require(channel not in self.pending, "CONTENT_IN_PROGRESS",
                f"basic.publish arrived on channel {channel} while a content sequence is unfinished: one"
                " message's header and body frames must complete before the next method")
        require(not args["immediate"], "IMMEDIATE_UNSUPPORTED",
                "basic.publish with immediate set is refused: ZARC implements no consumer-selection law"
                " for immediate delivery, so honouring the flag would be a fiction and clearing it"
                " silently would drop a routing requirement the peer stated")
        self.pending[channel] = {"stage": "await-header", "exchange": args["exchange"],
                                 "routing-key": args["routing-key"], "mandatory": args["mandatory"],
                                 "body-size": None, "collected": bytearray(), "properties": {}}
        return []

    def _on_basic_get(self, channel: int, args: dict) -> list[bytes]:
        require(args["queue"] in self.queues, "QUEUE_UNKNOWN",
                f"basic.get asks for {args['queue']!r}: no such queue on this connection")
        queue = self.queues[args["queue"]]
        if not queue:
            return [self._method(channel, "basic.get-empty", {"cluster-info": ""})]
        message = queue.pop(0)
        return self._issue(channel, message, args["no-ack"], "basic.get-ok")

    def _on_basic_ack(self, channel: int, args: dict) -> list[bytes]:
        return self._settle(channel, args["delivery-tag"], args["multiple"], acknowledged=True,
                            requeue=False)

    def _on_basic_nack(self, channel: int, args: dict) -> list[bytes]:
        return self._settle(channel, args["delivery-tag"], args["multiple"], acknowledged=False,
                            requeue=args["requeue"])

    def _on_basic_reject(self, channel: int, args: dict) -> list[bytes]:
        return self._settle(channel, args["delivery-tag"], False, acknowledged=False,
                            requeue=args["requeue"])

    # -- internals --------------------------------------------------------- #
    def _issue(self, channel: int, message: dict, no_ack: bool, name: str) -> list[bytes]:
        self.delivery_tag += 1
        tag = self.delivery_tag
        record = dict(message, delivery_tag=tag, channel=channel)
        self.delivered.append(record)
        if not no_ack:
            self.unacked[tag] = record
        count = len(self.queues.get(message["queue"], []))
        if name == "basic.get-ok":
            method = self._method(channel, "basic.get-ok",
                                  {"delivery-tag": tag, "redelivered": message["redelivered"],
                                   "exchange": message["exchange"], "routing-key": message["routing-key"],
                                   "message-count": count})
        else:
            method = self._method(channel, "basic.deliver",
                                  {"consumer-tag": message["consumer-tag"], "delivery-tag": tag,
                                   "redelivered": message["redelivered"], "exchange": message["exchange"],
                                   "routing-key": message["routing-key"]})
        return [method] + encode_message(channel, message["properties"], message["body"],
                                         frame_max=self.frame_max)

    def _settle(self, channel: int, tag: int, multiple: bool, *, acknowledged: bool,
                requeue: bool) -> list[bytes]:
        if multiple:
            # Fix 2 of the successor pass. With ``multiple`` the method used to filter the outstanding
            # tags down to ``<= tag`` and answer with nothing, so a tag this connection never issued
            # retired every real acknowledgement below it -- the precise failure this class's docstring
            # says must not happen ("a made-up tag must not be answered with silence"). An unissued
            # tag refuses on both branches of the law now, not just the single-ack branch. Tag 0 is the
            # spec's own "every outstanding delivery" sentinel and used to settle nothing at all.
            require(tag <= self.delivery_tag, "DELIVERY_UNKNOWN",
                    f"an acknowledgement names delivery tag {tag} with multiple set, but this connection"
                    f" has issued tags only up to {self.delivery_tag}: settling every outstanding tag"
                    f" {sorted(self.unacked)} on the strength of a tag that never existed would retire"
                    " real deliveries on a phantom claim")
            ceiling = self.delivery_tag if tag == 0 else tag
            held = sorted(held_tag for held_tag in self.unacked if held_tag <= ceiling)
        else:
            held = [tag]
        for target in held:
            require(target in self.unacked, "DELIVERY_UNKNOWN",
                    f"an acknowledgement names delivery tag {target}, which this connection never issued"
                    f" or already settled; issued tags run to {self.delivery_tag} and"
                    f" {sorted(self.unacked)} are outstanding. A made-up tag must not be answered with"
                    " silence, because that would let a phantom ack retire a real message")
        for target in held:
            record = self.unacked.pop(target)
            record["acknowledged"] = acknowledged
            if requeue:
                record["redelivered"] = True
                self.queues[record["queue"]].append(record)
        return []

    def _content(self, channel: int, kind: int, payload: bytes) -> list[bytes]:
        held = self.pending.get(channel)
        require(held is not None, "CONTENT_UNEXPECTED",
                f"a {FRAME_TYPE_NAMES[kind]} frame arrived on channel {channel} with no basic.publish"
                " in front of it: content frames belong to a message whose method frame opened the"
                " sequence")
        if kind == FRAME_HEADER:
            require(held["stage"] == "await-header", "UNEXPECTED_FRAME",
                    f"a second content header arrived on channel {channel}: one message carries exactly"
                    " one header frame")
            header = decode_content_header(payload, where=f"channel {channel} header")
            held["properties"] = header["properties"]
            held["body-size"] = header["body-size"]
            held["stage"] = "await-body" if header["body-size"] else "complete"
            if header["body-size"] > MAX_PENDING_CONTENT:
                raise AmqpRefusal("BODY_SIZE_OUT_OF_DOMAIN",
                                  f"content header promises {header['body-size']} body octets, past the"
                                  f" ZARC bound {MAX_PENDING_CONTENT}")
            if held["stage"] == "complete":
                return self._complete(channel)
            return []
        require(held["stage"] == "await-body", "UNEXPECTED_FRAME",
                f"a body frame arrived on channel {channel} in stage {held['stage']!r}: the content header"
                " must declare the body size first")
        held["collected"] += payload
        require(len(held["collected"]) <= held["body-size"], "BODY_OVERFLOW",
                f"channel {channel} has received {len(held['collected'])} body octets against a declared"
                f" body size of {held['body-size']}: the peer sent more than it promised")
        if len(held["collected"]) == held["body-size"]:
            held["stage"] = "complete"
            return self._complete(channel)
        return []

    def _complete(self, channel: int) -> list[bytes]:
        held = self.pending.pop(channel)
        message = {"exchange": held["exchange"], "routing-key": held["routing-key"],
                   "properties": held["properties"], "body": bytes(held["collected"]),
                   "mandatory": held["mandatory"], "redelivered": False}
        targets = self.router.route(held["exchange"], held["routing-key"])
        out: list[bytes] = []
        matched = False
        for channel_id, tag in sorted(self.consumers):
            queue = self.consumers[(channel_id, tag)]
            if queue not in targets:
                continue
            matched = True
            held = dict(message, queue=queue)
            # The wire name of the field is "consumer-tag", and _issue reads the record
            # by that name, so the record carries it spelled as the protocol spells it.
            held["consumer-tag"] = tag
            if self.qos.get(channel_id, 1) <= len([other for other in self.unacked.values()
                                                   if other["channel"] == channel_id]):
                self.queues[queue].append(held)
                continue
            out += self._issue(channel_id, held, False, "basic.deliver")
        if not matched:
            for queue in targets:
                self.queues[queue].append(dict(message, queue=queue))
            if not targets:
                if message["mandatory"]:
                    self.returns.append(message)
                    out = ([self._method(channel, "basic.return",
                                         {"reply-code": NO_ROUTE_CODE,
                                          "reply-text": "NO_ROUTE - no binding matched the routing key",
                                          "exchange": message["exchange"],
                                          "routing-key": message["routing-key"]})]
                           + encode_message(channel, message["properties"], message["body"],
                                            frame_max=self.frame_max))
                else:
                    self.dropped.append(message)
        return out


def serve(session: Session, transport, *, frame_max: int | None = None,
          header_required: bool = True) -> dict:
    """Drain ``transport`` into ``session`` until the peer closes its write half.

    Returns what the session ended holding, so a test can assert on queues, returns
    and outstanding delivery tags after the socket exchange finishes.
    """
    reader = FrameReader(transport.recv, frame_max=frame_max or session.frame_max,
                         channel_max=session.channel_max)
    frames = 0
    if header_required:
        raw = bytearray()
        while len(raw) < HEADER_OCTETS:
            chunk = transport.recv(HEADER_OCTETS - len(raw))
            require(chunk != b"", "TRANSPORT_CLOSED", "the peer closed before the protocol header")
            raw += chunk
        transport.sendall(session.negotiate_header(bytes(raw)))
        frames += 1
    refused = None
    while True:
        try:
            frame = reader.read_frame()
        except AmqpRefusal as error:
            refused = error if error.reason != "TRANSPORT_CLOSED" else None
            break
        for raw in session.handle(frame):
            transport.sendall(raw)
        frames += 1
    return {"frames": frames, "session": session, "refused": refused}


class Link:
    """The client half of one scripted AMQP connection, over a real socketpair.

    A worker thread runs :class:`Session` on the far end of ``socket.socketpair()``
    so the bytes below genuinely travel through a socket rather than a function
    argument. No port is bound and no process outside this one is contacted.
    """

    def __init__(self, *, frame_max: int = DEFAULT_FRAME_MAX, channel_max: int = DEFAULT_CHANNEL_MAX,
                 virtual_host: str = "/", timeout: float = 5.0) -> None:
        _check_bounds(frame_max, channel_max)
        require(type(timeout) in (int, float) and 0 < timeout <= 60, "TIMEOUT_OUT_OF_DOMAIN",
                f"link timeout {timeout!r}: expected a positive number of seconds up to 60")
        self.frame_max = frame_max
        self.virtual_host = virtual_host
        self._near, self._far = socket.socketpair()
        self._near.settimeout(timeout)
        self._far.settimeout(timeout)
        self.session = Session(frame_max=frame_max, channel_max=channel_max, virtual_host=virtual_host)
        self.reader = FrameReader(self._near.recv, frame_max=frame_max, channel_max=channel_max)
        self.outcome: dict = {}
        self._worker = threading.Thread(target=self._serve, daemon=True)
        self._worker.start()

    def _serve(self) -> None:
        try:
            self.outcome = serve(self.session, self._far)
        except AmqpRefusal as error:
            self.outcome = {"refused": error}
        except Exception as error:  # pragma: no cover - surfaced through self.outcome
            self.outcome = {"refused": error}
        finally:
            try:
                self._far.close()
            except OSError:
                pass

    def send(self, *frames: bytes) -> None:
        require(not frames or all(type(raw) is bytes and raw for raw in frames), "PAYLOAD_TYPE",
                "Link.send takes whole encoded frames as bytes")
        for raw in frames:
            try:
                self._near.sendall(raw)
            except OSError as error:
                raise AmqpRefusal("TRANSPORT_CLOSED", f"the session side stopped reading: {error}") from error

    def _surface(self, error: AmqpRefusal) -> AmqpRefusal:
        """A dead stream is the session's refusal, so report the refusal, not the socket."""
        held = self.outcome.get("refused") if self.outcome else None
        if isinstance(held, AmqpRefusal) and error.reason in ("TRANSPORT_CLOSED", "TRANSPORT_UNAVAILABLE"):
            return held
        return error

    def expect(self, count: int = 1) -> list[dict]:
        _whole(count, 1, 1024, "expect count", "Link", "COUNT_OUT_OF_DOMAIN")
        out = []
        for _ in range(count):
            try:
                frame = self.reader.read_frame()
            except AmqpRefusal as error:
                raise self._surface(error) from None
            if frame["type"] == FRAME_METHOD:
                frame["method"] = decode_method(frame["payload"], where=frame["type_name"])
            elif frame["type"] == FRAME_HEADER:
                frame["header"] = decode_content_header(frame["payload"])
            out.append(frame)
        return out

    def methods(self, count: int = 1) -> list[dict]:
        return [frame["method"] for frame in self.expect(count)]

    def handoff(self) -> dict:
        """The start/tune/open leg, returning the agreed chunk ceiling.

        The header octets and the frame stream share this socket, which is exactly how
        0-9-1 begins: the version negotiation is the first thing on the wire.
        """
        self.send(PROTOCOL_HEADER)
        start = self.methods()[0]
        require(start["name"] == "connection.start", "UNEXPECTED_FRAME",
                f"the session answered the header with {start['name']}")
        self.send(encode_method("connection.start-ok",
                                {"client-properties": {"product": ("S", "ZARC test client"),
                                                       "version": ("s", PROTOCOL_NAME),
                                                       "zarc_synthetic": ("t", True)},
                                 "mechanism": "PLAIN", "response": "\x00guest\x00guest",
                                 "locale": "en_US"},
                                channel=CHANNEL_CONNECTION, frame_max=self.frame_max))
        tune = self.methods()[0]
        require(tune["name"] == "connection.tune", "UNEXPECTED_FRAME",
                f"connection.start-ok was answered by {tune['name']}")
        self.send(encode_method("connection.tune-ok", {"channel-max": tune["args"]["channel-max"],
                                                       "frame-max": tune["args"]["frame-max"],
                                                       "heartbeat": tune["args"]["heartbeat"]},
                                channel=CHANNEL_CONNECTION, frame_max=self.frame_max))
        self.send(encode_method("connection.open", {"virtual-host": self.virtual_host,
                                                    "reserved-1": "", "reserved-2": False},
                               channel=CHANNEL_CONNECTION, frame_max=self.frame_max))
        opened = self.methods()[0]
        require(opened["name"] == "connection.open-ok", "UNEXPECTED_FRAME",
                f"connection.open was answered by {opened['name']}")
        return {"frame-max": tune["args"]["frame-max"], "channel-max": tune["args"]["channel-max"],
                "heartbeat": tune["args"]["heartbeat"], "server-properties": start["args"]["server-properties"],
                "mechanisms": start["args"]["mechanisms"]}

    def open_channel(self, channel: int) -> dict:
        self.send(encode_method("channel.open", {"reserved-1": ""}, channel=channel,
                                frame_max=self.frame_max))
        return self.methods()[0]

    def close(self) -> None:
        try:
            self._near.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        self._worker.join(5.0)
        try:
            self._near.close()
        except OSError:
            pass

    def __enter__(self) -> "Link":
        return self

    def __exit__(self, *exc) -> bool:
        self.close()
        return False


# --------------------------------------------------------------------------- #
# Edition 6 binding: the row is the source of the tuple, never this file
# --------------------------------------------------------------------------- #
#: The row-shape law and the tuple's obligation law are the register's, not this file's. They used to be
#: ``ROW_FIELDS``, ``REQUIRED_ROW_LOSS = ("delivery",)`` and ``REQUIRED_ROW_PRESERVATION = ("meaning",)``
#: here: tables hand-copied from the Edition 6 catalogue row for ``(AMQP, 1.0, vehicle/speed)``, which is
#: why this target could not cite a resolved mapping row. :mod:`.oaif6_binding_seam` now reads them from
#: the pinned corpus at call time and refuses ``MAPPING_ROW_ABSENT`` when the register has no such row.
#: Printed wherever a claim would need a real server: ZARC cannot say a message was
#: queued, so it says what it did not do instead of staying quiet.
NOT_RUN = "NOT_RUN_NO_BROKER_IN_SCOPE"


def bind_edition6_row(row: dict, *, catalogue_row: dict | None = None, factor_for=None) -> dict:
    """Turn an Edition 6 row into the law a frame layer can be held to, or refuse.

    ``row`` is the ledger row. With no ``catalogue_row`` the tuple's loss and obligation sets are read
    from the pinned Edition 6 register through :mod:`.oaif6_binding_seam`, and a tuple the register does
    not state refuses ``MAPPING_ROW_ABSENT``; a caller-supplied copy is checked against that read, since a
    projection keyed to two disagreeing copies is keyed to nothing. ``factor_for`` is the unit
    conversion authority -- the ledger's own -- so no unit rule lives in this module.
    """
    require(type(row) is dict, "ROW_TYPE", f"ledger row is {type(row).__name__}: expected the row dict")
    missing = [name for name in binding_seam.ROW_FIELDS if name not in row]
    require(not missing, "ROW_FIELD_MISSING",
            f"row {row.get('id')!r} states no {missing}: ZARC keys nothing to a row that cannot name its"
            " own tuple")
    require(row["direction"] == "out", "DIRECTION_UNSUPPORTED",
            f"row {row['id']} declares direction {row['direction']!r}: this binding projects outward only,"
            " so an inbound or both-way row must not be cited as its evidence")
    register = binding_seam.catalogue_row_for(row["target"], row["edition"], row["selector"])
    if catalogue_row is not None:
        binding_seam.assert_row_agrees_with_register(catalogue_row, register, require)
    law = binding_seam.obligations(register)
    loss = tuple(row.get("permitted_loss", ()))
    require(loss == law["loss"], "LOSS_NOT_DECLARED",
            f"row {row['id']} permits loss {list(loss)}: the pinned Edition 6 register declares "
            f"{list(law['loss'])} for {(row['target'], row['edition'], row['selector'])}, and ZARC's "
            "framing may only claim an obligation the register itself says a leg cannot discharge")
    preserved = tuple(row.get("required_preservation", ()))
    require(law["mandatory"] <= set(preserved), "PRESERVATION_UNDECLARED",
            f"row {row['id']} preserves {list(preserved)}: the register makes {sorted(law['mandatory'])}"
            " mandatory for this tuple, so a projection that cannot name what it kept has nothing left"
            " to be checked against")
    tag = DATATYPE_TAGS.get(row["datatype"])
    require(tag is not None, "DATATYPE_UNENCODABLE",
            f"row {row['id']} datatype {row['datatype']!r}: ZARC has field-table tags for"
            f" {sorted(DATATYPE_TAGS)} and will not widen a type to the nearest one")
    unit = row["unit"]
    factor = binding_seam.unscaled_unit_factor(unit, factor_for, require)
    return {"schema": "zarc.oaif6-amqp-binding/1", "row_id": row["id"], "target": row["target"],
            "edition": row["edition"], "selector": row["selector"], "member": row["member"],
            "datatype": row["datatype"], "unit": unit, "meaning": row["meaning"],
            "field_tag": tag, "unit_factor": str(factor) if factor is not None else None,
            "declared_loss": list(loss), "required_preservation": list(preserved),
            "exchange": row["selector"], "routing_key": row["selector"], "queue": row["selector"],
            "scope": "ZARC_SYNTHETIC_AMQP_FRAMING_ONLY_NOT_A_BROKER",
            "delivery_evidence": NOT_RUN, "native_protocol_support": "NOT_CONFERRED"}


def edition6_record(binding: dict, value, *, quality: str = "valid",
                    sample_ns: int | None = None) -> dict:
    """The field-table record that crosses the wire, metadata and value in one table.

    Meaning, unit, type and quality ride alongside the value rather than only beside
    the frame, so a consumer decodes them from the bytes instead of trusting a side
    channel.
    """
    require(type(binding) is dict and binding.get("schema") == "zarc.oaif6-amqp-binding/1", "ROW_TYPE",
            "edition6_record needs the dict bind_edition6_row returns")
    require(quality == "valid", "QUALITY_NOT_PROJECTABLE",
            f"quality {quality!r}: a stale, invalid, uncertain or unavailable observation must not be"
            " published as though it were a fresh valid sample, and this layer carries no quality axis of"
            " its own to hold the difference")
    tag = binding["field_tag"]
    kind = FIELD_TAGS[tag][2]
    if kind == "bool":
        require(type(value) is bool, "FIELD_VALUE_TYPE",
                f"row datatype {binding['datatype']} wants a bool, got {type(value).__name__}")
    elif kind == "float":
        # A float row is projected as a float: the integer range check below would refuse
        # 0.5 outright, and the field-table encoder is what holds the finiteness law.
        require(type(value) in (int, float) and not isinstance(value, bool), "FIELD_VALUE_TYPE",
                f"row datatype {binding['datatype']} wants a number, got {type(value).__name__}")
    else:
        lo, hi = FIELD_RANGES.get(tag, (0, 2**64 - 1))
        _whole(value, lo, hi, "edition 6 value", binding["row_id"], "FIELD_VALUE_RANGE")
    record = {"meaning": ("s", binding["meaning"]), "unit": ("s", binding["unit"]),
              "datatype": ("s", binding["datatype"]), "quality": ("s", quality),
              "value": (tag, value), "selector": ("s", binding["selector"]),
              "member": ("s", binding["member"])}
    if sample_ns is not None:
        record["sample-ns"] = ("T", sample_ns)
    return record


def edition6_body(binding: dict, value, *, quality: str = "valid", sample_ns: int | None = None) -> bytes:
    """The message body bytes for one projected value: the record, field-table encoded."""
    return encode_field_table(edition6_record(binding, value, quality=quality, sample_ns=sample_ns),
                              where=f"edition 6 {binding['row_id']}")


def edition6_exchange(row: dict, value, *, catalogue_row: dict | None = None, factor_for=None,
                      quality: str = "valid", sample_ns: int | None = None,
                      exchange_type: str = "topic", mandatory: bool = True,
                      frame_max: int = DEFAULT_FRAME_MAX,
                      properties: dict | None = None) -> dict:
    """Publish one Edition 6 value through ZARC's own AMQP framing and read it back.

    The whole leg runs over a ``socket.socketpair()`` inside the calling process:
    protocol header, connection handshake, channel.open, exchange and queue
    declaration, binding, QoS, ``basic.publish`` with its content header and body
    frames, then ``basic.get`` and ``basic.ack``. The returned report says which
    obligations survived the trip and names ``delivery`` as the one that did not,
    because there is no server to confirm it.
    """
    binding = bind_edition6_row(row, catalogue_row=catalogue_row, factor_for=factor_for)
    body = edition6_body(binding, value, quality=quality, sample_ns=sample_ns)
    wire = dict(properties or {})
    wire.setdefault("content-type", "application/x-zarc-oaif6-amqp")
    wire.setdefault("delivery-mode", 1)
    wire.setdefault("app-id", "zarc.oaif6_amqp_frames")
    channel = 1
    reports: dict = {"sent": [], "received": [], "decoded": {}}
    with Link(frame_max=frame_max, virtual_host=binding["selector"]) as link:
        reports["negotiated"] = link.handoff()
        reports["sent"].append(link.open_channel(channel))
        link.send(encode_method("exchange.declare",
                                {"reserved-1": 0, "exchange": binding["exchange"],
                                 "type": exchange_type, "passive": False, "durable": False,
                                 "auto-delete": False, "internal": False, "no-wait": False,
                                 "arguments": {"oaif.row": ("s", binding["row_id"]),
                                               "oaif.edition": ("s", binding["edition"]),
                                               "zarc.broker": ("V", None)}},
                                channel=channel, frame_max=frame_max))
        reports["received"].append(link.methods()[0]["name"])
        link.send(encode_method("queue.declare",
                                {"reserved-1": 0, "queue": binding["queue"], "passive": False,
                                 "durable": False, "exclusive": True, "auto-delete": False,
                                 "no-wait": False, "arguments": {"unit": ("s", binding["unit"])}},
                                channel=channel, frame_max=frame_max))
        reports["received"].append(link.methods()[0]["name"])
        link.send(encode_method("queue.bind",
                                {"reserved-1": 0, "queue": binding["queue"],
                                 "exchange": binding["exchange"], "routing-key": binding["routing_key"],
                                 "no-wait": False, "arguments": {}},
                                channel=channel, frame_max=frame_max))
        reports["received"].append(link.methods()[0]["name"])
        link.send(encode_method("basic.qos",
                                {"prefetch-size": 0, "prefetch-count": 10, "global": False},
                                channel=channel, frame_max=frame_max))
        reports["received"].append(link.methods()[0]["name"])
        link.send(*publish_sequence(channel, binding["exchange"], binding["routing_key"], wire, body,
                                    frame_max=frame_max, mandatory=mandatory))
        link.send(encode_method("basic.get", {"reserved-1": 0, "queue": binding["queue"], "no-ack": False},
                                channel=channel, frame_max=frame_max))
        got = link.expect(1)[0]["method"]
        require(got["name"] == "basic.get-ok", "UNEXPECTED_FRAME",
                f"basic.get was answered by {got['name']}")
        header = link.expect(1)[0]["header"]
        body_frames = []
        remaining = header["body-size"]
        while remaining:
            frame = link.expect(1)[0]
            require(frame["type"] == FRAME_BODY, "UNEXPECTED_FRAME",
                    f"a {frame['type_name']} frame interrupted the content body on channel {channel}")
            body_frames.append(frame["payload"])
            remaining -= len(frame["payload"])
        link.send(encode_method("basic.ack", {"delivery-tag": got["args"]["delivery-tag"],
                                             "multiple": False},
                                channel=channel, frame_max=frame_max))
        received = b"".join(body_frames)
        decoded, used = decode_field_table(received, 0, where="received body")
        require(used == len(received), "ARG_TRAILING",
                "the received body carries trailing octets past its field table")
        reports["decoded"] = decoded
        reports["get"] = got
        reports["header"] = header
        reports["frames_read"] = link.reader.frames_read
        state = link.session
    held, arrived, declared = reports["decoded"], header["properties"], dict(properties or {})
    checks = {name: held.get(name, (None, None))[1] for name in ("meaning", "unit", "datatype", "quality",
                                                                "value", "selector", "member")}
    report = {"schema": "zarc.oaif6-amqp-exchange/1", "row_id": binding["row_id"],
              "target": binding["target"], "edition": binding["edition"],
              "selector": binding["selector"], "member": binding["member"],
              "datatype": binding["datatype"], "unit": binding["unit"], "meaning": binding["meaning"],
              "projected_value": value, "decoded_value": checks["value"],
              "value_tag": held.get("value", (None, None))[0],
              "body_frame_count": len(body_frames), "body_octets": len(body),
              "received_octets": len(received), "body_sha256": hashlib.sha256(received).hexdigest(),
              "negotiated_frame_max": reports["negotiated"]["frame-max"],
              "content_properties": header["properties"],
              "preserved": {"meaning": checks["meaning"] == row["meaning"],
                            "unit": checks["unit"] == row["unit"],
                            "type": checks["datatype"] == row["datatype"]
                            and held.get("value", (None, None))[0] == binding["field_tag"],
                            "quality": checks["quality"] == quality,
                            "value": checks["value"] == value,
                            "selector": checks["selector"] == row["selector"],
                            "properties": all(n in arrived and arrived[n] == v for n, v in declared.items())},
              "declared_loss": list(binding["declared_loss"]),
              "loss_reason": ("delivery: nothing outside this process confirmed that a message was"
                              " queued, routed, delivered or acknowledged, because no server is in scope"),
              "delivery_confirmed": False, "delivery_evidence": NOT_RUN,
              "queue_backlog_after_ack": len(state.queues[binding["queue"]]),
              "outstanding_acks": sorted(state.unacked),
              "returned": len(state.returns),
              "transport": {"kind": "socket.socketpair", "in_process": True,
                            "external_peer": "NONE", "frames_read_by_client": reports["frames_read"]},
              "scope": binding["scope"], "tier_ceiling": "SYNTHETIC_EXCHANGE",
              "acceptance": "NOT RUN", "delivery": "NOT RUN",
              "native_protocol_support": "NOT_CONFERRED", "independent_peer": "NOT_ESTABLISHED"}
    require(all(report["preserved"].values()), "PRESERVATION_FAILED",
            f"the round trip lost {sorted(k for k, v in report['preserved'].items() if not v)}:"
            f" the row's tuple and the caller's named properties {sorted(declared)} are the obligations,"
            " and a framing layer that cannot carry all of them does not get to report the row as projected")
    return report


def edition6_exchange_for_tuple(target: str, edition: str, selector: str, value, *, quality: str = "valid",
                               sample_ns: int | None = None, exchange_type: str = "topic",
                               properties: dict | None = None) -> dict:
    """Project one value for a tuple the register states, refusing before any byte is formed.

    Unlike :func:`edition6_exchange` the row is not an argument: :func:`.oaif6_binding_seam.amqp_row_for`
    resolves ``(target, edition, selector)`` against the pinned Edition 6 register and the
    interoperability ledger, so a tuple the authority does not state refuses ``MAPPING_ROW_ABSENT``
    instead of binding to a copy this file used to keep from memory. The unit law arrives with the
    resolution as the ledger's own callable, which is what keeps "no conversion is admissible from this
    unit" the register's claim rather than a pair of unit strings written down here.
    """
    resolved = binding_seam.amqp_row_for(target, edition, selector)
    return edition6_exchange(resolved["row"], value, catalogue_row=resolved["authority_row"],
                             factor_for=resolved["unit_authority"], quality=quality,
                             sample_ns=sample_ns, exchange_type=exchange_type, properties=properties)
