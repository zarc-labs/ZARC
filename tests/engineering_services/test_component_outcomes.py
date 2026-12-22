"""Synthetic public component outcome cases for ENG-020."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.component_outcomes import build_component_outcome_register


class ComponentOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.inventory = {"schema": "zarc.component-outcome-input/1",
                          "edition": "3.0.0", "records": [
            {"component_id": "component-" + state.lower(),
             "component_version": "1.0", "artifact_sha256": "a" * 64,
             "profile": "fixture-profile", "profile_version": "1.0",
             "scope_id": "synthetic-only", "fixture_version": "1.0",
             "limitations": ["no-physical-verification"],
             "outcome": state, "evidence_sha256": None if state == "UNREVIEWED" else "b" * 64}
            for state in ("ADMITTED", "FAILED", "WITHDRAWN", "UNREVIEWED")]}

    def build(self, inventory=None):
        value = self.inventory if inventory is None else inventory
        return build_component_outcome_register(value,
                    expected_inventory_sha256=sha256_object(value))

    def test_outcomes_remain_separate_from_endorsement(self):
        before = deepcopy(self.inventory)
        result = self.build()
        rows = result["record"]["records"]
        self.assertEqual({row["reported_outcome"] for row in rows},
                         {"ADMITTED", "FAILED", "WITHDRAWN", "UNREVIEWED"})
        for row in rows:
            self.assertEqual(row["component_version"], "1.0")
            self.assertEqual(row["scope_id"], "synthetic-only")
            self.assertEqual(row["fixture_version"], "1.0")
            self.assertEqual(row["limitations"], ["no-physical-verification"])
            for field in ("project_endorsement", "commercial_endorsement",
                          "product_qualification", "certification"):
                self.assertEqual(row[field], "NOT ASSERTED")
            self.assertEqual(row["evidence_verification"], "NOT PERFORMED")
        self.assertFalse(result["record"]["publication_authority"])
        self.assertFalse(result["record"]["admission_authority"])
        self.assertEqual(result["record"]["acceptance"], "NOT RUN")
        self.assertEqual(result["record_sha256"], sha256_object(result["record"]))
        self.assertEqual(self.inventory, before)
        self.assertEqual(result, self.build())

    def test_invalid_claims_and_missing_fields_refused(self):
        for change in ({"certification": "approved"},
                       {"outcome": "CERTIFIED"}, {"scope_id": ""},
                       {"limitations": []}, {"limitations": ["x", "x"]},
                       {"artifact_sha256": "not-a-digest"}, {"evidence_sha256": None}):
            candidate = deepcopy(self.inventory)
            candidate["records"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.build(candidate)

    def test_unreviewed_cannot_have_verdict_evidence(self):
        self.inventory["records"][-1]["evidence_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            self.build()

    def test_duplicate_scope_and_identity_mismatch(self):
        candidate = deepcopy(self.inventory)
        candidate["records"].append({**candidate["records"][0], "artifact_sha256": "c" * 64})
        with self.assertRaises(ValueError):
            self.build(candidate)
        with self.assertRaises(ValueError):
            build_component_outcome_register(self.inventory, expected_inventory_sha256="0" * 64)

    def test_distinct_versions_are_not_conflated(self):
        candidate = deepcopy(self.inventory)
        candidate["records"].append({**candidate["records"][0],
                                     "component_version": "2.0", "artifact_sha256": "c" * 64})
        self.assertEqual(len(self.build(candidate)["record"]["records"]), 5)


if __name__ == "__main__":
    unittest.main()
