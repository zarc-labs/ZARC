# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest
from engineering.platform.supply_chain_statement import inspect_statement


class SupplyChainStatementTests(unittest.TestCase):
    def setUp(self):
        self.subjects = {"output.bin": b"local fixture"}
        self.statement = {"_type": "https://in-toto.io/Statement/v1", "predicateType": "https://slsa.dev/provenance/v1",
                          "subject": [{"name": "output.bin", "digest": {"sha256": hashlib.sha256(self.subjects["output.bin"]).hexdigest()}}],
                          "predicate": {"buildDefinition": {"buildType": "https://example.test/build"},
                                        "runDetails": {"builder": {"id": "https://example.test/builder"}}}}

    def inspect(self):
        return inspect_statement(json.dumps(self.statement).encode(), self.subjects,
                                 expected_builder="https://example.test/builder", expected_build_type="https://example.test/build")

    def test_subject_correspondence_not_authenticity(self):
        report = self.inspect()
        self.assertEqual(report["subject_correspondence"], "PASS")
        self.assertEqual(report["authenticity"], "NOT RUN")
        self.assertEqual(report["slsa_level"], "NOT RUN")

    def test_wrong_content(self):
        self.subjects["output.bin"] = b"different"
        with self.assertRaises(ValueError):
            self.inspect()

    def test_wrong_builder_and_duplicate(self):
        self.statement["predicate"]["runDetails"]["builder"]["id"] = "other"
        with self.assertRaises(ValueError):
            self.inspect()
        self.statement["predicate"]["runDetails"]["builder"]["id"] = "https://example.test/builder"
        self.subjects["other.bin"] = b"other"
        self.statement["subject"].append(self.statement["subject"][0])
        with self.assertRaises(ValueError):
            self.inspect()

if __name__ == "__main__":
    unittest.main()
