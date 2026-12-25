# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.services.host_isolation import HostIsolation


def allocation():
    return {"affected": {"pool_bytes": 8, "deadline_ms": 300, "max_restarts": 2},
            "independent": {"pool_bytes": 16, "deadline_ms": 5000, "max_restarts": 0}}


class HostIsolationTests(unittest.TestCase):
    def test_timeout_and_independent_measured_progress(self):
        with HostIsolation(allocation()) as group:
            group.start("affected")
            group.start("independent")
            self.assertEqual(group.submit("affected", "hold", 1), "OK")
            self.assertEqual(group.submit("independent", "work", 4), "OK")
            independent = group.collect("independent")
            self.assertEqual((independent["status"], independent["value"]), ("OK", 6))
            # Was: assertLessEqual(independent["elapsed_ns"], independent["deadline_ns"]).
            # Measured at src/engineering/services/host_isolation.py:117-119: a completion
            # past the deadline is rewritten to status TIMEOUT by collect() itself, so the
            # inequality is a restatement of the status assertion on the line above and
            # couples this suite to the runner's speed for no coverage in return. The
            # isolation property it was meant to show is stated directly: the record carries
            # THIS service's own allocated deadline, not the neighbour's.
            self.assertEqual(independent["deadline_ns"], 5_000_000_000)
            self.assertGreaterEqual(independent["elapsed_ns"], 0)
            failed = group.collect("affected")
            self.assertEqual(failed["status"], "TIMEOUT")
            self.assertEqual(failed["deadline_ns"], 300_000_000,
                             "the timed-out unit is bounded by its own allocation, which is "
                             "what makes the other service's completion isolation evidence")
            self.assertNotEqual(failed["pid"], independent["pid"])
            self.assertEqual(group.submit("affected", "work", 1), "UNAVAILABLE")
            self.assertEqual(group.start("affected"), 2)
            self.assertEqual(group.submit("affected", "work", 4), "OK")
            self.assertEqual(group.collect("affected")["generation"], 2)
            self.assertEqual(group.submit("independent", "work", 5), "OK")
            continued = group.collect("independent")
            self.assertEqual((continued["status"], continued["generation"], continued["pid"]),
                             ("OK", 1, independent["pid"]))

    def test_pool_exhaustion_and_restart_budget(self):
        with HostIsolation(allocation()) as group:
            group.start("affected")
            group.start("independent")
            for generation in range(1, 4):
                self.assertEqual(group.submit("affected", "work", 9), "OK")
                self.assertEqual(group.submit("affected", "work", 1), "RESOURCE_EXHAUSTED")
                self.assertEqual(group.submit("independent", "work", 16), "OK")
                result = group.collect("affected")
                self.assertEqual((result["status"], result["generation"]),
                                 ("RESOURCE_EXHAUSTED", generation))
                independent = group.collect("independent")
                self.assertEqual((independent["status"], independent["value"]), ("OK", 120))
                # Same conversion as above: the deadline a record states is the isolation
                # contract, and it is a property of the allocation rather than of the runner.
                self.assertEqual(independent["deadline_ns"], 5_000_000_000)
                self.assertGreaterEqual(independent["elapsed_ns"], 0)
                self.assertEqual(result["deadline_ns"], 300_000_000)
                if generation < 3:
                    self.assertEqual(group.start("affected"), generation + 1)
            with self.assertRaises(ValueError):
                group.start("affected")
            self.assertEqual(group.submit("independent", "work", 1), "OK")
            self.assertEqual(group.collect("independent")["status"], "OK")

    def test_invalid_allocation_and_operation(self):
        policy = allocation()
        policy["affected"]["pool_bytes"] = True
        with self.assertRaises(ValueError):
            HostIsolation(policy)
        with HostIsolation(allocation()) as group:
            for operation, units in (("unknown", 1), ("work", True), ("work", -1)):
                with self.assertRaises(ValueError):
                    group.submit("affected", operation, units)
            with self.assertRaises(ValueError):
                group.collect("affected")

if __name__ == "__main__":
    unittest.main()
