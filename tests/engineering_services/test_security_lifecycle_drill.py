# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded security-lifecycle drill reference
(ZARC-SEC-001).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. A full release SBOM, a real CVE response, actual incident handling and
the independent residual-risk decision remain external and are asserted
NOT RUN / OWNER_PENDING, never claimed.
"""
import unittest

from engineering.services.security_lifecycle_drill import (
    SecurityLifecycleDrill, LifecycleDrillRejection)


def build():
    return SecurityLifecycleDrill(owner="sec-owner",
                                  service_level={"low": 86400, "high": 3600})


class SecurityLifecycleDrillTests(unittest.TestCase):
    def test_sbom_completeness(self):
        drill = build()
        drill.declare_components(["lib-a", "lib-b"], actor="sec-owner")
        complete = drill.check_sbom(["lib-a", "lib-b"], actor="sec-owner")
        self.assertTrue(complete["sbom_complete"])
        partial = drill.check_sbom(["lib-a"], actor="sec-owner")
        self.assertFalse(partial["sbom_complete"])
        self.assertEqual(partial["missing"], ["lib-b"])

    def test_simulated_cve_meets_service_level(self):
        drill = build()
        drill.intake_cve("CVE-0001", severity="high",
                         affected_configs=["cfg-1"], actor="sec-owner")
        result = drill.respond_cve("CVE-0001", action="patch", elapsed_ms=1800,
                                   actor="sec-owner")
        self.assertEqual(result["service_level"], "MET")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_breach_recorded_and_holds(self):
        drill = build()
        drill.intake_cve("CVE-0002", severity="high",
                         affected_configs=["cfg-1"], actor="sec-owner")
        result = drill.respond_cve("CVE-0002", action="patch", elapsed_ms=9999,
                                   actor="sec-owner")
        self.assertEqual(result["service_level"], "BREACH")
        self.assertEqual(drill.report()["verdict"], "HOLD")

    def test_key_rotation_and_revocation_simulated(self):
        drill = build()
        rot = drill.exercise_key_rotation("key-1", actor="sec-owner")
        rev = drill.exercise_key_revocation("key-1", actor="sec-owner")
        self.assertEqual(rot["exercise"], "SIMULATED")
        self.assertEqual(rev["exercise"], "SIMULATED")
        report = drill.report()
        self.assertEqual(report["rotations"], 1)
        self.assertEqual(report["revocations"], 1)

    def test_incident_holds_on_pending_residual_risk(self):
        drill = build()
        drill.intake_cve("CVE-0003", severity="low",
                         affected_configs=["cfg-2"], actor="sec-owner")
        incident = drill.record_incident("CVE-0003", actor="sec-owner")
        self.assertEqual(incident["affected_configs"], ["cfg-2"])
        self.assertEqual(incident["residual_risk"], "OWNER_PENDING")
        with self.assertRaises(LifecycleDrillRejection):
            drill.decide_residual_risk("CVE-0003")
        self.assertEqual(drill.report()["residual_risk_pending"], 1)

    def test_owner_gating_and_unknown_cve(self):
        drill = build()
        with self.assertRaises(LifecycleDrillRejection):
            drill.intake_cve("CVE-0004", severity="high",
                             affected_configs=["cfg-1"], actor="dev")
        drill.intake_cve("CVE-0004", severity="high",
                         affected_configs=["cfg-1"], actor="sec-owner")
        with self.assertRaises(LifecycleDrillRejection):
            drill.respond_cve("CVE-9999", action="patch", elapsed_ms=10,
                              actor="sec-owner")

    def test_invalid_severity_and_budget_refused(self):
        with self.assertRaises(LifecycleDrillRejection):
            SecurityLifecycleDrill(owner="sec-owner", service_level={"urgent": 10})
        drill = build()
        with self.assertRaises(LifecycleDrillRejection):
            drill.intake_cve("CVE-0005", severity="urgent",
                             affected_configs=["cfg-1"], actor="sec-owner")

    def test_report_is_honest(self):
        drill = build()
        drill.declare_components(["lib-a"], actor="sec-owner")
        drill.check_sbom(["lib-a"], actor="sec-owner")
        report = drill.report()
        self.assertEqual(report["sbom_complete"], True)
        self.assertEqual(report["independent_review"], "NOT RUN")
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
