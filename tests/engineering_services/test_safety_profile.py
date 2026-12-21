# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded ASIL safety-profile declaration reference
(ZARC-SAF-001).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. Independent safety assessment, safety-manual review and product
admission remain external and are asserted NOT RUN, never claimed.
"""
import unittest

from engineering.services.safety_profile import (
    SafetyProfileDeclaration, SafetyProfileRejection)


def build(**overrides):
    fields = {"owner": "safety-owner", "profile_id": "profile-x", "asil": "C",
              "ftti_ms": 50, "shared_resources": ["bus-a", "mem-b"],
              "manual_ref": "manual-x", "use_constraints": ["synthetic host only"]}
    fields.update(overrides)
    return SafetyProfileDeclaration(**fields)


def complete(profile):
    for resource in ("bus-a", "mem-b"):
        profile.record_ffi(resource, actor="safety-owner", criteria="spatial isolation")
    profile.record_decomposition(asil_target="B", rationale="synthetic rationale",
                                 actor="safety-owner")
    return profile


class SafetyProfileDeclarationTests(unittest.TestCase):
    def test_complete_declaration_reports_declared(self):
        report = complete(build()).report()
        self.assertEqual(report["verdict"], "DECLARED")
        self.assertEqual(report["ffi_covered"], 2)
        self.assertEqual(report["decomposition"], "RECORDED_NOT_APPROVED")
        self.assertEqual(report["manual_review"], "NOT RUN")
        self.assertEqual(report["independent_assessment"], "NOT RUN")
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_missing_ffi_holds(self):
        profile = build()
        profile.record_ffi("bus-a", actor="safety-owner", criteria="isolation")
        profile.record_decomposition(asil_target="B", rationale="r", actor="safety-owner")
        report = profile.report()
        self.assertEqual(report["verdict"], "HOLD")
        self.assertEqual(report["ffi_missing"], ["mem-b"])

    def test_undecomposed_high_asil_holds(self):
        profile = build()
        profile.record_ffi("bus-a", actor="safety-owner", criteria="isolation")
        profile.record_ffi("mem-b", actor="safety-owner", criteria="isolation")
        self.assertEqual(profile.report()["verdict"], "HOLD")
        self.assertEqual(profile.report()["decomposition"], "NOT_DECLARED")

    def test_invalid_profile_fields_refused(self):
        with self.assertRaises(SafetyProfileRejection):
            build(asil="E")
        with self.assertRaises(SafetyProfileRejection):
            build(ftti_ms=0)
        with self.assertRaises(SafetyProfileRejection):
            build(shared_resources=["dup", "dup"])
        with self.assertRaises(SafetyProfileRejection):
            build(manual_ref="")

    def test_decomposition_owner_gated_and_distinct(self):
        profile = build()
        with self.assertRaises(SafetyProfileRejection):
            profile.record_decomposition(asil_target="B", rationale="r", actor="dev")
        with self.assertRaises(SafetyProfileRejection):
            profile.record_decomposition(asil_target="C", rationale="r",
                                         actor="safety-owner")
        qm = build(asil="QM")
        with self.assertRaises(SafetyProfileRejection):
            qm.record_decomposition(asil_target="B", rationale="r", actor="safety-owner")
        result = profile.record_decomposition(asil_target="B", rationale="r",
                                              actor="safety-owner")
        self.assertEqual(result["decomposition"], "RECORDED_NOT_APPROVED")

    def test_external_claims_refused(self):
        profile = build()
        with self.assertRaises(SafetyProfileRejection):
            profile.claim_independent_assessment()
        with self.assertRaises(SafetyProfileRejection):
            profile.claim_manual_review()

    def test_ffi_requires_owner_and_declared_resource(self):
        profile = build()
        with self.assertRaises(SafetyProfileRejection):
            profile.record_ffi("bus-a", actor="dev", criteria="isolation")
        with self.assertRaises(SafetyProfileRejection):
            profile.record_ffi("bus-z", actor="safety-owner", criteria="isolation")
        with self.assertRaises(SafetyProfileRejection):
            profile.record_ffi("bus-a", actor="safety-owner", criteria="")


if __name__ == "__main__":
    unittest.main()
