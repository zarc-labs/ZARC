# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path

from engineering.local_exchange.serialization import sha256_file
from engineering.local_exchange.cases import apply_mutation
from engineering.local_exchange.model import compare_snapshots, load_workspace, take_snapshot
from engineering.local_exchange.validate import validate_workspace
from tests.local_exchange.helpers import WORKSPACE, force_rmtree


class WorkspaceValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="zarc-h0-test-"))

    def tearDown(self):
        force_rmtree(self.tmp)

    def test_base_fixture_validates(self):
        workspace = load_workspace(WORKSPACE)
        result = validate_workspace(workspace)
        self.assertEqual(result.verdict, "PASS", result.errors)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.warnings, [])

    def test_loading_does_not_modify_sources(self):
        before = take_snapshot(WORKSPACE)
        validate_workspace(load_workspace(WORKSPACE))
        after = take_snapshot(WORKSPACE)
        self.assertEqual(compare_snapshots(before, after), [])

    def test_digest_mismatch_is_detected(self):
        import shutil

        target = self.tmp / "ws"
        shutil.copytree(WORKSPACE, target)
        apply_mutation(target, {"op": "corrupt_bytes", "path": "inventory.rev2.json"})
        result = validate_workspace(load_workspace(target))
        self.assertEqual(result.verdict, "FAIL")
        self.assertIn("DIGEST_MISMATCH", {item["code"] for item in result.errors})

    def test_schema_declaration_mismatch_is_detected(self):
        import shutil

        target = self.tmp / "ws"
        shutil.copytree(WORKSPACE, target)
        apply_mutation(
            target,
            {
                "op": "set_pointer",
                "path": "inventory.rev2.json",
                "pointer": "/schema",
                "value": "zarc.inventory/2.0.0",
            },
        )
        result = validate_workspace(load_workspace(target))
        self.assertIn("SCHEMA_INCOMPATIBLE", {item["code"] for item in result.errors})

    def test_conflicting_revision_is_refused(self):
        import shutil

        target = self.tmp / "ws"
        shutil.copytree(WORKSPACE, target)
        apply_mutation(
            target,
            {
                "op": "append_pointer",
                "path": "inventory.rev2.json",
                "pointer": "/facts",
                "value": {
                    "fact_id": "FACT-CONFLICT",
                    "subject_id": "ITM-BAT-001",
                    "attribute": "max_charge_current",
                    "value": 290,
                    "unit": "A",
                    "value_type": "number",
                    "authority": "SUP-BETA",
                    "authority_kind": "source",
                    "revision": "rev-2",
                    "sensitivity": "contract",
                },
            },
        )
        result = validate_workspace(load_workspace(target))
        self.assertIn("CONFLICTING_REVISION", {item["code"] for item in result.errors})

    def test_unknown_optional_value_is_reported_not_refused(self):
        import shutil

        target = self.tmp / "ws"
        shutil.copytree(WORKSPACE, target)
        apply_mutation(
            target,
            {
                "op": "set_pointer",
                "path": "inventory.rev2.json",
                "pointer": "/facts/0/optional_status",
                "value": "unverified",
            },
        )
        result = validate_workspace(load_workspace(target))
        self.assertEqual(result.verdict, "PASS")
        self.assertIn("UNKNOWN_OPTIONAL_VALUE", {item["code"] for item in result.warnings})

    def test_change_declaration_must_match_observation(self):
        import shutil

        target = self.tmp / "ws"
        shutil.copytree(WORKSPACE, target)
        apply_mutation(
            target,
            {
                "op": "set_pointer",
                "path": "inventory.rev2.json",
                "pointer": "/facts/3/value",
                "value": 0.98,
            },
        )
        result = validate_workspace(load_workspace(target))
        self.assertIn("CHANGE_DECLARATION_MISMATCH", {item["code"] for item in result.errors})

    def test_file_digest_matches_manifest(self):
        import json

        manifest = json.loads((WORKSPACE / "workspace.json").read_text(encoding="utf-8"))
        for entry in manifest["files"]:
            self.assertEqual(sha256_file(WORKSPACE / entry["path"]), entry["sha256"], entry["path"])


if __name__ == "__main__":
    unittest.main()
