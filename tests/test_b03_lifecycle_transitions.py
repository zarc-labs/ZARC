# SPDX-License-Identifier: Apache-2.0
"""B03 deterministic lifecycle state-machine tests (ZARC-SVC-004/005/006/007/011).

Pure synthetic-host supervision fixtures: no engine, hardware or physical
effect. Every assertion is on logical state transitions only.
"""
import unittest

from engineering.services.lifecycle_supervision import (
    COMPLETION_OUTCOME,
    FAILURES,
    IN_FLIGHT,
    TRANSITION_TABLE,
    LifecycleSupervisor,
)


def fixture():
    def service(sid, deps, mandatory=True):
        return dict(id=sid, version="1", selected=True, mandatory=mandatory,
                    requires=["virtual"], dependencies=deps, resources=[sid],
                    allocation=dict(ram_bytes=1, flash_bytes=1, cpu_permille=1))

    manifest = dict(
        schema="zarc.service-composition/1", target="b03-fixture",
        environment="SYNTHETIC_HOST", execution_mode="isolated-host",
        capabilities={"virtual": True},
        budgets=dict(ram_bytes=6, flash_bytes=6, cpu_permille=6),
        services=[service("telemetry", ["core"], False), service("gate", ["core"]),
                  service("core", ["clock"]), service("clock", [])],
    )
    policies = {s["id"]: dict(startup_ticks=3, max_restarts=2)
                for s in manifest["services"]}
    policies["gate"]["permitted_work"] = ["heartbeat", "watchdog-feed"]
    return manifest, policies


ALL_STATES = ("NOT_STARTED", "READY", "QUIESCENT", "STOPPED", "FAULT", "BLOCKED")


class LifecycleTransitionTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.policies = fixture()
        self.supervisor = LifecycleSupervisor(self.manifest, self.policies)

    def state(self, sid):
        return self.supervisor.snapshot()["services"][sid]["state"]

    def bring_up(self, chain):
        tickets = {}
        for sid in chain:
            ticket = self.supervisor.begin_start(sid, authorized=True)
            self.supervisor.observe(sid, ticket, "READY", trusted=True)
            tickets[sid] = ticket
        return tickets

    def suspend(self, sid):
        ticket = self.supervisor.begin_suspend(sid, authorized=True)
        self.supervisor.observe(sid, ticket, "QUIESCENT", trusted=True)

    def stop(self, sid):
        ticket = self.supervisor.begin_stop(sid, authorized=True)
        self.supervisor.observe(sid, ticket, "STOPPED", trusted=True)

    def resume(self, sid):
        ticket = self.supervisor.begin_resume(sid, authorized=True)
        self.supervisor.observe(sid, ticket, "RESUMED", trusted=True)

    def reach(self, source):
        """Drive the fixture so that service `gate` sits in `source` with
        its dependency chain otherwise healthy."""
        s = self.supervisor
        if source == "NOT_STARTED":
            self.bring_up(["clock", "core"])
            return
        tickets = self.bring_up(["clock", "core", "gate"])
        if source == "READY":
            return
        if source == "QUIESCENT":
            self.suspend("gate")
            return
        if source == "STOPPED":
            self.stop("gate")
            return
        if source == "FAULT":
            s.observe("gate", tickets["gate"], "FAILED", trusted=True)
            s.confirm_cleanup("gate", tickets["gate"], trusted=True)
            return
        if source == "BLOCKED":
            s.observe("core", tickets["core"], "TIMEOUT", trusted=True)
            s.confirm_cleanup("gate", tickets["gate"], trusted=True)
            s.confirm_cleanup("core", tickets["core"], trusted=True)
            # Restore the dependency so a start from BLOCKED is admissible;
            # `gate` itself remains BLOCKED until reinitialized.
            core = s.begin_start("core", authorized=True)
            s.observe("core", core, "READY", trusted=True)
            return
        raise AssertionError(source)

    # ZARC-SVC-011: the approved transition table is the enforced contract.

    def test_transition_table_admits_only_listed_sources(self):
        begins = {"start": "begin_start", "stop": "begin_stop",
                  "suspend": "begin_suspend", "resume": "begin_resume"}
        for transition, (sources, target) in TRANSITION_TABLE.items():
            self.assertIn(target, IN_FLIGHT)
            self.assertIn(COMPLETION_OUTCOME[target],
                          ("READY", "STOPPED", "QUIESCENT", "RESUMED"))
            for source in ALL_STATES:
                with self.subTest(transition=transition, source=source):
                    self.manifest, self.policies = fixture()
                    self.supervisor = LifecycleSupervisor(self.manifest, self.policies)
                    self.reach(source)
                    action = getattr(self.supervisor, begins[transition])
                    before = self.supervisor.snapshot()
                    if source in sources:
                        self.assertIsInstance(
                            action("gate", authorized=True), int)
                        self.assertEqual(self.state("gate"), target)
                    else:
                        with self.assertRaises(ValueError):
                            action("gate", authorized=True)
                        self.assertEqual(self.supervisor.snapshot(), before)

    def test_deadline_expiry_faults_every_inflight_state(self):
        for transition, sid in (("start", "clock"), ("stop", "gate"),
                                ("suspend", "gate"), ("resume", "gate")):
            with self.subTest(transition=transition):
                self.manifest, self.policies = fixture()
                self.supervisor = LifecycleSupervisor(self.manifest, self.policies)
                s = self.supervisor
                if sid == "gate":
                    self.bring_up(["clock", "core", "gate"])
                if transition == "start":
                    s.begin_start(sid, authorized=True)
                elif transition == "stop":
                    s.begin_stop(sid, authorized=True)
                elif transition == "suspend":
                    s.begin_suspend(sid, authorized=True)
                else:
                    self.suspend(sid)
                    s.begin_resume(sid, authorized=True)
                self.assertIn(self.state(sid), IN_FLIGHT)
                s.advance(s.snapshot()["tick"] + 3, trusted=True)
                self.assertEqual(self.state(sid), "FAULT")
                self.assertEqual(s.snapshot()["services"][sid]["reason"], "TIMEOUT")
                self.assertTrue(s.snapshot()["services"][sid]["cleanup_pending"])

    def test_disallowed_and_unauthorized_transitions_never_mutate(self):
        s = self.supervisor
        self.bring_up(["clock", "core", "gate"])
        before = s.snapshot()
        for action in (
            lambda: s.begin_start("gate", authorized=True),
            lambda: s.begin_stop("telemetry", authorized=True),
            lambda: s.begin_suspend("telemetry", authorized=True),
            lambda: s.begin_resume("gate", authorized=True),
            lambda: s.begin_stop("gate", authorized=False),
            lambda: s.begin_suspend("gate", authorized=1),
            lambda: s.begin_resume("gate", authorized="yes"),
            lambda: s.begin_stop("unknown", authorized=True),
        ):
            with self.subTest(action=action), self.assertRaises(ValueError):
                action()
            self.assertEqual(s.snapshot(), before)

    # ZARC-SVC-005: quiescence rejects work outside permitted scope.

    def test_quiescent_service_rejects_work_outside_permitted_scope(self):
        s = self.supervisor
        self.bring_up(["clock", "core", "gate"])
        self.assertEqual(s.submit_work("gate", "control-command", authorized=True), 1)
        self.suspend("gate")
        self.assertEqual(self.state("gate"), "QUIESCENT")
        self.assertEqual(s.submit_work("gate", "heartbeat", authorized=True), 2)
        self.assertEqual(s.submit_work("gate", "watchdog-feed", authorized=True), 3)
        before = s.snapshot()
        for work in ("control-command", "diagnostic-write", ""):
            with self.subTest(work=work), self.assertRaises(ValueError):
                s.submit_work("gate", work, authorized=True)
        self.assertEqual(s.snapshot(), before)
        with self.assertRaises(ValueError):
            s.submit_work("gate", "heartbeat", authorized=False)
        # A service without a declared permitted scope refuses all
        # quiescent work (fail-closed default).
        self.bring_up(["telemetry"])
        self.suspend("telemetry")
        with self.assertRaises(ValueError):
            s.submit_work("telemetry", "heartbeat", authorized=True)

    def test_work_is_rejected_outside_ready_and_quiescent_states(self):
        s = self.supervisor
        s.begin_start("clock", authorized=True)  # STARTING
        before = s.snapshot()
        for sid in ("clock", "core", "gate"):
            with self.subTest(sid=sid), self.assertRaises(ValueError):
                s.submit_work(sid, "heartbeat", authorized=True)
        self.assertEqual(s.snapshot(), before)

    # ZARC-SVC-006: suspend/resume and stop/start are distinct paths.

    def test_resume_revalidates_dependencies_without_reinitialization(self):
        s = self.supervisor
        tickets = self.bring_up(["clock", "core", "gate"])
        self.suspend("gate")
        attempts_before = s.snapshot()["services"]["gate"]["attempt"]
        self.resume("gate")
        self.assertEqual(self.state("gate"), "READY")
        # Resume is not reinitialization: the start counter is unchanged.
        self.assertEqual(s.snapshot()["services"]["gate"]["attempt"], attempts_before)
        self.assertGreater(s.snapshot()["services"]["gate"]["ticket"], tickets["gate"])

    def test_resume_is_refused_while_a_dependency_is_unavailable(self):
        s = self.supervisor
        self.bring_up(["clock", "core", "gate"])
        self.suspend("gate")
        ticket = s.snapshot()["services"]["core"]["ticket"]
        s.observe("core", ticket, "RESOURCE_EXHAUSTED", trusted=True)
        self.assertEqual(self.state("gate"), "BLOCKED")
        before = s.snapshot()
        with self.assertRaises(ValueError):
            s.begin_resume("gate", authorized=True)
        self.assertEqual(s.snapshot(), before)
        # Recovery: cleaned dependents first, then fresh starts reinitialize.
        s.confirm_cleanup("gate", s.snapshot()["services"]["gate"]["ticket"],
                          trusted=True)
        s.confirm_cleanup("core", ticket, trusted=True)
        start = s.begin_start("core", authorized=True)
        s.observe("core", start, "READY", trusted=True)
        self.assertEqual(self.state("gate"), "BLOCKED")
        gate = s.begin_start("gate", authorized=True)
        s.observe("gate", gate, "READY", trusted=True)
        self.assertEqual(self.state("gate"), "READY")

    def test_stopped_service_must_reinitialize_before_readiness(self):
        s = self.supervisor
        self.bring_up(["clock", "core", "gate"])
        self.stop("gate")
        self.assertEqual(self.state("gate"), "STOPPED")
        start = s.begin_start("gate", authorized=True)
        self.assertEqual(self.state("gate"), "STARTING")
        # A resume outcome is not the completion of a fresh start.
        before = s.snapshot()
        with self.assertRaises(ValueError):
            s.observe("gate", start, "RESUMED", trusted=True)
        self.assertEqual(s.snapshot(), before)
        s.observe("gate", start, "READY", trusted=True)
        self.assertEqual(self.state("gate"), "READY")
        # Stop from QUIESCENT is also admitted and lands in STOPPED.
        self.suspend("gate")
        self.stop("gate")
        self.assertEqual(self.state("gate"), "STOPPED")

    # ZARC-SVC-004: ordered resource release after initialization failure.

    def test_failure_releases_dependent_resources_first(self):
        s = self.supervisor
        tickets = self.bring_up(["clock", "core", "gate", "telemetry"])
        s.observe("core", tickets["core"], "FAILED", trusted=True)
        self.assertEqual(self.state("core"), "FAULT")
        self.assertEqual(self.state("gate"), "BLOCKED")
        self.assertEqual(self.state("telemetry"), "BLOCKED")
        self.assertEqual(self.state("clock"), "READY")
        # Out-of-order cleanup of the failed dependency is refused without
        # mutation; a service without pending cleanup is refused as stale.
        before = s.snapshot()
        for sid, ticket in (("core", tickets["core"]), ("clock", tickets["clock"])):
            with self.subTest(sid=sid), self.assertRaises(ValueError):
                s.confirm_cleanup(sid, ticket, trusted=True)
        self.assertEqual(s.snapshot(), before)
        # Dependents are released before their dependency: one cleaned
        # dependent is still not enough.
        s.confirm_cleanup("gate", tickets["gate"], trusted=True)
        with self.assertRaises(ValueError):
            s.confirm_cleanup("core", tickets["core"], trusted=True)
        s.confirm_cleanup("telemetry", tickets["telemetry"], trusted=True)
        s.confirm_cleanup("core", tickets["core"], trusted=True)
        self.assertTrue(all(
            not entry["cleanup_pending"]
            for entry in s.snapshot()["services"].values()))

    # ZARC-SVC-007: reset invalidates prior session assumptions.

    def test_reset_invalidates_tickets_clock_and_work_counters(self):
        s = self.supervisor
        tickets = self.bring_up(["clock", "core", "gate"])
        s.submit_work("gate", "heartbeat", authorized=True)
        s.advance(5, trusted=True)
        epoch = s.snapshot()["session_epoch"]
        self.assertEqual(s.reset_session("software-reset", trusted=True), epoch + 1)
        after = s.snapshot()
        self.assertEqual(after["session_epoch"], epoch + 1)
        self.assertEqual(after["tick"], 0)
        self.assertTrue(all(entry["state"] == "NOT_STARTED"
                            for entry in after["services"].values()))
        self.assertTrue(all(entry["ticket"] == 0 and entry["attempt"] == 0
                            and entry["work_submitted"] == 0
                            and not entry["cleanup_pending"]
                            for entry in after["services"].values()))
        # Prior-session tickets are stale after reset.
        for sid, ticket in tickets.items():
            with self.subTest(sid=sid):
                with self.assertRaises(ValueError):
                    s.observe(sid, ticket, "READY", trusted=True)
                with self.assertRaises(ValueError):
                    s.confirm_cleanup(sid, ticket, trusted=True)
        # A fresh session resets work/attempt counts, but cannot reuse tickets.
        fresh = s.begin_start("clock", authorized=True)
        self.assertGreater(fresh, tickets["clock"])
        before = s.snapshot()
        with self.assertRaises(ValueError):
            s.observe("clock", tickets["clock"], "READY", trusted=True)
        self.assertEqual(s.snapshot(), before)
        s.observe("clock", fresh, "READY", trusted=True)
        self.bring_up(["core", "gate"])
        self.assertEqual(self.state("gate"), "READY")
        s.observe("clock", fresh, "FAILED", trusted=True)
        before = s.snapshot()
        with self.assertRaises(ValueError):
            s.confirm_cleanup("clock", tickets["clock"], trusted=True)
        self.assertEqual(s.snapshot(), before)

    def test_reset_requires_clean_session_and_fresh_epochs(self):
        s = self.supervisor
        self.bring_up(["clock", "core", "gate"])
        ticket = s.begin_stop("gate", authorized=True)
        before = s.snapshot()
        with self.assertRaises(ValueError):
            s.reset_session("software-reset", trusted=True)
        self.assertEqual(s.snapshot(), before)
        s.observe("gate", ticket, "STOPPED", trusted=True)
        # Stale retained epochs are refused; only the exiting session's
        # epoch is admissible retention evidence.
        with self.assertRaises(ValueError):
            s.reset_session("software-reset", trusted=True, retained={"gate": 99})
        with self.assertRaises(ValueError):
            s.reset_session("software-reset", trusted=True, retained={"nope": 1})
        self.assertEqual(s.snapshot()["session_epoch"], 1)
        epoch = s.reset_session("maintenance-cycle", trusted=True,
                                retained={"gate": 1, "core": 1})
        self.assertEqual(s.snapshot()["session_epoch"], epoch)
        self.assertEqual(s.snapshot()["retained_state"], {"core": 1, "gate": 1})
        # The next reset must reference the new epoch, not the old one.
        with self.assertRaises(ValueError):
            s.reset_session("software-reset", trusted=True, retained={"gate": 1})
        self.assertEqual(s.reset_session("software-reset", trusted=True,
                                         retained={"gate": 2}), epoch + 1)
        # Untrusted or unidentified resets are refused.
        with self.assertRaises(ValueError):
            s.reset_session("software-reset", trusted=False)
        with self.assertRaises(ValueError):
            s.reset_session("", trusted=True)

    # ZARC-SVC-013 disposition evidence within the logical model.

    def test_failure_disposition_applies_inflight_and_running_services(self):
        for failure in FAILURES:
            with self.subTest(failure=failure):
                self.manifest, self.policies = fixture()
                self.supervisor = LifecycleSupervisor(self.manifest, self.policies)
                s = self.supervisor
                self.bring_up(["clock", "core", "gate"])
                ticket = s.snapshot()["services"]["gate"]["ticket"]
                s.observe("gate", ticket, failure, trusted=True)
                self.assertEqual(self.state("gate"), "FAULT")
                self.assertEqual(s.snapshot()["services"]["gate"]["reason"], failure)
                # Containment: gate's failure does not touch its own
                # dependency chain, and mandatory readiness is withheld.
                self.assertEqual(self.state("core"), "READY")
                self.assertEqual(self.state("clock"), "READY")
                self.assertFalse(s.snapshot()["mandatory_services_ready"])


if __name__ == "__main__":
    unittest.main()