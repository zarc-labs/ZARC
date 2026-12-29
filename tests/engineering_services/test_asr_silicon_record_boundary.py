# SPDX-License-Identifier: Apache-2.0
"""Record-layer tests for the allocated silicon/fault-model rows (ZARC-ASR-010,
ZARC-ASR-012, ZARC-ASR-013, ZARC-ASR-028).

These requirements are written in silicon language (safety-communication fault
models, ECC/self-test collectors, external PMIC/clock/voltage monitors, FTTI).
The Python engineering modules in this cluster do not implement silicon: they
own the *allocation-record obligations* — an allocation record may not be
emitted without its exact declared fields and finite analysis values, a fault
or monitor report that is untrusted, unallocated or unknown must be refused
rather than defaulted to valid, and an allocated bounded reaction window must
fail closed at its exact deadline. What remains target-only is stated per
method: residual-error calculation, vendor facility behaviour, bench evidence
and physical detection/reaction measurement.
"""
import unittest

from engineering.platform.external_monitor_status import (
    ExternalMonitorStatus, MonitorStatusRejection)
from engineering.platform.physical_records import canonical_row, exact, identity, require
from engineering.services.lifecycle_supervision import LifecycleSupervisor


def supervisor_fixture():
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
    return LifecycleSupervisor(manifest, policies)


class PhysicalRecordIntegrityTests(unittest.TestCase):
    """ZARC-ASR-010 record half: the shared physical-record gate behind the
    allocation/campaign cluster (src/engineering/platform/physical_records.py).
    The fault-model allocation is only defensible as a record if a row missing
    or contradicting the declared analysis fields cannot be emitted at all; the
    residual-error calculation itself stays target-only."""

    FAULT_FIELDS = ("fault_model", "residual_error", "assumption_ref")

    def test_allocation_record_field_set_is_exact(self):
        # ZARC-ASR-010: physical_records.exact is the gate every physical
        # campaign/allocation row passes through; it must refuse both a record
        # that drops a required fault-analysis field and one that smuggles in
        # an undeclared extra.
        complete = {"fault_model": "comm-mask", "residual_error": "1e-9",
                    "assumption_ref": "assump-1"}
        exact(complete, self.FAULT_FIELDS)  # must not raise
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-010: record without residual_error must not allocate"):
            exact({"fault_model": "comm-mask", "assumption_ref": "a"}, self.FAULT_FIELDS)
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-010: record with undeclared extra field must not allocate"):
            exact({**complete, "unallocated": "x"}, self.FAULT_FIELDS)
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-010: non-mapping rows are refused, not coerced"):
            exact([complete], self.FAULT_FIELDS)

    def test_nonfinite_residual_breaks_canonical_emission(self):
        # ZARC-ASR-010: canonical_row is the emission path for these records;
        # a residual value of NaN/Infinity (an un-analyzed placeholder) must
        # make emission fail, while a complete record encodes deterministically.
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-010: NaN residual must not serialize into an allocation record"):
            canonical_row({"residual_error": float("nan")})
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-010: infinite residual must not serialize"):
            canonical_row({"residual_error": float("inf")})
        row = {"b": 1, "a": 2}
        self.assertEqual(canonical_row(row), canonical_row(dict(list(row.items())[::-1])),
                         msg="ZARC-ASR-010: canonical encoding must be key-order independent")
        self.assertTrue(identity("assump-1") and not identity(""),
                        msg="ZARC-ASR-010: empty assumption reference is not a valid identity")
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-010: require() must raise on falsified condition"):
            require(False, "refused")


