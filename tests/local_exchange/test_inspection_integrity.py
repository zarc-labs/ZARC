"""Synthetic integrity checks for H0 inventory comparison and inspection."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engineering.local_exchange import input_inspection as inspection
from engineering.local_exchange.offline import NetworkBlockedError


def inventory():
    return {"workspace_id": "WS-TEST", "configuration_id": "CFG-TEST",
            "active_revision": "rev-1", "files": [{"path": "a.json", "sha256": "a" * 64},
                                                   {"path": "b.json", "sha256": "b" * 64}],
            "revisions": {"rev-1": [{"fact_id": "FACT-A", "value": 1},
                                    {"fact_id": "FACT-B", "value": 2}], "empty": []}}


class InspectionIntegrityTests(unittest.TestCase):
    def test_order_and_oracle_metadata_are_not_semantic_differences(self):
        expected = inventory()
        expected["schema"] = "reference-only"
        actual = inventory()
        actual["files"].reverse()
        actual["revisions"]["rev-1"].reverse()
        self.assertEqual(inspection.compare_to_oracle(actual, expected), [])

    def test_duplicate_identity_is_refused_on_either_side(self):
        for collection in ("files", "facts"):
            for side in (0, 1):
                with self.subTest(collection=collection, side=side):
                    pair = [inventory(), inventory()]
                    records = (pair[side]["files"] if collection == "files"
                               else pair[side]["revisions"]["rev-1"])
                    records.append(deepcopy(records[0]))
                    self.assertTrue(inspection.compare_to_oracle(*pair))

    def test_missing_empty_revision_and_required_fields_are_refused(self):
        for field in ("workspace_id", "files", "revisions"):
            actual = inventory()
            del actual[field]
            self.assertTrue(inspection.compare_to_oracle(actual, inventory()))
        actual = inventory()
        del actual["revisions"]["empty"]
        self.assertTrue(inspection.compare_to_oracle(actual, inventory()))

    def test_typed_values_compared_by_canonical_bytes(self):
        for value in (True, 1.0, "1", float("nan")):
            actual = inventory()
            actual["revisions"]["rev-1"][0]["value"] = value
            self.assertTrue(inspection.compare_to_oracle(actual, inventory()))

    def test_malformed_reference_is_refused(self):
        for invalid in (None, [], {"files": {}}, {"revisions": []},
                        {"files": [{"path": []}]}, {"revisions": {"rev-1": [None]}}):
            with self.subTest(invalid=invalid):
                self.assertTrue(inspection.compare_to_oracle(inventory(), invalid))

    def test_difference_report_omits_fact_values(self):
        actual = inventory()
        actual["revisions"]["rev-1"][0]["value"] = "sensitive-fixture"
        result = inspection.compare_to_oracle(actual, inventory())
        self.assertTrue(result)
        self.assertNotIn("sensitive-fixture", " ".join(result))

    def _inspect(self, *, changed=False, attempt=False, oracle=None):
        workspace = SimpleNamespace(workspace_id="WS-TEST", configuration_id="CFG-TEST",
                                    manifest={"active_revision": "rev-1", "revisions": []},
                                    files=[], schema_digests={})
        validation = SimpleNamespace(verdict="PASS", to_dict=lambda: {"verdict": "PASS"})

        def load(_root):
            if attempt:
                with self.assertRaises(NetworkBlockedError):
                    socket.socket()
            return workspace

        with TemporaryDirectory() as folder:
            root = Path(folder)
            if oracle is not None:
                path = root / "oracle.json"
                path.write_text(oracle, encoding="utf-8")
            else:
                path = None
            snapshot = {"a.json": {"read_only": True}}
            with patch.object(inspection, "take_snapshot", return_value=snapshot), \
                    patch.object(inspection, "compare_snapshots", return_value=[{"change": "modified"}] if changed else []), \
                    patch.object(inspection, "load_workspace", side_effect=load), \
                    patch.object(inspection, "validate_workspace", return_value=validation):
                return inspection.inspect_workspace(root, path, offline=True)

    def test_no_reference_still_checks_integrity(self):
        good = self._inspect()
        self.assertEqual(good["verdict"], "PASS")
        self.assertIsNone(good["oracle_match"])
        changed = self._inspect(changed=True)
        self.assertEqual(changed["verdict"], "FAIL")
        self.assertFalse(changed["source_unchanged"])
        attempted = self._inspect(attempt=True)
        self.assertEqual(attempted["verdict"], "FAIL")
        self.assertEqual(attempted["network_attempts"], 1)

    def test_unreadable_or_malformed_reference_is_not_a_pass(self):
        result = self._inspect(oracle="invalid JSON")
        self.assertEqual(result["verdict"], "FAIL")
        self.assertFalse(result["oracle_match"])
        self.assertTrue(result["oracle_differences"])

if __name__ == "__main__":
    unittest.main()
