# SPDX-License-Identifier: Apache-2.0
"""Tests for the ZARC OPC UA built-in type binary primitives.

Every byte vector below is written out from the published encoding rules by hand in this file, so the
codec is pinned to a layout rather than merely agreeing with itself. The module's own scope limitation
carries into here: no OPC UA stack, server, client or SDK validated these bytes, and nothing in this
suite is a security model, a transport, or evidence of target behavior.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import struct
import unittest

from engineering.simulation.oaif6_opcua_binary import (
    CLASS_QUALITIES, EPOCH_TICKS, MAX_BYTES_STRING, MAX_DIMENSIONS, MAX_STRING_BYTES, MAX_TICKS,
    OpcuaRefusal, STATUS_CLASSES, Cursor, assert_status_class, classify_status, decode_expanded_node_id,
    decode_guid, decode_localized_text, decode_node_id, decode_qualified_name, decode_scalar,
    encode_array, encode_byte_string, encode_datetime, encode_element, encode_expanded_node_id,
    encode_guid, encode_localized_text, encode_node_id, encode_qualified_name, encode_scalar, encode_string,
    encode_variant, iso_from_ticks, minimal_node_id_encoding, node_id, parse_node_id, quality_status,
    read_variant, ticks_from_unix, unix_from_ticks, variant_bytes,
)

#: The two ``ARRAY_DIMENSION_*`` decode guards sit in the middle of a well-formed Variant byte stream, so
#: the builder here writes the same layout ``encode_array`` writes -- type-id byte, element count, elements,
#: dimension count, dimensions -- and only the field under test is wrong. Nothing is truncated: when the
#: guard fires it is that guard and not a shorter buffer.
def uint16_array_variant(dimension_count, dimensions):
    body = struct.pack("<i", 2) + struct.pack("<HH", 1, 2)
    body += struct.pack("<i", dimension_count)
    body += b"".join(struct.pack("<i", d) for d in dimensions)
    return bytes([0x05 | 0x80 | 0x40]) + body

#: The shapes the ExpandedNodeId mask law is about. ``encode_expanded_node_id`` refuses to write a server
#: index on the two forms that carry no UInt32 namespace, so those bytes never come from this codec -- but a
#: peer may still send them. ``frame_expanded`` reproduces that function's byte layout *without* its
#: server-index guard, which is exactly what a non-conforming peer's message looks like; the accepted shapes
#: are asserted byte-identical to the encoder's own output, so the helper cannot drift from the layout.
URI_TEXT = "urn:zarc-labs:oaif6:synthetic"
SERVER_INDEX = 3
HAS_URI = 0x80
HAS_SERVER = 0x40
NO_UINT32_NAMESPACE_FORMS = ("two_byte", "four_byte")
EXPANDED_FORM_SAMPLES = (
    ("two_byte", node_id(0, 5)), ("four_byte", node_id(2, 300)), ("numeric", node_id(1, 65792)),
    ("string", node_id(2, "Zarc.Sample", "string")),
    ("guid", node_id(3, "00112233-4455-6677-8899-aabbccddeeff", "guid")),
    ("opaque", node_id(4, b"\x01\x02", "opaque")))


def frame_expanded(inner, with_uri, with_server):
    """ExpandedNodeId bytes for one NodeId record and mask-bit pair, built without the module's guard."""
    body = encode_node_id(inner)
    mask = (HAS_URI if with_uri else 0) | (HAS_SERVER if with_server else 0)
    tail = (encode_string(URI_TEXT) if with_uri else b"")
    tail += struct.pack("<I", SERVER_INDEX) if with_server else b""
    return bytes([body[0] | mask]) + body[1:] + tail


def refusal_token(call):
    """The machine token a call refuses with, or ``None`` when it accepts the input."""
    try:
        call()
    except OpcuaRefusal as error:
        return error.reason
    return None


#: A hand-computed instant: 2000-01-01T00:00:00Z is 946684800 Unix seconds, and the epoch offset between
#: 1601-01-01 and 1970-01-01 is 369 years x 365 days + 89 leap days = 134774 days = 116444736000000000
#: 100-nanosecond ticks. Adding 946684800 x 10^7 gives the value asserted below.
UNIX_2000 = 946_684_800
TICKS_2000 = 125_911_584_000_000_000


