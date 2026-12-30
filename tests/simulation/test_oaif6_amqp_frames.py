# SPDX-License-Identifier: Apache-2.0
"""Byte-pinned tests for ZARC's own AMQP 0-9-1 framing layer and its Edition 6 leg.

Every expectation below is written from the 0-9-1 field-layout arithmetic, not read back
out of the encoder, so the codec is pinned rather than merely self-consistent. There is no
broker in scope: the far end of every socket here is ZARC's own state machine over
``socket.socketpair()``, which is why the tier stops at SYNTHETIC_EXCHANGE and why
``delivery`` stays a declared loss rather than becoming a claim.
"""
import hashlib
import socket
import unittest

from engineering.simulation import oaif6_binding_seam as binding_seam
from engineering.simulation.oaif6_amqp_frames import (
    DEFAULT_CHANNEL_MAX, DEFAULT_FRAME_MAX, FRAME_BODY, FRAME_END, FRAME_HEADER, FRAME_HEARTBEAT, FRAME_METHOD,
    FRAME_OVERHEAD, PROTOCOL_HEADER, TABLE_KEY_LIMIT, AmqpRefusal, FrameReader, chunk_body,
    decode_content_header, decode_field_table, decode_field_value, decode_frame, decode_method,
    encode_content_header, encode_field_table, encode_field_value, encode_frame, encode_message,
    encode_method, negotiate_protocol_header, protocol_header, publish_sequence, version_spelling,
)
from engineering.simulation.oaif6_amqp_session import (
    Link, NOT_RUN, Router, Session, bind_edition6_row, edition6_body, edition6_exchange, edition6_record,
    topic_matches,
)
from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, catalogue_rows, conversion_factor, load_ledger, require_admitted,
    schema_target_vocabulary,
)

# The Edition 6 binding reads the register through this seam. The seam reaches the ledger as a bound
# authority rather than a static ``simulation -> integration`` import, because the generated layering
# register documents eight such statements and a lane may not republish it. The authority handed over is
# the real ledger module, so every row, obligation set and unit law below is the register's own reading
# and not a table this file remembers.
binding_seam.bind_ledger_authority(ledger_module)

ROW_ID = "E6I-22-AMQP"
#: The ledger's own row for this target, read at test time so no tuple is restated here.
LEDGER_ROW = [entry for entry in load_ledger()["rows"] if entry.get("id") == ROW_ID]


def ledger_row():
    """The one catalogue row this lane is keyed to, or the test says the ledger moved."""
    assert len(LEDGER_ROW) == 1, f"ledger carries {len(LEDGER_ROW)} rows named {ROW_ID}"
    return LEDGER_ROW[0]


def admission_truth(key):
    """(rows, strongest row, admitted?) for a tuple, read from the committed register at call time.

    Rewritten 2026-12-30 (interoperability wave E integration). This file pinned "this tuple refuses
    today" as a constant; the orchestrator's row edits in interoperability waves D and E made that
    false without any capability changing, which is why nine consolidated legs went red on `pre-main`.
    Deriving the expectation keeps both directions observable -- a promotion and a silent demotion both
    surface here -- and names the winning row id and tier, which the constant could not speak about.
    """
    rows = [row for row in load_ledger()["rows"]
            if (row["target"], row["edition"], row["selector"]) == key]
    if not rows:
        return [], None, False
    best = max(rows, key=lambda row: ledger_module.tier_rank(row["evidence_tier"]))
    return rows, best, ledger_module.tier_rank(best["evidence_tier"]) >= \
        ledger_module.tier_rank("METADATA_PROJECTION")


def unadmitted_catalogue_tuples():
    """Every ledger tuple whose strongest row is still below the admission floor, sorted.

    Chosen from the rows rather than named here, so a refusal-text assertion cannot rot the way a
    hardcoded tuple did. If a future wave tiers everything this returns empty and the caller fails by
    name instead of passing vacuously.
    """
    floor = ledger_module.tier_rank("METADATA_PROJECTION")
    strongest: dict = {}
    for row in load_ledger()["rows"]:
        key = (row["target"], row["edition"], row["selector"])
        strongest[key] = max(ledger_module.tier_rank(row["evidence_tier"]), strongest.get(key, -1))
    return sorted(key for key, rank in strongest.items() if rank < floor)


def fake_row(**over):
    """A copy of the ledger row with one field bent, for the refusal paths only."""
    row = dict(ledger_row())
    row.update(over)
    return row


class ProtocolHeaderTests(unittest.TestCase):
    def test_header_is_the_eight_octet_zero_nine_one(self):
        self.assertEqual(PROTOCOL_HEADER, b"AMQP\x00\x00\x09\x01")
        self.assertEqual(len(PROTOCOL_HEADER), 8)
        self.assertEqual(protocol_header(), PROTOCOL_HEADER)
        self.assertEqual(version_spelling(PROTOCOL_HEADER), "0.9.1")

    def test_accepted_header_reports_the_offered_version(self):
        report = negotiate_protocol_header(PROTOCOL_HEADER)
        self.assertEqual(report["offered"], "0.9.1")
        self.assertEqual(report["standard"], "0-9-1")
        self.assertTrue(report["accepted"])
        self.assertEqual(report["raw_hex"], "414d515000000901")
        self.assertEqual(report["peer_identity"], "ZARC_SCRIPTED_PEER_NOT_AN_INDEPENDENT_IMPLEMENTATION")

    def test_foreign_versions_refuse_naming_both_sides(self):
        for raw, offered in ((b"AMQP\x00\x00\x09\x00", "0.9.0"), (b"AMQP\x00\x01\x01\x00", "1.1.0"),
                             (b"AMQP\x00\x00\x09\x02", "0.9.2")):
            with self.subTest(raw=raw):
                with self.assertRaises(AmqpRefusal) as caught:
                    negotiate_protocol_header(raw)
                self.assertEqual(caught.exception.reason, "VERSION_REFUSED")
                self.assertIn(offered, str(caught.exception))
                self.assertIn("0.9.1", str(caught.exception))

    def test_malformed_headers_refuse(self):
        cases = ((b"AMQ", "HEADER_SHORT"), (b"AMQP\x00\x00", "HEADER_SHORT"),
                 (b"HTTP\x00\x00\x09\x01", "HEADER_PREFIX"), (b"AMQP\x07\x00\x09\x01",
                                                              "PROTOCOL_ID_UNSUPPORTED"),
                 ("AMQP\x00\x00\x09\x01", "HEADER_TYPE"), (bytearray(PROTOCOL_HEADER), "HEADER_TYPE"))
        for raw, reason in cases:
            with self.subTest(raw=raw):
                with self.assertRaises(AmqpRefusal) as caught:
                    negotiate_protocol_header(raw)
                self.assertEqual(caught.exception.reason, reason)

    def test_a_claimed_version_is_still_only_three_octets(self):
        with self.assertRaises(AmqpRefusal) as caught:
            protocol_header((0, 9))
        self.assertEqual(caught.exception.reason, "VERSION_MALFORMED")
        self.assertEqual(protocol_header((1, 0, 0))[:4], b"AMQP")


