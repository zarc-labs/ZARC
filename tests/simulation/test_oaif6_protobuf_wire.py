# SPDX-License-Identifier: Apache-2.0
"""Hand-computed protobuf wire vectors and refusal matrix for the ZARC Edition 6 codec.

Every expected byte string below is derived in the comment, not copied from the codec under test, so
the codec is pinned rather than self-consistent. Nothing here has been checked against ``protoc`` or a
real protobuf implementation: the repository has no ``.proto`` compiler, and the schemas are Python
field tables. That bounds the claim at SYNTHETIC_EXCHANGE (encode and round-trip against ZARC's own
reader), which is the ceiling ``SHARED.md`` puts on an in-process encode.
"""
import struct
import unittest
from decimal import Decimal
from unittest import mock

import engineering.simulation.oaif6_protobuf_wire as wire_module
from engineering.integration.oaif import edition6_interop_ledger
from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, catalogue_rows, conversion_factor, require_admitted,
)
from engineering.simulation.oaif6_protobuf_wire import (
    FIXED_SPECS, MAX_FIELD_NUMBER, MAX_SCHEMA_DEPTH, WIRE_LENGTH_DELIMITED, WIRE_VARINT,
    DecodedMessage, Field, MessageSchema, UnknownField, WireRefusal, _decode_element,
    decode_fixed_scalar, decode_message, decode_tag, decode_varint, decode_zigzag,
    edition6_protobuf_exchange, encode_message, encode_tag, encode_varint, encode_zigzag,
    packed_span, protobuf_schema_for, reencode_message, register_mapping_row, schema_depth,
    schema_from_table, encode_dropping_unknown, validate_field_number,
)

UINT32 = schema_from_table("u", [("v", 1, "uint32")])
STRING = schema_from_table("s", [("v", 2, "string")])
FLOAT = schema_from_table("f", [("v", 1, "float")])
TWO = schema_from_table("two", [("a", 1, "uint32"), ("b", 2, "uint32")])
#: The row shape ``protobuf_schema_for`` accepts, written here so a selector-only guard test proves
#: which field it is the selector law that fires and not the key or datatype law ahead of it.
PRO_ROW = {"target": "Protobuf", "edition": "Edition 6", "selector": "123", "member": "field",
           "datatype": "uint32", "unit": "1"}
#: The tuple the pinned Edition 6 register declares for this codec, transcribed from
#: ``contract/edition6/mappings.json`` (measured 2026-12-30). ``test_edition6_tuple_resolves_to_the_
#: register_row`` re-reads the corpus and refuses this literal the day it stops being what is filed.
REGISTERED_TUPLE = ("Protobuf", "proto3", "123")
#: Tuples that look plausible and are not in the register: the wrong edition, an unregistered field
#: number, another target's selector under this edition, and a reserved field number. Each must refuse
#: as an absent row rather than encode. ("Protobuf", "proto3", "19000") is the sharp one: the field
#: number law would also refuse it, and the register refusal must come first.
UNREGISTERED_TUPLES = (("Protobuf", "proto2", "123"), ("Protobuf", "proto3", "456"),
                       ("Sparkplug", "3.0.0", "vehicle/other"), ("Protobuf", "proto3", "19000"))


