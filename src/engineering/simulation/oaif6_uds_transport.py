# SPDX-License-Identifier: Apache-2.0
"""Segment transport for the ZARC Edition 6 UDS layer, keyed to ZARC's own CAN binding.

This module fragments and reassembles a diagnostic message through the frame API
of ``oaif6_can_binding`` (:func:`abi_frame`, :func:`verify_abi`): single, first and
consecutive frames, a flow-control frame carrying block size and stmin, sequence-
number ordering, and the 0x1000-byte boundary where the 12-bit first-frame length
field is replaced by a 32-bit escape. Staying in its own module keeps each file
under the 1,000-line ceiling ``tests/test_module_size_ledger.py`` enforces.

Boundary: this is a ZARC-owned segmentation profile, not a kernel ISO-TP clone and
not an implementation of ISO 15765-2 as a third party would ship one. No socket is
opened and no bus is configured here; ``communication_isotp`` already owns the
kernel ISO-TP experiment, and this profile exists so the UDS service layer can be
exercised in-process against a fake bus. Every timing quantity is a logical tick
supplied by the caller -- the module imports no clock and never sleeps.
"""
from __future__ import annotations

import re

from .communication_socketcan import CLASSIC, FD, FD_LENGTHS
from .oaif6_can_binding import abi_frame, verify_abi

#: A selector Edition 6 spells as decimal digit text, which is how a diagnostic identifier
#: is written in the catalogue (``"1234"`` names 1234, not 0x1234).
EDITION6_SELECTOR_DIGITS = re.compile(r"[0-9]{1,5}")

#: ZARC refuses any diagnostic message longer than this.
MAX_MESSAGE = 0xFFFF
CLASSIC_DATA = 8
FD_DATA = 64
FLOW_CONTROL_SPACE = 16
#: ISO-TP-style PCI nibbles, as ZARC's transport profile spells them.
PCI_SINGLE = 0x0
PCI_FIRST = 0x1
PCI_CONSECUTIVE = 0x2
PCI_FLOW = 0x3
FC_CONTINUE = 0x0
FC_WAIT = 0x1
FC_OVERFLOW = 0x2




class UdsRefusal(ValueError):
    """Typed refusal. ``reason`` is the machine token, ``nrc`` the code it maps to."""

    def __init__(self, reason, detail, nrc=None, missing_authority=""):
        self.reason = reason
        self.nrc = nrc
        self.missing_authority = missing_authority
        text = f"{reason}: {detail}"
        if nrc is not None:
            text += f" (NRC 0x{nrc:02X})"
        if missing_authority:
            text += f" Missing authority: {missing_authority}."
        super().__init__(text)


def require(condition, reason, detail, nrc=None):
    if not condition:
        raise UdsRefusal(reason, detail, nrc=nrc)


#: ---------------------------------------------------------------------------


