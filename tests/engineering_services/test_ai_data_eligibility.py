# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.policy import review_external_ai_inputs


class AIDataEligibilityTests(unittest.TestCase):
    def setUp(self):
        self.policy = dict(schema="zarc.external-ai-policy/1", tool="fixture-ai",
                           tool_version="v1", locations=["EU"], purposes=["review"],
                           permitted_classes=["PUBLIC", "INTERNAL"], reviewers=["owner"],
                           retention_limit_days=0, training_allowed=False)
        self.request = dict(schema="zarc.external-ai-request/1", tool="fixture-ai",
                            tool_version="v1", location="EU", purpose="review",
                            requester="engineer", retention_days=0, training=False,
                            items=[dict(id="artifact", sha256="a"*64,
                                        classification="INTERNAL", owner="supplier")])
        self.approval = dict(schema="zarc.external-ai-review/1",
                             policy_sha256=sha256_object(self.policy),
                             request_sha256=sha256_object(self.request),
                             reviewer="owner", decision="ALLOW_REVIEW",
                             created_ms=100, expires_ms=200)

    def review(self, *, refresh=True, **kwargs):
        if refresh and self.approval is not None:
            self.approval.update(policy_sha256=sha256_object(self.policy),
                                 request_sha256=sha256_object(self.request))
        args = dict(expected_policy_sha256=sha256_object(self.policy),
                    expected_request_sha256=sha256_object(self.request),
                    expected_approval_sha256=None if self.approval is None else sha256_object(self.approval),
                    now_ms=150)
        return review_external_ai_inputs(self.policy, self.request, self.approval, **{**args, **kwargs})

    def test_permitted_input_preserves_approval_but_no_transfer_authority(self):
        report = self.review()
        self.assertEqual(report["decision"], "ELIGIBLE_FOR_AUTHORIZED_REVIEW")
        self.assertFalse(report["transfer_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["approval"]["reviewer"], "owner")
        self.assertEqual(report["approval_authenticity"], "NOT VERIFIED")
        self.assertEqual(report["report_sha256"], sha256_object(
            {k:v for k,v in report.items() if k != "report_sha256"}))
        report["approval"]["reviewer"] = "changed"
        self.assertEqual(self.review()["approval"]["reviewer"], "owner")

    def test_mixed_classifications_hold_entire_request(self):
        self.request["items"].append(dict(id="restricted", sha256="b"*64,
                                          classification="RESTRICTED", owner="supplier"))
        report = self.review()
        self.assertEqual(report["decision"], "HOLD")
        self.assertEqual([x["eligibility"] for x in report["items"]], ["CANDIDATE", "EXCLUDED"])
        self.assertIn("RESTRICTED_OR_UNALLOCATED_DATA", report["reasons"])
        self.policy["permitted_classes"].append("RESTRICTED")
        with self.assertRaisesRegex(ValueError, "policy"):
            self.review()

    def test_location_purpose_retention_training_and_version(self):
        original = deepcopy(self.request)
        for key, value, reason in (
                ("location", "US", "LOCATION_NOT_PERMITTED"),
                ("purpose", "training", "PURPOSE_NOT_PERMITTED"),
                ("retention_days", 1, "RETENTION_EXCEEDS_POLICY"),
                ("training", True, "TRAINING_NOT_PERMITTED"),
                ("tool_version", "v2", "TOOL_IDENTITY_MISMATCH")):
            self.request = dict(original, **{key:value})
            with self.subTest(key=key):
                self.assertIn(reason, self.review()["reasons"])

    def test_missing_self_and_expired_approval(self):
        self.assertEqual(self.review(now_ms=100)["decision"], "ELIGIBLE_FOR_AUTHORIZED_REVIEW")
        self.assertIn("APPROVAL_NOT_CURRENT", self.review(now_ms=200)["reasons"])
        self.approval["reviewer"] = self.request["requester"]
        self.policy["reviewers"].append(self.request["requester"])
        self.assertIn("REVIEWER_NOT_ALLOCATED", self.review()["reasons"])
        self.approval = None
        self.assertEqual(self.review()["reasons"], ["APPROVAL_MISSING"])

    def test_approval_validity_window_is_half_open(self):
        self.assertEqual(self.review(now_ms=199)["decision"], "ELIGIBLE_FOR_AUTHORIZED_REVIEW")
        self.assertIn("APPROVAL_NOT_CURRENT", self.review(now_ms=200)["reasons"])
        self.assertIn("APPROVAL_NOT_CURRENT", self.review(now_ms=201)["reasons"])
        self.assertIn("APPROVAL_NOT_CURRENT", self.review(now_ms=99)["reasons"])

    def test_changed_request_invalidates_existing_approval(self):
        self.request["items"][0]["sha256"] = "c"*64
        self.assertIn("APPROVAL_SCOPE_MISMATCH", self.review(refresh=False)["reasons"])
        with self.assertRaisesRegex(ValueError, "approval digest"):
            self.review(expected_approval_sha256="0"*64)

    def test_invalid_inputs_and_denied_review(self):
        self.approval["decision"] = "DENY"
        self.assertIn("APPROVAL_DENIED", self.review()["reasons"])
        with self.assertRaisesRegex(ValueError, "policy or request digest"):
            self.review(expected_request_sha256="0"*64)
        self.request["items"].append(deepcopy(self.request["items"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate artifact"):
            self.review()

if __name__ == "__main__":
    unittest.main()
