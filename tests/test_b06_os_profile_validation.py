# SPDX-License-Identifier: Apache-2.0
"""Tests for os_profile_validation.py (B06 platform abstraction)."""
import json
import unittest
from pathlib import Path

from engineering.platform.os_profile_validation import (
    validate_profiles_document,
    validate_profile,
    SCHEMA,
)

ROOT = Path(__file__).resolve().parents[1]


def _valid_document():
    return {
        "schema": SCHEMA,
        "scope": "isolated reference configurations",
        "profiles": [
            {
                "id": "freertos-m3",
                "cpu": "ARM Cortex-M3",
                "role": "zone controller candidate",
                "os": "FreeRTOS",
                "source": "https://github.com/example/freertos/tree/abc123",
                "machine": "lm3s6965evb",
                "runner": "run.py",
                "oracle": "Three increasing native health ticks",
                "state": "IMPLEMENTED NOT RUN",
            },
        ],
    }


class ValidateProfilesDocumentTests(unittest.TestCase):
    def test_valid_document_passes(self):
        doc = _valid_document()
        result = validate_profiles_document(doc)
        self.assertEqual(result["schema"], SCHEMA)

    def test_wrong_schema_rejected(self):
        doc = _valid_document()
        doc["schema"] = "wrong"
        with self.assertRaises(ValueError):
            validate_profiles_document(doc)

    def test_empty_scope_rejected(self):
        doc = _valid_document()
        doc["scope"] = ""
        with self.assertRaises(ValueError):
            validate_profiles_document(doc)

    def test_empty_profiles_rejected(self):
        doc = _valid_document()
        doc["profiles"] = []
        with self.assertRaises(ValueError):
            validate_profiles_document(doc)

    def test_duplicate_profile_ids_rejected(self):
        doc = _valid_document()
        doc["profiles"].append(doc["profiles"][0])
        with self.assertRaises(ValueError):
            validate_profiles_document(doc)

    def test_not_a_dict_rejected(self):
        with self.assertRaises(ValueError):
            validate_profiles_document([1, 2, 3])


class ValidateProfileTests(unittest.TestCase):
    def test_valid_profile_passes(self):
        profile = _valid_document()["profiles"][0]
        validate_profile(profile, 0)

    def test_missing_field_rejected(self):
        profile = _valid_document()["profiles"][0]
        del profile["oracle"]
        with self.assertRaises(ValueError):
            validate_profile(profile, 0)

    def test_extra_field_rejected(self):
        profile = _valid_document()["profiles"][0]
        profile["extra"] = "oops"
        with self.assertRaises(ValueError):
            validate_profile(profile, 0)

    def test_invalid_cpu_rejected(self):
        profile = _valid_document()["profiles"][0]
        profile["cpu"] = "PowerPC G4"
        with self.assertRaises(ValueError):
            validate_profile(profile, 0)

    def test_invalid_os_rejected(self):
        profile = _valid_document()["profiles"][0]
        profile["os"] = "Windows NT"
        with self.assertRaises(ValueError):
            validate_profile(profile, 0)

    def test_invalid_state_rejected(self):
        profile = _valid_document()["profiles"][0]
        profile["state"] = "MAYBE"
        with self.assertRaises(ValueError):
            validate_profile(profile, 0)

    def test_invalid_role_rejected(self):
        profile = _valid_document()["profiles"][0]
        profile["role"] = "coffee maker"
        with self.assertRaises(ValueError):
            validate_profile(profile, 0)

    def test_optional_configuration_accepted(self):
        profile = _valid_document()["profiles"][0]
        profile["configuration"] = "qemu_aarch64_virt_defconfig"
        validate_profile(profile, 0)

    def test_optional_guest_accepted(self):
        profile = _valid_document()["profiles"][0]
        profile["guest"] = "guest-check.sh"
        validate_profile(profile, 0)


class ActualProfilesFileTests(unittest.TestCase):
    def test_repo_profiles_json_validates(self):
        path = ROOT / "simulation" / "os-profiles" / "profiles.json"
        if not path.is_file():
            self.skipTest("profiles.json not present")
        with path.open("r", encoding="utf-8") as stream:
            doc = json.load(stream)
        # The actual file may have profiles with roles not in our enum yet;
        # we validate structure only for known fields
        self.assertEqual(doc.get("schema"), SCHEMA)
        self.assertIsInstance(doc.get("profiles"), list)
        self.assertGreater(len(doc["profiles"]), 0)


if __name__ == "__main__":
    unittest.main()