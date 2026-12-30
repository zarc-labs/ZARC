# SPDX-License-Identifier: Apache-2.0
"""Byte-pinned vectors and frame-boundary controls for ZARC's gRPC-over-HTTP/2 wire layer.

Every expected octet string below is written from the protocol arithmetic in the comment beside it, not
read back out of the encoder under test, so the codec is pinned rather than merely self-consistent. The
gRPC wire form has no message boundary of its own at the transport layer, which is why the load-bearing
class here is :class:`StreamBoundaryTests`: it re-splits a two-message stream at **every** byte offset and
at every frame offset, and that is the discipline that surfaced both of wave D's codec defects.

Nothing in this file contacts a peer. The Edition 6 tuple is resolved through
``engineering.simulation.oaif6_binding_seam`` bound to the real ledger module, so the row, its obligations
and its unit law are the register's own reading rather than a table this file remembers; the register-
deletion control below rebinds that authority to a copy with the row removed and asserts the answer flips.
The only transport exercised is the family-less ``socket.socketpair()`` whose far end is ZARC's own parser,
which is why the honest tier stops at SYNTHETIC_EXCHANGE: RPC execution and delivery are NOT RUN, target
behaviour is NOT_ESTABLISHED, and LANGUAGE.md:46 means native protocol support is NOT_CONFERRED.
"""
import ast
import json
import socket
import unittest
from pathlib import Path
from types import SimpleNamespace

import engineering.simulation.oaif6_grpc_wire as wire_module
from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import InteropRefusal, catalogue_rows, load_ledger
from engineering.simulation import oaif6_binding_seam as binding_seam
from engineering.simulation.oaif6_grpc_wire import (
    FRAME_DATA, FRAME_HEADER_SIZE, FRAME_HEADERS, GrpcWireRefusal, LPM_HEADER_SIZE, OBSERVED_ON,
    SPEED_TUPLE, StreamParser, TRAILER_STATUS, UINT16_MAX, decode_call, decode_frame, decode_frame_header,
    decode_header_block, decode_hpack_integer, decode_lpm, decode_lpm_stream, decode_speed_message,
    decode_trailers, decode_varint, edition6_grpc_exchange, encode_call, encode_data_frame, encode_frame,
    encode_frame_header, encode_header_pairs, encode_hpack_integer, encode_lpm, encode_speed_message,
    encode_string_literal, encode_tag, encode_trailer_block, encode_trailers, encode_varint, frame_span,
    request_frames, resolve_grpc_row, split_frames, status_name,
)

#: Bound at import so the module's register reads reach the real register instead of refusing
#: ``LEDGER_SEAM_UNBOUND`` -- the shape ``tests/simulation/test_oaif6_amqp_frames.py:37`` uses.
binding_seam.bind_ledger_authority(ledger_module)

ROW_ID = "E6I-12-GRPC"
REGISTERED_TUPLE = SPEED_TUPLE
#: Tuples that must refuse: an unregistered path, another target's tuple, and an edition the register
#: does not state for this target. Each is an absent row, not a spelling error.
UNREGISTERED_TUPLES = (("gRPC", "proto3", "/vehicle/not_registered"),
                       ("gRPC", "proto2", "/vehicle/speed"),
                       ("gRPC", "proto3", "/Vehicle/Speed"),
                       ("gRPC", "proto3", "/vehicle"),
                       ("MQTT", "3.1.1", "/vehicle/speed"))
MODULE_SOURCE = Path(wire_module.__file__).read_text(encoding="utf-8")


class Refusal:
    """The refusal a call made, comparable both to its token and to its whole message."""

    def __init__(self, error):
        self.error = error
        self.reason = error.reason

    def __eq__(self, other):
        return other == self.reason

    def __hash__(self):
        return hash(self.reason)

    def __str__(self):
        return str(self.error)

    def __repr__(self):
        return repr(self.error)


def refusal(call, *args, **kwargs):
    """Run a call that must refuse and hand back the refusal it raised (compare it to a token or str())."""
    try:
        call(*args, **kwargs)
    except (GrpcWireRefusal, binding_seam.SeamRefusal, InteropRefusal) as caught:
        return Refusal(caught)
    raise AssertionError(f"{call!r} returned instead of refusing")


class VarintTests(unittest.TestCase):
    """Base-128 varints: the encoding proto3 tags and HPACK prefix integers share."""

    VECTORS = ((0, b"\x00"), (1, b"\x01"), (127, b"\x7f"), (128, b"\x80\x01"), (300, b"\xac\x02"),
               (16383, b"\xff\x7f"), (16384, b"\x80\x80\x01"), (65535, b"\xff\xff\x03"),
               (2097151, b"\xff\xff\x7f"))

    def test_hand_computed_vectors(self):
        for value, spelled in self.VECTORS:
            with self.subTest(value=value):
                self.assertEqual(encode_varint(value), spelled)
                got, used = decode_varint(spelled)
                self.assertEqual((got, used), (value, len(spelled)))

    def test_continuation_bit_law(self):
        # 300 = 0b100101100: low 7 bits 0b0101100 = 0x2c with the continuation bit set, then 0b10 = 2.
        self.assertEqual(encode_varint(300), bytes([0x2c | 0x80, 0x02]))

    def test_type_and_sign_refusals(self):
        for bad in (True, False, 1.0, "1", None, -1):
            with self.subTest(bad=bad):
                self.assertEqual(refusal(encode_varint, bad).reason,
                                 "VALUE_NEGATIVE" if bad == -1 else "VALUE_TYPE")

    def test_truncated_continuation_refuses_instead_of_running_off_the_buffer(self):
        self.assertEqual(refusal(decode_varint, b"\x80").reason, "VARINT_TRUNCATED")
        self.assertEqual(refusal(decode_varint, b"\x80\x80").reason, "VARINT_TRUNCATED")
        self.assertEqual(refusal(decode_varint, b"").reason, "VARINT_EMPTY")
        self.assertEqual(refusal(decode_varint, bytearray(b"\x01")).reason, "BUFFER_TYPE")

    def test_runaway_varint_refuses(self):
        self.assertEqual(refusal(decode_varint, b"\x80" * 12 + b"\x01").reason, "VARINT_OVERFLOW")


