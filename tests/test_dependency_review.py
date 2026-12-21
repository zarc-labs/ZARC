# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import unittest
from pathlib import Path
from engineering.tooling.dependencies.dependency_review import (
    date, evaluate, main, parse_register, policy_digest, unique_object, write_record)


REGISTER = "| DEP-001 | Example | Tool | MIT | Notice | None | Cited | Lead |"
ITEM = dict(id="DEP-001", version="1", latest="1", owner="Lead", checked="2026-12-01",
            advisories="none-reported", support="supported", license="MIT", source="example.invalid",
            evidence_sha256="a" * 64, distribution="distributed", notice="Example attribution", change="unchanged")
POLICY = {"schema": "zarc.upgrade-policy/1", "id": "UP-1", "version": "3",
          "upgrade_rules": {"patch": "allowed", "minor": "review", "major": "refused"}}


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

    def policy_eval(self, items, policy=POLICY, digest=None, day="2026-12-06"):
        return evaluate(parse_register(REGISTER), items, date(day),
                        upgrade_policy=policy,
                        upgrade_policy_sha256=policy_digest(policy) if digest is None else digest)

    def test_upgrade_policy_assessed_findings(self):
        for latest, klass, rule, phrase in (
                ("2.0.0", "major", "refused", "upgrade refused by approved policy UP-1"),
                ("1.1.0", "minor", "review", "upgrade requires review under approved policy UP-1"),
                ("1.0.1", "patch", "allowed", None)):
            with self.subTest(latest=latest):
                report, _ = self.policy_eval([{**ITEM, "version": "1.0.0", "latest": latest}])
                row = report["dependencies"][0]
                self.assertEqual(row["policy_finding"]["class"], klass)
                self.assertEqual(row["policy_finding"]["rule"], rule)
                self.assertEqual(report["hold"], 1)
                self.assertFalse(report["release_approved"])
                if phrase is None:
                    self.assertNotIn("refused", " ".join(row["reasons"]))
                    self.assertIn("update or change impact review required", row["reasons"])
                else:
                    self.assertIn(phrase, row["reasons"])
        self.assertEqual(report["upgrade_policy"],
                         {"id": "UP-1", "version": "3", "sha256": policy_digest(POLICY)})

    def test_upgrade_policy_regression_and_undeclared_versions(self):
        report, _ = self.policy_eval([{**ITEM, "version": "1.0.0", "latest": "0.9.0"}])
        self.assertIn("version regression not covered by approved policy",
                      report["dependencies"][0]["reasons"])
        report, _ = self.policy_eval([{**ITEM, "version": "1", "latest": "2"}])
        self.assertIn("version class undeclarable under approved policy",
                      report["dependencies"][0]["reasons"])
        report, _ = self.policy_eval([{**ITEM, "version": "1.0.0", "latest": "1.0.0"}])
        self.assertEqual(report["dependencies"][0]["policy_finding"]["class"], "none")

    def test_upgrade_policy_pin_and_shape_refused(self):
        good = policy_digest(POLICY)
        for kwargs in (dict(digest="0" * 64),
                       dict(policy={**POLICY, "schema": "other"}),
                       dict(policy={**POLICY, "upgrade_rules": {"patch": "allowed"}}),
                       dict(policy={**POLICY, "upgrade_rules": {"patch": "allowed", "minor": "review",
                                                                "major": "must"}}),
                       dict(policy={**POLICY, "id": " "})):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.policy_eval([ITEM], **kwargs)
        with self.assertRaises(ValueError):
            evaluate(parse_register(REGISTER), [ITEM], date("2026-12-06"), upgrade_policy=POLICY)

    def test_without_policy_report_shape_is_unchanged(self):
        report, _ = self.evaluate([ITEM])
        self.assertNotIn("upgrade_policy", report)
        self.assertNotIn("policy_finding", report["dependencies"][0])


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
