"""Regression tests for reciprocal architecture relationships."""
# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.tooling.architecture.architecture_relationships import relationship_errors


class ArchitectureRelationshipTests(unittest.TestCase):
    def records(self):
        caps = [{"Capability_ID": "CAP-01", "Components": "CMP-001;CMP-002"}]
        comps = [
            {"Component_ID": cid, "Capability_IDs": "CAP-01", "Interface_IDs": "INT-001"}
            for cid in ("CMP-001", "CMP-002")
        ]
        interfaces = [{"Interface_ID": "INT-001", "Provider": "CMP-001",
                       "Consumer": "CMP-002;external tooling"}]
        return caps, comps, interfaces

    def test_reciprocal_relationships(self):
        self.assertEqual(relationship_errors(*self.records()), [])

    def test_missing_consumer_reference(self):
        caps, comps, interfaces = self.records()
        comps[1]["Interface_IDs"] = "-"
        self.assertTrue(any("CMP-002: missing reciprocal" in e
                            for e in relationship_errors(caps, comps, interfaces)))

    def test_extra_component_reference(self):
        caps, comps, interfaces = self.records()
        interfaces[0]["Consumer"] = "external tooling"
        self.assertTrue(any("CMP-002: undeclared reciprocal" in e
                            for e in relationship_errors(caps, comps, interfaces)))

    def test_unknown_and_duplicate_endpoints(self):
        caps, comps, interfaces = self.records()
        interfaces[0]["Consumer"] = "CMP-999;CMP-999;CMP-abc"
        errors = relationship_errors(caps, comps, interfaces)
        for message in ("duplicate", "unknown endpoint", "malformed"):
            self.assertTrue(any(message in e for e in errors))

    def test_missing_provider_is_refused(self):
        caps, comps, interfaces = self.records()
        interfaces[0]["Provider"] = "-"
        self.assertTrue(any("missing provider" in error
                            for error in relationship_errors(caps, comps, interfaces)))

if __name__ == "__main__":
    unittest.main()
