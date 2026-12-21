# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded network-protection policy allocation reference
(ZARC-NET-011).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. Independent conformance peer validation, timing assessment and approved
provider selection remain external and are asserted NOT VERIFIED / NOT
MEASURED, never claimed.
"""
import unittest

from engineering.simulation.network_protection_allocation import (
    NetworkProtectionAllocation, ProtectionAllocationRejection)


def full_allocation(path="bus-can-1"):
    return {"path_id": path, "standard": "TLS-1.3",
            "key_lifecycle": {"rotation_ms": 3600, "expiry_action": "re-negotiate",
                              "revocation_handling": "check-crl"},
            "latency_budget_ms": 20, "failure_policy": "fail-closed"}


class NetworkProtectionAllocationTests(unittest.TestCase):
    def build(self):
        return NetworkProtectionAllocation(owner="net-owner")

    def test_full_allocation_is_honest(self):
        alloc = self.build()
        result = alloc.allocate(full_allocation(), actor="net-owner")
        self.assertEqual(result["paths"], 1)
        self.assertEqual(result["conformance"], "NOT VERIFIED")
        self.assertEqual(result["latency"], "NOT MEASURED")
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_allocation_requires_owner(self):
        alloc = self.build()
        with self.assertRaises(ProtectionAllocationRejection):
            alloc.allocate(full_allocation(), actor="dev")

    def test_missing_key_lifecycle_field_refused(self):
        alloc = self.build()
        bad = full_allocation()
        del bad["key_lifecycle"]["revocation_handling"]
        with self.assertRaises(ProtectionAllocationRejection):
            alloc.allocate(bad, actor="net-owner")

    def test_unknown_policy_and_bad_budget_refused(self):
        alloc = self.build()
        bad = full_allocation()
        bad["failure_policy"] = "ignore"
        with self.assertRaises(ProtectionAllocationRejection):
            alloc.allocate(bad, actor="net-owner")
        bad = full_allocation("bus-can-2")
        bad["latency_budget_ms"] = 0
        with self.assertRaises(ProtectionAllocationRejection):
            alloc.allocate(bad, actor="net-owner")

    def test_duplicate_path_refused(self):
        alloc = self.build()
        alloc.allocate(full_allocation(), actor="net-owner")
        with self.assertRaises(ProtectionAllocationRejection):
            alloc.allocate(full_allocation(), actor="net-owner")

    def test_external_claims_refused(self):
        alloc = self.build()
        alloc.allocate(full_allocation(), actor="net-owner")
        with self.assertRaises(ProtectionAllocationRejection):
            alloc.claim_conformance("bus-can-1")
        with self.assertRaises(ProtectionAllocationRejection):
            alloc.claim_measured_latency("bus-can-1")

    def test_report_is_honest(self):
        alloc = self.build()
        alloc.allocate(full_allocation(), actor="net-owner")
        report = alloc.report()
        self.assertEqual(report["paths"], 1)
        self.assertEqual(report["conformance"], "NOT VERIFIED")
        self.assertEqual(report["latency"], "NOT MEASURED")
        self.assertFalse(report["authority_granted"])


if __name__ == "__main__":
    unittest.main()
