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
Two guards are reported unreachable in ``findings/wave-b-uds-transport.md`` (``MESSAGE_OVERLONG``
at :307, ``FRAME_LENGTH`` at :272); the tests here assert the law that fires *instead* and are
labelled as that evidence, not as pins of the dead token.
"""
from __future__ import annotations

import socket
import unittest

from engineering.simulation.communication_socketcan import CLASSIC, FD
from engineering.simulation.oaif6_can_binding import abi_frame
from engineering.simulation.oaif6_uds_transport import (
    FC_CONTINUE,
    MAX_MESSAGE,
    PCI_FLOW,
    IsoTpReceiver,
    IsoTpSender,
    UdsRefusal,
    _pad,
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

    def test_feed_truncates_the_final_frame_to_the_declared_length(self):
        # The invariant that makes MESSAGE_OVERLONG (:307) unreachable: the receiver only ever
        # takes the bytes it still owes, so an over-long tail is clipped rather than appended and
        # refused. This asserts the live law; :307 itself is reported as dead code.
        receiver = IsoTpReceiver(REQUEST_ID)
        receiver.feed(abi_frame(REQUEST_ID, bytes((0x10, 10)) + b"ABCDEF", False))
        # The tail frame carries seven body bytes while the transfer still owes four.
        result = receiver.feed(abi_frame(REQUEST_ID, bytes((0x21,)) + b"GHIJKLM", False))
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["payload"], b"ABCDEFGHIJ")
        self.assertEqual(receiver.state, "idle")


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


if __name__ == "__main__":
    unittest.main()
