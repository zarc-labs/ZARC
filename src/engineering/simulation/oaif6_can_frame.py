# SPDX-License-Identifier: Apache-2.0
"""Classic CAN frame layout for the Edition 6 catalogue tuple CAN / OAIF CAN subset 1 / 291:0:16.

Why this module exists. The Edition 6 catalogue declares the tuple ``("CAN", "OAIF CAN subset 1",
"291:0:16")`` -- identifier 291, bit offset 0, width 16, ``uint16``, unit ``1``, meaning ``sample``,
loss ``["identity"]``, mandatory ``["meaning"]`` -- and the interoperability ledger carries that row at
``DECLARATION`` with ``binding_surface: DECLARATION_ONLY`` and no implementation, because no module in
this repository resolved it: ZARC's existing CAN projection is keyed to the genesis-zonal wheel-speed
members and is cited by the separate row ``E6I-S-CAN-FWD``. This module is the missing half: it encodes
and decodes the classic-CAN frame the registered tuple names, and it resolves the tuple through the
read-only register seam :mod:`engineering.simulation.oaif6_binding_seam` at call time rather than from a
table copied into this file. It touches neither ``oaif6_can_binding.py`` nor the seam.

What it models, and at what cost. Two layers, deliberately separate:

* The **bit layer** (:func:`frame_fields`, :func:`wire_bits`, :func:`stuff_bits`, :func:`crc15`) is the
  classic-CAN data-frame field sequence -- SOF, arbitration field, control field, data field, CRC
  sequence -- over the bit string ZARC constructs, with the CRC-15 generator named in CAN 2.0 Part A and
  bit stuffing after five consecutive equal bits. The field order and the recessive/dominant spelling of
  each fixed bit are pinned by ``tests/simulation/test_oaif6_can_frame.py`` and are ZARC's own reading of
  the 2.0 figure; the pinned Edition 6 row declares no bit order, so this module declares one instead of
  borrowing one silently.
* The **octet layer** (:func:`encode_frame`, :func:`decode_frame`, :class:`FrameStreamReader`) is a
  16-octet ZARC record: a 32-bit arbitration word, the data length code, the data-field length, eight
  data octets with the unused ones explicitly zero, and a 15-bit self-check of the record's own leading
  fourteen octets. It is a container for a byte-level model. It is not a kernel structure: no socket
  family is opened, no bus driver is addressed and no frame is handed to anything, so nothing here
  establishes delivery, arbitration, bit-stuffing behaviour on a wire, error containment or timing.

Authority law. :func:`resolve_can_row` is the entry that answers "is this tuple registered": it asks the
seam, which asks the pinned Edition 6 register. An unbound seam refuses ``LEDGER_SEAM_UNBOUND``, a tuple
the register does not declare refuses ``MAPPING_ROW_ABSENT``, and a ledger copy that disagrees with the
register on ``target/edition/selector/member/datatype/unit/meaning`` refuses ``ROW_DISAGREES_WITH_REGISTER``.
Nothing falls back to a local default, and the unit law is the authority's own: unit ``1`` must convert to
itself at exactly 1 and to nothing else, which is what the row's ``unit_convention`` states and
:func:`seam.unscaled_unit_factor` checks, so a projected value passes through unscaled or the call
refuses.

What a pass here does not establish. LANGUAGE.md:46 states that mapping acceptance confers no native
protocol support and README.md:19 that serialization and transport need separate evidence; neither is
discharged by this file. Every binding it returns carries ``acceptance = NOT_RUN`` and
``observed_on = NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET``: the CAN bus is NOT RUN, ZARC's target
behaviour is NOT_ESTABLISHED, native CAN protocol support is NOT_CONFERRED.
"""
from __future__ import annotations

from struct import Struct
from typing import Any

from . import oaif6_binding_seam as seam

#: --------------------------------------------------------------------------- the registered tuple
TARGET = "CAN"
EDITION = "OAIF CAN subset 1"
SELECTOR = "291:0:16"
CAN_TUPLE = (TARGET, EDITION, SELECTOR)
#: The direction the catalogue row states. A reverse lookup is not admitted by LANGUAGE.md:46, and the
#: register carries exactly one CAN row, so an in-bound leg has nothing to resolve to.
DIRECTION = "out"

#: Carried in every record and binding: the register was read, no bus was contacted.
NOT_RUN = "NOT_RUN_REGISTER_READ_NO_BUS_CONTACTED"
NOT_ESTABLISHED = "CAN_TARGET_BEHAVIOUR_NOT_ESTABLISHED"
NOT_CONFERRED = "NOT_CONFERRED"
OBSERVED_ON = "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET"

#: --------------------------------------------------------------------------- classic-frame law
SFF_ID_BITS = 11
EFF_ID_BITS = 29
SFF_ID_MAX = (1 << SFF_ID_BITS) - 1        #: 0x7FF; the register's own CAN identifier bound
EFF_ID_MAX = (1 << EFF_ID_BITS) - 1        #: 0x1FFFFFFF, the CAN 2.0 Part B extended identifier
MAX_DLC = 8                                #: a classic CAN frame carries 0..8 data octets
MAX_PAYLOAD = 8
EFF_ID_LOWER_MASK = (1 << 18) - 1
EFF_ID_UPPER_SHIFT = 18

#: The arbitration word ZARC packs. Bits 28..0 hold the identifier right-justified, bit 29 says the
#: frame uses the 29-bit extended identifier, bit 30 says it is a remote request, and bit 31 is left
#: reserved and must be zero -- an error frame has no data field and is not modelled here.
IDE_FLAG = 0x1 << 29
RTR_FLAG = 0x1 << 30
ERROR_FLAG = 0x1 << 31
ID_MASK = (1 << 29) - 1
FLAG_MASK = IDE_FLAG | RTR_FLAG | ERROR_FLAG
#: SOF (1) + base identifier (11) + RTR/sRR (1) puts IDE at bit index 13 of the transmitted stream.
IDE_BIT_INDEX = 13

