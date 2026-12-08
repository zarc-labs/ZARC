# SPDX-License-Identifier: MIT
"""Regression tests for controlled scenario context and false-pass refusal."""
import json
from pathlib import Path
import tempfile
import unittest
from tools.trace_vhl_verification import assess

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
            case["status"] = "PASS"
            p.write_text(json.dumps(case))
            self.assertFalse(assess(scenarios, req, clause)["valid"])
            case["status"] = "DEFINED"
            case["requirements"] = ["R9"]
            p.write_text(json.dumps(case))
            self.assertFalse(assess(scenarios, req, clause)["valid"])

if __name__ == "__main__":
    unittest.main()
