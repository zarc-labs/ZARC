# SPDX-License-Identifier: Apache-2.0
"""Pin the bounded CBOR profile the typed-contract fixtures are built with.

`engineering.simulation.typed_cbor` is the whole wire story for virtual typed
observations: one preferred, definite-length encoding per value, byte-exact
canonical map order, and a closed record schema that refuses instead of coercing.
Nothing here needs a simulator, a socket or a native library, and every assertion
below is about bytes or a named refusal, so removing either one turns the suite
red.
"""
from __future__ import annotations

import unittest

from engineering.simulation.typed_cbor import (CborError, Limits, RecordSchema,
                                               decode, encode)

NONE_TYPE = type(None)


def refuses(case: unittest.TestCase, code: str, call, *args, **kwargs) -> None:
    """Assert the named refusal, not merely that something raised."""
    with case.assertRaises(CborError) as caught:
        call(*args, **kwargs)
    case.assertEqual(str(caught.exception), code)


class HeadEncodingTests(unittest.TestCase):
    """The preferred-serialization boundaries are byte claims, not round-trip claims."""

    def test_unsigned_heads_track_the_width_boundaries(self):
        self.assertEqual(encode(0), b"\x00")
        self.assertEqual(encode(23), b"\x17")
        self.assertEqual(encode(24), b"\x18\x18")
        self.assertEqual(encode(255), b"\x18\xff")
        self.assertEqual(encode(256), b"\x19\x01\x00")
        self.assertEqual(encode(65535), b"\x19\xff\xff")
        self.assertEqual(encode(65536), b"\x1a\x00\x01\x00\x00")
        self.assertEqual(encode(2**32 - 1), b"\x1a\xff\xff\xff\xff")
        self.assertEqual(encode(2**32), b"\x1b\x00\x00\x00\x01\x00\x00\x00\x00")
        self.assertEqual(encode(2**64 - 1), b"\x1b\xff\xff\xff\xff\xff\xff\xff\xff")

    def test_negative_integers_use_major_one_bias(self):
        self.assertEqual(encode(-1), b"\x20")
        self.assertEqual(encode(-24), b"\x37")
        self.assertEqual(encode(-25), b"\x38\x18")
        self.assertEqual(encode(-(2**64)), b"\x3b\xff\xff\xff\xff\xff\xff\xff\xff")

    def test_integers_outside_unsigned_range_are_refused(self):
        refuses(self, "INTEGER_RANGE", encode, 2**64)
        refuses(self, "INTEGER_RANGE", encode, -(2**64) - 1)

    def test_simple_values_have_fixed_single_bytes(self):
        self.assertEqual(encode(True), b"\xf5")
        self.assertEqual(encode(False), b"\xf4")
        self.assertEqual(encode(None), b"\xf6")

    def test_text_and_byte_lengths_are_counted_in_bytes(self):
        self.assertEqual(encode("a"), b"\x61\x61")
        self.assertEqual(encode("é"), b"\x62\xc3\xa9")
        self.assertEqual(encode(b"ab"), b"\x42ab")
        self.assertEqual(encode(""), b"\x60")
        self.assertEqual(encode(b""), b"\x40")

    def test_collections_carry_definite_length_heads(self):
        self.assertEqual(encode([]), b"\x80")
        self.assertEqual(encode({}), b"\xa0")
        self.assertEqual(encode([1, "a"]), b"\x82\x01\x61\x61")

    def test_maps_are_ordered_by_encoded_key_bytes(self):
        # Canonical order is by the encoded key, so a one-byte key sorts before a
        # two-byte one even when it is the lexicographically longer string, and the
        # writer's insertion order is discarded.
        self.assertEqual(encode({"b": 1, "aa": 2}), b"\xa2\x61\x62\x01\x62\x61\x61\x02")
        self.assertEqual(encode({"b": 1, "aa": 2}), encode({"aa": 2, "b": 1}))

    def test_canonical_ordering_still_decodes_to_the_same_mapping(self):
        self.assertEqual(decode(encode({"b": 1, "aa": 2}), require_map_order=False),
                         {"aa": 2, "b": 1})

    def test_unsupported_value_types_are_refused_before_any_bytes_exist(self):
        refuses(self, "UNSUPPORTED_TYPE", encode, 1.5)
        refuses(self, "UNSUPPORTED_TYPE", encode, {1, 2})
        refuses(self, "MAP_KEY_TYPE", encode, {1: "a"})