class HpackIntegerTests(unittest.TestCase):
    """RFC 7541 §5.1 prefix integers, checked against the examples the RFC itself states."""

    def test_rfc_vectors(self):
        self.assertEqual(encode_hpack_integer(10, 5), b"\x0a")
        self.assertEqual(encode_hpack_integer(31, 5), b"\x1f\x00")
        self.assertEqual(encode_hpack_integer(1337, 5), b"\x1f\x9a\x0a")
        self.assertEqual(encode_hpack_integer(3, 6), b"\x03")

    def test_round_trip_over_prefix_boundary(self):
        for bits in (4, 5, 6, 7, 8):
            low = (1 << bits) - 1
            for value in (0, 1, low - 1, low, low + 1, 1000, 70000):
                with self.subTest(bits=bits, value=value):
                    spelled = encode_hpack_integer(value, bits)
                    got, used = decode_hpack_integer(b"\x00" + spelled, 1, bits)
                    self.assertEqual((got, used, 1 + used), (value, len(spelled), len(spelled) + 1))

    def test_prefix_width_refuses(self):
        self.assertEqual(refusal(encode_hpack_integer, 5, 0).reason, "HPACK_PREFIX_WIDE")
        self.assertEqual(refusal(decode_hpack_integer, b"\x00", 0, 9).reason, "HPACK_PREFIX_WIDE")

    def test_truncated_suffix_refuses(self):
        self.assertEqual(refusal(decode_hpack_integer, b"\x1f", 0, 5).reason, "HPACK_BLOCK_TRUNCATED")


class FrameHeaderTests(unittest.TestCase):
    """The nine-octet HTTP/2 frame header and the two refusals the brief names for it."""

    def test_header_layout_is_length_type_flags_stream(self):
        raw = encode_frame_header(12, FRAME_DATA, 0, 1)
        self.assertEqual(raw, b"\x00\x00\x0c\x00\x00\x00\x00\x00\x01")
        self.assertEqual(len(raw), FRAME_HEADER_SIZE)
        header = decode_frame_header(raw)
        self.assertEqual((header["length"], header["type"], header["flags"], header["stream_id"]),
                         (12, FRAME_DATA, 0, 1))
        self.assertEqual(header["type_name"], "DATA")
        self.assertFalse(header["end_stream"])

    def test_stream_identifier_is_31_bits(self):
        widest = encode_frame_header(0, FRAME_DATA, 0, 0x7FFFFFFF)
        self.assertEqual(widest[5], 0x7F, "the reserved bit must read as zero")
        self.assertEqual(decode_frame_header(widest)["stream_id"], 0x7FFFFFFF)
        self.assertEqual(refusal(encode_frame_header, 0, FRAME_DATA, 0, 0x80000000).reason,
                         "STREAM_ID_RESERVED")
        forged = bytearray(encode_frame_header(0, FRAME_DATA, 0, 1))
        forged[5] |= 0x80
        self.assertEqual(refusal(decode_frame_header, bytes(forged)).reason, "STREAM_ID_RESERVED")

    def test_flags_are_read_back(self):
        raw = encode_data_frame(b"\x00" * 3, 3, end_stream=True)
        header = decode_frame_header(raw)
        self.assertTrue(header["end_stream"])
        self.assertEqual(header["length"], 3)
        self.assertFalse(header["padded"])

    def test_declared_length_that_disagrees_with_the_buffer_refuses(self):
        whole = encode_data_frame(b"abcdef", 1)
        self.assertEqual(decode_frame(whole)["payload"], b"abcdef")
        self.assertEqual(refusal(decode_frame, whole[:-1]).reason, "FRAME_LENGTH_DISAGREES")
        self.assertEqual(refusal(decode_frame, whole + b"extra").reason, "FRAME_LENGTH_DISAGREES")
        self.assertEqual(refusal(decode_frame, whole[:8]).reason, "FRAME_HEADER_SHORT")
        self.assertEqual(frame_span(whole[:-1]), -1)
        self.assertEqual(frame_span(whole), len(whole))

    def test_unknown_frame_type_refuses_by_number(self):
        # 0x9 is CONTINUATION: a real HTTP/2 frame type this layer does not read, so it must refuse
        # rather than be interpreted with a guessed length.
        for frame_type, name in ((0x9, "CONTINUATION"), (0x2, "PRIORITY"), (0x5, "PUSH_PROMISE"),
                                 (0xff, "unassigned")):
            with self.subTest(frame_type=frame_type):
                raw = encode_frame(b"\x00", frame_type, stream_id=1)
                caught = refusal(decode_frame, raw)
                self.assertEqual(caught.reason, "FRAME_TYPE_UNKNOWN")
                self.assertIn(f"{frame_type:#04x}", str(caught))
        self.assertEqual(decode_frame_header(encode_frame(b"", 0x9))["known"], False)

    def test_frame_size_bound_is_enforced(self):
        self.assertEqual(refusal(encode_frame, b"\x00" * 20000, FRAME_DATA, stream_id=1).reason,
                         "DATA_OVER_FRAME_SIZE")
        self.assertEqual(refusal(encode_frame_header, 1 << 24, FRAME_DATA, 0, 1).reason,
                         "FRAME_LENGTH_WIDE")

    def test_split_frames_walks_a_concatenated_buffer(self):
        stream = (encode_data_frame(b"one", 1) + encode_trailers(0, 1)
                  + encode_frame(b"", FRAME_HEADERS, stream_id=1, flags=0x4))
        frames, tail = split_frames(stream)
        self.assertEqual(tail, b"")
        self.assertEqual([f["type"] for f in frames], [FRAME_DATA, FRAME_HEADERS, FRAME_HEADERS])
        self.assertEqual(sum(f["length"] for f in frames), 3 + frames[1]["length"])
        self.assertEqual(refusal(split_frames, stream[:-2]).reason, "FRAME_TRUNCATED")