#: --------------------------------------------------------------------------- CRC-15 generator
#: x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1, so the 15 stored coefficients are 0x4599.
CRC_DEGREE = 15
CRC_POLY = 0x4599
#: The published self-check for the 0x07 polynomial over the octets of "123456789" is 0xF4. This module
#: has no such published vector for CAN, so :func:`_crc8_self_check` re-runs the same division with the
#: 8-bit/0x07 parameters the vector belongs to, in code rather than in prose.
CRC8_DEGREE = 8
CRC8_POLY = 0x07
CRC8_INPUT = b"123456789"
CRC8_EXPECTED = 0xF4

#: --------------------------------------------------------------------------- the octet record
#: arbitration word, dlc, data length, eight data octets (unused ones zero), record self-check.
RECORD_LAYOUT = Struct(">IBB8sH")
RECORD_SIZE = RECORD_LAYOUT.size
CRC_PREFIX_OCTETS = RECORD_SIZE - 2
ARBITRATION_LAYOUT = Struct(">I")
ZERO_PAD = b"\x00\x00\x00\x00\x00\x00\x00\x00"

#: The record's own field map, so a caller reads the layout instead of inferring it from the pack order.
RECORD_FIELDS = (("arbitration_word", 0, 4), ("dlc", 4, 1), ("data_length", 5, 1), ("data", 6, 8),
                 ("record_crc15", 14, 2))

#: The data types the register's CAN row law admits, per the row's own ``unit_convention`` reading of
#: LANGUAGE.md:48: little-endian unsigned integers of 8, 16, 32 and 64 bits.
DATA_WIDTHS = {"uint8": 8, "uint16": 16, "uint32": 32, "uint64": 64}
#: Member kinds a classic frame can carry: a read property or an event. A service member has no frame.
CAN_MEMBER_KINDS = ("property", "event")
SELECTOR_PATTERN = r"([0-9]{1,9}):([0-9]{1,2}):([0-9]{1,2})"


