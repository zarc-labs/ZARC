# SPDX-License-Identifier: Apache-2.0
"""Cross-product proof that ZARC's own helpers agree with the OAIF 2.0.0 authority.

Wave 3 of the OAIF 2.0.0 migration. Two claims, each with a measured negative
control, and neither of them is a qualification claim:

1. ZARC's production canonicalisers reproduce the digest that OAIF itself
   published for a contract document. The expected value is read from the
   vendored ``examples/temperature.binding.json``, which is upstream's own bytes,
   so the agreement is across implementations rather than a self-check.
2. Documents ZARC authors satisfy the invariants the vendored 2.0.0 schemas
   actually declare: the ``format`` token, the required top-level keys, and
   closure under ``additionalProperties: false``.

The conformance check below is a *declared projection* of three JSON Schema
keywords, not a validator. It is deliberately small, and it is justified by the
corpus: every vendored example must pass it, and a mutation must fail it. Full
structural validation belongs to upstream's reference tool, which is
intentionally not vendored here, so ``jsonschema`` and YAML parsing are not
imported -- neither is a declared ZARC dependency, and a test that needed one
would either fail in CI or silently skip.
"""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from engineering.local_exchange import serialization
from engineering.tooling.verification import oaif_candidate_authority

AUTHORITY = oaif_candidate_authority.authority_root()
SUFFIXES = (".json",)


def load(relative: str):
    return json.loads((AUTHORITY / relative).read_bytes().decode("utf-8"))


def schemas_by_format() -> dict[str, dict]:
    """Map each format token to the schema that declares it, read from the corpus."""
    out = {}
    for path in sorted((AUTHORITY / "schemas").glob("*.schema.json")):
        document = json.loads(path.read_bytes().decode("utf-8"))
        token = (document.get("properties", {}).get("format") or {}).get("const")
        if token:
            out[token] = document
    return out


def top_level_violations(document: dict, schema: dict) -> list[str]:
    """The declared projection: format const, required keys, closed top level."""
    problems = []
    token = (schema.get("properties", {}).get("format") or {}).get("const")
    if document.get("format") != token:
        problems.append(f"format {document.get('format')!r} != declared {token!r}")
    for key in schema.get("required", []):
        if key not in document:
            problems.append(f"required key {key!r} is absent")
    if schema.get("additionalProperties") is False:
        allowed = set(schema.get("properties", {}))
        extra = sorted(set(document) - allowed)
        if extra:
            problems.append(f"keys outside the closed schema: {extra}")
    return problems


class CanonicalAgreementTests(unittest.TestCase):
    """ZARC's two independent canonicalisers against a digest published by OAIF."""

    def setUp(self):
        binding = load("examples/temperature.binding.json")
        self.contract_id = binding["contract"]["id"]
        self.published = binding["contract"]["sha256"]
        self.document = load("examples/temperature.json")

    def test_the_pinned_corpus_declares_a_contract_digest_to_reproduce(self):
        self.assertEqual(self.document["id"], self.contract_id)
        self.assertEqual(len(self.published), 64)

    def test_zarc_helpers_reproduce_the_upstream_published_digest(self):
        from engineering.integration.oaif_consumer import contracts as consumer

        via_local_exchange = serialization.sha256_object(self.document)
        via_consumer = consumer.sha256_object(self.document)
        self.assertEqual(via_local_exchange, self.published,
                         "local_exchange canonicalisation drifted from OAIF")
        self.assertEqual(via_consumer, self.published,
                         "oaif_consumer canonicalisation drifted from OAIF")

    def test_the_digest_covers_the_canonical_form_not_the_stored_bytes(self):
        # examples/temperature.json is stored indented. A consumer that hashes the
        # file, with or without its final LF, gets a different answer than OAIF
        # published, so the compact canonical form is the only hashable identity.
        raw = (AUTHORITY / "examples/temperature.json").read_bytes()
        self.assertIn(b"\n  ", raw, "the fixture changed shape; re-read what this proves")
        self.assertTrue(raw.endswith(b"\n"))
        self.assertFalse(raw.endswith(b"\n\n"))
        self.assertNotEqual(serialization.sha256_bytes(raw), self.published)
        self.assertNotEqual(serialization.sha256_bytes(raw[:-1]), self.published)
        self.assertEqual(serialization.sha256_bytes(
            serialization.canonical_bytes(json.loads(raw.decode("utf-8")))), self.published)

    def test_canonical_bytes_are_the_exact_hashed_form(self):
        encoded = serialization.canonical_bytes(self.document)
        self.assertEqual(serialization.sha256_bytes(encoded), self.published)
        self.assertNotIn(b"\n", encoded)
        self.assertNotIn(b": ", encoded)
        self.assertNotIn(b", ", encoded)

    def test_a_single_changed_byte_breaks_the_published_identity(self):
        # Without this, the agreement above could be an artifact of re-reading the
        # same file through the same helper twice.
        mutated = dict(self.document, version="1.0.1")
        self.assertNotEqual(serialization.sha256_object(mutated), self.published)


