# SPDX-License-Identifier: Apache-2.0
"""ZARC Edition 6 DBC text parser, signal bit codec and pinned-tuple binding.

DBC is a CAN database *file format*: a text description of nodes, messages and signals, written by a
tool and read by a tool. This module implements the grammar subset the Edition 6 row ``E6I-24-DBC`` needs
(``VERSION``, ``BU_``, ``BO_``, ``SG_``, ``CM_``, ``VAL_``, ``BA_DEF_``, ``BA_DEF_DEF_``, ``BA_``), the
bit-level encode and decode those descriptions imply, and the exact binding between one Edition 6 mapping
tuple and one ``BO_``/``SG_`` pair in a parsed document. Round trip means what it says: :func:`render_dbc`
emits text that :func:`parse_dbc` reads back to an equal document.

Byte order follows the ``@`` law: the character after the bit width and the digit after ``@`` must state
the same layout, where ``+``/``0`` is Intel little-endian and ``-``/``1`` is Motorola big-endian, and the
final ``+``/``-`` is the sign. In DBC's flat bit numbering index ``b`` is byte ``b // 8`` bit ``b % 8``.
An Intel signal puts its least significant bit at ``start_bit`` and grows upward; a Motorola signal puts
its **most** significant bit at ``start_bit`` and walks downward within that byte, continuing at bit 7 of
the next higher byte -- so a 16-bit signal starting at bit 7 spans 7,6,5,4,3,2,1,0,15,14,13,12,11,10,9,8,
which is byte 0 then byte 1: big-endian, as the hand-computed vectors in the paired test assert.

What this is not. It is an in-process text-and-bit codec only. It opens no socket, never runs a CAN
controller, never speaks to a Vector toolchain and validates nothing against a live bus: the DBC grammar is
a Vector Informatik specification and the Edition 6 subset is an OAIF one, so an external owner stands on
both sides of this file. ``LANGUAGE.md:48`` restricts DBC to little-endian uint8/16/32/64 signals with a
frame id inside 0-2047 and a width inside 64 bits, which is why :func:`dbc_signal_for_tuple` refuses a
Motorola or signed layout for the tuple even though :func:`encode_signal` can pack one. Encoding a value
here is evidence that ZARC resolves the tuple and produces bytes for it; it is not evidence of target
behavior, of interoperability with any DBC reader, or of any evidence level L1-L4.

Every malformed, truncated, ambiguous or out-of-subset input refuses with a :class:`DbcRefusal` naming the
rule it holds. Two omissions are declared rather than papered over: ``SG_MUL_VAL_`` multiplexing is not
parsed at all -- it is the loss ``E6I-24-DBC`` permits, so a multiplexed layout is refused instead of being
flattened into a signal that does not exist -- and ``GenMsgCycleTime``/``GenMsgSendType`` attribute values
are parsed and rendered but never projected, because the Edition 6 tuple has no timing axis to put them on.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import math
import re

from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, catalogue_rows, check_frame_selector, conversion_factor, load_ledger,
    require_admitted, resolve_named_type,
)

#: Machine token carried by every refusal this module raises, so a caller branches on the rule that fired
#: instead of on prose. The paired test asserts every token here is unique and raised in this module.
REASON_VOCABULARY = (
    "ATTRIBUTE_OWNER_UNSUPPORTED", "ATTRIBUTE_TARGET_ABSENT", "ATTRIBUTE_TYPE",
    "ATTRIBUTE_TYPE_UNSUPPORTED", "ATTRIBUTE_UNDEFINED", "ATTRIBUTE_VALUE_MALFORMED",
    "BIT_INDEX_UNSUPPORTED", "BO_MALFORMED", "BO_MULTIPLEX_UNSUPPORTED", "BO_TX_UNSUPPORTED",
    "BYTE_ORDER_CONTRADICTION", "BYTE_ORDER_UNSUPPORTED", "BU_MALFORMED", "BU_MISSING",
    "COMMENT_MALFORMED", "COMMENT_TARGET_ABSENT", "CONSTRUCT_UNSUPPORTED", "DUPLICATE_MESSAGE_ID",
    "DUPLICATE_MESSAGE_NAME", "DUPLICATE_ATTRIBUTE", "DUPLICATE_NODE", "DUPLICATE_SIGNAL_NAME", "DUPLICATE_VALUE_TABLE",
    "FACTOR_NOT_POSITIVE", "IDENTIFIER_INVALID", "INPUT_BOUNDS", "INPUT_TYPE", "INTEGER_REQUIRED",
    "LAYOUT_BINDING_ABSENT", "MESSAGE_EMPTY", "MESSAGE_SIZE_UNSUPPORTED", "NAME_TARGET_MISMATCH",
    "NEGATIVE_LENGTH", "NO_MESSAGES", "NUMBER_MALFORMED", "PAYLOAD_SIZE", "RAW_OUT_OF_CONTAINER",
    "RECEIVER_IS_TRANSMITTER", "RECEIVER_UNDEFINED", "RANGE_EXCLUDES_RAW", "RANGE_INVERTED",
    "SCALE_NOT_INTEGER", "SIGNAL_BEYOND_MESSAGE", "SIGNAL_MALFORMED", "SIGNAL_OWNER_STALE",
    "STATEMENT_ORDER_INVALID", "STATEMENT_UNTERMINATED", "TARGET_ARITY_INVALID", "TEXT_CONTROL_CHARACTER",
    "TRANSMITTER_UNDEFINED", "TRUNCATED_FILE", "TUPLE_DATATYPE_MISMATCH", "TUPLE_DIRECTION_UNSUPPORTED",
    "TUPLE_UNBOUND", "UNIT_INCONSISTENT", "UNIT_MISMATCH", "VALUE_NOT_IN_SCALE_GRID",
    "VALUE_TABLE_MALFORMED", "VERSION_MALFORMED", "VERSION_MISSING",
)

#: Refusals that mean "outside the Edition 6 subset" rather than "broken DBC document".
SUBSET_REFUSALS = ("BYTE_ORDER_UNSUPPORTED", "FACTOR_NOT_POSITIVE", "MESSAGE_SIZE_UNSUPPORTED",
                   "TUPLE_DATATYPE_MISMATCH", "TUPLE_DIRECTION_UNSUPPORTED", "UNIT_INCONSISTENT",
                   "UNIT_MISMATCH")

#: The target this codec keys to, as the ledger spells it. Edition, member, datatype, unit and meaning are
#: read from the ledger row at call time (:func:`edition6_row`) and are stated nowhere in this file.
TARGET = "DBC"
DIRECTION = "out"

DOCUMENT_SCHEMA = "zarc.oaif6-dbc-document/1"
RECORD_SCHEMA = "zarc.oaif6-dbc-tuple-projection/1"
LOOKUP_SCHEMA = "zarc.oaif6-dbc-tuple-lookup/1"
SCOPE = "DBC_EDITION6_TUPLE_PROJECTION_IN_PROCESS_NOT_BUS_TRAFFIC"
LOOKUP_SCOPE = "METADATA_LOOKUP_ONLY_NOT_TRANSPORT"
#: Conventional DBC spelling of "this signal has no named receiver".
NO_RECEIVER = "Vector__XXX"

#: Bounds. A classic DBC frame carries at most 8 bytes and the Edition 6 subset stays inside that.
MAX_INPUT = 256 * 1024
MAX_STATEMENT = 4096
MAX_NODES = 64
MAX_MESSAGES = 64
MAX_SIGNALS = 96
MAX_FRAME_BYTES = 8
WIDTHS = (8, 16, 32, 64)

#: Constructs this subset interprets; anything else in the file refuses rather than being skipped.
KNOWN_TOKENS = ("BA_", "BA_DEF_", "BA_DEF_DEF_", "BO_", "BU_", "CM_", "SG_", "VAL_", "VERSION")
TX_MARKERS = ("TX", "TXNW")
MULTIPLEX_MARKERS = ("BUGFIX", "EV4", "EV5", "EV6", "EV7", "EV8", "G8")

_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
_NAME_LIST = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INTEGER = re.compile(r"-?(?:0|[1-9][0-9]*)")
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?")
_MARKERS = re.compile(r"(?P<marker>BUGFIX|EV[4-8]|G8|TXNW|TX)(?::[0-9]+)?_")
_VERSION = re.compile(r'^VERSION\s+"(?P<text>[^"]*)"$')
_MESSAGE = re.compile(r"^BO_\s+(?P<id>[0-9]{1,4})\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*:\s*"
                      r"(?P<size>[0-9]{1,2})\s+(?P<transmitter>\S+)$")
_SIGNAL = re.compile(r"(?P<keyword>SG_)?\s*(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
                     r"(?P<multiplex>\s+(?:M|m[0-9]+|s[0-9]+))?\s*:\s*(?P<start>[0-9]{1,2})\s*\|\s*"
                     r"(?P<length>-?[0-9]{1,2})\s*(?P<order>[+-])\s*@\s*(?P<flag>[01])\s*(?P<sign>[+-])\s*"
                     r"\(\s*(?P<factor>[^,\s)]+)\s*,\s*(?P<offset>[^)\s]+)\s*\)\s*"
                     r"\[\s*(?P<minimum>[^\s|\]]+)\s*\|\s*(?P<maximum>[^\s\]]+)\s*\]\s*"
                     r'"(?P<unit>[^"]*)"(?:\s+(?P<receivers>.*))?$')
_FILE_COMMENT = re.compile(r'^"(?P<text>[^"]*)"$')
_MESSAGE_COMMENT = re.compile(r'^BO_\s+(?P<id>[0-9]{1,4})\s+"(?P<text>[^"]*)"$')
_SIGNAL_COMMENT = re.compile(r'^SG_\s+(?P<id>[0-9]{1,4})\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s+'
                             r'"(?P<text>[^"]*)"$')
_NODE_COMMENT = re.compile(r'^BU_\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s+"(?P<text>[^"]*)"$')
_VALUE_TABLE = re.compile(r"^(?P<id>[0-9]{1,4})\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s+(?P<entries>.*)$")
_VALUE_ENTRY = re.compile(r'\s*(?P<value>-?(?:0|[1-9][0-9]*))\s+"(?P<label>[^"]*)"')
_VALUE_TAIL = re.compile(r'(?:\s*,?\s*(?:0|[1-9][0-9]*)\s+"[^"]*")*\s*$')
_DEFINITION = re.compile(r'^(?:(?P<owner>BO_|BU_|SG_|NETWORK)\s+)?"(?P<name>[^"]+)"\s+'
                         r"(?P<type>[A-Z][A-Z0-9_]*)(?:\s+(?P<params>.*))?$")
_DEFAULT = re.compile(r'^"(?P<name>[^"]+)"\s+(?P<value>.+)$')
_INSTANCE = re.compile(r'^"(?P<name>[^"]+)"\s+(?P<tail>.*)$')
_LABELS = re.compile(r'"[^"]*"')
_ENUM_FORM = re.compile(r'^"[^"]*"(?:,"[^"]*")*$')
_QUOTED = re.compile(r'^"(?P<body>.*)"$')

#: Attribute value types this subset interprets, and the shape each one demands.
ATTRIBUTE_TYPES = {"INT": "integer", "HEX": "integer", "FLOAT": "number", "STRING": "text",
                   "ENUM": "labels"}
#: The object an attribute may be declared against; ``None`` is a document-level attribute.
ATTRIBUTE_OWNERS = (None, "BO_", "BU_", "SG_", "NETWORK")


class DbcRefusal(ValueError):
    """Refusal carrying the machine token from :data:`REASON_VOCABULARY` that fired."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.subset_only = reason in SUBSET_REFUSALS
        super().__init__(f"{reason}: {detail}")