class IsoTpSender:
    """Segments one diagnostic message into CAN frames and honours flow control.

    The sender keeps its own cursor; consecutive frames are produced strictly in
    sequence-number order, and the caller supplies a logical tick for each one.
    ``max_waits`` is the count of consecutive WAIT flow-control frames tolerated before
    the transfer is suspended with ``TRANSFER_SUSPENDED``; it is a domain-checked quantity
    because the comparison that consumes it is arithmetic, not duck-typed.
    """

    def __init__(self, identifier, *, fd=False, max_waits=3):
        require(type(identifier) is int and 0 <= identifier <= 0x7FF, "CAN_ID_DOMAIN",
                f"transport identifier {identifier!r} is outside the standard-ID domain the"
                " ZARC CAN binding admits")
        require(type(fd) is bool, "FD_TYPE", f"fd flag is {type(fd).__name__}, not bool")
        require(type(max_waits) is int and max_waits >= 0, "MAX_WAITS_DOMAIN",
                f"wait budget {max_waits!r} is not a non-negative int; the sender compares it"
                " against the WAIT count it has seen")
        self.identifier = identifier
        self.fd = fd
        self.max_waits = max_waits
        self._payload = b""
        self._cursor = 0
        self._sequence = 1
        self._waits = 0
        self._open = False

    def begin(self, payload, *, tick=0):
        """Emit the single or first frame, and remember what still has to go."""
        require(type(payload) is bytes and 1 <= len(payload) <= MAX_MESSAGE, "MESSAGE_BOUNDS",
                f"transport payload is {len(payload) if type(payload) is bytes else '?'} bytes;"
                f" expected 1..{MAX_MESSAGE} bytes")
        require(self._open is False, "TRANSFER_ACTIVE",
                "a transfer is already open on this sender", nrc=0x23)
        self._payload = payload
        self._cursor = 0
        self._waits = 0
        self._next_tick = tick
        room = _frame_length(self.fd)
        if len(payload) <= room - (1 if not self.fd else 2):
            self._cursor = len(payload)
            self._open = False
            head = (bytes(((PCI_SINGLE << 4) | len(payload),)) if not self.fd
                    else bytes((PCI_SINGLE << 4, len(payload))))
            return (self._frame(head + payload),)
        self._sequence = 1
        self._open = True
        if len(payload) <= 0xFFF:
            head = bytes(((PCI_FIRST << 4) | (len(payload) >> 8), len(payload) & 0xFF))
        else:
            # The 0x1000+ byte boundary: the 12-bit length field cannot hold the
            # total, so the length nibble goes to zero and a 32-bit big-endian
            # length follows. The reassembler recognises the same shape.
            head = bytes((PCI_FIRST << 4, 0)) + len(payload).to_bytes(4, "big")
        body = payload[:room - len(head)]
        self._cursor = len(body)
        return (self._frame(head + body),)

    def continue_with(self, frame, *, tick=None):
        """Consume one flow-control frame and emit the block it authorises."""
        require(self._open, "NO_TRANSFER", "no first frame has been sent, so flow control"
                                          " cannot release anything", nrc=0x23)
        control = parse_flow_control(frame)
        if control["fs"] == FC_OVERFLOW:
            self._open = False
            raise UdsRefusal("TRANSFER_OVERFLOW",
                             "the peer's flow control reported overflow, so the block cannot be"
                             " delivered", nrc=0x72)
        if control["fs"] == FC_WAIT:
            self._waits += 1
            require(self._waits <= self.max_waits, "TRANSFER_SUSPENDED",
                    f"the peer answered flow control with WAIT {self._waits} times, past the"
                    f" negotiated budget of {self.max_waits}", nrc=0x71)
            return ()
        self._waits = 0
        frames = []
        block = 0
        room = _frame_length(self.fd) - 1
        while self._cursor < len(self._payload):
            if tick is not None and self._next_tick is not None and tick < self._next_tick:
                # The stmin interval is a logical-tick gap carried as data: the
                # caller has simply not advanced the tick far enough to emit more.
                break
            chunk = self._payload[self._cursor:self._cursor + room]
            frames.append(self._frame(
                bytes(((PCI_CONSECUTIVE << 4) | (self._sequence & 0xF),)) + chunk))
            self._cursor += len(chunk)
            self._sequence = (self._sequence + 1) & 0xF
            block += 1
            if tick is not None:
                self._next_tick = tick + control["stmin_ticks"]
            if control["block_size"] and block >= control["block_size"]:
                break
        if self._cursor >= len(self._payload):
            self._open = False
        return tuple(frames)

    def finished(self):
        return not self._open

    def _frame(self, data):
        padded = _pad(data, self.fd)
        raw = abi_frame(self.identifier, padded, self.fd)
        # Read the frame back through the binding's own ABI check before it is
        # handed to a bus, so a transport bug cannot reach a caller as bytes.
        verify_abi(raw, self.identifier, padded, self.fd)
        return raw


def _pad(data, fd):
    room = FD_DATA if fd else CLASSIC_DATA
    require(len(data) <= room, "FRAME_OVERFLOW",
            f"transport frame body is {len(data)} bytes above the {room}-byte frame")
    return data + bytes(room - len(data))


def _frame_length(fd):
    return FD_DATA if fd else CLASSIC_DATA


