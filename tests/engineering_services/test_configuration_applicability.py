# SPDX-License-Identifier: MIT
from copy import deepcopy
import hashlib
from pathlib import Path
import unittest

from engineering.services.configuration_applicability import resolve_applicability


class ApplicabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2] / "docs" / "requirements" / "5.0.0"
        cls.requirements = (root / "requirements.csv").read_bytes()
        cls.vocabulary = (root / "vocabulary.csv").read_bytes()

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
        self.assertEqual(len(result["rows"]), 380)
        self.assertEqual(len({r["requirement_id"] for r in result["rows"]}), 380)
        self.assertEqual(sum(result["counts"].values()), 380)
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
                self.assertEqual(len(report["rows"]), 380)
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
