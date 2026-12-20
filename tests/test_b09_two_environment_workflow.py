# SPDX-License-Identifier: Apache-2.0
"""B09 two-environment synthetic supplier/recipient workflow, end to end.

Exercises needs -> requirements -> architecture -> design -> test cases ->
evidence -> traceability -> package -> recipient verification -> change
impact across two separately configured synthetic environments. No actual
organizational adoption is exercised or claimed.
"""
import shutil
import tempfile
import unittest
from pathlib import Path

from engineering.local_exchange.cli import FIXTURES
from engineering.local_exchange.cases import load_case
from engineering.local_exchange.pipeline import (
    RecipientEnvironment,
    SupplierEnvironment,
    run_recipient_pipeline,
    run_supplier_pipeline,
)

CREATED = "2026-12-17T00:00:00Z"
CHANGE_CASE = load_case(FIXTURES / "cases" / "H0-03.json")

SUPPLIER = SupplierEnvironment(
    environment_id="ENV-SUP-ALPHA",
    organization="Alpha Components",
    configuration_id="CFG-H0-001",
    profiles=("H0", "P-INTEROP"),
    source_authority="SUP-ALPHA",
    workspace_root=Path(FIXTURES) / "supplier-workspace",
)
RECIPIENT = RecipientEnvironment(
    environment_id="ENV-RCV-OMEGA",
    organization="Omega Systems",
    configuration_id="CFG-RCV-700",
    accepted_profiles=("H0", "P-INTEROP"),
    max_disclosure="supplier-export",
)
NARROW_RECIPIENT = RecipientEnvironment(
    environment_id="ENV-RCV-NARROW",
    organization="Narrow Systems",
    configuration_id="CFG-RCV-800",
    accepted_profiles=("P-INTEROP",),
    max_disclosure="internal-review",
)


class TwoEnvironmentWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="b09-workflow-"))
        cls.supplier_result = run_supplier_pipeline(
            SUPPLIER, cls.tmp / "supplier", created_utc=CREATED, change_case=CHANGE_CASE,
            expected_inventory=FIXTURES / "expected" / "inventory.json",
        )

    @classmethod
    def tearDownClass(cls):
        for path in cls.tmp.rglob("*"):
            if path.is_file():
                path.chmod(0o600)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_supplier_chain_completes_all_stages(self):
        result = self.supplier_result
        self.assertEqual(result["verdict"], "PASS")
        stages = result["stages"]
        self.assertEqual(stages["inspection"]["verdict"], "PASS")
        self.assertTrue(stages["inspection"]["source_unchanged"])
        self.assertEqual(stages["validation"]["verdict"], "PASS")
        self.assertEqual(stages["architecture"]["provenance"]["derived"], True)
        self.assertEqual(stages["traceability"]["acceptance_state"], "NOT RUN")
        self.assertEqual(stages["change_impact"]["verdict"], "PASS")
        self.assertTrue(stages["change_impact"]["configuration_identity"]["identities_differ"])
        self.assertEqual(result["package_verification"]["verdict"], "PASS")

    def test_supplier_workspace_is_never_modified(self):
        self.assertTrue(self.supplier_result["stages"]["inspection"]["source_unchanged"])
        self.assertEqual(self.supplier_result["stages"]["inspection"]["snapshot_differences"], [])

    def test_change_impact_projects_onto_components_and_cases(self):
        projection = self.supplier_result["stages"]["change_impact"]["pipeline_impact"]
        self.assertIn("CMP-002", projection["affected_components"])
        self.assertTrue(projection["mandatory_revalidation_cases"])

    def test_broad_recipient_verifies_and_records_a_separate_decision(self):
        report = run_recipient_pipeline(
            Path(self.supplier_result["package_dir"]), RECIPIENT, decided_utc=CREATED)
        self.assertEqual(report["verdict"], "PASS")
        self.assertTrue(all(check["status"] == "PASS" for check in report["checks"]))
        decision = report["decision"]
        self.assertEqual(decision["state"], "ACCEPTED")
        self.assertFalse(decision["source_verdicts_modified"])
        self.assertTrue(decision["source_verdicts_preserved"])
        self.assertEqual(decision["recipient_environment"], "ENV-RCV-OMEGA")
        # The recipient rebuilds its own re-validation plan from the received impact.
        self.assertTrue(report["revalidation_plan"])
        self.assertTrue(all(row["status"] in {"AFFECTED", "UNRESOLVED"}
                            for row in report["revalidation_plan"]))

    def test_narrow_recipient_rejects_out_of_scope_package(self):
        report = run_recipient_pipeline(
            Path(self.supplier_result["package_dir"]), NARROW_RECIPIENT, decided_utc=CREATED)
        self.assertEqual(report["verdict"], "FAIL")
        failed = {check["check"] for check in report["checks"] if check["status"] == "FAIL"}
        self.assertEqual(failed, {"declared_scope_accepted"})
        self.assertEqual(report["decision"]["state"], "REJECTED")

    def test_tampered_package_is_refused_by_integrity(self):
        tampered = self.tmp / "tampered-package"
        shutil.copytree(self.supplier_result["package_dir"], tampered)
        target = tampered / "artifacts" / "traceability.json"
        target.chmod(0o600)
        target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        report = run_recipient_pipeline(tampered, RECIPIENT, decided_utc=CREATED)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["decision"]["state"], "REJECTED")
        integrity = next(check for check in report["checks"] if check["check"] == "package_integrity")
        self.assertEqual(integrity["status"], "FAIL")

    def test_corrupt_package_files_are_refused_not_raised(self):
        # Malformed supplier JSON must degrade to a REJECTED decision record,
        # not escape run_recipient_pipeline as a decode error.
        corrupt = self.tmp / "corrupt-package"
        shutil.copytree(self.supplier_result["package_dir"], corrupt)
        (corrupt / "manifest.json").write_text("{corrupt json", encoding="utf-8")
        (corrupt / "artifacts" / "impact.json").write_bytes(b"\xff\xfe\x00 not json")
        report = run_recipient_pipeline(corrupt, RECIPIENT, decided_utc=CREATED)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["decision"]["state"], "REJECTED")
        self.assertEqual(report["revalidation_plan"], [])
        integrity = next(check for check in report["checks"] if check["check"] == "package_integrity")
        self.assertEqual(integrity["status"], "FAIL")

    def test_mismatched_supplier_environment_is_reported(self):
        wrong = SupplierEnvironment(
            environment_id="ENV-SUP-WRONG",
            organization="Alpha Components",
            configuration_id="CFG-H0-999",
            profiles=("H0",),
            source_authority="SUP-ALPHA",
            workspace_root=SUPPLIER.workspace_root,
        )
        result = run_supplier_pipeline(wrong, self.tmp / "wrong-env", created_utc=CREATED)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["stages"]["validation"]["verdict"], "FAIL")
        codes = {error["code"] for error in result["stages"]["validation"]["errors"]}
        self.assertIn("ENVIRONMENT_MISMATCH", codes)


if __name__ == "__main__":
    unittest.main()