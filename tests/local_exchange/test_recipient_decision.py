"""Exercise the existing Ed25519 provider with ephemeral development keys."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.local_exchange.recipient_decision import (
    prepare_decision, sign_decision, verify_decision, verify_decision_files,
)
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.trust import openssl


class RecipientDecisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.private = self.root / "private.pem"
        self.public = self.root / "public.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", self.private)
        openssl("pkey", "-in", self.private, "-pubout", "-out", self.public)
        self.pem = self.public.read_bytes()
        self.review = {
            "schema": "synthetic.one-to-many-recipient-review/1",
            "recipient_id": "OEM-B",
            "configuration_id": "CFG-DEMO-SUV",
            "review_checks": "PASS",
            "review_required": True,
            "source_record_sha256": "a" * 64,
            "source_manifest_sha256": "b" * 64,
            "profile_sha256": "c" * 64,
            "reference_equivalence": "MATCHED LOCAL SYNTHETIC SOURCE",
            "recipient_decision": "NOT_RECORDED",
            "acceptance": "NOT RUN",
            "conformance": "C0",
        }
        self.context = {
            "trusted_key_sha256": sha256_bytes(self.pem),
            "expected_recipient": "OEM-B",
            "expected_reviewer": "REVIEWER-B",
            "expected_review_sha256": sha256_object(self.review),
            "review": self.review,
        }

    def prepare(self, action="RETEST_REQUIRED"):
        return prepare_decision(
            self.review, expected_recipient="OEM-B", reviewer_id="REVIEWER-B",
            action=action, rationale="Declared limit exceeded; review required.")

    def test_signed_review_action_and_file_verification(self):
        decision = self.prepare()
        data = canonical_bytes(decision)
        signature = sign_decision(decision, self.private)
        result = verify_decision(data, signature, self.pem, **self.context)
        self.assertEqual(result["signature"], "PASS")
        self.assertEqual(result["decision"]["action"], "RETEST_REQUIRED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["independent_organization"], "NOT VERIFIED")
        record_path, signature_path = self.root / "decision.json", self.root / "decision.sig"
        record_path.write_bytes(data)
        signature_path.write_bytes(signature)
        self.assertEqual(verify_decision_files(record_path, signature_path, self.public,
                                               **self.context), result)

    def test_wrong_trust_scope_and_modified_record_refused(self):
        decision = self.prepare()
        data = canonical_bytes(decision)
        signature = sign_decision(decision, self.private)
        for override in (
            {"trusted_key_sha256": "0" * 64}, {"expected_recipient": "OEM-A"},
            {"expected_reviewer": "REVIEWER-A"}, {"expected_review_sha256": "0" * 64},
        ):
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    verify_decision(data, signature, self.pem, **{**self.context, **override})
        with self.assertRaises(ValueError):
            verify_decision(data + b" ", signature, self.pem, **self.context)

    def test_even_valid_signature_cannot_record_product_acceptance(self):
        decision = self.prepare()
        decision["acceptance"] = "ACCEPTED"
        signature = sign_decision(decision, self.private)
        with self.assertRaisesRegex(ValueError, "expected review scope"):
            verify_decision(canonical_bytes(decision), signature, self.pem, **self.context)

    def test_unresolved_or_unverified_review_cannot_complete(self):
        with self.assertRaisesRegex(ValueError, "cannot be completed"):
            self.prepare("REVIEW_COMPLETE_SYNTHETIC")
        review = copy.deepcopy(self.review)
        review["review_required"] = False
        review["reference_equivalence"] = "NOT INDEPENDENTLY VERIFIED"
        with self.assertRaisesRegex(ValueError, "cannot be completed"):
            prepare_decision(review, expected_recipient="OEM-B", reviewer_id="REVIEWER-B",
                             action="REVIEW_COMPLETE_SYNTHETIC", rationale="Unverified.")
        review["reference_equivalence"] = "MATCHED LOCAL SYNTHETIC SOURCE"
        result = prepare_decision(review, expected_recipient="OEM-B", reviewer_id="REVIEWER-B",
                                  action="REVIEW_COMPLETE_SYNTHETIC", rationale="Local review complete.")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_automatic_or_product_action_refused(self):
        for action in ("ACCEPTED", "PASS", "", None):
            with self.subTest(action=action):
                with self.assertRaisesRegex(ValueError, "unsupported"):
                    self.prepare(action)


if __name__ == "__main__":
    unittest.main()
