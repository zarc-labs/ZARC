"""The independent review package must be complete, pinned and published atomically."""
# SPDX-License-Identifier: MIT
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engineering.pipeline import generate_independent_review_pack as review_pack
from engineering.pipeline.generate_independent_review_pack import (
    ARC,
    ROOT,
    architecture_baseline,
    contiguous,
    deliverables,
    inventories,
    pack,
    publish,
    read,
    register_records,
    tracked_tree,
)


class ReviewTableTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)

    def table(self, text):
        (self.root / "table.csv").write_text(text, encoding="utf-8")
        return read(self.root, Path("table.csv"), "ID")

    def test_row_width_and_field_values_are_validated(self):
        self.assertEqual(self.table("ID,Scope\nA,LAB\n"), {"A": {"ID": "A", "Scope": "LAB"}})
        for text, message in (
                ("ID,Scope\nA\n", "row width"),
                ("ID,Scope\nA,LAB,extra\n", "row width"),
                ("ID,ID\nA,A\n", "valid table header"),
                ("ID,\nA,x\n", "valid table header"),
                ("Scope\nLAB\n", "identifier column"),
                ("ID,Scope\n,x\n", "duplicate or empty"),
                ("ID,Scope\nA,x\nA,y\n", "duplicate or empty"),
                ("ID,Scope\n\"A\nB\",x\n", "control character"),
                ("ID,Scope\n", "empty controlled table")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                self.table(text)

    def test_deliverables_carry_the_maturity_each_row_states(self):
        texts = ["| ID | Deliverable | Artefact | Formal maturity |", "| --- | --- | --- | --- |"]
        texts += [f"| ARC-{index:03d} | Deliverable {index} | [doc.md](doc.md) | APPROVED |"
                  for index in range(1, 31)]
        (self.root / ARC / "README.md").parent.mkdir(parents=True)
        (self.root / ARC / "README.md").write_text("\n".join(texts) + "\n", encoding="utf-8")
        docs = deliverables(self.root)
        self.assertEqual(len(docs), 30)
        self.assertEqual({doc["formal_maturity"] for doc in docs}, {"APPROVED"})
        (self.root / ARC / "README.md").write_text("\n".join(texts[:-1]) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "deliverable register incomplete"):
            deliverables(self.root)

    def test_register_records_ignore_textual_mentions(self):
        (self.root / ARC / "23-risks.md").parent.mkdir(parents=True)
        (self.root / ARC / "23-risks.md").write_text(
            "# Risks\n\nSee RISK-001 and RISK-002 for context.\n\n"
            "| RISK-001 | Bounded fixture | M | H | Mitigation |\n\n"
            "RISK-001 is re-mentioned here.\n", encoding="utf-8")
        self.assertEqual(register_records(self.root, "23-risks.md", "RISK"), ["RISK-001"])
        (self.root / ARC / "23-risks.md").write_text(
            "| RISK-001 |  |\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "empty RISK register record"):
            register_records(self.root, "23-risks.md", "RISK")
        (self.root / ARC / "23-risks.md").write_text(
            "| RISK-001 | A |\n| RISK-001 | B |\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate RISK register record"):
            register_records(self.root, "23-risks.md", "RISK")


class ReviewInventoryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / ARC / "adr").mkdir(parents=True)
        (self.root / ARC / "views").mkdir(parents=True)

    def test_numbered_identities_must_be_gapless(self):
        self.assertEqual(contiguous(["001", "002"], "fixture"), None)
        for ids in (["001", "003"], ["002"], ["001", "001"]):
            with self.subTest(ids=ids), self.assertRaisesRegex(ValueError, "incomplete"):
                contiguous(ids, "fixture")

    def test_decisions_and_views_must_be_complete(self):
        for number in (1, 2):
            (self.root / ARC / "adr" / f"ADR-{number:04d}-fixture.md").write_text("x", encoding="utf-8")
            files = self.root / ARC / "views" / f"VIEW-{number:03d}-fixture"
            files.with_suffix(".mmd").write_text("graph", encoding="utf-8")
            files.with_suffix(".svg").write_text("<svg/>", encoding="utf-8")
        decisions, views = inventories(self.root)
        self.assertEqual([path.name for path in decisions],
                         ["ADR-0001-fixture.md", "ADR-0002-fixture.md"])
        self.assertEqual(len(views), 2)
        (self.root / ARC / "views" / "VIEW-002-fixture.svg").unlink()
        with self.assertRaisesRegex(ValueError, "without a diagram"):
            inventories(self.root)
        (self.root / ARC / "views" / "VIEW-002-fixture.svg").write_text("<svg/>", encoding="utf-8")
        (self.root / ARC / "adr" / "ADR-0001-fixture.md").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete architecture decision"):
            inventories(self.root)

    def test_baseline_identity_is_read_from_its_own_record(self):
        (self.root / ARC / "baseline.json").write_text(
            json.dumps({"schema": 1, "architecture_baseline": "9.9.9-draft.2"}), encoding="utf-8")
        self.assertEqual(architecture_baseline(self.root), "9.9.9-draft.2")
        for payload in ({"schema": 2, "architecture_baseline": "x"}, {"schema": 1},
                        {"schema": 1, "architecture_baseline": " "}):
            (self.root / ARC / "baseline.json").write_text(json.dumps(payload), encoding="utf-8")
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, "baseline identity"):
                architecture_baseline(self.root)