class FrameEnvelopeTests(unittest.TestCase):
    def test_tune_frame_bytes_are_hand_computed(self):
        raw = encode_method("connection.tune", {"channel-max": 2047, "frame-max": 131072,
                                               "heartbeat": 0}, channel=0)
        payload = bytes.fromhex("000a001e07ff000200000000")
        self.assertEqual(len(payload), 12)
        self.assertEqual(raw, b"\x01\x00\x00" + (12).to_bytes(4, "big") + payload + b"\xce")
        self.assertEqual(len(raw), 7 + 12 + 1)

    def test_heartbeat_frame_is_all_zero_with_empty_payload(self):
        raw = encode_frame(FRAME_HEARTBEAT, 0, b"")
        self.assertEqual(raw, b"\x08\x00\x00\x00\x00\x00\x00\xce")
        self.assertEqual(len(raw), FRAME_OVERHEAD)

    def test_decoded_heartbeat_must_be_all_zero_like_the_encoder_builds_it(self):
        def heartbeat(channel, size, payload=b""):
            return (bytes([FRAME_HEARTBEAT]) + channel.to_bytes(2, "big") + size.to_bytes(4, "big")
                    + payload + bytes([FRAME_END]))

        self.assertEqual(decode_frame(heartbeat(0, 0))[0]["size"], 0)
        self.assertEqual(len(heartbeat(0, 0)), FRAME_OVERHEAD)
        for case in (heartbeat(1, 0), heartbeat(0, 4, b"\xde\xad\xbe\xef")):
            with self.subTest(frame=case.hex()):
                with self.assertRaises(AmqpRefusal) as caught:
                    decode_frame(case)
                self.assertEqual(caught.exception.reason, "HEARTBEAT_MALFORMED")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(FRAME_HEARTBEAT, 1, b"")
        self.assertEqual(caught.exception.reason, "HEARTBEAT_MALFORMED")

    def test_publish_method_frame_bits_are_packed_least_significant_first(self):
        raw = encode_method("basic.publish", {"reserved-1": 0, "exchange": "",
                                             "routing-key": "a.b", "mandatory": True,
                                             "immediate": False}, channel=1)
        payload = bytes.fromhex("003c0028") + b"\x00\x00\x00\x03a.b\x01"
        self.assertEqual(raw, b"\x01\x00\x01" + (12).to_bytes(4, "big") + payload + b"\xce")

    def test_encode_refuses_oversized_and_undocumented_shapes(self):
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(FRAME_BODY, 1, b"x" * 64, frame_max=FRAME_OVERHEAD + 63)
        self.assertEqual(caught.exception.reason, "FRAME_TOO_LARGE")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(7, 1, b"x")
        self.assertEqual(caught.exception.reason, "FRAME_TYPE_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(FRAME_METHOD, 65536, b"\x00\x00\x00\x00")
        self.assertEqual(caught.exception.reason, "CHANNEL_OUT_OF_DOMAIN")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(FRAME_METHOD, 1, b"\x00\x01")
        self.assertEqual(caught.exception.reason, "FRAME_TOO_SMALL")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(FRAME_BODY, 1, b"")
        self.assertEqual(caught.exception.reason, "FRAME_TOO_SMALL")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(FRAME_HEARTBEAT, 3, b"")
        self.assertEqual(caught.exception.reason, "HEARTBEAT_MALFORMED")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_frame(FRAME_BODY, 1, "text")
        self.assertEqual(caught.exception.reason, "PAYLOAD_TYPE")

    def test_decode_refuses_wrong_end_byte_and_truncation(self):
        good = encode_frame(FRAME_BODY, 2, b"abc")
        frame, used = decode_frame(good)
        self.assertEqual((frame["type"], frame["channel"], frame["size"], frame["type_name"], used),
                         (FRAME_BODY, 2, 3, "BODY", len(good)))
        self.assertEqual(frame["payload"], b"abc")
        self.assertEqual(frame["raw"], good)
        corrupted = bytearray(good)
        corrupted[-1] = 0xCF
        with self.assertRaises(AmqpRefusal) as caught:
            decode_frame(bytes(corrupted))
        self.assertEqual(caught.exception.reason, "FRAME_END_INVALID")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_frame(good[:-1])
        self.assertEqual(caught.exception.reason, "FIELD_LENGTH_EXCEEDS_BUFFER")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_frame(good, frame_max=FRAME_OVERHEAD + 2)
        self.assertEqual(caught.exception.reason, "FRAME_TOO_LARGE")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_frame(encode_frame(FRAME_BODY, 9000, b"a"), channel_max=2047)
        self.assertEqual(caught.exception.reason, "CHANNEL_OUT_OF_DOMAIN")
        unknown_type = b"\x07\x00\x01" + (1).to_bytes(4, "big") + b"a" + bytes([FRAME_END])
        with self.assertRaises(AmqpRefusal) as caught:
            decode_frame(unknown_type, where="probe")
        self.assertEqual(caught.exception.reason, "FRAME_TYPE_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_frame(encode_frame(FRAME_METHOD, 0, b"\x00\x01"), where="probe")
        self.assertEqual(caught.exception.reason, "FRAME_TOO_SMALL")


class StreamingReaderTests(unittest.TestCase):
    def test_frame_split_across_small_reads_reassembles(self):
        payload = bytes.fromhex("003c002800000003612e6201")
        raw = encode_frame(FRAME_METHOD, 1, payload)
        first, second = socket.socketpair()
        self.addCleanup(first.close)
        self.addCleanup(second.close)
        reader = FrameReader(second.recv, chunk=1)
        for index in range(0, len(raw), 3):
            first.sendall(raw[index:index + 3])
        frame = reader.read_frame()
        self.assertEqual(frame["payload"], payload)
        self.assertEqual(frame["type_name"], "METHOD")
        self.assertEqual(reader.frames_read, 1)

    def test_many_frames_across_one_socket_stream(self):
        frames = [encode_frame(FRAME_BODY, 1, bytes([index]) * (index + 1)) for index in range(6)]
        first, second = socket.socketpair()
        self.addCleanup(first.close)
        self.addCleanup(second.close)
        first.sendall(b"".join(frames))
        first.shutdown(socket.SHUT_WR)
        reader = FrameReader(second.recv, chunk=7)
        collected = []
        while True:
            try:
                collected.append(reader.read_frame())
            except AmqpRefusal as error:
                self.assertEqual(error.reason, "TRANSPORT_CLOSED")
                break
        self.assertEqual([frame["size"] for frame in collected], [index + 1 for index in range(6)])
        self.assertEqual(collected[-1]["payload"], b"\x05" * 6)
        self.assertEqual(reader.frames_read, 6)

    def test_stream_that_ends_mid_frame_is_not_reported_as_a_frame(self):
        first, second = socket.socketpair()
        self.addCleanup(first.close)
        self.addCleanup(second.close)
        first.sendall(encode_frame(FRAME_BODY, 1, b"abcdef")[:9])
        first.shutdown(socket.SHUT_WR)
        with self.assertRaises(AmqpRefusal) as caught:
            FrameReader(second.recv).read_frame()
        self.assertEqual(caught.exception.reason, "TRANSPORT_CLOSED")

    def test_one_read_splits_the_envelope_and_another_carries_two_frames(self):
        method = encode_frame(FRAME_METHOD, 1, bytes.fromhex("003c002800000003612e6201"))
        bodies = (encode_frame(FRAME_BODY, 1, b"pqrs"), encode_frame(FRAME_BODY, 1, b"tuvwx"))
        self.assertEqual(len(method), 7 + 12 + 1)
        stream = iter([method[:4], method[4:] + bodies[0] + bodies[1], b""])
        reader = FrameReader(lambda size: next(stream), chunk=64)
        self.assertEqual(reader.read_frame()["type_name"], "METHOD")
        self.assertEqual(reader.read_frame()["payload"], b"pqrs")
        self.assertEqual(reader.read_frame()["payload"], b"tuvwx")
        self.assertEqual(reader.frames_read, 3)
        with self.assertRaises(AmqpRefusal) as caught:
            reader.read_frame()
        self.assertEqual(caught.exception.reason, "TRANSPORT_CLOSED")

    def test_reader_refuses_a_frame_over_the_negotiated_ceiling(self):
        oversized = encode_frame(FRAME_BODY, 1, b"z" * 5000)
        supply = iter([oversized])
        reader = FrameReader(lambda count: next(supply, b""), frame_max=4096)
        with self.assertRaises(AmqpRefusal) as caught:
            reader.read_frame()
        self.assertEqual(caught.exception.reason, "FRAME_TOO_LARGE")

    def test_reader_holds_the_ceiling_it_was_given(self):
        with self.assertRaises(AmqpRefusal) as caught:
            FrameReader(lambda count: b"", frame_max=FRAME_OVERHEAD + 8)
        self.assertEqual(caught.exception.reason, "FRAME_MAX_OUT_OF_DOMAIN")
        with self.assertRaises(AmqpRefusal) as caught:
            FrameReader(None)
        self.assertEqual(caught.exception.reason, "TRANSPORT_UNAVAILABLE")

    def test_feed_returns_only_complete_frames(self):
        raw = encode_frame(FRAME_HEADER, 1, b"\x00" * 14) + encode_frame(FRAME_BODY, 1, b"q")
        reader = FrameReader(lambda count: b"")
        self.assertEqual(len(reader.feed(raw[:-1])), 1)
        self.assertEqual(reader.feed(raw[len(raw) - 1:])[0]["payload"], b"q")
        self.assertEqual(reader.frames_read, 0)


class ReaderDomainTests(unittest.TestCase):
    """The construction-time and read-end laws of the streaming frame reader."""

    def test_reader_channel_ceiling_outside_the_negotiable_domain_refuses(self):
        # frames:376 CHANNEL_MAX_OUT_OF_DOMAIN, reached from the one public caller of
        # _check_bounds. A channel_max of 0 is 0-9-1's "unlimited" spelling, which ZARC does
        # not implement, and 65536 does not fit the u16 the negotiation carries.
        for channel_max in (0, 65536):
            with self.subTest(channel_max=channel_max):
                with self.assertRaises(AmqpRefusal) as caught:
                    FrameReader(lambda size: b"", channel_max=channel_max)
                self.assertEqual(caught.exception.reason, "CHANNEL_MAX_OUT_OF_DOMAIN")
                self.assertIn("channel_max", str(caught.exception))
        self.assertEqual(FrameReader(lambda size: b"", channel_max=65535).channel_max, 65535)
        with self.assertRaises(AmqpRefusal) as caught:
            Link(channel_max=0)
        self.assertEqual(caught.exception.reason, "CHANNEL_MAX_OUT_OF_DOMAIN")
        with self.assertRaises(AmqpRefusal) as caught:
            Session(channel_max=0)
        self.assertEqual(caught.exception.reason, "CHANNEL_MAX_OUT_OF_DOMAIN")

    def test_reader_read_chunk_outside_the_domain_refuses(self):
        # frames:467 CHUNK_OUT_OF_DOMAIN: the fill size bounds how much a single socket read
        # is asked for, so a zero or an over-large chunk is a construction-time refusal.
        for chunk in (0, (1 << 20) + 1):
            with self.subTest(chunk=chunk):
                with self.assertRaises(AmqpRefusal) as caught:
                    FrameReader(lambda size: b"", chunk=chunk)
                self.assertEqual(caught.exception.reason, "CHUNK_OUT_OF_DOMAIN")
                self.assertIn("read chunk", str(caught.exception))
        self.assertEqual(FrameReader(lambda size: b"", chunk=1 << 20).chunk, 1 << 20)

    def test_a_receive_end_handing_back_text_refuses_as_a_transport_type(self):
        # frames:480 TRANSPORT_TYPE: the reader's contract is bytes from the socket, and a
        # callable that returns str must not be quietly decoded as if it were a frame.
        with self.assertRaises(AmqpRefusal) as caught:
            FrameReader(lambda size: "not bytes").read_frame()
        self.assertEqual(caught.exception.reason, "TRANSPORT_TYPE")
        self.assertIn("expected bytes", str(caught.exception))


class FieldTableTests(unittest.TestCase):
    def test_sixteen_tags_have_hand_computed_bytes(self):
        cases = (("V", None, b"V"), ("t", True, b"t\x01"), ("t", False, b"t\x00"),
                 ("B", 255, b"B\xff"), ("b", -128, b"b\x80"), ("u", 513, b"u\x02\x01"),
                 ("U", -1, b"U\xff\xff"), ("I", -5, b"I\xff\xff\xff\xfb"),
                 ("i", 4294967295, b"i\xff\xff\xff\xff"), ("L", -2, b"L\xff\xff\xff\xff\xff\xff\xff\xfe"),
                 ("l", 2**63, b"l\x80\x00\x00\x00\x00\x00\x00\x00"), ("f", 1.0, b"f?\x80\x00\x00"),
                 ("d", 0.5, b"d?\xe0\x00\x00\x00\x00\x00\x00"), ("D", (2, 1234), b"D\x02\x00\x00\x04\xd2"),
                 ("s", "hi", b"s\x02hi"), ("S", "abc", b"S\x00\x00\x00\x03abc"),
                 ("x", b"\x01\x02", b"x\x00\x00\x00\x02\x01\x02"),
                 ("T", 0x0102030405060708, b"T\x01\x02\x03\x04\x05\x06\x07\x08"))
        for tag, value, expected in cases:
            with self.subTest(tag=tag):
                raw = encode_field_value(tag, value, "vector")
                self.assertEqual(raw, expected)
                decoded, used = decode_field_value(raw, 0, "vector")
                self.assertEqual(used, len(expected))
                self.assertEqual(decoded, (tag, value))

    def test_table_is_length_prefixed_with_short_string_keys(self):
        raw = encode_field_table({"a": ("B", 1), "bc": ("s", "x")})
        self.assertEqual(raw, b"\x00\x00\x00\x0a\x01aB\x01\x02bcs\x01x")
        decoded, used = decode_field_table(raw)
        self.assertEqual(used, len(raw))
        self.assertEqual(decoded, {"a": ("B", 1), "bc": ("s", "x")})

    def test_nested_table_and_array_round_trip(self):
        table = {"outer": ("F", {"inner": ("A", [("t", False), ("u", 7), ("V", None)])})}
        self.assertEqual(decode_field_table(encode_field_table(table))[0], table)

    def test_unknown_tag_refuses_on_both_sides(self):
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_value("q", 1, "vector")
        self.assertEqual(caught.exception.reason, "FIELD_TAG_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_field_value(b"Q\x00", 0, "vector")
        self.assertEqual(caught.exception.reason, "FIELD_TAG_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_field_value(b"", 0, "vector")
        self.assertEqual(caught.exception.reason, "FIELD_TRUNCATED")

    def test_length_running_past_the_buffer_refuses(self):
        for raw in (b"s\x05ab", b"S\x00\x00\x00\xffabc", b"x\x00\x00\x00\x09\x01",
                    b"F\x00\x00\x00\x10\x02ab", b"A\x00\x00\x00\x04t", b"I\xff"):
            with self.subTest(raw=raw):
                with self.assertRaises(AmqpRefusal) as caught:
                    decode_field_value(raw, 0, "vector")
                self.assertEqual(caught.exception.reason, "FIELD_LENGTH_EXCEEDS_BUFFER")

    def test_non_utf8_string_and_byte_array_survive_as_declared_shapes(self):
        self.assertEqual(decode_field_value(b"S\x00\x00\x00\x01\x7f", 0, "vector")[0], ("S", "\x7f"))
        self.assertEqual(decode_field_value(b"x\x00\x00\x00\x02\xff\xff", 0, "vector")[0],
                         ("x", b"\xff\xff"))

    def test_value_range_and_type_refuse(self):
        for tag, value in (("B", 256), ("B", -1), ("b", 128), ("u", 65536), ("U", 32768), ("I", 2**31),
                           ("i", -1), ("l", -1), ("T", -1), ("t", 1), ("V", 0), ("s", b"x"),
                           ("x", "text"), ("D", "3.5"), ("A", ()), ("F", [])):
            with self.subTest(tag=tag, value=value):
                with self.assertRaises(AmqpRefusal) as caught:
                    encode_field_value(tag, value, "vector")
                self.assertIn(caught.exception.reason, ("FIELD_VALUE_RANGE", "FIELD_VALUE_TYPE",
                                                        "ARG_TYPE"))

    def test_lossy_and_non_finite_floats_refuse(self):
        for tag, value in (("f", 1e39), ("f", float("inf")), ("d", float("inf")),
                           ("f", float("nan")), ("d", float("nan")), ("D", (300, 1)),
                           ("D", (1, 2**31))):
            with self.subTest(tag=tag, value=value):
                with self.assertRaises(AmqpRefusal) as caught:
                    encode_field_value(tag, value, "vector")
                self.assertIn(caught.exception.reason, ("FIELD_VALUE_RANGE", "FIELD_VALUE_LOSSY",
                                                        "FIELD_VALUE_NOT_FINITE"))
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_value("f", 1.0 + 2**-52, "vector")
        self.assertEqual(caught.exception.reason, "FIELD_VALUE_LOSSY")
        for raw in (b"f\x7f\x80\x00\x00", b"d\x7f\xf0\x00\x00\x00\x00\x00\x00"):
            with self.subTest(raw=raw):
                with self.assertRaises(AmqpRefusal) as caught:
                    decode_field_value(raw, 0, "vector")
                self.assertEqual(caught.exception.reason, "FIELD_VALUE_NOT_FINITE")

    def test_table_key_must_be_a_short_string(self):
        cases = ({"": ("B", 1)}, {("k" * 256): ("B", 1)}, {7: ("B", 1)}, {b"k": ("B", 1)})
        for bad in cases:
            with self.subTest(bad=repr(sorted(map(str, bad)))):
                with self.assertRaises(AmqpRefusal) as caught:
                    encode_field_table(bad)
                self.assertEqual(caught.exception.reason, "TABLE_KEY_INVALID")
        for raw in (b"\x00\x00\x00\x02\x00B", b"\x00\x00\x00\x04\x02abB\x01\x00"):
            with self.subTest(raw=raw):
                with self.assertRaises(AmqpRefusal) as caught:
                    decode_field_table(raw)
                self.assertIn(caught.exception.reason, ("TABLE_KEY_INVALID",
                                                        "FIELD_LENGTH_EXCEEDS_BUFFER"))

    def test_misformed_field_values_and_depth_refuse(self):
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_value("t", "yes", "vector")
        self.assertEqual(caught.exception.reason, "FIELD_VALUE_TYPE")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_table({"k": "not-a-pair"})
        self.assertEqual(caught.exception.reason, "FIELD_VALUE_TYPE")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_table("not-a-table")
        self.assertEqual(caught.exception.reason, "TABLE_TYPE")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_table({f"k{index}": ("B", 1) for index in range(10)}, depth=8)
        self.assertEqual(caught.exception.reason, "TABLE_TOO_DEEP")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_field_table(b"\x00\x00\x00\x01\x01")
        self.assertEqual(caught.exception.reason, "FIELD_LENGTH_EXCEEDS_BUFFER")

    def test_bad_bool_octet_and_duplicate_key_from_the_wire_refuse(self):
        with self.assertRaises(AmqpRefusal) as caught:
            decode_field_table(b"\x00\x00\x00\x04\x01at\x07")
        self.assertEqual(caught.exception.reason, "FIELD_BOOL_INVALID")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_field_table(b"\x00\x00\x00\x08\x01aB\x01\x01aB\x02")
        self.assertEqual(caught.exception.reason, "TABLE_KEY_DUPLICATE")


    def test_a_string_value_with_no_utf_8_encoding_refuses_on_the_way_out(self):
        # frames:74 ARG_NOT_UTF8 through encode_field_value: a lone surrogate is a perfectly
        # good Python str that has no UTF-8 octet sequence, so the encoder says so instead of
        # emitting a length octet for bytes it never produced.
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_value("S", "\ud800", "annotation")
        self.assertEqual(caught.exception.reason, "ARG_NOT_UTF8")
        self.assertIn("long-string", str(caught.exception))
        self.assertIn("annotation", str(caught.exception))

    def test_a_short_string_tag_refuses_past_the_one_octet_length_it_carries(self):
        # frames:222 SHORT_STRING_TOO_LONG: tag 's' states its length in one octet, so 255 is
        # the ceiling, and 255 itself still encodes -- the law is the bound, not the operand.
        with self.assertRaises(AmqpRefusal) as caught:
            encode_field_value("s", "x" * (TABLE_KEY_LIMIT + 1), "annotation")
        self.assertEqual(caught.exception.reason, "SHORT_STRING_TOO_LONG")
        self.assertIn(str(TABLE_KEY_LIMIT), str(caught.exception))
        self.assertIn("256 octets", str(caught.exception))
        self.assertEqual(len(encode_field_value("s", "x" * TABLE_KEY_LIMIT, "annotation")),
                         2 + TABLE_KEY_LIMIT)

    def test_a_string_field_that_is_not_valid_utf_8_on_the_wire_refuses(self):
        # frames:305 FIELD_NOT_UTF8: the mirror of the encoding law. A declared long string of
        # 0xFF 0xFE is not text, and ZARC does not hand back a replacement-character guess.
        with self.assertRaises(AmqpRefusal) as caught:
            decode_field_value(b"S\x00\x00\x00\x02\xff\xfe", 0, "annotation")
        self.assertEqual(caught.exception.reason, "FIELD_NOT_UTF8")
        self.assertIn("long-string", str(caught.exception))
        self.assertIn("annotation", str(caught.exception))


class MethodCodecTests(unittest.TestCase):
    def test_connection_methods_round_trip(self):
        cases = (("connection.start", {"version-major": 0, "version-minor": 9,
                                      "server-properties": {"product": ("S", "ZARC")},
                                      "mechanisms": "PLAIN AMQP", "locales": "en_US"}),
                 ("connection.start-ok", {"client-properties": {"version": ("s", "0-9-1")},
                                          "mechanism": "PLAIN", "response": "\x00a\x00b",
                                          "locale": "en_US"}),
                 ("connection.tune", {"channel-max": 2047, "frame-max": 131072, "heartbeat": 30}),
                 ("connection.tune-ok", {"channel-max": 40, "frame-max": 8192, "heartbeat": 0}),
                 ("connection.open", {"virtual-host": "/", "reserved-1": "", "reserved-2": False}),
                 ("connection.open-ok", {"reserved-1": ""}),
                 ("connection.close", {"reply-code": 320, "reply-text": "FORCE-CLOSE", "class-id": 10,
                                       "method-id": 50}),
                 ("connection.close-ok", {}))
        for name, args in cases:
            with self.subTest(name=name):
                payload = decode_frame(encode_method(name, args, channel=0))[0]["payload"]
                decoded = decode_method(payload)
                self.assertEqual(decoded["args"], args)
                self.assertEqual(decoded["name"], name)

    def test_channel_and_resource_methods_round_trip(self):
        cases = (("channel.open", {"reserved-1": ""}), ("channel.open-ok", {"reserved-1": ""}),
                 ("channel.close", {"reply-code": 200, "reply-text": "OK", "class-id": 0, "method-id": 0}),
                 ("channel.close-ok", {}), ("channel.close-ok", {}),
                 ("exchange.declare", {"reserved-1": 0, "exchange": "x", "type": "topic",
                                      "passive": True, "durable": False, "auto-delete": True,
                                      "internal": False, "no-wait": True, "arguments": {}}),
                 ("exchange.declare-ok", {}),
                 ("queue.declare", {"reserved-1": 0, "queue": "q", "passive": False, "durable": True,
                                    "exclusive": False, "auto-delete": True, "no-wait": False,
                                    "arguments": {"x-message-ttl": ("I", 60000)}}),
                 ("queue.declare-ok", {"message-count": 0, "consumer-count": 0}),
                 ("queue.bind", {"reserved-1": 0, "queue": "q", "exchange": "x",
                                 "routing-key": "a.#.b", "no-wait": False, "arguments": {}}),
                 ("basic.qos", {"prefetch-size": 0, "prefetch-count": 10, "global": True}),
                 ("basic.consume", {"reserved-1": 0, "queue": "q", "consumer-tag": "", "no-local": False,
                                    "no-ack": True, "exclusive": False, "no-wait": False,
                                    "arguments": {}}),
                 ("basic.publish", {"reserved-1": 0, "exchange": "e", "routing-key": "k",
                                    "mandatory": False, "immediate": True}),
                 ("basic.return", {"reply-code": 312, "reply-text": "NO_ROUTE", "exchange": "e",
                                   "routing-key": "k"}),
                 ("basic.deliver", {"consumer-tag": "c1", "delivery-tag": 2**40, "redelivered": True,
                                    "exchange": "e", "routing-key": "k"}),
                 ("basic.get", {"reserved-1": 0, "queue": "q", "no-ack": False}),
                 ("basic.get-ok", {"delivery-tag": 7, "redelivered": False, "exchange": "e",
                                   "routing-key": "k", "message-count": 3}),
                 ("basic.get-empty", {"cluster-info": ""}),
                 ("basic.ack", {"delivery-tag": 9, "multiple": True}),
                 ("basic.reject", {"delivery-tag": 9, "requeue": False}),
                 ("basic.nack", {"delivery-tag": 9, "multiple": False, "requeue": True}))
        for name, args in cases:
            with self.subTest(name=name):
                payload = decode_frame(encode_method(name, args))[0]["payload"]
                self.assertEqual(decode_method(payload)["args"], args)

    def test_bit_run_packs_into_one_octet_lsb_first(self):
        args = {"reserved-1": 0, "exchange": "x", "type": "direct", "passive": False, "durable": True,
                "auto-delete": False, "internal": True, "no-wait": False, "arguments": {}}
        payload = decode_frame(encode_method("exchange.declare", args))[0]["payload"]
        # 4 + 2 + 1 + 1 + 1 + 6 header and string fields, then the bit octet, then the empty table
        self.assertEqual(payload[:4], bytes.fromhex("0028000a"))
        self.assertEqual(payload[15], 0x0A)
        self.assertEqual(len(payload), 15 + 1 + 4)
        self.assertEqual(decode_method(payload)["args"], args)

    def test_unknown_class_method_and_arguments_refuse(self):
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("basic.teleport", {})
        self.assertEqual(caught.exception.reason, "METHOD_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_method(b"\x00\x09\x00\x0a")
        self.assertEqual(caught.exception.reason, "METHOD_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("basic.qos", {"prefetch-size": 0, "prefetch-count": 1})
        self.assertEqual(caught.exception.reason, "ARG_MISSING")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("basic.qos", {"prefetch-size": 0, "prefetch-count": 1, "global": False,
                                        "extra": True})
        self.assertEqual(caught.exception.reason, "ARG_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("basic.qos", {"prefetch-size": 2**32, "prefetch-count": 1, "global": False})
        self.assertEqual(caught.exception.reason, "ARG_OUT_OF_DOMAIN")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("basic.qos", {"prefetch-size": 0, "prefetch-count": 1, "global": "yes"})
        self.assertEqual(caught.exception.reason, "ARG_TYPE")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("basic.qos", ("prefetch-size", 0))
        self.assertEqual(caught.exception.reason, "ARG_TYPE")

    def test_truncated_and_trailing_method_payloads_refuse(self):
        raw = encode_method("basic.deliver", {"consumer-tag": "c", "delivery-tag": 1,
                                             "redelivered": False, "exchange": "e", "routing-key": "k"})
        payload = decode_frame(raw)[0]["payload"]
        with self.assertRaises(AmqpRefusal) as caught:
            decode_method(payload[:8])
        self.assertEqual(caught.exception.reason, "FIELD_LENGTH_EXCEEDS_BUFFER")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_method(payload + b"\x00")
        self.assertEqual(caught.exception.reason, "ARG_TRAILING")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_method(b"\x00\x01")
        self.assertEqual(caught.exception.reason, "FRAME_TOO_SMALL")


    def test_a_method_string_argument_with_no_utf_8_encoding_refuses(self):
        # frames:74 on the method path: connection.open/virtual-host is encoded by _utf8, and
        # the refusal names the argument, not just the offending character.
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("connection.open", {"virtual-host": "\ud800", "reserved-1": "",
                                              "reserved-2": False}, channel=0)
        self.assertEqual(caught.exception.reason, "ARG_NOT_UTF8")
        self.assertIn("virtual-host", str(caught.exception))

    def test_a_method_short_string_argument_refuses_past_255_octets(self):
        # frames:611 SHORT_STRING_TOO_LONG: the method-side short string carries the same
        # single length octet, so an over-long virtual host is unencodable, not merely ugly.
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("connection.open", {"virtual-host": "v" * 256, "reserved-1": "",
                                              "reserved-2": False}, channel=0)
        self.assertEqual(caught.exception.reason, "SHORT_STRING_TOO_LONG")
        self.assertIn("virtual-host", str(caught.exception))
        self.assertIn("256 octets", str(caught.exception))


class ContentFrameTests(unittest.TestCase):
    def test_empty_property_header_is_fourteen_octets(self):
        raw = encode_content_header(60, {}, 3, channel=1)
        self.assertEqual(raw[:7], b"\x02\x00\x01" + (14).to_bytes(4, "big"))
        self.assertEqual(raw[7:], bytes.fromhex("003c000000000000000000030000") + bytes([FRAME_END]))
        header = decode_content_header(decode_frame(raw)[0]["payload"])
        self.assertEqual(header["body-size"], 3)
        self.assertEqual(header["class_id"], 60)
        self.assertEqual(header["weight"], 0)
        self.assertEqual(header["flags"], 0)
        self.assertEqual(header["properties"], {})

    def test_property_flags_follow_the_presence_bit_law(self):
        properties = {"content-type": "application/json", "delivery-mode": 2, "priority": 5,
                      "headers": {"trace": ("s", "abc")}, "timestamp": 1767139200}
        raw = encode_content_header(60, properties, 7)
        header = decode_content_header(decode_frame(raw)[0]["payload"])
        self.assertEqual(header["flags"], 0x8000 | 0x1000 | 0x0800 | 0x2000 | 0x0040)
        self.assertEqual(header["properties"], properties)
        self.assertEqual(header["body-size"], 7)

    def test_body_frames_are_chunked_to_the_negotiated_ceiling(self):
        self.assertEqual(chunk_body(b"0123456789", FRAME_OVERHEAD + 4), [b"0123", b"4567", b"89"])
        self.assertEqual(chunk_body(b"", 8192), [])
        raws = encode_message(1, {}, b"0" * 9000, frame_max=4096)
        self.assertEqual(len(raws), 4)
        self.assertTrue(all(len(frame) <= 4096 for frame in raws))
        frames = [decode_frame(raw)[0] for raw in raws]
        self.assertEqual([frame["type"] for frame in frames], [2, 3, 3, 3])
        self.assertEqual([frame["size"] for frame in frames[1:]], [4088, 4088, 824])
        self.assertEqual(b"".join(frame["payload"] for frame in frames[1:]), b"0" * 9000)
        with self.assertRaises(AmqpRefusal) as caught:
            chunk_body(b"ab", FRAME_OVERHEAD)
        self.assertEqual(caught.exception.reason, "FRAME_MAX_TOO_SMALL")

    def test_publish_sequence_is_method_then_header_then_body(self):
        raws = publish_sequence(1, "e", "k", {"delivery-mode": 1}, b"xy", frame_max=8192)
        frames = [decode_frame(raw)[0] for raw in raws]
        self.assertEqual([frame["type"] for frame in frames], [1, 2, 3])
        self.assertEqual(decode_method(frames[0]["payload"])["name"], "basic.publish")
        self.assertEqual(decode_method(frames[0]["payload"])["args"]["exchange"], "e")
        self.assertEqual(decode_content_header(frames[1]["payload"])["properties"],
                         {"delivery-mode": 1})
        self.assertEqual(frames[2]["payload"], b"xy")

    def test_weight_and_class_and_trailing_refuse(self):
        good = decode_frame(encode_content_header(60, {}, 0))[0]["payload"]
        self.assertEqual(len(good), 14)
        with self.assertRaises(AmqpRefusal) as caught:
            encode_content_header(40, {}, 1)
        self.assertEqual(caught.exception.reason, "CLASS_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_content_header(b"\x00\x28" + good[2:])
        self.assertEqual(caught.exception.reason, "CLASS_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_content_header(b"\x00\x3c\x00\x01" + good[4:])
        self.assertEqual(caught.exception.reason, "WEIGHT_INVALID")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_content_header(good + b"\x00")
        self.assertEqual(caught.exception.reason, "PROPERTY_TRAILING")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_content_header(good[:6])
        self.assertEqual(caught.exception.reason, "FRAME_TOO_SMALL")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_content_header(60, {}, 0, channel=1, frame_max=FRAME_OVERHEAD + 6)
        self.assertEqual(caught.exception.reason, "FRAME_TOO_LARGE")

    def test_property_flag_promising_an_absent_field_refuses(self):
        promised = b"\x00\x3c\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\x80\x00"
        self.assertEqual(len(promised), 14)
        with self.assertRaises(AmqpRefusal) as caught:
            decode_content_header(promised)
        self.assertEqual(caught.exception.reason, "PROPERTY_ABSENT")
        with self.assertRaises(AmqpRefusal) as caught:
            decode_content_header(promised + b"\x02")
        self.assertEqual(caught.exception.reason, "FIELD_LENGTH_EXCEEDS_BUFFER")

    def test_unknown_property_name_and_body_size_refuse(self):
        with self.assertRaises(AmqpRefusal) as caught:
            encode_content_header(60, {"carrier-pigeon": 1}, 0)
        self.assertEqual(caught.exception.reason, "PROPERTY_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_content_header(60, {}, -1)
        self.assertEqual(caught.exception.reason, "BODY_SIZE_OUT_OF_DOMAIN")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_content_header(60, "not-a-dict", 0)
        self.assertEqual(caught.exception.reason, "ARG_TYPE")


class RoutingTests(unittest.TestCase):
    def test_topic_pattern_law(self):
        cases = (("*", "a", True), ("*", "a.b", False), ("*", "", False),
                 ("#.speed", "vehicle.a.speed", True), ("#.speed", "speed", True),
                 ("#.speed", "vehicle", False), ("vehicle.*", "vehicle.speed", True),
                 ("vehicle.*", "vehicle", False), ("vehicle.#", "vehicle", True),
                 ("a.#.b", "a.x.y.b", True), ("a.#.b", "a.b", True),
                 ("#", "", True), ("#", "a.b.c", True), ("a.*.c", "a.b.c", True),
                 ("a.*.c", "a.c", False), ("*.#", "a", True), ("speed.*", "vehicle.speed", False),
                 ("vehicle/speed", "vehicle/speed", True))
        for pattern, key, want in cases:
            with self.subTest(pattern=pattern, key=key):
                self.assertIs(topic_matches(pattern, key), want)

    def test_topic_pattern_shape_refuses(self):
        for pattern in ("a*b", "v.*hicle", "a..b", "#x", "a.", "x."):
            with self.subTest(pattern=pattern):
                with self.assertRaises(AmqpRefusal):
                    topic_matches(pattern, "a.b")
        with self.assertRaises(AmqpRefusal) as caught:
            topic_matches(".".join("w" * 8 for _ in range(65)), "a")
        self.assertEqual(caught.exception.reason, "TOPIC_TOO_LONG")
        with self.assertRaises(AmqpRefusal) as caught:
            topic_matches("a", 7)
        self.assertEqual(caught.exception.reason, "ARG_TYPE")

    def test_an_empty_word_in_a_routing_key_refuses_naming_the_key(self):
        # session:59 TOPIC_EMPTY_WORD: 'a..b' is three words with a hole in it, which is not
        # the same law as a bad binding pattern, so the refusal names which side it came from.
        with self.assertRaises(AmqpRefusal) as caught:
            topic_matches("a.#.b", "a..b")
        self.assertEqual(caught.exception.reason, "TOPIC_EMPTY_WORD")
        self.assertIn("routing key", str(caught.exception))
        self.assertIn("a..b", str(caught.exception))

    def test_a_wildcard_fused_into_a_word_refuses_naming_the_pattern(self):
        # session:69 TOPIC_PATTERN_INVALID: '*' and '#' must stand alone, and the refusal must
        # quote the pattern so a swapped-token regression cannot pass as a shape complaint.
        with self.assertRaises(AmqpRefusal) as caught:
            topic_matches("a*b", "a.b")
        self.assertEqual(caught.exception.reason, "TOPIC_PATTERN_INVALID")
        self.assertIn("binding pattern", str(caught.exception))
        self.assertIn("'a*b'", str(caught.exception))

    def test_direct_and_topic_exchange_binding(self):
        router = Router()
        router.declare_exchange("orders", "direct")
        router.declare_exchange("events", "topic")
        for queue in ("paid", "audit"):
            router.declare_queue(queue)
        router.bind("paid", "orders", "order.paid")
        router.bind("audit", "events", "#.money")
        self.assertEqual(router.route("orders", "order.paid"), ("paid",))
        self.assertEqual(router.route("orders", "order.new"), ())
        self.assertEqual(router.route("events", "settle.money"), ("audit",))
        self.assertEqual(router.route("", "paid"), ("paid",))
        with self.assertRaises(AmqpRefusal) as caught:
            router.bind("audit", "events", "#.money")
        self.assertEqual(caught.exception.reason, "BINDING_DUPLICATE")

    def test_unsupported_exchange_type_and_redefinition_refuse(self):
        router = Router()
        with self.assertRaises(AmqpRefusal) as caught:
            router.declare_exchange("f", "fanout")
        self.assertEqual(caught.exception.reason, "EXCHANGE_TYPE_UNSUPPORTED")
        router.declare_exchange("f", "direct")
        with self.assertRaises(AmqpRefusal) as caught:
            router.declare_exchange("f", "topic")
        self.assertEqual(caught.exception.reason, "EXCHANGE_REDEFINED")
        with self.assertRaises(AmqpRefusal) as caught:
            router.bind("nope", "f", "k")
        self.assertEqual(caught.exception.reason, "QUEUE_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            router.route("ghost", "k")
        self.assertEqual(caught.exception.reason, "EXCHANGE_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            router.route("", "nowhere")
        self.assertEqual(caught.exception.reason, "QUEUE_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            router.declare_queue("q" * 256)
        self.assertEqual(caught.exception.reason, "RESOURCE_NAME_INVALID")


class SessionStateTests(unittest.TestCase):
    def setUp(self):
        self.session = Session()
        self.start = self.session.negotiate_header(PROTOCOL_HEADER)

    def frame(self, name, args, channel=0):
        return decode_frame(encode_method(name, args, channel=channel))[0]

    def handoff(self, channel=1):
        self.session.handle(self.frame("connection.start-ok", {"client-properties": {},
                                                              "mechanism": "PLAIN", "response": "x",
                                                              "locale": "en_US"}))
        self.session.handle(self.frame("connection.tune-ok", {"channel-max": 2047, "frame-max": 8192,
                                                             "heartbeat": 0}))
        self.session.handle(self.frame("connection.open", {"virtual-host": "/", "reserved-1": "",
                                                          "reserved-2": False}))
        self.session.handle(self.frame("channel.open", {"reserved-1": ""}, channel))

    def declare(self, queue="q", channel=1):
        self.session.handle(self.frame("queue.declare", {"reserved-1": 0, "queue": queue,
                                                        "passive": False, "durable": False,
                                                        "exclusive": False, "auto-delete": False,
                                                        "no-wait": False, "arguments": {}}, channel))

    def publish(self, exchange, key, body, channel=1, mandatory=False, properties=None):
        replies = []
        for raw in publish_sequence(channel, exchange, key, properties or {}, body,
                                    frame_max=self.session.frame_max, mandatory=mandatory):
            replies += self.session.handle(decode_frame(raw)[0])
        return replies

    def get(self, queue="q", channel=1):
        return self.session.handle(self.frame("basic.get", {"reserved-1": 0, "queue": queue,
                                                          "no-ack": False}, channel))

    def test_handoff_sequence_reaches_open(self):
        self.assertEqual(self.session.state, "start")
        start = decode_method(decode_frame(self.start)[0]["payload"])
        self.assertEqual(start["name"], "connection.start")
        self.assertEqual(start["args"]["server-properties"]["zarc_native_peer"], ("t", False))
        self.assertEqual(start["args"]["mechanisms"], "PLAIN")
        self.handoff()
        self.assertEqual(self.session.state, "open")
        self.assertEqual(self.session.frame_max, 8192)
        self.assertEqual(self.session.qos, {})
        self.assertEqual(self.session.open_channels, {1})

    def test_out_of_order_methods_refuse_for_the_state(self):
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("connection.open", {"virtual-host": "/", "reserved-1": "",
                                                              "reserved-2": False}))
        self.assertEqual(caught.exception.reason, "UNEXPECTED_FRAME")
        self.handoff()
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("connection.start-ok", {"client-properties": {},
                                                                  "mechanism": "PLAIN", "response": "x",
                                                                  "locale": "en_US"}))
        self.assertEqual(caught.exception.reason, "UNEXPECTED_FRAME")
        fresh = Session()
        with self.assertRaises(AmqpRefusal) as caught:
            fresh.handle(self.frame("channel.open", {"reserved-1": ""}, 1))
        self.assertEqual(caught.exception.reason, "UNEXPECTED_FRAME")
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("exchange.declare", {"reserved-1": 0, "exchange": "x",
                                                               "type": "fanout", "passive": False,
                                                               "durable": False, "auto-delete": False,
                                                               "internal": False, "no-wait": False,
                                                               "arguments": {}}, 1))
        self.assertEqual(caught.exception.reason, "EXCHANGE_TYPE_UNSUPPORTED")

    def test_methods_on_an_unopened_channel_refuse(self):
        self.handoff()
        for name, args in (("queue.declare", {"reserved-1": 0, "queue": "q", "passive": False,
                                             "durable": False, "exclusive": False, "auto-delete": False,
                                             "no-wait": False, "arguments": {}}),
                           ("basic.publish", {"reserved-1": 0, "exchange": "", "routing-key": "q",
                                              "mandatory": False, "immediate": False})):
            with self.subTest(name=name):
                with self.assertRaises(AmqpRefusal) as caught:
                    self.session.handle(self.frame(name, args, 5))
                self.assertEqual(caught.exception.reason, "CHANNEL_NOT_OPEN")
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("channel.open", {"reserved-1": ""}, 1))
        self.assertEqual(caught.exception.reason, "CHANNEL_ALREADY_OPEN")

    def test_content_frame_without_a_publish_refuses(self):
        self.handoff()
        for raw in (encode_content_header(60, {}, 0, channel=1), encode_frame(FRAME_BODY, 1, b"x")):
            with self.subTest(raw=raw[:1]):
                with self.assertRaises(AmqpRefusal) as caught:
                    self.session.handle(decode_frame(raw)[0])
                self.assertEqual(caught.exception.reason, "CONTENT_UNEXPECTED")

    def test_second_publish_before_content_completes_refuses(self):
        self.handoff()
        args = {"reserved-1": 0, "exchange": "", "routing-key": "q", "mandatory": False,
                "immediate": False}
        self.session.handle(self.frame("basic.publish", args, 1))
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.publish", args, 1))
        self.assertEqual(caught.exception.reason, "CONTENT_IN_PROGRESS")
        self.assertEqual(list(self.session.pending), [1])
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("exchange.delete", {"reserved-1": 0, "exchange": "x",
                                                              "if-unused": False, "no-wait": False}, 1))
        self.assertEqual(caught.exception.reason, "METHOD_UNSUPPORTED")

    def open_session(self, channel=1):
        """A second session at the same state, since a framing fault is terminal here."""
        other = Session()
        other.negotiate_header(PROTOCOL_HEADER)
        other.handle(self.frame("connection.start-ok", {"client-properties": {}, "mechanism": "PLAIN",
                                                       "response": "x", "locale": "en_US"}))
        other.handle(self.frame("connection.tune-ok", {"channel-max": 2047, "frame-max": 8192,
                                                      "heartbeat": 0}))
        other.handle(self.frame("connection.open", {"virtual-host": "/", "reserved-1": "",
                                                   "reserved-2": False}))
        other.handle(self.frame("channel.open", {"reserved-1": ""}, channel))
        return other

    def test_body_beyond_the_promised_size_refuses(self):
        self.handoff()
        publish = {"reserved-1": 0, "exchange": "", "routing-key": "q", "mandatory": False,
                   "immediate": False}
        self.session.handle(self.frame("basic.publish", publish, 1))
        self.session.handle(decode_frame(encode_content_header(60, {}, 2, channel=1))[0])
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(decode_frame(encode_frame(FRAME_BODY, 1, b"toolong"))[0])
        self.assertEqual(caught.exception.reason, "BODY_OVERFLOW")
        other = self.open_session()
        other.handle(self.frame("basic.publish", publish, 1))
        with self.assertRaises(AmqpRefusal) as caught:
            other.handle(decode_frame(encode_content_header(60, {}, 2**63, channel=1))[0])
        self.assertEqual(caught.exception.reason, "BODY_SIZE_OUT_OF_DOMAIN")

    def test_a_second_content_header_refuses(self):
        self.handoff()
        self.session.handle(self.frame("basic.publish", {"reserved-1": 0, "exchange": "",
                                                        "routing-key": "q", "mandatory": False,
                                                        "immediate": False}, 1))
        header = decode_frame(encode_content_header(60, {}, 3, channel=1))[0]
        self.session.handle(header)
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(header)
        self.assertEqual(caught.exception.reason, "UNEXPECTED_FRAME")

    def test_qos_prefetch_of_zero_refuses(self):
        self.handoff()
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.qos", {"prefetch-size": 0, "prefetch-count": 0,
                                                        "global": False}, 1))
        self.assertEqual(caught.exception.reason, "QOS_PREFETCH_INVALID")
        with self.assertRaises(AmqpRefusal) as caught:
            encode_method("basic.qos", {"prefetch-size": 0, "prefetch-count": 70000, "global": False})
        self.assertEqual(caught.exception.reason, "ARG_OUT_OF_DOMAIN")
        self.assertEqual(self.session.handle(self.frame("basic.qos", {"prefetch-size": 0,
                                                                     "prefetch-count": 3,
                                                                     "global": False}, 1)),
                         [encode_method("basic.qos-ok", {}, channel=1, frame_max=8192)])
        self.assertEqual(self.session.qos[1], 3)

    def test_ack_for_an_unknown_delivery_tag_refuses(self):
        self.handoff()
        self.declare()
        self.publish("", "q", b"payload")
        got = self.get()
        self.assertEqual(len(got), 3)
        delivery = decode_method(decode_frame(got[0])[0]["payload"])["args"]["delivery-tag"]
        self.assertEqual(self.session.unacked[delivery]["body"], b"payload")
        self.session.handle(self.frame("basic.ack", {"delivery-tag": delivery, "multiple": False}, 1))
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.ack", {"delivery-tag": delivery, "multiple": False}, 1))
        self.assertEqual(caught.exception.reason, "DELIVERY_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.nack", {"delivery-tag": 99, "multiple": False,
                                                        "requeue": True}, 1))
        self.assertEqual(caught.exception.reason, "DELIVERY_UNKNOWN")
        self.assertEqual(self.session.delivered[0]["acknowledged"], True)

    def test_multiple_ack_naming_a_never_issued_tag_refuses(self):
        self.handoff()
        self.declare()
        self.publish("", "q", b"payload")
        self.get()
        self.assertEqual((self.session.delivery_tag, sorted(self.session.unacked)), (1, [1]))
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.ack", {"delivery-tag": 99, "multiple": True}, 1))
        self.assertEqual(caught.exception.reason, "DELIVERY_UNKNOWN")
        self.assertEqual(sorted(self.session.unacked), [1],
                         "a phantom tag must not retire the real outstanding delivery")
        self.assertNotIn("acknowledged", self.session.delivered[0])

    def test_delivery_tag_zero_with_multiple_settles_every_outstanding_delivery(self):
        self.handoff()
        self.declare()
        for text in (b"one", b"two"):
            self.publish("", "q", text)
            self.get()
        self.assertEqual(sorted(self.session.unacked), [1, 2])
        self.session.handle(self.frame("basic.ack", {"delivery-tag": 0, "multiple": True}, 1))
        self.assertEqual(self.session.unacked, {})
        self.assertEqual([held["acknowledged"] for held in self.session.delivered], [True, True])

    def test_nack_requeues_and_redelivers(self):
        self.handoff()
        self.declare()
        self.publish("", "q", b"again")
        first = decode_method(decode_frame(self.get()[0])[0]["payload"])["args"]["delivery-tag"]
        self.session.handle(self.frame("basic.nack", {"delivery-tag": first, "multiple": False,
                                                     "requeue": True}, 1))
        again = self.get()
        method = decode_method(decode_frame(again[0])[0]["payload"])
        self.assertTrue(method["args"]["redelivered"])
        second = method["args"]["delivery-tag"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.session.unacked[second]["body"], b"again")
        self.session.handle(self.frame("basic.reject", {"delivery-tag": second, "requeue": False}, 1))
        self.assertEqual(self.session.unacked, {})
        empty = self.get()
        self.assertEqual(len(empty), 1)
        self.assertEqual(decode_method(decode_frame(empty[0])[0]["payload"])["name"], "basic.get-empty")

    def test_mandatory_routing_failure_emits_basic_return(self):
        self.handoff()
        declare = {"reserved-1": 0, "exchange": "t", "type": "topic", "passive": False, "durable": False,
                   "auto-delete": False, "internal": False, "no-wait": False, "arguments": {}}
        self.session.handle(self.frame("exchange.declare", declare, 1))
        self.declare()
        self.session.handle(self.frame("queue.bind", {"reserved-1": 0, "queue": "q", "exchange": "t",
                                                     "routing-key": "a.*", "no-wait": False,
                                                     "arguments": {}}, 1))
        self.assertEqual(self.publish("t", "a.b", b"y", mandatory=True), [])
        self.assertEqual(self.session.queues["q"][-1]["body"], b"y")
        self.assertEqual(self.session.returns, [])
        broken = self.publish("t", "zzz", b"orphan", mandatory=True)
        returned = decode_method(decode_frame(broken[0])[0]["payload"])
        self.assertEqual(returned["name"], "basic.return")
        self.assertEqual(returned["args"]["reply-code"], 312)
        self.assertEqual(returned["args"]["reply-text"], "NO_ROUTE - no binding matched the routing key")
        self.assertEqual(returned["args"]["exchange"], "t")
        self.assertEqual(b"".join(decode_frame(raw)[0]["payload"] for raw in broken[2:]), b"orphan")
        self.assertEqual(len(self.session.returns), 1)
        self.assertEqual(self.session.dropped, [])
        self.assertEqual(len(self.session.queues["q"]), 1)
        self.assertEqual(self.publish("t", "unbound", b"quiet"), [])
        self.assertEqual(len(self.session.dropped), 1)
        self.assertEqual(self.session.dropped[-1]["routing-key"], "unbound")

    def test_consumer_delivery_and_channel_close(self):
        self.handoff()
        self.declare()
        self.session.handle(self.frame("basic.consume", {"reserved-1": 0, "queue": "q",
                                                        "consumer-tag": "c1", "no-local": False,
                                                        "no-ack": False, "exclusive": False,
                                                        "no-wait": False, "arguments": {}}, 1))
        replies = self.publish("", "q", b"pushed")
        self.assertEqual(len(replies), 3)
        delivered = decode_method(decode_frame(replies[0])[0]["payload"])
        self.assertEqual(delivered["name"], "basic.deliver")
        self.assertEqual(delivered["args"]["consumer-tag"], "c1")
        self.assertEqual(delivered["args"]["routing-key"], "q")
        self.session.handle(self.frame("channel.close", {"reply-code": 200, "reply-text": "OK",
                                                        "class-id": 0, "method-id": 0}, 1))
        self.assertEqual(self.session.open_channels, set())
        self.assertEqual(self.session.consumers, {})
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.consume", {"reserved-1": 0, "queue": "ghost",
                                                            "consumer-tag": "", "no-local": False,
                                                            "no-ack": False, "exclusive": False,
                                                            "no-wait": False, "arguments": {}}, 1))
        self.assertEqual(caught.exception.reason, "CHANNEL_NOT_OPEN")

    def test_prefetch_holds_delivery_and_a_second_consumer_refuses(self):
        self.handoff()
        self.declare()
        self.session.handle(self.frame("basic.qos", {"prefetch-size": 0, "prefetch-count": 1,
                                                    "global": False}, 1))
        consume = {"reserved-1": 0, "queue": "q", "consumer-tag": "c1", "no-local": False,
                   "no-ack": False, "exclusive": False, "no-wait": False, "arguments": {}}
        self.session.handle(self.frame("basic.consume", consume, 1))
        self.assertEqual(len(self.publish("", "q", b"one")), 3)
        self.assertEqual(self.publish("", "q", b"two"), [])
        self.assertEqual(len(self.session.queues["q"]), 1)
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.consume", consume, 1))
        self.assertEqual(caught.exception.reason, "CONSUMER_DUPLICATE")
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.get", {"reserved-1": 0, "queue": "ghost",
                                                        "no-ack": False}, 1))
        self.assertEqual(caught.exception.reason, "QUEUE_UNKNOWN")

    def test_heartbeat_immediate_and_virtual_host_refuse(self):
        self.handoff()
        self.assertEqual(self.session.handle(decode_frame(encode_frame(FRAME_HEARTBEAT, 0, b""))[0]), [])
        with self.assertRaises(AmqpRefusal) as caught:
            self.session.handle(self.frame("basic.publish", {"reserved-1": 0, "exchange": "",
                                                            "routing-key": "q", "mandatory": False,
                                                            "immediate": True}, 1))
        self.assertEqual(caught.exception.reason, "IMMEDIATE_UNSUPPORTED")
        stuck = Session()
        stuck.negotiate_header(PROTOCOL_HEADER)
        stuck.handle(self.frame("connection.start-ok", {"client-properties": {}, "mechanism": "PLAIN",
                                                       "response": "x", "locale": "en_US"}))
        with self.assertRaises(AmqpRefusal) as caught:
            stuck.handle(self.frame("connection.open", {"virtual-host": "/other", "reserved-1": "",
                                                        "reserved-2": False}))
        self.assertEqual(caught.exception.reason, "VIRTUAL_HOST_UNKNOWN")
        self.assertEqual(stuck.state, "tune")
        closed = Session()
        closed.negotiate_header(PROTOCOL_HEADER)
        self.assertEqual(closed.handle(self.frame("connection.close", {"reply-code": 320,
                                                                      "reply-text": "BYE",
                                                                      "class-id": 0,
                                                                      "method-id": 0})),
                         [encode_method("connection.close-ok", {}, channel=0,
                                        frame_max=closed.frame_max)])
        self.assertEqual(closed.state, "closing")
        with self.assertRaises(AmqpRefusal) as caught:
            closed.handle(self.frame("connection.start-ok", {"client-properties": {},
                                                            "mechanism": "PLAIN", "response": "x",
                                                            "locale": "en_US"}))
        self.assertEqual(caught.exception.reason, "UNEXPECTED_FRAME")


