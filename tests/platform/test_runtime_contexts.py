# SPDX-License-Identifier: MIT
import copy
import unittest

from engineering.platform.runtime_contexts import MAX_CONTEXTS, reconcile_contexts


class RuntimeContextsTests(unittest.TestCase):
    def setUp(self):
        self.build = "a" * 64
        rows = [
            {"id": "app", "kind": "thread", "owner": "application", "stack_bytes": 1024},
            {"id": "worker", "kind": "workqueue", "owner": "kernel", "stack_bytes": 512},
            {"id": "irq", "kind": "interrupt", "owner": "driver", "stack_bytes": 0},
            {"id": "vendor", "kind": "vendor", "owner": "provider", "stack_bytes": 256},
            {"id": "callback", "kind": "callback", "owner": "application", "stack_bytes": 0},
        ]
        self.docs = [{"build_sha256": self.build, "phase": phase, "contexts": copy.deepcopy(rows)}
                     for phase in ("approved", "startup", "steady")]
        self.memory = {"build_sha256": self.build,
                       "context_stack_bytes": {"app": 1024, "worker": 512, "vendor": 256},
                       "kernel_stack_bytes": 256, "isr_stack_bytes": 512,
                       "total_stack_bytes": 2560}

    def run_check(self):
        return reconcile_contexts(*self.docs, self.memory, expected_build_sha256=self.build)

    def test_exact_reconciliation(self):
        before = copy.deepcopy((self.docs, self.memory))
        result = self.run_check()
        self.assertEqual(result["reconciliation"], "MATCH")
        self.assertEqual(result["approved_count"], 5)
        self.assertEqual(result["context_stack_bytes"], 1792)
        self.assertEqual(result["collector_completeness"], "NOT ASSESSED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(before, (self.docs, self.memory))

    def test_missing_unexpected_and_mismatch(self):
        self.docs[1]["contexts"].pop(0)
        self.docs[1]["contexts"].append({"id": "unknown", "kind": "thread",
                                         "owner": "kernel", "stack_bytes": 64})
        self.docs[2]["contexts"][0]["owner"] = "other"
        self.assertEqual(self.run_check()["issues"], [
            {"phase": "startup", "id": "unknown", "reason": "UNEXPECTED"},
            {"phase": "startup", "id": "app", "reason": "MISSING"},
            {"phase": "steady", "id": "app", "reason": "ALLOCATION_MISMATCH"},
        ])

    def test_stack_reconciliation_refuses_mismatch(self):
        self.memory["context_stack_bytes"]["app"] = 1023
        self.memory["context_stack_bytes"]["extra"] = 1
        self.memory["total_stack_bytes"] += 1
        result = self.run_check()
        self.assertEqual(result["reconciliation"], "REFUSED")
        self.assertEqual([x["id"] for x in result["issues"]], ["app", "extra", "total"])

    def test_build_mismatch_and_duplicate_rejected(self):
        self.docs[2]["build_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            self.run_check()
        self.docs[2]["build_sha256"] = self.build
        self.docs[2]["contexts"].append(copy.deepcopy(self.docs[2]["contexts"][0]))
        with self.assertRaises(ValueError):
            self.run_check()

    def test_bad_types_and_bounds(self):
        original = copy.deepcopy(self.docs)
        for value in (True, -1, 0, 1 << 63):
            self.docs[0]["contexts"][0]["stack_bytes"] = value
            with self.assertRaises(ValueError):
                self.run_check()
        self.docs = original
        self.docs[0]["contexts"] = [None] * (MAX_CONTEXTS + 1)
        with self.assertRaises(ValueError):
            self.run_check()

    def test_total_overflow_and_empty_allocation(self):
        self.memory["kernel_stack_bytes"] = (1 << 63) - 1
        self.assertEqual(self.run_check()["reconciliation"], "REFUSED")
        self.docs[0]["contexts"] = []
        with self.assertRaises(ValueError):
            self.run_check()

if __name__ == "__main__":
    unittest.main()
