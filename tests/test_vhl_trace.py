# SPDX-License-Identifier: Apache-2.0
"""Regression tests for controlled scenario context and false-pass refusal."""
import json
from pathlib import Path
import tempfile
import unittest
from engineering.tooling.simulation.trace_vhl_verification import assess

class TraceTests(unittest.TestCase):
    def test_controlled_context_not_acceptance(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            req = root / "requirements.csv"
            clause = root / "clauses.csv"
            req.write_text("ID\nR1\nR2\n")
            clause.write_text("Clause_ID\nC1\n")
            scenarios = root / "scenarios"
            scenarios.mkdir()
            (scenarios / "scenario-schema.json").write_text("{}")
            p = scenarios / "case.json"
            case = {"id":"SCN-FUNC-001","requirements":["R1","C1"],"status":"DEFINED"}
            p.write_text(json.dumps(case))
            report = assess(scenarios, req, clause)
            self.assertTrue(report["valid"])
            self.assertEqual(report["controlled_obligations"], 3)
            self.assertEqual(report["requirements_referenced"], 2)
            self.assertEqual(report["requirements_covered"], 0)
            # An obligation named by a scenario still has no executed disposition,
            # while "uncovered" must mean "no scenario context" and agree with it.
            self.assertEqual(report["requirements_uncovered"],
                             report["without_scenario_context"])
            self.assertEqual(report["requirements_uncovered"], ["R2"])
            self.assertEqual(report["without_admitted_coverage"], ["C1", "R1", "R2"])
            case["status"] = "PASS"
            p.write_text(json.dumps(case))
            self.assertFalse(assess(scenarios, req, clause)["valid"])
            case["status"] = "DEFINED"
            case["requirements"] = ["R9"]
            p.write_text(json.dumps(case))
            self.assertFalse(assess(scenarios, req, clause)["valid"])

    def test_boolean_pass_criteria_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            req = root / "requirements.csv"
            clause = root / "clauses.csv"
            req.write_text("ID\nR1\n")
            clause.write_text("Clause_ID\nC1\n")
            scenarios = root / "scenarios"
            scenarios.mkdir()
            case = {"id": "SCN-FUNC-001", "requirements": ["R1"], "status": "DEFINED"}
            (scenarios / "case.json").write_text(json.dumps(case))
            case["pass_criteria"] = {"booted": True}
            (scenarios / "case.json").write_text(json.dumps(case))
            report = assess(scenarios, req, clause)
            self.assertFalse(report["valid"])
            self.assertTrue(any("boolean claims" in e for e in report["errors"]))
            case["pass_criteria"] = {"booted": "NOT RUN"}
            (scenarios / "case.json").write_text(json.dumps(case))
            self.assertTrue(assess(scenarios, req, clause)["valid"])

    def test_shipped_scenarios_state_no_claim(self):
        scenarios = Path(__file__).resolve().parents[1] / "simulation/virtual-lab/scenarios"
        controlled = Path(__file__).resolve().parents[1] / "docs/requirements/5.0.0"
        report = assess(scenarios, controlled / "requirements.csv", controlled / "clauses.csv")
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["scenarios_passed"], 0)
        self.assertEqual(report["requirements_covered"], 0)
        self.assertEqual(report["requirements_uncovered"], report["without_scenario_context"])
        self.assertEqual(len(report["without_admitted_coverage"]),
                         report["controlled_obligations"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertTrue(all(row["verification_disposition"] == "NOT RUN"
                            for row in report["scenarios"]))
        for path in scenarios.glob("p01-s*.json"):
            criteria = json.loads(path.read_text(encoding="utf-8")).get("pass_criteria", {})
            self.assertTrue(criteria, path.name)
            self.assertTrue(all(v == "NOT RUN" for v in criteria.values()), path.name)

if __name__ == "__main__":
    unittest.main()
