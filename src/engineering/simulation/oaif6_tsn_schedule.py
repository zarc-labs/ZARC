# SPDX-License-Identifier: Apache-2.0
"""An 802.1Qbv-style gate control list, modelled and encoded for one Edition 6 tuple.

Why this file exists. The Edition 6 catalogue declares the tuple
``("TSN", "OAIF TSN subset 1", "Speed")`` -- member ``stream``, datatype ``uint16``, unit ``1``,
meaning ``sample``, loss ``schedule`` -- and until now nothing in ``engineering.simulation`` resolved
it: the interoperability ledger carries `E6I-30-TSN` at `DECLARATION` with `implementation: null` and
the reason `INTEROP_UNSUPPORTED`. What the repository did have is a *verifier*:
:mod:`engineering.simulation.tsn_linux` reads a `tc -j qdisc show` observation of an already-allocated
interface and compares it, field by field, against a schedule the caller already holds. That is a
platform observation. It never builds a schedule and never encodes one, so it cannot back this
projection, and the ledger says so. This module supplies the missing half: the schedule model and the
byte encoding, keyed to the registered tuple through the read-only Edition 6 seam.

What "keyed to the tuple" means here. :func:`resolve_tsn_row` asks the bound authority -- through
:func:`engineering.simulation.oaif6_binding_seam.catalogue_row_for` -- for the register's own row,
compares it against the committed ledger row for the same triple, and refuses rather than proceeding
when the two copies disagree, when the row is absent, or when the row's member/datatype/unit are not
the shape this module can honestly project. No tuple field is restated as a local constant: a register
that changes changes this module's answer. An unregistered triple refuses ``MAPPING_ROW_ABSENT`` (the
authority's own token, carried with the tuple that produced it), and an unbound seam refuses
``LEDGER_SEAM_UNBOUND`` before anything is read.

The law this module enforces, and the shape it encodes. A gate control list is a base time, a cycle
time and an ordered list of entries, each entry a (gate-state bitmask, time-interval length) pair.
Two arithmetics hold it together: the entry intervals are each at least one nanosecond, and their sum
must equal the declared cycle time exactly -- a list that under- or over-runs the cycle is refused with
``SCHEDULE_DOES_NOT_TILE_CYCLE``, naming the shortfall in nanoseconds, because a gate list that does
not tile its cycle has no defined behaviour at the wrap point and encoding one would be a fiction. The
byte layout is the little-endian analogue of the fields :mod:`tsn_linux` verifies -- an entry is
``<qI``: the signed 64-bit time-interval length first, then the 32-bit gate-state bitmask bounded by
the ``0..0xffffffff`` rule in ``tsn_linux.py:13-18`` -- and a stream is ``<BQQH`` (wire version, base
time, cycle time, entry count) followed by ``entry_count`` entries. :class:`GateControlListReader`
reassembles that stream from arbitrarily split buffers, which is what makes the encoding a stream
codec rather than a fixed-size blob: a short buffer yields ``STREAM_TRUNCATED`` or ``ENTRY_TRUNCATED``,
never a guessed entry.

What a pass here does not establish. Nothing is installed, transmitted or observed. No ``tc`` is
invoked, no interface is allocated, no NIC, switch, talker or listener is contacted, no clock
discipline (802.1AS) is modelled, no guard band, sendSlope or frame preemption is represented, and no
latency, jitter or bandwidth figure is produced anywhere in this file. That is not a gap to close later
either: the register declares this tuple's loss as ``schedule``, so the very thing a schedule would
certify is what the row admits the projection does not carry -- a timing or latency claim is not
available for this tuple even in principle. The honest ceiling for what follows is
``SYNTHETIC_EXCHANGE``: ZARC encodes a schedule to bytes and reads its own bytes back, and the far end
of that exchange is ZARC. ``VIRTUAL_WIRE_EVIDENCE`` is not claimable here, and LANGUAGE.md:46 (mapping
acceptance confers no native protocol support) and README.md:19 (serialization and transport need
separate evidence) are unchanged by anything in this module. See :data:`NOT_RUN`,
:data:`NOT_ESTABLISHED`, :data:`NOT_CONFERRED` and :data:`OBSERVED_ON`, which every report returned
here carries verbatim.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any, Iterable

from . import oaif6_binding_seam as binding_seam

#: The family this module speaks, and the triple the Edition 6 catalogue declares for it. Spelled as
#: data, never assumed: every one of these is checked against the register on every call.
FAMILY = "TSN"
REQUIRED_MEMBER = "stream"
REQUIRED_DATATYPE = "uint16"
REQUIRED_UNIT = "1"

# --------------------------------------------------------------------------- fail-closed vocabulary
#: Nothing was installed or transmitted: the schedule is modelled in this process only.
NOT_RUN = "NOT RUN_SCHEDULE_MODELLED_ONLY_NO_TC_NO_INTERFACE"
#: The target never ran, so its behaviour is not established by anything in this module.
NOT_ESTABLISHED = "TARGET_BEHAVIOUR_NOT_ESTABLISHED_NO_SCHEDULE_INSTALLED_OR_TRANSMITTED"
#: LANGUAGE.md:46 -- encoding a gate list confers no 802.1Qbv/802.1AS support.
NOT_CONFERRED = "NOT_CONFERRED"
#: The row's declared loss is the schedule, so no timing figure is admissible from this projection.
TIMING_CLAIM = "NOT_AVAILABLE_DECLARED_LOSS_SCHEDULE"
#: Same token the ledger's projection rows carry: synthetic input, no target observed.
OBSERVED_ON = "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET"
#: The peer in any exchange of these bytes is ZARC's own decoder, not an 802.1 implementation.
PEER_IDENTITY = "ZARC_OWN_DECODER_NOT_AN_IEEE_802_1_IMPLEMENTATION"

#: Scope sentence for the ledger row: the projection census requires a canonical fail-closed token.
SCOPE_LIMITATION = (
    "Model and encoder only: this module builds and byte-encodes an 802.1Qbv-style gate control list "
    "keyed to the register row, and reads its own bytes back. No tc invocation, no interface, no NIC, "
    "switch, talker or listener is contacted, so schedule installation and transmission are NOT RUN and "
    f"target behaviour is NOT_ESTABLISHED; observed_on is {OBSERVED_ON}. The row's declared loss is the "
    f"schedule itself, so no latency or timing claim is available from this projection at any tier; "
    f"native protocol support is {NOT_CONFERRED}.")


class TsnRefusal(ValueError):
    """Every rejection this module makes, carrying a machine-readable reason token."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def require(condition: bool, reason: str, detail: str) -> None:
    """Refuse with a named reason; never a bare KeyError, TypeError or a silent default."""
    if not condition:
        raise TsnRefusal(reason, detail)


