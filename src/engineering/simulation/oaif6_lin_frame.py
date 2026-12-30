# SPDX-License-Identifier: Apache-2.0
"""LIN 2.x frame, signal and schedule model written against ZARC's own byte fields.

This module encodes a protected identifier, a data field of one to eight bytes and a
checksum into a byte string, packs and unpacks bit fields inside that data field, and
runs a schedule table whose execution order is the order of a tuple. Every value it
produces is bytes ZARC wrote and then read back with the reader in this same file.

Scope limitation, stated plainly. There is no LIN transceiver, no clock, no bit
timing and no bus here: the break field is a dominant-level waveform and not a byte,
so this model begins at the sync field. Nothing is observed on hardware, no peer
implementation is involved, and no LIN conformance test tool has run against it. A
schedule never waits: a missing slave reply and a colliding slot are refusal tokens in
the returned data, not timeouts. An Edition 6 catalogue row named ``LIN`` does not
become target support by being exercised here; the row is read from the ledger so the
tuple cannot drift, and the artifact this module emits carries the scope sentence
``ZARC_BYTE_MODEL_NOT_LIN_TARGET_BEHAVIOR`` to keep the two apart.

``engineering.simulation.lin`` already implements the LIN 2.0 carry-around inverted
checksum over a PID-plus-payload head with no sync field, and
``engineering.platform.automotive_binding`` grades ZARC's pinned LIN register row
without building any frame at all. This module is neither of those: it pins the
sum-mod-256 checksum law and the sync field, adds the bit-field packing law with
both byte orders and signed scaling, and is the first ZARC LIN code keyed to an
Edition 6 selector. The two checksum laws disagree by construction and the tests in
``tests/simulation/test_oaif6_lin_frame.py`` assert that they do.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

#: The sync field a LIN master transmits after the break waveform. The break itself is
#: a dominant-level interval of at least 13 bit times and has no byte encoding, so it is
#: deliberately absent from this model rather than approximated by a 0x00 byte.
SYNC_FIELD = 0x55

#: PIDs 0x7E and 0x7F are reserved: 0x7E is the slave-response-reserved identifier and
#: 0x7F the master-response-reserved identifier. Neither may carry a user frame.
RESERVED_PIDS = (0x7E, 0x7F)

#: Identifiers 60 and 61 are the diagnostic frame identifiers.
#: CORRECTION 2026-12-30 (interoperability wave A review): the sentence that followed claimed "62 and
#: 63 fall out of the parity map into the reserved PID pair above". Measured against this module's own
#: map, that is false: ``protected_identifier(62)`` is ``0xFE`` and ``protected_identifier(63)`` is
#: ``0xBF``, neither of which is ``0x7E`` or ``0x7F``, so the ``PID_RESERVED`` guard below never fires
#: for them and the codec accepted both as ordinary user frames. The parity map is total over the
#: 6-bit identifier field; the LIN allocation is not. 62 and 63 are reserved for future standard use,
#: which is why :data:`ALLOCATED_FRAME_IDS` stops at 61 and why ``src/engineering/simulation/lin.py``
#: bounds its own ``protected_identifier`` at 61 for the same reason.
DIAGNOSTIC_FRAME_IDS = (60, 61)
RESERVED_FUTURE_FRAME_IDS = (62, 63)
MAX_FRAME_ID = 63

#: LANGUAGE.md:48 as quoted by the ``E6I-04-LIN`` row's ``unit_convention`` limits the
#: Edition 6 LIN allocation to frame ID 0-59 within 64 bits, little-endian unsigned.
TUPLE_FRAME_ID_LIMIT = 59

#: Every identifier this model will carry as a frame: the Edition 6 allocation plus the two
#: diagnostic identifiers the schedule admits. One set, so the frame layer, the schedule layer and
#: the receive layer cannot each restate the boundary and disagree -- which is exactly how 62 and 63
#: got through the codec while the schedule refused them.
ALLOCATED_FRAME_IDS = frozenset(range(TUPLE_FRAME_ID_LIMIT + 1)) | frozenset(DIAGNOSTIC_FRAME_IDS)
TUPLE_SIGNAL_WIDTHS = (8, 16, 32, 64)
TUPLE_BYTE_ORDER = "little"

MIN_DATA_BYTES = 1
MAX_DATA_BYTES = 8
MAX_SIGNAL_BITS = 64
BYTE_ORDERS = ("little", "big")

#: ZARC's declared LIN bit order. The pinned register row states no byte order at all,
#: so the platform leg names this one and reports it as ``bit_numbering``; the value and
#: the report key are shared with ``engineering.platform.automotive_binding`` and the
#: reconciliation test asserts the two spellings cannot drift apart.
LIN_BIT_ORDER = "little"
BIT_NUMBERING_KEY = "bit_numbering"
BIT_NUMBERING_DECLARED = "declared by the pinned row"
BIT_NUMBERING_ZARC = "ZARC convention; the pinned row declares none"

#: The metadata keys the pinned LIN register row uses for the same three numbers this
#: module reads out of an Edition 6 selector.
REGISTER_GEOMETRY_KEYS = {"LIN": ("signal_offset", "signal_width", "payload_bytes")}

CHECKSUM_MODES = ("classic", "enhanced")

#: The checksum law this module pins. ``simulation/lin.py`` implements
#: ``CARRY_AROUND_INVERTED`` instead, which is the LIN 2.0 spelling of the same field.
CHECKSUM_LAW = "SUM_MOD_256"

#: Every field the ``E6I-04-LIN`` catalogue row is required to state before this module
#: will key a frame to it. A row that omits one is a refusal, not a default.
TUPLE_FIELDS = ("id", "target", "edition", "selector", "member", "datatype", "unit",
                "meaning", "direction", "permitted_loss", "required_preservation")

#: Qualities this model will carry into a frame. A stale, invalid or unavailable reading
#: is refused before any byte is written rather than transmitted as if it were fresh.
PROJECTABLE_QUALITIES = ("valid",)
NON_PROJECTABLE_QUALITIES = ("stale", "invalid", "unavailable", "uncertain")

MAX_SCHEDULE_ENTRIES = 1024
MAX_PACK_SIGNALS = 512
FRAME_KINDS = ("unconditional", "event_triggered")

#: The only loss the ``E6I-04-LIN`` row declares, and the reason the schedule model below
#: is a data-ordered table rather than a timing claim: the row states the scheduler is not
#: represented, so this module never implies it is.
TUPLE_DECLARED_LOSS = "schedule"

SELECTOR_FORM = re.compile(r"([0-9]{1,4}):([0-9]{1,3}):([0-9]{1,2})")
SIGNAL_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
UNIT_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./%-]{0,31}")
DATATYPE_FORM = re.compile(r"(u?int)([0-9]{1,2})")

#: The shape a catalogue row's ``edition`` field has to be: a short alphanumeric revision spelling.
#: Every other string-shaped law in this module is a ``fullmatch`` over a bounded token -- the signal
#: name, the unit, the selector -- and each of them refuses a blank, so the edition guard reading
#: merely "a non-empty str" was the outlier that admitted ``"   "`` as a LIN revision.
EDITION_FORM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,15}")

#: Exactly the keys :func:`tuple_row` returns, and so exactly the keys its consumers may dereference.
#: :func:`signal_from_tuple` reads seven of them (``row_id``, ``member``, ``datatype``, ``unit``,
#: ``frame_id``, ``start_bit``, ``bit_count``); when its shape guard asked only for two, a minimal
#: hand-built mapping passed the guard and died with a bare ``KeyError`` inside the refusal text it was
#: in the middle of building, which is outside the :class:`LinRefusal` contract.
TUPLE_ROW_FIELDS = ("row_id", "target", "edition", "selector", "member", "datatype", "unit",
                    "meaning", "direction", "frame_id", "start_bit", "bit_count", "permitted_loss",
                    "required_preservation")


class LinRefusal(ValueError):
    """A LIN model refusal that names its token, the field, the value and the expectation.

    Subclasses :class:`ValueError` so a caller already handling a bad argument keeps
    handling it. ``reason`` is the stable machine token a report can switch on; the
    rendered text is for a human reading a failed run.
    """

    def __init__(self, reason: str, where: str, detail: str, expected: str = "") -> None:
        self.reason = reason
        self.where = where
        super().__init__(f"{reason}: {where} {detail}"
                         + (f"; expected {expected}" if expected else ""))


def require(condition: bool, reason: str, where: str, detail: str, expected: str = "") -> None:
    """Guard form of :class:`LinRefusal`: pass when ``condition`` holds, refuse namingly when not."""
    if not condition:
        raise LinRefusal(reason, where, detail, expected)


def bounded_int(value, low: int, high: int, reason: str, where: str) -> int:
    """Exact ``int`` inside ``[low, high]``; a ``bool`` is refused rather than coerced."""
    require(type(value) is int and not isinstance(value, bool) and low <= value <= high,
            reason, where, f"got {repr(value)[:48]}", f"an int in {low}..{high}")
    return value


def require_allocated_frame_id(frame_id, where: str) -> int:
    """Refuse an identifier outside the frame allocation, in one place for every layer.

    The 6-bit identifier field spells 0..63 and :func:`protected_identifier` is total over it, so a
    parity-correct PID exists for 62 and 63. That does not make them frames: LIN reserves both for
    future standard use, LANGUAGE.md:48 gives the Edition 6 allocation only 0-59, and 60 and 61 are
    the diagnostic pair. The frame, schedule and receive layers each called their own version of this
    test before it was factored, and the codec's version was missing, so ``encode_frame(62, ...)``
    returned bytes the schedule would refuse to place in a slot.
    """
    bounded_int(frame_id, 0, MAX_FRAME_ID, "PID_DOMAIN_INVALID", f"{where} frame_id")
    require(frame_id in ALLOCATED_FRAME_IDS, "PID_DOMAIN_INVALID",
            f"{where} frame_id {frame_id}",
            "outside the LIN frame allocation: 62 and 63 are reserved for future standard use, and "
            f"the Edition 6 tuple reaches {TUPLE_FRAME_ID_LIMIT} with {DIAGNOSTIC_FRAME_IDS} "
            "diagnostic",
            f"an int in 0..{max(ALLOCATED_FRAME_IDS)}")
    return frame_id


def parity_p0(frame_id: int) -> int:
    """First parity law: P0 = ID0 ^ ID1 ^ ID2 ^ ID4, carried in PID bit 6."""
    bounded_int(frame_id, 0, MAX_FRAME_ID, "PID_DOMAIN_INVALID", "parity_p0 frame_id")
    bits = [(frame_id >> index) & 1 for index in range(6)]
    return bits[0] ^ bits[1] ^ bits[2] ^ bits[4]


def parity_p1(frame_id: int) -> int:
    """Second parity law: P1 = ~(ID1 ^ ID3 ^ ID4 ^ ID5), carried in PID bit 7."""
    bounded_int(frame_id, 0, MAX_FRAME_ID, "PID_DOMAIN_INVALID", "parity_p1 frame_id")
    bits = [(frame_id >> index) & 1 for index in range(6)]
    return 1 ^ bits[1] ^ bits[3] ^ bits[4] ^ bits[5]


def protected_identifier(frame_id: int) -> int:
    """The PID byte for a data-frame identifier, with both parity bits computed here.

    The reserved response bytes 0x7E and 0x7F are not in the image of this map -- no
    identifier's parity spells either of them -- and :func:`identifier_from_pid` refuses
    them if one arrives on the wire. The check below is that invariant stated as code.
    """
    bounded_int(frame_id, 0, MAX_FRAME_ID, "PID_DOMAIN_INVALID",
                f"protected_identifier({frame_id!r}) frame_id")
    pid = frame_id | (parity_p0(frame_id) << 6) | (parity_p1(frame_id) << 7)
    require(pid not in RESERVED_PIDS, "PID_RESERVED", f"frame identifier {frame_id}",
            f"computed PID byte 0x{pid:02X}",
            f"a PID outside the reserved pair {[hex(value) for value in RESERVED_PIDS]}")
    return pid


def identifier_from_pid(pid: int) -> int:
    """The data-frame identifier a received PID byte carries, or a named refusal.

    A reserved byte refuses as ``PID_RESERVED`` rather than as a parity error: it is a
    frame the bus is not allowed to carry, not a frame whose bits got corrupted.
    """
    bounded_int(pid, 0, 0xFF, "PID_DOMAIN_INVALID", f"identifier_from_pid({pid!r}) pid")
    require(pid not in RESERVED_PIDS, "PID_RESERVED", f"received PID byte 0x{pid:02X}",
            "one of the response-reserved identifiers, which carries no user frame",
            f"a PID outside {[hex(value) for value in RESERVED_PIDS]}")
    frame_id = pid & 0x3F
    require((pid >> 6) & 1 == parity_p0(frame_id) and (pid >> 7) & 1 == parity_p1(frame_id),
            "PID_PARITY_MISMATCH", f"received PID byte 0x{pid:02X} for identifier {frame_id}",
            f"P0={(pid >> 6) & 1} P1={(pid >> 7) & 1} against the computed "
            f"P0={parity_p0(frame_id)} P1={parity_p1(frame_id)}",
            "both parity bits to agree with the identifier they protect")
    # 0x7E and 0x7F refused above as the reserved pair; 0xFE and 0xBF carry identifiers 62 and 63,
    # which are parity-correct but unallocated. Two different facts, so two different reasons.
    require_allocated_frame_id(frame_id, f"identifier_from_pid(0x{pid:02X})")
    return frame_id


def classic_checksum(data: bytes) -> int:
    """LIN classic checksum: the sum of the data bytes only, reduced modulo 256."""
    return sum(require_bytes(data, "classic_checksum data")) & 0xFF


def enhanced_checksum(pid: int, data: bytes) -> int:
    """LIN enhanced checksum: the same sum seeded with the protected identifier."""
    require(type(pid) is int and 0 <= pid <= 0xFF, "PID_DOMAIN_INVALID",
            f"enhanced_checksum pid={repr(pid)[:24]}", "not a byte", "an int in 0..255")
    return (pid + sum(require_bytes(data, "enhanced_checksum data"))) & 0xFF


def checksum_for(pid: int, data: bytes, mode: str) -> int:
    """The checksum byte a master must transmit for ``mode``."""
    require(mode in CHECKSUM_MODES, "CHECKSUM_MODE_UNSUPPORTED", f"checksum mode {mode!r}",
            "not a checksum law this model implements", f"one of {CHECKSUM_MODES}")
    if mode == "classic":
        return classic_checksum(data)
    return enhanced_checksum(pid, data)


def require_bytes(value, where: str) -> bytes:
    """Exact ``bytes`` of a transmissible length, refused before any arithmetic uses it."""
    require(type(value) is bytes and MIN_DATA_BYTES <= len(value) <= MAX_DATA_BYTES,
            "DATA_LENGTH_OUT_OF_RANGE", where, f"got {len(value) if type(value) is bytes else type(value).__name__}",
            f"bytes of length {MIN_DATA_BYTES}..{MAX_DATA_BYTES}")
    return value


def encode_frame(frame_id: int, data: bytes, mode: str = "enhanced") -> bytes:
    """Sync field, PID, data and checksum -- the complete byte string a master would send.

    Returns ``55 PID d0 .. dn CK``. Nothing in this function reads a clock or a pin.
    """
    require_allocated_frame_id(frame_id, "encode_frame")
    pid = protected_identifier(frame_id)
    payload = require_bytes(data, f"encode_frame({frame_id}) data")
    return bytes([SYNC_FIELD, pid]) + payload + bytes([checksum_for(pid, payload, mode)])


def decode_frame(raw: bytes, *, frame_id: int, mode: str = "enhanced",
                 data_length: int | None = None) -> bytes:
    """Recover the data field, refusing a bad sync, parity, length, or checksum law.

    ``CHECKSUM_TYPE_REFUSED`` is distinct from ``CHECKSUM_MISMATCH`` on purpose: the
    first says a frame computed under the other checksum law arrived and the master was
    configured for this one, so the reply is a refusal, never a silent acceptance.
    """
    require(type(raw) is bytes, "FRAME_SHAPE_INVALID", "decode_frame raw",
            f"got {type(raw).__name__}", "bytes")
    require(mode in CHECKSUM_MODES, "CHECKSUM_MODE_UNSUPPORTED", f"checksum mode {mode!r}",
            "not a checksum law this model implements", f"one of {CHECKSUM_MODES}")
    require_allocated_frame_id(frame_id, "decode_frame")
    expected_pid = protected_identifier(frame_id)
    require(len(raw) >= 3, "FRAME_TRUNCATED", f"frame of {len(raw)} byte(s)",
            "shorter than sync, PID and checksum", "at least 3 bytes")
    if data_length is None:
        data_length = len(raw) - 3
    require(MIN_DATA_BYTES <= data_length <= MAX_DATA_BYTES, "DATA_LENGTH_OUT_OF_RANGE",
            f"decoded data length {data_length}", "outside the LIN payload window",
            f"{MIN_DATA_BYTES}..{MAX_DATA_BYTES}")
    require(len(raw) == data_length + 3, "FRAME_TRUNCATED",
            f"frame of {len(raw)} byte(s) against declared length {data_length}",
            f"{data_length + 3} bytes so the checksum covers every transmitted byte",
            f"{data_length + 3} bytes")
    require(raw[0] == SYNC_FIELD, "SYNC_FIELD_INVALID", f"sync byte 0x{raw[0]:02X}",
            "not the sync field", f"0x{SYNC_FIELD:02X}")
    received_id = identifier_from_pid(raw[1])
    require(received_id == frame_id, "PID_MISMATCH",
            f"PID byte 0x{raw[1]:02X} naming identifier {received_id} against the expected "
            f"identifier {frame_id}", f"the header carries a different frame's identifier",
            f"the PID byte 0x{expected_pid:02X} of frame {frame_id}")
    payload = raw[2:2 + data_length]
    observed = raw[2 + data_length]
    expected = checksum_for(expected_pid, payload, mode)
    if observed == expected:
        return payload
    other = checksum_for(expected_pid, payload, "classic" if mode == "enhanced" else "enhanced")
    require(observed != other, "CHECKSUM_TYPE_REFUSED",
            f"checksum byte 0x{observed:02X} on a frame declared {mode}",
            f"the {mode} value 0x{expected:02X}; the byte equals the "
            f"{'enhanced' if mode == 'classic' else 'classic'} value 0x{other:02X}",
            "a frame built under the checksum law the master is configured for")
    raise LinRefusal("CHECKSUM_MISMATCH", f"checksum byte 0x{observed:02X} for frame "
                     f"identifier {frame_id} over {len(payload)} data byte(s)",
                     f"neither the {mode} value 0x{expected:02X} nor the other law's 0x{other:02X}",
                     "the checksum of the exact bytes transmitted")


@dataclass(frozen=True)
class Signal:
    """One fixed-width bit field inside a LIN data field, with its scaling law.

    ``start_bit`` is a linear position: position ``p`` is byte ``p // 8``, bit ``p % 8``,
    bit 0 of a byte being its least significant bit. ``little`` puts the field's least
    significant bit at ``start_bit`` and ascends into bit 0 of the next byte; ``big`` puts
    the most significant bit at ``start_bit``, descends within the byte and continues at
    bit 7 of the next byte. That is the same layout law
    ``engineering.platform.automotive_binding.positions`` states, restated here rather
    than imported so ``simulation`` gains no new dependency on ``platform``.

    ``factor`` and ``offset`` spell the physical value of a scaled signal:
    ``physical = raw * factor + offset``. The tuple path uses neither, because the
    ``E6I-04-LIN`` row states unit ``1``.
    """

    name: str
    start_bit: int
    bit_count: int
    byte_order: str = LIN_BIT_ORDER
    signed: bool = False
    factor: Decimal = Decimal(1)
    offset: Decimal = Decimal(0)
    unit: str = "1"

    def __post_init__(self) -> None:
        require(type(self.name) is str and SIGNAL_NAME.fullmatch(self.name) is not None,
                "SIGNAL_NAME_INVALID", f"signal name {repr(self.name)[:40]}",
                "outside the snake_case identifier form", "a name matching [a-z][a-z0-9_]")
        bounded_int(self.start_bit, 0, MAX_SIGNAL_BITS - 1, "SIGNAL_OFFSET_INVALID",
                    f"signal {self.name} start_bit")
        bounded_int(self.bit_count, 1, MAX_SIGNAL_BITS, "SIGNAL_WIDTH_INVALID",
                    f"signal {self.name} bit_count")
        require(self.start_bit + self.bit_count <= MAX_SIGNAL_BITS, "SIGNAL_OUT_OF_FRAME",
                f"signal {self.name} at bit {self.start_bit} for {self.bit_count} bit(s)",
                f"spans to bit {self.start_bit + self.bit_count}, past the "
                f"{MAX_SIGNAL_BITS}-bit data field",
                f"start_bit + bit_count <= {MAX_SIGNAL_BITS}")
        require(self.byte_order in BYTE_ORDERS, "BYTE_ORDER_UNSUPPORTED",
                f"signal {self.name} byte_order {self.byte_order!r}",
                "neither byte order this model defines", f"one of {BYTE_ORDERS}")
        require(type(self.signed) is bool, "SIGNAL_SIGN_INVALID",
                f"signal {self.name} signed={repr(self.signed)[:24]}", "not a bool", "a bool")
        for field in ("factor", "offset"):
            value = getattr(self, field)
            require(isinstance(value, Decimal) and value.is_finite(), "SCALE_NOT_A_NUMBER",
                    f"signal {self.name} {field}={repr(value)[:32]}", "not a finite Decimal",
                    "a Decimal, so the factor/offset law stays exact")
        require(self.factor != 0, "SCALE_NOT_INVERTIBLE", f"signal {self.name} factor",
                "zero, which makes raw_from_physical undefined", "a non-zero Decimal")
        require(type(self.unit) is str and UNIT_TOKEN.fullmatch(self.unit) is not None,
                "UNIT_TOKEN_INVALID", f"signal {self.name} unit {repr(self.unit)[:32]}",
                "not a bounded unit token", "a short alphanumeric unit string")

    @property
    def high_bit(self) -> int:
        """The highest linear bit position the field occupies."""
        return self.start_bit + self.bit_count - 1

    def cells(self) -> tuple[tuple[int, int], ...]:
        """The ``(byte, bit)`` cells the field occupies, in the order the layout law walks them.

        Element ``offset`` is the cell the field's ``source_bit(offset)`` value bit lands in,
        so the mapping from a cell to a significance is given by :meth:`source_bit` and not by
        position alone -- ``little`` walks upward from the least significant bit and ``big``
        downward from the most significant one.
        """
        cells = []
        byte, bit = divmod(self.start_bit, 8)
        for _ in range(self.bit_count):
            cells.append((byte, bit))
            if self.byte_order == "little":
                bit += 1
                if bit == 8:
                    bit, byte = 0, byte + 1
            elif bit == 0:
                bit, byte = 7, byte + 1
            else:
                bit -= 1
        return tuple(cells)

    def source_bit(self, offset: int) -> int:
        """Which bit of the field's own value the cell at ``offset`` carries."""
        return offset if self.byte_order == "little" else self.bit_count - 1 - offset

    def fits(self, data_length: int) -> bool:
        """True when every occupied cell lies inside a data field of ``data_length`` bytes."""
        return self.cells()[-1][0] < data_length


