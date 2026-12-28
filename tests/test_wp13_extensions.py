# SPDX-License-Identifier: Apache-2.0
"""WP13 paired-acceptance leg four: mandatory extensions and opaque optional material.

Mandate 7(e). The expected dispositions are read from the pinned corpus itself, not invented:
`contract/extensions/register.json` publishes the refusal code `UNSUPPORTED_REQUIRED_EXTENSION`
with `mandatory: BLOCKED` and `informational: PRESERVED`, and `authority.json` plus the corpus
digests pin those bytes (re-checked here through `conformance.verify_pinned_bytes`). The product
path exercised is `contracts.validate_declaration` -> `model.interface_findings`, the same route
the semantic cases score. Candidate posture unchanged: OAIF 6.0.0 stays `CANDIDATE_INTEGRATION`;
nothing here admits an extension or the release.
"""
from __future__ import annotations

import copy
import importlib
import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

K = importlib.import_module("engineering.integration.oaif.canonical")
S = importlib.import_module("engineering.integration.oaif.contracts")
C = importlib.import_module("engineering.integration.oaif.conformance")

CONTRACT = REPO / "src" / "engineering" / "integration" / "oaif" / "contract"
REGISTER = json.loads((CONTRACT / "extensions" / "register.json").read_text(encoding="utf-8"))
CASES = json.loads((CONTRACT / "conformance" / "semantic-cases.json")
                   .read_text(encoding="utf-8"))
BASELINE = next(case["input"] for case in CASES if case["id"] == "R1-positive")


def _register_entry(code: str) -> dict:
    found = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("code") == code:
                found.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(REGISTER)
    return found[0] if found else {}


class ExtensionDispositionTests(unittest.TestCase):
    def test_the_pinned_register_publishes_the_disposition_being_scored(self) -> None:
        """Expectation provenance: the refusal words come from vendored spec bytes."""
        self.assertEqual(C.verify_pinned_bytes(), [], "pinned corpus bytes moved")
        entry = _register_entry("UNSUPPORTED_REQUIRED_EXTENSION")
        self.assertEqual(entry.get("mandatory"), "BLOCKED")
        self.assertEqual(entry.get("informational"), "PRESERVED")
        self.assertIn("ADMITTED", entry.get("never_read_as") or [])

    def test_a_missing_mandatory_extension_refuses_at_the_published_code(self) -> None:
        document = copy.deepcopy(BASELINE)
        unknown = "org.example.not_in_the_register"
        self.assertNotIn(unknown, json.dumps(REGISTER))
        document["required_extensions"] = {unknown: {
            "specification": {"uri": "urn:oaif:extension:" + unknown, "version": "1.0.0",
                              "sha256": "0" * 64},
            "scope": "interface",
        }}
        # The document must still be structurally sound; the refusal is the semantic rule.
        self.assertEqual(S.validate_declaration(document)["status"], "SEMANTIC_FINDINGS")
        disposition = S.validate_declaration(document)
        self.assertTrue(any("UNSUPPORTED_REQUIRED_EXTENSION" in finding
                            and unknown in finding for finding in disposition["findings"]),
                        f"no mandatory-gap refusal in {disposition['findings']}")

    def test_unknown_optional_material_is_preserved_not_dropped_or_admitted(self) -> None:
        """Scenario 7(e) second half: opaque extension content survives byte-for-byte."""
        document = copy.deepcopy(BASELINE)
        document["extensions"] = {"org.example.opaque": {
            "nested": {"keep": [1, "x", {"deep": True}]},
            "marker": "line-separator-" + chr(0x2028) + "-kept",
        }}
        disposition = S.validate_declaration(document)
        self.assertEqual(disposition["status"], "VALID_CANDIDATE", disposition["findings"])
        blob = K.canonical(document)
        reimported = K.read_json_source(blob.decode("utf-8"))
        self.assertEqual(reimported["extensions"], document["extensions"],
                         "opaque material changed on transport")
        self.assertEqual(K.digest(reimported), K.digest(document))

    def test_an_unmapped_format_token_refuses_without_a_partial_document(self) -> None:
        """Scenario 7(d) unknown-input class through the same admission route."""
        for payload in ({"format": "oaif.bogus/9"}, {"format": 7}, "not-an-object",
                        {"id": "x", "version": "1.0.0"}):
            disposition = S.validate_declaration(payload)
            self.assertEqual(disposition["status"], "REFUSED", f"{payload!r} was not refused")
            self.assertEqual(disposition["findings"], [])


if __name__ == "__main__":
    unittest.main()
