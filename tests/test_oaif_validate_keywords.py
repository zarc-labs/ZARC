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

Both schema routes below reach the payload through `engineering.integration.oaif.authority`:
`authority.CONTRACT` is the directory `authority.json` hashes and `authority.document` refuses
any path the record does not name. That is deliberate. This file used to glob a hand-built path
into the OAIF 2.0.0 candidate tree, and when that tree was deleted the glob returned nothing and
the count assertion reported an empty list instead of a missing directory -- so the census is now
taken inside the digested payload and compared to the record's own rows.
"""
from pathlib import Path
from unittest import mock
import unittest

from engineering.integration.oaif import authority
from engineering.integration.oaif import contracts
from engineering.integration.oaif.crosscheck import authority_report, crosscheck
from engineering.integration.oaif.validate import (ANNOTATION_KEYWORDS, SUPPORTED_KEYWORDS, SchemaError,
                                        UPSTREAM_EXTENSION_KEYWORDS, check_schema, resolve_ref,
                                        schema_keywords, validate)

ROOT = Path(__file__).resolve().parents[1]
#: The schema directory of the single vendored payload (`authority.json` release 6.0.0).
SCHEMA_DIR = authority.CONTRACT / "schemas"
#: Measured from the tree: `ls src/engineering/integration/oaif/contract/schemas/*.schema.json`
#: is 11 files (`baseline, binding-catalog, binding, composition, interface, profiles,
#: projections, release-gates, review-payload, value, wire-plan`), and `authority.json` pins the
#: same 11 relative paths under `schemas/`. The two are asserted equal below, so this number is a
#: cross-check of the census, not a floor the census is allowed to fall under.
EXPECTED_SCHEMA_FILES = 11
#: The applicator keywords whose implementation this gate exists to keep honest.
APPLICATOR_KEYWORDS = frozenset({"allOf", "anyOf", "oneOf", "if", "then", "else", "not"})
#: Measured with `schema_keywords` over every pinned schema of the 6.0.0 payload: these three
#: families are the ones that use an applicator, so they are the ones that refused to load before
#: the applicators existed. `binding-catalog` carries the `allOf`/`if`/`then`/`else`/`not` block,
#: `interface` the `allOf`/`if`/`then`/`oneOf` block, `value` an `oneOf`.
APPLICATOR_FAMILIES = ("binding-catalog.schema.json", "interface.schema.json", "value.schema.json")


def pinned_schema_paths() -> list[str]:
    """The `schemas/*.schema.json` rows the authority record pins, as payload-relative paths."""
    return sorted(rel for rel in authority.authority().files
                  if rel.startswith("schemas/") and rel.endswith(".schema.json"))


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


class CrossDocumentRefTests(unittest.TestCase):
    """A `$ref` that names another pinned document resolves, and an unpinned one stays a refusal.

    The case that started this: `contract/schemas/review-payload.schema.json` references
    `value.schema.json` whole, so a validator that only follows `#/` pointers refused every
    review-payload document ever built -- a gate that cannot admit its own corpus. Resolving the
    reference must not become a way to validate against bytes nobody hashed, so each refusal
    below is asserted alongside the resolution.
    """

    def reference_pair(self):
        """Two documents where the outer one points into the inner one by file name."""
        inner = {"$id": "https://example.invalid/schemas/inner.schema.json",
                 "$defs": {"width": {"type": "integer", "minimum": 3}},
                 "type": "object", "properties": {"n": {"$ref": "#/$defs/width"}}}
        outer = {"$id": "https://example.invalid/schemas/outer.schema.json",
                 "$defs": {"width": {"const": "the wrong declaration"}},
                 "type": "object", "properties": {"child": {"$ref": "inner.schema.json"}}}
        return outer, inner

    def test_a_sibling_reference_resolves_inside_the_pinned_corpus(self):
        registry = contracts.schema_registry()
        self.assertIn("value.schema.json", registry)
        self.assertIn("https://zarc-labs.github.io/OAIF/schemas/4/value.schema.json", registry)

    def test_a_sibling_reference_without_a_registry_stays_a_refusal(self):
        schema = authority.schemas()["review_payload"]
        with self.assertRaisesRegex(SchemaError, "no pinned corpus"):
            resolve_ref(schema, "value.schema.json", "$.document")

    def test_a_reference_to_an_unpinned_document_is_refused(self):
        outer, _inner = self.reference_pair()
        with self.assertRaisesRegex(SchemaError, "not a document in the pinned corpus"):
            validate({"child": {"n": 4}}, outer, registry={})

    def test_the_referenced_document_is_the_root_of_its_own_pointers(self):
        outer, inner = self.reference_pair()
        registry = {"inner.schema.json": inner}
        # `outer.$defs.width` and `inner.$defs.width` differ on purpose: following the nested
        # pointer in the outer document would make `n: 4` a finding and the const a pass.
        self.assertEqual(validate({"child": {"n": 4}}, outer, registry=registry), [])
        self.assertEqual(validate({"child": {"n": 2}}, outer, registry=registry),
                         ["$.child.n: minimum: 2 < 3"])

    def test_a_referenced_document_outside_the_subset_is_refused_at_resolution(self):
        outer, _inner = self.reference_pair()
        smuggled = {"$id": "inner.schema.json", "type": "object",
                    "properties": {"n": {"format": "int32"}}}
        with self.assertRaisesRegex(SchemaError, "unsupported keyword"):
            validate({"child": {"n": 4}}, outer, registry={"inner.schema.json": smuggled})

    def test_a_reference_cycle_is_refused_rather_than_recursed(self):
        inner = {"$id": "https://example.invalid/schemas/inner.schema.json", "type": "object",
                 "properties": {"child": {"$ref": "outer.schema.json"}}}
        outer, _sibling = self.reference_pair()
        outer["properties"]["child"] = {"$ref": "inner.schema.json"}
        registry = {"inner.schema.json": inner, "outer.schema.json": outer}
        self.assertEqual(validate({"child": {}}, outer, registry=registry), [])
        with self.assertRaisesRegex(SchemaError, "revisits"):
            validate({"child": {"child": {"child": {}}}}, outer, registry=registry)

    def test_the_review_payload_kind_is_admissible_under_the_pinned_surface(self):
        payload = {"format": "oaif.review-payload/4.0.0",
                   "contract": {"id": "org.example.review.case", "version": "1.0.0",
                                "sha256": "0" * 64},
                   "document": {"format": "oaif.value/4.0.0", "type": "temperature_c",
                                "value": "21.5"}}
        disposition = contracts.validate_declaration(payload, kind="review_payload")
        self.assertEqual(disposition["status"], "VALID_CANDIDATE", disposition["errors"])
        self.assertEqual(disposition["semantic_rules"], "STRUCTURAL_ONLY")
        self.assertEqual(disposition["conformance_claim"], "NONE")

    def test_the_referenced_sibling_constraints_are_enforced_not_skipped(self):
        def payload(document):
            return {"format": "oaif.review-payload/4.0.0",
                    "contract": {"id": "org.example.review.case", "version": "1.0.0",
                                 "sha256": "0" * 64},
                    "document": document}
        # Each of these breaks only `value.schema.json`, reached through the sibling reference: a
        # resolver that resolved the name and then asserted nothing would let all three pass.
        for document, reason in (
                ({"format": "oaif.value/4.0.0", "value": "21.5"}, "oneOf"),
                ({"format": "oaif.value/4.0.0", "type": "t", "member": "m", "value": "1"}, "oneOf"),
                ({"format": "oaif.value/4.0.0", "type": "t", "value": "1", "extra": 1},
                 "additionalProperties")):
            disposition = contracts.validate_declaration(payload(document), kind="review_payload")
            self.assertEqual(disposition["status"], "INVALID", document)
            self.assertIn(reason, " ".join(disposition["errors"]), document)


class AuthorityReportStatusTests(unittest.TestCase):
    """One corpus measurement cannot read PASS here and DIVERGENT in `crosscheck`.

    `verify_corpus` gates its status on the executed leg only and lists every unresolved path,
    prose included. `crosscheck` turns that list into a divergence. The pinning step must agree
    with the recomputation step, or the same tree is a pass in one published report and a drift
    claim in the other.
    """

    def corpus_view(self, **overrides):
        record = authority.authority()
        corpus = {**authority.verify_corpus(auth=record), **overrides}
        return record, corpus

    def test_the_measured_corpus_is_clean_at_this_revision(self):
        record = authority.authority()
        self.assertEqual(authority.verify_corpus(auth=record)["unresolved"], [])
        self.assertEqual(authority_report(record=record)["status"], "PASS")

    def test_a_drifted_documented_path_diverges_rather_than_passing(self):
        record, corpus = self.corpus_view(unresolved=["schemas/README.md"])
        self.assertEqual(corpus["status"], "PASS", "the executed leg still gates the corpus status")
        with mock.patch.object(authority, "verify_corpus", return_value=corpus):
            report = authority_report(record=record)
        self.assertEqual(report["status"], "DIVERGENT", report["unresolved"])

    def test_an_unverified_executed_leg_stays_unresolved(self):
        # The short-circuit in `crosscheck` depends on this one staying UNRESOLVED rather than
        # becoming a divergence claim recomputed over bytes the record does not pin.
        record, corpus = self.corpus_view(status="UNRESOLVED",
                                          unresolved=["schemas/value.schema.json"])
        with mock.patch.object(authority, "verify_corpus", return_value=corpus):
            self.assertEqual(authority_report(record=record)["status"], "UNRESOLVED")


class PinnedSchemaGateTests(unittest.TestCase):
    """Every schema artifact ZARC carries has to load in the subset it claims to honour."""

    def test_the_vendored_schema_directory_resolves_inside_the_payload(self):
        # Guard for the defect this file had: the payload it globbed was deleted, `Path.glob`
        # answered with nothing, and the count assertion failed on an empty list that named no
        # path. A schema directory that is absent or is not the digested payload fails here first.
        self.assertTrue(authority.CONTRACT.is_dir(),
                        f"vendored payload root absent: {authority.CONTRACT}")
        self.assertTrue(SCHEMA_DIR.is_dir(), f"schema directory absent: {SCHEMA_DIR}")
        self.assertEqual(SCHEMA_DIR.resolve(), (authority.CONTRACT / "schemas").resolve(), SCHEMA_DIR)
        try:
            inside_src = SCHEMA_DIR.relative_to(ROOT / "src")
        except ValueError:
            self.fail(f"schema payload is not inside this checkout's src tree: {SCHEMA_DIR}")
        self.assertEqual(inside_src,
                         Path("engineering") / "integration" / "oaif" / "contract" / "schemas",
                         inside_src)
        names = sorted(p.name for p in SCHEMA_DIR.glob("*.schema.json"))
        self.assertEqual(len(names), EXPECTED_SCHEMA_FILES, names)
        self.assertEqual(names, [Path(rel).name for rel in pinned_schema_paths()],
                         "the directory census is not the census authority.json pins")

    def test_the_pinned_authority_schemas_load_and_their_footprint_is_supported(self):
        for kind, relative in sorted(authority.SCHEMA_ARTIFACTS.items()):
            with self.subTest(schema=kind):
                # `authority.document` re-reads the bytes and refuses a length or digest that
                # moved, so the footprint is measured on the pinned edition and nothing else.
                schema = authority.document(relative)
                check_schema(schema)
                unsupported = (schema_keywords(schema) - SUPPORTED_KEYWORDS
                               - set(UPSTREAM_EXTENSION_KEYWORDS))
                self.assertEqual(unsupported, set(), f"{relative} uses {sorted(unsupported)}")

    def test_every_vendored_schema_family_loads(self):
        paths = pinned_schema_paths()
        self.assertEqual(len(paths), EXPECTED_SCHEMA_FILES, paths)
        names = sorted(p.name for p in SCHEMA_DIR.glob("*.schema.json"))
        self.assertEqual(len(names), EXPECTED_SCHEMA_FILES, names)
        loaded = []
        outside_subset: set[str] = set()
        applicator_families: set[str] = set()
        for path in paths:
            name = Path(path).name
            with self.subTest(schema=name):
                schema = authority.document(path)
                check_schema(schema)
                footprint = schema_keywords(schema)
                outside_subset |= footprint - SUPPORTED_KEYWORDS
                if footprint & APPLICATOR_KEYWORDS:
                    applicator_families.add(name)
                allowed = SUPPORTED_KEYWORDS | set(UPSTREAM_EXTENSION_KEYWORDS)
                self.assertEqual(footprint - allowed, set(),
                                 f"{name} uses {sorted(footprint - allowed)}")
                loaded.append(name)
        self.assertEqual(loaded, names, f"{loaded} vs globbed {names}")
        # Drift in both directions, which is what `validate.py` says this file owes it: the
        # extension members the vendored bytes actually declare, and no others. An unused member
        # of `UPSTREAM_EXTENSION_KEYWORDS` fails here as loudly as an undeclared one.
        self.assertEqual(outside_subset, set(UPSTREAM_EXTENSION_KEYWORDS), sorted(outside_subset))
        # Families that refused to load before the applicators existed. Measured on the 6.0.0
        # payload rather than inherited from the deleted 2.0.0 candidate tree, whose equivalent
        # set named `qualification.schema.json` -- a schema 6.0.0 does not publish.
        for name in APPLICATOR_FAMILIES:
            self.assertIn(name, loaded)
        self.assertEqual(applicator_families, set(APPLICATOR_FAMILIES), sorted(applicator_families))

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
        # Widening the subset must not have changed a single structural or semantic verdict on the
        # pinned documents: the crosscheck recomputes 100 artifact digests over the 145 paths
        # `authority.json` pins (118 of them executed), structurally validates the 19 documents
        # that are schema-bearing, and re-runs the 19 interface-semantics checks. At `154a75858`
        # three of the document-route refusals are admitted on named evidence rather than hashed:
        # `edition6/bundle.schema.json` bounds its floats with IEEE-754 numbers, and the
        # `edition6/typed.json` / `edition6/links.json` examples carry float payload data, so
        # neither has a canonical form under the profile. The classes below are pinned so those
        # admissions stay visible rows instead of a silent reduction.
        payload = crosscheck()
        self.assertEqual(payload["status"], "PASS",
                         {"structural": payload.get("structural"), "semantic": payload.get("semantic"),
                          "diverged": payload.get("diverged"), "unresolved": payload.get("unresolved")})
        self.assertEqual(payload["structural"]["invalid"], {}, payload["structural"])
        self.assertEqual(payload["semantic"]["findings"], {}, payload["semantic"])
        self.assertEqual(payload["structural"]["checked"], 19, payload["structural"])
        self.assertEqual(payload["semantic"]["checked"], 19, payload["semantic"])
        self.assertEqual(payload["digests"]["checked"], 100, payload["digests"])
        self.assertEqual(payload["digests"]["refused"], {}, payload["digests"])
        carriers = payload["digests"]["carriers"]
        self.assertEqual(sorted(carriers), ["edition6/bundle.schema.json"], carriers)
        self.assertIn("non-integer or non-finite numeric token",
                      carriers["edition6/bundle.schema.json"], carriers)
        payloads = payload["digests"]["payloads"]
        self.assertEqual(sorted(payloads), ["edition6/links.json", "edition6/typed.json"], payloads)
        self.assertIn("non-integer or non-finite numeric token",
                      payloads["edition6/typed.json"], payloads)
        # Nothing is quietly dropped: every executed path lands in exactly one class.
        self.assertEqual(
            len(payload["digests"]["computed"]) + len(carriers) + len(payloads)
            + len(payload["digests"]["refused"]) + len(payload["digests"]["not_documents"]),
            payload["artifacts"]["executed"], payload["digests"])
        self.assertEqual(payload["diverged"], [], payload["diverged"])
        self.assertEqual(payload["unresolved"], [], payload["unresolved"])
        artifacts = payload["artifacts"]
        self.assertEqual(artifacts["pinned"], 145, artifacts)
        self.assertEqual(artifacts["verified"], artifacts["pinned"], artifacts)
        self.assertEqual(artifacts["executed"], 118, artifacts)
        self.assertEqual(artifacts["not_shipped"], 0, artifacts)
        self.assertEqual(artifacts["unresolved"], 0, artifacts)
        # The schema families this gate walks are the families the crosscheck hashed: the census
        # is tied to the digested corpus, not only to a directory listing.
        paths = pinned_schema_paths()
        self.assertEqual(len(paths), EXPECTED_SCHEMA_FILES, paths)
        hashed = sorted(rel for rel in payload["digests"]["computed"]
                        if rel.startswith("schemas/") and rel.endswith(".schema.json"))
        self.assertEqual(hashed, paths, hashed)
        for rel in paths:
            with self.subTest(schema=rel):
                self.assertTrue((authority.CONTRACT / rel).is_file(), authority.CONTRACT / rel)


if __name__ == "__main__":
    unittest.main()
