# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.platform.physical_campaign import DAY_NS, DOMAINS, assessment, review_campaign
from engineering.platform.physical_approval import REQUIREMENTS
from engineering.platform.physical_artifacts import PLAN_ARTIFACTS, EVIDENCE_ITEMS
from engineering.services.trust import openssl, sign_development
from engineering.platform.physical_records import canonical_row


class PhysicalCampaignTests(unittest.TestCase):
    def setUp(self):
        inventory = [{"kind": "service", "id": "local", "classification": "engineering"}]
        policy = {"profile": "G1-C-LAB", "grants": {"reader": ["engineering"]}}
        self.plan = {
            "profile": "G1-C-LAB", "target": "fixture", "workload_sha256": "a"*64,
            "configuration_sha256": "b"*64, "source_commit": "c"*40,
            "response_time_analysis_sha256": "d"*64,
            "deadline_ns": 10_000_000, "period_ns": DAY_NS//2,
            "resource_interval_ns": DAY_NS//2, "campaign_epoch": 1,
            "uncertainty_ns": 100, "release_jitter_ns": 0,
            "memory": {"flash": {"budget_bytes": 100, "allocations": ["image"], "high_water_allocations": []},
                       "ram": {"budget_bytes": 100, "allocations": ["stack"], "high_water_allocations": ["stack"]}},
            "queues": {"local": 10},
            "indicators": {d: {"allocated": False, "reason": "fixture exclusion"} for d in DOMAINS},
            "inventory": inventory, "inventory_sha256": sha256_object(inventory),
            "observation_policy": policy, "observation_policy_sha256": sha256_object(policy),
        }
        self.plan["indicators"]["cpu"] = {"allocated": True, "owner": "runtime",
            "unit": "ns", "interval_ns": DAY_NS//2, "tolerance": 1}
        self.rows = [(0, 0, 1000), (1, DAY_NS//2, DAY_NS//2+1000)]
        self.evidence = {
            "plan_sha256": sha256_object(self.plan), "scope": "PHYSICAL_TARGET",
            "instrument_calibration_sha256": "a"*64, "start_ns": 0, "stop_ns": DAY_NS,
            "timing_drops": 0,
            "linker_map_sha256": "b"*64, "memory_trace_sha256": "c"*64,
            "memory": {"flash": {"allocated_bytes": {"image": 80}, "high_water_bytes": {}},
                       "ram": {"allocated_bytes": {"stack": 80}, "high_water_bytes": {"stack": 60}}},
            "queues": {"local": 7}, "queue_trace_sha256": "d"*64,
            "separate_saturation_report_sha256": "e"*64,
            "indicators": {d: {"validity": "UNAVAILABLE", "reason": "fixture exclusion"} for d in DOMAINS},
            "observations": [],
        }
        self.evidence["indicators"]["cpu"] = {"validity": "VALID", "unit": "ns",
            "owner": "runtime", "source_sha256": "1"*64, "independent_sha256": "2"*64,
            "timestamp_ns": 100, "independent_timestamp_ns": 101,
            "value": 20, "independent_value": 21, "drops": 0}

    def run_assessment(self, placement_observation=None, review_inputs=None):
        rows = [dict(self.evidence["indicators"]["cpu"], domain="cpu", sequence=0),
                dict(self.evidence["indicators"]["cpu"], domain="cpu", sequence=1)]
        if rows[0]["validity"] != "VALID":
            rows = [dict(row, owner="runtime", unit="ns", source_sha256="1"*64, drops=0,
                         timestamp_ns=index*(DAY_NS//2)+100) for index,row in enumerate(rows)]
        else:
            rows[1]["timestamp_ns"] += DAY_NS//2
            rows[1]["independent_timestamp_ns"] += DAY_NS//2
        self.evidence["indicator_trace_sha256"] = hashlib.sha256(b"".join(map(canonical_row,rows))).hexdigest()
        self.evidence["timing_sha256"] = hashlib.sha256("".join(
            f"{s},{r},{c}\n" for s,r,c in self.rows).encode("ascii")).hexdigest()
        memory_rows = self.resource_rows("ram.stack", self.evidence["memory"]["ram"]["allocated_bytes"]["stack"],
                                         self.evidence["memory"]["ram"]["high_water_bytes"]["stack"])
        queue_rows = self.resource_rows("local", self.plan["queues"]["local"], self.evidence["queues"].get("local", 0))
        for kind, stream in (("memory", memory_rows), ("queue", queue_rows)):
            self.evidence[kind+"_trace_sha256"] = hashlib.sha256(b"".join(map(canonical_row, stream))).hexdigest()
        kwargs = dict(principal="reader", indicator_rows=iter(rows),
                      memory_rows=iter(memory_rows), queue_rows=iter(queue_rows),
                      placement_observation=placement_observation)
        if review_inputs is not None:
            return review_campaign(self.plan, self.evidence, iter(self.rows), **kwargs, **review_inputs)
        return assessment(self.plan, self.evidence, iter(self.rows),
                          reviewed_plan_sha256=sha256_object(self.plan), **kwargs)

    @staticmethod
    def resource_rows(resource, capacity, peak):
        return [{"resource": resource, "sequence": n, "timestamp_ns": n*(DAY_NS//2),
                 "epoch": 1, "capacity": capacity, "current": 0, "peak": peak,
                 "drops": 0, "source_sha256": "a"*64} for n in range(3)]

    def test_candidate_not_acceptance(self):
        result = self.run_assessment()
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["placement_binding"]["result"], "NOT ASSESSED")
        for key in ("RT-010", "RT-012", "RT-013", "SVC-029"):
            self.assertEqual(result["results"][key]["result"], "PASS")
        self.assertEqual(result["results"]["SVC-028"]["catalog"]["descriptors"][0]["state"], "UNKNOWN")

    def test_assessment_retains_exact_evidence_for_external_review(self):
        first = self.run_assessment()
        self.assertEqual(first["source_commit"], self.plan["source_commit"])
        self.assertEqual(first["configuration_sha256"], self.plan["configuration_sha256"])
        self.assertEqual(first["evidence_sha256"], sha256_object(self.evidence))
        # A different retained calibration identity must change the review
        # input even when arithmetic outcomes happen to be identical.
        self.evidence["instrument_calibration_sha256"] = "f"*64
        second = self.run_assessment()
        self.assertEqual(first["results"], second["results"])
        self.assertNotEqual(first["evidence_sha256"], second["evidence_sha256"])
        self.assertEqual(second["evidence_sha256"], sha256_object(self.evidence))
        self.assertEqual(second["acceptance"], "NOT RUN")


    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL provider required")
    def test_combined_review_requires_signed_plan_actual_artifacts_and_trace(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            paths = {name: root / name for name in PLAN_ARTIFACTS + EVIDENCE_ITEMS}
            for path in paths.values():
                path.write_bytes(b"synthetic fixture bytes")
            analysis = {"schema": "zarc.fixed-priority-response-input/1", "task_id": "local",
                        "tasks": [{"id": "local", "priority": 1, "execution_ns": 2,
                                   "blocking_ns": 1, "jitter_ns": 0,
                                   "period_ns": self.plan["period_ns"],
                                   "deadline_ns": self.plan["deadline_ns"]}]}
            key = root / "fixture-key.pem"
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
            public = openssl("pkey", "-in", key, "-pubout")

            def inputs():
                paths["response_time_analysis"].write_bytes(json.dumps(analysis).encode())
                for name, path in paths.items():
                    target = self.plan if name in PLAN_ARTIFACTS else self.evidence
                    target[name + "_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                self.evidence["plan_sha256"] = sha256_object(self.plan)
                decision = json.dumps({
                    "schema": "zarc.g1-plan-approval/1", "decision": "APPROVED",
                    "authority": "synthetic-fixture", "plan_sha256": self.evidence["plan_sha256"],
                    "configuration_sha256": self.plan["configuration_sha256"],
                    "target": self.plan["target"], "requirements": list(REQUIREMENTS)}).encode()
                return {"decision_bytes": decision, "signature": sign_development(decision, key),
                        "public_key": public, "trusted_key_sha256": hashlib.sha256(public).hexdigest(),
                        "supporting_paths": paths}

            selected = inputs()
            result = self.run_assessment(review_inputs=selected)
            self.assertEqual(result["assessment"]["results"]["RT-010"]["result"], "PASS")
            self.assertEqual(result["assessment_sha256"], sha256_object(result["assessment"]))
            self.assertEqual(result["independent_review"], "NOT RECORDED")
            self.assertEqual(result["acceptance"], "NOT RUN")
            with self.assertRaises(ValueError):
                self.run_assessment(review_inputs=dict(selected, trusted_key_sha256="0"*64))
            paths["instrument_calibration"].write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "supporting artifact mismatch"):
                self.run_assessment(review_inputs=selected)
            analysis["tasks"][0]["blocking_ns"] = self.plan["deadline_ns"]
            result = self.run_assessment(review_inputs=inputs())
            self.assertEqual(result["assessment"]["results"]["RT-010"]["result"], "HOLD")
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_placement_is_bound_to_retained_observation_bytes(self):
        self.plan["placement"] = {"board_serial": "fixture-001", "firmware_sha256": "e"*64,
                                  "services": ["local", "observer"]}
        self.evidence["plan_sha256"] = sha256_object(self.plan)
        fields = {key: self.plan[key] for key in ("target", "source_commit", "configuration_sha256")}
        observation = dict(fields, **self.plan["placement"],
                           schema="zarc.g1-target-placement-observation/1",
                           campaign_epoch=self.plan["campaign_epoch"],
                           **{key: self.evidence[key] for key in ("start_ns", "stop_ns", "plan_sha256")})
        observation["services"] = ["observer", "local"]

        def retain(record):
            raw = json.dumps(record).encode()
            self.evidence["placement_observation_sha256"] = hashlib.sha256(raw).hexdigest()
            return raw

        original = retain(observation)
        result = self.run_assessment(original)
        self.assertEqual(result["placement_binding"]["result"], "INPUTS MATCH")
        self.assertEqual(result["placement_binding"]["physical_origin"], "NOT VERIFIED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
            self.run_assessment(original + b" ")
        with self.assertRaisesRegex(ValueError, "observation bytes required"):
            self.run_assessment()

        for field, altered in (("target", "different"), ("board_serial", "fixture-002"),
                               ("firmware_sha256", "f"*64), ("source_commit", "f"*40),
                               ("configuration_sha256", "f"*64), ("services", ["local", "local"])):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "observed .* differs"):
                self.run_assessment(retain(dict(observation, **{field: altered})))

        for field, altered in (("plan_sha256", "f"*64), ("campaign_epoch", 2),
                               ("start_ns", 1), ("stop_ns", DAY_NS+1)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "campaign identity mismatch"):
                self.run_assessment(retain(dict(observation, **{field: altered})))

    def test_thresholds(self):
        self.rows[0] = (0, 0, 10_000_000)
        self.evidence["memory"]["flash"]["allocated_bytes"]["image"] = 81
        self.evidence["queues"]["local"] = 8
        self.evidence["indicators"]["cpu"]["drops"] = 1
        result = self.run_assessment()["results"]
        for key in ("RT-010", "RT-012", "RT-013", "SVC-029"):
            self.assertEqual(result[key]["result"], "HOLD")

    def test_queue_boundary_is_strict_and_memory_boundary_inclusive(self):
        # ZARC-RT-013 requires each ratio "strictly below 0.80" while ZARC-RT-012
        # requires "at least 20 percent headroom", so 80 percent of budget passes
        # for memory and holds for a queue. Do not unify the two comparisons.
        self.evidence["memory"]["flash"]["allocated_bytes"]["image"] = 80
        self.evidence["queues"]["local"] = 8
        result = self.run_assessment()["results"]
        self.assertEqual(result["RT-012"]["result"], "PASS")
        self.assertEqual(result["RT-013"]["result"], "HOLD")
        self.evidence["queues"]["local"] = 7
        self.assertEqual(self.run_assessment()["results"]["RT-013"]["result"], "PASS")

    def test_missing_release_and_simulation(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.run_assessment()
        self.evidence["scope"] = "SIMULATION"
        with self.assertRaises(ValueError):
            self.run_assessment()

    def test_external_digest_and_allocation(self):
        with self.assertRaises(ValueError):
            assessment(self.plan, self.evidence, iter(self.rows),
                       reviewed_plan_sha256="0"*64, principal="reader")
        self.evidence["queues"] = {}
        with self.assertRaises(ValueError):
            self.run_assessment()

    def test_physical_campaign_uses_reviewed_sources_for_each_measured_resource(self):
        self.plan["resource_sources"] = {"memory": {"ram.stack": "a"*64}, "queue": {"local": "a"*64}}
        self.evidence["plan_sha256"] = sha256_object(self.plan)
        result = self.run_assessment()["results"]
        for requirement in ("RT-012", "RT-013"):
            self.assertEqual(result[requirement]["coverage"]["source_binding"], "MATCHED REVIEWED SOURCE PINS")

        self.plan["resource_sources"]["queue"]["local"] = "b"*64
        self.evidence["plan_sha256"] = sha256_object(self.plan)
        with self.assertRaisesRegex(ValueError, "resource source differs"):
            self.run_assessment()

    def test_unavailable_indicator(self):
        self.evidence["indicators"]["cpu"] = {"validity": "UNAVAILABLE", "reason": "instrument offline"}
        self.assertEqual(self.run_assessment()["results"]["SVC-029"]["result"], "HOLD")

if __name__ == "__main__":
    unittest.main()
