# SPDX-License-Identifier: Apache-2.0
"""Behavioural coverage for delegated accelerator budgets and observer context limits.

Rows:
  ZARC-SYS-009 (G2) - allocate authority, explicit resource budgets and
      unavailable-state semantics to delegated DSP/GPU/NPU/specialized-control
      accelerators.  Implementation: engineering.platform.state_ownership.
  ZARC-RT-018 (G2) - observer execution context, notification and wait limits.
      Implementation: engineering.platform.runnable_allocations.

Both classes also carry a load-bearing proof: the guarded predicate is
neutralised in memory (never on disk) and the same input is shown to be
admitted, so the refusals asserted above come from that predicate.
"""
import copy
import inspect
import unittest
from pathlib import Path

from engineering.platform import runnable_allocations, state_ownership
from engineering.platform.runnable_allocations import validate_runnables
from engineering.platform.state_ownership import (ACCELERATOR_BUDGETS, MAX_BUDGET,
                                                 check_accelerator_workload,
                                                 validate_accelerator_allocation)


def neutralise(module, obsolete, replacement):
    """Return a module namespace whose single named guard has been relaxed."""
    source = Path(inspect.getsourcefile(module)).read_text(encoding="utf-8-sig")
    if obsolete not in source:
        raise AssertionError(f"anti-vacuity anchor disappeared from {module.__name__}: {obsolete!r}")
    namespace = {"__name__": f"{module.__name__}_neutralised", "__package__": module.__package__}
    exec(compile(source.replace(obsolete, replacement, 1),
                 f"<neutralised {module.__name__}>", "exec"), namespace)
    return namespace


