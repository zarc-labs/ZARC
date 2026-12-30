# SPDX-License-Identifier: Apache-2.0
"""Transport-law tests for the ZARC Edition 6 segment layer, keyed to ZARC's own CAN binding.

This file is new at wave B: the tracked test that already imports
``engineering.simulation.oaif6_uds_transport`` is ``test_oaif6_uds_service.py``, which another lane
owns, so these refusal laws are pinned here instead of extending that file. Every input is a frame
this repository's own binding produces (:func:`abi_frame`); nothing opens a bus and no wall-clock
quantity is asserted. Where a stream shape is required, two local kernel sockets from
``socket.socketpair()`` carry the frames -- that is a byte pipe inside this process, not a
SocketCAN experiment, and it claims no target interoperability.

Each test below drives one guard of :mod:`oaif6_uds_transport` and asserts the machine token plus
the operand named in the refusal detail, so a swapped token or a guard that stops firing fails.
Wave B reported ``MESSAGE_OVERLONG`` (:307) and the ``FRAME_LENGTH`` escape check (:272) as
unreachable (``findings/wave-b-uds-transport.md``). Wave C repaired the first: an over-long tail
frame is now refused with ``MESSAGE_OVERLONG`` when it carries live payload past the declared
total, while the codec's own mandated zero fill is still clipped and asserted as such. The second
stays an invariant of the zero-fill law at :247, so the tests here pin that law on both ABIs
instead of pretending to drive :272.
"""
from __future__ import annotations

import socket
import unittest

from engineering.simulation.communication_socketcan import CLASSIC, FD
from engineering.simulation.oaif6_can_binding import abi_frame
from engineering.simulation.oaif6_uds_transport import (
    EDITION6_ABSENT_REASON,
    EDITION6_AUTHORITY_REASON,
    FC_CONTINUE,
    FC_WAIT,
    MAX_MESSAGE,
    PCI_FLOW,
    IsoTpReceiver,
    IsoTpSender,
    UdsRefusal,
    _pad,
    edition6_did_binding,
    edition6_register_row,
    edition6_row_binding,
    parse_flow_control,
)

# Synthetic diagnostic identifiers, inside the 11-bit standard domain the binding admits.
REQUEST_ID = 0x123
RESPONSE_ID = 0x602
SEGMENTED_MESSAGE = b"ZARC-transport-segmented-payload-0123456789" * 3


def refusal(action):
    """Run a call that must refuse, and hand back the raised refusal for token assertions."""
    try:
        action()
    except UdsRefusal as error:
        return error
    raise AssertionError("expected UdsRefusal was not raised")


def classic_frame(data):
    """One zero-filled classic binding frame, shaped exactly as the transport emits them."""
    return abi_frame(REQUEST_ID, bytes(data), False)


def first_frame(total, *, body=b"", fd=False):
    """A first frame declaring ``total``: the 12-bit form, or the 32-bit escape above 0xFFF."""
    if total <= 0xFFF:
        head = bytes(((0x1 << 4) | (total >> 8), total & 0xFF))
    else:
        head = bytes((0x1 << 4, 0)) + total.to_bytes(4, "big")
    room = 64 if fd else 8
    return abi_frame(REQUEST_ID, (head + body + bytes(room))[:room], fd)


def read_exact(stream, size):
    """Read ``size`` bytes off a stream socket; a closed pipe is a failure, never a retry."""
    buffer = bytearray()
    while len(buffer) < size:
        chunk = stream.recv(size - len(buffer))
        if not chunk:
            raise AssertionError("transport stream closed early")
        buffer += chunk
    return bytes(buffer)


def send_frame(stream, frame):
    """Write exactly one frame, completing a partial write instead of interleaving two."""
    written = 0
    while written < len(frame):
        written += stream.send(frame[written:])
    return written


def segment(message, *, fd=False, block_size=0, stmin_ticks=0):
    """Drive sender and receiver to completion in-process; return every frame in wire order."""
    sender = IsoTpSender(REQUEST_ID, fd=fd)
    receiver = IsoTpReceiver(REQUEST_ID, fd=fd)
    frames = list(sender.begin(message))
    delivered = 0
    while True:
        result = receiver.feed(frames[delivered])
        delivered += 1
        if result["state"] == "complete":
            assert result["payload"] == message, "in-process segmentation lost the message"
            return frames
        if result["state"] == "incomplete":
            # The sender released a whole block per flow control, so the next frame is already
            # queued; only a flow_control_needed result asks the receiver to authorise more.
            assert delivered < len(frames), "receiver still owes bytes nobody emitted"
            continue
        assert result["state"] == "flow_control_needed", f"receiver state {result['state']!r}"
        frames.extend(sender.continue_with(receiver.flow_frame(
            fs=FC_CONTINUE, block_size=block_size, stmin_ticks=stmin_ticks)))