class CanFrameRefusal(ValueError):
    """Every rejection this module makes, carrying a machine-readable reason token."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def require(condition: bool, reason: str, detail: str) -> None:
    """Refuse with a named reason; never with a bare ``KeyError``, ``struct.error`` or a silent default."""
    if not condition:
        raise CanFrameRefusal(reason, detail)


def _bits_of(raw: bytes) -> list[int]:
    """The octets as bits, most significant bit first -- the order CAN sends a byte in."""
    return [(byte >> shift) & 1 for byte in raw for shift in range(7, -1, -1)]


def _octets_of(bits: list[int]) -> bytes:
    require(len(bits) % 8 == 0, "BIT_COUNT_NOT_OCTET_ALIGNED", f"{len(bits)} bits: this helper groups whole octets, and a fractional octet is a model bug")
    packed = 0
    for bit in bits:
        packed = (packed << 1) | bit
    return packed.to_bytes(len(bits) // 8, "big")


# --------------------------------------------------------------------------- CRC and stuffing
def crc_remainder(bits: list[int], degree: int, poly: int) -> int:
    """Remainder of ``bits`` (MSB first) divided by ``poly``, with ``degree`` zero bits appended.

    The appended zeros are what makes this a cyclic-redundancy remainder rather than a checksum, and they
    are shifted through the register instead of being materialised, so the division stays one function.
    """
    require(all(bit in (0, 1) for bit in bits), "BIT_TYPE", "crc_remainder needs a sequence of 0/1 ints")
    mask = (1 << degree) - 1
    register = 0
    for bit in list(bits) + [0] * degree:
        outgoing = (register >> (degree - 1)) & 1
        register = ((register << 1) | bit) & mask
        if outgoing:
            register ^= poly
    return register


def crc15(bits: list[int]) -> int:
    """The CAN 2.0 CRC-15 of ``bits`` under :data:`CRC_POLY`."""
    return crc_remainder(bits, CRC_DEGREE, CRC_POLY)


def crc8_self_check() -> int:
    """The division routine checked against a vector this file does not read out of itself.

    ``crc_remainder`` is the same function for both parameter sets, so a correct 0xF4 for the published
    CRC-8 vector is evidence about the division itself, not about a CAN number this module invented.
    """
    return crc_remainder(_bits_of(CRC8_INPUT), CRC8_DEGREE, CRC8_POLY)


def stuff_bits(bits: list[int], run: int = 0, last: int | None = None
               ) -> tuple[list[int], tuple[int, ...], int]:
    """Insert the stuff bit CAN requires after five consecutive bits of one level.

    Returns the stuffed stream, the positions the stuff bits occupy, and how many were added. ``run`` and
    ``last`` carry the monitor state across field boundaries, which is how the data field and the CRC
    sequence share one bit counter exactly as a transmitter does.
    """
    out: list[int] = []
    positions: list[int] = []
    for bit in bits:
        if bit == last:
            run += 1
        else:
            run, last = 1, bit
        out.append(bit)
        if run == 5:
            out.append(1 - bit)
            positions.append(len(out) - 1)
            run, last = 1, 1 - bit
    return out, tuple(positions), len(positions)


def unstuff_bits(bits: list[int], stop_at: int | None = None
                 ) -> tuple[list[int], tuple[int, ...], int]:
    """Delete the stuff bits a transmitter inserted, up to ``stop_at`` recovered bits.

    Returns the unstuffed bits, the offsets the deleted bits sat at, and the index in ``bits`` where the
    caller's view ends. Stuffing stops at the end of the CRC sequence -- the CRC delimiter, the
    acknowledgement and the end-of-frame field are fixed-form and never stuffed -- so a caller reading a
    frame out of a longer stream passes ``stop_at`` and gets the rest of the stream back untouched.

    A receiver cannot tell a stuff bit from a sixth equal data bit by inspection, because the transmitter
    is forbidden from producing six in a row; that case is therefore a corrupt stream and refuses
    ``STUFF_PATTERN_INVALID`` rather than guessing which bit to drop.
    """
    out: list[int] = []
    removed: list[int] = []
    run = 0
    last: int | None = None
    index = 0
    while index < len(bits) and (stop_at is None or len(out) < stop_at):
        bit = bits[index]
        if bit == last:
            run += 1
        else:
            run, last = 1, bit
        index += 1
        require(run != 6, "STUFF_PATTERN_INVALID", f"six consecutive bits of level {bit} ending at offset {index - 1}: a stuffed stream " "cannot contain that, so the stream is corrupt rather than merely long")
        if run == 5 and index < len(bits):
            stuff = bits[index]
            require(stuff != last, "STUFF_PATTERN_INVALID", f"the bit at offset {index} repeats level {last} after a run of five: a stuff bit is " "always the opposite level of the five it follows")
            removed.append(index)
            run, last = 1, stuff
            index += 1
            out.append(bit)
            continue
        out.append(bit)
    return out, tuple(removed), index


def _read_field_map(bits: list[int], shape: tuple[tuple[str, int], ...]) -> dict[str, int]:
    """The named field values a bit run states, MSB first, refusing a run that stops mid-field."""
    fields: dict[str, int] = {}
    cursor = 0
    for name, width in shape:
        require(cursor + width <= len(bits), "STREAM_TRUNCATED",
                f"the bit run ends inside the {name} field at bit {len(bits)}: a partial frame is not a "
                "frame with a short field, so it is refused rather than read as zero")
        fields[name] = int("".join(str(bit) for bit in bits[cursor:cursor + width]), 2)
        cursor += width
    return fields


# --------------------------------------------------------------------------- the bit layer
def field_shape(extended: bool) -> tuple[tuple[str, int], ...]:
    """The transmitted ``(name, width)`` sequence before the CRC, for one of the two identifier formats.

    Held as data rather than prose so :func:`frame_fields` and :func:`parse_bit_stream` cannot drift apart
    on a field order, and so a test can pin the layout without restating it.
    """
    if not extended:
        return (("sof", 1), ("identifier", SFF_ID_BITS), ("rtr", 1), ("ide", 1), ("r0", 1), ("dlc", 4))
    return (("sof", 1), ("identifier_base", SFF_ID_BITS), ("srr", 1), ("ide", 1),
            ("identifier_extension", 18), ("r1", 1), ("r0", 1), ("dlc", 4))


def check_identifier(identifier: Any, *, extended: bool) -> int:
    """Refuse an identifier the chosen frame format cannot carry, naming the range it belongs to."""
    require(type(identifier) is int, "IDENTIFIER_TYPE", f"identifier {identifier!r} is {type(identifier).__name__}: a CAN identifier is an int")
    limit = EFF_ID_MAX if extended else SFF_ID_MAX
    require(0 <= identifier <= limit, "IDENTIFIER_OUT_OF_RANGE",
            f"identifier {identifier} for a {'29-bit extended' if extended else '11-bit standard'} frame: "
            f"the field is {EFF_ID_BITS if extended else SFF_ID_BITS} bits, so it runs 0..{limit}")
    if extended:
        require(identifier > SFF_ID_MAX, "IDENTIFIER_FORMAT_MISMATCH",
                f"identifier {identifier} fits the 11-bit standard field: an extended frame must use an "
                f"identifier above {SFF_ID_MAX}, otherwise the arbitration field carries two names for it")
    return identifier


def frame_fields(identifier: int, *, extended: bool = False, rtr: bool = False, dlc: int = 0
                 ) -> list[tuple[str, int, int]]:
    """The transmitted field sequence before the CRC: ``(name, width, value)``, in wire order.

    A recessive bit is 1 and a dominant bit 0, so a data frame leaves RTR recessive, a remote request
    drives it dominant, IDE is dominant for the 11-bit format and recessive for the 29-bit one, sRR is
    recessive by definition, and the reserved bits r0/r1 stay dominant.
    """
    require(type(extended) is bool and type(rtr) is bool, "FLAG_TYPE", f"extended {extended!r} rtr {rtr!r}: both must be bool")
    check_identifier(identifier, extended=extended)
    require(0 <= dlc <= MAX_DLC, "DLC_OUT_OF_RANGE", f"dlc {dlc}: a classic CAN data-length code counts 0..{MAX_DLC} data octets")
    states = {"sof": 0, "ide": 1 if extended else 0, "r0": 0, "r1": 0, "srr": 1, "dlc": dlc,
              "rtr": 0 if rtr else 1, "identifier": identifier,
              "identifier_base": identifier >> EFF_ID_UPPER_SHIFT,
              "identifier_extension": identifier & EFF_ID_LOWER_MASK}
    return [(name, width, states[name]) for name, width in field_shape(extended)]


def trailer_fields() -> list[tuple[str, int, int]]:
    """The acknowledgement and end-of-frame field that follows the CRC sequence.

    The sender leaves the ACK slot recessive and a receiving node is what drives it dominant, so a
    transmit-side model emits 1 there; the CRC and ACK delimiters are recessive and the end-of-frame field
    is seven dominant bits. These four fields are fixed-form: they are not bit-stuffed.
    """
    return [("crc_delimiter", 1, 1), ("ack_slot", 1, 1), ("ack_delimiter", 1, 1), ("eof", 7, 0)]


TRAILER_BITS = sum(width for _name, width, _value in trailer_fields())


def data_bits(payload: bytes, dlc: int) -> list[int]:
    """The data field as bits: each octet transmitted with its most significant bit first."""
    require(type(payload) is bytes, "PAYLOAD_TYPE", f"payload is {type(payload).__name__}: a frame carries bytes, not a str or a list")
    require(0 <= len(payload) <= MAX_PAYLOAD, "PAYLOAD_EXCEEDS_CLASSIC_FRAME", f"payload is {len(payload)} octets: a classic CAN frame carries at most {MAX_PAYLOAD}")
    require(len(payload) == dlc, "DLC_LENGTH_DISAGREES",
            f"dlc {dlc} with a {len(payload)}-octet payload: in classic CAN the data length code states "
            "the number of octets in the data field, so the two cannot differ")
    return _bits_of(payload)


def run_state(bits: list[int]) -> tuple[int, int | None]:
    """The ``(run, level)`` a bit monitor holds after transmitting ``bits``.

    Stuffing is a continuous counter across fields, so the CRC sequence has to inherit the run the data
    field ended on rather than start fresh; this is the whole reason that state is read instead of assumed.
    """
    if not bits:
        return 0, None
    level = bits[-1]
    run = 0
    for bit in reversed(bits):
        if bit != level:
            break
        run += 1
    return run, level


def build_bit_stream(identifier: int, payload: bytes, *, extended: bool = False, rtr: bool = False,
                     dlc: int | None = None) -> dict[str, Any]:
    """The complete stuffed transmit stream for one data or remote frame, plus the field map it came from.

    The CRC is computed over the stuffed SOF-to-end-of-data region, which is where CAN's own bit monitor
    says the parity field belongs; the CRC sequence then continues the same stuff-bit counter. A remote
    request carries no data field, so its ``dlc`` is the requested length and ``payload`` must be empty.
    """
    if rtr:
        require(not payload, "REMOTE_FRAME_CARRIES_DATA",
                f"a remote request carries a {len(payload)}-octet payload: the RTR frame states the "
                "requested length in the data-length code and carries no data field")
        dlc = len(payload) if dlc is None else dlc
    else:
        require(dlc is None or dlc == len(payload), "DLC_LENGTH_DISAGREES", f"dlc {dlc} with a {len(payload)}-octet payload: for a data frame the code states the " "number of octets in the field")
        dlc = len(payload)
    head = frame_fields(identifier, extended=extended, rtr=rtr, dlc=dlc)
    bits: list[int] = []
    widths: dict[str, int] = {}
    for name, width, value in head:
        bits += [(value >> (shift - 1)) & 1 for shift in range(width, 0, -1)]
        widths[name] = width
    if dlc and not rtr:
        bits += data_bits(payload, dlc)
    widths["data"] = 0 if rtr else 8 * dlc
    stuffed_head, head_marks, head_added = stuff_bits(bits)
    remainder = crc15(stuffed_head)
    crc_bits = [(remainder >> (shift - 1)) & 1 for shift in range(CRC_DEGREE, 0, -1)]
    carry_run, carry_level = run_state(stuffed_head)
    tail, tail_marks, tail_added = stuff_bits(crc_bits, run=carry_run, last=carry_level)
    trailer = [bit for _name, width, value in trailer_fields()
               for bit in [(value >> (shift - 1)) & 1 for shift in range(width, 0, -1)]]
    stream = stuffed_head + tail + trailer
    return {"schema": "zarc.oaif6-can-wire-model/1", "fields": [
                {"name": name, "bits": width, "value": value} for name, width, value in head],
            "data_bits": widths["data"] if dlc else 0, "crc15": remainder,
            "trailer": [{"name": name, "bits": width, "value": value}
                        for name, width, value in trailer_fields()],
            "stuff_positions": head_marks + tuple(offset + len(stuffed_head) for offset in tail_marks),
            "stuff_bits_inserted": head_added + tail_added,
            "stream": "".join(str(bit) for bit in stream), "bit_count": len(stream),
            "uncounted_note": "CRC_SEQUENCE_INCLUDED_IN_STUFF_COUNT",
            "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
            "native_protocol_support": NOT_CONFERRED}


def parse_bit_stream(stream: str, *, extended: bool) -> dict[str, Any]:
    """Read a stuffed transmit stream back into identifier, data-length code, payload and CRC check.

    ``extended`` is the caller's because it cannot be sniffed safely: the identifier is transmitted first
    and a run of five equal bits inside it shifts every later position, so only the record's own IDE flag
    (or an equally informed caller) says which arbitration format the stream states. Nothing here
    resynchronises on a partial stream: a stream short of the control field refuses ``STREAM_TRUNCATED``
    naming the field it stopped in, and a stream whose CRC division disagrees refuses ``CRC_MISMATCH``
    rather than returning a value it could not verify.
    """
    require(type(stream) is str and bool(stream) and all(ch in "01" for ch in stream), "STREAM_TYPE",
            f"stream is {type(stream).__name__} of length {len(stream) if isinstance(stream, str) else 0}: "
            "a bit stream is a non-empty str of 0 and 1 characters")
    require(type(extended) is bool, "FLAG_TYPE", f"extended {extended!r}: a bool arbitration-format flag")
    raw = [int(ch) for ch in stream]
    shape = field_shape(extended)
    head_width = sum(width for _name, width in shape)
    require(len(raw) >= head_width, "STREAM_TRUNCATED",
            f"{len(raw)} bits: the {'extended' if extended else 'standard'} arbitration and control fields "
            f"need {head_width} frame bits before any data or CRC exists")
    head_bits, _head_marks, _ = unstuff_bits(raw, stop_at=head_width)
    fields = _read_field_map(head_bits, shape)
    dlc = fields["dlc"]
    require(dlc <= MAX_DLC, "DLC_OUT_OF_RANGE", f"the stream states data length code {dlc}: in classic CAN 9..15 are CAN FD lengths")
    rtr = fields["srr"] == 0 if extended else fields["rtr"] == 0
    data_width = 0 if rtr else 8 * dlc
    region = head_width + data_width + CRC_DEGREE
    require(len(raw) >= region + TRAILER_BITS, "STREAM_TRUNCATED",
            f"{len(raw)} transmitted bits cannot hold a {data_width}-bit data field, the {CRC_DEGREE}-bit "
            f"CRC sequence and the {TRAILER_BITS}-bit fixed-form trailer: the frame is cut off mid-field")
    unstuffed, _marks, cursor_bit = unstuff_bits(raw, stop_at=region)
    require(len(unstuffed) == region, "STREAM_TRUNCATED",
            f"the stream yields {len(unstuffed)} of {region} frame bits: the CRC sequence is incomplete, "
            "so the frame cannot be checked and is refused rather than guessed")
    payload = _octets_of(unstuffed[head_width:head_width + data_width]) if data_width else b""
    observed_crc = int("".join(str(bit) for bit in unstuffed[head_width + data_width:region]), 2)
    identifier = (fields["identifier_base"] << EFF_ID_UPPER_SHIFT) | fields["identifier_extension"] \
        if extended else fields["identifier"]
    # CAN computes the parity over the *stuffed* bits, so the receiver re-stuffs what it recovered before
    # it can check them: an unstuffed division would disagree on every frame that carries a stuff bit.
    expected_crc = crc15(stuff_bits(unstuffed[:head_width + data_width])[0])
    require(expected_crc == observed_crc, "CRC_MISMATCH",
            f"the CRC sequence states {observed_crc:#07x} but the frame bits divide to "
            f"{expected_crc:#07x}: a frame that fails its own parity is a corrupt frame")
    trailer = raw[cursor_bit:cursor_bit + TRAILER_BITS]
    require(len(trailer) == TRAILER_BITS, "STREAM_TRUNCATED",
            f"only {len(trailer)} of the {TRAILER_BITS} fixed-form trailer bits survive after the CRC "
            "sequence: the frame ends before its end-of-frame field does")
    require(trailer[0] == 1 and trailer[2] == 1 and not any(trailer[3:]), "FIXED_FORM_FIELD_INVALID",
            f"trailer bits {''.join(map(str, trailer))}: the CRC and ACK delimiters must be recessive and "
            "the end-of-frame field seven dominant bits, so this is not a frame boundary")
    return {"identifier": identifier, "extended": extended, "rtr": rtr, "dlc": dlc, "payload": payload,
            "crc15": observed_crc, "fields": fields, "frame_bits": region, "acknowledged": not trailer[1],
            "stuff_bits_removed": len(_marks), "trailer_start": cursor_bit,
            "trailer_bits": "".join(str(bit) for bit in trailer)}


# --------------------------------------------------------------------------- the octet layer
def arbitration_word(identifier: int, *, extended: bool = False, rtr: bool = False) -> int:
    """Pack the identifier and its two frame-format flags into :data:`RECORD_LAYOUT`'s first field."""
    check_identifier(identifier, extended=extended)
    word = identifier & ID_MASK
    word |= IDE_FLAG if extended else 0
    word |= RTR_FLAG if rtr else 0
    return ARBITRATION_LAYOUT.unpack(ARBITRATION_LAYOUT.pack(word))[0]


