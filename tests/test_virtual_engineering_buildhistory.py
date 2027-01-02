# SPDX-License-Identifier: Apache-2.0
import unittest
from copy import deepcopy
from engineering.integration.virtual_engineering_project import ProjectError
from engineering.integration.virtual_engineering_buildhistory import (
    import_buildhistory, export_buildhistory, compare_buildhistory,
)
from engineering.integration.virtual_engineering_host_reference import (
    summarize_tracks, observe_local_reference,
)


class BuildhistoryTests(unittest.TestCase):
    def test_source_family_comparison_is_explicit(self):
        from engineering.integration.virtual_engineering_buildhistory import compare_buildhistory_with_provenance
        old = import_buildhistory(b"DISTRO = specimen\n", "image-info.txt", "Yocto Project")
        new = import_buildhistory(b"DISTRO = specimen\n", "image-info.txt", "Automotive Grade Linux")
        legacy = compare_buildhistory(old, new)
        report = compare_buildhistory_with_provenance(old, new)
        self.assertEqual(legacy["format"], "zarc.yocto-buildhistory-comparison/1")
        self.assertEqual(report["format"], "zarc.yocto-buildhistory-comparison/2")
        self.assertEqual(report["beforeSourceFamily"], "Yocto Project")
        self.assertEqual(report["afterSourceFamily"], "Automotive Grade Linux")
        self.assertTrue(report["sourceFamilyChanged"])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["platformQualification"], "NOT ASSESSED")
        self.assertFalse(compare_buildhistory_with_provenance(old, old)["sourceFamilyChanged"])

    def test_image_metadata_and_opaque_values(self):
        data = b"DISTRO = specimen\r\nIMAGE_LINGUAS =\r\nIMAGESIZE = 00025\r\nIMAGE_INSTALL = fictional-a fictional-b\r\n"
        doc = import_buildhistory(data, "image-info.txt", "Yocto Project")
        self.assertEqual(doc["entries"], [
            {"name": "DISTRO", "value": "specimen"},
            {"name": "IMAGESIZE", "value": "00025"},
            {"name": "IMAGE_INSTALL", "value": "fictional-a fictional-b"},
            {"name": "IMAGE_LINGUAS", "value": ""},
        ])
        self.assertEqual(import_buildhistory(export_buildhistory(doc), doc["artifact"], doc["sourceFamily"]), doc)

    def test_sdk_and_package_inventory_comparison(self):
        sdk = import_buildhistory(b"SDK_NAME = fictional\nSDKSIZE = 123\n", "sdk-info.txt", "Automotive Grade Linux")
        self.assertEqual(export_buildhistory(sdk), b"SDKSIZE = 123\nSDK_NAME = fictional\n")
        old = import_buildhistory(b"old-view\nshared-view\n", "installed-package-names.txt", "Yocto Project")
        new = import_buildhistory(b"shared-view\nnew-view\n", "installed-package-names.txt", "Automotive Grade Linux")
        diff = compare_buildhistory(old, new)
        self.assertEqual(diff["added"], [{"name": "new-view", "value": None}])
        self.assertEqual(diff["removed"], [{"name": "old-view", "value": None}])
        self.assertEqual(diff["changed"], [])
        self.assertEqual(diff["platformQualification"], "NOT ASSESSED")
        with self.assertRaises(ProjectError):
            compare_buildhistory(sdk, old)

    def test_invalid_and_changed_fields(self):
        for data in (b"A = one\nA = two\n", b"a = one\n", b"A = x\x00\n", b"IMAGESIZE = -2\n",
                     b"A = x\\\n", b"A=value\n", b"A = \xff\n"):
            with self.subTest(data=data), self.assertRaises(ProjectError):
                import_buildhistory(data, "image-info.txt", "Yocto Project")
        a = import_buildhistory(b"IMAGESIZE = 12\n", "image-info.txt", "Yocto Project")
        b = import_buildhistory(b"IMAGESIZE = 13\n", "image-info.txt", "Yocto Project")
        self.assertEqual(compare_buildhistory(a, b)["changed"],
                         [{"name": "IMAGESIZE", "before": "12", "after": "13"}])
        c = deepcopy(a)
        c["platformQualification"] = "PASS"
        with self.assertRaises(ProjectError):
            export_buildhistory(c)
        with self.assertRaises(ProjectError):
            import_buildhistory(b"a\na\n", "installed-package-names.txt", "Yocto Project")


class HostReferenceTests(unittest.TestCase):
    def test_observation(self):
        observation = observe_local_reference()
        self.assertEqual(observation["result"], "PASS")
        self.assertEqual(observation["actual"]["totalKnownDurationMs"], 165500)
        self.assertEqual(observation["actual"]["missingDurations"], 1)
        self.assertEqual(observation["independentQualification"], "NOT RUN")
        self.assertTrue(observation["host"]["system"])

    def test_zero_empty_and_missing(self):
        self.assertEqual(summarize_tracks([]), {"tracks": 0, "knownDurations": 0,
                         "missingDurations": 0, "totalKnownDurationMs": 0})
        self.assertEqual(summarize_tracks([{"id": "a", "durationMs": None},
                                          {"id": "b", "durationMs": 0}]),
                         {"tracks": 2, "knownDurations": 1, "missingDurations": 1, "totalKnownDurationMs": 0})

    def test_invalid(self):
        for invalid in (-1, True, 86_400_001, 1.5, "23"):
            with self.subTest(invalid=invalid), self.assertRaises(ProjectError):
                summarize_tracks([{"id": "a", "durationMs": invalid}])
        with self.assertRaises(ProjectError):
            summarize_tracks([{"id": "a", "durationMs": 0}, {"id": "a", "durationMs": 1}])


if __name__ == "__main__":
    unittest.main()
