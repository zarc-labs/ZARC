# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.isolation_budget import IsolationBudget, METRICS


class IsolationBudgetTests(unittest.TestCase):
    def setUp(self):
        self.total = dict.fromkeys(METRICS, 20)
        self.alloc = [{"domain": name, "limits": dict.fromkeys(METRICS, 10)}
                      for name in ("core", "bulk")]
        self.capabilities = dict.fromkeys(METRICS, True)

    def model(self):
        return IsolationBudget(self.total, self.alloc, self.capabilities)

    def demand(self, **kw):
        return dict({"cpu_ns": 0, "io_bytes": 0, "heap_bytes": 0, "queue_items": 0}, **kw)

    def test_exact_and_one_over_each_dimension(self):
        for metric in ("cpu_ns", "io_bytes", "heap_bytes", "queue_items"):
            with self.subTest(metric=metric):
                model = self.model()
                self.assertEqual(model.reserve("bulk", self.demand(**{metric: 10}))[0], "OK")
                before = model.report()
                self.assertEqual(model.reserve("bulk", self.demand(**{metric: 1})), ("LIMIT", None))
                self.assertEqual(model.report(), before)
                self.assertEqual(model.reserve("core", self.demand(**{metric: 10}))[0], "OK")

    def test_atomic_refusal_and_lease_ownership(self):
        model = self.model()
        before = model.report()
        self.assertEqual(model.reserve("bulk", self.demand(heap_bytes=5, io_bytes=11)), ("LIMIT", None))
        self.assertEqual(model.report(), before)
        status, ticket = model.reserve("bulk", self.demand(heap_bytes=10, queue_items=10, cpu_ns=10))
        self.assertEqual(status, "OK")
        self.assertEqual(model.release("core", ticket), "UNKNOWN_TICKET")
        self.assertEqual(model.release("bulk", ticket), "OK")
        self.assertEqual(model.release("bulk", ticket), "UNKNOWN_TICKET")
        self.assertEqual(model.reserve("bulk", self.demand(cpu_ns=1))[0], "LIMIT")
        self.assertEqual(model.reserve("bulk", self.demand(heap_bytes=10))[0], "OK")

    def test_window_keeps_live_reservations(self):
        model = self.model()
        _, ticket = model.reserve("bulk", self.demand(heap_bytes=10, cpu_ns=10, io_bytes=10))
        self.assertEqual(model.next_window(3), "CONFLICT")
        self.assertEqual(model.next_window(2), "OK")
        self.assertEqual(model.reserve("bulk", self.demand(cpu_ns=10, io_bytes=10))[0], "OK")
        self.assertEqual(model.reserve("bulk", self.demand(heap_bytes=1))[0], "LIMIT")
        self.assertEqual(model.release("bulk", ticket), "OK")

    def test_unsupported_and_overallocated_admission(self):
        for metric in METRICS:
            with self.subTest(metric=metric):
                self.capabilities[metric] = False
                with self.assertRaises(ValueError): self.model()
                self.capabilities[metric] = True
                self.alloc[0]["limits"][metric] = 11
                with self.assertRaises(ValueError): self.model()
                self.alloc[0]["limits"][metric] = 10

    def test_stack_watermark_and_scope(self):
        model = self.model()
        self.assertEqual(model.observe_stack("core", 10), "OK")
        self.assertEqual(model.observe_stack("core", 11), "LIMIT")
        report = model.report()
        self.assertEqual(report["domains"][1]["peak_reserved_or_observed"]["stack_bytes"], 11)
        self.assertEqual(report["native_enforcement"], "NOT ASSESSED")
        self.assertEqual(model.reserve("other", self.demand())[0], "UNKNOWN_DOMAIN")

if __name__ == "__main__":
    unittest.main()
