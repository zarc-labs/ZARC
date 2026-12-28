"""Cross-binding, actual library peer and refusal tests for the fixture."""
# SPDX-License-Identifier: Apache-2.0
import csv
from io import StringIO
import importlib.util
from pathlib import Path
import unittest
from engineering.simulation import typed_observation as obs

VALUE = {"version": 1, "producer": "ECU_A", "epoch": 1, "generation": 0, "tick": 0, "value": -1,
         "quality": 2, "origin": "fixture"}
# Canonical payloads serialized before the origin field existed. They are kept
# verbatim: a record without provenance must be refused, not repaired.
LEGACY_JSON = b'{"epoch":1,"generation":0,"producer":"ECU_A","quality":2,"tick":0,"value":-1,"version":1}'
LEGACY_CBOR = bytes.fromhex("a7647469636b006565706f6368016576616c756520677175616c697479026776657273696f6e01"
                            "6870726f6475636572654543555f416a67656e65726174696f6e00")
LEGACY_PROTO = bytes.fromhex("080112054543555f4118012000280030013802")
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
                             ("producer", "x"*33), ("producer", ""), ("value", 1.0),
                             ("origin", "live"), ("origin", "Runtime"), ("origin", "runtime "),
                             ("origin", "fixture" * 2), ("origin", ""), ("origin", "demo\n"),
                             ("origin", None), ("origin", 0), ("origin", True)):
            for binding in ("json", "cbor"):
                with self.subTest(field=field, value=value, binding=binding), self.assertRaises(obs.ObservationError):
                    obs.encode({**VALUE, field: value}, binding)
        for boundary in ({**VALUE, "producer": "x"*32, "epoch": 2**32-1, "value": -2**31},
                         {**VALUE, "generation": 2**32-1, "tick": 2**32-1, "value": 2**31-1}):
            for binding in ("json", "cbor") + (("protobuf",) if HAS_PROTO else ()):
                self.assertEqual(obs.decode(obs.encode(boundary, binding), binding), boundary)

    def test_origin_is_required_and_closed(self):
        schema = obs.json_schema()
        self.assertIn("origin", schema["required"])
        self.assertEqual(schema["properties"]["origin"]["enum"], list(obs.ORIGINS))
        self.assertEqual(set(obs.ORIGINS), {"runtime", "simulated", "fixture", "demo"})
        for binding in ("json", "cbor") + (("protobuf",) if HAS_PROTO else ()):
            for token in obs.ORIGINS:
                record = {**VALUE, "origin": token}
                with self.subTest(binding=binding, token=token):
                    self.assertEqual(obs.decode(obs.encode(record, binding), binding), record)
            # A hand-constructed record cannot omit origin on any binding.
            with self.subTest(binding=binding, case="absent"):
                with self.assertRaises(obs.ObservationError):
                    obs.encode({key: VALUE[key] for key in VALUE if key != "origin"}, binding)

    def test_pre_origin_records_are_refused_not_defaulted(self):
        vectors = (("json", LEGACY_JSON), ("cbor", LEGACY_CBOR), ("protobuf", LEGACY_PROTO))
        for binding, legacy in vectors:
            if binding == "protobuf" and not HAS_PROTO:
                continue
            with self.subTest(binding=binding):
                with self.assertRaises(obs.ObservationError) as caught:
                    obs.decode(legacy, binding)
                self.assertEqual(str(caught.exception), "ORIGIN_ABSENT")

    def test_no_call_site_claims_an_unearned_origin(self):
        """No site in this repository has live, simulated or demo authority yet.

        Relabelling a fixture record as ``runtime`` is the exact provenance
        failure this field exists to prevent, so the honest classification of
        every current producer is pinned here and must be reviewed with the
        admission evidence that would change it.
        """
        root = Path(__file__).resolve().parents[2]
        producers = ("src/engineering/local_exchange/observation_replay.py",
                     "src/engineering/platform/native_conversion_mapping.py",
                     "src/engineering/simulation/observation_receiver.py",
                     "src/engineering/simulation/signal_conversion.py",
                     "simulation/typed-observation-native/peer.c")
        for relative in producers:
            source = (root / relative).read_text(encoding="utf-8")
            for claim in ("runtime", "simulated", "demo"):
                for shape in (f'origin="{claim}"', f'"origin": "{claim}"', f"'origin': '{claim}'",
                              f"ZARC_OBS_ORIGIN_{claim.upper()}"):
                    self.assertNotIn(shape, source, f"{relative} claims {claim}")
        self.assertIn('origin="fixture"', (root / producers[0]).read_text(encoding="utf-8"))
        self.assertIn('origin="fixture"', (root / producers[1]).read_text(encoding="utf-8"))
        self.assertIn("ZARC_OBS_ORIGIN_FIXTURE", (root / producers[4]).read_text(encoding="utf-8"))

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
        wire = bytes.fromhex("080112054543555f4118012000280030013802420766697874757265")
        self.assertEqual(obs.encode(VALUE, "protobuf"), wire)
        self.assertEqual(obs.decode(wire, "protobuf"), VALUE)
        for binding in ("json", "cbor"):
            self.assertEqual(obs.transcode(obs.transcode(wire, "protobuf", binding), binding, "protobuf"), wire)
        cls = obs.protobuf_class()
        peer = cls.FromString(wire)
        self.assertEqual(peer.producer, "ECU_A")
        self.assertEqual(peer.origin, "fixture")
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
                    {**VALUE, "producer": "ECU_A\n"}, {**VALUE, "origin": "live"}, {**VALUE, "origin": "RUNTIME"},
                    {**VALUE, "origin": 0}, {**VALUE, "origin": None}):
            self.assertFalse(validator.is_valid(bad), bad)
        # The schema itself makes origin mandatory, independent of the codec.
        self.assertFalse(validator.is_valid({key: VALUE[key] for key in VALUE if key != "origin"}))
        self.assertTrue(validator.is_valid({**VALUE, "origin": "runtime"}))
        schema["properties"]["origin"]["enum"].append("live")
        self.assertNotIn("live", obs.json_schema()["properties"]["origin"]["enum"])
        relaxed = obs.json_schema()
        del relaxed["required"][relaxed["required"].index("origin")]
        self.assertTrue(Draft202012Validator(relaxed)
                        .is_valid({key: VALUE[key] for key in VALUE if key != "origin"}))
        self.assertIn("origin", obs.json_schema()["required"])
        schema["properties"]["quality"]["enum"].append(99)
        self.assertNotIn(99, obs.json_schema()["properties"]["quality"]["enum"])