class LinkNegotiationTests(unittest.TestCase):
    """The client half of the leg: what a Link refuses before it touches its socketpair."""

    def test_expect_refuses_a_frame_count_outside_the_link_budget(self):
        # session:579 COUNT_OUT_OF_DOMAIN: expect() reads frames off the socket, so a count of
        # zero would hang and a huge count would read past any answer. Both edges refuse before
        # a single octet is requested, which is why the link needs no handoff here.
        with Link() as link:
            for count in (0, 1025):
                with self.subTest(count=count):
                    with self.assertRaises(AmqpRefusal) as caught:
                        link.expect(count)
                    self.assertEqual(caught.exception.reason, "COUNT_OUT_OF_DOMAIN")
                    self.assertIn("expect count", str(caught.exception))
            self.assertEqual(link.session.state, "header")

    def to_tune(self) -> Session:
        """A session driven through the header and start-ok, i.e. sitting in state ``tune``."""
        session = Session()
        session.negotiate_header(PROTOCOL_HEADER)
        session.handle(decode_frame(encode_method(
            "connection.start-ok", {"client-properties": {}, "mechanism": "PLAIN", "response": "x",
                                    "locale": "en_US"}, channel=0))[0])
        self.assertEqual(session.state, "tune")
        return session

    def tune_ok(self, session: Session, channel_max: int, frame_max: int = 8192) -> None:
        session.handle(decode_frame(encode_method(
            "connection.tune-ok", {"channel-max": channel_max, "frame-max": frame_max,
                                   "heartbeat": 0}, channel=0))[0])

    def test_a_refused_tune_ok_leaves_the_negotiated_ceiling_untouched(self):
        # session:268-276: a connection.tune-ok that ZARC refuses must not move frame_max or
        # channel_max, and the refusal is typed rather than a bare ValueError from the codec.
        session = self.to_tune()
        with self.assertRaises(AmqpRefusal) as caught:
            self.tune_ok(session, 2047, frame_max=1)
        self.assertEqual(caught.exception.reason, "FRAME_MAX_OUT_OF_DOMAIN")
        self.assertEqual((session.frame_max, session.channel_max, session.state),
                         (DEFAULT_FRAME_MAX, 2047, "tune"))

    def test_tune_ok_may_not_ask_above_the_advertised_channel_ceiling(self):
        # session:274 CHANNEL_MAX_OUT_OF_DOMAIN, repaired in wave C. The bound was the u16 wire
        # domain, which is exactly the set decode_arguments can hand back, so the guard could not
        # go false for any frame this decoder accepts. It is now the ceiling this session stated in
        # its own connection.tune, which is the number channel.open is held to at session:237, so a
        # peer demanding more channels than it was advertised refuses instead of being absorbed.
        for proposed in (2048, 4096, 65535):
            with self.subTest(proposed=proposed):
                session = self.to_tune()
                with self.assertRaises(AmqpRefusal) as caught:
                    self.tune_ok(session, proposed)
                self.assertEqual(caught.exception.reason, "CHANNEL_MAX_OUT_OF_DOMAIN")
                self.assertIn("connection.tune-ok channel-max", str(caught.exception))
                self.assertIn(f"expected an int in 0..{DEFAULT_CHANNEL_MAX}", str(caught.exception))
                self.assertEqual((session.channel_max, session.state), (DEFAULT_CHANNEL_MAX, "tune"))
        # Positive control, so the pin cannot be satisfied by refusing everything: a peer that
        # negotiates down keeps its number, and zero still means "no proposal, keep yours".
        lowered = self.to_tune()
        self.tune_ok(lowered, 100)
        self.assertEqual((lowered.channel_max, lowered.state), (100, "tune"))
        for accepted in (0, DEFAULT_CHANNEL_MAX):
            with self.subTest(accepted=accepted):
                same = self.to_tune()
                self.tune_ok(same, accepted)
                self.assertEqual((same.channel_max, same.state), (DEFAULT_CHANNEL_MAX, "tune"))