class SenderConstructionTests(unittest.TestCase):
    def test_sender_refuses_identifier_above_the_standard_id_domain(self):
        error = refusal(lambda: IsoTpSender(0x800))
        self.assertEqual(error.reason, "CAN_ID_DOMAIN")
        self.assertIn("2048", str(error))
        self.assertIn("standard-ID domain", str(error))

    def test_sender_refuses_a_non_integer_identifier(self):
        error = refusal(lambda: IsoTpSender("0x123"))
        self.assertEqual(error.reason, "CAN_ID_DOMAIN")
        self.assertIn("'0x123'", str(error))

    def test_sender_refuses_a_non_boolean_fd_flag(self):
        # abi_frame takes fd as a strict bool, so fd=1 would silently select the classic ABI on a
        # transport that believes it is segmenting a CAN FD message.
        error = refusal(lambda: IsoTpSender(REQUEST_ID, fd=1))
        self.assertEqual(error.reason, "FD_TYPE")
        self.assertIn("int", str(error))
        self.assertIn("not bool", str(error))

    def test_sender_refuses_a_wait_budget_that_is_not_an_int(self):
        # Wave C repair: before it, IsoTpSender(REQUEST_ID, max_waits="3") constructed and the
        # first WAIT flow-control frame escaped at :127 as a bare TypeError from `int <= str`.
        error = refusal(lambda: IsoTpSender(REQUEST_ID, max_waits="3"))
        self.assertEqual(error.reason, "MAX_WAITS_DOMAIN")
        self.assertIn("wait budget '3'", str(error))
        self.assertIn("non-negative int", str(error))

    def test_sender_refuses_a_negative_wait_budget(self):
        # A budget below zero suspends before the peer has waited once, so it is a domain slip
        # rather than a strict policy; the guard refuses it instead of silently honouring it.
        error = refusal(lambda: IsoTpSender(REQUEST_ID, max_waits=-1))
        self.assertEqual(error.reason, "MAX_WAITS_DOMAIN")
        self.assertIn("wait budget -1", str(error))

    def test_sender_refuses_a_boolean_wait_budget(self):
        # True satisfies `self._waits <= True` arithmetic while naming no budget the caller chose.
        error = refusal(lambda: IsoTpSender(REQUEST_ID, max_waits=True))
        self.assertEqual(error.reason, "MAX_WAITS_DOMAIN")
        self.assertIn("wait budget True", str(error))
        self.assertIn("non-negative int", str(error))

    def test_sender_accepts_a_zero_wait_budget_as_the_smallest_legal_one(self):
        # The false branch of MAX_WAITS_DOMAIN: 0 is admitted and suspends on the first WAIT.
        sender = IsoTpSender(REQUEST_ID, max_waits=0)
        sender.begin(b"\x22" * 40)
        error = refusal(lambda: sender.continue_with(
            IsoTpReceiver(REQUEST_ID).flow_frame(fs=FC_WAIT)))
        self.assertEqual(error.reason, "TRANSFER_SUSPENDED")
        self.assertEqual(error.nrc, 0x71)

    def test_sender_accepts_the_domain_boundaries(self):
        # The false branches of CAN_ID_DOMAIN and FD_TYPE: 0x7FF and a real bool are admitted.
        sender = IsoTpSender(0x7FF, fd=True)
        self.assertEqual(sender.identifier, 0x7FF)
        self.assertTrue(sender.fd)