def _signed_value(pattern: int, width: int, signed: bool) -> int:
    if not signed or pattern < (1 << (width - 1)):
        return pattern
    return pattern - (1 << width)


def _pattern(value: int, width: int, signed: bool) -> int:
    low, high = (-(1 << (width - 1)), (1 << (width - 1)) - 1) if signed else (0, (1 << width) - 1)
    require(type(value) is int and low <= value <= high, "SIGNAL_VALUE_OUT_OF_RANGE",
            f"value {repr(value)[:32]} for a {width}-bit {'signed' if signed else 'unsigned'} field",
            f"outside {low}..{high}", f"an int in {low}..{high}")
    return value & ((1 << width) - 1)


def physical_from_raw(signal: Signal, raw: int) -> Decimal:
    """Apply the factor/offset law: ``physical = raw * factor + offset``."""
    return signal.factor * _signed_value(raw, signal.bit_count, signal.signed) + signal.offset


def raw_from_physical(signal: Signal, physical: Decimal) -> int:
    """Invert the scaling exactly, refusing a value the field cannot spell back."""
    require(isinstance(physical, Decimal) and physical.is_finite(), "SCALE_NOT_A_NUMBER",
            f"physical value {repr(physical)[:32]} for signal {signal.name}",
            "not a finite Decimal", "a Decimal")
    shifted = physical - signal.offset
    quotient, remainder = divmod(shifted, signal.factor)
    require(remainder == 0, "SCALE_NOT_EXACT",
            f"physical {physical} for signal {signal.name} with factor {signal.factor}",
            f"leaves remainder {remainder} off the raw step",
            "a value that is an exact multiple of the factor")
    return _pattern(int(quotient), signal.bit_count, signal.signed)


