"""Verify tracked generated fixture contracts and drift handling."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from engineering.simulation import typed_observation as wire
from engineering.simulation.observation_schema_export import render_artifacts, reconcile

GENERATED = Path(__file__).resolve().parents[2] / "simulation" / "typed-observation-native" / "generated"


class ObservationSchemaExportTests(unittest.TestCase):
    def test_exact_generated_contracts(self):
        artifacts = render_artifacts()
        self.assertEqual(artifacts, render_artifacts())
        self.assertEqual(reconcile(GENERATED), ())
        schema = json.loads(artifacts["observation.schema.json"])
        self.assertEqual(schema, wire.json_schema())
        self.assertIn("origin", schema["required"])
        self.assertEqual(schema["properties"]["origin"]["enum"], list(wire.ORIGINS))
        self.assertIn(b"required string origin = 8;", artifacts["observation.proto"])
        self.assertIn(b"#define ZARC_OBS_ORIGIN_COUNT 4u", artifacts["observation_contract.h"])
        self.assertIn(b"#define ZARC_OBS_TAG_ORIGIN 66u", artifacts["observation_contract.h"])
        # Every declared token is available to the handwritten native table.
        for index, token in enumerate(wire.ORIGINS, start=1):
            upper = token.upper()
            # 1-based identities: zero must stay inadmissible in the native API.
            self.assertIn(f"#define ZARC_OBS_ORIGIN_{upper} {index}u".encode(),
                          artifacts["observation_contract.h"])
            self.assertIn(f'#define ZARC_OBS_ORIGIN_{upper}_TEXT "{token}"'.encode(),
                          artifacts["observation_contract.h"])
            self.assertIn(f"#define ZARC_OBS_ORIGIN_{upper}_LENGTH {len(token)}u".encode(),
                          artifacts["observation_contract.h"])
        for name, tag, kind, _ in wire.FIELDS:
            self.assertIn(f"required {kind} {name} = {tag};".encode(), artifacts["observation.proto"])
            key = (tag << 3) | (2 if kind == "string" else 0)
            self.assertIn(f"#define ZARC_OBS_TAG_{name.upper()} {key}u".encode(), artifacts["observation_contract.h"])

    def test_missing_stale_and_explicit_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "generated"
            names = tuple(render_artifacts())
            self.assertEqual(reconcile(root), names)
            self.assertFalse(root.exists())
            self.assertEqual(reconcile(root, write=True), names)
            self.assertEqual(reconcile(root), ())
            stale = root / names[0]
            stale.write_bytes(b"not the generated contract")
            self.assertEqual(reconcile(root), (names[0],))
            self.assertEqual(stale.read_bytes(), b"not the generated contract")
            self.assertEqual(reconcile(root, write=True), (names[0],))
            self.assertEqual(reconcile(root), ())

    def test_closed_native_layout_and_constraints(self):
        with patch.object(wire, "FIELDS", wire.FIELDS[:-1]):
            with self.assertRaisesRegex(ValueError, "LAYOUT_REVIEW"):
                render_artifacts()
        changed = tuple(("quality", 7, "uint32", {"enum": [0, 2]}) if name == "quality"
                        else (name, tag, kind, rules) for name, tag, kind, rules in wire.FIELDS)
        with patch.object(wire, "FIELDS", changed):
            with self.assertRaisesRegex(ValueError, "CONSTRAINT_REVIEW"):
                render_artifacts()
        # Weakening or extending the closed origin vocabulary needs a review too.
        for origin in (("origin", 8, "string", {"enum": ["runtime", "simulated", "fixture"],
                                                "minLength": 7, "maxLength": 9}),
                       ("origin", 8, "string", {"enum": ["runtime", "simulated", "fixture", "demo", "live"],
                                                "minLength": 4, "maxLength": 9}),
                       ("origin", 8, "string", {"minLength": 1, "maxLength": 32})):
            changed = tuple(origin if name == "origin" else (name, tag, kind, rules)
                            for name, tag, kind, rules in wire.FIELDS)
            with self.subTest(origin=origin[3]), patch.object(wire, "FIELDS", changed):
                with self.assertRaisesRegex(ValueError, "CONSTRAINT_REVIEW"):
                    render_artifacts()
        changed = tuple(("origin", 9, "string", wire.FIELDS[-1][3]) if name == "origin"
                        else (name, tag, kind, rules) for name, tag, kind, rules in wire.FIELDS)
        with patch.object(wire, "FIELDS", changed):
            with self.assertRaisesRegex(ValueError, "LAYOUT_REVIEW"):
                render_artifacts()
        changed = tuple((name, tag, kind, {**rules, "maxLength": 31} if name == "producer" else rules)
                        for name, tag, kind, rules in wire.FIELDS)
        with patch.object(wire, "FIELDS", changed):
            with self.assertRaisesRegex(ValueError, "CONSTRAINT_REVIEW"):
                render_artifacts()

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "JSON Schema runtime absent")
    def test_generated_schema_validity(self):
        from jsonschema import Draft202012Validator
        schema = json.loads(render_artifacts()["observation.schema.json"])
        Draft202012Validator.check_schema(schema)
        validate = Draft202012Validator(schema).is_valid
        record = dict(version=1, producer="ECU_1", epoch=1, generation=0, tick=0, value=0, quality=1,
                      origin="fixture")
        self.assertTrue(validate(record))
        self.assertFalse(validate({key: value for key, value in record.items() if key != "origin"}))
        self.assertFalse(validate({**record, "origin": "live"}))
        self.assertFalse(validate({**record, "origin": "Runtime"}))
        self.assertFalse(validate({**record, "origin": ""}))
        self.assertFalse(validate({**record, "origin": 0}))
        self.assertFalse(validate({**record, "origin": None}))
        for token in wire.ORIGINS:
            self.assertTrue(validate({**record, "origin": token}), token)
        for producer in ("ECU_1\n", "ECU_1\r", "ECU_1!", "", "x"*33):
            self.assertFalse(validate({**record, "producer": producer}))

if __name__ == "__main__":
    unittest.main()