def split_arbitration(word: int) -> tuple[int, bool, bool]:
    """The ``(identifier, extended, rtr)`` an arbitration word states, refusing an illegal one."""
    require(type(word) is int and 0 <= word <= 0xFFFFFFFF, "ARBITRATION_RANGE", f"arbitration word {word!r}: the field is four octets, so it must sit in 0..4294967295")
    require(not word & ERROR_FLAG, "ERROR_FRAME_NOT_MODELLED",
            f"arbitration word {word:#010x} sets the reserved error bit: an error frame has no data "
            "field and this model covers data and remote frames only")
    extended = bool(word & IDE_FLAG)
    rtr = bool(word & RTR_FLAG)
    identifier = word & ID_MASK
    check_identifier(identifier, extended=extended)
    return identifier, extended, rtr


def record_crc(raw: bytes) -> int:
    """The record's own 15-bit self-check over its leading fourteen octets."""
    return crc15(_bits_of(raw[:CRC_PREFIX_OCTETS]))


def encode_frame(identifier: int, payload: bytes, *, extended: bool = False, rtr: bool = False,
                 request: int = 0) -> dict[str, Any]:
    """Encode one classic CAN frame: the 16-octet record, its wire bit view, and the law that bounded it.

    ``rtr`` builds a remote request, which carries no data field: ``request`` is then the length being
    asked for and lands in the data-length code only, while ``payload`` must be empty. A data frame states
    its length by the payload it hands over.
    """
    require(type(payload) is bytes, "PAYLOAD_TYPE", f"payload is {type(payload).__name__}: a frame carries bytes, not a str or a list")
    require(type(extended) is bool and type(rtr) is bool, "FLAG_TYPE", f"extended {extended!r} rtr {rtr!r}: both must be bool")
    check_identifier(identifier, extended=extended)
    if rtr:
        require(not payload, "REMOTE_FRAME_CARRIES_DATA",
                f"a remote request was handed a {len(payload)}-octet payload: an RTR frame states the "
                "requested length in its data-length code and carries no data field at all")
        require(type(request) is int and 0 <= request <= MAX_DLC, "REMOTE_LENGTH_OUT_OF_RANGE", f"requested length {request!r}: a classic CAN data-length code counts 0..{MAX_DLC} octets")
        dlc, octets = request, b""
    else:
        require(not request, "REQUEST_LENGTH_ON_DATA_FRAME", f"request {request} on a data frame: only a remote request asks for a length it does not " "carry; a data frame's length is the payload handed over")
        require(len(payload) <= MAX_PAYLOAD, "PAYLOAD_EXCEEDS_DLC",
                f"payload is {len(payload)} octets: a classic CAN data field is 0..{MAX_PAYLOAD} octets, "
                f"so the {len(payload) - MAX_PAYLOAD} trailing octet(s) have no field to sit in")
        dlc, octets = len(payload), payload
    padding = ZERO_PAD[:MAX_PAYLOAD - len(octets)]
    word = arbitration_word(identifier, extended=extended, rtr=rtr)
    raw = RECORD_LAYOUT.pack(word, dlc, len(octets), octets + padding, 0)
    require(len(raw) == RECORD_SIZE, "RECORD_SIZE", f"packed {len(raw)} octets, expected {RECORD_SIZE}")
    raw = raw[:CRC_PREFIX_OCTETS] + Struct(">H").pack(record_crc(raw))
    wire = build_bit_stream(identifier, octets, extended=extended, rtr=rtr, dlc=dlc)
    return {"schema": "zarc.oaif6-can-frame/1", "record": raw, "record_hex": raw.hex(),
            "octets": RECORD_SIZE, "arbitration_word": word, "identifier": identifier,
            "extended": extended, "rtr": rtr, "dlc": dlc, "data_length": len(octets),
            "payload_hex": octets.hex(), "padding_hex": padding.hex(),
            "unused_octets": "ZERO_FILLED_ZARC_PROFILE" if padding else "NO_UNUSED_OCTETS",
            "record_crc15": record_crc(raw),
            "layout": [{"name": name, "offset": offset, "octets": size}
                       for name, offset, size in RECORD_FIELDS],
            "wire": wire, "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
            "native_protocol_support": NOT_CONFERRED,
            "scope": "CLASSIC_CAN_FRAME_LAYOUT_MODEL_ONLY_NO_BUS_CONTACTED"}