class ReceiverConstructionTests(unittest.TestCase):
    def test_receiver_refuses_identifier_above_the_standard_id_domain(self):
        error = refusal(lambda: IsoTpReceiver(0x800, capacity=8))
        self.assertEqual(error.reason, "CAN_ID_DOMAIN")
        self.assertIn("2048", str(error))
        self.assertIn("standard-ID domain", str(error))

    def test_receiver_refuses_a_non_boolean_fd_flag(self):
        # Wave C repair: the sender has validated fd since wave B (:74) and the receiver did not,
        # so IsoTpReceiver(REQUEST_ID, fd=1) constructed, demanded the 72-byte FD ABI, and refused
        # an honest classic frame with FRAME_SIZE instead of this module's own FD_TYPE token.
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID, fd=1))
        self.assertEqual(error.reason, "FD_TYPE")
        self.assertIn("int", str(error))
        self.assertIn("not bool", str(error))

    def test_receiver_refuses_a_capacity_below_one_byte(self):
        error = refusal(lambda: IsoTpReceiver(RESPONSE_ID, capacity=0))
        self.assertEqual(error.reason, "CAPACITY_DOMAIN")
        self.assertIn("capacity 0", str(error))
        self.assertIn("1..65535", str(error))

    def test_receiver_refuses_a_capacity_above_the_message_bound(self):
        error = refusal(lambda: IsoTpReceiver(RESPONSE_ID, capacity=MAX_MESSAGE + 1))
        self.assertEqual(error.reason, "CAPACITY_DOMAIN")
        self.assertIn("65536", str(error))

    def test_receiver_accepts_capacity_at_both_legal_boundaries(self):
        self.assertEqual(IsoTpReceiver(RESPONSE_ID, capacity=1).capacity, 1)
        self.assertEqual(IsoTpReceiver(RESPONSE_ID, capacity=MAX_MESSAGE).capacity, MAX_MESSAGE)


class MessageBoundTests(unittest.TestCase):
    def test_begin_refuses_an_empty_payload(self):
        error = refusal(lambda: IsoTpSender(REQUEST_ID).begin(b""))
        self.assertEqual(error.reason, "MESSAGE_BOUNDS")
        self.assertIn("0 bytes", str(error))
        self.assertIn("1..65535", str(error))

    def test_begin_refuses_a_payload_above_the_message_bound(self):
        error = refusal(lambda: IsoTpSender(REQUEST_ID).begin(b"x" * (MAX_MESSAGE + 1)))
        self.assertEqual(error.reason, "MESSAGE_BOUNDS")
        self.assertIn("65536 bytes", str(error))

    def test_begin_refuses_a_payload_that_is_not_bytes(self):
        # The detail prints "?" for a non-bytes operand: the guard must not call len() blindly.
        error = refusal(lambda: IsoTpSender(REQUEST_ID).begin("diagnostic"))
        self.assertEqual(error.reason, "MESSAGE_BOUNDS")
        self.assertIn("? bytes", str(error))

    def test_receiver_refuses_a_first_frame_declaring_more_than_the_message_bound(self):
        # Above 0xFFF the 32-bit escape is the only way to name such a total on the wire.
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).feed(first_frame(MAX_MESSAGE + 1)))
        self.assertEqual(error.reason, "MESSAGE_BOUNDS")
        self.assertIn("65536", str(error))
        self.assertIn("65535-byte bound", str(error))


