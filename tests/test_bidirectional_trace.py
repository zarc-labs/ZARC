# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.tooling.pipeline.bidirectional_trace import build_trace


class BidirectionalTraceTests(unittest.TestCase):
    def setUp(self):
        self.needs = {"N1": {}, "N2": {}, "N3": {}}
        self.requirements = {"R1": {
            "Stakeholder_needs": "N1;N2", "Parent": "N1", "Scope": "LAB", "Gate": "G2",
            "Owner": "Quality", "Profile": "Core", "Requirement": "Required behavior",
            "Acceptance": "Check behavior", "Verification_method": "Test", "Evidence": "NOT RUN"}}
        self.clauses = {"R1.1": {"Parent_ID": "R1", "Scope": "P",
                                  "Requirement": "Scoped behavior", "Acceptance": "Check scope"}}
        self.verification = {"R1": {"Verification_ID": "V-R1", "Method": "Test", "Evidence": "NOT RUN"}}
        self.register = {"source_commit": "a" * 40, "requirements_manifest_sha256": "b" * 64, "rows": [
            {"id": "R1", "kind": "requirement", "parent_id": "", "scope": "LAB", "gate": "G2",
             "requirement": "Required behavior", "acceptance_criteria": "Check behavior",
             "component": "CMP-001", "interfaces": ["INT-001"], "adrs": [],
             "verification_strategy": "Test", "acceptance": "NOT RUN",
             "candidate": {"design": "docs/design.md", "paths": ["src/a.py"], "additional_links": {
                 "design": "docs/detail.md", "test_paths": ["tests/test_a.py"],
                 "unit_test_ids": ["tests.test_a.Case.test_a"], "workflow": ".github/workflows/test.yml",
                 "workflow_test_refs": [{"job": "native", "test_path": "tests/test_a.py", "selector": "case a"}]}}},
            {"id": "R1.1", "kind": "clause", "parent_id": "R1", "scope": "P", "gate": "",
             "requirement": "Scoped behavior", "acceptance_criteria": "Check scope",
             "component": "CMP-001", "interfaces": ["INT-001"], "adrs": [],
             "verification_strategy": "Test", "candidate": None, "acceptance": "NOT RUN"}]}

    def build(self):
        return build_trace(self.register, self.needs, self.requirements, self.clauses, self.verification)

    def test_reverse_links_and_independent_clause(self):
        report = self.build()
        reverse = report["reverse"]
        self.assertEqual(reverse["needs"], {"N1": ["R1"], "N2": ["R1"], "N3": []})
        self.assertEqual(reverse["components"]["CMP-001"], ["R1", "R1.1"])
        self.assertEqual(reverse["verification_ids"], {"V-R1": ["R1"]})
        self.assertEqual(reverse["unit_tests"]["tests.test_a.Case.test_a"], ["R1"])
        self.assertEqual(report["workflow_reverse"][0]["requirement_ids"], ["R1"])
        self.assertEqual(report["without_test_selectors"], ["R1.1"])
        self.assertEqual(report["needs_without_requirements"], ["N3"])
        clause = report["rows"][1]
        self.assertEqual(clause["stakeholder_needs"], [])
        self.assertEqual(clause["parent_need_context"], ["N1", "N2"])
        self.assertIsNone(clause["verification_id"])
        self.assertEqual(clause["parent_verification_context"], "V-R1")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_refuses_missing_need_duplicate_identity_and_evidence_drift(self):
        before = copy.deepcopy(self.register)
        self.register["rows"].append(copy.deepcopy(self.register["rows"][0]))
        with self.assertRaises(ValueError):
            self.build()
        self.register = before
        self.requirements["R1"]["Stakeholder_needs"] = "N1;N99"
        with self.assertRaises(ValueError):
            self.build()
        self.requirements["R1"]["Stakeholder_needs"] = "N1;N2"
        self.verification["R1"]["Evidence"] = "PASS"
        with self.assertRaises(ValueError):
            self.build()

    def test_refuses_clause_parent_and_missing_verification(self):
        self.clauses["R1.1"]["Parent_ID"] = "R99"
        with self.assertRaises(ValueError):
            self.build()
        self.clauses["R1.1"]["Parent_ID"] = "R1"
        self.verification.clear()
        with self.assertRaises(ValueError):
            self.build()

    def test_reverse_architecture_links_keep_parent_context_separate(self):
        self.register["rows"][0]["adrs"] = ["ADR-0001"]
        reverse = self.build()["reverse"]
        self.assertEqual(reverse["owners"], {"Quality": ["R1"]})
        self.assertEqual(reverse["profiles"], {"Core": ["R1"]})
        self.assertEqual(reverse["adrs"], {"ADR-0001": ["R1"]})
        self.assertEqual(reverse["clauses"], {"R1": ["R1.1"]})

    def test_gate_identity_and_method_drift_refused(self):
        before = copy.deepcopy(self.register)
        self.register["rows"][0]["gate"] = "G0"
        with self.assertRaisesRegex(ValueError, "controlled gate drift"):
            self.build()
        self.register = copy.deepcopy(before)
        self.register["rows"][1]["gate"] = "G2"
        with self.assertRaisesRegex(ValueError, "controlled gate drift"):
            self.build()
        self.register = copy.deepcopy(before)
        self.verification["R1"]["Verification_ID"] = "V-OTHER"
        with self.assertRaisesRegex(ValueError, "verification identity convention drift"):
            self.build()
        self.verification["R1"]["Verification_ID"] = "V-R1"
        self.register["rows"][0]["verification_strategy"] = "Analysis"
        with self.assertRaisesRegex(ValueError, "controlled verification method drift"):
            self.build()
        self.register = copy.deepcopy(before)
        self.assertEqual(self.build()["rows"][0]["gate"], "G2")

    def test_native_symbol_reverse_does_not_inherit_clause(self):
        link = self.register["rows"][0]["candidate"]["additional_links"]
        link["native_source_anchors"] = [{"path": "src/a.c", "symbol": "zarc_f",
                                           "anchor": "int zarc_f(void)", "scope": "fixture"}]
        report = self.build()
        self.assertEqual(report["reverse"]["native_symbols"], {"src/a.c::zarc_f": ["R1"]})
        self.assertEqual(report["rows"][1]["native_source_anchors"], [])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_discovery_only_trace_does_not_promote_implementation(self):
        self.register["discovery_only"] = [{"id": "R1.1", "design": "docs/discovery.md",
            "source_paths": ["src/discovery.c"], "test_paths": [], "state": "TEST LINK OPEN",
            "candidate_link": {"workflow": None}}]
        report = self.build()
        row = report["rows"][1]
        self.assertEqual(row["discovery_only"]["source_paths"], ["src/discovery.c"])
        self.assertEqual(row["source_paths"], [])
        self.assertEqual(report["reverse"]["discovery_source_paths"]["src/discovery.c"], ["R1.1"])
        self.assertNotIn("src/discovery.c", report["reverse"]["source_paths"])
        self.assertIn("R1.1", report["without_test_selectors"])
        self.assertEqual(row["acceptance"], "NOT RUN")
        self.register["discovery_only"].append(self.register["discovery_only"][0])
        with self.assertRaisesRegex(ValueError, "invalid discovery-only identity"):
            self.build()

    def test_reverse_context_and_primary_workflow_without_selector(self):
        link = self.register["rows"][0]["candidate"]["additional_links"]
        link["workflow_test_refs"] = []
        report = self.build()
        reverse = report["reverse"]
        self.assertEqual(reverse["primary_workflows"], {link["workflow"]: ["R1"]})
        self.assertEqual(reverse["workflow_paths"], {link["workflow"]: ["R1"]})
        self.assertEqual(report["workflow_reverse"], [])
        self.assertEqual(reverse["scopes"], {"LAB": ["R1"], "P": ["R1.1"]})
        self.assertEqual(reverse["gates"], {"G2": ["R1"]})
        self.assertEqual(reverse["verification_methods"], {"Test": ["R1", "R1.1"]})
        self.assertEqual(reverse["parent_need_context"], {"N1": ["R1.1"], "N2": ["R1.1"]})
        self.assertEqual(reverse["parent_verification_context"], {"V-R1": ["R1.1"]})
        self.assertEqual(reverse["parent_owner_context"], {"Quality": ["R1.1"]})
        self.assertEqual(reverse["parent_profile_context"], {"Core": ["R1.1"]})
        self.assertEqual(reverse["verification_ids"], {"V-R1": ["R1"]})
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_selector_without_workflow_is_rejected(self):
        self.register["rows"][0]["candidate"]["additional_links"]["workflow"] = None
        with self.assertRaisesRegex(ValueError, "selector without workflow"):
            self.build()

    def test_multiple_workflows_preserve_reverse_identity(self):
        link = self.register["rows"][0]["candidate"]["additional_links"]
        link["workflow_test_refs"].append(dict(link["workflow_test_refs"][0],
                                                workflow=".github/workflows/target.yml"))
        report = self.build()
        self.assertEqual({row["workflow"] for row in report["workflow_reverse"]},
                         {".github/workflows/test.yml", ".github/workflows/target.yml"})
        self.assertTrue(all(row["requirement_ids"] == ["R1"] for row in report["workflow_reverse"]))
        self.assertEqual(report["reverse"]["workflow_paths"], {".github/workflows/test.yml": ["R1"], ".github/workflows/target.yml": ["R1"]})
        self.assertEqual(report["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
