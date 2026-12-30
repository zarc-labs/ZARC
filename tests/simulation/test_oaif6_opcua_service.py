# SPDX-License-Identifier: Apache-2.0
"""Tests for the ZARC OPC UA service-layer subset and the ``E6I-11-OPC-UA`` row binding.

The row is read from the interoperability ledger inside these tests, so the assertions below compare the
codec against the committed Edition 6 tuple rather than against numbers restated here. Scope limitation,
stated again because it is the point of the suite: every exchange happens between this encoder and this
decoder in one process. No OPC UA stack, server, client, certificate or transport took part, so no test
here can be read as interoperability, deployment or target behavior, and none of them asserts a wall clock.
"""
from __future__ import annotations

from decimal import Decimal
import socket
import struct
import unittest
from unittest.mock import patch

from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, resolve_named_type, schema_primitive_type_names,
)
from engineering.simulation import oaif6_opcua_service as svc
from engineering.simulation.oaif6_opcua_binary import (
    OpcuaRefusal, Cursor, decode_node_id, encode_node_id, minimal_node_id_encoding, node_id,
    node_id_text, ticks_from_unix,
)

#: Hand-computed header for a 10-byte body on channel 1, token 2, request 3: "MSG" + NUL + "C" + 0x30,
#: then UInt32 1, 2, 3 and the total message size 24 + 10 = 34 (0x22), then two reserved zero bytes.
HEADER_HEX = "4d5347004330010000000200000003000000220000000000"
#: 2000-01-01T00:00:00Z in UA ticks, from the epoch offset derived in the primitives suite.
TICKS_2000 = 125_911_584_000_000_000

#: Snapshots of the two decode seams the row-binding tests below deliberately misbehave. A preservation
#: law is a tripwire: it only fires when the codec it watches is wrong, and no admissible input can make
#: this codec wrong in one process. ``patch`` supplies that one state, the real functions are restored on
#: exit, and every such test re-runs the honest path as a positive control -- so the assertion is that the
#: guard fires *and* that the untouched round trip still holds. ``patch.object`` is already the technique
#: this file uses for ``test_ceiling_reports_a_refused_tuple_without_inventing_an_admission``.
_real_decode_zarc_sample = svc.decode_zarc_sample
_real_decode_chunks = svc.decode_chunks


