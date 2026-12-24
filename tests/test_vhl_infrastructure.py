"""Tests for virtual hardware lab infrastructure tools."""
# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from engineering.tooling.evidence.collect_vhl_evidence import main as collect_main, sha256_file
from engineering.tooling.evidence.verify_binary_identity import revision_binding, verify_identity
from engineering.tooling.simulation.validate_vhl_inventory import validate_hardware, validate_ecus, validate_networks

ROOT = Path(__file__).resolve().parents[1]
HEAD = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


class BinaryIdentityTests(unittest.TestCase):
    def run_tool(self, manifest, out, module="engineering.tooling.evidence.verify_binary_identity"):
        result = subprocess.run(
            [sys.executable, "-m", module, "--manifest", str(manifest), "--out", str(out)],
            capture_output=True, text=True, check=False, cwd=ROOT)
        return result

    def test_empty_manifest_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.json"
            report = Path("build/test-binary-identity-report.json")
            manifest.write_text(json.dumps({"artifacts": []}), encoding="utf-8")
            result = self.run_tool(manifest, report)
            self.addCleanup(report.unlink, missing_ok=True)
            self.assertEqual(result.returncode, 1)
            report_data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(report_data["artifacts_checked"], 0)
            self.assertFalse(report_data["all_pass"])

    def test_revision_is_compared_not_just_pattern_matched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "zephyr.bin"
            image.write_bytes(b"\x7fELF" + b"payload")
            digest = sha256_file(image)
            report = Path("build/test-binary-identity-revision.json")
            self.addCleanup(report.unlink, missing_ok=True)
            stale = {"source_commit": "0" * 40, "status": "VERIFIED", "artifacts": [
                {"id": "A", "build_path": str(image), "virtual_path": str(image),
                 "physical_path": str(image), "sha256": digest,
                 "size_bytes": image.stat().st_size}]}
            manifest = root / "stale.json"
            manifest.write_text(json.dumps(stale), encoding="utf-8")
            result = self.run_tool(manifest, report)
            self.assertEqual(result.returncode, 1)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["results"][0]["status"], "PASS")
            self.assertFalse(data["all_pass"])
            self.assertIn("MISMATCH", data["revision_binding"])
            self.assertEqual(data["checkout_revision"], HEAD)

    def test_controlled_destination_is_refused(self):
        """PRD-202 replaced the build/ confinement with a controlled-path refusal."""
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest.json"
            manifest.write_text(json.dumps({"artifacts": []}), encoding="utf-8")
            result = self.run_tool(manifest, Path("docs/outside-identity.json"))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("must be under build/", result.stderr)
            self.assertFalse((ROOT / "docs" / "outside-identity.json").exists())

    def test_destination_outside_the_working_tree_is_written(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest.json"
            manifest.write_text(json.dumps({"artifacts": []}), encoding="utf-8")
            report = Path(directory) / "reports" / "outside-tree.json"
            result = self.run_tool(manifest, report)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertTrue(report.exists())

    def test_matching_hashes_pass(self):
        passed, message = verify_identity("abc123", "abc123", "abc123")
        self.assertTrue(passed)
        self.assertIn("identical", message)

    def test_mismatched_virtual_fails(self):
        passed, message = verify_identity("abc123", "def456", "abc123")
        self.assertFalse(passed)
        self.assertIn("virtual", message)

    def test_mismatched_physical_fails(self):
        passed, message = verify_identity("abc123", "abc123", "def456")
        self.assertFalse(passed)
        self.assertIn("physical", message)

    def test_duplicate_identity_is_not_reported_as_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "zephyr.bin"
            image.write_bytes(b"\x7fELF" + b"payload")
            digest = sha256_file(image)
            record = {"id": "A", "build_path": str(image), "virtual_path": str(image),
                      "physical_path": str(image), "sha256": digest,
                      "size_bytes": image.stat().st_size}
            manifest = root / "duplicate.json"
            manifest.write_text(json.dumps({"source_commit": HEAD,
                                            "artifacts": [record, dict(record)]}), encoding="utf-8")
            report = Path("build/test-binary-identity-duplicate.json")
            self.addCleanup(report.unlink, missing_ok=True)
            result = self.run_tool(manifest, report)
            self.assertEqual(result.returncode, 1)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual([row["status"] for row in data["results"]], ["PASS", "DUPLICATE"])
            self.assertFalse(data["all_pass"])

    def test_uncommitted_paths_break_the_revision_binding(self):
        commit = "a" * 40
        self.assertEqual(revision_binding(commit, commit), "MATCH")
        self.assertIn("uncommitted", revision_binding(commit, commit, [" M tools/example.py"]))


class EvidenceCollectionTests(unittest.TestCase):
    def run_main(self, argv):
        holder = sys.argv
        sys.argv = ["collect_vhl_evidence", *argv]
        try:
            return collect_main()
        finally:
            sys.argv = holder

    def test_missing_evidence_directory_is_not_an_empty_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / "manifest.json"
            code = self.run_main(["--evidence-dir", str(root / "absent"), "--out", str(out)])
            self.assertEqual(code, 1)
            self.assertFalse(out.exists(), "an absent evidence tree writes no manifest")

    def test_collected_manifest_records_the_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = root / "evidence"
            evidence.mkdir()
            (evidence / "run.log").write_text("observation", encoding="utf-8")
            out = root / "manifest.json"
            code = self.run_main(["--evidence-dir", str(evidence), "--scenario", "SCN-FUNC-001",
                                  "--out", str(out)])
            self.assertEqual(code, 0)
            manifest = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(manifest["source_commit"], HEAD)
            self.assertEqual(manifest["file_count"], 1)
            self.assertEqual(manifest["files"][0]["sha256"], sha256_file(evidence / "run.log"))
            self.assertEqual(manifest["acceptance"], "NOT RUN")

    def test_empty_evidence_directory_reports_nothing_established(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = root / "evidence"
            evidence.mkdir()
            out = root / "manifest.json"
            code = self.run_main(["--evidence-dir", str(evidence), "--out", str(out)])
            self.assertEqual(code, 1, "an empty evidence set is not a successful manifest")
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["file_count"], 0)

    def test_digest_matches_streamed_hashing(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory:
            sample = Path(directory) / "blob"
            sample.write_bytes(b"z" * 20000)
            self.assertEqual(sha256_file(sample),
                             hashlib.sha256(sample.read_bytes()).hexdigest())
            self.assertEqual(sha256_file(str(sample)), sha256_file(sample))

    def test_lab_tools_use_one_digest_helper(self):
        import hashlib
        import engineering.tooling.evidence.collect_vhl_evidence as collect
        import engineering.tooling.evidence.generate_build_manifest as build_manifest
        import engineering.tooling.simulation.vhl_orchestrator as orchestrator
        import engineering.tooling.evidence.verify_binary_identity as verify
        # Every tool resolves to the shared helper; none carries a private copy.
        self.assertIs(collect.sha256_file, verify.sha256_file)
        self.assertIs(collect.sha256_file, orchestrator.sha256_file)
        self.assertIs(collect.sha256_file, build_manifest.sha256_file)
        with tempfile.TemporaryDirectory() as directory:
            sample = Path(directory) / "image.bin"
            sample.write_bytes(b"\x7fELF" + b"payload")
            expected = hashlib.sha256(sample.read_bytes()).hexdigest()
            self.assertEqual(orchestrator.digest(sample), expected)
            self.assertEqual(collect.sha256_file(sample), expected)
            self.assertEqual(verify.sha256_file(sample), expected)
            self.assertEqual(build_manifest.sha256_file(sample), expected)


class InventoryValidationTests(unittest.TestCase):
    def test_valid_hardware_passes(self):
        hardware = {
            "counts": {"hardware_groups": 2, "established": 1, "not_established": 1},
            "hardware_groups": [
                {"id": "HG-001", "status": "ESTABLISHED"},
                {"id": "HG-002", "status": "NOT ESTABLISHED"}
            ]
        }
        errors = validate_hardware(hardware)
        self.assertEqual(len(errors), 0)

    def test_hardware_count_mismatch_fails(self):
        hardware = {
            "counts": {"hardware_groups": 3, "established": 0},
            "hardware_groups": [
                {"id": "HG-001", "status": "NOT ESTABLISHED"},
                {"id": "HG-002", "status": "NOT ESTABLISHED"}
            ]
        }
        errors = validate_hardware(hardware)
        self.assertGreater(len(errors), 0)

    def test_valid_ecus_passes(self):
        ecus = {
            "counts": {"total": 2, "firmware_built": 1},
            "instances": [
                {"id": "ECU-001", "firmware_artifact": "BUILT"},
                {"id": "ECU-002", "firmware_artifact": "NOT BUILT"}
            ]
        }
        errors = validate_ecus(ecus)
        self.assertEqual(len(errors), 0)

    def test_ecu_count_mismatch_fails(self):
        ecus = {
            "counts": {"total": 3, "firmware_built": 0},
            "instances": [
                {"id": "ECU-001", "firmware_artifact": "NOT BUILT"}
            ]
        }
        errors = validate_ecus(ecus)
        self.assertGreater(len(errors), 0)

    def test_valid_networks_passes(self):
        networks = {
            "summary": {"total": 2, "established": 1},
            "networks": [
                {"id": "NET-001", "status": "ESTABLISHED", "connected_ecus": ["A", "B"]},
                {"id": "NET-002", "status": "NOT ESTABLISHED"}
            ]
        }
        errors = validate_networks(networks)
        self.assertEqual(len(errors), 0)


    def test_missing_firmware_status_fails(self):
        self.assertTrue(validate_ecus({"counts": {"total": 1, "firmware_built": 0},
                                        "instances": [{"id": "A"}]}))

    def test_duplicate_network_fails(self):
        self.assertTrue(validate_networks({"summary": {"total": 2, "established": 0},
                                           "networks": [{"id": "A"}, {"id": "A"}]}))

    def test_disconnected_established_network_fails(self):
        self.assertTrue(validate_networks({"summary": {"total": 1, "established": 1},
                                           "networks": [{"id": "A", "status": "ESTABLISHED"}]}))


class ScenarioSchemaTests(unittest.TestCase):
    def test_scenario_template_valid(self):
        scenario_path = Path("simulation/virtual-lab/scenarios/scn-func-001-body-switch-pwm.json")
        # The scenario template is committed and in-repo invocations run from the
        # repository root, so an absent file is a real failure, never a silent pass.
        self.assertTrue(scenario_path.is_file(), f"scenario template is absent: {scenario_path}")
        scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
        self.assertIn("id", scenario)
        self.assertIn("name", scenario)
        self.assertIn("category", scenario)
        self.assertIn("requirements", scenario)
        self.assertRegex(scenario["id"], r"^SCN-[A-Z]+-\d{3}$")


if __name__ == "__main__":
    unittest.main()
