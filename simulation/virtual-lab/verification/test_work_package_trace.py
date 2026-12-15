# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import tempfile
import unittest
from work_package_trace import assess


class WorkPackageTraceTests(unittest.TestCase):
    def fixture(self,root):
        controlled=root/"docs/requirements/5.0.0"
        controlled.mkdir(parents=True)
        (controlled/"requirements.csv").write_text("ID\nREQ-1\nREQ-2\n")
        (controlled/"clauses.csv").write_text("Clause_ID\nCLAUSE-1\n")
        (root/"test.c").write_text("void fixture(void) {}\n")
        return {"schema":"zarc.vhl-work-package-source-trace/1","packages":[
            {"wp":wp,"requirements":["REQ-1"],"tests":[{"path":"test.c","selector":"fixture"}],
             "remaining":"independent execution","acceptance":"NOT RUN"} for wp in range(12,21)]}

    def test_candidate_context_never_promotes_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            result=assess(root,self.fixture(root))
            self.assertEqual(result["criterion_coverage_proven"],0)
            self.assertEqual(result["candidate_context_count"],1)
            self.assertEqual(result["without_this_campaign_context"],["CLAUSE-1","REQ-2"])

    def test_reject_unknown_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            manifest=self.fixture(root)
            manifest["packages"][0]["requirements"]=["UNKNOWN"]
            with self.assertRaises(ValueError):
                assess(root,manifest)

    def test_reject_missing_selector_and_promoted_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            manifest=self.fixture(root)
            manifest["packages"][0]["tests"][0]["selector"]="missing"
            with self.assertRaises(ValueError):
                assess(root,manifest)
            manifest["packages"][0]["tests"][0]["selector"]="fixture"
            manifest["packages"][0]["acceptance"]="PASS"
            with self.assertRaises(ValueError):
                assess(root,manifest)


if __name__=="__main__":
    unittest.main()
