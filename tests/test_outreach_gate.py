# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from engineering.tooling.governance.outreach_gate import review


class OutreachReviewTests(unittest.TestCase):
    def setUp(self):
        self.contacts = [dict(id="X1", aliases=["blocked@example.invalid", "alias@example.invalid"]),
                         dict(id="X2", aliases=["second@example.invalid"]),
                         dict(id="X3", aliases=["allowed@example.invalid", "other@example.invalid"])]

    def check(self, recipients, **changes):
        args = dict(contacts=self.contacts, exclusions=["X1", "X2"], recipients=recipients,
                    registry_verified=True, campaign_reviewed=True)
        return review(**{**args, **changes})

    def test_exact_and_alias_exclusions(self):
        for address in ("BLOCKED@example.invalid", " alias@example.invalid ", "second@example.invalid"):
            report = self.check([address])
            self.assertEqual(report["result"], "HOLD")
            self.assertEqual(report["excluded_count"], 1)
            self.assertNotIn("example.invalid", json.dumps(report))

    def test_no_send_authority(self):
        result = self.check(["allowed@example.invalid"])
        self.assertEqual(result["result"], "NO_MATCH_IN_SUPPLIED_REGISTER")
        self.assertFalse(result["send_authority"])

    def test_duplicate_identity_holds(self):
        self.assertEqual(self.check(["allowed@example.invalid", "other@example.invalid"])["duplicate_count"], 1)
        self.assertEqual(self.check(["allowed@example.invalid", "other@example.invalid"])["result"], "HOLD")

    def test_unknown_alias_and_empty_envelope_hold(self):
        for recipients in ([], ["blocked+tag@example.invalid"], ["unknown@example.invalid"]):
            self.assertEqual(self.check(recipients)["result"], "HOLD")

    def test_registry_and_campaign_required(self):
        for changes in (dict(registry_verified=False), dict(campaign_reviewed=None), dict(exclusions=["X1"])):
            self.assertEqual(self.check(["allowed@example.invalid"], **changes)["result"], "HOLD")

    def test_ambiguous_malformed_or_unresolved_refused(self):
        for addresses in (["Name <allowed@example.invalid>"], ["x@y"], ["x\n@example.invalid"]):
            with self.assertRaises(ValueError):
                self.check(addresses)
        with self.assertRaises(ValueError):
            self.check(["allowed@example.invalid"], exclusions=["X1", "UNKNOWN"])
        self.contacts[1]["aliases"].append("alias@example.invalid")
        with self.assertRaises(ValueError):
            self.check(["allowed@example.invalid"])


if __name__ == "__main__":
    unittest.main()