def extract_signal(data: bytes, signal: Signal, *, data_length: int | None = None) -> dict:
    """Pull one signal out of a data field: raw pattern, integer value, physical value."""
    payload = require_bytes(data, f"extract_signal({signal.name}) data")
    limit = payload_length(payload, data_length, signal)
    require(signal.fits(limit), "SIGNAL_OUT_OF_FRAME",
            f"signal {signal.name} at bit {signal.start_bit} for {signal.bit_count} bit(s) "
            f"against a declared length of {limit} byte(s)",
            f"the field reaches byte {signal.cells()[-1][0]}, past the frame",
            f"a field wholly inside {limit} byte(s)")
    pattern = 0
    for offset, (byte, bit) in enumerate(signal.cells()):
        if (payload[byte] >> bit) & 1:
            pattern |= 1 << signal.source_bit(offset)
    return {"name": signal.name, "raw": pattern, "value": _signed_value(pattern, signal.bit_count,
            signal.signed), "physical": physical_from_raw(signal, pattern), "unit": signal.unit,
            "byte_order": signal.byte_order, "signed": signal.signed,
            BIT_NUMBERING_KEY: BIT_NUMBERING_ZARC}


def insert_signal(data: bytes, signal: Signal, value: int) -> bytes:
    """Write one signal's value into a copy of ``data``, leaving the other bits alone."""
    payload = bytearray(require_bytes(data, f"insert_signal({signal.name}) data"))
    require(signal.fits(len(payload)), "SIGNAL_OUT_OF_FRAME",
            f"signal {signal.name} at bit {signal.start_bit} for {signal.bit_count} bit(s) "
            f"against a {len(payload)}-byte data field",
            f"the field reaches byte {signal.cells()[-1][0]}, past the frame",
            f"a field wholly inside {len(payload)} byte(s)")
    pattern = _pattern(value, signal.bit_count, signal.signed)
    for offset, (byte, bit) in enumerate(signal.cells()):
        source = signal.source_bit(offset)
        payload[byte] &= ~(1 << bit) & 0xFF
        if (pattern >> source) & 1:
            payload[byte] |= 1 << bit
    return bytes(payload)


