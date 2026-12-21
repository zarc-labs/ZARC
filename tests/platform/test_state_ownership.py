# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.platform.state_ownership import (check_accelerator_workload,
                                                  validate_accelerator_allocation,
                                                  validate_state_ownership)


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

class AcceleratorAllocationTests(unittest.TestCase):
    """ZARC-SYS-009: delegated accelerator authority, budgets and unavailable states."""

    def setUp(self):
        self.digest = "c" * 64
        self.doc = {"schema": "zarc.accelerator-allocation/1", "build_sha256": self.digest,
                    "principals": ["platform", "app"],
                    "accelerators": [
                        {"id": "gpu0", "kind": "gpu", "authority": "platform",
                         "budget": {"cpu_ticks": 100, "memory_bytes": 4096, "io_messages": 8},
                         "unavailable_state": "REFUSE_WORK", "decision_ref": "approval-1"},
                        {"id": "npu0", "kind": "npu", "authority": "app",
                         "budget": {"cpu_ticks": 50, "memory_bytes": 1024, "io_messages": 4},
                         "unavailable_state": "FALLBACK_REVIEW", "decision_ref": "approval-2"}]}

    def check(self, document=None):
        return validate_accelerator_allocation(document or self.doc,
                                               expected_build_sha256=self.digest)

    def refuse(self, mutate):
        document = copy.deepcopy(self.doc)
        mutate(document)
        with self.assertRaises(ValueError):
            self.check(document)

    def test_valid_allocation_declares_authority_and_bounds(self):
        before = copy.deepcopy(self.doc)
        result = self.check()
        self.assertEqual(result["validation"], "VALID")
        self.assertEqual([row["id"] for row in result["allocations"]], ["gpu0", "npu0"])
        self.assertEqual(result["allocations"][0]["authority"], "platform")
        self.assertEqual(result["allocations"][0]["unavailable_state"], "REFUSE_WORK")
        self.assertEqual(result["provider_authority"], "NOT ASSESSED")
        self.assertEqual(result["runtime_enforcement"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(before, self.doc)

    def test_invalid_allocations_refused(self):
        self.refuse(lambda doc: doc.update(schema="zarc.accelerator-allocation/2"))
        self.refuse(lambda doc: doc["accelerators"][0].update(kind="tpu"))
        self.refuse(lambda doc: doc["accelerators"][0].update(authority="stranger"))
        self.refuse(lambda doc: doc["accelerators"][0].update(unavailable_state="IGNORE"))
        self.refuse(lambda doc: doc["accelerators"][0]["budget"].update(cpu_ticks=0))
        self.refuse(lambda doc: doc["accelerators"][0]["budget"].update(memory_bytes=2**32))
        self.refuse(lambda doc: doc["accelerators"][0]["budget"].pop("io_messages"))
        self.refuse(lambda doc: doc["accelerators"].append(copy.deepcopy(doc["accelerators"][0])))
        self.refuse(lambda doc: doc["accelerators"][0].pop("decision_ref"))
        self.refuse(lambda doc: doc.update(accelerators=[]))
        self.refuse(lambda doc: doc.update(principals=["platform"]))
        self.refuse(lambda doc: doc.update(build_sha256="b" * 64))

    def test_bounded_workload_within_exceeded_and_unavailable(self):
        allocation = self.check()
        within = check_accelerator_workload(allocation, {"accelerator": "gpu0", "state": "EXECUTED",
                                                         "cpu_ticks": 100, "memory_bytes": 2048,
                                                         "io_messages": 1})
        self.assertEqual(within["result"], "WITHIN")
        self.assertEqual(within["value"], {"cpu_ticks": 100, "memory_bytes": 2048, "io_messages": 1})
        exceeded = check_accelerator_workload(allocation, {"accelerator": "gpu0", "state": "EXECUTED",
                                                           "cpu_ticks": 101, "memory_bytes": 0,
                                                           "io_messages": 0})
        self.assertEqual(exceeded["result"], "EXCEEDED")
        self.assertIn("cpu_ticks", exceeded["reason"])
        self.assertIsNone(exceeded["value"])
        unknown = check_accelerator_workload(allocation, {"accelerator": "dsp9", "state": "EXECUTED",
                                                          "cpu_ticks": 0, "memory_bytes": 0,
                                                          "io_messages": 0})
        self.assertEqual((unknown["result"], unknown["reason"]), ("UNAVAILABLE", "UNKNOWN_ALLOCATION"))
        honored = check_accelerator_workload(allocation, {"accelerator": "npu0", "state": "UNAVAILABLE",
                                                          "cpu_ticks": 0, "memory_bytes": 0,
                                                          "io_messages": 0})
        self.assertEqual((honored["result"], honored["reason"]), ("UNAVAILABLE_HONORED", "FALLBACK_REVIEW"))
        with self.assertRaises(ValueError):
            check_accelerator_workload(allocation, {"accelerator": "npu0", "state": "UNAVAILABLE",
                                                   "cpu_ticks": 5, "memory_bytes": 0,
                                                   "io_messages": 0})
        with self.assertRaises(ValueError):
            check_accelerator_workload({}, {"accelerator": "gpu0", "state": "EXECUTED",
                                            "cpu_ticks": 0, "memory_bytes": 0, "io_messages": 0})

if __name__ == "__main__":
    unittest.main()
