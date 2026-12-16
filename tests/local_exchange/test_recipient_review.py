"""Synthetic importer negative and positive checks."""
# SPDX-License-Identifier: Apache-2.0
import copy
import shutil
import tempfile
import unittest
from pathlib import Path

from engineering.local_exchange.one_to_many import FIXTURES, PROFILES, _profiles, run_demo
from engineering.local_exchange.recipient_review import review_against_workspace, review_record
from engineering.local_exchange.serialization import load_json, sha256_object


class RecipientReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        summary = run_demo(FIXTURES / "supplier-workspace", PROFILES,
                           FIXTURES / "cases" / "H0-03.json")["evidence"]["record"]
        cls.profiles = {p["recipient_id"]: p for p in _profiles(load_json(PROFILES))}
        cls.records = {e["record"]["recipient_id"]: e for e in summary["recipient_records"]}
        cls.source = summary["source_manifest_sha256"]

    def review(self, envelope, recipient="OEM-B", pin=None, source=None):
        return review_record(envelope, self.profiles[recipient],
                             pin or envelope["record_sha256"], source or self.source)

    def test_correct_recipient_flags_failed_comparison(self):
        result = self.review(self.records["OEM-B"])
        self.assertEqual(result["review_checks"], "PASS")
        self.assertTrue(result["review_required"])
        self.assertEqual(result["recipient_decision"], "NOT_RECORDED")
        self.assertEqual(result["source_authentication"], "NOT VERIFIED")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_wrong_recipient_or_source_refused(self):
        with self.assertRaisesRegex(ValueError, "scope mismatch"):
            self.review(self.records["OEM-B"], recipient="OEM-A")
        with self.assertRaisesRegex(ValueError, "scope mismatch"):
            self.review(self.records["OEM-B"], source="0" * 64)

    def test_resealed_change_refused_by_expected_pin(self):
        original = self.records["OEM-B"]
        altered = copy.deepcopy(original)
        altered["record"]["engine_version"] = "altered"
        altered["record_sha256"] = sha256_object(altered["record"])
        with self.assertRaisesRegex(ValueError, "expected pin"):
            self.review(altered, pin=original["record_sha256"])

    def test_resealed_false_verdict_refused(self):
        altered = copy.deepcopy(self.records["OEM-B"])
        observation = altered["record"]["checks"][0]["observation"]
        observation["record"]["result"] = "PASS"
        observation["record_sha256"] = sha256_object(observation["record"])
        altered["record_sha256"] = sha256_object(altered["record"])
        with self.assertRaisesRegex(ValueError, "contradicts limit"):
            self.review(altered)

    def test_producer_cannot_self_accept(self):
        altered = copy.deepcopy(self.records["OEM-B"])
        altered["record"]["recipient_decision"] = "ACCEPTED"
        altered["record_sha256"] = sha256_object(altered["record"])
        with self.assertRaisesRegex(ValueError, "cannot record"):
            self.review(altered)

    def test_unexpected_disclosed_field_refused(self):
        altered = copy.deepcopy(self.records["OEM-B"])
        altered["record"]["supplier_cost"] = 412.5
        altered["record_sha256"] = sha256_object(altered["record"])
        with self.assertRaisesRegex(ValueError, "unexpected recipient"):
            self.review(altered)

    def test_source_backed_review_for_every_recipient(self):
        for recipient, envelope in self.records.items():
            with self.subTest(recipient=recipient):
                result = review_against_workspace(
                    envelope, self.profiles[recipient], envelope["record_sha256"],
                    self.source, FIXTURES / "supplier-workspace")
                self.assertEqual(result["reference_equivalence"], "MATCHED LOCAL SYNTHETIC SOURCE")
                self.assertTrue(result["source_unchanged"])
                self.assertEqual(result["network_attempts"], 0)
                self.assertEqual(result["acceptance"], "NOT RUN")

    def test_resealed_but_source_inconsistent_value_refused(self):
        envelope = copy.deepcopy(self.records["OEM-B"])
        observation = envelope["record"]["checks"][0]["observation"]
        observation["record"]["observed"] = 280
        observation["record_sha256"] = sha256_object(observation["record"])
        envelope["record_sha256"] = sha256_object(envelope["record"])
        # Correct relative to the recipient limit, but inconsistent with source.
        self.assertEqual(self.review(envelope)["review_checks"], "PASS")
        with self.assertRaisesRegex(ValueError, "differs from local source"):
            review_against_workspace(envelope, self.profiles["OEM-B"],
                                     envelope["record_sha256"], self.source,
                                     FIXTURES / "supplier-workspace")

    def test_local_source_tampering_refused(self):
        envelope = self.records["OEM-B"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            shutil.copytree(FIXTURES / "supplier-workspace", root)
            changed = root / "inventory.rev2.json"
            changed.write_bytes(changed.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "local source validation failed"):
                review_against_workspace(envelope, self.profiles["OEM-B"],
                                         envelope["record_sha256"], self.source, root)


if __name__ == "__main__":
    unittest.main()