class BuiltInScalarVectors(unittest.TestCase):
    """One exact byte vector per built-in type, in both directions."""

    def test_integer_widths_are_little_endian(self):
        self.assertEqual(encode_scalar("UInt16", 4223), bytes.fromhex("7f10"))
        self.assertEqual(decode_scalar("UInt16", bytes.fromhex("7f10")), 4223)
        self.assertEqual(encode_scalar("Int16", -2), bytes.fromhex("feff"))
        self.assertEqual(encode_scalar("Int32", -7), bytes.fromhex("f9ffffff"))
        self.assertEqual(encode_scalar("UInt32", 0xFFFFFFFF), bytes.fromhex("ffffffff"))
        self.assertEqual(encode_scalar("Byte", 0), b"\x00")
        self.assertEqual(encode_scalar("SByte", -128), b"\x80")
        self.assertEqual(encode_scalar("Int64", -1), bytes.fromhex("ffffffffffffffff"))
        self.assertEqual(encode_scalar("UInt64", 2**63), bytes.fromhex("0000000000000080"))
        self.assertEqual(decode_scalar("UInt64", bytes.fromhex("ffffffffffffffff")), 2**64 - 1)

    def test_boolean_law(self):
        self.assertEqual(encode_scalar("Boolean", True), b"\x01")
        self.assertEqual(encode_scalar("Boolean", False), b"\x00")
        self.assertEqual(decode_scalar("Boolean", b"\x01"), True)
        with self.assertRaises(OpcuaRefusal) as caught:
            decode_scalar("Boolean", b"\x02")
        self.assertEqual(caught.exception.reason, "BOOLEAN_VALUE_INVALID")

    def test_float_vectors(self):
        self.assertEqual(encode_scalar("Float", 0.5), bytes.fromhex("0000003f"))
        self.assertEqual(decode_scalar("Float", bytes.fromhex("0000003f")), 0.5)
        self.assertEqual(encode_scalar("Double", -1.5), bytes.fromhex("000000000000f8bf"))
        self.assertEqual(encode_scalar("Float", 0), bytes.fromhex("00000000"))
        with self.assertRaises(OpcuaRefusal) as caught:
            encode_scalar("Float", 0.1 + 0.2)
        self.assertEqual(caught.exception.reason, "PRECISION_LOSS")
        with self.assertRaises(OpcuaRefusal) as caught:
            encode_scalar("Double", float("inf"))
        self.assertEqual(caught.exception.reason, "VALUE_NOT_FINITE")

    def test_string_length_prefix_and_null(self):
        self.assertEqual(encode_scalar("String", "Zarc"), bytes.fromhex("040000005a617263"))
        self.assertEqual(encode_scalar("String", None), bytes.fromhex("ffffffff"))
        self.assertEqual(encode_scalar("String", ""), bytes.fromhex("00000000"))
        self.assertEqual(encode_scalar("String", "\u03a9"), bytes.fromhex("02000000cea9"))
        self.assertEqual(decode_scalar("String", bytes.fromhex("02000000cea9")), "\u03a9")
        self.assertEqual(decode_scalar("String", bytes.fromhex("ffffffff")), None)

    def test_byte_string_vectors(self):
        self.assertEqual(encode_scalar("ByteString", b"\x01\x02"), bytes.fromhex("020000000102"))
        self.assertEqual(encode_scalar("ByteString", None), bytes.fromhex("ffffffff"))
        self.assertEqual(decode_scalar("ByteString", bytes.fromhex("00000000")), b"")

    def test_status_code_vector(self):
        self.assertEqual(encode_scalar("StatusCode", 0x80010000), bytes.fromhex("00000180"))
        record = decode_scalar("StatusCode", bytes.fromhex("00000180"))
        self.assertEqual(record["class"], "bad")
        self.assertEqual(record["sub_code"], 1)
        self.assertEqual(record["severity"], 0b10)
        self.assertEqual(STATUS_CLASSES["bad"], 0x80000000)
        self.assertEqual(STATUS_CLASSES["uncertain"], 0x40000000)

    def test_guid_mixed_endian_exact_bytes(self):
        """The classic codec bug: the first three components are little-endian, the last two are not."""
        raw = encode_guid("00112233-4455-6677-8899-aabbccddeeff")
        self.assertEqual(raw, bytes.fromhex("33221100554477668899aabbccddeeff"))
        self.assertEqual(raw[:4], b"\x33\x22\x11\x00")
        self.assertEqual(raw[4:6], b"\x55\x44")
        self.assertEqual(raw[6:8], b"\x77\x66")
        self.assertEqual(raw[8:], bytes.fromhex("8899aabbccddeeff"))
        self.assertEqual(decode_guid(raw), "00112233-4455-6677-8899-aabbccddeeff")

    def test_datetime_ticks_are_100ns_since_1601(self):
        self.assertEqual(encode_datetime(1_000_000_000), bytes.fromhex("00ca9a3b00000000"))
        self.assertEqual(encode_datetime(TICKS_2000), struct.pack("<q", TICKS_2000))
        self.assertEqual(ticks_from_unix(UNIX_2000), TICKS_2000)
        self.assertEqual(ticks_from_unix(0), EPOCH_TICKS)
        self.assertEqual(ticks_from_unix(1, 1), EPOCH_TICKS + 10_000_010)
        self.assertEqual(unix_from_ticks(TICKS_2000), (UNIX_2000, 0))
        self.assertEqual(iso_from_ticks(EPOCH_TICKS), "1970-01-01T00:00:00.0000000Z")
        self.assertEqual(iso_from_ticks(TICKS_2000), "2000-01-01T00:00:00.0000000Z")
        aware = datetime(2000, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=123_456)
        self.assertEqual(decode_scalar("DateTime", encode_datetime(aware)), TICKS_2000 + 1_234_560)

    def test_opcua_epoch_offset(self):
        """The offset is re-derived from calendar days here, not copied from the module's constant."""
        days = 369 * 365 + 89
        self.assertEqual(days, 134_774)
        self.assertEqual(days * 86_400 * 10_000_000, EPOCH_TICKS)

    def test_localized_text_and_qualified_name_masks(self):
        self.assertEqual(encode_localized_text(), b"\x00")
        self.assertEqual(encode_localized_text(text="sample"),
                         bytes.fromhex("020600000073616d706c65"))
        both = encode_localized_text("zarc", "sample")
        self.assertEqual(both[0], 0x03)
        record = decode_localized_text(Cursor(both))
        self.assertEqual((record["locale"], record["text"]), ("zarc", "sample"))
        self.assertEqual(encode_qualified_name(2, "speed"), bytes.fromhex("0200050000007370656564"))
        self.assertEqual(decode_qualified_name(Cursor(bytes.fromhex("0200050000007370656564"))),
                         {"namespace": 2, "name": "speed"})
        with self.assertRaises(OpcuaRefusal) as caught:
            decode_localized_text(Cursor(bytes.fromhex("04")))
        self.assertEqual(caught.exception.reason, "LOCALIZED_TEXT_MASK_UNKNOWN")