class SiliconFaultReportValidityTests(unittest.TestCase):
    """ZARC-ASR-012 record half: lifecycle_supervision.observe is the validity
    gate for fault-collector style reports (untrusted reports refused, unknown
    codes refused rather than defaulted, valid failures escalate with a cleanup
    gate). Real ECC / hardware self-test reporting stays target-only."""

    def setUp(self):
        self.supervisor = supervisor_fixture()

    def state(self, sid):
        return self.supervisor.snapshot()["services"][sid]

    def test_unknown_or_untrusted_fault_report_is_refused_not_defaulted(self):
        s = self.supervisor
        ticket = s.begin_start("root", authorized=True)
        before = s.snapshot()
        for action in (
            lambda: s.observe("root", ticket, "ECC_CE_UNMAPPED", trusted=True),
            lambda: s.observe("root", ticket, "FAILED", trusted=False),
            lambda: s.observe("root", ticket, "READY", trusted=1),
            lambda: s.observe("root", ticket, None, trusted=True),
        ):
            with self.assertRaises(ValueError,
                                   msg="ZARC-ASR-012: an unrecognized or untrusted fault report "
                                       "must be refused, never defaulted toward readiness"):
                action()
            self.assertEqual(s.snapshot(), before,
                             msg="ZARC-ASR-012: refused reports must not mutate allocation state")
        self.assertEqual(self.state("root")["state"], "STARTING")

    def test_valid_failure_report_escalates_with_cleanup_gate(self):
        s = self.supervisor
        root = s.begin_start("root", authorized=True)
        s.observe("root", root, "READY", trusted=True)
        middle = s.begin_start("middle", authorized=True)
        s.observe("middle", middle, "READY", trusted=True)
        s.observe("root", root, "RESOURCE_EXHAUSTED", trusted=True)
        self.assertEqual(self.state("root")["state"], "FAULT",
                         msg="ZARC-ASR-012: a valid collector failure must invalidate the source")
        self.assertTrue(self.state("root")["cleanup_pending"])
        self.assertEqual(self.state("middle")["state"], "BLOCKED",
                         msg="ZARC-ASR-012: allocated escalation must propagate to dependents")
        self.assertEqual(self.state("middle")["reason"], "DEPENDENCY_UNAVAILABLE")
        self.assertFalse(s.snapshot()["mandatory_services_ready"],
                         msg="ZARC-ASR-012: readiness must not survive an unconfirmed fault")
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-012: restart must be gated on cleanup confirmation"):
            s.begin_start("root", authorized=True)
        s.confirm_cleanup("middle", middle, trusted=True)
        s.confirm_cleanup("root", root, trusted=True)
        retry = s.begin_start("root", authorized=True)
        self.assertEqual(retry, root + 1)


class ExternalMonitorStatusTests(unittest.TestCase):
    """ZARC-ASR-013 record half: external_monitor_status (the Python module that
    cites this requirement) reports allocated monitor status while never
    replacing hardware protection. PMIC/clock/voltage/thermal bench evidence
    stays target-only. NOTE for the orchestrator: this behaviour lives in
    src/engineering/platform/external_monitor_status.py, which the row's
    source_paths currently do not list."""

    def build(self):
        return ExternalMonitorStatus(
            owner="safety-owner",
            monitors={"pmic-1": {"kind": "pmic", "owner": "safety-owner"},
                      "clock-1": {"kind": "clock", "owner": "safety-owner"}})

    def test_unallocated_and_unknown_status_refused_not_defaulted(self):
        monitors = self.build()
        before = monitors.report_summary()
        with self.assertRaises(MonitorStatusRejection,
                               msg="ZARC-ASR-013: a status for an unallocated monitor must be "
                                   "refused, not auto-registered as valid"):
            monitors.report_status("pmic-9", status="VALID", actor="safety-owner")
        with self.assertRaises(MonitorStatusRejection,
                               msg="ZARC-ASR-013: an unknown status literal must be refused, "
                                   "not defaulted to VALID"):
            monitors.report_status("pmic-1", status="MAYBE", actor="safety-owner")
        with self.assertRaises(MonitorStatusRejection,
                               msg="ZARC-ASR-013: reporting requires the reviewed monitor owner"):
            monitors.report_status("pmic-1", status="INVALID", actor="someone-else")
        summary = monitors.report_summary()
        self.assertEqual(summary["refused_count"], before["refused_count"] + 3,
                         msg="ZARC-ASR-013: refusals must be counted in the record")
        self.assertEqual(summary["reported"], 0,
                         msg="ZARC-ASR-013: refused reports must not count as reported")
        with self.assertRaises(MonitorStatusRejection,
                               msg="ZARC-ASR-013: a monitor kind outside the allocation is refused"):
            ExternalMonitorStatus(owner="safety-owner",
                                  monitors={"x": {"kind": "gpio", "owner": "safety-owner"}})

    def test_status_reporting_never_replaces_hardware_protection(self):
        monitors = self.build()
        result = monitors.report_status("pmic-1", status="UNAVAILABLE", actor="safety-owner")
        self.assertEqual(result["hardware_protection"], "PRESERVED_NOT_REPLACED",
                         msg="ZARC-ASR-013: an UNAVAILABLE status must still preserve, not "
                             "replace, the independent hardware protection")
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["hardware_effect"], "NOT RUN")
        with self.assertRaises(MonitorStatusRejection,
                               msg="ZARC-ASR-013: software may never assume the monitor's "
                                   "protection role"):
            monitors.assume_protection("pmic-1", actor="safety-owner")
        summary = monitors.report_summary()
        self.assertEqual(summary["acceptance"], "NOT RUN",
                         msg="ZARC-ASR-013: the reference grants no acceptance by itself")