def parse_flow_control(frame):
    """Read a flow-control frame the binding produced, or refuse with a typed token."""
    require(type(frame) is bytes, "FRAME_TYPE", f"flow-control frame is {type(frame).__name__},"
                                               " expected the bytes ZARC's binding produces")
    fd = len(frame) != CLASSIC.size
    require(len(frame) in (CLASSIC.size, FD.size), "FRAME_SIZE",
            f"flow-control frame is {len(frame)} bytes; the binding's ABIs are {CLASSIC.size}"
            f" (classic) and {FD.size} (CAN FD)")
    identifier, length, payload = _unwrap(frame, fd=fd)
    require(length >= 3, "FRAME_DLC",
            f"flow-control frame carries {length} data bytes, below the three it needs")
    require((payload[0] >> 4) == PCI_FLOW, "PCI_MISMATCH",
            f"frame 0 carries PCI {payload[0] >> 4:#x}, not the flow-control {PCI_FLOW:#x}")
    fs = payload[0] & 0xF
    require(fs in (FC_CONTINUE, FC_WAIT, FC_OVERFLOW), "FLOW_CONTROL_FS",
            f"flow-control type {fs} is not one of continue-to-send, wait, overflow")
    stmin = payload[2]
    return {"identifier": identifier, "fs": fs, "block_size": payload[1],
            "stmin_ticks": None if fs else stmin, "raw": payload[:3]}


def _unwrap(frame, *, fd):
    """Decode one binding frame back to ``(identifier, length, payload)``."""
    if fd:
        require(len(frame) == FD.size, "FRAME_SIZE",
                f"frame is {len(frame)} bytes, expected the {FD.size}-byte CAN FD ABI")
        identifier, length, flags, data = FD.unpack(frame)
        require(flags in (0, 4), "FRAME_FLAGS", f"CAN FD frame flags {flags} are unexpected")
        require(length in FD_LENGTHS, "FRAME_DLC", f"CAN FD frame length {length} is illegal")
        return identifier, length, data[:length]
    require(len(frame) == CLASSIC.size, "FRAME_SIZE",
            f"frame is {len(frame)} bytes, expected the {CLASSIC.size}-byte classic CAN ABI")
    identifier, length, data = CLASSIC.unpack(frame)
    require(length <= CLASSIC_DATA, "FRAME_DLC", f"classic CAN frame length {length} is illegal")
    return identifier, length, data[:length]