class Edition6RowTests(unittest.TestCase):
    def test_the_target_tuple_comes_from_the_pinned_catalogue(self):
        record = ledger_row()
        self.assertEqual(record["target"], "AMQP")
        self.assertEqual(record["binding_surface"], "ABSENT")
        self.assertEqual(record["evidence_tier"], "DECLARATION")
        key = (record["target"], record["edition"], record["selector"])
        rows = catalogue_rows()
        self.assertIn(key, rows)
        self.assertIn("AMQP", schema_target_vocabulary())
        catalogue = rows[key]
        for name in ("member", "datatype", "unit", "meaning"):
            self.assertEqual(catalogue[name], record[name])
        self.assertEqual(catalogue["loss"], record["permitted_loss"])
        self.assertEqual(catalogue["mandatory"], list(record["required_preservation"]))

    def test_row_drift_and_bad_shape_refuse(self):
        row = fake_row()
        with self.assertRaises(AmqpRefusal) as caught:
            bind_edition6_row(row, catalogue_row=dict(row, unit="km/h"))
        self.assertEqual(caught.exception.reason, "ROW_DISAGREES_WITH_CATALOGUE")
        for over in ({"direction": "in"}, {"permitted_loss": ["identity"]},
                     {"required_preservation": ["unit"]}, {"datatype": "float128"}):
            with self.subTest(over=over):
                with self.assertRaises(AmqpRefusal) as caught:
                    bind_edition6_row(fake_row(**over))
                self.assertIn(caught.exception.reason, ("DIRECTION_UNSUPPORTED", "LOSS_NOT_DECLARED",
                                                        "PRESERVATION_UNDECLARED",
                                                        "DATATYPE_UNENCODABLE"))
        for missing in ("selector", "unit", "meaning", "datatype"):
            stripped = {key: value for key, value in fake_row().items() if key != missing}
            with self.subTest(missing=missing):
                with self.assertRaises(AmqpRefusal) as caught:
                    bind_edition6_row(stripped)
                self.assertEqual(caught.exception.reason, "ROW_FIELD_MISSING")
        with self.assertRaises(AmqpRefusal) as caught:
            bind_edition6_row("not a row")
        self.assertEqual(caught.exception.reason, "ROW_TYPE")

    def test_row_without_a_direction_refuses_as_a_typed_refusal(self):
        stripped = {key: value for key, value in fake_row().items() if key != "direction"}
        self.assertNotIn("direction", stripped)
        with self.assertRaises(AmqpRefusal) as caught:
            bind_edition6_row(stripped)
        self.assertEqual(caught.exception.reason, "ROW_FIELD_MISSING")
        self.assertIn("direction", str(caught.exception))

    def test_unit_one_admits_no_conversion(self):
        row = fake_row()
        binding = bind_edition6_row(row, factor_for=conversion_factor)
        self.assertEqual(binding["unit_factor"], "1")
        self.assertEqual(binding["unit"], row["unit"])
        self.assertEqual(binding["declared_loss"], ["delivery"])
        self.assertEqual(binding["required_preservation"], ["meaning"])
        self.assertIsNone(bind_edition6_row(row)["unit_factor"])
        with self.assertRaises(InteropRefusal) as caught:
            conversion_factor(row["unit"], "m/s")
        self.assertEqual(caught.exception.reason, "CONVERSION_UNSUPPORTED")

        def liar(from_unit, to_unit):
            return conversion_factor(from_unit, to_unit) if from_unit == to_unit else 2

        def mute(from_unit, to_unit):
            raise InteropRefusal("NO_AUTHORITY", "this conversion authority refuses everything")

        with self.assertRaises(AmqpRefusal) as caught:
            bind_edition6_row(row, factor_for=liar)
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_REFUSED")
        with self.assertRaises(AmqpRefusal) as caught:
            bind_edition6_row(row, factor_for=mute)
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_REFUSED")
        with self.assertRaises(AmqpRefusal) as caught:
            bind_edition6_row(row, factor_for="not callable")
        self.assertEqual(caught.exception.reason, "ARG_TYPE")

    def test_admission_agrees_with_the_tier_the_register_states(self):
        """Both halves pinned: this tuple's answer follows the rows, and the refusal wording stays tested.

        Renamed 2026-12-30 (interoperability wave E integration) from
        `test_the_ledger_still_grades_this_target_as_unprojectable`. That name described a register state,
        not a codec property, and `E6I-S-AMQP-FWD` changed the state: the tuple now admits, so the
        assertion was a stale claim rather than a defect. The expectation is derived from the rows, and
        the two LANGUAGE.md:46 / README.md:19 sentences the lane cared about are asserted against a tuple
        the register genuinely has not tiered, so no assertion was dropped and nothing was weakened.
        """
        record = ledger_row()
        key = (record["target"], record["edition"], record["selector"])
        rows, best, admits = admission_truth(key)
        self.assertTrue(rows, f"no ledger row carries {key}, so neither branch below is exercised")
        if admits:
            self.assertEqual(require_admitted(*key)["id"], best["id"])
            self.assertEqual(require_admitted(*key)["evidence_tier"], best["evidence_tier"])
        else:
            with self.assertRaises(InteropRefusal) as caught:
                require_admitted(*key)
            self.assertEqual(caught.exception.reason, "INTEROP_UNSUPPORTED")
        below = unadmitted_catalogue_tuples()
        self.assertTrue(below, "every ledger tuple is tiered, so the refusal wording has no subject left")
        absent = below[0]
        with self.assertRaises(InteropRefusal) as caught:
            require_admitted(*absent)
        self.assertEqual(caught.exception.reason, "INTEROP_UNSUPPORTED")
        self.assertIn("native protocol support", str(caught.exception))
        self.assertIn("serialization and transport", str(caught.exception))


