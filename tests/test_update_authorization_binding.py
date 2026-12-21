# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.services.update_authorization_binding import bind_update_authorization

_UNSET = object()


def policy():
    return {"schema": "zarc.update-authorization-policy/1", "policy_ref": "update-policy-1",
            "qualification_policy_sha256": "a" * 64, "unit": "vehicle-1", "hardware": "board-a",
            "configuration_sha256": "b" * 64, "campaign_classifications": ["safety-related"],
            "max_age_seconds": 3600}


def binding(**overrides):
    row = {"schema": "zarc.update-authorization/1", "authorization_ref": "authorization-1",
           "authorization_sha256": "c" * 64, "release_record_sha256": "d" * 64,
           "campaign_classification": "safety-related", "unit": "vehicle-1", "hardware": "board-a",
           "configuration_sha256": "b" * 64, "authorized_at": 0, "expires_at": 10_000,
           "recovery_disposition": "CONTROLLED", "accountable_role": "release-owner"}
    row.update(overrides)
    return row


def qualification(**overrides):
    row = {"schema": "zarc.update-qualification-result/1", "policy_sha256": "a" * 64,
           "challenge": "e" * 64, "records": {"custody": "f" * 64}, "health_state": "HEALTH_ACCEPTED",
           "review_decision": "APPROVE", "physical_activation_authority": False,
           "acceptance": "NOT RUN"}
    row.update(overrides)
    return row


class UpdateAuthorizationBindingTests(unittest.TestCase):
    def bind(self, row=_UNSET, bound=None, qualification_row=None):
        return bind_update_authorization(binding() if row is _UNSET else row,
                                         qualification() if qualification_row is None else qualification_row,
                                         policy=policy(), now_ms=1000 if bound is None else bound)

    def test_missing_authorization_is_reported_not_assumed(self):
        report = self.bind(None)
        self.assertEqual(report["state"], "MISSING_AUTHORIZATION")
        self.assertIsNone(report["authorization_ref"])
        self.assertFalse(report["physical_activation_authority"])
        self.assertEqual(report["platform_type_approval"], "NOT CLAIMED")
        self.assertEqual(report["regulatory_applicability"], "ZARC-ADOPT-027")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_accepted_update_requires_controlled_recovery(self):
        self.assertEqual(self.bind()["state"], "ACCEPTED_UPDATE_WITH_CONTROLLED_RECOVERY")
        for disposition in ("REFUSED", "UNAVAILABLE"):
            with self.subTest(disposition=disposition):
                report = self.bind(binding(recovery_disposition=disposition))
                self.assertEqual(report["state"], "RECOVERY_UNCONTROLLED")
                self.assertEqual(report["recovery_disposition"], disposition)

    def test_installed_but_unaccepted_states(self):
        for health, decision in (("HEALTH_PENDING", "REJECT"), ("HEALTH_UNAVAILABLE", "REJECT"),
                                 ("HEALTH_ACCEPTED", "REJECT"), ("HEALTH_PENDING", "APPROVE")):
            with self.subTest(health=health, decision=decision):
                report = self.bind(qualification_row=qualification(health_state=health,
                                                                   review_decision=decision))
                self.assertEqual(report["state"], "INSTALLED_UNACCEPTED")
        report = self.bind(qualification_row=qualification(health_state="HEALTH_FAILED",
                                                           review_decision="REJECT"))
        self.assertEqual(report["state"], "REFUSED_HEALTH_FAILED")

    def test_expired_and_unclassified_authorizations(self):
        expired = self.bind(bound=10_000)
        self.assertEqual(expired["state"], "AUTHORIZATION_EXPIRED")
        self.assertEqual(expired["authorization_age_seconds"], 10_000)
        self.assertEqual(self.bind(binding(campaign_classification="non-safety"))["state"],
                         "REFUSED_CAMPAIGN_CLASSIFICATION")
        with self.assertRaises(ValueError):
            self.bind(binding(authorized_at=1001))

    def test_configuration_and_qualification_must_be_bound(self):
        for row in (binding(unit="vehicle-2"), binding(hardware="board-b"),
                    binding(configuration_sha256="0" * 64), binding(recovery_disposition="MAYBE"),
                    binding(accountable_role=""), dict(binding(), schema="other"),
                    dict(binding(), authorization_sha256="short")):
            with self.subTest(row=sorted(row)), self.assertRaises(ValueError):
                self.bind(row)
        for row in (qualification(policy_sha256="0" * 64),
                    qualification(physical_activation_authority=True),
                    qualification(acceptance="ACCEPTED"),
                    qualification(health_state="HEALTH_UNKNOWN"),
                    qualification(schema="other")):
            with self.subTest(row=sorted(row)), self.assertRaises(ValueError):
                self.bind(qualification_row=row)
        with self.assertRaises(ValueError):
            bind_update_authorization(None, qualification(), policy=dict(policy(), unit=""),
                                      now_ms=1000)


if __name__ == "__main__":
    unittest.main()