def refuse(reason: str, detail: str) -> None:
    raise DbcRefusal(reason, detail)


def require(condition: bool, reason: str, detail: str) -> None:
    if not condition:
        refuse(reason, detail)


def _quoted(text: str) -> str:
    for char in text:
        require(char not in '"\r\n\t', "TEXT_CONTROL_CHARACTER", f"quoted DBC text {text!r}: a double quote, carriage return or tab cannot be carried in a DBC string; the format defines no escape for one")
    return f'"{text}"'


def _strip_comment(line: str) -> str:
    quote = False
    index = 0
    while index < len(line):
        char = line[index]
        if char == '"':
            quote = not quote
        elif char == "/" and not quote and line[index + 1:index + 2] == "/":
            return line[:index]
        index += 1
    return line


def _statements(text: str) -> list[tuple[int, str]]:
    """Logical statements with their first line number: quote-joined, comment-stripped.

    A DBC statement ends at ``;`` (CM_, VAL_, BA_*), at the newline (VERSION, BU_, BO_, SG_), or at the end
    of a balanced quote run. Joining on quote parity is what lets a multi-line ``CM_`` parse; reaching
    end-of-file with a quote still open is the truncation :func:`parse_dbc` refuses.
    """
    lines = text.splitlines()
    out: list[tuple[int, str]] = []
    buffer = ""
    start = 0
    for number, raw in enumerate(lines, 1):
        line = _strip_comment(raw)
        if not buffer and not line.strip():
            continue
        if not buffer:
            start, buffer = number, line
        else:
            buffer = f"{buffer}\n{line}"
        require(len(buffer) <= MAX_STATEMENT, "STATEMENT_UNTERMINATED", f"statement starting at line {start} runs past the {MAX_STATEMENT}-byte bound; expected a terminated DBC statement")
        if buffer.count('"') % 2 == 0:
            out.append((start, buffer))
            buffer = ""
    require(not buffer.strip(), "TRUNCATED_FILE", f"line {start}: the file ends inside an unterminated statement or an open quoted string")
    return out


def _normalize(statement: str) -> str:
    return " ".join(statement.split())


def _identifier(name: str, where: str) -> str:
    require(_IDENTIFIER.fullmatch(name) is not None, "IDENTIFIER_INVALID", f"{where} identifier {name!r}: not a DBC identifier; expected 1-64 characters of [A-Za-z0-9_] starting with a letter or underscore")
    return name


def _number(text: str, where: str) -> str:
    require(_INTEGER.fullmatch(text) is not None or _NUMBER.fullmatch(text) is not None, "NUMBER_MALFORMED", f"{where} numeric field {text!r}: not a canonical DBC number; expected an optional minus, no leading zero and no trailing zero run in the fraction")
    return text


def _scale(text: str, where: str) -> int:
    _number(text, where)
    require(_INTEGER.fullmatch(text) is not None, "SCALE_NOT_INTEGER", f"{where} {text!r}: fractional factor or offset. The Edition 6 DBC subset admits an integral scale only, because a fractional one is a unit conversion the row does not declare (README.md:19 preserves unit exactly)")
    return int(text)