class IsoTpReceiver:
    """Reassembles frames produced by the sender, checking every ordering law.

    ``fd`` is validated exactly as the sender validates it: an unvalidated flag would make a
    receiver that believes it is reading CAN FD demand the 72-byte FD frame ABI (a 64-byte
    payload) and refuse an honest classic frame with ``FRAME_SIZE`` instead of this module's own
    ``FD_TYPE``.

    A completed transfer is refused, never clipped: the last consecutive frame is zero-filled to
    the full data length by law, so trailing zero bytes are the codec's own padding and are
    dropped, while trailing *live* payload past the declared total is a peer that miscounted and
    raises ``MESSAGE_OVERLONG``.
    """

    def __init__(self, identifier, *, fd=False, capacity=MAX_MESSAGE):
        require(type(identifier) is int and 0 <= identifier <= 0x7FF, "CAN_ID_DOMAIN",
                f"transport identifier {identifier!r} is outside the standard-ID domain")
        require(type(capacity) is int and 1 <= capacity <= MAX_MESSAGE, "CAPACITY_DOMAIN",
                f"receiver capacity {capacity!r} is not an int in 1..{MAX_MESSAGE}")
        require(type(fd) is bool, "FD_TYPE", f"fd flag is {type(fd).__name__}, not bool")
        self.identifier = identifier
        self.fd = fd
        self.capacity = capacity
        self.buffer = bytearray()
        self.expected = None
        self.total = None
        self.state = "idle"
        self.received = 0
        self.flow_frames = []

    def feed(self, frame, *, tick=None):
        """Push one binding frame. Returns ``state`` and the message when complete."""
        require(type(frame) is bytes, "FRAME_TYPE",
                f"frame is {type(frame).__name__}, not the bytes the binding produces")
        identifier, length, payload = _unwrap(frame, fd=self.fd)
        require(identifier == self.identifier, "FRAME_ADDRESS",
                f"frame carries identifier {identifier:#x}, expected {self.identifier:#x}")
        pci = payload[0] >> 4
        require(pci in (PCI_SINGLE, PCI_FIRST, PCI_CONSECUTIVE, PCI_FLOW), "PCI_UNKNOWN",
                f"frame 0 declares unknown PCI {pci:#x}")
        if pci == PCI_SINGLE:
            require(2 <= length <= _frame_length(self.fd), "FRAME_DLC",
                    f"a single frame carries between 2 and {_frame_length(self.fd)} data bytes;"
                    f" this one carries {length}")
        else:
            require(length == _frame_length(self.fd), "FRAME_DLC",
                    f"first, consecutive and flow-control frames are zero-filled to"
                    f" {_frame_length(self.fd)} bytes; this one carries {length}")
        if pci == PCI_FLOW:
            self.flow_frames.append(frame)
            return {"state": "flow_control", "payload": None}
        if pci == PCI_SINGLE:
            require(self.state == "idle", "TRANSFER_ACTIVE",
                    "a single frame arrived in the middle of a segmented message", nrc=0x23)
            size = payload[0] & 0xF
            offset = 1
            if size == 0:
                size = payload[1]
                offset = 2
            require(0 < size <= len(payload) - offset, "FRAME_LENGTH",
                    f"single frame declares {size} data bytes, above the {len(payload) - offset}"
                    " the frame can hold")
            self.state = "idle"
            return {"state": "complete", "payload": bytes(payload[offset:offset + size]),
                    "ticks": tick}
        if pci == PCI_FIRST:
            require(self.state == "idle", "TRANSFER_ACTIVE",
                    "a first frame arrived while a message was already being assembled", nrc=0x23)
            nibble = payload[0] & 0xF
            if nibble == 0 and payload[1] == 0:
                # Invariant, not a reachable branch: every route here has already cleared the
                # zero-fill law below, which requires a first frame of exactly 8 (classic) or 64
                # (FD) data bytes, and _unwrap hands back data[:length]. A 6-byte escape frame is
                # therefore refused with FRAME_DLC by that law, which is what
                # test_feed_refuses_a_truncated_escape_first_frame_with_the_fill_law (classic) and
                # test_feed_refuses_an_fd_escape_first_frame_below_the_fill_law (FD) pin. This
                # guard stays as the local precondition of the payload[2:6] read beneath it.
                require(len(payload) >= 6, "FRAME_LENGTH", "the escape first frame is truncated")
                total = int.from_bytes(payload[2:6], "big")
                head = 6
            else:
                total = (nibble << 8) | payload[1]
                head = 2
            require(total > _frame_length(self.fd) - head, "FRAME_LENGTH",
                    f"a first frame declaring {total} bytes should have been a single frame")
            require(total <= MAX_MESSAGE, "MESSAGE_BOUNDS",
                    f"message declares {total} bytes, above the {MAX_MESSAGE}-byte bound")
            # The receiving party declines an oversized download before any
            # consecutive frame moves: NRC 0x70, not a silent truncation.
            require(total <= self.capacity, "TRANSFER_NOT_ACCEPTED",
                    f"the message declares {total} bytes and this receiver holds {self.capacity}"
                    " bytes, so the download is not accepted", nrc=0x70)
            self.total = total
            self.buffer = bytearray(payload[head:])
            self.expected = 1
            self.state = "segmented"
            return {"state": "flow_control_needed", "payload": None,
                    "flow_frame": self.flow_frame()}
        require(self.state == "segmented", "SEQUENCE_ERROR",
                "a consecutive frame arrived with no first frame on the bus", nrc=0x73)
        sequence = payload[0] & 0xF
        require(sequence == self.expected, "BLOCK_SEQUENCE",
                f"consecutive frame carries sequence {sequence}, expected {self.expected}",
                nrc=0x73)
        room = _frame_length(self.fd) - 1
        # The last consecutive frame is zero-padded to the full data length, so only the bytes
        # still owed are taken from it. Bytes past the declared total that are the codec's own
        # zero fill are dropped; bytes that carry live payload mean the peer miscounted, and that
        # is the reachable state MESSAGE_OVERLONG names -- refused here, before the buffer grows,
        # rather than silently truncated into a complete-but-wrong message.
        body = payload[1:1 + room]
        remaining = self.total - len(self.buffer)
        if len(body) > remaining:
            require(not any(body[remaining:]), "MESSAGE_OVERLONG",
                    f"transfer carried {len(self.buffer) + len(body)} bytes for a declared"
                    f" {self.total}: {len(body) - remaining} live byte(s) sit past the total, so"
                    " this frame is not the mandated zero fill")
        self.buffer += body[:remaining]
        self.received += 1
        self.expected = (self.expected + 1) & 0xF
        if len(self.buffer) >= self.total:
            # Post-condition of the clipping law above: growth never passes the declared total, so
            # reaching this branch with an unequal length would mean the guard before it was
            # removed. It is the invariant the completion returns to, not the refusal's only site.
            require(len(self.buffer) == self.total, "MESSAGE_OVERLONG",
                    f"transfer carried {len(self.buffer)} bytes for a declared {self.total}")
            message = bytes(self.buffer)
            self.buffer = bytearray()
            self.state = "idle"
            self.total = None
            return {"state": "complete", "payload": message, "ticks": tick}
        return {"state": "incomplete", "payload": None}

    def flow_frame(self, *, fs=FC_CONTINUE, block_size=0, stmin_ticks=0):
        # Both fields are one-byte wire quantities, so the domain is a type as well as a range:
        # a float or a string satisfies `0 <= x <= 0xFF` and then reaches the ABI as a field this
        # profile cannot encode, and True names a control type nobody chose.
        require(type(fs) is int and fs in (FC_CONTINUE, FC_WAIT, FC_OVERFLOW), "FLOW_CONTROL_FS",
                f"flow-control type {fs} is not one ZARC's profile spells")
        require(type(block_size) is int and type(stmin_ticks) is int
                and 0 <= block_size <= 0xFF and 0 <= stmin_ticks <= 0xFF, "FLOW_CONTROL_DOMAIN",
                f"block size {block_size!r} / stmin {stmin_ticks!r} is outside one byte each")
        return abi_frame(self.identifier,
                         _pad(bytes(((PCI_FLOW << 4) | fs, block_size, stmin_ticks)), self.fd),
                         self.fd)


