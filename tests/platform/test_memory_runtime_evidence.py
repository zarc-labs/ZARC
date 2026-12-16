"""Pinned selected runtime watermark evidence; no actual target measurements."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
import unittest

from engineering.platform.memory_runtime_evidence import CAPTURE_SCHEMA, SCHEMA, reconcile_memory_runtime
from engineering.platform.memory_linker_evidence import digest, review_digest
from tests.platform.test_memory_image_evidence import COMMIT, fixture as image_fixture
from tests.platform.test_memory_linker_evidence import MAP


def fixture():
    image_review, inventory, elf = image_fixture(change=lambda plan: plan["banks"][0].update(bytes=512))
    bank = image_review["linker_review"]["plan"]["banks"][0]
    reservations = [
        {"id": "stack", "bank": bank["id"], "kind": "stack", "address": 4096,
         "bytes": 64, "allocation": "in-image"},
        {"id": "heap", "bank": bank["id"], "kind": "heap", "address": 4352,
         "bytes": 64, "allocation": "additional"},
    ]
    capture = {"schema": CAPTURE_SCHEMA, "source_commit": COMMIT, "elf_sha256": image_review["elf_sha256"],
               "target": "board-a", "profile": "profile-a", "image": "image-a", "run_id": "run-a",
               "reservations_sha256": review_digest(reservations), "regions": [
                   {"region": "stack", "reserved_bytes": 64, "used_bytes_samples": [0, 32, 16]},
                   {"region": "heap", "reserved_bytes": 64, "used_bytes_samples": [8, 24, 20]},
               ]}
    return {"schema": SCHEMA, "image_review": image_review, "run_id": "run-a",
            "reservations": reservations, "capture_sha256": None}, inventory, elf, capture


class MemoryRuntimeEvidenceTests(unittest.TestCase):
    def run_review(self, review, inventory, elf, capture, *, pin=None, raw=None):
        data = json.dumps(capture).encode() if raw is None else raw
        review = deepcopy(review)
        review["capture_sha256"] = digest(json.dumps(capture).encode())
        return reconcile_memory_runtime(
            review, expected_review_sha256=pin or review_digest(review), expected_source_commit=COMMIT,
            inventory_bytes=inventory, linker_map_bytes=MAP, elf_bytes=elf, capture_bytes=data,
            expected_target="board-a", expected_profile="profile-a", expected_image="image-a")

    def test_exact_capture_and_nonduplicated_reservations(self):
        review, inventory, elf, capture = fixture()
        result = self.run_review(review, inventory, elf, capture)
        bank = next(row for row in result["bank_accounting"] if row["bank"] == review["reservations"][0]["bank"])
        self.assertEqual(bank["static_load_bytes"], 256)
        self.assertEqual(bank["selected_occupied_bytes"], 320)
        self.assertEqual(bank["additional_reserved_bytes"], 64)
        self.assertEqual([r["observed_peak_bytes"] for r in result["selected_regions"]], [24, 32])
        self.assertTrue(result["selected_watermark_inventory_complete"])
        self.assertEqual(result["selected_watermark_bounds"], "MATCH_SCOPED")
        self.assertEqual(result["selected_budget_check"], "MATCH_SCOPED")
        self.assertEqual(result["approved_headroom"], "NOT ESTABLISHED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertFalse(result["all_runtime_allocations_accounted"])

    def test_missing_and_exceeded_are_not_success(self):
        review, inventory, elf, capture = fixture()
        capture["regions"].pop()
        result = self.run_review(review, inventory, elf, capture)
        self.assertEqual(result["selected_watermark_bounds"], "INCOMPLETE")
        self.assertIsNone(result["selected_regions"][0]["observed_peak_bytes"])
        self.assertEqual(result["selected_budget_check"], "NOT ESTABLISHED")
        capture["regions"][0]["used_bytes_samples"].append(65)
        result = self.run_review(review, inventory, elf, capture)
        self.assertEqual(result["selected_watermark_bounds"], "EXCEEDED")
        self.assertEqual(result["selected_budget_check"], "NOT ESTABLISHED")

    def test_binding_and_sample_refusals(self):
        for key, wrong in (("source_commit", "b"*40), ("run_id", "run-b"), ("elf_sha256", "0"*64),
                           ("reservations_sha256", "0"*64), ("target", "other")):
            review, inventory, elf, capture = fixture()
            capture[key] = wrong
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "capture identity mismatch"):
                self.run_review(review, inventory, elf, capture)
        review, inventory, elf, capture = fixture()
        with self.assertRaisesRegex(ValueError, "capture digest"):
            self.run_review(review, inventory, elf, capture, raw=b"{}")
        with self.assertRaisesRegex(ValueError, "review digest"):
            self.run_review(review, inventory, elf, capture, pin="0"*64)
        for samples in ([], [True], [-1], [1]*4097):
            capture["regions"][0]["used_bytes_samples"] = samples
            with self.assertRaisesRegex(ValueError, "invalid watermark samples"):
                self.run_review(review, inventory, elf, capture)

    def test_reservation_overlap_and_extent_refusal(self):
        for key, value, reason in (("address", 4200, "overlaps static image"),
                                   ("address", 4096, "overlapping extent"),
                                   ("address", 9000, "outside bank"),
                                   ("allocation", "in-image", "not fully covered")):
            review, inventory, elf, capture = fixture()
            review["reservations"][1][key] = value
            capture["reservations_sha256"] = review_digest(review["reservations"])
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, reason):
                self.run_review(review, inventory, elf, capture)


class TimedMemoryRuntimeEvidenceTests(unittest.TestCase):
    def inputs(self):
        review, inventory, elf, capture = fixture()
        review["reservations"][1]["kind"] = "pool"
        capture["reservations_sha256"] = review_digest(review["reservations"])
        plan = {"schema": "zarc.runtime-memory-plan/1", "source_commit": COMMIT,
                "image_sha256": capture["elf_sha256"],
                "allocation_sha256": capture["reservations_sha256"],
                "workload_sha256": "c" * 64, "clock_id": "fixture",
                "start_ms": 0, "end_ms": 20, "max_gap_ms": 10,
                "regions": [{"id": r["id"], "kind": r["kind"], "allocated_bytes": r["bytes"]}
                            for r in review["reservations"]]}
        samples = [{"region_id": row["region"], "time_ms": i * 10, "used_bytes": used}
                   for row in capture["regions"] for i, used in enumerate(row["used_bytes_samples"])]
        return review, inventory, elf, capture, plan, samples

    def reconcile(self, inputs, pin=None):
        from engineering.platform.memory_runtime_evidence import (
            TIMED_SCHEMA, reconcile_timed_memory_runtime)
        review, inventory, elf, capture, plan, samples = deepcopy(inputs)
        raw = json.dumps(capture).encode()
        review["capture_sha256"] = digest(raw)
        observations = {"schema": "zarc.runtime-memory-observations/1",
                        "plan_sha256": review_digest(plan), "samples": samples}
        envelope = {"schema": TIMED_SCHEMA, "runtime_review": review,
                    "sampling_plan_sha256": review_digest(plan),
                    "observations_sha256": review_digest(observations)}
        return reconcile_timed_memory_runtime(
            envelope, expected_review_sha256=pin or review_digest(envelope),
            expected_source_commit=COMMIT, inventory_bytes=inventory,
            linker_map_bytes=MAP, elf_bytes=elf, capture_bytes=raw,
            sampling_plan=plan, observations=observations, expected_target="board-a",
            expected_profile="profile-a", expected_image="image-a")

    def test_complete_scoped_window(self):
        inputs = self.inputs()
        before = deepcopy(inputs)
        result = self.reconcile(inputs)
        self.assertEqual(result["selected_timed_budget_check"], "MATCH_SCOPED")
        self.assertEqual(result["sampling_summary"]["record"]["result"], "OBSERVED_WITHIN_BUDGET")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["approved_headroom"], "NOT ESTABLISHED")
        self.assertEqual(inputs, before)

    def test_gap_and_over_budget_are_not_success(self):
        inputs = self.inputs()
        inputs[4]["max_gap_ms"] = 9
        result = self.reconcile(inputs)
        self.assertEqual(result["selected_timed_budget_check"], "NOT ESTABLISHED")
        self.assertEqual(result["sampling_summary"]["record"]["result"], "INCOMPLETE")
        inputs = self.inputs()
        inputs[3]["regions"][0]["used_bytes_samples"][0] = 65
        inputs[5][0]["used_bytes"] = 65
        self.assertEqual(self.reconcile(inputs)["selected_timed_budget_check"], "NOT ESTABLISHED")

    def test_identity_inventory_and_sequence_mismatch(self):
        for key in ("source_commit", "image_sha256", "allocation_sha256"):
            inputs = self.inputs()
            inputs[4][key] = "0" * (40 if key == "source_commit" else 64)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "image or allocations"):
                self.reconcile(inputs)
        inputs = self.inputs()
        inputs[4]["regions"][0]["allocated_bytes"] = 65
        with self.assertRaisesRegex(ValueError, "inventory mismatch"):
            self.reconcile(inputs)
        inputs = self.inputs()
        inputs[5][0]["used_bytes"] = 1
        with self.assertRaisesRegex(ValueError, "sample sequences differ"):
            self.reconcile(inputs)
        with self.assertRaisesRegex(ValueError, "review identity mismatch"):
            self.reconcile(self.inputs(), pin="0" * 64)


if __name__ == "__main__":
    unittest.main()