def _marker_role(text: str) -> str | None:
    match = _MARKERS.match(text)
    return match.group("marker") if match else None


def _nodes(rest: str) -> list[str]:
    head, colon, tail = rest.partition(":")
    require(colon, "BU_MALFORMED", f"BU_ record {rest!r}: malformed node list; the colon closing the optional leading transmitter name is missing")
    names = _NAME_LIST.findall(head) + _NAME_LIST.findall(tail)
    require(1 <= len(names) <= MAX_NODES, "BU_MALFORMED", f"BU_ record {rest!r}: {len(names)} node names; expected 1-{MAX_NODES}")
    require(head.split() in ([], [names[0]]), "BU_MALFORMED", f"BU_ record {rest!r}: text before the colon must be empty or the single leading node name")
    seen: list[str] = []
    for name in names:
        _identifier(name, "BU_ node")
        require(name not in seen, "DUPLICATE_NODE", f"BU_ node {name!r}: the same node appears twice in one BU_ record")
        seen.append(name)
    return seen


def _signal(body: str) -> dict:
    match = _SIGNAL.match(_normalize(body))
    require(match is not None, "SIGNAL_MALFORMED", f"SG_ record {body!r}: malformed signal declaration; expected name, colon, start bit, width, byte order, @ flag, sign, factor, offset, minimum, maximum, quoted unit and receivers")
    multiplex = match.group("multiplex")
    name = _identifier(match.group("name"), "SG_ signal")
    require(multiplex is None, "BO_MULTIPLEX_UNSUPPORTED", f"signal {name!r} carries multiplexer token {str(multiplex).strip()!r}: multiplexing is the loss E6I-24-DBC permits, so this codec refuses the layout instead of flattening it into a signal that does not exist")
    length_text = match.group("length")
    require(match.group("length") != "0", "NEGATIVE_LENGTH", f"signal {name!r} declares a zero-bit width; a signal must be at least one bit wide")
    require(not length_text.startswith("-"), "NEGATIVE_LENGTH", f"signal {name!r}: declared length {length_text}; a signal is at least one bit wide, so a negative length is a grammar error rather than an empty signal")
    order, flag = match.group("order"), match.group("flag")
    require((flag == "0") == (order == "+"), "BYTE_ORDER_CONTRADICTION", f"signal {name!r}: the width marker says byte order {order!r} but the @ field says {flag!r}. The @ law is 0/+ = Intel little-endian and 1/- = Motorola big-endian, so the two spellings must agree; a document that contradicts itself selects no layout")
    receivers = match.group("receivers").split() if match.group("receivers") else []
    for receiver in receivers:
        _identifier(receiver, "SG_ receiver")
    return {"name": name, "start_bit": int(match.group("start")), "length": int(length_text),
            "byte_order": order, "signed": match.group("sign") == "-",
            "factor": _scale(match.group("factor"), f"signal {name} factor"),
            "offset": _scale(match.group("offset"), f"signal {name} offset"),
            "minimum": _number(match.group("minimum"), f"signal {name} minimum"),
            "maximum": _number(match.group("maximum"), f"signal {name} maximum"),
            "unit": match.group("unit"), "receivers": receivers}


def raw_extremes(signal: dict) -> tuple[int, int]:
    """The two raw integers the signal's container width can hold."""
    width = int(signal["length"])
    require(width > 0, "NEGATIVE_LENGTH", f"raw_extremes: width {width} is not a positive bit count")
    if signal["signed"]:
        return -(1 << (width - 1)), (1 << (width - 1)) - 1
    return 0, (1 << width) - 1


def bit_layout(signal: dict) -> list[int]:
    """The DBC bit indices this signal occupies, most significant value bit first."""
    require(type(signal) is dict and {"start_bit", "length", "byte_order"} <= set(signal), "SIGNAL_MALFORMED", f"bit_layout signal is {type(signal).__name__}: expected a parsed signal record naming start_bit, length and byte_order")
    order = signal["byte_order"]
    require(order in "+-", "BYTE_ORDER_UNSUPPORTED", f"signal {signal.get('name')!r}: byte order {order!r}; the field after the width admits + or - only")
    return _walk(int(signal["start_bit"]), int(signal["length"]), order)


def _walk(start: int, length: int, order: str) -> list[int]:
    if order == "+":
        return list(range(start + length - 1, start - 1, -1))
    indices: list[int] = []
    position = start
    for _ in range(length):
        require(0 <= position < 8 * MAX_FRAME_BYTES, "BIT_INDEX_UNSUPPORTED", f"big-endian bit walk left the {8 * MAX_FRAME_BYTES}-bit frame at index {position} (start {start}, length {length})")
        indices.append(position)
        position = position - 1 if position % 8 else position + 15
    return indices


def container_span(signal: dict) -> tuple[int, int]:
    """(lowest, highest) frame bit the signal touches, per its own byte order."""
    indices = bit_layout(signal)
    return min(indices), max(indices)


def _lookup_message(document: dict, message_id: int, where: str) -> dict:
    for message in document["messages"]:
        if message["id"] == message_id:
            return message
    refuse("NAME_TARGET_MISMATCH", f"{where} references message id {message_id}, which no BO_ record declares; the document carries {[entry['id'] for entry in document['messages']]}")
    raise AssertionError  # unreachable: refuse always raises


def find_signal(document: dict, message_id: int, signal_name: str) -> tuple[dict, dict]:
    require(type(document) is dict and document.get("schema") == DOCUMENT_SCHEMA, "INPUT_TYPE", f"find_signal document is {type(document).__name__}: expected a parsed DBC document")
    require(type(message_id) is int and not isinstance(message_id, bool), "INTEGER_REQUIRED", f"find_signal message_id {message_id!r}: expected an int message identifier")
    message = _lookup_message(document, message_id, "find_signal")
    for signal in message["signals"]:
        if signal["name"] == signal_name:
            return message, signal
    refuse("NAME_TARGET_MISMATCH", f"message {message_id} carries no signal {signal_name!r}; its signals are {[entry['name'] for entry in message['signals']]}")
    raise AssertionError  # unreachable: refuse always raises


def encode_signal(document: dict, message_id: int, signal_name: str, *, raw: int | None = None,
                  physical: Decimal | int | float | None = None) -> tuple[bytes, bytes]:
    """Place one signal value in a zero-filled frame; return ``(payload, used-bit mask)``."""
    message, signal = find_signal(document, message_id, signal_name)
    if raw is None:
        require(physical is not None, "INTEGER_REQUIRED", f"encode_signal {signal_name}: neither a raw nor a physical value was given")
        raw = physical_to_raw(signal, physical)
    require(type(raw) is int and not isinstance(raw, bool), "INTEGER_REQUIRED", f"encode_signal {signal_name}: raw {raw!r} is {type(raw).__name__}; expected an int")
    low, high = raw_extremes(signal)
    require(low <= raw <= high, "RAW_OUT_OF_CONTAINER", f"signal {signal_name}: raw {raw} is outside the {signal['length']}-bit container {low}..{high}; a wider value would silently truncate")
    payload = bytearray(message["size"])
    mask = bytearray(message["size"])
    # bit_layout lists the most significant value bit first, so walk it backwards for value bit N.
    for index, bit in enumerate(reversed(bit_layout(signal))):
        byte, offset = divmod(bit, 8)
        payload[byte] |= ((raw >> index) & 1) << offset
        mask[byte] |= 1 << offset
    return bytes(payload), bytes(mask)