def decode_frame(raw: bytes) -> dict[str, Any]:
    """Decode one 16-octet record, refusing a short, oversized, unchecked or ill-formed one."""
    require(type(raw) is bytes, "RECORD_TYPE", f"record is {type(raw).__name__}: the decoder takes the octets a frame was packed into")
    require(len(raw) >= RECORD_SIZE, "FRAME_TRUNCATED",
            f"{len(raw)} of {RECORD_SIZE} octets: a classic-CAN record is fixed at {RECORD_SIZE}, so a "
            f"short buffer is a cut-off frame and this module does not guess the missing "
            f"{RECORD_SIZE - len(raw)} octet(s)")
    require(len(raw) == RECORD_SIZE, "RECORD_OVERSCAN", f"{len(raw)} octets for a {RECORD_SIZE}-octet record: trailing octets belong to the next " "frame, and silently dropping them would hide a framing bug")
    require(record_crc(raw) == Struct(">H").unpack(raw[CRC_PREFIX_OCTETS:])[0], "RECORD_CRC_MISMATCH",
            f"record {raw.hex()} fails its own 15-bit check: the octets were altered after encoding, so "
            "no field read out of them can be trusted")
    _word, dlc, length, data, _crc = RECORD_LAYOUT.unpack(raw)
    identifier, extended, rtr = split_arbitration(_word)
    require(dlc <= MAX_DLC, "DLC_OUT_OF_RANGE", f"data length code {dlc}: 9..15 are CAN FD lengths, which this classic frame model refuses")
    require(length == dlc or rtr, "DLC_LENGTH_DISAGREES", f"the record states dlc {dlc} with {length} data octet(s): in classic CAN the code and the " "field length are the same number")
    require(length <= MAX_PAYLOAD, "PAYLOAD_EXCEEDS_DLC", f"{length} data octets: the field is {MAX_PAYLOAD} octets wide")
    pad = data[length:]
    require(not any(pad), "PADDING_NOT_ZERO", f"unused data octets are {pad.hex()}: this profile zero-fills them explicitly, so a nonzero " "pad means the writer and the reader disagree about the field length")
    payload = data[:length]
    if rtr:
        require(not length, "REMOTE_FRAME_CARRIES_DATA", f"a remote request record carries {length} data octet(s): the requested length lives in " "the data-length code and the data field must be empty")
    wire = build_bit_stream(identifier, payload, extended=extended, rtr=rtr, dlc=dlc)
    return {"identifier": identifier, "extended": extended, "rtr": rtr, "dlc": dlc,
            "data_length": length, "payload": payload, "payload_hex": payload.hex(),
            "padding_hex": pad.hex(), "arbitration_word": _word, "record_crc15": record_crc(raw),
            "wire": wire, "recovered": parse_bit_stream(wire["stream"], extended=extended),
            "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
            "native_protocol_support": NOT_CONFERRED}


