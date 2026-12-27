# SPDX-License-Identifier: Apache-2.0
"""Applicator and annotation keywords in the OAIF structural subset.

`engineering.integration.oaif.validate` refuses a schema that reaches for a keyword it does not
implement, so every keyword added to that subset needs two kinds of proof: that a
document the grammar admits still validates, and that a document it does not still
refuses. A keyword implemented only in the accepting direction is a silently widened
surface, which is the failure mode the refusal exists to prevent.

The module also carries the pinned-schema gate: `schema_keywords` walks the
containers a real schema can hide subschemas in, and this file asserts its footprint
is inside the implemented subset for every schema artifact ZARC ships or pins. That
assertion is what `validate.py`'s docstring had long described as existing.
"""
from pathlib import Path
import json
import unittest

from engineering.integration.oaif import authority
from engineering.integration.oaif.crosscheck import crosscheck
from engineering.integration.oaif.validate import (ANNOTATION_KEYWORDS, SUPPORTED_KEYWORDS, SchemaError,
                                        check_schema, schema_keywords, validate)

ROOT = Path(__file__).resolve().parents[1]
PIN_PATH = ROOT / "docs" / "governance" / "oaif-2-0-0-candidate-pin.json"
VENDORED_SCHEMAS = (ROOT / "src" / "engineering" / "integration" / "oaif_candidate" / "vectors" /
                    "oaif200-candidate" / "schemas")


class AllOfTests(unittest.TestCase):
    def test_every_branch_must_hold(self):
        schema = {"allOf": [{"type": "object", "required": ["a"]},
                            {"properties": {"a": {"type": "integer"}}}]}
        self.assertEqual(validate({"a": 1}, schema), [])

    def test_one_failing_branch_is_a_finding(self):
        schema = {"allOf": [{"type": "object", "required": ["a"]},
                            {"properties": {"a": {"type": "integer"}}}]}
        errors = validate({"a": "text"}, schema)
        self.assertEqual([e for e in errors if "allOf" in e or "type" in e], errors)
        self.assertTrue(any("type" in e for e in errors), errors)

    def test_an_empty_or_non_array_allof_is_refused(self):
        for schema in ({"allOf": []}, {"allOf": {"type": "object"}}, {"allOf": {}}):
            with self.subTest(schema=schema):
                with self.assertRaises(SchemaError):
                    check_schema(schema)


class AnyOfTests(unittest.TestCase):
    def test_one_matching_branch_is_enough(self):
        schema = {"anyOf": [{"type": "integer"}, {"type": "string"}]}
        self.assertEqual(validate(7, schema), [])
        self.assertEqual(validate("seven", schema), [])

    def test_no_matching_branch_is_a_finding(self):
        schema = {"anyOf": [{"type": "integer"}, {"type": "string"}]}
        errors = validate(True, schema)
        self.assertIn("anyOf", " ".join(errors))

    def test_anyof_is_inclusive_where_oneof_is_exclusive(self):
        # Both branches match an integer that is also a small integer; oneOf would
        # refuse it. Asserting the difference keeps the two implementations from
        # collapsing into one another.
        schema = {"anyOf": [{"type": "integer"}, {"type": "integer", "maximum": 10}]}
        self.assertEqual(validate(4, schema), [])
        self.assertIn("oneOf", " ".join(validate(4, {"oneOf": [{"type": "integer"},
                                                               {"type": "integer",
                                                                "maximum": 10}]})))


class NotTests(unittest.TestCase):
    def test_an_instance_that_matches_is_refused(self):
        self.assertIn("not", " ".join(validate("text", {"not": {"type": "string"}})))

    def test_an_instance_that_does_not_match_is_accepted(self):
        self.assertEqual(validate(7, {"not": {"type": "string"}}), [])

    def test_not_false_accepts_everything(self):
        # `{"not": false}` means "must not satisfy the schema that refuses all", which
        # is unconditional acceptance, and the boolean form appears in real grammars.
        self.assertEqual(validate("anything", {"not": False}), [])


class ConditionalTests(unittest.TestCase):
    def test_then_applies_only_when_if_matches(self):
        schema = {"if": {"properties": {"kind": {"const": "rigid"}}, "required": ["kind"]},
                  "then": {"required": ["frames"]},
                  "else": {"required": ["degrees_of_freedom"]}}
        self.assertEqual(validate({"kind": "rigid", "frames": 3}, schema), [])
        self.assertIn("required", " ".join(validate({"kind": "rigid"}, schema)))
        self.assertEqual(validate({"kind": "free", "degrees_of_freedom": 6}, schema), [])
        self.assertIn("required", " ".join(validate({"kind": "free"}, schema)))

    def test_if_without_then_is_a_no_op_and_if_without_else_still_selects(self):
        self.assertEqual(validate({"a": 1}, {"if": {"required": ["b"]},
                                             "then": {"required": ["c"]}}), [])
        self.assertIn("required", " ".join(validate({"a": 1, "b": 2},
                                                    {"if": {"required": ["b"]},
                                                     "then": {"required": ["c"]}})))

    def test_then_or_else_without_if_is_refused(self):
        for schema in ({"then": {"required": ["a"]}}, {"else": {"required": ["a"]}}):
            with self.subTest(schema=schema):
                with self.assertRaises(SchemaError):
                    check_schema(schema)