# --------------------------------------------------------------------------- field bounds and layout
#: Signed 64-bit interval ceiling, the width of the ``time_interval_on`` field this module encodes.
MAX_NANOS = 2**63 - 1
#: Base and cycle times travel as unsigned 64-bit, matching the ``base_time``/``cycle_time`` the
#: read-only verifier compares at ``tsn_linux.py:55-56``.
MAX_TIME_NS = 2**64 - 1
#: The gate-state field is 32 bits, the bound ``tsn_linux.py:13-18`` applies to an observed gatemask.
MAX_GATE_STATES = 0xffffffff
#: IEEE 802.1Q gate states name at most 32 traffic classes; a bit outside that set is a typo, not a class.
MAX_CLASSES = 32
#: tc-taprio refuses an empty schedule and a list this module cannot bound is not worth decoding.
MIN_ENTRIES = 1
MAX_ENTRIES = 256
#: The uint16 payload the register's datatype for this tuple admits.
MAX_SAMPLE = 0xffff

#: ``<qI`` -- time-interval length (signed 64-bit ns) then 32-bit gate states, little-endian.
ENTRY_FORMAT = "<qI"
#: ``<BQQH`` -- wire version, base time, cycle time, entry count.
STREAM_FORMAT = "<BQQH"
WIRE_VERSION = 1
#: Measured from the formats with ``struct.calcsize``: 12 octets per entry, 19 in the header.
ENTRY_SIZE = struct.calcsize(ENTRY_FORMAT)
STREAM_HEADER_SIZE = struct.calcsize(STREAM_FORMAT)
#: A reader bound: a full list plus one header, so a runaway buffer is refused, not absorbed.
MAX_STREAM_BYTES = STREAM_HEADER_SIZE + MAX_ENTRIES * ENTRY_SIZE

