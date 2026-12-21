# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded debug/recovery conflict-policy reference
(ZARC-ASR-011).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. Joint risk acceptance sign-off, the security review and approved
supply-chain provenance verification (ZARC-VER-003) remain external and are
asserted NOT RUN / NOT VERIFIED, never claimed.
"""
import unittest

from engineering.services.debug_recovery_policy import (
    DebugRecoveryPolicy, DebugRecoveryRejection)


def build():
    return DebugRecoveryPolicy(
        owner="security-owner",
        domains={
            "domain-a": {"debug": ["debug-access", "trace"],
                         "recovery": ["reset"]},
            "domain-b": {"debug": ["patch"], "recovery": ["limp-home"]},
        })


class DebugRecoveryPolicyTests(unittest.TestCase):
    def test_conflicting_enable_without_acceptance_refused(self):
        policy = build()
        with self.assertRaises(DebugRecoveryRejection):
            policy.enable_debug_stage("domain-a", "debug-access", actor="dev")

    def test_owner_acceptance_unblocks_conflicting_enable(self):
        policy = build()
        accepted = policy.record_joint_risk_acceptance(
            "domain-a", "debug-access", actor="security-owner",
            rationale="synthetic bounded fixture rationale")
        self.assertEqual(accepted["joint_risk_acceptance"], "RECORDED_NOT_SIGNED_OFF")
        self.assertFalse(accepted["authority_granted"])
        result = policy.enable_debug_stage("domain-a", "debug-access", actor="dev")
        self.assertEqual(result["conflicting_recovery_stages"], ["reset"])
        self.assertEqual(result["joint_risk_acceptance"], "RECORDED")

    def test_acceptance_by_non_owner_refused(self):
        policy = build()
        with self.assertRaises(DebugRecoveryRejection):
            policy.record_joint_risk_acceptance(
                "domain-a", "debug-access", actor="dev", rationale="not the owner")

    def test_non_conflicting_enable_allowed(self):
        policy = build()
        result = policy.enable_debug_stage("domain-a", "trace", actor="dev")
        self.assertEqual(result["conflicting_recovery_stages"], [])
        self.assertEqual(result["joint_risk_acceptance"], "NOT_REQUIRED")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_undeclared_domain_and_stage_refused(self):
        policy = build()
        with self.assertRaises(DebugRecoveryRejection):
            policy.enable_debug_stage("domain-z", "trace", actor="dev")
        with self.assertRaises(DebugRecoveryRejection):
            policy.enable_debug_stage("domain-b", "jtag", actor="dev")

    def test_malformed_declarations_refused(self):
        with self.assertRaises(DebugRecoveryRejection):
            DebugRecoveryPolicy(owner="security-owner", domains={})
        with self.assertRaises(DebugRecoveryRejection):
            DebugRecoveryPolicy(owner="security-owner", domains={
                "d": {"debug": ["reset"], "recovery": ["reset"]}})
        with self.assertRaises(DebugRecoveryRejection):
            DebugRecoveryPolicy(owner="security-owner", domains={
                "d": {"debug": ["trace"], "recovery": ["reset"], "extra": 1}})

    def test_sign_off_claim_refused_and_provenance_not_verified(self):
        policy = build()
        with self.assertRaises(DebugRecoveryRejection):
            policy.claim_independent_sign_off("domain-a", "debug-access")
        result = policy.enable_debug_stage("domain-a", "trace", actor="dev")
        self.assertEqual(result["provenance_trace"], "ZARC-VER-003")
        self.assertEqual(result["provenance_verification"], "NOT RUN")

    def test_report_holds_while_unresolved_and_counts(self):
        policy = build()
        report = policy.report()
        self.assertEqual(report["verdict"], "HOLD")
        self.assertGreaterEqual(report["unresolved_conflicts"], 1)
        self.assertEqual(report["security_review"], "NOT RUN")
        self.assertFalse(report["authority_granted"])
        policy.record_joint_risk_acceptance(
            "domain-a", "debug-access", actor="security-owner", rationale="r")
        policy.record_joint_risk_acceptance(
            "domain-b", "patch", actor="security-owner", rationale="r")
        self.assertEqual(policy.report()["unresolved_conflicts"], 0)
        self.assertEqual(policy.report()["verdict"], "RECORDED")


if __name__ == "__main__":
    unittest.main()
