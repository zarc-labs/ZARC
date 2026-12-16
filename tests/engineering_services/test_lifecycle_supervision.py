# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.services.composition import MAX_BUDGET
from engineering.services.lifecycle_supervision import LifecycleSupervisor


def fixture():
    def service(sid, deps, mandatory=True):
        return dict(id=sid, version="1", selected=True, mandatory=mandatory,
                    requires=["virtual"], dependencies=deps, resources=[sid],
                    allocation=dict(ram_bytes=1, flash_bytes=1, cpu_permille=1))

    manifest = dict(
        schema="zarc.service-composition/1", target="fixture",
        environment="SYNTHETIC_HOST", execution_mode="isolated-host",
        capabilities={"virtual": True},
        budgets=dict(ram_bytes=4, flash_bytes=4, cpu_permille=4),
        services=[service("leaf", ["middle"]), service("independent", [], False),
                  service("middle", ["root"]), service("root", [])],
    )
    policies = {s["id"]: dict(startup_ticks=3, max_restarts=1)
                for s in manifest["services"]}
    return manifest, policies


class LifecycleSupervisionTests(unittest.TestCase):
    def setUp(self):
        self.supervisor = LifecycleSupervisor(*fixture())

    def ready(self, sid):
        attempt = self.supervisor.begin_start(sid, authorized=True)
        self.supervisor.observe(sid, attempt, "READY", trusted=True)
        return attempt

    def state(self, sid):
        return self.supervisor.snapshot()["services"][sid]["state"]

    def test_dependency_order_and_observed_readiness(self):
        s = self.supervisor
        with self.assertRaises(ValueError):
            s.begin_start("middle", authorized=True)
        attempt = s.begin_start("root", authorized=True)
        self.assertEqual(self.state("root"), "STARTING")
        self.assertFalse(s.snapshot()["mandatory_services_ready"])
        s.observe("root", attempt, "READY", trusted=True)
        self.ready("middle")
        self.ready("leaf")
        self.assertTrue(s.snapshot()["mandatory_services_ready"])
        self.assertEqual(self.state("independent"), "NOT_STARTED")

    def test_failure_containment_and_explicit_recovery(self):
        s = self.supervisor
        root = self.ready("root")
        middle = self.ready("middle")
        leaf = self.ready("leaf")
        independent = self.ready("independent")
        s.observe("root", root, "RESOURCE_EXHAUSTED", trusted=True)
        self.assertEqual(self.state("root"), "FAULT")
        self.assertEqual(self.state("middle"), "BLOCKED")
        self.assertEqual(self.state("leaf"), "BLOCKED")
        self.assertEqual(self.state("independent"), "READY")
        self.assertEqual(s.snapshot()["services"]["independent"]["attempt"], independent)
        self.assertFalse(s.snapshot()["mandatory_services_ready"])
        with self.assertRaises(ValueError):
            s.observe("middle", middle, "READY", trusted=True)
        before = s.snapshot()
        for action in (
            lambda: s.begin_start("root", authorized=True),
            lambda: s.confirm_cleanup("root", root, trusted=True),
            lambda: s.confirm_cleanup("middle", middle, trusted=True),
            lambda: s.confirm_cleanup("leaf", leaf, trusted=False),
            lambda: s.confirm_cleanup("leaf", leaf + 1, trusted=True),
        ):
            with self.assertRaises(ValueError):
                action()
            self.assertEqual(s.snapshot(), before)
        s.confirm_cleanup("leaf", leaf, trusted=True)
        s.confirm_cleanup("middle", middle, trusted=True)
        s.confirm_cleanup("root", root, trusted=True)
        self.assertEqual(self.ready("root"), root + 1)
        self.assertEqual(self.state("middle"), "BLOCKED")
        self.assertEqual(self.state("leaf"), "BLOCKED")
        with self.assertRaises(ValueError):
            s.begin_start("leaf", authorized=True)
        self.assertEqual(self.ready("middle"), middle + 1)
        self.ready("leaf")
        self.assertTrue(s.snapshot()["mandatory_services_ready"])

    def test_deadline_boundary_and_late_completion(self):
        s = self.supervisor
        attempt = s.begin_start("root", authorized=True)
        s.advance(2, trusted=True)
        self.assertEqual(self.state("root"), "STARTING")
        s.advance(3, trusted=True)
        self.assertEqual(self.state("root"), "FAULT")
        self.assertEqual(s.snapshot()["services"]["root"]["reason"], "TIMEOUT")
        with self.assertRaises(ValueError):
            s.observe("root", attempt, "READY", trusted=True)
        s.confirm_cleanup("root", attempt, trusted=True)
        retry = s.begin_start("root", authorized=True)
        with self.assertRaises(ValueError):
            s.observe("root", attempt, "READY", trusted=True)
        s.advance(5, trusted=True)
        s.observe("root", retry, "READY", trusted=True)
        self.assertEqual(self.state("root"), "READY")

    def test_pending_dependent_is_invalidated(self):
        s = self.supervisor
        root = self.ready("root")
        self.ready("independent")
        pending = s.begin_start("middle", authorized=True)
        s.observe("root", root, "FAILED", trusted=True)
        self.assertEqual(self.state("middle"), "BLOCKED")
        self.assertEqual(self.state("independent"), "READY")
        with self.assertRaises(ValueError):
            s.observe("middle", pending, "READY", trusted=True)

    def test_restart_budget(self):
        s = self.supervisor
        first = self.ready("root")
        s.observe("root", first, "TIMEOUT", trusted=True)
        s.confirm_cleanup("root", first, trusted=True)
        second = self.ready("root")
        s.observe("root", second, "FAILED", trusted=True)
        s.confirm_cleanup("root", second, trusted=True)
        before = s.snapshot()
        with self.assertRaises(ValueError):
            s.begin_start("root", authorized=True)
        self.assertEqual(s.snapshot(), before)

    def test_refusals_do_not_mutate_state(self):
        s = self.supervisor
        attempt = s.begin_start("root", authorized=True)
        before = s.snapshot()
        for action in (
            lambda: s.begin_start("root", authorized=True),
            lambda: s.begin_start("independent", authorized=1),
            lambda: s.begin_start("unknown", authorized=True),
            lambda: s.observe("root", attempt, "READY", trusted=1),
            lambda: s.observe("root", True, "READY", trusted=True),
            lambda: s.observe("root", attempt, "UNKNOWN", trusted=True),
            lambda: s.advance(1, trusted=False),
            lambda: s.advance(True, trusted=True),
            lambda: s.advance(-1, trusted=True),
        ):
            with self.subTest(action=action), self.assertRaises(ValueError):
                action()
            self.assertEqual(s.snapshot(), before)

    def test_invalid_configuration_and_policy_refused(self):
        manifest, policies = fixture()
        manifest["budgets"]["ram_bytes"] -= 1
        with self.assertRaises(ValueError):
            LifecycleSupervisor(manifest, policies)
        manifest, policies = fixture()
        manifest["services"][-1]["dependencies"] = ["leaf"]
        with self.assertRaises(ValueError):
            LifecycleSupervisor(manifest, policies)
        manifest, policies = fixture()
        policies["root"]["startup_ticks"] = 0
        with self.assertRaises(ValueError):
            LifecycleSupervisor(manifest, policies)
        manifest, policies = fixture()
        del policies["root"]
        with self.assertRaises(ValueError):
            LifecycleSupervisor(manifest, policies)
        manifest, policies = fixture()
        manifest.update(environment="SIL", execution_mode="native-sil")
        with self.assertRaises(ValueError):
            LifecycleSupervisor(manifest, policies)

    def test_policy_identity_and_configuration_are_frozen(self):
        manifest, policies = fixture()
        s = LifecycleSupervisor(manifest, policies)
        before = s.snapshot()
        policies["root"]["startup_ticks"] = 1
        manifest["services"][-1]["dependencies"] = ["leaf"]
        self.assertEqual(s.snapshot(), before)
        s.begin_start("root", authorized=True)
        s.advance(1, trusted=True)
        self.assertEqual(s.snapshot()["services"]["root"]["state"], "STARTING")
        manifest, policies = fixture()
        policies["root"]["startup_ticks"] = 1
        other = LifecycleSupervisor(manifest, policies).snapshot()
        self.assertEqual(other["manifest_sha256"], before["manifest_sha256"])
        self.assertNotEqual(other["policy_sha256"], before["policy_sha256"])

    def test_zero_restart_budget(self):
        manifest, policies = fixture()
        policies["root"]["max_restarts"] = 0
        s = LifecycleSupervisor(manifest, policies)
        attempt = s.begin_start("root", authorized=True)
        s.advance(3, trusted=True)
        s.confirm_cleanup("root", attempt, trusted=True)
        with self.assertRaises(ValueError):
            s.begin_start("root", authorized=True)
        with self.assertRaises(ValueError):
            s.observe("root", attempt, "READY", trusted=True)

    def test_clock_overflow_regression_and_detached_snapshot(self):
        s = self.supervisor
        s.advance(MAX_BUDGET - 2, trusted=True)
        before = s.snapshot()
        with self.assertRaises(ValueError):
            s.begin_start("root", authorized=True)
        with self.assertRaises(ValueError):
            s.advance(MAX_BUDGET - 3, trusted=True)
        with self.assertRaises(ValueError):
            s.advance(MAX_BUDGET + 1, trusted=True)
        self.assertEqual(s.snapshot(), before)
        before["services"]["root"]["state"] = "READY"
        self.assertEqual(self.state("root"), "NOT_STARTED")
        self.assertEqual(s.snapshot()["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
