"""Hardware-free anti-capture ballot regression tests."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.governance.committee_ballot import Seat, evaluate_ballot


def seat(identity, org, group=None, affiliations=None, recused=False):
    return Seat(identity, org, group or org, affiliations or (org,), recused)


class CommitteeBallotTests(unittest.TestCase):
    def setUp(self):
        self.roster = [seat("a1", "sponsor"), seat("a2", "sponsor"),
                       seat("b1", "supplier"), seat("c1", "recipient")]

    def test_sponsor_multiple_seats_cannot_approve(self):
        result = evaluate_ballot(self.roster, {"a1": "YES", "a2": "YES"})
        self.assertEqual(result["affirmative_count"], 1)
        self.assertEqual(result["result"], "HOLD")
        self.assertIn("QUORUM_NOT_MET", result["reasons"])

    def test_non_voting_seats_are_disclosed(self):
        """A seat that never submitted must be visible, not silently dropped."""
        result = evaluate_ballot(self.roster, {"a1": "YES", "b1": "YES", "c1": "YES"})
        self.assertEqual(result["non_voting_seats"], ["a2"])
        self.assertEqual(result["non_voting_groups"], ["sponsor"])
        self.assertEqual(result["groups_without_ballot"], [])
        self.assertEqual(result["seats_total"], 4)
        self.assertEqual(result["seats_submitted"], 3)
        # One ballot carried the whole sponsor group; the record says so.
        self.assertEqual(result["group_votes"]["sponsor"], "YES")

    def test_eligible_group_without_any_ballot_is_held(self):
        roster = [seat("a1", "sponsor"), seat("b1", "supplier"),
                  seat("c1", "recipient"), seat("d1", "developer"),
                  seat("e1", "partner")]
        result = evaluate_ballot(roster, {"a1": "YES", "b1": "YES", "c1": "YES",
                                          "d1": "ABSTAIN"})
        self.assertEqual(result["groups_without_ballot"], ["partner"])
        self.assertEqual(result["non_voting_seats"], ["e1"])
        self.assertIn("ELIGIBLE_GROUP_WITHOUT_BALLOT", result["reasons"])
        self.assertEqual(result["result"], "HOLD")

    def test_recused_group_seats_are_not_non_voting(self):
        roster = self.roster + [seat("z1", "auditor", recused=True)]
        result = evaluate_ballot(roster, {"a1": "YES", "b1": "YES", "c1": "YES"})
        self.assertEqual(result["recused_groups"], ["auditor"])
        self.assertNotIn("z1", result["non_voting_seats"])
        self.assertEqual(result["non_voting_seats"], ["a2"])

    def test_independent_majority_and_quorum(self):
        result = evaluate_ballot(self.roster, {"a1": "YES", "a2": "YES",
                                               "b1": "YES", "c1": "NO"})
        self.assertEqual(result["result"], "RULE_SATISFIED")
        self.assertEqual(result["affirmative_count"], 2)
        self.assertFalse(result["authorization_verified"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_conflicting_seats_hold(self):
        result = evaluate_ballot(self.roster, {"a1": "YES", "a2": "NO",
                                               "b1": "YES", "c1": "YES"})
        self.assertIn("CONFLICTING_GROUP_BALLOTS", result["reasons"])
        self.assertEqual(result["result"], "HOLD")

    def test_recusal_cannot_be_bypassed_by_second_seat(self):
        roster = self.roster + [seat("a3", "sponsor", recused=True)]
        result = evaluate_ballot(roster, {"b1": "YES", "c1": "YES"})
        self.assertEqual(result["recused_groups"], ["sponsor"])
        self.assertEqual(result["result"], "HOLD")
        with self.assertRaises(ValueError):
            evaluate_ballot(roster, {"a1": "YES"})

    def test_shared_affiliation_cannot_be_split(self):
        with self.assertRaisesRegex(ValueError, "shared affiliation"):
            evaluate_ballot([seat("a1", "parent"),
                             seat("a2", "subsidiary", affiliations=("subsidiary", "parent"))], {})
        roster = [seat("a1", "parent"),
                  seat("a2", "subsidiary", "parent", ("subsidiary", "parent")),
                  seat("b1", "supplier"), seat("c1", "recipient")]
        result = evaluate_ballot(roster, {"a1": "YES", "a2": "YES",
                                         "b1": "NO", "c1": "ABSTAIN"})
        self.assertEqual(result["affirmative_count"], 1)
        self.assertEqual(result["result"], "HOLD")

    def test_abstention_counts_only_for_quorum(self):
        result = evaluate_ballot(self.roster, {"a1": "YES", "b1": "ABSTAIN", "c1": "NO"})
        self.assertEqual(len(result["group_votes"]), 3)
        self.assertEqual(result["reasons"], ["APPROVAL_THRESHOLD_NOT_MET"])

    def test_missing_and_invalid_records(self):
        for ballots in ({"missing": "YES"}, {"a1": "MAYBE"}, {"a1": True}):
            with self.subTest(ballots=ballots), self.assertRaises(ValueError):
                evaluate_ballot(self.roster, ballots)
        with self.assertRaises(ValueError):
            evaluate_ballot(self.roster + [self.roster[0]], {})
        with self.assertRaises(ValueError):
            Seat("a1", "sponsor", "sponsor", (), False)

    def test_four_groups_require_three_affirmative(self):
        roster = self.roster + [seat("d1", "developer")]
        result = evaluate_ballot(roster, {"a1": "YES", "b1": "YES", "c1": "NO", "d1": "ABSTAIN"})
        self.assertEqual(result["affirmative_required"], 3)
        self.assertEqual(result["result"], "HOLD")

if __name__ == "__main__":
    unittest.main()