class AcceleratorBudgetAuthorityTests(unittest.TestCase):
    """ZARC-SYS-009: allocated budgets are compared per axis and honoured."""

    def setUp(self):
        self.digest = "c" * 64
        self.doc = {"schema": "zarc.accelerator-allocation/1", "build_sha256": self.digest,
                    "principals": ["platform", "app"],
                    "accelerators": [
                        {"id": "gpu0", "kind": "gpu", "authority": "platform",
                         # deliberately out of ACCELERATOR_BUDGETS order
                         "budget": {"io_messages": 8, "memory_bytes": 4096, "cpu_ticks": 100},
                         "unavailable_state": "REFUSE_WORK", "decision_ref": "approval-1"},
                        {"id": "npu0", "kind": "npu", "authority": "app",
                         "budget": {"cpu_ticks": 50, "memory_bytes": 1024, "io_messages": 4},
                         "unavailable_state": "FALLBACK_REVIEW", "decision_ref": "approval-2"}]}
        self.allocation = validate_accelerator_allocation(
            copy.deepcopy(self.doc), expected_build_sha256=self.digest)

    def work(self, accelerator, state="EXECUTED", **used):
        record = {"accelerator": accelerator, "state": state,
                  **{name: used.get(name, 0) for name in ACCELERATOR_BUDGETS}}
        return check_accelerator_workload(self.allocation, record)

    def test_budget_axes_are_computed_per_axis(self):
        """ZARC-SYS-009: check_accelerator_workload names each exceeded axis.

        Two-axis overrun reports both axes in ACCELERATOR_BUDGETS order while a
        single-axis overrun reports only that axis, so the verdict is computed
        from the allocated bounds and not a constant.
        """
        both = self.work("gpu0", memory_bytes=5000, io_messages=9, cpu_ticks=0)
        self.assertEqual(both["result"], "EXCEEDED",
                         msg="ZARC-SYS-009: memory/io overrun must not be admitted")
        self.assertEqual(both["reason"], "memory_bytes,io_messages",
                         msg="ZARC-SYS-009: exceeded axis set is computed per axis")
        self.assertIsNone(both["value"], msg="ZARC-SYS-009: overruns report no consumption")
        one = self.work("gpu0", io_messages=9)
        self.assertEqual((one["result"], one["reason"]), ("EXCEEDED", "io_messages"),
                         msg="ZARC-SYS-009: only the violated axis is reported")

    def test_allocated_budget_boundary_is_inclusive_and_normalised(self):
        """ZARC-SYS-009: spending exactly the allocated budget stays WITHIN."""
        row = self.allocation["allocations"][0]
        self.assertEqual(list(row["budget"]), list(ACCELERATOR_BUDGETS),
                         msg="ZARC-SYS-009: budget axes are the declared explicit set")
        self.assertEqual(row["budget"], {"cpu_ticks": 100, "memory_bytes": 4096, "io_messages": 8},
                         msg="ZARC-SYS-009: allocated bounds are carried into the validation")
        exact = self.work("gpu0", cpu_ticks=100, memory_bytes=4096, io_messages=8)
        self.assertEqual(exact["result"], "WITHIN", msg="ZARC-SYS-009: boundary spend is in budget")
        self.assertEqual(exact["value"], row["budget"])
        over = self.work("gpu0", cpu_ticks=101)
        self.assertEqual(over["reason"], "cpu_ticks", msg="ZARC-SYS-009: one tick over is refused")
        ceiling = {"schema": "zarc.accelerator-allocation/1", "build_sha256": self.digest,
                   "principals": ["platform"],
                   "accelerators": [{"id": "dsp0", "kind": "dsp", "authority": "platform",
                                     "budget": {"cpu_ticks": MAX_BUDGET, "memory_bytes": 1,
                                                "io_messages": 1},
                                     "unavailable_state": "REFUSE_WORK", "decision_ref": "ap"}]}
        bounded = validate_accelerator_allocation(ceiling, expected_build_sha256=self.digest)
        self.assertEqual(check_accelerator_workload(
            bounded, {"accelerator": "dsp0", "state": "EXECUTED", "cpu_ticks": MAX_BUDGET,
                      "memory_bytes": 0, "io_messages": 0})["result"], "WITHIN",
            msg="ZARC-SYS-009: MAX_BUDGET is an admissible allocation ceiling, inclusive")
        with self.assertRaisesRegex(ValueError, "accelerator budget out of bounds"):
            ceiling["accelerators"][0]["budget"]["cpu_ticks"] = MAX_BUDGET + 1
            validate_accelerator_allocation(ceiling, expected_build_sha256=self.digest)

    def test_unavailable_state_semantics_are_per_accelerator(self):
        """ZARC-SYS-009: an unavailable workload honours that device's own semantics."""
        honored = [self.work("gpu0", state="UNAVAILABLE"), self.work("npu0", state="UNAVAILABLE")]
        self.assertEqual([r["result"] for r in honored], ["UNAVAILABLE_HONORED"] * 2,
                         msg="ZARC-SYS-009: unavailable workloads are honoured, not executed")
        self.assertEqual([r["reason"] for r in honored], ["REFUSE_WORK", "FALLBACK_REVIEW"],
                         msg="ZARC-SYS-009: reason is the allocated unavailable_state of that device")
        with self.assertRaisesRegex(ValueError, "unavailable workload cannot claim consumption"):
            self.work("npu0", state="UNAVAILABLE", memory_bytes=1)
        unknown = self.work("dsp9", state="UNAVAILABLE")
        self.assertEqual((unknown["result"], unknown["reason"]), ("UNAVAILABLE", "UNKNOWN_ALLOCATION"),
                         msg="ZARC-SYS-009: an unallocated device yields no budget claim")
        self.assertEqual(unknown["acceptance"], "NOT RUN")
        self.assertEqual(self.allocation["provider_authority"], "NOT ASSESSED",
                         msg="ZARC-SYS-009: provider authority is out of scope of this validation")
        with self.assertRaisesRegex(ValueError, "undeclared accelerator authority"):
            bad = copy.deepcopy(self.doc)
            bad["accelerators"][0]["authority"] = "stranger"
            validate_accelerator_allocation(bad, expected_build_sha256=self.digest)

    def test_budget_quantity_and_inventory_guards_are_load_bearing(self):
        """ZARC-SYS-009 anti-vacuity: relax one predicate and the refusals vanish."""
        strict = {"schema": "zarc.accelerator-allocation/1", "build_sha256": self.digest,
                  "principals": ["platform"],
                  "accelerators": [{"id": "gpu9", "kind": "gpu", "authority": "platform",
                                    "budget": {"cpu_ticks": 0, "memory_bytes": True,
                                               "io_messages": MAX_BUDGET + 1},
                                    "unavailable_state": "REFUSE_WORK", "decision_ref": "ap"}]}
        for value in (0, True, MAX_BUDGET + 1, 1.0):
            bad = copy.deepcopy(strict)
            bad["accelerators"][0]["budget"]["cpu_ticks"] = value
            with self.subTest(value=value), self.assertRaisesRegex(
                    ValueError, "accelerator budget out of bounds"):
                validate_accelerator_allocation(bad, expected_build_sha256=self.digest)
        loose = neutralise(state_ownership,
                           "if type(value) is not int or not 1 <= value <= MAX_BUDGET:",
                           "if False:")
        accepted = loose["validate_accelerator_allocation"](
            copy.deepcopy(strict), expected_build_sha256=self.digest)
        self.assertEqual(accepted["validation"], "VALID",
                         msg="ZARC-SYS-009: the bounds predicate alone refused this budget")

        with self.assertRaisesRegex(ValueError, "unavailable workload cannot claim consumption"):
            self.work("gpu0", state="UNAVAILABLE", memory_bytes=1)
        silent = neutralise(state_ownership, "if any(used.values()):", "if False:")
        self.assertEqual(silent["check_accelerator_workload"](
            self.allocation, {"accelerator": "gpu0", "state": "UNAVAILABLE", "cpu_ticks": 0,
                              "memory_bytes": 1, "io_messages": 0})["result"],
            "UNAVAILABLE_HONORED",
            msg="ZARC-SYS-009: only that predicate stops an unavailable device from "
                "reporting spend")