class LimitsTests(unittest.TestCase):
    """Every ceiling is a configured bound, and a bound out of range is a refusal."""

    def test_configuration_bounds_are_enforced(self):
        for kwargs in ({"max_bytes": 0}, {"max_bytes": 65537}, {"max_items": 0},
                       {"max_items": 1025}, {"max_depth": 0}, {"max_depth": 33},
                       {"max_string": 0}, {"max_string": 65537},
                       {"max_bytes": True}, {"max_items": "64"}):
            with self.subTest(**kwargs):
                refuses(self, "LIMIT_CONFIGURATION", Limits, **kwargs)

    def test_encoder_bounds_refuse_instead_of_truncating(self):
        refuses(self, "BYTE_LIMIT", encode, "aaaa", Limits(max_bytes=2))
        refuses(self, "STRING_LIMIT", encode, "x" * 5, Limits(max_string=4))
        refuses(self, "STRING_LIMIT", encode, b"x" * 5, Limits(max_string=4))
        refuses(self, "ITEM_LIMIT", encode, [1, 2, 3], Limits(max_items=2))
        refuses(self, "DEPTH_LIMIT", encode, [[1]], Limits(max_depth=1))
        refuses(self, "DEPTH_LIMIT", encode, [{"a": 1}], Limits(max_depth=1))

    def test_nested_empty_map_is_allowed_at_the_depth_ceiling(self):
        # The guard refuses a *populated* map at the ceiling because its values would
        # exceed it; an empty map has no value to overflow.
        self.assertEqual(encode([{}], Limits(max_depth=1)), b"\x81\xa0")

    def test_collection_limits_are_per_path_bounds(self):
        self.assertEqual(encode({"a": [1, 2]}, Limits(max_items=8),
                                collection_limits=((("a",), 2),)),
                         b"\xa1\x61\x61\x82\x01\x02")
        refuses(self, "ITEM_LIMIT", encode, {"a": [1, 2]}, Limits(max_items=8),
                collection_limits=((("a",), 1),))
        # The bound is per path, so a sibling container keeps the default headroom.
        wire = encode({"a": [1, 2], "b": [1, 2]}, Limits(max_items=8))
        self.assertEqual(decode(wire, Limits(max_items=8),
                                collection_limits=((("b",), 2),)),
                         {"a": [1, 2], "b": [1, 2]})
        refuses(self, "ITEM_LIMIT", decode, wire, Limits(max_items=8),
                collection_limits=((("a",), 1),))

    def test_collection_rule_shapes_are_refused(self):
        for rules in ([(("a",), 1)], (("a",), 1), (("a", 1, 2)), ((1,), 1),
                      ((("",), 1),), ((("a",), 1), (("a",), 2)),
                      ((("a",), -1),), ((("a",), "1"),),
                      ((("a", "b", "c", "d", "e", "f", "g", "h", "i"), 1),)):
            with self.subTest(rules=rules):
                refuses(self, "SCHEMA_COLLECTION_RULES", encode, {"a": [1]}, Limits(),
                        collection_limits=rules)


