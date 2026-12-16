# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.platform.state_ownership import validate_state_ownership


class StateOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.digest = "a" * 64
        self.device = {"id": "device", "snapshot_owner": "observer", "mode": "single_writer",
                       "writers": ["driver"], "synchronization_ref": None, "decision_ref": "approval"}
        self.shared = {"id": "state", "snapshot_owner": "observer", "mode": "approved_serialization",
                       "writers": ["driver", "app"], "synchronization_ref": "lock-1", "decision_ref": "approval"}
        self.doc = {"schema": "zarc.state-ownership/1", "build_sha256": self.digest,
                    "principals": ["observer", "driver", "app"], "devices": [self.device], "shared": [self.shared]}

    def check(self):
        return validate_state_ownership(self.doc, expected_devices=["device"],
                                        expected_shared_objects=["state"], expected_build_sha256=self.digest)

    def test_valid_and_scope(self):
        before = copy.deepcopy(self.doc)
        result = self.check()
        self.assertEqual(result["devices"][0]["writers"], ["driver"])
        self.assertEqual(result["shared"][0]["writers"], ["app", "driver"])
        self.assertEqual(result["snapshot_consistency"], "NOT RUN")
        self.assertEqual(before, self.doc)

    def test_device_multiple_writer_refused(self):
        self.device["writers"].append("app")
        with self.assertRaises(ValueError):
            self.check()
        self.device.update(mode="approved_serialization", synchronization_ref="lock-1")
        with self.assertRaises(ValueError):
            self.check()

    def test_shared_requires_synchronization(self):
        self.shared["synchronization_ref"] = None
        with self.assertRaises(ValueError):
            self.check()
        self.shared["synchronization_ref"] = "lock-1"
        self.shared["decision_ref"] = ""
        with self.assertRaises(ValueError):
            self.check()

    def test_unknown_principal_and_missing_state(self):
        self.device["snapshot_owner"] = "unknown"
        with self.assertRaises(ValueError):
            self.check()
        self.device["snapshot_owner"] = "observer"
        self.doc["shared"] = []
        with self.assertRaises(ValueError):
            self.check()

    def test_duplicate_writer_and_build_mismatch(self):
        self.shared["writers"] = ["app", "app"]
        with self.assertRaises(ValueError):
            self.check()
        self.shared["writers"] = ["app"]
        self.doc["build_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            self.check()

if __name__ == "__main__":
    unittest.main()