class ReceiverFrameShapeTests(unittest.TestCase):
    def test_feed_refuses_a_single_frame_declaring_more_bytes_than_it_holds(self):
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).feed(classic_frame((0x0F,) + (0,) * 7)))
        self.assertEqual(error.reason, "FRAME_LENGTH")
        self.assertIn("declares 15 data bytes", str(error))
        self.assertIn("above the 7", str(error))

    def test_feed_refuses_a_first_frame_that_should_have_been_a_single_frame(self):
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).feed(first_frame(4)))
        self.assertEqual(error.reason, "FRAME_LENGTH")
        self.assertIn("declaring 4 bytes", str(error))
        self.assertIn("should have been a single frame", str(error))

    def test_feed_refuses_a_truncated_escape_first_frame_with_the_fill_law(self):
        # oaif6_uds_transport.py:272 asks whether an escape first frame is shorter than six bytes.
        # It never can be: the zero-fill law at :247 already refused a first frame whose DLC is
        # below the frame length, so FRAME_DLC fires and :272 is unreachable. This is the evidence
        # for that finding, not a pin of :272.
        truncated = abi_frame(REQUEST_ID, bytes((0x10, 0)) + (7).to_bytes(4, "big"), False)
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).feed(truncated))
        self.assertEqual(error.reason, "FRAME_DLC")
        self.assertIn("zero-filled to 8 bytes", str(error))
        self.assertIn("this one carries 6", str(error))

    def test_feed_refuses_a_consecutive_frame_with_no_first_frame_on_the_bus(self):
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).feed(classic_frame((0x21,) + (0,) * 7)))
        self.assertEqual(error.reason, "SEQUENCE_ERROR")
        self.assertIn("no first frame on the bus", str(error))
        self.assertEqual(error.nrc, 0x73)

    def test_feed_refuses_a_tail_frame_carrying_payload_past_the_declared_length(self):
        # Retargeted by wave C from test_feed_truncates_the_final_frame_to_the_declared_length,
        # which pinned the silent truncation that made MESSAGE_OVERLONG (:307) unreachable. The
        # repaired law is stronger: live bytes past the declared total are refused with the token
        # the module already names, and the mandated zero fill is still clipped (see the next test).
        receiver = IsoTpReceiver(REQUEST_ID)
        receiver.feed(abi_frame(REQUEST_ID, bytes((0x10, 10)) + b"ABCDEF", False))
        # The tail frame carries seven body bytes while the transfer still owes four.
        error = refusal(lambda: receiver.feed(
            abi_frame(REQUEST_ID, bytes((0x21,)) + b"GHIJKLM", False)))
        self.assertEqual(error.reason, "MESSAGE_OVERLONG")
        self.assertIn("13 bytes for a declared 10", str(error))
        self.assertIn("3 live byte", str(error))
        # The refusal declines the frame: nothing past the declared total entered the buffer.
        self.assertEqual(bytes(receiver.buffer), b"ABCDEF")

    def test_feed_still_clips_the_mandated_zero_fill_on_the_final_frame(self):
        # Truncation of the codec's own padding remains a documented, asserted behaviour: every
        # first, consecutive and flow-control frame is zero-filled to the full data length by
        # :247, so the last consecutive frame always carries more bytes than the message needs.
        receiver = IsoTpReceiver(REQUEST_ID)
        receiver.feed(abi_frame(REQUEST_ID, bytes((0x10, 10)) + b"ABCDEF", False))
        result = receiver.feed(abi_frame(REQUEST_ID, bytes((0x21,)) + b"GHIJ" + bytes(3), False))
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["payload"], b"ABCDEFGHIJ")
        self.assertEqual(receiver.state, "idle")

    def test_feed_refuses_non_zero_payload_past_the_total_on_an_fd_transfer(self):
        # The same law on the 64-byte ABI. A first frame must declare more than 62 bytes here
        # (:278), so the transfer owes 8 of the 63 body bytes the tail frame is required to fill.
        receiver = IsoTpReceiver(REQUEST_ID, fd=True)
        receiver.feed(first_frame(70, fd=True, body=bytes(62)))
        error = refusal(lambda: receiver.feed(
            abi_frame(REQUEST_ID, bytes((0x21,)) + b"ABCDEFGH" + b"Z" * 55, True)))
        self.assertEqual(error.reason, "MESSAGE_OVERLONG")
        self.assertIn("125 bytes for a declared 70", str(error))
        self.assertIn("55 live byte", str(error))

    def test_the_senders_own_segmentation_never_trips_the_overlong_law(self):
        # Positive control for the repair: every real tail frame is the sender's zero fill, so
        # refusing live over-run bytes must not disturb a transfer the module produces itself.
        for message, fd in ((bytes(20), False), (bytes(4096), False), (bytes(9), False),
                            (bytes(70), True), (bytes(0x1000), True), (bytes(62), True)):
            with self.subTest(bytes=len(message), fd=fd):
                segment(message, fd=fd)

    def test_feed_refuses_an_fd_escape_first_frame_below_the_fill_law(self):
        # The 64-byte side of the :247 zero-fill law that makes the :272 escape-truncation check
        # unreachable. Wave B pinned only the classic side, so this is the measured evidence that
        # the FRAME_LENGTH law at :272 is enforced elsewhere for both ABIs.
        raw = abi_frame(REQUEST_ID, bytes((0x10, 0)) + (7).to_bytes(4, "big") + bytes(2), True)
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID, fd=True).feed(raw))
        self.assertEqual(error.reason, "FRAME_DLC")
        self.assertIn("zero-filled to 64 bytes", str(error))
        self.assertIn("this one carries 8", str(error))