class DecodeWireTests(unittest.TestCase):
    """The reader refuses anything a writer of this profile could not have produced."""

    def test_round_trip_for_the_admitted_value_space(self):
        for value in (0, -1, 2**64 - 1, True, False, None, "", b"", "héllo",
                      [1, [2, [3]], {"a": None}], {"x": {"y": [b"z", "z"]}}):
            with self.subTest(value=value):
                self.assertEqual(decode(encode(value)), value)

    def test_input_type_and_length_are_checked_first(self):
        refuses(self, "INPUT_TYPE", decode, "not bytes")
        refuses(self, "BYTE_LIMIT", decode, b"\x00\x00", Limits(max_bytes=1))
        self.assertEqual(decode(b"\x00"), 0)

    def test_truncation_is_refused_at_every_level(self):
        for wire in (b"", b"\x18", b"\x62\x61", b"\x83\x01", b"\xa1\x61\x61", b"\x1b\x00"):
            with self.subTest(wire=wire):
                refuses(self, "TRUNCATED", decode, wire)

    def test_trailing_data_is_refused(self):
        refuses(self, "TRAILING_DATA", decode, b"\x01\x02")

    def test_non_minimal_argument_widths_are_refused(self):
        refuses(self, "NON_MINIMAL", decode, b"\x18\x17")
        refuses(self, "NON_MINIMAL", decode, b"\x19\x00\xff")
        refuses(self, "NON_MINIMAL", decode, b"\x1a\x00\x00\xff\xff")
        refuses(self, "NON_MINIMAL", decode, b"\x1b\x00\x00\x00\x00\xff\xff\xff\xff")
        self.assertEqual(decode(b"\x1a\x00\x01\x00\x00"), 65536)

    def test_indefinite_length_and_reserved_codes_are_refused(self):
        refuses(self, "UNSUPPORTED_ARGUMENT", decode, b"\x9f\x01\xff")
        refuses(self, "UNSUPPORTED_ARGUMENT", decode, b"\x9c")
        refuses(self, "UNSUPPORTED_ARGUMENT", decode, b"\xbf\x61\x61\xff")

    def test_simple_and_tag_majors_are_outside_the_profile(self):
        refuses(self, "UNSUPPORTED_TYPE", decode, b"\xf0")
        refuses(self, "UNSUPPORTED_TYPE", decode, b"\xfa\x00\x00\x00\x00")
        refuses(self, "UNSUPPORTED_TYPE", decode, b"\xfb" + b"\x00" * 8)
        refuses(self, "UNSUPPORTED_TYPE", decode, b"\xc0\x00")

    def test_text_must_be_valid_utf8_and_within_the_string_bound(self):
        refuses(self, "UTF8", decode, b"\x61\xff")
        refuses(self, "STRING_LIMIT", decode, b"\x7a\x00\x01\x00\x00")
        refuses(self, "STRING_LIMIT", decode, b"\x42\x00\x00", Limits(max_string=1))

    def test_map_keys_must_be_text_items(self):
        refuses(self, "MAP_KEY_TYPE", decode, b"\xa1\x00\x00")
        refuses(self, "MAP_KEY_TYPE", decode, b"\xa1\x41\x61\x01")
        self.assertEqual(decode(b"\xa0"), {})

    def test_map_order_is_strict_unless_relaxed_and_duplicates_always_refuse(self):
        refuses(self, "MAP_KEY_ORDER_OR_DUPLICATE", decode, b"\xa2\x61\x62\x01\x61\x61\x02")
        self.assertEqual(decode(b"\xa2\x61\x62\x01\x61\x61\x02", require_map_order=False),
                         {"b": 1, "a": 2})
        refuses(self, "MAP_KEY_ORDER_OR_DUPLICATE", decode, b"\xa2\x61\x61\x01\x61\x61\x02",
                require_map_order=False)
        refuses(self, "MAP_ORDER_CONFIGURATION", decode, b"\xa0", require_map_order="yes")

    def test_decoder_bounds_apply_to_wire_collections(self):
        refuses(self, "ITEM_LIMIT", decode, b"\x83\x01\x02\x03", Limits(max_items=2))
        refuses(self, "DEPTH_LIMIT", decode, b"\x81\x81\x01", Limits(max_depth=1))