class ObserverContextLimitTests(unittest.TestCase):
    """ZARC-RT-018: observer execution context, notification and wait limits."""

    def setUp(self):
        self.build = "a" * 64
        self.na = lambda reason="observer runs on the notifying context": {
            "not_applicable": reason, "approval_ref": "decision-1"}
        self.context = {"id": "zbus-obs", "kind": "callback", "owner": "local",
                        "trigger": "event", "trigger_ref": "chan-imu",
                        "period_ns": self.na(), "deadline_ns": self.na(), "priority": 3,
                        "blocking_ns": self.na(), "approval_ref": "decision-2",
                        "limits": {"cpu_ns": 500, "stack_bytes": self.na(), "heap_bytes": 0,
                                   "queue_items": 4, "io_bytes_per_activation": 16}}
        self.manifest = {"schema": "zarc.runnable-allocations/1", "build_sha256": self.build,
                         "priority_min": -8, "priority_max": 15, "contexts": [self.context]}

    def validate(self, manifest=None):
        return validate_runnables(copy.deepcopy(manifest or self.manifest),
                                  expected_build_sha256=self.build)

    def test_observer_execution_kinds_have_distinct_stack_rules(self):
        """ZARC-RT-018: a callback observer inherits its notifying stack; a provider needs its own."""
        projected = self.validate()["inventory"]["contexts"]
        self.assertEqual(projected, [{"id": "zbus-obs", "kind": "callback", "owner": "local",
                                      "stack_bytes": 0}],
                         msg="ZARC-RT-018: approved inapplicability projects to a zero own-stack")
        vendor = copy.deepcopy(self.context)
        vendor.update(id="vendor-obs", kind="provider")
        with self.assertRaisesRegex(ValueError, "independent runnable needs a stack allocation"):
            self.validate(dict(self.manifest, contexts=[vendor]))
        vendor["limits"]["stack_bytes"] = 2048
        paired = self.validate(dict(self.manifest, contexts=[copy.deepcopy(self.context), vendor]))
        self.assertEqual({row["id"]: row["stack_bytes"] for row in paired["inventory"]["contexts"]},
                         {"zbus-obs": 0, "vendor-obs": 2048},
                         msg="ZARC-RT-018: an explicit provider stack is carried into the inventory")

    def test_wait_limits_are_bounded_only_by_a_declared_deadline(self):
        """ZARC-RT-018: blocking time is capped by a declared deadline, never invented."""
        self.context["blocking_ns"] = 9000
        self.assertEqual(self.validate()["validation"], "VALID",
                         msg="ZARC-RT-018: with an approved N/A deadline no wait bound is implied")
        self.context["deadline_ns"] = 5000
        with self.assertRaisesRegex(ValueError, "blocking exceeds deadline"):
            self.validate()
        self.context["deadline_ns"] = 9000
        self.context["blocking_ns"] = 0
        self.assertEqual(self.validate()["validation"], "VALID",
                         msg="ZARC-RT-018: an explicit zero wait allocation is admissible")
        self.context["deadline_ns"] = 0
        with self.assertRaisesRegex(ValueError, "invalid allocation quantity",
                                    msg="ZARC-RT-018: a deadline of zero is not an approved N/A"):
            self.validate()

    def test_notification_budgets_must_be_declared_and_are_enforced(self):
        """ZARC-RT-018: queue depth and CPU cost per activation are explicit allocations."""
        for mutate, message in (
                (lambda row: row["limits"].pop("queue_items"), "incomplete resource allocation"),
                (lambda row: row["limits"].update(queue_items=True),
                 "missing allocation or approved inapplicability"),
                (lambda row: row["limits"].update(queue_items=-1), "invalid allocation quantity"),
                (lambda row: row.update(period_ns=1000),
                 "nonperiodic context requires explicit period inapplicability")):
            broken = copy.deepcopy(self.manifest)
            mutate(broken["contexts"][0])
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                validate_runnables(broken, expected_build_sha256=self.build)
        periodic = copy.deepcopy(self.context)
        periodic.update(trigger="periodic", period_ns=1000, deadline_ns=self.na())
        periodic["limits"]["cpu_ns"] = 2000
        with self.assertRaisesRegex(ValueError, "CPU allocation exceeds period"):
            self.validate(dict(self.manifest, contexts=[periodic]))
        periodic["limits"]["cpu_ns"] = 900
        periodic["limits"]["queue_items"] = self.na("unbounded host queue")
        self.assertEqual(self.validate(dict(self.manifest, contexts=[periodic]))["validation"],
                         "VALID", msg="ZARC-RT-018: declared inapplicability is a distinct state "
                                       "from a zero allocation")

    def test_context_and_wait_guards_are_load_bearing(self):
        """ZARC-RT-018 anti-vacuity: relax one predicate and the manifest is admitted."""
        self.context["blocking_ns"] = 9000
        self.context["deadline_ns"] = 5000
        with self.assertRaisesRegex(ValueError, "blocking exceeds deadline"):
            self.validate()
        loose = neutralise(runnable_allocations, "if blocking is not None and blocking > deadline:",
                           "if False:")
        loose["validate_runnables"](copy.deepcopy(self.manifest), expected_build_sha256=self.build)
        self.context["deadline_ns"] = self.na()

        unstacked = copy.deepcopy(self.context)
        unstacked.update(id="vendor-obs", kind="vendor")
        with self.assertRaisesRegex(ValueError, "independent runnable needs a stack allocation"):
            self.validate(dict(self.manifest, contexts=[unstacked]))
        permissive = neutralise(runnable_allocations,
                                'if kind in {"thread", "workqueue", "vendor", "provider"} and not stack:',
                                "if False:")
        permissive["validate_runnables"](dict(self.manifest, contexts=[copy.deepcopy(unstacked)]),
                                         expected_build_sha256=self.build)
        self.assertEqual(
            loose["validate_runnables"](copy.deepcopy(self.manifest),
                                        expected_build_sha256=self.build)["validation"], "VALID",
            msg="ZARC-RT-018: each neutralised predicate alone admitted a manifest the "
                "shipping module refuses")


if __name__ == "__main__":
    unittest.main()
