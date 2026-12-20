"""Unit checks for the native evidence review adapter; no native execution."""
# SPDX-License-Identifier: Apache-2.0
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.local_exchange.native_recipient_review import review_vehicle_delivery, validate_profiles
from engineering.local_exchange.serialization import load_json, sha256_file, sha256_object
from engineering.simulation.provider import ROLES, VARIANTS

PROFILES = Path(__file__).resolve().parents[2] / "tests/fixtures/local-engineering/native-recipient-profiles.json"


class NativeRecipientReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bundle = Path(self.temp.name)
        (self.bundle / "manifest.json").write_text("unit fixture only", encoding="utf-8")
        self.digest = sha256_file(self.bundle / "manifest.json")
        self.data = {"source_commit": "a" * 40, "integrity": "PASS", "environment": "SIL",
                     "acceptance": "NOT RUN", "scenario": "DEMO-LIGHT-001", "impact": {},
                     "variants": {}}
        for variant, duty in VARIANTS.items():
            runs = {}
            for run in ("first", "second"):
                runs[run] = {
                    "body": {"sha256": sha256_object([variant, run, "body"]),
                             "events": [{"sequence": i, "button": i == 1, "duty": duty if i == 1 else 0}
                                        for i in range(3)]},
                    "gateway": {"sha256": sha256_object([variant, run, "gateway"]),
                                "markers": ["ZARC-VEH REJECT gateway malformed"]},
                }
            self.data["variants"][variant] = {
                "runs": runs, "elfs": {role: sha256_object([role, variant if role == "body" else "same"])
                                     for role in ROLES}}
        # The real envelope verification is separately tested by BundleTests.
        # This test injects verified-presentation-shaped synthetic input.

    def review(self, expected="a" * 40):
        with patch("engineering.local_exchange.native_recipient_review.presentation",
                   return_value=self.data) as verifier:
            report = review_vehicle_delivery(self.bundle, self.digest, PROFILES, expected)
            verifier.assert_called_once_with(self.bundle, self.digest)
            return report

    def test_recipient_regression_and_scope(self):
        envelope = self.review()
        record = envelope["record"]
        self.assertEqual(envelope["record_sha256"], sha256_object(record))
        self.assertEqual(record["changed_image_roles"], ["body"])
        self.assertEqual(record["unchanged_image_hash_roles"], ["sensor", "gateway", "observer"])
        self.assertEqual(record["recipient_review_comparisons"], 36)
        self.assertFalse(record["reuse_authorized"])
        self.assertEqual(record["mandatory_native_tests_skipped"], 0)
        recipients = [e["record"] for e in record["recipients"]]
        self.assertEqual([r["baseline"]["result"] for r in recipients], ["PASS"] * 3)
        self.assertEqual([r["revised"]["result"] for r in recipients], ["PASS", "FAIL", "PASS"])
        self.assertEqual([r["regression_detected"] for r in recipients], [False, True, False])
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["native_execution_by_importer"], "NOT RUN")
        self.assertEqual(record["cost_savings"], "NOT MEASURED")

    def test_wrong_revision_and_unchanged_body_refused(self):
        with self.assertRaisesRegex(ValueError, "source revision"):
            self.review("b" * 40)
        self.data["variants"]["revised"]["elfs"]["body"] = self.data["variants"]["baseline"]["elfs"]["body"]
        with self.assertRaisesRegex(ValueError, "release artifact"):
            self.review()

    def test_profiles_refuse_duplicates_and_noninteger_limits(self):
        for field, value in (("recipient_id", "OEM-A"), ("minimum_command_percent", True)):
            profiles = copy.deepcopy(load_json(PROFILES))
            profiles["profiles"][1][field] = value
            with self.assertRaises(ValueError):
                validate_profiles(profiles)

    def test_verifier_refusal_propagates(self):
        with patch("engineering.local_exchange.native_recipient_review.presentation",
                   side_effect=ValueError("trusted manifest digest mismatch")):
            with self.assertRaisesRegex(ValueError, "trusted manifest"):
                review_vehicle_delivery(self.bundle, self.digest, PROFILES, "a" * 40)


if __name__ == "__main__":
    unittest.main()