class FaultReactionBudgetTests(unittest.TestCase):
    """ZARC-ASR-028 record half: every in-flight supervision transition carries
    its allocated bounded window as a deadline and expiry is a fail-closed
    TIMEOUT fault at the exact boundary; the clock driving that budget is
    trust-gated. Measured detection/reaction intervals against real FTTI stay
    target-only."""

    def setUp(self):
        self.supervisor = supervisor_fixture()

    def test_allocated_window_faults_closed_at_exact_boundary(self):
        s = self.supervisor
        ticket = s.begin_start("root", authorized=True)
        s.advance(2, trusted=True)
        state = s.snapshot()["services"]["root"]
        self.assertEqual(state["state"], "STARTING")
        self.assertEqual(state["deadline"], 3,
                         msg="ZARC-ASR-028: the transition record must carry the allocated "
                             "window (startup_ticks=3) as its deadline")
        s.advance(3, trusted=True)
        state = s.snapshot()["services"]["root"]
        self.assertEqual(state["state"], "FAULT",
                         msg="ZARC-ASR-028: reaching the allocated budget boundary must fault, "
                             "not round in favour of the transition")
        self.assertEqual(state["reason"], "TIMEOUT")
        self.assertTrue(state["cleanup_pending"])
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-028: a late READY after budget expiry must not "
                                   "retroactively satisfy the reaction budget"):
            s.observe("root", ticket, "READY", trusted=True)

    def test_untrusted_or_regressed_clock_cannot_advance_budget(self):
        s = self.supervisor
        s.begin_start("root", authorized=True)
        before = s.snapshot()
        for action in (
            lambda: s.advance(1, trusted=False),
            lambda: s.advance(1, trusted="yes"),
            lambda: s.advance(True, trusted=True),
            lambda: s.advance(-1, trusted=True),
        ):
            with self.assertRaises(ValueError,
                                   msg="ZARC-ASR-028: the detection-reaction budget is only "
                                       "driven by a trusted monotonic clock"):
                action()
            self.assertEqual(s.snapshot(), before,
                             msg="ZARC-ASR-028: refused clock input must not move the budget")
        s.advance(1, trusted=True)
        self.assertEqual(s.snapshot()["tick"], 1)
        with self.assertRaises(ValueError,
                               msg="ZARC-ASR-028: the budget clock must not regress"):
            s.advance(0, trusted=True)
        self.assertEqual(s.snapshot()["services"]["root"]["state"], "STARTING")


if __name__ == "__main__":
    unittest.main()
