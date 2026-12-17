"""Validate generated need and qualification planning coverage."""
# SPDX-License-Identifier: Apache-2.0
import subprocess
import tempfile
from pathlib import Path
import unittest

from engineering.services.qualification_review import INHERITED_BASIS, RECORDED_BASIS
from engineering.tooling.requirements.generate_validation_plan import REQ, ROOT, TRACE, build, clean_checkout_commit, read


class ValidationPlanTests(unittest.TestCase):
    def test_inventory_and_clause_boundaries(self):
        validation, verification = build(ROOT)
        self.assertEqual(len(validation), 54)
        self.assertEqual(len(verification), 428)
        self.assertEqual(len({r["id"] for r in verification}), 428)
        self.assertTrue(all(r["execution"] == "NOT RUN" for r in verification))
        self.assertTrue(all(r["semantic_coverage"] == "NOT ASSESSED" for r in validation))
        self.assertEqual(sum(bool(r["parent_id"]) for r in verification), 46)
        parents = {row["id"]: row for row in verification if not row["parent_id"]}
        self.assertTrue(all(row["planning_basis"] == RECORDED_BASIS for row in parents.values()))
        for row in verification:
            if row["parent_id"]:
                parent = parents[row["parent_id"]]
                self.assertEqual(row["planning_basis"], INHERITED_BASIS)
                self.assertEqual((row["gate"], row["profile"]), (parent["gate"], parent["profile"]))


class ValidationInputTests(unittest.TestCase):
    def test_invalid_registers(self):
        cases = ("Name,Value\na,b\n", "ID,ID\na,b\n", "ID,Name\n",
                 "ID,Name\n,a\n", "ID,Name\n a,b\n", "ID,Name\na\n",
                 "ID,Name\na,b,c\n", "ID,Name\na,b\na,c\n")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            rel = Path("test.csv")
            for case in cases:
                with self.subTest(case=case):
                    (root / rel).write_text(case, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        read(root, rel, "ID")
            (root / rel).write_text("ID,Name\na,b\n", encoding="utf-8")
            self.assertEqual(read(root, rel, "ID"), {"a": {"ID": "a", "Name": "b"}})

    def test_primary_need_consistency(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inputs = {
                REQ / "needs.csv": "ID,Need\nN01,First\nN02,Second\n",
                REQ / "clauses.csv": "Clause_ID,Parent_ID,Scope,Acceptance\nC01,R01,H1,Criterion\n",
                TRACE / "requirements-traceability.csv":
                    "Requirement_ID,Scope,Gate,Component_ID,Interface_IDs\nR01,H0,H0,C,I\n",
                TRACE / "clause-traceability.csv":
                    "Clause_ID,Parent_ID,Scope,Component_ID,Interface_IDs,Verification_Strategy\nC01,R01,H1,C,I,Test\n",
            }
            for rel, content in inputs.items():
                target = root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            requirements = root / REQ / "requirements.csv"
            header = "ID,Parent,Stakeholder_needs,Scope,Gate,Profile,Verification_method,Acceptance\n"
            requirements.write_text(header + "R01,N02,N01;N02,H0,H0,P,Test,Criterion\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "primary need"):
                build(root)
            requirements.write_text(header + "R01,N01,N01;N02,H0,H0,P,Test,Criterion\n", encoding="utf-8")
            validation, verification = build(root)
            self.assertEqual(len(validation), 2)
            self.assertEqual(len(verification), 2)
            self.assertTrue(all(row["validation"] == "NOT RUN" for row in validation))
            self.assertEqual(verification[1]["gate"], "H0")
            self.assertEqual(verification[1]["planning_basis"], INHERITED_BASIS)


    def test_revision_requires_clean_tracked_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            tracked = root / "input.csv"
            tracked.write_text("ID,Name\na,b\n", encoding="utf-8")
            subprocess.run(["git", "add", "input.csv"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=Validation Test", "-c",
                            "user.email=validation@example.invalid", "commit", "-qm", "fixture"],
                           cwd=root, check=True)
            commit = clean_checkout_commit(root)
            (root / "untracked.txt").write_text("output", encoding="utf-8")
            self.assertEqual(clean_checkout_commit(root), commit)
            tracked.write_text("ID,Name\na,c\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "differs from HEAD"):
                clean_checkout_commit(root)
            subprocess.run(["git", "add", "input.csv"], cwd=root, check=True)
            with self.assertRaisesRegex(ValueError, "differs from HEAD"):
                clean_checkout_commit(root)

if __name__ == "__main__":
    unittest.main()
