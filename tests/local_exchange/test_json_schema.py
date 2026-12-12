# SPDX-License-Identifier: MIT
import unittest

from engineering.local_exchange.json_schema import SchemaDefinitionError, validate


class JsonSchemaTests(unittest.TestCase):
    def test_required_and_additional_properties(self):
        schema = {
            "type": "object",
            "required": ["a"],
            "additionalProperties": False,
            "properties": {"a": {"type": "integer"}},
        }
        self.assertEqual(validate({"a": 1}, schema), [])
        self.assertIn("missing required property 'a'", " ".join(validate({}, schema)))
        self.assertIn("unexpected property 'b'", " ".join(validate({"a": 1, "b": 2}, schema)))

    def test_pattern_enum_and_number_bounds(self):
        schema = {
            "type": "object",
            "properties": {
                "id": {"type": "string", "pattern": "^X-[0-9]+$"},
                "mode": {"enum": ["a", "b"]},
                "value": {"type": "number", "minimum": 1, "maximum": 5},
            },
        }
        self.assertEqual(validate({"id": "X-1", "mode": "a", "value": 3}, schema), [])
        messages = " ".join(validate({"id": "Y", "mode": "c", "value": 9}, schema))
        self.assertIn("does not match pattern", messages)
        self.assertIn("is not one of", messages)
        self.assertIn("greater than maximum", messages)

    def test_ref_and_one_of(self):
        schema = {
            "$defs": {"small": {"type": "integer", "maximum": 3}},
            "oneOf": [
                {"$ref": "#/$defs/small"},
                {"type": "object", "required": ["kind"], "properties": {"kind": {"const": "big"}}},
            ],
        }
        self.assertEqual(validate(2, schema), [])
        self.assertEqual(validate({"kind": "big"}, schema), [])
        self.assertIn("exactly one oneOf branch", " ".join(validate(9, schema)))

    def test_unknown_keyword_is_a_schema_error(self):
        with self.assertRaises(SchemaDefinitionError):
            validate({}, {"type": "object", "require": ["a"]})

    def test_boolean_is_not_integer(self):
        self.assertIn("expected type", " ".join(validate(True, {"type": "integer"})))


if __name__ == "__main__":
    unittest.main()