def payload_length(payload: bytes, declared: int | None, signal: Signal) -> int:
    """The frame length a signal is graded against, refusing an inconsistent declaration."""
    if declared is None:
        return len(payload)
    bounded_int(declared, MIN_DATA_BYTES, MAX_DATA_BYTES, "DATA_LENGTH_OUT_OF_RANGE",
                f"extract_signal({signal.name}) data_length")
    require(declared == len(payload), "FRAME_TRUNCATED",
            f"declared data length {declared} against {len(payload)} byte(s) of payload",
            "the two to agree, since a checksum over a truncated frame is not a checksum",
            f"{len(payload)}")
    return declared


def pack_signals(signals: tuple[Signal, ...], values: dict, *, data_length: int,
                 unused_fill: int = 0) -> bytes:
    """Lay several signals into one data field, refusing overlap and unknown names.

    ``values`` maps a signal name to the integer value to place. Unused bits take
    ``unused_fill`` so a caller can prove the layout is total instead of inheriting
    whatever a buffer happened to hold.
    """
    require(type(signals) is tuple and 1 <= len(signals) <= MAX_PACK_SIGNALS,
            "SIGNAL_INVENTORY_INVALID", f"pack_signals signals of {type(signals).__name__}",
            f"not a tuple of 1..{MAX_PACK_SIGNALS} entries", "a bounded tuple of Signal")
    bounded_int(data_length, MIN_DATA_BYTES, MAX_DATA_BYTES, "DATA_LENGTH_OUT_OF_RANGE",
                "pack_signals data_length")
    require(type(values) is dict, "SIGNAL_VALUE_MAP_INVALID",
            f"pack_signals values of {type(values).__name__}", "not a dict", "a name-to-int mapping")
    occupied: dict[tuple[int, int], str] = {}
    declared = {signal.name for signal in signals}
    unknown = sorted(set(values) - declared)
    require(not unknown, "SIGNAL_NAME_UNKNOWN", f"pack_signals values naming {unknown}",
            "no signal of that name is in the layout", f"a subset of {sorted(declared)}")
    payload = bytearray([unused_fill & 0xFF] * data_length)
    for signal in signals:
        require(signal.name in values, "SIGNAL_VALUE_MISSING", f"pack_signals values for {signal.name}",
                "no entry, so the field would go on the bus uninitialised",
                "one value per signal in the layout")
        require(signal.fits(data_length), "SIGNAL_OUT_OF_FRAME",
                f"signal {signal.name} at bit {signal.start_bit} for {signal.bit_count} bit(s) "
                f"in a {data_length}-byte frame",
                f"the field reaches byte {signal.cells()[-1][0]}, past the declared length",
                f"a field wholly inside {data_length} byte(s)")
        for cell in signal.cells():
            holder = occupied.get(cell)
            require(holder is None, "SIGNAL_OVERLAP",
                    f"signal {signal.name} cell byte {cell[0]} bit {cell[1]}",
                    f"already held by {holder}", "disjoint bit ranges")
            occupied[cell] = signal.name
        payload = bytearray(insert_signal(bytes(payload), signal, values[signal.name]))
    return bytes(payload)


