# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
from pathlib import Path
import unittest

from engineering.services.configuration_applicability import (
    controlled_profile, controlled_scope, resolve_applicability,
    resolve_obligation_applicability)
from engineering.local_exchange.serialization import sha256_object


class ApplicabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2] / "docs" / "requirements" / "3.0.0"
        cls.requirements = (root / "requirements.csv").read_bytes()
        cls.vocabulary = (root / "vocabulary.csv").read_bytes()
        cls.clauses = (root / "clauses.csv").read_bytes()

    def fixture(self):
        return {"schema": "zarc.configuration-applicability/1",
                "ruleset": "zarc.requirement-selection-rules/1", "configuration": "fixture",
                "topology": "standalone", "scopes": ["LAB", "P"], "profile_assignments": ["P-AI"],
                "features": ["EDGE_AI"], "reviewed_absence": {}, "qualifiers": [], "bindings": []}

    def run_manifest(self, manifest, **changes):
        pins = {"expected_requirements_sha256": hashlib.sha256(self.requirements).hexdigest(),
                "expected_vocabulary_sha256": hashlib.sha256(self.vocabulary).hexdigest()}
        return resolve_applicability(self.requirements, self.vocabulary, manifest, **{**pins, **changes})

    def test_exact_register_and_derived_ai(self):
        manifest = self.fixture()
        original = deepcopy(manifest)
        result = self.run_manifest(manifest)
        self.assertEqual(manifest, original)
        self.assertEqual(result, self.run_manifest(manifest))
        self.assertEqual(len(result["rows"]), 382)
        self.assertEqual(len({r["requirement_id"] for r in result["rows"]}), 382)
        self.assertEqual(sum(result["counts"].values()), 382)
        self.assertIn("AI", result["selected_features"])
        self.assertIn("EDGE_AI_OR_EXTERNAL_AI", result["selected_features"])
        rows = {r["requirement_id"]: r for r in result["rows"]}
        self.assertEqual(rows["ZARC-ADOPT-054"]["status"], "APPLICABLE")
        self.assertEqual(rows["ZARC-ADOPT-056"]["status"], "APPLICABLE")
        self.assertEqual(rows["ZARC-VER-017"]["allocation"], "PORTFOLIO")
        self.assertEqual(rows["ZARC-VER-017"]["status"], "UNRESOLVED")
        self.assertEqual(rows["ZARC-VER-023"]["status"], "APPLICABLE")
        self.assertTrue(all(r["owner"] for r in result["rows"] if r["status"] == "UNRESOLVED"))
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_ai_disabled_requires_reviewed_absence(self):
        manifest = self.fixture()
        manifest["features"] = []
        rows = {r["requirement_id"]: r for r in self.run_manifest(manifest)["rows"]}
        self.assertEqual(rows["ZARC-ADOPT-054"]["status"], "UNRESOLVED")
        for feature in ("EDGE_AI", "EXTERNAL_ADVISORY_AI", "AI_ASSISTED_DEV", "AI_SAFETY"):
            manifest["reviewed_absence"][feature] = {"owner": "AI Owner", "rationale": "fixture not selected",
                                                      "review_sha256": "a"*64}
        result = self.run_manifest(manifest)
        rows = {r["requirement_id"]: r for r in result["rows"]}
        self.assertEqual(rows["ZARC-ADOPT-054"]["status"], "NOT_APPLICABLE")
        self.assertEqual(rows["ZARC-ADOPT-056"]["status"], "NOT_APPLICABLE")
        self.assertIn("absence_review", rows["ZARC-ADOPT-054"])
        self.assertNotIn("AI", result["selected_features"])
        self.assertEqual(rows["ZARC-VER-017"]["status"], "UNRESOLVED")

    def test_implications_and_undefined_diagnostic_alias(self):
        manifest = self.fixture()
        manifest["features"] += ["COORDINATED_UPDATE", "CAN_DIAGNOSTICS"]
        report = self.run_manifest(manifest)
        required = {r.get("required") for r in report["dependency_blockers"]}
        self.assertTrue({"UPDATE", "CAN", "TRANSPORT", "AUTOMOTIVE_DIAGNOSTICS"} <= required)
        self.assertEqual(report["candidate_image_result"], "HOLD")
        manifest["features"] += ["UPDATE", "SOFTWARE_INVENTORY", "CAN", "TRANSPORT"]
        self.assertEqual([r["required"] for r in self.run_manifest(manifest)["dependency_blockers"]],
                         ["AUTOMOTIVE_DIAGNOSTICS"])

    def test_topologies_and_qualifier_facts(self):
        for topology in ("standalone", "distributed", "zonal", "companion", "integrated"):
            with self.subTest(topology=topology):
                manifest = self.fixture()
                manifest["topology"] = topology
                manifest["bindings"] = ["UART"] if topology == "companion" else ["IPC"] if topology == "integrated" else []
                report = self.run_manifest(manifest)
                self.assertEqual("ZONE" in report["selected_features"], topology == "zonal")
                self.assertEqual(len(report["rows"]), 382)
                for condition, expected in (("C:UART", topology == "companion"),
                                            ("I:IPC", topology == "integrated")):
                    matching = [r for r in report["rows"] if r["condition"] == condition and r["allocation"] == "IMAGE"]
                    self.assertTrue(matching)
                    self.assertTrue(all((r["status"] == "APPLICABLE") == expected for r in matching))

    def test_unknown_alias_conflicting_absence_and_bad_pins_refused(self):
        for feature in ("AI", "ZONE", "NOT_DEFINED"):
            manifest = self.fixture()
            manifest["features"].append(feature)
            with self.assertRaises(ValueError):
                self.run_manifest(manifest)
        manifest = self.fixture()
        manifest["reviewed_absence"]["EDGE_AI"] = {"owner": "AI Owner", "rationale": "contradiction", "review_sha256": "a"*64}
        with self.assertRaises(ValueError):
            self.run_manifest(manifest)
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.run_manifest(self.fixture(), expected_requirements_sha256="b"*64)


    def test_controlled_scope_and_profile_reject_prose(self):
        self.assertTrue(controlled_scope("H1"))
        self.assertFalse(controlled_scope("H1 scope review"))
        self.assertTrue(controlled_profile("P-SAFETY / P-SECURITY"))
        self.assertFalse(controlled_profile("P-SAFETY and P-SECURITY"))
        self.assertFalse(controlled_profile("P-SECURITY / P-SECURITY"))
        self.assertFalse(controlled_profile("Safety obligations and more prose"))

    def test_prose_scope_and_profile_are_refused_from_register(self):
        for label, needle, replacement in (
                ("profile", b"ZARC-INT-003,N13,P,G3,Platform Owner,P-INTEROP,",
                 b"ZARC-INT-003,N13,P,G3,Platform Owner,Interoperability and legacy coexistence,"),
                ("scope", b"ZARC-INT-003,N13,P,G3,Platform Owner,P-INTEROP,",
                 b"ZARC-INT-003,N13,H1 scope review,G3,Platform Owner,P-INTEROP,")):
            mutated = self.requirements.replace(needle, replacement, 1)
            self.assertNotEqual(mutated, self.requirements, label)
            original = self.requirements
            self.requirements = mutated
            try:
                with self.subTest(field=label), self.assertRaisesRegex(
                        ValueError, "controlled register value sets"):
                    self.run_manifest(self.fixture())
            finally:
                self.requirements = original

    def test_clause_prose_scope_is_refused(self):
        original = self.clauses
        self.clauses = original.replace(b"ZARC-PL-001.1,ZARC-PL-001,H1,",
                                        b"ZARC-PL-001.1,ZARC-PL-001,H1 scope review,", 1)
        self.assertNotEqual(self.clauses, original)
        policy = {"schema": "zarc.clause-scope-policy/1", "scopes": {}, "reviews": {}}
        try:
            with self.assertRaisesRegex(ValueError, "clause Scope is not a controlled value"):
                self.obligations(self.fixture(), policy)
        finally:
            self.clauses = original

    def test_binding_facts_cannot_contradict_topology(self):
        for topology, binding in (("standalone", "UART"), ("distributed", "IPC"),
                                  ("companion", "IPC"), ("integrated", "UART"),
                                  ("zonal", "IPC")):
            with self.subTest(topology=topology, binding=binding), self.assertRaisesRegex(ValueError, "contradicts"):
                manifest = self.fixture()
                manifest.update(topology=topology, bindings=[binding])
                self.run_manifest(manifest)

    def obligations(self, manifest, policy, **overrides):
        pins = dict(expected_requirements_sha256=hashlib.sha256(self.requirements).hexdigest(),
                    expected_vocabulary_sha256=hashlib.sha256(self.vocabulary).hexdigest(),
                    expected_clauses_sha256=hashlib.sha256(self.clauses).hexdigest(),
                    expected_clause_policy_sha256=sha256_object(policy))
        return resolve_obligation_applicability(self.requirements, self.vocabulary, self.clauses,
                                                 manifest, policy, **{**pins, **overrides})

    def test_independent_clause_inventory_and_scope_review(self):
        policy = {"schema": "zarc.clause-scope-policy/1",
                  "scopes": {"D": {"authority": "Quality Owner", "allocation_sha256": "a"*64}},
                  "reviews": {}}
        report = self.obligations(self.fixture(), policy)
        self.assertEqual(report["obligation_count"], 428)
        self.assertEqual(len(report["clause_rows"]), 46)
        self.assertEqual(sum(report["counts"].values()), 428)
        self.assertEqual(report["candidate_complete"], "HOLD")
        rows = {r["clause_id"]: r for r in report["clause_rows"]}
        target = rows["ZARC-SYS-003.1"]
        self.assertEqual(target["scope"], "D")
        self.assertEqual(target["parent_status"], "APPLICABLE")
        self.assertEqual(target["status"], "UNRESOLVED")
        self.assertEqual(rows["ZARC-VER-021.1"]["scope"], "H1")
        self.assertIsNone(rows["ZARC-VER-021.1"]["basis"])
        policy["reviews"][target["clause_id"]] = {
            "owner": target["owner"], "clause_sha256": target["clause_sha256"],
            "basis_sha256": sha256_object(target["basis"]), "review_sha256": "b"*64,
            "rationale": "Selected publication scope, independently reviewed clause."}
        reviewed = self.obligations(self.fixture(), policy)
        updated = {r["clause_id"]: r for r in reviewed["clause_rows"]}
        self.assertEqual(updated[target["clause_id"]]["status"], "APPLICABLE")
        self.assertEqual(updated[target["clause_id"]]["acceptance"], "NOT RUN")
        self.assertEqual(updated["ZARC-VER-021.1"]["status"], "UNRESOLVED")
        self.assertEqual(reviewed, self.obligations(self.fixture(), policy))
        policy["scopes"]["D"]["allocation_sha256"] = "c"*64
        with self.assertRaisesRegex(ValueError, "scope facts"):
            self.obligations(self.fixture(), policy)

    def test_clause_pins_and_unallocated_reviews_refused(self):
        policy = {"schema": "zarc.clause-scope-policy/1", "scopes": {}, "reviews": {}}
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.obligations(self.fixture(), policy, expected_clauses_sha256="b"*64)
        with self.assertRaisesRegex(ValueError, "policy identity"):
            self.obligations(self.fixture(), policy, expected_clause_policy_sha256="b"*64)
        policy["reviews"]["ZARC-VER-021.1"] = {}
        with self.assertRaisesRegex(ValueError, "scope facts"):
            self.obligations(self.fixture(), policy)
        policy["reviews"] = {"ZARC-UNKNOWN.1": {}}
        with self.assertRaisesRegex(ValueError, "unknown"):
            self.obligations(self.fixture(), policy)

if __name__ == "__main__":
    unittest.main()
