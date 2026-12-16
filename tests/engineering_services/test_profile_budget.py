# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from engineering.platform.profile_budget import METRICS, evaluate, fingerprint, read_pinned


class ProfileBudgetTests(unittest.TestCase):
    def setUp(self):
        self.plan = {"schema": "zarc.profile-budget/1", "profile": "fixture",
                     "target": "reference", "configuration_sha256": "a" * 64,
                     "workload_sha256": "b" * 64, "metrics": {}}
        for metric, (unit, direction, _) in METRICS.items():
            row = {"applicable": True, "owner": "platform", "unit": unit,
                   "limit": 100, "method": "fixture-" + metric}
            if metric in ("ram", "flash"):
                row["regression"] = {"configuration_sha256": "c" * 64,
                                     "artifact_sha256": "d" * 64, "bytes": 70,
                                     "maximum_growth_bytes": 10}
            self.plan["metrics"][metric] = row
        self.approval = {"schema": "zarc.profile-budget-approval/1",
                         "plan_sha256": fingerprint(self.plan), "decision": "APPROVED",
                         "approver": "fixture-reviewer", "record_id": "fixture-review"}
        self.measurements = {"schema": "zarc.profile-budget-measurements/1",
                             "plan_sha256": fingerprint(self.plan),
                             **{k: self.plan[k] for k in ("configuration_sha256", "workload_sha256", "target")},
                             "records": []}
        for metric, (unit, direction, physical) in METRICS.items():
            n = 100 if direction == "MIN" else 70
            self.measurements["records"].append({
                "metric": metric, "unit": unit, "method": "fixture-" + metric,
                "environment": "PHYSICAL" if physical else "HOST", "artifact_sha256": "e" * 64,
                "lower": n, "upper": n})

    def rebind(self):
        self.approval["plan_sha256"] = self.measurements["plan_sha256"] = fingerprint(self.plan)

    def evaluate(self):
        result = evaluate(self.plan, self.approval, self.measurements)
        self.assertEqual(result["sha256"], fingerprint(result["record"]))
        self.assertEqual(result["record"]["acceptance"], "NOT RUN")
        self.assertFalse(result["record"]["deployment_authority"])
        return result["record"]

    def metric(self, name):
        return next(r for r in self.measurements["records"] if r["metric"] == name)

    def test_complete_candidate_does_not_claim_acceptance(self):
        result = self.evaluate()
        self.assertEqual(result["status"], "CANDIDATE_WITHIN_BUDGET")
        self.assertEqual(result["approval_authentication"], "NOT ASSERTED")
        self.assertEqual(result["physical_qualification"], "NOT RUN")

    def test_result_is_detached_from_reused_input_records(self):
        result = evaluate(self.plan, self.approval, self.measurements)
        snapshot = deepcopy(result)
        self.plan["metrics"]["ram"]["regression"]["bytes"] = 75
        self.approval["decision"] = "REJECTED"
        self.metric("ram").update(lower=99, upper=99)
        self.assertEqual(result, snapshot)
        self.assertEqual(result["sha256"], fingerprint(result["record"]))
        row = next(r for r in result["record"]["metrics"] if r["metric"] == "ram")
        row["allocation"]["regression"]["bytes"] = 1
        row["measurement"]["lower"] = 1
        result["record"]["declared_approval"]["decision"] = "APPROVED"
        self.assertEqual(self.plan["metrics"]["ram"]["regression"]["bytes"], 75)
        self.assertEqual(self.metric("ram")["lower"], 99)
        self.assertEqual(self.approval["decision"], "REJECTED")

    def test_missing_and_stale_approval_block(self):
        self.assertEqual(evaluate(self.plan, None, self.measurements)["record"]["status"], "BLOCKED")
        self.approval["plan_sha256"] = "f" * 64
        self.assertEqual(self.evaluate()["status"], "BLOCKED")
        self.rebind()
        self.approval["decision"] = "REJECTED"
        self.assertEqual(self.evaluate()["status"], "BLOCKED")

    def test_physical_timing_and_missing_measurement(self):
        self.metric("latency")["environment"] = "SIL"
        self.measurements["records"].remove(self.metric("energy"))
        result = self.evaluate()
        by = {row["metric"]: row["verdict"] for row in result["metrics"]}
        self.assertEqual(by["latency"], "PHYSICAL_EVIDENCE_REQUIRED")
        self.assertEqual(by["energy"], "MISSING_MEASUREMENT")
        self.assertEqual(result["status"], "BLOCKED")

    def test_size_regression_and_minimum_headroom(self):
        self.metric("ram").update(lower=81, upper=81)
        self.metric("headroom").update(lower=90, upper=110)
        result = self.evaluate()
        by = {row["metric"]: row for row in result["metrics"]}
        self.assertEqual(by["ram"]["regression"], "EXCEEDED")
        self.assertEqual(by["ram"]["verdict"], "EXCEEDED")
        self.assertEqual(by["headroom"]["verdict"], "UNCERTAIN")
        self.assertEqual(result["status"], "EXCEEDED")

    def test_exclusion_requires_approved_scope_and_missing_allocation_blocks(self):
        self.plan["metrics"]["energy"] = {"applicable": False, "owner": "platform",
                                          "reason": "Synthetic fixture scope only"}
        self.measurements["records"].remove(self.metric("energy"))
        self.rebind()
        self.assertEqual(self.evaluate()["status"], "CANDIDATE_WITHIN_BUDGET")
        del self.plan["metrics"]["energy"]
        self.rebind()
        self.assertEqual(self.evaluate()["status"], "BLOCKED")

    def test_scope_units_duplicates_and_bounds_refused(self):
        for mutation in (
                lambda r: r.update(configuration_sha256="f" * 64),
                lambda r: r["records"][0].update(unit="ms"),
                lambda r: r["records"][0].update(lower=True),
                lambda r: r["records"].append(deepcopy(r["records"][0])),
                lambda r: r["records"][0].update(lower=80, upper=70)):
            data = deepcopy(self.measurements)
            mutation(data)
            with self.assertRaises(ValueError):
                evaluate(self.plan, self.approval, data)

    def test_pinned_input_refuses_alteration_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "plan.json"
            raw = json.dumps(self.plan).encode()
            path.write_bytes(raw)
            self.assertEqual(read_pinned(path, sha256(raw).hexdigest()), self.plan)
            with self.assertRaises(ValueError):
                read_pinned(path, "0" * 64)
            raw = b'{"a": 1, "a": 2}'
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                read_pinned(path, sha256(raw).hexdigest())

if __name__ == "__main__":
    unittest.main()
