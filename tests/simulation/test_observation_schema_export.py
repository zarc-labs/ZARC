"""Verify tracked generated fixture contracts and drift handling."""
# SPDX-License-Identifier: MIT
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
        self.assertEqual(json.loads(artifacts["observation.schema.json"]), wire.json_schema())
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
        changed = (*wire.FIELDS[:-1], ("quality", 7, "uint32", {"enum": [0, 2]}))
        with patch.object(wire, "FIELDS", changed):
            with self.assertRaisesRegex(ValueError, "CONSTRAINT_REVIEW"):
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
        record = dict(version=1, producer="ECU_1", epoch=1, generation=0, tick=0, value=0, quality=1)
        self.assertTrue(validate(record))
        for producer in ("ECU_1\n", "ECU_1\r", "ECU_1!", "", "x"*33):
            self.assertFalse(validate({**record, "producer": producer}))

if __name__ == "__main__":
    unittest.main()