class NodeIdForms(unittest.TestCase):
    """Five encodings, the minimality law on both sides, and the null refusal."""

    def test_two_byte_form(self):
        self.assertEqual(encode_node_id(node_id(0, 2)), bytes.fromhex("0002"))

    def test_four_byte_form(self):
        self.assertEqual(encode_node_id(node_id(2, 2)), bytes.fromhex("01020200"))
        self.assertEqual(encode_node_id(node_id(255, 65535)), bytes.fromhex("01ffffff"))

    def test_numeric_form(self):
        self.assertEqual(encode_node_id(node_id(1, 65792)), bytes.fromhex("020100000000010100"))
        self.assertEqual(minimal_node_id_encoding(node_id(1, 65792)), "numeric")

    def test_string_form(self):
        self.assertEqual(encode_node_id(node_id(3, "abc", "string")), bytes.fromhex("030300000003000000616263"))

    def test_guid_form(self):
        self.assertEqual(encode_node_id(node_id(4, "00112233-4455-6677-8899-aabbccddeeff", "guid")),
                         bytes.fromhex("0404000000") + bytes.fromhex("33221100554477668899aabbccddeeff"))

    def test_opaque_form(self):
        self.assertEqual(encode_node_id(node_id(5, b"\x01\x02", "opaque")),
                         bytes.fromhex("0505000000020000000102"))

    def test_smallest_legal_encoding_is_chosen(self):
        self.assertEqual(minimal_node_id_encoding(node_id(0, 255)), "two_byte")
        self.assertEqual(minimal_node_id_encoding(node_id(0, 256)), "four_byte")
        self.assertEqual(minimal_node_id_encoding(node_id(256, 256)), "numeric")
        with self.assertRaises(OpcuaRefusal) as caught:
            encode_node_id(node_id(0, 2), encoding="numeric")
        self.assertEqual(caught.exception.reason, "NODE_ID_NOT_MINIMAL")

    def test_non_minimal_encoding_decodes_and_reports(self):
        record, report = decode_node_id(Cursor(bytes.fromhex("020000000002000000")))
        self.assertEqual((record["namespace"], record["identifier"]), (0, 2))
        self.assertEqual(report["encoding"], "numeric")
        self.assertFalse(report["minimal"])
        self.assertEqual(report["minimal_encoding"], "two_byte")

    def test_unknown_node_id_encoding_byte(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            decode_node_id(Cursor(b"\x06\x00\x00\x00\x00"))
        self.assertEqual(caught.exception.reason, "NODE_ID_ENCODING_UNKNOWN")

    def test_null_node_id_refuses(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            node_id(0, 0)
        self.assertEqual(caught.exception.reason, "NODE_ID_NULL")
        record, report = decode_node_id(Cursor(bytes.fromhex("0000")))
        self.assertEqual(record["identifier"], 0)
        self.assertTrue(report["null_identifier"])

    def test_textual_grammar_parses(self):
        self.assertEqual(parse_node_id("ns=1;i=2")["identifier"], 2)
        self.assertEqual(parse_node_id("ns=1;i=2")["namespace"], 1)
        self.assertEqual(parse_node_id("i=84")["namespace"], 0)
        self.assertEqual(parse_node_id("ns=2;s=Zarc.Sample")["id_type"], "string")
        self.assertEqual(parse_node_id("ns=2;b=AQI=")["identifier"], b"\x01\x02")
        with self.assertRaises(OpcuaRefusal) as caught:
            parse_node_id("ns=1;x=2")
        self.assertEqual(caught.exception.reason, "NODE_ID_TEXT_INVALID")
        with self.assertRaises(OpcuaRefusal) as caught:
            parse_node_id("ns=1;b=not base64!!")
        self.assertEqual(caught.exception.reason, "NODE_ID_OPAQUE_BASE64")

    def test_expanded_node_id_masks(self):
        record = {"node_id": node_id(1, 65792), "namespace_uri": "urn:zarc-labs:oaif6:synthetic",
                  "server_index": 3}
        encoded = encode_expanded_node_id(record)
        self.assertEqual(encoded[0] & 0xC0, 0xC0)
        decoded = decode_expanded_node_id(Cursor(encoded))
        self.assertEqual(decoded["namespace_uri"], "urn:zarc-labs:oaif6:synthetic")
        self.assertEqual(decoded["server_index"], 3)
        self.assertEqual(decoded["node_id"]["identifier"], 65792)
        with self.assertRaises(OpcuaRefusal) as caught:
            encode_expanded_node_id({"node_id": node_id(2, 2), "server_index": 1})
        self.assertEqual(caught.exception.reason, "SERVER_INDEX_FORM_UNSUPPORTED")


class VariantAndArrayLaw(unittest.TestCase):
    """Type-id byte, array bit, dimension bit, and the null/empty distinction."""

    def test_scalar_variant_tag_and_body(self):
        self.assertEqual(variant_bytes(4223, "uint16"), bytes.fromhex("057f10"))
        self.assertEqual(read_variant(bytes.fromhex("057f10"))["type_name"], "UInt16")
        self.assertEqual(variant_bytes(True, "bool"), bytes.fromhex("0101"))
        self.assertEqual(variant_bytes("hi", "string"), bytes.fromhex("0c020000006869"))

    def test_array_flag(self):
        self.assertEqual(variant_bytes([1, 2], "UInt16"), bytes.fromhex("850200000001000200"))
        self.assertEqual(read_variant(bytes.fromhex("850200000001000200"))["value"], [1, 2])

    def test_empty_array_is_not_null_array(self):
        empty = variant_bytes([], "UInt16")
        null = variant_bytes(None, "UInt16", array=True)
        self.assertEqual(empty, bytes.fromhex("8500000000"))
        self.assertEqual(null, bytes.fromhex("85ffffffff"))
        self.assertEqual(read_variant(empty)["value"], [])
        self.assertFalse(read_variant(empty)["null"])
        self.assertTrue(read_variant(null)["null"])
        self.assertIsNone(read_variant(null)["value"])

    def test_two_dimensional_variant_round_trip(self):
        raw = variant_bytes([1, 2, 3, 4], "UInt16", dimensions=(2, 2))
        self.assertEqual(raw, bytes.fromhex("c504000000") + bytes.fromhex("0100020003000400")
                         + bytes.fromhex("020000000200000002000000"))
        record = read_variant(raw)
        self.assertEqual(record["value"], [1, 2, 3, 4])
        self.assertEqual(record["dimensions"], (2, 2))
        self.assertTrue(record["is_array"])

    def test_dimensions_must_match_element_count(self):
        corrupt = (bytes.fromhex("c504000000") + bytes.fromhex("0100020003000400")
                   + bytes.fromhex("020000000200000003000000"))
        with self.assertRaises(OpcuaRefusal) as caught:
            read_variant(corrupt)
        self.assertEqual(caught.exception.reason, "ARRAY_DIMENSION_PRODUCT")
        with self.assertRaises(OpcuaRefusal) as caught:
            variant_bytes([1, 2], "UInt16", dimensions=(3, 2))
        self.assertEqual(caught.exception.reason, "ARRAY_DIMENSION_PRODUCT")

    def test_null_scalar_and_dimensions_on_scalar_refuse(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            variant_bytes(None, "UInt16")
        self.assertEqual(caught.exception.reason, "VARIANT_NULL_SCALAR")
        self.assertEqual(variant_bytes(None, "String"), bytes.fromhex("0cffffffff"))
        with self.assertRaises(OpcuaRefusal) as caught:
            variant_bytes(7, "UInt16", dimensions=(1, 1))
        self.assertEqual(caught.exception.reason, "VARIANT_DIMENSION_ON_SCALAR")
        with self.assertRaises(OpcuaRefusal) as caught:
            read_variant(bytes.fromhex("c5ffffffff020000000200000002000000"))
        self.assertEqual(caught.exception.reason, "ARRAY_NULL_WITH_DIMENSIONS")

    def test_unknown_type_id_refuses(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            read_variant(bytes.fromhex("2302000000"))
        self.assertEqual(caught.exception.reason, "VARIANT_TYPE_ID_UNKNOWN")
        self.assertEqual(read_variant(b"\x00")["null"], True)
        with self.assertRaises(OpcuaRefusal) as caught:
            read_variant(bytes.fromhex("90"))
        self.assertEqual(caught.exception.reason, "TYPE_CODEC_ABSENT")

    def test_datatypes_without_a_builtin_encoding_refuse(self):
        for name in ("float16", "duration", "void", "XmlElement", "DiagnosticInfo", "Structure"):
            with self.assertRaises(OpcuaRefusal) as caught:
                variant_bytes(1, name)
            self.assertEqual(caught.exception.reason, "DATATYPE_UNSUPPORTED")
            self.assertIn(name, str(caught.exception))

    def test_identified_types_without_a_codec_refuse(self):
        from engineering.simulation.oaif6_opcua_binary import SCALAR_DECODERS
        self.assertNotIn("XmlElement", SCALAR_DECODERS)
        with self.assertRaises(OpcuaRefusal) as caught:
            read_variant(bytes.fromhex("10"))
        self.assertEqual(caught.exception.reason, "TYPE_CODEC_ABSENT")
        with self.assertRaises(OpcuaRefusal) as caught:
            encode_element("XmlElement", "x")
        self.assertEqual(caught.exception.reason, "DATATYPE_UNSUPPORTED")


class MalformedInputRefusals(unittest.TestCase):
    """Truncation, length overruns, bad UTF-8, leftover bytes and out-of-range values."""

    def test_truncated_field_refuses(self):
        for raw in (bytes.fromhex("040000005a6172"), bytes.fromhex("0501"), b"", bytes.fromhex("7f")):
            with self.assertRaises(OpcuaRefusal) as caught:
                decode_scalar("String", raw)
            self.assertEqual(caught.exception.reason, "BUFFER_TRUNCATED")

    def test_length_past_buffer_refuses(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            decode_scalar("String", struct.pack("<i", 4_000) + b"short")
        self.assertEqual(caught.exception.reason, "BUFFER_TRUNCATED")
        with self.assertRaises(OpcuaRefusal) as caught:
            decode_scalar("ByteString", struct.pack("<i", 10_000_000) + b"x")
        self.assertEqual(caught.exception.reason, "BUFFER_TRUNCATED")
        with self.assertRaises(OpcuaRefusal) as caught:
            read_variant(bytes.fromhex("85") + struct.pack("<i", 10_000_000))
        self.assertEqual(caught.exception.reason, "ARRAY_LENGTH_BOUNDS")
        with self.assertRaises(OpcuaRefusal) as caught:
            decode_scalar("String", struct.pack("<i", -5) + b"x")
        self.assertEqual(caught.exception.reason, "STRING_LENGTH_NEGATIVE")

    def test_invalid_utf8_refuses(self):
        for body in ("ffd8", "edbfa0", "c328", "f5808080"):
            with self.assertRaises(OpcuaRefusal) as caught:
                decode_scalar("String", struct.pack("<i", len(body) // 2) + bytes.fromhex(body))
            self.assertEqual(caught.exception.reason, "STRING_NOT_UTF8")

    def test_trailing_bytes_refuse(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            decode_scalar("UInt16", bytes.fromhex("7f1000"))
        self.assertEqual(caught.exception.reason, "BYTES_REMAINING")
        with self.assertRaises(OpcuaRefusal) as caught:
            read_variant(bytes.fromhex("057f10ff"))
        self.assertEqual(caught.exception.reason, "BYTES_REMAINING")

    def test_range_and_type_refusals(self):
        cases = (("VALUE_OUT_OF_RANGE", lambda: encode_scalar("UInt16", 65536)),
                 ("VALUE_OUT_OF_RANGE", lambda: encode_scalar("UInt16", -1)),
                 ("VALUE_OUT_OF_RANGE", lambda: encode_scalar("UInt32", 2**32)),
                 ("VALUE_NOT_INTEGER", lambda: encode_scalar("UInt32", "7")),
                 ("VALUE_NOT_BYTES", lambda: encode_scalar("ByteString", "text")),
                 ("VALUE_NOT_STRING", lambda: encode_scalar("String", 7)),
                 ("GUID_TEXT_INVALID", lambda: encode_guid("00112233445566778899aabbccddeeff")),
                 ("VALUE_NOT_BOOLEAN", lambda: encode_scalar("Boolean", 1)),
                 ("DATETIME_OUT_OF_RANGE", lambda: encode_datetime(-1)),
                 ("NODE_ID_FORM_UNKNOWN", lambda: encode_node_id(node_id(0, 2), encoding="wide_byte")))
        for reason, call in cases:
            with self.assertRaises(OpcuaRefusal) as caught:
                call()
            self.assertEqual(caught.exception.reason, reason)

    def test_naive_datetime_refuses(self):
        with self.assertRaises(OpcuaRefusal) as caught:
            encode_datetime(datetime(2000, 1, 1))
        self.assertEqual(caught.exception.reason, "DATETIME_NAIVE")

    def test_status_code_law(self):
        self.assertEqual(classify_status(0x00000000)["class"], "good")
        self.assertEqual(classify_status(0x40000000)["class"], "uncertain")
        self.assertEqual(classify_status(0x80000000)["class"], "bad")
        for reason, value in (("STATUS_SEVERITY_RESERVED", 0xC0000000),
                              ("STATUS_AUTO_BITS_SET", 0x10000000),
                              ("STATUS_NAMESPACE_NONZERO", 0x00000005),
                              ("STATUS_NOT_UINT32", 2**32),
                              ("STATUS_NOT_UINT32", -1)):
            with self.assertRaises(OpcuaRefusal) as caught:
                classify_status(value)
            self.assertEqual(caught.exception.reason, reason)
        with self.assertRaises(OpcuaRefusal) as caught:
            assert_status_class(0x80010000, "valid")
        self.assertEqual(caught.exception.reason, "STATUS_SEVERITY_MISMATCH")
        self.assertEqual(quality_status("valid")["class"], "good")
        self.assertEqual(quality_status("stale")["code"], 0x40000000)
        self.assertEqual(CLASS_QUALITIES["bad"], "invalid")


class RefusalTokenPin(unittest.TestCase):
    """Shared shape: drive one guard, name its token, name the operand in its detail.

    A refusal asserted only as "something raised" would still pass if a guard were swapped for its
    neighbour, so every pin below checks the machine token and a substring of the detail that only that
    site produces.
    """

    def pin(self, token, operand, call):
        with self.assertRaises(OpcuaRefusal) as caught:
            call()
        self.assertEqual(caught.exception.reason, token)
        self.assertIn(operand, str(caught.exception))


class CursorBoundsRefusals(RefusalTokenPin):
    """The reader's own guards: input type, start offset, take count."""

    def test_cursor_requires_bytes_not_text(self):
        self.pin("INPUT_NOT_BYTES", "encoded input is str", lambda: Cursor("057f10"))

    def test_read_variant_rejects_a_text_input(self):
        """The other ``INPUT_NOT_BYTES`` site: the Variant entry point checks before it builds a Cursor."""
        self.pin("INPUT_NOT_BYTES", "Variant input is str", lambda: read_variant("857f10"))

    def test_cursor_start_offset_outside_buffer_refuses(self):
        self.pin("CURSOR_POSITION", "start offset 5", lambda: Cursor(b"abc", 5))

    def test_take_of_a_negative_count_refuses(self):
        self.pin("TAKE_COUNT", "cannot take -1 bytes", lambda: Cursor(b"abcd").take(-1))


class AllocationBoundRefusals(RefusalTokenPin):
    """Lengths a peer declares, and lengths this side is asked to write, are bounded before allocation."""

    def test_string_over_the_allocation_bound_refuses(self):
        oversized = "z" * (MAX_STRING_BYTES + 1)
        self.pin("STRING_TOO_LONG", f"{MAX_STRING_BYTES + 1} UTF-8 bytes",
                 lambda: encode_string(oversized))

    def test_byte_string_over_the_allocation_bound_refuses(self):
        oversized = b"x" * (MAX_BYTES_STRING + 1)
        self.pin("BYTE_STRING_TOO_LONG", f"{MAX_BYTES_STRING + 1} bytes",
                 lambda: encode_byte_string(oversized))

    def test_byte_string_negative_length_other_than_the_null_marker_refuses(self):
        """-1 is null; -2 is a malformed stream, and reading it as null would invent an absent value."""
        self.pin("BYTE_STRING_LENGTH_NEGATIVE", "ByteString length -2",
                 lambda: decode_scalar("ByteString", struct.pack("<i", -2)))

    def test_guid_decoder_refuses_a_short_or_long_field(self):
        self.pin("GUID_WIDTH", "needs 16 bytes, got 15", lambda: decode_guid(b"\x00" * 15))

    def test_guid_encoder_refuses_bytes_that_are_already_packed(self):
        """The encoder takes the 8-4-4-4-12 text only; accepting packed bytes would double-encode them."""
        self.pin("VALUE_NOT_GUID", "is bytes; expected the 8-4-4-4-12 text form",
                 lambda: encode_guid(b"00112233-4455-6677-8899-aabbccddeeff"))


class NodeIdConstructionRefusals(RefusalTokenPin):
    """Each identifier kind of ``node_id`` has its own type law, and each refusal names the offender."""

    def test_namespace_index_must_be_a_uint32(self):
        self.pin("NAMESPACE_OUT_OF_RANGE", "namespace index 4294967296", lambda: node_id(2 ** 32, 5))

    def test_unknown_identifier_kind_refuses(self):
        self.pin("NODE_ID_KIND_UNKNOWN", "'binary'", lambda: node_id(1, 2, "binary"))

    def test_numeric_identifier_must_be_a_uint32(self):
        self.pin("NODE_ID_NUMERIC_RANGE", "identifier -1", lambda: node_id(1, -1, "numeric"))

    def test_string_identifier_rejects_a_number(self):
        self.pin("NODE_ID_STRING_TYPE", "identifier 7 is int", lambda: node_id(1, 7, "string"))

    def test_guid_identifier_rejects_raw_bytes(self):
        """The guid form takes the 8-4-4-4-12 text, not the 16 packed bytes; confusing them is the bug."""
        self.pin("NODE_ID_GUID_TYPE", "is bytes",
                 lambda: node_id(1, b"\x00" * 16, "guid"))

    def test_opaque_identifier_rejects_text(self):
        self.pin("NODE_ID_OPAQUE_TYPE", "identifier 'abc' is str", lambda: node_id(1, "abc", "opaque"))


class NodeIdEncodingAndParsingRefusals(RefusalTokenPin):
    """The encoder's record-shape guard and the two guards on the textual grammar."""

    def test_encoder_refuses_a_record_it_did_not_build(self):
        """A hand-made dict without ``encoded`` would silently encode a missing identifier."""
        self.pin("NODE_ID_SHAPE", "{'id_type': 'numeric', 'namespace': 1}",
                 lambda: encode_node_id({"id_type": "numeric", "namespace": 1}))

    def test_parser_refuses_a_non_text_selector(self):
        self.pin("NODE_ID_TEXT_TYPE", "NodeId text 17 is int", lambda: parse_node_id(17))

    def test_parser_refuses_a_non_decimal_numeric_identifier(self):
        self.pin("NODE_ID_NUMERIC_INVALID", "'1.5'", lambda: parse_node_id("ns=1;i=1.5"))


class ExpandedNodeIdRefusals(RefusalTokenPin):
    """The two ExpandedNodeId guards that a caller can actually reach."""

    def test_expanded_record_without_a_node_id_refuses(self):
        self.pin("EXPANDED_NODE_ID_SHAPE", "{'namespace_uri': 'urn:zarc'}",
                 lambda: encode_expanded_node_id({"namespace_uri": "urn:zarc"}))

    def test_server_index_must_be_a_uint32(self):
        self.pin("SERVER_INDEX_OUT_OF_RANGE", "server index -1",
                 lambda: encode_expanded_node_id({"node_id": node_id(1, 65792), "server_index": -1}))


class ExpandedNodeIdMaskSymmetry(RefusalTokenPin):
    """The decode-side half of the server-index form law stated by ``encode_expanded_node_id``.

    The module says a server index is offered only on the forms carrying a UInt32 namespace and that "both
    refuse a server index instead of silently dropping it". Wave B measured that the decode side could not
    refuse anything: its guard's ``id_type == "numeric"`` disjunct holds for every tag that survives the
    NodeId body decode, so a sweep of all 256 first bytes produced zero ``EXPANDED_NODE_ID_MASK`` while
    0x40, 0x41 and 0xC0 decoded with a server index this codec refuses to emit. These pins give the guard a
    firing input and pin the symmetry in both directions.
    """

    def test_server_bit_on_the_two_byte_form_refuses(self):
        self.pin("EXPANDED_NODE_ID_MASK", "byte 0x40 sets the server-index bit on the two-byte",
                 lambda: decode_expanded_node_id(Cursor(frame_expanded(node_id(0, 5), False, True))))

    def test_server_bit_on_the_four_byte_form_refuses(self):
        self.pin("EXPANDED_NODE_ID_MASK", "byte 0x41 sets the server-index bit on the four-byte",
                 lambda: decode_expanded_node_id(Cursor(frame_expanded(node_id(2, 300), False, True))))

    def test_both_mask_bits_on_the_two_byte_form_refuse(self):
        """0xC0 is the shape wave B named: a numeric identifier coming back with server_index = 3."""
        self.pin("EXPANDED_NODE_ID_MASK", "byte 0xc0 sets the server-index bit on the two-byte",
                 lambda: decode_expanded_node_id(Cursor(frame_expanded(node_id(0, 5), True, True))))

    def test_the_uri_bit_alone_still_decodes_on_every_form(self):
        """Not a widening: the encoder offers the namespace URI on all six forms, so the decoder keeps it."""
        for label, inner in EXPANDED_FORM_SAMPLES:
            decoded = decode_expanded_node_id(Cursor(frame_expanded(inner, True, False)))
            self.assertEqual(decoded["namespace_uri"], URI_TEXT, label)
            self.assertIsNone(decoded["server_index"], label)

    def test_the_server_bit_still_decodes_on_the_uint32_namespace_forms(self):
        """The repair is targeted, not blunt: numeric, string, guid and opaque still ride with a server."""
        for label, inner in EXPANDED_FORM_SAMPLES[2:]:
            decoded = decode_expanded_node_id(Cursor(frame_expanded(inner, False, True)))
            self.assertEqual(decoded["server_index"], SERVER_INDEX, label)

    def test_the_decoder_refuses_exactly_the_shapes_the_encoder_refuses(self):
        """Twenty-four shapes: six minimal forms x the URI bit x the server bit, driven on both sides."""
        refused = []
        for label, inner in EXPANDED_FORM_SAMPLES:
            for uri_bit in (False, True):
                for server_bit in (False, True):
                    record = {"node_id": inner}
                    if uri_bit:
                        record["namespace_uri"] = URI_TEXT
                    if server_bit:
                        record["server_index"] = SERVER_INDEX
                    shape = f"{label} uri={uri_bit} server={server_bit}"
                    narrow = server_bit and label in NO_UINT32_NAMESPACE_FORMS
                    if narrow:
                        refused.append(shape)
                    self.assertEqual(refusal_token(lambda: encode_expanded_node_id(record)),
                                     "SERVER_INDEX_FORM_UNSUPPORTED" if narrow else None, shape)
                    self.assertEqual(refusal_token(lambda: decode_expanded_node_id(
                        Cursor(frame_expanded(inner, uri_bit, server_bit)))),
                        "EXPANDED_NODE_ID_MASK" if narrow else None, shape)
                    if not narrow:
                        self.assertEqual(encode_expanded_node_id(record),
                                         frame_expanded(inner, uri_bit, server_bit), shape)
        self.assertEqual(4, len(refused), f"the mask law fired on {refused}, not the four narrow shapes")


class DateTimeDomainRefusals(RefusalTokenPin):
    """The UA epoch laws: input kind, microsecond field, and the tick range on both read paths."""

    def test_datetime_encoder_refuses_a_float_instant(self):
        """A float second count is neither int ticks nor an aware datetime, and rounding it would be a lie."""
        self.pin("VALUE_NOT_DATETIME", "value 1.5 is float", lambda: encode_datetime(1.5))

    def test_unix_instant_must_be_an_integer_pair(self):
        self.pin("UNIX_INSTANT_NOT_INTEGER", "('100', 0)", lambda: ticks_from_unix("100"))

    def test_microsecond_field_range(self):
        self.pin("UNIX_MICROSECONDS_RANGE", "microsecond field 1000000", lambda: ticks_from_unix(0, 1_000_000))

    def test_ticks_above_the_int64_ceiling_refuse_on_the_unix_path(self):
        self.pin("TICKS_OUT_OF_RANGE", f"ticks {MAX_TICKS + 1} are outside",
                 lambda: unix_from_ticks(MAX_TICKS + 1))

    def test_negative_ticks_refuse_on_the_iso_path(self):
        """The same token, the sibling function: text rendering bounds the number on its own."""
        self.pin("TICKS_OUT_OF_RANGE", "ticks -1 are outside", lambda: iso_from_ticks(-1))


class ArrayDimensionRefusals(RefusalTokenPin):
    """Shape, count and range of the dimension block, on the encode side and on the decode side."""

    def test_dimensions_must_be_a_sequence(self):
        self.pin("ARRAY_DIMENSIONS_SHAPE", "dimensions '2,2'",
                 lambda: encode_array("UInt16", [1, 2], "2,2"))

    def test_dimension_count_bound_on_the_encode_side(self):
        count = MAX_DIMENSIONS + 1
        self.pin("ARRAY_DIMENSION_COUNT", f"{count} dimensions exceed the bound {MAX_DIMENSIONS}",
                 lambda: encode_array("UInt16", [1] * count, tuple([1] * count)))

    def test_dimension_count_bound_on_the_decode_side(self):
        """The peer's own count byte is bounded before the reader loops over it."""
        count = MAX_DIMENSIONS + 1
        self.pin("ARRAY_DIMENSION_COUNT", f"peer declares {count} dimensions",
                 lambda: read_variant(uint16_array_variant(count, [1] * count)))

    def test_dimension_range_on_the_encode_side(self):
        self.pin("ARRAY_DIMENSION_RANGE", "dimension 0 is not a positive length",
                 lambda: encode_array("UInt16", [1, 2], (0, 2)))

    def test_dimension_range_on_the_decode_side(self):
        self.pin("ARRAY_DIMENSION_RANGE", "dimension 0 is not positive",
                 lambda: read_variant(uint16_array_variant(1, [0])))


class VariantTagRefusals(RefusalTokenPin):
    """The type-id byte and its mask bits."""

    def test_null_type_id_cannot_claim_the_array_bit(self):
        """0x00 alone is the null Variant; 0x80 is a null type of an array, which has no meaning."""
        self.pin("VARIANT_NULL_ARRAY_TAG", "Variant tag 0x80", lambda: read_variant(bytes([0x80])))

    def test_variant_encoder_requires_a_type(self):
        self.pin("VARIANT_TYPE_REQUIRED", "built-in type identifier", lambda: encode_variant(None, None))

    def test_float_encoder_refuses_a_non_number(self):
        """A string that parses as a number is still not a number; coercing it invents a measurement."""
        self.pin("VALUE_NOT_NUMBER", "Float value '1.5' is str", lambda: encode_scalar("Float", "1.5"))


if __name__ == "__main__":
    unittest.main()