class OAIF6ProtobufWireTests(unittest.TestCase):
    """Base-128 varint, zigzag, fixed-width, length-delimited, nested and repeated legs."""

    def assert_refusal(self, token, call, *arguments, **keyword):
        with self.subTest(token=token):
            try:
                call(*arguments, **keyword)
            except WireRefusal as error:
                self.assertEqual(error.token, token, str(error))
            else:
                self.fail(f"{getattr(call, '__name__', call)} accepted input that must refuse {token}")

    def assert_refusal_names(self, token, operands, call, *arguments, **keyword):
        """Refuse with this token and name the operand in the detail, so a swapped token cannot pass.

        Returning the refusal lets a method pin the expectation text as well where the width or the
        bound is the substance of the law.
        """
        with self.subTest(token=token):
            try:
                call(*arguments, **keyword)
            except WireRefusal as error:
                self.assertEqual(error.token, token, str(error))
                for operand in operands:
                    self.assertIn(operand, error.detail,
                                  f"{token} detail {error.detail!r} does not name {operand!r}")
                return error
            self.fail(f"{getattr(call, '__name__', call)} accepted input that must refuse {token}")

    def test_varint_boundaries_exact_bytes(self):
        # One octet holds 0..127; each further octet adds seven bits, little-endian groups.
        cases = ((0, b"\x00"), (1, b"\x01"), (127, b"\x7f"), (128, b"\x80\x01"),
                 (150, b"\x96\x01"), (300, b"\xac\x02"), (16383, b"\xff\x7f"),
                 (16384, b"\x80\x80\x01"), (2097151, b"\xff\xff\x7f"), (2097152, b"\x80\x80\x80\x01"),
                 (268435455, b"\xff\xff\xff\x7f"), (268435456, b"\x80\x80\x80\x80\x01"),
                 # 300000000 = 1*2**28 + 15*2**21 + 6*2**14 + 70*2**7 + 0, so the groups read
                 # 0, 70, 6, 15, 1 -> 80 c6 86 8f 01 with the continuation bit on all but the last.
                 (300000000, b"\x80\xc6\x86\x8f\x01"),
                 # 2**32 - 1 is four all-ones groups plus the final group 0x0f.
                 (2**32 - 1, b"\xff\xff\xff\xff\x0f"),
                 (2**64 - 1, b"\xff" * 9 + b"\x01"))
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(encode_varint(value), expected)
                decoded, consumed = decode_varint(expected, 0)
                self.assertEqual((decoded, consumed), (value, len(expected)))
        # Octet counts at the boundaries the format is named for: 1, 2, 3, 4, 5 and the 64-bit maximum.
        self.assertEqual([len(encode_varint(v)) for v in (127, 128, 16384, 2097152, 268435456, 2**64 - 1)],
                         [1, 2, 3, 4, 5, 10])
        # An offset inside a longer buffer decodes just that tail.
        self.assertEqual(decode_varint(b"\x80\xc6\x86\x8f\x01", 1), (2343750, 5))

    def test_varint_refusals(self):
        self.assert_refusal("VARINT_TRUNCATED", decode_varint, b"\x80", 0)
        self.assert_refusal("VARINT_TRUNCATED", decode_varint, b"\x08\x80", 1)
        # Eleven groups cannot describe a 64-bit value.
        self.assert_refusal("VARINT_OVERFLOW", decode_varint, b"\xff" * 10 + b"\x01", 0)
        # A multi-octet varint never ends on a zero group; that spelling is padding.
        self.assert_refusal("VARINT_NON_CANONICAL", decode_varint, b"\x80\x00", 0)
        self.assert_refusal("VARINT_NON_CANONICAL", decode_varint, b"\xac\x82\x00", 0)
        self.assert_refusal("VALUE_RANGE", encode_varint, 2**64)
        self.assert_refusal("VALUE_RANGE", encode_varint, -1)
        self.assert_refusal("VALUE_TYPE", encode_varint, True)
        self.assert_refusal("INPUT_TYPE", decode_varint, "0801", 0)
        self.assert_refusal("INPUT_TYPE", decode_varint, b"\x01", 9)

    def test_zigzag_signed_vectors(self):
        # Zigzag maps 0, -1, 1, -2, 2 ... to 0, 1, 2, 3, 4 ...
        self.assertEqual([encode_zigzag(v, 32) for v in (0, -1, 1, -2, 2)], [0, 1, 2, 3, 4])
        self.assertEqual(encode_zigzag(-1234, 32), 2467)
        self.assertEqual(encode_varint(2467), b"\xa3\x13")
        self.assertEqual(encode_zigzag(-2**31, 32), 2**32 - 1)
        self.assertEqual(encode_zigzag(2**31 - 1, 32), 2**32 - 2)
        self.assertEqual(encode_zigzag(-2**63, 64), 2**64 - 1)
        for value, width in ((-1234, 32), (-2**31, 32), (2**31 - 1, 32), (0, 64), (-2**63, 64),
                             (2**63 - 1, 64)):
            with self.subTest(value=value, width=width):
                self.assertEqual(decode_zigzag(encode_zigzag(value, width), width), value)
        sint32 = schema_from_table("zi", [("v", 3, "sint32")])
        # Tag for field 3, wire type 0: (3 << 3) | 0 = 24 = 0x18, then the 2467 varint.
        self.assertEqual(encode_message(sint32, {"v": -1234}), b"\x18\xa3\x13")
        self.assertEqual(decode_message(sint32, b"\x18\xa3\x13").values, {"v": -1234})
        sint64 = schema_from_table("zl", [("v", 3, "sint64")])
        self.assertEqual(decode_message(sint64, encode_message(sint64, {"v": -2**63})).values, {"v": -2**63})
        self.assert_refusal("ZIGZAG_RANGE", encode_zigzag, 2**31, 32)
        self.assert_refusal("ZIGZAG_RANGE", decode_zigzag, 2**32, 32)
        self.assert_refusal("ZIGZAG_WIDTH", encode_zigzag, 1, 16)

    def test_signed_varint_negative_and_width(self):
        int32 = schema_from_table("i", [("v", 1, "int32")])
        # A negative int32/int64 travels as its 64-bit two's complement: -1 -> nine 0xff then 0x01.
        self.assertEqual(encode_message(int32, {"v": -1}), b"\x08" + b"\xff" * 9 + b"\x01")
        self.assertEqual(decode_message(int32, b"\x08" + b"\xff" * 9 + b"\x01").values, {"v": -1})
        uint32, uint64 = UINT32, schema_from_table("q", [("v", 1, "uint64")])
        self.assertEqual(encode_message(uint64, {"v": 2**64 - 1}), b"\x08" + b"\xff" * 9 + b"\x01")
        self.assert_refusal("VALUE_RANGE", encode_message, uint32, {"v": 2**32})
        self.assert_refusal("VALUE_RANGE", encode_message, int32, {"v": 2**31})
        self.assert_refusal("VALUE_RANGE", encode_message, int32, {"v": -2**31 - 1})
        # The same octets are out of range for a uint32 field, so the schema drives the check.
        self.assert_refusal("VALUE_RANGE", decode_message, uint32, b"\x08" + b"\xff" * 9 + b"\x01")

    def test_fixed_scalars_exact_bytes(self):
        fixed64 = schema_from_table("x", [("v", 1, "fixed64")])
        # Tag (1 << 3) | 1 = 0x09, then 0x1122334455667788 little-endian, i.e. byte-reversed.
        self.assertEqual(encode_message(fixed64, {"v": 0x1122334455667788}),
                         b"\x09\x88\x77\x66\x55\x44\x33\x22\x11")
        self.assertEqual(decode_message(fixed64, b"\x09\x88\x77\x66\x55\x44\x33\x22\x11").values,
                         {"v": 0x1122334455667788})
        fixed32 = schema_from_table("y", [("v", 1, "fixed32")])
        # Tag (1 << 3) | 5 = 0x0d, then 0xdeadbeef little-endian.
        self.assertEqual(encode_message(fixed32, {"v": 0xDEADBEEF}), b"\x0d\xef\xbe\xad\xde")
        self.assertEqual(decode_message(fixed32, b"\x0d\xef\xbe\xad\xde").values, {"v": 0xDEADBEEF})
        sfixed32 = schema_from_table("z", [("v", 1, "sfixed32")])
        self.assertEqual(encode_message(sfixed32, {"v": -2}), b"\x0d" + struct.pack("<i", -2))
        self.assertEqual(decode_message(sfixed32, b"\x0d" + struct.pack("<i", -2)).values, {"v": -2})
        double = schema_from_table("db", [("v", 7, "double")])
        # Tag (7 << 3) | 1 = 57 = 0x39; IEEE-754 binary64 of 1.0 is 3ff0000000000000 big-endian.
        self.assertEqual(encode_message(double, {"v": 1.0}), b"\x39\x00\x00\x00\x00\x00\x00\xf0\x3f")
        self.assertEqual(decode_message(double, encode_message(double, {"v": -2.5})).values, {"v": -2.5})
        single = schema_from_table("fl", [("v", 1, "float")])
        self.assertEqual(encode_message(single, {"v": 1.0}), b"\x0d\x00\x00\x80\x3f")
        self.assertEqual(decode_message(single, encode_message(single, {"v": 0.5})).values, {"v": 0.5})
        self.assert_refusal("TRUNCATED_FIXED", decode_message, fixed32, b"\x0d\x01\x02\x03")
        self.assert_refusal("TRUNCATED_FIXED", decode_message, fixed64, b"\x09\x01")
        self.assert_refusal("WIRE_TYPE_MISMATCH", decode_message, fixed64, b"\x0d\x01\x02\x03\x04")
        self.assert_refusal("WIRE_TYPE_MISMATCH", decode_message, fixed32, b"\x09" + b"\x00" * 8)
        self.assert_refusal("FIXED_VALUE_RANGE", encode_message, fixed32, {"v": 2**32})
        self.assert_refusal("FLOAT_NON_FINITE", encode_message, double, {"v": float("nan")})
        self.assert_refusal("FLOAT_VALUE_TYPE", encode_message, single, {"v": "1.0"})

    def test_length_delimited_and_nested_vectors(self):
        self.assertEqual(encode_message(STRING, {"v": "abc"}), b"\x12\x03abc")
        self.assertEqual(decode_message(STRING, b"\x12\x03abc").values, {"v": "abc"})
        self.assertEqual(encode_message(STRING, {"v": ""}), b"\x12\x00")
        self.assertEqual(decode_message(STRING, b"\x12\x00").values, {"v": ""})
        blob = schema_from_table("by", [("v", 1, "bytes")])
        self.assertEqual(encode_message(blob, {"v": b"\xff\x00"}), b"\x0a\x02\xff\x00")
        self.assertEqual(decode_message(blob, b"\x0a\x02\xff\x00").values, {"v": b"\xff\x00"})
        inner = schema_from_table("inner", [("x", 1, "uint32")])
        outer = schema_from_table("outer", [("n", 2, "message", {"message": inner})])
        # The nested message is field 2 (tag 0x12), length 2, then field 1 (0x08) value 1 (0x01).
        self.assertEqual(encode_message(outer, {"n": {"x": 1}}), b"\x12\x02\x08\x01")
        parsed = decode_message(outer, b"\x12\x02\x08\x01")
        self.assertIsInstance(parsed.values["n"], DecodedMessage)
        self.assertEqual(parsed.values["n"].values, {"x": 1})
        self.assertEqual(encode_message(outer, parsed.values), b"\x12\x02\x08\x01")
        deep = schema_from_table("deep", [("c", 3, "message", {"message": outer})])
        # Two levels: 300 is ac 02 under tag 08, that 3-octet body is field 2 (12 03 ..),
        # and the resulting 5 octets are field 3 (1a 05 ..) of the outermost message.
        self.assertEqual(encode_message(deep, {"c": {"n": {"x": 300}}}), b"\x1a\x05\x12\x03\x08\xac\x02")
        self.assertEqual(decode_message(deep, b"\x1a\x05\x12\x03\x08\xac\x02").values["c"].values["n"].values,
                         {"x": 300})

    def test_length_delimited_refusals(self):
        self.assert_refusal("LENGTH_EXCEEDS_BUFFER", decode_message, STRING, b"\x12\x09abc")
        self.assert_refusal("STRING_UTF8_INVALID", decode_message, STRING, b"\x12\x01\xff")
        self.assert_refusal("STRING_UTF8_INVALID", decode_message, STRING, b"\x12\x01\x80")
        self.assert_refusal("STRING_VALUE_TYPE", encode_message, STRING, {"v": b"abc"})
        self.assert_refusal("BYTES_VALUE_TYPE", encode_message, schema_from_table("b2", [("v", 1, "bytes")]),
                            {"v": "abc"})
        # 2**64 - 1 declared length: refused as over-bound before any allocation.
        self.assert_refusal("LENGTH_TOO_LARGE", decode_message, STRING, b"\x12" + b"\xff" * 9 + b"\x01")
        self.assert_refusal("LENGTH_TOO_LARGE", encode_message, STRING, {"v": "x" * (64 * 1024 * 1024 + 1)})
        self.assert_refusal("VARINT_TRUNCATED", decode_message, STRING, b"\x12")
        self.assert_refusal("VARINT_TRUNCATED", decode_message, STRING, b"\x12\x80")

    def test_repeated_ordering_and_packing(self):
        unpacked = schema_from_table("r", [("m", 4, "uint32", {"repeated": True})])
        # Field 4, wire type 0 -> tag (4 << 3) | 0 = 32 = 0x20, one key/value pair per element,
        # in list order: 1, 2, then 300 = 0xac 0x02. Seven octets total.
        self.assertEqual(encode_message(unpacked, {"m": [1, 2, 300]}),
                         b"\x20\x01\x20\x02\x20\xac\x02")
        self.assertEqual(decode_message(unpacked, b"\x20\x01\x20\x02\x20\xac\x02").values,
                         {"m": (1, 2, 300)})
        self.assertEqual(encode_message(unpacked, {"m": [300, 2, 1]}),
                         b"\x20\xac\x02\x20\x02\x20\x01")
        strings = schema_from_table("rs", [("m", 4, "string", {"repeated": True})])
        self.assertEqual(encode_message(strings, {"m": ["a", "bc"]}), b"\x22\x01\x61\x22\x02\x62\x63")
        self.assertEqual(decode_message(strings, b"\x22\x01\x61\x22\x02\x62\x63").values, {"m": ("a", "bc")})
        packed = schema_from_table("rp", [("m", 4, "uint32", {"repeated": True, "packed": True})])
        # Packed: one key with wire type 2 (tag 34 = 0x22), blob length 6, then the three varints:
        # 3, then 270 = 14 + 2*128 -> 0x8e 0x02, then 86935 = 23 + 39*128 + 5*16384 -> 0x97 0xa7 0x05.
        self.assertEqual(encode_message(packed, {"m": [3, 270, 86935]}),
                         b"\x22\x06\x03\x8e\x02\x97\xa7\x05")
        self.assertEqual(decode_message(packed, b"\x22\x06\x03\x8e\x02\x97\xa7\x05").values,
                         {"m": (3, 270, 86935)})
        fixed_packed = schema_from_table("fp", [("m", 5, "fixed32", {"repeated": True, "packed": True})])
        blob = encode_message(fixed_packed, {"m": [1, 2]})
        self.assertEqual(blob, b"\x2a\x08\x01\x00\x00\x00\x02\x00\x00\x00")
        self.assertEqual(decode_message(fixed_packed, blob).values, {"m": (1, 2)})
        self.assert_refusal("REPEATED_VALUE_TYPE", encode_message, unpacked, {"m": 1})
        self.assert_refusal("REPEATED_VALUE_TYPE", encode_message, unpacked, {"m": []})
        self.assert_refusal("PACKED_NOT_ALLOWED", schema_from_table, "bad",
                            [("m", 1, "string", {"repeated": True, "packed": True})])
        # A packed blob whose last element runs past the blob length must refuse, not read on.
        # The blob's own length ends mid-element, so the read must refuse instead of running on.
        self.assert_refusal("PACKED_TRUNCATED", decode_message, packed, b"\x22\x02\x03\x8e\x02")
        self.assert_refusal("PACKED_TRUNCATED", decode_message, fixed_packed,
                            b"\x2a\x05\x01\x00\x00\x00\x02")

    def test_tag_and_field_number_law(self):
        self.assertEqual(encode_tag(1, WIRE_VARINT), b"\x08")
        self.assertEqual(encode_tag(15, WIRE_LENGTH_DELIMITED), b"\x7a")
        # 536870911 is the maximum legal field number; its tag is (n << 3) | 2 = 4294967290.
        self.assertEqual(encode_tag(MAX_FIELD_NUMBER, WIRE_LENGTH_DELIMITED), b"\xfa\xff\xff\xff\x0f")
        self.assertEqual(decode_tag(b"\x7a\x00", 0), (15, 2, 1))
        self.assert_refusal("FIELD_NUMBER_ZERO", encode_tag, 0, WIRE_VARINT)
        self.assert_refusal("FIELD_NUMBER_RESERVED", encode_tag, 19000, WIRE_VARINT)
        self.assert_refusal("FIELD_NUMBER_RESERVED", encode_tag, 19999, WIRE_VARINT)
        self.assert_refusal("FIELD_NUMBER_MAX", encode_tag, MAX_FIELD_NUMBER + 1, WIRE_VARINT)
        self.assert_refusal("FIELD_NUMBER_NEGATIVE", validate_field_number, -5)
        self.assert_refusal("FIELD_NUMBER_TYPE", validate_field_number, "12")
        # On the wire: tag 0x02 is field 0, wire type 2.
        self.assert_refusal("FIELD_NUMBER_ZERO", decode_message, UINT32, b"\x02\x01\x02")
        # Field 19000, wire type 0 -> (19000 << 3) = 152000 -> c0 a3 09.
        self.assert_refusal("FIELD_NUMBER_RESERVED", decode_message, UINT32, b"\xc0\xa3\x09\x01")
        self.assertEqual(validate_field_number(18999), 18999)
        self.assertEqual(validate_field_number(20000), 20000)

    def test_group_and_unassigned_wire_types_refused(self):
        # Tag 0x1b = field 3 wire 3 (start group); 0x1c = field 3 wire 4 (end group).
        self.assert_refusal("GROUP_WIRE_TYPE_UNSUPPORTED", decode_message, UINT32, b"\x1b")
        self.assert_refusal("GROUP_WIRE_TYPE_UNSUPPORTED", decode_message, UINT32, b"\x1c\x08\x01\x1d")
        # Wire types 6 and 7 are unassigned: 0x1e and 0x1f are field 3 with those types.
        self.assert_refusal("WIRE_TYPE_UNASSIGNED", decode_message, UINT32, b"\x1e")
        self.assert_refusal("WIRE_TYPE_UNASSIGNED", decode_message, UINT32, b"\x1f")
        self.assert_refusal("WIRE_TYPE_UNASSIGNED", encode_tag, 3, 6)
        self.assert_refusal("WIRE_TYPE_UNASSIGNED", encode_tag, 3, 7)
        self.assert_refusal("WIRE_TYPE_UNASSIGNED", encode_tag, 3, 4)

    def test_unknown_field_retention_is_lossless(self):
        wide = schema_from_table("wide", [("a", 1, "uint32"), ("b", 2, "string"), ("c", 5, "fixed64"),
                                          ("d", 9, "uint64")])
        raw = encode_message(wide, {"a": 7, "b": "hi", "c": 123456789012, "d": 2**40})
        narrow = UINT32
        parsed = decode_message(narrow, raw)
        self.assertEqual(parsed.values, {"v": 7})
        self.assertEqual([item.number for item in parsed.unknown], [2, 5, 9])
        self.assertTrue(all(type(item) is UnknownField for item in parsed.unknown))
        # Re-encoding with the retained fields reproduces the original bytes exactly.
        self.assertEqual(encode_message(narrow, parsed.values, unknown=parsed.unknown), raw)
        self.assertEqual(reencode_message(narrow, parsed), raw)
        # Dropping them is a separate call that needs an acknowledgement: loss is never a silence.
        self.assert_refusal("UNKNOWN_FIELDS_DROPPED", encode_dropping_unknown, narrow, parsed)
        self.assertEqual(encode_dropping_unknown(narrow, parsed, acknowledge_unknown_loss=True),
                         b"\x08\x07")

    def test_schema_table_validation(self):
        self.assert_refusal("SCHEMA_NUMBER_DUPLICATE", schema_from_table, "dup",
                            [("a", 1, "uint32"), ("b", 1, "uint64")])
        self.assert_refusal("SCHEMA_NAME_DUPLICATE", schema_from_table, "dup",
                            [("a", 1, "uint32"), ("a", 2, "uint32")])
        self.assert_refusal("SCHEMA_KIND_UNKNOWN", schema_from_table, "bad", [("a", 1, "int128")])
        self.assert_refusal("SCHEMA_NESTED_MISSING", schema_from_table, "bad", [("a", 1, "message")])
        self.assert_refusal("SCHEMA_NESTED_UNEXPECTED", MessageSchema, "bad",
                            (Field("a", 1, "uint32", schema=UINT32),))
        self.assert_refusal("SCHEMA_FIELDS", MessageSchema, "empty", ())
        self.assert_refusal("SCHEMA_TABLE_ROW", schema_from_table, "bad", [("a", 1)])
        self.assert_refusal("SCHEMA_TABLE_OPTION", schema_from_table, "bad",
                            [("a", 1, "uint32", {"sparse": True})])
        self.assert_refusal("MESSAGE_FIELD_UNDECLARED", encode_message, UINT32, {"nope": 1})
        self.assert_refusal("SCHEMA_FIELD_ABSENT", UINT32.field, "missing")
        self.assertIsInstance(UINT32.field("v"), Field)
        self.assertEqual(UINT32.field("v").wire, WIRE_VARINT)

    def test_message_value_shape_refusals(self):
        self.assert_refusal("MESSAGE_VALUE_TYPE", encode_message, UINT32, [("v", 1)])
        self.assert_refusal("REPEATED_VALUE_TYPE", encode_message, UINT32, {"v": [1, 2]})
        self.assert_refusal("VALUE_TYPE", encode_message, UINT32, {"v": "7"})
        self.assert_refusal("INPUT_TYPE", decode_message, UINT32, "0801")
        self.assert_refusal("SCHEMA_TYPE", decode_message, "not a schema", b"\x08\x01")
        self.assert_refusal("UNKNOWN_TYPE", encode_message, UINT32, {"v": 1}, unknown=[(2, 0, b"\x01")])
        nested = schema_from_table("nv", [("n", 2, "message", {"message": UINT32})])
        self.assert_refusal("MESSAGE_VALUE_TYPE", encode_message, nested, {"n": 5})
        self.assert_refusal("SCHEMA_NESTED_MISSING", schema_from_table, "nm", [("n", 2, "message")])

    def test_bool_vectors(self):
        flag = schema_from_table("bo", [("v", 1, "bool")])
        self.assertEqual(encode_message(flag, {"v": True}), b"\x08\x01")
        self.assertEqual(encode_message(flag, {"v": False}), b"\x08\x00")
        self.assertEqual(decode_message(flag, b"\x08\x01").values, {"v": True})
        self.assert_refusal("BOOL_VALUE_OUT_OF_RANGE", decode_message, flag, b"\x08\x02")
        self.assert_refusal("BOOL_VALUE_TYPE", encode_message, flag, {"v": 1})

    def test_enum_carrier_uses_the_declared_thirty_two_bit_width(self):
        # An enum travels as a varint whose ZARC carrier is 32 bits wide, exactly as ``uint32`` is, so
        # the octet law must not differ between the two directions of the codec.
        carrier = schema_from_table("en", [("v", 1, "enum")])
        # Tag (1 << 3) | 0 = 0x08. 1000 = 104 + 7*128 -> e8 07.
        self.assertEqual(encode_message(carrier, {"v": 1000}), b"\x08\xe8\x07")
        self.assertEqual(decode_message(carrier, b"\x08\xe8\x07").values, {"v": 1000})
        # 2**40 = 0x10000000000: five zero groups (each 0x80) then the final group 0x20 = 32.
        wide_octets = b"\x80" * 5 + b"\x20"
        self.assertEqual(encode_varint(2**40), wide_octets)
        # The encoder refuses it for an enum, so the decoder must refuse those same octets: an input
        # the codec parses but cannot re-emit would break the decode/re-encode law the module promises.
        self.assert_refusal("VALUE_RANGE", encode_message, carrier, {"v": 2**40})
        self.assert_refusal("VALUE_RANGE", decode_message, carrier, b"\x08" + wide_octets)
        # A uint64 carrier is the same octets and does accept them, which is what pins the width as the
        # schema's own declaration rather than a blanket decode limit.
        sixty_four = schema_from_table("q64", [("v", 1, "uint64")])
        self.assertEqual(decode_message(sixty_four, b"\x08" + wide_octets).values, {"v": 2**40})

    def test_varint_and_length_law_edges(self):
        # A ten-octet varint whose value is wider than 64 bits: nine 0xff groups then 0x7f, which is the
        # largest spelling that still fits ten octets. 0x7f << 63 alone exceeds 2**64.
        self.assert_refusal("VARINT_WIDTH_OVERFLOW", decode_varint, b"\xff" * 9 + b"\x7f", 0)
        # A negative offset is outside the buffer as surely as one past the end.
        self.assert_refusal("INPUT_TYPE", decode_varint, b"\x08\x07", -1)
        # A packed blob that declares zero octets carries no element: the profile refuses the spelling
        # rather than inventing an empty list.
        packed = schema_from_table("pe", [("m", 4, "uint32", {"repeated": True, "packed": True})])
        self.assert_refusal("PACKED_EMPTY", decode_message, packed, b"\x22\x00")
        # A declared length of zero on a string is legal and yields the empty string, so the two
        # zero-length spellings are not conflated.
        self.assertEqual(decode_message(STRING, b"\x12\x00").values, {"v": ""})

    def test_unknown_field_survival_against_hand_written_bytes(self):
        """The retention claim, pinned against octets no ZARC encoder wrote."""
        # Hand-written, not encoded: field 1 varint 7; 0x1a = (3 << 3) | 2 is field 3 length-delimited,
        # two octets "hi"; 0x48 = (9 << 3) | 0 is field 9 varint 1. Eight octets, none from the codec.
        raw = b"\x08\x07\x1a\x02hi\x48\x01"
        parsed = decode_message(UINT32, raw)
        # UINT32 declares field "v" = 1 only, so fields 3 and 9 are outside the schema entirely.
        self.assertEqual(parsed.values, {"v": 7})
        self.assertEqual(parsed.consumed, len(raw))
        self.assertEqual([(item.number, item.wire, item.raw) for item in parsed.unknown],
                         [(3, 2, b"\x02hi"), (9, 0, b"\x01")])
        # The retained slice keeps the length header, so re-emission is byte-identical to the input.
        self.assertEqual(reencode_message(UINT32, parsed), raw)
        # And the drop path is visibly two octets shorter than the eight it started with.
        self.assertEqual(encode_dropping_unknown(UINT32, parsed, acknowledge_unknown_loss=True),
                         b"\x08\x07")

    def test_unknown_field_order_and_nested_survival(self):
        inner = schema_from_table("ninner", [("x", 1, "uint32")])
        outer = schema_from_table("nouter", [("n", 2, "message", {"message": inner})])
        # Written by hand: x = 5 as 08 05, then 0x2a = (5 << 3) | 2 -- a length-delimited field 5 that
        # the Metric-shaped inner schema never declares -- holding two octets "bc".
        nested = b"\x12\x06\x08\x05\x2a\x02bc"
        parsed = decode_message(outer, nested)
        self.assertEqual(parsed.values["n"].values, {"x": 5})
        self.assertEqual([(item.number, item.wire, item.raw) for item in parsed.values["n"].unknown],
                         [(5, 2, b"\x02bc")])
        # Re-encoding a nested decode result writes its retained field back: the comment at
        # oaif6_protobuf_wire.py:317 claims it, and these bytes are the proof.
        self.assertEqual(encode_message(outer, parsed.values), nested)
        # A field the schema knows, written after one it does not, moves to the front: the octets
        # survive and only the position is normalised to the pinned declaration order.
        shuffled = decode_message(UINT32, b"\x48\x01\x08\x07")
        self.assertEqual(shuffled.values, {"v": 7})
        self.assertEqual(reencode_message(UINT32, shuffled), b"\x08\x07\x48\x01")

    def test_edition6_tuple_resolves_to_the_register_row(self):
        """The entrypoint binds the row the pinned register declares for the tuple it is handed.

        Wave D replaced the module's private read: the tuple no longer arrives as a row the caller
        asserts, and nothing in ``oaif6_protobuf_wire.py`` restates ``E6I-31-PROTOBUF``. The assertions
        below are therefore against the corpus itself -- ``register_mapping_row`` must return the same
        fields ``catalogue_rows`` holds for that key, and the wire identity has to follow them.
        """
        rows = catalogue_rows()
        self.assertIn(REGISTERED_TUPLE, rows,
                      "the pinned Edition 6 register no longer declares the tuple this codec binds, so "
                      "the control below proves nothing and the module must refuse it")
        row = register_mapping_row(*REGISTERED_TUPLE)
        self.assertEqual(row, rows[REGISTERED_TUPLE])
        for key in ("target", "edition", "selector", "member", "datatype", "unit", "meaning", "loss"):
            self.assertEqual(row[key], rows[REGISTERED_TUPLE][key], f"resolved row disagrees on {key}")
        self.assertEqual(row["datatype"], "uint32")
        self.assertEqual(row["unit"], "1")
        self.assertEqual(row["loss"], ["unit"])
        schema = protobuf_schema_for(row)
        # The selector is the field number and the member is the field name: read, not remembered.
        self.assertEqual(schema.fields[0].number, int(row["selector"]))
        self.assertEqual(schema.fields[0].name, row["member"])
        self.assertEqual(schema.fields[0].kind, row["datatype"])
        result = edition6_protobuf_exchange(*REGISTERED_TUPLE, 123)
        # Hand-computed: tag = (123 << 3) | 0 = 984 -> varint d8 07; value 123 -> 0x7b.
        self.assertEqual(result["wire_hex"], "d8077b")
        self.assertEqual(result["wire_len"], 3)
        self.assertTrue(result["round_trip"])
        self.assertEqual(result["reparsed"], 123)
        self.assertEqual(result["member"], "field")
        self.assertEqual(result["meaning"], "sample")
        self.assertEqual(result["mapping_source"], "contract/edition6/mappings.json")
        # The row declares the unit as a permitted loss, so the codec says plainly it is not carried.
        self.assertEqual(result["declared_loss"], ["unit"])
        self.assertFalse(result["unit_on_wire"])
        self.assertEqual(result["unit"], "1")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["transport"], "NOT RUN")
        self.assertEqual(result["scope"], "PROTOBUF_WIRE_CODEC_ZARC_PROFILE_NOT_PROTOC_VALIDATED")

    def test_unregistered_tuple_refuses_naming_the_absent_register_row(self):
        """A tuple the register does not declare must refuse with its reason, not encode anyway.

        The positive control is in the same method on purpose: a codec that refused everything would
        satisfy the loop below, and the registered tuple is what shows the refusal is about the key.
        """
        rows = catalogue_rows()
        for tuple_ in UNREGISTERED_TUPLES:
            with self.subTest(tuple=tuple_):
                self.assertNotIn(tuple_, rows, f"{tuple_} is in the register now, so expecting a refusal "
                                               f"here would be a stale assertion rather than a control")
                error = self.assert_refusal_names("MAPPING_ROW_ABSENT", [repr(tuple_[0]), repr(tuple_[1]),
                                                                        repr(tuple_[2])],
                                                  edition6_protobuf_exchange, *tuple_, 123)
                self.assertIn("no mapping row", error.detail)
        # Positive control on the same call shape and the same value: the registered tuple is accepted.
        self.assertEqual(edition6_protobuf_exchange(*REGISTERED_TUPLE, 123)["reparsed"], 123)

    def test_a_handed_row_is_refused_because_the_register_is_the_only_authority(self):
        """The pre-wave-D call shape passed a mapping; a mapping is now a type error, not a shortcut.

        Without this the entrypoint could keep honouring a caller-supplied row whenever the caller
        guessed the shape, which is the exact hole the register read is there to close.
        """
        handed = dict(PRO_ROW, edition="proto3")
        # The dict is handed where the target belongs: that is the mistake, and it names itself.
        error = self.assert_refusal_names("MAPPING_TUPLE_TYPE", ["target", "dict"],
                                          register_mapping_row, handed, "proto3", "123")
        self.assertIn("never from a pre-supplied row", error.detail)
        self.assertEqual(error.expectation, "a non-empty str")

    def test_the_register_read_is_live_rather_than_a_table_of_its_own(self):
        """Cut the register out and the codec loses the tuple: proof the row is not copied locally.

        ``unittest.mock`` replaces the authority's reader, so a module that kept a private table would
        keep encoding and this test would fail. The unreadable corpus is the second limb: a register
        that cannot be read is a refusal, never a silent fallback to a remembered row.
        """
        with mock.patch.object(edition6_interop_ledger, "catalogue_rows",
                               lambda: {("Other", "1", "1"): {"target": "Other"}}):
            self.assert_refusal_names("MAPPING_ROW_ABSENT", ["'Protobuf'"], edition6_protobuf_exchange,
                                      *REGISTERED_TUPLE, 123)

        def refuse_corpus():
            raise edition6_interop_ledger.InteropRefusal("CORPUS_UNREADABLE", "pinned bytes are gone",
                                                         "the digest-pinned Edition 6 corpus")
        with mock.patch.object(edition6_interop_ledger, "catalogue_rows", refuse_corpus):
            error = self.assert_refusal_names("MAPPING_REGISTER_UNREADABLE", ["pinned bytes are gone"],
                                              register_mapping_row, *REGISTERED_TUPLE)
            self.assertEqual(error.expectation, "the digest-pinned contract/edition6/mappings.json corpus")
        # Unpatched control: the same call returns the register's row.
        self.assertEqual(register_mapping_row(*REGISTERED_TUPLE)["selector"], "123")

    def test_edition6_wire_bytes_refuse_at_every_field_boundary(self):
        """Wave C's lesson for this family: cut the stream at packet boundaries, because that is where
        both defects hid. ``d8 07 7b`` is a two-octet tag varint and a one-octet value varint, so the
        prefix of one octet, of two and of three are three different statements about the same message.
        """
        result = edition6_protobuf_exchange(*REGISTERED_TUPLE, 123)
        raw = bytes.fromhex(result["wire_hex"])
        self.assertEqual(len(raw), 3)
        schema = protobuf_schema_for(register_mapping_row(*REGISTERED_TUPLE))
        self.assertEqual(decode_message(schema, raw).values, {"field": 123})
        self.assert_refusal("VARINT_TRUNCATED", decode_message, schema, raw[:1])
        self.assert_refusal("VARINT_TRUNCATED", decode_message, schema, raw[:2])
        # A caller whose frame stops inside the value octet gets the disagreement, not a short read.
        self.assert_refusal_names("FIELD_LENGTH_MISMATCH", ["'field'", "ends at 3", "runs to 2"],
                                  decode_message, schema, raw, bound=2)
        self.assert_refusal("INPUT_TYPE", decode_message, schema, raw, bound=4)

    def test_unit_law_stays_inside_the_ledger_rule(self):
        row = register_mapping_row(*REGISTERED_TUPLE)
        # Unit '1' to itself is the identity factor; Edition 6 admits no other conversion from it.
        self.assertEqual(conversion_factor(row["unit"], row["unit"]), Decimal(1))
        with self.assertRaises(InteropRefusal) as caught:
            conversion_factor(row["unit"], "km/h")
        self.assertEqual(caught.exception.reason, "CONVERSION_UNSUPPORTED")
        # The one admissible conversion exists and is exact, which is why it is not invented here.
        self.assertEqual(conversion_factor("km/h", "m/s"), Decimal(5) / Decimal(18))

    def test_admission_follows_the_ledger_row_that_moved(self):
        """Rewritten 2026-12-30 (interoperability wave E integration) from a refusal pin.

        The lane named this `test_admission_still_refuses_until_the_ledger_row_moves` and said in its own
        comment that the orchestrator's ledger edit, not this codec, would move it. Wave D earned
        `E6I-S-PROTOBUF-FWD` at SYNTHETIC_EXCHANGE, so the row moved and the pinned refusal became a
        false statement about the register. The expectation now derives from the committed rows: this
        codec still promotes nothing, and the gate still goes red if the register and the surface disagree.
        """
        rows = [row for row in edition6_interop_ledger.load_ledger()["rows"]
                if (row["target"], row["edition"], row["selector"]) == REGISTERED_TUPLE]
        self.assertTrue(rows, f"no ledger row carries {REGISTERED_TUPLE}, so neither branch is exercised")
        best = max(rows, key=lambda row: edition6_interop_ledger.tier_rank(row["evidence_tier"]))
        admits = edition6_interop_ledger.tier_rank(best["evidence_tier"]) >= \
            edition6_interop_ledger.tier_rank("METADATA_PROJECTION")
        if admits:
            self.assertEqual(require_admitted(*REGISTERED_TUPLE, "out")["id"], best["id"])
        else:
            with self.assertRaises(InteropRefusal) as caught:
                require_admitted(*REGISTERED_TUPLE, "out")
            self.assertEqual(caught.exception.reason, "INTEROP_UNSUPPORTED")

    def test_reencode_message_refuses_a_value_that_is_not_a_decode_result(self):
        # The lossless path needs the retained unknown fields and only a DecodedMessage carries them:
        # a dict would drop them on the way out, so the type guard fires before a byte is written.
        raw = encode_message(UINT32, {"v": 7}) + b"\x48\x01"
        parsed = decode_message(UINT32, raw)
        self.assertEqual([item.number for item in parsed.unknown], [9])
        self.assertEqual(reencode_message(UINT32, parsed), raw)
        error = self.assert_refusal_names("DECODED_TYPE", ["dict"], reencode_message, UINT32, {"v": 7})
        self.assertIn("reencode_message", error.detail)

    def test_encode_dropping_unknown_refuses_a_value_that_is_not_a_decode_result(self):
        # The drop path carries the same guard: the acknowledgement flag qualifies a decode result, so
        # a tuple that merely looks like one must refuse instead of encoding nothing.
        error = self.assert_refusal_names("DECODED_TYPE", ["tuple"], encode_dropping_unknown, UINT32,
                                          (b"", 0), acknowledge_unknown_loss=True)
        self.assertIn("encode_dropping_unknown", error.detail)

    def test_fixed_scalar_guard_refuses_a_body_shorter_than_the_declared_width(self):
        # ``fixed32`` is four octets on the wire; two octets are a truncated element, never a short
        # integer, so the helper refuses instead of letting struct raise out of the codec.
        error = self.assert_refusal_names("FIXED_WIDTH", ["fixed32", "2 octets"], decode_fixed_scalar,
                                          "fixed32", b"\x01\x02")
        self.assertEqual(error.expectation, "exactly 4 octets")
        self.assertEqual(decode_fixed_scalar("fixed32", b"\x01\x02\x03\x04"), 0x04030201)

    def test_fixed_scalar_guard_refuses_a_body_wider_than_the_declared_width(self):
        # The other half of the same law: surplus octets are a framing error too, and unpacking the
        # head of the body would silently discard the tail.
        error = self.assert_refusal_names("FIXED_WIDTH", ["double", "9 octets"], decode_fixed_scalar,
                                          "double", b"\x00" * 9)
        self.assertEqual(error.expectation, "exactly 8 octets")
        self.assertEqual(decode_fixed_scalar("double", b"\x00" * 8), 0.0)

    def test_element_guard_refuses_a_varint_that_stops_inside_its_field(self):
        # Wave B reported this live only against the helper's contract and dead through the codec:
        # decode_message derived ``end`` from packed_span, which returns exactly the width decode_varint
        # reports for wire type 0, so the re-decode could never disagree. Wave C gave decode_message a
        # second, caller-side source of the extent (the ``bound`` limb), so the guard is reachable through
        # the codec now -- see test_bounded_decode_refuses_a_varint_reaching_past_the_callers_bound -- and
        # the assertions here still pin what the helper promises a caller that miscounts the field span.
        item = Field("v", 1, "uint32")
        buffer = b"\x08\x01\x02"
        self.assertEqual(_decode_element(item, buffer, 1, 2, b"\x01"), 1)
        self.assert_refusal_names("FIELD_LENGTH_MISMATCH", ["'v'", "ends at 2", "runs to 3"],
                                  _decode_element, item, buffer, 1, 3, b"\x01\x02")

    def test_schema_table_guard_refuses_a_table_keyed_by_name(self):
        # A dict is the shape a caller reaches for when rows are keyed by field name; iterating its
        # keys would build fields out of strings, so the builder refuses the type outright.
        table = {"a": (1, "uint32")}
        error = self.assert_refusal_names("SCHEMA_TABLE_TYPE", ["dict"], schema_from_table, "m", table)
        self.assertEqual(error.expectation, "a sequence of field rows")

    def test_schema_field_type_guard_refuses_an_unbuilt_row(self):
        # MessageSchema takes Field objects; handing it the row tuple that schema_from_table would have
        # built names the offending entry by type rather than crashing on attribute access.
        self.assert_refusal_names("SCHEMA_FIELD_TYPE", ["tuple"], MessageSchema, "m",
                                  (("a", 1, "uint32"),))

    def test_schema_nested_type_guard_refuses_a_plain_mapping_as_a_nested_schema(self):
        # The nested option is a MessageSchema, not a description of one: a dict would encode nothing
        # and decode into a refusal the caller cannot read.
        self.assert_refusal_names("SCHEMA_NESTED_TYPE", ["dict"], schema_from_table, "outer",
                                  [("kid", 1, "message", {"message": {"x": 1}})])

    def test_schema_self_reference_guard_refuses_a_name_nested_in_itself(self):
        inner = schema_from_table("Loop", [("a", 1, "uint32")])
        error = self.assert_refusal_names("SCHEMA_SELF_REFERENCE", ["'kid'", "Loop"], schema_from_table,
                                          "Loop", [("kid", 1, "message", {"message": inner})])
        # Retargeted in wave C: the expectation used to read "a finite nesting depth", which is not what
        # this predicate decides. The depth law is measured now, under its own token
        # SCHEMA_NESTING_DEPTH, and this one says only what it checks.
        self.assertEqual(error.expectation, "a nested schema that is not the schema being built")
        # A differently-named nested schema is admitted, so this limb stays a name check; the bound on
        # how many such levels a table may stack is the depth guard's job, not this one's.
        leaf = schema_from_table("Leaf", [("a", 1, "uint32")])
        self.assertEqual(schema_from_table("Loop", [("kid", 1, "message", {"message": leaf})])
                         .fields[0].schema.name, "Leaf")

    def test_ledger_row_type_guard_refuses_a_row_id_instead_of_a_row(self):
        # The realistic mistake is passing the id string that ledger_protobuf_row looks up rather than
        # the mapping it returns.
        error = self.assert_refusal_names("LEDGER_ROW_TYPE", ["str"], protobuf_schema_for,
                                          "E6I-31-PROTOBUF")
        self.assertEqual(error.expectation, "a mapping row")

    def test_selector_guard_refuses_a_selector_that_is_not_a_decimal_number(self):
        # ``selector`` is the field number in this row-binding, so a member name cannot stand in for it.
        self.assert_refusal_names("SELECTOR_NOT_FIELD_NUMBER", ["'field'"], protobuf_schema_for,
                                  dict(PRO_ROW, selector="field"))

    def test_selector_guard_refuses_a_number_outside_the_field_number_range(self):
        for selector in ("0", str(MAX_FIELD_NUMBER + 1)):
            with self.subTest(selector=selector):
                self.assert_refusal_names("SELECTOR_NOT_FIELD_NUMBER", [f"'{selector}'"],
                                          protobuf_schema_for, dict(PRO_ROW, selector=selector))

    def test_selector_law_accepts_the_ledger_row_and_its_maximum(self):
        # The control the two guards above need: 123 is the row's own selector and the maximum field
        # number both build, and the built field number is the selector read as an int.
        self.assertEqual(protobuf_schema_for(PRO_ROW).fields[0].number, 123)
        self.assertEqual(protobuf_schema_for(dict(PRO_ROW, selector=str(MAX_FIELD_NUMBER)))
                         .fields[0].number, MAX_FIELD_NUMBER)

    # ------------------------------------------------------- wave C: element spans are two derivations

    def test_bounded_decode_refuses_a_varint_reaching_past_the_callers_bound(self):
        # ``08 96 01`` is field 1 with the varint 150, which occupies offsets 1..3. A bound of 2 is the
        # caller's own claim about where the field must end, so the extent no longer comes from
        # packed_span/decode_varint: the re-decode inside the element helper is a second oracle and the
        # two disagree here, which is the case the guard at oaif6_protobuf_wire.py:604 exists to name.
        raw = b"\x08\x96\x01"
        self.assertEqual(decode_message(UINT32, raw, bound=3).values["v"], 150)
        error = self.assert_refusal_names("FIELD_LENGTH_MISMATCH", ["'v'", "ends at 3", "runs to 2"],
                                          decode_message, UINT32, raw, bound=2)
        self.assertEqual(error.expectation, "exactly one varint per varint-wire field")

    def test_bounded_decode_refuses_a_fixed_element_the_callers_bound_cuts(self):
        # ``0d`` is field 1 on wire type 5 (fixed32), then four octets. With bound 4 the caller's frame
        # hands the helper three octets for a width that declares four, so FIXED_WIDTH is reached from
        # the codec and not only by calling decode_fixed_scalar directly.
        raw = b"\x0d\x00\x00\xc0\x42"
        self.assertEqual(decode_message(FLOAT, raw, bound=5).values["v"], 96.0)
        error = self.assert_refusal_names("FIXED_WIDTH", ["float", "3 octets"], decode_message,
                                          FLOAT, raw, bound=4)
        self.assertEqual(error.expectation, "exactly 4 octets")

    def test_bounded_decode_refuses_a_length_delimited_field_crossing_the_bound(self):
        # ``12 02 61 62`` is field 2 (string) declaring two octets. A bound of 3 says the caller only
        # trusts one payload octet, and a short body cannot be decoded as if it were the whole value:
        # for a string, bytes or nested message the framing itself is what disagrees.
        raw = b"\x12\x02ab"
        self.assertEqual(decode_message(STRING, raw, bound=4).values["v"], "ab")
        self.assert_refusal_names("FIELD_CROSSES_BOUND", ["'v'", "runs to 4", "bound 3"],
                                  decode_message, STRING, raw, bound=3)

    def test_bounded_decode_keeps_the_fields_inside_the_bound_and_reports_where_it_stopped(self):
        # The forward-compat limb of the same law: ``08 64`` is field 1 with 100, ``10 2d`` is field 2
        # with 45. A bound of 2 stops after the first whole field, so the caller learns the consumed
        # extent instead of being handed a half-read message.
        raw = b"\x08\x64\x10\x2d"
        stopped = decode_message(TWO, raw, bound=2)
        self.assertEqual(dict(stopped.values), {"a": 100})
        self.assertEqual(stopped.consumed, 2)
        whole = decode_message(TWO, raw, bound=4)
        self.assertEqual(dict(whole.values), {"a": 100, "b": 45})
        self.assertEqual(whole.consumed, 4)
        # An unbounded decode still reads the entire buffer, which is the behaviour wave B pinned.
        self.assertEqual(dict(decode_message(TWO, raw).values), {"a": 100, "b": 45})

    def test_bounded_decode_refuses_a_bound_that_is_not_a_buffer_offset(self):
        # A bound past the buffer is a caller that miscounted its own frame; refusing is the only answer
        # that does not silently decode less than it asked for.
        raw = b"\x08\x64"
        for bound in (-1, 3, "2"):
            with self.subTest(bound=bound):
                self.assert_refusal_names("INPUT_TYPE", ["bound", repr(bound)], decode_message,
                                          UINT32, raw, bound=bound)

    def test_packed_span_agrees_with_decode_varint_and_the_fixed_table_widths(self):
        # The disagreement wave B reported as silent: decode_message takes the element extent from
        # packed_span, and the element helper takes it from decode_varint / FIXED_SPECS. This pins the
        # identity over every spelling so an edit to either side turns this red instead of changing the
        # codec's framing quietly.
        for value in (0, 1, 127, 128, 300, 16383, 16384, 2097151, 268435456, 300000000, (1 << 64) - 1):
            buffer = b"\x00" + encode_varint(value)
            self.assertEqual(packed_span(buffer, 1, WIRE_VARINT), decode_varint(buffer, 1)[1] - 1,
                             f"packed_span and decode_varint disagree on the varint {value}")
        for kind, (wire, _, size) in sorted(FIXED_SPECS.items()):
            buffer = b"\x00" * (size + 1)
            self.assertEqual(packed_span(buffer, 1, wire), size, f"packed_span disagrees with {kind}")
            self.assertEqual(len(struct.pack(FIXED_SPECS[kind][1], 0)), size,
                             f"the format string for {kind} is not the width the table claims")

    def test_codec_refuses_rather_than_losing_bytes_when_packed_span_is_edited(self):
        # The same risk driven from the other side: the extent an unknown field is retained with comes
        # from packed_span alone, with nothing to disagree with, so a packed_span edited to over-report a
        # varint width used to hand back a decode result whose ``consumed`` ran past the buffer at all.
        raw = b"\x48\x01"  # field 9, wire type 0, the varint 1: a field UINT32 does not declare.
        parsed = decode_message(UINT32, raw)
        self.assertEqual([item.raw for item in parsed.unknown], [b"\x01"])
        self.assertEqual(parsed.consumed, 2)
        self.assertEqual(reencode_message(UINT32, parsed), raw)
        with mock.patch.object(wire_module, "packed_span", lambda buffer, cursor, wire, bound=None: 6):
            error = self.assert_refusal_names("FIELD_LENGTH_MISMATCH", ["field 9", "ends at 2",
                                                                       "runs to 7"],
                                              decode_message, UINT32, raw)
            self.assertEqual(error.expectation, "exactly one varint per varint-wire field")
            # A declared field of the same shape is caught by the element helper it already routed to.
            self.assert_refusal_names("FIELD_LENGTH_MISMATCH", ["'v'", "ends at 3", "runs to 7"],
                                      decode_message, UINT32, b"\x08\x96\x01")

    def test_schema_depth_guard_bounds_a_chain_of_differently_named_schemas(self):
        # The law SCHEMA_SELF_REFERENCE's text promised: the name check alone admits an arbitrarily deep
        # chain of differently named schemas, because a chain is only refused when a name repeats.
        chain = schema_from_table("level 0", [("leaf", 1, "uint32")])
        for level in range(1, MAX_SCHEMA_DEPTH + 1):
            chain = schema_from_table(f"level {level}",
                                      [("kid", 1, "message", {"message": chain})])
        self.assertEqual(schema_depth(chain), MAX_SCHEMA_DEPTH)
        error = self.assert_refusal_names("SCHEMA_NESTING_DEPTH",
                                          [f"depth {MAX_SCHEMA_DEPTH + 1}", f"{MAX_SCHEMA_DEPTH} levels"],
                                          schema_from_table, "level too deep",
                                          [("kid", 1, "message", {"message": chain})])
        self.assertEqual(error.expectation, f"a nesting depth of at most {MAX_SCHEMA_DEPTH}")

    def test_schema_depth_guard_refuses_a_cycle_built_past_the_frozen_guard(self):
        # A caller who writes the dataclass fields directly bypasses both the construction order and the
        # name check, so the depth walk has to terminate on its own: it refuses with a measured depth
        # rather than recursing until the interpreter does.
        inner = schema_from_table("inner", [("leaf", 1, "uint32")])
        outer = schema_from_table("outer", [("kid", 1, "message", {"message": inner})])
        object.__setattr__(inner, "fields", (Field("kid", 1, "message", schema=outer),))
        self.assert_refusal_names("SCHEMA_NESTING_DEPTH", ["does not terminate"], schema_from_table,
                                  "entry", [("kid", 1, "message", {"message": inner})])
        # The bounded walk is also what makes the leaf case cheap: a whole table still measures.
        self.assertEqual(schema_depth(schema_from_table("leaf", [("a", 1, "uint32")])), 0)


if __name__ == "__main__":
    unittest.main()