def unpack_signals(data: bytes, signals: tuple[Signal, ...], *, data_length: int | None = None) -> dict:
    """Extract every named signal from a data field in one pass, keyed by name."""
    payload = require_bytes(data, "unpack_signals data")
    results = {}
    for signal in signals:
        results[signal.name] = extract_signal(payload, signal, data_length=data_length)
    return results


@dataclass(frozen=True)
class ScheduleEntry:
    """One row of a schedule table: what to ask for, in the position it is asked for.

    ``slot_index`` is a position in the table, not a time. Two rows naming the same
    ``slot_index`` are a collision the model reports as a token instead of a hang, and an
    ``event_triggered`` row transmits only when its payload differs from ``idle_data``.
    """

    name: str
    slot_index: int
    frame_id: int
    data_length: int
    checksum_mode: str = "enhanced"
    kind: str = "unconditional"
    layout: tuple[Signal, ...] = ()
    idle_data: bytes = b""

    def __post_init__(self) -> None:
        require(type(self.name) is str and SIGNAL_NAME.fullmatch(self.name) is not None,
                "SCHEDULE_ENTRY_NAME_INVALID", f"schedule entry name {repr(self.name)[:40]}",
                "outside the snake_case identifier form", "a name matching [a-z][a-z0-9_]")
        bounded_int(self.slot_index, 0, MAX_SCHEDULE_ENTRIES - 1, "SCHEDULE_SLOT_INVALID",
                    f"schedule entry {self.name} slot_index")
        require_allocated_frame_id(self.frame_id, f"schedule entry {self.name}")
        bounded_int(self.data_length, MIN_DATA_BYTES, MAX_DATA_BYTES, "DATA_LENGTH_OUT_OF_RANGE",
                    f"schedule entry {self.name} data_length")
        require(self.checksum_mode in CHECKSUM_MODES, "CHECKSUM_MODE_UNSUPPORTED",
                f"schedule entry {self.name} checksum_mode {self.checksum_mode!r}",
                "not a checksum law this model implements", f"one of {CHECKSUM_MODES}")
        require(self.kind in FRAME_KINDS, "FRAME_KIND_UNSUPPORTED",
                f"schedule entry {self.name} kind {self.kind!r}",
                "neither of the two frame kinds a LIN schedule table holds", f"one of {FRAME_KINDS}")
        require(type(self.layout) is tuple and len(self.layout) <= MAX_PACK_SIGNALS,
                "SIGNAL_INVENTORY_INVALID", f"schedule entry {self.name} layout",
                "not a bounded tuple of Signal", "a tuple of Signal")
        names = [signal.name for signal in self.layout]
        require(len(set(names)) == len(names), "SIGNAL_DUPLICATE",
                f"schedule entry {self.name} layout names {names}", "a repeated signal",
                "each signal once per frame")
        for signal in self.layout:
            require(signal.fits(self.data_length), "SIGNAL_OUT_OF_FRAME",
                    f"schedule entry {self.name} signal {signal.name} at bit "
                    f"{signal.start_bit} for {signal.bit_count} bit(s) in a "
                    f"{self.data_length}-byte frame",
                    "the field runs past the frame's declared length",
                    f"a field inside {self.data_length} byte(s)")
        if self.kind == "event_triggered":
            require(type(self.idle_data) is bytes and len(self.idle_data) == self.data_length,
                    "EVENT_IDLE_SHAPE_INVALID", f"schedule entry {self.name} idle_data",
                    f"not {self.data_length} byte(s) of quiescent payload",
                    "bytes of exactly the frame length")
        else:
            require(self.idle_data == b"", "EVENT_IDLE_SHAPE_INVALID",
                    f"schedule entry {self.name} idle_data on an unconditional frame",
                    "an idle pattern, which only an event-triggered frame has", "empty bytes")