class FlowControlTests(unittest.TestCase):
    def test_flow_frame_refuses_an_unspelled_control_type(self):
        # :317 -- the builder refuses before any byte reaches abi_frame.
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).flow_frame(fs=3))
        self.assertEqual(error.reason, "FLOW_CONTROL_FS")
        self.assertIn("type 3", str(error))

    def test_flow_frame_refuses_a_negative_control_type(self):
        # A negative nibble would be packed into the position the peer reads as the fs value.
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).flow_frame(fs=-1))
        self.assertEqual(error.reason, "FLOW_CONTROL_FS")
        self.assertIn("type -1", str(error))

    def test_flow_frame_refuses_a_block_size_above_one_byte(self):
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).flow_frame(block_size=0x100))
        self.assertEqual(error.reason, "FLOW_CONTROL_DOMAIN")
        self.assertIn("block size 256", str(error))
        self.assertIn("one byte each", str(error))

    def test_flow_frame_refuses_a_negative_stmin(self):
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).flow_frame(stmin_ticks=-1))
        self.assertEqual(error.reason, "FLOW_CONTROL_DOMAIN")
        self.assertIn("stmin -1", str(error))

    def test_flow_frame_refuses_a_non_integer_stmin(self):
        # Wave C repair: :319 range-checked without type-checking, so stmin_ticks="0" escaped as
        # TypeError instead of the token, while every neighbouring guard here is type(x) is int.
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).flow_frame(stmin_ticks="0"))
        self.assertEqual(error.reason, "FLOW_CONTROL_DOMAIN")
        self.assertIn("stmin '0'", str(error))
        self.assertIn("one byte each", str(error))

    def test_flow_frame_refuses_a_non_integer_block_size(self):
        # 1.5 satisfies `0 <= block_size <= 0xFF`, so the range law alone hands a float to the
        # one-byte wire field; the type wall is what refuses it.
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).flow_frame(block_size=1.5))
        self.assertEqual(error.reason, "FLOW_CONTROL_DOMAIN")
        self.assertIn("block size 1.5", str(error))

    def test_flow_frame_refuses_a_boolean_control_type(self):
        # True is a member of (FC_CONTINUE, FC_WAIT, FC_OVERFLOW) by equality, so the builder
        # quietly emitted a WAIT frame for a caller that named no control type.
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID).flow_frame(fs=True))
        self.assertEqual(error.reason, "FLOW_CONTROL_FS")
        self.assertIn("type True", str(error))

    def test_flow_frame_accepts_the_one_byte_boundaries(self):
        raw = IsoTpReceiver(REQUEST_ID).flow_frame(fs=FC_CONTINUE, block_size=0xFF,
                                                  stmin_ticks=0xFF)
        self.assertEqual(len(raw), CLASSIC.size)
        control = parse_flow_control(raw)
        self.assertEqual(control["block_size"], 0xFF)
        self.assertEqual(control["stmin_ticks"], 0xFF)

    def test_parse_refuses_a_frame_whose_pci_is_not_flow_control(self):
        # A single frame handed to the flow-control reader: the PCI nibble, not the length, is the
        # operand the caller got wrong.
        error = refusal(lambda: parse_flow_control(classic_frame((0x01, 2, 3) + (0,) * 5)))
        self.assertEqual(error.reason, "PCI_MISMATCH")
        self.assertIn("carries PCI 0x0", str(error))
        self.assertIn("flow-control 0x3", str(error))

    def test_parse_refuses_a_flow_pci_with_an_unspelled_control_type(self):
        # :191 -- the same token as :317, reached from the other end of the wire.
        raw = abi_frame(REQUEST_ID, bytes(((PCI_FLOW << 4) | 4, 0, 0)) + bytes(5), False)
        error = refusal(lambda: parse_flow_control(raw))
        self.assertEqual(error.reason, "FLOW_CONTROL_FS")
        self.assertIn("type 4", str(error))

    def test_parse_refuses_an_fd_frame_with_unexpected_flags(self):
        # :204 -- the transport reads back whatever a service layer handed down, and a frame
        # carrying a flag bit outside the binding's 0/4 profile is not a ZARC data frame.
        raw = FD.pack(REQUEST_ID, 8, 8, bytes((PCI_FLOW << 4, 0, 0)) + bytes(5))
        error = refusal(lambda: parse_flow_control(raw))
        self.assertEqual(error.reason, "FRAME_FLAGS")
        self.assertIn("flags 8", str(error))

    def test_feed_refuses_an_fd_frame_with_unexpected_flags(self):
        # The receiver reaches the same :204 guard through _unwrap with fd=True. CANFD_BRS (1) is
        # not part of this profile even though a kernel sets CANFD_FDF (4) on receipt.
        raw = FD.pack(REQUEST_ID, 64, 5, bytes(64))
        error = refusal(lambda: IsoTpReceiver(REQUEST_ID, fd=True).feed(raw))
        self.assertEqual(error.reason, "FRAME_FLAGS")
        self.assertIn("flags 5", str(error))