class ReviewPackageTests(unittest.TestCase):
    def test_sources_come_from_the_tracked_tree(self):
        record = pack(ROOT)
        tracked = {path for path in tracked_tree(ROOT)
                   if path.startswith((ARC.as_posix() + "/", "docs/requirements/5.0.0/"))}
        self.assertEqual(set(record["source_sha256"]), tracked)
        self.assertEqual(len(record["requirements_and_clauses"]), 426)
        self.assertEqual(record["architecture"],
                         json.loads((ROOT / ARC / "baseline.json").read_text(encoding="utf-8"))["architecture_baseline"])
        self.assertEqual({name: len(rows) for name, rows in record["registers"].items()},
                         {"ADR": 20, "views": 24, "risks": 23, "change_requests": 17,
                          "self_review_findings": 20})
        self.assertTrue(all(row["state"] == "NOT REVIEWED" for rows in record["registers"].values()
                            for row in rows))

    def test_review_package_requires_a_clean_and_unchanged_checkout(self):
        real = subprocess.check_output
        status = []

        def git(command, **kwargs):
            if command[1] == "status":
                return status.pop(0)
            return real(command, **kwargs)

        status[:] = [" M docs/architecture/5.0.0/02-principles.md\n"]
        with (mock.patch.object(review_pack.subprocess, "check_output", side_effect=git),
              self.assertRaisesRegex(ValueError, "clean tracked checkout")):
            pack(ROOT, require_clean=True)
        status[:] = ["", " M docs/architecture/5.0.0/02-principles.md\n"]
        with (mock.patch.object(review_pack.subprocess, "check_output", side_effect=git),
              self.assertRaisesRegex(ValueError, "checkout changed")):
            pack(ROOT, require_clean=True)

    def test_package_is_published_atomically_and_only_once(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        out = folder / "review"
        publish(out, [("review-input.json", "{}\n", "utf-8"), ("review-input.csv", "ID\r\n", "utf-8-sig")])
        self.assertEqual((out / "review-input.json").read_text(encoding="utf-8"), "{}\n")
        self.assertEqual(sorted(path.name for path in out.iterdir()),
                         ["review-input.csv", "review-input.json"])
        self.assertFalse((folder / "review.staging").exists())
        with self.assertRaises(FileExistsError):
            publish(out, [("review-input.json", "{}\n", "utf-8")])
        with self.assertRaises(TypeError):
            publish(folder / "other", [("review-input.json", None, "utf-8")])
        self.assertFalse((folder / "other").exists())
        self.assertFalse((folder / "other.staging").exists())


if __name__ == "__main__":
    unittest.main()