class FrameStreamReader:
    """Reassemble fixed-size frame records from an arbitrarily split byte stream.

    The constructor takes no authority and opens nothing: ``feed`` is given the bytes a test chose, and a
    buffer that ends between two records keeps the residue until the next feed rather than decoding a
    partial frame. A record that fails its own check is a refusal, not a resynchronisation opportunity.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._frames = 0

    def feed(self, data: bytes) -> list[dict[str, Any]]:
        require(type(data) is bytes, "RECORD_TYPE", f"fed {type(data).__name__}: the reader consumes bytes, and a str has no octet width")
        self._buffer += data
        out: list[dict[str, Any]] = []
        while len(self._buffer) >= RECORD_SIZE:
            raw = bytes(self._buffer[:RECORD_SIZE])
            del self._buffer[:RECORD_SIZE]
            out.append(decode_frame(raw))
            self._frames += 1
        return out

    def pending(self) -> int:
        """Octets held between frames -- the residue a test cut the stream into."""
        return len(self._buffer)

    def close(self) -> dict[str, Any]:
        require(not self._buffer, "FRAME_TRUNCATED",
                f"{len(self._buffer)} trailing octet(s) are shorter than one {RECORD_SIZE}-octet record: "
                "the stream ends inside a frame, so the residue is reported as a truncation")
        return {"frames": self._frames, "residual_octets": 0, "resync": "NOT_MODELLED_FIXED_SIZE_RECORDS",
                "acceptance": NOT_RUN, "observed_on": OBSERVED_ON}


# --------------------------------------------------------------------------- the signal field
def parse_selector(selector: Any) -> tuple[int, int, int]:
    """Split the register's ``identifier:start:width`` selector, refusing anything else."""
    require(type(selector) is str, "SELECTOR_TYPE", f"selector is {type(selector).__name__}: the register spells it as three decimal numbers")
    parts = selector.split(":")
    require(len(parts) == 3, "SELECTOR_SHAPE", f"selector {selector!r}: expected bus frame identifier, bit offset and bit width as " "identifier:start:width")
    numbers: list[int] = []
    for part in parts:
        require(part.isdigit() and bool(part), "SELECTOR_DIGITS", f"selector {selector!r} has a non-decimal part {part!r}")
        numbers.append(int(part))
    identifier, start, width = numbers
    require(width in DATA_WIDTHS.values(), "SIGNAL_WIDTH_UNSUPPORTED",
            f"{width}-bit signal in selector {selector!r}: the register's CAN row law admits unsigned "
            f"little-endian {sorted(DATA_WIDTHS.values())}")
    require(start + width <= MAX_DLC * 8, "SIGNAL_OUTSIDE_FRAME", f"signal at bit {start} of width {width} runs past the {MAX_DLC * 8}-bit data field of a " "classic CAN frame")
    return identifier, start, width