class FramePaddingTests(unittest.TestCase):
    def test_pad_refuses_a_classic_body_above_the_frame_length(self):
        error = refusal(lambda: _pad(bytes(9), False))
        self.assertEqual(error.reason, "FRAME_OVERFLOW")
        self.assertIn("9 bytes", str(error))
        self.assertIn("8-byte frame", str(error))

    def test_pad_refuses_an_fd_body_above_the_frame_length(self):
        error = refusal(lambda: _pad(bytes(65), True))
        self.assertEqual(error.reason, "FRAME_OVERFLOW")
        self.assertIn("65 bytes", str(error))
        self.assertIn("64-byte frame", str(error))

    def test_sender_never_hands_an_overflow_to_the_padder(self):
        # Reachability evidence for the FRAME_OVERFLOW finding (:168): every body the public API
        # builds fits its frame, so the token is only reachable through the module-internal
        # helper that the two tests above drive.
        for message, fd in ((b"1", False), (bytes(7), False), (bytes(8), False),
                            (bytes(4096), False), (bytes(62), True), (bytes(63), True),
                            (bytes(0x1000), True)):
            with self.subTest(bytes=len(message), fd=fd):
                room = FD.size if fd else CLASSIC.size
                for frame in segment(message, fd=fd):
                    self.assertEqual(len(frame), room,
                                     f"a frame built for a {len(message)}-byte message left the ABI")


class WireExchangeTests(unittest.TestCase):
    def test_segmented_message_crosses_a_socket_stream_intact(self):
        # Positive control for the whole refusal set: the frames the guards protect are exactly the
        # ones that survive a real byte stream, in order, with the flow-control leg travelling
        # back over the same socketpair.
        sender = IsoTpSender(REQUEST_ID)
        receiver = IsoTpReceiver(REQUEST_ID, capacity=len(SEGMENTED_MESSAGE))
        writer, reader = socket.socketpair()
        writer.settimeout(5)
        reader.settimeout(5)
        try:
            frames = list(sender.begin(SEGMENTED_MESSAGE))
            delivered = 0
            while True:
                while delivered < len(frames):
                    self.assertEqual(send_frame(writer, frames[delivered]), CLASSIC.size)
                    delivered += 1
                result = receiver.feed(read_exact(reader, CLASSIC.size))
                if result["state"] == "complete":
                    self.assertEqual(result["payload"], SEGMENTED_MESSAGE)
                    self.assertTrue(sender.finished())
                    self.assertEqual(delivered, len(frames))
                    return
                if result["state"] == "incomplete":
                    continue  # the rest of the authorised block is already on the stream
                self.assertEqual(result["state"], "flow_control_needed")
                self.assertEqual(send_frame(reader, result["flow_frame"]), CLASSIC.size)
                frames.extend(sender.continue_with(read_exact(writer, CLASSIC.size)))
        finally:
            writer.close()
            reader.close()