class Edition6ExchangeTests(unittest.TestCase):
    def test_one_value_crosses_publish_body_and_consume(self):
        row = ledger_row()
        value, sample_ns = 513, 0x0102030405060708
        report = edition6_exchange(row, value,
                                  catalogue_row=catalogue_rows()[(row["target"], row["edition"],
                                                                 row["selector"])],
                                  factor_for=conversion_factor, sample_ns=sample_ns)
        self.assertEqual(report["row_id"], ROW_ID)
        self.assertEqual(report["selector"], row["selector"])
        self.assertEqual(report["member"], row["member"])
        self.assertEqual(report["datatype"], row["datatype"])
        self.assertEqual(report["unit"], row["unit"])
        self.assertEqual(report["projected_value"], value)
        self.assertEqual(report["decoded_value"], value)
        self.assertEqual(report["value_tag"], "u")
        self.assertEqual(report["negotiated_frame_max"], DEFAULT_FRAME_MAX)
        self.assertEqual(report["body_frame_count"], 1)
        self.assertTrue(all(report["preserved"].values()))
        self.assertEqual(sorted(report["preserved"]), ["meaning", "properties", "quality", "selector",
                                                       "type", "unit", "value"])
        self.assertEqual(report["content_properties"]["content-type"], "application/x-zarc-oaif6-amqp")
        self.assertEqual(report["declared_loss"], ["delivery"])
        self.assertIn("no server is in scope", report["loss_reason"])
        self.assertEqual(report["delivery_evidence"], NOT_RUN)
        self.assertEqual(report["delivery"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["independent_peer"], "NOT_ESTABLISHED")
        self.assertFalse(report["delivery_confirmed"])
        self.assertEqual(report["tier_ceiling"], "SYNTHETIC_EXCHANGE")
        self.assertEqual(report["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(report["scope"], "ZARC_SYNTHETIC_AMQP_FRAMING_ONLY_NOT_A_BROKER")
        self.assertEqual(report["transport"]["kind"], "socket.socketpair")
        self.assertTrue(report["transport"]["in_process"])
        self.assertEqual(report["transport"]["external_peer"], "NONE")
        self.assertGreaterEqual(report["transport"]["frames_read_by_client"], 8)
        self.assertEqual(report["outstanding_acks"], [])
        self.assertEqual(report["queue_backlog_after_ack"], 0)
        self.assertEqual(report["returned"], 0)
        binding = bind_edition6_row(row, factor_for=conversion_factor)
        expect = edition6_body(binding, value, sample_ns=sample_ns)
        self.assertEqual(report["body_octets"], len(expect))
        self.assertEqual(report["received_octets"], len(expect))
        self.assertEqual(report["body_sha256"], hashlib.sha256(expect).hexdigest())

    def test_the_body_frame_carries_the_field_table_bytes(self):
        binding = bind_edition6_row(ledger_row(), factor_for=conversion_factor)
        row = ledger_row()
        body = edition6_body(binding, 1, sample_ns=0x0102030405060708)
        self.assertEqual(body[:4], len(body[4:]).to_bytes(4, "big"))
        decoded, used = decode_field_table(body)
        self.assertEqual(used, len(body))
        self.assertEqual(decoded["value"], ("u", 1))
        self.assertEqual(decoded["meaning"], ("s", row["meaning"]))
        self.assertEqual(decoded["unit"], ("s", row["unit"]))
        self.assertEqual(decoded["datatype"], ("s", row["datatype"]))
        self.assertEqual(decoded["quality"], ("s", "valid"))
        self.assertEqual(decoded["selector"], ("s", row["selector"]))
        self.assertEqual(decoded["member"], ("s", row["member"]))
        self.assertEqual(decoded["sample-ns"], ("T", 0x0102030405060708))

    def test_a_tight_chunk_ceiling_still_carries_the_value(self):
        row = ledger_row()
        report = edition6_exchange(row, 4095, frame_max=4096,
                                   properties={"headers": {"trace": ("s", "deepreview")}})
        self.assertEqual(report["negotiated_frame_max"], 4096)
        self.assertEqual(report["decoded_value"], 4095)
        self.assertEqual(report["content_properties"]["headers"], {"trace": ("s", "deepreview")})
        self.assertTrue(all(report["preserved"].values()))

    def test_a_float_row_projects_as_a_float_and_a_bool_as_a_bool(self):
        report = edition6_exchange(fake_row(datatype="float"), 0.5)
        self.assertEqual(report["value_tag"], "f")
        self.assertEqual(report["decoded_value"], 0.5)
        self.assertTrue(all(report["preserved"].values()))
        with self.assertRaises(AmqpRefusal) as caught:
            edition6_exchange(fake_row(datatype="float"), float("inf"))
        self.assertEqual(caught.exception.reason, "FIELD_VALUE_NOT_FINITE")
        with self.assertRaises(AmqpRefusal) as caught:
            edition6_exchange(fake_row(datatype="bool"), 1)
        self.assertEqual(caught.exception.reason, "FIELD_VALUE_TYPE")
        self.assertIs(edition6_exchange(fake_row(datatype="bool"), True)["decoded_value"], True)

    def test_quality_and_value_shape_refuse_before_the_socket_opens(self):
        row = ledger_row()
        for quality in ("stale", "invalid", "unavailable", "uncertain", ""):
            with self.subTest(quality=quality):
                with self.assertRaises(AmqpRefusal) as caught:
                    edition6_exchange(row, 1, quality=quality)
                self.assertEqual(caught.exception.reason, "QUALITY_NOT_PROJECTABLE")
        for value in (65536, -1, "x", True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(AmqpRefusal) as caught:
                    edition6_exchange(row, value)
                self.assertIn(caught.exception.reason, ("FIELD_VALUE_RANGE", "FIELD_VALUE_TYPE"))

    def test_frame_max_floor_and_unknown_property_refuse(self):
        row = fake_row()
        with self.assertRaises(AmqpRefusal) as caught:
            edition6_exchange(row, 1, frame_max=FRAME_OVERHEAD + 8)
        self.assertEqual(caught.exception.reason, "FRAME_MAX_OUT_OF_DOMAIN")
        with self.assertRaises(AmqpRefusal) as caught:
            edition6_exchange(row, 1, properties={"impossible": True})
        self.assertEqual(caught.exception.reason, "PROPERTY_UNKNOWN")
        with self.assertRaises(AmqpRefusal) as caught:
            edition6_exchange(row, 1, exchange_type="fanout")
        self.assertEqual(caught.exception.reason, "EXCHANGE_TYPE_UNSUPPORTED")

    def test_a_named_content_property_the_wire_drops_breaks_preservation(self):
        # session:892 PRESERVATION_FAILED, repaired in wave C. The six tuple entries compare the
        # decoded record against the caller's own ledger row and stay what they were: a
        # serialization self-check on encode_field_table/decode_field_table. The obligation this
        # report claimed without ever checking was the caller's own -- encode_content_header sets a
        # presence bit only for a property whose value is not None, so a property named as null
        # left the message silently while preserved still read all-True and content_properties
        # simply did not mention it.
        row = ledger_row()
        for name in ("app-id", "message-id", "correlation-id"):
            with self.subTest(name=name):
                with self.assertRaises(AmqpRefusal) as caught:
                    edition6_exchange(row, 1, properties={name: None})
                self.assertEqual(caught.exception.reason, "PRESERVATION_FAILED")
                self.assertIn("'properties'", str(caught.exception))
                self.assertIn(name, str(caught.exception))
        # Positive control, so the new arm cannot be satisfied by refusing every property: what the
        # caller names and the header really carries is reported as preserved.
        report = edition6_exchange(row, 1, properties={"message-id": "m-7", "type": "zarc.sample"})
        self.assertTrue(all(report["preserved"].values()))
        self.assertIs(report["preserved"]["properties"], True)
        self.assertEqual(report["content_properties"]["message-id"], "m-7")
        self.assertEqual(report["content_properties"]["type"], "zarc.sample")

    def test_binding_names_the_selector_as_exchange_queue_and_key(self):
        row = ledger_row()
        binding = bind_edition6_row(row, factor_for=conversion_factor)
        self.assertEqual(binding["exchange"], row["selector"])
        self.assertEqual(binding["routing_key"], row["selector"])
        self.assertEqual(binding["queue"], row["selector"])
        self.assertEqual(binding["field_tag"], "u")
        self.assertEqual(binding["delivery_evidence"], NOT_RUN)
        self.assertEqual(binding["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(binding["row_id"], ROW_ID)
        with self.assertRaises(AmqpRefusal) as caught:
            edition6_record({"schema": "other"}, 1)
        self.assertEqual(caught.exception.reason, "ROW_TYPE")

    def test_the_link_reports_a_refusal_from_the_session_side(self):
        with Link(frame_max=DEFAULT_FRAME_MAX) as link:
            link.send(PROTOCOL_HEADER)
            self.assertEqual(link.methods()[0]["name"], "connection.start")
            link.send(encode_method("channel.open", {"reserved-1": ""}, channel=1,
                                    frame_max=link.frame_max))
            with self.assertRaises(AmqpRefusal) as caught:
                link.methods()
            self.assertIn(caught.exception.reason, ("UNEXPECTED_FRAME", "TRANSPORT_CLOSED"))
        with self.assertRaises(AmqpRefusal) as caught:
            Link(timeout=0)
        self.assertEqual(caught.exception.reason, "TIMEOUT_OUT_OF_DOMAIN")

    def test_frame_end_and_overhead_are_one_octet_and_eight(self):
        self.assertEqual(FRAME_END, 0xCE)
        self.assertEqual(FRAME_OVERHEAD, 8)
        self.assertEqual(len(encode_frame(FRAME_HEARTBEAT, 0, b"")), FRAME_OVERHEAD)


if __name__ == "__main__":
    unittest.main()
