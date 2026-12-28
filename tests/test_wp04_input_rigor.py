# SPDX-License-Identifier: Apache-2.0
"""WP04 input-rigor pins: the guards ZARC claims on pinned OAIF 6.0.0 contract bytes.

The upstream conformance corpus proves the strict-JSON leg of the read dialect (OAIF-REF-001..013
are scored by `tests/test_oaif6_conformance_corpus.py`). The restricted-YAML leg, the byte and
depth ceilings applied through `load_document`, the format-token refusal, the projection shape
guards, the reference/cycle and pin obligations, and the mandatory-extension and opaque-extension
behaviour had no direct assertion anywhere in `tests/`. These are that pin set. Every document
built inline here is a labelled fixture; every pinned expectation is re-derived from the vendored
6.0.0 bytes or the specification's declared ceilings. Each guard names the one assertion below
that turns red when the guard is removed.

Status posture: nothing here is an admission, approval or qualification. The 6.0.0 path stays an
explicitly selected review candidate (`CANDIDATE_INTEGRATION`).
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif import authority, contracts, model  # noqa: E402
from engineering.integration.oaif.canonical import (  # noqa: E402
    MAX_BYTES, InvalidContract, bound_encoded_source, load_document, parse_json, scan_json_depth,
)
from engineering.integration.oaif.yaml_subset import parse_yaml  # noqa: E402

BASE = {
    "format": "oaif/3.0.0", "id": "org.example.wp04", "version": "1.0.0",
    "description": "WP04 fixture interface (labelled fixture, not published evidence).",
    "members": {"temperature": {"kind": "property", "type": "float32", "access": "read",
                                "unit": "Cel", "range": ["-40", "85"]}},
}


def _document(**override) -> dict:
    document = copy.deepcopy(BASE)
    document.update(copy.deepcopy(override))
    return document


class DuplicateKeyTests(unittest.TestCase):
    def test_block_mapping_duplicate_is_refused_before_construction(self):
        with self.assertRaises(InvalidContract) as caught:
            parse_yaml("a: 1\na: 2\n")
        # RED if the block-mapping duplicate guard is removed:
        self.assertIn("duplicate key", str(caught.exception))
        self.assertEqual(caught.exception.refusal, "duplicate-member")

    def test_flow_mapping_duplicate_is_refused_before_construction(self):
        with self.assertRaises(InvalidContract) as caught:
            parse_yaml("a: {b: 1, b: 2}\n")
        self.assertIn("duplicate key", str(caught.exception))  # RED guard: flow-map duplicate check

    def test_duplicate_inside_sequence_item_is_refused(self):
        with self.assertRaises(InvalidContract):
            parse_yaml("a:\n- b: 1\n  b: 2\n")

    def test_json_duplicate_is_refused_by_the_pairs_hook_not_after_construction(self):
        # The hook sees the pair list before any dict exists; a permissive `lambda pairs:
        # dict(pairs)` would silently keep the last value. RED guard: object_pairs_hook wiring.
        with self.assertRaises(InvalidContract) as caught:
            parse_json('{"a": 1, "a": 2}')
        self.assertIn("duplicate key", str(caught.exception))
        self.assertEqual(caught.exception.refusal, "duplicate-member")


class EncodingAndCeilingTests(unittest.TestCase):
    def test_malformed_utf8_bytes_are_refused_on_both_routes(self):
        for source, name in ((b'{"a": "\xff\xfe"}', "bad.json"), (b"a: \xff\xfe\n", "bad.yaml")):
            with self.subTest(name=name):
                with self.assertRaises(InvalidContract) as caught:
                    load_document(source, name)
                self.assertIn("valid UTF-8", str(caught.exception))

    def test_bom_is_refused(self):
        # The JSON route refuses through the decoder diagnostic, the YAML route through the
        # reader's own refusal; both are ValueError-family refusals, never an accepted parse.
        with self.assertRaises(ValueError):
            load_document(b'\xef\xbb\xbf{"a": 1}\n', "bom.json")
        with self.assertRaises(InvalidContract) as caught:
            load_document(b'\xef\xbb\xbfa: 1\n', "bom.yaml")
        self.assertIn("byte order mark", str(caught.exception))

    def test_oversized_source_is_refused_before_parsing(self):
        with self.assertRaises(InvalidContract) as caught:
            load_document(b'{"a": "' + b"x" * MAX_BYTES + b'"}', "big.json")
        self.assertIn("1 MiB", str(caught.exception))  # RED guard: MAX_BYTES pre-check
        with self.assertRaises(InvalidContract):
            bound_encoded_source("x" * (MAX_BYTES + 1))

    def test_deeply_nested_inputs_are_refused_on_both_routes(self):
        lines = [f'{"  " * depth}key{depth}:' for depth in range(60)]
        lines[-1] += " 1"
        with self.assertRaises(InvalidContract) as caught:
            parse_yaml("\n".join(lines) + "\n")
        self.assertIn("nesting", str(caught.exception))  # RED guard: MAX_DEPTH in _Cursor.counted
        with self.assertRaises(InvalidContract) as caught:
            scan_json_depth("[" * 49 + "]" * 49)
        self.assertIn("nesting", str(caught.exception))  # RED guard: scan_json_depth ceiling

    def test_integer_limits_are_enforced(self):
        for source, needle in ((b"a: 9007199254740993\n", "interoperable range"),
                               (b"a: -0\n", "noncanonical"),
                               (b"a: 007\n", "numeric token"),
                               (b"a: 1e3\n", "numeric token")):
            with self.subTest(source=source):
                with self.assertRaises(InvalidContract) as caught:
                    parse_yaml(source)
                self.assertIn(needle, str(caught.exception))
        self.assertEqual(parse_yaml(b'a: "1.5"\n'), {"a": "1.5"})


class FormatTokenAndShapeTests(unittest.TestCase):
    def test_unsupported_format_token_is_refused_not_defaulted(self):
        with self.assertRaises(contracts.SurfaceError) as caught:
            contracts.kind_of({"format": "oaif/9.9.9"})
        self.assertIn("unmapped format token", str(caught.exception))  # RED guard: FORMAT_KINDS map

    def test_declared_interface_token_is_the_pinned_grammar_identity(self):
        # The 6.0.0 interface grammar is still `oaif/3.0.0`; a bulk rename would break this.
        self.assertEqual(contracts.kind_of(_document()), "interface")

    def test_unknown_top_level_field_is_refused(self):
        document = _document(extra_member_family={})
        with self.assertRaises(model.ModelError) as caught:
            model.Interface.from_document(document)
        self.assertIn("undeclared field(s) extra_member_family", str(caught.exception))

    def test_missing_required_field_is_refused(self):
        document = _document()
        del document["description"]
        with self.assertRaises(model.ModelError) as caught:
            model.Interface.from_document(document)
        self.assertIn("missing field(s) description", str(caught.exception))

    def test_unknown_nested_member_field_is_structurally_invalid(self):
        document = _document()
        document["members"]["temperature"]["typo_field"] = 1
        admission = contracts.validate_declaration(document)
        self.assertEqual(admission["status"], "INVALID")  # RED guard: additionalProperties enforcement
        joined = " ".join(admission["errors"])
        self.assertIn("members.temperature", joined)
        self.assertTrue(any("oneOf" in error or "typo_field" in error
                            for error in admission["errors"]), joined)


class ReferenceAndCycleTests(unittest.TestCase):
    def setUp(self):
        self.registry = model.profile_registry(authority.profiles())

    def _findings(self, document):
        return model.interface_findings(document, self.registry)

    def test_unresolved_type_reference_is_a_finding(self):
        document = _document(members={"temperature": {"kind": "property", "type": "Nope",
                                                      "access": "read"}})
        self.assertTrue(any("unresolved type Nope" in f for f in self._findings(document)))

    def test_self_recursive_record_is_refused(self):
        document = _document(types={"Loop": {"kind": "record", "fields": {"next": {"type": "Loop",
                                                                                    "required": True}}}},
                             members={"temperature": {"kind": "property", "type": "Loop",
                                                      "access": "read"}})
        findings = self._findings(document)
        # RED guard: the `visiting` cycle check in interface_findings.
        self.assertTrue(any("recursive type Loop" in f for f in findings), findings)

    def test_mutual_cycle_is_refused(self):
        document = _document(
            types={"A": {"kind": "record", "fields": {"b": {"type": "B", "required": True}}},
                   "B": {"kind": "record", "fields": {"a": {"type": "A", "required": True}}}},
            members={"temperature": {"kind": "property", "type": "A", "access": "read"}})
        self.assertTrue(any("recursive type" in f for f in self._findings(document)))

    def test_duplicate_enum_code_is_refused(self):
        document = _document(types={"Pair": {"kind": "enum", "values": {"one": 1, "two": 2}}},
                             members={"temperature": {"kind": "property", "type": "Pair",
                                                      "access": "read"}})
        self.assertEqual(self._findings(document), [])
        document["types"]["Pair"]["values"]["alt"] = 1
        self.assertTrue(any("duplicate enum code" in f for f in self._findings(document)))


class PinCompletenessTests(unittest.TestCase):
    def test_incomplete_contract_pin_is_refused(self):
        for missing in ("id", "version", "sha256"):
            pin = {"id": "org.example.t", "version": "1.0.0",
                   "sha256": "0" * 64}
            del pin[missing]
            with self.subTest(missing=missing):
                with self.assertRaises(model.ModelError) as caught:
                    model.ContractPin.from_document(pin)
                self.assertIn(f"missing field(s) {missing}", str(caught.exception))

    def test_binding_pin_must_match_the_exact_source_bytes(self):
        interface = contracts.example("examples/temperature.json")
        binding = copy.deepcopy(contracts.example("examples/temperature.binding.json"))
        self.assertEqual(model.binding_findings(interface, binding), [])
        binding["contract"]["sha256"] = "f" * 64
        # RED guard: the pin-versus-recomputed-digest comparison in binding_findings.
        self.assertIn("binding.contract: reference does not match the exact source",
                      model.binding_findings(interface, binding))

    def test_composition_rejects_conflicting_digests_for_one_identity(self):
        interface = contracts.example("examples/temperature.json")
        pin = model.ReviewPayload.pin(interface)
        conflicting = dict(pin, sha256="a" * 64)
        composition = {
            "format": "oaif.composition/4.0.0", "id": "org.example.c", "version": "1.0.0",
            "description": "fixture", "contracts": {"one": pin, "two": conflicting},
            "components": {}, "connections": [],
        }
        findings = model.composition_findings(composition, [interface, interface])
        # RED guard: the same-(id, version) digest-conflict rule.
        self.assertIn("contracts: the same id and version cannot pin conflicting digests", findings)


class ExtensionBehaviourTests(unittest.TestCase):
    def setUp(self):
        self.registry = model.profile_registry(authority.profiles())

    def test_unsupported_mandatory_extension_refuses_admission(self):
        document = _document(
            extensions={"unit.registry": {"opaque": [1, 2, 3]}},
            required_extensions={"unit.registry": {"specification": {
                "uri": "urn:example:unit-registry", "version": "1.0.0", "sha256": "0" * 64},
                "scope": "unit dimension"}})
        findings = model.interface_findings(document, self.registry)
        # RED guard: the required-extensions refusal in interface_findings.
        self.assertTrue(any("UNSUPPORTED_REQUIRED_EXTENSION: unit.registry" in f
                            for f in findings), findings)
        inspection = model.inspect_interface(document, self.registry)
        self.assertEqual(inspection["status"], "UNSUPPORTED_REQUIRED_EXTENSION")

    def test_required_extension_without_matching_extension_data_is_a_finding(self):
        document = _document(required_extensions={"x": {"specification": {
            "uri": "urn:example:x", "version": "1.0.0", "sha256": "0" * 64}, "scope": "s"}})
        self.assertIn("required_extensions: a mandatory extension needs matching extension data",
                      model.interface_findings(document, self.registry))

    def test_admitted_opaque_extension_content_survives_the_projection_edit(self):
        opaque = {"nested": {"list": [3, 1, 2], "unicode": "Grüße \U0001F600", "null": None}}
        document = _document(extensions={"vendor.experimental": opaque})
        interface = model.Interface.from_document(document)
        # RED guard: Interface.to_document dropping or normalising the extensions map.
        self.assertEqual(interface.to_document()["extensions"], {"vendor.experimental": opaque})
        self.assertEqual(model.Interface.from_document(
            interface.to_document()).to_document(), interface.to_document())

    def test_lossy_binding_operation_is_refused_without_loss_diagnostics(self):
        interface = contracts.example("examples/temperature.json")
        binding = copy.deepcopy(contracts.example("examples/temperature.binding.json"))
        entry = binding["members"]["temperature"]
        entry.update({"target": "can.temperature", "classification": "lossy", "losses": []})
        findings = model.binding_findings(interface, binding)
        # RED guard: the lossy-without-losses obligation.
        self.assertIn("binding.members.temperature: a lossy mapping must enumerate the loss",
                      findings)
        entry["losses"] = ["float64 to float32 rounding is disclosed"]
        self.assertEqual(model.binding_findings(interface, binding), [])
        entry.update({"classification": "unsupported", "target": None})
        # RED guard: the unsupported-must-not-advertise-target obligation.
        self.assertIn("binding.members.temperature: an unsupported mapping must not advertise a target",
                      model.binding_findings(dict(interface, **{}),
                                             dict(binding, members={"temperature": dict(
                                                 entry, target="can.temperature")})))
        disposition = model.binding_disposition(interface, binding)
        self.assertEqual(disposition["wire_equivalence"], "NOT_ASSESSED")


class CandidateSelectionTests(unittest.TestCase):
    def test_the_pinned_path_stays_an_explicit_review_candidate(self):
        record = authority.authority()
        self.assertEqual(record.release, "6.0.0")
        self.assertEqual(record.status, "CANDIDATE_INTEGRATION")
        self.assertEqual(record.authorization["release_authorization"], "NOT_GRANTED")


if __name__ == "__main__":
    unittest.main()
