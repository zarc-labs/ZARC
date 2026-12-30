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
    """The committed fixture is the document this module exists to govern.

    Checking only its schema string and list length let profiles naming an OS
    outside VALID_OS pass for as long as the file carried them, so the validator
    was never applied to the artifact it validates. A tracked fixture that is
    absent is a broken checkout rather than a platform limitation, so it fails
    the run instead of skipping out of it.
    """

    PATH = ROOT / "simulation" / "os-profiles" / "profiles.json"

    def _document(self):
        self.assertTrue(self.PATH.is_file(),
                        f"tracked profile fixture is missing: {self.PATH}")
        with self.PATH.open("r", encoding="utf-8") as stream:
            return json.load(stream)

    def test_repo_profiles_json_validates(self):
        document = self._document()
        self.assertEqual(document.get("schema"), SCHEMA)
        validate_profiles_document(document)

    def test_repo_profiles_declare_no_observed_run(self):
        # virtual_lab_surface.os_profile_records refuses a state claiming a run
        # this revision never observed; the same bound applies here so the two
        # consumers of this file cannot disagree about what it asserts.
        for profile in self._document()["profiles"]:
            state = profile["state"].upper()
            self.assertTrue(
                any(word in state for word in ("NOT RUN", "BLOCKED", "UNAVAILABLE")),
                f"{profile['id']}: state {profile['state']!r} claims a run")

    def test_declared_runner_and_guest_exist(self):
        # A profile naming a script nobody ships is declared-but-dead config:
        # the field validates as an identifier and then resolves to nothing.
        for profile in self._document()["profiles"]:
            for field in ("runner", "guest"):
                value = profile.get(field)
                if value is None:
                    continue
                self.assertTrue((self.PATH.parent / value).is_file(),
                                f"{profile['id']}: {field} {value!r} is not in the tree")


if __name__ == "__main__":
    unittest.main()