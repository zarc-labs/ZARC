# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_image_manifest import (
    import_image_manifest, export_image_manifest, compare_image_manifests,
)


class OfflineImageManifestTests(unittest.TestCase):
    def test_roundtrip_preserves_opaque_fields_and_multiple_versions(self):
        source = (b"specimen-report\tall 1.2+fiction-r0\r\n"
                  b"specimen-view  example_arch  2:1.0~draft\r\n"
                  b"specimen-view example_arch 2:1.0~draft2\r\n"
                  b"specimen-view all 2:1.0~draft\r\n")
        normalized = import_image_manifest(source, "Yocto Project")
        self.assertEqual(normalized["packages"], [
            {"name": "specimen-report", "architecture": "all", "version": "1.2+fiction-r0"},
            {"name": "specimen-view", "architecture": "all", "version": "2:1.0~draft"},
            {"name": "specimen-view", "architecture": "example_arch", "version": "2:1.0~draft"},
            {"name": "specimen-view", "architecture": "example_arch", "version": "2:1.0~draft2"},
        ])
        output = export_image_manifest(normalized)
        self.assertEqual(import_image_manifest(output, "Yocto Project"), normalized)
        self.assertEqual(export_image_manifest(import_image_manifest(b"\n", "Automotive Grade Linux")), b"")

    def test_descriptive_comparison_across_caller_declared_sources(self):
        before = import_image_manifest(b"old-view all 1\nspecimen-view all 2\nspecimen-view all 1\n", "Yocto Project")
        after = import_image_manifest(b"new-view all 1\nspecimen-view all 2\nspecimen-view all 3\n", "Automotive Grade Linux")
        report = compare_image_manifests(before, after)
        self.assertEqual(report["added"], [{"name": "new-view", "architecture": "all", "versions": ["1"]}])
        self.assertEqual(report["removed"], [{"name": "old-view", "architecture": "all", "versions": ["1"]}])
        self.assertEqual(report["changed"], [{"name": "specimen-view", "architecture": "all",
                                              "beforeVersions": ["1", "2"], "afterVersions": ["2", "3"]}])
        self.assertEqual(report["beforeSourceFamily"], "Yocto Project")
        self.assertEqual(report["afterSourceFamily"], "Automotive Grade Linux")
        self.assertEqual(report["platformQualification"], "NOT ASSESSED")

    def test_refuse_unsupported_artifacts_and_duplicates(self):
        for data in (b"one all\n", b"one all 1 extra\n", b"one all 1\none all 1\n", b"# example comment\n",
                     b"one all \xff\n", b"one all 1\x00\n", b"one all 1\rtwo all 2\n",
                     b"x" * 257 + b" all 1\n"):
            with self.subTest(data=data), self.assertRaises(ProjectError):
                import_image_manifest(data, "Yocto Project")
        with self.assertRaises(ProjectError):
            import_image_manifest(b"one all 1\n", "unknown")

    def test_refuse_fabricated_qualification_or_noncanonical_order(self):
        original = import_image_manifest(b"a all 1\nb all 1\n", "Automotive Grade Linux")
        changed = deepcopy(original)
        changed["platformQualification"] = "PASSED"
        with self.assertRaises(ProjectError):
            export_image_manifest(changed)
        changed = deepcopy(original)
        changed["packages"].reverse()
        with self.assertRaises(ProjectError):
            export_image_manifest(changed)
        changed = deepcopy(original)
        changed["sourceReference"] = "unknown"
        with self.assertRaises(ProjectError):
            export_image_manifest(changed)


if __name__ == "__main__":
    unittest.main()