class ChunkFraming(unittest.TestCase):
    """The ``SecureChannel``-less message header and the chunk-size law."""

    def test_header_exact_bytes(self):
        self.assertEqual(svc.chunk_header("MSG", "C", 1, 2, 3, 34).hex(), HEADER_HEX)
        self.assertEqual(len(svc.chunk_header("CLO", "A", 0, 0, 0, 24)), svc.CHUNK_HEADER_BYTES)
        parsed = svc.parse_chunk_header(bytes.fromhex(HEADER_HEX))
        self.assertEqual(parsed["tag"], "MSG")
        self.assertEqual((parsed["channel_id"], parsed["token_id"], parsed["request_id"]), (1, 2, 3))
        self.assertEqual(parsed["message_size"], 34)
        self.assertEqual(parsed["chunk_class"], "final")

    def test_unknown_tag_refuses(self):
        for tag in ("XXX", "msg", "MS", ""):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.chunk_header(tag, "C", 1, 1, 1, 24)
            self.assertEqual(caught.exception.reason, "CHUNK_TAG_UNKNOWN")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.parse_chunk_header(b"HEL\x00C0" + bytes(18))
        self.assertEqual(caught.exception.reason, "CHUNK_TAG_UNKNOWN")

    def test_chunk_type_and_reserved_bytes_refuse(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.chunk_header("MSG", "Z", 1, 1, 1, 24)
        self.assertEqual(caught.exception.reason, "CHUNK_TYPE_UNKNOWN")
        for index, reason in ((5, "CHUNK_RESERVED_NONZERO"), (22, "CHUNK_RESERVED_TAIL_NONZERO")):
            raw = bytearray(bytes.fromhex(HEADER_HEX))
            raw[index] = 0x41
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.parse_chunk_header(bytes(raw))
            self.assertEqual(caught.exception.reason, reason)

    def test_chunk_size_zero_refuses(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.chunk_header("MSG", "C", 1, 1, 1, 0)
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_TOO_SMALL")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.parse_chunk_header(b"MSG\x00C0" + struct.pack("<IIII", 1, 2, 3, 0) + b"\x00\x00")
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_ZERO")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.split_message(b"body", 0)
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_ZERO")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks([b"MSG\x00C0" + bytes(18)], maximum_chunk=0)
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_ZERO")

    def test_declared_size_below_the_header_refuses_in_both_directions(self):
        """Wave C repair 1: the decoder enforces the encoder's floor, under the encoder's token.

        Before the repair a peer header claiming ``message_size = 1`` parsed cleanly here and only failed
        later in ``decode_chunks`` under ``CHUNK_SIZE_LIES`` -- a name that does not describe "smaller than
        the header itself". Both directions now state one floor of ``CHUNK_HEADER_BYTES`` and one token.
        A declared zero keeps ``CHUNK_SIZE_ZERO`` (``test_chunk_size_zero_refuses`` pins that, and a zero is
        a contradiction rather than a short message), so no token is renamed here.
        """
        for size in (1, 23):
            raw = b"MSG\x00C0" + struct.pack("<IIII", 1, 2, 3, size) + b"\x00\x00"
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.parse_chunk_header(raw)
            self.assertEqual(caught.exception.reason, "CHUNK_SIZE_TOO_SMALL", f"size {size} parsed")
            self.assertIn(f"message_size {size}", str(caught.exception))
            self.assertIn(str(svc.CHUNK_HEADER_BYTES), str(caught.exception))
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.decode_chunks([raw], maximum_chunk=64)
            self.assertEqual(caught.exception.reason, "CHUNK_SIZE_TOO_SMALL",
                             f"size {size} reached the aggregate law")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.chunk_header("MSG", "C", 1, 2, 3, 1)
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_TOO_SMALL")
        self.assertIn("message_size 1", str(caught.exception))
        # positive control: declaring exactly the header's own length is a legal empty-body message
        legal = b"MSG\x00C0" + struct.pack("<IIII", 1, 2, 3, svc.CHUNK_HEADER_BYTES) + b"\x00\x00"
        self.assertEqual(svc.parse_chunk_header(legal)["message_size"], svc.CHUNK_HEADER_BYTES)
        self.assertEqual(svc.decode_chunks([legal])["body_size"], 0)

    def test_intermediate_chunk_laws_report_under_their_own_predicates(self):
        """Wave C repair 2: a length fault and a position fault are named apart, tokens unchanged.

        ``CHUNK_INTERMEDIATE_SHORT` carried the fused condition ``chunk_type == "A" and payload ==
        maximum_chunk``, so the length token could in principle be printed for a position fault. Measured
        here, before the split and after it: the misplaced-final inputs are refused by
        ``CHUNK_FINAL_NOT_LAST``, which runs first, so the type conjunct had no reachable false branch. The
        split therefore moves no input between tokens -- it retires the claim that this token ever named a
        position fault, and keeps both pinned behaviours.
        """
        body = b"z" * 200

        def head(kind, total=296):
            return svc.chunk_header("MSG", kind, 0, 1, 1, total)

        short = [head("A") + body[:54], head("A") + body[54:118], head("A") + body[118:182],
                 head("C") + body[182:]]
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(short, maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_INTERMEDIATE_SHORT")
        self.assertIn("54", str(caught.exception))
        self.assertIn("64", str(caught.exception))
        self.assertNotIn("chunk type", str(caught.exception))
        # a final chunk in the middle, with a full payload and with a short one: both are position faults
        misplaced = [head("C", 232) + body[:64], head("A", 232) + body[64:128], head("A", 232) + body[128:160]]
        misplaced_short = [head("C", 254) + body[:54], head("A", 254) + body[54:118],
                           head("A", 254) + body[118:182]]
        for probe in (misplaced, misplaced_short):
            # control: the declared size is exact, so the aggregate law cannot be what refuses here
            self.assertEqual(sum(len(chunk) for chunk in probe), struct.unpack("<I", probe[0][18:22])[0])
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.decode_chunks(probe, maximum_chunk=64)
            self.assertEqual(caught.exception.reason, "CHUNK_FINAL_NOT_LAST")
            self.assertNotIn("payload byte(s) against", str(caught.exception))

    def test_oversized_chunk_refuses(self):
        chunk = b"MSG\x00C0" + struct.pack("<IIII", 1, 2, 3, 24 + 65) + b"\x00\x00" + b"y" * 65
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks([chunk], maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_EXCEEDS_MAXIMUM")

    def test_fragmentation_round_trip(self):
        body = bytes(range(256)) * 2
        framed = svc.encode_chunks(body, channel_id=7, token_id=8, request_id=9, maximum_chunk=100)
        self.assertEqual(framed["chunk_count"], 6)
        self.assertEqual(framed["message_size"], 6 * svc.CHUNK_HEADER_BYTES + len(body))
        for chunk in framed["chunks"][:-1]:
            self.assertEqual(len(chunk) - svc.CHUNK_HEADER_BYTES, 100)
        self.assertEqual(framed["chunks"][-1][3], 0x00)
        self.assertEqual(framed["chunks"][-1][4:5], b"C")
        self.assertEqual(framed["chunks"][0][4:5], b"A")
        back = svc.decode_chunks(framed["chunks"], maximum_chunk=100)
        self.assertEqual(bytes.fromhex(back["body_hex"]), body)
        self.assertEqual(back["request_id"], 9)
        self.assertEqual(back["secure_channel"], "NOT_IMPLEMENTED")

    def test_reassembly_laws_refuse(self):
        framed = svc.encode_chunks(b"z" * 200, maximum_chunk=64)
        chunks = framed["chunks"]
        # every header declares the same (wrong) total, so the size law is what catches it
        lying = [chunk[:18] + struct.pack("<I", 4096) + chunk[22:] for chunk in chunks]
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(lying, maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_LIES")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(chunks + [chunks[-1]], maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_LIES")
        two_finals = [chunks[0][:4] + b"C" + chunks[0][5:]] + chunks[1:]
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(two_finals, maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_FINAL_COUNT")
        misplaced = [svc.chunk_header("MSG", "C", 0, 1, 1, 352) + b"z" * 64] \
            + [svc.chunk_header("MSG", "A", 0, 1, 1, 352) + b"z" * 64 for _ in range(3)]
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(misplaced, maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_FINAL_NOT_LAST")
        # same total, but the first chunk is short while another follows it
        body = b"z" * 200

        def head(kind):
            return svc.chunk_header("MSG", kind, 0, 1, 1, 296)

        short = [head("A") + body[:54], head("A") + body[54:118], head("A") + body[118:182],
                 head("C") + body[182:]]
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(short, maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_INTERMEDIATE_SHORT")
        other = [chunks[0][:6] + struct.pack("<I", 99) + chunks[0][10:]] + chunks[1:]
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(other, maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_FIELDS_DISAGREE")
        for probe, reason in (([], "CHUNK_LIST_REQUIRED"), ("MSG", "CHUNK_LIST_REQUIRED"),
                             ([b"MSG\x00C0"], "CHUNK_HEADER_SHORT")):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.decode_chunks(probe, maximum_chunk=64)
            self.assertEqual(caught.exception.reason, reason)

    def test_body_not_bytes_refuses(self):
        """``split_message`` takes bytes or nothing: a str body is a type error it refuses, not one it raises."""
        for bad in ("MSG", bytearray(b"MSG"), None, 66):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.split_message(bad, 64)
            self.assertEqual(caught.exception.reason, "BODY_NOT_BYTES")
            self.assertIn(type(bad).__name__, str(caught.exception))
        self.assertEqual(len(svc.split_message(b"MSG", 64)), 1)

    def test_message_too_large_refuses(self):
        """One message body is bounded by ``MAX_MESSAGE_BYTES``; the bound is what refuses, not a slack rule."""
        over = svc.MAX_MESSAGE_BYTES + 1
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.split_message(b"z" * over, svc.MAX_MESSAGE_BYTES)
        self.assertEqual(caught.exception.reason, "MESSAGE_TOO_LARGE")
        self.assertIn(str(over), str(caught.exception))
        self.assertIn(str(svc.MAX_MESSAGE_BYTES), str(caught.exception))
        self.assertEqual(len(svc.split_message(b"z" * svc.MAX_MESSAGE_BYTES, 1 << 20)), 1)

    def test_header_field_out_of_range_refuses(self):
        """Each UInt32 header field refuses by name when it is not a UInt32."""
        for label, kwargs in (
                ("channel_id", {"channel_id": 2**32}), ("token_id", {"token_id": -1}),
                ("request_id", {"request_id": "1"}), ("message_size", {"message_size": True})):
            fields = {"tag": "MSG", "chunk_type": "C", "channel_id": 1, "token_id": 2,
                      "request_id": 3, "message_size": 34}
            fields.update(kwargs)
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.chunk_header(**fields)
            self.assertEqual(caught.exception.reason, "HEADER_FIELD_OUT_OF_RANGE", label)
            self.assertIn(label, str(caught.exception))
            self.assertIn("UInt32", str(caught.exception))

    def test_chunk_tag_not_terminated_refuses(self):
        """Byte 3 of a chunk header is a NUL terminator; a tag that runs into the next field is corruption."""
        raw = bytearray(svc.chunk_header("MSG", "C", 1, 2, 3, 34))
        self.assertEqual(raw[3], 0x00)
        raw[3] = 0x58
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.parse_chunk_header(bytes(raw))
        self.assertEqual(caught.exception.reason, "CHUNK_TAG_NOT_TERMINATED")
        self.assertIn("MSGX", str(caught.exception))
        self.assertIn("NUL", str(caught.exception))

    def test_message_size_field_bound_is_unreachable_for_one_message(self):
        """The arithmetic that makes ``MESSAGE_SIZE_OVERFLOW`` unreachable, pinned so the claim is checkable.

        ``split_message`` bounds one body at ``MAX_MESSAGE_BYTES`` and every chunk carries at least one
        payload byte, so the largest expressible declared size is ``(CHUNK_HEADER_BYTES + 1) *
        MAX_MESSAGE_BYTES`` -- roughly 2.5e7, four orders under the UInt32 ceiling the guard at
        ``oaif6_opcua_service.py:448`` tests. No caller input drives that branch.
        """
        worst = (svc.CHUNK_HEADER_BYTES + 1) * svc.MAX_MESSAGE_BYTES
        self.assertLess(worst, 2**32)
        # one payload byte per chunk is the worst case for the declared size, and it is linear in the body
        self.assertEqual(len(svc.split_message(b"z" * 4096, 1)), 4096)
        self.assertEqual(len(svc.split_message(b"z" * svc.MAX_MESSAGE_BYTES,
                                               svc.MAX_MESSAGE_BYTES)), 1)
        framed = svc.encode_chunks(b"z" * 2048, maximum_chunk=8)
        self.assertEqual(framed["chunk_count"], 256)
        self.assertEqual(framed["message_size"], svc.CHUNK_HEADER_BYTES * 256 + 2048)
        self.assertLess(framed["message_size"], 2**32)

    def test_error_and_close_tags_are_single_chunk(self):
        framed = svc.encode_chunks(b"e" * 200, tag="ERR", maximum_chunk=64)
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(framed["chunks"], maximum_chunk=64)
        self.assertEqual(caught.exception.reason, "CHUNK_TAG_SINGLE")


class ServiceStructures(unittest.TestCase):
    """Read and Browse request/response bodies, and the detection of a corrupted field."""

    def test_read_request_round_trip(self):
        request = svc.read_request(request_handle=9, node_ids=[node_id(2, 2)], index_range="1:4")
        raw = svc.encode_struct("read_request", request)
        back = svc.decode_struct("read_request", raw)
        self.assertEqual(back["request_header"]["request_handle"], 9)
        self.assertEqual(back["nodes_to_read"][0]["node_id"]["identifier"], 2)
        self.assertEqual(back["nodes_to_read"][0]["index_range"], "1:4")
        self.assertFalse(back["release_continuation_points"])
        self.assertEqual(back["max_age"], 0.0)

    def test_read_response_round_trip_exact_bytes(self):
        body = svc.encode_struct("read_response", svc.read_response(
            request_handle=7, data_values=[{"status": 0,
                                            "value": {"value": 5, "type_name": "uint16"}}]))
        self.assertEqual(body.hex(), "0700000000000000010000000305050000000000")
        back = svc.decode_struct("read_response", body)
        self.assertEqual(back["results"][0]["value"]["value"], 5)
        self.assertEqual(back["results"][0]["status"]["class"], "good")
        self.assertEqual(back["results"][0]["present"], ["value", "status"])

    def test_data_value_optional_field_mask(self):
        record = {"status": 0x40000000, "server_timestamp": TICKS_2000, "source_picoseconds": 5000}
        back = svc.decode_struct("read_response", svc.encode_struct("read_response", {
            "request_handle": 1, "service_result": 0, "results": [record]}))["results"][0]
        self.assertEqual(back["mask"], 0x02 | 0x08 | 0x10)
        self.assertIsNone(back["value"])
        self.assertEqual(back["status"]["class"], "uncertain")
        self.assertEqual(back["source_picoseconds"], 5000)
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_data_value(Cursor(b"\x40"))
        self.assertEqual(caught.exception.reason, "DATA_VALUE_MASK_UNKNOWN")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.encode_data_value({"status": 0, "not_a_field": 1})
        self.assertEqual(caught.exception.reason, "DATA_VALUE_FIELD_UNKNOWN")

    def test_browse_round_trip(self):
        request = svc.browse_request(request_handle=4, view_id=node_id(2, 1),
                                     reference_type_id=node_id(0, 35), browse_direction=2,
                                     continuation_point_id=b"\x07")
        back = svc.decode_struct("browse_request", svc.encode_struct("browse_request", request))
        self.assertEqual(back["view"]["view_id"]["identifier"], 1)
        self.assertEqual(back["reference_type_id"]["identifier"], 35)
        self.assertEqual(back["browse_direction"], 2)
        self.assertEqual(back["continuation_point_id"], b"\x07")
        response = svc.browse_response(request_handle=4, references=[{
            "source_id": node_id(2, 2), "reference_type_id": node_id(0, 35), "is_forward": True,
            "node_class": 2, "browse_name": {"namespace": 2, "name": "sample"},
            "display_name": {"locale": "zarc", "text": "sample"}}])
        decoded = svc.decode_struct("browse_response", svc.encode_struct("browse_response", response))
        self.assertEqual(decoded["references"][0]["display_name"]["text"], "sample")
        self.assertEqual(decoded["references"][0]["browse_name"]["name"], "sample")
        self.assertTrue(decoded["references"][0]["is_forward"])
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.browse_request(request_handle=1, view_id=node_id(2, 1),
                               reference_type_id=node_id(0, 35), browse_direction=7)
        self.assertEqual(caught.exception.reason, "BROWSE_DIRECTION_UNKNOWN")

    def test_corrupted_field_is_detected_and_named(self):
        """Corrupting a constrained byte refuses, and the refusal cites the field path it broke.

        Stated honestly because it is a real limit: nothing here digests these bytes, so flipping a bit of
        a free numeric field (the handle, the UInt16 payload, the low bits of a code) changes a value
        without contradicting any rule. What this test pins is the opposite case -- every byte that carries
        a declared constraint fails loudly and names the field, so a silently re-ordered layout cannot
        decode into something plausible.
        """
        body = svc.encode_struct("read_response", svc.read_response(
            request_handle=7, data_values=[{"status": 0,
                                            "value": {"value": 5, "type_name": "uint16"}}]))
        free_numeric = 0
        for index in range(len(body)):
            mutated = bytearray(body)
            mutated[index] ^= 0x80
            try:
                svc.decode_struct("read_response", bytes(mutated))
                free_numeric += 1
            except OpcuaRefusal:
                pass
        self.assertGreaterEqual(free_numeric, 1)
        for index, replacement, reason, field in (
                (12, b"\x43", "DATA_VALUE_MASK_UNKNOWN", "results"),
                (13, b"\x3a", "VARIANT_TYPE_ID_UNKNOWN", "value"),
                (19, b"\xc0", "STATUS_SEVERITY_RESERVED", "status"),
                (8, b"\xff\xff\xff\x7f", "ARRAY_LENGTH_BOUNDS", "results")):
            mutated = bytearray(body)
            mutated[index:index + len(replacement)] = replacement
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.decode_struct("read_response", bytes(mutated))
            self.assertEqual(caught.exception.reason, reason)
            self.assertIn(field, str(caught.exception))
            self.assertIn("read_response", str(caught.exception))
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_struct("read_response", body[:-1])
        self.assertEqual(caught.exception.reason, "BUFFER_TRUNCATED")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_struct("read_response", body + b"\x00")
        self.assertEqual(caught.exception.reason, "BYTES_REMAINING")

    def test_bad_field_input_refuses_with_the_field_named(self):
        """A wrong Python value reaches a typed refusal, never a raw ``struct.error``."""
        token = node_id(2, 2)

        header = {"authentication_token": token, "timestamp": TICKS_2000, "request_handle": 1,
                  "return_diagnostics": 0, "audit_entry_id": 0, "timeout_hint": 1000}

        def baseline(name):
            return {
                "request_header": dict(header),
                "browse_reference": {"source_id": token, "reference_type_id": token,
                                     "is_forward": True, "node_class": 2,
                                     "browse_name": {"namespace": 2, "name": "sample"},
                                     "display_name": {"locale": "zarc", "text": "sample"}},
                "read_request": {"request_header": dict(header), "max_age": 0.0,
                                 "release_continuation_points": False,
                                 "nodes_to_read": [{"node_id": token, "attribute_id": 13,
                                                    "index_range": None, "data_encoding": None}]},
                "read_response": {"request_handle": 1, "service_result": 0, "results": []},
                "zarc_sample": {"node_id": token, "data_type_id": node_id(0, 5),
                                "value": {"value": 1, "type_name": "uint16"}, "status": 0,
                                "quality": "valid", "unit": "1",
                                "meaning": {"locale": "zarc", "text": "sample"},
                                "source_timestamp": TICKS_2000},
            }[name]

        probes = (
            ("request_header", "request_handle", "9", "FIELD_VALUE_INVALID"),
            ("request_header", "request_handle", 2**32, "FIELD_VALUE_RANGE"),
            ("browse_reference", "is_forward", 1, "VALUE_NOT_BOOLEAN"),
            ("read_request", "max_age", "0", "FIELD_VALUE_INVALID"),
            ("read_response", "results", {"a": 1}, "ARRAY_INPUT_TYPE"),
            ("zarc_sample", "value", 5, "VARIANT_SHAPE"),
            ("zarc_sample", "status", {"class": "good"}, "FIELD_VALUE_INVALID"),
        )
        for name in ("request_header", "browse_reference", "read_request", "read_response",
                     "zarc_sample"):
            self.assertIsInstance(svc.encode_struct(name, baseline(name)), bytes)
            self.assertEqual(set(svc.decode_struct(name, svc.encode_struct(name, baseline(name)))),
                             {field for field, _ in svc.struct_fields(name)}, f"{name} field set")
        for name, field, bad, reason in probes:
            record = dict(baseline(name))
            record[field] = bad
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.encode_struct(name, record)
            self.assertEqual(caught.exception.reason, reason, f"{name}/{field}")
            self.assertIn(field, str(caught.exception))
        for name in ("request_header", "read_response"):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.encode_struct(name, b"not a record")
            self.assertEqual(caught.exception.reason, "STRUCT_INPUT_SHAPE")
            self.assertIn(name, str(caught.exception))

    def test_decode_struct_refuses_a_non_bytes_input(self):
        """A structure decoder gets bytes or refuses: a ``str`` never reaches the cursor."""
        for bad in ("", "not bytes", bytearray(b"\x00" * 24), None):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.decode_struct("request_header", bad)
            self.assertEqual(caught.exception.reason, "INPUT_NOT_BYTES")
            self.assertIn("request_header", str(caught.exception))
            self.assertIn(type(bad).__name__, str(caught.exception))

    def test_encode_data_value_refuses_a_non_dict(self):
        """A ``DataValue`` is a record; a list or str has no field mask to derive and refuses by shape."""
        for bad in ([("status", 0)], "status", 5, None):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.encode_data_value(bad)
            self.assertEqual(caught.exception.reason, "DATA_VALUE_SHAPE")
            self.assertIn("DataValue", str(caught.exception))
            self.assertIn(type(bad).__name__, str(caught.exception))
        self.assertEqual(svc.encode_data_value({"status": 0}), b"\x02\x00\x00\x00\x00")

    def test_undeclared_field_kind_refuses(self):
        """The kind resolver names the kind it cannot serve and the table it searched.

        Stated as a limit: every kind in ``STRUCT_SPECS`` is declared, so a public encode or decode cannot
        hand this guard a bogus name -- the law is the backstop for a declaration table that drifts, and it
        is pinned here at the resolver the encoders and decoders both go through.
        """
        for kind in ("not_a_kind", "", "uint6", "Uint16"):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc._kind_codecs(kind)
            self.assertEqual(caught.exception.reason, "FIELD_KIND_UNKNOWN", kind)
            self.assertIn(kind if kind else "''", str(caught.exception))
            self.assertIn("struct:", str(caught.exception))
        # an array defers its inner kind, so the same guard fires when the element encoder is built
        with self.assertRaises(OpcuaRefusal) as caught:
            svc._kind_codecs("array:not_a_kind")[0]([1])
        self.assertEqual(caught.exception.reason, "FIELD_KIND_UNKNOWN")
        self.assertIn("not_a_kind", str(caught.exception))
        self.assertEqual(svc._kind_codecs("uint16")[0](5), b"\x05\x00")
        self.assertEqual(svc._kind_codecs("array:uint16")[0]([1, 2]),
                         struct.pack("<i", 2) + b"\x01\x00\x02\x00")

    def test_read_request_attribute_id_domain_refuses(self):
        """An attribute id outside the 1..32 table this subset names refuses before any node is read."""
        for bad in (0, 33, 1 << 20, "13", None):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.read_request(request_handle=1, node_ids=[], attribute_id=bad)
            self.assertEqual(caught.exception.reason, "ATTRIBUTE_ID_UNSUPPORTED", repr(bad))
            self.assertIn("1..32", str(caught.exception))
        request = svc.read_request(request_handle=1, node_ids=[], attribute_id=32)
        self.assertEqual(request["request_header"]["request_handle"], 1)

    def test_response_header_and_string_table(self):
        raw = svc.encode_struct("response_header", {
            "timestamp": TICKS_2000, "request_handle": 5, "service_result": 0x80010000,
            "service_diagnostics": {"locale": "en", "text": "refused"}, "string_table": ["a", "bb"]})
        back = svc.decode_struct("response_header", raw)
        self.assertEqual(back["service_result"]["class"], "bad")
        self.assertEqual(back["string_table"], ["a", "bb"])
        self.assertEqual(back["timestamp"], TICKS_2000)
        self.assertEqual(svc.decode_struct("response_header", svc.encode_struct("response_header", {
            "timestamp": 0, "request_handle": 1, "service_result": 0, "service_diagnostics": None,
            "string_table": None}))["string_table"], None)

    def test_boolean_byte_outside_zero_and_one_refuses(self):
        """A Boolean field carries two legal bytes; anything else is corruption and names its field."""
        base = svc.read_request(request_handle=1, node_ids=[node_id(2, 2)])
        low = svc.encode_struct("read_request", base)
        flipped = svc.encode_struct("read_request", dict(base, release_continuation_points=True))
        index = next(i for i, (a, b) in enumerate(zip(low, flipped)) if a != b)
        mutated = bytearray(low)
        mutated[index] = 0x7F
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_struct("read_request", bytes(mutated))
        self.assertEqual(caught.exception.reason, "BOOLEAN_VALUE_INVALID")
        self.assertIn("0x7f", str(caught.exception))
        self.assertIn("release_continuation_points", str(caught.exception))
        self.assertTrue(svc.decode_struct("read_request", bytes(flipped))["release_continuation_points"])

    def test_struct_field_laws(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.encode_struct("read_response", {"request_handle": 1, "service_result": 0})
        self.assertEqual(caught.exception.reason, "STRUCT_FIELDS_INVALID")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.encode_struct("no_such_body", {})
        self.assertEqual(caught.exception.reason, "STRUCT_UNKNOWN")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_struct("read_response", b"")
        self.assertEqual(caught.exception.reason, "BUFFER_TRUNCATED")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_struct("read_response", struct.pack("<IIi", 1, 0, 0x7FFFFFFF))
        self.assertEqual(caught.exception.reason, "ARRAY_LENGTH_BOUNDS")


class EditionSixRowBinding(unittest.TestCase):
    """The ``E6I-11-OPC-UA`` tuple, read from the ledger, surviving Variant bytes."""

    def test_row_is_read_and_authorized(self):
        row = svc.ledger_row()
        self.assertEqual(row["id"], "E6I-11-OPC-UA")
        self.assertEqual(row["target"], "OPC UA")
        authority = svc.row_authority(row)
        self.assertEqual(authority["tuple"], [row["target"], row["edition"], row["selector"]])
        self.assertEqual(authority["datatype"], row["datatype"])
        self.assertEqual(authority["ua_type"], "UInt16")
        self.assertEqual(authority["ua_type_id"], 5)
        self.assertEqual(authority["unit"], row["unit"])
        self.assertEqual(authority["meaning"], row["meaning"])
        self.assertEqual(authority["member"], row["member"])
        self.assertIn("permissions", authority["loss"])
        self.assertEqual(authority["mandatory"], ["meaning"])

    def test_projection_preserves_value_type_unit_meaning_and_quality(self):
        row = svc.ledger_row()
        value = 4223
        projection = svc.project_row_sample(value)
        self.assertTrue(all(projection["preservation"].values()))
        self.assertEqual(projection["decoded"]["value"]["value"], value)
        self.assertEqual(projection["decoded"]["value"]["type_id"], 5)
        self.assertEqual(projection["decoded"]["unit"], row["unit"])
        self.assertEqual(projection["decoded"]["meaning"]["text"], row["meaning"])
        self.assertEqual(projection["decoded"]["quality"], "valid")
        self.assertEqual(projection["status_code"]["class"], "good")
        self.assertEqual(projection["source_timestamp_iso"], "2023-11-14T22:13:20.0000000Z")
        self.assertEqual(projection["row_selector"], row["selector"])
        self.assertEqual(projection["scope"], "OPCUA_BUILTIN_ENCODING_ROUND_TRIP_NOT_TRANSPORT")
        self.assertEqual(projection["security_model"], "NONE_DECLARED")
        self.assertEqual(projection["acceptance"], "NOT RUN")
        self.assertEqual(projection["observed_on_target"], "NOT_RUN")

    def test_selector_maps_to_a_declared_synthetic_node_id(self):
        row = svc.ledger_row()
        binding = svc.selector_node_id(row)
        self.assertTrue(binding["synthetic"])
        self.assertEqual(binding["row_selector"], "ns=1;i=2")
        self.assertEqual(binding["row_namespace"], 1)
        self.assertEqual(binding["namespace_index"], 2)
        self.assertEqual(binding["namespace_uri"], "urn:zarc-labs:oaif6:synthetic")
        self.assertNotIn("opcfoundation", binding["namespace_uri"].lower())
        self.assertEqual(node_id_text(binding["node_id"]), "ns=2;i=2")
        projection = svc.project_row_sample(1)
        self.assertEqual(projection["node_id"]["declaration"],
                         "ZARC_SYNTHETIC_NODEID_NOT_ADDRESS_SPACE_RESOLVED")
        self.assertEqual(projection["node_id"]["encoding"], "four_byte")
        self.assertEqual(projection["decoded"]["node_id"]["identifier"], 2)

    def test_quality_words_survive_and_never_promote(self):
        """``valid`` is the only quality that gets a good severity; the other four never do."""
        for quality, proven in (("uncertain", "uncertain"), ("stale", "uncertain"),
                                ("invalid", "invalid"), ("unavailable", "invalid")):
            projection = svc.project_row_sample(7, quality)
            self.assertTrue(projection["preservation"]["quality"], quality)
            self.assertEqual(projection["proven_quality"], proven)
            self.assertEqual(projection["decoded_quality"], quality)
            self.assertNotEqual(projection["status_code"]["class"], "good")
        valid = svc.project_row_sample(7, "valid")
        self.assertEqual(valid["status_code"]["class"], "good")
        self.assertEqual(valid["proven_quality"], "valid")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.project_row_sample(7, "fresh")
        self.assertEqual(caught.exception.reason, "QUALITY_UNKNOWN")

    def test_array_and_timestamp_survive_through_the_sample(self):
        projection = svc.project_row_sample([1, 2, 3, 4], "valid", array=True, dimensions=(2, 2))
        self.assertEqual(projection["decoded"]["value"]["value"], [1, 2, 3, 4])
        self.assertEqual(projection["decoded"]["value"]["dimensions"], (2, 2))
        self.assertTrue(projection["preservation"]["dimensions"])
        zero = svc.project_row_sample(1, timestamp_seconds=0)
        self.assertEqual(zero["source_timestamp_iso"], "1970-01-01T00:00:00.0000000Z")
        self.assertEqual(zero["decoded"]["source_timestamp"], ticks_from_unix(0))

    def test_value_domain_refusals(self):
        for reason, call in (("VALUE_OUT_OF_RANGE", lambda: svc.project_row_sample(65536)),
                             ("VALUE_OUT_OF_RANGE", lambda: svc.project_row_sample(-1)),
                             ("VALUE_NOT_INTEGER", lambda: svc.project_row_sample("4223")),
                             ("ARRAY_LENGTH_BOUNDS", lambda: svc.project_row_sample([1] * 70000,
                                                                                    array=True))):
            with self.assertRaises(OpcuaRefusal) as caught:
                call()
            self.assertEqual(caught.exception.reason, reason)

    def test_unregistered_namespace_refuses(self):
        row = svc.ledger_row()
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.selector_node_id(row, namespace=7)
        self.assertEqual(caught.exception.reason, "NAMESPACE_UNREGISTERED")
        self.assertIn("7", str(caught.exception))
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.register_namespace(7, "http://example.invalid/UA")
        self.assertEqual(caught.exception.reason, "NAMESPACE_URI_INVALID")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.register_namespace(0, "urn:zarc-labs:other")
        self.assertEqual(caught.exception.reason, "NAMESPACE_RESERVED")
        self.assertEqual(svc.register_namespace(2, svc.ZARC_NAMESPACE_URI)["declaration"],
                         "ZARC_SYNTHETIC_NAMESPACE")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.register_namespace(2, "urn:zarc-labs:conflict")
        self.assertEqual(caught.exception.reason, "NAMESPACE_CONFLICT")
        svc.REGISTERED_NAMESPACES[2] = svc.ZARC_NAMESPACE_URI

    def test_namespace_index_domain_refuses(self):
        """A namespace index is a UInt16 and the caller's act of authority is bounded by it."""
        for bad in (65536, -1, 2**32, "2", 2.0, None):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.register_namespace(bad, "urn:zarc-labs:wave-b-probe")
            self.assertEqual(caught.exception.reason, "NAMESPACE_OUT_OF_RANGE", repr(bad))
            self.assertIn("0..65535", str(caught.exception))
            self.assertIn(repr(bad) if bad != 2.0 else "2.0", str(caught.exception))
        self.assertNotIn(65536, svc.REGISTERED_NAMESPACES)

    def test_ledger_row_refuses_a_row_of_another_target(self):
        """The row id this module binds is not a parameter a caller may slide onto another target."""
        self.assertEqual(svc.ledger_row()["target"], "OPC UA")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.ledger_row("E6I-01-SOME-IP")
        self.assertEqual(caught.exception.reason, "LEDGER_ROW_TARGET")
        self.assertIn("E6I-01-SOME-IP", str(caught.exception))
        self.assertIn("SOME/IP", str(caught.exception))
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.ledger_row("E6I-99-DOES-NOT-EXIST")
        self.assertEqual(caught.exception.reason, "LEDGER_ROW_UNRESOLVED")

    def test_row_authority_reports_a_missing_authority_as_its_own_token(self):
        """An InteropRefusal from any of the four pinned authorities is re-labelled, never leaked raw."""
        row = svc.ledger_row()
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.row_authority({**row, "datatype": "NotAPrimitive"})
        self.assertEqual(caught.exception.reason, "AUTHORITY_UNAVAILABLE")
        self.assertIn("NotAPrimitive", str(caught.exception))
        self.assertIn("TYPE_UNSUPPORTED", str(caught.exception))
        self.assertIsInstance(caught.exception, OpcuaRefusal)
        self.assertEqual(svc.row_authority(row)["ua_type"], "UInt16")

    def test_row_authority_refuses_a_tuple_the_catalogue_does_not_declare(self):
        """A ledger row whose (target, edition, selector) has no catalogue row is a claim about nothing."""
        row = svc.ledger_row()
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.row_authority({**row, "selector": "ns=1;i=424242"})
        self.assertEqual(caught.exception.reason, "ROW_TUPLE_UNDECLARED")
        self.assertIn("ns=1;i=424242", str(caught.exception))
        self.assertIn(row["target"], str(caught.exception))

    def test_row_authority_refuses_when_the_catalogue_disagrees(self):
        """Each of the four governed fields is re-derived; a ledger row that edits one refuses by name."""
        row = svc.ledger_row()
        for field, replacement in (("member", "other-member"), ("datatype", "float32"),
                                   ("unit", "km/h"), ("meaning", "a meaning the edition never stated")):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.row_authority({**row, field: replacement})
            self.assertEqual(caught.exception.reason, "ROW_AUTHORITY_DISAGREES", field)
            self.assertIn(field, str(caught.exception))
            self.assertIn(replacement, str(caught.exception))

    def test_identity_unit_conversion_is_exact_for_every_unit_spelling(self):
        """Why ``UNIT_CONVERSION_INADMISSIBLE`` has no reachable false branch.

        ``row_authority`` asks ``conversion_factor(row["unit"], row["unit"])`` -- identical operands -- and
        the ledger returns the identity factor before consulting any conversion table, whatever the unit
        string says. So the guard at ``oaif6_opcua_service.py:624`` cannot fire on any committed or
        fabricated row; the live unit law is ``unit_factor`` refusing a *non*-identity pair, pinned by
        ``test_unit_law``.
        """
        row = svc.ledger_row()
        for unit in (row["unit"], "km/h", "bogus-unit", ""):
            self.assertEqual(svc.unit_factor(unit, unit), Decimal(1))

    def test_row_authority_resolves_datatypes_against_an_empty_contract(self):
        """Why ``DATATYPE_NOT_PRIMITIVE`` has no reachable false branch either.

        The authority call passes the empty contract ``{"types": []}`` (``oaif6_opcua_service.py:608``).
        Against it, every name that resolves comes back with ``primitive`` equal to the name itself, and the
        only shape that could return a different -- or null -- primitive is an ``@``-prefixed alias, which
        cannot resolve without contract definitions and refuses earlier as ``AUTHORITY_UNAVAILABLE``.
        """
        for name in sorted(schema_primitive_type_names()):
            self.assertEqual(resolve_named_type({"types": []}, name)["primitive"], name)
        with self.assertRaises(InteropRefusal) as caught:
            resolve_named_type({"types": []}, "@Sample")
        self.assertEqual(caught.exception.reason, "TYPE_UNRESOLVED")
        self.assertIn("@Sample", str(caught.exception))
        self.assertEqual(svc.row_authority(svc.ledger_row())["datatype"], "uint16")

    def test_row_authority_refuses_a_requested_unit_conversion(self):
        """Wave C repair 3b: the unit guard now has a call path whose operand can differ.

        The module only ever asked ``conversion_factor(row["unit"], row["unit"])``, and the ledger returns
        ``Decimal(1)`` on that identity before consulting any table
        (``edition6_interop_ledger.py:245-246``), so ``UNIT_CONVERSION_INADMISSIBLE`` had no reachable
        false branch. ``to_unit`` routes the row's real unit through the authority: a pair the authority
        converts at all must still come back at 1 for this binding, which carries the row's unit unchanged,
        and a pair it refuses is reported under the row's own token rather than as a missing authority.
        The default path is unchanged, so the identity self-check and every wave-B pin stay in force.
        """
        row = svc.ledger_row()
        self.assertEqual(svc.row_authority(row)["conversion_factor"], "1")
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.row_authority(row, to_unit="m/s")
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_INADMISSIBLE")
        self.assertIn(row["unit"], str(caught.exception))
        self.assertIn("m/s", str(caught.exception))
        self.assertIn("CONVERSION_UNSUPPORTED", str(caught.exception))
        # asking for the unit the row already states is still the identity, not a refusal
        self.assertEqual(svc.row_authority(row, to_unit=row["unit"])["conversion_factor"], "1")
        # and the live no-conversion law is still reachable through its own helper
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.unit_factor(row["unit"], "m/s")
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_REFUSED")

    def test_primitive_law_is_enforced_at_the_authority_call_not_at_the_self_check(self):
        """Wave C repair 3c: where the primitive law actually sits, measured on the tree.

        ``DATATYPE_NOT_PRIMITIVE`` compares ``resolve_named_type({"types": []}, ...)``, and against an empty
        contract every resolvable name returns itself (``edition6_interop_ledger.py:274``) -- the guard is an
        invariant self-check, kept and now documented as one. The live protection is the same authority
        call refusing a name the pinned schema does not enumerate, which surfaces as
        ``AUTHORITY_UNAVAILABLE`` with the authority's own token inside the detail.
        """
        row = svc.ledger_row()
        for datatype, authority_token in (("NotAPrimitive", "TYPE_UNSUPPORTED"),
                                          ("@Sample", "TYPE_UNRESOLVED")):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.row_authority({**row, "datatype": datatype})
            self.assertEqual(caught.exception.reason, "AUTHORITY_UNAVAILABLE", datatype)
            self.assertIn(datatype, str(caught.exception))
            self.assertIn(authority_token, str(caught.exception))
        self.assertEqual(svc.row_authority(row)["datatype"], row["datatype"])

    def test_namespace_registration_scope_leaves_no_state_behind(self):
        """Wave C repair 4: a success-path registration can now be bounded, refusals untouched.

        ``REGISTERED_NAMESPACES`` is module-global and only ever grew, which is why the wave-B file
        hand-restored index 2 instead of testing a successful registration. The scope helper snapshots the
        table and restores it on exit; it adds no bound and changes no refusal, which is what the body
        asserts inside the scope as well as around it.
        """
        before = dict(svc.REGISTERED_NAMESPACES)
        with svc.namespace_registration(9, "urn:zarc-labs:wave-c-scope") as registered:
            self.assertEqual(registered["uri"], "urn:zarc-labs:wave-c-scope")
            self.assertEqual(registered["declaration"], "ZARC_SYNTHETIC_NAMESPACE")
            self.assertEqual(svc.require_registered_namespace(9), "urn:zarc-labs:wave-c-scope")
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.register_namespace(9, "urn:zarc-labs:other-uri")
            self.assertEqual(caught.exception.reason, "NAMESPACE_CONFLICT")
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.register_namespace(0, "urn:zarc-labs:zero")
            self.assertEqual(caught.exception.reason, "NAMESPACE_RESERVED")
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.register_namespace(9, "http://example.invalid/UA")
            self.assertEqual(caught.exception.reason, "NAMESPACE_URI_INVALID")
        self.assertEqual(dict(svc.REGISTERED_NAMESPACES), before)
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.require_registered_namespace(9)
        self.assertEqual(caught.exception.reason, "NAMESPACE_UNREGISTERED")
        with svc.namespace_registration(9, "urn:zarc-labs:wave-c-scope"):
            with self.assertRaisesRegex(ValueError, "unwinds"):
                raise ValueError("the scope unwinds on an exception too")
        self.assertEqual(dict(svc.REGISTERED_NAMESPACES), before)

    def test_unit_law(self):
        row = svc.ledger_row()
        self.assertEqual(row["unit"], "1")
        self.assertEqual(svc.unit_factor(row["unit"], row["unit"]), Decimal(1))
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.unit_factor(row["unit"], "km/h")
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_REFUSED")

    def test_datatype_outside_the_builtin_table_names_the_type(self):
        for name in ("float16", "duration", "void", "XmlElement", "Structure"):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.data_type_id(name)
            self.assertEqual(caught.exception.reason, "DATATYPE_UNSUPPORTED")
            self.assertIn(name, str(caught.exception))
        self.assertEqual(svc.data_type_id("uint16")["identifier"], 5)
        self.assertEqual(svc.data_type_id("Boolean")["identifier"], 1)

    def test_read_exchange_survives_chunking(self):
        exchange = svc.project_row_read_exchange(4223, "valid", request_handle=11, maximum_chunk=8)
        self.assertGreater(exchange["chunk_count"], 1)
        self.assertTrue(exchange["body_matches"])
        self.assertEqual(exchange["decoded_result"]["value"]["value"], 4223)
        self.assertEqual(exchange["decoded_result"]["value"]["type_name"], "UInt16")
        self.assertEqual(exchange["decoded_result"]["status"]["class"], "good")
        self.assertEqual(exchange["request_id"], 11)
        self.assertEqual(exchange["secure_channel"], "NOT_IMPLEMENTED")
        self.assertEqual(exchange["acceptance"], "NOT RUN")

    def test_row_datatype_outside_the_binding_profile_refuses(self):
        """The binding profile is one type wide, and a row that names another refuses by name.

        Both committed OPC UA rows are ``uint16``, so no ledger input reaches this guard: it is pinned
        against a row authority that names a wider type, which is the only state in which the law is a
        live check rather than a comment.
        """
        row = svc.ledger_row()
        authority = dict(svc.row_authority(row), datatype="float32", ua_type="Float")
        with patch.object(svc, "row_authority", return_value=authority):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.project_row_sample(1)
        self.assertEqual(caught.exception.reason, "ROW_TYPE_UNSUPPORTED")
        self.assertIn("float32", str(caught.exception))
        self.assertIn("Float", str(caught.exception))
        self.assertIn(row["id"], str(caught.exception))
        self.assertEqual(svc.project_row_sample(1)["ua_type"], "UInt16")

    def test_decoded_quality_class_is_what_proves_the_quality(self):
        """A decoder that returns the wrong severity class is caught, not trusted by the report."""
        def misclassify(raw):
            record = _real_decode_zarc_sample(raw)
            status = dict(record["status"])
            status["class"] = "bad"
            record["status"] = status
            return record

        with patch.object(svc, "decode_zarc_sample", side_effect=misclassify):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.project_row_sample(1, "valid")
        self.assertEqual(caught.exception.reason, "QUALITY_NOT_PRESERVED")
        self.assertIn("bad", str(caught.exception))
        self.assertIn("valid", str(caught.exception))
        self.assertEqual(svc.project_row_sample(1, "valid")["status_code"]["class"], "good")

    def test_preservation_report_is_computed_and_a_lapse_refuses(self):
        """The report is derived from the decoded bytes, so a codec that drops a fact cannot self-certify.

        This is the load-bearing part of the row binding: an echoed report would let a projector that lost
        the unit still print ``preservation: all True``, which is the over-claim shape README.md:19 forbids.
        """
        def lossy(raw):
            record = _real_decode_zarc_sample(raw)
            record["unit"] = "km/h"
            record["meaning"] = {"locale": "zarc", "text": "dropped"}
            return record

        with patch.object(svc, "decode_zarc_sample", side_effect=lossy):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.project_row_sample(4223)
        self.assertEqual(caught.exception.reason, "PRESERVATION_INCOMPLETE")
        self.assertIn("unit", str(caught.exception))
        self.assertIn("meaning", str(caught.exception))
        projection = svc.project_row_sample(4223)
        self.assertTrue(all(projection["preservation"].values()))
        self.assertEqual(projection["decoded"]["unit"], svc.ledger_row()["unit"])

    def test_read_exchange_refuses_a_wrong_result_count(self):
        """The chunked exchange is only a proof if it comes back with exactly the one result it sent."""
        def doubled(chunks, *, maximum_chunk=svc.DEFAULT_MAXIMUM_CHUNK, body_struct=None):
            out = _real_decode_chunks(chunks, maximum_chunk=maximum_chunk, body_struct=body_struct)
            out["body"]["results"] = out["body"]["results"] * 2
            return out

        with patch.object(svc, "decode_chunks", side_effect=doubled):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.project_row_read_exchange(4223, request_handle=3)
        self.assertEqual(caught.exception.reason, "READ_RESULT_COUNT")
        self.assertIn("2", str(caught.exception))
        self.assertEqual(svc.project_row_read_exchange(4223, request_handle=3)["chunk_count"], 1)

    def test_read_exchange_refuses_a_lost_value(self):
        """A reassembled Read that returns no value is corruption; the guard names both sides."""
        def emptied(chunks, *, maximum_chunk=svc.DEFAULT_MAXIMUM_CHUNK, body_struct=None):
            out = _real_decode_chunks(chunks, maximum_chunk=maximum_chunk, body_struct=body_struct)
            out["body"]["results"][0]["value"] = None
            return out

        with patch.object(svc, "decode_chunks", side_effect=emptied):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.project_row_read_exchange(4223)
        self.assertEqual(caught.exception.reason, "READ_VALUE_NOT_PRESERVED")
        self.assertIn("4223", str(caught.exception))

    def test_read_exchange_refuses_a_changed_severity(self):
        """Framing may not move a value's quality class between the projection and the Read result."""
        def degraded(chunks, *, maximum_chunk=svc.DEFAULT_MAXIMUM_CHUNK, body_struct=None):
            out = _real_decode_chunks(chunks, maximum_chunk=maximum_chunk, body_struct=body_struct)
            out["body"]["results"][0]["status"] = {"class": "uncertain"}
            return out

        with patch.object(svc, "decode_chunks", side_effect=degraded):
            with self.assertRaises(OpcuaRefusal) as caught:
                svc.project_row_read_exchange(4223, "valid")
        self.assertEqual(caught.exception.reason, "READ_QUALITY_NOT_PRESERVED")
        self.assertIn("severity class", str(caught.exception))
        self.assertEqual(svc.project_row_read_exchange(4223, "valid")["decoded_result"]["status"]["class"],
                         "good")

    def test_ceiling_reports_what_it_decided_and_under_which_label(self):
        """The ceiling block is labelled, so a reader cannot take it for a fresh admission.

        ``LEDGER_CEILING_AS_COMMITTED`` is the scope label of that report, not a refusal token; pinning the
        literal here is what keeps the label from being quietly widened into something that reads as graded.
        """
        ceiling = svc.ledger_ceiling()
        self.assertEqual(ceiling["scope"], "LEDGER_CEILING_AS_COMMITTED")
        self.assertIn("bound row", ceiling["note"])
        self.assertIn("normative admission", ceiling["note"])
        self.assertEqual(ceiling["decided_on_row"], svc.ROW_ID)
        self.assertEqual(ceiling["status"], "REFUSED")

    def test_ledger_still_holds_the_ceiling(self):
        ceiling = svc.ledger_ceiling()
        self.assertEqual(ceiling["row_evidence_tier"], "DECLARATION")
        self.assertEqual(ceiling["row_binding_surface"], "ABSENT")
        self.assertFalse(ceiling["implementation_present"])
        self.assertEqual(ceiling["status"], "REFUSED")
        self.assertEqual(ceiling["reason"], "INTEROP_UNSUPPORTED")
        self.assertEqual(ceiling["decided_on_row"], "E6I-11-OPC-UA")

    def test_the_evidence_row_does_not_regrade_the_binding_it_evidences(self):
        """The tuple is admitted; the row this codec is keyed to is not. Both are reported.

        Added 2026-12-30 after wave A recorded ``E6I-S-OPC-UA-FWD`` for the same tuple: an
        implementation that asked the ledger one question about a tuple with two rows got the
        evidence row's answer and printed ADMITTED. That is the over-claim shape this pins shut.
        """
        ceiling = svc.ledger_ceiling()
        self.assertEqual(ceiling["tuple_status"], "ADMITTED")
        self.assertEqual(ceiling["tuple_row_id"], "E6I-S-OPC-UA-FWD")
        self.assertEqual(ceiling["tuple_evidence_tier"], "SYNTHETIC_EXCHANGE")
        self.assertEqual(ceiling["status"], "REFUSED",
                         "the bound row's ceiling must not follow the evidence row upward")
        self.assertNotEqual(ceiling["row_id"], ceiling["tuple_row_id"])
        self.assertTrue(ceiling["missing_authority"])
        self.assertIn("transport", ceiling["missing_authority"])
        self.assertTrue(ceiling["row_scope_limitation"],
                        "the register's own words for why the row stays declared and unperformed")

    def test_ceiling_reports_a_refused_tuple_without_inventing_an_admission(self):
        """The tuple-level fields stay honest when the ledger admits nothing for the tuple."""
        with patch.object(svc, "require_admitted",
                          side_effect=InteropRefusal("FORWARD_REFUSED", "no forward rule",
                                                    "an Edition 6 forward projection rule")):
            ceiling = svc.ledger_ceiling()
        self.assertEqual(ceiling["tuple_status"], "REFUSED")
        self.assertEqual(ceiling["tuple_reason"], "FORWARD_REFUSED")
        self.assertIsNone(ceiling["tuple_row_id"])
        self.assertIsNone(ceiling["tuple_evidence_tier"])
        self.assertEqual(ceiling["status"], "REFUSED")


class NodeIdDecodingBridge(unittest.TestCase):
    """The primitives are reachable through the service module without a second codec."""

    def test_service_reexports_are_the_same_objects(self):
        self.assertIs(svc.OpcuaRefusal, OpcuaRefusal)
        self.assertIs(svc.Cursor, Cursor)
        self.assertIs(svc.node_id, node_id)
        self.assertEqual(minimal_node_id_encoding(node_id(0, 4)), "two_byte")
        self.assertEqual(decode_node_id(Cursor(encode_node_id(node_id(0, 4))))[0]["identifier"], 4)

    def test_two_byte_decoded_through_the_service_reexports(self):
        record, report = decode_node_id(Cursor(encode_node_id(node_id(0, 4))))
        self.assertEqual(record["encoding"], "two_byte")
        self.assertTrue(report["minimal"])
        self.assertEqual(report["namespace_index_width"], "implicit_zero")


class OctetSession(unittest.TestCase):
    """The chunk framing read back off a byte pipe, which is all the transport this module claims.

    Scope, stated because it is the limit of the claim: ``socket.socketpair()`` is an in-process octet
    stream, not an OPC UA endpoint. Nothing here performs a handshake, and no secure channel, token
    exchange or session exists -- ``decode_chunks`` says so in its own report.
    """

    @staticmethod
    def _read_message(source: bytes, maximum_chunk: int) -> list:
        """Cut a stream into messages using only the header fields, the way a reader must."""
        chunks = []
        offset = 0
        while offset < len(source):
            header = svc.parse_chunk_header(source[offset:offset + svc.CHUNK_HEADER_BYTES])
            following = header["message_size"] - offset - svc.CHUNK_HEADER_BYTES
            payload = (maximum_chunk if header["chunk_type"] == "A" else following)
            chunks.append(source[offset:offset + svc.CHUNK_HEADER_BYTES + payload])
            offset += svc.CHUNK_HEADER_BYTES + payload
        return chunks

    def test_stream_framing_round_trips_through_a_socketpair(self):
        body = svc.encode_struct("read_response", svc.read_response(
            request_handle=12, data_values=[{"status": 0, "source_timestamp": TICKS_2000,
                                             "value": {"value": 4223, "type_name": "UInt16"}}]))
        framed = svc.encode_chunks(body, channel_id=1, token_id=2, request_id=12, maximum_chunk=8)
        writer, reader = socket.socketpair()
        try:
            writer.settimeout(5)
            reader.settimeout(5)
            for chunk in framed["chunks"]:
                writer.sendall(chunk)
            writer.shutdown(socket.SHUT_WR)
            stream = bytearray()
            while True:
                piece = reader.recv(4096)
                if not piece:
                    break
                stream += piece
        finally:
            writer.close()
            reader.close()
        stream = bytes(stream)
        self.assertEqual(len(stream), framed["message_size"])
        chunks = self._read_message(stream, 8)
        self.assertEqual(chunks, framed["chunks"])
        back = svc.decode_chunks(chunks, maximum_chunk=8, body_struct="read_response")
        self.assertEqual(bytes.fromhex(back["body_hex"]), body)
        self.assertEqual(back["body"]["results"][0]["value"]["value"], 4223)
        self.assertEqual(back["body"]["results"][0]["status"]["class"], "good")
        self.assertEqual((back["tag"], back["channel_id"], back["token_id"], back["request_id"]),
                         ("MSG", 1, 2, 12))
        self.assertEqual(back["chunk_count"], framed["chunk_count"])
        self.assertEqual(back["secure_channel"], "NOT_IMPLEMENTED")

    def test_a_message_cut_short_on_the_pipe_refuses(self):
        """A half-delivered message is a refusal, not a short body: the size law is what catches it."""
        framed = svc.encode_chunks(b"payload of some size", maximum_chunk=8)
        truncated = b"".join(framed["chunks"])[:-1]
        with self.assertRaises(OpcuaRefusal) as caught:
            svc.decode_chunks(self._read_message(truncated, 8), maximum_chunk=8)
        self.assertEqual(caught.exception.reason, "CHUNK_SIZE_LIES")
        self.assertIn(str(framed["message_size"]), str(caught.exception))
        self.assertIn(str(framed["message_size"] - 1), str(caught.exception))


if __name__ == "__main__":
    unittest.main()