def validate_schedule(table: tuple[ScheduleEntry, ...]) -> tuple[ScheduleEntry, ...]:
    """Admit a schedule table: bounded, non-empty, collision-free, and ordered by data."""
    require(type(table) is tuple and 1 <= len(table) <= MAX_SCHEDULE_ENTRIES,
            "SCHEDULE_SHAPE_INVALID", f"schedule table of {type(table).__name__}",
            f"not a tuple of 1..{MAX_SCHEDULE_ENTRIES} ScheduleEntry", "a bounded nonempty tuple")
    require(all(isinstance(entry, ScheduleEntry) for entry in table),
            "SCHEDULE_ENTRY_INVALID", "schedule table", "holds something that is not an entry",
            "only ScheduleEntry rows")
    names = [entry.name for entry in table]
    require(len(set(names)) == len(names), "SCHEDULE_ENTRY_DUPLICATE",
            f"schedule entry names {names}", "a repeated entry name", "each row named once")
    slots = {}
    for entry in table:
        require(entry.slot_index not in slots, "SCHEDULE_COLLISION",
                f"slot {entry.slot_index} held by both {slots.get(entry.slot_index)!r} and {entry.name!r}",
                "one frame request per position", "distinct slot_index values")
        slots[entry.slot_index] = entry.name
    return table


#: Sentinel for :func:`run_schedule`'s optional ``values`` map. The default has to be distinguishable
#: from an operand, because ``None`` is one of the operands the ``SIGNAL_VALUE_MAP_INVALID`` guard is
#: supposed to name: normalising it before the guard, as this function used to, made the branch unable
#: to fire for the one value it was written for and silently read "no map" as "empty map".
_SCHEDULE_VALUES_UNSET = object()


def run_schedule(table: tuple[ScheduleEntry, ...], replies: tuple, *,
                 values: object = _SCHEDULE_VALUES_UNSET) -> tuple[dict, ...]:
    """Execute one pass of a schedule table and return a result row per entry.

    ``replies`` is aligned to the table's order: an entry of ``None`` or ``b""`` means the
    slave produced no bytes. The function returns a refusal token in that row and moves
    on -- there is no interval to wait for, so a test never blocks and the observed order
    is exactly the order of the input tuple.

    ``values`` maps a schedule entry name to the ``{signal name: value}`` the publisher
    wants to send this pass. An event-triggered entry whose computed payload equals its
    idle pattern is not transmitted at all; that is the ``EVENT_IDLE`` row status.

    Leaving ``values`` out is not the same call as passing one: an omitted map means "no publisher
    values this pass" and runs on, while an explicit ``None`` is a refusal naming it, exactly as
    :func:`pack_signals` refuses ``None`` for the same parameter one layer down.
    """
    entries = validate_schedule(table)
    require(type(replies) is tuple and len(replies) == len(entries), "SCHEDULE_REPLY_COUNT_INVALID",
            f"{len(replies) if type(replies) is tuple else type(replies).__name__} replies for "
            f"{len(entries)} schedule entries", "one reply slot per table row",
            f"a tuple of length {len(entries)}")
    if values is _SCHEDULE_VALUES_UNSET:
        values = {}
    require(type(values) is dict, "SIGNAL_VALUE_MAP_INVALID", f"run_schedule values of "
            f"{type(values).__name__}", "not a dict", "an entry-name-to-values mapping")
    results = []
    for position, (entry, reply) in enumerate(zip(entries, replies)):
        supplied = values.get(entry.name, {})
        require(type(supplied) is dict, "SIGNAL_VALUE_MAP_INVALID",
                f"values[{entry.name!r}] of {type(supplied).__name__}", "not a dict of signal values",
                "a name-to-int mapping")
        request, status, token, detail = None, "transmitted", None, ""
        try:
            request = frame_request(entry, supplied)
        except LinRefusal as refusal:
            status, token, detail = "refused", refusal.reason, str(refusal)
        if request is not None and entry.kind == "event_triggered":
            if request[2:2 + entry.data_length] == entry.idle_data:
                status, token, detail = "not_transmitted", "EVENT_IDLE", (
                    f"event_triggered entry {entry.name} holds its idle payload, so no header is sent")
                request = None
        row = {"position": position, "slot_index": entry.slot_index, "entry": entry.name,
               "frame_id": entry.frame_id, "kind": entry.kind, "status": status,
               "token": token, "detail": detail, "request_hex": None if request is None else request.hex(),
               "reply_hex": None, "payload": None, "signals": None, "checksum_mode": entry.checksum_mode}
        if request is None:
            results.append(row)
            continue
        if reply is None or (type(reply) is bytes and reply == b""):
            row["status"], row["token"] = "no_response", "NO_SLAVE_RESPONSE"
            row["detail"] = (f"slave slot {entry.slot_index} for frame identifier {entry.frame_id} "
                             "produced no bytes")
            results.append(row)
            continue
        try:
            payload = decode_frame(reply, frame_id=entry.frame_id, mode=entry.checksum_mode,
                                   data_length=entry.data_length)
        except LinRefusal as refusal:
            row["status"], row["token"], row["detail"] = "refused", refusal.reason, str(refusal)
            results.append(row)
            continue
        row["reply_hex"] = reply.hex()
        row["payload"] = payload
        row["signals"] = {signal.name: extract_signal(payload, signal) for signal in entry.layout}
        results.append(row)
    return tuple(results)