#: ---------------------------------------------------------------------------
#: Edition 6 register binding
#: ---------------------------------------------------------------------------
#:
#: The tuple an Edition 6 UDS leg handles is not a table this package may own. It is read
#: from the pinned Edition 6 mapping register -- the same corpus
#: :mod:`engineering.integration.oaif.edition6_interop_ledger` publishes for every other
#: leg -- so the interoperability claim is anchored to the catalogue it implements instead
#: of to a copy of it. Before this seam the UDS leg keyed an identifier from whatever row
#: dict a caller handed it, which meant the register was never consulted and the claim
#: rested on the caller's transcription.
#:
#: The authority arrives as a parameter for the reason ``oaif6_can_binding.project`` states
#: for its bundle: ``docs/architecture/package-layering.json`` pins the *count* of the
#: ``simulation -> integration`` statements, so adding an import edge here is a layering
#: finding a lane may not publish. A caller that means the real register passes
#: :mod:`engineering.integration.oaif.edition6_interop_ledger`; a stand-in that cannot
#: answer the register's own question is refused rather than trusted.

#: The callables a module must expose to act as this leg's Edition 6 row authority.
EDITION6_AUTHORITY_CAPABILITIES = ("catalogue_rows",)
#: The named refusal for a tuple the pinned register does not carry.
EDITION6_ABSENT_REASON = "MAPPING_ROW_ABSENT"
#: The named refusal for an authority that cannot answer the register's question at all.
EDITION6_AUTHORITY_REASON = "AUTHORITY_CAPABILITY_ABSENT"


