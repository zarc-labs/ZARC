"""Interoperability and offline preview regression tests."""
# SPDX-License-Identifier: Apache-2.0
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from engineering.local_exchange.engineering_studio import build_preview, render_preview
from engineering.local_exchange.one_to_many import FIXTURES, PROFILES, ROOT
from engineering.local_exchange.serialization import sha256_object
from engineering.tooling.studio.exchange_recipient_verifier import digest, read_json, verify_delivery


class EngineeringStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = build_preview(FIXTURES / "supplier-workspace", PROFILES,
                                   FIXTURES / "cases" / "H0-03.json", repeats=2)

    def verify(self, recipient="OEM-B", item=None, expected=None):
        item = self.result["deliveries"][recipient] if item is None else item
        pins = item["local_pins"]
        return verify_delivery(item["delivery"], item["profile"],
                               expected or pins["delivery_sha256"], pins["source_manifest_sha256"])

    def test_actual_campaign_output_verifies_without_producer_import(self):
        for recipient in ("OEM-A", "OEM-B", "OEM-C"):
            with self.subTest(recipient=recipient):
                result = self.verify(recipient)
                self.assertEqual(result["declared_record_checks"], "PASS")
                self.assertEqual(result["review_required"], recipient == "OEM-B")
                self.assertFalse(result["reuse_authorized"])
                self.assertEqual(result["acceptance"], "NOT RUN")

    def test_portable_cli_runs_without_checkout(self):
        item = self.result["deliveries"]["OEM-B"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "verify.py"
            script.write_bytes((ROOT / "src/engineering/tooling/studio/exchange_recipient_verifier.py").read_bytes())
            for key in ("delivery", "profile"):
                (root / f"{key}.json").write_text(json.dumps(item[key]), encoding="utf-8")
            completed = subprocess.run([sys.executable, "-I", str(script),
                                        "--delivery", str(root / "delivery.json"),
                                        "--profile", str(root / "profile.json"),
                                        "--expected-delivery-sha256", item["local_pins"]["delivery_sha256"],
                                        "--expected-source-sha256", item["local_pins"]["source_manifest_sha256"]],
                                       cwd=root, capture_output=True, text=True, timeout=20)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(json.loads(completed.stdout)["review_required"])

    def test_contract_version_and_unknown_capability_refused(self):
        for field, value in (("schema", "synthetic.one-to-many-delivery/2"),
                             ("required_capabilities", ["unknown-required"])):
            item = copy.deepcopy(self.result["deliveries"]["OEM-B"])
            item["delivery"][field] = value
            with self.assertRaises(ValueError):
                self.verify(item=item, expected=digest(item["delivery"]))

    def test_resealed_false_result_and_wrong_pin_refused(self):
        item = copy.deepcopy(self.result["deliveries"]["OEM-B"])
        envelope = item["delivery"]["record_envelope"]
        obs = envelope["record"]["checks"][0]["observation"]
        obs["record"]["result"] = "PASS"
        obs["record_sha256"] = digest(obs["record"])
        envelope["record_sha256"] = digest(envelope["record"])
        with self.assertRaisesRegex(ValueError, "expected pin"):
            self.verify(item=item)
        with self.assertRaisesRegex(ValueError, "comparison"):
            self.verify(item=item, expected=digest(item["delivery"]))

    def test_wrong_recipient_and_producer_acceptance_refused(self):
        item = copy.deepcopy(self.result["deliveries"]["OEM-B"])
        item["profile"] = self.result["deliveries"]["OEM-A"]["profile"]
        with self.assertRaisesRegex(ValueError, "scope mismatch"):
            self.verify(item=item)
        item = copy.deepcopy(self.result["deliveries"]["OEM-B"])
        envelope = item["delivery"]["record_envelope"]
        envelope["record"]["recipient_decision"] = "ACCEPTED"
        envelope["record_sha256"] = digest(envelope["record"])
        with self.assertRaisesRegex(ValueError, "authority"):
            self.verify(item=item, expected=digest(item["delivery"]))

    def test_duplicate_keys_and_invalid_values_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            for raw in ('{"x":1,"x":2}', '{"x":NaN}'):
                path.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_json(path)

    def test_preview_is_evidence_derived_and_escaped(self):
        overview = self.result["overview"]
        self.assertEqual(overview["record_sha256"], sha256_object(overview["record"]))
        page = render_preview(overview)
        self.assertIn("OEM-B", page)
        self.assertIn("FAIL", page)
        self.assertIn("Acceptance NOT RUN", page)
        self.assertNotIn("supplier_cost", page)
        self.assertNotIn("412.5", page)
        self.assertNotIn("<script", page)
        altered = copy.deepcopy(overview)
        altered["record"]["recipients"][0]["recipient_id"] = "<script>bad</script>"
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            render_preview(altered)
        altered["record_sha256"] = sha256_object(altered["record"])
        self.assertIn("&lt;script&gt;bad", render_preview(altered))


if __name__ == "__main__":
    unittest.main()
