"""Validate generated need and qualification planning coverage."""
# SPDX-License-Identifier: MIT
import tempfile
from pathlib import Path
import unittest

from tools.generate_validation_plan import ROOT, build, read


class ValidationPlanTests(unittest.TestCase):
    def test_inventory_and_clause_boundaries(self):
        validation, verification = build(ROOT)
        self.assertEqual(len(validation), 54)
        self.assertEqual(len(verification), 426)
        self.assertEqual(len({r["id"] for r in verification}), 426)
        self.assertTrue(all(r["execution"] == "NOT RUN" for r in verification))
        self.assertTrue(all(r["semantic_coverage"] == "NOT ASSESSED" for r in validation))
        self.assertEqual(sum(bool(r["parent_id"]) for r in verification), 46)
        self.assertTrue(all(not r["gate"] for r in verification if r["parent_id"]))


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