class Edition6RegisterBindingTests(unittest.TestCase):
    """The Edition 6 UDS leg resolves its tuple through the pinned register, or refuses.

    Every tuple below is taken from the register itself, never transcribed into this file: that
    is the point of the seam. :func:`edition6_did_binding` is handed the real
    :mod:`engineering.integration.oaif.edition6_interop_ledger` module and the tuple, and it is
    the register -- not this package -- that decides whether the tuple exists. The controls below
    exist because an always-refusing entrypoint would pass a bare refusal test just as well as an
    always-admitting one: the same call is shown to resolve for a tuple the authority carries and
    to refuse for one it does not, and a stand-in authority holding a *different* tuple set is
    shown to change the answer, which proves no tuple table survives in the module.
    """

    @classmethod
    def setUpClass(cls):
        from engineering.integration.oaif import edition6_interop_ledger
        cls.ledger = edition6_interop_ledger
        cls.rows = cls.ledger.catalogue_rows()
        uds = [key for key in cls.rows if key[0] == "UDS"]
        if len(uds) != 1:                                  # the census the seam is written against
            raise AssertionError(f"expected exactly one UDS tuple in the pinned register, got {uds}")
        cls.key = uds[0]
        cls.row = cls.rows[cls.key]
        # Any other selector for this target is absent, because Edition 6 keys the tuple exactly.
        cls.absent = (cls.key[0], cls.key[1], str(int(cls.key[2]) + 1))
        if cls.absent in cls.rows:
            raise AssertionError(f"control tuple {cls.absent} is not absent from the register")

    def test_the_tuple_in_the_register_resolves_to_that_row(self):
        binding = edition6_did_binding(self.ledger, *self.key)
        self.assertEqual(binding, edition6_row_binding(self.rows[self.key]))
        self.assertEqual(binding["did"], int(self.row["selector"]))
        self.assertEqual(binding["selector"], self.row["selector"])
        self.assertEqual(binding["datatype"], self.row["datatype"])
        self.assertEqual(binding["unit"], self.row["unit"])
        self.assertEqual(binding["meaning"], self.row["meaning"])
        # The obligation set is the register's own ``mandatory`` list, not a local constant.
        self.assertEqual(binding["required_preservation"], tuple(self.row["mandatory"]))
        self.assertTrue(binding["required_preservation"],
                        "the register declares no mandatory obligation, so the read-leg "
                        "preservation check would be vacuous")

    def test_a_tuple_the_register_does_not_carry_refuses_naming_it(self):
        with self.assertRaises(UdsRefusal) as caught:
            edition6_did_binding(self.ledger, *self.absent, where="the absent UDS control tuple")
        self.assertEqual(caught.exception.reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(caught.exception.reason, EDITION6_ABSENT_REASON)
        message = str(caught.exception)
        self.assertIn(str(self.absent), message, "the refusal must name the tuple it refused")
        self.assertIn("no mapping row", message)
        self.assertIn("the absent UDS control tuple", message)
        self.assertIn(str(self.absent), caught.exception.missing_authority)

    def test_the_refusal_is_not_vacuous_the_same_call_admits(self):
        """Positive control: one argument apart, the identical entrypoint resolves."""
        self.assertEqual(edition6_did_binding(self.ledger, *self.key)["did"], int(self.row["selector"]))
        with self.assertRaises(UdsRefusal):
            edition6_did_binding(self.ledger, *self.absent)
        self.assertNotIn(self.absent, self.rows, "the register grew the control tuple into itself")

    def test_the_leg_owns_no_tuple_table_of_its_own(self):
        """The answer tracks the authority, which is what a private copied table could not do."""
        decoy = ("UDS", "ISO 14229-1:2020", "7777")
        stand_in_row = dict(self.row, selector="7777")

        class StandIn:
            def catalogue_rows(self):
                return {decoy: dict(stand_in_row)}

        stand_in = StandIn()
        self.assertEqual(edition6_did_binding(stand_in, *decoy)["did"], 7777)
        with self.assertRaises(UdsRefusal) as caught:
            edition6_did_binding(stand_in, *self.key)
        self.assertEqual(caught.exception.reason, EDITION6_ABSENT_REASON)
        self.assertEqual(edition6_did_binding(self.ledger, *self.key)["did"],
                         int(self.row["selector"]), "the real register must still answer for its own tuple")

    def test_an_authority_that_cannot_answer_the_register_is_refused(self):
        class Silent:
            pass

        with self.assertRaises(UdsRefusal) as caught:
            edition6_register_row(Silent(), *self.key, where="the silent authority")
        self.assertEqual(caught.exception.reason, "AUTHORITY_CAPABILITY_ABSENT")
        self.assertEqual(caught.exception.reason, EDITION6_AUTHORITY_REASON)
        self.assertIn("catalogue_rows", str(caught.exception))

    def test_the_register_is_read_on_every_call_not_from_a_cached_copy(self):
        poisoned = self.ledger.catalogue_rows()
        poisoned[self.key]["selector"] = "4321"
        poisoned[self.key]["datatype"] = "uint32"
        binding = edition6_did_binding(self.ledger, *self.key)
        self.assertEqual(binding["did"], int(self.row["selector"]),
                         "the seam served a mutated copy instead of re-reading the pinned corpus")
        self.assertEqual(binding["datatype"], self.row["datatype"])
        self.assertEqual(edition6_register_row(self.ledger, *self.key, where="re-read control"),
                         self.rows[self.key])


if __name__ == "__main__":
    unittest.main()