class SpeedMessageTests(unittest.TestCase):
    """The proto3 body: one varint field for the registered uint16 sample, plus default elision."""

    def test_tag_is_field_number_shifted_three_or_with_wire_type(self):
        self.assertEqual(encode_tag(1, 0), b"\x08")
        self.assertEqual(encode_tag(2, 0), b"\x10")
        self.assertEqual(encode_tag(1, 2), b"\x0a")
        self.assertEqual(refusal(encode_tag, 0, 0).reason, "FIELD_NUMBER_ZERO")
        self.assertEqual(refusal(encode_tag, 1, 3).reason, "WIRE_TYPE_UNSUPPORTED")

    def test_speed_vectors(self):
        self.assertEqual(encode_speed_message(1), b"\x08\x01")
        self.assertEqual(encode_speed_message(300), b"\x08\xac\x02")
        self.assertEqual(encode_speed_message(UINT16_MAX), b"\x08\xff\xff\x03")
        self.assertEqual(decode_speed_message(b"\x08\xac\x02")["value"], 300)
        self.assertEqual(decode_speed_message(b"\x08\x01")["fields_present"], 1)

    def test_proto3_elides_the_default_and_says_so(self):
        # proto3 does not put a scalar's default on the wire: an empty body IS the value zero, and the
        # decoder has to report that it inferred it.
        self.assertEqual(encode_speed_message(0), b"")
        report = decode_speed_message(b"")
        self.assertEqual(report["value"], 0)
        self.assertTrue(report["default_elided"])
        for value in (0, 1, 127, 128, 65535):
            with self.subTest(value=value):
                back = decode_speed_message(encode_speed_message(value))
                self.assertEqual(back["value"], value)

    def test_range_and_type_refusals(self):
        for bad, token in ((UINT16_MAX + 1, "SPEED_RANGE"), (-1, "SPEED_RANGE"),
                           (True, "VALUE_TYPE"), ("1", "VALUE_TYPE"), (1.5, "VALUE_TYPE")):
            with self.subTest(bad=bad):
                self.assertEqual(refusal(encode_speed_message, bad).reason, token)

    def test_foreign_fields_and_shapes_refuse(self):
        cases = ((b"\x10\x01", "FIELD_UNKNOWN"), (b"\x0d\x01\x00\x00\x00", "WIRE_TYPE_MISMATCH"),
                 (b"\x08\x01\x08\x02", "FIELD_REPEATED"), (b"\x08", "VARINT_TRUNCATED"),
                 (b"\x08\x80\x80\x80\x80\x80\x80\x80\x80\x80\x80\x01", "VARINT_OVERFLOW"))
        for raw, token in cases:
            with self.subTest(raw=raw):
                self.assertEqual(refusal(decode_speed_message, raw).reason, token)
        self.assertEqual(refusal(decode_speed_message, "x").reason, "BUFFER_TYPE")


class LpmEnvelopeTests(unittest.TestCase):
    """The gRPC Length-Prefixed-Message: 1 flag octet, a 4-byte big-endian length, then the message."""

    def test_header_is_five_octets_big_endian(self):
        self.assertEqual(encode_lpm(b""), b"\x00\x00\x00\x00\x00")
        self.assertEqual(encode_lpm(b"\x08\x01"), b"\x00\x00\x00\x00\x02\x08\x01")
        envelope = encode_lpm(encode_speed_message(300))
        self.assertEqual(envelope, b"\x00\x00\x00\x00\x03\x08\xac\x02")
        # 3 read little-endian would be 0x03000000: the length must be big-endian or the reader waits
        # for 50 million octets.
        self.assertEqual(decode_lpm(envelope)["length"], 3)
        self.assertEqual(len(envelope) - LPM_HEADER_SIZE, 3)

    def test_two_envelopes_in_one_buffer(self):
        buffer = encode_lpm(b"\x08\x01") + encode_lpm(b"\x08\x02")
        envelopes, consumed = decode_lpm_stream(buffer)
        self.assertEqual(consumed, len(buffer))
        self.assertEqual([e["message"] for e in envelopes], [b"\x08\x01", b"\x08\x02"])
        partial = decode_lpm_stream(buffer + b"\x00\x00\x00")
        self.assertEqual(len(partial[0]), 2)
        self.assertEqual(partial[1], len(buffer))

    def test_truncation_refuses_rather_than_guessing(self):
        self.assertEqual(refusal(decode_lpm, b"\x00\x00\x00").reason, "LPM_PREFIX_SHORT")
        self.assertEqual(refusal(decode_lpm, b"\x00\x00\x00\x00\x05abc").reason, "LPM_MESSAGE_TRUNCATED")
        self.assertEqual(refusal(decode_lpm, b"").reason, "LPM_PREFIX_SHORT")

    def test_reserved_and_compressed_flags_refuse(self):
        self.assertEqual(refusal(encode_lpm, b"", compressed=2).reason, "LPM_FLAG_RESERVED")
        self.assertEqual(refusal(decode_lpm, b"\x02\x00\x00\x00\x00").reason, "LPM_FLAG_RESERVED")
        self.assertEqual(refusal(decode_lpm, b"\x01\x00\x00\x00\x00").reason,
                         "LPM_COMPRESSION_UNSUPPORTED")

    def test_type_refusals(self):
        self.assertEqual(refusal(encode_lpm, "\x08\x01").reason, "BUFFER_TYPE")
        self.assertEqual(refusal(decode_lpm, bytearray(b"\x00\x00\x00\x00\x00")).reason, "BUFFER_TYPE")


