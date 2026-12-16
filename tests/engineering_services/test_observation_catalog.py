# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.services.observation_catalog import KINDS, observation_catalog


class ObservationCatalogTests(unittest.TestCase):
    def setUp(self):
        self.inventory = [{"kind": k, "id": k, "classification": "engineering"} for k in KINDS]
        self.inventory.append({"kind": "resource", "id": "secret", "classification": "restricted"})
        self.policy = {"profile": "LAB", "grants": {"reader": ["engineering"]}}

    def catalog(self, observations=(), principal="reader"):
        return observation_catalog(self.inventory, list(observations), self.policy, profile="LAB",
                expected_inventory_sha256=sha256_object(self.inventory),
                expected_policy_sha256=sha256_object(self.policy), principal=principal)

    def test_all_allocations_and_protection(self):
        report = self.catalog()
        self.assertEqual({d["kind"] for d in report["descriptors"]}, set(KINDS))
        self.assertEqual(report["allocated_count"], 6)
        self.assertEqual(report["denied_count"], 1)
        self.assertNotIn("secret", str(report))
        self.assertTrue(all(d["state"] == "UNKNOWN" for d in report["descriptors"]))
        self.assertEqual(self.catalog(principal="unknown")["descriptors"], [])

    def test_valid_and_stale(self):
        row = {"kind": "service", "id": "service", "state": "READY",
               "validity": "VALID", "source_sha256": "a"*64}
        report = self.catalog([row])
        service = next(d for d in report["descriptors"] if d["kind"] == "service")
        self.assertEqual(service["state"], "READY")
        row["validity"] = "STALE"
        service = next(d for d in self.catalog([row])["descriptors"] if d["kind"] == "service")
        self.assertEqual(service["state"], "UNKNOWN")
        with self.assertRaises(ValueError):
            self.catalog([row, row])
        with self.assertRaises(ValueError):
            self.catalog([{**row, "id": "unallocated"}])

if __name__ == "__main__":
    unittest.main()