#: The reason tokens this module is defined to emit, listed so a test can enumerate coverage of them.
REFUSAL_TOKENS = ("ENTRY_COUNT_UNSUPPORTED", "ENTRY_INTERVAL_INVALID", "ENTRY_INTERVAL_TYPE",
                  "ENTRY_LIST_EMPTY", "ENTRY_LIST_TYPE", "ENTRY_TYPE", "GATE_STATE_TYPE",
                  "LEDGER_ROW_ABSENT", "MEMBER_UNSUPPORTED", "REGISTER_LOSS_UNDECLARED",
                  "SAMPLE_RANGE", "SAMPLE_TYPE", "SCHEDULE_DOES_NOT_TILE_CYCLE", "STREAM_TRAILING_BYTES",
                  "STREAM_TRUNCATED", "STREAM_TYPE", "ENTRY_TRUNCATED", "STREAM_BUFFER_OVERSIZED",
                  "STREAM_VERSION_UNSUPPORTED", "UNIT_UNSUPPORTED", "DATATYPE_UNSUPPORTED",
                  "CHUNK_SIZE_INVALID", "DIRECTION_UNSUPPORTED", "ROW_DISAGREES_WITH_REGISTER",
                  "TUPLE_INCOMPLETE")


def stream_length(entry_count: int) -> int:
    """Total octets of a stream carrying ``entry_count`` entries: header plus 12 octets each."""
    return STREAM_HEADER_SIZE + entry_count * ENTRY_SIZE


# --------------------------------------------------------------------------- the entry
@dataclass(frozen=True)
class GateEntry:
    """One gate control list entry: a gate-state bitmask held for ``interval_ns`` nanoseconds."""

    gate_states: int
    interval_ns: int

    def __post_init__(self) -> None:
        # Validating here rather than in a factory means an entry built by hand cannot bypass the law.
        require(type(self.gate_states) is int, "GATE_STATE_TYPE",
                f"gate states {self.gate_states!r} is not an int: a bitmask is a bit pattern, so a "
                "string or float spelling is refused rather than parsed")
        require(0 <= self.gate_states <= MAX_GATE_STATES, "GATE_STATE_TYPE",
                f"gate states {self.gate_states} is outside 0..{MAX_GATE_STATES}: the encoded field is "
                "32 bits, the width the read-only verifier bounds an observed gatemask to")
        require(type(self.interval_ns) is int, "ENTRY_INTERVAL_TYPE",
                f"interval {self.interval_ns!r} is not an int: a non-integer time-interval length cannot "
                "be packed and is not guessed at")
        require(self.interval_ns >= 1, "ENTRY_INTERVAL_INVALID",
                f"interval {self.interval_ns} ns is not positive: an entry that lasts no time has no "
                "gate state to hold, so 0 and every negative value are refused here")
        require(self.interval_ns <= MAX_NANOS, "ENTRY_INTERVAL_INVALID",
                f"interval {self.interval_ns} ns exceeds the signed 64-bit field ({MAX_NANOS})")

    def to_dict(self) -> dict[str, Any]:
        """The entry in the field names ``tsn_linux.verify`` compares against an observation."""
        return {"index": None, "cmd": "S", "gatemask": self.gate_states,
                "interval": self.interval_ns}


def gate_entry(gate_states: int, interval_ns: int) -> GateEntry:
    """One entry, spelled as a call so a schedule reads as a list of intentions."""
    return GateEntry(gate_states, interval_ns)


