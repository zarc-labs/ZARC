# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded lockstep/split-lock configuration reference
(ZARC-PL-014).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. Approved vendor diagnostic status, mode evidence on the physical target
and vendor sign-off remain external and are asserted NOT PRODUCED / NOT RUN,
never claimed.
"""
import unittest

from engineering.platform.lockstep_configuration import (
    LockstepConfiguration, LockstepRejection)


def lockstep_cores():
    return {
        "core-0": {"lockstep_capable": True, "group": "pair-0", "assumptions": ["dual-issue"]},
        "core-1": {"lockstep_capable": True, "group": "pair-0", "assumptions": ["dual-issue"]},
        "core-2": {"lockstep_capable": True, "group": "pair-1", "assumptions": ["dual-issue"]},
        "core-3": {"lockstep_capable": True, "group": "pair-1", "assumptions": ["dual-issue"]},
    }


class LockstepConfigurationTests(unittest.TestCase):
    def test_lockstep_reconciles(self):
        config = LockstepConfiguration(owner="safety-owner", mode="lockstep",
                                       cores=lockstep_cores())
        result = config.reconcile()
        self.assertTrue(result["reconciled"])
        self.assertEqual(result["mode"], "lockstep")
        self.assertEqual(result["vendor_diagnostics"], "NOT PRODUCED")
        self.assertFalse(result["authority_granted"])

    def test_split_lock_reconciles(self):
        config = LockstepConfiguration(owner="safety-owner", mode="split-lock", cores={
            "core-0": {"lockstep_capable": False, "group": None, "assumptions": []},
            "core-1": {"lockstep_capable": False, "group": None, "assumptions": []},
        })
        result = config.reconcile()
        self.assertTrue(result["reconciled"])
        self.assertEqual(result["groups"], {})

    def test_lockstep_requires_capable_cores(self):
        cores = lockstep_cores()
        cores["core-2"]["lockstep_capable"] = False
        config = LockstepConfiguration(owner="safety-owner", mode="lockstep", cores=cores)
        with self.assertRaises(LockstepRejection):
            config.reconcile()

    def test_lockstep_requires_even_topology(self):
        cores = lockstep_cores()
        del cores["core-3"]
        config = LockstepConfiguration(owner="safety-owner", mode="lockstep", cores=cores)
        with self.assertRaises(LockstepRejection):
            config.reconcile()

    def test_contradictory_vendor_assumption_refused(self):
        cores = lockstep_cores()
        cores["core-0"]["assumptions"] = ["single-core-only"]
        config = LockstepConfiguration(owner="safety-owner", mode="lockstep", cores=cores)
        with self.assertRaises(LockstepRejection):
            config.reconcile()
        split = LockstepConfiguration(owner="safety-owner", mode="split-lock", cores={
            "core-0": {"lockstep_capable": False, "group": None,
                       "assumptions": ["lockstep-paired"]}})
        with self.assertRaises(LockstepRejection):
            split.reconcile()

    def test_split_lock_forbids_groups(self):
        config = LockstepConfiguration(owner="safety-owner", mode="split-lock", cores={
            "core-0": {"lockstep_capable": False, "group": "pair-0", "assumptions": []},
            "core-1": {"lockstep_capable": False, "group": "pair-0", "assumptions": []},
        })
        with self.assertRaises(LockstepRejection):
            config.reconcile()

    def test_vendor_status_claim_refused_and_report_honest(self):
        config = LockstepConfiguration(owner="safety-owner", mode="split-lock", cores={
            "core-0": {"lockstep_capable": False, "group": None, "assumptions": []}})
        with self.assertRaises(LockstepRejection):
            config.claim_vendor_status("APPROVED")
        report = config.report()
        self.assertEqual(report["vendor_diagnostics"], "NOT PRODUCED")
        self.assertEqual(report["mode_evidence"], "NOT RUN")
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_invalid_mode_and_fields_refused(self):
        with self.assertRaises(LockstepRejection):
            LockstepConfiguration(owner="safety-owner", mode="triple", cores=lockstep_cores())
        with self.assertRaises(LockstepRejection):
            LockstepConfiguration(owner="safety-owner", mode="lockstep", cores={})
        with self.assertRaises(LockstepRejection):
            LockstepConfiguration(owner="safety-owner", mode="lockstep", cores={
                "core-0": {"lockstep_capable": "yes", "group": None, "assumptions": []}})


if __name__ == "__main__":
    unittest.main()
