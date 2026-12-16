# SPDX-License-Identifier: Apache-2.0
"""H0-01 offline inspection and the snapshot bound it is measured against."""
import json
import socket
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from engineering.local_exchange.input_inspection import compare_to_oracle, inspect_workspace
from engineering.local_exchange.model import compare_snapshots, take_snapshot
from engineering.local_exchange.offline import NetworkBlockedError, network_blocked
from engineering.local_exchange.serialization import sha256_file
from tests.local_exchange.helpers import EXPECTED, WORKSPACE, force_rmtree


class OfflineGuardTests(unittest.TestCase):
    def test_network_is_blocked_and_counted(self):
        with network_blocked() as record:
            with self.assertRaises(NetworkBlockedError):
                socket.socket()
        self.assertEqual(record["network_attempts"], 1)


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="zarc-h0-inspect-"))

    def tearDown(self):
        force_rmtree(self.tmp)

    def test_inspection_matches_independent_oracle(self):
        result = inspect_workspace(WORKSPACE, EXPECTED, offline=True)
        self.assertEqual(result["verdict"], "PASS", result.get("oracle_differences"))
        self.assertTrue(result["oracle_match"])
        self.assertTrue(result["source_unchanged"])
        self.assertEqual(result["network_attempts"], 0)
        self.assertEqual(result["integrity_reasons"], [])
        self.assertEqual(result["validation"]["verdict"], "PASS")
        self.assertIn("zarc.inventory/1.0.0", {item["schema_id"] for item in result["schema_registry"]})

    def test_inspection_does_not_write_to_workspace(self):
        before = take_snapshot(WORKSPACE)
        inspect_workspace(WORKSPACE, EXPECTED, offline=True)
        after = take_snapshot(WORKSPACE)
        self.assertEqual(compare_snapshots(before, after), [])

    def test_unmonitored_network_run_cannot_pass(self):
        # Without the guard nothing counts socket use, so the record must not
        # assert a zero and the offline precondition cannot be satisfied.
        result = inspect_workspace(WORKSPACE, EXPECTED, offline=False)
        self.assertIsNone(result["network_attempts"])
        self.assertFalse(result["offline"])
        self.assertEqual(result["integrity_reasons"], ["NETWORK_NOT_MONITORED"])
        self.assertEqual(result["verdict"], "FAIL")

    def test_oracle_difference_is_reported(self):
        oracle = json.loads(EXPECTED.read_text(encoding="utf-8"))
        oracle["revisions"]["rev-2"][0]["value"] = "tampered"
        tampered = self.tmp / "oracle.json"
        tampered.write_text(json.dumps(oracle), encoding="utf-8")
        result = inspect_workspace(WORKSPACE, tampered, offline=True)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertFalse(result["oracle_match"])
        self.assertTrue(result["oracle_differences"])

    def test_snapshot_represents_a_link_by_its_target(self):
        # Same contract as the created-link case below, exercisable on hosts
        # that refuse unprivileged link creation.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            entry = root / "link.txt"
            entry.write_text("content", encoding="utf-8")
            observed = SimpleNamespace(st_mode=entry.stat().st_mode | stat.S_IFLNK)
            with patch.object(Path, "lstat", return_value=observed), \
                    patch.object(Path, "readlink", return_value=Path("../outside.txt")):
                snapshot = take_snapshot(root)
            self.assertIsNone(snapshot["link.txt"]["sha256"])
            self.assertIsNone(snapshot["link.txt"]["size"])
            self.assertEqual(snapshot["link.txt"]["link_to"], "../outside.txt")
            self.assertNotIn("read_only", snapshot["link.txt"])

    def test_snapshot_does_not_read_through_a_link(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "workspace"
            root.mkdir()
            (root / "keep.txt").write_text("inside", encoding="utf-8")
            outside = Path(folder) / "outside.txt"
            outside.write_text("outside", encoding="utf-8")
            try:
                (root / "link.txt").symlink_to(outside)
            except OSError:
                self.skipTest("this host does not permit creating symbolic links")
            before = take_snapshot(root)
            self.assertIsNone(before["link.txt"]["sha256"])
            self.assertEqual(before["link.txt"]["link_to"], str(outside))
            self.assertEqual(before["keep.txt"]["sha256"], sha256_file(root / "keep.txt"))
            # The linked content is not part of the workspace, so changing it is
            # not a workspace change. Retargeting the link is.
            outside.write_text("rewritten", encoding="utf-8")
            self.assertEqual(compare_snapshots(before, take_snapshot(root)), [])
            (root / "link.txt").unlink()
            (root / "link.txt").symlink_to(root / "keep.txt")
            self.assertEqual(
                compare_snapshots(before, take_snapshot(root)),
                [{"path": "link.txt", "change": "modified"}],
            )

    def test_compare_rejects_reordered_input(self):
        oracle = json.loads(EXPECTED.read_text(encoding="utf-8"))
        actual = {
            "workspace_id": oracle["workspace_id"],
            "configuration_id": oracle["configuration_id"],
            "active_revision": oracle["active_revision"],
            "files": list(reversed(oracle["files"])),
            "revisions": {
                key: list(reversed(value)) for key, value in oracle["revisions"].items()
            },
        }
        self.assertEqual(compare_to_oracle(actual, oracle), [])


if __name__ == "__main__":
    unittest.main()