def pack_fields(fields: list[tuple[int, int, int]], *, length: int) -> bytes:
    """Pack ``(bit offset, bit width, value)`` unsigned little-endian fields into ``length`` octets.

    Bits the fields do not occupy are written as zero, so the payload states which bits are used instead
    of leaving a reader to wonder whether a stale one carried meaning.
    """
    require(type(fields) is list and fields, "FIELD_LIST", "pack_fields takes a non-empty list of (start, width, value) triples")
    require(type(length) is int and 0 < length <= MAX_PAYLOAD, "PACK_LENGTH_OUT_OF_RANGE", f"length {length!r}: a classic CAN data field is 1..{MAX_PAYLOAD} octets")
    mask = payload = 0
    for start, width, value in fields:
        require(type(start) is int and type(width) is int and type(value) is int, "FIELD_TYPE", f"field {(start, width, value)!r}: offsets, widths and values are all ints")
        require(0 <= start and 0 < width and start + width <= length * 8, "FIELD_OUTSIDE_PAYLOAD", f"field at bit {start} of width {width} does not fit {length * 8} payload bits")
        require(0 <= value < (1 << width), "FIELD_VALUE_OVERFLOW", f"value {value} for a {width}-bit field at bit {start}: an unsigned field holds " f"0..{(1 << width) - 1}")
        used = ((1 << width) - 1) << start
        require(not mask & used, "FIELD_BITS_OVERLAP", f"field bits {start}..{start + width - 1} overlap an already-assigned field: one frame " "cannot carry two signals in the same bit")
        mask |= used
        payload |= value << start
    return payload.to_bytes(length, "little")


def unpack_fields(raw: bytes, fields: list[tuple[int, int]]) -> list[int]:
    """Read back the ``(bit offset, bit width)`` fields of a little-endian payload."""
    require(type(raw) is bytes, "PAYLOAD_TYPE", f"payload is {type(raw).__name__}: expected bytes")
    word = int.from_bytes(raw, "little")
    return [(word >> start) & ((1 << width) - 1) for start, width in fields]