class TrailerStatusTests(unittest.TestCase):
    """The trailer status as bytes: a literal header block naming grpc-status and grpc-message."""

    def test_status_zero_block_is_pinned(self):
        block = encode_trailer_block(0)
        self.assertEqual(block, b"\x00\x0bgrpc-status\x01" + b"0")
        self.assertEqual(decode_header_block(block), [("grpc-status", "0")])

    def test_status_with_message_block_is_pinned(self):
        block = encode_trailer_block(4, "deadline")
        self.assertEqual(block, b"\x00\x0bgrpc-status\x014\x00\x0cgrpc-message\x08deadline")
        self.assertEqual(decode_header_block(block), [("grpc-status", "4"), ("grpc-message", "deadline")])

    def test_frame_carries_end_stream_and_end_headers(self):
        raw = encode_trailers(13, 5, "boom")
        header = decode_frame_header(raw)
        self.assertEqual(header["type"], FRAME_HEADERS)
        self.assertTrue(header["end_stream"] and header["end_headers"])
        self.assertEqual(header["stream_id"], 5)
        decoded = decode_trailers(raw)
        self.assertEqual(decoded["grpc_status"], 13)
        self.assertEqual(decoded["status_name"], "INTERNAL")
        self.assertEqual(decoded["message"], "boom")
        self.assertEqual(decoded["trailer_status"], "13 INTERNAL")

    def test_every_declared_status_name_round_trips(self):
        for code, name in sorted(TRAILER_STATUS.items()):
            with self.subTest(code=code):
                self.assertEqual(status_name(code), name)
                self.assertEqual(decode_trailers(encode_trailers(code, 1))["status_name"], name)

    def test_status_law_refusals(self):
        self.assertEqual(refusal(status_name, 17).reason, "STATUS_UNKNOWN")
        self.assertEqual(refusal(encode_trailer_block, -1).reason, "STATUS_UNKNOWN")
        self.assertEqual(refusal(encode_trailer_block, 0, "deadline exceeded\n"), "MESSAGE_NOT_PRINTABLE")
        self.assertEqual(refusal(encode_trailer_block, 0, "ünicode"), "MESSAGE_NOT_ASCII")
        self.assertEqual(refusal(encode_trailers, 0, 0).reason, "STREAM_ID_ZERO")
        forged = b"\x00\x0bgrpc-status\x03999"
        self.assertEqual(refusal(decode_trailers,
                                encode_frame(forged, FRAME_HEADERS, stream_id=1,
                                             flags=0x5)).reason, "STATUS_UNKNOWN")

    def test_a_trailer_must_look_like_a_trailer(self):
        self.assertEqual(refusal(decode_trailers, encode_data_frame(b"\x00", 1)).reason,
                         "TRAILER_FRAME_TYPE")
        self.assertEqual(refusal(decode_trailers,
                                 encode_frame(b"\x00\x0bgrpc-status\x01\x30", FRAME_HEADERS,
                                              stream_id=1, flags=0x4)).reason,
                         "TRAILER_MISSING_END_STREAM")
        self.assertEqual(refusal(decode_trailers,
                                 encode_frame(b"\x00\x0bgrpc-st", FRAME_HEADERS, stream_id=1,
                                              flags=0x5)).reason, "HPACK_BLOCK_TRUNCATED")

    def test_huffman_and_dynamic_table_forms_refuse_by_name(self):
        # 0x80 in the string-length prefix is the Huffman flag; the codec never emits it and must not
        # pretend to read it.
        huffman = b"\x00\x8bgrpc-status\x010"
        self.assertEqual(refusal(decode_header_block, huffman).reason, "HPACK_HUFFMAN_UNSUPPORTED")
        self.assertEqual(refusal(decode_header_block, b"\x44\x01a").reason, "HPACK_DYNAMIC_TABLE")
        self.assertEqual(refusal(decode_header_block, b"\x08\x00\x01a\x01b").reason, "HPACK_INDEX_UNKNOWN")
        self.assertEqual(refusal(decode_header_block, b"\x18\x01a\x01b").reason, "HPACK_FORM_UNSUPPORTED")

    def test_static_table_indices_round_trip(self):
        block = encode_header_pairs([(":method", "POST"), (":scheme", "https")])
        self.assertEqual(block, bytes([0x83, 0x87]))
        self.assertEqual(decode_header_block(block), [(":method", "POST"), (":scheme", "https")])
        self.assertEqual(refusal(decode_header_block, b"\x80\x3f").reason, "HPACK_INDEX_UNKNOWN")

    def test_string_literal_prefix_law(self):
        self.assertEqual(encode_string_literal("/"), b"\x01/")
        # 200 will not fit the 7-bit prefix: the first octet is the 0x7f escape, 200-127 follows.
        self.assertEqual(encode_string_literal("x" * 200)[:2], b"\x7f\x49")
        self.assertEqual(refusal(encode_string_literal, "ü").reason, "MESSAGE_NOT_ASCII")


