# SPDX-License-Identifier: Apache-2.0
"""The planning dashboard must never convert absent evidence into a determinate claim."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from engineering.tooling.simulation.vhl_completion_dashboard import (INCOMPLETE, NOT_ESTABLISHED, UNVERIFIED,
                                            build_checks)

COMMIT = "a" * 40


def fixture(root):
    """A lab tree whose inventories agree, so the only honest answer is UNVERIFIED."""
    inventory = root / "inventory"
    inventory.mkdir()
    (root / "topology").mkdir()
    (root / "deployment").mkdir()
    (root / "verification").mkdir()
    (inventory / "hardware.json").write_text(json.dumps(
        {"counts": {"hardware_groups": 2, "established": 2}}), encoding="utf-8")
    (inventory / "ecu-instances.json").write_text(json.dumps(
        {"counts": {"total": 2, "firmware_built": 2}}), encoding="utf-8")
    (inventory / "capabilities.json").write_text(json.dumps({
        "summary": {"total": 9, "established": 0, "not_established": 3},
        "capabilities": [{"id": "CAP-003", "status": "NOT ESTABLISHED"},
                         {"id": "CAP-008", "status": "NOT ESTABLISHED"}]}), encoding="utf-8")
    (root / "topology" / "networks.json").write_text(json.dumps(
        {"summary": {"total": 5, "established": 5}}), encoding="utf-8")
    (root / "deployment" / "binary-manifest.json").write_text(json.dumps({
        "status": "VERIFIED", "source_commit": COMMIT,
        "artifacts": [{"id": "A", "sha256": "b" * 64, "size_bytes": 5}]}), encoding="utf-8")
    (root / "verification" / "traceability.json").write_text(json.dumps({
        "controlled_obligations": 426, "requirements_referenced": 31, "requirements_covered": 0,
        "requirements_uncovered": ["R1"]}), encoding="utf-8")
    return inventory


def items(vhl_dir):
    return {row["item"]: row for row in build_checks(vhl_dir)}


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.holder = tempfile.TemporaryDirectory()
        self.root = Path(self.holder.name)
        self.vhl = self.root / "lab"
        self.vhl.mkdir()
        fixture(self.vhl)
        self.addCleanup(self.holder.cleanup)

    def test_declared_agreement_never_reports_complete(self):
        rows = items(self.vhl)
        self.assertEqual(rows[1]["status"], UNVERIFIED)
        self.assertEqual(rows[2]["status"], UNVERIFIED)
        self.assertEqual(rows[5]["status"], UNVERIFIED)
        self.assertTrue(all(row["status"] != "COMPLETE" for row in rows.values()), rows)
        self.assertTrue(all(row["admitted"] is False for row in rows.values()))

    def test_gap_documentation_polarity(self):
        self.assertEqual(items(self.vhl)[11]["status"], INCOMPLETE)
        (self.vhl / "inventory" / "capabilities.json").write_text(json.dumps(
            {"summary": {"total": 9, "established": 9, "not_established": 0},
             "capabilities": []}), encoding="utf-8")
        row = items(self.vhl)[11]
        self.assertEqual(row["status"], NOT_ESTABLISHED)
        self.assertEqual(row["reason"], "GAPS_NOT_DOCUMENTED")

    def test_traceability_denominator_is_controlled_obligations(self):
        row = items(self.vhl)[10]
        self.assertEqual(row["details"]["total"], 426)
        self.assertIn("0/426", row["evidence"])
        self.assertNotIn("31", row["evidence"])
        self.assertEqual(row["status"], INCOMPLETE)
        (self.vhl / "verification" / "traceability.json").unlink()
        self.assertEqual(items(self.vhl)[10]["status"], NOT_ESTABLISHED)

    def test_manifest_declaration_without_revision_is_not_established(self):
        manifest = self.vhl / "deployment" / "binary-manifest.json"
        declared = json.loads(manifest.read_text(encoding="utf-8"))
        del declared["source_commit"]
        manifest.write_text(json.dumps(declared), encoding="utf-8")
        row = items(self.vhl)[3]
        self.assertEqual(row["status"], NOT_ESTABLISHED)
        self.assertEqual(row["reason"], "MANIFEST_REVISION_ABSENT")

    def test_self_declared_identity_is_unverified_not_verified(self):
        row = items(self.vhl)[3]
        self.assertEqual(row["status"], UNVERIFIED)
        self.assertIn("self-declares", row["evidence"])

    def test_evidence_file_presence_alone_is_not_established(self):
        boot = self.vhl / "evidence" / "boot"
        boot.mkdir(parents=True)
        (boot / "bare.json").write_text(json.dumps({"note": "presence only"}), encoding="utf-8")
        row = items(self.vhl)[4]
        self.assertEqual(row["status"], NOT_ESTABLISHED)
        self.assertEqual(row["details"]["incomplete_records"], 1)
        self.assertEqual(items(self.vhl)[8]["status"], NOT_ESTABLISHED)
        self.assertEqual(items(self.vhl)[12]["status"], NOT_ESTABLISHED)
        (boot / "record.json").write_text(json.dumps(
            {"schema": "zarc.vhl-boot/1", "source_commit": COMMIT}), encoding="utf-8")
        row = items(self.vhl)[4]
        self.assertEqual(row["status"], INCOMPLETE)  # one valid, one field-less record
        self.assertEqual(row["details"]["valid_records"], 1)

    def run_dashboard(self, out):
        return subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1]
                                                   / "src/engineering/tooling/simulation/vhl_completion_dashboard.py"),
                               "--vhl-dir", str(self.vhl), "--out", str(out)],
                              capture_output=True, text=True, check=False,
                              cwd=Path(__file__).resolve().parents[1])

    def test_unverified_prints_not_established_and_no_wall_clock(self):
        out = Path("build/test-vhl-dashboard.json")
        result = self.run_dashboard(out)
        self.addCleanup(out.unlink, missing_ok=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn("[FAIL]", result.stdout)
        self.assertIn("[NOT ESTABLISHED] Item 1 (UNVERIFIED)", result.stdout)
        self.assertIn("[INCOMPLETE] Item 11", result.stdout)
        dashboard = json.loads(out.read_text(encoding="utf-8"))
        self.assertNotIn("timestamp", dashboard)
        self.assertEqual(dashboard["completion"], "0/12")
        self.assertEqual(dashboard["established_count"], 0)
        self.assertEqual(dashboard["full_scope_verdict"], "BLOCKED")
        self.assertEqual(dashboard["acceptance"], "NOT RUN")

    def test_controlled_destination_is_a_usage_error(self):
        """PRD-202: the refusal protects the controlled tree, not the working directory."""
        controlled = Path(__file__).resolve().parents[1] / "docs" / "not-allowed-dashboard.json"
        result = self.run_dashboard(Path("docs/not-allowed-dashboard.json"))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("must be under build/", result.stderr)
        self.assertFalse(controlled.exists())

    def test_destination_outside_the_working_tree_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "outside-tree-dashboard.json"
            result = self.run_dashboard(destination)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertTrue(destination.exists())
            self.addCleanup(destination.unlink, missing_ok=True)

    def test_missing_inventories_are_not_established(self):
        empty = self.root / "empty"
        empty.mkdir()
        rows = items(empty)
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(row["status"] == NOT_ESTABLISHED for row in rows.values()), rows)
        self.assertTrue(all(row["reason"] for row in rows.values()))


if __name__ == "__main__":
    unittest.main()