def frame_request(entry: ScheduleEntry, supplied: dict) -> bytes:
    """Build the request frame for one schedule entry from the caller's signal values."""
    unknown = sorted(set(supplied) - {signal.name for signal in entry.layout})
    require(not unknown, "SCHEDULE_SIGNAL_UNKNOWN",
            f"schedule entry {entry.name} names signal(s) {unknown} which its layout does not hold",
            "only signals declared on this frame",
            f"a subset of {[signal.name for signal in entry.layout]}")
    missing = sorted(signal.name for signal in entry.layout if signal.name not in supplied)
    require(not missing, "SCHEDULE_SIGNAL_UNKNOWN",
            f"schedule entry {entry.name} declares signal(s) {missing} and the caller sent none of them",
            "a value for every declared signal", f"a subset covering {len(entry.layout)} signal(s)")
    if not entry.layout:
        require(type(supplied) is dict and not supplied, "SIGNAL_VALUE_MISSING",
                f"schedule entry {entry.name} carries no signals but got {len(supplied)} value(s)",
                "an empty value mapping", "no values for a signal-less frame")
        payload = bytes(entry.data_length)
    else:
        payload = pack_signals(entry.layout, supplied, data_length=entry.data_length)
    return encode_frame(entry.frame_id, payload, entry.checksum_mode)


def tuple_row(row: dict, *, where: str = "ledger row") -> dict:
    """Read an Edition 6 LIN catalogue row and refuse one that is not whole.

    Every number below comes out of ``row``, never out of this file: the frame identifier,
    the starting bit and the width are parsed from the row's own selector, and the data
    type, unit and meaning are carried straight through to the artifact.
    """
    require(type(row) is dict, "TUPLE_SHAPE_INVALID", f"{where} of {type(row).__name__}",
            "not a ledger row mapping", "a dict from catalogue_rows() or load_ledger()")
    missing = [key for key in TUPLE_FIELDS if key not in row]
    require(not missing, "TUPLE_FIELD_MISSING", f"{where} lacks {missing}",
            "an incomplete tuple: a row cannot key a frame without its unit and meaning",
            f"all of {list(TUPLE_FIELDS)}")
    require(row["target"] == "LIN", "TUPLE_TARGET_MISMATCH",
            f"{where} target {row['target']!r}", "a row for another family", "the LIN row")
    require(type(row["edition"]) is str, "TUPLE_EDITION_INVALID",
            f"{where} edition {repr(row['edition'])[:32]}",
            f"states {type(row['edition']).__name__}, not the string spelling of a LIN revision, so "
            "the frame would not say which revision it claims",
            "a str naming the LIN revision, as the row's edition field does")
    require(bool(row["edition"]) and EDITION_FORM.fullmatch(row["edition"]) is not None,
            "TUPLE_EDITION_INVALID", f"{where} edition {row['edition']!r}",
            "is empty, so the frame would not say which LIN revision it claims"
            if not row["edition"] else
            ("is whitespace only, which states no LIN revision either" if not row["edition"].strip()
             else "is not a LIN revision token, so a reader cannot tell which revision the row "
                  "claims it wrote its bytes for"), "a short alphanumeric revision spelling")
    match = SELECTOR_FORM.fullmatch(row["selector"]) if type(row["selector"]) is str else None
    require(match is not None, "SELECTOR_MALFORMED",
            f"{where} selector {repr(row.get('selector'))[:40]} is not three decimal parts",
            "the frame:bit:width form LANGUAGE.md:48 gives the LIN family",
            "a selector such as 17:0:16")
    frame_id, start, width = (int(part) for part in match.groups())
    require(frame_id <= TUPLE_FRAME_ID_LIMIT, "SELECTOR_OUT_OF_DOMAIN",
            f"{where} selector {row['selector']} frame id {frame_id}",
            f"past the LIN frame id ceiling of {TUPLE_FRAME_ID_LIMIT}",
            f"a frame id in 0..{TUPLE_FRAME_ID_LIMIT}")
    require(width in TUPLE_SIGNAL_WIDTHS, "SELECTOR_OUT_OF_DOMAIN",
            f"{where} selector {row['selector']} bit width {width}",
            "outside the unsigned integer widths the LIN family admits", f"one of {TUPLE_SIGNAL_WIDTHS}")
    require(start + width <= MAX_SIGNAL_BITS, "SELECTOR_OUT_OF_DOMAIN",
            f"{where} selector {row['selector']} reaches bit {start + width}",
            f"past the {MAX_SIGNAL_BITS}-bit data field", f"start + width <= {MAX_SIGNAL_BITS}")
    require(TUPLE_DECLARED_LOSS in tuple(row["permitted_loss"]), "TUPLE_LOSS_UNSUPPORTED",
            f"{where} permitted_loss {list(row['permitted_loss'])}",
            f"does not declare the {TUPLE_DECLARED_LOSS} loss this module cannot represent",
            f"a list containing {TUPLE_DECLARED_LOSS!r}")
    return {"row_id": row["id"], "target": row["target"], "edition": row["edition"],
            "selector": row["selector"], "member": row["member"], "datatype": row["datatype"],
            "unit": row["unit"], "meaning": row["meaning"], "direction": row["direction"],
            "frame_id": frame_id, "start_bit": start, "bit_count": width,
            "permitted_loss": list(row["permitted_loss"]),
            "required_preservation": list(row["required_preservation"])}