class StreamBoundaryTests(unittest.TestCase):
    """The load-bearing class: a stream re-split at every byte offset must decode identically."""

    VALUES = (137, UINT16_MAX)

    def build(self, framing):
        """Two speed samples as octets, in the framing the named shape asks for."""
        envelopes = [encode_lpm(encode_speed_message(v)) for v in self.VALUES]
        if framing == "one-frame":
            return encode_data_frame(envelopes[0] + envelopes[1], 3)
        if framing == "two-frames":
            return encode_data_frame(envelopes[0], 3) + encode_data_frame(envelopes[1], 3)
        # "split-envelope": cut the second envelope's 5-octet header across two DATA frames.
        cut = 2
        return (encode_data_frame(envelopes[0] + envelopes[1][:cut], 3)
                + encode_data_frame(envelopes[1][cut:], 3))

    def assert_recovers_both(self, stream, feed_sizes):
        parser = StreamParser(expect_stream=3)
        offset = 0
        for size in feed_sizes:
            parser.feed(stream[offset:offset + size])
            offset += size
        self.assertEqual(offset, len(stream))
        report = parser.close()
        self.assertEqual(report["residue"], 0)
        got = [entry["speed"]["value"] for entry in parser.messages if entry["kind"] == "message"]
        self.assertEqual(got, list(self.VALUES))
        return parser

    def test_every_byte_offset_recovers_both_messages(self):
        for framing in ("one-frame", "two-frames", "split-envelope"):
            stream = self.build(framing)
            with self.subTest(framing=framing):
                for cut in range(len(stream) + 1):
                    parser = StreamParser()
                    parser.feed(stream[:cut])
                    parser.feed(stream[cut:])
                    parser.close()
                    got = [e["speed"]["value"] for e in parser.messages if e["kind"] == "message"]
                    self.assertEqual(got, list(self.VALUES), f"{framing} split at offset {cut}")

    def test_one_octet_at_a_time_recovers_both_messages(self):
        for framing in ("one-frame", "two-frames", "split-envelope"):
            with self.subTest(framing=framing):
                self.assert_recovers_both(self.build(framing), [1] * len(self.build(framing)))

    def test_every_frame_offset_recovers_both_messages(self):
        stream = self.build("two-frames")
        offsets = [0]
        while True:
            span = frame_span(b"".join([stream[offsets[-1]:]]))
            if span < 0:
                break
            offsets.append(offsets[-1] + span)
            if offsets[-1] >= len(stream):
                break
        self.assertGreater(len(offsets), 2)
        for cut in offsets:
            with self.subTest(cut=cut):
                parser = StreamParser()
                parser.feed(stream[:cut])
                parser.feed(stream[cut:])
                parser.close()
                self.assertEqual([e["speed"]["value"] for e in parser.messages
                                  if e["kind"] == "message"], list(self.VALUES))

    def test_a_truncated_envelope_refuses_on_close(self):
        stream = self.build("one-frame")
        for cut in range(1, len(stream)):
            parser = StreamParser()
            parser.feed(stream[:cut])
            caught = None
            try:
                parser.close()
            except GrpcWireRefusal as error:
                caught = error
            if cut < len(stream):
                self.assertIsNotNone(caught, f"a {cut}-octet prefix must not read as a whole stream")
                self.assertIn(caught.reason, ("FRAME_TRUNCATED", "LPM_MESSAGE_TRUNCATED"))

    def test_message_never_reported_before_its_length_is_present(self):
        envelope = encode_lpm(encode_speed_message(4095))
        stream = encode_data_frame(envelope, 1)
        parser = StreamParser()
        for used in range(1, len(stream) + 1):
            parser.feed(stream[used - 1:used])
            if used < len(stream):
                self.assertEqual([m for m in parser.messages if m["kind"] == "message"], [],
                                 f"reported a message after {used} of {len(stream)} octets")
        parser.close()
        self.assertEqual(parser.messages[0]["speed"]["value"], 4095)

    def test_interleaved_stream_ids_are_not_glued_together(self):
        stream = encode_data_frame(encode_lpm(encode_speed_message(7)), 1)
        caught = refusal(StreamParser(expect_stream=3).feed, stream)
        self.assertEqual(caught.reason, "STREAM_ID_MISMATCH")

    def test_trailing_frame_of_unknown_type_refuses_mid_stream(self):
        stream = encode_data_frame(encode_lpm(encode_speed_message(9)), 1) + encode_frame(b"", 0x9,
                                                                                         stream_id=1)
        self.assertEqual(refusal(StreamParser().feed, stream).reason, "FRAME_TYPE_UNKNOWN")

    def test_reset_frame_reports_a_reset_not_a_message(self):
        stream = encode_frame(b"\x00\x00\x00\x02", 0x3, stream_id=1)
        parser = StreamParser()
        parser.feed(stream)
        parser.close()
        self.assertEqual(parser.messages[0]["kind"], "reset")
        self.assertEqual(parser.messages[0]["error_code"], 2)
        self.assertEqual(refusal(parser.feed, bytearray(b"\x00")).reason, "BUFFER_TYPE")