# --------------------------------------------------------------------------- the register read
def resolve_can_row(target: str = TARGET, edition: str = EDITION, selector: str = SELECTOR
                    ) -> dict[str, Any]:
    """Resolve one tuple through the read-only Edition 6 seam and return the frame law it licenses.

    This is the symbol the ledger row is cited against, so the whole resolution is here rather than in a
    constant: :func:`seam.catalogue_row_for` is the register's own keyed table read at call time,
    :func:`seam.ledger_rows` supplies the committed row whose fields must agree with it,
    :func:`seam.obligations` states the loss and preservation sets in the register's words, and
    :func:`seam.admission` reports what the ledger admits -- which, at base, is nothing, because the row
    is still a ``DECLARATION``. An unbound seam refuses ``LEDGER_SEAM_UNBOUND`` before any of that.
    """
    authority = seam.catalogue_row_for(target, edition, selector)
    require(authority["target"] == TARGET, "TARGET_NOT_CAN",
            f"the register row for {(target, edition, selector)} names target {authority['target']!r}: "
            f"{__name__} is the classic-CAN frame layer and binds no other transport")
    require(authority["member"] in CAN_MEMBER_KINDS, "MEMBER_UNSUPPORTED",
            f"the register declares member {authority['member']!r} for {(target, edition, selector)}: a "
            f"classic frame carries a read property or an event, so {list(CAN_MEMBER_KINDS)}")
    datatype = authority["datatype"]
    require(datatype in DATA_WIDTHS, "DATATYPE_UNSUPPORTED", f"register datatype {datatype!r}: LANGUAGE.md:48 as the row states it admits " f"{sorted(DATA_WIDTHS)} little-endian unsigned integers only")
    identifier, start, width = parse_selector(authority["selector"])
    require(DATA_WIDTHS[datatype] == width, "DATATYPE_WIDTH_DISAGREES",
            f"datatype {datatype} is {DATA_WIDTHS[datatype]} bits but the selector {authority['selector']} "
            f"declares a {width}-bit signal: the tuple cannot name two widths for one field")
    require(identifier <= SFF_ID_MAX, "IDENTIFIER_OUTSIDE_REGISTER_LAW",
            f"identifier {identifier} exceeds the {SFF_ID_MAX} the row's own unit_convention allows: "
            "the 29-bit extended layout is modelled by this module but no registered tuple may use it")
    obligations = seam.obligations(authority)
    require("meaning" in obligations["mandatory"], "OBLIGATION_SHAPE_UNSUPPORTED",
            f"register row for {(target, edition, selector)} makes {sorted(obligations['mandatory'])} "
            "mandatory, which does not include 'meaning': a frame cannot carry a member name, so the "
            "projection's authority is precisely the preserved meaning")
    unit_factor = seam.unscaled_unit_factor(authority["unit"], seam.conversion_factor, require)
    declared = [row for row in seam.ledger_rows(target, edition, selector) if row.get("kind") == "catalogue"]
    require(len(declared) == 1, "LEDGER_ROW_ABSENT",
            f"the interoperability ledger carries {len(declared)} catalogue rows for "
            f"{(target, edition, selector)}: exactly one is required before a frame layer may key to it")
    row = declared[0]
    drift = seam.row_drift_from_register(authority, row)
    require(not drift, "ROW_DISAGREES_WITH_REGISTER", f"the ledger row {row.get('id')!r} and the pinned register disagree on {list(drift)}: a leg " "keyed to two copies of one tuple is keyed to nothing")
    require(sorted(row.get("permitted_loss", [])) == sorted(obligations["loss"]), "ROW_LOSS_DRIFTS",
            f"row {row.get('id')} permits loss {row.get('permitted_loss')} but the register declares "
            f"{obligations['loss']}")
    require(direction_admissible(row), "DIRECTION_UNSUPPORTED", f"row {row.get('id')} states direction {row.get('direction')!r}: this module projects the " "out-bound leg only")
    return {"schema": "zarc.oaif6-can-frame-binding/1", "family": "CAN",
            "tuple": [target, edition, selector], "row_id": row["id"], "row": dict(row),
            "authority_row": dict(authority), "obligations": {"loss": list(obligations["loss"]),
                                                              "mandatory": sorted(obligations["mandatory"])},
            "signal": {"identifier": identifier, "start": start, "width": width, "datatype": datatype,
                       "octets": width // 8, "byte_order": "little", "unused_bits": "ZERO_FILLED"},
            "unit": authority["unit"], "unit_factor": unit_factor,
            "admission": seam.admission(target, edition, selector, DIRECTION),
            "authority": seam.authority_state(), "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
            "native_protocol_support": NOT_CONFERRED,
            "scope": "REGISTER_ROW_RESOLUTION_AND_CLASSIC_FRAME_LAYOUT_NO_BUS_CONTACTED"}


def direction_admissible(row: dict[str, Any]) -> bool:
    """True when the row states the one direction this module can project."""
    return row.get("direction") == DIRECTION


def encode_frame_for_tuple(value: Any, *, selector: str | None = None) -> dict[str, Any]:
    """Project one registered value onto its classic CAN frame and return the record with its authority.

    ``value`` is the uint16 the tuple names; it is packed little-endian into the signal's bit range, the
    unused bits stay zero, and the record is the 16-octet classic-frame layout. The identity the register
    declares lost is not carried in the frame: it is named as lost in the returned record instead.
    """
    binding = resolve_can_row() if selector is None else resolve_can_row(selector=selector)
    signal = binding["signal"]
    require(type(value) is int, "SIGNAL_VALUE_TYPE", f"value {value!r} is {type(value).__name__}: the registered datatype is unsigned, so an int " "is the only thing this projection accepts")
    limit = (1 << signal["width"]) - 1
    require(0 <= value <= limit, "SIGNAL_VALUE_OUT_OF_RANGE",
            f"value {value} for the {signal['width']}-bit unsigned field at bit {signal['start']} of "
            f"frame {signal['identifier']}: the field holds 0..{limit}")
    length = (signal["start"] + signal["width"] + 7) // 8
    payload = pack_fields([(signal["start"], signal["width"], value)], length=length)
    payload = payload + ZERO_PAD[:MAX_PAYLOAD - len(payload)]
    frame = encode_frame(signal["identifier"], payload)
    frame.update({"row_id": binding["row_id"], "tuple": tuple(binding["tuple"]),
                  "datatype": signal["datatype"], "unit": binding["unit"], "unit_factor": str(
                      binding["unit_factor"]),
                  "meaning": binding["authority_row"]["meaning"],
                  "declared_loss": list(binding["obligations"]["loss"]),
                  "preserved": sorted(binding["obligations"]["mandatory"]),
                  "identity": "IDENTITY_LOSS_ACKNOWLEDGED_FRAME_CARRIES_NO_MEMBER_NAME",
                  "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
                  "native_protocol_support": NOT_CONFERRED})
    return frame


def decode_frame_for_tuple(raw: bytes) -> dict[str, Any]:
    """Read a projected value back out of one record, naming the row it was resolved against."""
    binding = resolve_can_row()
    signal = binding["signal"]
    frame = decode_frame(raw)
    require(not frame["extended"], "EXTENDED_ID_NOT_REGISTERED", "the record uses the 29-bit extended identifier, which no registered CAN tuple may state")
    require(not frame["rtr"], "REMOTE_REQUEST_NOT_A_VALUE", "the record is a remote request: it carries no signal value to project")
    require(frame["identifier"] == signal["identifier"], "IDENTIFIER_NOT_THE_REGISTERED_FRAME",
            f"the record carries identifier {frame['identifier']} but the registered selector "
            f"{binding['tuple'][2]} names {signal['identifier']}: a frame from another tuple is not this "
            "row's projection")
    fields = [(signal["start"], signal["width"])]
    needed = (signal["start"] + signal["width"] + 7) // 8
    observed = unpack_fields(frame["payload"][:needed], fields)
    frame.update({"value": observed[0], "row_id": binding["row_id"], "tuple": tuple(binding["tuple"]),
                  "datatype": signal["datatype"], "unit": binding["unit"],
                  "unit_factor": str(binding["unit_factor"]),
                  "meaning": binding["authority_row"]["meaning"],
                  "declared_loss": list(binding["obligations"]["loss"]),
                  "preserved": sorted(binding["obligations"]["mandatory"]),
                  "admission": binding["admission"], "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
                  "native_protocol_support": NOT_CONFERRED})
    return frame


def module_law() -> dict[str, Any]:
    """The constants this module grades itself against, so a test can name them instead of copying them."""
    return {"tuple": CAN_TUPLE, "direction": DIRECTION, "record_octets": RECORD_SIZE,
            "record_fields": [list(entry) for entry in RECORD_FIELDS],
            "sff_identifier_max": SFF_ID_MAX, "eff_identifier_max": EFF_ID_MAX,
            "max_dlc": MAX_DLC, "max_payload_octets": MAX_PAYLOAD, "crc_degree": CRC_DEGREE,
            "crc_poly": CRC_POLY, "stuff_run_limit": 5, "data_widths": dict(DATA_WIDTHS),
            "member_kinds": list(CAN_MEMBER_KINDS), "crc8_check_vector": [CRC8_INPUT.decode("ascii"),
                                                                          hex(CRC8_EXPECTED)],
            "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
            "native_protocol_support": NOT_CONFERRED}


__all__ = ["ARBITRATION_LAYOUT", "CAN_MEMBER_KINDS", "CAN_TUPLE", "CRC8_EXPECTED", "CRC8_INPUT",
           "CRC8_POLY", "CRC_DEGREE", "CRC_POLY", "CRC_PREFIX_OCTETS", "DIRECTION", "DATA_WIDTHS",
           "EDITION", "EFF_ID_BITS", "EFF_ID_MAX", "ERROR_FLAG", "IDE_BIT_INDEX", "IDE_FLAG", "ID_MASK",
           "MAX_DLC", "MAX_PAYLOAD", "NOT_CONFERRED", "NOT_ESTABLISHED", "NOT_RUN", "OBSERVED_ON",
           "RECORD_FIELDS", "RECORD_LAYOUT", "RECORD_SIZE", "RTR_FLAG", "SELECTOR", "SFF_ID_BITS",
           "SFF_ID_MAX", "TARGET", "TRAILER_BITS", "CanFrameRefusal", "arbitration_word",
           "build_bit_stream", "check_identifier", "crc15", "crc8_self_check", "crc_remainder",
           "data_bits", "decode_frame", "decode_frame_for_tuple", "direction_admissible", "encode_frame",
           "encode_frame_for_tuple", "field_shape", "frame_fields", "module_law", "pack_fields",
           "parse_bit_stream", "parse_selector", "record_crc", "require", "resolve_can_row", "run_state",
           "split_arbitration", "stuff_bits", "trailer_fields", "unstuff_bits", "unpack_fields"]
