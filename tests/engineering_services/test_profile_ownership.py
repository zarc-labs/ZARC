"""Candidate catalog ownership and declaration boundary tests."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.services.profile_ownership import validate_catalog


class ProfileOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.requirements = ["ZARC-FIXTURE-001", "ZARC-FIXTURE-002", "ZARC-FIXTURE-003"]
        self.profiles = ["Core", "P-A", "P-B", "P-UNSELECTED"]
        self.catalog = {
            "schema": "zarc.profile-ownership/1", "version": "0.1.0",
            "profiles": [
                {"id": "Core", "required": [self.requirements[0]], "optional": [],
                 "dependencies": [], "conformance": "C0",
                 "candidate_configurations": ["core-fixture"], "evidence_ids": []},
                {"id": "P-A", "required": [self.requirements[1]], "optional": [],
                 "dependencies": ["Core"], "conformance": "C0",
                 "candidate_configurations": ["a-fixture"], "evidence_ids": []},
                {"id": "P-B", "required": [], "optional": [self.requirements[2]],
                 "dependencies": ["P-A"], "conformance": "C0",
                 "candidate_configurations": [], "evidence_ids": []},
            ],
        }

    def validate(self, catalog):
        return validate_catalog(catalog, requirement_ids=self.requirements,
                                allowed_profile_ids=self.profiles)

    def test_exact_ownership_and_dependency_order(self):
        report = self.validate(self.catalog)
        self.assertEqual(report["ownership"], dict(zip(self.requirements, self.profiles)))
        self.assertEqual(report["profile_order"], ["Core", "P-A", "P-B"])
        self.assertEqual(report["unassigned"], [])
        self.assertEqual(report["multiply_assigned"], [])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertFalse(report["release_authority"])
        reversed_catalog = deepcopy(self.catalog)
        reversed_catalog["profiles"].reverse()
        self.assertEqual(self.validate(reversed_catalog), report)

    def test_unassigned_duplicate_and_unknown_obligations_refused(self):
        for mutation, message in (
                (lambda rows: rows[2]["optional"].clear(), "unassigned requirements"),
                (lambda rows: rows[1]["optional"].append(self.requirements[0]), "multiple ownership"),
                (lambda rows: rows[1]["optional"].append(self.requirements[1]), "multiple ownership"),
                (lambda rows: rows[1]["required"].append("ZARC-FIXTURE-999"), "unknown requirement")):
            with self.subTest(message=message):
                candidate = deepcopy(self.catalog)
                mutation(candidate["profiles"])
                with self.assertRaisesRegex(ValueError, message):
                    self.validate(candidate)

    def test_unknown_profile_missing_dependency_and_cycle_refused(self):
        for mutation, message in (
                (lambda rows: rows[1].update(id="UNKNOWN"), "unknown or duplicate profile"),
                (lambda rows: rows[1].update(id="Core"), "unknown or duplicate profile"),
                (lambda rows: rows[1].update(dependencies=["P-UNSELECTED"]), "dependency not declared"),
                (lambda rows: rows[1].update(dependencies=["P-B"]), "cyclic profile dependencies"),
                (lambda rows: rows[0].update(dependencies=["P-A"]), "Core profile missing or dependent")):
            with self.subTest(message=message):
                candidate = deepcopy(self.catalog)
                mutation(candidate["profiles"])
                with self.assertRaisesRegex(ValueError, message):
                    self.validate(candidate)

    def test_candidate_cannot_claim_evidence_or_higher_conformance(self):
        for changes in ({"conformance": "C1"}, {"evidence_ids": ["fabricated"]},
                        {"candidate_configurations": ["x", "x"]}):
            candidate = deepcopy(self.catalog)
            candidate["profiles"][1].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.validate(candidate)

    def test_malformed_catalog_and_inventory_refused(self):
        for candidate in (None, {}, dict(self.catalog, version=True),
                          dict(self.catalog, profiles="Core")):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                self.validate(candidate)
        self.requirements.append(self.requirements[0])
        with self.assertRaisesRegex(ValueError, "duplicate requirement inventory"):
            self.validate(self.catalog)


if __name__ == "__main__":
    unittest.main()