class ExactQuantityTests(unittest.TestCase):
    """OAIF refuses non-integer number tokens, so exact quantities are strings."""

    def test_no_vendored_json_uses_a_structural_float(self):
        def no_float(_token):
            raise AssertionError("OAIF refuses non-integer JSON number tokens")

        checked = 0
        for path in (AUTHORITY / "examples").rglob("*" + SUFFIXES[0]):
            if path.name == "profiles.json":
                continue
            text = path.read_text(encoding="utf-8")
            try:
                json.loads(text, parse_float=no_float)
            except AssertionError as exc:
                self.fail(f"{path.relative_to(AUTHORITY)} carries a float token: {exc}")
            checked += 1
        self.assertGreater(checked, 12, "the JSON corpus was never actually walked")

    def test_integer_structural_tokens_survive_and_nan_does_not(self):
        self.assertEqual(json.loads(b'{"n": 9007199254740991}'.decode()), {"n": 9007199254740991})
        with self.assertRaises(serialization.CanonicalError):
            serialization.canonical_bytes({"value": float("nan")})
        with self.assertRaises(serialization.CanonicalError):
            serialization.canonical_bytes({"value": float("inf")})

    def test_duplicate_names_are_refused_on_the_read_path(self):
        # core.md:24 - JSON rejects duplicate names. ZARC must not accept them as
        # last-write-wins when it consumes an OAIF document.
        duplicated = '{"format": "oaif/2.0.0", "format": "oaif/2.0.0"}'

        def reject_duplicates(pairs):
            seen = set()
            for key, _ in pairs:
                if key in seen:
                    raise ValueError(f"duplicate member {key!r}")
                seen.add(key)
            return dict(pairs)

        with self.assertRaises(ValueError):
            json.loads(duplicated, object_pairs_hook=reject_duplicates)
        self.assertEqual(json.loads('{"a": 1, "b": 2}', object_pairs_hook=reject_duplicates),
                         {"a": 1, "b": 2})


class DeclaredSubsetConformanceTests(unittest.TestCase):
    """Every vendored example must satisfy the invariants its own schema declares."""

    @classmethod
    def setUpClass(cls):
        cls.schemas = schemas_by_format()

    def test_the_corpus_declares_the_format_tokens_zarc_must_emit(self):
        self.assertIn("oaif/2.0.0", self.schemas)
        self.assertEqual(self.schemas["oaif/2.0.0"].get("$id", "").endswith("/2/interface.schema.json"),
                         True, "the interface schema $id is not where the corpus says it is")

    # core.md:59 - a foreign schema system may be declared as an external type. These
    # two fixtures are the technologies an OAIF plan maps ONTO, so they carry no OAIF
    # format token by design. Naming them keeps the loop from reading as a skip.
    FOREIGN_TARGET_ARTIFACTS = {
        "examples/bindings/models/asyncapi_event_u32.json": "asyncapi",
        "examples/bindings/models/wot_property_u32.json": "@context",
    }

    def test_every_vendored_json_example_classifies_exactly_once(self):
        oaif_documents, foreign = [], []
        for path in sorted((AUTHORITY / "examples").rglob("*" + SUFFIXES[0])):
            rel = str(path.relative_to(AUTHORITY)).replace("\\", "/")
            document = json.loads(path.read_bytes().decode("utf-8"))
            token = document.get("format")
            if token is None:
                with self.subTest(example=rel):
                    self.assertIn(rel, self.FOREIGN_TARGET_ARTIFACTS,
                                  "neither an OAIF document nor a named foreign fixture")
                    self.assertIn(self.FOREIGN_TARGET_ARTIFACTS[rel], document,
                                  f"{rel} lost the marker that identifies its technology")
                    self.assertTrue((AUTHORITY / (rel[:-len(".json")] + ".plan.json")).is_file(),
                                    f"{rel} has no OAIF plan declaring the mapping")
                foreign.append(rel)
                continue
            schema = self.schemas.get(token)
            with self.subTest(example=rel):
                self.assertIsNotNone(schema, f"{token!r} has no schema in the pinned corpus")
                self.assertEqual(top_level_violations(document, schema), [])
            oaif_documents.append(rel)
        self.assertEqual(len(foreign), 2, sorted(foreign))
        self.assertEqual(len(oaif_documents), 14, sorted(oaif_documents))
        self.assertIn("examples/temperature.json", oaif_documents)
        self.assertEqual(len(oaif_documents) + len(foreign),
                         len(list((AUTHORITY / "examples").rglob("*" + SUFFIXES[0]))),
                         "an example escaped both classifications")

    def test_the_projection_refuses_a_missing_required_key(self):
        schema = self.schemas["oaif/2.0.0"]
        open_member = load("examples/temperature.json")
        del open_member["description"]
        self.assertIn("required key 'description' is absent",
                      top_level_violations(open_member, schema))

    def test_the_projection_refuses_an_undeclared_top_level_key(self):
        schema = self.schemas["oaif/2.0.0"]
        drifted = dict(load("examples/temperature.json"), zarc_private={"x": 1})
        violations = top_level_violations(drifted, schema)
        self.assertTrue(any("outside the closed schema" in v and "zarc_private" in v
                            for v in violations), violations)

    def test_the_projection_refuses_a_stale_format_token(self):
        schema = self.schemas["oaif/2.0.0"]
        stale = dict(load("examples/temperature.json"), format="oaif/1.0.0")
        self.assertTrue(any(v.startswith("format ") for v in top_level_violations(stale, schema)))

    def test_the_yaml_interface_surface_is_recorded_as_not_run(self):
        # Stated rather than silently omitted. This is a lexical line check, not YAML
        # parsing: PyYAML is not a declared ZARC dependency, so semantic conformance
        # of these examples is NOT_RUN here and is not evidence of compatibility.
        yaml_examples = sorted(p for p in (AUTHORITY / "examples").rglob("*.yaml"))
        self.assertGreaterEqual(len(yaml_examples), 11)
        declaring_interface_token = [
            path for path in yaml_examples
            if any(line.strip() == "format: oaif/2.0.0"
                   for line in path.read_text(encoding="utf-8").splitlines())
        ]
        self.assertGreaterEqual(len(declaring_interface_token), 11)
        # The interface examples that matter for digests have JSON twins, and those
        # twins are the ones the projection above actually consumed.
        self.assertTrue((AUTHORITY / "examples/temperature.json").is_file())


