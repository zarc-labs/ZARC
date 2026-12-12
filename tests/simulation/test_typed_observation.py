"""Cross-binding, actual library peer and refusal tests for the fixture."""
# SPDX-License-Identifier: MIT
import importlib.util
import unittest
from engineering.simulation import typed_observation as obs

VALUE = {"version": 1, "producer": "ECU_A", "epoch": 1, "generation": 0, "tick": 0, "value": -1, "quality": 2}
try:
    HAS_PROTO = importlib.util.find_spec("google.protobuf") is not None
except ModuleNotFoundError:
    HAS_PROTO = False


class TypedObservationTests(unittest.TestCase):
    def test_json_cbor_cross_binding(self):
        for source in ("json", "cbor"):
            for target in ("json", "cbor"):
                wire = obs.encode(VALUE, source)
                self.assertEqual(obs.decode(obs.transcode(wire, source, target), target), VALUE)
                self.assertEqual(obs.encode(dict(reversed(list(VALUE.items()))), source), wire)

    def test_bounds_and_types(self):
        for field, value in (("version", 2), ("version", True), ("epoch", 0), ("generation", -1),
                             ("tick", 2**32), ("value", 2**31), ("quality", 3), ("producer", "a\n"),
                             ("producer", "x"*33), ("producer", ""), ("value", 1.0)):
            for binding in ("json", "cbor"):
                with self.subTest(field=field, value=value, binding=binding), self.assertRaises(obs.ObservationError):
                    obs.encode({**VALUE, field: value}, binding)
        for boundary in ({**VALUE, "producer": "x"*32, "epoch": 2**32-1, "value": -2**31},
                         {**VALUE, "generation": 2**32-1, "tick": 2**32-1, "value": 2**31-1}):
            for binding in ("json", "cbor") + (("protobuf",) if HAS_PROTO else ()):
                self.assertEqual(obs.decode(obs.encode(boundary, binding), binding), boundary)

    def test_bad_json_recovery(self):
        wire = obs.encode(VALUE, "json")
        for bad in (b"", b" " + wire, wire+b"\n", b"{"+b'"version":1,'+wire[1:],
                    b"{\"x\":[1]}", b"{\"x\":{}}", b"\xff", b"x"*513, b"null", b"}"):
            with self.subTest(bad=bad), self.assertRaises(obs.ObservationError):
                obs.decode(bad, "json")
            self.assertEqual(obs.decode(wire, "json"), VALUE)

    def test_bad_cbor_and_bindings(self):
        from engineering.simulation import typed_cbor
        for bad in (b"\xff", typed_cbor.encode({**VALUE, "extra": 1}), typed_cbor.encode({**VALUE, "quality": 7})):
            with self.assertRaises(obs.ObservationError):
                obs.decode(bad, "cbor")
        for record in ({}, {**VALUE, "extra": 1}):
            with self.assertRaises(obs.ObservationError):
                obs.encode(record, "json")
        with self.assertRaises(obs.ObservationError):
            obs.encode(VALUE, "unsupported")
        with self.assertRaises(obs.ObservationError):
            obs.decode(b"x", "unsupported")

    @unittest.skipUnless(HAS_PROTO, "protobuf runtime absent")
    def test_actual_protobuf_golden_and_cross_binding(self):
        wire = bytes.fromhex("080112054543555f4118012000280030013802")
        self.assertEqual(obs.encode(VALUE, "protobuf"), wire)
        self.assertEqual(obs.decode(wire, "protobuf"), VALUE)
        for binding in ("json", "cbor"):
            self.assertEqual(obs.transcode(obs.transcode(wire, "protobuf", binding), binding, "protobuf"), wire)
        cls = obs.protobuf_class()
        peer = cls.FromString(wire)
        self.assertEqual(peer.producer, "ECU_A")
        self.assertTrue(peer.IsInitialized())
        self.assertEqual(peer.SerializeToString(deterministic=True), wire)

    @unittest.skipUnless(HAS_PROTO, "protobuf runtime absent")
    def test_protobuf_refusals(self):
        wire = obs.encode(VALUE, "protobuf")
        for bad in (wire[:-1], wire+b"\x08\x01", wire+b"\x40\x01", b"\x08\x81\x00"+wire[2:],
                    b"\x08\xff\xff\xff\xff\x10"+wire[2:], b"\x08\x02"+wire[2:],
                    wire[:3]+b"\x21"+wire[4:], b"\x0b"+wire[1:], wire[:2]+b"\x12\x01\xff"+wire[9:]):
            with self.subTest(bad=bad), self.assertRaises(obs.ObservationError):
                obs.decode(bad, "protobuf")
            self.assertEqual(obs.decode(wire, "protobuf"), VALUE)

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema runtime absent")
    def test_generated_json_schema(self):
        from jsonschema import Draft202012Validator
        schema = obs.json_schema()
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        self.assertTrue(validator.is_valid(VALUE))
        for bad in ({**VALUE, "quality": 3}, {**VALUE, "epoch": 0}, {**VALUE, "version": True}, {**VALUE, "extra": 1},
                    {**VALUE, "producer": "ECU_A\n"}):
            self.assertFalse(validator.is_valid(bad))
        schema["properties"]["quality"]["enum"].append(99)
        self.assertNotIn(99, obs.json_schema()["properties"]["quality"]["enum"])

if __name__ == "__main__":
    unittest.main()
