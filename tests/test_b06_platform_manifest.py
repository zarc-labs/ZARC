# SPDX-License-Identifier: Apache-2.0
"""Tests for platform_manifest.py (ZARC-PL-001)."""
import hashlib
import json
import unittest

from engineering.platform.platform_manifest import (
    validate_manifest,
    manifest_sha256,
    reconcile_manifests,
    ISA_VALUES,
    EXECUTION_MODES,
    SCHEMA,
)


def _valid_manifest(**overrides):
    base = {
        "schema": SCHEMA,
        "target_id": "ecm-zone-001",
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
            {"kind": "cpu", "id": "main-cpu", "owner": "rtos", "budget": {"cpu_permille": 500}},
            {"kind": "memory", "id": "sram-0", "owner": "rtos", "budget": {"bytes": 65536}},
        ],
        "memory_map": [
            {"name": "flash", "base": 0x00000000, "size": 0x00100000, "access": "ro", "cacheable": False, "executable": True},
            {"name": "sram", "base": 0x20000000, "size": 0x00010000, "access": "rw", "cacheable": False, "executable": False},
        ],
        "components": [
            {"id": "zarc-core", "version": "3.0.0", "source_commit": "a" * 40, "image_sha256": "b" * 64, "license": "Apache-2.0"},
        ],
        "evidence_refs": {"build-log": "c" * 64},
    }
    base.update(overrides)
    return base


class PlatformManifestValidationTests(unittest.TestCase):
    def test_valid_manifest_passes(self):
        manifest = _valid_manifest()
        result = validate_manifest(manifest)
        self.assertEqual(result["target_id"], "ecm-zone-001")

    def test_wrong_schema_rejected(self):
        manifest = _valid_manifest(schema="wrong")
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_missing_field_rejected(self):
        manifest = _valid_manifest()
        del manifest["isa"]
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_extra_field_rejected(self):
        manifest = _valid_manifest(extra_field="oops")
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_invalid_isa_rejected(self):
        manifest = _valid_manifest(isa="mips64")
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_invalid_execution_mode_rejected(self):
        manifest = _valid_manifest(execution_mode="quantum")
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_invalid_board_state_rejected(self):
        manifest = _valid_manifest(board_state="MAYBE")
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_invalid_toolchain_rejected(self):
        manifest = _valid_manifest(toolchain="turbo-pascal")
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_empty_capabilities_rejected(self):
        manifest = _valid_manifest(capabilities={})
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_non_bool_capability_rejected(self):
        manifest = _valid_manifest(capabilities={"uart": "yes"})
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_duplicate_resource_rejected(self):
        manifest = _valid_manifest()
        manifest["resources"].append(manifest["resources"][0])
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_duplicate_component_rejected(self):
        manifest = _valid_manifest()
        manifest["components"].append(manifest["components"][0])
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_duplicate_memory_region_rejected(self):
        manifest = _valid_manifest()
        manifest["memory_map"].append(manifest["memory_map"][0])
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_invalid_memory_access_rejected(self):
        manifest = _valid_manifest()
        manifest["memory_map"][0]["access"] = "execute"
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_invalid_component_commit_rejected(self):
        manifest = _valid_manifest()
        manifest["components"][0]["source_commit"] = "not-a-hash"
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_empty_evidence_rejected(self):
        manifest = _valid_manifest(evidence_refs={})
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_all_isa_values_accepted(self):
        for isa in ISA_VALUES:
            manifest = _valid_manifest(isa=isa)
            validate_manifest(manifest)

    def test_all_execution_modes_accepted(self):
        for mode in EXECUTION_MODES:
            manifest = _valid_manifest(execution_mode=mode)
            validate_manifest(manifest)


class ManifestSha256Tests(unittest.TestCase):
    def test_deterministic(self):
        manifest = _valid_manifest()
        h1 = manifest_sha256(manifest)
        h2 = manifest_sha256(manifest)
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 64)

    def test_different_manifest_different_hash(self):
        m1 = _valid_manifest()
        m2 = _valid_manifest(target_id="different")
        self.assertNotEqual(manifest_sha256(m1), manifest_sha256(m2))


class ReconcileManifestsTests(unittest.TestCase):
    def test_identical_manifests_match(self):
        m = _valid_manifest()
        result = reconcile_manifests(m, deepcopy_manifest(m))
        self.assertTrue(result["match"])
        self.assertEqual(result["differences"], [])

    def test_different_target_raises(self):
        m1 = _valid_manifest()
        m2 = _valid_manifest(target_id="other")
        with self.assertRaises(ValueError):
            reconcile_manifests(m1, m2)

    def test_field_difference_detected(self):
        m1 = _valid_manifest()
        m2 = _valid_manifest(toolchain_version="14.1.0")
        with self.assertRaises(ValueError):
            reconcile_manifests(m1, m2, expected_match=True)

    def test_field_difference_reported_when_not_expected(self):
        m1 = _valid_manifest()
        m2 = _valid_manifest(toolchain_version="14.1.0")
        result = reconcile_manifests(m1, m2, expected_match=False)
        self.assertFalse(result["match"])
        self.assertIn("toolchain_version", result["differences"])


def deepcopy_manifest(m):
    return json.loads(json.dumps(m))


if __name__ == "__main__":
    unittest.main()