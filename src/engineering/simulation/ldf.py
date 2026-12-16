# SPDX-License-Identifier: Apache-2.0
"""Strict selected LIN 2.2 LDF importer; unsupported grammar fails admission.

This is a deliberately bounded subset, not a complete LDF implementation.
No electrical, independent-peer or production acceptance is inferred.
"""
from decimal import Decimal
import hashlib
import re

from .lin import ChecksumMode, FrameProfile, ScheduleSlot
from .lin_cluster import ClusterBinding, LinCluster

_TOKEN = re.compile(r'\s+|//[^\n]*|/\*[\s\S]*?\*/|"2\.2"|0[xX][0-9a-fA-F]+|[0-9]+(?:\.[0-9]+)?|[A-Za-z_][A-Za-z_0-9]*|[{}:;,=]')
_NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]{0,63}\Z')
_UINT = re.compile(r'(?:0[xX][0-9a-fA-F]+|[0-9]+)\Z')


class _Parser:
    def __init__(self, source):
        if not isinstance(source, bytes) or not 1 <= len(source) <= 65536:
            raise ValueError("invalid LDF size")
        try:
            raw = source.decode("ascii")
        except UnicodeError as exc:
            raise ValueError("unsupported LDF encoding") from exc
        self.tokens = []
        pos = 0
        while pos < len(raw):
            m = _TOKEN.match(raw, pos)
            if not m:
                raise ValueError("unsupported LDF token")
            token = m.group()
            pos = m.end()
            if not token.isspace() and not token.startswith(("//", "/*")):
                if len(token) > 64 or len(self.tokens) >= 16384:
                    raise ValueError("LDF token limit")
                self.tokens.append(token)
        self.i = 0

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self, expected=None):
        token = self.peek()
        if token is None or (expected is not None and token != expected):
            raise ValueError("unsupported or incomplete LDF structure")
        self.i += 1
        return token

    def name(self):
        token = self.take()
        if not _NAME.fullmatch(token):
            raise ValueError("invalid LDF name")
        return token

    def uint(self, maximum):
        token = self.take()
        if not _UINT.fullmatch(token):
            raise ValueError("expected unsigned integer")
        value = int(token, 16 if token.lower().startswith("0x") else 10)
        if value > maximum:
            raise ValueError("LDF integer outside selected profile")
        return value

    def decimal(self):
        token = self.take()
        if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6})?", token):
            raise ValueError("invalid LDF decimal")
        return Decimal(token)

    def ns(self):
        value = self.decimal() * 1000000
        self.take("ms")
        if value != value.to_integral_value() or not 0 < value < 2**63:
            raise ValueError("invalid selected timing")
        return int(value)

    def names(self):
        result = [self.name()]
        while self.peek() == ",":
            self.take(",")
            result.append(self.name())
        if len(result) != len(set(result)):
            raise ValueError("duplicate node")
        return tuple(result)


