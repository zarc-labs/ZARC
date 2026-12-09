import json
import unittest
from engineering.tooling.dependencies.dependency_review import date, evaluate, parse_register, unique_object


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


if __name__ == "__main__":
    unittest.main()