class RecordSchemaTests(unittest.TestCase):
    """The record contract is closed: exact fields, exact types, exact version."""

    def schema(self, **kwargs) -> RecordSchema:
        defaults = {"version": 1,
                    "fields": (("n", int), ("s", str), ("b", bytes), ("flag", bool),
                               ("nil", NONE_TYPE), ("lst", list), ("mp", dict))}
        defaults.update(kwargs)
        return RecordSchema(**defaults)

    def sample(self, **kwargs) -> dict:
        record = {"n": 7, "s": "text", "b": b"\x00\x01", "flag": True, "nil": None,
                  "lst": [1, 2], "mp": {"k": "v"}}
        record.update(kwargs)
        return record

    def test_record_round_trip_keeps_the_field_set_and_types(self):
        schema = self.schema()
        wire = schema.encode(self.sample())
        self.assertEqual(schema.decode(wire), self.sample())
        self.assertEqual(decode(wire), {"fields": self.sample(), "version": 1})

    def test_missing_or_extra_or_mistyped_fields_are_refused(self):
        schema = self.schema()
        refuses(self, "RECORD_FIELDS", schema.encode, {"n": 1})
        refuses(self, "RECORD_FIELDS", schema.encode, dict(self.sample(), extra=1))
        refuses(self, "RECORD_FIELDS", schema.encode, [1, 2])
        refuses(self, "RECORD_TYPE", schema.encode, self.sample(n="7"))
        # A bool is not an int here: the schema is exact, not Pythonically loose.
        refuses(self, "RECORD_TYPE", schema.encode, self.sample(n=True))
        refuses(self, "RECORD_TYPE", schema.encode, self.sample(flag=1))
        refuses(self, "RECORD_TYPE", schema.encode, self.sample(nil=False))

    def test_wrong_version_envelope_and_wire_are_refused(self):
        newer = self.schema(version=2)
        refuses(self, "RECORD_VERSION", newer.decode, self.schema().encode(self.sample()))
        refuses(self, "RECORD_ENVELOPE", self.schema().decode, encode({"a": 1}))
        refuses(self, "RECORD_ENVELOPE", self.schema().decode, encode({"version": 1}))
        refuses(self, "RECORD_ENVELOPE", self.schema().decode, encode([1, 2]))

    def test_decoder_revalidates_the_record_it_reads(self):
        forged = encode({"version": 1, "fields": self.sample(n="not an int")})
        refuses(self, "RECORD_TYPE", self.schema().decode, forged)
        missing = encode({"version": 1, "fields": {"n": 1}})
        refuses(self, "RECORD_FIELDS", self.schema().decode, missing)

    def test_schema_configuration_is_refused_at_construction(self):
        cases = ({"version": 0}, {"version": 2**64}, {"version": "1"})
        for kwargs in cases:
            with self.subTest(**kwargs):
                refuses(self, "SCHEMA_VERSION", RecordSchema,
                        **dict({"fields": (("n", int),)}, **kwargs))
        bad_fields = ([(("n", int), ("n", str))], (("n",),), (("", int),),
                      (("n", float),), (("n", [1]),))
        for fields in bad_fields:
            with self.subTest(fields=fields):
                refuses(self, "SCHEMA_FIELDS", RecordSchema, version=1, fields=fields)
        refuses(self, "SCHEMA_COLLECTION_RULES", RecordSchema, version=1,
                fields=(("n", int),), collection_limits=((("missing",), 1),))

    def test_schema_collection_rules_apply_inside_the_record(self):
        schema = self.schema(collection_limits=((("lst",), 1),))
        self.assertEqual(schema.decode(schema.encode(self.sample(lst=[1]))),
                         self.sample(lst=[1]))
        refuses(self, "ITEM_LIMIT", schema.encode, self.sample(lst=[1, 2]))
        # An unrelated container field is unbounded by that rule.
        self.schema().encode(self.sample(lst=[1, 2, 3]))


if __name__ == "__main__":
    unittest.main()