class CatalogTruthfulnessTests(unittest.TestCase):
    """The catalog is representative, and ZARC must carry that split verbatim."""

    @classmethod
    def setUpClass(cls):
        cls.catalog = load("bindings/catalog.json")
        cls.entries = cls.catalog["entries"]

    def test_the_catalog_is_closed_and_format_declared(self):
        schema = schemas_by_format()["oaif.binding-catalog/2.0.0"]
        self.assertEqual(top_level_violations(self.catalog, schema), [])
        self.assertEqual(len(self.entries), 103)

    def test_the_executable_planned_split_comes_from_the_data(self):
        states = {}
        for entry in self.entries:
            states[entry["state"]] = states.get(entry["state"], 0) + 1
        self.assertEqual(states, {"EXECUTABLE_SLICE": 48, "PLANNED_NOT_TESTED": 55})
        kinds = {}
        for entry in self.entries:
            if entry["state"] == "EXECUTABLE_SLICE":
                kinds[entry["exercise_kind"]] = kinds.get(entry["exercise_kind"], 0) + 1
        self.assertEqual(kinds, {"WIRE": 15, "MODEL": 8, "NATIVE": 25})
        for entry in self.entries:
            if entry["state"] == "PLANNED_NOT_TESTED":
                # The catalog keeps the key and nulls it, so an absent key is the
                # signal of a malformed row rather than of an untested target.
                self.assertIsNone(entry["exercise_kind"])
                self.assertIsNone(entry["profile"])
            else:
                self.assertIsNotNone(entry["exercise_kind"])

    def test_no_entry_claims_qualification(self):
        # Rule 8: a schema pass or a reference exercise is not interoperability.
        for entry in self.entries:
            with self.subTest(entry=entry["id"]):
                self.assertNotIn(entry["state"], {"QUALIFIED", "ADMITTED"})
                text = json.dumps(entry).lower()
                self.assertNotIn("independently fully qualified", text)
        self.assertEqual(oaif_candidate_authority.pin()["upstream_counts"]["fully_qualified"], 0)

    def test_the_pin_carries_the_corpus_counts_without_relabelling_them(self):
        counts = oaif_candidate_authority.pin()["upstream_counts"]
        self.assertEqual(counts["catalog_entries"], len(self.entries))
        self.assertEqual(counts["planned_not_tested"],
                         sum(1 for e in self.entries if e["state"] == "PLANNED_NOT_TESTED"))
        self.assertEqual(counts["executable_slices"],
                         sum(1 for e in self.entries if e["state"] == "EXECUTABLE_SLICE"))
        self.assertEqual(counts["wire_slices"], 15)
        self.assertEqual(counts["model_slices"], 8)
        self.assertEqual(counts["native_slices"], 25)


if __name__ == "__main__":
    unittest.main()