def decode_signal(document: dict, message_id: int, signal_name: str, payload: bytes) -> dict:
    """Read one signal out of a frame, returning its raw and physical values exactly."""
    message, signal = find_signal(document, message_id, signal_name)
    require(type(payload) is bytes and len(payload) == message["size"], "PAYLOAD_SIZE", f"decode_signal {signal_name}: payload is {len(payload) if type(payload) is bytes else type(payload).__name__} bytes; expected exactly the {message['size']} bytes of BO_ message {message_id}")
    raw = 0
    for index, bit in enumerate(reversed(bit_layout(signal))):
        byte, offset = divmod(bit, 8)
        raw |= ((payload[byte] >> offset) & 1) << index
    if signal["signed"] and raw >= (1 << (signal["length"] - 1)):
        raw -= 1 << signal["length"]
    return {"message_id": message_id, "signal": signal_name, "signed": signal["signed"],
            "byte_order": signal["byte_order"], "raw": raw, "physical": raw_to_physical(signal, raw)}


def raw_to_physical(signal: dict, raw: int) -> Decimal:
    """Apply the DBC linear law ``physical = raw * factor + offset`` exactly."""
    require(type(raw) is int and not isinstance(raw, bool), "INTEGER_REQUIRED", f"raw_to_physical raw {raw!r} is {type(raw).__name__}; expected an int")
    low, high = raw_extremes(signal)
    require(low <= raw <= high, "RAW_OUT_OF_CONTAINER", f"raw_to_physical: raw {raw} is outside the {signal['length']}-bit container {low}..{high}")
    return Decimal(raw) * Decimal(signal["factor"]) + Decimal(signal["offset"])


def physical_to_raw(signal: dict, value: Decimal | int | float) -> int:
    """Invert the linear law, refusing anything not exactly on the signal's scale grid."""
    require(not isinstance(value, bool) and type(value) in (int, float, Decimal), "INTEGER_REQUIRED", f"physical_to_raw value {value!r} is {type(value).__name__}; expected int, float or Decimal")
    if isinstance(value, float):
        require(math.isfinite(value), "NUMBER_MALFORMED", f"physical_to_raw value {value!r}: a non-finite value has no raw representation")
        value = Decimal(str(value))
    exact = (Fraction(value) - Fraction(signal["offset"])) / Fraction(signal["factor"])
    require(exact.denominator == 1, "VALUE_NOT_IN_SCALE_GRID", f"signal {signal['name']}: physical {value} is not a whole multiple of factor {signal['factor']} offset {signal['offset']}; rounding it would invent a value the DBC scale grid cannot carry")
    raw = int(exact)
    low, high = raw_extremes(signal)
    require(low <= raw <= high, "RAW_OUT_OF_CONTAINER", f"signal {signal['name']}: physical {value} maps to raw {raw}, outside the container {low}..{high}")
    return raw


def _terminated(body: str, where: str) -> str:
    inner = _normalize(body)
    require(inner.endswith(";"), "STATEMENT_UNTERMINATED", f"{where} record {body!r}: no semicolon terminates the statement, so the file is truncated mid-record")
    return inner[:-1].strip()


def _comment(document: dict, body: str) -> dict:
    inner = _terminated(body, "CM_")
    for pattern, scope in ((_MESSAGE_COMMENT, "BO_"), (_SIGNAL_COMMENT, "SG_"), (_NODE_COMMENT, "BU_"),
                           (_FILE_COMMENT, "FILE")):
        match = pattern.match(inner)
        if match is None:
            continue
        record: dict = {"scope": scope, "text": match.group("text")}
        if scope == "BO_":
            record["message_id"] = _lookup_message(document, int(match.group("id")), "CM_ BO_")["id"]
        elif scope == "SG_":
            find_signal(document, int(match.group("id")), match.group("name"))
            record["message_id"] = int(match.group("id"))
            record["signal"] = match.group("name")
        elif scope == "BU_":
            require(match.group("name") in document["nodes"], "COMMENT_TARGET_ABSENT", f"CM_ BU_ comments on node {match.group('name')!r}, which no BU_ record declares")
            record["node"] = match.group("name")
        return record
    refuse("COMMENT_MALFORMED", f"CM_ record {inner!r}: unrecognized comment target; expected a file, BO_, SG_ or BU_ comment closed by a semicolon")
    raise AssertionError  # unreachable


def _value_table(document: dict, body: str) -> dict:
    inner = _terminated(body, "VAL_")
    match = _VALUE_TABLE.match(inner)
    require(match is not None, "VALUE_TABLE_MALFORMED", f"VAL_ record {inner!r}: malformed value table; expected a message id, a signal name and value/label pairs")
    message_id = int(match.group("id"))
    _, signal = find_signal(document, message_id, match.group("name"))
    cursor = match.group("entries")
    entries: list[dict] = []
    position = 0
    while True:
        step = _VALUE_ENTRY.match(cursor, position)
        if step is None:
            break
        entries.append({"value": int(step.group("value")), "label": step.group("label")})
        position = step.end()
    require(position and _VALUE_TAIL.match(cursor, position) is not None, "VALUE_TABLE_MALFORMED", f"VAL_ record {inner!r}: text after the last value/label pair, or no pair at all")
    seen = set()
    for entry in entries:
        require(entry["value"] not in seen, "DUPLICATE_VALUE_TABLE", f"VAL_ record for signal {signal['name']}: raw value {entry['value']} is labelled twice")
        seen.add(entry["value"])
    low, high = raw_extremes(signal)
    require(all(low <= entry["value"] <= high for entry in entries), "RAW_OUT_OF_CONTAINER", f"VAL_ record for signal {signal['name']}: a labelled raw value lies outside the {signal['length']}-bit container {low}..{high}")
    return {"message_id": message_id, "signal": signal["name"], "entries": entries}


def _definition(body: str) -> dict:
    inner = _terminated(body, "BA_DEF_")
    match = _DEFINITION.match(inner)
    require(match is not None, "ATTRIBUTE_TYPE", f"BA_DEF_ record {inner!r}: malformed attribute definition; expected an optional owner, a quoted attribute name, an upper-case type and its parameters")
    kind, name = match.group("type"), match.group("name")
    require(kind in ATTRIBUTE_TYPES, "ATTRIBUTE_TYPE_UNSUPPORTED", f"BA_DEF_ attribute {name!r} declares type {kind!r}: this subset interprets only {sorted(ATTRIBUTE_TYPES)}; anything else (REG_DRAFT, an attribute set, a relation) has no Edition 6 meaning to project onto")
    owner = match.group("owner")
    require(owner in ATTRIBUTE_OWNERS, "ATTRIBUTE_OWNER_UNSUPPORTED", f"BA_DEF_ attribute {name!r} is declared against owner {owner!r}")
    params = (match.group("params") or "").strip()
    record = {"kind": "definition", "owner": owner, "name": name, "type": kind, "params": params}
    shape = ATTRIBUTE_TYPES[kind]
    tokens = params.split()
    if shape in ("integer", "number"):
        require(len(tokens) == 2 and all(_INTEGER.fullmatch(token) is not None or _NUMBER.fullmatch(token) is not None for token in tokens), "ATTRIBUTE_VALUE_MALFORMED", f"BA_DEF_ {kind} attribute {name!r}: parameters {params!r}; expected two decimal bounds")
    elif shape == "text":
        require(not params, "ATTRIBUTE_VALUE_MALFORMED", f"BA_DEF_ STRING attribute {name!r} carries parameters {params!r}; a STRING takes none")
    else:
        require(_ENUM_FORM.match(params) is not None, "ATTRIBUTE_VALUE_MALFORMED", f"BA_DEF_ ENUM attribute {name!r}: parameters {params!r}; expected a comma-separated list of quoted labels")
        record["labels"] = [part[1:-1] for part in _LABELS.findall(params)]
    return record