class AnnotationTests(unittest.TestCase):
    def test_annotations_are_carried_and_assert_nothing(self):
        schema = {"type": "object", "$comment": "identity is opaque upstream",
                  "properties": {"a": {"type": "integer", "default": 3, "description": "count"}}}
        self.assertEqual(validate({"a": 1}, schema), [])

    def test_a_default_does_not_fill_a_missing_required_member(self):
        # The trap this guards: an implementation that treats `default` as an
        # assertion or as a value source would silently accept an incomplete record.
        schema = {"required": ["a"], "properties": {"a": {"type": "integer", "default": 3}}}
        self.assertIn("required", " ".join(validate({}, schema)))

    def test_the_annotation_set_is_exactly_what_the_validator_declares(self):
        self.assertEqual(ANNOTATION_KEYWORDS, {"$comment", "default", "description", "title"})


class BooleanSubschemaTests(unittest.TestCase):
    def test_a_false_subschema_refuses_and_a_true_one_accepts(self):
        self.assertIn("items", " ".join(validate([1], {"items": False})))
        self.assertEqual(validate([], {"items": False}), [])
        self.assertEqual(validate([1, 2], {"items": True}), [])

    def test_booleans_inside_applicators_do_not_crash_the_validator(self):
        for schema in ({"allOf": [True]}, {"anyOf": [False]}, {"not": True},
                       {"if": True, "then": False}):
            with self.subTest(schema=schema):
                check_schema(schema)
                self.assertIsInstance(validate({"a": 1}, schema), list)


class PinnedSchemaGateTests(unittest.TestCase):
    """Every schema artifact ZARC carries has to load in the subset it claims to honour."""

    def test_the_pinned_authority_schemas_load_and_their_footprint_is_supported(self):
        pin = authority.load_pin(PIN_PATH)
        for name, path in sorted(authority.SCHEMA_ARTIFACTS.items()):
            with self.subTest(schema=name):
                schema = authority.document(pin, path, root="docs/upstream/oaif-2.0.0")
                check_schema(schema)
                unsupported = schema_keywords(schema) - SUPPORTED_KEYWORDS
                self.assertEqual(unsupported, set(), f"{path} uses {sorted(unsupported)}")

    def test_every_vendored_schema_family_loads(self):
        names = sorted(p.name for p in VENDORED_SCHEMAS.glob("*.schema.json"))
        self.assertEqual(len(names), 11, names)
        loaded = []
        for name in names:
            with self.subTest(schema=name):
                schema = json.loads((VENDORED_SCHEMAS / name).read_text(encoding="utf-8"))
                check_schema(schema)
                unsupported = schema_keywords(schema) - SUPPORTED_KEYWORDS
                self.assertEqual(unsupported, set(), f"{name} uses {sorted(unsupported)}")
                loaded.append(name)
        # Families that refused to load before the applicators existed: an allOf in
        # binding-catalog and four anyOf in qualification made `validate` unusable for
        # them, so ZARC carried their bytes with no structural enforcement behind it.
        for name in ("binding-catalog.schema.json", "qualification.schema.json"):
            self.assertIn(name, loaded)

    def test_the_gate_would_actually_fire(self):
        # Known-answer control for the assertion above: a schema using an unimplemented
        # keyword has to be caught by the same call, otherwise "all vendored schemas
        # load" says nothing about the subset.
        for schema in ({"patternProperties": {"^a": {}}}, {"dependentRequired": {"a": ["b"]}},
                       {"format": "date-time"}, {"prefixItems": [{"type": "integer"}]}):
            with self.subTest(schema=sorted(schema)[0]):
                with self.assertRaises(SchemaError):
                    check_schema(schema)

    def test_the_authority_pin_still_verifies_end_to_end(self):
        # Widening the subset must not have changed a single verdict on the pinned
        # documents: the crosscheck recomputes 26 artifact digests, 13 semantic digests
        # and the structural validation of every pinned example.
        payload = crosscheck(root=ROOT / "docs" / "upstream" / "oaif-2.0.0")
        self.assertEqual(payload["status"], "PASS",
                         {"structural": payload.get("structural"), "semantic": payload.get("semantic"),
                          "diverged": payload.get("diverged"), "unresolved": payload.get("unresolved")})
        self.assertEqual(payload["structural"]["invalid"], {}, payload["structural"])
        self.assertEqual(payload["semantic"]["findings"], {}, payload["semantic"])
        self.assertEqual(payload["semantic"]["checked"], 13, payload["semantic"])
        self.assertEqual(payload["artifacts"]["checked"], 26, payload["artifacts"])
        self.assertEqual(payload["digests"]["diverged"], [], payload["digests"]["diverged"])


if __name__ == "__main__":
    unittest.main()
