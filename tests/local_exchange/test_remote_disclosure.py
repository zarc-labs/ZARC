# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.remote_disclosure import authorize_disclosure


def policy():
    return {"schema": "zarc.disclosure-policy/1", "policy_ref": "disclosure-policy-1",
            "permission_register_sha256": "a" * 64, "approved_recipients": ["recipient-1"],
            "approved_operations": ["TRANSFER"], "approved_destinations": ["host-b"],
            "max_age_seconds": 60}


def request(**overrides):
    row = {"schema": "zarc.disclosure-request/1", "request_ref": "request-1",
           "package_sha256": "b" * 64, "recipient_role": "recipient-1", "operation": "VIEW",
           "destination": None, "requested_at": 0, "expires_at": 1000}
    row.update(overrides)
    return row


class RemoteDisclosureTests(unittest.TestCase):
    def authorize(self, row=None, bound=None, bound_policy=None):
        return authorize_disclosure(request() if row is None else row,
                                    policy=policy() if bound_policy is None else bound_policy,
                                    now_ms=10 if bound is None else bound)

    def test_local_view_is_performed_inside_the_boundary(self):
        report = self.authorize()
        self.assertEqual(report["decision"], "AUTHORIZED_LOCAL_VIEW")
        self.assertTrue(report["local_view_permitted"])
        self.assertFalse(report["remote_operation"])
        self.assertFalse(report["remote_egress"])
        self.assertFalse(report["transfer_authority"])
        self.assertEqual(report["network_io"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_remote_operations_default_to_deny(self):
        for operation in ("RETRIEVAL", "TRANSFER", "UPLOAD"):
            with self.subTest(operation=operation):
                report = self.authorize(request(operation=operation, recipient_role="recipient-9",
                                                destination=None),
                                        bound_policy=dict(policy(), approved_operations=[]))
                self.assertEqual(report["decision"], "REFUSED_UNAPPROVED_REMOTE_OPERATION")
                self.assertIn("RECIPIENT_NOT_APPROVED", report["reasons"])
                self.assertIn("REMOTE_OPERATION_NOT_APPROVED", report["reasons"])
                self.assertFalse(report["remote_egress"])

    def test_explicitly_approved_disclosure_is_recorded_not_executed(self):
        report = self.authorize(request(operation="TRANSFER", destination="host-b"))
        self.assertEqual(report["decision"], "AUTHORIZED_REMOTE_DISCLOSURE")
        self.assertTrue(report["permitted"])
        self.assertTrue(report["remote_operation"])
        self.assertFalse(report["local_view_permitted"])
        self.assertFalse(report["remote_egress"])
        self.assertFalse(report["transfer_authority"])
        self.assertFalse(report["upload_authority"])
        self.assertEqual(report["network_io"], "NOT RUN")
        self.assertEqual(len(report["request_sha256"]), 64)

    def test_stale_and_expired_requests_are_refused(self):
        stale = self.authorize(request(requested_at=0), bound=1000)
        self.assertEqual(stale["decision"], "REFUSED_LOCAL_VIEW")
        self.assertIn("REQUEST_STALE", stale["reasons"])
        expired = self.authorize(request(expires_at=10), bound=10)
        self.assertIn("REQUEST_EXPIRED", expired["reasons"])
        self.assertFalse(expired["permitted"])
        with self.assertRaises(ValueError):
            self.authorize(request(requested_at=-1))

    def test_local_view_must_not_carry_a_destination(self):
        report = self.authorize(request(destination="host-b"))
        self.assertEqual(report["decision"], "REFUSED_LOCAL_VIEW")
        self.assertIn("LOCAL_VIEW_MUST_NOT_CARRY_A_DESTINATION", report["reasons"])

    def test_invalid_policy_and_request(self):
        for row in (dict(request(), schema="other"), dict(request(), package_sha256="short"),
                    dict(request(), operation="DOWNLOAD"), dict(request(), requested_at=11),
                    dict(request(), recipient_role=""), dict(request(), expires_at=True)):
            with self.subTest(row=sorted(row)), self.assertRaises(ValueError):
                self.authorize(row)
        for bound in (-1, 1.5, "10"):
            with self.subTest(bound=bound), self.assertRaises(ValueError):
                self.authorize(bound=bound)
        with self.assertRaises(ValueError):
            self.authorize(bound_policy=dict(policy(), approved_operations=["DELETE"]))


if __name__ == "__main__":
    unittest.main()
