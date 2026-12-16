# SPDX-License-Identifier: Apache-2.0
"""Local synthetic preparation only: exercise review-to-decision composition."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.one_to_many import FIXTURES, PROFILES, _profiles, run_demo
from engineering.local_exchange.recipient_review import review_against_workspace, review_record
from engineering.local_exchange.recipient_decision import prepare_decision, sign_decision, verify_decision
from engineering.local_exchange.serialization import canonical_bytes, load_json, sha256_bytes, sha256_object
from engineering.services.trust import openssl


class H1CandidateRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.workspace = FIXTURES / "supplier-workspace"
        self.summary = run_demo(self.workspace, PROFILES,
                                FIXTURES / "cases" / "H0-03.json")["evidence"]["record"]
        self.profiles = {p["recipient_id"]: p for p in _profiles(load_json(PROFILES))}
        self.records = {e["record"]["recipient_id"]: e for e in self.summary["recipient_records"]}
        self.source = self.summary["source_manifest_sha256"]

    def review(self, recipient):
        envelope = self.records[recipient]
        return review_against_workspace(envelope, self.profiles[recipient],
                                        envelope["record_sha256"], self.source, self.workspace)

    def test_scoped_three_action_rehearsal(self):
        before = copy.deepcopy(self.summary)
        self.assertEqual(self.summary["h0_impact"]["invalidated_evidence"], ["EVD-CHARGE-001"])
        self.assertEqual(self.summary["h0_impact"]["held_evidence"], ["EVD-COMMS-001"])
        with TemporaryDirectory() as temp:
            private = Path(temp) / "key.pem"
            public = Path(temp) / "public.pem"
            openssl("genpkey", "-algorithm", "ED25519", "-out", private)
            openssl("pkey", "-in", private, "-pubout", "-out", public)
            pem = public.read_bytes()
            for recipient, action, required in (
                ("OEM-A", "REVIEW_COMPLETE_SYNTHETIC", False),
                ("OEM-B", "RETEST_REQUIRED", True),
                ("OEM-C", "DEFERRED", False),
            ):
                with self.subTest(recipient=recipient):
                    review = self.review(recipient)
                    self.assertEqual(review["review_required"], required)
                    self.assertTrue(review["source_unchanged"])
                    self.assertEqual(review["network_attempts"], 0)
                    decision = prepare_decision(review, expected_recipient=recipient,
                                reviewer_id="SYNTHETIC-REVIEWER", action=action,
                                rationale="Local fixture rehearsal; no external authority.")
                    data = canonical_bytes(decision)
                    signature = sign_decision(decision, private)
                    result = verify_decision(data, signature, pem,
                               trusted_key_sha256=sha256_bytes(pem),
                               expected_recipient=recipient, expected_reviewer="SYNTHETIC-REVIEWER",
                               expected_review_sha256=sha256_object(review), review=review)
                    self.assertEqual(result["signature"], "PASS")
                    self.assertEqual(result["decision"]["action"], action)
                    self.assertEqual(result["independent_organization"], "NOT VERIFIED")
                    self.assertEqual(result["acceptance"], "NOT RUN")
                    self.assertEqual(result["conformance"], "C0")
                    self.assertEqual(review["recipient_decision"], "NOT_RECORDED")
        self.assertEqual(self.summary, before)

    def test_refusal_precedes_decision(self):
        original = self.records["OEM-B"]
        changed = copy.deepcopy(original)
        changed["record"]["engine_version"] = "changed"
        changed["record_sha256"] = sha256_object(changed["record"])
        with self.assertRaisesRegex(ValueError, "expected pin"):
            review_record(changed, self.profiles["OEM-B"], original["record_sha256"], self.source)
        review = self.review("OEM-B")
        for action in ("REVIEW_COMPLETE_SYNTHETIC", "ACCEPTED"):
            with self.assertRaises(ValueError):
                prepare_decision(review, expected_recipient="OEM-B", reviewer_id="SYNTHETIC-REVIEWER",
                                 action=action, rationale="Refusal regression.")


if __name__ == "__main__":
    unittest.main()