def _default(body: str) -> dict:
    inner = _terminated(body, "BA_DEF_DEF_")
    match = _DEFAULT.match(inner)
    require(match is not None, "ATTRIBUTE_TYPE", f"BA_DEF_DEF_ record {inner!r}: malformed attribute default")
    value = match.group("value").strip()
    quoted = _QUOTED.match(value)
    if quoted is not None:
        require('"' not in quoted.group("body"), "TEXT_CONTROL_CHARACTER", f"BA_DEF_DEF_ default {value!r} contains an unescapable quote")
    return {"kind": "default", "name": match.group("name"), "value": value}


def _attribute_value(kind: str, text: str, name: str, labels: list[str] | None) -> str:
    shape = ATTRIBUTE_TYPES[kind]
    if shape in ("integer", "number"):
        _number(text, f"BA_ {kind} attribute {name!r} value")
        require(shape == "number" or _INTEGER.fullmatch(text) is not None, "INTEGER_REQUIRED", f"BA_ {kind} attribute {name!r}: value {text!r} is not an integer")
        return text
    quoted = _QUOTED.match(text)
    require(quoted is not None, "ATTRIBUTE_VALUE_MALFORMED", f"BA_ {kind} attribute {name!r}: value {text!r}; expected a quoted string")
    value = quoted.group("body")
    require('"' not in value, "TEXT_CONTROL_CHARACTER", f"BA_ {kind} attribute {name!r}: value {text!r} contains an unescapable quote")
    if shape == "labels":
        require(labels is not None and value in labels, "ATTRIBUTE_VALUE_MALFORMED", f"BA_ ENUM attribute {name!r}: value {value!r} is not one of the declared labels {labels}")
    return value


def _split_fields(text: str) -> list[str]:
    """Whitespace split that keeps a quoted DBC value in one piece."""
    out: list[str] = []
    buffer = ""
    quote = False
    for char in text:
        if char == '"':
            quote = not quote
            buffer += char
        elif char.isspace() and not quote:
            if buffer:
                out.append(buffer)
                buffer = ""
        else:
            buffer += char
    if buffer:
        out.append(buffer)
    return out


def _instance(document: dict, body: str) -> dict:
    inner = _terminated(body, "BA_")
    match = _INSTANCE.match(inner)
    require(match is not None, "ATTRIBUTE_TYPE", f"BA_ record {inner!r}: malformed attribute instance; expected a quoted attribute name and a terminated value")
    name = match.group("name")
    declared = {record["name"]: record for record in document["attributes"] if record["kind"] == "definition"}
    require(name in declared, "ATTRIBUTE_UNDEFINED", f"BA_ sets attribute {name!r}, which no BA_DEF_ record declares; an undeclared attribute has no type to check its value against")
    definition = declared[name]
    tokens = _split_fields(match.group("tail"))
    require(tokens, "ATTRIBUTE_VALUE_MALFORMED", f"BA_ attribute {name!r} carries no value")
    owner = definition["owner"]
    if tokens[0] in ("BO_", "BU_", "SG_", "NETWORK"):
        require(tokens[0] == owner, "ATTRIBUTE_OWNER_UNSUPPORTED", f"BA_ sets {name!r} against {tokens[0]!r} but BA_DEF_ declared it against {owner!r}")
        tokens = tokens[1:]
    elif owner in ("BO_", "BU_", "SG_"):
        refuse("TARGET_ARITY_INVALID", f"BA_ record {inner!r}: an attribute declared against {owner} must name its target")
    value_text, rest = tokens[-1], tokens[:-1]
    record = {"kind": "instance", "owner": owner, "name": name, "type": definition["type"],
              "value": _attribute_value(definition["type"], value_text, name, definition.get("labels"))}
    if owner in ("BO_", "SG_"):
        require(rest and _INTEGER.fullmatch(rest[0]) is not None, "TARGET_ARITY_INVALID", f"BA_ record {inner!r}: an attribute on {owner} needs a message id" + (" and a signal name" if owner == "SG_" else ""))
        record["message_id"] = _lookup_message(document, int(rest[0]), "BA_")["id"]
        if owner == "SG_":
            require(len(rest) == 2, "TARGET_ARITY_INVALID", f"BA_ record {inner!r}: an SG_ attribute needs exactly a message id and a signal name")
            record["signal"] = find_signal(document, record["message_id"], rest[1])[1]["name"]
    elif owner == "BU_":
        require(len(rest) == 1, "TARGET_ARITY_INVALID", f"BA_ record {inner!r}: a BU_ attribute needs exactly one node name")
        require(rest[0] in document["nodes"], "ATTRIBUTE_TARGET_ABSENT", f"BA_ sets attribute {name!r} on node {rest[0]!r}, which no BU_ record declares")
        record["node"] = rest[0]
    else:
        require(not rest, "TARGET_ARITY_INVALID", f"BA_ record {inner!r}: a document-level attribute takes no target")
    return record


def _finish_signal(message: dict, signal: dict, nodes: list[str]) -> None:
    size_bits = message["size"] * 8
    low, high = container_span(signal)
    require(high < size_bits, "SIGNAL_BEYOND_MESSAGE", f"signal {signal['name']!r} of message {message['id']} reaches frame bit {high}, past the {size_bits} bits its BO_ size declares; the size bounds every signal in the message")
    require(signal["length"] <= 64, "SIGNAL_BEYOND_MESSAGE", f"signal {signal['name']!r}: {signal['length']} bits exceeds the 64-bit Edition 6 frame")
    require(signal["factor"] > 0, "FACTOR_NOT_POSITIVE", f"signal {signal['name']!r}: factor {signal['factor']}; a non-positive factor reverses or collapses the raw-to-physical mapping, so the declared range stops meaning anything")
    span = (Decimal(signal["minimum"]), Decimal(signal["maximum"]))
    require(span[0] <= span[1], "RANGE_INVERTED", f"signal {signal['name']!r}: minimum {signal['minimum']} exceeds maximum {signal['maximum']}; a reversed physical range projects nothing")
    edges = sorted(raw_to_physical(signal, raw) for raw in raw_extremes(signal))
    require(span[0] <= edges[1] and span[1] >= edges[0], "RANGE_EXCLUDES_RAW", f"signal {signal['name']!r}: declared physical range {signal['minimum']}..{signal['maximum']} is disjoint from the {edges[0]}..{edges[1]} its {signal['length']}-bit container, factor {signal['factor']} and offset {signal['offset']} can produce, so every value of this signal would fall outside its own stated range")
    for receiver in signal["receivers"]:
        if receiver == NO_RECEIVER:
            continue
        require(receiver in nodes, "RECEIVER_UNDEFINED", f"signal {signal['name']!r} lists receiver {receiver!r}, which no BU_ record declares")
        require(receiver != message["transmitter"], "RECEIVER_IS_TRANSMITTER", f"signal {signal['name']!r} of message {message['id']} lists its own transmitter {receiver!r} as a receiver; a node does not receive the frame it sends")


