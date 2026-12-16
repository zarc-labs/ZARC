# SPDX-License-Identifier: Apache-2.0
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_object
from engineering.services.persistent_block import PersistentBlock
from engineering.services.calibration_records import CalibrationRecords


@unittest.skipUnless(os.name == "posix", "selected POSIX storage required")
class CalibrationRecordTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = directory.name
        self.storage_policy = {"schema": "zarc.persistent-block-policy/1", "identity": "calibration",
                               "versions": {"1": 8192}, "default_version": "1", "default_hex": "",
                               "transitions": [], "write_budget": 8}
        self.policy = {"schema": "zarc.calibration-policy/1", "identity": "fixture",
                       "storage_policy_sha256": sha256_object(self.storage_policy),
                       "schema_version": "1", "activation_boundaries": ["STOPPED_MAINTENANCE"],
                       "fields": {"offset": {"type": "INT32", "unit": "count", "minimum": -10, "maximum": 10},
                                  "flag": {"type": "BOOL", "unit": "boolean", "minimum": None, "maximum": None}}}
        self.open()

    def open(self):
        self.storage = PersistentBlock(self.root, self.storage_policy,
                                       expected_policy_sha256=sha256_object(self.storage_policy))
        self.calibration = CalibrationRecords(self.storage, self.policy, expected_policy_sha256=sha256_object(self.policy))

    def record(self, revision, offset=0):
        return {"schema": "zarc.calibration-record/1", "identity": "fixture",
                "policy_sha256": sha256_object(self.policy), "schema_version": "1", "revision": revision,
                "provenance_sha256": "a"*64, "values": {"offset": offset, "flag": True}}

    def activate(self, record, expected, **kwargs):
        args = {"expected_revision": expected, "expected_record_sha256": sha256_object(record),
                "lifecycle_boundary": "STOPPED_MAINTENANCE", "authorized": True, "trusted_boundary": True}
        return self.calibration.activate(record, **{**args, **kwargs})

    def test_complete_record_restart_and_external_pin(self):
        self.assertEqual(self.calibration.read()["status"], "UNAVAILABLE")
        first = self.record(1, -10)
        self.assertEqual(self.activate(first, 0)["record"], first)
        second = self.record(2, 10)
        self.assertEqual(self.activate(second, 1)["record"], second)
        self.open()
        self.assertEqual(self.calibration.read(minimum_revision=2, expected_record_sha256=sha256_object(second))["record"], second)
        self.assertEqual(self.calibration.read(expected_record_sha256=sha256_object(first))["status"], "UNAVAILABLE")
        result = self.calibration.read()
        result["record"]["values"]["offset"] = 99
        self.assertEqual(self.calibration.read()["record"], second)

    def test_refused_values_revision_and_lifecycle(self):
        first = self.record(1)
        self.activate(first, 0)
        for record, changes in ((self.record(2, 11), {}), (self.record(2, True), {}),
                                (self.record(2), {"authorized": False}),
                                (self.record(2), {"trusted_boundary": False}),
                                (self.record(2), {"lifecycle_boundary": "RUNNING"}),
                                (self.record(2), {"expected_record_sha256": "0"*64}),
                                (self.record(3), {})):
            with self.assertRaises(ValueError):
                self.activate(record, 1, **changes)
            self.assertEqual(self.calibration.read()["record"], first)
        invalid = self.record(2)
        invalid["schema_version"] = "2"
        with self.assertRaises(ValueError):
            self.activate(invalid, 1)
        with self.assertRaises(ValueError):
            self.activate(self.record(1), 0)

    def test_interrupted_activation_before_and_after_replace(self):
        first, second = self.record(1), self.record(2, 2)
        self.activate(first, 0)
        with patch.object(self.storage, "_persist", side_effect=OSError("interrupted")):
            self.assertEqual(self.activate(second, 1)["status"], "COMPLETION_UNKNOWN")
        self.assertEqual(self.calibration.read()["record"], first)
        persist = self.storage._persist
        def uncertain(index, raw):
            persist(index, raw)
            raise OSError("completion response lost")
        with patch.object(self.storage, "_persist", side_effect=uncertain):
            self.assertEqual(self.activate(second, 1)["status"], "COMPLETION_UNKNOWN")
        self.open()
        self.assertEqual(self.calibration.read()["record"], second)

    def test_corrupt_newest_requires_review(self):
        self.activate(self.record(1), 0)
        self.activate(self.record(2), 1)
        self.storage._path(1).write_bytes(b"bad")
        self.assertEqual(self.calibration.read()["status"], "RECOVERED_REVIEW")
        self.assertEqual(self.calibration.read(minimum_revision=2)["status"], "UNAVAILABLE")
        with self.assertRaises(ValueError):
            self.activate(self.record(2), 1)

if __name__ == "__main__":
    unittest.main()
