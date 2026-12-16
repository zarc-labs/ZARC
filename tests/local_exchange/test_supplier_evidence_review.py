# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.trust import openssl, sign_development
from engineering.local_exchange.supplier_evidence_review import verify_supplier, review_recipient


class SupplierEvidenceReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.keys = [Path(tmp.name)/name for name in ("supplier.pem", "recipient.pem")]
        for key in self.keys:
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
        self.pems = [openssl("pkey", "-in", k, "-pubout") for k in self.keys]
        self.policy = {"supplier": "supplier", "recipient": "recipient", "scope": "bench",
                       "supplier_key_sha256": sha256_bytes(self.pems[0]),
                       "recipient_key_sha256": sha256_bytes(self.pems[1]),
                       "competence_sha256": "a"*64, "independence_sha256": "b"*64,
                       "allowed_items": ["report", "private"]}
        self.artifacts = {"report": b"benign evidence"}
        self.package = {"schema": "zarc.supplier-evidence/1", "evidence_id": "ev1",
                        "supplier": "supplier", "recipient": "recipient", "scope": "bench",
                        "source_decision": "SUBMITTED", "competence_sha256": "a"*64,
                        "independence_sha256": "b"*64,
                        "items": [{"id": "report", "status": "AVAILABLE", "sha256": sha256_bytes(self.artifacts["report"])},
                                  {"id": "private", "status": "PROPRIETARY_UNAVAILABLE", "sha256": None}]}

    def args(self, package=None):
        data = canonical_bytes(self.package if package is None else package)
        return (data, sign_development(data, self.keys[0]), self.pems[0], self.artifacts, self.policy)

    def verify(self, package=None):
        return verify_supplier(*self.args(package), expected_policy_sha256=sha256_object(self.policy))

    def test_verified_scope_and_independent_hold(self):
        verified = self.verify()
        self.assertEqual(verified["unresolved_gaps"], ["private"])
        self.assertEqual(verified["recipient_decision"], "NOT_RECORDED")
        decision = {k: verified[k] for k in ("evidence_id", "scope", "recipient", "package_sha256",
                                             "policy_sha256", "unresolved_gaps")}
        decision.update(schema="zarc.recipient-evidence-decision/1", decision="HOLD")
        raw = canonical_bytes(decision)
        result = review_recipient(*self.args(), raw, sign_development(raw, self.keys[1]), self.pems[1],
                                  expected_policy_sha256=sha256_object(self.policy))
        self.assertEqual(result["recipient_decision"], "HOLD")
        decision["decision"] = "ACCEPT_SCOPE"
        raw = canonical_bytes(decision)
        with self.assertRaises(ValueError):
            review_recipient(*self.args(), raw, sign_development(raw, self.keys[1]), self.pems[1],
                             expected_policy_sha256=sha256_object(self.policy))

    def test_wrong_scope_origin_and_altered_content(self):
        for change in ({"scope": "other"}, {"supplier": "other"}, {"competence_sha256": "c"*64}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(dict(self.package, **change))
        self.artifacts["report"] = b"altered"
        with self.assertRaises(ValueError):
            self.verify()

if __name__ == "__main__":
    unittest.main()