def parse_dbc(text: str) -> dict:
    """Parse the Edition 6 DBC subset into a structured document, or refuse naming the rule."""
    require(type(text) is str, "INPUT_TYPE", f"parse_dbc text is {type(text).__name__}; expected DBC file content as str")
    require(0 < len(text) <= MAX_INPUT, "INPUT_BOUNDS", f"parse_dbc input is {len(text)} characters; expected 1..{MAX_INPUT}")
    document: dict = {"schema": DOCUMENT_SCHEMA, "version": None, "nodes": [], "messages": [],
                      "comments": [], "value_tables": [], "attributes": []}
    current: dict | None = None
    for number, statement in _statements(text):
        body = statement.strip()
        token = body.split(None, 1)[0]
        # A DBC keyword may carry its colon with no space, as in "BU_: VCU Board" or "BS_:".
        keyword = token.rstrip(":")
        rest = body[len(keyword):].strip()
        if keyword == "VERSION":
            require(document["version"] is None and not document["nodes"] and not document["messages"], "STATEMENT_ORDER_INVALID", f"line {number}: VERSION must be the first record")
            match = _VERSION.match(_normalize(body))
            require(match is not None, "VERSION_MALFORMED", f'line {number}: VERSION record {body!r}: expected VERSION "text"')
            document["version"] = match.group("text")
        elif keyword == "BU_":
            require(not document["messages"], "STATEMENT_ORDER_INVALID", f"line {number}: BU_ must precede every BO_ record")
            require(not document["nodes"], "DUPLICATE_NODE", f"line {number}: more than one BU_ record")
            document["nodes"] = _nodes(rest)
            current = None
        elif keyword == "BO_":
            require(document["nodes"], "STATEMENT_ORDER_INVALID", f"line {number}: BO_ appears before any BU_ record, so no transmitter or receiver name in it can be resolved")
            require(len(document["messages"]) < MAX_MESSAGES, "INPUT_BOUNDS", f"line {number}: more than {MAX_MESSAGES} BO_ records")
            match = _MESSAGE.match(_normalize(body))
            require(match is not None, "BO_MALFORMED", f"line {number}: BO_ record {body!r}: malformed message declaration; expected id, name, a colon, a byte size and a transmitter")
            message_id = int(match.group("id"))
            require(message_id <= 2047, "BO_MALFORMED", f"line {number}: BO_ id {message_id}; LANGUAGE.md:48 bounds a DBC frame id at 2047")
            require(not any(entry["id"] == message_id for entry in document["messages"]), "DUPLICATE_MESSAGE_ID", f"line {number}: BO_ declares message id {message_id} twice; an identifier names exactly one message")
            name = _identifier(match.group("name"), "BO_ message")
            transmitter = _identifier(match.group("transmitter"), "BO_ transmitter")
            for field, value in (("name", name), ("transmitter", transmitter)):
                role = _marker_role(value)
                if role is None:
                    continue
                require(role not in TX_MARKERS, "BO_TX_UNSUPPORTED", f"line {number}: message {message_id} spells its {field} with the {role}_ marker; TX and TXNW name a transmit role the Edition 6 row does not carry")
                refuse("BO_MULTIPLEX_UNSUPPORTED", f"line {number}: message {message_id} spells its {field} with the {role}_ marker; that marks a multiplexed container, and multiplexing is the loss E6I-24-DBC permits, so no signal in it can bind to a tuple")
            require(not any(entry["name"] == name for entry in document["messages"]), "DUPLICATE_MESSAGE_NAME", f"line {number}: BO_ declares message name {name!r} twice")
            size = int(match.group("size"))
            require(1 <= size <= MAX_FRAME_BYTES, "MESSAGE_SIZE_UNSUPPORTED", f"message {message_id}: BO_ size {size}; this subset carries classic CAN payloads of 1..{MAX_FRAME_BYTES} bytes only, so a wider frame is not representable")
            current = {"id": message_id, "name": name, "size": size, "transmitter": transmitter, "signals": []}
            document["messages"].append(current)
        elif keyword == "SG_":
            require(current is not None, "SIGNAL_OWNER_STALE", f"line {number}: SG_ record with no preceding BO_ record; a signal must belong to a message")
            require(current is document["messages"][-1], "SIGNAL_OWNER_STALE", f"line {number}: SG_ record does not follow the BO_ record that owns it")
            signal = _signal(body)
            require(len(current["signals"]) < MAX_SIGNALS, "INPUT_BOUNDS", f"message {current['id']}: more than {MAX_SIGNALS} signals")
            require(signal["name"] not in {entry["name"] for entry in current["signals"]}, "DUPLICATE_SIGNAL_NAME", f"message {current['id']}: signal {signal['name']!r} is declared twice; a name selects exactly one signal inside a message")
            current["signals"].append(signal)
        elif keyword == "CM_":
            document["comments"].append(_comment(document, rest))
        elif keyword == "VAL_":
            document["value_tables"].append(_value_table(document, rest))
        elif keyword == "BA_DEF_":
            record = _definition(rest)
            require(not any(entry["name"] == record["name"] and entry["kind"] == "definition" for entry in document["attributes"]), "DUPLICATE_ATTRIBUTE", f"line {number}: BA_DEF_ declares attribute {record['name']!r} twice")
            document["attributes"].append(record)
        elif keyword == "BA_DEF_DEF_":
            record = _default(rest)
            require(any(entry["name"] == record["name"] and entry["kind"] == "definition" for entry in document["attributes"]), "ATTRIBUTE_UNDEFINED", f"line {number}: BA_DEF_DEF_ defaults attribute {record['name']!r}, which no BA_DEF_ record declares")
            document["attributes"].append(record)
        elif keyword == "BA_":
            document["attributes"].append(_instance(document, rest))
        else:
            refuse("CONSTRUCT_UNSUPPORTED", f"line {number}: DBC construct {token!r} is outside the subset this codec parses ({', '.join(KNOWN_TOKENS)}); it refuses rather than silently ignoring a record whose meaning it cannot check")
    require(document["version"] is not None, "VERSION_MISSING", "no VERSION record: a DBC document with no version string cannot be attributed to a pinned subset")
    require(document["nodes"], "BU_MISSING", "no BU_ record: the node list is what makes a transmitter or receiver name resolvable")
    require(document["messages"], "NO_MESSAGES", "no BO_ record: the document describes no message, so no Edition 6 tuple can bind to it")
    for message in document["messages"]:
        require(message["transmitter"] in document["nodes"] or message["transmitter"] == NO_RECEIVER, "TRANSMITTER_UNDEFINED", f"message {message['id']} names transmitter {message['transmitter']!r}, which no BU_ record declares")
        require(message["signals"], "MESSAGE_EMPTY", f"message {message['id']} carries no SG_ record; an empty message projects nothing")
        for signal in message["signals"]:
            _finish_signal(message, signal, document["nodes"])
    return document


def render_dbc(document: dict) -> str:
    """Emit canonical DBC text for a parsed document; reparsing that text yields this document again."""
    require(type(document) is dict and document.get("schema") == DOCUMENT_SCHEMA, "INPUT_TYPE", f"render_dbc document is {type(document).__name__}: expected a parsed DBC document")
    require(document["version"] is not None, "VERSION_MISSING", "render_dbc: the document has no version")
    require(document["nodes"], "BU_MISSING", "render_dbc: the document declares no nodes")
    require(document["messages"], "NO_MESSAGES", "render_dbc: the document declares no messages")
    lines = [f'VERSION {_quoted(document["version"])}', "BU_: " + " ".join(document["nodes"])]
    for message in document["messages"]:
        lines.append(f"BO_ {message['id']} {message['name']}: {message['size']} {message['transmitter']}")
        for signal in message["signals"]:
            lines.append(" " * 4 + "SG_ " + _render_signal(signal))
    for comment in document["comments"]:
        lines.append(_render_comment(comment) + " ;")
    for table in document["value_tables"]:
        pairs = " ".join(f'{entry["value"]} {_quoted(entry["label"])}' for entry in table["entries"])
        lines.append(f"VAL_ {table['message_id']} {table['signal']} {pairs} ;")
    for record in document["attributes"]:
        lines.append(_render_attribute(record) + " ;")
    return "\n".join(lines) + "\n"