# --------------------------------------------------------------------------- the list
class GateControlList:
    """A base time, a cycle time, and entries that must tile that cycle exactly.

    The cycle is *declared*, not derived. That is the whole reason this class is not
    :class:`engineering.simulation.tsn_gate.GateSchedule`, whose cycle is the sum of its durations by
    construction: a model that derives the cycle cannot express -- or refuse -- a list that does not fit
    a cycle someone else announced, and the schedule this tuple loses is precisely that contract.
    """

    def __init__(self, entries: Iterable[GateEntry], *, base_time_ns: int, cycle_time_ns: int) -> None:
        require(type(entries) is tuple, "ENTRY_LIST_TYPE",
                f"entries {type(entries).__name__}: a gate list is an ordered tuple, because the order "
                "is the schedule and a set would silently reorder it")
        require(len(entries) >= MIN_ENTRIES, "ENTRY_LIST_EMPTY",
                "an empty gate control list has no cycle to tile and no gate state to hold: refusing "
                f"instead of emitting a {STREAM_HEADER_SIZE}-octet header with nothing behind it")
        require(len(entries) <= MAX_ENTRIES, "ENTRY_COUNT_UNSUPPORTED",
                f"{len(entries)} entries exceeds the bound {MAX_ENTRIES} this module encodes a count "
                "field for")
        for position, entry in enumerate(entries):
            require(type(entry) is GateEntry, "ENTRY_TYPE",
                    f"position {position} is {entry!r}, not a GateEntry: a schedule of unvalidated "
                    "pairs would encode whatever it was handed")
        require(type(base_time_ns) is int, "ENTRY_INTERVAL_TYPE",
                f"base time {base_time_ns!r} is not an int: ns is the unit the encoded field carries, "
                "so a float start is refused rather than rounded")
        require(0 <= base_time_ns <= MAX_TIME_NS, "ENTRY_INTERVAL_INVALID",
                f"base time {base_time_ns} is outside the unsigned 64-bit field")
        require(type(cycle_time_ns) is int, "ENTRY_INTERVAL_TYPE",
                f"cycle time {cycle_time_ns!r} is not an int")
        require(1 <= cycle_time_ns <= MAX_NANOS, "ENTRY_INTERVAL_INVALID",
                f"cycle time {cycle_time_ns} is outside 1..{MAX_NANOS} ns")
        self.entries: tuple[GateEntry, ...] = tuple(entries)
        self.base_time_ns = base_time_ns
        self.cycle_time_ns = cycle_time_ns
        self.total_ns = sum(entry.interval_ns for entry in self.entries)
        self.tiling_delta_ns = self.cycle_time_ns - self.total_ns
        require(self.tiling_delta_ns == 0, "SCHEDULE_DOES_NOT_TILE_CYCLE",
                f"entries sum to {self.total_ns} ns against a declared cycle of {self.cycle_time_ns} ns "
                f"({self.tiling_delta_ns:+d} ns): the gate list must tile the cycle exactly, since the "
                "last entry closing early leaves the cycle tail undefined and overrunning it cannot be "
                "encoded in a cycle that has already ended")

    @property
    def entry_count(self) -> int:
        return len(self.entries)

    @property
    def classes(self) -> int:
        """The number of traffic classes the masks can name: one bit per class, 32 at most."""
        highest = 0
        for entry in self.entries:
            highest |= entry.gate_states
        return max(1, highest.bit_length()) if highest else 1

    def open_intervals(self) -> tuple[tuple[int, int], ...]:
        """Per class, the nanoseconds its gate is open in one cycle -- an allocation count, not a bound.

        Deliberately not a latency figure: the row's loss is ``schedule``, so this says how much of the
        cycle a class was given, which is arithmetic on the list, and says nothing about when a frame
        on a target would leave.
        """
        totals: dict[int, int] = {}
        for entry in self.entries:
            for cls in range(min(entry.gate_states.bit_length(), MAX_CLASSES)):
                if entry.gate_states & (1 << cls):
                    totals[cls] = totals.get(cls, 0) + entry.interval_ns
        return tuple((cls, totals.get(cls, 0)) for cls in range(self.classes))

    def to_dict(self) -> dict[str, Any]:
        """The list in the field names a read-only ``tc`` observation would report."""
        return {"base_time": self.base_time_ns, "cycle_time": self.cycle_time_ns,
                "cmd": "S", "entries": [dict(entry.to_dict(), index=index)
                                        for index, entry in enumerate(self.entries)]}


def gate_control_list(entries: tuple[GateEntry, ...], *, base_time_ns: int,
                      cycle_time_ns: int) -> GateControlList:
    """Build the list, refusing a schedule whose entries do not tile the declared cycle."""
    return GateControlList(entries, base_time_ns=base_time_ns, cycle_time_ns=cycle_time_ns)


# --------------------------------------------------------------------------- the encoder
def encode_entry(entry: GateEntry) -> bytes:
    """Pack one entry: little-endian signed 64-bit interval length, then 32-bit gate states."""
    require(type(entry) is GateEntry, "ENTRY_TYPE",
            f"cannot encode {entry!r}: only a validated GateEntry may reach the packer")
    return struct.Struct(ENTRY_FORMAT).pack(entry.interval_ns, entry.gate_states)


def encode_stream_header(schedule: GateControlList) -> bytes:
    """Pack the stream header: version, base time, cycle time, entry count."""
    return struct.Struct(STREAM_FORMAT).pack(WIRE_VERSION, schedule.base_time_ns,
                                             schedule.cycle_time_ns, schedule.entry_count)