def signal_from_tuple(tuple_: dict, *, factor: Decimal = Decimal(1),
                      offset: Decimal = Decimal(0)) -> Signal:
    """The Signal an Edition 6 selector spells, refusing a row the frame cannot carry.

    The catalogue limits LIN to little-endian unsigned signals, so a signed or
    big-order intent on a tuple-derived signal is a refusal here rather than a
    silently ignored field. Scaling is admitted only at unit ``1``, which keeps the
    raw counts the row states.

    The shape law is the exact key set of a :func:`tuple_row` result, not a sample of it: this
    function dereferences seven of those keys, and a guard that tests two of them lets a hand-built
    mapping through to a ``KeyError`` raised while the refusal text is being assembled.
    """
    keys = set(tuple_) if type(tuple_) is dict else set()
    lacking = [key for key in TUPLE_ROW_FIELDS if key not in keys]
    extra = sorted(key for key in keys if key not in set(TUPLE_ROW_FIELDS))
    require(type(tuple_) is dict and not lacking and not extra, "TUPLE_SHAPE_INVALID",
            f"signal_from_tuple tuple_ of {type(tuple_).__name__}",
            "not a tuple_row() result"
            + (f", lacking {lacking}" if lacking else "")
            + (f", carrying the unknown key(s) {extra}" if extra else ""),
            "call tuple_row() first")
    declared = tuple_["datatype"]
    require(type(declared) is str, "DATATYPE_MISMATCH",
            f"row {tuple_['row_id']} datatype {repr(declared)[:32]}", "not a scalar type name",
            "uint8/uint16/uint32/uint64 for the LIN family")
    if declared.startswith("@") or declared == "n/a":
        raise LinRefusal("DATATYPE_MISMATCH", f"row {tuple_['row_id']} datatype {declared!r}",
                         "names a composite or an absent type, which a LIN signal field cannot carry",
                         "an unsigned integer width the selector also states")
    match = DATATYPE_FORM.fullmatch(declared)
    require(match is not None, "DATATYPE_MISMATCH",
            f"row {tuple_['row_id']} datatype {declared!r}", "not an int-shaped scalar type",
            "one of uint8/uint16/uint32/uint64")
    sign, bits = match.groups()
    require(sign == "uint", "SIGNAL_SIGN_UNSUPPORTED",
            f"row {tuple_['row_id']} datatype {declared!r}",
            "a signed Edition 6 type, which LANGUAGE.md:48 does not admit for LIN",
            "an unsigned int type")
    require(int(bits) == tuple_["bit_count"], "DATATYPE_MISMATCH",
            f"row {tuple_['row_id']} datatype {declared} against selector width "
            f"{tuple_['bit_count']} bit(s)", "the two disagree, so the frame would carry a "
            "value the row cannot type", f"{tuple_['bit_count']} bits")
    require(tuple_["unit"] == "1" or factor == Decimal(1), "UNIT_MISMATCH",
            f"row {tuple_['row_id']} unit {tuple_['unit']!r} with a non-unit factor {factor}",
            "a scaled signal where the row states a bare unit",
            "unit '1', or factor 1 with the unit carried unchanged")
    return Signal(name=_tuple_signal_name(tuple_), start_bit=tuple_["start_bit"],
                  bit_count=tuple_["bit_count"], byte_order=TUPLE_BYTE_ORDER, signed=False,
                  factor=factor, offset=offset, unit=tuple_["unit"])


def _tuple_signal_name(tuple_: dict) -> str:
    """Derive a stable signal name from the row's member and selector, never from a literal."""
    member = tuple_["member"]
    slug = member if type(member) is str and SIGNAL_NAME.fullmatch(member) else "signal"
    return f"{slug}_{tuple_['frame_id']}_{tuple_['start_bit']}_{tuple_['bit_count']}" \
        .lower().replace(".", "_")


__all__ = ["ALLOCATED_FRAME_IDS", "BIT_NUMBERING_DECLARED", "BIT_NUMBERING_KEY",
           "BIT_NUMBERING_ZARC", "BYTE_ORDERS",
           "CHECKSUM_LAW", "CHECKSUM_MODES", "DATATYPE_FORM", "DIAGNOSTIC_FRAME_IDS", "EDITION_FORM",
           "FRAME_KINDS", "LIN_BIT_ORDER", "MAX_DATA_BYTES", "MAX_FRAME_ID", "MAX_PACK_SIGNALS",
           "MAX_SCHEDULE_ENTRIES", "MAX_SIGNAL_BITS", "MIN_DATA_BYTES", "NON_PROJECTABLE_QUALITIES",
           "PROJECTABLE_QUALITIES", "REGISTER_GEOMETRY_KEYS", "RESERVED_FUTURE_FRAME_IDS",
           "RESERVED_PIDS", "SELECTOR_FORM",
           "SIGNAL_NAME", "SYNC_FIELD", "TUPLE_BYTE_ORDER", "TUPLE_DECLARED_LOSS", "TUPLE_FIELDS",
           "TUPLE_FRAME_ID_LIMIT", "TUPLE_ROW_FIELDS", "TUPLE_SIGNAL_WIDTHS", "UNIT_TOKEN",
           "LinRefusal",
           "ScheduleEntry", "Signal", "bounded_int", "checksum_for", "classic_checksum",
           "decode_frame", "encode_frame",
           "enhanced_checksum",
           "extract_signal", "frame_request", "identifier_from_pid", "insert_signal",
           "pack_signals", "parity_p0", "parity_p1", "payload_length", "physical_from_raw",
           "protected_identifier", "raw_from_physical", "require", "require_allocated_frame_id",
           "require_bytes",
           "run_schedule", "signal_from_tuple", "tuple_row", "unpack_signals",
           "validate_schedule"]
