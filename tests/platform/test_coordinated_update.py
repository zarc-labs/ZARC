# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.coordinated_update import CoordinatedUpdate, UpdateNode


class CoordinatedUpdateTests(unittest.TestCase):
    def fixture(self, pairs=None, order=("core", "guest")):
        return CoordinatedUpdate((UpdateNode("core", 1, 2), UpdateNode("guest", 1, 2, ("core",))),
                                 order, {("core", "guest"): frozenset({(1, 1), (2, 1), (2, 2)}) if pairs is None else pairs})

    def test_dependency_order_and_mixed_revisions(self):
        model = self.fixture()
        with self.assertRaises(ValueError):
            model.advance("guest", available=True, healthy=True)
        report = model.advance("core", available=True, healthy=True)
        self.assertEqual(report["versions"], {"core": 2, "guest": 1})
        report = model.advance("guest", available=True, healthy=True)
        self.assertEqual(report["state"], "complete")
        self.assertFalse(report["production_authority"])

    def test_unapproved_intermediate_and_wrong_order(self):
        with self.assertRaises(ValueError):
            self.fixture(frozenset({(1, 1), (2, 2)}))
        with self.assertRaises(ValueError):
            self.fixture(order=("guest", "core"))

    def test_offline_interruption_and_health_failure(self):
        for outcome, values in (("offline", {"available": False, "healthy": True}),
                                ("interrupted", {"available": True, "healthy": True, "interrupted": True}),
                                ("rolled back", {"available": True, "healthy": False})):
            model = self.fixture()
            model.advance("core", available=True, healthy=True)
            report = model.advance("guest", **values)
            self.assertEqual(report["state"], "held")
            self.assertEqual(report["versions"], {"core": 2, "guest": 1})
            self.assertEqual(report["events"][-1]["outcome"], outcome)
            with self.assertRaises(ValueError):
                model.advance("guest", available=True, healthy=True)
            model.resume()
            self.assertEqual(model.advance("guest", available=True, healthy=True)["state"], "complete")

    def test_report_does_not_mutate_state(self):
        model = self.fixture()
        report = model.advance("core", available=True, healthy=True)
        report["versions"]["core"] = 0
        report["events"][0]["outcome"] = "other"
        self.assertEqual(model.observe()["versions"]["core"], 2)
        self.assertEqual(model.observe()["events"][0]["outcome"], "installed")


    def test_explicit_reverse_recovery_and_retry(self):
        model = self.fixture()
        model.advance("core", available=True, healthy=True)
        model.advance("guest", available=True, healthy=False)
        before = model.observe()
        for identity, authority in (("core", False), ("core", 1), ("guest", True)):
            with self.assertRaises(ValueError):
                model.rollback_last(identity, recovery_authorized=authority)
            self.assertEqual(model.observe(), before)
        recovered = model.rollback_last("core", recovery_authorized=True)
        self.assertEqual(recovered["versions"], {"core": 1, "guest": 1})
        self.assertEqual(recovered["state"], "held")
        self.assertEqual(recovered["next_node"], "core")
        self.assertEqual(recovered["events"][-1]["outcome"], "virtual recovery")
        with self.assertRaises(ValueError):
            model.advance("core", available=True, healthy=True)
        model.resume()
        model.advance("core", available=True, healthy=True)
        model.advance("guest", available=True, healthy=True)
        with self.assertRaises(ValueError):
            model.rollback_last("core", recovery_authorized=True)
        self.assertEqual(model.rollback_last("guest", recovery_authorized=True)["versions"],
                         {"core": 2, "guest": 1})
        self.assertEqual(model.rollback_last("core", recovery_authorized=True)["versions"],
                         {"core": 1, "guest": 1})
        with self.assertRaises(ValueError):
            model.rollback_last("core", recovery_authorized=True)

    def test_recovery_requires_held_or_complete_state(self):
        model = self.fixture()
        model.advance("core", available=True, healthy=True)
        before = model.observe()
        with self.assertRaises(ValueError):
            model.rollback_last("core", recovery_authorized=True)
        self.assertEqual(model.observe(), before)

if __name__ == "__main__":
    unittest.main()
