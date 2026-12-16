# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import unittest
from pathlib import Path
from engineering.tooling.dependencies.dependency_review import date, evaluate, main, parse_register, unique_object, write_record


REGISTER = "| DEP-001 | Example | Tool | MIT | Notice | None | Cited | Lead |"
ITEM = dict(id="DEP-001", version="1", latest="1", owner="Lead", checked="2026-12-01",
            advisories="none-reported", support="supported", license="MIT", source="example.invalid",
            evidence_sha256="a" * 64, distribution="distributed", notice="Example attribution", change="unchanged")


class DependencyReviewTests(unittest.TestCase):
    def evaluate(self, items, day="2026-12-06"):
        return evaluate(parse_register(REGISTER), items, date(day))

    def test_present_is_not_approval(self):
        report, notice = self.evaluate([ITEM])
        self.assertEqual(report["hold"], 0)
        self.assertFalse(report["release_approved"])
        self.assertIn("Example attribution", notice)

    def test_missing_and_expired(self):
        for items, day in (([], "2026-12-06"), ([ITEM], "2026-12-31")):
            report, notice = self.evaluate(items, day)
            self.assertEqual(report["hold"], 1)
            self.assertNotIn("Example attribution", notice)

    def test_changes_and_unknowns_held(self):
        for patch in (dict(latest="2"), dict(change="unknown"), dict(advisories="open"),
                      dict(support="ended"), dict(license="BSD"), dict(distribution="unknown"),
                      dict(notice=""), dict(owner="Other")):
            with self.subTest(patch=patch):
                report, notice = self.evaluate([{**ITEM, **patch}])
                self.assertEqual(report["hold"], 1)
                self.assertNotIn("Example attribution", notice)

    def test_non_distributed_excluded(self):
        report, notice = self.evaluate([{**ITEM, "distribution": "not-distributed", "notice": ""}])
        self.assertEqual(report["hold"], 0)
        self.assertNotIn("Example attribution", notice)

    def test_malformed_refused(self):
        for items in ([ITEM, ITEM], [{**ITEM, "id": "DEP-999"}], [{**ITEM, "checked": "2027-01-01"}],
                      [{**ITEM, "evidence_sha256": "bad"}], [{**ITEM, "version": None}], [{**ITEM, "extra": 1}]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                self.evaluate(items)
        with self.assertRaises(ValueError):
            parse_register(REGISTER + "\n" + REGISTER)
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique_object)


class DependencyReviewSnapshotTests(unittest.TestCase):
    def test_existing_outputs_are_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            register, inventory = root / "register.md", root / "inventory.json"
            register.write_text(REGISTER + "\n", encoding="utf-8")
            inventory.write_text(json.dumps([ITEM]), encoding="utf-8")
            report, notice = root / "report.json", root / "notice.txt"
            args = ["--register", str(register), "--inventory", str(inventory),
                    "--as-of", "2026-12-06", "--report", str(report), "--notice", str(notice)]
            for existing, other in ((report, notice), (notice, report)):
                existing.write_text("previous review\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "existing review record preserved"):
                    main(args)
                self.assertEqual(existing.read_text(encoding="utf-8"), "previous review\n")
                self.assertFalse(other.exists())
                with self.assertRaisesRegex(ValueError, "existing review record preserved"):
                    write_record(existing, "replacement")
                self.assertEqual(existing.read_text(encoding="utf-8"), "previous review\n")
                existing.unlink()
            self.assertEqual(main(args), 0)
            self.assertFalse(json.loads(report.read_text(encoding="utf-8"))["release_approved"])
            self.assertIn("Example attribution", notice.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
