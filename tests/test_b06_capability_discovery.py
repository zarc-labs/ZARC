# SPDX-License-Identifier: Apache-2.0
"""Tests for capability_discovery.py (ZARC-PL-007, PL-010)."""
import unittest

from engineering.platform.capability_discovery import (
    discover_capabilities,
    discover_fleet,
    generate_support_matrix,
)
from engineering.platform.platform_manifest import SCHEMA


def _manifest(target_id="t1", **overrides):
    base = {
        "schema": SCHEMA,
        "target_id": target_id,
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


class DiscoverCapabilitiesTests(unittest.TestCase):
    def test_basic_discovery(self):
        result = discover_capabilities(_manifest())
        self.assertIn("uart", result["available"])
        self.assertIn("dma", result["unavailable"])
        self.assertEqual(result["total_declared"], 4)

    def test_filtered_discovery(self):
        result = discover_capabilities(_manifest(), filter_capabilities=["uart", "dma", "missing"])
        self.assertIn("uart", result["filtered"]["available"])
        self.assertIn("dma", result["filtered"]["unavailable"])
        self.assertIn("missing", result["filtered"]["undeclared"])

    def test_invalid_manifest_rejected(self):
        with self.assertRaises(ValueError):
            discover_capabilities({"bad": True})

    def test_empty_filter_rejected(self):
        with self.assertRaises(ValueError):
            discover_capabilities(_manifest(), filter_capabilities=[])


class DiscoverFleetTests(unittest.TestCase):
    def test_fleet_discovery(self):
        manifests = [
            _manifest("t1"),
            _manifest("t2", isa="riscv64", core="RV64",
                      capabilities={"uart": True, "spi": False, "dma": True, "lockstep": False}),
        ]
        result = discover_fleet(manifests)
        self.assertEqual(result["target_count"], 2)
        self.assertIn("t1", result["targets"])
        self.assertIn("t2", result["targets"])
        self.assertIn("uart", result["availability_matrix"])
        self.assertIn("t1", result["availability_matrix"]["uart"])

    def test_duplicate_targets_rejected(self):
        with self.assertRaises(ValueError):
            discover_fleet([_manifest("same"), _manifest("same")])

    def test_empty_fleet_rejected(self):
        with self.assertRaises(ValueError):
            discover_fleet([])


class SupportMatrixTests(unittest.TestCase):
    def test_full_support(self):
        manifests = [
            _manifest("t1", capabilities={"uart": True, "spi": True, "dma": True, "lockstep": False}),
        ]
        fleet = discover_fleet(manifests)
        matrix = generate_support_matrix(fleet, required_capabilities=["uart", "spi"])
        self.assertIn("t1", matrix["fully_supported_targets"])
        self.assertEqual(len(matrix["partially_supported_targets"]), 0)

    def test_partial_support(self):
        manifests = [
            _manifest("t1", capabilities={"uart": True, "spi": True, "dma": True, "lockstep": False}),
            _manifest("t2", isa="riscv64", core="RV64",
                      capabilities={"uart": True, "spi": False, "dma": True, "lockstep": False}),
        ]
        fleet = discover_fleet(manifests)
        matrix = generate_support_matrix(fleet, required_capabilities=["uart", "spi"])
        self.assertIn("t1", matrix["fully_supported_targets"])
        self.assertIn("t2", matrix["partially_supported_targets"])

    def test_empty_required_rejected(self):
        fleet = discover_fleet([_manifest("t1")])
        with self.assertRaises(ValueError):
            generate_support_matrix(fleet, required_capabilities=[])


if __name__ == "__main__":
    unittest.main()