def encode_gate_control_list(schedule: GateControlList) -> bytes:
    """Encode a whole list as a byte stream: header, then ``entry_count`` 12-octet entries."""
    require(type(schedule) is GateControlList, "ENTRY_TYPE",
            f"cannot encode {type(schedule).__name__}: pass a gate_control_list(...) result")
    require(schedule.entry_count <= MAX_ENTRIES, "ENTRY_COUNT_UNSUPPORTED",
            f"{schedule.entry_count} entries does not fit the 16-bit count field")
    head = encode_stream_header(schedule)
    body = b"".join(encode_entry(entry) for entry in schedule.entries)
    require(len(head) + len(body) == stream_length(schedule.entry_count), "ENTRY_COUNT_UNSUPPORTED",
            f"encoded {len(head) + len(body)} octets for {schedule.entry_count} entries, expected "
            f"{stream_length(schedule.entry_count)}: a self-inconsistent length is a codec bug, so it "
            "stops here instead of producing a stream the reader would truncate")
    return head + body


def encode_speed_sample(value: int) -> bytes:
    """Encode the tuple's payload: one uint16 sample, unscaled, as the register's unit ``1`` requires."""
    require(type(value) is int, "SAMPLE_TYPE",
            f"sample {value!r} is not an int: the register declares datatype {REQUIRED_DATATYPE} for "
            f"{(FAMILY, 'OAIF TSN subset 1', 'Speed')}, so a float spelling is refused not truncated")
    require(0 <= value <= MAX_SAMPLE, "SAMPLE_RANGE",
            f"sample {value} is outside uint16 (0..{MAX_SAMPLE}): widening it would be a datatype claim "
            "the register does not make")
    return struct.pack("<H", value)


# --------------------------------------------------------------------------- the decoders
def decode_entry(raw: bytes, offset: int = 0) -> GateEntry:
    """Read one entry from ``raw[offset:offset+12]``, refusing a window that is short."""
    require(type(raw) is bytes, "STREAM_TYPE", f"expected bytes, got {type(raw).__name__}")
    require(len(raw) - offset >= ENTRY_SIZE, "ENTRY_TRUNCATED",
            f"entry at offset {offset} has {len(raw) - offset} of {ENTRY_SIZE} octets: a partial entry "
            "is refused rather than completed by guesswork")
    interval_ns, gate_states = struct.Struct(ENTRY_FORMAT).unpack_from(raw, offset)
    return GateEntry(gate_states, interval_ns)


def frame_length(raw: bytes) -> int:
    """Total octets the stream beginning at ``raw`` needs, read from its own header.

    This is the reader's question, so it is separable from the whole-buffer decode: an incomplete header
    body is *pending*, not malformed, and only a bad version or an impossible count is a refusal here.
    """
    require(type(raw) is bytes, "STREAM_TYPE", f"expected bytes, got {type(raw).__name__}")
    require(len(raw) >= STREAM_HEADER_SIZE, "STREAM_TRUNCATED",
            f"stream is {len(raw)} octets, too short for the {STREAM_HEADER_SIZE}-octet header")
    version, _base_time, _cycle_time, entry_count = struct.Struct(STREAM_FORMAT).unpack_from(raw)
    require(version == WIRE_VERSION, "STREAM_VERSION_UNSUPPORTED",
            f"wire version {version} is not the {WIRE_VERSION} this module encodes: reading an unknown "
            "layout as a known one invents entries")
    require(MIN_ENTRIES <= entry_count <= MAX_ENTRIES, "ENTRY_COUNT_UNSUPPORTED",
            f"declared entry count {entry_count} is outside {MIN_ENTRIES}..{MAX_ENTRIES}")
    return stream_length(entry_count)


def decode_stream_header(raw: bytes) -> dict[str, int]:
    """Read the 19-octet header, refusing a short buffer and an unknown wire version."""
    total = frame_length(raw)
    version, base_time, cycle_time, entry_count = struct.Struct(STREAM_FORMAT).unpack_from(raw)
    require(len(raw) >= total, "STREAM_TRUNCATED",
            f"header declares {entry_count} entries ({total} octets) but only {len(raw)} arrived: the "
            f"stream stops at a real boundary, so the missing {total - len(raw)} octets are named rather "
            "than padded")
    return {"version": version, "base_time_ns": base_time, "cycle_time_ns": cycle_time,
            "entry_count": entry_count}