def edition6_register_row(ledger, target, edition, selector, *, where):
    """The pinned Edition 6 catalogue row for one exact tuple, or a refusal naming the gap."""
    for capability in EDITION6_AUTHORITY_CAPABILITIES:
        require(callable(getattr(ledger, capability, None)), EDITION6_AUTHORITY_REASON,
                f"the Edition 6 authority {ledger!r} exposes no callable {capability!r}: this leg"
                " resolves a tuple by asking the pinned register, so a stand-in that cannot answer"
                f" that question may not stand in for it (required: {list(EDITION6_AUTHORITY_CAPABILITIES)})")
    key = (target, edition, selector)
    row = ledger.catalogue_rows().get(key)
    if row is None:
        raise UdsRefusal(
            EDITION6_ABSENT_REASON,
            f"the pinned Edition 6 catalogue declares no mapping row for {key} as asked by {where}:"
            " this leg projects only tuples the register itself carries, and it will not fall back"
            " to a row copied into this package",
            missing_authority=f"an Edition 6 mapping row for {key}")
    return row


def _row_field(row, name, where):
    value = row.get(name)
    require(value is not None, "EDITION6_ROW_INCOMPLETE",
            f"the {where} ledger row carries no {name!r} field, so nothing can be keyed from it")
    return value


def edition6_row_binding(row):
    """Key one already-resolved Edition 6 row onto a diagnostic identifier.

    The selector is read as the *decimal* text Edition 6 spells it in, so a row whose
    selector is ``"1234"`` binds to identifier 1234 (``0x04D2``), not to ``0x1234``. That
    reading is recorded here rather than assumed silently: a caller who means the
    hexadecimal spelling must say so in its own row. This is the keying half only; the row
    it accepts comes from :func:`edition6_register_row`, never from a local table.
    """
    require(type(row) is dict, "EDITION6_ROW_TYPE", f"ledger row is {type(row).__name__}, not a dict")
    selector = _row_field(row, "selector", "Edition 6")
    require(type(selector) is str and EDITION6_SELECTOR_DIGITS.fullmatch(selector),
            "EDITION6_SELECTOR_MALFORMED",
            f"selector {selector!r} is not decimal digit text an identifier can be read from")
    did = int(selector)
    require(did <= 0xFFFF, "EDITION6_SELECTOR_OUT_OF_DOMAIN",
            f"selector {selector} names {did}, outside the 16-bit identifier domain")
    datatype = _row_field(row, "datatype", "Edition 6")
    require(datatype == "uint16", "EDITION6_DATATYPE_UNSUPPORTED",
            f"row datatype {datatype!r} is not uint16, so this module's two-byte big-endian"
            " record layout does not describe it")
    member = row.get("member")
    require(member in (None, "property"), "EDITION6_MEMBER_UNSUPPORTED",
            f"row member kind {member!r} is not the property kind a read can carry")
    unit = row.get("unit")
    meaning = row.get("meaning")
    require(meaning is not None or member is None, "EDITION6_ROW_INCOMPLETE",
            "a keyed Edition 6 member must state its meaning, which is a mandatory preservation")
    # The pinned corpus spells the obligation set ``mandatory`` and the ledger row spells the
    # same set ``required_preservation``. Reading the register's own spelling keeps the
    # mandatory-preservation check live after a resolved row (see ``edition6_read_result`` in
    # the service module, which refuses ``EDITION6_MANDATORY_LOSS`` over this tuple); a caller
    # may not substitute its own list, because this value is only ever taken from the row.
    preservation = row.get("required_preservation")
    if preservation is None:
        preservation = row.get("mandatory")
    return {"did": did, "selector": selector, "datatype": datatype, "width_bytes": 2,
            "unit": unit, "meaning": meaning,
            "dimensionless_unit": unit == "1",
            "byte_order": "big",
            "required_preservation": tuple(preservation or ())}


def edition6_did_binding(ledger, target, edition, selector, *, where="UDS"):
    """The Edition 6 read-leg binding for one tuple, resolved through the pinned register.

    Four arguments, and only one of them is optional: the tuple is what Edition 6 keys on,
    and the register is the only source the leg will accept for it. A tuple absent from the
    pinned catalogue refuses with :data:`EDITION6_ABSENT_REASON` before an identifier is
    derived, so an unledgered diagnostic identifier cannot be projected by supplying a row
    that looks right.
    """
    return edition6_row_binding(edition6_register_row(ledger, target, edition, selector, where=where))
