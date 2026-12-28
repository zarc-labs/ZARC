"""Golden, bounds, recovery and optional independent CBOR peer checks."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import unittest

from engineering.simulation.typed_cbor import CborError, Limits, RecordSchema, decode, encode


class TypedCborTests(unittest.TestCase):
    def test_golden_vectors(self):
        for value, wire in (
            (0, "00"), (23, "17"), (24, "1818"), (255, "18ff"),
            (256, "190100"), (65536, "1a00010000"), (2**32, "1b0000000100000000"),
            (2**64 - 1, "1bffffffffffffffff"), (-1, "20"), (-25, "3818"),
            (-2**64, "3bffffffffffffffff"), (b"abc", "43616263"),
            ("ü", "62c3bc"), (False, "f4"), (True, "f5"), (None, "f6"),
            ([1, 2, 3], "83010203"), ({"b": 2, "a": 1}, "a2616101616202"),
        ):
            with self.subTest(wire=wire):
                expected = bytes.fromhex(wire)
                self.assertEqual(encode(value), expected)
                self.assertEqual(decode(expected), value)
                self.assertIs(type(decode(expected)), type(value))

    def test_nested_and_map_order(self):
        value = {"aa": [None, {"x": -4}], "z": b"\x00", "a": True}
        self.assertEqual(decode(encode(value)), value)
        self.assertEqual(encode(value), encode(dict(reversed(list(value.items())))))

    def test_exact_bounds(self):
        limits = Limits(max_bytes=5, max_items=2, max_depth=1, max_string=4)
        for value in (b"1234", [1, 2], {"a": 1}, "üü"):
            self.assertEqual(decode(encode(value, limits), limits), value)
        for value in (b"12345", [1, 2, 3], [[1]], "üüü", [b"1234"]):
            with self.subTest(value=value), self.assertRaises(CborError):
                encode(value, limits)
        for wire in ("453132333435", "83010203", "818101", "656162636465", "814431323334"):
            with self.subTest(wire=wire), self.assertRaises(CborError):
                decode(bytes.fromhex(wire), limits)

    def test_malformed_and_recovery(self):
        for wire in ("", "1800", "1900ff", "1a0000ffff", "1b00000000ffffffff", "9f01ff",
                     "bf616101ff", "a2616101616102", "a2616201616102", "a10102", "62c328",
                     "c000", "f93e00", "f7", "00ff", "440102", "5bffffffffffffffff",
                     "9bffffffffffffffff", "a2616101"):
            with self.subTest(wire=wire), self.assertRaises(CborError):
                decode(bytes.fromhex(wire))
            self.assertEqual(decode(b"\x01"), 1)

    def test_encode_refusals(self):
        for value in (2**64, -2**64 - 1, 1.5, (1,), {1: 2}, "\ud800", object()):
            with self.subTest(kind=type(value)), self.assertRaises(CborError):
                encode(value)
        cyclic = []
        cyclic.append(cyclic)
        with self.assertRaisesRegex(CborError, "DEPTH_LIMIT"):
            encode(cyclic)
        with self.assertRaisesRegex(CborError, "INPUT_TYPE"):
            decode(bytearray(b"\x00"))

    def test_limit_configuration(self):
        for kwargs in ({"max_bytes": 0}, {"max_depth": 33}, {"max_items": True},
                       {"max_string": 65537}):
            with self.subTest(kwargs=kwargs), self.assertRaises(CborError):
                Limits(**kwargs)

    def test_schema_version_and_types(self):
        schema = RecordSchema(1, (("value", int), ("valid", bool)))
        value = {"value": 4, "valid": True}
        self.assertEqual(schema.decode(schema.encode(value)), value)
        for bad in ({"value": True, "valid": True}, {"value": 4}, {**value, "extra": 0}):
            with self.subTest(bad=bad), self.assertRaises(CborError):
                schema.encode(bad)
            with self.assertRaises(CborError):
                schema.decode(encode({"version": 1, "fields": bad}))
        for version in (2, True, "1"):
            with self.assertRaisesRegex(CborError, "RECORD_VERSION"):
                schema.decode(encode({"version": version, "fields": value}))
        with self.assertRaisesRegex(CborError, "RECORD_ENVELOPE"):
            schema.decode(encode(value))
        self.assertEqual(schema.decode(schema.encode(value)), value)

    def test_schema_configuration(self):
        for version, fields in ((True, ()), (1, (("x", float),)),
                                (1, (("x", int), ("x", bool))), (1, (("", int),)),
                                (1, ("x",)), (1, [])):
            with self.subTest(fields=fields), self.assertRaises(CborError):
                RecordSchema(version, fields)

    def test_schema_specific_collection_limits(self):
        schema = RecordSchema(1, (("samples", list), ("meta", dict)),
                              collection_limits=((("samples",), 2),
                                                 (("samples", None), 1),
                                                 (("meta",), 1)))
        valid = {"samples": [[1], [2]], "meta": {"a": 0}}
        self.assertEqual(schema.decode(schema.encode(valid)), valid)
        for bad in ({"samples": [[1], [2], [3]], "meta": {}},
                    {"samples": [[1, 2]], "meta": {}},
                    {"samples": [], "meta": {"a": 1, "b": 2}}):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(CborError, "ITEM_LIMIT"):
                    schema.encode(bad)
                with self.assertRaisesRegex(CborError, "ITEM_LIMIT"):
                    schema.decode(encode({"version": 1, "fields": bad}))
                self.assertEqual(schema.decode(schema.encode(valid)), valid)

    def test_collection_header_refused_before_children(self):
        # The declared count exceeds the allocated bound even without a payload.
        with self.assertRaisesRegex(CborError, "ITEM_LIMIT"):
            decode(bytes.fromhex("83"), collection_limits=(((), 2),))
        with self.assertRaisesRegex(CborError, "ITEM_LIMIT"):
            decode(bytes.fromhex("a2"), collection_limits=(((), 1),))
        self.assertEqual(decode(bytes.fromhex("80"), collection_limits=(((), 0),)), [])

    def test_collection_rule_configuration(self):
        for rules in (((("absent",), 1),), ((("x",), -1),),
                      ((("x",), True),), ((("x",), 1), (("x",), 2))):
            with self.subTest(rules=rules), self.assertRaises(CborError):
                RecordSchema(1, (("x", list),), collection_limits=rules)

    @unittest.skipUnless(importlib.util.find_spec("cbor2"), "optional cbor2 peer unavailable")
    def test_independent_peer(self):
        import cbor2

        value = {"aa": [1, -24, True], "z": b"\x00", "a": "ü"}
        self.assertEqual(cbor2.loads(encode(value)), value)
        self.assertEqual(decode(cbor2.dumps(value, canonical=True)), value)
        self.assertEqual(cbor2.dumps(value, canonical=True), encode(value))


class CborDocumentInteroperability(unittest.TestCase):
    def test_reference_unordered_map(self):
        raw = bytes.fromhex("a2616202616101")
        self.assertEqual(decode(raw, require_map_order=False), {"b": 2, "a": 1})
        self.assertEqual(encode(decode(raw, require_map_order=False)).hex(), "a2616101616202")
        with self.assertRaises(CborError):
            decode(raw)
        for malformed in ("a2616101616102", "a26162026162", "a161611801", "a161610100"):
            with self.subTest(wire=malformed), self.assertRaises(CborError):
                decode(bytes.fromhex(malformed), require_map_order=False)
        with self.assertRaises(CborError):
            decode(raw, require_map_order=1)


if __name__ == "__main__":
    unittest.main()
