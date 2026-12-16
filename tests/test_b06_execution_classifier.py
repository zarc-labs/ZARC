# SPDX-License-Identifier: Apache-2.0
"""Tests for execution_classifier.py (ZARC-PL-007)."""
import unittest

from engineering.platform.execution_classifier import (
    classify_execution,
    admit_or_block,
    batch_classify,
    MODE_TO_CLASS,
)
from engineering.platform.platform_manifest import SCHEMA


def _manifest(**overrides):
    base = {
        "schema": SCHEMA,
        "target_id": "test-target",
        "isa": "armv7-m",
        "core": "Cortex-M3",
        "core_revision": "r2p1",
        "execution_mode": "native",
        "board": "mps2-an385",
        "board_state": "ADMITTED",
        "board_revision": "B",
        "configuration_sha256": "a" * 64,
        "toolchain": "gcc",
        "toolchain_version": "13.2.1",
        "capabilities": {"uart": True, "spi": True, "dma": False, "lockstep": False},
        "resources": [
            {"kind": "cpu", "id": "cpu0", "owner": "rtos", "budget": {"cpu_permille": 500}},
        ],
        "memory_map": [
            {"name": "flash", "base": 0, "size": 0x100000, "access": "ro", "cacheable": False, "executable": True},
        ],
        "components": [
            {"id": "core", "version": "1.0", "source_commit": "a" * 40, "image_sha256": "b" * 64, "license": "Apache-2.0"},
        ],
        "evidence_refs": {"build": "c" * 64},
    }
    base.update(overrides)
    return base


class ClassifyExecutionTests(unittest.TestCase):
    def test_native_classification(self):
        result = classify_execution(_manifest(execution_mode="native"))
        self.assertEqual(result["classification"], "NATIVE")
        self.assertFalse(result["admission_blocked"])

    def test_isolated_integrated_classification(self):
        result = classify_execution(_manifest(execution_mode="isolated-integrated"))
        self.assertEqual(result["classification"], "ISOLATED_INTEGRATED")

    def test_external_interop_classification(self):
        result = classify_execution(_manifest(execution_mode="external-interop"))
        self.assertEqual(result["classification"], "EXTERNAL_INTEROP")

    def test_unavailable_capabilities_listed(self):
        result = classify_execution(_manifest())
        self.assertIn("dma", result["unavailable_capabilities"])
        self.assertIn("lockstep", result["unavailable_capabilities"])
        self.assertNotIn("dma", result["available_capabilities"])

    def test_required_capability_available(self):
        result = classify_execution(_manifest(), required_capabilities=["uart", "spi"])
        self.assertFalse(result["admission_blocked"])
        self.assertEqual(result["missing_required"], [])

    def test_required_capability_unavailable_blocks(self):
        result = classify_execution(_manifest(), required_capabilities=["dma"])
        self.assertTrue(result["admission_blocked"])
        self.assertIn("dma", result["missing_required"])

    def test_required_capability_absent_blocks(self):
        result = classify_execution(_manifest(), required_capabilities=["nonexistent"])
        self.assertTrue(result["admission_blocked"])
        self.assertIn("nonexistent", result["missing_required"])

    def test_invalid_manifest_rejected(self):
        with self.assertRaises(ValueError):
            classify_execution({"bad": "manifest"})

    def test_empty_required_capabilities_allowed(self):
        # Empty list means no requirements; classification proceeds normally
        result = classify_execution(_manifest(), required_capabilities=[])
        self.assertFalse(result["admission_blocked"])

    def test_malformed_required_capabilities_refused(self):
        for malformed in (False, 0, "", {}, (), True, "uart", {"uart"}, [None], [False]):
            with self.subTest(malformed=malformed):
                with self.assertRaises(ValueError):
                    classify_execution(_manifest(), required_capabilities=malformed)
                with self.assertRaises(ValueError):
                    admit_or_block(_manifest(), required_capabilities=malformed)


class AdmitOrBlockTests(unittest.TestCase):
    def test_admitted_when_all_requirements_met(self):
        result = admit_or_block(_manifest(), required_capabilities=["uart"])
        self.assertTrue(result["admitted"])
        self.assertIsNone(result["blocking_reason"])

    def test_blocked_when_requirement_unmet(self):
        result = admit_or_block(_manifest(), required_capabilities=["lockstep"])
        self.assertFalse(result["admitted"])
        self.assertEqual(result["blocking_reason"], "REQUIRED_CAPABILITY_UNAVAILABLE")

    def test_admitted_without_requirements(self):
        result = admit_or_block(_manifest())
        self.assertTrue(result["admitted"])


class BatchClassifyTests(unittest.TestCase):
    def test_batch_success(self):
        manifests = [
            _manifest(target_id="t1"),
            _manifest(target_id="t2", isa="riscv64", core="RV64"),
        ]
        results = batch_classify(manifests)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["target_id"], "t1")
        self.assertEqual(results[1]["target_id"], "t2")

    def test_duplicate_target_rejected(self):
        manifests = [_manifest(target_id="same"), _manifest(target_id="same")]
        with self.assertRaises(ValueError):
            batch_classify(manifests)

    def test_empty_batch_rejected(self):
        with self.assertRaises(ValueError):
            batch_classify([])


if __name__ == "__main__":
    unittest.main()