HEADER = "version,producer,epoch,generation,tick,value,quality,origin"
ROW = "1,ECU_A,1,0,9,-2147483648,2,fixture"
RECORD = dict(version=1, producer="ECU_A", epoch=1, generation=0, tick=9,
              value=-2147483648, quality=2, origin="fixture")


class CsvInteroperability(unittest.TestCase):
    def test_external_reader_and_writer(self):
        expected = (HEADER + "\r\n" + ROW + "\r\n").encode("ascii")
        self.assertEqual(obs.export_csv([RECORD]), expected)
        rows = list(csv.DictReader(StringIO(expected.decode("ascii"))))
        self.assertEqual(rows[0]["value"], "-2147483648")
        self.assertEqual(rows[0]["origin"], "fixture")
        stream = StringIO(newline="")
        writer = csv.writer(stream, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(HEADER.split(","))
        writer.writerow(ROW.split(","))
        self.assertEqual(obs.import_csv(stream.getvalue().encode("ascii")), (RECORD,))
        self.assertEqual(obs.import_csv(obs.export_csv([RECORD, RECORD])), (RECORD, RECORD))

    def test_refusals(self):
        cases = (HEADER + "\n", HEADER + "\n" + ROW + ",extra\n",
                 HEADER.replace("origin", "quality") + "\n" + ROW + "\n",
                 HEADER + "\n" + ROW.replace("-2147483648", "-2147483649") + "\n",
                 HEADER + "\n" + ROW.replace(",9,", ",09,") + "\n",
                 HEADER + "\n" + ROW.replace("fixture", "") + "\n",
                 HEADER + "\n" + ROW.replace("ECU_A", "=formula") + "\n",
                 HEADER + "\n" + (ROW + "\n") * 257)
        for value in cases:
            with self.subTest(value=value[:100]), self.assertRaises(obs.ObservationError):
                obs.import_csv(value.encode("ascii"))
        for value in (b"", b"\xff", b"x" * 65537):
            with self.assertRaises(obs.ObservationError):
                obs.import_csv(value)
        with self.assertRaises(obs.ObservationError):
            obs.export_csv([{**RECORD, "value": True}])


class JsonDocumentInteroperability(unittest.TestCase):
    def test_reference_json_and_canonical_projection(self):
        import json
        raw = json.dumps(VALUE, indent=2, ensure_ascii=False).encode("utf-8")
        self.assertEqual(obs.import_json(raw), VALUE)
        self.assertEqual(obs.encode(obs.import_json(raw), "json"), obs.encode(VALUE, "json"))
        with self.assertRaises(obs.ObservationError):
            obs.decode(raw, "json")
        for bad in (b'{"version":1,"version":1}', b'{"value":NaN}',
                    raw.replace(b'"value": -1', b'"value": -1.0'),
                    raw.replace(b'"origin": "fixture"', b'"origin": null')):
            with self.assertRaises(obs.ObservationError):
                obs.import_json(bad)


@unittest.skipUnless(HAS_PROTO, "protobuf runtime absent")
class ProtobufDocumentInteroperability(unittest.TestCase):
    def test_reference_noncanonical_field_order(self):
        # Independent wire pieces in descending order, using the existing
        # proto2 field numbers and canonical scalar encodings.
        pieces = ("420766697874757265", "3802", "3001", "2800", "2000",
                  "1801", "12054543555f41", "0801")
        raw = bytes.fromhex("".join(pieces))
        self.assertEqual(obs.import_protobuf(raw), VALUE)
        self.assertEqual(obs.protobuf_class().FromString(raw).producer, "ECU_A")
        with self.assertRaises(obs.ObservationError):
            obs.decode(raw, "protobuf")
        for bad in (raw[:-2], raw + bytes.fromhex("0801"), raw + bytes.fromhex("4801"),
                    raw[:-2] + bytes.fromhex("088100")):
            with self.assertRaises(obs.ObservationError):
                obs.import_protobuf(bad)


if __name__ == "__main__":
    unittest.main()
