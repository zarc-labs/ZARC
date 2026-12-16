# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.platform.runnable_allocations import validate_runnables


class RunnableAllocationsTests(unittest.TestCase):
    def setUp(self):
        self.build = "a" * 64
        self.na = {"not_applicable": "event-driven allocation", "approval_ref": "decision-1"}
        self.task = {"id": "control", "kind": "thread", "owner": "local",
                     "trigger": "periodic", "trigger_ref": "timer-1",
                     "period_ns": 10000, "deadline_ns": 5000, "priority": -2,
                     "blocking_ns": 100, "approval_ref": "decision-2",
                     "limits": {"cpu_ns": 1000, "stack_bytes": 512, "heap_bytes": 0,
                                "queue_items": 2, "io_bytes_per_activation": 8}}
        self.manifest = {"schema": "zarc.runnable-allocations/1", "build_sha256": self.build,
                         "priority_min": -8, "priority_max": 15, "contexts": [self.task]}

    def validate(self):
        return validate_runnables(self.manifest, expected_build_sha256=self.build)

    def test_signed_native_priority_and_inventory(self):
        result = self.validate()
        self.assertEqual(result["inventory"]["contexts"], [
            {"id": "control", "kind": "thread", "owner": "local", "stack_bytes": 512}])
        self.assertEqual(result["approval_authenticity"], "NOT ASSESSED")
        self.assertEqual(result["runtime_reconciliation"], "NOT RUN")

    def test_event_and_approved_shared_stack(self):
        irq = copy.deepcopy(self.task)
        irq.update(id="irq", kind="interrupt", trigger="interrupt", trigger_ref="irq-1",
                   period_ns=self.na, priority=1, blocking_ns=0)
        irq["limits"]["stack_bytes"] = self.na
        self.manifest["contexts"].append(irq)
        self.assertEqual(self.validate()["inventory"]["contexts"][1]["stack_bytes"], 0)

    def test_absent_or_invalid_allocation_refused(self):
        for name, value in (("deadline_ns", None), ("blocking_ns", True), ("period_ns", 0),
                            ("priority", -9), ("trigger_ref", ""), ("approval_ref", None)):
            with self.subTest(name=name):
                original = self.task[name]
                self.task[name] = value
                with self.assertRaises(ValueError):
                    self.validate()
                self.task[name] = original

    def test_missing_resource_and_duplicate_refused(self):
        self.task["limits"].pop("heap_bytes")
        with self.assertRaises(ValueError):
            self.validate()
        self.task["limits"]["heap_bytes"] = 0
        self.manifest["contexts"].append(copy.deepcopy(self.task))
        with self.assertRaises(ValueError):
            self.validate()

    def test_timing_and_stack_bounds(self):
        self.task["blocking_ns"] = 5001
        with self.assertRaises(ValueError):
            self.validate()
        self.task["blocking_ns"] = 0
        self.task["limits"]["cpu_ns"] = 5001
        with self.assertRaises(ValueError):
            self.validate()
        self.task["limits"]["cpu_ns"] = 100
        self.task["limits"]["stack_bytes"] = self.na
        with self.assertRaises(ValueError):
            self.validate()

    def test_build_and_inapplicability(self):
        self.manifest["build_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            self.validate()
        self.manifest["build_sha256"] = self.build
        self.task["deadline_ns"] = {"not_applicable": "not critical", "approval_ref": ""}
        with self.assertRaises(ValueError):
            self.validate()
        self.task["deadline_ns"] = {"not_applicable": "not critical", "approval_ref": "decision-3"}
        self.assertEqual(self.validate()["validation"], "VALID")

    def reconciliation_inputs(self):
        from engineering.local_exchange.serialization import sha256_object
        approved = self.validate()["inventory"]
        startup = dict(copy.deepcopy(approved), phase="startup")
        steady = dict(copy.deepcopy(approved), phase="steady")
        memory = {"build_sha256": self.build, "context_stack_bytes": {"control": 512},
                  "kernel_stack_bytes": 128, "isr_stack_bytes": 256, "total_stack_bytes": 896}
        return startup, steady, memory, {name: sha256_object(value) for name, value in
            zip(("manifest", "startup", "steady", "memory"), (self.manifest, startup, steady, memory))}

    def reconcile(self, startup, steady, memory, pins):
        from engineering.platform.runnable_allocations import reconcile_runnable_manifest
        return reconcile_runnable_manifest(self.manifest, startup, steady, memory,
                                           expected_build_sha256=self.build, expected_input_sha256=pins)

    def test_manifest_to_context_reconciliation(self):
        from engineering.local_exchange.serialization import sha256_object
        args = self.reconciliation_inputs()
        original = copy.deepcopy((self.manifest, args))
        result = self.reconcile(*args)
        record = result["record"]
        self.assertEqual(record["manifest_sha256"], args[-1]["manifest"])
        self.assertEqual(record["review"]["record"]["context_reconciliation"]["reconciliation"], "MATCH")
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(result["record_sha256"], sha256_object(record))
        self.assertEqual((self.manifest, args), original)

    def test_manifest_pin_covers_nonprojected_allocations(self):
        args = self.reconciliation_inputs()
        self.task["priority"] = -1
        self.assertEqual(self.validate()["inventory"]["contexts"], args[0]["contexts"])
        with self.assertRaisesRegex(ValueError, "manifest digest mismatch"):
            self.reconcile(*args)

    def test_pinned_observation_and_stack_mismatch(self):
        from engineering.local_exchange.serialization import sha256_object
        startup, steady, memory, pins = self.reconciliation_inputs()
        steady["contexts"].clear()
        with self.assertRaisesRegex(ValueError, "input digest mismatch"):
            self.reconcile(startup, steady, memory, pins)
        pins["steady"] = sha256_object(steady)
        memory["total_stack_bytes"] -= 1
        pins["memory"] = sha256_object(memory)
        record = self.reconcile(startup, steady, memory, pins)["record"]
        review = record["review"]["record"]["context_reconciliation"]
        self.assertEqual(review["reconciliation"], "REFUSED")
        self.assertEqual({row["reason"] for row in review["issues"]}, {"MISSING", "TOTAL_MISMATCH"})

    def test_manifest_reconciliation_requires_exact_pins(self):
        startup, steady, memory, pins = self.reconciliation_inputs()
        for invalid in ({}, {**pins, "approved": "a" * 64}, {**pins, "manifest": True}):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "input pins"):
                self.reconcile(startup, steady, memory, invalid)

if __name__ == "__main__":
    unittest.main()