def decode_gate_control_list(raw: bytes) -> dict[str, Any]:
    """Decode exactly one complete stream, re-checking the tiling law the encoder insisted on."""
    header = decode_stream_header(raw)
    expected = stream_length(header["entry_count"])
    require(len(raw) == expected, "STREAM_TRAILING_BYTES",
            f"stream is {len(raw)} octets for {header['entry_count']} entries, expected {expected}: a "
            "trailing tail is another frame or a corruption, and neither is silently dropped")
    entries = tuple(decode_entry(raw, STREAM_HEADER_SIZE + index * ENTRY_SIZE)
                    for index in range(header["entry_count"]))
    schedule = gate_control_list(entries, base_time_ns=header["base_time_ns"],
                                 cycle_time_ns=header["cycle_time_ns"])
    return {"schema": "zarc.oaif6-tsn-schedule/1", "wire_version": header["version"],
            "base_time_ns": schedule.base_time_ns, "cycle_time_ns": schedule.cycle_time_ns,
            "entry_count": schedule.entry_count, "total_ns": schedule.total_ns,
            "tiling_delta_ns": schedule.tiling_delta_ns, "classes": schedule.classes,
            "entries": entries, "octets": len(raw), "stream": raw}


class GateControlListReader:
    """A stream-splitting reader: feed arbitrary chunks, get whole decoded lists back in order.

    Existence proof for the framing the header provides: the same bytes handed over one octet at a time
    must yield the same schedule as the whole buffer, which is what makes the encoder a stream codec.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._pending = 0
        self.complete: list[dict[str, Any]] = []

    @property
    def buffered_octets(self) -> int:
        return len(self._buffer)

    def feed(self, chunk: bytes) -> list[dict[str, Any]]:
        """Append ``chunk`` and return every stream that is now complete, oldest first."""
        require(type(chunk) is bytes, "STREAM_TYPE", f"expected bytes, got {type(chunk).__name__}")
        self._buffer += chunk
        require(len(self._buffer) <= MAX_STREAM_BYTES, "STREAM_BUFFER_OVERSIZED",
                f"buffer holds {len(self._buffer)} octets, over the {MAX_STREAM_BYTES} this module will "
                "ever frame: a reader that grows without bound turns a lost boundary into a leak")
        ready: list[dict[str, Any]] = []
        while True:
            if len(self._buffer) < STREAM_HEADER_SIZE:
                break
            probe = bytes(self._buffer)
            total = frame_length(probe)
            if len(self._buffer) < total:
                self._pending = total - len(self._buffer)
                break
            frame = bytes(self._buffer[:total])
            del self._buffer[:total]
            ready.append(decode_gate_control_list(frame))
        self.complete += ready
        return ready

    def close(self) -> None:
        """Refuse a stream that ended mid-frame instead of discarding the tail quietly."""
        require(not self._buffer, "STREAM_TRUNCATED",
                f"{len(self._buffer)} octets remain after the last complete stream "
                f"(waiting on {self._pending}): an unterminated frame is a truncated one")


# --------------------------------------------------------------------------- the register read
def resolve_tsn_row(target: str, edition: str, selector: str) -> dict[str, Any]:
    """Resolve one triple through the bound register and return the row this module may project.

    Every semantic field of the answer is the authority's: the member, datatype, unit, meaning, loss and
    mandatory sets are read here and nowhere else, so the module cannot drift from the catalogue it
    claims to implement. Refusals are the seam's own reason tokens, carried with the tuple that provoked
    them, so a caller learns which authority said no.
    """
    require(bool(target) and bool(edition) and bool(selector), "TUPLE_INCOMPLETE",
            f"tuple {(target, edition, selector)}: the register is keyed by three non-empty strings")
    try:
        ledger = binding_seam.ledger_authority()
        authority = binding_seam.catalogue_row_for(target, edition, selector)
        ledger.assert_no_mandatory_loss(authority, f"{target} {edition} {selector}")
        members = binding_seam.ledger_rows(target, edition, selector)
    except binding_seam.SeamRefusal as refusal:
        raise TsnRefusal(refusal.reason, f"while resolving {(target, edition, selector)}: "
                                         f"{refusal}") from refusal
    catalogue_rows_in_ledger = [row for row in members if row.get("kind") == "catalogue"]
    require(len(catalogue_rows_in_ledger) == 1, "LEDGER_ROW_ABSENT",
            f"the interoperability ledger carries {len(catalogue_rows_in_ledger)} catalogue rows for "
            f"{(target, edition, selector)}: exactly one must exist before a schedule is keyed to it")
    declared = catalogue_rows_in_ledger[0]
    drift = binding_seam.row_drift_from_register(authority, declared)
    require(not drift, "ROW_DISAGREES_WITH_REGISTER",
            f"the ledger row {declared.get('id')!r} and the pinned register disagree on {list(drift)}: "
            "a schedule keyed to two copies of one tuple is keyed to nothing")
    obligations = binding_seam.obligations(authority)
    require(bool(obligations["loss"]), "REGISTER_LOSS_UNDECLARED",
            f"the register declares no loss for {(target, edition, selector)}; a gate list is a clock "
            "contract, and a loss-free tuple would turn this projection into a timing claim the row "
            "never authorised")
    require("schedule" in obligations["loss"], "REGISTER_LOSS_UNDECLARED",
            f"row declares loss {list(obligations['loss'])}: this module models a schedule, so a row "
            "that does not admit losing the schedule cannot be backed by a model of one")
    require(authority["member"] == REQUIRED_MEMBER, "MEMBER_UNSUPPORTED",
            f"the register declares member {authority['member']!r} for {(target, edition, selector)}; a "
            f"talker gate list describes a {REQUIRED_MEMBER}, and no other member is projected here")
    require(authority["datatype"] == REQUIRED_DATATYPE, "DATATYPE_UNSUPPORTED",
            f"the register declares datatype {authority['datatype']!r}; this module encodes the payload "
            f"as {REQUIRED_DATATYPE}, so any other datatype refuses rather than widening the field")
    require(authority["unit"] == REQUIRED_UNIT, "UNIT_UNSUPPORTED",
            f"the register declares unit {authority['unit']!r}; only the dimensionless {REQUIRED_UNIT} "
            "spelling may pass through this projection unscaled")
    # The unit law is the authority's own: unit '1' converts to itself at exactly 1 and to nothing else.
    try:
        factor = binding_seam.unscaled_unit_factor(authority["unit"], ledger.conversion_factor, require)
    except TsnRefusal:
        raise
    except binding_seam.SeamRefusal as refusal:
        raise TsnRefusal(refusal.reason, f"while checking unit {authority['unit']!r} for "
                                         f"{(target, edition, selector)}: {refusal}") from refusal
    require(str(factor) == "1", "UNIT_UNSUPPORTED",
            f"unit {authority['unit']!r} to itself yields {factor}: a projected sample that is scaled on "
            "its way through would no longer be the register's value")
    return {"schema": "zarc.oaif6-tsn-tuple/1", "tuple": [target, edition, selector],
            "row_id": declared["id"], "member": authority["member"],
            "datatype": authority["datatype"], "unit": authority["unit"],
            "meaning": authority["meaning"], "declared_loss": list(obligations["loss"]),
            "mandatory": sorted(obligations["mandatory"]), "direction": declared["direction"],
            "reference_cases": list(declared.get("reference_cases", [])),
            "unit_scaling": "NONE_UNIT_ONE_PASSES_UNSCALED", "timing_claim": TIMING_CLAIM}


# --------------------------------------------------------------------------- the projection
def edition6_schedule_for_tuple(target: str, edition: str, selector: str, entries: tuple[GateEntry, ...],
                                *, base_time_ns: int, cycle_time_ns: int,
                                sample: int | None = None) -> dict[str, Any]:
    """Build, encode and re-read an 802.1Qbv-style gate list for one registered Edition 6 tuple.

    The one call that is both halves of the claim at once: it resolves the triple through the register
    (:func:`resolve_tsn_row`), refuses a list that does not tile its cycle
    (:func:`gate_control_list`), emits the bytes (:func:`encode_gate_control_list`, and
    :func:`encode_speed_sample` when a ``sample`` is given), and immediately reads its own stream back
    (:func:`decode_gate_control_list`) so the report states a re-parsed schedule rather than the object it
    was handed. It installs nothing and transmits nothing; the tokens below are the answer's scope, not
    decoration around a stronger claim.
    """
    row = resolve_tsn_row(target, edition, selector)
    require(row["direction"] == "out", "DIRECTION_UNSUPPORTED",
            f"row {row['row_id']} declares direction {row['direction']!r}: this module projects a talker "
            "schedule outbound, and an inbound row would need a listener model it does not have")
    schedule = gate_control_list(entries, base_time_ns=base_time_ns, cycle_time_ns=cycle_time_ns)
    stream = encode_gate_control_list(schedule)
    payload = None if sample is None else encode_speed_sample(sample)
    reparsed = decode_gate_control_list(stream)
    require(reparsed["octets"] == len(stream), "STREAM_TRAILING_BYTES",
            f"re-parsed {reparsed['octets']} of {len(stream)} octets: the stream this module wrote did "
            "not read back as itself")
    require(reparsed["tiling_delta_ns"] == 0, "SCHEDULE_DOES_NOT_TILE_CYCLE",
            "the decoded list no longer tiles its cycle, which means the encoding moved a field")
    try:
        admitted = binding_seam.admission(target, edition, selector, "out")
    except binding_seam.SeamRefusal as refusal:
        admitted = {"admitted": False, "reason": refusal.reason, "evidence_tier": None,
                    "row_id": None, "detail": str(refusal)}
    return {"schema": "zarc.oaif6-tsn-schedule-exchange/1", "family": FAMILY,
            "tuple": row["tuple"], "row_id": row["row_id"], "member": row["member"],
            "datatype": row["datatype"], "unit": row["unit"], "meaning": row["meaning"],
            "declared_loss": row["declared_loss"], "mandatory": row["mandatory"],
            "direction": row["direction"], "schedule": schedule, "entries": schedule.entries,
            "base_time_ns": schedule.base_time_ns, "cycle_time_ns": schedule.cycle_time_ns,
            "entry_count": schedule.entry_count, "total_ns": schedule.total_ns,
            "tiling_delta_ns": schedule.tiling_delta_ns, "classes": schedule.classes,
            "open_intervals": schedule.open_intervals(), "stream": stream,
            "stream_octets": len(stream), "stream_hex": stream.hex(),
            "expected_stream_octets": stream_length(schedule.entry_count),
            "sample": sample, "sample_octets": None if payload is None else len(payload),
            "sample_stream": payload, "decoded": reparsed, "reentry": reparsed["entries"],
            "reader_round_trip": reparse_with_reader(stream), "admission": admitted,
            "authority": binding_seam.authority_state(), "binding_surface": "REAL_IMPLEMENTATION",
            "fixture_status": "SHIPPED_SRC_CODE_NOT_A_TEST_FIXTURE",
            "evidence_ceiling": "SYNTHETIC_EXCHANGE", "peer_identity": PEER_IDENTITY,
            "timing_claim": TIMING_CLAIM, "latency_claim": "NOT_AVAILABLE",
            "jitter_claim": "NOT_AVAILABLE", "schedule_installation": NOT_RUN,
            "transmission": NOT_RUN, "target_behaviour": NOT_ESTABLISHED,
            "native_protocol_support": NOT_CONFERRED, "observed_on": OBSERVED_ON,
            "scope_limitation": SCOPE_LIMITATION}


def reparse_with_reader(stream: bytes, chunk: int = 1) -> dict[str, Any]:
    """Feed ``stream`` to :class:`GateControlListReader` in ``chunk``-sized pieces and report the result.

    Used by the projection so the stream-splitting claim is made by executed code: a whole-buffer decode
    proves the layout, feeding it proves the framing.
    """
    require(chunk >= 1, "CHUNK_SIZE_INVALID", f"chunk {chunk} is not a positive octet count")
    reader = GateControlListReader()
    produced: list[dict[str, Any]] = []
    for start in range(0, len(stream), chunk):
        produced += reader.feed(stream[start:start + chunk])
    reader.close()
    require(len(produced) == 1, "STREAM_TRUNCATED",
            f"feeding {len(stream)} octets in {chunk}-octet chunks yielded {len(produced)} streams")
    return produced[0]


__all__ = ["ENTRY_FORMAT", "ENTRY_SIZE", "FAMILY", "GateControlList", "GateControlListReader", "GateEntry",
           "MAX_CLASSES", "MAX_ENTRIES", "MAX_GATE_STATES", "MAX_NANOS", "MAX_SAMPLE", "MAX_STREAM_BYTES",
           "MAX_TIME_NS", "MIN_ENTRIES", "NOT_CONFERRED", "NOT_ESTABLISHED", "NOT_RUN", "OBSERVED_ON",
           "PEER_IDENTITY", "REFUSAL_TOKENS", "REQUIRED_DATATYPE", "REQUIRED_MEMBER", "REQUIRED_UNIT",
           "SCOPE_LIMITATION", "STREAM_FORMAT", "STREAM_HEADER_SIZE", "TIMING_CLAIM",
           "TsnRefusal", "decode_entry", "decode_gate_control_list", "decode_stream_header",
           "edition6_schedule_for_tuple", "encode_entry", "encode_gate_control_list",
           "encode_speed_sample", "encode_stream_header", "frame_length", "gate_control_list",
           "gate_entry", "reparse_with_reader", "require", "resolve_tsn_row", "stream_length"]