def _render_signal(signal: dict) -> str:
    receivers = " " + " ".join(signal["receivers"]) if signal["receivers"] else ""
    flag = 1 if signal["byte_order"] == "-" else 0
    sign = "-" if signal["signed"] else "+"
    return (f'{signal["name"]} : {signal["start_bit"]}|{signal["length"]}{signal["byte_order"]}'
            f'@{flag}{sign} ({signal["factor"]},{signal["offset"]}) '
            f'[{signal["minimum"]}|{signal["maximum"]}] {_quoted(signal["unit"])}{receivers}')


def _render_comment(comment: dict) -> str:
    scope, text = comment["scope"], _quoted(comment["text"])
    if scope == "FILE":
        return f"CM_ {text}"
    if scope == "BO_":
        return f"CM_ BO_ {comment['message_id']} {text}"
    if scope == "SG_":
        return f"CM_ SG_ {comment['message_id']} {comment['signal']} {text}"
    return f"CM_ BU_ {comment['node']} {text}"


def _render_attribute(record: dict) -> str:
    kind = record["kind"]
    if kind == "definition":
        owner = f"{record['owner']} " if record["owner"] else ""
        params = f" {record['params']}" if record["params"] else ""
        return f'BA_DEF_ {owner}"{record["name"]}" {record["type"]}{params}'
    if kind == "default":
        return f'BA_DEF_DEF_ "{record["name"]}" {record["value"]}'
    owner = f"{record['owner']} " if record["owner"] else ""
    target = {"SG_": f"{record.get('message_id')} {record.get('signal')} ",
              "BO_": f"{record.get('message_id')} ", "BU_": f"{record.get('node')} "}.get(record["owner"], "")
    spelled = _quoted(record["value"]) if record["type"] in ("STRING", "ENUM") else record["value"]
    return f'BA_ "{record["name"]}" {owner}{target}{spelled}'


def edition6_row() -> dict:
    """The pinned DBC catalogue row, cross-checked against the pinned Edition 6 catalogue.

    Edition, member, datatype, unit, meaning, direction, required preservation and permitted loss all come
    out of those two documents. This module states none of them, so a ledger edit moves the binding with it.
    """
    ledger = load_ledger()
    matches = [row for row in ledger["rows"] if row.get("target") == TARGET and row.get("kind") == "catalogue"]
    require(len(matches) == 1, "LAYOUT_BINDING_ABSENT", f"the interoperability ledger carries {len(matches)} DBC catalogue rows; expected exactly 1")
    row = matches[0]
    for field in ("selector", "member", "datatype", "unit", "meaning", "direction", "edition"):
        require(type(row.get(field)) is str and row[field], "LAYOUT_BINDING_ABSENT", f"ledger row {row.get('id')!r} declares no {field}; the tuple cannot be keyed to the pinned corpus without it")
    require((row["target"], row["edition"], row["selector"]) in catalogue_rows(), "LAYOUT_BINDING_ABSENT", f"ledger row {row['id']} names tuple {(row['target'], row['edition'], row['selector'])}, which the pinned Edition 6 catalogue does not declare")
    check_frame_selector(row["target"], row["selector"])
    resolve_named_type({}, row["datatype"], where=f"ledger row {row['id']} datatype")
    require(row.get("required_preservation") == ["meaning"] and "multiplexing" in row.get("permitted_loss", []), "LAYOUT_BINDING_ABSENT", f"ledger row {row['id']} preserves {row.get('required_preservation')} and loses {row.get('permitted_loss')}; this codec is written for a row that makes meaning mandatory and names multiplexing as its loss")
    return row


def dbc_unit_law(row: dict, signal: dict) -> Decimal:
    """The Edition 6 unit rule for one DBC signal: identical unit text, or a refusal.

    ``conversion_factor`` from the ledger module is on the path, not beside it: the factor it returns is the
    one :func:`dbc_projection` publishes and multiplies by, so an unlisted pair cannot reach the encoder even
    after equality stopped it. Equal spellings take that ledger's own first branch ``Decimal(1)``, so no
    implicit conversion ever occurs and ``UNIT_INCONSISTENT`` is an internal invariant a contradicting table
    alone can fire -- the seam test stages it; km/h to m/s (``LANGUAGE.md:40``) stays unreachable here.
    """
    require(type(row) is dict and "unit" in row and type(signal) is dict and "unit" in signal, "INPUT_TYPE", "dbc_unit_law needs a mapping row and a parsed signal, each naming a unit")
    require(signal["unit"] == row["unit"], "UNIT_MISMATCH", f"DBC signal unit {signal['unit']!r} disagrees with the Edition 6 tuple unit {row['unit']!r}; README.md:19 requires preserving unit exactly, so this codec refuses rather than silently converting a DBC unit into the tuple's")
    factor = conversion_factor(signal["unit"], row["unit"])
    require(factor == Decimal(1), "UNIT_INCONSISTENT", f"conversion_factor returned {factor} for two spellings of the unit {row['unit']!r}")
    return factor


def dbc_signal_for_tuple(document: dict, row: dict | None = None) -> tuple[dict, dict, tuple[int, int, int]]:
    """Resolve the tuple's frame selector to exactly one message/signal pair in ``document``."""
    row = row or edition6_row()
    message_id, start, width = check_frame_selector(row["target"], row["selector"])
    message = _lookup_message(document, message_id, f"tuple {row['selector']}")
    candidates = [signal for signal in message["signals"] if signal["start_bit"] == start and signal["length"] == width]
    require(len(candidates) == 1, "LAYOUT_BINDING_ABSENT", f"tuple {row['selector']} resolves to {len(candidates)} signals in DBC message {message_id} at start bit {start} width {width}; the Edition 6 selector is an identity, not a preference, so exactly one is required")
    signal = candidates[0]
    require(signal["byte_order"] == "+", "BYTE_ORDER_UNSUPPORTED", f"signal {signal['name']!r} is declared byte order {signal['byte_order']!r}; LANGUAGE.md:48 restricts DBC to little-endian signals, so the tuple refuses to bind to a Motorola layout even though encode_signal can pack one")
    require(not signal["signed"], "TUPLE_DATATYPE_MISMATCH", f"signal {signal['name']!r} is signed while the tuple datatype is {row['datatype']!r}; the row names an unsigned width, so the two spellings describe different quantities")
    require(width in WIDTHS and f"uint{width}" == row["datatype"], "TUPLE_DATATYPE_MISMATCH", f"an unsigned {width}-bit signal spells uint{width}, not the tuple datatype {row['datatype']!r}; LANGUAGE.md:48 lists only {WIDTHS}")
    dbc_unit_law(row, signal)
    return message, signal, (message_id, start, width)


