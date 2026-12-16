# SPDX-License-Identifier: Apache-2.0
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from engineering.local_exchange.cli import FIXTURES, _prepare
from engineering.local_exchange.package import generate_package
from engineering.local_exchange.verify_package import verify_package
from tests.local_exchange.helpers import WORKSPACE, force_rmtree

CREATED = "2026-12-04T00:00:00Z"


def make_package(out_dir: Path) -> dict:
    prepared = _prepare(WORKSPACE, FIXTURES)
    return generate_package(
        prepared["workspace"],
        prepared["h0_01"],
        prepared["validation"].to_dict(),
        prepared["traceability"],
        prepared["h0_03"],
        prepared["views"],
        prepared["audits"],
        out_dir,
        CREATED,
    )


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="zarc-h0-package-"))
        cls.package_dir = cls.tmp / "package"
        cls.manifest = make_package(cls.package_dir)

    @classmethod
    def tearDownClass(cls):
        force_rmtree(cls.tmp)

    def test_existing_package_is_not_overwritten(self):
        manifest_path = self.package_dir / "manifest.json"
        original = manifest_path.read_bytes()
        with self.assertRaisesRegex(ValueError, "output directory already exists"):
            make_package(self.package_dir)
        self.assertEqual(manifest_path.read_bytes(), original)
        self.assertEqual(verify_package(self.package_dir)["verdict"], "PASS")

    def test_manifest_identity_is_derived_from_content(self):
        self.assertTrue(self.manifest["package_id"].startswith("PKG-H0-"))
        self.assertEqual(self.manifest["conformance"]["level"], "C0")
        self.assertEqual(self.manifest["conformance"]["evidence_ids"], [])
        self.assertEqual(self.manifest["conformance"]["verdicts"], [])
        self.assertFalse(self.manifest["exit"]["source_modified"])
        self.assertTrue(self.manifest["exit"]["native_workflow_preserved"])

    def test_artifacts_are_declared_and_match_digests(self):
        self.assertGreaterEqual(len(self.manifest["artifacts"]), 20)
        for artifact in self.manifest["artifacts"]:
            path = self.package_dir / artifact["path"]
            self.assertTrue(path.is_file(), artifact["path"])
            self.assertEqual(path.stat().st_size, artifact["bytes"], artifact["path"])
            self.assertRegex(artifact["artifact_id"], r"^ART-[A-Z0-9_-]+$")

    def test_source_evidence_is_unclaimed(self):
        by_id = {item["evidence_id"]: item for item in self.manifest["evidence"]}
        self.assertTrue(by_id["EVD-H0-EXEC-001"]["claimed"])
        self.assertFalse(by_id["EVD-CHARGE-001"]["claimed"])
        self.assertEqual(by_id["EVD-CHARGE-001"]["result_state"], "INVALIDATED")
        self.assertEqual(by_id["EVD-COMMS-001"]["result_state"], "HELD")

    def test_open_items_explain_blockers(self):
        ids = {item["item_id"] for item in self.manifest["open_items"]}
        self.assertEqual(ids, {"REQ-COMMS-001", "REQ-DIAG-001", "EVD-COMMS-001"})
        states = {item["decision_id"]: item["state"] for item in self.manifest["decisions"]}
        self.assertEqual(states["DEC-H0-SOURCE-ACCEPTANCE"], "NOT_RECORDED")
        self.assertEqual(states["DEC-H0-EXECUTION-REVIEW"], "DEFERRED")

    def test_denied_field_is_not_in_supplier_artifacts(self):
        view_text = (self.package_dir / "artifacts" / "view-supplier-export.json").read_text(encoding="utf-8")
        self.assertNotIn("412.5", view_text)
        self.assertNotIn("supplier_cost", view_text)
        audit_text = (self.package_dir / "artifacts" / "audit-supplier-export.json").read_text(encoding="utf-8")
        self.assertNotIn("412.5", audit_text)
        audit = json.loads(audit_text)
        self.assertTrue(all(item["value_disclosed"] is False for item in audit["denials"]))
        self.assertIn("ITM-VCU-001.supplier_cost", {item["field_ref"] for item in audit["denials"]})

    def test_untouched_package_verifies(self):
        result = verify_package(self.package_dir)
        self.assertEqual(result["verdict"], "PASS", result["findings"])
        self.assertEqual(result["integrity"], "PASS")
        self.assertEqual(result["claims"], "PASS")

    def test_tampered_artifact_fails_verification(self):
        target = self.package_dir / "artifacts" / "inventory.json"
        original = target.read_bytes()
        try:
            data = json.loads(original)
            data["revisions"]["rev-1"][0]["value"] = "tampered"
            target.write_text(json.dumps(data), encoding="utf-8")
            result = verify_package(self.package_dir)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertIn("ARTIFACT_DIGEST_MISMATCH", {finding["code"] for finding in result["findings"]})
        finally:
            target.write_bytes(original)

    def test_missing_artifact_is_reported_as_missing(self):
        target = self.package_dir / "artifacts" / "traceability.json"
        backup = self.tmp / "traceability.bak"
        shutil.move(str(target), str(backup))
        try:
            result = verify_package(self.package_dir)
            self.assertEqual(result["verdict"], "MISSING")
            self.assertIn("artifacts/traceability.json", result["missing_artifacts"])
        finally:
            shutil.move(str(backup), str(target))

    def test_manifest_digest_tamper_is_refused(self):
        path = self.package_dir / "manifest.json"
        original = path.read_bytes()
        try:
            data = json.loads(original)
            data["artifacts"][0]["sha256"] = "0" * 64
            path.write_text(json.dumps(data), encoding="utf-8")
            result = verify_package(self.package_dir)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertIn("ARTIFACT_DIGEST_MISMATCH", {finding["code"] for finding in result["findings"]})
        finally:
            path.write_bytes(original)

    def test_undeclared_file_is_refused(self):
        extra = self.package_dir / "artifacts" / "extra.json"
        extra.write_text("{}", encoding="utf-8")
        try:
            result = verify_package(self.package_dir)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertIn("UNDECLARED_ARTIFACT", {finding["code"] for finding in result["findings"]})
        finally:
            extra.unlink()


class PackageIdentityTests(unittest.TestCase):
    def test_package_id_is_stable_for_identical_inputs(self):
        tmp = Path(tempfile.mkdtemp(prefix="zarc-h0-package-id-"))
        try:
            one = make_package(tmp / "first")
            two = make_package(tmp / "second")
            self.assertEqual(one["package_id"], two["package_id"])
            self.assertEqual(
                {k: v for k, v in one.items() if k != "created_utc"},
                {k: v for k, v in two.items() if k != "created_utc"},
            )
        finally:
            force_rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