def import_ldf(source, *, expected_sha256):
    """Import selected unconditional frames, scalar signals and cyclic schedules.

    All frame definitions, signal assignments, initial values and schedules
    are retained. Diagnostic/event/sporadic frames and optional extensions
    are rejected, rather than stripped. A caller must supply a trusted pin.
    """
    if not isinstance(source, bytes) or hashlib.sha256(source).hexdigest() != expected_sha256:
        raise ValueError("LDF fingerprint mismatch")
    p = _Parser(source)
    p.take("LIN_description_file")
    p.take(";")
    for field in ("LIN_protocol_version", "LIN_language_version"):
        p.take(field)
        p.take("=")
        p.take('"2.2"')
        p.take(";")
    p.take("LIN_speed")
    p.take("=")
    baud = p.decimal() * 1000
    p.take("kbps")
    p.take(";")
    if baud != baud.to_integral_value() or not 1000 <= baud <= 20000:
        raise ValueError("unsupported LIN speed")
    baud = int(baud)
    p.take("Nodes")
    p.take("{")
    p.take("Master")
    p.take(":")
    master = p.name()
    p.take(",")
    timebase = p.ns()
    p.take(",")
    jitter = p.ns()
    p.take(";")
    p.take("Slaves")
    p.take(":")
    slaves = p.names()
    p.take(";")
    p.take("}")
    nodes = (master, *slaves)
    if len(set(nodes)) != len(nodes) or len(nodes) > 64 or jitter >= timebase:
        raise ValueError("invalid selected LIN node timing")
    signals = {}
    p.take("Signals")
    p.take("{")
    while p.peek() != "}":
        name = p.name()
        p.take(":")
        width = p.uint(64)
        p.take(",")
        if width == 0:
            raise ValueError("zero-width signal")
        initial = p.uint((1 << width) - 1)
        p.take(",")
        publisher = p.name()
        p.take(",")
        subscribers = p.names()
        p.take(";")
        if (name in signals or len(signals) >= 512 or publisher in subscribers
                or not {publisher, *subscribers} <= set(nodes)):
            raise ValueError("invalid signal allocation")
        signals[name] = (width, initial, publisher, subscribers)
    p.take("}")
    frames, assigned, ids = {}, set(), set()
    p.take("Frames")
    p.take("{")
    while p.peek() != "}":
        name = p.name()
        p.take(":")
        fid = p.uint(59)
        p.take(",")
        publisher = p.name()
        p.take(",")
        length = p.uint(8)
        profile = FrameProfile(fid, length, ChecksumMode.ENHANCED)
        p.take("{")
        if name in frames or fid in ids or publisher not in nodes:
            raise ValueError("invalid frame allocation")
        positions, recipients, occupied = {}, set(), set()
        initial = 0
        while p.peek() != "}":
            signal = p.name()
            p.take(",")
            offset = p.uint(63)
            p.take(";")
            if signal not in signals or signal in assigned:
                raise ValueError("unknown or multiply assigned signal")
            width, value, owner, subs = signals[signal]
            bits = set(range(offset, offset + width))
            if owner != publisher or offset + width > 8 * length or occupied & bits:
                raise ValueError("overlapping or incompatible signal layout")
            occupied.update(bits)
            assigned.add(signal)
            recipients.update(subs)
            positions[signal] = offset
            initial |= value << offset
        p.take("}")
        if not positions:
            raise ValueError("empty frame")
        ids.add(fid)
        frames[name] = (ClusterBinding(profile, publisher, tuple(sorted(recipients))),
                        positions, initial.to_bytes(length, "little"))
    p.take("}")
    if not frames or assigned != set(signals):
        raise ValueError("untranslated signal inventory")
    schedules, scheduled = {}, set()
    p.take("Schedule_tables")
    p.take("{")
    while p.peek() != "}":
        name = p.name()
        p.take("{")
        slots = []
        while p.peek() != "}":
            frame = p.name()
            p.take("delay")
            duration = p.ns()
            p.take(";")
            if frame not in frames or duration % timebase or len(slots) >= 1024:
                raise ValueError("unsupported schedule slot")
            profile = frames[frame][0].profile
            # Nominal 34 header bits + ten bits per data/checksum byte.
            # 1.4x nominal frame time is a conservative admission bound;
            # this is not physical timing verification.
            if duration * baud * 10 < (34 + 10 * (profile.length + 1)) * 14 * 10**9:
                raise ValueError("schedule below selected frame time bound")
            slots.append(ScheduleSlot(profile, duration))
            scheduled.add(frame)
        p.take("}")
        if name in schedules or not slots or len(schedules) >= 64:
            raise ValueError("invalid schedule inventory")
        schedules[name] = tuple(slots)
    p.take("}")
    if p.peek() is not None or not schedules or scheduled != set(frames):
        raise ValueError("unsupported or untranslated LDF content")
    return {"source_sha256": expected_sha256, "baud": baud, "timebase_ns": timebase,
            "jitter_ns": jitter, "controller": master, "nodes": nodes,
            "signals": signals, "frames": frames, "schedules": schedules,
            "cluster": LinCluster(master, nodes, (row[0] for row in frames.values())),
            "physical_verification": "NOT RUN"}