def dbc_projection(document: dict, value: Decimal | int | float, row: dict | None = None) -> dict:
    """Forward leg: the Edition 6 tuple resolves to a DBC message/signal pair and to frame bytes."""
    row = row or edition6_row()
    message, signal, (message_id, start, width) = dbc_signal_for_tuple(document, row)
    factor = dbc_unit_law(row, signal)
    raw = physical_to_raw(signal, value)
    payload, mask = encode_signal(document, message_id, signal["name"], raw=raw)
    physical = value if isinstance(value, Decimal) else Decimal(str(value))
    require(raw_to_physical(signal, raw) == physical, "VALUE_NOT_IN_SCALE_GRID", f"projection value {value!r} does not survive the raw round trip on signal {signal['name']!r}")
    return {"schema": RECORD_SCHEMA, "row": row["id"], "target": row["target"], "edition": row["edition"],
            "selector": row["selector"], "member": row["member"], "datatype": row["datatype"],
            "unit": row["unit"], "meaning": row["meaning"], "direction": row["direction"],
            "dbc_version": document["version"], "message_id": message_id, "message_name": message["name"],
            "signal": signal["name"], "message_size": message["size"], "start_bit": start, "length": width,
            "byte_order": signal["byte_order"], "signed": signal["signed"], "factor": signal["factor"],
            "offset": signal["offset"], "dbc_unit": signal["unit"], "unit_conversion_factor": str(factor),
            "physical": str(physical), "raw": raw, "payload_hex": payload.hex(), "mask_hex": mask.hex(),
            "unused_bits": "ZERO_FILLED_ZARC_PROFILE", "transmitter": message["transmitter"],
            "required_preservation": list(row["required_preservation"]), "permitted_loss": list(row["permitted_loss"]),
            "multiplexing": "LOPED_BY_DECLARED_LOSS_NOT_PARSED", "scope": SCOPE,
            "native_protocol_support": "NOT_CONFERRED", "evidence_ceiling": "SYNTHETIC_EXCHANGE",
            "delivery": "NOT RUN", "acceptance": "NOT RUN"}


def dbc_inverse(document: dict, message_id: int, signal_name: str, ledger: dict | None = None) -> dict:
    """Reverse leg: a DBC message/signal pair resolves to the Edition 6 tuple that selects it.

    Metadata only. It grants no write authority and turns no observed frame into an approval; a pair no
    pinned tuple selects refuses with ``TUPLE_UNBOUND`` rather than inventing a row.
    """
    message, signal = find_signal(document, message_id, signal_name)
    record = ledger or load_ledger()
    catalogue = catalogue_rows()
    matches = []
    for row in record["rows"]:
        if row.get("target") != TARGET or row.get("kind") != "catalogue":
            continue
        frame, start, width = check_frame_selector(row["target"], row["selector"])
        if (frame, start, width) != (message_id, signal["start_bit"], signal["length"]):
            continue
        require((row["target"], row["edition"], row["selector"]) in catalogue, "TUPLE_UNBOUND", f"ledger row {row['id']} names a tuple the pinned Edition 6 catalogue does not declare")
        matches.append(row)
    require(len(matches) == 1, "TUPLE_UNBOUND", f"DBC message {message_id} signal {signal_name!r} at start bit {signal['start_bit']} width {signal['length']} is selected by {len(matches)} pinned Edition 6 rows; exactly 1 is required and this lookup never invents a tuple to fill the gap")
    row = matches[0]
    require(type(row.get("member")) is str and row["member"], "TUPLE_UNBOUND", f"tuple {row['selector']} names member {row.get('member')!r}, which is not a member identity")
    require(row["direction"] in (DIRECTION, "both"), "TUPLE_DIRECTION_UNSUPPORTED", f"tuple {row['selector']} declares direction {row['direction']!r}; this reverse lookup answers for an outgoing projection only")
    spelled = f"{'int' if signal['signed'] else 'uint'}{signal['length']}"
    require(spelled == row["datatype"], "TUPLE_DATATYPE_MISMATCH", f"signal {signal_name!r} spells {spelled} but tuple {row['selector']} declares datatype {row['datatype']!r}")
    dbc_unit_law(row, signal)
    return {"schema": LOOKUP_SCHEMA, "row": row["id"], "target": row["target"], "edition": row["edition"],
            "selector": row["selector"], "member": row["member"], "datatype": row["datatype"],
            "unit": row["unit"], "meaning": row["meaning"], "direction": row["direction"],
            "message_id": message_id, "message_name": message["name"], "signal": signal_name,
            "byte_order": signal["byte_order"], "signed": signal["signed"], "dbc_unit": signal["unit"],
            "write_authority": "NONE", "scope": LOOKUP_SCOPE, "acceptance": "NOT RUN"}


def dbc_exchange(document: dict, value: Decimal | int | float) -> dict:
    """Encode the tuple's value, decode the bytes back, and confirm both legs and the reverse map agree."""
    projection = dbc_projection(document, value)
    payload = bytes.fromhex(projection["payload_hex"])
    observation = decode_signal(document, projection["message_id"], projection["signal"], payload)
    require(observation["raw"] == projection["raw"], "RAW_OUT_OF_CONTAINER", f"decoded raw {observation['raw']} disagrees with the encoded raw {projection['raw']}")
    require(str(observation["physical"]) == projection["physical"], "VALUE_NOT_IN_SCALE_GRID", f"decoded physical {observation['physical']} disagrees with the projected {projection['physical']}")
    inverse = dbc_inverse(document, projection["message_id"], projection["signal"])
    for field in ("selector", "member", "unit", "datatype", "meaning", "edition"):
        require(inverse[field] == projection[field], "TUPLE_UNBOUND", f"the reverse lookup returns {field}={inverse[field]!r} against the forward projection's {projection[field]!r}")
    result = dict(projection)
    result.update({"decoded_raw": observation["raw"], "decoded_physical": str(observation["physical"]),
                   "round_trip": "MATCH", "inverse_selector": inverse["selector"]})
    return result


def admission_probe() -> dict:
    """Ask the ledger whether this tuple is admitted today, and report its refusal honestly.

    The committed ledger still grades the DBC catalogue row at DECLARATION / DECLARATION_ONLY, so
    ``require_admitted`` refuses with ``INTEROP_UNSUPPORTED``. This codec does not read that as permission to
    raise the row on its own: an in-process encode against its own reader is SYNTHETIC_EXCHANGE evidence
    about ZARC and nothing about a target stack.
    """
    row = edition6_row()
    try:
        admitted = require_admitted(row["target"], row["edition"], row["selector"], DIRECTION)
    except InteropRefusal as error:
        return {"row": row["id"], "admitted": False, "token": error.reason,
                "missing_authority": error.missing_authority, "ledger_tier": row["evidence_tier"],
                "binding_surface": row["binding_surface"], "scope": "LEDGER_ADMISSION_PROBE_ONLY"}
    return {"row": row["id"], "admitted": True, "token": "ADMITTED", "ledger_tier": admitted["evidence_tier"],
            "binding_surface": admitted["binding_surface"], "scope": "LEDGER_ADMISSION_PROBE_ONLY"}


__all__ = ["DbcRefusal", "REASON_VOCABULARY", "SUBSET_REFUSALS", "admission_probe", "bit_layout",
           "container_span", "dbc_exchange", "dbc_inverse", "dbc_projection", "dbc_signal_for_tuple",
           "dbc_unit_law", "decode_signal", "edition6_row", "encode_signal", "find_signal", "parse_dbc",
           "physical_to_raw", "raw_extremes", "raw_to_physical", "refuse", "render_dbc", "require"]
