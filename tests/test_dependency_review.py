import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from engineering.tooling.dependencies.dependency_review import date, evaluate, main, parse_register, unique_object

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
    def test_existing_review_snapshot_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "register.md").write_text(REGISTER + "\n", encoding="utf-8")
            (root / "inventory.json").write_text(json.dumps([ITEM]), encoding="utf-8")
            report, notice = root / "report.json", root / "notice.txt"
            report.write_text("previous review\n", encoding="utf-8")

            def run():
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    return main(["--register", str(root / "register.md"),
                                 "--inventory", str(root / "inventory.json"),
                                 "--as-of", "2026-12-06", "--report", str(report),
                                 "--notice", str(notice)])

            with self.assertRaisesRegex(ValueError, "existing review record preserved"):
                run()
            self.assertEqual(report.read_text(encoding="utf-8"), "previous review\n")
            self.assertFalse(notice.exists())
            report.unlink()
            self.assertEqual(run(), 0)
            self.assertIn("release_approved", json.loads(report.read_text(encoding="utf-8")))
            self.assertIn("Example attribution", notice.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
