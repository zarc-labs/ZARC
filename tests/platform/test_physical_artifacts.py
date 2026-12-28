# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.platform.physical_artifacts import (
    PLAN_ARTIFACTS, EVIDENCE_ITEMS, verify_supporting_items)


class PhysicalArtifactTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.paths = {name: Path(folder.name)/name for name in PLAN_ARTIFACTS + EVIDENCE_ITEMS}
        self.plan = {"deadline_ns": 10, "period_ns": 20, "release_jitter_ns": 1}
        self.evidence = {}
        for name, path in self.paths.items():
            path.write_bytes(b"fixture")
        self.paths["response_time_analysis"].write_text(json.dumps({
            "schema": "zarc.fixed-priority-response-input/1", "task_id": "local",
            "tasks": [{"id": "local", "priority": 1, "execution_ns": 2,
                       "blocking_ns": 1, "jitter_ns": 1, "period_ns": 20,
                       "deadline_ns": 10}]}), encoding="utf-8")
        for name, path in self.paths.items():
            (self.plan if name in PLAN_ARTIFACTS else self.evidence)[name+"_sha256"] = (
                hashlib.sha256(path.read_bytes()).hexdigest())

    def test_exact_bytes_and_recomputation(self):
        result = verify_supporting_items(self.plan, self.evidence, self.paths)
        self.assertEqual(result["response_time_analysis"]["result"], "PASS")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_tampering(self):
        self.paths["linker_map"].write_bytes(b"modified")
        with self.assertRaises(ValueError):
            verify_supporting_items(self.plan, self.evidence, self.paths)

    def test_allocation_mismatch(self):
        self.plan["deadline_ns"] = 9
        with self.assertRaises(ValueError):
            verify_supporting_items(self.plan, self.evidence, self.paths)

    def test_unschedulable(self):
        path = self.paths["response_time_analysis"]
        data = json.loads(path.read_text(encoding="utf-8"))
        data["tasks"][0]["blocking_ns"] = 10
        path.write_text(json.dumps(data), encoding="utf-8")
        self.plan["response_time_analysis_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(verify_supporting_items(self.plan, self.evidence, self.paths)
                         ["response_time_analysis"]["result"], "HOLD")

    def test_supporting_artifact_size_and_symlink_refusal(self):
        from unittest.mock import patch
        from engineering.platform.physical_artifacts import file_digest
        path = self.paths["linker_map"]
        with patch("engineering.platform.physical_artifacts.MAX_SUPPORTING_BYTES", 3):
            with self.assertRaises(ValueError):
                file_digest(path)
        path.write_bytes(b"")
        with self.assertRaises(ValueError):
            file_digest(path)
        path.unlink()
        path.symlink_to(self.paths["workload"])
        with self.assertRaises(ValueError):
            file_digest(path)


if __name__ == "__main__":
    unittest.main()