class RequestHeaderTests(unittest.TestCase):
    def test_path_comes_from_the_tuple_and_method_is_post(self):
        raw = request_frames("/vehicle/speed", stream_id=1, deadline_ms=250)
        frame = decode_frame(raw)
        self.assertTrue(frame["end_headers"])
        self.assertFalse(frame["end_stream"])
        pairs = decode_header_block(frame["payload"])
        self.assertEqual(pairs[:3], [(":method", "POST"), (":path", "/vehicle/speed"),
                                     (":scheme", "http")])
        self.assertEqual(pairs[3], ("grpc-timeout", "250m"))

    def test_timeout_bound(self):
        self.assertEqual(refusal(request_frames, "/x", deadline_ms=0).reason, "TIMEOUT_WIDE")
        self.assertEqual(refusal(request_frames, "/x", deadline_ms=10 ** 8).reason, "TIMEOUT_WIDE")


class RegisterResolutionTests(unittest.TestCase):
    """The seam read: every semantic field of the binding is the register's, not this file's."""

    def setUp(self):
        previous = binding_seam.ledger_authority()
        binding_seam.bind_ledger_authority(ledger_module)
        self.addCleanup(binding_seam.bind_ledger_authority, previous)

    def authority_shim(self, **over):
        full = ledger_module.catalogue_rows()
        table = {key: dict(row) for key, row in full.items()}
        mutate = over.pop("mutate", None)
        if mutate is not None:
            mutate(table)
        return SimpleNamespace(**{"catalogue_rows": lambda: table,
                                  "bundle_mapping_rows": ledger_module.bundle_mapping_rows,
                                  "load_ledger": over.pop("load_ledger", ledger_module.load_ledger),
                                  "require_admitted": ledger_module.require_admitted,
                                  "assert_no_mandatory_loss": ledger_module.assert_no_mandatory_loss,
                                  "conversion_factor": over.pop("conversion_factor",
                                                                ledger_module.conversion_factor),
                                  "InteropRefusal": ledger_module.InteropRefusal,
                                  "CATALOGUE": ledger_module.CATALOGUE,
                                  "LEDGER_RELPATH": ledger_module.LEDGER_RELPATH}, **over)

    def test_the_registered_tuple_resolves_to_the_register_row(self):
        binding = resolve_grpc_row(*REGISTERED_TUPLE)
        authority = catalogue_rows()[REGISTERED_TUPLE]
        self.assertEqual(binding["row_id"], ROW_ID)
        self.assertEqual(binding["row"], authority)
        for field in ("member", "datatype", "unit", "meaning", "selector"):
            self.assertEqual(binding["row"][field], authority[field])
        self.assertEqual(binding["path"], "/vehicle/speed")
        self.assertEqual(binding["datatype"], "uint16")
        self.assertEqual(binding["declared_loss"], list(authority["loss"]))
        self.assertEqual(binding["mandatory"], sorted(authority["mandatory"]))
        self.assertEqual(binding["family"], "gRPC")
        self.assertEqual(binding["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(binding["acceptance"], "NOT_RUN_ENCODED_IN_PROCESS_NO_RPC_EXECUTED")
        self.assertEqual(binding["authority"]["acceptance"], binding_seam.NOT_RUN)
        self.assertEqual(binding["authority"]["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(binding["observed_on"], OBSERVED_ON)
        self.assertEqual(binding["unit_self_factor"], "1")

    def test_the_ledger_row_is_read_and_reported_verbatim(self):
        filed = [row for row in load_ledger()["rows"] if row["id"] == ROW_ID]
        self.assertEqual(len(filed), 1)
        binding = resolve_grpc_row(*REGISTERED_TUPLE)
        self.assertEqual(binding["ledger_row"]["id"], ROW_ID)
        self.assertEqual(binding["ledger_row"]["evidence_tier"], filed[0]["evidence_tier"])
        self.assertEqual(binding["ledger_row"]["binding_surface"], filed[0]["binding_surface"])
        self.assertIsNone(filed[0]["implementation"], "the row is unimplemented until this lane lands")

    def test_an_unregistered_tuple_refuses_and_names_the_register(self):
        for key in UNREGISTERED_TUPLES:
            with self.subTest(tuple=key):
                caught = refusal(resolve_grpc_row, *key)
                self.assertEqual(caught.reason, "EDITION6_TUPLE_UNREGISTERED")
                self.assertIn(repr(key), str(caught))

    def test_selector_and_direction_laws(self):
        self.assertEqual(refusal(resolve_grpc_row, "gRPC", "proto3", "vehicle/speed").reason,
                         "SELECTOR_NOT_AN_RPC_PATH")
        self.assertEqual(refusal(resolve_grpc_row, *REGISTERED_TUPLE, direction="in").reason,
                         "DIRECTION_UNSUPPORTED")

    def test_the_refusal_tracks_the_register_not_the_argument(self):
        # The register-deletion control: the same call that succeeds today refuses when the bound
        # authority hands over a register copy with this lane's row removed, and keeps working for a
        # different tuple on the same code path.
        def drop(table):
            table.pop(REGISTERED_TUPLE, None)

        binding_seam.bind_ledger_authority(self.authority_shim(mutate=drop))
        self.assertNotIn(REGISTERED_TUPLE, binding_seam.catalogue_rows())
        self.assertEqual(refusal(edition6_grpc_exchange, 137).reason, "EDITION6_TUPLE_UNREGISTERED")
        self.assertEqual(refusal(resolve_grpc_row, *REGISTERED_TUPLE).reason,
                         "EDITION6_TUPLE_UNREGISTERED")
        self.assertEqual(binding_seam.catalogue_row_for("AMQP", "1.0", "vehicle/speed")["member"], "event")

    def test_the_family_laws_read_the_register_too(self):
        def bend_datatype(table):
            table[REGISTERED_TUPLE]["datatype"] = "float"

        binding_seam.bind_ledger_authority(self.authority_shim(mutate=bend_datatype))
        self.assertEqual(refusal(resolve_grpc_row, *REGISTERED_TUPLE).reason, "DATATYPE_UNSUPPORTED")

        def bend_member(table):
            table[REGISTERED_TUPLE]["member"] = "queue"

        binding_seam.bind_ledger_authority(self.authority_shim(mutate=bend_member))
        self.assertEqual(refusal(resolve_grpc_row, *REGISTERED_TUPLE).reason, "MEMBER_UNSUPPORTED")

    def test_a_ledger_copy_that_drifts_from_the_register_refuses(self):
        def drifted_record():
            record = json.loads(json.dumps(ledger_module.load_ledger()))
            for row in record["rows"]:
                if row["id"] == ROW_ID:
                    row["unit"] = "km/h"
            return record

        binding_seam.bind_ledger_authority(self.authority_shim(load_ledger=drifted_record))
        self.assertEqual(refusal(resolve_grpc_row, *REGISTERED_TUPLE).reason,
                         "ROW_DISAGREES_WITH_REGISTER")

    def test_the_admission_half_agrees_with_the_register(self):
        """Every wave E tuple's verdict is the register's, read at call time rather than remembered here.

        Added 2026-12-30 (interoperability wave E integration) because the row this module earns moves
        admission: the binding must carry the register's answer, and a constant asserting either state
        would go stale the next time the ledger moves. Same law as the CAN and DDS suites.
        """
        rows = [row for row in ledger_module.load_ledger()["rows"]
                if (row["target"], row["edition"], row["selector"]) == REGISTERED_TUPLE]
        self.assertTrue(rows, f"no ledger row carries {REGISTERED_TUPLE}")
        best = max(rows, key=lambda row: ledger_module.tier_rank(row["evidence_tier"]))
        admits = ledger_module.tier_rank(best["evidence_tier"]) >= \
            ledger_module.tier_rank("METADATA_PROJECTION")
        admission = resolve_grpc_row(*REGISTERED_TUPLE)["admission"]
        self.assertEqual(admission["admitted"], admits)
        self.assertEqual(admission["native_protocol_support"], "NOT_CONFERRED")
        if admits:
            self.assertIsNone(admission["reason"])
            self.assertEqual(admission["row_id"], best["id"])
            self.assertEqual(admission["evidence_tier"], best["evidence_tier"])
        else:
            self.assertEqual(admission["reason"], "INTEROP_UNSUPPORTED")

    def test_an_unbound_seam_refuses_before_it_reads_anything(self):
        binding_seam.unbind_ledger_authority()
        self.assertEqual(refusal(edition6_grpc_exchange, 137).reason, "LEDGER_SEAM_UNBOUND")
        self.assertEqual(refusal(resolve_grpc_row, *REGISTERED_TUPLE).reason, "LEDGER_SEAM_UNBOUND")


class ExchangeTests(unittest.TestCase):
    """The cited entrypoint: the registered tuple as octets, read back, with its scope stated."""

    def setUp(self):
        previous = binding_seam.ledger_authority()
        binding_seam.bind_ledger_authority(ledger_module)
        self.addCleanup(binding_seam.bind_ledger_authority, previous)

    def test_the_symbol_the_ledger_will_cite_is_a_module_attribute(self):
        self.assertIs(edition6_grpc_exchange, wire_module.edition6_grpc_exchange)

    def test_exchange_round_trips_the_registered_sample(self):
        record = edition6_grpc_exchange(137)
        self.assertEqual(record["row_id"], ROW_ID)
        self.assertEqual(record["tuple"], list(REGISTERED_TUPLE))
        self.assertEqual(record["value"], 137)
        self.assertEqual(record["message"], b"\x08\x89\x01")
        self.assertEqual(record["envelope"], b"\x00\x00\x00\x00\x03\x08\x89\x01")
        self.assertEqual(record["data_frame"][:FRAME_HEADER_SIZE],
                         encode_frame_header(LPM_HEADER_SIZE + 3, FRAME_DATA, 0, 1))
        self.assertEqual(record["stream"], record["headers_frame"] + record["data_frame"]
                         + record["trailer_frame"])
        self.assertEqual(record["byte_count"], len(record["stream"]))
        self.assertTrue(record["round_trip"])
        self.assertEqual(record["readback"]["value"], 137)
        self.assertEqual(record["readback"]["path"], "/vehicle/speed")
        self.assertEqual(record["readback"]["method"], "POST")
        self.assertEqual(record["readback"]["trailers"]["status_name"], "OK")
        self.assertEqual(record["unit"], "1")
        self.assertEqual(record["datatype"], "uint16")

    def test_default_value_travels_as_absence(self):
        record = edition6_grpc_exchange(0)
        self.assertEqual(record["message"], b"")
        self.assertEqual(record["envelope"], b"\x00\x00\x00\x00\x00")
        self.assertEqual(record["readback"]["value"], 0)
        self.assertTrue(record["readback"]["default_elided"])

    def test_boundary_values_all_round_trip(self):
        for value in (0, 1, 127, 128, 16383, 16384, 32767, UINT16_MAX):
            with self.subTest(value=value):
                record = edition6_grpc_exchange(value, stream_id=7)
                self.assertEqual(record["readback"]["value"], value)
                self.assertEqual(record["stream_id"], 7)

    def test_obligations_come_from_the_row(self):
        authority = catalogue_rows()[REGISTERED_TUPLE]
        record = edition6_grpc_exchange(10)
        self.assertEqual(record["declared_loss"], list(authority["loss"]))
        self.assertEqual(record["mandatory"], sorted(authority["mandatory"]))
        self.assertEqual(record["loss_applied"], ["deadline"], "no timeout header means the deadline is lost")
        self.assertEqual(record["preserved"]["meaning"], authority["meaning"])
        carried = edition6_grpc_exchange(10, deadline_ms=500)
        self.assertEqual(carried["loss_applied"], [])
        self.assertIn(b"grpc-timeout", carried["headers_frame"])

    def test_the_exchange_states_its_scope_in_fail_closed_tokens(self):
        execution = edition6_grpc_exchange(1)["execution"]
        self.assertEqual(execution["rpc_execution"], "NOT RUN")
        self.assertEqual(execution["delivery"], "NOT RUN")
        self.assertEqual(execution["http2_connection"], "NOT RUN")
        self.assertEqual(execution["target_behaviour"], "TARGET_BEHAVIOUR_NOT_ESTABLISHED_NO_INDEPENDENT_PARSER")
        self.assertEqual(execution["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(execution["observed_on"], "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET")
        self.assertEqual(execution["tier_ceiling"], "SYNTHETIC_EXCHANGE")
        self.assertEqual(execution["dependency_check"], "UPSTREAM_GRPC_PACKAGE_NOT_IMPORTED")
        self.assertEqual(OBSERVED_ON, execution["observed_on"])

    def test_range_refusal_survives_the_register_read(self):
        self.assertEqual(refusal(edition6_grpc_exchange, UINT16_MAX + 1).reason, "SPEED_RANGE")

    def test_decode_call_refuses_a_stream_with_no_trailer(self):
        stream = encode_data_frame(encode_lpm(encode_speed_message(5)), 1)
        self.assertEqual(refusal(decode_call, stream).reason, "CALL_TRAILER_COUNT")
        double = encode_call(5, path="/vehicle/speed")["stream"] + encode_call(6, path="/vehicle/speed")["stream"]
        self.assertEqual(refusal(decode_call, double).reason, "CALL_MESSAGE_COUNT")

    def test_encode_call_refuses_a_wider_value_than_the_row_declares(self):
        self.assertEqual(refusal(encode_call, 70000, path="/vehicle/speed").reason, "SPEED_RANGE")
        self.assertEqual(refusal(encode_call, 5, path="/x", status=99).reason, "STATUS_UNKNOWN")


class SocketPairExchangeTests(unittest.TestCase):
    """The only transport exercised: a family-less socketpair whose far end is ZARC's own parser."""

    def setUp(self):
        previous = binding_seam.ledger_authority()
        binding_seam.bind_ledger_authority(ledger_module)
        self.addCleanup(binding_seam.bind_ledger_authority, previous)

    def test_bytes_written_at_one_end_read_back_at_the_other(self):
        record = edition6_grpc_exchange(1234, stream_id=5)
        stream = record["stream"]
        near, far = socket.socketpair()          # the family-less form; no AF_INET, no loopback port
        self.addCleanup(near.close)
        self.addCleanup(far.close)
        far.settimeout(10.0)
        near.sendall(stream)
        parser = StreamParser(expect_stream=5)
        received = 0
        while received < len(stream):
            chunk = far.recv(3)                  # three octets at a time: an arbitrary byte boundary
            self.assertTrue(chunk, "the far end read nothing")
            received += len(chunk)
            parser.feed(chunk)
        parser.close()
        messages = [entry for entry in parser.messages if entry["kind"] == "message"]
        self.assertEqual(messages[0]["speed"]["value"], 1234)
        trailers = [entry for entry in parser.messages if entry["kind"] == "trailers"]
        self.assertEqual(trailers[0]["trailers"]["status_name"], "OK")
        self.assertEqual(parser.frames[0]["type"], FRAME_HEADERS)
        self.assertEqual(record["byte_count"], len(stream))

    def test_the_peer_is_zarcs_own_parser_not_an_independent_implementation(self):
        record = edition6_grpc_exchange(1)
        self.assertEqual(record["execution"]["peer_identity"],
                         "ZARC_SCRIPTED_PEER_NOT_AN_INDEPENDENT_IMPLEMENTATION")
        self.assertEqual(record["readback"]["delivery"],
                         "SCRIPTED_IN_PROCESS_BYTE_EXCHANGE_NOT_A_DELIVERED_RPC")


class ContainmentTests(unittest.TestCase):
    """What the module must not do: the claims the row's scope limitation rests on."""

    def test_no_socket_substrate_and_no_grpc_distribution_are_used(self):
        imported = set()
        for node in ast.walk(ast.parse(MODULE_SOURCE)):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
        self.assertEqual(imported, {"__future__", "struct", "typing"}, f"unexpected imports: {imported}")
        for banned in ("socket.socket", "socketpair", "AF_INET", "SOCK_RAW", "grpc.", "import grpc"):
            self.assertNotIn(banned, MODULE_SOURCE.replace("``grpc``", ""))

    def test_the_seam_is_read_only_from_this_lane(self):
        source = Path(binding_seam.__file__).read_text(encoding="utf-8")
        self.assertNotIn("open(", source)
        self.assertNotIn("write_text", source)

    def test_the_module_is_within_the_size_band(self):
        self.assertLess(len(MODULE_SOURCE.splitlines()), 900)


if __name__ == "__main__":
    unittest.main()
